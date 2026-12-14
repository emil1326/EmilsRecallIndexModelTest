"""Arm D — tiny FROM-SCRATCH character-level router (classifier), Emil's idea.

Query -> chars (a-z + space, accents stripped, lowercased, <=192) -> parallel 1-D convolutions ->
global max-pool -> softmax over the 672 memory indices. No 152k-vocab loss (so no
DirectML OOM), no pretraining, trains on CPU (minutes with --freeze-features, hours without). invalid-slug rate 0 by construction
(the classes ARE the slugs). This isolates the question: does the router's associative win come
from the ROUTING FORMULATION, or from the base model's PRETRAINED franglais semantics? A
from-scratch net has no pretraining, so its associative score is the answer.

Size is a knob to trace the from-scratch scaling curve (does bigger help assoc, or just overfit?).

The learning rate warms up, then decays linearly to 0 over --epochs. Every run therefore goes through
the WHOLE schedule and keeps the checkpoint with the best validation HIT@10. Stopping early on a patience
counter can cut a run while the rate is still high. --patience N brings that behaviour back.

GRADIENT BUG, fixed 2026-12-14. The max-pool used Tensor.amax, whose backward pass is wrong on DirectML
(torch-directml returned 0 for the gradients this model produces). So all runs made on the GPU in July
2026 left the embedding and the convolutions at their random initial values and only trained the last layer.
CPU runs were never affected. --freeze-features does the same thing on purpose, on any device: random
convolutional features and a trained linear head. Its outputs are tagged <size>_frozen_s<seed>.

Usage (CPU; sizes from 8M up have hard-rebooted the machine on DirectML):
  python scripts/train_char_router.py --size 2M --seed 42 --threads 4
Writes data/preds_char_<size>_s<seed>.jsonl and results/char_train_<size>_s<seed>.json. Then:
  python scripts/eval.py --preds data/preds_char_2M_s42.jsonl --arm D --label char_cnn_2M_s42 --out results/eval_char_cnn_2M_s42.json
"""
import argparse
import json
import math
import time
import unicodedata
from pathlib import Path

import common

PAD = 0
MAXLEN = 192  # queries are p95 ~173 chars (fewer after accent/punct stripping); 192 covers them
VOCAB = 28    # 0=pad, 1-26=a-z, 27=space
# char-CNN (Zhang 2015 / TextCNN): convolutions instead of attention -> O(L) not O(L^2), so it's
# ~10-50x faster than the transformer on CPU/DirectML and doesn't blow up memory. Sizes are a knob.
SIZES = {   # labels are nominal; actual param counts printed at runtime (~0.5/1.3/3.9/10/19/35M)
    "0.5M": dict(d=64,  ch=128,  kernels=(3, 4, 5, 7)),
    "2M":   dict(d=128, ch=256,  kernels=(3, 4, 5, 7)),
    "8M":   dict(d=256, ch=512,  kernels=(3, 4, 5, 7)),
    "16M":  dict(d=448, ch=896,  kernels=(3, 4, 5, 7)),
    "32M":  dict(d=640, ch=1280, kernels=(3, 4, 5, 7)),
    "64M":  dict(d=896, ch=1792, kernels=(3, 4, 5, 7)),
}


def preprocess(s):
    """Franglais -> lowercase latin letters + single spaces (accents stripped)."""
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = s.lower()
    out = []
    prev_sp = False
    for c in s:
        if "a" <= c <= "z":
            out.append(c); prev_sp = False
        elif not prev_sp:
            out.append(" "); prev_sp = True
    return "".join(out).strip()


def encode(s):
    ids = [(ord(c) - 96) if c != " " else 27 for c in preprocess(s)][:MAXLEN]
    return ids + [PAD] * (MAXLEN - len(ids))


def build_model(size, n_classes):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    cfg = SIZES[size]
    d, ch, kernels = cfg["d"], cfg["ch"], cfg["kernels"]

    class CharCNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Embedding(VOCAB, d, padding_idx=PAD)
            self.convs = nn.ModuleList([nn.Conv1d(d, ch, k, padding=k // 2) for k in kernels])
            self.drop = nn.Dropout(0.15)
            self.head = nn.Linear(ch * len(kernels), n_classes)

        def features(self, ids):
            x = self.emb(ids).transpose(1, 2)                       # [B, d, L]
            # global max-pool, each [B, ch]. NOT .amax(dim=2): its gradient is wrong on DirectML (see top)
            feats = [F.relu(conv(x)).max(dim=2).values for conv in self.convs]
            return torch.cat(feats, dim=1)

        def forward(self, ids):
            return self.head(self.drop(self.features(ids)))

    return CharCNN()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", default="2M", choices=list(SIZES.keys()))
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--epochs", type=int, default=150, help="length of the run AND of the learning-rate schedule")
    ap.add_argument("--patience", type=int, default=0, help="0 = run the whole schedule; N = stop after N epochs with no val-HIT@10 gain")
    ap.add_argument("--min-delta", type=float, default=0.0, help="a val-HIT@10 gain must exceed this to replace the best checkpoint")
    ap.add_argument("--min-epochs", type=int, default=30, help="grace period — never early-stop before this (the model is slow to start; the flat early phase must not eat the patience budget)")
    ap.add_argument("--val-frac", type=float, default=0.1, help="fraction of train held out for early-stopping")
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=2.5e-3)  # ~5x faster convergence than 1e-3; grad-clipping keeps it stable
    ap.add_argument("--opt", default="adamw", choices=["adamw", "nolerp"],
                    help="adamw = torch (correct everywhere; on DML the lerp op falls back to CPU); "
                         "nolerp = all-GPU AdamW but DML's on-GPU optimizer numerics converge WORSE (see below)")
    ap.add_argument("--topk", type=int, default=20, help="20 like the baseline: scoring removes the source note, so 10 would leave only 9")
    ap.add_argument("--seed", type=int, default=42, help="initialisation, batch order and dropout; the validation split never changes")
    ap.add_argument("--threads", type=int, default=0, help="CPU threads (0 = all)")
    ap.add_argument("--freeze-features", action="store_true", help="keep embedding + convolutions at their random init, train only the linear head")
    args = ap.parse_args()
    common.set_seed(args.seed)
    tag = f"{args.size}{'_frozen' if args.freeze_features else ''}_s{args.seed}"

    import os
    import torch
    import torch.nn as nn
    dev = args.device
    if dev == "dml":
        import torch_directml
        dev = torch_directml.device()
    elif dev == "cpu":
        torch.set_num_threads(args.threads or os.cpu_count() or 4)

    slugs = (common.path("data_dir") / "slugs.txt").read_text(encoding="utf-8").split()
    slug2idx = {s: i for i, s in enumerate(slugs)}
    pairs = [p for p in common.read_jsonl(common.path("data_dir") / "train_aug.jsonl") if p["slug"] in slug2idx]
    X = torch.tensor([encode(p["query"]) for p in pairs], dtype=torch.long)
    Y = torch.tensor([slug2idx[p["slug"]] for p in pairs], dtype=torch.long)

    # train / validation split — validation is ONLY for early stopping (deciding when this size has
    # reached its best); the honest number comes from the separate clean held-out (the test set).
    # Seeded so every size uses the identical split (so the scaling curve compares size, not luck).
    perm0 = torch.randperm(len(pairs), generator=torch.Generator().manual_seed(42))
    n_val = max(args.batch, int(args.val_frac * len(pairs)))
    val_i, tr_i = perm0[:n_val], perm0[n_val:]
    Xtr, Ytr, Xval, Yval = X[tr_i], Y[tr_i], X[val_i], Y[val_i]
    print(f"{len(tr_i)} train / {len(val_i)} val, {len(slugs)} classes, size={args.size}", flush=True)

    model = build_model(args.size, len(slugs)).to(dev)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"params: {n_params/1e6:.1f}M", flush=True)

    # torch's AdamW (both foreach AND single-tensor paths) uses aten::lerp, which DirectML does NOT support
    # (microsoft/DirectML#604) -> it falls back to CPU EVERY step: a GPU<->CPU round-trip that pins the CPU
    # at 100% while the GPU idles at ~50%, and makes a sharp on/off current pattern. This lerp-free AdamW is
    # algebraically identical (mul_/add_ instead of lerp_) and keeps the WHOLE step on the GPU — verified by
    # scripts/test_optimizer_dml.py (NONE fallback). No-op difference on CPU.
    class AdamWNoLerp(torch.optim.Optimizer):
        def __init__(self, params, lr, betas=(0.9, 0.999), eps=1e-8, weight_decay=0.0):
            super().__init__(params, dict(lr=lr, betas=betas, eps=eps, weight_decay=weight_decay))

        @torch.no_grad()
        def step(self, closure=None):
            for grp in self.param_groups:
                b1, b2 = grp["betas"]
                for p in grp["params"]:
                    if p.grad is None:
                        continue
                    st = self.state[p]
                    if not st:
                        st["step"] = 0
                        st["exp_avg"] = torch.zeros_like(p)
                        st["exp_avg_sq"] = torch.zeros_like(p)
                    st["step"] += 1
                    p.mul_(1 - grp["lr"] * grp["weight_decay"])          # decoupled weight decay
                    m_, v_ = st["exp_avg"], st["exp_avg_sq"]
                    m_.mul_(b1).add_(p.grad, alpha=1 - b1)               # EMA (no lerp)
                    v_.mul_(b2).addcmul_(p.grad, p.grad, value=1 - b2)
                    bc1 = 1 - b1 ** st["step"]
                    bc2 = 1 - b2 ** st["step"]
                    denom = (v_.sqrt() / (bc2 ** 0.5)).add_(grp["eps"])
                    p.addcdiv_(m_, denom, value=-grp["lr"] / bc1)

    net = model                                                   # what the training loop runs on its inputs
    if args.freeze_features:                                      # features never change: compute them once
        for n, p in model.named_parameters():
            p.requires_grad_(n.startswith("head."))
        model.eval()
        with torch.no_grad():
            Xtr, Xval = (torch.cat([model.features(x[i:i + 256].to(dev)).cpu() for i in range(0, len(x), 256)])
                         for x in (Xtr, Xval))
        net = lambda f: model.head(model.drop(f))
    params = [p for p in model.parameters() if p.requires_grad]
    opt = (torch.optim.AdamW(params, lr=args.lr, weight_decay=0.01)
           if args.opt == "adamw" else AdamWNoLerp(params, lr=args.lr, weight_decay=0.01))
    steps = math.ceil(len(tr_i) / args.batch) * args.epochs
    warm = int(0.05 * steps)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, s / max(1, warm)) * max(0.0, (steps - s) / max(1, steps - warm)))
    lossf = nn.CrossEntropyLoss()

    def val_hit10():
        # early-stop on the RANKING metric we actually care about (val HIT@10), NOT cross-entropy:
        # CE rises as the model gets overconfident even while ranking keeps improving.
        model.eval()
        hit = n = 0
        with torch.no_grad():
            for i in range(0, len(val_i), args.batch):
                xb, yb = Xval[i:i + args.batch].to(dev), Yval[i:i + args.batch]
                top = net(xb).topk(10, dim=1).indices.to("cpu")     # [B,10]
                hit += (top == yb.unsqueeze(1)).any(dim=1).sum().item(); n += len(yb)
        model.train()
        return hit / max(1, n)

    t0 = time.time()
    gen = torch.Generator().manual_seed(args.seed)
    curve = []
    best_val, best_state, best_ep, since = -1.0, None, 0, 0
    for ep in range(args.epochs):
        model.train()
        perm = torch.randperm(len(tr_i), generator=gen)
        for i in range(0, len(tr_i), args.batch):
            idx = perm[i:i + args.batch]
            xb, yb = Xtr[idx].to(dev), Ytr[idx].to(dev)
            loss = lossf(net(xb), yb)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)   # stability (stops divergence)
            opt.step(); sched.step()
        vh = val_hit10(); curve.append(round(vh, 4))
        improved = vh > best_val + args.min_delta
        if improved:                                              # always track the best (maximize)
            best_val, best_ep = vh, ep + 1
            best_state = {k: v.detach().to("cpu").clone() for k, v in model.state_dict().items()}
        if (ep + 1) <= args.min_epochs:                           # grace: no stopping, no patience accrual
            since = 0
        elif improved:
            since = 0
        else:
            since += 1
        if (ep + 1) % 5 == 0 or ep == 0:
            print(f"  epoch {ep+1} val_hit@10={vh:.3f} (best {best_val:.3f}@{best_ep}, patience {since}/{args.patience}, {time.time()-t0:.0f}s)", flush=True)
        if args.patience and since >= args.patience:
            print(f"  EARLY STOP @ epoch {ep+1} — best val_hit@10 {best_val:.3f} @ epoch {best_ep}", flush=True)
            break
    if best_state is not None:                                    # restore the best (not the last) weights
        model.load_state_dict({k: v.to(dev) for k, v in best_state.items()})
    print(f"restored best: epoch {best_ep}, val_hit@10 {best_val:.3f} ({time.time()-t0:.0f}s)", flush=True)

    # --- inference on held-out (single) + multigold (multi) ---
    model.eval()
    out = common.path("data_dir") / f"preds_char_{tag}.jsonl"
    items = [("single", p) for p in common.read_jsonl(common.path("data_dir") / "heldout.jsonl")]
    mg = common.path("data_dir") / "multigold.jsonl"
    if mg.exists():
        items += [("multi", p) for p in common.read_jsonl(mg)]

    def rank(query):
        with torch.no_grad():
            x = torch.tensor([encode(query)], dtype=torch.long).to(dev)
            top = model(x)[0].topk(args.topk).indices.tolist()
        return [slugs[i] for i in top]

    recs = []
    for kind, p in items:
        if kind == "single":
            gold = p["gold"] if "gold" in p else [p["slug"]]
            recs.append({"query": p["query"], "kind": p["kind"], "gold": gold,
                         "source": p.get("source"), "ranked": rank(p["query"])})
        else:
            recs.append({"query": p["query"], "kind": "multi", "gold": p["slugs"], "ranked": rank(p["query"])})
    common.write_jsonl(out, recs)
    print(f"-> {out} ({len(recs)} preds, {n_params/1e6:.1f}M params, {(time.time()-t0)/60:.1f} min)", flush=True)
    meta = {"size": args.size, "seed": args.seed, "params": n_params,
            "trained_params": sum(p.numel() for p in params), "frozen_features": args.freeze_features, "epochs": args.epochs, "epochs_run": len(curve),
            "patience": args.patience, "lr": args.lr, "batch": args.batch, "device": str(args.device), "torch": torch.__version__,
            "best_epoch": best_ep, "best_val_hit@10": round(best_val, 4), "minutes": round((time.time()-t0)/60, 1), "val_hit@10_curve": curve}
    (common.path("results_dir") / f"char_train_{tag}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

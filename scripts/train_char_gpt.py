"""Arm D-v2 — tiny FROM-SCRATCH char-level GPT router (a mini-DSI), Emil's idea + the audit.

Same task as the Qwen router (generate the note slug for a query), but:
  * char-level, vocab ~42 (a-z 0-9 - space + specials) -> NO 152k-vocab loss, zero DirectML OOM,
    CPU-trainable (nanoGPT-style). Validates the byte-level instinct (cf. Meta BLT 2024).
  * from-scratch, optionally PRE-TRAINED self-supervised on the corpus text (next-char LM) before
    the routing fine-tune (NeuralDB / DAPT idea) — the lever that might unlock associative recall
    without any big external model.

Inference = exact constrained ranking (score every valid slug's chars by likelihood, top-k),
same protocol as the Qwen router -> invalid-slug rate 0, directly comparable.

Usage:
  # v2: pretrain on corpus text, then route
  python scripts/train_char_gpt.py --size 5M --device dml --pretrain --epochs 30
  # v1-ish baseline: no pretraining
  python scripts/train_char_gpt.py --size 5M --device dml --epochs 30
Then: python scripts/eval.py --preds data/preds_chargpt_<tag>.jsonl --arm D --label chargpt_<tag> --out results/eval_chargpt_<tag>.json
"""
import argparse
import json
import math
import time
import unicodedata
from pathlib import Path

import common

# --- char vocab -------------------------------------------------------------------------------
SPECIALS = ["<pad>", "<bos>", "<sep>", "<eos>"]
ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789- "   # slug chars (a-z0-9-) + space (queries)
STOI = {c: i for i, c in enumerate(SPECIALS + list(ALPHABET))}
PAD, BOS, SEP, EOS = 0, 1, 2, 3
VOCAB = len(STOI)
BLOCK = 256   # max sequence; query is capped so that BOS + query + SEP + longest-slug + EOS <= BLOCK

SIZES = {
    "2M":  dict(d=256, layers=3, heads=4, ff=1024),
    "5M":  dict(d=320, layers=5, heads=5, ff=1280),
    "15M": dict(d=448, layers=6, heads=7, ff=1792),
}


def _clean(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()
    return s


def q_ids(q):
    out = []
    prev_sp = False
    for c in _clean(q):
        if "a" <= c <= "z" or "0" <= c <= "9":
            out.append(STOI[c]); prev_sp = False
        elif not prev_sp:
            out.append(STOI[" "]); prev_sp = True
    return out


def slug_ids(s):
    return [STOI[c] for c in s if c in STOI]   # slugs are already a-z0-9-


def build_model(size, device):
    import torch
    import torch.nn as nn
    cfg = SIZES[size]
    d = cfg["d"]

    class TinyGPT(nn.Module):
        def __init__(self):
            super().__init__()
            self.tok = nn.Embedding(VOCAB, d)
            self.pos = nn.Parameter(torch.zeros(1, BLOCK, d))
            layer = nn.TransformerEncoderLayer(d, cfg["heads"], cfg["ff"], dropout=0.1,
                                               batch_first=True, norm_first=True, activation="gelu")
            self.blocks = nn.TransformerEncoder(layer, cfg["layers"])
            self.ln = nn.LayerNorm(d)
            self.head = nn.Linear(d, VOCAB, bias=False)
            self.apply(self._init)               # GPT-style init BEFORE tying
            nn.init.normal_(self.pos, std=0.02)
            self.head.weight = self.tok.weight   # tie (default nn.Embedding std=1 would blow up logits)

        @staticmethod
        def _init(m):
            if isinstance(m, nn.Linear):
                nn.init.normal_(m.weight, mean=0.0, std=0.02)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)
            elif isinstance(m, nn.Embedding):
                nn.init.normal_(m.weight, mean=0.0, std=0.02)

        def forward(self, ids):
            L = ids.size(1)
            # bool causal mask (True = disallowed) — dtype-agnostic; a float -inf mask defaults to
            # float64 and DirectML rejects the dtype mismatch vs the float32 query (CPU auto-casts).
            causal = torch.triu(torch.ones(L, L, dtype=torch.bool, device=ids.device), diagonal=1)
            h = self.tok(ids) + self.pos[:, :L]
            h = self.blocks(h, mask=causal)
            return self.head(self.ln(h))

    return TinyGPT().to(device)


# --- exact slug ranking (char-level likelihood, batched) ------------------------------------
def rank_slugs(model, device, query, slug_seqs, slugs, qcap, k=10, batch=256):
    import torch
    qi = [BOS] + q_ids(query)[:qcap] + [SEP]
    P = len(qi)
    scores = {}
    for i in range(0, len(slugs), batch):
        chunk = slugs[i:i + batch]
        seqs = [qi + slug_seqs[s] for s in chunk]           # slug_seqs includes trailing EOS
        maxlen = max(len(s) for s in seqs)
        ids = torch.full((len(chunk), maxlen), PAD, dtype=torch.long)
        for r, s in enumerate(seqs):
            ids[r, : len(s)] = torch.tensor(s)
        with torch.no_grad():
            logits = model(ids.to(device))                  # [B, L, V]
            lse = torch.logsumexp(logits.float(), dim=-1)   # [B, L]
            for r, s in enumerate(chunk):
                tgt = slug_seqs[s]
                idx = torch.arange(P - 1, P - 1 + len(tgt), device=logits.device)
                toks = torch.tensor(tgt, device=logits.device)
                lp = (logits[r, idx, toks].float() - lse[r, idx]).sum().item()
                scores[s] = lp / len(tgt)
    return [s for s, _ in sorted(scores.items(), key=lambda x: -x[1])[:k]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", default="5M", choices=list(SIZES.keys()))
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--pretrain", action="store_true", help="self-supervised next-char LM on the corpus text first")
    ap.add_argument("--pretrain-epochs", type=int, default=15)
    ap.add_argument("--epochs", type=int, default=30, help="routing fine-tune epochs")
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--topk", type=int, default=10)
    args = ap.parse_args()
    common.set_seed()

    import os
    import torch
    import torch.nn as nn
    dev = args.device
    if dev == "dml":
        import torch_directml
        dev = torch_directml.device()
    elif dev == "cpu":
        torch.set_num_threads(os.cpu_count() or 4)

    slugs = (common.path("data_dir") / "slugs.txt").read_text(encoding="utf-8").split()
    slug_seqs = {s: slug_ids(s) + [EOS] for s in slugs}
    # cap query length: room for the longest slug, but also <=144 (held-out p95 is ~119 chars) to
    # keep the O(L^2) attention cheap on DirectML — most queries are well under this.
    qcap = min(BLOCK - max(len(v) for v in slug_seqs.values()) - 2, 144)
    model = build_model(args.size, dev)
    n_params = sum(p.numel() for p in model.parameters())
    tag = f"{args.size}{'_pre' if args.pretrain else ''}"
    print(f"chargpt {tag}: {n_params/1e6:.1f}M params, vocab={VOCAB}", flush=True)

    def run_lm(seqs, epochs, lr, label):
        """Generic next-token training over a list of id-sequences (loss on labels != -100)."""
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
        steps = math.ceil(len(seqs) / args.batch) * epochs
        sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: max(0.02, 1 - s / max(1, steps)))
        gen = torch.Generator().manual_seed(42)
        model.train()
        t0 = time.time()
        for ep in range(epochs):
            perm = torch.randperm(len(seqs), generator=gen)
            tot = 0.0
            for i in range(0, len(seqs), args.batch):
                bt = [seqs[j] for j in perm[i:i + args.batch].tolist()]
                maxlen = max(len(x[0]) for x in bt)
                ids = torch.full((len(bt), maxlen), PAD, dtype=torch.long)
                lab = torch.full((len(bt), maxlen), -100, dtype=torch.long)
                for r, (s, y) in enumerate(bt):
                    ids[r, : len(s)] = torch.tensor(s); lab[r, : len(y)] = torch.tensor(y)
                ids, lab = ids.to(dev), lab.to(dev)
                logits = model(ids)
                loss = nn.functional.cross_entropy(
                    logits[:, :-1].reshape(-1, VOCAB), lab[:, 1:].reshape(-1), ignore_index=-100)
                opt.zero_grad(); loss.backward(); opt.step(); sched.step()
                tot += loss.item()
            if (ep + 1) % 5 == 0 or ep == 0:
                print(f"  [{label}] epoch {ep+1}/{epochs} loss={tot/math.ceil(len(seqs)/args.batch):.3f} ({time.time()-t0:.0f}s)", flush=True)

    # --- Stage A: self-supervised next-char LM on the corpus text -----------------------------
    if args.pretrain:
        notes = common.load_vault()
        chunks = []
        for s, n in notes.items():
            text = f"{n['title']}. {n['summary']}. {n.get('body','')}"
            ids = [BOS] + [STOI[c] for c in _clean(text) if c in STOI]
            for a in range(0, len(ids), BLOCK):
                seg = ids[a:a + BLOCK]
                if len(seg) >= 16:
                    chunks.append((seg, seg))       # next-char: label == input (shifted in loss)
        print(f"pretrain: {len(chunks)} text chunks from {len(notes)} notes", flush=True)
        run_lm(chunks, args.pretrain_epochs, args.lr, "pretrain")

    # --- Stage B: routing fine-tune (query <sep> slug <eos>), loss on slug+eos only ------------
    pairs = [p for p in common.read_jsonl(common.path("data_dir") / "train_aug.jsonl") if p["slug"] in slug_seqs]
    ft = []
    for p in pairs:
        qi = [BOS] + q_ids(p["query"])[:qcap] + [SEP]
        seq = qi + slug_seqs[p["slug"]]
        lab = [-100] * len(qi) + slug_seqs[p["slug"]]
        ft.append((seq, lab))
    print(f"finetune: {len(ft)} query->slug pairs", flush=True)
    run_lm(ft, args.epochs, args.lr, "route")

    # --- inference: exact char-likelihood ranking over all 672 slugs --------------------------
    model.eval()
    out = common.path("data_dir") / f"preds_chargpt_{tag}.jsonl"
    items = [("single", p) for p in common.read_jsonl(common.path("data_dir") / "heldout.jsonl")]
    mg = common.path("data_dir") / "multigold.jsonl"
    if mg.exists():
        items += [("multi", p) for p in common.read_jsonl(mg)]
    recs = []
    for kind, p in items:
        ranked = rank_slugs(model, dev, p["query"], slug_seqs, slugs, qcap, k=args.topk)
        if kind == "single":
            gold = p["gold"] if "gold" in p else [p["slug"]]
            recs.append({"query": p["query"], "kind": p["kind"], "gold": gold,
                         "source": p.get("source"), "ranked": ranked})
        else:
            recs.append({"query": p["query"], "kind": "multi", "gold": p["slugs"], "ranked": ranked})
    common.write_jsonl(out, recs)
    print(f"-> {out} ({len(recs)} preds, {tag}, {n_params/1e6:.1f}M)", flush=True)
    print(f"Now: python scripts/eval.py --preds {out} --arm D --label chargpt_{tag} --out results/eval_chargpt_{tag}.json", flush=True)


if __name__ == "__main__":
    main()

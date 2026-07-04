"""Measured wall-clock latency per query, ALL arms on the SAME hardware (CPU) — apples-to-apples.

Pairs with estimate_cost.py (FLOPs/query). FLOPs is the hardware-independent cost unit; this adds a
concrete "ms/query on a laptop CPU" so the deployable arms (baseline, char-CNN) have a real number,
and the router's cost is felt in wall-clock too.

The router is so compute-heavy (O(672) forwards/query) that timing the full 672-slug scoring on CPU
would take minutes-to-hours per query — so we time a bounded batch of K slugs and extrapolate ×(672/K)
(linear: the per-slug forward cost is constant). Baseline + char-CNN are timed in full (they're fast).
Latency is architecture-bound, so the char-CNN and router base models are timed with as-loaded weights
(char-CNN random-init; routers = base model, LoRA adds <1% and is omitted).

Usage: .venv-dml/Scripts/python scripts/bench_latency.py            # default small samples
       .venv-dml/Scripts/python scripts/bench_latency.py --nq 20 --routers 0.5B,1.5B,3B --k 8
"""
import argparse
import json
import time
from pathlib import Path
from statistics import median

import common
from router_common import format_prompt, format_target

ROOT = Path(__file__).resolve().parent.parent
DATA = common.path("data_dir")
CHAR_SIZES = ["0.5M", "2M", "8M", "16M"]


def _perc(times_ms):
    times_ms = sorted(times_ms)
    return {"median_ms": round(median(times_ms), 2),
            "min_ms": round(times_ms[0], 2), "max_ms": round(times_ms[-1], 2), "n": len(times_ms)}


def bench_A(queries):
    """Arm A — e5-small dense + BM25, on CPU. Index build (encode 672 notes) is offline, NOT timed."""
    import numpy as np
    import re
    from sentence_transformers import SentenceTransformer
    from rank_bm25 import BM25Okapi
    BC = json.loads((ROOT / "configs" / "experiment.json").read_text())["baseline"]
    notes = list(common.read_jsonl(DATA / "notes_corpus.jsonl")) if (DATA / "notes_corpus.jsonl").exists() else None
    # docs = note texts in slug order (same as baseline_embed)
    slugs = (DATA / "slugs.txt").read_text(encoding="utf-8").split()
    docmap = {}
    for p in (ROOT / "corpus" / "vault").glob("*.md"):
        docmap[p.stem] = p.read_text(encoding="utf-8")
    docs = [docmap.get(s, s) for s in slugs]
    tok = lambda s: re.findall(r"\w+", s.lower(), re.UNICODE)
    model = SentenceTransformer("intfloat/multilingual-e5-small", device="cpu")
    bm25 = BM25Okapi([tok(d) for d in docs])
    doc_emb = model.encode([BC["passage_prefix"] + d for d in docs], normalize_embeddings=True,
                           convert_to_numpy=True)   # OFFLINE index build (not timed)
    times = []
    for q in queries:
        t0 = time.perf_counter()
        qe = model.encode([BC["query_prefix"] + q], normalize_embeddings=True, convert_to_numpy=True)[0]
        dense = doc_emb @ qe
        bm = np.asarray(bm25.get_scores(tok(q)), dtype=np.float64)
        def mm(x):
            lo, hi = x.min(), x.max()
            return (x - lo) / (hi - lo) if hi > lo else np.zeros_like(x)
        fused = BC.get("dense_weight", 0.7) * mm(dense) + (1 - BC.get("dense_weight", 0.7)) * mm(bm)
        _ = fused.argsort()[::-1][:10]
        times.append((time.perf_counter() - t0) * 1000)
    return _perc(times)


def bench_D(queries):
    """Arm D — char-CNN forward on CPU, per size (random-init: latency is architecture-only)."""
    import torch
    from train_char_router import build_model, encode
    slugs = (DATA / "slugs.txt").read_text(encoding="utf-8").split()
    torch.set_num_threads(__import__("os").cpu_count() or 4)
    out = {}
    for size in CHAR_SIZES:
        model = build_model(size, len(slugs)).eval()
        with torch.no_grad():
            _ = model(torch.tensor([encode(queries[0])], dtype=torch.long))  # warmup
        times = []
        for q in queries:
            x = torch.tensor([encode(q)], dtype=torch.long)
            t0 = time.perf_counter()
            with torch.no_grad():
                _ = model(x)[0].topk(10).indices.tolist()
            times.append((time.perf_counter() - t0) * 1000)
        out[f"char-CNN {size}"] = _perc(times)
        del model
    return out


def bench_B(queries, sizes, K, nq):
    """Arm B — router likelihood scoring on CPU. Time a batch of K slugs, extrapolate x(672/K)."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    slugs = (DATA / "slugs.txt").read_text(encoding="utf-8").split()
    NS = len(slugs)
    torch.set_num_threads(__import__("os").cpu_count() or 4)
    base_of = {"0.5B": "Qwen/Qwen2.5-0.5B", "1.5B": "Qwen/Qwen2.5-1.5B", "3B": "Qwen/Qwen2.5-3B"}
    out = {}
    tok = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-0.5B")
    eos = tok.eos_token_id
    pad = tok.pad_token_id or eos
    slug_seqs = [tok.encode(format_target(s), add_special_tokens=False) + [eos] for s in slugs[:K]]
    for size in sizes:
        print(f"  [bench_B] loading {base_of[size]} on CPU (fp32)...", flush=True)
        model = AutoModelForCausalLM.from_pretrained(base_of[size], torch_dtype=torch.float32).eval()
        per_query = []
        for q in queries[:nq]:
            pids = tok.encode(format_prompt(q), add_special_tokens=False)
            seqs = [pids + s for s in slug_seqs]
            maxlen = max(len(s) for s in seqs)
            ii = torch.full((K, maxlen), pad, dtype=torch.long)
            am = torch.zeros((K, maxlen), dtype=torch.long)
            for r, s in enumerate(seqs):
                ii[r, :len(s)] = torch.tensor(s); am[r, :len(s)] = 1
            with torch.no_grad():
                _ = model(input_ids=ii, attention_mask=am).logits    # warmup this query's shape
            t0 = time.perf_counter()
            with torch.no_grad():
                _ = model(input_ids=ii, attention_mask=am).logits
            t_k = (time.perf_counter() - t0) * 1000                  # ms for K slugs
            per_query.append(t_k * (NS / K))                         # extrapolate to all NS slugs
        out[f"router {size} (extrap. from {K} slugs)"] = _perc(per_query)
        del model
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nq", type=int, default=20, help="queries sampled for A/D")
    ap.add_argument("--routers", default="0.5B,1.5B,3B")
    ap.add_argument("--k", type=int, default=8, help="slugs scored per router query (extrapolated to 672)")
    ap.add_argument("--router-nq", type=int, default=4, help="queries sampled for the router (each is slow)")
    args = ap.parse_args()
    common.set_seed()

    heldout = list(common.read_jsonl(DATA / "heldout.jsonl"))
    queries = [r["query"] for r in heldout][:max(args.nq, args.router_nq)]

    res = {"hardware": "CPU (same for all arms)", "notes": "index build / training excluded (offline); "
           "router extrapolated from a K-slug batch; char-CNN random-init (latency=architecture)."}
    print("=== Arm A (e5+BM25) on CPU ===", flush=True)
    res["A — embedding (e5+BM25)"] = bench_A(queries[:args.nq])
    print(f"  {res['A — embedding (e5+BM25)']}", flush=True)

    print("=== Arm D (char-CNN) on CPU ===", flush=True)
    res.update(bench_D(queries[:args.nq]))
    for k in [x for x in res if x.startswith("char-CNN")]:
        print(f"  {k}: {res[k]}", flush=True)

    print("=== Arm B (router) on CPU — bounded + extrapolated ===", flush=True)
    res.update(bench_B(queries, args.routers.split(","), args.k, args.router_nq))
    for k in [x for x in res if x.startswith("router")]:
        print(f"  {k}: {res[k]}", flush=True)

    (ROOT / "results" / "latency_cpu.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("\n-> results/latency_cpu.json", flush=True)


if __name__ == "__main__":
    main()

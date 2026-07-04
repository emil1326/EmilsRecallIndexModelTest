"""Arm C — full analysis (going to the end of it). Reads the composed preds and reports:

  1. PURE composition vs the holistic baseline: cov@k for A(holistic), C×A, C×B — does decomposition
     alone beat running the whole query straight through a retriever?
  2. COMPLEMENTARY fusion (the experiment with upside): RRF-fuse the HOLISTIC baseline top-k WITH the
     decomposed-router union. The holistic baseline already wins (0.677); the live question is whether
     the decomposed signal adds anything ON TOP. This is where a real Arm-C win, if any, lives.
  3. CARDINALITY CEILING (retriever-independent): gold-set size vs #sub-queries — the structural reason
     decomposition dilutes (K sub-queries split the 10 output slots; clusters with >K members strain it).

Fusion params are FIXED A PRIORI (rrf_c=10, same as C×A/C×B) — NOT tuned on the 108-query test set.
Writes preds_comp_*.jsonl for eval.py to score with the shared metric.

Usage: python scripts/arm_c_analysis.py
"""
import json
from pathlib import Path
from statistics import mean

import common
from compose_c import union_rrf

DATA = common.path("data_dir")
RES = common.path("results_dir")
RRF_C = 10
KS = [1, 4, 6, 10]


def load_ranked(path):
    if not Path(path).exists():
        return None
    return {r["query"]: r for r in common.read_jsonl(path)}


def cov_at_k(gold, ranked, k):
    gs = set(gold)
    return sum(1 for s in ranked[:k] if s in gs) / len(gs) if gs else 0.0


def cov_row(preds, label):
    return label, {k: round(mean(cov_at_k(p["gold"], p["ranked"], k) for p in preds), 4) for k in KS}


def main():
    base = load_ranked(DATA / "preds_baseline.jsonl")
    base = {q: r for q, r in base.items() if r.get("kind") == "multi"}
    cxA = load_ranked(DATA / "preds_cxA_rrf.jsonl")
    cxB = load_ranked(DATA / "preds_cxB_1.5B.jsonl")
    N = len(base)
    if cxB is not None and len(cxB) < N:
        print(f"\n*** WARNING: C×B is PARTIAL ({len(cxB)}/{N}) — its rows below are on a small sample, "
              f"NOT reliable. Re-run when compose_c C×B finishes. ***\n")
    rows = []

    # 1. pure
    rows.append(cov_row(list(base.values()), "A — holistic baseline"))
    if cxA:
        rows.append(cov_row([cxA[q] for q in base if q in cxA], "C×A (decompose→e5+BM25→RRF)"))
    if cxB:
        rows.append(cov_row([cxB[q] for q in base if q in cxB], "C×B (decompose→router1.5B→RRF)"))

    # 2. complementary fusion: holistic baseline  ⊕  decomposed union (RRF, c fixed a priori)
    def complementary(other, name, out_name):
        fused = []
        for q, b in base.items():
            if q not in other:
                continue
            merged = union_rrf([b["ranked"], other[q]["ranked"]], k=10, c=RRF_C)
            fused.append({"query": q, "kind": "multi", "gold": b["gold"], "ranked": merged})
        common.write_jsonl(DATA / out_name, fused)
        rows.append(cov_row(fused, name))

    if cxA:
        complementary(cxA, "baseline ⊕ C×A (complementary RRF)", "preds_comp_base_cxA.jsonl")
    if cxB:
        complementary(cxB, "baseline ⊕ C×B (complementary RRF)", "preds_comp_base_cxB.jsonl")

    # print table
    print(f"\n{'config':<38}" + "".join(f"cov@{k:<5}" for k in KS))
    print("-" * 72)
    for label, cov in rows:
        print(f"{label:<38}" + "".join(f"{cov[k]:<8.3f}" for k in KS))

    # 2b. SPLIT by whether the query is genuinely cross-topic — decomposition should only help when the
    # gold spans >1 cluster; splitting a single-topic cluster query is a mis-application (the fair test).
    man = json.loads((common.path("corpus_dir").parent / "manifest.json").read_text(encoding="utf-8"))
    slug_cluster = {s: n["cluster"] for s, n in man["notes"].items()}
    nclust = lambda g: len({slug_cluster.get(s) for s in g})
    for cross, name in [(False, "MONO-cluster (should NOT decompose)"), (True, "CROSS-cluster (decomp should help)")]:
        qs = [q for q, r in base.items() if (nclust(r["gold"]) >= 2) == cross]
        print(f"\n[{name}] n={len(qs)}")
        for label, dd in [("A holistic", base), ("C×A", cxA), ("C×B", cxB),
                          ("baseline⊕C×B", load_ranked(DATA / "preds_comp_base_cxB.jsonl"))]:
            if dd is None:
                continue
            sub = [dd[q] for q in qs if q in dd]
            if sub:
                print(f"    {label:<14} " + "  ".join(f"cov@{k}={mean(cov_at_k(p['gold'], p['ranked'], k) for p in sub):.3f}" for k in KS))

    # 3. cardinality ceiling (retriever-independent)
    dec = list(common.read_jsonl(DATA / "decomposed.jsonl"))
    gsz = [len(d["gold"]) for d in dec]
    nsub = [len(d["subqueries"]) for d in dec]
    strained = sum(1 for d in dec if len(d["gold"]) > len(d["subqueries"]))
    print(f"\ncardinality ceiling (retriever-independent):")
    print(f"  gold-set size: mean {mean(gsz):.2f}, max {max(gsz)} | #sub-queries: mean {mean(nsub):.2f}, max {max(nsub)}")
    print(f"  queries where |gold| > #sub-queries (slot-strained): {strained}/{len(dec)} "
          f"({strained/len(dec)*100:.0f}%) — decomposition splits 10 slots across fewer sub-queries than gold members")

    out = {"rows": {label: cov for label, cov in rows},
           "cardinality": {"gold_mean": round(mean(gsz), 2), "gold_max": max(gsz),
                           "nsub_mean": round(mean(nsub), 2), "strained_frac": round(strained / len(dec), 3)},
           "fusion": {"rrf_c": RRF_C, "note": "params fixed a priori, not tuned on test set"}}
    (RES / "arm_c_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n-> results/arm_c_analysis.json ; complementary preds written for eval.py")


if __name__ == "__main__":
    main()

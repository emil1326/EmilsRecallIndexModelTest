# H2 — router scaling 0.5B → 1.5B → 3B (associative plateau vs symptom climb)

Paired bootstrap (per-query B−A hit@k diffs, 2000 resamples, seed 42). "significant" = 95% CI clear of 0.

## Point estimates (held-out test), router by size

| kind    | metric  | 0.5B  | 1.5B  | 3B    | baseline (e5+bm25) |
|---------|---------|-------|-------|-------|--------------------|
| assoc   | hit@1   | 0.245 | 0.499 | 0.515 | 0.275              |
| assoc   | hit@10  | 0.640 | 0.877 | 0.893 | 0.579              |
| assoc   | mrr     | 0.360 | 0.617 | 0.647 | 0.374              |
| symptom | hit@1   | 0.178 | 0.364 | 0.456 | 0.401              |
| symptom | hit@10  | 0.593 | 0.794 | 0.883 | 0.669              |
| symptom | mrr     | 0.296 | 0.506 | 0.602 | 0.492              |
| single  | hit@10  | 0.610 | 0.824 | 0.886 | 0.636              |
| multi   | cov@10  | 0.493 | 0.579 | 0.590 | 0.677              |
| multi   | hit@1_any| 0.574| 0.648 | 0.722 | 0.796              |

For reference, decomposition in front of the baseline (C×A+RRF) reaches 0.598 multi cov@10.

## Paired bootstrap verdicts

### H1 holds at 3B (router 3B − embedding baseline)
- assoc hit@10:  **+0.315**  CI[+0.261, +0.371]  n=375  — SIGNIFICANT
- assoc hit@1:   **+0.240**  CI[+0.176, +0.307]  n=375  — SIGNIFICANT
- symptom hit@10:**+0.213**  CI[+0.169, +0.258]  n=656  — SIGNIFICANT
- symptom hit@1: **+0.055**  CI[+0.003, +0.105]  n=656  — SIGNIFICANT

### H2 plateau test — 3B − 1.5B (is more scale worth it?)
- assoc hit@10:  **+0.016**  CI[−0.019, +0.051]  n=375  — **n.s. (PLATEAU)**
- assoc hit@1:   **+0.016**  CI[−0.037, +0.075]  n=375  — **n.s. (PLATEAU)**
- symptom hit@10:**+0.088**  CI[+0.058, +0.119]  n=656  — SIGNIFICANT (still climbing)
- symptom hit@1: **+0.092**  CI[+0.050, +0.133]  n=656  — SIGNIFICANT (still climbing)

### Contrast — 1.5B − 0.5B (the earlier jump was big for both)
- assoc hit@10:  +0.237  CI[+0.184, +0.293]  — SIGNIFICANT
- symptom hit@10:+0.201  CI[+0.162, +0.241]  — SIGNIFICANT

## Reading
Two superficially-similar two-hop query types respond to scale **oppositely**:
- **Associative (structural two-hop)**: scales 0.5B→1.5B (+0.24, sig) then **saturates** 1.5B→3B
  (+0.016, n.s.). The routing formulation's associative advantage is captured by a mid-size model
  — a *formulation* win, not a *capacity* win. Extra params past ~1.5B buy nothing here.
- **Symptom (semantic two-hop)**: scales 0.5B→1.5B (+0.20, sig) AND keeps scaling 1.5B→3B
  (+0.088, sig). This one leans on pretrained semantic/world knowledge — a *capacity* win that
  keeps paying off with scale.

Multi-answer coverage@10 also plateaus (0.579→0.590) and stays under the embedding baseline
(0.677), and just under C×A+RRF (0.598): the router remains a single-best ranker, weak at union recall, at every size.

(HIT@10 on associative sits near 0.89 — some flattening is a ceiling effect, but HIT@1 has ample
headroom at 0.515 and *also* shows +0.016 n.s., so the plateau is genuine, not just ceiling.)

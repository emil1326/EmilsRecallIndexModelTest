# Generative-Retrieval Memory Router vs. Embedding Retrieval on a Small, Linked, Franglais Personal-Memory Corpus

*An honest, reproducible head-to-head. A negative result is a valid result; the numbers decide.*

> Status: Arm A (baseline), Arm B generative router at **0.5B, 1.5B and 3B**, Arm C (C×A), and Arm D
> (from-scratch char-CNN) are run and scored on the same clean held-out. The 3B point completes the scaling
> curve: the sharp 0.5B→1.5B associative climb **flattens** (no significant gain 1.5B→3B), while *symptom*
> recall keeps rising with size — a clean dissociation (§5.2/§7). Arms A, B and C are final.
>
> **Correction, 14 December 2026 — Arm D.** The char-CNN results of July (abstract, §5.4, §5.5, §7, §12) do not
> describe a *trained* CNN. The max-pooling operation has a faulty gradient on DirectML, so in every run made on
> the GPU the embedding and the convolutions stayed at their random initial values and only the last, linear
> layer learned. The scores are real, but they belong to **random convolutional features with a trained linear
> head**. When the whole network is trained, on CPU, none of the five runs finished so far differs
> significantly from the baseline on associative recall. Where the text below says that a CNN trained from
> scratch beats the baseline, read it with this correction. Both variants are being rerun with several seeds
> and these sections will be rewritten. Arm B does not use this operation, and its gradients on DirectML match
> the CPU ones in a check on a small model of the same architecture.

## Abstract

We test whether a small LLM fine-tuned as a **generative retriever** (a Differentiable
Search Index, DSI — the model generates the note *slug* directly from a query) beats a
strong **embedding-retrieval** baseline (`multilingual-e5-small` + BM25) on a small
(~680-note), densely-linked, *franglais* personal-memory corpus — **especially on
associative ("two-hop") and multi-answer queries**, the documented weak spots of
embedding retrieval. We also test whether recall **plateaus** with base-model size on a
corpus this small (H2), and whether **query decomposition** composed in front of either
retriever lifts multi-answer coverage (Arm C). All metric code is shared across arms; the
held-out set has no train or augmentation leakage; the generative router can only emit
valid slugs. The synthetic corpus is shareable and committed. **Finding:** the result is size-dependent
and it turns on the associative case. At **0.5B** the router loses overall (symptom and
multi-answer) and only ties on associative. At **1.5B** it **decisively beats the baseline
on associative two-hop recall** — paired HIT@1 +0.224 and HIT@10 +0.299 (both 95 % CIs clear
of zero) — and wins symptom HIT@10, ties symptom HIT@1, while still losing multi-answer
coverage (0.579 vs 0.677). So **H1 is partially supported** (associative yes, multi-answer no).
On H2 the completed 0.5B→1.5B→3B curve shows a **dissociation**: the associative advantage climbs
sharply to 1.5B (HIT@10 0.640→0.877) then **flattens — 3B adds no significant gain** (paired HIT@1
+0.016, 95 % CI [−0.037, +0.075]; HIT@10 +0.016, CI [−0.019, +0.051]), whereas *symptom* recall keeps
rising with scale (HIT@1 +0.092, CI [+0.050, +0.133]). The two two-hop tasks respond to size
oppositely. The router still clears neither absolute bar. Query
decomposition (Arm C) *lowered* coverage. The comparison is deliberately asymmetric — the router
was fine-tuned on the corpus's link graph, the baseline is zero-shot on it — so the associative
win means a router that *learned* the associations generalizes to novel second-hop phrasings that
cosine similarity cannot bridge. **A striking control (Arm D):** a **tiny from-scratch character-level
CNN with *no* pretraining** also beats the baseline on associative recall. The margin is narrow at 1.3M
parameters (HIT@10 0.643 vs 0.579, paired +0.064, 95 % CI [+0.003, +0.120]) and clear at 10.1M (0.723,
+0.144 [+0.085, +0.200]), from one training run per size. So much of the associative advantage comes from the
**routing formulation** (learning the link graph), not pretrained semantics; *symptom* (vocabulary-gap)
recall stays far below the baseline without pretraining. **On cost,** for associative queries the char-CNN
is both better and cheaper than the baseline — ~25× fewer FLOPs and ~8× lower latency (2 ms/query on CPU)
at 1.3M parameters — while the 0.5–3B router pays a
**~3,000–6,000× compute premium** (it does O(N) forward passes per query) for its top-end recall (§5.5).
This points to a fully local, laptop-CPU deployment (§12).

## 1. Hypotheses

- **H1** — A LoRA-fine-tuned generative router beats the embedding baseline, **especially
  on (a) associative/two-hop and (b) multi-answer queries**, by recall@k, MRR, and
  **coverage@k**.
- **H2** — Recall **plateaus** beyond some base-model size for a corpus this small; bigger
  ≠ proportionally better.

## 2. The bar (north-star)

Beyond beating the baseline, the target is the most precise personal-memory retrieval
achievable: on **every** subset, **HIT@1 > 0.80** and **HIT@10 / coverage@10 > 0.999**.
We report the **distance to this bar** for each arm × size × subset, and whether *any*
configuration clears it. The reference production system (real vault, not directly
comparable) sits at ≈0.76 HIT@1 / 0.96 HIT@10 single-answer and **coverage@10 ≈ 0.26–0.48**
multi-answer — so the interesting win, if any, is on **associative + multi-answer**, where
the embedding system is weak.

## 3. Method — four arms (compare *and* compose)

- **Arm A — baseline.** `intfloat/multilingual-e5-small` dense cosine (with the mandatory
  `query:` / `passage:` prefixes) fused with **BM25**; the dense/BM25 fusion weight is
  tuned on **train** pairs (never the held-out set). This is the bar to beat.
- **Arm B — generative router (DSI).** A small base model (Qwen2.5 **0.5B / 1.5B / 3B**)
  LoRA-fine-tuned (fp16) to emit the note slug given the query. At inference we **rank
  every valid slug by the model's length-normalised log-likelihood** of its token sequence
  — an exact, constrained ranking over the 672-slug vocabulary (no hallucinated ids;
  invalid-slug rate = 0 by construction).
- **Arm C — query decomposition ("separation model").** A small instruct model splits a
  multi-answer/multi-topic query into *K* single-target sub-queries (few-shot); each is
  retrieved via Arm A *or* Arm B and the results are **unioned** (round-robin by rank).
  Rationale: turn the weak regime (multi-answer coverage) into *K* instances of the strong
  regime (single-answer @1). We evaluate **A vs B vs C×A vs C×B**, and report the
  decomposer's own **topic-recall** (the unrecoverable-miss ceiling). This is an
  established lever (RAG-Fusion / multi-query / sub-question decomposition); the
  contribution is *measuring* it on personal-memory multi-answer against the bar.
- **Arm D — tiny from-scratch character-level CNN.** A control on the *other* extreme from Arm B: a
  small char-level CNN (Zhang-style, 28 symbols, 0.5–10M params, **no pretraining**) trained from
  scratch to classify a query's characters into one of the 672 note indices. It isolates whether the
  associative advantage is the **routing formulation** or the base model's **pretrained semantics**, and
  probes how small + local the whole thing can go (§5.4, §12).

## 4. Experimental setup

### 4.1 Corpus (synthetic, no real data)
~**672 notes**, **28 topic clusters**, *franglais* (French prose + English technical terms).
Each note: a ~6-word title, a ~24-word summary, a 2–4 sentence body, a `type`
∈ {lesson, reference, identity, feedback, user, journal}, and a `[[wikilink]]` list.
Generation combined **(i)** a short natural conversation with the vault's owner, distilled
into 12 opinionated, authentic seed notes, and **(ii)** a 28-agent **Sonnet** workflow that
expanded each cluster around those seeds. *(This deviates from the brief's "local LLM
generation" — justified because the corpus is 100% synthetic, so no real data leaves the
machine; the generation method does not bias the A/B/C comparison, since all arms score on
the same corpus; and the corpus + prompts are committed for reproducibility. See §10.)*

**Link graph (the associative signal).** Links are conceptual (problem→lesson→tool→decision,
concept→usage), generated per-cluster and validated to **resolve** (0 dangling). Cross-cluster
**bridge** edges connect thematically-adjacent clusters — these are inherently low surface-
similarity and carry the hardest associative signal. Measured: **4.38 links/note** avg,
max out-degree 6 (≤8), hubs up to in-degree 16, 0 isolated notes — matching the target
structure (`vault-stats.json`: 3.7 links/note, hubs to out-degree 8).

### 4.2 Train anchors (verbatim) vs. evaluation queries (generated)
Two things are deliberately kept separate so the evaluation measures real generalization:

- **Train anchors (verbatim, train-only).** `build_corpus.mjs --anchors-only` emits every
  `title→slug`, `summary→slug`, and **`assoc`** (`A.summary → B`) pair as **training** data:
  **4,284 anchors** (672 / 672 / 2,940). These are how the model *learns* the corpus + its link
  graph. **No verbatim text is ever held out for eval.**
- **Evaluation queries (generated, never verbatim).** The held-out set is generated by a 28-agent
  **Sonnet** workflow as queries that contain **zero note-verbatim text**, in two kinds:
  - **symptom** — a problem/symptom-vocabulary question for note *N* (gold = *N*), deliberately in
    *different* words than the title/summary (the cause↔symptom gap embedding cosine struggles with);
  - **assoc** — a genuine **independent second-hop** question: given *N* links *B*, a question someone
    facing *N*'s situation would ask whose answer is the *linked* note *B*, **without quoting** *N* or *B*
    (gold = *B*, source = *N*). At scoring the **source note A is excluded** from candidates, so we
    measure *reaching B*, not "ranking B above its own text."

A disjoint **20 %** of the generated queries is the held-out eval; the rest augment train. Counts:
**1,031 held-out** (656 symptom / 375 assoc), **4,345 train queries**, **8,629 total train**.
**Verified:** held-out query text never appears in train (leak = **0**); every slug is anchored in train.

### 4.3 Why this design matters
Two failure modes are avoided by construction. (1) If a held-out query is a note's *verbatim* summary,
the query *is* the document and any retriever scores HIT@1 ≈ 1.0 — measuring nothing. (2) If an
associative query is the source note's own text (`A.summary → B`), cosine returns A first (so the gold
B is structurally never rank-1), and a trained router can simply *memorise* the pair. Generating
non-verbatim symptom-side and independent second-hop queries, and excluding the source note A at
scoring, removes both — so every arm is measured on genuine generalization.

### 4.4 Multi-gold set (coverage@k)
**108 franglais multi-answer queries** built from the graph — `neighbors` (note + strong
out-neighbours, 40), `cluster` (coherent cluster subset, 28), `cross-topic` (notes spanning
two bridged clusters, 40); avg gold-set size **4.75**. These are eval-only and deduped
against train + held-out.

### 4.5 Hardware & environment
Consumer hardware: a single 16 GB AMD GPU for Arm B router training/inference and Arm D on CPU;
the baseline and eval run on CPU (e5-small is tiny). Local LLM generation/augmentation runs on Ollama.
Seeds fixed (`seed=42`); package versions pinned (`requirements*.txt`).

### 4.6 Metrics
`HIT@{1,4,6,10}`, `MRR` (single-answer), and **`coverage@{1,4,6,10}`** = |gold ∩ top-k| /
|gold| (multi-answer), reported per held-out kind (**symptom / assoc**) and for multi-answer,
with **95 % bootstrap CIs**. The whole held-out is novel-phrasing (no verbatim text), and the
associative subset excludes the source note A at scoring (§4.2). Same metric code for every arm.

## 5. Results

### 5.1 Arm A — embedding baseline (e5-small + BM25, weight tuned on train) — CLEAN held-out

| Subset | HIT@1 | HIT@4 | HIT@6 | HIT@10 | MRR |
|---|---|---|---|---|---|
| **symptom** (656, cause↔symptom gap) | 0.401 | 0.585 | 0.624 | 0.669 | 0.492 |
| **assoc** (375, independent 2-hop, A excluded) | 0.275 | 0.459 | 0.509 | 0.579 | 0.374 |
| overall single (1,031) | 0.355 | 0.539 | 0.582 | 0.636 | 0.449 |

| Multi-answer | cov@1 | cov@4 | cov@6 | cov@10 |
|---|---|---|---|---|
| coverage (108) | 0.173 | 0.508 | 0.601 | **0.677** |

Invalid-slug rate 0. 95 % CI HIT@1 [0.326, 0.383].

**Reading.** On the **symptom** subset the baseline gets HIT@1 ≈ 0.40 — the cause↔symptom vocab gap
genuinely hurts cosine. On **associative** (independent second-hop, source excluded) it gets HIT@1
0.275 / HIT@10 0.579 — a real target the router must beat. Multi-answer coverage@10 ≈ 0.68 is the weak
spot. Calibration: single-answer is *harder* than the reference system (symptom HIT@1 0.40 vs ≈0.76 —
the symptom queries are deliberately divorced from the notes), while multi-answer is *easier* (0.68 vs
ref 0.3–0.5, because cluster gold-sets are lexically tight); both are noted in §10.

### 5.2 Arm B — generative router (Qwen2.5, LoRA at 0.5B, 1.5B and 3B)

Each router is LoRA-fine-tuned on the 8,629 training pairs (anchors + train queries) and ranks every
valid slug by length-normalised likelihood — **invalid-slug rate 0** by construction, no hallucinated
ids possible. Scored on the identical clean held-out as the baseline, same metric code.

**Per-subset scores (single-answer):**

| Size | symptom H@1 | symptom H@10 | assoc H@1 | assoc H@10 | assoc MRR | multi cov@10 | invalid |
|---|---|---|---|---|---|---|---|
| baseline A | 0.401 | 0.669 | 0.275 | 0.579 | 0.374 | **0.677** | 0 |
| **0.5B** | 0.178 | 0.593 | 0.245 | 0.640 | 0.360 | 0.493 | 0 |
| **1.5B** | 0.364 | 0.794 | 0.499 | 0.877 | 0.617 | 0.579 | 0 |
| **3B** | **0.456** | **0.883** | **0.515** | **0.893** | **0.647** | **0.590** | 0 |

**Reading — head-to-head vs. the baseline (paired bootstrap on per-query B−A differences).**

At **0.5B** the router *loses overall*: symptom HIT@1 paired −0.223 (95 % CI [−0.271, −0.178], baseline
decisively better), multi-answer coverage 0.493 vs 0.677, and associative is a **statistical tie**
(HIT@1 CI [−0.091, +0.035] includes 0; HIT@10 +0.061 with lower bound at 0.000 — directional, within
noise). A 0.5B model is simply underpowered for 672-way slug generation.

At **1.5B the picture flips on exactly the hypothesised axis** — and the effect is paired-significant:

| subset · metric | paired B−A | 95 % CI | verdict |
|---|---|---|---|
| **associative HIT@1** | **+0.224** | [+0.160, +0.291] | **router wins** |
| **associative HIT@10** | **+0.299** | [+0.245, +0.355] | **router wins** |
| **symptom HIT@10** | **+0.125** | [+0.079, +0.171] | **router wins** |
| symptom HIT@1 | −0.037 | [−0.088, +0.015] | tie (caught up from −0.223) |
| multi-answer cov@10 | 0.579 vs 0.677 | — | baseline still wins |

So **H1 is partially supported**: on **associative two-hop recall the 1.5B router beats the baseline
decisively** (HIT@1 0.499 vs 0.275, HIT@10 0.877 vs 0.579, both CIs clear of zero), it also wins symptom
HIT@10 and pulls level on symptom HIT@1, **but it still loses multi-answer coverage** (0.579 vs 0.677) —
that half of H1 is not supported.

**Scaling (0.5B → 1.5B → 3B) — a dissociation, and it is the H2 answer.** The 0.5B→1.5B step is a steep
climb on *both* two-hop tasks (associative HIT@10 +0.237, symptom +0.201, both paired-significant). The
1.5B→3B step splits them:

| subset · metric | 3B − 1.5B (paired) | 95 % CI | verdict |
|---|---|---|---|
| associative HIT@1 | +0.016 | [−0.037, +0.075] | **no significant gain** |
| associative HIT@10 | +0.016 | [−0.019, +0.051] | **no significant gain** |
| symptom HIT@1 | **+0.092** | [+0.050, +0.133] | still climbing |
| symptom HIT@10 | **+0.088** | [+0.058, +0.119] | still climbing |

So past ~1.5B the **associative** advantage shows *diminishing returns* — doubling the base model buys no
detectable gain (the CI does not exclude a small real effect up to ≈+0.05, but rules out anything like the
+0.24 of the previous step). **Symptom**, by contrast, keeps improving significantly at 3B. The cleanest
read is HIT@1, which is ceiling-free on both tasks (associative 0.515, symptom 0.456 — both far from 1.0):
associative HIT@1 is flat (+0.016, n.s.) while symptom HIT@1 climbs (+0.092). We *conjecture* the reason
is that associative recall is a **formulation** win — learning the `[[wikilink]]` graph, which a mid-size
model captures fully — whereas symptom recall is a **capacity/semantics** win that keeps paying off with
scale (Arm D, §5.4, supports this: a *from-scratch* char-CNN already wins associative but stays weak on
symptom). One honest alternative: symptom simply sits lower, so it has more headroom — but symptom has
only ~1.7× the room to 1.0 yet gains ~5.5× as much at 3B, and the ceiling-free HIT@1 shows the same split,
so headroom alone does not explain it.

The curve is plotted in [`router_scaling.svg`](router_scaling.svg) (regenerate with
`python scripts/plot_router_scaling.py`): the associative lines flatten across the shaded 1.5B→3B step
while the symptom lines keep rising.

**Why it wins — state it plainly.** The comparison is asymmetric by design: the router is fine-tuned on
the corpus's `[[wikilink]]` graph, the embedding baseline is zero-shot on it. So the associative win is
precisely *"a model that has learned the association graph generalises to **novel** second-hop phrasings
that cosine similarity can't bridge"* — not "generation reasons better in the abstract." Spot-checks
confirm the mechanism is real, not a degenerate shortcut: e.g. *"gérer soi-même son infra sécurisée à la
maison, c'est réaliste?"* → `heberger-chez-moi-plutot-que` at rank 1; *"les valeurs de mon tool changent
tout le temps, hardcode ou…"* → `hard-coded-vs-data-driven` at rank 1 — the source note is excluded and
the query never quotes it. Note the source-A exclusion (§4.2) removes a strong distractor and therefore
*helps the baseline's* associative score, so the measured router win is if anything conservative.

The one structural guarantee at every size is **invalid-slug rate 0**: constrained likelihood-ranking
can never emit an id that isn't a real note.

### 5.3 Arm C — decomposition × {A, B} (multi-answer coverage)

All rows use the **same 108 multi-queries** and the same fusion (RRF, `rrf_c=10`) fixed **a priori** — no
fusion hyperparameter is tuned on this test set (the baseline's own dense/BM25 weight is tuned on *train*).

| config | cov@1 | cov@4 | cov@6 | cov@10 |
|---|---|---|---|---|
| **A** — holistic baseline (no decomposition) | 0.173 | 0.508 | 0.601 | **0.677** |
| C×A — decompose → e5+BM25 → RRF | 0.127 | 0.384 | 0.480 | 0.598 |
| C×B — decompose → router 1.5B → RRF | 0.122 | 0.309 | 0.409 | 0.562 |
| baseline ⊕ C×B — complementary RRF | 0.175 | 0.489 | 0.582 | 0.700 |

**Pure decomposition loses at every retriever — and the router is the *worst*.** C×A (0.598) and C×B
(0.562) both fall well short of running the holistic query straight through the baseline (0.677).
Counter-intuitively C×B < C×A even though the router is the *stronger single-answer* retriever (H1): the
router is a **sharp single-best ranker** (trained to emit *the* slug), so each sub-query's top-k has little
diversity — poor for a union — whereas the softer embedding distribution surfaces more of each cluster per
sub-query. So the router's precision is the wrong tool for coverage.

**The structural reason is a cardinality ceiling** (retriever-independent): gold sets average **4.75**
members but the decomposer emits only **3.15** sub-queries, and **94 % of queries have more gold members
than sub-queries**. Splitting 10 output slots across fewer sub-queries than there are answers dilutes
coverage no matter how precise each sub-query's retrieval is. The decomposer itself surfaces the right
topic clusters (≈0.98), so the miss is the **slot-splitting + union step**, not the decomposition.

**The one path with upside — complementary fusion — also comes up empty.** Since the holistic baseline
already wins, the live question is whether the router's decomposed signal *adds on top*: RRF-fuse the
holistic baseline's top-k **⊕** the C×B union. It does not, on a paired bootstrap (per-query differences vs
the baseline): cov@10 **+0.023** (CI [−0.007, +0.054]), cov@6 **−0.020** (CI [−0.056, +0.015]), cov@4
**−0.019** (CI [−0.052, +0.013]) — **none significant**, and the small @10 gain is *traded for* shallow-k
loss, so the fusion merely reshuffles depth without a real net gain.

**Is it just the wrong queries?** A fair objection: decomposing a *single-topic* cluster query (all gold in
one cluster) is a mis-application — you want the holistic query to pull the whole cluster, not split it.
And indeed **59 % of the multi-queries are single-cluster** (gold in one topic); only 41 % genuinely span
two clusters. But the negative survives the split. On the **cross-cluster subset — where decomposition
*should* help** — pure decomposition still loses (holistic 0.657 → C×A 0.561, C×B 0.559) and complementary
fusion is still not significant (cov@10 +0.027, CI [−0.017, +0.068], n=44). Spot-checks show why: the
cross-topic queries are well-formed, but the router's *narrowed* sub-queries **drift** (a sub-query about
"build-by-need in note-writing" retrieves note-taking notes, not the intended identity/values cluster —
and the sharp router commits to that wrong cluster), while the multi-gold sets also include loosely-linked
neighbour notes that are hard for *every* arm. The holistic multilingual embedding keeps the query's
context together and already handles two-topic queries. So decomposition does not help even on its home
turf — though at n=44 that test is underpowered; a benchmark with more, sharply-disjoint multi-topic
queries would probe it more decisively (§10).

**Verdict — a clean, now empirically complete negative.** Decomposition does not improve multi-answer
coverage on this corpus: not pure (C×A and C×B both lose), not with the stronger router, not via
complementary fusion (no significant gain at any k), and not even when restricted to genuinely cross-topic
queries. The embedding baseline's holistic query is the best
multi-answer approach here, and the cardinality ceiling says why. (C×B is now *run and measured* — 340
router inferences over the decomposer's sub-queries — not argued.)

### 5.4 Arm D — tiny from-scratch character-level CNN

A different question: does the associative advantage need a *pretrained* model at all, or does the
**routing formulation** carry it? Arm D is the extreme test — a **tiny char-level CNN** (Zhang-style
convolutions, 28 symbols: a–z, space and padding; **no pretraining**) that maps a query's characters straight to a softmax
over the 672 note indices (a *classifier*, not a generator). It is trained from scratch on the same
query→slug pairs, and the checkpoint with the best HIT@10 on a 10 % validation split is kept. The learning
rate decays linearly to zero over the planned number of epochs, so that number matters.

| char-CNN (from-scratch) | params | epochs | assoc H@1 | **assoc H@10** | paired H@10 vs baseline, 95 % CI | symptom H@10 |
|---|---|---|---|---|---|---|
| 0.5M | 0.5M | 150 | 0.232 | 0.515 | −0.064 [−0.123, −0.003] | 0.287 |
| 2M | 1.3M | 50 | 0.272 | 0.573 | — ‡ | 0.332 |
| 2M | 1.3M | 150 | 0.352 | **0.643** | +0.064 [+0.003, +0.120] | 0.402 |
| 8M | 3.9M | 50 | 0.371 | 0.685 | +0.107 [+0.048, +0.168] | 0.438 |
| 16M | 10.1M | 50 | 0.408 | **0.723** | +0.144 [+0.085, +0.200] | 0.471 |
| *ref* baseline A | — | — | 0.275 | 0.579 | — | 0.669 |
| *ref* Qwen-1.5B router | — | — | 0.499 | 0.877 | +0.299 [+0.245, +0.355] | 0.794 |
| *ref* Qwen-3B router | — | — | 0.515 | 0.893 | +0.315 [+0.261, +0.371] | 0.883 |

‡ Its predictions were overwritten by the 150-epoch run, so no paired test is possible.

**Are these models converged? Not demonstrated.** Each row is one run with one seed, and the rows do not all
share the same budget.

- The 0.5M and 2M runs kept their best checkpoint at epochs 149 and 148 of 150, so they used their whole
  budget. In a separate 2M run with twice the budget, the best epoch was 297 of 300, but validation HIT@10
  only went from 0.448 to 0.455. The remaining gain looks small, not zero.
- The 8M and 16M rows used 50 epochs. Tripling the budget helped the 2M model (0.573 → 0.643). Whether it
  helps the larger ones is not known.
- An 8M run planned for 150 epochs scored *lower* (associative HIT@10 0.523, below the baseline). Early
  stopping ended it at epoch 45 with a checkpoint from epoch 6. An earlier version of this text blamed the
  stopping rule. The more likely reason is that this run was made on CPU, so it is the only one in this section
  whose convolutions were trained (see the correction at the top).
  The file is kept as `eval_char_cnn_8M_es.UNRELIABLE.json`.
- A planned 16M run with early stopping did not finish and gives no result.

The trainer now always completes the schedule, and the sizes are being rerun with several seeds. One detail
works against Arm D (and the routers): it returned 10 notes per query where the baseline returned 20, and scoring then removes
the source note, so its associative HIT@10 sometimes rests on 9 candidates. The results are plotted in
[`arm_d_scaling.svg`](arm_d_scaling.svg) (regenerate with `python scripts/plot_scaling.py`).

**The finding.** A **from-scratch tiny char-CNN, with zero pretraining, beats the embedding baseline on
associative two-hop recall**. At 1.3M parameters the margin is narrow: the interval of the paired difference
stops just above zero. At 3.9M and 10.1M it is clear, even with the shorter budget. The smallest model does
not beat the baseline. HIT@10 rises with size in this series (0.515, 0.643, 0.685, 0.723), though budgets
differ and each point is a single run. So the associative advantage comes largely from the **routing
formulation** — learning the corpus's `[[wikilink]]` graph
directly from the query→slug pairs — **not** from a base model's pretrained semantics. The formulation is
the lever.

**But symptom stays weak** (HIT@10 0.29–0.47 vs baseline 0.669, significantly worse at every size), and so
does multi-answer coverage (0.40–0.57 vs 0.677). Bridging the cause↔symptom vocabulary gap seems to need
pretrained knowledge, which a from-scratch character model does not have. The reading we favour:
**associative recall is mostly formulation (a tiny scratch model is enough to beat the baseline, though not
the 1.5B router); symptom recall is mostly pretraining.** Invalid-slug rate is 0 (the classes *are* the slugs). The deployment consequences of
this tiny-and-local arm are in §12.

### 5.5 Cost per query — compute and latency

Accuracy is only half the picture; the arms differ by **three to four orders of magnitude in cost**. We
report a hardware-independent **compute** unit (FLOPs per query, forward pass ≈ 2·N_params·tokens) and a
same-hardware **wall-clock** (median ms/query, every arm timed on the *same CPU*). Query tokens: prompt
27, slug 9.6, 672 slugs (`scripts/estimate_cost.py`, `scripts/bench_latency.py`).

| Arm (assoc HIT@10) | FLOPs/query | vs. baseline | latency (CPU) | vs. baseline |
|---|---|---|---|---|
| char-CNN 2M — 1.3M params (0.643) | **0.24 GFLOP** | **0.04× (25× less)** | **1.96 ms** | **0.12× (8× faster)** |
| char-CNN 16M — 10M params (0.723) | 2.9 GFLOP | 0.44× | 8.7 ms | 0.55× |
| **A — embedding e5+BM25 (0.579)** | 6.6 GFLOP | 1× | 15.9 ms | 1× |
| B — router 0.5B (0.640) | 6.4 TFLOP | ~1,000× | 42 s | ~2,700× |
| B — router 1.5B (0.877) | 20 TFLOP | ~3,000× | 163 s | ~10,000× |
| B — router 3B (0.893) | 40 TFLOP | ~6,000× | 319 s | ~20,000× |

FLOPs are the **KV-shared floor** (the fair method cost: the baseline encodes the query once; the router
caches the prompt KV across slugs). Our implementation re-encodes the prompt per slug, so its *as-run*
FLOPs and the CPU latency above are ~4× this floor — a repro detail, not the intrinsic cost. Offline costs
are excluded symmetrically (A's index build, B's LoRA training). The router deploys on GPU (the 3B ran at
~20 s/query on DirectML); the all-CPU column keeps the comparison apples-to-apples.

**Why the gap is structural — and grows.** The router does **O(N_slugs) forward passes per query** (it
scores every one of the 672 slugs), while A and D are **O(1)** (one query encode / one 672-way head + cheap
dot products). So the router's multiplier is **not a constant** — it scales with corpus size: ~3,000× at
672 notes, ~10× worse per decade of growth. This is the compute face of the same effect Pradeep et al.
(2023) report — generative retrieval degrades at scale, and a tiny corpus is its favorable regime (§8).

**Per-query complexity** in **N** (notes) and **L** (query length), counting the *model forward pass* as
the expensive unit:

| Arm | model forwards / query | scoring the N notes | query-length term | total |
|---|---|---|---|---|
| A — embedding | **O(1)** (encode query once) | O(N·d) dot products (cheap) | O(L) encode, +O(L²) attention | **O(L + N)** |
| B — router | **O(N)** (one LM forward per slug) | — (the forwards *are* the scoring) | O(L) per forward | **O(N·L)** |
| D — char-CNN | **O(1)** (one conv forward) | O(N·c) — one head matmul | **O(L)** — convolution, *no* attention | **O(L + N)** |

The line that matters: **A and D call the model O(1) times per query; the router calls it O(N) times** —
once per note. All three have an O(N) term, but for A and D it is a cheap tail (dot products / a single
672-way matmul), whereas for the router the O(N) *is* N full language-model forwards — the same N, ~10³–10⁴×
heavier per unit. Two corollaries: (i) in query length the char-CNN is **O(L)** (convolutions), while the
transformer arms carry an **O(L²)** attention term (negligible at these lengths, but asymptotically the
char-CNN is lighter in L too); (ii) the baseline's O(N) exact cosine can be dropped to ~**O(log N)** with an
ANN index (unnecessary at N=672), while the char-CNN head and the router's per-slug scoring are inherently
O(N) in the note count.

**The cost–accuracy frontier.** On associative recall the three cheap-to-dear points are: baseline 0.579
(6.6 GFLOP) → **char-CNN 0.643 at 0.24 GFLOP** → router 0.877 at 20 TFLOP. So **on associative queries** the
char-CNN Pareto-dominates the embedding baseline — it is *both* cheaper (25× fewer FLOPs, 8× lower latency)
*and* better, narrowly at 1.3M parameters and clearly at 10M (2.9 GFLOP, 0.723). It does not dominate it
overall, since symptom and multi-answer recall are much lower. Arm D is therefore a candidate **specialist**
for associative queries, not a replacement for the baseline. The 1.5B/3B router buys the *highest* associative recall (0.877/0.893), but at a **~3,000–6,000×
compute premium** that is only worth paying where that top-end recall is the goal and a GPU is on hand.
This is the quantitative backbone of the deployment discussion in §12.

## 6. Distance to the bar (per subset)

Bar: HIT@1 > 0.80, HIT@10 / coverage@10 > 0.999. Best-of-each distances (router = 1.5B):

| Subset | HIT@1: A / 1.5B (gap to 0.80) | HIT@10 or cov@10: A / 1.5B (gap to 0.999) |
|---|---|---|
| symptom | 0.401 / 0.364 (−0.40 / −0.44) | 0.669 / **0.794** (−0.33 / −0.21) |
| associative | 0.275 / **0.499** (−0.53 / −0.30) | 0.579 / **0.877** (−0.42 / −0.12) |
| multi-answer | — | cov@10 **0.677** / 0.579 (−0.32 / −0.42) |

**The 1.5B router is now the closest arm to the bar on the associative axis** — it more than halves the
HIT@10 gap (−0.42 → −0.12) and cuts the HIT@1 gap (−0.53 → −0.30) — and on symptom HIT@10. **But no arm
clears the absolute bar anywhere**: associative HIT@1 0.499 is still short of 0.80, and 0.877 short of
0.999. Beating the bar-setter (the embedding baseline) is real and paired-significant; *reaching* the
north-star (near-perfect per-subset precision) remains out of range at this corpus and model size.

At **3B** the gaps narrow a little further — most on symptom, which keeps scaling (HIT@10 gap −0.33 → −0.12;
0.669 → 0.883) — while associative barely moves (HIT@10 gap −0.12 → −0.11; the H2 plateau, §5.2). Still no
arm clears the bar: associative HIT@1 reaches only 0.515.

## 7. Verdict

- **H1 — partially supported, and it is size-dependent.** At **0.5B** the router loses overall (symptom
  and multi-answer) and only ties associative — a 0.5B model is underpowered for 672-way slug generation.
  At **1.5B it decisively beats the embedding baseline on associative two-hop recall**: paired HIT@1
  +0.224 (95 % CI [+0.160, +0.291]) and HIT@10 +0.299 ([+0.245, +0.355]), both clear of zero; it also
  wins symptom HIT@10 (+0.125 [+0.079, +0.171]) and ties symptom HIT@1. This is the hypothesis landing on
  its main axis — the router, having *learned* the corpus's link graph, generalises to novel second-hop
  phrasings that zero-shot cosine cannot bridge (§5.2). The win **holds at 3B** (associative paired HIT@10
  +0.315 vs baseline, CI [+0.261, +0.371] — essentially the 1.5B margin, consistent with the H2 plateau),
  and at 3B the router also edges ahead on symptom HIT@1 (+0.055, CI [+0.006, +0.104]).
  **But the multi-answer half of H1 is not
  supported** at any size: coverage@10 stays 0.579 (1.5B) / 0.590 (3B) vs 0.677. Net: H1 holds for
  associative, fails for multi-answer.
- **H2 — partially supported, and it *dissociates* by query type.** The completed 0.5B→1.5B→3B curve
  answers H2 cleanly. The first step (0.5B→1.5B) climbs steeply on *both* two-hop tasks. The second step
  (1.5B→3B) splits them: on **associative**, 3B adds **no significant gain** (paired HIT@1 +0.016, 95 % CI
  [−0.037, +0.075]; HIT@10 +0.016, CI [−0.019, +0.051]) — diminishing returns after ~1.5B (the CI does not
  exclude a small real effect, but rules out another jump on the scale of the +0.24 before it). On
  **symptom**, 3B keeps improving significantly (HIT@1 +0.092, CI [+0.050, +0.133]; HIT@10 +0.088,
  CI [+0.058, +0.119]). So H2's "bigger ≠ proportionally better" holds for the associative axis but fails
  for symptom. Best evidence is the ceiling-free HIT@1 (both tasks well under 1.0): associative flat,
  symptom climbing. We *conjecture* the split is **formulation vs capacity** — associative recall is
  learning the link graph (a mid-size model already captures it; a from-scratch char-CNN also beats the baseline on it, §5.4),
  while symptom recall needs pretrained semantics that scale keeps improving. (Alternative — symptom just
  has more headroom — is weak here: it has ~1.7× the room but ~5.5× the 3B gain, and HIT@1 removes the
  ceiling entirely.)
- **Absolute bar — still unmet by every arm.** Beating the bar-setter ≠ reaching the north-star: the best
  associative HIT@1 is 0.515 (bar 0.80) and HIT@10 0.893 (bar 0.999), both at 3B. The relative win is real;
  the precision target is not yet in range (§6).
- **Arm C — decomposition does NOT lift coverage, exhaustively tested.** Both pure compositions lose to
  the holistic baseline (0.677): C×A 0.598, and C×B 0.562 — the router is *worse* than the embedding
  baseline for a union, because a sharp single-best ranker gives poor per-sub-query diversity. The
  structural cause is a cardinality ceiling (94 % of queries have more gold members than sub-queries). Even
  the one path with upside — RRF-fusing the router's decomposed signal *on top of* the holistic baseline —
  gives no significant coverage change at any k (cov@10 +0.023, CI [−0.007, +0.054]). A clean negative,
  now measured rather than argued (§5.3).

## 8. Related work

**Generative retrieval / DSI (the architecture of Arm B).** **DSI** — Tay et al., 2022,
*Transformer Memory as a Differentiable Search Index* (arXiv 2202.06991) — trains one model to
map `query → docid`, the founding idea here. **SEAL** — Bevilacqua et al., 2022 (arXiv
2204.10628) — generates substrings as identifiers under an FM-index, the **constrained-decoding**
technique behind our slug-trie. **NCI** — Wang et al., 2022 (arXiv 2206.02743) — semantic docids
+ beam decoding for ranking. **Scaling** — Pradeep et al., 2023, *How Does Generative Retrieval
Scale to Millions of Passages?* (arXiv 2305.11841) — shows DSI degrades at scale, i.e. our tiny
~680-note corpus is the **favourable** regime.

**Identifier design & multi-answer.** *Multiview Identifiers Enhanced Generative Retrieval*
(Li et al., 2023, arXiv 2305.16675); *Generative Retrieval Meets Multi-Graded Relevance*
(arXiv 2409.18409); *Descriptive & Discriminative docids* (AAAI 2024) — relevant to emitting
**multiple ids** for multi-answer.

**Dynamic-corpus / continual update** (context for the live system, not this static test):
**DSI++** (Mehta et al., arXiv 2212.09744), **IncDSI** (arXiv 2307.10323), **PromptDSI**
(arXiv 2406.12593), **MixLoRA-DSI** (2025, arXiv 2507.09924 — rehearsal-free expandable LoRA
experts). The 2025 TOIS *Survey of Generative Information Retrieval* (RUC-NLPIR) frames the field.

**Agent / personal memory** — public benchmarks **LoCoMo** (Maharana et al., 2024), **Mem0**,
**MemoryCD**, plus 2026 surveys on memory for autonomous LLM agents — are overwhelmingly
**embedding/RAG** or generative-*reconstruction* memory, **not** DSI-style "generate the note-id".

**Baselines (Arm A).** e5 — Wang et al., 2022 (arXiv 2212.03533); multilingual-e5 (arXiv
2402.05672), with `query:`/`passage:` prefixes; BM25 — Robertson & Zaragoza, 2009. **Arm C** is
**RAG-Fusion / multi-query / sub-question (least-to-most) decomposition**, a known lever.

**The broader arc — memory in the weights.** This is the *retrieval* layer of a larger
"parametric memory" vision; the *consolidation* layer (drain working memory into parameters) is
a distinct but allied mechanism. **Titans** (Behrouz et al., arXiv 2501.00663) — a neural
long-term memory updated at **test time** by a surprise rule. **SEAL: Self-Adapting LMs** (arXiv
2506.10943) — the model generates its own finetuning data + self-edits into persistent weights.
*Do Language Models Need Sleep?* (arXiv 2605.26099) — an offline phase drains the KV-cache into
fast-weights before eviction. **FSC-Net** (arXiv 2511.11707) and **Nested Learning / Hope**
(multi-timescale optimisation) — hippocampus→neocortex consolidation in LLMs. Our DSI router is
one concrete instance of "route to memory held in weights."

**Positioning.** The building blocks exist: generative retrieval is mature in IR, and agent memory is an
active field. To our knowledge, generative retrieval used as the *index of a small, linked, personal
memory*, aimed at **associative and multi-answer** recall, is not an established line. That application is
what this paper tests.

## 9. Reproducibility

Fixed seed (42); pinned versions; committed configs, corpus, pairs, and prompts. Pipeline:
`gen` (conversation + Sonnet workflow) → `assemble_corpus` → `build_corpus.mjs` →
`build_multigold` → `augment` → `baseline_embed` + `eval` (Arm A) → `train_router` +
`infer_router` + `eval` (Arm B) → `decompose` + `compose_c` + `arm_c_analysis` (Arm C) →
`train_char_router` + `eval` (Arm D) → `aggregate_results`. The metrics of every valid run, the Arm C table
and the paired tests of Arms B and D against the baseline are in `results/results.json`. Evaluations marked
`.UNRELIABLE` or `.SPURIOUS` are listed there as excluded. The 3B−1.5B contrasts are in
`results/h2_scaling.md`.

## 10. Threats to validity

- **Eval design dependence.** The whole comparison rests on the held-out being non-verbatim and the
  source note being excluded for associative scoring (§4.2–4.3). Both are enforced in code and verified
  (leak = 0); they are the load-bearing assumptions.
- **Calibration.** Single-answer is *harder* than the reference (symptom HIT@1 0.40 vs ≈0.76) and
  multi-answer is *easier* (cov@10 0.68 vs 0.3–0.5). Harder-than-real is the safe direction; the easy
  multi-answer (lexically tight cluster gold-sets) is the remaining calibration gap.
- **Corpus generated by Sonnet (cloud), not a local LLM.** Deviates from the brief; does
  not bias the A/B/C comparison (same corpus for all arms), and the corpus is synthetic
  (no real-data leak). The risk is *representativeness*, not fairness; the corpus matches
  the target structural stats and franglais style.
- **Small held-out set** (1,031 single / 108 multi) → finite CIs; the 0.999 bar is coarse.
  Comparisons in §5.2 use a *paired* bootstrap (per-query B−A differences) rather than comparing
  marginal CIs, so a real effect of a few points is detectable despite the set's size.
- **The multi-answer benchmark under-tests decomposition (Arm C).** 59 % of the 108 multi-queries are
  single-cluster (gold in one topic), which decomposition should *not* be applied to; only 44 genuinely
  span two clusters, so Arm C's fair test runs on a small, low-cardinality (≤2-topic) slice. Decomposition
  loses there too (§5.3), but a benchmark with more, sharply-disjoint multi-topic queries would test the
  decomposition lever more decisively than this corpus does.
- **Associative gold is LLM-judged.** The independent second-hop queries and their gold targets are
  written by the Sonnet workflow; a wrong gold annotation would penalise both arms equally (same
  queries, same metric code), so it does not bias A vs B, but it does add label noise to the absolute
  associative numbers.
- **The comparison is asymmetric — stated, not hidden.** The router is fine-tuned on the corpus link
  graph; the baseline is zero-shot on it. This is the intended test (can a router *learn* the memory's
  associations?), not an unfair setup — but the associative win must be read as "learned-graph
  generalisation to novel phrasings," not "generation reasons better." The source-A exclusion (§4.2)
  removes a distractor and *helps* the baseline, so the measured router margin is conservative.
- **Single run per size, one seed.** Each router size is one LoRA run at seed 42, and each char-CNN row in
  §5.4 is one run too; no seed variance is reported. The 0.5B→1.5B jump is far larger than plausible seed noise, but the exact magnitudes carry
  single-run uncertainty on top of the reported bootstrap CIs.
- **Arm D convergence is not established.** The training budgets differ between sizes, the two smallest
  models used their whole budget, and the only longer 8M run was cut short by a flawed stopping rule (§5.4).
  The sign of the associative result at 3.9M and 10.1M does not depend on this, but the shape of the scaling
  curve does.
- **Compute budget bounds the sweeps.** The router sweep is complete through 3B, with one seed per size
  (above). A 7B+ router would firm up the associative-plateau claim (the 3B−1.5B CI still
  admits a small real effect), but the narrow claim — *no significant gain past 1.5B, versus a large one
  before it* — does not require it. Every arm is scored on the same held-out with the same metric code.

## 11. Implications for a real personal-memory system

What the measured numbers already imply: the embedding baseline is a **strong, cheap default** for a
real vault — one ANN query, no per-query generation, and it sets a real bar (symptom HIT@1 0.40,
associative HIT@10 0.58, coverage@10 0.68) that leaves clear headroom on exactly the hard cases
(symptom-vocabulary lookup, two-hop association, multi-answer coverage). **Query decomposition is not
worth adopting here** — it *lowered* coverage (holistic 0.677 → C×A 0.598, C×B 0.562), routing the
sub-queries through the stronger router made it *worse* not better (a sharp ranker unions poorly), and even
fusing the decomposed signal on top of the baseline gave no significant gain — all against a 0.98
decomposer topic-recall. The bottleneck is structural (more gold members than sub-queries), not the
splitter, so decomposition adds noise the holistic query did not have (§5.3).

And a generative router **earns a place at 1.5B — as a re-ranker on the associative slice, not a
replacement.** The 0.5B router is too small to win (it loses symptom and multi-answer, ties associative),
but at 1.5B it turns that tie into a decisive, paired-significant win exactly where cosine is documented
to be weakest: associative two-hop recall (HIT@1 0.499 vs 0.275, HIT@10 0.877 vs 0.579). The practical
shape this points to is **hybrid**: keep the cheap embedding daemon for broad recall and multi-answer
coverage (where it still wins), and fire a small learned router on the **associative / two-hop** slice —
the queries whose answer is a *linked* note rather than a lexically similar one. The router's cost
(per-query generation over a slug trie, invalid-slug rate 0) is justified precisely there and nowhere
else. Two questions bear on productionising: (1) how far the associative advantage scales — now answered
(it flattens after ~1.5B — H2); and (2) it must be **kept fresh** as the vault grows, which is
the consolidation problem — periodically re-fold new links into the weights (LoRA-merge, not full
retrain). On (1) the 3B run now answers: the associative advantage **stops paying for scale after ~1.5B**
(3B adds no significant gain there), so the right specialist is a *mid-size* router, not the biggest one
affordable — spend extra capacity only if *symptom* recall (which does keep scaling) is the goal. The
multi-answer gap and the still-unmet absolute bar say the embedding baseline is not going anywhere; the
router is a targeted specialist, and the experiment shows it becomes a *good* one at modest size.

## 12. Feasibility on consumer hardware

The most practically deployable arm turned out to be the one we almost didn't try: a **tiny
from-scratch character-level CNN** (Arm D — 28 symbols, 0.5–10M parameters) that maps a query's
characters straight to a note index. With **no pretraining** it already **beats the embedding baseline
on associative two-hop recall** from 1.3M parameters up, though it stays well below it on symptom queries. Because it is small, character-level, and
structurally simple, it opens a deployment story the larger router cannot match: **you can add a note
to your memory on a laptop, in real time, on CPU alone.**

Querying is just as cheap. Retrieval is a single CPU forward pass — **~2 ms/query** (§5.5), 8× faster and
25× fewer FLOPs than the embedding baseline, versus **minutes** per query for the router on the same CPU
(the router deploys on a GPU; the char-CNN does not need one). So *both* sides — read and write — run
comfortably on a laptop CPU, which the 0.5–3B router (3,000–6,000× the baseline's compute, §5.5) cannot.

**Why adding a note is cheap.** The char-CNN factors into two parts:

- an **encoder** (the convolutions) that turns a query into a fixed feature vector, and
- a **head** (one linear layer) that scores each of the *N* notes from that vector.

Each note is exactly **one row** of the head's weight matrix (length = channels × #kernels ≈ 1–5k).
Adding a note = **appending one row**: you *freeze the encoder* (trained once, on the desktop) and learn
only that new row. It is a partial update — a single slice of one matrix changes, everything else stays
frozen. Three ways to fit the row, cheapest first:

1. **Prototype** — encode a few example queries for the note (or just its title/summary), average the
   feature vectors; *that* is the row. No training, one forward pass, instant.
2. **Closed-form ridge / least-squares** on the frozen features — deterministic, no learning rate, no
   loop; a small matrix solve in milliseconds.
3. **A few SGD steps** on that row only — slightly more accurate, seconds.

All three run on a **CPU-only laptop** (e.g. a Dell Pro 16 Plus) in a fraction of a second — encoding
3–5 examples and fitting ~1–5k weights needs no NPU or iGPU. A note can be added *while typing*, on
battery, without the machine warming up. The encoder is a few MB; the whole index is the head matrix.

**Honest caveats.**

- **Domain drift.** A hot-added note is well-represented only if it lies in a domain the frozen encoder
  already understands (franglais vocabulary/patterns it saw in training). A note from an entirely new
  domain gets poor frozen features → weaker retrieval, and the drift accumulates as the vault evolves.
- **Associative links do not bake in for free.** The char-CNN's associative strength comes from training
  the *encoder* on the link graph — that skill lives in the encoder, not the head. So a hot-added note is
  immediately findable by **direct / symptom-style** queries, but its **two-hop associative** reachability
  stays weak until a real **consolidation**: a periodic full retrain on the desktop that re-folds the
  whole graph into the encoder.

This is exactly the **fast / slow** split the memory-in-weights literature describes (§8): **fast weights
= a head-row add on the laptop** (instant, findable now), **slow consolidation = a periodic retrain on
the desktop** (bakes the associations). The mechanism has established names — **class-incremental
learning**, **linear probing**, and **prototypical networks** — so this is a known, sound design.

*(This is a feasibility argument from the architecture, not an evaluated result: hot-add retrieval quality
and drift are not measured here. It is the clearest next experiment for the char-CNN arm.)*

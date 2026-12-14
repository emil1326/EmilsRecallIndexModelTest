# Generative-Retrieval Memory Router vs. Embedding Retrieval on a Small, Linked, Franglais Personal-Memory Corpus

*An honest, reproducible head-to-head. A negative result is a valid result; the numbers decide.*

> Status: Arm A (baseline), Arm B generative router at **0.5B, 1.5B and 3B**, Arm C (C×A), and Arm D
> (character CNN without pretraining) are run and scored on the same clean held-out. The 3B point completes the
> scaling curve: the sharp 0.5B→1.5B associative climb **flattens** (no significant gain 1.5B→3B), while *symptom*
> recall keeps rising with size — a clean dissociation (§5.2/§7).
>
> **Revised on 14 December 2026 (Arm D).** Versions before this date said that a small CNN *trained from scratch* beats
> the baseline on associative recall. A wrong gradient on the GPU backend had left its convolutions untrained, so
> those scores belonged to random convolutions with a trained last layer. Arm D was rerun on CPU in both forms, with
> several seeds. The result on associative recall holds for the random convolutions, not for the fully trained
> network (§5.4). Arms A, B and C are unchanged.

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
cosine similarity cannot bridge. **A control without pretraining (Arm D):** a linear layer trained on top of
*random, untrained* character convolutions also beats the baseline on associative recall, narrowly at 1.3M
parameters (HIT@10 0.642 vs 0.579, paired +0.063, 95 % CI [+0.010, +0.116], mean of three seeds) and clearly at
3.9M (0.684) and 10.1M (0.692). Training the convolutions too does not improve on this beyond 0.5M parameters. So
on this corpus, beating a zero-shot baseline on associative queries takes supervision on query→note pairs, not
pretrained semantics; reaching the router's level still does. *Symptom* (vocabulary-gap) recall stays far below the
baseline without pretraining. **On cost,** for associative queries Arm D is better and cheaper than the
baseline (~25× fewer FLOPs, ~8× lower latency, 2 ms/query on CPU at 1.3M parameters), while the 1.5B and 3B routers pay a
**~3,000–6,000× compute premium** (~1,000× at 0.5B; the router does O(N) forward passes per query) for their
top-end recall (§5.5).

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
- **Arm D — character-level CNN without pretraining.** A control on the *other* extreme from Arm B: a
  small char-level CNN (Zhang-style, 28 symbols, 0.5–10M params, **no pretraining**) that classifies a query's
  characters into one of the 672 note indices. It tests whether the associative advantage needs the base model's
  **pretrained semantics**, and how small and local the whole thing can go (§5.4, §12). It comes in two variants: the
  convolutions are either trained, or frozen at their random initial values so that only the last layer learns.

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
Consumer hardware: a single 16 GB AMD GPU (through DirectML) for Arm B training and inference; the baseline, the
eval and the Arm D runs reported here use the CPU. Local LLM generation/augmentation runs on Ollama.
Seeds fixed (`seed=42`, plus 43 and 44 for Arm D); package versions pinned (`requirements*.txt`).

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
scale (Arm D, §5.4, is consistent with this: a linear layer on random character features already beats the
baseline on associative recall but stays weak on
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

### 5.4 Arm D — character-level CNN without pretraining

Does the associative advantage need a *pretrained* model, or is it enough to learn the mapping from queries to
notes? Arm D is the extreme test: a small character-level CNN (Zhang-style convolutions, 28 symbols: a–z, space
and padding) that maps a query's characters to a softmax over the 672 note indices. It is a *classifier*, not a
generator, and it has **no pretraining**. It is trained on the same query→slug pairs as the router.

We report two variants of the same architecture:

- **Frozen.** The embedding and the convolutions keep their random initial values. Only the last, linear layer is
  trained. The convolutions then act as random detectors of short character sequences.
- **Trained.** The whole network is trained.

All runs use the CPU, 150 epochs (the learning rate decays linearly to zero over that budget) and the checkpoint
with the best HIT@10 on a 10 % validation split. Scores are means over seeds 42, 43 and 44, with the range between
brackets. The paired column compares the seed mean with the baseline, query by query.

| variant | size (total / trained params) | assoc H@1 | **assoc H@10** | paired H@10 vs baseline, 95 % CI | symptom H@10 | multi cov@10 |
|---|---|---|---|---|---|---|
| frozen | 0.5M (0.5M / 0.3M) | 0.257 | 0.538 [0.533–0.547] | −0.041 [−0.097, +0.014] | 0.316 | 0.403 |
| frozen | 2M (1.3M / 0.7M) | 0.357 | **0.642** [0.632–0.651] | **+0.063 [+0.010, +0.116]** | 0.397 | 0.457 |
| frozen | 8M (3.9M / 1.4M) | 0.392 | **0.684** [0.672–0.693] | **+0.105 [+0.047, +0.160]** | 0.429 | 0.486 |
| frozen | 16M (10.1M / 2.4M) | 0.419 | **0.692** [0.677–0.715] | **+0.114 [+0.058, +0.168]** | 0.425 | 0.493 |
| trained | 0.5M | 0.279 | 0.594 [0.568–0.611] | +0.015 [−0.041, +0.071] | 0.371 | 0.431 |
| trained | 2M | 0.231 | 0.556 [0.520–0.595] | −0.023 [−0.075, +0.032] | 0.342 | 0.388 |
| trained | 8M (one seed) | 0.200 | 0.501 | −0.077 [−0.139, −0.013] | 0.342 | 0.395 |
| *ref* baseline A | — | 0.275 | 0.579 | — | 0.669 | **0.677** |
| *ref* router 1.5B | — | 0.499 | 0.877 | +0.299 [+0.245, +0.355] | 0.794 | 0.579 |
| *ref* router 3B | — | 0.515 | 0.893 | +0.315 [+0.261, +0.371] | 0.883 | 0.590 |

![Associative HIT@10 of Arm D by size, for the frozen and the trained variant](arm_d_scaling.svg)

(Figure: `python scripts/plot_scaling.py`. All tests of this section: `verdict.arm_d_by_seed` in
`results/results.json`.)

**The finding.** **Random character features and one trained linear layer are enough to beat the embedding baseline
on associative two-hop recall**, from 1.3M parameters up. The margin is narrow at 1.3M and clear at 3.9M and 10.1M.
The gain from 1.3M to 3.9M is significant (+0.042 [+0.020, +0.065]), the one from 3.9M to 10.1M is not (+0.009
[−0.012, +0.032]), so this variant flattens around 0.69. So beating the zero-shot baseline on this axis takes
neither pretrained semantics nor learned features. It takes supervision: having seen, in training, other
questions and texts that lead to the same note. That does not make pretraining useless, as the 1.5B router is
still far ahead (0.877). §10 discusses what such a simple model winning says about the benchmark.

**Training the convolutions does not help beyond the smallest size.** At 0.5M, the trained variant beats the frozen
one (+0.056 [+0.020, +0.092]) and ties with the baseline. At 1.3M it is worse than the frozen one (−0.086 [−0.124,
−0.048]). At 3.9M, in a single run, the gap doubles (−0.182 [−0.230, −0.133]) and the trained network falls
significantly below the baseline. The validation curves point to overfitting: the trained variant peaks early (best
epoch between 5 and 36) and then loses 6 to 9 points of validation HIT@10 by the end. The frozen variant improves
slowly until the end (best epoch between 143 and 150). Its scores may therefore still be a little below what a longer
budget would give. The 10.1M network was not trained in full: at 3.9M, one run already took 13 hours on CPU.

**Symptom stays weak in both variants** (HIT@10 0.32–0.43 vs 0.669, significantly worse at every size), and so does
multi-answer coverage (0.39–0.49 vs 0.677). Bridging the cause↔symptom vocabulary gap seems to need pretrained
knowledge. The reading we favour: **associative recall on this corpus is largely a matter of formulation and
supervision, symptom recall a matter of pretraining.** Invalid-slug rate is 0 (the classes *are* the slugs). §12
covers the deployment side.

**How the frozen variant came about.** It was first an accident. The runs of July 2026 were meant to train the whole
network, on the GPU through DirectML. The global max-pooling was written with `Tensor.amax`, whose gradient is wrong
on that backend: in the 0.5M model, where we checked it, it was exactly zero for the embedding and every
convolution. These layers never learned, and only the last one did. Those runs were published here as "a CNN trained from scratch". The frozen variant reproduces
that situation on purpose, on CPU and with three seeds, and lands close to the July scores (HIT@10 0.515 and 0.643 at
0.5M and 1.3M with 150 epochs, 0.685 and 0.723 at 3.9M and 10.1M with 50 epochs). One July run stood out, an 8M model
at 0.523. It was the only one made on CPU, so the only one whose convolutions were trained. It was also cut short by
an early-stopping rule, and its file stays excluded (`eval_char_cnn_8M_es.UNRELIABLE.json`). The trainer now uses an
operation whose gradient is correct on both backends.

### 5.5 Cost per query — compute and latency

Accuracy is only half the picture; the arms differ by **three to four orders of magnitude in cost**. We
report a hardware-independent **compute** unit (FLOPs per query, forward pass ≈ 2·N_params·tokens) and a
same-hardware **wall-clock** (median ms/query, every arm timed on the *same CPU*). Arms A and D are timed
in full; the router is timed on 16 of the 672 slugs and extrapolated, since its cost per slug is constant.
Query tokens: prompt 27, slug 9.6, 672 slugs (`scripts/estimate_cost.py`, `scripts/bench_latency.py`).

| Arm (assoc HIT@10) | FLOPs/query | vs. baseline | latency (CPU) | vs. baseline |
|---|---|---|---|---|
| D — frozen, 2M — 1.3M params (0.642) | **0.24 GFLOP** | **0.04× (25× less)** | **1.96 ms** | **0.12× (8× faster)** |
| D — frozen, 8M — 3.9M params (0.684) | 0.96 GFLOP | 0.15× | 3.4 ms | 0.22× |
| D — frozen, 16M — 10.1M params (0.692) | 2.9 GFLOP | 0.44× | 8.7 ms | 0.55× |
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

**The cost–accuracy frontier.** On associative recall the points from cheap to dear are: Arm D 0.642
at 0.24 GFLOP, baseline 0.579 at 6.6 GFLOP, router 0.877 at 20 TFLOP. So **on associative queries** Arm D in its
frozen form Pareto-dominates the embedding baseline: it is cheaper (25× fewer FLOPs, 8× lower latency) and
better, narrowly at 1.3M parameters and clearly at 3.9M and 10.1M. It does not dominate it overall, since symptom
and multi-answer recall are much lower. Arm D is therefore a candidate **specialist** for associative queries,
not a replacement for the baseline. The 1.5B/3B router buys the *highest* associative recall (0.877/0.893), but at
a **~3,000–6,000× compute premium** that is only worth paying where that top-end recall is the goal and a GPU is
on hand. This is the quantitative backbone of the deployment discussion in §12.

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
  and at 3B the router also edges ahead on symptom HIT@1 (+0.055, CI [+0.003, +0.105]).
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
  learning the link graph (a mid-size model already captures it; a linear layer on random character features also
  beats the baseline on it, §5.4), while symptom recall needs pretrained semantics that scale keeps improving. (Alternative — symptom just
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
- **Seeds.** Each router size is one LoRA run at seed 42, with no seed variance reported. The 0.5B→1.5B jump is far
  larger than plausible seed noise, but the exact magnitudes carry single-run uncertainty on top of the bootstrap
  CIs. Arm D has three seeds per size, except the fully trained 3.9M (one seed) and 10.1M (not run) models. Its
  intervals cover the sampling of queries, not the spread between seeds, which §5.4 reports separately.
- **The fully trained Arm D was not tuned.** Its learning rate and dropout were set in July, on runs whose
  convolutions were not learning (§5.4). It overfits early, and better regularisation could raise it. The results
  say that this recipe gains nothing from training the convolutions beyond 0.5M parameters, not that no recipe would.
- **Train and held-out questions come from the same generator.** A linear model on random character features can
  only pick up surface regularities of the questions. That it beats the baseline on associative queries suggests that
  part of this benchmark can be solved from wording shared between the training and held-out questions about a same
  note. No held-out question appears in train (§4.2), but this overlap in wording is not measured. It may also help
  the router, and it would be smaller with questions written by someone else.
- **DirectML.** The router (Arm B) was trained on the same GPU backend that broke Arm D. It does not use the
  faulty operation. On a small model with the same architecture and random weights, its DirectML gradients match
  the CPU ones (cosine ≈ 1.000). The check was not repeated on the real 0.5B–3B weights.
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

The cheapest arm to deploy is Arm D in its frozen form (§5.4): random character convolutions and one trained
linear layer, with 0.5–10M parameters in total. It beats the embedding baseline on associative two-hop recall
from 1.3M parameters up, and stays well below it on symptom queries. Because it is this simple, it suggests a
deployment the larger router cannot match: **adding a note to the memory on a laptop, on CPU alone.**

Querying is cheap too. Retrieval is a single CPU forward pass, **~2 ms/query** at 1.3M parameters (§5.5). That is
8× faster than the embedding baseline with 25× fewer FLOPs, where the router takes **minutes** per query on the
same CPU. Reading and writing could both run on a laptop without a GPU, which the 0.5–3B router cannot do.

**Why adding a note should be cheap.** The model has two parts:

- an **encoder** (the embedding and the convolutions) that turns a query into a fixed feature vector. In the
  frozen form it is random and is never trained, so a seed is enough to rebuild it;
- a **head** (one linear layer) that scores each of the *N* notes from that vector. Everything the model has
  learned is here.

Each note is exactly **one row** of the head's weight matrix (length = channels × number of kernel sizes, so
0.5–3.6k). Adding a note means **appending one row** and leaving the rest unchanged. Three ways to fit that row,
cheapest first:

1. **Prototype.** Encode a few example queries for the note (or just its title and summary) and average the
   feature vectors. No training, one forward pass.
2. **Closed-form ridge / least squares** on the features. Deterministic, no learning rate, a small matrix solve.
3. **A few SGD steps** on that row only.

All three are small enough for a laptop CPU.

**Caveats.**

- **None of this is measured.** The head was trained on all notes at once. A row fitted alone, against rows that
  were trained together, may be badly calibrated. Retrieval quality after a hot-add is the clearest next
  experiment for this arm.
- **Links have to be in the examples.** The associative skill of the frozen form comes from the query→note pairs
  seen by the head, including the questions and source-note summaries that should lead to the note. A row fitted
  only on the note's own title and summary has not seen any of them, so its two-hop reachability should stay weak
  until those pairs are added or the head is retrained. Retraining the head alone took between 2 and 30 minutes
  here, on a few CPU cores shared with other jobs.
- **An earlier version of this section was wrong on this point.** It placed the associative skill in a *trained*
  encoder. In the runs it was based on, the encoder had not been trained (§5.4).

This is close to the **fast / slow** split of the memory-in-weights literature (§8): a row added on the laptop,
then a periodic retraining of the head on all pairs. The parts have established names: **class-incremental
learning**, **linear probing**, **random features** and **prototypical networks**.

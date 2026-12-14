# Can a Small Model Learn the Index of a Personal Memory? Generative Routing versus Embedding Retrieval

**Emilien Devauchelle** · December 2026

## Abstract

A personal memory is a small set of linked notes that an assistant has to search. The usual index is an embedding model. We compare it with models that learn the index itself, on a synthetic corpus of 672 linked notes written in *franglais* (French prose with English technical terms). Four arms answer the same 1,031 held-out single-answer questions and 108 multi-answer questions: an embedding baseline (A, `multilingual-e5-small` with BM25), a generative router fine-tuned to score note identifiers (B, Qwen2.5 at 0.5B, 1.5B and 3B), query decomposition in front of either retriever (C), and a character-level CNN without pretraining (D), either with frozen random convolutions and one trained linear layer, or trained as a whole.

On associative questions, whose answer is a note *linked* to the one the question is about, the 1.5B router finds the right note in its top 10 far more often than the baseline (0.877 against 0.579, +0.299 [+0.245, +0.355]). Going to 3B adds no significant gain there (+0.016 [−0.019, +0.051]), while questions phrased as symptoms keep improving (+0.088 [+0.058, +0.119]). The baseline stays ahead on multi-answer coverage (0.677 against 0.579 and 0.590), and decomposing the query lowers coverage (0.598 and 0.562). A single linear layer trained on random character convolutions also beats the baseline on associative questions, from 1.3M parameters up (0.642, +0.063 [+0.010, +0.116]) and more clearly at 3.9M (0.684) and 10.1M (0.692). Training the convolutions too does not beat the baseline at any size tested. Without pretraining, symptom questions stay far below the baseline (0.316 to 0.429 against 0.669). The router costs about 3,000 to 6,000 times the compute of the baseline per query at 1.5B and 3B; the 1.3M CNN costs 25 times less. No arm reaches the precision target set for the study.

## 1. Questions

- **H1.** A fine-tuned generative router beats the embedding baseline, especially on associative and on multi-answer questions.
- **H2.** Recall stops improving beyond some model size on a corpus this small.

Both hypotheses concern Arm B. Arm C asks whether splitting a question helps multi-answer coverage. Arm D is a control that measures what can be reached without pretraining.

The study also sets an absolute target for every subset: HIT@1 above 0.80, and HIT@10 or coverage@10 above 0.999.

## 2. Setup

### 2.1 Corpus

The corpus has 672 synthetic notes in 28 topic clusters. Each note has a title, a summary, a short body, a type (lesson, reference, identity, feedback, user or journal) and a list of links to other notes. Twelve seed notes were distilled from a conversation with the owner of the memory, and a workflow of 28 Claude Sonnet agents expanded each cluster around them. It contains no real personal data.

Links are conceptual, for example from a problem to a lesson or from a concept to its use. There are 4.38 links per note on average, at most 6 out of a note and 16 into one. No link is broken and no note is isolated. Some links connect neighbouring clusters.

### 2.2 Training pairs and held-out questions

| Set | Content | Size |
|---|---|---:|
| Training, anchors | title → note, summary → note, and summary → each linked note | 4,284 |
| Training, questions | generated questions with their note | 4,345 |
| **Training, total** | | **8,629** |
| Held-out, symptom | a question describing note *N* through its symptoms, in other words than its title and summary; the answer is *N* | 656 |
| Held-out, associative | a question asked by someone in the situation of note *N*, whose answer is a linked note *B*; it quotes neither | 375 |
| Held-out, multi-answer | a question with several right notes, 4.75 on average | 108 |

The symptom and associative questions were written by Claude Sonnet agents. A disjoint 20% of them is held out and the rest is used for training. No held-out question appears in the training set, and every note has training pairs.

For associative questions, the source note *N* is removed from the candidates of every arm before scoring. The measure is therefore whether the arm reaches *B*, not whether it ranks *B* above the note the question comes from.

The multi-answer questions come from the link graph: 40 about a note and its neighbours, 28 about part of a cluster, and 40 across two bridged clusters.

### 2.3 Metrics and statistics

Single-answer questions are scored by HIT@k (the right note is in the top k) and MRR. Multi-answer questions are scored by coverage@k, the share of the right notes found in the top k. All arms use the same metric code.

Intervals are 95% percentile bootstrap intervals over questions. Comparisons between arms are paired: they resample the difference between two arms on the same question (2,000 resamples for Arms B and D). A difference is called significant when its interval excludes zero. Intervals are not corrected for multiple comparisons.

### 2.4 Hardware

Arm B was trained and run on one 16 GB AMD consumer GPU through DirectML. The baseline, the evaluation and Arm D run on CPU.

## 3. The four arms

**Arm A, embedding baseline.** Cosine similarity with `intfloat/multilingual-e5-small` [1, 2], using its `query:` and `passage:` prefixes, fused with BM25 [3]. The fusion weight is tuned on training pairs. The baseline has not been trained on this corpus or its links.

**Arm B, generative router.** A Qwen2.5 base model (0.5B, 1.5B or 3B) fine-tuned with LoRA for 4 epochs on the 8,629 training pairs to produce a note's identifier from a query, in the manner of a Differentiable Search Index [4]. At query time, all 672 identifiers are ranked by their length-normalised likelihood. The router can therefore only return notes that exist. Each size is one run, with seed 42.

**Arm C, query decomposition.** An instruction-tuned model (Qwen 3.5 9B) splits a multi-answer question into at most 5 sub-questions. Each one is sent to Arm A (C×A) or to the 1.5B router (C×B), and the results are merged by reciprocal rank fusion. The fusion constant was fixed in advance and not tuned on the test questions.

**Arm D, character-level CNN without pretraining.** A classifier in the style of Zhang et al. [5] reads the characters of a query (28 symbols: a to z, space and padding) and scores the 672 notes. It is made of a character embedding, parallel convolutions with max-pooling, and one linear layer. It is trained on the same pairs as the router. Two variants share this architecture:

- **Frozen.** The embedding and the convolutions keep their random initial values. Only the linear layer is trained.
- **Trained.** The whole network is trained.

Every run has 150 epochs, with a learning rate that decays linearly to zero, and keeps the checkpoint with the best HIT@10 on a 10% validation split of the training pairs. Scores are means over seeds 42, 43 and 44, except for the trained 3.9M model, which has one seed.

| Size | Total parameters | Trained parameters, frozen variant | Name in the code |
|---|---:|---:|---|
| 0.5M | 0.5M | 0.3M | `0.5M` |
| 1.3M | 1.3M | 0.7M | `2M` |
| 3.9M | 3.9M | 1.4M | `8M` |
| 10.1M | 10.1M | 2.4M | `16M` |

## 4. Results

### 4.1 Arm A: the baseline

| Subset | HIT@1 | HIT@4 | HIT@6 | HIT@10 | MRR |
|---|---:|---:|---:|---:|---:|
| Symptom (656) | 0.401 | 0.585 | 0.624 | 0.669 | 0.492 |
| Associative (375) | 0.275 | 0.459 | 0.509 | 0.579 | 0.374 |
| All single-answer (1,031) | 0.355 | 0.539 | 0.582 | 0.636 | 0.449 |

| Subset | cov@1 | cov@4 | cov@6 | cov@10 |
|---|---:|---:|---:|---:|
| Multi-answer (108) | 0.173 | 0.508 | 0.601 | 0.677 |

Associative questions are the hardest single-answer questions for the baseline.

### 4.2 Arm B: the router wins on associative questions from 1.5B

| Arm | Symptom HIT@1 | Symptom HIT@10 | Assoc. HIT@1 | Assoc. HIT@10 | Assoc. MRR | Multi-answer cov@10 |
|---|---:|---:|---:|---:|---:|---:|
| Baseline A | 0.401 | 0.669 | 0.275 | 0.579 | 0.374 | **0.677** [0.639, 0.718] |
| Router 0.5B | 0.178 | 0.593 | 0.245 | 0.640 | 0.360 | 0.493 [0.444, 0.544] |
| Router 1.5B | 0.364 | 0.794 | 0.499 | 0.877 | 0.617 | 0.579 [0.536, 0.623] |
| Router 3B | **0.456** | **0.883** | **0.515** | **0.893** | **0.647** | 0.590 [0.548, 0.632] |

*Bold marks the best arm in each column.*

Paired difference, router minus baseline:

| Subset and metric | 0.5B | 1.5B | 3B |
|---|---:|---:|---:|
| Associative HIT@1 | −0.029 [−0.091, +0.035] | **+0.224 [+0.160, +0.291]** | **+0.240 [+0.176, +0.307]** |
| Associative HIT@10 | +0.061 [0.000, +0.128] | **+0.299 [+0.245, +0.355]** | **+0.315 [+0.261, +0.371]** |
| Symptom HIT@1 | **−0.223 [−0.271, −0.178]** | −0.037 [−0.088, +0.015] | **+0.055 [+0.003, +0.105]** |
| Symptom HIT@10 | **−0.076 [−0.127, −0.027]** | **+0.125 [+0.079, +0.171]** | **+0.213 [+0.169, +0.258]** |

*Bold differences have an interval that excludes zero.*

- **At 0.5B the router does not beat the baseline on any subset.** It is not distinguishable from it on associative questions and is worse on the others.
- **At 1.5B it wins on associative questions**, at both depths, and on symptom HIT@10. Symptom HIT@1 is not distinguishable from the baseline.
- **At 3B it wins on all four single-answer measures.**
- **It stays below the baseline on multi-answer coverage at every size.**

H1 is supported for associative questions from 1.5B up, and not supported for multi-answer questions.

### 4.3 Arm B: size helps the two kinds of question differently

| Subset and metric | 3B minus 1.5B |
|---|---:|
| Associative HIT@1 | +0.016 [−0.037, +0.075] |
| Associative HIT@10 | +0.016 [−0.019, +0.051] |
| Symptom HIT@1 | **+0.092 [+0.050, +0.133]** |
| Symptom HIT@10 | **+0.088 [+0.058, +0.119]** |

![HIT@1 and HIT@10 of the router by model size, for associative and symptom questions](router_scaling.svg)

From 0.5B to 1.5B, HIT@10 rises significantly on both kinds of question (+0.237 on associative, +0.201 on symptom). From 1.5B to 3B, only symptom questions gain significantly. The associative interval still allows a gain of up to about 0.05 at HIT@10, but not one the size of the previous step. H2 is supported for associative questions and not for symptom questions over this range of sizes.

### 4.4 Arm C: decomposition lowers multi-answer coverage

| Configuration | cov@1 | cov@4 | cov@6 | cov@10 |
|---|---:|---:|---:|---:|
| A, whole question | 0.173 | 0.508 | 0.601 | 0.677 |
| C×A, decomposed, embedding baseline | 0.127 | 0.384 | 0.480 | 0.598 |
| C×B, decomposed, 1.5B router | 0.122 | 0.309 | 0.409 | 0.562 |
| A fused with C×B | 0.175 | 0.489 | 0.582 | 0.700 |

- **Decomposition alone scores lower than the whole question** with both retrievers, at every depth.
- **Adding the decomposed results to the baseline changes nothing significant**: +0.023 [−0.007, +0.054] at 10, −0.020 [−0.056, +0.015] at 6 and −0.019 [−0.052, +0.013] at 4.
- **There are fewer sub-questions than answers.** The decomposer writes 3.15 sub-questions on average for 4.75 right notes, and 94% of the questions have more right notes than sub-questions. Its sub-questions do cover the right topic clusters (about 0.98).
- **Questions across two clusters give the same picture.** On these 44 questions, the whole question scores 0.657, C×A 0.561 and C×B 0.559. The fused version is not distinguishable from the baseline (+0.027 [−0.017, +0.068]).

### 4.5 Arm D: random convolutions and one trained layer

Associative questions, HIT@10 as the mean over seeds with the range in brackets:

| Variant | Size | HIT@1 | HIT@10 | HIT@10 minus baseline |
|---|---|---:|---:|---:|
| Frozen | 0.5M | 0.257 | 0.538 [0.533–0.547] | −0.041 [−0.097, +0.014] |
| Frozen | 1.3M | 0.357 | 0.642 [0.632–0.651] | **+0.063 [+0.010, +0.116]** |
| Frozen | 3.9M | 0.392 | 0.684 [0.672–0.693] | **+0.105 [+0.047, +0.160]** |
| Frozen | 10.1M | 0.419 | 0.692 [0.677–0.715] | **+0.114 [+0.058, +0.168]** |
| Trained | 0.5M | 0.279 | 0.594 [0.568–0.611] | +0.015 [−0.041, +0.071] |
| Trained | 1.3M | 0.231 | 0.556 [0.520–0.595] | −0.023 [−0.075, +0.032] |
| Trained | 3.9M, one seed | 0.200 | 0.501 | **−0.077 [−0.139, −0.013]** |
| *Baseline A* | | 0.275 | 0.579 | |
| *Router 1.5B* | | 0.499 | 0.877 | **+0.299 [+0.245, +0.355]** |

![Associative HIT@10 of Arm D by size, for the frozen and the trained variant](arm_d_scaling.svg)

**The frozen variant beats the baseline from 1.3M parameters up.** It gains significantly from 1.3M to 3.9M (+0.042 [+0.020, +0.065]) and not from 3.9M to 10.1M (+0.009 [−0.012, +0.032]). It stays well below the 1.5B router.

**The trained variant does not beat the baseline at any size tested.** Against the frozen variant of the same size, it is better at 0.5M (+0.056 [+0.020, +0.092]), worse at 1.3M (−0.086 [−0.124, −0.048]) and worse at 3.9M (−0.182 [−0.230, −0.133], one seed). Its validation score peaks between epochs 5 and 36, then loses 6 to 9 points of HIT@10 by the end of training. The frozen variant reaches its best validation score between epochs 143 and 150.

Symptom and multi-answer questions:

| Variant | Size | Symptom HIT@10 | Symptom HIT@10 minus baseline | Multi-answer cov@10 |
|---|---|---:|---:|---:|
| Frozen | 0.5M | 0.316 | **−0.353 [−0.396, −0.311]** | 0.403 |
| Frozen | 1.3M | 0.397 | **−0.272 [−0.316, −0.228]** | 0.457 |
| Frozen | 3.9M | 0.429 | **−0.240 [−0.285, −0.195]** | 0.486 |
| Frozen | 10.1M | 0.425 | **−0.244 [−0.289, −0.198]** | 0.493 |
| Trained | 0.5M | 0.371 | **−0.298 [−0.340, −0.255]** | 0.431 |
| Trained | 1.3M | 0.342 | **−0.328 [−0.368, −0.287]** | 0.388 |
| Trained | 3.9M, one seed | 0.342 | **−0.328 [−0.375, −0.281]** | 0.395 |
| *Baseline A* | | 0.669 | | 0.677 |

Both variants are significantly below the baseline on symptom questions at every size, and lower on multi-answer coverage.

### 4.6 Cost per query

Compute is the number of floating-point operations of the forward passes for one query. Latency is the median time per query on the same CPU for every arm. Arms A and D are timed in full. The router is timed on 16 of the 672 identifiers and extrapolated, since its cost per identifier is constant.

| Arm | Assoc. HIT@10 | Compute | Relative to A | CPU latency | Relative to A |
|---|---:|---:|---:|---:|---:|
| D, frozen, 1.3M | 0.642 | 0.24 GFLOP | 0.04× | 1.96 ms | 0.12× |
| D, frozen, 3.9M | 0.684 | 0.96 GFLOP | 0.15× | 3.4 ms | 0.22× |
| D, frozen, 10.1M | 0.692 | 2.9 GFLOP | 0.44× | 8.7 ms | 0.55× |
| **A, baseline** | 0.579 | 6.6 GFLOP | 1× | 15.9 ms | 1× |
| B, router 0.5B | 0.640 | 6.4 TFLOP | ~1,000× | 42 s | ~2,700× |
| B, router 1.5B | 0.877 | 20 TFLOP | ~3,000× | 163 s | ~10,000× |
| B, router 3B | 0.893 | 40 TFLOP | ~6,000× | 319 s | ~20,000× |

The router's compute is a lower bound that assumes the query is encoded once and reused for every identifier. The implementation measured here encodes it again for each identifier, which costs about 4 times more and is what the latency column reflects. Training and indexing costs are not included for any arm.

The router runs the language model once per note, so its cost grows in proportion to the size of the memory. Arms A and D run their model once per query, whatever the number of notes.

On associative questions, the frozen CNN from 1.3M parameters up is both more accurate and cheaper than the baseline. This does not hold for symptom and multi-answer questions.

### 4.7 Distance to the target

| Subset and metric | Target | A | B 1.5B | B 3B |
|---|---:|---:|---:|---:|
| Symptom HIT@1 | 0.80 | 0.401 | 0.364 | 0.456 |
| Symptom HIT@10 | 0.999 | 0.669 | 0.794 | 0.883 |
| Associative HIT@1 | 0.80 | 0.275 | 0.499 | 0.515 |
| Associative HIT@10 | 0.999 | 0.579 | 0.877 | 0.893 |
| Multi-answer cov@10 | 0.999 | 0.677 | 0.579 | 0.590 |

No arm reaches the target on any subset.

## 5. Summary of findings

| Question | Result |
|---|---|
| H1, associative questions | Supported from 1.5B up |
| H1, multi-answer questions | Not supported at any size |
| H2, associative questions | Supported: no significant gain from 1.5B to 3B |
| H2, symptom questions | Not supported: significant gain from 1.5B to 3B |
| Does decomposition improve coverage? | No |
| Can a model without pretraining beat the baseline? | On associative questions, yes, with frozen random convolutions from 1.3M parameters up; on symptom questions, no |
| Is the absolute target reached? | No |

## 6. Limitations

- **The comparison is asymmetric.** Arms B and D are trained on the corpus and its links, and the baseline is not. The results show what learning the memory's links brings over a general embedder, not that generating identifiers is better than embedding in general.
- **One synthetic corpus.** The notes and questions are generated, in one language mix and at one size. Compared with the reference production system (about 0.76 HIT@1 on single answers, 0.26 to 0.48 coverage@10), the baseline finds these symptom questions harder and these multi-answer questions easier.
- **Training and held-out questions come from the same generator.** They may share wording about the same note. This overlap is not measured. It could help both learned arms, B and D, and a linear layer on random character features beating the baseline suggests that part of the associative set can be solved from surface wording.
- **The right answers of the associative questions were chosen by a language model.** Errors there add noise to the absolute scores of every arm.
- **Router seeds.** Each router size is a single run, so the spread between runs is unknown.
- **Arm D seeds.** The intervals cover the sampling of questions, not the spread between seeds. The trained variant has one seed at 3.9M and was not run at 10.1M; one run at 3.9M took 13 hours on CPU.
- **The trained variant of Arm D was not tuned.** It uses the same learning rate and dropout as the frozen variant and overfits early. The results describe this recipe, not the best a fully trained network could do.
- **The frozen variant may not have fully converged.** Its best epochs are at the very end of the schedule.
- **Arm B gradients were checked at small scale only.** On a small model with the same architecture and random weights, gradients computed through DirectML match those computed on CPU (cosine about 1.000). The check was not run on the 0.5B to 3B weights.
- **The multi-answer set is small.** It has 108 questions, of which 59% stay within one cluster. Only 44 span two clusters, which is where decomposition has the most to offer.

## 7. Data and code

The corpus, training pairs, prompts and configuration are in this repository. The metrics of every run reported here, the Arm C table and the paired tests of Arms B and D against the baseline are in [`results/results.json`](../results/results.json); the tests of Section 4.5 are under `verdict.arm_d_by_seed`. The comparisons between router sizes are in [`results/h2_scaling.md`](../results/h2_scaling.md). The figures are produced by `scripts/plot_router_scaling.py` and `scripts/plot_scaling.py`, and the costs by `scripts/estimate_cost.py` and `scripts/bench_latency.py`.

## References

1. Wang et al. (2022). *Text Embeddings by Weakly-Supervised Contrastive Pre-training.* arXiv:2212.03533.
2. Wang et al. (2024). *Multilingual E5 Text Embeddings: A Technical Report.* arXiv:2402.05672.
3. Robertson and Zaragoza (2009). *The Probabilistic Relevance Framework: BM25 and Beyond.* Foundations and Trends in Information Retrieval.
4. Tay et al. (2022). *Transformer Memory as a Differentiable Search Index.* arXiv:2202.06991.
5. Zhang, Zhao and LeCun (2015). *Character-level Convolutional Networks for Text Classification.* arXiv:1509.01626.

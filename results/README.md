# results/

| File | What it is | Made by |
|---|---|---|
| `results.json` | Every arm's metrics, the Arm C table and the paired tests of Arms B and D against the baseline | `scripts/aggregate_results.py` |
| `h2_scaling.md` | Router sizes compared with each other (0.5B, 1.5B, 3B) | paired bootstrap on `data/preds_router_*.jsonl` |
| `eval_armA.json`, `eval_router_*.json`, `eval_CxA*.json`, `eval_char_cnn_*.json` | One evaluation per run | `scripts/eval.py` |
| `char_train_*.json` | Settings, validation curve and duration of each Arm D run | `scripts/train_char_router.py` |
| `arm_c_analysis.json`, `compose_*_report.json`, `decompose_report.json` | Query decomposition | `scripts/arm_c_analysis.py`, `compose_c.py`, `decompose.py` |
| `cost_estimate.json`, `latency_cpu.json` | Compute and latency per query. Router latency is extrapolated from 16 of the 672 notes | `scripts/estimate_cost.py`, `bench_latency.py` |
| `corpus_stats.json`, `queries_report.json`, `multigold_report.json` | The corpus, the training and held-out questions, the multi-answer set | `scripts/assemble_corpus.py`, `process_queries.py`, `build_multigold.py` |

## Which Arm D runs are in the papers

The size in a file name is a label, not the exact parameter count: `0.5M`, `2M`, `8M` and `16M` have 0.5M, 1.3M, 3.9M and 10.1M parameters.

| Name | Variant | In the tables |
|---|---|---|
| `char_cnn_<size>_frozen_s<seed>` | Random frozen convolutions, trained linear layer | yes |
| `char_cnn_<size>_s<seed>` | Whole network trained | yes |
| `char_cnn_<size>` and `char_cnn_<size>_es`, no seed | Runs from July 2026 | no, see `paper/PAPER.md` §5.4 |

In `results.json`, the tests behind the tables are under `verdict.arm_d_by_seed`. `verdict.arm_d_paired_vs_baseline` tests each run separately, July included.

## Not used any more

- `augment_report.json`, also copied under `augment` in `results.json`, describes a first augmentation made with a local model. The published runs use the questions counted in `queries_report.json`: 4,345 training questions, 8,629 training pairs in total.
- `eval_char_cnn_8M_es.UNRELIABLE.json` is kept for the record and excluded from `results.json`.

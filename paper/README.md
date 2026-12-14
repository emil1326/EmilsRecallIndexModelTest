# paper/

| File | What it is |
|---|---|
| [`PAPER_results.md`](PAPER_results.md) | The short paper: setup, the four arms, results with intervals, limitations. Start here. |
| [`PAPER.md`](PAPER.md) | The full paper: the same results with the reasoning, related work, deployment discussion and the history of Arm D. Kept as it is. |
| `router_scaling.svg` | Arm B by model size, made by `scripts/plot_router_scaling.py` |
| `arm_d_scaling.svg` | Arm D by size, made by `scripts/plot_scaling.py` |

Both papers report the same scores and the same conclusions. The section numbers differ: Arm D is §5.4 in `PAPER.md` and §4.5 in `PAPER_results.md`, the costs are §5.5 and §4.6.

## Where the two differ

`PAPER.md` is left untouched, so these details are noted here instead.

| `PAPER.md` | `PAPER_results.md` | Why |
|---|---|---|
| 3B router minus baseline on symptom HIT@1: +0.055 [+0.006, +0.104] | +0.055 [+0.003, +0.105] | The second one is in `results/results.json`, which `scripts/aggregate_results.py` regenerates. The conclusion is the same. |
| The abstract gives the 0.5B to 3B routers a compute premium of about 3,000 to 6,000× | About 3,000 to 6,000× at 1.5B and 3B, about 1,000× at 0.5B | The cost table of `PAPER.md` (§5.5) has the right value for 0.5B. |
| Router latency presented as timed like the other arms | Timed on 16 of the 672 identifiers, then extrapolated | That is how `scripts/bench_latency.py` measures it. |
| §9 mentions evaluations marked `.UNRELIABLE` or `.SPURIOUS` | Not mentioned | One `.UNRELIABLE` file is left in `results/`. There is no `.SPURIOUS` file any more. |

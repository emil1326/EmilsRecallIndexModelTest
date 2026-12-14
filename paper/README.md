# paper/

| File | What it is |
|---|---|
| [`PAPER_results.md`](PAPER_results.md) | The short paper: setup, the four arms, results with intervals, limitations. Start here. |
| [`PAPER.md`](PAPER.md) | The full paper: the same results with the reasoning, related work, deployment discussion and the history of Arm D. |
| `router_scaling.svg` | Arm B by model size, made by `scripts/plot_router_scaling.py` |
| `arm_d_scaling.svg` | Arm D by size, made by `scripts/plot_scaling.py` |

Both papers report the same scores and the same conclusions. The section numbers differ: Arm D is §5.4 in `PAPER.md` and §4.5 in `PAPER_results.md`, the costs are §5.5 and §4.6.

## Where the two differ

| `PAPER.md` | `PAPER_results.md` | Why |
|---|---|---|
| §9 mentions evaluations marked `.UNRELIABLE` or `.SPURIOUS` | Not mentioned | One `.UNRELIABLE` file is left in `results/`. There is no `.SPURIOUS` file any more. |

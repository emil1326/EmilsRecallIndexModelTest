"""Render the Arm D scaling figure (associative HIT@10 vs parameters) as a standalone SVG, no matplotlib.

Two series, from the December 2026 runs: random frozen convolutions with a trained linear head
(results/eval_char_cnn_<size>_frozen_s<seed>.json) and the fully trained network
(results/eval_char_cnn_<size>_s<seed>.json). Small rings are single runs, large dots the mean over seeds;
a size with a single run is drawn as a large ring. Re-run to refresh when more runs finish.

Usage: python scripts/plot_scaling.py  ->  paper/arm_d_scaling.svg
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
PARAMS_M = {"0.5M": 0.5, "2M": 1.3, "8M": 3.9, "16M": 10.1}
REFS = [(0.893, "router 3B, 0.893", -2), (0.877, "router 1.5B, 0.877", 10),
        (0.640, "router 0.5B, 0.640", 4), (0.579, "baseline A, 0.579", 4)]     # associative HIT@10
SERIES = [("frozen", "_frozen", "#1f4fd6", "random convolutions, trained linear head"),
          ("trained", "", "#d9730d", "whole network trained")]
INK, MUTED = "#222", "#555"

W, H = 760, 460
L, R, T, B = 62, 138, 84, 52
X0, X1 = math.log10(0.4), math.log10(13)
Y0, Y1 = 0.45, 0.95


def px(pm): return L + (math.log10(pm) - X0) / (X1 - X0) * (W - L - R)
def py(v):  return H - B - (v - Y0) / (Y1 - Y0) * (H - T - B)


def runs(sz, mid):
    out = []
    for f in sorted(RES.glob(f"eval_char_cnn_{sz}{mid}_s[0-9]*.json")):
        out.append((f.stem.rsplit("_s", 1)[1], json.loads(f.read_text(encoding="utf-8"))["by_kind"]["assoc"]["hit@10"]))
    return out


def text(x, y, s, size=11, fill=MUTED, anchor="start", extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"{extra}>{s}</text>'


svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif" role="img" '
       f'aria-label="Associative HIT@10 of the character CNN by size, with random or trained convolutions">',
       f'<rect width="{W}" height="{H}" fill="white"/>',
       text(L, 24, "Arm D: associative HIT@10 by model size", 15, "#111", extra=' font-weight="600"')]
x = L + 5
for _, _, color, name in SERIES:                                             # legend
    svg += [f'<circle cx="{x}" cy="44" r="5" fill="{color}"/>', text(x + 11, 48, name, 12, INK)]
    x += 270
svg.append(text(L, 66, "Large dot: mean of 3 seeds. Small ring: one run. Large ring: size with a single run.", 11))

for v in (0.5, 0.6, 0.7, 0.8, 0.9):
    svg += [f'<line x1="{L}" y1="{py(v):.1f}" x2="{W-R}" y2="{py(v):.1f}" stroke="#eee"/>', text(L - 8, py(v) + 4, f"{v:.1f}", anchor="end")]
svg.append(f'<line x1="{L}" y1="{H-B}" x2="{W-R}" y2="{H-B}" stroke="#999"/>')
for p in PARAMS_M.values():
    svg.append(text(px(p), H - B + 18, f"{p}M", anchor="middle"))
svg.append(text((L + W - R) / 2, H - 10, "parameters (log scale)", 12, INK, "middle"))
svg.append(text(16, (T + H - B) / 2, "associative HIT@10", 12, INK, "middle", f' transform="rotate(-90 16 {(T+H-B)/2:.0f})"'))
for v, name, dy in REFS:
    base = name.startswith("baseline")
    svg += [f'<line x1="{L}" y1="{py(v):.1f}" x2="{W-R}" y2="{py(v):.1f}" stroke="{INK if base else "#999"}" '
            f'stroke-width="{1.6 if base else 1.2}" stroke-dasharray="6 4"/>',
            text(W - R + 6, py(v) + dy, name, 11, INK if base else MUTED)]

for key, mid, color, name in SERIES:
    pts = [(p, runs(sz, mid), sz) for sz, p in PARAMS_M.items() if runs(sz, mid)]
    means = [(p, sum(v for _, v in r) / len(r), len(r), sz) for p, r, sz in pts]
    svg.append('<polyline points="' + " ".join(f"{px(p):.1f},{py(m):.1f}" for p, m, _, _ in means)
               + f'" fill="none" stroke="{color}" stroke-width="2"/>')
    for p, r, sz in pts:
        if len(r) > 1:
            svg += [f'<circle cx="{px(p):.1f}" cy="{py(v):.1f}" r="3" fill="white" stroke="{color}" stroke-width="1.2">'
                    f'<title>{name}, {sz}, seed {s}: {v:.3f}</title></circle>' for s, v in r]
    for p, m, n, sz in means:
        fill = f'fill="{color}" stroke="white"' if n > 1 else f'fill="white" stroke="{color}"'
        svg += [f'<circle cx="{px(p):.1f}" cy="{py(m):.1f}" r="5.5" {fill} stroke-width="2"><title>{name}, {sz}: {m:.3f} ({n} run{"s" if n > 1 else ""})</title></circle>']
    # label above the series that is on top at this size, below the other one
    other = {sz: sum(v for _, v in runs(sz, o)) / len(runs(sz, o)) for sz in PARAMS_M for k, o, _, _ in SERIES if k != key and runs(sz, o)}
    for p, m, n, sz in means:
        top = m >= other.get(sz, -1)
        vs = [v for _, v in runs(sz, mid)]
        y = py(max(vs)) - 11 if top else py(min(vs)) + 20
        svg.append(text(px(p), y, f"{m:.3f}", 11.5, INK, "middle", ' stroke="white" stroke-width="3" paint-order="stroke"'))
    print(key, [(sz, round(m, 3), n) for _, m, n, sz in means])
svg.append("</svg>")

out = ROOT / "paper" / "arm_d_scaling.svg"
out.write_text("\n".join(svg), encoding="utf-8", newline="\n")
print(f"-> {out}")

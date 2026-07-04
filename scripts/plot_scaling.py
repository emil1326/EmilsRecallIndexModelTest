"""Render the Arm D char-CNN scaling curve (associative HIT@10 vs params) as a standalone SVG —
no matplotlib. Reads results/eval_char_cnn_*_es.json (converged / early-stopped) and the
eval_char_cnn_*.json (@50-epoch fixed-budget) points, draws them against the baseline and Qwen
reference lines. Re-run any time to refresh as more sizes finish.

Usage: python scripts/plot_scaling.py  ->  paper/arm_d_scaling.svg
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
PARAMS_M = {"0.5M": 0.5, "2M": 1.3, "8M": 3.9, "16M": 10.1, "32M": 19.0, "64M": 35.0}
BASELINE, QWEN05, QWEN15, QWEN3B = 0.579, 0.640, 0.877, 0.893   # associative HIT@10 references


def assoc_h10(path):
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    return d.get("by_kind", {}).get("assoc", {}).get("hit@10")


def collect(suffix):
    pts = []
    for sz, p in PARAMS_M.items():
        v = assoc_h10(RES / f"eval_char_cnn_{sz}{suffix}.json")
        if v is not None:
            pts.append((p, v, sz))
    return sorted(pts)


# plot geometry
W, H = 680, 440
L, R, T, B = 70, 30, 40, 60           # margins
x0, x1 = math.log10(0.4), math.log10(40)   # param axis (log10 Mparams)
y0, y1 = 0.0, 1.0


def px(pm): return L + (math.log10(pm) - x0) / (x1 - x0) * (W - L - R)
def py(v):  return H - B - (v - y0) / (y1 - y0) * (H - T - B)


def polyline(pts, color, dash="", width=2.5):
    if len(pts) < 2:
        return ""
    d = " ".join(f"{px(p):.1f},{py(v):.1f}" for p, v, _ in pts)
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}"{da}/>'


def dots(pts, color, label=True):
    s = []
    for p, v, sz in pts:
        s.append(f'<circle cx="{px(p):.1f}" cy="{py(v):.1f}" r="4.5" fill="{color}"/>')
        if label:
            s.append(f'<text x="{px(p):.1f}" y="{py(v)-10:.1f}" font-size="11" fill="{color}" '
                     f'text-anchor="middle">{v:.3f}</text>')
    return "".join(s)


conv = collect("_es")
fixed = collect("")     # @50-epoch (non-_es) — these are undertrained refs
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif">']
svg.append(f'<rect width="{W}" height="{H}" fill="white"/>')
# axes
svg.append(f'<line x1="{L}" y1="{H-B}" x2="{W-R}" y2="{H-B}" stroke="#333"/>')
svg.append(f'<line x1="{L}" y1="{T}" x2="{L}" y2="{H-B}" stroke="#333"/>')
# y gridlines / ticks
for v in [0, 0.2, 0.4, 0.6, 0.8, 1.0]:
    svg.append(f'<line x1="{L}" y1="{py(v):.1f}" x2="{W-R}" y2="{py(v):.1f}" stroke="#eee"/>')
    svg.append(f'<text x="{L-8}" y="{py(v)+4:.1f}" font-size="11" fill="#555" text-anchor="end">{v:.1f}</text>')
# x ticks (Mparams)
for p in [0.5, 1, 2, 5, 10, 20]:
    svg.append(f'<text x="{px(p):.1f}" y="{H-B+18}" font-size="11" fill="#555" text-anchor="middle">{p}M</text>')
# Qwen router "pretrained ceiling" as a shaded BAND (1.5B 0.877 -> 3B 0.893, the H2 plateau)
svg.append(f'<rect x="{L}" y="{py(QWEN3B):.1f}" width="{W-L-R}" height="{py(QWEN15)-py(QWEN3B):.1f}" '
           f'fill="#2e7d32" opacity="0.12"/>')
for y in (QWEN15, QWEN3B):
    svg.append(f'<line x1="{L}" y1="{py(y):.1f}" x2="{W-R}" y2="{py(y):.1f}" stroke="#2e7d32" '
               f'stroke-width="1.2" stroke-dasharray="6 4" opacity="0.75"/>')
svg.append(f'<text x="{W-R}" y="{py(QWEN3B)-4:.1f}" font-size="10.5" fill="#2e7d32" text-anchor="end">'
           f'Qwen router 1.5B–3B (0.877–0.893) — pretrained ceiling</text>')
# reference lines: baseline (the bar Arm D beats) + Qwen-0.5B (a pretrained model the char-CNN matches)
for y, c, lab in [(BASELINE, "#d1495b", "embedding baseline (0.579)"),
                  (QWEN05, "#8a8a00", "Qwen-0.5B router (0.640)")]:
    svg.append(f'<line x1="{L}" y1="{py(y):.1f}" x2="{W-R}" y2="{py(y):.1f}" stroke="{c}" '
               f'stroke-width="1.5" stroke-dasharray="6 4" opacity="0.8"/>')
    svg.append(f'<text x="{W-R}" y="{py(y)-4:.1f}" font-size="10.5" fill="{c}" text-anchor="end">{lab}</text>')
# series
svg.append(polyline(fixed, "#9aa0ff", dash="5 4", width=2))
svg.append(dots(fixed, "#7a82e0", label=False))
svg.append(polyline(conv, "#1f4fd6", width=2.8))
svg.append(dots(conv, "#1f4fd6"))
# labels + title + legend
svg.append(f'<text x="{(W)/2:.0f}" y="20" font-size="15" font-weight="600" fill="#111" text-anchor="middle">'
           f'Arm D — from-scratch char-CNN: associative HIT@10 vs. size</text>')
svg.append(f'<text x="{(W)/2:.0f}" y="36" font-size="11" fill="#555" text-anchor="middle">'
           f'no pretraining, yet it beats the embedding baseline — the associative win is the routing '
           f'formulation, not pretrained semantics</text>')
svg.append(f'<text x="{(W)/2:.0f}" y="{H-8}" font-size="12" fill="#333" text-anchor="middle">parameters (log scale)</text>')
svg.append(f'<text x="16" y="{H/2:.0f}" font-size="12" fill="#333" text-anchor="middle" '
           f'transform="rotate(-90 16 {H/2:.0f})">associative HIT@10</text>')
svg.append(f'<circle cx="{L+12}" cy="{T+2}" r="4.5" fill="#1f4fd6"/><text x="{L+22}" y="{T+6}" font-size="11" fill="#333">converged (early-stopped)</text>')
svg.append(f'<circle cx="{L+12}" cy="{T+20}" r="4.5" fill="#7a82e0"/><text x="{L+22}" y="{T+24}" font-size="11" fill="#333">@50 ep (fixed budget, undertrained)</text>')
svg.append("</svg>")

out = ROOT / "paper" / "arm_d_scaling.svg"
out.write_text("\n".join(svg), encoding="utf-8")
print(f"-> {out}")
print(f"  converged points: {[(s, round(v,3)) for _, v, s in conv]}")
print(f"  @50ep points:     {[(s, round(v,3)) for _, v, s in fixed]}")

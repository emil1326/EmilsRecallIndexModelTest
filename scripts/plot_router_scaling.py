"""Render the Arm B router scaling curve (0.5B -> 1.5B -> 3B) as a standalone SVG — no matplotlib.

The H2 figure: it shows the DISSOCIATION. Associative recall climbs steeply 0.5B->1.5B then FLATTENS
1.5B->3B (diminishing returns); symptom recall keeps climbing at 3B. Reads results/eval_router_*.json so
it always reflects the committed numbers. Baseline (e5+bm25) drawn as reference lines.

Usage: python scripts/plot_router_scaling.py  ->  paper/router_scaling.svg
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
SIZES = {"0.5B": 0.49, "1.5B": 1.54, "3B": 3.09}   # actual Qwen2.5 param counts (B)


def load(size):
    p = RES / f"eval_router_{size}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def series(kind, metric):
    pts = []
    for sz, pb in SIZES.items():
        d = load(sz)
        if d is None:
            continue
        v = d.get("by_kind", {}).get(kind, {}).get(metric)
        if v is not None:
            pts.append((pb, v, sz))
    return sorted(pts)


# baseline references (from eval_armA.json)
base = json.loads((RES / "eval_armA.json").read_text(encoding="utf-8")).get("by_kind", {})
B_assoc10 = base.get("assoc", {}).get("hit@10")
B_symp10 = base.get("symptom", {}).get("hit@10")

# geometry
W, H = 680, 460
L, R, T, B = 70, 150, 44, 62
x0, x1 = math.log10(0.4), math.log10(4.0)
y0, y1 = 0.0, 1.0


def px(pb): return L + (math.log10(pb) - x0) / (x1 - x0) * (W - L - R)
def py(v):  return H - B - (v - y0) / (y1 - y0) * (H - T - B)


def line(pts, color, dash="", width=2.6):
    if len(pts) < 2:
        return ""
    d = " ".join(f"{px(p):.1f},{py(v):.1f}" for p, v, _ in pts)
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}"{da}/>'


def dots(pts, color, dy=-9):
    s = []
    for p, v, _ in pts:
        s.append(f'<circle cx="{px(p):.1f}" cy="{py(v):.1f}" r="4.2" fill="{color}"/>')
        s.append(f'<text x="{px(p):.1f}" y="{py(v)+dy:.1f}" font-size="10.5" fill="{color}" '
                 f'text-anchor="middle">{v:.3f}</text>')
    return "".join(s)


ASSOC, SYMP = "#1f4fd6", "#d1495b"   # blue = associative, red = symptom
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif">']
svg.append(f'<rect width="{W}" height="{H}" fill="white"/>')
# axes
svg.append(f'<line x1="{L}" y1="{H-B}" x2="{W-R}" y2="{H-B}" stroke="#333"/>')
svg.append(f'<line x1="{L}" y1="{T}" x2="{L}" y2="{H-B}" stroke="#333"/>')
for v in [0, 0.2, 0.4, 0.6, 0.8, 1.0]:
    svg.append(f'<line x1="{L}" y1="{py(v):.1f}" x2="{W-R}" y2="{py(v):.1f}" stroke="#eee"/>')
    svg.append(f'<text x="{L-8}" y="{py(v)+4:.1f}" font-size="11" fill="#555" text-anchor="end">{v:.1f}</text>')
for sz, pb in SIZES.items():
    svg.append(f'<text x="{px(pb):.1f}" y="{H-B+18}" font-size="11" fill="#555" text-anchor="middle">{sz}</text>')
# baseline reference lines
for y, c, lab in [(B_assoc10, ASSOC, f"baseline assoc ({B_assoc10:.3f})"),
                  (B_symp10, SYMP, f"baseline symptom ({B_symp10:.3f})")]:
    svg.append(f'<line x1="{L}" y1="{py(y):.1f}" x2="{W-R}" y2="{py(y):.1f}" stroke="{c}" '
               f'stroke-width="1.3" stroke-dasharray="3 4" opacity="0.55"/>')
    svg.append(f'<text x="{W-R+6}" y="{py(y)+3:.1f}" font-size="9.5" fill="{c}" opacity="0.85">{lab}</text>')
# series: HIT@10 solid, HIT@1 dashed
a10, a1 = series("assoc", "hit@10"), series("assoc", "hit@1")
s10, s1 = series("symptom", "hit@10"), series("symptom", "hit@1")
# assoc labels ABOVE the point, symptom labels BELOW — separates blue/red everywhere so the
# near-coincident 3B HIT@10 points (assoc 0.893 vs symptom 0.883) don't collide.
for pts, col, dash, dy in [(a10, ASSOC, "", -9), (a1, ASSOC, "5 4", -9),
                           (s10, SYMP, "", 16), (s1, SYMP, "5 4", 16)]:
    svg.append(line(pts, col, dash=dash))
    svg.append(dots(pts, col, dy=dy))
# shade the 1.5B->3B step to call out where assoc flattens
svg.append(f'<rect x="{px(1.54):.1f}" y="{T}" width="{px(3.09)-px(1.54):.1f}" height="{H-B-T}" '
           f'fill="#000" opacity="0.03"/>')
svg.append(f'<text x="{(px(1.54)+px(3.09))/2:.0f}" y="{T+12}" font-size="10" fill="#888" '
           f'text-anchor="middle">assoc flat · symptom climbs</text>')
# title + axis labels
svg.append(f'<text x="{(L+W-R)/2:.0f}" y="24" font-size="15" font-weight="600" fill="#111" '
           f'text-anchor="middle">Arm B router scaling — the H2 dissociation</text>')
svg.append(f'<text x="{(L+W-R)/2:.0f}" y="{H-8}" font-size="12" fill="#333" text-anchor="middle">'
           f'base-model size (log scale)</text>')
svg.append(f'<text x="16" y="{H/2:.0f}" font-size="12" fill="#333" text-anchor="middle" '
           f'transform="rotate(-90 16 {H/2:.0f})">HIT@k (held-out)</text>')
# legend
lx, ly = W - R + 6, T + 44
leg = [("assoc HIT@10", ASSOC, ""), ("assoc HIT@1", ASSOC, "5 4"),
       ("symptom HIT@10", SYMP, ""), ("symptom HIT@1", SYMP, "5 4")]
for i, (lab, col, dash) in enumerate(leg):
    yy = ly + i * 17
    da = f' stroke-dasharray="{dash}"' if dash else ""
    svg.append(f'<line x1="{lx}" y1="{yy}" x2="{lx+20}" y2="{yy}" stroke="{col}" stroke-width="2.6"{da}/>')
    svg.append(f'<text x="{lx+25}" y="{yy+4}" font-size="10.5" fill="#333">{lab}</text>')
svg.append("</svg>")

out = ROOT / "paper" / "router_scaling.svg"
out.write_text("\n".join(svg), encoding="utf-8")
print(f"-> {out}")
for lab, pts in [("assoc H@10", a10), ("assoc H@1", a1), ("symptom H@10", s10), ("symptom H@1", s1)]:
    print(f"  {lab:<12} {[(s, round(v,3)) for _, v, s in pts]}")

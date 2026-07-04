"""SAFE diagnostic: which optimizer keeps the char-CNN step 100% on GPU (no CPU fallback)?

IMPORTANT: PyTorch's DML fallback warning is WARN-ONCE per process — so you MUST test one optimizer per
FRESH process, else only the first shows the warning and the rest look clean but aren't. Run via:
  for o in adamw_foreach adamw_single adam sgd manual; do .venv-dml/Scripts/python scripts/test_optimizer_dml.py $o; done

Tiny model, a few steps — safe (≤2M-class sizes proved stable on GPU).
"""
import re
import sys
import warnings

import torch
import torch_directml
import torch.nn as nn

dev = torch_directml.device()


def build():
    torch.manual_seed(0)
    return nn.Sequential(nn.Conv1d(64, 128, 3, padding=1), nn.ReLU(), nn.Flatten(),
                         nn.Linear(128 * 100, 50)).to(dev)


@torch.no_grad()
def manual_adamw_step(params, state, lr=1e-3, b1=0.9, b2=0.999, eps=1e-8, wd=0.01):
    """AdamW WITHOUT lerp — plain mul_/add_/addcmul_/addcdiv_ (all DML-supported)."""
    for p in params:
        if p.grad is None:
            continue
        st = state.setdefault(id(p), {"step": 0, "m": torch.zeros_like(p), "v": torch.zeros_like(p)})
        st["step"] += 1
        p.mul_(1 - lr * wd)
        st["m"].mul_(b1).add_(p.grad, alpha=1 - b1)
        st["v"].mul_(b2).addcmul_(p.grad, p.grad, value=1 - b2)
        bc1, bc2 = 1 - b1 ** st["step"], 1 - b2 ** st["step"]
        p.addcdiv_(st["m"] / bc1, (st["v"] / bc2).sqrt_().add_(eps), value=-lr)


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "adamw_foreach"
    m = build()
    x = torch.randn(8, 64, 100).to(dev)
    st = {}
    opt = {
        "adamw_foreach": lambda: torch.optim.AdamW(m.parameters(), lr=1e-3, foreach=True),
        "adamw_single": lambda: torch.optim.AdamW(m.parameters(), lr=1e-3, foreach=False),
        "adam": lambda: torch.optim.Adam(m.parameters(), lr=1e-3, foreach=False),
        "sgd": lambda: torch.optim.SGD(m.parameters(), lr=1e-3, momentum=0.9),
        "manual": None,
    }[which]
    o = opt() if opt else None
    with warnings.catch_warnings(record=True) as rec:
        warnings.simplefilter("always")
        for _ in range(4):
            m.zero_grad()
            m(x).sum().backward()
            if o:
                o.step()
            else:
                manual_adamw_step(list(m.parameters()), st)
    fb = [str(w.message) for w in rec if "fall back" in str(w.message).lower()
          or "not currently supported" in str(w.message).lower()]
    ops = sorted({o2 for mm in fb for o2 in re.findall(r"aten::[\w.]+", mm)})
    print(f"{which:<16} CPU-fallback: {'YES -> ' + ', '.join(ops) if fb else 'NONE (100% GPU)'}", flush=True)


if __name__ == "__main__":
    main()

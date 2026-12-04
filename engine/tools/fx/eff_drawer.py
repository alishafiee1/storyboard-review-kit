# -*- coding: utf-8 -*-
"""The next picture slides over like a pulled drawer (ported from mimo fx_layers.py: transition 'drawer'). Exported as a small rendered clip."""
from . import backend
from .base import clamp, p_float, smooth

META = {"id": "drawer", "category": "transition", "type": "live", "title_fa": "باز شدن کشو", "title_en": "Drawer slide",
        "params": {"shadow": p_float("سایه", 0.4, 0.0, 0.8)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"shadow": 0.6}}


def blend(a, b, p, params):
    np = backend.need_pil_np()[0]
    p = clamp(p)
    if p <= 0:
        return a.copy()
    if p >= 1:
        return b.copy()
    A, B = a.astype(np.float32), b.astype(np.float32)
    h, w = A.shape[:2]
    u, sd = smooth(p), params["shadow"]
    out = A * (1 - 0.35 * u)
    sh = int(w * 0.18 * u)
    if sh > 0:
        out[:, :w - sh] = A[:, sh:] * (1 - 0.35 * u)
    x0 = int(w * (1 - u))
    if x0 < w:
        out[:, x0:] = B[:, :w - x0]
        for i in range(min(40, x0)):  # soft shadow left of the sliding picture
            out[:, x0 - 1 - i] *= 1 - sd * (1 - i / 40.0) * (1 - u * 0.4)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)

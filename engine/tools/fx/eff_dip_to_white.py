# -*- coding: utf-8 -*-
"""Dip to white: shot A fades into white, then shot B comes out of it. In Premiere: a Cross Dissolve item (the white dip is described in the report)."""
from . import backend
from .base import clamp, p_float

META = {"id": "dip_to_white", "category": "transition", "type": "live", "title_fa": "دیپ به سفید", "title_en": "Dip to white",
        "params": {"hold": p_float("ماندن روی سفید", 0.0, 0.0, 0.6)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"hold": 0.2}}


def blend(a, b, p, params):
    np = backend.need_pil_np()[0]
    p = clamp(p)
    if p <= 0:
        return a.copy()
    if p >= 1:
        return b.copy()
    h = params["hold"]
    lo, hi = 0.5 - h / 2, 0.5 + h / 2
    if p < lo:
        f, src = p / max(lo, 1e-6), a
    elif p > hi:
        f, src = (1 - p) / max(1 - hi, 1e-6), b
    else:
        return np.full(a.shape, 255, dtype=np.uint8)
    return np.clip(np.rint(src.astype(np.float32) * (1 - f) + 255.0 * f), 0, 255).astype(np.uint8)

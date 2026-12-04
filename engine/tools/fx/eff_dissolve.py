# -*- coding: utf-8 -*-
"""Cross dissolve between two shots (ported from mimo fx_layers.py: transition 'dissolve'). In Premiere: a Cross Dissolve transition item."""
from . import backend
from .base import clamp, p_choice

META = {"id": "dissolve", "category": "transition", "type": "live", "title_fa": "کراس‌دیزالو", "title_en": "Cross dissolve",
        "params": {"curve": p_choice("منحنی", "linear", ("linear", "smooth"))},
        "backend": "pillow_numpy", "fallback": False, "sample": {"curve": "smooth"}}


def blend(a, b, p, params):
    np = backend.need_pil_np()[0]
    p = clamp(p)
    if p <= 0:
        return a.copy()
    if p >= 1:
        return b.copy()
    if params["curve"] == "smooth":
        p = p * p * (3 - 2 * p)
    return np.clip(np.rint(a.astype(np.float32) * (1 - p) + b.astype(np.float32) * p), 0, 255).astype(np.uint8)

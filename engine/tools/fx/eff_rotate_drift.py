# -*- coding: utf-8 -*-
"""A slow gentle sway (tilt) of the picture. Live: Basic Motion rotation keyframes plus a small scale so the corners never show."""
import math

from .base import TAU, p_float

META = {"id": "rotate_drift", "category": "motion", "type": "live", "title_fa": "تاب آرام تصویر", "title_en": "Rotate drift",
        "params": {"angle": p_float("زاویه (درجه)", 1.2, 0.0, 8.0), "period": p_float("طول یک رفت‌وبرگشت (ثانیه)", 6.0, 1.0, 30.0)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"angle": 5.0}}
STEP = 0.25


def keyframes(params, dur, fps):
    dur = max(float(dur), 1.0 / fps)
    n = max(2, int(dur / STEP) + 1)
    cover = 1.0 + params["angle"] * 0.03  # a still turned by a few degrees shows its corners; this scale hides them
    out = []
    for i in range(n):
        when = dur * i / (n - 1)
        out.append({"param": "rotation", "when": when, "value": params["angle"] * math.sin(TAU * when / params["period"]), "interp": "linear"})
        out.append({"param": "scale", "when": when, "value": cover, "interp": "linear"})
    return out

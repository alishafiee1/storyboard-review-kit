# -*- coding: utf-8 -*-
"""Brightness, contrast, saturation and warmth in one grade. All parameters at their default = the picture unchanged."""
from . import backend
from .base import p_float

META = {"id": "color_grade", "category": "light_color", "type": "baked", "title_fa": "تصحیح رنگ", "title_en": "Color grade",
        "params": {"brightness": p_float("روشنایی", 0.0, -1.0, 1.0), "contrast": p_float("کنتراست", 1.0, 0.3, 2.0),
                   "saturation": p_float("اشباع رنگ", 1.0, 0.0, 2.0), "warmth": p_float("گرمی رنگ", 0.0, -1.0, 1.0)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"brightness": 0.2, "contrast": 1.3, "saturation": 1.5, "warmth": 0.5}}


def render(frame, t, params, ctx):
    np = backend.need_pil_np()[0]
    p = params
    if p["brightness"] == 0 and p["contrast"] == 1 and p["saturation"] == 1 and p["warmth"] == 0:
        return frame.copy()
    f = frame.astype(np.float32)
    f = (f - 128.0) * p["contrast"] + 128.0 + p["brightness"] * 128.0
    gray = (f * np.array([0.299, 0.587, 0.114], dtype=np.float32)).sum(axis=2, keepdims=True)
    f = gray + (f - gray) * p["saturation"]
    f = f + np.array([1.0, 0.0, -1.0], dtype=np.float32) * (p["warmth"] * 30.0)
    return np.clip(np.rint(f), 0, 255).astype(np.uint8)

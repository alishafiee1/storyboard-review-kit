# -*- coding: utf-8 -*-
"""Blur everything except a round focus area: that area stays exactly as sharp as the original."""
from . import backend
from .base import p_float

META = {"id": "blur_focus", "category": "light_color", "type": "baked", "title_fa": "محو اطراف (فوکوس)", "title_en": "Focus blur",
        "params": {"blur": p_float("شدت محو", 6.0, 0.0, 30.0), "x": p_float("مرکز فوکوس (افقی)", 0.5, 0.0, 1.0), "y": p_float("مرکز فوکوس (عمودی)", 0.5, 0.0, 1.0),
                   "radius": p_float("اندازهٔ ناحیهٔ واضح", 0.3, 0.05, 1.0)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"blur": 12.0, "radius": 0.15}}


def render(frame, t, params, ctx):
    np, Image = backend.need_pil_np()
    from PIL import ImageFilter
    if params["blur"] <= 0:
        return frame.copy()
    h, w = frame.shape[:2]
    soft = np.asarray(Image.fromarray(frame).filter(ImageFilter.GaussianBlur(params["blur"] * h / 1080.0 * 2)), dtype=np.float32)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((x - params["x"] * w) / h) ** 2 + ((y - params["y"] * h) / h) ** 2)
    m = np.clip((d - params["radius"]) / 0.25, 0, 1)[..., None]
    return np.clip(np.rint(frame.astype(np.float32) * (1 - m) + soft * m), 0, 255).astype(np.uint8)

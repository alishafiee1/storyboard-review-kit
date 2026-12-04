# -*- coding: utf-8 -*-
"""Dark soft corners; the middle of the picture is left exactly as it is (ported from mimo fx_layers.py: vignette_alpha)."""
import math

from . import backend
from .base import p_float

META = {"id": "vignette", "category": "light_color", "type": "baked", "title_fa": "وینیت (تاریکی گوشه‌ها)", "title_en": "Vignette",
        "params": {"strength": p_float("شدت", 0.42, 0.0, 1.0), "start": p_float("شروع از مرکز", 0.45, 0.1, 0.9)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"strength": 0.9}}


def mask(size, strength, start):
    np = backend.need_pil_np()[0]
    w, h = size
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2) / math.sqrt(2)
    return np.clip((r - start) / max(1e-3, 1 - start), 0, 1) ** 2 * strength


def render(frame, t, params, ctx):
    np = backend.need_pil_np()[0]
    h, w = frame.shape[:2]
    a = mask((w, h), params["strength"], params["start"])[..., None]
    return np.clip(np.rint(frame.astype(np.float32) * (1 - a)), 0, 255).astype(np.uint8)

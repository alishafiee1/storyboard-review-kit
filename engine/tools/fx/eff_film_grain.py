# -*- coding: utf-8 -*-
"""Film grain. A new noise pattern every frame, but a pure function of (seed, frame number): the same input always gives the same pixels."""
from . import backend
from .base import p_float, p_int

META = {"id": "film_grain", "category": "texture", "type": "baked", "title_fa": "دانهٔ فیلم", "title_en": "Film grain",
        "params": {"strength": p_float("شدت", 0.25, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"strength": 0.8}}


def render(frame, t, params, ctx):
    np = backend.need_pil_np()[0]
    h, w = frame.shape[:2]
    n = int(round(t * (ctx or {}).get("fps", 25)))
    noise = np.random.default_rng(int(params["seed"]) * 100003 + n).standard_normal((h, w, 1)).astype(np.float32)
    return np.clip(np.rint(frame.astype(np.float32) + noise * (params["strength"] * 40.0)), 0, 255).astype(np.uint8)

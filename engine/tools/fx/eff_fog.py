# -*- coding: utf-8 -*-
"""Two layers of mist sliding in opposite directions; the tile wraps exactly once per loop (ported from mimo fx_layers.py: _soft_layer 'fog')."""
from . import _pcore as P
from .base import p_float, p_int, rng

META = {"id": "fog", "category": "particles", "type": "live", "title_fa": "مه ملایم", "title_en": "Soft fog",
        "params": {"density": p_float("غلظت", 0.30, 0.05, 0.8), "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 3, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"density": 0.7}}
COLOR = (232, 236, 244)


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u = P.unit(t)
    sw, sh = max(8, w // 4), max(8, h // 4)
    y = np.mgrid[0:sh, 0:sw].astype(np.float32)[0] / sh
    r = rng(np, params["seed"], "fog")
    a = np.zeros((sh, sw), dtype=np.float32)
    for k, direction in ((1, 1), (2, -1)):
        n = Image.fromarray((r.random((max(4, sh // 8), max(4, sw // 8))) * 255).astype(np.uint8)).resize((sw, sh), Image.BICUBIC)
        a += np.roll(np.asarray(n, dtype=np.float32) / 255.0, int(direction * u * k * sw), axis=1) / 2
    a = np.clip((a - 0.35) * 1.8, 0, 1) * params["density"] * (0.5 + 0.5 * y) * params["opacity"]
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6 * h / 1080.0))
    return P.to_rgba(np.asarray(img, dtype=np.float32) / 255.0, COLOR, size)

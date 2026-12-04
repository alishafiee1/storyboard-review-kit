# -*- coding: utf-8 -*-
"""Floating dust motes in warm light (ported from mimo fx_layers.py: particles_alpha 'dust')."""
import math

from . import _pcore as P
from .base import TAU, p_float, p_int, rng

META = {"id": "dust", "category": "particles", "type": "live", "title_fa": "گرد و غبار معلق", "title_en": "Floating dust",
        "params": {"count": p_int("تعداد", 90, 5, 300), "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 200}}
COLOR = (255, 232, 185)


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc = P.unit(t), h / 1080.0 * max(1.0, w / 640.0 * 0.5)
    n = int(params["count"])
    r = rng(np, params["seed"], "dust")
    fx_, fy_, fa_, fk_, fm_, fph_ = r.random(n), r.random(n), r.random(n), r.integers(1, 4, n), r.integers(1, 4, n), r.random(n) * TAU
    al = Image.new("L", size, 0)
    da = ImageDraw.Draw(al)
    for i in range(n):
        x = ((fx_[i] + 0.02 * math.sin(TAU * fm_[i] * u + fph_[i])) % 1) * w
        y = ((fy_[i] - fk_[i] * u) % 1) * h
        rad = (1.8 + 4.2 * fa_[i]) * sc
        tw = 0.6 + 0.4 * math.sin(TAU * fm_[i] * u + fph_[i])
        da.ellipse([x - rad, y - rad, x + rad, y + rad], fill=int(255 * min(1.0, 0.85 * tw * params["opacity"])))
    a, c = P.alpha_only(al, 1.2 * h / 1080.0, COLOR)
    return P.to_rgba(a, c, size)

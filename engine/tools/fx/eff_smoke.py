# -*- coding: utf-8 -*-
"""Soft puffs of smoke or steam rising from a point (ported from mimo fx_effects.py: smoke_puffs and steam)."""
import math

from . import _pcore as P
from .base import TAU, p_choice, p_float, p_int, rng

META = {"id": "smoke", "category": "particles", "type": "live", "title_fa": "دود و بخار", "title_en": "Smoke / steam",
        "params": {"style": p_choice("حالت", "smoke", ("smoke", "steam")), "x": p_float("جای منبع (افقی)", 0.5, 0.0, 1.0), "y": p_float("جای منبع (عمودی)", 0.6, 0.0, 1.0),
                   "count": p_int("تعداد", 6, 1, 20), "rise": p_float("ارتفاع", 0.18, 0.02, 0.8), "drift": p_float("کج شدن", -0.05, -0.3, 0.3),
                   "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 12, "opacity": 1.0, "rise": 0.4}}


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc, op = P.unit(t), h / 1080.0, params["opacity"]
    smoke = params["style"] == "smoke"
    r = rng(np, params["seed"], "smoke_puffs" if smoke else "steam")
    n, x0, y0, H, drift = int(params["count"]), params["x"], params["y"], params["rise"], params["drift"]
    mx = 0.10 if smoke else 0.16
    al = Image.new("L", (max(2, w // 2), max(2, h // 2)), 0)
    da = ImageDraw.Draw(al)
    p0, ph = np.arange(n) / n, r.random(n) * TAU
    for i in range(n):
        a = (u + p0[i]) % 1.0
        x = (x0 + drift * a + 0.01 * math.sin(TAU * a * 1.5 + ph[i])) * w / 2
        y = (y0 - a * H) * h / 2
        rad = (0.010 + 0.035 * a) * h / 2 * (1.0 if smoke else 0.8)
        v = math.sin(math.pi * a) * mx * op
        da.ellipse([x - rad, y - rad * 1.2, x + rad, y + rad * 1.2], fill=int(255 * min(1.0, v * 3)))
    al = al.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(8 * sc))
    return P.to_rgba(np.asarray(al, dtype=np.float32) / 255.0, (226, 222, 216) if smoke else (245, 245, 248), size)

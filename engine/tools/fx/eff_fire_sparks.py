# -*- coding: utf-8 -*-
"""Embers leaving a flame, with a tiny warm flicker on the flame (ported from mimo fx_effects.py: fire_sparks)."""
import math

from . import _pcore as P
from .base import TAU, p_float, p_int, rng

META = {"id": "fire_sparks", "category": "particles", "type": "live", "title_fa": "جرقهٔ آتش", "title_en": "Fire sparks",
        "params": {"count": p_int("تعداد", 14, 1, 60), "x": p_float("جای شعله (افقی)", 0.5, 0.0, 1.0), "y": p_float("جای شعله (عمودی)", 0.4, 0.0, 1.0),
                   "rise": p_float("ارتفاع پرواز", 0.22, 0.02, 0.8), "glow": p_float("درخشش", 0.22, 0.0, 1.0), "glow_r": p_float("اندازهٔ درخشش", 0.09, 0.01, 0.4),
                   "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 40, "glow": 0.5}}


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc, op = P.unit(t), h / 1080.0, params["opacity"]
    r = rng(np, params["seed"], "fire_sparks")
    n, x0, y0, H = int(params["count"]), params["x"], params["y"], params["rise"]
    col, al, dc, da = P.pair(size)
    p0, kk, ph = r.random(n), r.integers(1, 3, n), r.random(n) * TAU
    sz, hue = (1.6 + 1.8 * r.random(n)) * sc * max(1.0, w / 640.0 * 0.5), r.random(n)
    for i in range(n):
        a = (u * kk[i] + p0[i]) % 1.0
        x = (x0 + 0.03 * math.sin(TAU * a * 1.3 + ph[i]) * a * 2) * w
        y = (y0 - a * H) * h
        v = math.sin(math.pi * a) ** 0.8 * (0.55 + 0.45 * math.sin(TAU * (3 + i % 3) * u + ph[i])) * op
        box = [x - sz[i], y - sz[i], x + sz[i], y + sz[i]]
        dc.ellipse(box, fill=(255, int(150 + 80 * hue[i]), int(50 + 60 * hue[i])))
        da.ellipse(box, fill=int(255 * min(1.0, max(0.0, v))))
    a_s, rgb = P.finish(col, al, 1.0 * sc)
    g = params["glow"]
    if g > 0:  # a tiny warm flicker right on the flame
        fl = 0.8 + 0.12 * math.sin(TAU * 3 * u + 0.4) + 0.08 * math.sin(TAU * 7 * u + 1.9)
        ga = P.radial(size, x0, y0 + 0.07, params["glow_r"], 1.8) * g * fl * op
        tot = np.maximum(a_s, ga)
        k = (a_s / np.maximum(tot, 1e-3))[..., None]
        rgb = rgb * k + np.array((255, 150, 60), dtype=np.float32) * (1 - k)
        a_s = tot
    return P.to_rgba(a_s, np.clip(rgb, 0, 255), size)

# -*- coding: utf-8 -*-
"""Sheets of paper swirling around a point (ported from mimo fx_effects.py: papers_fly)."""
import math

from . import _pcore as P
from .base import TAU, p_float, p_int, rng

META = {"id": "papers_fly", "category": "particles", "type": "live", "title_fa": "کاغذهای پرنده", "title_en": "Flying papers",
        "params": {"count": p_int("تعداد", 7, 1, 30), "x": p_float("مرکز (افقی)", 0.5, 0.0, 1.0), "y": p_float("مرکز (عمودی)", 0.5, 0.0, 1.0),
                   "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 16}}


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc, op = P.unit(t), h / 1080.0 * max(1.0, w / 640.0 * 0.5), params["opacity"]
    r = rng(np, params["seed"], "papers_fly")
    n, cx, cy = int(params["count"]), params["x"], params["y"]
    col, al, dc, da = P.pair(size)
    p0, rad0, kk, ph = r.random(n), r.uniform(0.04, 0.16, n), r.integers(1, 3, n), r.random(n) * TAU
    lens = (13 + 6 * r.random(n)) * sc
    for i in range(n):
        a = (u * kk[i] + p0[i]) % 1.0
        ang = TAU * a + ph[i]
        rr = rad0[i] * (0.6 + 0.8 * a)
        x, y = (cx + rr * math.cos(ang) * 0.9) * w, (cy + rr * math.sin(ang) * 0.55 - 0.05 * a) * h
        fade = min(1.0, a * 5, (1 - a) * 4) * 0.9 * op
        c, s, L = math.cos(ang * 1.7), math.sin(ang * 1.7), lens[i]
        poly = [(x + px * c - py * s, y + px * s + py * c) for px, py in ((-L, -L * 0.7), (L, -L * 0.7), (L, L * 0.7), (-L, L * 0.7))]
        dc.polygon(poly, fill=(250, 247, 238))
        da.polygon(poly, fill=int(255 * fade))
    a, rgb = P.finish(col, al, 0.6 * h / 1080.0)
    return P.to_rgba(a, rgb, size)

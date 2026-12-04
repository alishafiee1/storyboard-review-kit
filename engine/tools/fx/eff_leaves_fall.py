# -*- coding: utf-8 -*-
"""Autumn leaves falling, or blown across the picture (ported from mimo fx_effects.py: leaves_fall and leaves_blow)."""
import math

from . import _pcore as P
from .base import TAU, p_choice, p_float, p_int, rng

META = {"id": "leaves_fall", "category": "particles", "type": "live", "title_fa": "برگ‌های پاییزی", "title_en": "Falling or blowing leaves",
        "params": {"count": p_int("تعداد", 5, 1, 40), "mode": p_choice("حالت", "fall", ("fall", "blow")), "direction": p_choice("جهت باد", "right", ("right", "left")),
                   "x0": p_float("افتادن: از چپ", 0.4, 0.0, 1.0), "x1": p_float("افتادن: تا راست", 0.95, 0.0, 1.0),
                   "y0": p_float("بالاترین جا", 0.1, 0.0, 1.0), "y1": p_float("پایین‌ترین جا", 0.25, 0.0, 1.0), "y_end": p_float("پایان افتادن", 0.85, 0.0, 1.0),
                   "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 20, "x0": 0.1, "x1": 0.9}}
COLORS = [(112, 156, 66), (170, 146, 58), (204, 118, 54), (146, 118, 58)]


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc, op = P.unit(t), h / 1080.0 * max(1.0, w / 640.0 * 0.5), params["opacity"]
    r = rng(np, params["seed"], "leaves_fall" if params["mode"] == "fall" else "leaves_blow")
    n = int(params["count"])
    col, al, dc, da = P.pair(size)
    kk, ph = r.integers(1, 3, n), r.random(n) * TAU
    spin, sz = r.integers(1, 3, n) * r.choice([-1, 1], n), (8 + 7 * r.random(n)) * sc
    colors = [COLORS[i % 4] for i in range(n)]
    if params["mode"] == "blow":
        ys, x0 = r.uniform(params["y0"], max(params["y0"], params["y1"]), n), r.random(n)
        dr = 1 if params["direction"] == "right" else -1
        for i in range(n):
            x = ((x0[i] + dr * u * kk[i]) % 1.25 - 0.12) * w
            y = (ys[i] + 0.035 * math.sin(TAU * kk[i] * u + ph[i])) * h
            ang = TAU * spin[i] * u + ph[i]
            P.leaf(dc, x, y, sz[i], ang, colors[i])
            P.leaf(da, x, y, sz[i], ang, int(255 * 0.9 * op))
    else:
        xs = r.uniform(params["x0"], max(params["x0"], params["x1"]), n)
        ys = r.uniform(params["y0"], max(params["y0"], params["y1"]), n)
        p0 = r.random(n)
        for i in range(n):
            a = (u * kk[i] + p0[i]) % 1.0
            x = (xs[i] + 0.03 * math.sin(TAU * (a * 1.5) + ph[i])) * w
            y = (ys[i] + a * (params["y_end"] - ys[i])) * h
            fade = min(1.0, a * 6, (1 - a) * 4)
            ang = TAU * spin[i] * a * 0.6 + ph[i]
            P.leaf(dc, x, y, sz[i], ang, colors[i])
            P.leaf(da, x, y, sz[i], ang, int(255 * 0.9 * fade * op))
    a, rgb = P.finish(col, al, 0.6 * h / 1080.0)
    return P.to_rgba(a, rgb, size)

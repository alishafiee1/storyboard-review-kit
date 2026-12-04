# -*- coding: utf-8 -*-
"""Twinkling stars or a glitter of light in a region (ported from mimo fx_effects.py: stars_twinkle and shimmer)."""
import math

from . import _pcore as P
from .base import TAU, p_choice, p_float, p_int, rng

META = {"id": "shimmer", "category": "particles", "type": "live", "title_fa": "ستاره و درخشش", "title_en": "Twinkling stars / shimmer",
        "params": {"count": p_int("تعداد", 12, 1, 60), "style": p_choice("حالت", "shimmer", ("stars", "shimmer")),
                   "x0": p_float("چپ ناحیه", 0.2, 0.0, 1.0), "y0": p_float("بالای ناحیه", 0.18, 0.0, 1.0), "x1": p_float("راست ناحیه", 0.8, 0.0, 1.0), "y1": p_float("پایین ناحیه", 0.3, 0.0, 1.0),
                   "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 40, "x0": 0.05, "x1": 0.95, "y0": 0.05, "y1": 0.9}}


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc, op = P.unit(t), h / 1080.0 * max(1.0, w / 640.0 * 0.5), params["opacity"]
    stars = params["style"] == "stars"
    r = rng(np, params["seed"], "stars_twinkle" if stars else "shimmer")
    n = int(params["count"])
    x0, x1, y0, y1 = params["x0"], max(params["x0"], params["x1"]), params["y0"], max(params["y0"], params["y1"])
    al = Image.new("L", size, 0)
    da = ImageDraw.Draw(al)
    xs, ys = r.uniform(x0, x1, n) * w, r.uniform(y0, y1, n) * h
    m, ph = r.integers(1, 3, n), r.random(n) * TAU
    rad = ((5 + 7 * r.random(n)) if stars else (4 + 7 * r.random(n))) * sc
    for i in range(n):
        tw = max(0.0, math.sin(TAU * m[i] * u + ph[i])) ** (2 if stars else 3) * op
        rr = rad[i] * (0.5 + 0.5 * tw)
        for ax, ay in ((1, 0), (0, 1)):
            da.line([xs[i] - ax * rr, ys[i] - ay * rr, xs[i] + ax * rr, ys[i] + ay * rr], fill=int(255 * tw), width=max(1, int(2 * sc)))
        if stars:
            da.ellipse([xs[i] - rr * 0.22, ys[i] - rr * 0.22, xs[i] + rr * 0.22, ys[i] + rr * 0.22], fill=int(255 * tw))
    a, c = P.alpha_only(al, (0.8 if stars else 1.0) * h / 1080.0, (255, 248, 220) if stars else (255, 240, 200))
    if not stars:
        glow = P.radial(size, (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * w / h * 0.6, 1.4) * 0.07 * (0.6 + 0.4 * math.sin(TAU * u)) * op
        a = np.maximum(a, glow)
    return P.to_rgba(a, c, size)

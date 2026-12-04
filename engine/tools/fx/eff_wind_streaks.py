# -*- coding: utf-8 -*-
"""Thin curved streaks of wind sweeping across (ported from mimo fx_effects.py: wind_streaks)."""
import math

from . import _pcore as P
from .base import TAU, p_choice, p_float, p_int, rng

META = {"id": "wind_streaks", "category": "particles", "type": "live", "title_fa": "خط‌های باد", "title_en": "Wind streaks",
        "params": {"count": p_int("تعداد", 4, 1, 16), "x": p_float("شروع (افقی)", 0.27, 0.0, 1.0), "y": p_float("شروع (عمودی)", 0.3, 0.0, 1.0),
                   "direction": p_choice("جهت", "right", ("right", "left")), "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 10, "y": 0.5}}


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc, op = P.unit(t), h / 1080.0, params["opacity"]
    r = rng(np, params["seed"], "wind_streaks")
    n, x0, y0 = int(params["count"]), params["x"], params["y"]
    dr = 1 if params["direction"] == "right" else -1
    al = Image.new("L", size, 0)
    da = ImageDraw.Draw(al)
    p0, ys = np.arange(n) / n, r.uniform(-0.1, 0.1, n)
    for i in range(n):
        a = (u + p0[i]) % 1.0
        head, y = (x0 + dr * a * 0.5) * w, (y0 + ys[i]) * h
        pts = [(head - dr * k * 9 * sc * 4, y + 9 * sc * math.sin(k * 0.55 + a * TAU)) for k in range(0, 14)]
        da.line(pts, fill=int(150 * math.sin(math.pi * a) * op), width=max(1, int(2 * sc)))
    a, c = P.alpha_only(al, 1.2 * sc, (240, 246, 255))
    return P.to_rgba(a, c, size)

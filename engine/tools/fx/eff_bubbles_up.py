# -*- coding: utf-8 -*-
"""Soft bubbles rising and popping (ported from mimo fx_effects.py: bubbles_up)."""
import math

from . import _pcore as P
from .base import TAU, p_float, p_int, rng

META = {"id": "bubbles_up", "category": "particles", "type": "live", "title_fa": "حباب‌های بالا‌رونده", "title_en": "Rising bubbles",
        "params": {"count": p_int("تعداد", 14, 1, 60), "x0": p_float("از چپ", 0.3, 0.0, 1.0), "x1": p_float("تا راست", 0.75, 0.0, 1.0),
                   "y_start": p_float("شروع پایین", 0.9, 0.0, 1.0), "y_end": p_float("پایان بالا", 0.45, 0.0, 1.0),
                   "opacity": p_float("شدت", 1.0, 0.0, 1.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"count": 30, "x0": 0.1, "x1": 0.9}}
COLOR = (236, 250, 255)


def layer_rgba(t, params, size):
    np, Image, ImageDraw, ImageFilter = P.libs()
    w, h = size
    u, sc, op = P.unit(t), h / 1080.0, params["opacity"]
    r = rng(np, params["seed"], "bubbles_up")
    n, xa, xb, yb, yt = int(params["count"]), params["x0"], params["x1"], params["y_start"], params["y_end"]
    al = Image.new("L", size, 0)
    da = ImageDraw.Draw(al)
    xs, p0, kk = r.uniform(xa, xb, n), r.random(n), r.integers(1, 3, n)
    ph, rad = r.random(n) * TAU, (2.5 + 3.5 * r.random(n)) * sc * max(1.0, w / 640.0 * 0.5)
    for i in range(n):
        a = (u * kk[i] + p0[i]) % 1.0
        x = (xs[i] + 0.012 * math.sin(TAU * 2 * a + ph[i])) * w
        y = (yb + a * (yt - yb)) * h
        if a < 0.9:
            da.ellipse([x - rad[i], y - rad[i], x + rad[i], y + rad[i]], outline=int(200 * op * min(1, a * 8)), width=max(1, int(1.6 * sc)))
        else:  # pop: the ring swells and fades
            q = (a - 0.9) / 0.1
            rp = rad[i] * (1 + 1.4 * q)
            da.ellipse([x - rp, y - rp, x + rp, y + rp], outline=int(200 * op * (1 - q)), width=max(1, int(1.2 * sc)))
    a, c = P.alpha_only(al, 0.5 * sc, COLOR)
    return P.to_rgba(a, c, size)

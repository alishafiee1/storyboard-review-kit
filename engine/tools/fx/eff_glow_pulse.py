# -*- coding: utf-8 -*-
"""A soft light that pulses or flickers like a lamp (ported from mimo fx_effects.py: glow_pulse and lamp_flicker)."""
import math

from . import _pcore as P
from .base import TAU, p_choice, p_float, p_int

META = {"id": "glow_pulse", "category": "particles", "type": "live", "title_fa": "درخشش نور یا چراغ", "title_en": "Glow pulse / lamp flicker",
        "params": {"x": p_float("جای نور (افقی)", 0.5, 0.0, 1.0), "y": p_float("جای نور (عمودی)", 0.4, 0.0, 1.0), "r": p_float("اندازه", 0.11, 0.02, 0.6),
                   "alpha": p_float("شدت نور", 0.5, 0.0, 1.0), "mode": p_choice("حالت", "pulse", ("pulse", "flicker")), "cycles": p_int("تعداد ضربان", 1, 1, 8),
                   "power": p_float("نرمی لبه", 1.7, 0.5, 4.0), "red": p_int("قرمز", 255, 0, 255), "green": p_int("سبز", 224, 0, 255), "blue": p_int("آبی", 150, 0, 255),
                   "opacity": p_float("شدت کلی", 1.0, 0.0, 1.0)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"alpha": 0.9, "r": 0.3}}


def layer_rgba(t, params, size):
    u = P.unit(t)
    if params["mode"] == "flicker":
        f = 0.80 + 0.10 * math.sin(TAU * 4 * u + 1.0) + 0.06 * math.sin(TAU * 9 * u)
        for d in (0.27, 0.30, 0.64):  # quick dips: the bulb stutters
            f *= 1 - 0.75 * math.exp(-((u - d) / 0.009) ** 2)
    else:
        f = 0.62 + 0.38 * (0.5 + 0.5 * math.sin(TAU * int(params["cycles"]) * u))
    a = P.radial(size, params["x"], params["y"], params["r"], params["power"]) * params["alpha"] * f * params["opacity"]
    return P.to_rgba(a, (params["red"], params["green"], params["blue"]), size)

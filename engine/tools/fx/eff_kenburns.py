# -*- coding: utf-8 -*-
"""Slow zoom in or out with an optional drift (Ken Burns). Live: written as Basic Motion keyframes in Premiere, never baked."""
from .base import p_choice, p_float, smooth, ease_in

META = {"id": "kenburns", "category": "motion", "type": "live", "title_fa": "زوم و حرکت آرام دوربین", "title_en": "Ken Burns (zoom + pan)",
        "params": {"zoom_from": p_float("زوم اول", 1.0, 1.0, 2.5), "zoom_to": p_float("زوم آخر", 1.12, 1.0, 2.5), "pan_x": p_float("جابه‌جایی افقی", 0.0, -0.4, 0.4),
                   "pan_y": p_float("جابه‌جایی عمودی", 0.0, -0.4, 0.4), "ease": p_choice("نرمی حرکت", "linear", ("linear", "smooth", "in"))},
        "backend": "pillow_numpy", "fallback": False, "sample": {"zoom_to": 1.4, "pan_x": 0.05}}
STEP = 0.25
EASE = {"linear": lambda u: u, "smooth": smooth, "in": ease_in}


def keyframes(params, dur, fps):
    dur = max(float(dur), 1.0 / fps)
    n = max(2, int(dur / STEP) + 1)
    e = EASE[params["ease"]]
    out = []
    for i in range(n):
        u, when = i / (n - 1), dur * i / (n - 1)
        k = e(u)
        zoom = max(1.0, params["zoom_from"] + (params["zoom_to"] - params["zoom_from"]) * k)
        room = (zoom - 1.0) / 2  # beyond this the picture edge would show as a black border
        out.append({"param": "scale", "when": when, "value": zoom, "interp": "linear"})
        if params["pan_x"]:
            out.append({"param": "center_x", "when": when, "value": max(-room, min(room, params["pan_x"] * k)), "interp": "linear"})
        if params["pan_y"]:
            out.append({"param": "center_y", "when": when, "value": max(-room, min(room, params["pan_y"] * k)), "interp": "linear"})
    return out

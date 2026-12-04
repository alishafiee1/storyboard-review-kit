# -*- coding: utf-8 -*-
"""A short damped camera shake (like an impact). Live: Basic Motion rotation + position keyframes. Seeded: the same seed gives the same shake."""
import math

from .base import TAU, p_float, p_int

META = {"id": "shake", "category": "motion", "type": "live", "title_fa": "لرزش دوربین", "title_en": "Camera shake",
        "params": {"amount": p_float("زاویهٔ لرزش (درجه)", 1.1, 0.0, 6.0), "position": p_float("لرزش جا", 0.01, 0.0, 0.08), "frequency": p_float("تعداد در ثانیه", 9.0, 1.0, 30.0),
                   "decay": p_float("سرعت محو شدن", 6.0, 1.0, 20.0), "delay": p_float("شروع بعد از (ثانیه)", 0.0, 0.0, 30.0), "seed": p_int("دانه", 7, 0, 999)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"amount": 4.0, "position": 0.04}}
STEP, SHAKE_LEN = 0.04, 0.6


def keyframes(params, dur, fps):
    ph = ((params["seed"] * 37) % 100) / 100.0 * TAU
    t0 = min(float(params["delay"]), float(dur))
    rows = {"rotation": [(0.0, 0.0)], "center_x": [(0.0, 0.0)], "center_y": [(0.0, 0.0)]}
    if t0 > 0:
        for r in rows.values():
            r.append((t0, 0.0))
    i = 1
    while STEP * i <= SHAKE_LEN and t0 + STEP * i <= dur:
        tt = STEP * i
        env, w = math.exp(-params["decay"] * tt), TAU * params["frequency"] * tt
        rows["rotation"].append((t0 + tt, params["amount"] * env * math.sin(w + ph)))
        rows["center_x"].append((t0 + tt, params["position"] * env * math.sin(w + ph + 1.7)))
        rows["center_y"].append((t0 + tt, params["position"] * env * math.sin(w * 1.3 + ph + 3.1)))
        i += 1
    end = min(float(dur), t0 + STEP * i)
    out = []
    for name, r in rows.items():
        if end > r[-1][0]:
            r.append((end, 0.0))
        out += [{"param": name, "when": when, "value": v, "interp": "linear"} for when, v in r]
    return out

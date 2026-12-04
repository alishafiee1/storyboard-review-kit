# -*- coding: utf-8 -*-
"""A torn-paper edge sweeping across (ported from mimo fx_layers.py: transition 'wipe'). Live, but Premiere has no such edge: exported as a small rendered clip."""
from . import backend
from .base import clamp, p_float, smooth

META = {"id": "wipe", "category": "transition", "type": "live", "title_fa": "وایپ کاغذ پاره", "title_en": "Torn-paper wipe",
        "params": {"roughness": p_float("ناصافی لبه", 0.035, 0.0, 0.1)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"roughness": 0.08}}


def blend(a, b, p, params):
    np = backend.need_pil_np()[0]
    p = clamp(p)
    if p <= 0:
        return a.copy()
    if p >= 1:
        return b.copy()
    A, B = a.astype(np.float32), b.astype(np.float32)
    h, w = A.shape[:2]
    u = smooth(p)
    y = np.arange(h, dtype=np.float32)
    amp = w * params["roughness"]
    edge = (np.sin(y / 23.0) * 0.5 + np.sin(y / 7.3 + 1.3) * 0.3 + np.sin(y / 3.1) * 0.2) * amp
    xb = (w + 2 * amp) * u - amp + edge
    x = np.arange(w, dtype=np.float32)[None, :]
    out = np.where((x < xb[:, None])[..., None], B, A)
    out = np.where(((x >= xb[:, None]) & (x < xb[:, None] + 7))[..., None], np.array([246, 240, 224], dtype=np.float32), out)
    out = np.where(((x >= xb[:, None] + 7) & (x < xb[:, None] + 34))[..., None], out * 0.82, out)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)

# -*- coding: utf-8 -*-
"""Heat haze: the picture shimmers as if seen over hot air. OpenCV remap when it is installed, the same warp in plain numpy otherwise (a bit slower)."""
import math

from . import backend
from .base import TAU, p_float, p_int

META = {"id": "heat_haze", "category": "texture", "type": "baked", "title_fa": "موج گرما", "title_en": "Heat haze",
        "params": {"strength": p_float("شدت (پیکسل در ۱۰۸۰)", 5.0, 0.0, 30.0), "wavelength": p_float("طول موج", 0.12, 0.03, 0.6),
                   "speed": p_float("سرعت", 0.6, 0.0, 4.0), "y0": p_float("شروع از بالا", 0.0, 0.0, 1.0), "y1": p_float("پایان تا پایین", 1.0, 0.0, 1.0),
                   "seed": p_int("دانه", 7, 0, 999)},
        "backend": "opencv", "fallback": True, "sample": {"strength": 20.0}}


def field(h, w, t, p):
    """(map_x, map_y) float32: where each output pixel reads from. A pure function of (size, t, params)."""
    np = backend.need_pil_np()[0]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    amp = p["strength"] * h / 1080.0
    ph = (p["seed"] % 97) * 0.37
    wave = np.sin(TAU * (y / (h * p["wavelength"]) + t * p["speed"]) + ph) * np.cos(TAU * (x / (w * 0.7) - t * p["speed"] * 0.5))
    band = np.clip(np.minimum((y / h - p["y0"]) / 0.1, (p["y1"] - y / h) / 0.1), 0, 1)
    return (x + amp * wave * band).astype(np.float32), (y + amp * 0.5 * np.sin(TAU * (x / (w * p["wavelength"]) - t * p["speed"]) + ph) * band).astype(np.float32)


def warp_numpy(frame, mx, my):
    """Bilinear remap with reflected borders (the same thing cv2.remap does)."""
    np = backend.need_pil_np()[0]
    h, w = frame.shape[:2]
    x0, y0 = np.floor(mx).astype(np.int64), np.floor(my).astype(np.int64)
    fx_, fy_ = (mx - x0)[..., None], (my - y0)[..., None]

    def px(ix, iy):
        ix = np.abs(ix) % (2 * w)
        iy = np.abs(iy) % (2 * h)
        return frame[np.where(iy >= h, 2 * h - 1 - iy, iy), np.where(ix >= w, 2 * w - 1 - ix, ix)].astype(np.float32)
    out = px(x0, y0) * (1 - fx_) * (1 - fy_) + px(x0 + 1, y0) * fx_ * (1 - fy_) + px(x0, y0 + 1) * (1 - fx_) * fy_ + px(x0 + 1, y0 + 1) * fx_ * fy_
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def render(frame, t, params, ctx):
    np = backend.need_pil_np()[0]
    h, w = frame.shape[:2]
    mx, my = field(h, w, t, params)
    cv = backend.cv2()
    if cv is not None:
        return cv.remap(np.ascontiguousarray(frame), mx, my, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)
    return warp_numpy(frame, mx, my)

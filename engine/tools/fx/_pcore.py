# -*- coding: utf-8 -*-
"""Drawing helpers of the particle effects, ported from the mimo reference (tools/fx_effects.py). Pillow + numpy are imported inside the functions
(a machine without them can still list the effects). Every effect built on these is a pure function of time and loops every base.LOOP seconds."""
import math

from . import backend
from .base import LOOP, TAU  # noqa: F401


def libs():
    np, Image = backend.need_pil_np()
    from PIL import ImageDraw, ImageFilter
    return np, Image, ImageDraw, ImageFilter


def unit(t):
    """Position inside the seamless loop, 0..1."""
    return (t % LOOP) / LOOP


def pair(size):
    np, Image, ImageDraw, ImageFilter = libs()
    col = Image.new("RGB", size, (0, 0, 0))
    al = Image.new("L", size, 0)
    return col, al, ImageDraw.Draw(col), ImageDraw.Draw(al)


def finish(col, al, blur):
    """(alpha float32 0..1, rgb float32) from the colour + alpha drawing pair."""
    np, Image, ImageDraw, ImageFilter = libs()
    if blur:
        col = col.filter(ImageFilter.GaussianBlur(blur))
        al = al.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(al, dtype=np.float32) / 255.0
    rgb = np.asarray(col, dtype=np.float32) / np.maximum(a[..., None], 1e-3)
    return a, np.clip(rgb, 0, 255)


def alpha_only(al, blur, color):
    np, Image, ImageDraw, ImageFilter = libs()
    if blur:
        al = al.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(al, dtype=np.float32) / 255.0, color


def radial(size, cx, cy, r, power=1.6):
    """Soft round glow, computed at 1/4 size and enlarged."""
    np, Image, ImageDraw, ImageFilter = libs()
    w, h = size
    sw, sh = max(8, w // 4), max(8, h // 4)
    y, x = np.mgrid[0:sh, 0:sw].astype(np.float32)
    d = np.sqrt((x - cx * sw) ** 2 + (y - cy * sh) ** 2) / max(1e-3, r * h / 4.0)
    a = np.clip(1 - d, 0, 1) ** power
    return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0


def leaf(d, cx, cy, size, ang, fill):
    c, s = math.cos(ang), math.sin(ang)
    pts = [(-size, 0), (-size * 0.4, -size * 0.46), (size * 0.5, -size * 0.40), (size, 0), (size * 0.5, size * 0.40), (-size * 0.4, size * 0.46)]
    d.polygon([(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts], fill=fill)


def to_rgba(alpha, color, size):
    """Straight-alpha RGBA uint8 (h, w, 4) from an alpha mask and a colour (tuple or float32 h x w x 3)."""
    np = backend.need_pil_np()[0]
    w, h = size
    out = np.empty((h, w, 4), dtype=np.uint8)
    c = np.array(color, dtype=np.float32) if isinstance(color, tuple) else color
    out[..., :3] = np.clip(c, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    return out

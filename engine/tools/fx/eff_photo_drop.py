# -*- coding: utf-8 -*-
"""Photo drop: a picture with a white paper border and a soft shadow falls on the shot from a little above (and a little bigger), shakes once and settles with a rotation. It stays until the effect ends."""
import math, os

from . import backend, glass, project
from .base import p_float, p_text

META = {"id": "photo_drop", "category": "particles", "type": "live", "title_fa": "افتادن عکس کاغذی", "title_en": "Photo drop",
        "params": {"image": p_text("عکس (مسیر داخل پروژه)", "", 200),
                   "x": p_float("مرکز (افقی)", 0.5, 0.0, 1.0), "y": p_float("مرکز (عمودی)", 0.5, 0.0, 1.0),
                   "width": p_float("عرض عکس (کسری از کادر)", 0.3, 0.05, 0.9), "rotation": p_float("چرخش نهایی (درجه)", 5.0, -30.0, 30.0),
                   "border": p_float("حاشیهٔ سفید (کسری از عرض)", 0.04, 0.0, 0.15), "shadow": p_float("شدت سایه", 0.5, 0.0, 1.0),
                   "drop": p_float("مدت افتادن (ثانیه)", 0.35, 0.1, 1.5), "red_frame": p_float("کادر قرمز نازک (۰ = ندارد)", 0.0, 0.0, 1.0)},
        "backend": "pillow_numpy", "fallback": False, "sample": {}}
TEXT_FX = True  # t = shot time since the effect's start; the picture stays until the end (no fade-out)
START_SCALE, START_RISE, SHAKE_T = 1.14, 0.10, 0.30
_CACHE = {}


def _load(rel):
    """The picture (RGB PIL), only from inside the project folder."""
    root = os.path.realpath(project.root())
    path = os.path.realpath(os.path.join(root, rel))
    if not rel or os.path.isabs(rel) or not path.startswith(root + os.sep) or not os.path.isfile(path):
        return None
    key = (path, os.path.getmtime(path))
    if key not in _CACHE:
        _CACHE.clear()
        from PIL import Image
        with Image.open(path) as im:
            _CACHE[key] = im.convert("RGB")
    return _CACHE[key]


def _pose(t, p):
    """(scale, rotation deg, dx, dy as frame fractions, alpha) at time t."""
    d = p["drop"]
    if t < 0:
        return 1.0, 0.0, 0.0, 0.0, 0.0
    if t < d:
        k = (t / d) ** 2.2  # accelerating fall
        return START_SCALE + (1 - START_SCALE) * k, p["rotation"] * (0.25 + 0.75 * k), 0.0, -START_RISE * (1 - k), min(1.0, t / (d * 0.3))
    s = t - d
    damp = math.exp(-s * 9.0) if s < SHAKE_T else 0.0
    wob = math.sin(s * 38.0) * damp
    return 1.0 - 0.012 * wob, p["rotation"] + 1.1 * wob, 0.004 * wob, 0.006 * wob, 1.0


def layer_rgba(t, params, size, backdrop=None, dur=None):
    np, Image = backend.need_pil_np()
    from PIL import ImageDraw, ImageFilter
    W, H = size
    canvas = glass.new_canvas(size)
    src = _load(params["image"])
    sc, rot, dx, dy, al = _pose(t, params)
    if src is None or al <= 0:
        return glass.to_array(canvas)
    pw = max(8, round(params["width"] * W * sc))
    ph = max(8, round(pw * src.height / src.width))
    b = round(pw * params["border"])
    card = Image.new("RGBA", (pw + 2 * b, ph + 2 * b), (250, 248, 242, 255))
    card.paste(src.resize((pw, ph), Image.LANCZOS).convert("RGBA"), (b, b))
    if params["red_frame"] > 0:
        w = max(2, round(H / 360.0))
        ImageDraw.Draw(card).rectangle((b, b, b + pw - 1, b + ph - 1), outline=(215, 40, 40, round(255 * params["red_frame"])), width=w)
    pad = round(H * 0.05)
    tile = Image.new("RGBA", (card.width + 2 * pad, card.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, round(150 * params["shadow"])), (pad + round(H * 0.006), pad + round(H * 0.012), pad + card.width + round(H * 0.006), pad + card.height + round(H * 0.012)))
    tile = Image.alpha_composite(tile, sh.filter(ImageFilter.GaussianBlur(max(1, H * 0.012))))
    tile.alpha_composite(card, (pad, pad))
    tile = tile.rotate(-rot, resample=Image.BICUBIC, expand=True)  # positive = clockwise
    cx, cy = (params["x"] + dx) * W, (params["y"] + dy) * H
    if al < 1:
        a = tile.getchannel("A").point(lambda v: int(v * al))
        tile.putalpha(a)
    glass.paste(canvas, tile, (round(cx - tile.width / 2), round(cy - tile.height / 2)))
    return glass.to_array(canvas)

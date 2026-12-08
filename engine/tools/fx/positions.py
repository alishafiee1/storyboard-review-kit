# -*- coding: utf-8 -*-
"""Where a text effect puts a box or a point. A position is either a named preset (English id or the Persian name the user types, e.g. «وسط پایین»)
or a normalized point [x, y] with 0..1 on both axes (0,0 = top-left of the frame). resolve() gives (x, y, ax, ay): the anchor point in the frame and the
alignment of the box on it (ax 0 = the box starts at x, 0.5 = centred, 1 = ends at x; same for ay)."""
import re

from . import persian

M = 0.05  # safe margin: presets keep boxes this far (fraction of the frame) from the edges
PRESETS = {
    "top-left": (M, M * 1.6, 0.0, 0.0), "top-center": (0.5, M * 1.6, 0.5, 0.0), "top-right": (1 - M, M * 1.6, 1.0, 0.0),
    "middle-left": (M, 0.5, 0.0, 0.5), "center": (0.5, 0.5, 0.5, 0.5), "middle-right": (1 - M, 0.5, 1.0, 0.5),
    "bottom-left": (M, 1 - M * 1.6, 0.0, 1.0), "bottom-center": (0.5, 1 - M * 1.6, 0.5, 1.0), "bottom-right": (1 - M, 1 - M * 1.6, 1.0, 1.0),
}
_FA = {  # the Persian names (several spellings of each are accepted)
    "بالا چپ": "top-left", "بالا وسط": "top-center", "وسط بالا": "top-center", "بالا راست": "top-right",
    "وسط چپ": "middle-left", "وسط": "center", "مرکز": "center", "وسط راست": "middle-right",
    "پایین چپ": "bottom-left", "وسط پایین": "bottom-center", "پایین وسط": "bottom-center", "پایین راست": "bottom-right",
}
NAMES = tuple(PRESETS)
NAMES_FA = tuple(_FA)


def _key(s):
    s = persian.normalize(s).replace(persian.ZWNJ, " ")
    return re.sub(r"[\s_\-]+", " ", s.strip().lower())


def preset(name):
    """The English preset id for a preset name (English or Persian), or None."""
    k = _key(name)
    for en in PRESETS:
        if _key(en) == k:
            return en
    for fa, en in _FA.items():
        if _key(fa) == k:
            return en
    return None


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check(value):
    """None when `value` is a usable position, else a plain message."""
    if isinstance(value, str):
        return None if preset(value) else "نام جایگاه ناشناخته است؛ مثل bottom-center یا «وسط پایین» / unknown position name"
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(_num(v) for v in value):
        return None if all(0 <= v <= 1 for v in value) else "x و y باید بین ۰ و ۱ باشند / x and y must be between 0 and 1"
    return "a preset name or [x, y] (0..1) / نام جایگاه یا [x, y]"


def resolve(value):
    """(x, y, ax, ay) for a valid position. Raises ValueError for a bad one."""
    bad = check(value)
    if bad:
        raise ValueError(bad)
    if isinstance(value, str):
        return PRESETS[preset(value)]
    return (float(value[0]), float(value[1]), 0.5, 0.5)


def box_at(value, w, h, bw, bh):
    """Pixel box (x0, y0, x1, y1) of size bw x bh for a position in a w x h frame, kept inside the frame."""
    x, y, ax, ay = resolve(value)
    x0 = min(max(x * w - ax * bw, 0), max(0, w - bw))
    y0 = min(max(y * h - ay * bh, 0), max(0, h - bh))
    return x0, y0, x0 + bw, y0 + bh

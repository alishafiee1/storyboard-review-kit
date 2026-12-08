# -*- coding: utf-8 -*-
"""Callouts: a thin leader line grows from a point of the picture to a Persian label in a frosted-glass box. The callouts come one after another (stagger).
scene.json params: items = [{"text": "...", "x": 0.3, "y": 0.4, "at": "top-left" | [x, y]  (optional: where the label box goes; default: beside the point)}]"""
import math

from . import glass, positions
from .base import p_choice, p_float, p_items

SAMPLE = [{"text": "دریچهٔ اصلی", "x": 0.30, "y": 0.62}, {"text": "موتور Mk-3 با ۲۵۰ اسب", "x": 0.72, "y": 0.45}, {"text": "پروانه", "x": 0.55, "y": 0.80, "at": "bottom-right"}]
META = {"id": "callout", "category": "text", "type": "live", "title_fa": "برچسب با خط راهنما", "title_en": "Callout labels",
        "params": {"items": p_items("برچسب‌ها (متن | x | y)", [], 8, 80), "stagger": p_float("فاصلهٔ ظاهر شدن (ثانیه)", 0.6, 0.1, 3.0),
                   "text_size": p_float("اندازهٔ متن", 1.0, 0.5, 2.0), "tone": p_choice("حالت شیشه", "dark", ("dark", "light")),
                   "digits": p_choice("رقم‌ها", "persian", ("persian", "keep"))},
        "backend": "pillow_numpy", "fallback": False, "sample": {"items": SAMPLE}}
TEXT_FX = True  # shot-time clock, gets the picture under it (backdrop) and its own length (dur), plays once (never loops in the export)
DRAW, BOX_IN = 0.55, 0.40  # seconds: the line grows; the box fades in (starts while the line is still arriving)


def _overlap(a, b, gap):
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def place(items, size, u, fnt, max_w, digits="persian"):
    """[(visual lines, box, anchor point, line end)] for every item: the label box beside its point (or at `at`), kept inside the frame and off the other boxes."""
    W, H = size
    out, taken = [], []
    for it in items:
        lines = glass.lines_of(it["text"], fnt, max_w, digits)
        tw, th, _ = glass.measure(lines, fnt)
        bw, bh = tw + 2 * 22 * u, th + 2 * 11 * u
        ax, ay = it["x"] * W, it["y"] * H
        if "at" in it:
            box = positions.box_at(it["at"], W, H, bw, bh)
        else:
            sx = 1 if it["x"] < 0.5 else -1
            cx, cy = ax + sx * (0.06 * W + bw / 2 + 0.04 * W), ay + (-1 if it["y"] > 0.5 else 1) * 0.12 * H
            m = 0.03 * W
            x0 = min(max(cx - bw / 2, m), W - m - bw)
            y0 = min(max(cy - bh / 2, 0.04 * H), 0.96 * H - bh)
            box = (x0, y0, x0 + bw, y0 + bh)
            for k in (0, 1, -1, 2, -2, 3, -3):  # slide up / down until it no longer lies on another box
                dy = k * (bh + 10 * u)
                cand = (box[0], min(max(box[1] + dy, 0.02 * H), 0.98 * H - bh), box[2], min(max(box[1] + dy, 0.02 * H), 0.98 * H - bh) + bh)
                if not any(_overlap(cand, t, 8 * u) for t in taken):
                    box = cand
                    break
        taken.append(box)
        end = (min(max(ax, box[0]), box[2]), min(max(ay, box[1]), box[3]))
        out.append((lines, box, (ax, ay), end))
    return out


def layer_rgba(t, params, size, backdrop=None, dur=None):
    W, H = size
    u = glass.unit(size)
    s = params["text_size"]
    fnt = glass.font(40 * u * s)
    tn = glass.tone(params["tone"])
    items = [dict(i, text=i["text"]) for i in params["items"]]
    canvas = glass.new_canvas(size)
    fade = glass.fade_out(t, dur)
    laid = place(items, size, u, fnt, 0.30 * W, params["digits"])
    for i, (lines, box, a, end) in enumerate(laid):  # all lines first, then the boxes on top of them
        t0 = t - i * params["stagger"]
        lt = glass.line_tile(a, end, glass.ease_out(t0 / DRAW), 2.2 * u * max(0.7, s), tn["line"], 5.5 * u * max(0.7, s), fade, 0.5 + 0.5 * math.sin(2 * math.pi * t0 / 1.6))
        if lt:
            glass.paste(canvas, *lt)
    for i, (lines, box, a, end) in enumerate(laid):
        k = glass.ease_out((t - i * params["stagger"] - BOX_IN) / BOX_IN)
        if k <= 0:
            continue
        dy = (1 - k) * 12 * u
        moved = (box[0], box[1] + dy, box[2], box[3] + dy)
        tile, at = glass.glass_tile(size, moved, 16 * u * s, tn, backdrop, blur=9 * u, shadow=10 * u)
        txt = glass.text_tile(lines, fnt, tn["text"], "center")
        tile.alpha_composite(txt, (int(moved[0] - at[0] + (moved[2] - moved[0] - txt.width) / 2), int(moved[1] - at[1] + (moved[3] - moved[1] - txt.height) / 2)))
        glass.paste(canvas, glass.scale_alpha(tile, k * fade), at)
    return glass.to_array(canvas)

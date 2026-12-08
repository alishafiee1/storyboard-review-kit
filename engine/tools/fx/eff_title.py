# -*- coding: utf-8 -*-
"""Title card: a frosted-glass card with a Persian title (and an optional smaller line under it), in the centre or at the bottom or any other position."""
from . import glass, positions
from .base import p_choice, p_float, p_position, p_text

META = {"id": "title", "category": "text", "type": "live", "title_fa": "کارت عنوان", "title_en": "Title card",
        "params": {"text": p_text("عنوان", "", 90), "subtitle": p_text("زیرعنوان (اختیاری)", "", 140), "position": p_position("جایگاه", "bottom-center"),
                   "text_size": p_float("اندازهٔ متن", 1.0, 0.5, 2.0), "tone": p_choice("حالت شیشه", "dark", ("dark", "light")),
                   "digits": p_choice("رقم‌ها", "persian", ("persian", "keep"))},
        "backend": "pillow_numpy", "fallback": False, "sample": {"text": "زیردریایی نجات", "subtitle": "مأموریت ۲۴ ساعته · Rescue Mk-3"}}
TEXT_FX = True
IN = 0.5  # seconds of fade + slide at the start


def layer_rgba(t, params, size, backdrop=None, dur=None):
    W, H = size
    u, s = glass.unit(size), params["text_size"]
    canvas = glass.new_canvas(size)
    if not params["text"].strip():
        return glass.to_array(canvas)
    tn = glass.tone(params["tone"])
    f1, f2 = glass.font(60 * u * s, True), glass.font(34 * u * s)
    max_w = 0.78 * W
    l1 = glass.lines_of(params["text"], f1, max_w, params["digits"])
    l2 = glass.lines_of(params["subtitle"], f2, max_w, params["digits"]) if params["subtitle"].strip() else []
    w1, h1, _ = glass.measure(l1, f1)
    w2, h2, _ = glass.measure(l2, f2) if l2 else (0, 0, 0)
    gap = 8 * u * s if l2 else 0
    bw, bh = max(w1, w2) + 2 * 40 * u * s, h1 + h2 + gap + 2 * 22 * u * s
    k = glass.ease_out(t / IN) * glass.fade_out(t, dur)
    if k <= 0:
        return glass.to_array(canvas)
    x0, y0, x1, y1 = positions.box_at(params["position"], W, H, bw, bh)
    dy = (1 - glass.ease_out(t / IN)) * 18 * u
    box = (x0, y0 + dy, x1, y1 + dy)
    tile, at = glass.glass_tile(size, box, 22 * u * s, tn, backdrop, blur=11 * u, shadow=14 * u)
    cx, top = box[0] - at[0] + bw / 2, box[1] - at[1] + 22 * u * s
    t1 = glass.text_tile(l1, f1, tn["text"], "center")
    tile.alpha_composite(t1, (int(cx - t1.width / 2), int(top)))
    if l2:
        t2 = glass.scale_alpha(glass.text_tile(l2, f2, tn["text"], "center"), 0.82)
        tile.alpha_composite(t2, (int(cx - t2.width / 2), int(top + h1 + gap)))
    glass.paste(canvas, glass.scale_alpha(tile, k), at)
    return glass.to_array(canvas)

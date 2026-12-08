# -*- coding: utf-8 -*-
"""Numbered markers: small numbered circles on parts of a busy picture and a frosted-glass legend panel in a corner (number -> Persian label).
scene.json params: items = [{"text": "...", "x": 0.3, "y": 0.4}] (numbers follow the order of the list), legend = a position preset or [x, y]."""
from . import glass, persian, positions
from .base import p_choice, p_float, p_items, p_position

SAMPLE = [{"text": "دریچهٔ اصلی", "x": 0.30, "y": 0.62}, {"text": "موتور اصلی", "x": 0.72, "y": 0.45}, {"text": "پروانه و سکان", "x": 0.55, "y": 0.80}, {"text": "پایانهٔ Wi-Fi", "x": 0.2, "y": 0.3}]
META = {"id": "numbered", "category": "text", "type": "live", "title_fa": "نشانه‌های شماره‌دار با راهنما", "title_en": "Numbered markers + legend",
        "params": {"items": p_items("نشانه‌ها (متن | x | y)", [], 12, 60), "legend": p_position("جایگاه راهنما", "top-right"),
                   "stagger": p_float("فاصلهٔ ظاهر شدن (ثانیه)", 0.35, 0.1, 3.0), "text_size": p_float("اندازهٔ متن", 1.0, 0.5, 2.0),
                   "tone": p_choice("حالت شیشه", "dark", ("dark", "light")), "digits": p_choice("رقم‌ها", "persian", ("persian", "keep"))},
        "backend": "pillow_numpy", "fallback": False, "sample": {"items": SAMPLE}}
TEXT_FX = True
POP = 0.35  # seconds a marker takes to pop in


def num_text(n, digits):
    return persian.persian_digits(str(n)) if digits == "persian" else str(n)


def layer_rgba(t, params, size, backdrop=None, dur=None):
    W, H = size
    u, s = glass.unit(size), params["text_size"]
    canvas = glass.new_canvas(size)
    items = params["items"]
    if not items:
        return glass.to_array(canvas)
    tn = glass.tone(params["tone"])
    fade = glass.fade_out(t, dur)
    f, fn = glass.font(34 * u * s), glass.font(26 * u * s, True)
    r = 19 * u * s
    # legend panel (size from all rows, so it does not jump while the rows appear)
    rows = [glass.lines_of(it["text"], f, 0.24 * W, params["digits"]) for it in items]
    meas = [glass.measure(ln, f) for ln in rows]
    gap, padx, pady, rg = 12 * u * s, 18 * u * s, 14 * u * s, 8 * u * s
    row_h = [max(m[1], 2 * r) for m in meas]
    pw = 2 * padx + 2 * r + gap + max(m[0] for m in meas)
    ph = 2 * pady + sum(row_h) + rg * (len(items) - 1)
    box = positions.box_at(params["legend"], W, H, pw, ph)
    kp = glass.ease_out((t - 0.05) / 0.4)
    if kp > 0:
        tile, at = glass.glass_tile(size, box, 16 * u * s, tn, backdrop, blur=9 * u, shadow=10 * u)
        y = box[1] - at[1] + pady
        for i, ln in enumerate(rows):
            k = glass.ease_out((t - i * params["stagger"] - 0.1) / 0.35)
            if k > 0:
                badge, half = glass.badge_tile(num_text(i + 1, params["digits"]), r, tn, fn, 1.0, k)
                cx = box[2] - at[0] - padx - r
                cy = y + row_h[i] / 2
                tile.alpha_composite(badge, (int(cx - half), int(cy - half)))
                txt = glass.scale_alpha(glass.text_tile(ln, f, tn["text"], "right"), k)
                tile.alpha_composite(txt, (int(cx - r - gap - txt.width), int(cy - txt.height / 2)))
            y += row_h[i] + rg
        glass.paste(canvas, glass.scale_alpha(tile, kp * fade), at)
    for i, it in enumerate(items):  # the markers on the picture
        k = glass.ease_back((t - i * params["stagger"]) / POP)
        if k <= 0:
            continue
        badge, half = glass.badge_tile(num_text(i + 1, params["digits"]), r, tn, fn, max(0.05, k), min(1.0, k) * fade)
        glass.paste(canvas, badge, (it["x"] * W - half, it["y"] * H - half))
    return glass.to_array(canvas)

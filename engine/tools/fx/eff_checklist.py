# -*- coding: utf-8 -*-
"""Checklist: up to three frosted-glass cards stacked one under the other, each with a Persian line and a green circle whose tick is drawn stroke by stroke.
scene.json params: items = [{"text": "...", "x": 0, "y": 0}] (only the text is used; x, y are kept for the shared items format), position = a preset or [x, y]."""
from . import glass, positions
from .base import p_choice, p_float, p_items, p_position

SAMPLE = [{"text": "پیش‌نمایش ساخته شد", "x": 0.5, "y": 0.5}, {"text": "متن‌ها بازبینی شد", "x": 0.5, "y": 0.5}, {"text": "خروجی پریمیر آماده است", "x": 0.5, "y": 0.5}]
META = {"id": "checklist", "category": "text", "type": "live", "title_fa": "فهرست با تیک سبز", "title_en": "Checklist with green ticks",
        "params": {"items": p_items("متن‌ها (حداکثر ۳)", [], 3, 60), "position": p_position("جایگاه", "top-right"),
                   "stagger": p_float("فاصلهٔ ظاهر شدن (ثانیه)", 0.6, 0.1, 3.0), "text_size": p_float("اندازهٔ متن", 1.0, 0.5, 2.0),
                   "tone": p_choice("حالت شیشه", "dark", ("dark", "light")), "digits": p_choice("رقم‌ها", "persian", ("persian", "keep"))},
        "backend": "pillow_numpy", "fallback": False, "sample": {"items": SAMPLE}}
TEXT_FX = True
POP = 0.35    # seconds a card takes to slide in
DRAW = 0.4    # seconds the tick takes to be drawn after its card
GREEN = (46, 204, 113)


def tick_tile(r, progress, alpha=1.0):
    """A green filled circle (radius r) with a white tick drawn from 0 to `progress` (0..1). Returns the square RGBA tile."""
    from PIL import Image, ImageDraw
    SS = glass.SS
    pad = 3
    s = int(2 * r) + 2 * pad
    img = Image.new("RGBA", (s * SS, s * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = s * SS / 2
    d.ellipse([c - r * SS, c - r * SS, c + r * SS, c + r * SS], fill=GREEN + (int(255 * alpha),))
    pts = [(c - 0.45 * r * SS, c + 0.02 * r * SS), (c - 0.12 * r * SS, c + 0.36 * r * SS), (c + 0.50 * r * SS, c - 0.32 * r * SS)]
    seg = [((pts[0][0] - pts[1][0]) ** 2 + (pts[0][1] - pts[1][1]) ** 2) ** 0.5, ((pts[2][0] - pts[1][0]) ** 2 + (pts[2][1] - pts[1][1]) ** 2) ** 0.5]
    left = max(0.0, min(1.0, progress)) * (seg[0] + seg[1])
    w = max(2, int(0.2 * r * SS))
    col = (255, 255, 255, int(255 * alpha))
    a = min(left, seg[0])
    if a > 0:
        q = (pts[0][0] + (pts[1][0] - pts[0][0]) * a / seg[0], pts[0][1] + (pts[1][1] - pts[0][1]) * a / seg[0])
        d.line([pts[0], q], fill=col, width=w)
        d.ellipse([pts[0][0] - w / 2, pts[0][1] - w / 2, pts[0][0] + w / 2, pts[0][1] + w / 2], fill=col)
        if a >= seg[0] and left > seg[0]:
            b = left - seg[0]
            q2 = (pts[1][0] + (pts[2][0] - pts[1][0]) * b / seg[1], pts[1][1] + (pts[2][1] - pts[1][1]) * b / seg[1])
            d.line([pts[1], q2], fill=col, width=w)
            d.ellipse([q2[0] - w / 2, q2[1] - w / 2, q2[0] + w / 2, q2[1] + w / 2], fill=col)
    return img.resize((s, s), Image.LANCZOS)


def layer_rgba(t, params, size, backdrop=None, dur=None):
    W, H = size
    u, s = glass.unit(size), params["text_size"]
    canvas = glass.new_canvas(size)
    items = params["items"]
    if not items:
        return glass.to_array(canvas)
    tn = glass.tone(params["tone"])
    fade = glass.fade_out(t, dur)
    f = glass.font(34 * u * s)
    r = 20 * u * s
    padx, pady, gap, rg = 22 * u * s, 14 * u * s, 14 * u * s, 12 * u * s
    rows = [glass.lines_of(it["text"], f, 0.30 * W, params["digits"]) for it in items]
    meas = [glass.measure(ln, f) for ln in rows]
    cw = 2 * padx + 2 * r + gap + max(m[0] for m in meas)  # one width for all cards (the stack stays tidy)
    hs = [2 * pady + max(m[1], 2 * r) for m in meas]
    box = positions.box_at(params["position"], W, H, cw, sum(hs) + rg * (len(items) - 1))
    y = box[1]
    for i, ln in enumerate(rows):
        t0 = t - i * params["stagger"]
        k = glass.ease_out(t0 / POP)
        if k > 0:
            cy0 = y + (1 - k) * 18 * u
            cbox = (box[0], cy0, box[2], cy0 + hs[i])
            tile, at = glass.glass_tile(size, cbox, 16 * u * s, tn, backdrop, blur=9 * u, shadow=10 * u)
            cx = cbox[2] - at[0] - padx - r
            cy = (cbox[3] - cbox[1]) / 2 + (cbox[1] - at[1])
            txt = glass.text_tile(ln, f, tn["text"], "right")
            tile.alpha_composite(txt, (int(cx - r - gap - txt.width), int(cy - txt.height / 2)))
            tk = tick_tile(r, glass.ease_out((t0 - POP) / DRAW))
            tile.alpha_composite(tk, (int(cx - tk.width / 2), int(cy - tk.height / 2)))
            glass.paste(canvas, glass.scale_alpha(tile, k * fade), at)
        y += hs[i] + rg
    return glass.to_array(canvas)

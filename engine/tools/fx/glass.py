# -*- coding: utf-8 -*-
"""Drawing helpers of the text effects (callout, numbered, title): the bundled Persian font, text measuring, frosted-glass boxes, leader lines, number badges.
Everything is sized from the frame height (u = height / 1080), so the preview (640 px) and the Premiere export (1920 px) look the same.
Frosted glass = the picture under the box blurred and tinted. The Premiere overlay has no picture under it, so there the box is a plain semi-transparent tint
(a transparent .mov cannot blur what is behind it); the compile preview shows the real blur."""
import functools, os

from . import backend, persian

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fx", "fonts")
FONT_FILES = {False: "Vazirmatn-Regular.ttf", True: "Vazirmatn-Bold.ttf"}
SYSTEM_FONTS = (r"C:\Windows\Fonts\tahoma.ttf", r"C:\Windows\Fonts\segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial.ttf")
TONES = {"dark": dict(tint=(12, 16, 26), tint_a=0.46, text=(255, 255, 255), line=(255, 255, 255), edge=(255, 255, 255, 70), badge=(255, 255, 255), badge_text=(14, 18, 28)),
         "light": dict(tint=(250, 250, 252), tint_a=0.40, text=(16, 20, 30), line=(16, 20, 30), edge=(255, 255, 255, 140), badge=(16, 20, 30), badge_text=(255, 255, 255))}
SS = 3  # supersampling of lines and circles (smooth edges)


class TextFxError(RuntimeError):
    """The font is missing. Plain Persian + English message; the page shows str(e)."""


def font_path(bold=False):
    p = os.path.join(FONT_DIR, FONT_FILES[bool(bold)])
    if os.path.isfile(p):
        return p
    for s in SYSTEM_FONTS:  # the bundled file was deleted: an installed font that has the Arabic presentation forms still works
        if os.path.isfile(s):
            return s
    raise TextFxError("فونت وزیرمتن پیدا نشد (engine/fx/fonts). ‌کیت را دوباره به‌روز کن / the bundled Vazirmatn font is missing: update the kit")


@functools.lru_cache(maxsize=64)
def font(px, bold=False):
    backend.need_pil_np()
    from PIL import ImageFont
    return ImageFont.truetype(font_path(bold), max(6, int(round(px))), layout_engine=ImageFont.Layout.BASIC)


def unit(size):
    return size[1] / 1080.0


def tone(name):
    return TONES.get(name) or TONES["dark"]


def lines_of(text, fnt, max_w, digits="persian"):
    """The visual lines (strings to draw left to right) of a label, wrapped to max_w pixels. Explicit line breaks are kept."""
    out = []
    for para in str(text or "").split("\n"):
        for ln in persian.wrap(para, lambda s: fnt.getlength(s), max_w):
            out.append(persian.visual(ln, digits))
    return out or [""]


def measure(lines, fnt, gap=1.25):
    """(width, height, line height) of the drawn lines."""
    asc, desc = fnt.getmetrics()
    lh = int(round(max(asc + desc, fnt.size * gap)))
    return int(max([fnt.getlength(s) for s in lines] + [0])) + 1, lh * len(lines), lh


def text_tile(lines, fnt, color, align="center", pad=0):
    """RGBA tile with the lines drawn (alignment inside the tile: left / center / right)."""
    from PIL import Image, ImageDraw
    w, h, lh = measure(lines, fnt)
    tile = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    asc, desc = fnt.getmetrics()
    for i, s in enumerate(lines):
        x = pad + {"left": 0, "center": (w - fnt.getlength(s)) / 2, "right": w - fnt.getlength(s)}[align]
        base = pad + i * lh + (lh - asc - desc) / 2 + asc
        d.text((x, base), s, font=fnt, fill=tuple(color) + (255,), anchor="ls")
    return tile


def scale_alpha(tile, k):
    if k >= 0.999:
        return tile
    a = tile.getchannel("A")
    tile = tile.copy()
    tile.putalpha(a.point(lambda v: int(v * max(0.0, k))))
    return tile


def glass_tile(size, box, radius, tn, backdrop=None, blur=0.0, shadow=0.0):
    """A frosted-glass rounded box. box = (x0, y0, x1, y1) in frame pixels. Returns (tile RGBA, (left, top)) where the tile is a little bigger than the box (soft shadow room)."""
    np, Image = backend.need_pil_np()
    from PIL import ImageDraw, ImageFilter
    W, H = size
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    bw, bh = max(2, x1 - x0), max(2, y1 - y0)
    pad = int(max(2, shadow * 3)) if shadow else 2
    tw, th = bw + 2 * pad, bh + 2 * pad
    m2 = Image.new("L", (tw * 2, th * 2), 0)
    ImageDraw.Draw(m2).rounded_rectangle([pad * 2, pad * 2, (pad + bw) * 2 - 1, (pad + bh) * 2 - 1], radius=radius * 2, fill=255)
    mask = m2.resize((tw, th), Image.LANCZOS)
    t = tn["tint"]
    if backdrop is not None:  # the picture under the box, blurred, then tinted
        bx0, by0 = x0 - pad, y0 - pad
        r = max(1.0, blur)
        e = int(r * 3)
        cx0, cy0, cx1, cy1 = max(0, bx0 - e), max(0, by0 - e), min(W, bx0 + tw + e), min(H, by0 + th + e)
        crop = Image.fromarray(np.ascontiguousarray(backdrop[cy0:cy1, cx0:cx1])).filter(ImageFilter.GaussianBlur(r))
        under = Image.new("RGB", (tw, th), tuple(t))
        under.paste(crop, (cx0 - bx0, cy0 - by0))
        fill = Image.blend(under, Image.new("RGB", (tw, th), tuple(t)), tn["tint_a"])
        tile = fill.convert("RGBA")
        tile.putalpha(mask)
    else:  # transparent overlay: nothing to blur, so a plain tint a little stronger
        tile = Image.new("RGBA", (tw, th), tuple(t) + (0,))
        tile.putalpha(mask.point(lambda v: int(v * min(1.0, tn["tint_a"] + 0.12))))
    edge = Image.new("RGBA", (tw * 2, th * 2), (0, 0, 0, 0))  # thin light edge
    ImageDraw.Draw(edge).rounded_rectangle([pad * 2, pad * 2, (pad + bw) * 2 - 1, (pad + bh) * 2 - 1], radius=radius * 2, outline=tn["edge"], width=2)
    tile = Image.alpha_composite(tile, edge.resize((tw, th), Image.LANCZOS))
    if shadow:
        sh = Image.new("L", (tw, th), 0)
        sh.paste(mask.point(lambda v: int(v * 0.35)), (0, int(shadow * 0.4)))
        sh = sh.filter(ImageFilter.GaussianBlur(shadow))
        base = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        base.putalpha(sh)
        tile = Image.alpha_composite(base, tile)
    return tile, (x0 - pad, y0 - pad)


def paste(canvas, tile, at):
    """Alpha-composite a tile onto the RGBA canvas at (left, top), clipped to the canvas."""
    from PIL import Image
    left, top = int(at[0]), int(at[1])
    W, H = canvas.size
    sx, sy = max(0, -left), max(0, -top)
    ex, ey = min(tile.width, W - left), min(tile.height, H - top)
    if ex <= sx or ey <= sy:
        return
    part = tile.crop((sx, sy, ex, ey))
    reg = canvas.crop((left + sx, top + sy, left + ex, top + ey))
    canvas.paste(Image.alpha_composite(reg, part), (left + sx, top + sy))


def line_tile(p0, p1, progress, width, color, dot, alpha=1.0, pulse=0.0):
    """A leader line drawn from p0 towards p1 (progress 0..1) with a ring-and-dot at p0. Returns (tile, (left, top)) or None when nothing is visible."""
    from PIL import Image, ImageDraw
    if progress <= 0:
        return None
    x0, y0 = p0
    x1, y1 = p0[0] + (p1[0] - p0[0]) * progress, p0[1] + (p1[1] - p0[1]) * progress
    ring = dot * (1.7 + 0.5 * pulse)
    pad = int(ring + width * 2 + 4)
    L, T = int(min(x0, x1) - pad), int(min(y0, y1) - pad)
    R, B = int(max(x0, x1) + pad), int(max(y0, y1) + pad)
    w, h = R - L, B - T
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    a = int(255 * min(1.0, alpha))
    pts = [((x0 - L) * SS, (y0 - T) * SS), ((x1 - L) * SS, (y1 - T) * SS)]
    d.line(pts, fill=(0, 0, 0, int(a * 0.35)), width=int(width * 2.6 * SS))  # dark halo so the line reads on bright pictures too
    d.line(pts, fill=tuple(color) + (a,), width=max(1, int(width * SS)))
    cx, cy = (x0 - L) * SS, (y0 - T) * SS
    d.ellipse([cx - ring * SS, cy - ring * SS, cx + ring * SS, cy + ring * SS], outline=tuple(color) + (int(a * 0.8),), width=max(1, int(width * SS)))
    d.ellipse([cx - dot * SS, cy - dot * SS, cx + dot * SS, cy + dot * SS], fill=tuple(color) + (a,))
    return img.resize((w, h), Image.LANCZOS), (L, T)


def badge_tile(number_text, r, tn, fnt, scale=1.0, alpha=1.0):
    """A filled circle with a number in it (visual text already). Returns (tile, (cx offset, cy offset)) centred on (r+pad, r+pad)."""
    from PIL import Image, ImageDraw
    rr = r * scale
    pad = int(r * 0.45) + 2
    s = int(2 * (r + pad))
    img = Image.new("RGBA", (s * SS, s * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = s * SS / 2
    d.ellipse([c - (rr + 3) * SS * 0.9, c - (rr + 3) * SS * 0.9, c + (rr + 3) * SS * 0.9, c + (rr + 3) * SS * 0.9], fill=(0, 0, 0, int(70 * alpha)))
    d.ellipse([c - rr * SS, c - rr * SS, c + rr * SS, c + rr * SS], fill=tuple(tn["badge"]) + (int(255 * alpha),))
    img = img.resize((s, s), Image.LANCZOS)
    if scale > 0.3:
        f = fnt
        w = f.getlength(number_text)
        ImageDraw.Draw(img).text((s / 2 - w / 2, s / 2 - f.size * 0.62), number_text, font=f, fill=tuple(tn["badge_text"]) + (int(255 * alpha),))
    return img, s / 2


@functools.lru_cache(maxsize=32)
def _label_tile(text, h):
    """Small translucent dark pill with the shot id (preview only)."""
    from PIL import Image, ImageDraw
    f = font(max(10, h * 0.026), True)
    pad = max(4, int(h * 0.012))
    w = int(f.getlength(text)) + 2 * pad
    hh = int(f.size * 1.3) + pad
    img = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, hh - 1), radius=hh // 4, fill=(0, 0, 0, 140))
    d.text((pad, pad * 0.5), text, font=f, fill=(255, 255, 255, 220))
    return img


def label_frame(frame, text):
    """Return a copy of an h x w x 3 uint8 frame with the shot id in the top-right corner."""
    from PIL import Image
    np = backend.need_pil_np()[0]
    im = Image.fromarray(frame).convert("RGBA")
    tile = _label_tile(text, im.height)
    margin = max(4, int(im.height * 0.02))
    paste(im, tile, (im.width - tile.width - margin, margin))
    return np.asarray(im.convert("RGB"), dtype=np.uint8).copy()


def new_canvas(size):
    from PIL import Image
    return Image.new("RGBA", size, (0, 0, 0, 0))


def to_array(canvas):
    np = backend.need_pil_np()[0]
    return np.asarray(canvas, dtype=np.uint8).copy()


def ease_out(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def ease_back(x):
    """0..1 with a small overshoot (a marker popping in)."""
    x = min(1.0, max(0.0, x))
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def fade_out(t, dur, span=0.4):
    """1 until the last `span` seconds of the effect, then down to 0 (dur None = never fades)."""
    if not dur or dur <= span:
        return 1.0
    return min(1.0, max(0.0, (dur - t) / span))

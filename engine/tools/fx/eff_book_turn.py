# -*- coding: utf-8 -*-
"""The first picture turns like a book page (real 3D curl with a paper back and a shadow) and shows the next one.
Rendered with Three.js (local copy in book_turn/) in headless Chrome through playwright with software WebGL, so it works without a GPU or internet.
Exported as a small rendered clip like the other transitions."""
import atexit, base64, io, os

from . import backend
from .base import clamp, p_choice, p_float, smooth

META = {"id": "book_turn", "category": "transition", "type": "live", "title_fa": "ورق خوردن کتاب", "title_en": "Book page turn",
        "params": {"dir": p_choice("جهت ورق زدن", "rtl", ["rtl", "ltr"]),
                   "bend": p_float("خمیدگی ورق", 0.5, 0.0, 1.0),
                   "shadow": p_float("سایه", 0.5, 0.0, 0.8)},
        "backend": "pillow_numpy", "fallback": False, "sample": {"dir": "rtl", "bend": 0.6, "shadow": 0.5}}

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "book_turn")
PAGE = os.path.join(HERE, "page.html")
CHROME_ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader", "--no-sandbox"]
CHROME_PATHS = ("/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser")
_S = {}   # one headless browser + page per frame size, shared by all frames of a clip


class BookTurnUnavailable(backend.MissingLibrary):
    """Plain Persian + English message when playwright or Chrome is missing (the UI shows str(e), never a traceback)."""


def _close():
    for k in list(_S):
        s = _S.pop(k)
        for fn in (s["browser"].close, s["pw"].stop):
            try:
                fn()
            except Exception:
                pass


atexit.register(_close)


def _session(size):
    key = tuple(size)
    if key in _S:
        return _S[key]["page"]
    _close()   # one size at a time: a different size starts a fresh page
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        raise BookTurnUnavailable("playwright نصب نیست؛ برای «ورق خوردن کتاب» لازم است. نصب: pip install playwright / playwright is not installed: pip install playwright")
    pw = sync_playwright().start()
    try:
        exe = next((c for c in CHROME_PATHS if os.path.exists(c)), None)
        browser = pw.chromium.launch(headless=True, args=CHROME_ARGS, **({"executable_path": exe} if exe else {}))
    except Exception as e:
        pw.stop()
        raise BookTurnUnavailable("Chrome برای «ورق خوردن کتاب» پیدا یا اجرا نشد (%s). Chrome یا «playwright install chromium» لازم است. / Chrome could not be started for the book turn." % str(e).splitlines()[0][:120])
    page = browser.new_page(viewport={"width": int(size[0]), "height": int(size[1])}, device_scale_factor=1)
    _S[key] = dict(pw=pw, browser=browser, page=page)
    page.goto("file://" + PAGE.replace(os.sep, "/"))
    page.wait_for_function("typeof THREE !== 'undefined' && typeof BT !== 'undefined'")
    page.evaluate("([w, h]) => BT.init(w, h)", [int(size[0]), int(size[1])])
    return page


def _url(img, Image, np):
    buf = io.BytesIO()
    Image.fromarray(img[:, :, :3]).save(buf, "PNG", compress_level=1)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def blend(a, b, p, params):
    np, Image = backend.need_pil_np()
    p = clamp(p)
    if p <= 0:
        return a.copy()
    if p >= 1:
        return b.copy()
    h, w = a.shape[:2]
    page = _session((w, h))
    opts = {"dir": 1 if params["dir"] == "rtl" else -1, "bend": params["bend"], "shadow": params["shadow"]}
    data = page.evaluate("([a, b, p, o]) => BT.draw(a, b, p, o)", [_url(a, Image, np), _url(b, Image, np), smooth(p), opts])
    out = Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[1]))).convert("RGB")
    return np.asarray(out, dtype=np.uint8).copy()

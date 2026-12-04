# -*- coding: utf-8 -*-
"""Which optional libraries exist. Nothing here is needed to start the server: a missing library only gives a clear message when an effect is used.
No effect file may import cv2 at its top: use backend.cv2() inside the function that needs it (and check HAVE_CV2 first)."""
import importlib

INSTALL_HINT = "pip install pillow numpy"
CV2_HINT = "pip install opencv-python-headless"


def _probe(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:  # ImportError, or a broken install: either way the library is not usable
        return False


HAVE_PIL_NP = _probe("PIL") and _probe("numpy")
HAVE_CV2 = _probe("cv2") and HAVE_PIL_NP


class MissingLibrary(RuntimeError):
    """Raised (with a plain Persian + English message) when a needed library is missing. The UI shows str(e); it is never a traceback."""


def missing_message(what="pillow_numpy"):
    if what == "opencv":
        return "OpenCV نصب نیست (اختیاری): افکت با کیفیت کمتر ساخته می‌شود. نصب: %s / OpenCV is not installed (optional)." % CV2_HINT
    return "Pillow و numpy نصب نیستند. نصب: %s / Pillow and numpy are not installed: %s" % (INSTALL_HINT, INSTALL_HINT)


def need_pil_np():
    """Return (numpy, PIL.Image modules) or raise MissingLibrary with the install hint."""
    if not HAVE_PIL_NP:
        raise MissingLibrary(missing_message())
    import numpy
    from PIL import Image
    return numpy, Image


def cv2():
    """The cv2 module, or None when OpenCV is missing (callers then use their numpy fallback)."""
    if not HAVE_CV2:
        return None
    return importlib.import_module("cv2")


def status():
    return dict(pillow_numpy=HAVE_PIL_NP, opencv=HAVE_CV2)

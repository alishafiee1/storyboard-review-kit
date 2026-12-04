# -*- coding: utf-8 -*-
"""Helpers of the effects tests: a small throw-away project (story + pictures) and a patch that points every module's ROOT at it. Not a test file."""
import contextlib, os, shutil, sys, tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import kitcore  # noqa: E402
# Every module that keeps its own copy of ROOT must be loaded BEFORE project() patches them, or a later import would keep a deleted temp folder.
import aicore, aiguard, flowname, history, media, premiere_check, premiere_export, settings, story, fxapi  # noqa: E402,F401

STORY = """# قسمت ۱: «آزمون» | توضیح
# English title: Fx Test

speaker: راوی | #1565c0 | george | گرم

=== scene-00 | تامبنیل | - ===
[IMG000]
act: x

=== scene-01 | هوک | 0:00-0:15 ===
[IMG001]
fx: زوم آهسته و گرد و غبار
say: راوی | سلام به همه شما دوستان عزیز.
en: Hello.
[IMG002]
say: راوی | یک دو سه.
en: One two three.

=== scene-02 | پایان | 0:15-0:30 ===
[IMG003]
say: راوی | تمام شد.
en: End.
"""
SHOTS = ("IMG001", "IMG002", "IMG003")


def make_image(path, color, size=(96, 54)):
    from PIL import Image
    import numpy as np
    w, h = size
    a = np.zeros((h, w, 3), dtype=np.uint8)
    a[..., 0] = np.linspace(0, color[0], w, dtype=np.uint8)[None, :]
    a[..., 1] = np.linspace(0, color[1], h, dtype=np.uint8)[:, None]
    a[..., 2] = color[2]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(a).save(path)


def build_project(root, story=STORY, size=(96, 54)):
    os.makedirs(os.path.join(root, "scenario"), exist_ok=True)
    with open(os.path.join(root, "scenario", "story.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(story)
    for i, s in enumerate(SHOTS):
        make_image(os.path.join(root, "images", "scenes", "%s_pic.png" % s), (200 - i * 60, 150 + i * 30, 40 + i * 70), size)
    return root


@contextlib.contextmanager
def project(story=STORY, size=(96, 54)):
    """A temp project; every loaded module whose ROOT / STORY is the real one is pointed at it (and put back afterwards)."""
    root = os.path.realpath(tempfile.mkdtemp(prefix="srk-fx-"))
    build_project(root, story, size)
    old_root, old_story = kitcore.ROOT, kitcore.STORY
    patches = []
    for m in list(sys.modules.values()):
        if getattr(m, "ROOT", None) == old_root and hasattr(m, "__file__"):
            patches.append(mock.patch.object(m, "ROOT", root))
        if getattr(m, "STORY", None) == old_story and hasattr(m, "__file__"):
            patches.append(mock.patch.object(m, "STORY", os.path.join(root, "scenario", "story.txt")))
    for p in patches:
        p.start()
    try:
        yield root
    finally:
        for p in reversed(patches):
            p.stop()
        shutil.rmtree(root, ignore_errors=True)


def tree(root, skip=(".kit",)):
    """{relative path: bytes} of every file of the project (to prove nothing else was written)."""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not (os.path.relpath(os.path.join(d, x), root).replace("\\", "/") in skip)]
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root).replace("\\", "/")] = fh.read()
    return out

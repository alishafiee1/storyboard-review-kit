# -*- coding: utf-8 -*-
"""Per-shot Compile (preview): renders ONLY one shot (its picture or clip, every effect of its scene.json, speed) with `handles` seconds of the previous shot's tail
before it and the next shot's head after it, each with its own scene, and the transitions of the two cuts. A small h264 file in .kit/fx-cache (see cache.py).
Nothing outside .kit/fx-cache is written. ffmpeg is always started with an argument list (never a shell)."""
import os, shutil, subprocess

from . import backend, cache, compose, glass, project, registry, scene as sc
from .base import fill

FPS, MAX_W, CRF = 25, 640, "28"


class FxError(RuntimeError):
    """A plain, human message (Persian + English). The page shows str(e); never a traceback."""


def find_ffmpeg():
    return shutil.which("ffmpeg")


def clamp_handles(h):
    try:
        h = float(h)
    except (TypeError, ValueError):
        return 2.0
    return min(5.0, max(0.0, h)) if h == h else 2.0


def preview_size(width=MAX_W):
    try:
        w = int(width)
    except (TypeError, ValueError):
        w = MAX_W
    w = min(MAX_W, max(64, w)) // 2 * 2
    return w, max(2, round(w * 9 / 16) // 2 * 2)


def _need(shot, why):
    return FxError("نمای %s %s / shot %s: %s" % (shot, why[0], shot, why[1]))


def make_plan(root, shot, handles=2, lang="fa", width=MAX_W, fps=FPS):
    """Everything compile needs, with no rendering: neighbours, scenes, inputs, frame counts, size. Raises FxError / ValueError with a plain message."""
    from . import catalog
    sc.check_shot(shot)
    tl = project.timeline(lang)
    idx = next((i for i, e in enumerate(tl) if e["id"] == shot), None)
    if idx is None:
        raise ValueError("نمای %s در فیلم نیست (کنار گذاشته شده یا در سناریو نیست) / shot %s is not part of the film" % (shot, shot))
    cat, handles = catalog.by_id(), clamp_handles(handles)
    plan = dict(size=preview_size(width), fps=fps, handles=handles, shots={})
    for role, j in (("prev", idx - 1), ("cur", idx), ("next", idx + 1)):
        e = tl[j] if 0 <= j < len(tl) else None
        inp = project.input_of(e) if e else None
        if role == "cur" and inp is None:
            raise _need(shot, ("هنوز تصویر ندارد", "has no picture yet"))
        if e is None or inp is None:
            plan["shots"][role] = None
            continue
        scene, _ = project.scene_for(e["id"], e.get("fx", ""), cat)
        sc.validate(scene, cat)
        plan["shots"][role] = dict(id=e["id"], kind=inp[0], path=inp[1], dur=max(e["dur"], 1.0 / fps), scene=scene, hash=sc.canonical_hash(scene))
    cur, prev, nxt = (plan["shots"][r] for r in ("cur", "prev", "next"))
    plan["n_main"] = max(1, round(cur["dur"] * fps))
    plan["n_pre"] = round(min(handles, prev["dur"]) * fps) if prev else 0
    plan["n_post"] = round(min(handles, nxt["dur"]) * fps) if nxt else 0
    plan["tr_in"] = sc.cut_transition(prev["scene"], cur["scene"]) if prev and plan["n_pre"] else None
    plan["tr_out"] = sc.cut_transition(cur["scene"], nxt["scene"]) if nxt and plan["n_post"] else None
    return plan


def plan_key(root, plan):
    parts = dict(v=cache.FX_VERSION, label=1, fps=plan["fps"], size=list(plan["size"]), frames=[plan["n_pre"], plan["n_main"], plan["n_post"]], shots={})
    for role, s in plan["shots"].items():
        parts["shots"][role] = None if s is None else dict(id=s["id"], scene=s["hash"], kind=s["kind"], input=cache.file_sha256(s["path"]), dur=round(s["dur"], 4))
    return cache.make_key(parts)


def _blend(tr, a, b, p):
    mod = registry.get(tr["effect"])
    return mod.blend(a, b, p, fill(mod.META, tr.get("params")))


def frames(plan, ffmpeg, progress=None, label=False):
    """Yield every frame (uint8 h x w x 3) of the compile result in order."""
    size, fps = plan["size"], plan["fps"]
    n_pre, n_main, n_post = plan["n_pre"], plan["n_main"], plan["n_post"]
    total = n_pre + n_main + n_post
    rs = {}
    try:
        for role, s in plan["shots"].items():
            if s is not None:
                t0 = s["dur"] - n_pre / fps if role == "prev" else 0.0
                rs[role] = compose.ShotRenderer(s["scene"], s["kind"], s["path"], s["dur"], size, fps, ffmpeg, t0=max(0.0, t0))
        cur, prev, nxt = plan["shots"]["cur"], plan["shots"]["prev"], plan["shots"]["next"]
        h1 = h2 = 0
        if plan["tr_in"]:
            h1 = min(round(plan["tr_in"]["dur"] * fps / 2), n_pre, n_main)
        if plan["tr_out"]:
            h2 = min(round(plan["tr_out"]["dur"] * fps / 2), n_post, n_main)
        cut2 = n_pre + n_main
        for i in range(total):
            if h1 and n_pre - h1 <= i < n_pre + h1:
                p = (i - (n_pre - h1)) / (2.0 * h1)
                f = _blend(plan["tr_in"], rs["prev"].frame(prev["dur"] + (i - n_pre) / fps), rs["cur"].frame((i - n_pre) / fps), p)
            elif h2 and cut2 - h2 <= i < cut2 + h2:
                p = (i - (cut2 - h2)) / (2.0 * h2)
                f = _blend(plan["tr_out"], rs["cur"].frame((i - n_pre) / fps), rs["next"].frame((i - cut2) / fps), p)
            elif i < n_pre:
                f = rs["prev"].frame(prev["dur"] + (i - n_pre) / fps)
            elif i < cut2:
                f = rs["cur"].frame((i - n_pre) / fps)
            else:
                f = rs["next"].frame((i - cut2) / fps)
            role = "prev" if i < n_pre else ("cur" if i < cut2 else "next")
            yield glass.label_frame(f, plan["shots"][role]["id"]) if label else f
            if progress:
                progress(i + 1, total)
    finally:
        for r in rs.values():
            r.close()


def encode(frame_iter, size, fps, out, ffmpeg):
    """Pipe raw frames into ffmpeg (h264, yuv420p, crf 28, faststart). The command is a list; there is no shell."""
    w, h = size
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", CRF, "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for f in frame_iter:
            pr.stdin.write(f.tobytes())
        pr.stdin.close()
        err = pr.stderr.read().decode("utf-8", "replace")[-300:]
        rc = pr.wait()
    except (OSError, ValueError) as e:
        pr.kill()
        raise FxError("ffmpeg کار را متوقف کرد: %s / ffmpeg stopped: %s" % (e, e))
    if rc:
        raise FxError("ffmpeg خطا داد / ffmpeg failed: " + err)


def compile_shot(root, shot, handles=2, lang="fa", width=MAX_W, fps=FPS, progress=None):
    """Render (or find in the cache) the preview of one shot. Returns {ok, cached, key, file, pre, main, post, size, fps}."""
    plan = make_plan(root, shot, handles, lang, width, fps)
    key = plan_key(root, plan)
    meta = cache.lookup(root, key)
    if meta:
        return dict(meta, ok=True, cached=True)
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise FxError("ffmpeg پیدا نشد؛ آن را نصب کن و دوباره امتحان کن (winget install ffmpeg) / ffmpeg was not found: install it, then compile again")
    if not backend.HAVE_PIL_NP:
        raise FxError(backend.missing_message())
    d = cache.entry_dir(root, key)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "preview.tmp.mp4")
    try:
        encode(frames(plan, ffmpeg, progress, label=True), plan["size"], plan["fps"], tmp, ffmpeg)
        os.replace(tmp, os.path.join(d, "preview.mp4"))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    meta = dict(key=key, shot=shot, file=cache.rel_path(key), pre=plan["n_pre"] / fps, main=plan["n_main"] / fps, post=plan["n_post"] / fps, size=list(plan["size"]), fps=fps, handles=plan["handles"])
    cache.store_meta(root, key, meta)
    return dict(meta, ok=True, cached=False)

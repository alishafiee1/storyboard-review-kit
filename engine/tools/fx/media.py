# -*- coding: utf-8 -*-
"""Render the files the effects Premiere export needs: baked base clips (ProRes 422 or a PNG sequence), alpha overlay clips for particles (ProRes 4444),
small transition clips for the transitions Premiere has no native version of. Every render is cached by the R5 key rules (cache.py): same inputs, no render.
Frames are piped into ffmpeg (argument list, never a shell)."""
import os, re, shutil, subprocess

from . import backend, cache, compose, registry, scene as sc
from .base import LOOP, fill
from .compile import FxError, find_ffmpeg


def need_ffmpeg():
    f = find_ffmpeg()
    if not f:
        raise FxError("ffmpeg پیدا نشد؛ آن را نصب کن (winget install ffmpeg) / ffmpeg was not found: install it first")
    if not backend.HAVE_PIL_NP:
        raise FxError(backend.missing_message())
    return f


def prores_args(ffmpeg, size, fps, alpha, out):
    """The ffmpeg command (a list) that turns raw frames on stdin into ProRes: 4444 with alpha for overlays, 422 for baked base clips."""
    w, h = size
    src = ["-f", "rawvideo", "-pix_fmt", "rgba" if alpha else "rgb24", "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "-"]
    if alpha:
        enc = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0"]
    else:
        enc = ["-c:v", "prores_ks", "-profile:v", "2", "-pix_fmt", "yuv422p10le", "-vendor", "apl0"]
    return [ffmpeg, "-y", "-loglevel", "error"] + src + enc + [out]


def h264_args(ffmpeg, size, fps, out):
    w, h = size
    return [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "-",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", out]


def pipe(args, frame_iter):
    pr = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for f in frame_iter:
            pr.stdin.write(f.tobytes())
        pr.stdin.close()
        err = pr.stderr.read().decode("utf-8", "replace")[-300:]
        rc = pr.wait()
    except (OSError, ValueError) as e:
        pr.kill()
        raise FxError("ffmpeg کار را متوقف کرد / ffmpeg stopped: %s" % e)
    if rc:
        raise FxError("ffmpeg خطا داد / ffmpeg failed: " + err)


def probe(ffmpeg, path):
    """(seconds, width, height) of a video file through `ffmpeg -i` (no ffprobe needed). FxError when it cannot be read."""
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True, text=True, errors="replace")
    d = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    s = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", r.stderr)
    if not d or not s:
        raise FxError("فایل ویدیو خوانده نشد / cannot read the video: %s" % os.path.basename(path))
    return int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)), int(s.group(1)), int(s.group(2))


def _copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src) or cache.file_sha256(dst) != cache.file_sha256(src):
        shutil.copyfile(src, dst)
    return dst


def _cached(root, key, name, make):
    """The cache file `name` of this key (made by make(path) when missing)."""
    path = os.path.join(cache.entry_dir(root, key), name)
    if cache.lookup(root, key, name):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp" + os.path.splitext(name)[1]
    try:
        make(tmp)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    cache.store_meta(root, key, dict(key=key, file=cache.rel_path(key, name), kind="export"))
    return path


def baked_scene(scene):
    """The scene with only its baked effects and speed 1 (Premiere applies the speed itself)."""
    s = dict(scene, effects=[e for e in scene.get("effects", []) if registry.get(e["effect"]).META["type"] == "baked"], speed=1.0, transition_out=None)
    return s


def has_baked(scene):
    return any(registry.get(e["effect"]).META["type"] == "baked" for e in scene.get("effects", []))


def render_baked(root, kind, path, scene, dur, size, fps, fmt, out_dir, name, ffmpeg=None):
    """The shot's base clip with every baked effect rendered in. Returns (file path inside out_dir, number of frames).
    dur = seconds of source the clip must hold (shot length x speed). fmt: 'prores' -> <name>.mov, 'png' -> <name>/<name>_00001.png ..."""
    ffmpeg = ffmpeg or need_ffmpeg()
    bs = baked_scene(scene)
    n = max(1, round(dur * fps))
    key = cache.make_key(dict(v=cache.FX_VERSION, what="baked", scene=sc.canonical_hash(bs), input=cache.file_sha256(path), kind=kind, size=list(size), fps=fps, n=n, fmt=fmt))

    def frames():
        r = compose.ShotRenderer(bs, kind, path, n / fps, size, fps, ffmpeg)
        try:
            for i in range(n):
                yield r.frame(i / fps)
        finally:
            r.close()
    if fmt == "png":
        d = os.path.join(cache.entry_dir(root, key), "frames")
        if not cache.lookup(root, key, "frames/%s_00001.png" % name):
            from PIL import Image
            os.makedirs(d, exist_ok=True)
            for i, f in enumerate(frames()):
                Image.fromarray(f).save(os.path.join(d, "%s_%05d.png" % (name, i + 1)))
            cache.store_meta(root, key, dict(key=key, file=cache.rel_path(key, "frames/%s_00001.png" % name), kind="export"))
        for i in range(n):
            _copy(os.path.join(d, "%s_%05d.png" % (name, i + 1)), os.path.join(out_dir, name, "%s_%05d.png" % (name, i + 1)))
        return os.path.join(out_dir, name, "%s_00001.png" % name), n
    src = _cached(root, key, name + ".mov", lambda tmp: pipe(prores_args(ffmpeg, size, fps, False, tmp), frames()))
    return _copy(src, os.path.join(out_dir, name + ".mov")), n


def render_overlay(root, effect, size, fps, out_dir, ffmpeg=None):
    """One seamless loop (at most LOOP seconds) of a particle effect as a ProRes 4444 clip with alpha. `effect` = a compose.resolve() entry. Returns (path, frames)."""
    ffmpeg = ffmpeg or need_ffmpeg()
    once = bool(getattr(effect["mod"], "TEXT_FX", False))  # text effects play once over their whole length (no backdrop: the overlay is transparent)
    span = effect["end"] - effect["start"]
    n = max(1, round((span if once else min(LOOP, span)) * fps))
    params = fill(effect["mod"].META, effect["params"])
    key = cache.make_key(dict(v=cache.FX_VERSION, what="overlay", effect=effect["effect"], params=params, size=list(size), fps=fps, n=n))
    name = "FX_%s_%s.mov" % (effect["effect"], key[:8])
    if once:
        frames = (effect["mod"].layer_rgba(i / fps, params, size, backdrop=None, dur=n / fps) for i in range(n))
    else:
        frames = (effect["mod"].layer_rgba(i / fps, params, size) for i in range(n))
    src = _cached(root, key, name, lambda tmp: pipe(prores_args(ffmpeg, size, fps, True, tmp), frames))
    return _copy(src, os.path.join(out_dir, name)), n


def render_transition(root, a, b, tr, size, fps, out_dir, ffmpeg=None):
    """A small clip of the blend between the end of shot `a` and the start of shot `b` (dicts: scene, kind, path, dur). Returns (path, frames)."""
    ffmpeg = ffmpeg or need_ffmpeg()
    n = max(2, round(tr["dur"] * fps))
    mod = registry.get(tr["effect"])
    params = fill(mod.META, tr.get("params"))
    key = cache.make_key(dict(v=cache.FX_VERSION, what="transition", effect=tr["effect"], params=params, dur=tr["dur"], size=list(size), fps=fps,
                              a=[sc.canonical_hash(a["scene"]), cache.file_sha256(a["path"]), round(a["dur"], 4)], b=[sc.canonical_hash(b["scene"]), cache.file_sha256(b["path"])]))
    name = "TRANS_%s_%s_%s.mp4" % (tr["effect"], os.path.splitext(os.path.basename(a["path"]))[0][:12].replace(" ", "_"), key[:8])

    def frames():
        ra = compose.ShotRenderer(a["scene"], a["kind"], a["path"], a["dur"], size, fps, ffmpeg, t0=max(0.0, a["dur"] - n / fps / 2), overlays=False)
        rb = compose.ShotRenderer(b["scene"], b["kind"], b["path"], b["dur"], size, fps, ffmpeg, overlays=False)
        try:
            for i in range(n):
                t = i / fps - n / fps / 2
                yield mod.blend(ra.frame(a["dur"] + t), rb.frame(max(0.0, t)), i / (n - 1), params)
        finally:
            ra.close()
            rb.close()
    src = _cached(root, key, name, lambda tmp: pipe(h264_args(ffmpeg, size, fps, tmp), frames()))
    return _copy(src, os.path.join(out_dir, name)), n

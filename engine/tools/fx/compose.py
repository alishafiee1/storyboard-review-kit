# -*- coding: utf-8 -*-
"""Draws any frame of one shot from its scene.json: the picture (or clip), baked effects on the pixels, live motion as a camera transform,
live particle overlays on top. The same motion keyframes (motion_curves) are written into the Premiere XML, so preview and export agree."""
import math, subprocess

from . import backend, registry
from .base import fill

NEUTRAL = {"scale": 1.0, "rotation": 0.0, "center_x": 0.0, "center_y": 0.0}


def resolve(scene, dur, catalog=None):
    """The scene's effects as [{id, mod, kind, type, params, start, end}] with defaults filled in and end = shot length when empty."""
    out = []
    for e in scene.get("effects", []):
        mod = registry.get(e["effect"])
        end = e.get("end")
        out.append(dict(id=e["id"], effect=e["effect"], mod=mod, kind=registry.kind(e["effect"]), type=mod.META["type"], params=fill(mod.META, e.get("params")),
                        start=float(e.get("start") or 0.0), end=float(dur if end is None else min(end, dur))))
    return out


def motion_curves(effects, fps):
    """{param: [(time, value)]} for the live motion effects together: scale multiplies, rotation and centre add. Times are seconds from the shot start."""
    np = backend.need_pil_np()[0]
    per = []
    for e in effects:
        if e["kind"] != "motion" or e["end"] <= e["start"]:
            continue
        rows = {}
        for k in e["mod"].keyframes(e["params"], e["end"] - e["start"], fps):
            rows.setdefault(k["param"], []).append((k["when"] + e["start"], k["value"]))
        per.append({p: sorted(v) for p, v in rows.items()})
    out = {}
    for p in NEUTRAL:
        having = [r[p] for r in per if p in r]
        if not having:
            continue
        times = sorted({round(t, 6) for r in having for t, _ in r})
        vals = []
        for t in times:
            v = NEUTRAL[p]
            for r in per:
                if p in r:
                    x = float(np.interp(t, [a for a, _ in r[p]], [b for _, b in r[p]]))
                    v = v * x if p == "scale" else v + x
            vals.append(v)
        out[p] = list(zip(times, vals))
    return out


def sample(curves, name, t):
    np = backend.need_pil_np()[0]
    c = curves.get(name)
    return NEUTRAL[name] if not c else float(np.interp(t, [a for a, _ in c], [b for _, b in c]))


def transform(img, size, scale, rot, cx, cy):
    """Scale about the centre, rotate (degrees) and shift the centre by (cx, cy) frame fractions. img: numpy uint8 h x w x 3 -> same shape."""
    np, Image = backend.need_pil_np()
    w, h = size
    k = 1.0 / max(scale, 1e-3)
    th = math.radians(rot)
    c, s = math.cos(th) * k, math.sin(th) * k
    ox, oy = w / 2.0 + cx * w, h / 2.0 + cy * h
    coef = (c, s, w / 2.0 - (c * ox + s * oy), -s, c, h / 2.0 - (-s * ox + c * oy))
    return np.asarray(Image.fromarray(img).transform(size, Image.AFFINE, coef, resample=Image.BILINEAR))


def over(frame, layer):
    """Straight-alpha RGBA uint8 over an RGB uint8 frame."""
    np = backend.need_pil_np()[0]
    a = layer[..., 3:4].astype(np.float32) / 255.0
    return np.clip(np.rint(frame.astype(np.float32) * (1 - a) + layer[..., :3].astype(np.float32) * a), 0, 255).astype(np.uint8)


def cover(img, size):
    """PIL image -> numpy uint8 of `size`, scaled to cover the frame and centre-cropped."""
    np, Image = backend.need_pil_np()
    w, h = size
    k = max(w / img.width, h / img.height)
    im = img.convert("RGB").resize((max(w, round(img.width * k)), max(h, round(img.height * k))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return np.asarray(im.crop((x, y, x + w, y + h)))


class VideoReader:
    """Frames of a clip, in order, at the preview size and rate (ffmpeg through a pipe, argument list). get(i) never goes backwards; past the end the last frame is held."""

    def __init__(self, ffmpeg, path, size, fps, start=0.0):
        self.size, self.n, self.last, self.eof = size, -1, None, False
        w, h = size
        cmd = [ffmpeg, "-loglevel", "error", "-ss", "%.3f" % max(0.0, start), "-i", path, "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (w, h, w, h),
               "-r", str(fps), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def get(self, i):
        np = backend.need_pil_np()[0]
        w, h = self.size
        while self.n < i and not self.eof:
            raw = self.p.stdout.read(w * h * 3)
            if len(raw) < w * h * 3:
                self.eof = True
                break
            self.last, self.n = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3), self.n + 1
        if self.last is None:
            self.last = np.zeros((h, w, 3), dtype=np.uint8)
        return self.last

    def close(self):
        try:
            self.p.stdout.close()
            self.p.kill()
            self.p.wait()
        except OSError:
            pass


class ShotRenderer:
    """frame(t) -> uint8 h x w x 3 for shot time t (seconds). `kind`/`path`: the picture or the clip. t0 = the first time that will be asked (a clip is read from there)."""

    def __init__(self, scene, kind, path, dur, size, fps, ffmpeg=None, t0=0.0, overlays=True):
        np, Image = backend.need_pil_np()
        self.size, self.fps, self.dur = size, fps, max(float(dur), 1.0 / fps)
        self.speed = float(scene.get("speed", 1.0))
        self.effects = resolve(scene, self.dur)
        self.curves = motion_curves(self.effects, fps)
        self.overlays, self.t0 = overlays, t0
        self.reader, self.still, self.memo = None, None, (None, None)
        if kind == "video":
            self.reader = VideoReader(ffmpeg, path, size, fps, t0 * self.speed)
        else:
            with Image.open(path) as im:
                self.still = cover(im, size)

    def close(self):
        if self.reader:
            self.reader.close()

    def source(self, te):
        if self.reader is None:
            return self.still
        return self.reader.get(int(round((te - self.t0 * self.speed) * self.fps)))

    def frame(self, t):
        t = min(max(float(t), 0.0), self.dur)
        key = round(t * self.fps)
        if self.memo[0] == key:
            return self.memo[1].copy()
        te = t * self.speed
        ctx = dict(size=self.size, fps=self.fps, dur=self.dur)
        img = self.source(te)
        for e in self.effects:
            if e["kind"] == "baked" and e["start"] <= t < e["end"]:
                img = e["mod"].render(img, te, e["params"], ctx)
        sc, rot, cx, cy = (sample(self.curves, n, t) for n in ("scale", "rotation", "center_x", "center_y"))
        if (sc, rot, cx, cy) != (1.0, 0.0, 0.0, 0.0):
            img = transform(img, self.size, sc, rot, cx, cy)
        if self.overlays:
            for e in self.effects:
                if e["kind"] == "particle" and e["start"] <= t < e["end"]:
                    if getattr(e["mod"], "TEXT_FX", False):  # text effects: shot time (not sped-up time), the picture under them for the glass blur, their own length for the fade-out
                        img = over(img, e["mod"].layer_rgba(t - e["start"], e["params"], self.size, backdrop=img, dur=e["end"] - e["start"]))
                    else:
                        img = over(img, e["mod"].layer_rgba(te - e["start"], e["params"], self.size))
        self.memo = (key, img)
        return img.copy()

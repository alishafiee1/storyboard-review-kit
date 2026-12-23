# -*- coding: utf-8 -*-
"""`premiere_export.py --fx`: the film as an xmeml v4 timeline with the effects of every shot's scene.json.
V1 = the base clip of each shot: the original picture/clip, or (only when the shot has a BAKED effect) a clip rendered with those effects (ProRes 422 .mov, or a PNG sequence).
LIVE effects are never baked: motion = Basic Motion keyframes, speed = Time Remap, particles = alpha overlay clips (ProRes 4444) on V2.. (one track per layer, no overlap),
dissolve / dip_to_white = Cross Dissolve transition items; other transitions = a small rendered clip on a dedicated top track. Audio tracks and markers are the ones of the plain export."""
import os

from . import backend, cache, catalog, compose, media, project, registry, scene as sc
from . import xml as X

SIZE = (1920, 1080)
FADE = 12  # frames of fade at the ends of a particle overlay
NATIVE_TRANSITIONS = ("dissolve", "dip_to_white")


def _image_size(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:  # no Pillow, or not a readable picture: Premiere's own scale is used
        return SIZE


def _keys(curves, fps, total):
    """(scale, rotation, center) key lists in clip frames, strictly inside 0..total, from compose.motion_curves."""
    def frames_of(*names):
        return sorted({min(total, max(0, round(t * fps))) for n in names for t, _ in curves.get(n, [])})
    scale = [(f, compose.sample(curves, "scale", f / fps)) for f in frames_of("scale")]
    rot = [(f, compose.sample(curves, "rotation", f / fps)) for f in frames_of("rotation")]
    cen = [(f, compose.sample(curves, "center_x", f / fps), compose.sample(curves, "center_y", f / fps)) for f in frames_of("center_x", "center_y")]
    return scale, rot, cen


def _fades(n, first, last):
    """Opacity keys of one overlay copy: fade in on the first copy, fade out on the last, full strength between (frames inside 0..n)."""
    f, d = max(1, min(FADE, n // 4)), {}
    for w, v in ([(0, 0.0 if first else 100.0)] + ([(f, 100.0)] if first else []) + ([(n - f, 100.0)] if last else []) + [(n, 0.0 if last else 100.0)]):
        d[w] = v
    return sorted(d.items())


def build(lang="fa", absolute=False, fps=25, out=None, baked_format="prores", size=SIZE, root=None):
    """Write the effects xmeml. Returns (path, warnings, report) with report = {baked: [shot ids], live: {shot: [effect ids]}, transition_clips: [file names], overlays: n}."""
    import audioplan
    import premiere_export as pe
    root = root or project.root()
    out = out or os.path.join(root, "premiere", "premiere_%s_fx.xml" % lang)
    xdir = os.path.dirname(os.path.abspath(out))
    mdir = os.path.join(xdir, "media")
    cat, tl, warns = catalog.by_id(), project.timeline(lang, root), []
    rep = dict(baked=[], live={}, transition_clips=[], overlays=0)
    ffm = media.need_ffmpeg() if tl else None
    files, url = X.Files(fps), lambda p: pe.path_url(p, xdir, absolute)
    v1, over, trans, audio, marks, shots, n, end = [], {}, [], {}, [], [], 0, 0
    for e in tl:
        inp = project.input_of(e)
        if inp is None:
            warns.append("%s has no picture file: left out of the video track" % e["id"])
            continue
        scene, _ = project.scene_for(e["id"], e.get("fx", ""), cat, root)
        sc.validate(scene, cat)
        sf, ef = X.frames(e["start"], fps), X.frames(e["start"] + e["dur"], fps)
        shots.append(dict(e=e, kind=inp[0], path=inp[1], scene=scene, sf=sf, ef=max(ef, sf + 1)))
    for i, s in enumerate(shots):
        e, scene, kind, sf, L = s["e"], s["scene"], s["kind"], s["sf"], s["ef"] - s["sf"]
        speed = float(scene.get("speed") or 1.0) if kind == "video" else 1.0
        src_n = max(1, round(L * speed))
        effs = compose.resolve(scene, L / fps)
        live = [x for x in effs if x["type"] == "live"]
        if live:
            rep["live"][e["id"]] = [x["effect"] for x in live]
        if media.has_baked(scene):
            rep["baked"].append(e["id"])
            path, fdur = media.render_baked(root, kind, s["path"], scene, src_n / fps, size, fps, baked_format, mdir, "BAKED_" + e["id"], ffm)
            w, h, base, still = size[0], size[1], 100.0, False
        elif kind == "video":
            path, (secs, w, h) = s["path"], media.probe(ffm, s["path"])
            fdur, base, still = max(1, round(secs * fps)), 100.0, False
            src_n = min(src_n, fdur)
            L = max(1, round(src_n / speed))
        else:
            path, (w, h), fdur, still = s["path"], _image_size(s["path"]), L, True
            base = 100.0 * max(size[0] / w, size[1] / h)
        s["ef"] = sf + L
        alpha = path.lower().endswith((".mov", ".png"))  # <alphatype>straight</alphatype> on every .mov/.png clip (harmless when opaque)
        scale, rot, cen = _keys(compose.motion_curves(effs, fps), fps, L)
        filt = X.basic_motion(scale or None, rot or None, cen or None, base)
        if speed != 1.0 and kind == "video":
            filt += X.time_remap(speed)
        n += 1
        fid = "file-%s" % e["id"]
        v1.append(X.clipitem("clipitem-%d" % n, os.path.basename(path), fid, files.ref(fid, os.path.basename(path), url(path), fdur, w, h), sf, sf + L, 0, src_n, fdur, fps, filt, still, alpha))
        end = max(end, sf + L)
        if e["scene"]:
            marks.append(pe.marker("صحنه %s: %s" % (e["scene"]["id"].replace("scene-", ""), e["scene"]["title"]), e["scene"]["fx"], sf))
        if e["fx"]:
            marks.append(pe.marker(e["id"], e["fx"], sf))
        for v in e["voices"]:
            n += 1
            vf = X.frames(v["start"], fps)
            vd = max(1, X.frames(v["start"] + v["dur"], fps) - vf)  # end rounded like the next start: two voices never overlap by a frame
            afid = "file-audio-%d" % n
            audio.setdefault(v["speaker"], []).append(X.clipitem("clipitem-%d" % n, os.path.basename(v["path"]), afid, files.ref(afid, os.path.basename(v["path"]), url(v["path"]), vd, audio=True),
                                                                 vf, vf + vd, 0, vd, vd, fps, audio=True))
        for k, x in enumerate(a for a in effs if a["kind"] == "particle"):  # one video track per overlay layer
            opath, on = media.render_overlay(root, x, size, fps, mdir, ffm)
            rep["overlays"] += 1
            a0, a1 = sf + X.frames(x["start"], fps), min(sf + L, sf + X.frames(x["end"], fps))
            ofid = "file-%s" % os.path.splitext(os.path.basename(opath))[0]
            at = a0
            while at < a1:
                m = min(on, a1 - at)
                n += 1
                filt_o = X.opacity([(0, 100.0), (m, 100.0)] if getattr(x["mod"], "TEXT_FX", False) else _fades(m, at == a0, at + m >= a1))  # text effects fade inside their own frames
                over.setdefault(k, []).append(X.clipitem("clipitem-%d" % n, os.path.basename(opath), ofid, files.ref(ofid, os.path.basename(opath), url(opath), on, size[0], size[1]),
                                                         at, at + m, 0, m, on, fps, filt_o, False, True))
                at += m
        tr = sc.cut_transition(scene, shots[i + 1]["scene"]) if i + 1 < len(shots) else None
        if tr:
            d = max(2, X.frames(tr["dur"], fps))
            cut = s["ef"]
            if tr["effect"] in NATIVE_TRANSITIONS:
                v1.append(X.transitionitem(cut - d // 2, cut - d // 2 + d))
            else:
                nx = shots[i + 1]
                if trans and cut - d // 2 < trans[-1][0]:
                    warns.append("%s: transition %s overlaps the previous transition clip: left out" % (e["id"], tr["effect"]))
                    continue
                a = dict(scene=scene, kind=kind, path=s["path"], dur=L / fps)
                b = dict(scene=nx["scene"], kind=nx["kind"], path=nx["path"], dur=(nx["ef"] - nx["sf"]) / fps)
                tpath, tn = media.render_transition(root, a, b, tr, size, fps, mdir, ffm)
                n += 1
                tfid = "file-%s" % os.path.splitext(os.path.basename(tpath))[0]
                t0 = max(0, cut - tn // 2)
                trans.append((t0 + tn, X.clipitem("clipitem-%d" % n, os.path.basename(tpath), tfid, files.ref(tfid, os.path.basename(tpath), url(tpath), tn, size[0], size[1]), t0, t0 + tn, 0, tn, tn, fps)))
                rep["transition_clips"].append(os.path.basename(tpath))
    trs = {}
    for j, s in enumerate(shots[:-1]):
        t = sc.cut_transition(s["scene"], shots[j + 1]["scene"])
        if t:
            trs[s["e"]["id"]] = (t["effect"], t["dur"])
    for tname, clips in audioplan.premiere_audio(tl, root, trs):  # music + sfx on their own audio tracks (only when scenario/audio.json exists)
        for apath, st, du, src_in in clips:
            n += 1
            vf, vd, i0 = X.frames(st, fps), max(1, X.frames(du, fps)), X.frames(src_in, fps)
            fdur = max(vd + i0, X.frames(pe.mp3_seconds(apath) or du, fps))
            afid = "file-audio-%d" % n
            audio.setdefault("♪ " + tname, []).append(X.clipitem("clipitem-%d" % n, os.path.basename(apath), afid, files.ref(afid, os.path.basename(apath), url(apath), fdur, audio=True),
                                                                      vf, vf + vd, i0, i0 + vd, fdur, fps, audio=True))
    tracks = [v1] + [over[k] for k in sorted(over)] + ([[c for _, c in trans]] if trans else [])
    name = pe.sequence_name(lang) or "%s %s" % (os.path.basename(root), lang.upper())
    doc = X.sequence(name, end, fps, size, tracks, list(audio.values()) or [[]], marks)
    os.makedirs(xdir, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)
    return out, warns, rep

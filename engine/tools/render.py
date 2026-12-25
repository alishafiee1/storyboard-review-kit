# -*- coding: utf-8 -*-
"""Render the whole film (picture + sound) to one mp4 without Premiere. Python draws each shot (the effects of its scene.json), ffmpeg joins and mixes.
  python engine/tools/render.py [--preview] [--lang fa|en] [--shot IMG031,IMG032] [--scene scene-02] [--fps 25] [-o out.mp4] [--audio-only] [--no-audio] [--report]
--preview = 540p, fast; without it = 1080p, final quality. Every shot is rendered once into .kit/render-cache (the key = scene.json + picture/clip + size + length), so changing one shot
re-renders only that shot; joining and the sound mix are fast every time. --shot / --scene render only those shots (the sound plan is rebuilt for them).
Sound: scenario/audio.json (music, ducking, sfx map): see engine/fx/render.md. Output: videos/render/preview_540p.mp4 or film_1080p.mp4 (partial renders: <name>_<what>.mp4).
The shots are placed exactly like the Premiere export (the same timeline), so the two agree."""
import argparse, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audioplan  # noqa: E402
import kitcore  # noqa: E402
from fx import backend, cache, catalog, compose, glass, media, project, scene as sc  # noqa: E402
from fx.compile import FxError  # noqa: E402

QUALITY = {"preview": dict(size=(960, 540), crf=27, preset="veryfast", name="preview_540p"), "final": dict(size=(1920, 1080), crf=16, preset="medium", name="film_1080p")}
XFADE = {"dissolve": "fade", "dip_to_white": "fadewhite", "dip_to_black": "fadeblack", "wipe": "wipeleft"}
OUT_REL = os.path.join("videos", "render")
TMP_REL = os.path.join(".kit", "render-tmp")


def transition_of(entry, scene, source, next_scene=None):
    """(effect, seconds) of the cut after this shot, or None. From the scene.json when there is one; else from the «گذار:» words of the fx line (دیزالو / دیپ به سفید)."""
    tr = sc.cut_transition(scene, next_scene)
    if tr:
        return tr["effect"], float(tr["dur"])
    if source == "file":
        return None
    return audioplan.text_transition(entry.get("fx", ""))


def pick(tl, shots, scenes):
    """The part of the timeline to render (all by default), re-based to start at 0."""
    keep = [e for e in tl if (not shots or e["id"] in shots) and (not scenes or (e.get("_scene") in scenes))]
    if not keep:
        raise FxError("هیچ نمایی با این نام نیست / no such shot or scene")
    t0 = keep[0]["start"]
    return [dict(e, start=e["start"] - t0, voices=[dict(v, start=v["start"] - t0) for v in e["voices"]]) for e in keep]


def tag_scenes(tl):
    """Adds `_scene` (the scene id of every shot; the timeline only marks the first one)."""
    import story
    ids = {}
    for s in story.story_scenes(kitcore.read_lines(kitcore.STORY)):
        for b in s["blocks"]:
            for im in b["images"]:
                ids[im["id"]] = s["id"]
    return [dict(e, _scene=ids.get(e["id"])) for e in tl]


def prepare(tl, fps, cat, root):
    """[{e, kind, path, scene, sf, L, tr, head, tail}]: frames of every shot, the transition after it (centred on the cut) and the extra frames each clip needs for it."""
    shots = []
    for e in tl:
        inp = project.input_of(e)
        scene, src = project.scene_for(e["id"], e.get("fx", ""), cat, root)
        sc.validate(scene, cat)
        shots.append(dict(e=e, kind=inp[0] if inp else "none", path=inp[1] if inp else None, scene=scene, src=src, sf=int(round(e["start"] * fps)), tr=None, head=0, tail=0))
    for i, s in enumerate(shots):
        s["L"] = max(1, (shots[i + 1]["sf"] if i + 1 < len(shots) else int(round((s["e"]["start"] + s["e"]["dur"]) * fps))) - s["sf"])
    for i, s in enumerate(shots[:-1]):
        tr = transition_of(s["e"], s["scene"], s["src"], shots[i + 1]["scene"])
        d = int(round(tr[1] * fps)) if tr else 0
        d = min(d, s["L"], shots[i + 1]["L"])
        if tr and d >= 2:
            s["tr"] = (tr[0], d)
            s["tail"], shots[i + 1]["head"] = d - d // 2, d // 2
    return shots


def _h264(ffmpeg, size, fps, q, out):
    return [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % size, "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", q["preset"],
            "-crf", str(q["crf"]), "-pix_fmt", "yuv420p", "-an", out]


def shot_clip(root, s, size, fps, q, ffmpeg, label=False):
    """(path, cache key, rendered?) of the shot's silent clip (head + shot + tail frames), from the cache when nothing changed."""
    sha = cache.file_sha256(s["path"]) if s["path"] else None
    key = cache.make_key(dict(v=cache.FX_VERSION, what="render-shot", scene=sc.canonical_hash(s["scene"]), input=sha, kind=s["kind"], size=list(size), fps=fps, n=s["L"], head=s["head"], tail=s["tail"],
                              crf=q["crf"], preset=q["preset"], label=bool(label)))
    made = []

    def make(tmp):
        made.append(1)

        def frames():
            import numpy as np
            if s["kind"] == "none":
                black = np.zeros((size[1], size[0], 3), dtype=np.uint8)
                for _ in range(s["head"] + s["L"] + s["tail"]):
                    yield black
                return
            r = compose.ShotRenderer(s["scene"], s["kind"], s["path"], s["L"] / fps, size, fps, ffmpeg)
            try:
                for i in range(s["head"] + s["L"] + s["tail"]):
                    f = r.frame((i - s["head"]) / fps)
                    yield glass.label_frame(f, s["e"]["id"]) if label else f
            finally:
                r.close()
        media.pipe(_h264(ffmpeg, size, fps, q, tmp), frames())
    path = media._cached(root, key, "shot.mp4", make)
    return path, key, bool(made)


def video_graph(shots, fps):
    """filter_complex text that joins the shot clips: xfade on a transition, concat on a hard cut."""
    ch = ["[%d:v]fps=%d,setpts=PTS-STARTPTS,setsar=1,format=yuv420p[c%d]" % (k, fps, k) for k in range(len(shots))]
    cur = "[c0]"
    for k in range(1, len(shots)):
        prev, nxt = shots[k - 1], "[x%d]" % k
        if prev["tr"]:
            eff, d = prev["tr"]
            ch.append("%s[c%d]xfade=transition=%s:duration=%.4f:offset=%.4f%s" % (cur, k, XFADE.get(eff, "fade"), d / fps, (shots[k]["sf"] - d // 2) / fps, nxt))
        else:
            ch.append("%s[c%d]concat=n=2:v=1:a=0,fps=%d,settb=1/%d%s" % (cur, k, fps, fps, nxt))
        cur = nxt
    return ";\n".join(ch), cur


def run(args, what):
    r = subprocess.run(args, capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise FxError("ffmpeg در مرحلهٔ %s خطا داد / ffmpeg failed (%s): %s" % (what, what, r.stderr[:900]))


def render(lang="fa", preview=True, shots=None, scenes=None, fps=25, out=None, audio=True, video=True, root=None, log=print):
    """Returns dict(out, seconds, rendered [shot ids], cached [shot ids], unmapped, missing, plan)."""
    root = root or project.root()
    q = QUALITY["preview" if preview else "final"]
    size = q["size"]
    ffmpeg = media.need_ffmpeg()
    cat = catalog.by_id()
    tl = pick(tag_scenes(project.timeline(lang, root)), set(shots or []), set(scenes or []))
    sh = prepare(tl, fps, cat, root)
    total = (sh[-1]["sf"] + sh[-1]["L"]) / fps
    cfg, present = audioplan.load_config(root)
    transitions = {s["e"]["id"]: (s["tr"][0], s["tr"][1] / fps) for s in sh if s["tr"]}
    pl = audioplan.plan(tl, cfg, root, transitions, total)
    name = q["name"] + ("" if not (shots or scenes) else "_" + re.sub(r"[^\w.-]+", "-", ",".join(list(shots or []) + list(scenes or []))))
    out = out or os.path.join(root, OUT_REL, name + (".m4a" if not video else ".mp4"))
    tmp = os.path.join(root, TMP_REL)
    os.makedirs(tmp, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    rendered, cached, vfile = [], [], None
    if video:
        clips, keys = [], []
        for i, s in enumerate(sh):
            path, key, did = shot_clip(root, s, size, fps, q, ffmpeg, label=preview)
            clips.append(path)
            keys.append(key)
            (rendered if did else cached).append(s["e"]["id"])
            log("  [%d/%d] %s %s" % (i + 1, len(sh), s["e"]["id"], "rendered" if did else "cache"))
        graph, last = video_graph(sh, fps)
        vkey = cache.make_key(dict(clips=keys, graph=graph, crf=q["crf"], preset=q["preset"]))
        vfile = os.path.join(tmp, "video_%s.mp4" % vkey[:16])
        if not os.path.isfile(vfile):
            script = os.path.join(tmp, "video_graph.txt")
            with open(script, "w", encoding="utf-8", newline="\n") as f:
                f.write(graph)
            cmd = [ffmpeg, "-y", "-loglevel", "error"]
            for c in clips:
                cmd += ["-i", c]
            part = vfile + ".part.mp4"
            try:
                run(cmd + ["-/filter_complex", script, "-map", last, "-c:v", "libx264", "-preset", q["preset"], "-crf", str(q["crf"]), "-pix_fmt", "yuv420p", "-an", part], "join")
                os.replace(part, vfile)
            finally:
                if os.path.exists(part):
                    os.remove(part)
    afile = None
    if audio:
        import premiere_export as pe
        durs = {e["path"]: (pe.mp3_seconds(e["path"]) or 2.0) for e in pl["sfx"]}
        durs.update({m["path"]: (pe.mp3_seconds(m["path"]) or 1e9) for m in pl["music"]})
        inputs, graph, label = audioplan.mix_graph(pl, cfg, durs)
        script = os.path.join(tmp, "audio_graph.txt")
        with open(script, "w", encoding="utf-8", newline="\n") as f:
            f.write(graph)
        afile = os.path.join(tmp, "audio_mix.m4a")
        cmd = [ffmpeg, "-y", "-loglevel", "error"]
        for p in inputs:
            cmd += ["-i", p]
        run(cmd + ["-/filter_complex", script, "-map", label, "-c:a", "aac", "-b:a", "192k", "-t", "%.3f" % total, afile], "mix")
    if video:
        mux = [ffmpeg, "-y", "-loglevel", "error", "-i", vfile] + (["-i", afile] if afile else []) + ["-c", "copy", "-movflags", "+faststart"] + ([] if afile else ["-an"]) + [out]
        run(mux, "mux")
    else:
        os.replace(afile, out)
    return dict(out=out, seconds=total, rendered=rendered, cached=cached, unmapped=pl["unmapped"], missing=pl["missing"], plan=pl, config_present=present)


def shot_play_plan(tl, shot, root, fps=25):
    """(start_s, end_s, music_offset_s) of one shot in the whole film: it starts half a transition before the cut into it. music_offset_s = that moment in the full film (the music is NOT restarted at 0)."""
    sh = prepare(tl, fps, catalog.by_id(), root)
    i = next((k for k, s in enumerate(sh) if s["e"]["id"] == shot), None)
    if i is None:
        raise FxError("هیچ نمایی با این نام نیست / no such shot or scene")
    st = float(tl[i]["start"])
    d = sh[i - 1]["tr"][1] / fps if i and sh[i - 1]["tr"] else 0.0
    start = max(0.0, st - d / 2) if d else st
    return start, st + float(tl[i]["dur"]), start


def render_shot_play(shot, lang="fa", root=None, fps=25, peek=False):
    """One shot WITH sound (voice, music at its true film time, sfx, picture effects) from the cut into it to its end, cached in .kit/fx-cache/<key>/shot-play.mp4. -> dict(path, key, file, cached). peek=True: only work out the current key and say whether it is cached (no render)."""
    root = root or project.root()
    ffmpeg = media.need_ffmpeg()
    q = QUALITY["preview"]
    tl = tag_scenes(project.timeline(lang, root))
    start, end, music_off = shot_play_plan(tl, shot, root, fps)
    i = [e["id"] for e in tl].index(shot)
    sh = prepare(tl, fps, catalog.by_id(), root)
    total = (sh[-1]["sf"] + sh[-1]["L"]) / fps
    cfg, _present = audioplan.load_config(root)
    pl = audioplan.plan(tl, cfg, root, {s["e"]["id"]: (s["tr"][0], s["tr"][1] / fps) for s in sh if s["tr"]}, total)

    def sha(p):
        return cache.file_sha256(p) if p and os.path.isfile(p) else None
    files = {x["path"]: sha(x["path"]) for k in ("voices", "music", "sfx") for x in pl[k]}
    near = [sh[k] for k in (i - 1, i) if k >= 0]
    key = cache.make_key(dict(v=cache.FX_VERSION, what="shot-play", shot=shot, scenes=[sc.canonical_hash(s["scene"]) for s in near], inputs=[sha(s["path"]) for s in near], range=[start, end, music_off],
                              plan=json.dumps(pl, sort_keys=True, default=str), files=files, cfg=json.dumps(cfg, sort_keys=True, default=str), fps=fps))
    name = "shot-play.mp4"
    path = os.path.join(cache.entry_dir(root, key), name)
    if cache.lookup(root, key, name):
        return dict(path=path, key=key, file=cache.rel_path(key, name), cached=True)
    if peek:
        return dict(path=path, key=key, file=cache.rel_path(key, name), cached=False)
    tmp = os.path.join(root, TMP_REL)
    os.makedirs(tmp, exist_ok=True)
    first = tl[i - 1]["id"] if i else shot
    vid = os.path.join(tmp, "shotplay_video_%s.mp4" % key[:16])
    aud = os.path.join(tmp, "shotplay_audio_%s.m4a" % key[:16])
    render(lang, True, shots=[first, shot], fps=fps, out=vid, audio=False, root=root, log=lambda *_: None)
    inputs, graph, label = audioplan.mix_graph(pl, cfg, {x["path"]: 2.0 for x in pl["sfx"]} | {m["path"]: 1e9 for m in pl["music"]})
    script = os.path.join(tmp, "shotplay_graph_%s.txt" % key[:16])
    with open(script, "w", encoding="utf-8", newline="\n") as f:
        f.write(graph)
    cmd = [ffmpeg, "-y", "-loglevel", "error"]
    for p in inputs:
        cmd += ["-i", p]
    run(cmd + ["-/filter_complex", script, "-map", label, "-c:a", "aac", "-b:a", "192k", "-t", "%.3f" % total, aud], "shot-play mix")

    def make(out):
        run([ffmpeg, "-y", "-loglevel", "error", "-ss", "%.3f" % (start - tl[i - 1]["start"] if i else 0.0), "-i", vid, "-ss", "%.3f" % start, "-i", aud, "-t", "%.3f" % (end - start),
             "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", q["preset"], "-crf", str(q["crf"]), "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", out], "shot-play cut")
    try:
        media._cached(root, key, name, make)
    finally:
        for f in (vid, aud, script):
            if os.path.exists(f):
                os.remove(f)
    return dict(path=path, key=key, file=cache.rel_path(key, name), cached=False)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lang", choices=("fa", "en"), default="fa")
    ap.add_argument("--preview", action="store_true", help="540p, fast (default: full resolution, final quality)")
    ap.add_argument("--shot", help="only these shots, comma separated (IMG031,IMG032)")
    ap.add_argument("--scene", help="only these scenes, comma separated (scene-02)")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("-o", "--out")
    ap.add_argument("--no-audio", action="store_true", help="picture only")
    ap.add_argument("--audio-only", action="store_true", help="only the sound mix (.m4a): fast way to try audio.json")
    ap.add_argument("--report", action="store_true", help="do not render: only print the sound plan problems (unmapped descriptions, missing files)")
    a = ap.parse_args(argv)
    split = lambda v: [x.strip() for x in v.split(",") if x.strip()] if v else []  # noqa: E731
    try:
        if a.report:
            root = project.root()
            cfg, present = audioplan.load_config(root)
            tl = pick(tag_scenes(project.timeline(a.lang, root)), set(split(a.shot)), set(split(a.scene)))
            pl = audioplan.plan(tl, cfg, root)
            r = dict(plan=pl, unmapped=pl["unmapped"], missing=pl["missing"], seconds=pl["total"], out=None, rendered=[], cached=[], config_present=present)
        else:
            r = render(a.lang, a.preview, split(a.shot), split(a.scene), a.fps, a.out, not a.no_audio, not a.audio_only)
    except (FxError, ValueError) as e:
        print("✗", e)
        return 1
    print("config scenario/audio.json:", "yes" if r["config_present"] else "NO (defaults: music only, no sfx map)")
    print("shots rendered: %d, from cache: %d" % (len(r["rendered"]), len(r["cached"])))
    if r["missing"]:
        print("⚠ sound files not found:", ", ".join(r["missing"]))
    print("unmapped «صدا:» descriptions (%d):" % len(r["unmapped"]))
    for shot, frag in r["unmapped"]:
        print("  %s: %s" % (shot, frag))
    if r["out"]:
        print("written: %s (%.1f s)" % (os.path.relpath(r["out"], project.root()), r["seconds"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

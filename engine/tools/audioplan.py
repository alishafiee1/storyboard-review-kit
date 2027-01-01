# -*- coding: utf-8 -*-
"""The sound plan of the film: voices, one continuous music bed (with optional sections) and sfx placed from each shot's «صدا:» text.
Pure functions (no ffmpeg here): `plan()` turns the timeline + scenario/audio.json into events; `mix_graph()` writes the ffmpeg filter graph; `premiere_tracks()` the clips for the Premiere audio tracks.
scenario/audio.json (all keys optional, see engine/fx/render.md): music{main, gain_db{file:dB}, fade_in, fade_out, crossfade, duck_db, start_shot, sections[{track, from_scene|from_shot, to_scene|to_shot}]},
voice_db, sfx_db, sfx{<Persian keyword>: file | {file, gain_db, offset, at: start|end, loop, per_callout}}, dissolve_whoosh{file, gain_db, offset}, ignore[keywords]."""
import json, os, re

DEFAULTS = dict(
    music=dict(main="main_jellyfish-in-space.mp3", gain_db={}, fade_in=2.0, fade_out=3.0, crossfade=2.0, duck_db=12.0, start_shot=None, sections=[]),
    voice_gap_s=0.6, shot_gap_s=0.8, voice_db=0.0, sfx_db=-6.0, sfx={}, dissolve_whoosh=dict(file="whoosh_soft", gain_db=-10.0, offset=-0.15),
    ignore=["موسیقی", "بدون افکت", "فید", "اختیاری"],
)
CONFIG_REL = os.path.join("scenario", "audio.json")
_DIGITS = {ord(a): str(i) for i, a in enumerate("۰۱۲۳۴۵۶۷۸۹")}
_DIGITS.update({ord(a): str(i) for i, a in enumerate("٠١٢٣٤٥٦٧٨٩")})


def norm(text):
    """Persian text for keyword matching: Arabic letter forms -> Persian, no zero-width non-joiner / hamza mark / tatweel, digits ASCII, lower case."""
    s = (text or "").translate(_DIGITS).replace("ي", "ی").replace("ك", "ک").replace("ۀ", "ه")
    return re.sub(r"[‌‍ٔـ]", "", s).lower().strip()


def load_config(root):
    """(config, present): scenario/audio.json merged over DEFAULTS. A broken file raises ValueError with a plain message."""
    cfg = json.loads(json.dumps(DEFAULTS))
    path = os.path.join(root, CONFIG_REL)
    if not os.path.isfile(path):
        return cfg, False
    try:
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError("scenario/audio.json خوانده نشد / cannot read scenario/audio.json: %s" % e)
    if not isinstance(user, dict):
        raise ValueError("scenario/audio.json باید یک شیء باشد / must be a json object")
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        elif k in cfg or not k.startswith("_"):
            cfg[k] = v
    return cfg, True


def voice_gap(root):
    """Seconds of silence between two narrator lines in the same shot: `voice_gap_s` of scenario/audio.json (default 0.6). The ONE source for the render and the Premiere XML."""
    try:
        v = float(load_config(root)[0].get("voice_gap_s"))
    except (TypeError, ValueError):
        return DEFAULTS["voice_gap_s"]
    return v if v >= 0 else DEFAULTS["voice_gap_s"]


def sound_parts(fx_text):
    """The sound descriptions of a shot's fx line: every «صدا: ...» up to the next «؛» (the «گذار:» part and anything after it is not sound), split on «،» into fragments."""
    out = []
    for m in re.finditer(r"صدا\s*:\s*([^؛\n]*)", fx_text or ""):
        text = re.sub(r"\([^)]*\)", " ", m.group(1))
        out += [p.strip() for p in re.split(r"[،,]", text) if p.strip()]
    return out


def callout_seconds(fx_text):
    """Seconds named in the fx line («ثانیهٔ ۵», «از ثانیهٔ ۵»), sorted, no duplicates: the moments a glass card / callout appears."""
    return sorted({float(x) for x in re.findall(r"ثانی[هة]\s*(\d+(?:\.\d+)?)", norm(fx_text))})


def _entry(name, v):
    e = dict(file=v) if isinstance(v, str) else dict(v)
    e.setdefault("keyword", name)
    return e


def match_fragment(fragment, cfg):
    """(hits, covered): hits = [sfx entries] found in the fragment (longest keyword first, a matched part cannot match again); covered = True when something matched or the fragment is only about music."""
    text, hits = norm(fragment), []
    for kw in sorted(cfg["sfx"], key=lambda k: -len(norm(k))):
        n = norm(kw)
        if n and n in text:
            hits.append(_entry(kw, cfg["sfx"][kw]))
            text = text.replace(n, " ")
    if hits:
        return hits, True
    return [], any(norm(k) in text for k in cfg["ignore"])


def music_segments(shots, cfg, total):
    """[{track, start, end, offset}] covering start_shot..total: the main track, cut by the sections (each section = scene or shot range). Neighbours overlap by `crossfade` at plan time (mix_graph)."""
    m = cfg["music"]
    if not m.get("main"):
        return []
    at = {e["id"]: e["start"] for e in shots}
    first_of_scene = {}
    for e in shots:
        if e.get("scene"):
            first_of_scene[e["scene"]["id"]] = e["start"]

    def when(scene, shot, default):
        if scene:
            return first_of_scene.get(scene, default)
        return at.get(shot, default) if shot else default
    begin = at.get(m.get("start_shot"), 0.0) if m.get("start_shot") else 0.0
    cuts = []
    for s in m.get("sections") or []:
        a, b = when(s.get("from_scene"), s.get("from_shot"), None), when(s.get("to_scene"), s.get("to_shot"), total)
        if a is not None and b is not None and b > a >= begin:
            cuts.append((a, b, s["track"]))
    cuts.sort()
    segs, t = [], begin
    for a, b, track in cuts:
        if a > t:
            segs.append(dict(track=m["main"], start=t, end=a, offset=t - begin))
        segs.append(dict(track=track, start=a, end=b, offset=0.0))
        t = b
    if t < total:
        segs.append(dict(track=m["main"], start=t, end=total, offset=t - begin))
    return segs



def _shot_scene(root, shot):
    from fx import scene as sc
    try:
        return sc.load(root, shot) or {}
    except Exception:
        return {}

def shot_sfx(root, shot):
    """The "sfx" list of the shot's scene.json ([] counts: no sound for this shot), or None when the shot has none (then the «صدا:» text is used). A missing or damaged scene.json gives None."""
    from fx import scene as sc
    try:
        s = sc.load(root, shot)
        rows = s.get("sfx") if isinstance(s, dict) else None
        if rows is None:
            return None
        return [r for r in rows if isinstance(r, dict) and isinstance(r.get("file"), str) and r["file"].strip() and sc._num(r.get("at")) and r["at"] >= 0]
    except sc.SceneError:
        return None


def plan(shots, cfg, root, transitions=None, total=None):
    """The whole sound plan.
    shots: premiere_export.timeline() entries ({id, start, dur, fx, voices, scene}); transitions: {shot id: (effect name, seconds)} for the cut AFTER that shot.
    -> dict(total, voices [{path,start,dur}], music [{path,start,end,offset,gain_db,track}], sfx [{path,start,dur,gain_db,loop,file,shot}], unmapped [(shot, fragment)], missing [file])"""
    total = total if total is not None else (max((e["start"] + e["dur"] for e in shots), default=0.0))
    missing, unmapped = [], []
    sfx_dir, music_dir = os.path.join(root, "audio", "sfx"), os.path.join(root, "audio", "music")

    def find(directory, name):
        for cand in (name, name + ".mp3", name + ".wav", name + ".ogg"):
            p = os.path.join(directory, cand)
            if os.path.isfile(p):
                return p
        if name not in missing:
            missing.append(name)
        return None
    voices = []
    for e in shots:
        scene = _shot_scene(root, e["id"])
        vt = scene.get("voice_timing") if isinstance(scene.get("voice_timing"), dict) else {}
        lang = e.get("lang") or "fa"
        row = vt.get(lang) if isinstance(vt.get(lang), dict) else {}
        if row.get("mute"):
            continue
        for v in e["voices"]:
            voices.append(dict(path=v["path"], start=v["start"], dur=v["dur"], gain_db=cfg["voice_db"] + float(row.get("gain_db") or 0),
                               fade_in=float(row.get("fade_in") or 0), fade_out=float(row.get("fade_out") or 0), stop=e["start"] + e["dur"]))
    music = []
    gains = cfg["music"].get("gain_db") or {}
    for s in music_segments(shots, cfg, total):
        p = find(music_dir, s["track"])
        if p:
            music.append(dict(s, path=p, gain_db=float(gains.get(s["track"], 0.0))))
    events = []
    for i, e in enumerate(shots):
        end = e["start"] + e["dur"]
        seen = set()
        rows = shot_sfx(root, e["id"])
        for r in rows or []:  # a scene.json with an "sfx" list (even empty) replaces the «صدا:» text of this shot
            name = str(r["file"]).strip()
            p = find(sfx_dir, name)
            if not p:
                continue
            st = min(max(0.0, e["start"] + float(r["at"])), max(e["start"], end - 0.05))
            if r.get("mute"):
                continue
            events.append(dict(path=p, start=st, dur=(max(0.1, end - st) if r.get("loop") else None), loop=bool(r.get("loop")),
                               gain_db=cfg["sfx_db"] + float(r.get("gain_db", 0.0)), file=name, shot=e["id"], stop=end,
                               fade_in=r.get("fade_in"), fade_out=r.get("fade_out")))
        for frag in ([] if rows is not None else sound_parts(e.get("fx", ""))):
            hits, covered = match_fragment(frag, cfg)
            if not covered:
                unmapped.append((e["id"], frag))
            for h in hits:
                if h["file"] in seen and not h.get("per_callout"):
                    continue
                seen.add(h["file"])
                p = find(sfx_dir, h["file"])
                if not p:
                    continue
                offs = [float(h.get("offset", 0.0))]
                if h.get("per_callout"):
                    offs = callout_seconds(e.get("fx", "")) or offs
                for off in offs:
                    st = (end - 0.5 if h.get("at") == "end" else e["start"]) + (off if h.get("at") != "end" else float(h.get("offset", 0.0)))
                    st = max(0.0, st)
                    events.append(dict(path=p, start=st, dur=(max(0.1, end - st) if h.get("loop") else None), loop=bool(h.get("loop")),
                                       gain_db=cfg["sfx_db"] + float(h.get("gain_db", 0.0)), file=h["file"], shot=e["id"], stop=end))
        tr = (transitions or {}).get(e["id"])
        w = cfg.get("dissolve_whoosh")
        if w and tr and tr[0] == "dissolve" and i + 1 < len(shots):
            p = find(sfx_dir, w["file"])
            if p:
                events.append(dict(path=p, start=max(0.0, end - tr[1] / 2 + float(w.get("offset", 0.0))), dur=None, loop=False, gain_db=cfg["sfx_db"] + float(w.get("gain_db", 0.0)),
                                   file=w["file"], shot=e["id"], stop=None))
    return dict(total=total, voices=voices, music=music, sfx=events, unmapped=unmapped, missing=missing)


def _ms(sec):
    return max(0, int(round(sec * 1000)))


def mix_graph(p, cfg, durations):
    """(input paths, filter_complex text, output label) for ffmpeg. durations: {path: seconds} of every sfx file (to stop a one-shot at the end of its shot). Output = stereo 48 kHz, `total` seconds."""
    inputs, chains = [], []
    FMT = "aformat=sample_rates=48000:channel_layouts=stereo"

    def src(path):
        inputs.append(path)
        return "[%d:a]" % (len(inputs) - 1)
    voice = []
    for k, v in enumerate(p["voices"]):
        vd = float(v.get("dur") or 0)
        fin, fout = float(v.get("fade_in") or 0), float(v.get("fade_out") or 0)
        trim = ""
        if v.get("stop") is not None and vd:
            left = max(0.05, float(v["stop"]) - float(v["start"]))
            if left < vd:
                trim = ",atrim=duration=%.3f,asetpts=PTS-STARTPTS" % left
                vd = left
        fades = ""
        if fin > 0:
            fades += ",afade=t=in:st=0:d=%.3f" % fin
        if fout > 0 and vd:
            fades += ",afade=t=out:st=%.3f:d=%.3f" % (max(0.0, vd - fout), fout)
        chains.append("%s%s%s,volume=%.2fdB%s,adelay=%d:all=1[v%d]" % (src(v["path"]), FMT, trim, v["gain_db"], fades, _ms(v["start"]), k))
        voice.append("[v%d]" % k)
    if voice:
        chains.append("%samix=inputs=%d:normalize=0:duration=longest[voice]" % ("".join(voice), len(voice)))
    else:
        chains.append("anullsrc=r=48000:cl=stereo,atrim=duration=%.3f[voice]" % p["total"])
    chains.append("[voice]asplit=2[voice_out][voice_key]")
    m, parts, xf = cfg["music"], [], float(cfg["music"].get("crossfade", 2.0))
    for k, s in enumerate(p["music"]):
        first, last = k == 0, k == len(p["music"]) - 1
        length = s["end"] - s["start"] + (0.0 if last else xf)  # runs on into the next segment: that overlap is the crossfade
        fin = float(m.get("fade_in", 2.0)) if first else xf
        fout = float(m.get("fade_out", 3.0)) if last else xf
        chains.append("%s%s,aloop=loop=-1:size=2147483647,atrim=start=%.3f:duration=%.3f,asetpts=PTS-STARTPTS,volume=%.2fdB,afade=t=in:st=0:d=%.2f,afade=t=out:st=%.3f:d=%.2f,adelay=%d:all=1[m%d]"
                      % (src(s["path"]), FMT, s["offset"], length, s["gain_db"], fin, max(0.0, length - fout), fout, _ms(s["start"]), k))
        parts.append("[m%d]" % k)
    if parts:
        duck = max(0.0, float(m.get("duck_db", 12.0)))
        ratio = min(20.0, max(1.0, 1.0 / max(0.05, 1.0 - duck / 20.0))) if duck else 1.0  # the voice sits about 20 dB over the threshold: reduction = 20 * (1 - 1/ratio)
        chains.append("%samix=inputs=%d:normalize=0:duration=longest[music_raw]" % ("".join(parts), len(parts)))
        chains.append("[music_raw][voice_key]sidechaincompress=threshold=0.02:ratio=%.2f:attack=40:release=700:makeup=1[music]" % ratio)
    else:
        chains.append("[voice_key]anullsink")
    fx = []
    for k, e in enumerate(p["sfx"]):
        dur = e["dur"]
        if dur is None:
            dur = durations.get(e["path"], 2.0)
            if e.get("stop"):
                dur = min(dur, max(0.2, e["stop"] - e["start"] + 0.3))
        fade = min(0.4, dur / 3)
        fin = float(e["fade_in"]) if e.get("fade_in") is not None else (min(0.05, dur / 4) if not e["loop"] else fade)
        fout = float(e["fade_out"]) if e.get("fade_out") is not None else fade
        loop = "aloop=loop=-1:size=2147483647," if e["loop"] else ""
        chains.append("%s%s,%satrim=duration=%.3f,asetpts=PTS-STARTPTS,volume=%.2fdB,afade=t=in:st=0:d=%.2f,afade=t=out:st=%.3f:d=%.2f,adelay=%d:all=1[s%d]"
                      % (src(e["path"]), FMT, loop, dur, e["gain_db"], fin, max(0.0, dur - fout), fout, _ms(e["start"]), k))
        fx.append("[s%d]" % k)
    if fx:
        chains.append("%samix=inputs=%d:normalize=0:duration=longest[sfx]" % ("".join(fx), len(fx)))
    final = ["[voice_out]"] + (["[music]"] if parts else []) + (["[sfx]"] if fx else [])
    chains.append("%samix=inputs=%d:normalize=0:duration=longest,alimiter=limit=0.95,apad,atrim=duration=%.3f[aout]" % ("".join(final), len(final), p["total"]))
    return inputs, ";\n".join(chains), "[aout]"


def premiere_tracks(p, durations):
    """The music and sfx for the Premiere audio tracks: [(track name, [(path, start s, dur s, source in s)])]. Music = one track (segments); sfx = as few tracks as no-overlap allows; loops are repeated clips."""
    tracks = []
    mus = []
    for k, s in enumerate(p["music"]):  # 0.05 s shorter than the segment: frame rounding must never make two clips of a track overlap
        mus.append((s["path"], s["start"], s["end"] - s["start"] - (0.0 if k == len(p["music"]) - 1 else 0.05), s["offset"] % max(durations.get(s["path"], 1e9), 1e-3)))
    if mus:
        tracks.append(("music", mus))
    lanes = []
    for e in sorted(p["sfx"], key=lambda x: x["start"]):
        full = durations.get(e["path"], 2.0)
        pieces = []
        if e["loop"]:
            t, end = e["start"], e["start"] + e["dur"]
            while t < end - 1e-3:
                d = min(full, end - t)
                pieces.append((e["path"], t, d, 0.0))
                t += d
        else:
            d = min(full, max(0.2, e["stop"] - e["start"] + 0.3)) if e.get("stop") else full
            pieces.append((e["path"], e["start"], d, 0.0))
        a, b = pieces[0][1], pieces[-1][1] + pieces[-1][2]
        for lane in lanes:
            if lane["end"] <= a - 0.06:
                lane["clips"] += pieces
                lane["end"] = b
                break
        else:
            lanes.append(dict(clips=list(pieces), end=b))
    for i, lane in enumerate(lanes):
        tracks.append(("sfx %d" % (i + 1), lane["clips"]))
    return tracks


def text_transition(fx_text):
    """(effect, seconds) of the cut after a shot read from the «گذار:» words of its fx line (دیزالو, دیزالو آهسته, «(۱ ثانیه)», دیپ به سفید), or None (a hard cut)."""
    m = re.search(r"گذار\s*:\s*([^؛\n]*)", fx_text or "")
    t = norm(m.group(1)) if m else ""
    if "دیزالو" in t:
        d = re.search(r"\((\d+(?:\.\d+)?)\s*ثانیه", t)
        return "dissolve", float(d.group(1)) if d else (1.0 if "آهسته" in t else 0.6)
    if "dip_to_white" in t or "دیپ به سفید" in t:
        return "dip_to_white", 0.5
    return None


def premiere_audio(tl, root, transitions=None):
    """[(track name, [(path, start s, dur s, source in s)])] of the music and sfx tracks for the Premiere export; [] when the project has no scenario/audio.json.
    transitions: {shot id: (effect, seconds)}; default = read from the fx text."""
    import premiere_export as pe
    cfg, present = load_config(root)
    if not present:
        return []
    if transitions is None:
        transitions = {e["id"]: t for e in tl for t in [text_transition(e.get("fx", ""))] if t}
    p = plan(tl, cfg, root, transitions)
    durs = {x["path"]: (pe.mp3_seconds(x["path"]) or 2.0) for x in p["sfx"]}
    durs.update({m["path"]: (pe.mp3_seconds(m["path"]) or 1e9) for m in p["music"]})
    return premiere_tracks(p, durs)


def shot_gap(root):
    """Seconds of silence between the last narrator line of a shot and the first of the next: `shot_gap_s` of scenario/audio.json (default 0.8; the previous shot gets longer). Same source for the render and the Premiere XML."""
    try:
        v = float(load_config(root)[0].get("shot_gap_s"))
    except (TypeError, ValueError):
        return DEFAULTS["shot_gap_s"]
    return v if v >= 0 else DEFAULTS["shot_gap_s"]

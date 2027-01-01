# -*- coding: utf-8 -*-
"""A simple Premiere / Final Cut 7 timeline (xmeml) made from the story order: one still per picture, one audio track per speaker with the chosen voices, scene/fx markers.
  python engine/tools/premiere_export.py [--lang fa|en] [--absolute] [--fps 25] [-o out.xml] [--fx [--baked-format png]]
Every picture that is not set aside (off; the thumbnail IMG000 never counts) is a still: the picked version at its best quality (media.resolve), as long as the sum of its dialogue
voices (the voice file's own length; a line without a voice file counts by its text, about 2.5 words a second; a picture without dialogue 3 s).
The voices (the chosen variant of each line in --lang) go to one audio track, each starting where its picture starts, one after the other.
Paths are relative to the XML's folder by default (they survive moving the project); --absolute writes file://localhost/... paths.
Default output: premiere/premiere_<lang>.xml. `python engine/tools/premiere_check.py` checks the result.
Note for projects that have their own tools/export_premiere.py: this engine file has another name (premiere_export.py) on purpose, so an update never replaces yours."""
import argparse, os, re, struct, sys, urllib.parse
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audioplan  # noqa: E402
from kitcore import ROOT, STORY, read_lines  # noqa: E402
from media import audio_index, resolve, scan_images  # noqa: E402
from story import clean_spoken, story_scenes  # noqa: E402

STILL_DEFAULT, WORDS_PER_SEC = 3.0, 2.5
BITRATES = {1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320], 2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]}
RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def mp3_seconds(path):
    """Length of an mp3 in seconds, read from its frame headers (no other tool needed). None when the file has no readable frames."""
    try:
        data = open(path, "rb").read()
    except OSError:
        return None
    i = 0
    if data[:3] == b"ID3" and len(data) > 10:
        i = 10 + ((data[6] & 127) << 21 | (data[7] & 127) << 14 | (data[8] & 127) << 7 | (data[9] & 127))
    total, frames = 0.0, 0
    while i + 4 <= len(data):
        h = struct.unpack(">I", data[i:i + 4])[0]
        ver, layer, br, sr = (h >> 19) & 3, (h >> 17) & 3, (h >> 12) & 15, (h >> 10) & 3
        if (h >> 21) != 0x7FF or ver == 1 or layer != 1 or br in (0, 15) or sr == 3:
            i += 1
            continue
        mpeg1 = ver == 3
        rate = RATES[ver][sr]
        size = int((144 if mpeg1 else 72) * BITRATES[1 if mpeg1 else 2][br] * 1000 / rate + ((h >> 9) & 1))
        total += (1152 if mpeg1 else 576) / rate
        frames += 1
        i += max(size, 4)
    return total if frames else None


def estimate(text):
    """Seconds a text takes to read aloud when there is no voice file: about 2.5 words a second, at least one second."""
    return max(1.0, len(re.findall(r"\S+", clean_spoken(text))) / WORDS_PER_SEC)


def path_url(path, xml_dir, absolute):
    """The <pathurl> text of a file: relative to the XML's folder (default) or file://localhost/<drive>/... (the form Premiere itself writes)."""
    if not absolute:
        return urllib.parse.quote(os.path.relpath(path, xml_dir).replace("\\", "/"), safe="/")
    p = os.path.abspath(path).replace("\\", "/")
    m = re.match(r"^([A-Za-z]):(/.*)$", p)
    return "file://localhost/" + ((m.group(1) + "%3a" + urllib.parse.quote(m.group(2), safe="/")) if m else urllib.parse.quote(p.lstrip("/"), safe="/"))


def shot_hold(shot, dur):
    """Seconds the shot stays longer (hold_s of its scene.json, a number or "auto"); 0 when the shot has no scene or the scene is damaged."""
    from fx import scene as sc
    try:
        s = sc.load(ROOT, shot)
    except sc.SceneError:
        return 0.0
    return sc.hold_for(s, dur) if s else 0.0



def audio_seconds(path):
    """Length of an audio file in seconds: mp3 frame headers first, then ffprobe. None when it cannot be read."""
    if not path or not os.path.isfile(path):
        return None
    if path.lower().endswith(".mp3"):
        d = mp3_seconds(path)
        if d:
            return d
    try:
        import subprocess
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True, timeout=8)
        return float(r.stdout.strip())
    except Exception:
        return None


def _load_shot_scene(shot):
    from fx import scene as sc
    try:
        return sc.load(ROOT, shot) or {}
    except Exception:
        return {}


def _dialogue_end(block, story_sc, lang, delay=0.0):
    """Seconds from the shot start to the end of this language's dialogue, including its delay. 0 when there is no spoken text."""
    idx, gap = audio_index(lang), audioplan.voice_gap(ROOT)
    at, n = 0.0, 0
    for it in block["items"]:
        if it["k"] != "say":
            continue
        v = resolve("voice", it["id"], story_sc["voice_pick"].get(f"{it['id']}.{lang}", ""), lang, idx=idx)
        text = it["fa"] if lang == "fa" else it["en"]
        dur = (audio_seconds(v["path"]) if v else None) or (mp3_seconds(v["path"]) if v else None) or (estimate(text) if clean_spoken(text or "") else 0.0)
        if dur and n:
            at += gap
        at += dur
        n += 1 if dur else 0
    return (at + delay) if n else 0.0


def _sfx_ends(shot, scene, fx_text, base):
    """[(key, end seconds)] of the shot's sound effects. key is sfx:<index>."""
    rows = scene.get("sfx") if isinstance(scene, dict) else None
    if rows is None:
        rows = []
        try:
            cfg, _ = audioplan.load_config(ROOT)
            for frag in audioplan.sound_parts(fx_text or ""):
                for h in audioplan.match_fragment(frag, cfg)[0]:
                    off = float(h.get("offset", 0.0))
                    at = max(0.0, float(base or 0.0) - 0.5 + off) if h.get("at") == "end" else off
                    rows.append(dict(file=h["file"], at=at, loop=bool(h.get("loop"))))
        except Exception:
            rows = []
    out = []
    for i, r in enumerate(rows or []):
        if not isinstance(r, dict) or not isinstance(r.get("file"), str):
            continue
        at = float(r.get("at") or 0)
        name = r["file"]
        path = None
        for cand in (name, name + ".mp3", name + ".wav", name + ".ogg", name + ".m4a"):
            p = os.path.join(ROOT, "audio", "sfx", cand)
            if os.path.isfile(p):
                path = p
                break
        length = audio_seconds(path) if path else None
        if r.get("loop"):
            out.append(("sfx:%d" % i, None))
            continue
        out.append(("sfx:%d" % i, at + (length or 0.0)))
    return out


def apply_shot_timing(shot, block, story_sc, lang, voices, t, base, dur, fx_text=""):
    """Apply dialogue delay and the picture length chosen in the sound dialog. Old scenes without the new keys keep the old length, except that a sound ending after the dialogue now lengthens the picture."""
    scene = _load_shot_scene(shot)
    vt = scene.get("voice_timing") if isinstance(scene.get("voice_timing"), dict) else {}
    row = vt.get(lang) if isinstance(vt.get(lang), dict) else {}
    delay = float(row.get("at") or 0)
    if delay:
        for v in voices:
            v["start"] += delay
    ends = {}
    for lg in ("fa", "en"):
        drow = vt.get(lg) if isinstance(vt.get(lg), dict) else {}
        ends[lg] = _dialogue_end(block, story_sc, lg, float(drow.get("at") or 0))
    for key, end in _sfx_ends(shot, scene, fx_text, base):
        if end is not None:
            ends[key] = end
    latest = max([dur] + [e for e in ends.values() if e])
    chosen = scene.get("dur_from")
    if isinstance(scene.get("shot_dur"), (int, float)) and not isinstance(scene.get("shot_dur"), bool):
        dur = float(scene["shot_dur"])
    elif isinstance(chosen, str) and chosen in ends and ends[chosen]:
        dur = ends[chosen]
    else:
        dur = latest
    return dur

def timeline(lang):
    """[{id, name, image: path|None, start, dur (seconds), fx, scene: {id, title, fx}|None (first picture of a scene), voices: [{id, path, start, dur, speaker}]}] in story order, pictures set aside left out."""
    scan, idx, out, t, gap = scan_images(), audio_index(lang), [], 0.0, audioplan.voice_gap(ROOT)
    shot_gap, prev_spoken = audioplan.shot_gap(ROOT), False
    spoken_scenes = set()
    for sc in story_scenes(read_lines(STORY)):
        if sc["off"]:
            continue
        for b in sc["blocks"]:
            for im in b["images"]:
                if im["off"] or re.fullmatch(r"IMG0+", im["id"]):  # set aside, or the thumbnail picture (IMG000): not part of the film
                    continue
                voices, at, n_say = [], t, 0
                for it in b["items"]:
                    if it["k"] != "say":
                        continue
                    v = resolve("voice", it["id"], sc["voice_pick"].get(f"{it['id']}.{lang}", ""), lang, idx=idx)
                    text = it["fa"] if lang == "fa" else it["en"]
                    dur = (mp3_seconds(v["path"]) if v else None) or (estimate(text) if clean_spoken(text or "") else 0.0)
                    if dur and n_say:
                        at += gap  # silence between two narrator lines of one shot (voice_gap_s)
                    if v:
                        voices.append(dict(id=it["id"], path=v["path"], start=at, dur=dur, speaker=it["sp"]))
                    at += dur
                    n_say += 1 if dur else 0
                if n_say and prev_spoken and shot_gap:  # silence between the last line of the previous shot and the first line of this one (shot_gap_s): the previous shot is longer
                    out[-1]["dur"] += shot_gap
                    t += shot_gap
                    at += shot_gap
                    for v in voices:
                        v["start"] += shot_gap
                prev_spoken = bool(n_say)
                base = (at - t) or STILL_DEFAULT
                dur = base + shot_hold(im["id"], base)  # hold_s: the picture stays after its last text so it can be read (the voices are not moved)
                dur = apply_shot_timing(im["id"], b, sc, lang, voices, t, base, dur, im["fx"])
                pic = resolve("image", im["id"], im["pick"], scan=scan)
                first = sc["id"] not in spoken_scenes and not re.fullmatch(r"scene-0+", sc["id"])
                spoken_scenes.add(sc["id"])
                out.append(dict(id=im["id"], image=pic["path"] if pic else None, start=t, dur=dur, voices=voices, fx=im["fx"], lang=lang,
                                scene=dict(id=sc["id"], title=sc["title"], fx=sc["fx"]) if first else None))
                t += dur
    # A length set by hand is the final length of the picture, including the silence that is otherwise added before the next spoken shot.
    shift = 0.0
    for e in out:
        e["start"] += shift
        for v in e["voices"]:
            v["start"] += shift
        scene = _load_shot_scene(e["id"])
        if isinstance(scene.get("shot_dur"), (int, float)) and not isinstance(scene.get("shot_dur"), bool):
            want = float(scene["shot_dur"])
            shift += want - e["dur"]
            e["dur"] = want
    return out


def sequence_name(lang, lines=None):
    """Episode title from the story's leading # comments (fa: «# قسمت N: title | …», en: «# English title: …»); None when absent."""
    for ln in (read_lines(STORY) if lines is None else lines):
        s = ln.strip()
        if s and not s.startswith("#"):
            break
        body = s.lstrip("#").strip()
        if lang == "en":
            m = re.match(r"English title\s*:\s*(.+)", body, re.I)
        else:
            m = re.match(r"قسمت\s*[^:：]*[:：]\s*(.+)", body)
        if m:
            return m.group(1).split("|")[0].strip() or None
    return None


def marker(name, comment, frame):
    return "<marker><name>%s</name><comment>%s</comment><in>%d</in><out>-1</out></marker>" % (escape(name), escape(comment or ""), frame)


def frames(sec, fps):
    return int(round(sec * fps))


def clip(n, name, url, start, dur, fps, kind, src_in=0.0, file_dur=None):
    f, d = frames(start, fps), max(1, frames(dur, fps))
    i0 = frames(src_in, fps)
    fd = max(d + i0, frames(file_dur, fps) if file_dur else 0)
    media = "<video><samplecharacteristics><width>1920</width><height>1080</height></samplecharacteristics></video>" if kind == "video" else \
        "<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics><channelcount>1</channelcount></audio>"
    still = "<stillframe>TRUE</stillframe>" if kind == "video" else ""
    return ("<clipitem id=\"clipitem-%d\"><name>%s</name><duration>%d</duration><rate><timebase>%d</timebase></rate><start>%d</start><end>%d</end><in>%d</in><out>%d</out>%s"
            "<file id=\"file-%d\"><name>%s</name><pathurl>%s</pathurl><rate><timebase>%d</timebase></rate><duration>%d</duration><media>%s</media></file></clipitem>"
            % (n, escape(name), fd, fps, f, f + d, i0, i0 + d, still, n, escape(name), escape(url), fps, fd, media))


def build(lang="fa", absolute=False, fps=25, out=None):
    """Write the xmeml file. Returns (path, [warnings])."""
    out = out or os.path.join(ROOT, "premiere", "premiere_%s.xml" % lang)
    xdir = os.path.dirname(os.path.abspath(out))
    tl, warns, n = timeline(lang), [], 0
    vid, aud, marks, end = [], {}, [], 0.0
    for e in tl:
        end = max(end, e["start"] + e["dur"])
        if e["scene"]:
            num = re.sub(r"^scene-", "", e["scene"]["id"])
            marks.append(marker("صحنه %s: %s" % (num, e["scene"]["title"]), e["scene"]["fx"], frames(e["start"], fps)))
        if e["fx"]:
            marks.append(marker(e["id"], e["fx"], frames(e["start"], fps)))
        if e["image"]:
            n += 1
            vid.append(clip(n, os.path.basename(e["image"]), path_url(e["image"], xdir, absolute), e["start"], e["dur"], fps, "video"))
        else:
            warns.append("%s has no picture file: left out of the video track" % e["id"])
        for v in e["voices"]:
            n += 1
            aud.setdefault(v["speaker"], []).append(clip(n, os.path.basename(v["path"]), path_url(v["path"], xdir, absolute), v["start"], v["dur"], fps, "audio"))
    for tname, clips in audioplan.premiere_audio(tl, ROOT):  # music and sfx on their own audio tracks (only when scenario/audio.json exists)
        for path, st, du, src_in in clips:
            n += 1
            aud.setdefault("♪ " + tname, []).append(clip(n, os.path.basename(path), path_url(path, xdir, absolute), st, du, fps, "audio", src_in, mp3_seconds(path)))
    name = sequence_name(lang) or "%s %s" % (os.path.basename(ROOT), lang.upper())
    atracks = "\n".join("<track>\n%s\n</track>" % "\n".join(c) for c in aud.values()) or "<track>\n</track>"
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">\n<sequence id="sequence-1"><name>%s</name><duration>%d</duration>'
           '<rate><timebase>%d</timebase></rate><media>\n<video><format><samplecharacteristics><width>1920</width><height>1080</height></samplecharacteristics></format>\n'
           '<track>\n%s\n</track></video>\n<audio>%s</audio>\n</media>%s</sequence>\n</xmeml>\n'
           % (escape(name), frames(end, fps), fps, "\n".join(vid), atracks, "\n".join(marks)))
    os.makedirs(xdir, exist_ok=True)
    open(out, "w", encoding="utf-8", newline="\n").write(xml)
    return out, warns


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lang", choices=("fa", "en"), default="fa")
    ap.add_argument("--absolute", action="store_true", help="absolute file://localhost/ paths instead of paths relative to the XML")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("-o", "--out")
    ap.add_argument("--fx", action="store_true", help="with the effects of each shot's scene.json: premiere/premiere_<lang>_fx.xml + premiere/media/")
    ap.add_argument("--baked-format", choices=("prores", "png"), default="prores", help="how shots with a baked effect are rendered (default ProRes 422 .mov)")
    a = ap.parse_args()
    if a.fx:
        from fx import export as fxexport
        path, warns, rep = fxexport.build(a.lang, a.absolute, a.fps, a.out, a.baked_format)
        for w in warns:
            print("⚠", w)
        print("baked (rendered into the clip):", ", ".join(rep["baked"]) or "none")
        print("live (kept editable in Premiere):", "; ".join("%s: %s" % (k, ",".join(v)) for k, v in rep["live"].items()) or "none")
        print("transition clips:", ", ".join(rep["transition_clips"]) or "none")
        print("written:", os.path.relpath(path, ROOT))
        sys.exit(0)
    path, warns = build(a.lang, a.absolute, a.fps, a.out)
    for w in warns:
        print("⚠", w)
    print("written:", os.path.relpath(path, ROOT))

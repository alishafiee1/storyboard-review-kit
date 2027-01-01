# -*- coding: utf-8 -*-
"""Routes of the effects pane (card 034): /api/fx/catalog get save style suggest compile status, and the compiled-preview file route.
Every error is a plain message with the field name (SceneError -> 400 {"error", "field"}); never a traceback. Shot ids and paths are validated."""
import json, os, re, urllib.parse

import jobs, kitcore, settings, soundlib
from api import route
from fx import backend, cache, catalog, project, scene as sc
from fx import compile as fxcompile

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAST_DIR = "last"


def _libs():
    return dict(ffmpeg=bool(fxcompile.find_ffmpeg()), pillow_numpy=backend.HAVE_PIL_NP, opencv=backend.HAVE_CV2)


def _shot(d):
    d = d if isinstance(d, dict) else {}
    shot = sc.check_shot(d.get("shot"))
    return shot, project.shot_info(shot)


def _file_url(rel):
    return "/api/fx/file?p=" + urllib.parse.quote(rel, safe="")


def _last_path(root, shot):
    return os.path.join(cache.cache_root(root), LAST_DIR, shot + ".json")


def _remember(root, shot, result, scene_hash):
    """Write which cache entry is the newest compile of this shot (inside .kit/fx-cache only), so the page finds it after a reload."""
    sc.write_atomic(_last_path(root, shot), json.dumps(dict(key=result["key"], scene_hash=scene_hash), indent=2) + "\n")


def _public(meta, current=True):
    return dict(file=meta["file"], url=_file_url(meta["file"]), pre=meta["pre"], main=meta["main"], post=meta["post"], cached=bool(meta.get("cached")), key=meta["key"], current=current)


def _output(root, shot, scene_hash):
    try:
        with open(_last_path(root, shot), encoding="utf-8") as f:
            last = json.load(f)
        meta = cache.lookup(root, last["key"])
    except (OSError, ValueError, KeyError):
        return None
    return _public(meta, current=last.get("scene_hash") == scene_hash) if meta else None


def _job_state(shot):
    j = jobs.FXJOBS.get(shot)
    if not j:
        return dict(state="idle", done=0, total=0, error="", result=None)
    out = dict(state=j["state"], done=j["done"], total=j["total"], error=j["error"], result=None)
    if j["result"]:
        out["result"] = _public(j["result"])
    return out


@route("/api/fx/catalog")
def fx_catalog(d):
    cat = catalog.build()
    styles = [dict(st, sample_url="/api/fx/sample/%s.mp4" % st["id"]) if st.get("status") == "active" and st.get("sample") else st for st in catalog.styles().values()]
    return dict(ok=True, categories=cat["categories"], effects=cat["effects"], styles=styles, libs=_libs(), edit_style=settings.get().get("edit_style", ""))


@route("/api/fx/get")
def fx_get(d):
    shot, info = _shot(d)
    root, cat = project.root(), catalog.by_id()
    problem = ""
    try:
        scene, source = project.scene_for(shot, info["fx"], cat)
        sc.validate(scene, cat)
    except sc.SceneError as e:  # a damaged or hand-edited file: show the plain reason and an empty form (saving replaces the file)
        scene, source, problem = sc.empty_scene(shot, info["fx"]), "empty", str(e)
    video = project.video_for_shot(shot)
    ids = [s["id"] for s in project.story_shots() if not re.fullmatch(r"IMG0+", s["id"])]  # IMG000 is the thumbnail, not a real shot
    cut_in = None
    if shot in ids:  # read only: the real cut into this shot (own transition_in, else the old transition_out of the shot before)
        if ids.index(shot) == 0:
            t = scene.get("transition_in")
            cut_in = t if isinstance(t, dict) else None
        else:
            try:
                prev, _src = project.scene_for(ids[ids.index(shot) - 1], "", cat)
                cut_in = sc.cut_transition(prev, scene)
            except sc.SceneError:
                cut_in = None
    return dict(ok=True, shot=shot, request=info["fx"], scene=scene, source=source, problem=problem, cut_in=cut_in, stale=sc.is_stale(scene, info["fx"]), style=sc.get_style(root),
                compile=_job_state(shot), output=_output(root, shot, sc.canonical_hash(scene)), video=os.path.relpath(video, root).replace("\\", "/") if video else None, libs=_libs())


def _save(root, shot, info, scene, cat):
    if not isinstance(scene, dict):
        raise sc.SceneError("scene", "must be an object")
    scene = dict(scene, shot=shot, request_hash=sc.request_hash(info["fx"]))
    sc.save(root, scene, cat)
    return scene


@route("/api/fx/live")
def fx_live(d):
    """Read-only data of the live preview for every picture: saved scenes (old transitions included), durations and neighboring pictures."""
    import audioplan
    root, cat = project.root(), catalog.by_id()
    shots = [s for s in project.story_shots() if not re.fullmatch(r"IMG0+", s["id"])]
    loaded = {}
    for s in shots:
        try:
            scene, source = project.scene_for(s["id"], s["fx"], cat)
            sc.validate(scene, cat)
            loaded[s["id"]] = (scene, source, "")
        except sc.SceneError as e:
            loaded[s["id"]] = (sc.empty_scene(s["id"], s["fx"]), "empty", str(e))
    try:
        durs = {e["id"]: float(e["dur"]) for e in project.timeline("fa")}
    except Exception:
        durs = {}
    out = {}
    for i, s in enumerate(shots):
        scene, source, problem = loaded[s["id"]]
        prev = next((x for x in reversed(shots[:i]) if not x.get("off")), None)
        tr = sc.cut_transition(loaded[prev["id"]][0] if prev else None, scene)
        if prev is None:
            own = scene.get("transition_in")
            tr = own if isinstance(own, dict) else None
        if not tr and prev:
            ps, psrc, _ = loaded[prev["id"]]
            if psrc != "file":
                old = audioplan.text_transition(prev.get("fx", ""))
                if old:
                    tr = dict(effect=old[0], dur=old[1])
        out[s["id"]] = dict(scene=scene, source=source, problem=problem, transition=tr,
                            dur=durs.get(s["id"], 4.0), prev=prev["id"] if prev else None)
    return dict(ok=True, shots=out)


def send_book(handler):
    """GET the bundled Three.js book-turn page for the live preview; only these two files."""
    name = urllib.parse.urlparse(handler.path).path.rpartition("/")[2]
    types = {"page.html": "text/html; charset=utf-8", "three.min.js": "text/javascript; charset=utf-8"}
    if name not in types:
        return handler._json(404, {"error": "not found"})
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fx", "book_turn", name)
    with open(path, "rb") as f:
        b = f.read()
    handler.send_response(200)
    handler.send_header("Content-Type", types[name])
    handler.send_header("Content-Length", str(len(b)))
    handler.end_headers()
    handler.wfile.write(b)


@route("/api/fx/save")
def fx_save(d):
    shot, info = _shot(d)
    scene = _save(project.root(), shot, info, d.get("scene"), catalog.by_id())
    return dict(ok=True, scene=sc.canonical(scene), stale=False)


@route("/api/fx/style")
def fx_style(d):
    style = (d or {}).get("style", "")
    if not isinstance(style, str):
        raise sc.SceneError("style", "must be text")
    return dict(ok=True, style=sc.set_style(project.root(), style, set(catalog.styles())))


@route("/api/fx/edit_style")
def fx_edit_style(d):
    """Remember the project's edit style (kit-config.json «edit_style»); only an active style is accepted."""
    sid = (d or {}).get("style", "")
    st = catalog.styles().get(sid) if isinstance(sid, str) else None
    if not st or st.get("status") != "active":
        raise sc.SceneError("style", "این سبک فعال نیست / not an active style")
    return dict(ok=True, edit_style=settings.save({"edit_style": sid})["edit_style"])


@route("/api/fx/apply_scene")
def fx_apply_scene(d):
    d = d or {}
    scene_id = d.get("scene_id")
    if not scene_id:
        shot, info = _shot(d)
        scene_id = info["scene"]
    style = d.get("style")
    if style is not None and not isinstance(style, str):
        raise sc.SceneError("style", "must be text")
    return dict(ok=True, **project.apply_scene_defaults(scene_id, style=style, cat=catalog.by_id()))


def _sound_files(root, sub):
    d = os.path.join(root, "audio", sub)
    return sorted(n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n)) and n.lower().endswith((".mp3", ".wav", ".ogg", ".m4a"))) if os.path.isdir(d) else []


def _real_shots():
    return [s for s in project.story_shots() if not re.fullmatch(r"IMG0+", s["id"])]


def _section_range(sec, shots):
    """(first index, end index) of a music section over the shots (end = the shot where the next track starts; None start = the section does not match any shot)."""
    ids = [s["id"] for s in shots]

    def at(scene, shot):
        if scene:
            return next((i for i, s in enumerate(shots) if s["scene"] == scene), None)
        return ids.index(shot) if shot in ids else None
    a = at(sec.get("from_scene"), sec.get("from_shot"))
    b = at(sec.get("to_scene"), sec.get("to_shot")) if (sec.get("to_scene") or sec.get("to_shot")) else len(ids)
    return (a, b if b is not None else len(ids))


def _music_of(cfg, shots, shot):
    """What plays on this shot: {track, from_shot, to_shot, manual, section} (section = index in music.sections, or None for the main track)."""
    ids = [s["id"] for s in shots]
    i = ids.index(shot) if shot in ids else -1
    for k, sec in enumerate(cfg["music"].get("sections") or []):
        a, b = _section_range(sec, shots)
        if a is not None and a <= i < b:
            return dict(track=sec.get("track", ""), from_shot=ids[a], to_shot=ids[b] if b < len(ids) else "", manual=bool(sec.get("manual")), section=k)
    return dict(track=cfg["music"].get("main") or "", from_shot="", to_shot="", manual=False, section=None)


def _text_sfx(cfg, fx_text, dur=0.0):
    """The sfx still coming from the «صدا:» text. dur = the shot length in seconds: an «at: end» sound sits at dur - 0.5 (+ offset), like audioplan.plan()."""
    import audioplan
    rows = []
    for frag in audioplan.sound_parts(fx_text):
        for h in audioplan.match_fragment(frag, cfg)[0]:
            off = float(h.get("offset", 0.0))
            at = round(max(0.0, float(dur or 0.0) - 0.5 + off), 3) if h.get("at") == "end" else off
            rows.append(dict(file=h["file"], at=at, gain_db=float(h.get("gain_db", 0.0)), loop=bool(h.get("loop"))))
    return rows



def _timing_payload(root, shot, scene):
    """Dialogue of both languages, the saved length choice, and file lengths, for the sound dialog."""
    import kitcore, story
    import premiere_export as pe
    voices = {"fa": [], "en": []}
    path = os.path.join(root, "scenario", "story.txt")
    if os.path.isfile(path):
        for st in story.story_scenes(kitcore.read_lines(path)):
            for b in st["blocks"]:
                if any(im["id"] == shot for im in b["images"]):
                    for lang in ("fa", "en"):
                        idx = pe.audio_index(lang)
                        at, n = 0.0, 0
                        gap = pe.audioplan.voice_gap(root)
                        for it in b["items"]:
                            if it["k"] != "say":
                                continue
                            v = pe.resolve("voice", it["id"], st["voice_pick"].get(f"{it['id']}.{lang}", ""), lang, idx=idx)
                            text = it["fa"] if lang == "fa" else it["en"]
                            dur = (pe.audio_seconds(v["path"]) if v else None) or (pe.estimate(text) if pe.clean_spoken(text or "") else 0.0)
                            if dur and n:
                                at += gap
                            voices[lang].append(dict(id=it["id"], text=text or "", start=round(at, 3), dur=round(dur or 0, 3),
                                                     file=os.path.basename(v["path"]) if v else "", url=("/" + os.path.relpath(v["path"], root).replace(os.sep, "/")) if v else "",
                                                     variant=v["name"] if v else ""))
                            at += dur or 0
                            n += 1 if dur else 0
    lengths = {}
    for name in soundlib.files(root, "sfx"):
        lengths[name] = pe.audio_seconds(os.path.join(root, "audio", "sfx", name))
        lengths[os.path.splitext(name)[0]] = lengths[name]
    return dict(voices=voices, shot_dur=scene.get("shot_dur"), dur_from=scene.get("dur_from"), voice_timing=scene.get("voice_timing") or {}, lengths=lengths)


@route("/api/sound/replace_voice")
def sound_replace_voice(d):
    """Replace the dialogue file of one line: the new file is stored beside the other voices and chosen for that line. The old file stays."""
    import base64, binascii, kitcore, story
    from edits import set_line_pick
    d = d or {}
    shot, _info = _shot(d)
    lang = d.get("lang")
    line = d.get("line")
    if lang not in ("fa", "en"):
        raise sc.SceneError("lang", "زبان باید فارسی یا انگلیسی باشد / language must be fa or en")
    if not isinstance(line, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", line):
        raise sc.SceneError("line", "شناسهٔ خط درست نیست / bad line id")
    name = soundlib._clean(d.get("name"))
    try:
        data = base64.b64decode(d.get("data") or "", validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise ValueError("فایل خوانده نشد / the file data is not valid")
    if not data or len(data) > 20 * 1024 * 1024:
        raise ValueError("فایل خالی یا بزرگ‌تر از ۲۰ مگابایت است / the file is empty or larger than 20 MB")
    root = project.root()
    lines_ok = False
    sp = os.path.join(root, "scenario", "story.txt")
    for st in story.story_scenes(kitcore.read_lines(sp)):
        for b in st["blocks"]:
            if any(im["id"] == shot for im in b["images"]) and any(it.get("id") == line for it in b["items"] if it["k"] == "say"):
                lines_ok = True
    if not lines_ok:
        raise sc.SceneError("line", "این خط مال این تصویر نیست / this line is not on this picture")
    ext = os.path.splitext(name)[1].lower()
    rid = os.urandom(4).hex()
    folder = os.path.join(root, "audio", lang)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, "%s_%s%s" % (line, rid, ext))
    tmp = dest + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dest)
    story_lines = kitcore.read_lines(sp)
    if not set_line_pick(story_lines, line, lang, rid):
        raise ValueError("خط دیالوگ پیدا نشد / dialogue line not found")
    kitcore.write_lines(sp, story_lines)
    return sound_get(d)

@route("/api/sound/get")
def sound_get(d):
    """The sound of one shot: the music playing on it, its sfx list (None = it still comes from the «صدا:» text, shown in text_sfx) and the files that exist."""
    import audioplan
    shot, info = _shot(d)
    root = project.root()
    cfg, present = audioplan.load_config(root)
    try:
        sc_ = sc.load(root, shot)
    except sc.SceneError:
        sc_ = None
    rows = sc_.get("sfx") if isinstance(sc_, dict) else None
    dur = 0.0
    if rows is None:
        try:
            dur = next((e["dur"] for e in project.timeline("fa") if e["id"] == shot), 0.0)
        except Exception:
            dur = 0.0
    urls = {}
    for row in soundlib.library({})["library"]:
        if row["kind"] == "sfx":
            urls[row["file"]] = row["url"]
            urls.setdefault(os.path.splitext(row["file"])[0], row["url"])
    for name in soundlib.files(root, "sfx"):
        if os.path.isfile(os.path.join(root, "audio", "sfx", name)):
            urls[name] = "/audio/sfx/" + name
            urls[os.path.splitext(name)[0]] = "/audio/sfx/" + name
    try:
        shot_dur = next((float(e["dur"]) for e in project.timeline("fa") if e["id"] == shot), 0.0)
    except Exception:
        shot_dur = 0.0
    extra = _timing_payload(root, shot, sc_ if isinstance(sc_, dict) else {})
    return dict(ok=True, shot=shot, present=present, shots=[s["id"] for s in _real_shots()], music=_music_of(cfg, _real_shots(), shot), sfx=rows, text_sfx=_text_sfx(cfg, info["fx"], dur) if rows is None else [],
                music_files=soundlib.files(root, "music"), sfx_files=soundlib.files(root, "sfx"), dur=shot_dur, urls=urls, **extra)


@route("/api/sound/save")
def sound_save(d):
    """Save the music range ({"music": {track, from_shot, to_shot}}) into scenario/audio.json and/or the sfx list ({"sfx": [{file, at, ...}]}) into the shot's scene.json. Every saved row gets manual: true."""
    import audioplan
    shot, info = _shot(d)
    root = project.root()
    cat = catalog.by_id()
    sfx = d.get("sfx")
    music = d.get("music")
    timing_keys = [k for k in ("shot_dur", "dur_from", "voice_timing") if k in d]
    if sfx is None and music is None and not timing_keys:
        raise sc.SceneError("sound", "چیزی برای ذخیره نیست / nothing to save")
    new_scene = None
    if sfx is not None:  # check first, write later: a refused value must leave every file as it was
        if not isinstance(sfx, list) or not all(isinstance(r, dict) for r in sfx):
            raise sc.SceneError("sfx", "must be a list of objects")
        scene, _src = project.scene_for(shot, info["fx"], cat)
        new_scene = dict(scene, shot=shot, request_hash=sc.request_hash(info["fx"]), sfx=[dict(r, manual=True) for r in sfx])
        sc.validate(new_scene, cat)
    new_cfg = None
    if music is not None:
        shots = _real_shots()
        ids = [s["id"] for s in shots]
        if not isinstance(music, dict):
            raise sc.SceneError("music", "must be an object")
        track, fr, to = music.get("track"), music.get("from_shot") or shot, music.get("to_shot") or ""
        if not isinstance(track, str) or not track.strip() or re.search(r"[\\/]", track):
            raise sc.SceneError("music.track", "نام قطعه درست نیست / must be a music file name")
        if fr not in ids or (to and to not in ids) or (to and ids.index(to) <= ids.index(fr)):
            raise sc.SceneError("music.from_shot", "بازه درست نیست؛ «تا نما» باید بعد از «از نما» باشد / the range is not valid")
        path = os.path.join(root, audioplan.CONFIG_REL)
        raw = {}
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
            except (OSError, ValueError):
                raise ValueError("scenario/audio.json خراب است؛ اول درستش کن / scenario/audio.json is damaged")
            if not isinstance(raw, dict) or not isinstance(raw.get("music", {}), dict):
                raise ValueError("scenario/audio.json شکل درست ندارد / scenario/audio.json has the wrong shape")
        m = raw.setdefault("music", {})
        secs = list(m.get("sections") or [])
        cur = _music_of(audioplan.load_config(root)[0], shots, shot)["section"]
        sec = dict(track=track.strip(), from_shot=fr, **({"to_shot": to} if to else {}), manual=True)
        if cur is not None and cur < len(secs):
            secs[cur] = sec
        else:
            secs.append(sec)
        m["sections"] = secs
        new_cfg = (path, raw)
    if new_scene is not None:
        for r in new_scene["sfx"]:
            soundlib.ensure_copy(root, "sfx", r.get("file"))
    if new_cfg:
        soundlib.ensure_copy(root, "music", music["track"].strip())
    if new_scene is None and timing_keys:
        scene, _src = project.scene_for(shot, info["fx"], cat)
        new_scene = dict(scene, shot=shot, request_hash=sc.request_hash(info["fx"]))
    if new_scene is not None and timing_keys:
        for k in timing_keys:
            if d.get(k) is None:
                new_scene.pop(k, None)
            else:
                new_scene[k] = d[k]
        sc.validate(new_scene, cat)
    if new_scene is not None:
        sc.save(root, new_scene, cat)
    if new_cfg:
        sc.write_atomic(new_cfg[0], json.dumps(new_cfg[1], ensure_ascii=False, indent=2) + "\n")
    return sound_get(d)


def _read(*parts):
    with open(os.path.join(ENGINE_DIR, *parts), encoding="utf-8") as f:
        return f.read()


def _compact(cat):
    keep = ("type", "min", "max", "default", "choices")
    return [dict(id=e["id"], category=e["category"], type=e["type"], title=e["title_en"], params={k: {a: p[a] for a in keep if a in p} for k, p in e["params"].items()}) for e in cat["effects"]]


def scene_from_ai(text, shot, fx_text, style, cat):
    """The AI's answer as a validated scene (not saved). Anything that is not valid JSON or not a valid scene is refused with a plain message naming the field."""
    t = re.sub(r"^```[a-z]*\s*|\s*```$", "", (text or "").strip())
    try:
        raw = json.loads(t)
    except ValueError:
        raise ValueError("پاسخ هوش مصنوعی خوانا نبود؛ دوباره امتحان کن / the AI answer was not valid JSON")
    raw = raw.get("scene", raw) if isinstance(raw, dict) else None
    if not isinstance(raw, dict) or not isinstance(raw.get("effects", []), list):
        raise sc.SceneError("scene", "پاسخ هوش مصنوعی شکل درست نداشت / the AI answer has the wrong shape")
    effects = []
    for i, e in enumerate(raw.get("effects", [])):
        if not isinstance(e, dict):
            raise sc.SceneError("effects[%d]" % i, "must be an object")
        known = cat.get(e.get("effect"))
        effects.append(dict(id=e.get("id") or "e%d" % (i + 1), effect=e.get("effect"), type=e.get("type") or (known or {}).get("type"), params=e.get("params") or {},
                            start=e.get("start", 0.0), end=e.get("end")))
    scene = dict(v=1, shot=shot, request_hash=sc.request_hash(fx_text), style=style, speed=raw.get("speed", 1.0), effects=effects, transition_in=raw.get("transition_in"))
    try:
        sc.validate(scene, cat)
    except sc.SceneError as e:
        raise sc.SceneError(e.field, "پیشنهاد هوش مصنوعی رد شد: %s / the AI proposal was refused" % e)
    return scene


@route("/api/fx/suggest")
def fx_suggest(d):
    """Ask the AI (the «ask» job's model and key, with skills/ai/fx.md as the system text) for a PROPOSED scene. Nothing is saved."""
    import aicore
    shot, info = _shot(d)
    cat = catalog.by_id()
    style_id = sc.get_style(project.root())
    user = json.dumps(dict(shot=shot, fx_request=info["fx"], style=catalog.styles().get(style_id), catalog=_compact(catalog.build())), ensure_ascii=False)
    system = _read("skills", "ai", "fx.md") + "\n\n" + _read("fx", "SKILL.md")
    import aijobs, media
    res = media.resolve("image", shot, book="story")
    paths = [aijobs._proj_rel(res)] if res else []
    r = aicore.chat("ask", [{"role": "system", "content": system}, {"role": "user", "content": user}], image_paths=paths, json_mode=True)
    out = dict(ok=True, scene=scene_from_ai(r["text"], shot, info["fx"], style_id, cat), source="ai", saved=False)
    if not res:
        out["warning"] = "این نما تصویر ندارد؛ پیشنهاد بدون دیدن تصویر است"
    return out


@route("/api/fx/compile")
def fx_compile(d):
    shot, info = _shot(d)
    root = project.root()
    handles = fxcompile.clamp_handles((d or {}).get("handles", 2))
    scene, _ = project.scene_for(shot, info["fx"])
    h = sc.canonical_hash(scene)

    def work(progress):
        res = fxcompile.compile_shot(root, shot, handles, progress=progress)
        _remember(root, shot, res, h)
        return res
    jobs.start_fx_job(shot, work)
    return dict(ok=True, state="running", handles=handles)


@route("/api/shot/play")
def shot_play(d):
    """Play one shot with sound: {"shot": "IMG001"} -> the cached mp4 at once, else a background job (poll with the same call or /api/fx/status)."""
    import render
    shot, _info = _shot(d)
    root = project.root()
    j = jobs.FXJOBS.get(shot + ":play")
    if j and j["state"] == "running":
        return dict(ok=True, state="running", done=j["done"], total=j["total"])
    if j and j["state"] == "done" and j["result"]:
        now = render.render_shot_play(shot, "fa", root, peek=True)  # the scene/effects may have changed since that job
        if now["cached"]:
            return dict(ok=True, state="done", url=_file_url(now["file"]))
    if j and j["state"] == "failed":
        jobs.FXJOBS.pop(shot + ":play", None)
        return dict(ok=False, state="failed", error=j["error"])
    jobs.start_fx_job(shot + ":play", lambda progress: render.render_shot_play(shot, "fa", root))
    return dict(ok=True, state="running", done=0, total=0)


@route("/api/fx/status")
def fx_status(d):
    shot, _info = _shot(d)
    root = project.root()
    out = dict(ok=True, shot=shot, **_job_state(shot))
    if out["state"] == "idle":
        scene, _ = project.scene_for(shot, _info["fx"])
        out["output"] = _output(root, shot, sc.canonical_hash(scene))
    return out


def send_file(handler):
    """GET /api/fx/file?p=<.kit/fx-cache/...>: the compiled preview (with Range support so the player can seek). Anything outside .kit/fx-cache is a 404."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(handler.path).query)
    try:
        path = cache.safe_path(project.root(), (q.get("p") or [""])[0])
    except ValueError as e:
        return handler._json(404, {"error": str(e)})
    return _serve_mp4(handler, path)


def send_sample(handler):
    """GET /api/fx/sample/<style id>.mp4: the 10-second sample of an active style (only a style that is in the catalog; anything else is a 404)."""
    name = urllib.parse.urlparse(handler.path).path.rpartition("/")[2]
    sid = name[:-4] if name.endswith(".mp4") else ""
    st = catalog.styles().get(sid)
    path = os.path.join(catalog.STYLES_DIR, *str((st or {}).get("sample") or "").split("/"))
    if not st or st.get("status") != "active" or not st.get("sample") or not os.path.isfile(path):
        return handler._json(404, {"error": "sample not found"})
    return _serve_mp4(handler, path)


def _serve_mp4(handler, path):
    size = os.path.getsize(path)
    start, end, status = 0, size - 1, 200
    m = re.match(r"bytes=(\d*)-(\d*)$", handler.headers.get("Range") or "")
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            start = int(m.group(1))
            end = min(size - 1, int(m.group(2))) if m.group(2) else size - 1
        else:
            start = max(0, size - int(m.group(2)))
        status = 206
    if start > end or start >= size:
        handler.send_response(416)
        handler.send_header("Content-Range", "bytes */%d" % size)
        handler.end_headers()
        return
    handler.send_response(status)
    handler.send_header("Content-Type", "video/mp4")
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Content-Length", str(end - start + 1))
    if status == 206:
        handler.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
    handler.end_headers()
    with open(path, "rb") as f:
        f.seek(start)
        left = end - start + 1
        while left > 0:
            chunk = f.read(min(65536, left))
            if not chunk:
                break
            handler.wfile.write(chunk)
            left -= len(chunk)

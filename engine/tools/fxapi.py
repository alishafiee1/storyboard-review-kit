# -*- coding: utf-8 -*-
"""Routes of the effects pane (card 034): /api/fx/catalog get save style suggest compile status convert, and the compiled-preview file route.
Every error is a plain message with the field name (SceneError -> 400 {"error", "field"}); never a traceback. Shot ids and paths are validated."""
import json, os, re, urllib.parse

import jobs, kitcore, settings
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
    return dict(ok=True, shot=shot, request=info["fx"], scene=scene, source=source, legacy=source == "legacy", problem=problem, cut_in=cut_in, stale=sc.is_stale(scene, info["fx"]), style=sc.get_style(root),
                compile=_job_state(shot), output=_output(root, shot, sc.canonical_hash(scene)), video=os.path.relpath(video, root).replace("\\", "/") if video else None, libs=_libs())


def _save(root, shot, info, scene, cat):
    if not isinstance(scene, dict):
        raise sc.SceneError("scene", "must be an object")
    scene = dict(scene, shot=shot, request_hash=sc.request_hash(info["fx"]))
    sc.save(root, scene, cat)
    return scene


@route("/api/fx/save")
def fx_save(d):
    shot, info = _shot(d)
    scene = _save(project.root(), shot, info, d.get("scene"), catalog.by_id())
    return dict(ok=True, scene=sc.canonical(scene), stale=False)


@route("/api/fx/convert")
def fx_convert(d):
    """Write the old fx-layers.json entry of this shot as scene.json (the old file stays where it is)."""
    shot, info = _shot(d)
    cat = catalog.by_id()
    if sc.load(project.root(), shot) is not None:
        raise ValueError("این نما از قبل scene.json دارد / this shot already has a scene.json")
    legacy = sc.legacy_to_scene(project.root(), shot, cat)
    if legacy is None:
        raise ValueError("برای این نما افکت قدیمی پیدا نشد / no old fx-layers entry for this shot")
    scene = _save(project.root(), shot, info, legacy, cat)
    return dict(ok=True, scene=sc.canonical(scene), source="file")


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
    scene = dict(v=1, shot=shot, request_hash=sc.request_hash(fx_text), style=style, speed=raw.get("speed", 1.0), effects=effects, transition_out=raw.get("transition_out"))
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
    if j and j["state"] == "done" and j["result"] and cache.lookup(root, j["result"]["key"], "shot-play.mp4"):
        return dict(ok=True, state="done", url=_file_url(j["result"]["file"]))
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

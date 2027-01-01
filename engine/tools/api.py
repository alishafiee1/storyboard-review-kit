# -*- coding: utf-8 -*-
"""The page's write API: one small function per endpoint, registered with @route. Each runs under the file lock and may raise
ValueError (-> 400) or Conflict (-> 409); returning nothing means {"ok": true}."""
import json, os, re
import history, settings
from kitcore import BOOK_RULES, LANGS, MARKS, MODEL_RE, PROMPTS, REFS_FILE, STORY, VPROMPTS, book_path, read_lines, write_lines
from story import clean_name, clean_tone, ensure_speaker, parse_prompts, parse_speakers, prompt_ranges, scene_ranges, story_scenes
from media import archive_item, assign_file, log_assign, audio_variants, find_version, scan_images, scan_refs
from edits import image_range, add_image, add_scene, mark_stale, move_scene, patch_image, set_default_model, set_flag, set_line_pick, set_scene_off, set_stale, speech_scenes
from moves import add_image_at, move_images, scene_mark
from lineedits import add_issue, add_line, clear_issue, delete_line, edit_line, locate, move_line
from promptedits import set_prompt_refs, upsert_prompt

ROUTES = {}
STRUCTURAL = set()  # endpoints that change the structure of story.txt or reference.txt: a snapshot is kept before each (see history.py)


def route(*paths, snapshot=False):
    def reg(fn):
        for p in paths:
            ROUTES[p] = fn
            if snapshot:
                STRUCTURAL.add(p)
        return fn
    return reg


def req_book(d):
    if isinstance(d, dict):
        b = d.get("book")
        if b in ("story", "refs"):
            return b
        sid = d.get("scene") or d.get("after") or d.get("before") or d.get("to_end_of_scene")
        if isinstance(sid, str) and sid.startswith("ref-"):
            return "refs"
        iid = d.get("id") or d.get("image")
        if isinstance(iid, str):
            if re.match(r"^(IMG\d{3,4}|L\d{3,4})", iid):
                return "story"
            if BOOK_RULES["refs"]["item_re"].fullmatch(iid):
                return "refs"
    return "story"


def book_file(book="story"):
    return STORY if book == "story" else REFS_FILE


def handle(path, d):
    """Run the endpoint for `path` (the caller already holds the file lock). Returns the JSON answer."""
    fn = ROUTES.get(path)
    if fn is None:
        raise ValueError("unknown endpoint")
    book = req_book(d)
    structural = path in STRUCTURAL or (path == "/api/image" and isinstance(d, dict) and d.get("off") is not None)
    before = history.read_bytes(book=book) if structural else None
    res = fn(d)
    if structural:
        eid = history.record(path.rsplit("/", 1)[-1], before, book=book, force=path == "/api/backuprestore")  # only when the edit succeeded and really changed the file
        if eid and path == "/api/backuprestore" and res.get("before"):  # the other 3 files ride along as a sidecar
            history.write_bytes(os.path.join(history.history_dir(book), eid + ".json"), json.dumps(dict(before=res["before"], restored=d["id"])).encode("utf-8"))
    return {"ok": True} if res is None else res


@route("/api/settings")
def settings_save(d):
    """change the key / the Downloads folder / the watcher switch (only the fields sent); answers the new state, never the key"""
    return settings.save(d)


@route("/api/styles")
def styles_list(d):
    """the picture styles found in <project>/styles and engine/styles, and the project default (style_default)"""
    import styles
    return dict(ok=True, styles=[s for s in styles.listing() if not s["shadowed"]], default=settings.get()["style_default"])


@route("/api/undo")
def undo(d):
    """put story.txt or reference.txt back as it was before the last structural edit (byte for byte); `id` = the snapshot the page thinks is the newest, `force` = even if the file changed since"""
    book = req_book(d)
    return dict(ok=True, undone=history.undo(str(d["id"]) if d.get("id") else None, bool(d.get("force")), book=book))


@route("/api/redo")
def redo(d):
    """take back the last undo (only while the file is still the state that undo produced, or with `force`)"""
    book = req_book(d)
    return dict(ok=True, redone=history.redo(str(d["id"]) if d.get("id") else None, bool(d.get("force")), book=book))


@route("/api/image")
def image(d):
    """one picture: status, note, edit advice (fx), stale flag, chosen version (pick), set aside (off)"""
    book = req_book(d)
    rules = BOOK_RULES[book]
    bpath = book_file(book)
    id_ = str(d["id"])
    if not rules["item_re"].fullmatch(id_) or str(d.get("status", "")) not in MARKS:
        raise ValueError("bad id or status")
    lines = read_lines(bpath)
    pick, status = d.get("pick"), d.get("status")
    if pick is not None:
        pick = str(pick)
        v = find_version(scan_images(book=book).get(id_, {}).get("versions", []), pick) if pick else None
        if pick and not v:
            raise ValueError("no such picture file")
        if pick:
            pick = v["id"]  # the random id (or, for a version without one, the file name); a better quality file of it later changes nothing
            status = ""  # choosing a picture approves it (and clears an old «redo»)
    title = d.get("title")
    if title is not None:
        title = " ".join(str(title).split())[:80]
        if "|" in title:
            raise ValueError("نام نباید | داشته باشد")
    if d.get("off") is not None and bool(d["off"]) and book == "story" and image_range(lines, id_)[0] == "scene-00":
        raise ValueError("تامبنیل کنار گذاشته نمی‌شود")
    patch_image(lines, id_, status, None if d.get("note") is None else str(d["note"])[:4000], d.get("stale"),
                None if d.get("fx") is None else str(d["fx"])[:2000], pick, None if d.get("off") is None else bool(d["off"]), book=book, title=title)
    write_lines(bpath, lines)


@route("/api/pointtag")
def pointtag(d):
    """put or clear the point tag of a picture: {id, x, y, name, text?} puts it, {id, clear: true} removes it (x, y in 0..1 of the picture)"""
    id_ = str(d["id"])
    if not re.fullmatch(r"IMG\d{3,4}", id_):
        raise ValueError("bad id")
    lines = read_lines(STORY)
    if d.get("add") or (d.get("clear") and "index" in d):
        from edits import change_point_tags
        change_point_tags(lines, id_, d)
    else:
        tag = {} if d.get("clear") else {"x": d["x"], "y": d["y"], "name": d.get("name", ""), "text": d.get("text", "")}
        patch_image(lines, id_, tag=tag)  # tag_line checks the point and the texts
    write_lines(STORY, lines)


@route("/api/imagebulk", snapshot=True)
def imagebulk(d):
    """bulk edit for gallery: set aside (off: True), bring back (off: False), redo (status: 'redo'), clear redo (status: '')"""
    book = req_book(d)
    rules = BOOK_RULES[book]
    bpath = book_file(book)
    ids = d.get("ids")
    if not isinstance(ids, list) or not ids:
        raise ValueError("ids must be a non-empty list")
    for id_ in ids:
        if not isinstance(id_, str) or not rules["item_re"].fullmatch(id_):
            raise ValueError("bad id")
    action = d.get("action")
    off = d.get("off")
    status = d.get("status")
    if action == "off":
        off = True
    elif action in ("on", "back", "bring_back"):
        off = False
    elif action == "redo":
        status = "redo"
    elif action in ("clear_redo", "unredo", "clear"):
        status = ""
    if off is None and status is None:
        raise ValueError("no action specified")
    if status is not None and str(status) not in MARKS:
        raise ValueError("bad status")
    if off is not None:
        off = bool(off)
    if status is not None:
        status = str(status)
    lines = read_lines(bpath)
    if off is not None and bool(off) and book == "story" and any(image_range(lines, i)[0] == "scene-00" for i in ids):
        raise ValueError("تامبنیل کنار گذاشته نمی‌شود")
    for id_ in ids:
        patch_image(lines, id_, status=status, off=off, book=book)
    write_lines(bpath, lines)
    return {"ok": True, "count": len(ids)}


@route("/api/voicepick")
def voicepick(d):
    """the voice variant the user listened to and chose for one line (found by its id; an old request may also carry the scene, which is ignored)"""
    id_, lang, variant = str(d["id"]), str(d["lang"]), str(d.get("variant", ""))
    if not re.fullmatch(r"[A-Za-z0-9_-]+", id_) or lang not in LANGS:
        raise ValueError("bad id or lang")
    if variant and variant not in [v["name"] for v in audio_variants(lang, id_)]:
        raise ValueError("no such voice file")
    book = req_book(d)
    bpath = book_file(book)
    lines = read_lines(bpath)
    if not set_line_pick(lines, id_, lang, variant, book=book):
        raise ValueError("no such dialogue line")
    write_lines(bpath, lines)


@route("/api/archive")
def archive(d):
    """move a picture version or a voice to the archive folder; a chosen one loses its pick"""
    return _archive_or_restore(d, back=False)


@route("/api/restore")
def restore(d):
    """bring an archived picture version or voice back"""
    return _archive_or_restore(d, back=True)


def _archive_or_restore(d, back):
    book = req_book(d)
    bpath = book_file(book)
    kind, id_, name, lang = str(d["kind"]), str(d["id"]), str(d["name"]), str(d.get("lang", ""))
    vs = scan_images(book=book).get(id_, {}).get("versions", []) if kind == "image" and not back else []
    gone = find_version(vs, name)  # the version that is about to leave (all its quality files go together)
    archive_item(kind, id_, name, lang, back)
    if not back:
        lines = read_lines(bpath)
        if kind == "image":
            im = next((x for sc in story_scenes(lines, book=book) for b in sc["blocks"] for x in b["images"] if x["id"] == id_), None)
            if im and im["pick"] and gone and find_version([gone], im["pick"]):
                patch_image(lines, id_, pick="", book=book)
                write_lines(bpath, lines)
        else:
            sc = next((s for s in story_scenes(lines, book=book) if any(it.get("id") == id_ for b in s["blocks"] for it in b["items"])), None)
            if sc and sc["voice_pick"].get(f"{id_}.{lang}") == name:
                set_line_pick(lines, id_, lang, "", book=book)
                write_lines(bpath, lines)


@route("/api/sceneoff", snapshot=True)
def sceneoff(d):
    """set a scene aside or bring it back (off: yes)"""
    book = req_book(d)
    rules = BOOK_RULES[book]
    bpath = book_file(book)
    sid = str(d["scene"])
    if not rules["section_re"].fullmatch(sid):
        raise ValueError("bad scene")
    lines = read_lines(bpath)
    set_scene_off(lines, sid, bool(d["off"]), book=book)
    write_lines(bpath, lines)


@route("/api/scenemove", snapshot=True)
def scenemove(d):
    """move a scene one place up or down (only the block moves)"""
    book = req_book(d)
    rules = BOOK_RULES[book]
    bpath = book_file(book)
    sid = str(d["scene"])
    if not rules["section_re"].fullmatch(sid):
        raise ValueError("bad scene")
    lines = read_lines(bpath)
    other = str(d.get("before") or d.get("after") or "")
    if not other:
        move_scene(lines, sid, -1 if int(d["step"]) < 0 else 1, book=book)
    else:
        if not rules["section_re"].fullmatch(other) or other == sid:
            raise ValueError("bad scene")
        if book == "story" and sid == "scene-00":
            raise ValueError("صحنهٔ scene-00 همیشه اول می‌ماند و جابه‌جا نمی‌شود")
        if book == "story" and other == "scene-00" and d.get("before"):
            raise ValueError("چیزی نمی‌تواند پیش از scene-00 بیاید")
        for _ in range(500):
            ids = [r[0] for r in scene_ranges(lines, book=book)]
            if sid not in ids or other not in ids:
                raise ValueError("bad scene")
            i, j = ids.index(sid), ids.index(other)
            goal = j - 1 if d.get("before") and i < j else j + 1 if d.get("after") and i > j else i
            if d.get("before") and i > j:
                goal = j
            if d.get("after") and i < j:
                goal = j
            if goal == i:
                break
            move_scene(lines, sid, -1 if goal < i else 1, book=book)
            ids2 = [r[0] for r in scene_ranges(lines, book=book)]
            if sid not in ids2 or ids2.index(sid) == i:
                raise ValueError("جابه‌جایی صحنه انجام نشد")
        else:
            raise ValueError("جابه‌جایی صحنه انجام نشد")
    write_lines(bpath, lines)


@route("/api/addscene", snapshot=True)
def addscene(d):
    """new scene with 0 to 12 empty picture slots, after a given scene"""
    book = req_book(d)
    rules = BOOK_RULES[book]
    bpath = book_file(book)
    after = str(d.get("after", ""))
    if after and not rules["section_re"].fullmatch(after):
        raise ValueError("bad scene")
    lines = read_lines(bpath)
    sid = add_scene(lines, after, d.get("title", ""), d.get("images", 1), book=book, at_start=bool(d.get("first")) and not after)  # if both first and after are given, after wins
    write_lines(bpath, lines)
    return {"ok": True, "scene": sid}


@route("/api/addimage", snapshot=True)
def addimage(d):
    """one more empty picture slot: at the end of a scene {scene}, or right {after: IMG} / {before: IMG} a picture; {id: IMG045} places a picture id
    that has files or a prompt but no marker yet (409 when it already has one)"""
    book = req_book(d)
    rules = BOOK_RULES[book]
    bpath = book_file(book)
    anchors = [k for k in ("after", "before") if d.get(k)]
    if len(anchors) + bool(d.get("scene")) != 1:
        raise ValueError("دقیقاً یکی از scene و after و before لازم است")
    lines = read_lines(bpath)
    if anchors:
        iid = add_image_at(lines, before=d.get("before"), after=d.get("after"), image_id=d.get("id"), book=book)
    else:
        sid = str(d["scene"])
        if not rules["section_re"].fullmatch(sid):
            raise ValueError("bad scene")
        if d.get("id"):
            if not any(r[0] == sid for r in scene_ranges(lines, book=book)):
                raise ValueError("scene not found")
            iid = add_image_at(lines, scene=sid, image_id=d["id"], book=book)
        else:
            iid = add_image(lines, sid, book=book)
    write_lines(bpath, lines)
    return {"ok": True, "id": iid}


@route("/api/refsseed", snapshot=True)
def refsseed(d):
    """build reference.txt from the reference pictures and prompts: one section per kind, a page per missing reference"""
    from refseed import seed_refs
    lines = read_lines(REFS_FILE) if os.path.exists(REFS_FILE) else []
    n = seed_refs(lines, scan_refs(parse_prompts()))
    if not n:
        return {"ok": True, "added": 0}
    os.makedirs(os.path.dirname(REFS_FILE), exist_ok=True)
    write_lines(REFS_FILE, lines)
    return {"ok": True, "added": n}


@route("/api/assign", snapshot=True)
def assign(d):
    """give a loose image file {file} to a placed picture {id}, or to a new slot made {after} / {before} / {scene} first; the picture picks it"""
    if req_book(d) == "refs":
        raise ValueError("برای رفرنس‌ها هنوز پشتیبانی نمی‌شود")
    lines = read_lines(STORY)
    anchors = [k for k in ("after", "before") if d.get(k)]
    if d.get("id"):
        iid = str(d["id"])
        if not any(l.strip() == "[%s]" % iid for l in lines):
            raise ValueError("picture not in story")
    elif len(anchors) + bool(d.get("scene")) == 1:
        if anchors:
            iid = add_image_at(lines, before=d.get("before"), after=d.get("after"), book="story")
        else:
            sid = str(d["scene"])
            if not BOOK_RULES["story"]["section_re"].fullmatch(sid) or not any(r[0] == sid for r in scene_ranges(lines, book="story")):
                raise ValueError("scene not found")
            iid = add_image(lines, sid, book="story")
    else:
        raise ValueError("id یا یکی از scene و after و before لازم است")
    _, rid, src, dst, copied = assign_file(d.get("file"), iid)
    try:
        patch_image(lines, iid, "", None, None, None, rid, None, book="story")
        write_lines(STORY, lines)
    except Exception:
        os.remove(dst) if copied else os.replace(dst, src)
        raise
    log_assign(src, dst, copied)
    return {"ok": True, "id": iid, "file": rid}


@route("/api/move", snapshot=True)
def move(d):
    """move one or several pictures (their [IMG] line and all that belongs to it) {ids:[IMG..]} to just {before: IMG} / {after: IMG} a picture or
    {to_end_of_scene: scene-id}, also across scene headers; they keep their order in the file; onto itself changes nothing; 409 when a picture
    or scene is not in the file any more"""
    book = req_book(d)
    bpath = book_file(book)
    ids = d.get("ids", [d["id"]] if d.get("id") else [])
    if not isinstance(ids, list):
        raise ValueError("ids must be a list")
    lines = read_lines(bpath)
    scene = move_images(lines, ids, before=d.get("before"), after=d.get("after"), to_end=d.get("to_end_of_scene"), book=book)
    if scene is None:
        return {"ok": True, "moved": 0}
    write_lines(bpath, lines)
    return {"ok": True, "moved": len(ids), "scene": scene}


@route("/api/scenemark", snapshot=True)
def scenemark(d):
    """the scene markers: op=insert {before: IMG, title, env?} starts a new scene at that picture; op=remove {scene, force?} deletes only the
    header so its pictures join the previous scene; op=edit {scene, title?, env?, fx?}"""
    book = req_book(d)
    bpath = book_file(book)
    lines = read_lines(bpath)
    res = scene_mark(lines, str(d.get("op", "")), d, book=book)
    write_lines(bpath, lines)
    return dict(res, ok=True)


@route("/api/flag")
def flag(d):
    """mark the voice (fa / en) of one dialogue line (by id) as out of date or up to date; the old form with a scene marks every line of it"""
    if d["lang"] not in LANGS:
        raise ValueError("bad lang")
    book = req_book(d)
    rules = BOOK_RULES[book]
    bpath = book_file(book)
    lines = read_lines(bpath)
    if d.get("id"):
        set_stale(lines, str(d["id"]), [d["lang"]], bool(d["value"]), book=book)
    elif rules["section_re"].fullmatch(str(d.get("scene", ""))):
        set_flag(lines, d["scene"], d["lang"], bool(d["value"]), book=book)
    else:
        raise ValueError("bad id or scene")
    write_lines(bpath, lines)


@route("/api/line", snapshot=True)
def line(d):
    """change the text, speaker or tone of one line: {image, index} (index counted from the [IMG] line), or the old {scene, index}"""
    book = req_book(d)
    bpath = book_file(book)
    lines = read_lines(bpath)
    sid, idx = locate(lines, d, book=book)
    edit_line(lines, sid, idx, d.get("old", ""), d["new"], d.get("op", "edit"), book=book)
    write_lines(bpath, lines)


@route("/api/add", snapshot=True)
def add(d):
    """add a dialogue or action line after a given line: {image, after} (counted from the [IMG] line), or the old {scene, after}"""
    book = req_book(d)
    bpath = book_file(book)
    lines = read_lines(bpath)
    sid, after = locate(lines, d, "after", book=book)
    add_line(lines, sid, after, d["kind"], d.get("speaker", ""), d["text"], d.get("label", ""), d.get("tone", ""), book=book)
    write_lines(bpath, lines)


@route("/api/moveline", snapshot=True)
def moveline(d):
    """move a dialogue or act line chunk: {image, index} or {id} to {before}, {after}, or {to_image}"""
    book = req_book(d)
    bpath = book_file(book)
    lines = read_lines(bpath)
    source = d.get("source")
    if source is None:
        if d.get("id"):
            source = {"id": str(d["id"])}
        elif d.get("image") and (d.get("index") is not None or d.get("line") is not None):
            source = {"image": d["image"], "index": d.get("index", d.get("line"))}
        elif d.get("scene") and (d.get("index") is not None or d.get("line") is not None):
            source = {"scene": d["scene"], "index": d.get("index", d.get("line"))}
        elif d.get("line") is not None:
            source = d["line"]
        else:
            source = d
    to_img = d.get("to_image") or d.get("to")
    if not to_img and not d.get("before") and not d.get("after") and d.get("image") and source != d:
        to_img = d.get("image")
    move_line(lines, source, before=d.get("before"), after=d.get("after"), to_image=to_img, book=book)
    write_lines(bpath, lines)


@route("/api/speaker")
def speaker(d):
    """create or change a speaker (colour, voice, default tone)"""
    name = clean_name(d["name"])
    color, voice = d.get("color"), d.get("voice")
    if color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(color)):
        raise ValueError("bad color")
    if voice is not None and not re.fullmatch(r"[A-Za-z0-9_.:-]{0,60}", str(voice)):
        raise ValueError("bad voice")
    tone = d.get("tone")
    tone = None if tone is None else clean_tone(tone)
    lines = read_lines(STORY)
    before = next((x["voice"] for x in parse_speakers(lines) if x["name"] == name), None)
    ensure_speaker(lines, name, color, voice, tone)
    if voice and before is not None and voice != before:  # another voice = every line of this speaker must be made again
        mark_stale(lines, speaker=name)
    write_lines(STORY, lines)


@route("/api/ttsmodel")
def ttsmodel(d):
    """set the default model (a scene-level «model:» line in an old story.txt is still read, but no longer written)"""
    model = str(d.get("model", "")).strip()
    if not model or not MODEL_RE.fullmatch(model):
        raise ValueError("bad model")
    lines = read_lines(STORY)
    set_default_model(lines, model)
    mark_stale(lines, speech_scenes(lines, own_model=False))
    write_lines(STORY, lines)


@route("/api/tone")
def tone(d):
    """add ({op: "add", fa, tag}) or remove ({op: "remove", id}) a tone of voices/voice-config.json"""
    import voices
    op = d.get("op")
    if op == "add":
        return dict(ok=True, id=voices.add_tone(str(d.get("fa", "")), str(d.get("tag", "")), d.get("match") if isinstance(d.get("match"), list) else None))
    if op == "remove":
        voices.remove_tone(str(d.get("id", "")))
        return None
    raise ValueError("op must be add or remove")


@route("/api/voicetest")
def voicetest(d):
    """what you heard in audio/_tests/index.html: a voice, a tone, or the model's tag support"""
    import voices
    voices.mark_test(model=str(d.get("model", "")), voice=d.get("voice") or None, tone=d.get("tone") or None,
                     result=str(d.get("result", "")), tags=d.get("tags"))


@route("/api/delete", snapshot=True)
def delete(d):
    """delete one dialogue / action / translation line: {image, index} or the old {scene, index}"""
    book = req_book(d)
    bpath = book_file(book)
    lines = read_lines(bpath)
    sid, idx = locate(lines, d, book=book)
    delete_line(lines, sid, idx, d.get("old", ""), book=book)
    write_lines(bpath, lines)


@route("/api/issue")
def issue(d):
    """add or clear a format-issue note on a line: {image, index} or the old {scene, index}"""
    book = req_book(d)
    bpath = book_file(book)
    lines = read_lines(bpath)
    sid, idx = locate(lines, d, book=book)
    if d.get("clear"):
        clear_issue(lines, sid, idx, book=book)
    else:
        add_issue(lines, sid, idx, d.get("message", ""), book=book)
    write_lines(bpath, lines)


@route("/api/vprompt")
def vprompt(d):
    """save the image-to-video prompt of a picture"""
    id_ = str(d["id"])
    if not re.fullmatch(r"IMG\d{3,4}", id_):
        raise ValueError("bad id")
    lines = read_lines(VPROMPTS) if os.path.exists(VPROMPTS) else [
        "# پرامپت‌های ویدیو (تصویر به ویدیو). هر بلوک با «=== IMG### ===» شروع می‌شه و کامل و مستقل است؛ تصویر همان شناسه، فریم اول ویدیوست.", ""]
    upsert_prompt(lines, id_, str(d.get("old", "")), str(d["new"]))
    write_lines(VPROMPTS, lines)


@route("/api/refs")
def refs(d):
    """attach / detach reference pictures of one shot (edits the top line of its prompt)"""
    id_ = str(d["id"])
    names = [str(n) for n in d["refs"]]
    if not re.fullmatch(r"IMG\d{3,4}", id_) or len(names) > 12 or len(set(names)) != len(names) or not all(re.fullmatch(r"[A-Za-z0-9_]+", n) for n in names):
        raise ValueError("bad id or reference names")
    lines = read_lines(PROMPTS)
    pr = parse_prompts(lines)
    known = {r["name"] for r in scan_refs(pr)} | {n for rec in pr.values() for n in rec["refs"]}  # a reference picture on disk, or one another prompt already uses
    if any(n not in known for n in names):
        raise ValueError("no such reference picture")
    if set_prompt_refs(lines, id_, names):
        write_lines(PROMPTS, lines)
        sl = read_lines(STORY)
        try:
            patch_image(sl, id_, stale=True)  # the picture was made with the old references
            write_lines(STORY, sl)
        except ValueError:
            pass


@route("/api/prompt")
def prompt(d):
    """save the image prompt of a picture or reference"""
    id_ = str(d["id"])
    if not re.fullmatch(r"[A-Za-z0-9_]+", id_):
        raise ValueError("bad id")
    import promptstyle
    lines = read_lines(PROMPTS)
    old, new = str(d["old"]), str(d["new"])
    missing = id_ not in prompt_ranges(lines)
    if missing and not old.strip() and not new.strip():
        return dict(ok=True, prompt="")
    styled = promptstyle.for_save(id_, new)
    upsert_prompt(lines, id_, old, styled)
    changed = promptstyle.content(old) != promptstyle.content(styled)
    os.makedirs(os.path.dirname(PROMPTS), exist_ok=True)
    write_lines(PROMPTS, lines)
    if changed:
        if re.fullmatch(r"IMG\d{3,4}", id_):  # the picture was made from the old prompt
            sl = read_lines(STORY)
            try:
                patch_image(sl, id_, stale=True)
                write_lines(STORY, sl)
            except ValueError:
                pass
        elif BOOK_RULES["refs"]["item_re"].fullmatch(id_) and os.path.exists(REFS_FILE):
            rl = read_lines(REFS_FILE)
            try:
                patch_image(rl, id_, stale=True, book="refs")
                write_lines(REFS_FILE, rl)
            except ValueError:
                pass
    return dict(ok=True, prompt=parse_prompts(lines).get(id_, {}).get("prompt", ""))


@route("/api/tts/estimate")
def tts_estimate_route(d):
    """Calculate character count and estimated cost prior to voice synthesis."""
    import tts
    return tts.estimate(d or {})
import picapi  # registers the picture routes
import inboxapi  # registers the inbox file-manager routes
import imagegenapi  # registers the image-generation routes
import toolsapi  # registers the tools routes
import scenarioapi  # registers the scenario upload route
import projects  # registers the projects routes
import aiapi  # registers the AI services routes
import fxapi  # registers the effects routes (/api/fx/...)
import soundlib  # registers the sound library routes (/api/sound/library ...)

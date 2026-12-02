# -*- coding: utf-8 -*-
"""AI jobs (card 031-B): convert, ask, translate, review, place. Each builds messages, calls aicore.chat and returns a PROPOSAL; run never writes a project file.
A proposal is kept in .kit/ai/proposals/<id>.json (newest 30); aiapi.py applies it."""
import difflib, hashlib, json, os, re, time, uuid
import aicore, aiguard, history, kitcore, media, scenarioapi, story
from kitcore import BOOK_RULES

PATHS = {"story": "scenario/story.txt", "refs": "scenario/reference.txt"}
RULES = "Rules: answer only as the Output section says. Never invent ids or files. Persian for people."
MAX_CTX = 120_000
NO_CHANGE = "تغییری پیشنهاد نشد"
TOO_BIG = "پروژه بزرگ‌تر از آن است که کامل فرستاده شود؛ تغییر پیشنهادی پذیرفته نشد"
NO_REFS = "فایل رفرنس همراه فرستاده نشد؛ تغییر پیشنهادی پذیرفته نشد"
CONVERT_MSG = "توجه: کل سناریوی فعلی (story.txt) با متن تبدیل‌شده جایگزین می‌شود، نه اضافه. پیش‌نمایش را ببین؛ بعد از تأیید با «برگردان» برمی‌گردد."
WHY = {"music": "آهنگ است", "sfx": "افکت صوتی است", "videos": "ویدیو است", "scenario": "متن سناریو است", "keep": "مطمئن نیستم؛ همان‌جا بماند"}
BAD_JSON = "پاسخ هوش مصنوعی خوانا نبود"
FENCE = re.compile(r"```(story|refs)[ \t]*\r?\n(.*?)\r?\n```", re.S)
SAY = re.compile(r"^say:\s*(.*?)\s*\|\s*(.+)$")


def _pdir():
    return os.path.join(kitcore.ROOT, ".kit", "ai", "proposals")


def _cut(t, n=MAX_CTX):
    return t if len(t) <= n else t[:n] + "\n…(بریده شد)"


def clean_context(c):
    c = c if isinstance(c, dict) else {}
    out = {}
    if isinstance(c.get("view"), str):
        out["view"] = c["view"][:20]
    if c.get("book") in ("story", "refs"):
        out["book"] = c["book"]
    if c.get("lang") in ("fa", "en"):
        out["lang"] = c["lang"]
    if isinstance(c.get("scene"), str) and re.fullmatch(r"[\w-]{1,20}", c["scene"]):
        out["scene"] = c["scene"]
    if isinstance(c.get("line"), str):
        out["line"] = c["line"][:500]
    if isinstance(c.get("images"), list):
        out["images"] = [i for i in c["images"] if isinstance(i, str) and re.fullmatch(r"[\w-]{1,40}", i)][:50]
    if isinstance(c.get("tab"), str):
        out["tab"] = c["tab"][:40]
    return out


def _book_text(book):
    b = history.read_bytes(book)
    return (b or b"").decode("utf-8", errors="replace").replace("\r\n", "\n")


def _change(book, after):
    """a change entry for the whole file `book`, or None when `after` equals the current text"""
    cur = history.read_bytes(book) or b""
    before = cur.decode("utf-8", errors="replace").replace("\r\n", "\n")
    tail = before[len(before.rstrip("\n")):] or "\n"  # keep the file's own ending (one newline, or a blank last line)
    after = after.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿").rstrip("\n") + tail
    if after == before and cur:
        return None
    diff = list(difflib.unified_diff(before.split("\n"), after.split("\n"), "before", "after", n=2, lineterm=""))[:400]
    return dict(path=PATHS[book], book=book, before_sha1=hashlib.sha1(cur).hexdigest(), after=after, diff="\n".join(diff))


def _json(text):
    t = FENCE.sub("", text)
    a = t.find("{")
    try:  # the first JSON object; cheap models sometimes add junk after it
        v = json.JSONDecoder().raw_decode(t[a:])[0] if a >= 0 else None
    except ValueError:
        v = None
    if not isinstance(v, dict):
        raise ValueError(BAD_JSON)
    return v


def _proposal(job, r, answer, changes=(), moves=()):
    if not changes and not moves and not answer:
        answer = NO_CHANGE
    return dict(id=uuid.uuid4().hex[:12], job=job, created=time.strftime("%Y-%m-%d %H:%M:%S"), answer_fa=answer, cost_usd=r.get("cost_usd"),
                model=r.get("model"), changes=list(changes), moves=list(moves))


def save(p):
    d = _pdir()
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, p["id"] + ".json")
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(p, fh, ensure_ascii=False)
    kitcore.replace_file(tmp, f)
    _prune(d)


def _prune(d):
    """remove applied / discarded-looking proposals and ones older than 24 h; the newest 30 unapplied ones are never removed"""
    now = time.time()
    fs = sorted((os.path.join(d, x) for x in os.listdir(d) if x.endswith(".json")), key=os.path.getmtime, reverse=True)
    kept = 0
    for f in fs:
        try:
            applied = bool(json.load(open(f, encoding="utf-8")).get("applied"))
        except (OSError, ValueError):
            applied = True
        old = now - os.path.getmtime(f) > 86400
        if not applied and kept < 30:
            kept += 1
            continue
        if applied or old:
            try:
                os.remove(f)
            except OSError:
                pass


def load(pid):
    if not isinstance(pid, str) or not re.fullmatch(r"[0-9a-f]{12}", pid):
        raise ValueError("پیشنهاد پیدا نشد")
    try:
        return json.load(open(os.path.join(_pdir(), pid + ".json"), encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("پیشنهاد پیدا نشد")


def public(p):
    return dict(p, changes=[{k: v for k, v in c.items() if k != "after"} for c in p["changes"]])


def _msgs(job, user):
    return [{"role": "system", "content": aicore.skill(job) + "\n\n" + RULES}, {"role": "user", "content": user}]


def _tokens(n_chars):
    """max_tokens for a reply as long as the input (Persian is token-heavy)"""
    return min(32000, max(4000, 3 * n_chars // 2))


def _story_block(text):
    m = FENCE.search(text)
    if not m and re.search(r"```(story|refs)", text):
        raise ValueError("پاسخ هوش مصنوعی ناقص ماند (خیلی بلند بود)")
    return (m.group(1), m.group(2), FENCE.sub("", text).strip()) if m else (None, None, text.strip())


def _check_story(body):
    if not scenarioapi.is_kit_story(body.split("\n")):
        raise ValueError("خروجی هوش مصنوعی قالب سناریو ندارد")


def convert(d):
    text, f = d.get("text"), d.get("inbox_file")
    if not (isinstance(text, str) and text.strip()):
        if not isinstance(f, str) or os.path.splitext(f)[1].lower() not in (".txt", ".md"):
            raise ValueError("فقط فایل txt یا md پذیرفته می‌شود")
        p = aiguard.safe_path("inbox/" + f.replace("\\", "/").lstrip("/"))
        if not os.path.isfile(p) or os.path.getsize(p) > 400_000:
            raise ValueError("فایل پیدا نشد یا بزرگ‌تر از ۴۰۰ کیلوبایت است")
        text = open(p, encoding="utf-8", errors="replace").read()
    if len(text.encode("utf-8")) > 400_000:
        raise ValueError("متن بزرگ‌تر از ۴۰۰ کیلوبایت است")
    r = aicore.chat("convert", _msgs("convert", "Raw scenario:\n" + text), max_tokens=_tokens(len(text)))
    kind, body, _ = _story_block(r["text"])
    if kind != "story":
        raise ValueError("خروجی هوش مصنوعی قالب سناریو ندارد")
    _check_story(body)
    ch = _change("story", body)
    return _proposal("convert", r, CONVERT_MSG if ch else NO_CHANGE, [ch] if ch else [])


def _scene_index():
    """one line per scene with its picture ids, so a cheap model does not have to count them itself"""
    out, cur = [], None
    for l in _book_text("story").split("\n"):
        m = re.match(r"\s*===\s*(scene-\d+)\s*\|\s*([^|=]*)", l)
        if m:
            cur = [m.group(1), m.group(2).strip(), []]
            out.append(cur)
        elif cur:
            cur[2] += re.findall(r"^\s*\[(IMG\d{3,4})\]", l)
    return "\n".join("%s | %s | %d: %s" % (i, t, len(p), " ".join(p)) for i, t, p in out)[:8000]


def _ask_build(d):
    ctx = clean_context(d.get("context"))
    q = d.get("question")
    if not isinstance(q, str) or not q.strip():
        raise ValueError("سؤال خالی است")
    parts = ["Question:\n" + q.strip()[:4000], "Context:\n" + json.dumps(ctx, ensure_ascii=False), "Scenes (id | title | pictures), counted by the kit:\n" + _scene_index(), "story.txt:\n" + _book_text("story")]
    if ctx.get("book") == "refs":
        parts.append("reference.txt:\n" + _book_text("refs"))
    full = "\n\n".join(parts)
    return ctx, _msgs("ask", _cut(full)), len(full) > MAX_CTX


def ask_messages(d):
    return _ask_build(d)[1]


def ask(d):
    ctx, msgs, cut = _ask_build(d)
    r = aicore.chat("ask", msgs, max_tokens=_tokens(len(msgs[1]["content"])))
    kind, body, answer = _story_block(r["text"])
    changes = []
    if kind and cut:
        return _proposal("ask", r, (answer + "\n" + TOO_BIG).strip())
    if kind == "refs" and ctx.get("book") != "refs":
        return _proposal("ask", r, (answer + "\n" + NO_REFS).strip())
    if kind == "story":
        _check_story(body)
    elif kind == "refs":
        hr = BOOK_RULES["refs"]["header_re"]
        if not any(hr.match(l.strip()) for l in body.split("\n")):
            raise ValueError("خروجی هوش مصنوعی قالب رفرنس ندارد")
    if kind:
        ch = _change("story" if kind == "story" else "refs", body)
        changes = [ch] if ch else []
        if not ch:
            answer = (answer + "\n" + NO_CHANGE).strip()
    return _proposal("ask", r, answer, changes)


def _en_slot(lines, i):
    """(index of the en: line under say line i or None, index after the say line's id: line)"""
    j, ins, en = i + 1, i + 1, None
    while j < len(lines):
        k = kitcore.KEYLINE.match(lines[j].strip())
        if not k or k.group(1) not in kitcore.SAY_KEYS:
            break
        if k.group(1) == "en" and en is None:
            en = j
        if k.group(1) == "id" and j == i + 1:
            ins = j + 1
        j += 1
    return en, ins


def _has_en(lines, i):
    en = _en_slot(lines, i)[0]
    return en is not None and bool(lines[en].split(":", 1)[1].strip())


def translate(d):
    lines = kitcore.read_lines(kitcore.book_path("story"))
    s, e = 0, len(lines)
    if d.get("scene"):
        s, e = story.scene_span(lines, str(d["scene"]))
    only = d.get("only_missing", True) is not False
    sent = {}
    for i in range(s, e):
        m = SAY.match(lines[i].strip())
        if m and not lines[i].lstrip().startswith("#") and not (only and _has_en(lines, i)):
            sent[i + 1] = m.group(2)
    if not sent:
        return _proposal("translate", {}, "خط بدون ترجمه‌ای پیدا نشد")
    new, r, ns = {}, {}, list(sent)
    rt = _book_text("refs").strip()
    refs_note = ("Characters and references (reference.txt; use it for each character's gender, name and role, e.g. he/she):\n" + _cut(rt, 12000) + "\n\n") if rt else ""
    for a in range(0, len(ns), 60):
        part = ns[a:a + 60]
        user = refs_note + "Translate these lines:\n" + "\n".join("%d: %s" % (n, sent[n]) for n in part)
        r1 = aicore.chat("translate", _msgs("translate", user), json_mode=True)
        costs = [x for x in (r.get("cost_usd"), r1.get("cost_usd")) if x is not None]
        r = dict(r1, cost_usd=sum(costs) if costs else None)
        got = _json(r1["text"]).get("lines")
        for it in got if isinstance(got, list) else []:
            n = it.get("n") if isinstance(it, dict) else None
            if isinstance(n, int) and not isinstance(n, bool) and n in part and isinstance(it.get("en"), str) and it["en"].strip():
                new[n] = " ".join(it["en"].split())
    for n in sorted(new, reverse=True):
        i = n - 1
        en, ins = _en_slot(lines, i)
        if en is not None:
            lines[en] = "en: " + new[n]
        else:
            lines.insert(ins, "en: " + new[n])
    ch = _change("story", "\n".join(lines)) if new else None
    return _proposal("translate", r, "ترجمهٔ %d خط آماده شد." % len(new) if ch else NO_CHANGE, [ch] if ch else [])


def _proj_rel(res):
    """project-relative path of a media.resolve result (its src may be absolute or a «/images/...» URL)"""
    root = os.path.realpath(kitcore.ROOT)
    p = res.get("path")
    if isinstance(p, str) and os.path.isabs(p):
        rp = os.path.relpath(os.path.realpath(p), root).replace("\\", "/")
        if not rp.startswith(".."):
            return rp
    src = str(res.get("src") or "").replace("\\", "/")
    if os.path.isabs(src) and os.path.realpath(src).startswith(root + os.sep):
        return os.path.relpath(os.path.realpath(src), root).replace("\\", "/")
    return src.split("?")[0].lstrip("/")


def review(d):
    iid = d.get("id")
    if not isinstance(iid, str) or not re.fullmatch(r"IMG\d{3,4}", iid):
        raise ValueError("شناسهٔ تصویر درست نیست")
    res = media.resolve("image", iid, book="story")
    if not res:
        raise ValueError("این تصویر هنوز فایل ندارد")
    pr = story.parse_prompts().get(iid, {}).get("prompt", "")
    r = aicore.chat("review", _msgs("review", "Picture %s. Prompt:\n%s" % (iid, _cut(pr, 8000))), image_paths=[_proj_rel(res)], json_mode=True)
    v = _json(r["text"])
    issues = [str(x) for x in v.get("issues") or [] if isinstance(x, (str, int))][:10] if isinstance(v.get("issues"), list) else []
    verdict = "درست است" if v.get("verdict") == "ok" else "نیاز به اصلاح دارد"
    ans = verdict + "\n" + str(v.get("notes_fa") or "") + ("\n" + "\n".join("- " + x for x in issues) if issues else "")
    return _proposal("review", r, ans.strip())


def file_kind(name):
    ext = os.path.splitext(name)[1].lower()
    return next((k for k, e in media.INBOX_KINDS if ext in e), "other")


def move_fits(name, to):
    """True when sending inbox file `name` to `to` is allowed by its type"""
    k = file_kind(name)
    if to == "keep":
        return True
    if to == "scenario":
        return os.path.splitext(name)[1].lower() in (".txt", ".md")
    return (to in ("music", "sfx") and k == "audio") or (to == "videos" and k == "video") or (isinstance(to, str) and to.startswith("image:") and k == "image")


def place(d):
    inbox = media.scan_inbox()
    lines = kitcore.read_lines(kitcore.book_path("story"))
    ids = [m.group(1) for m in (BOOK_RULES["story"]["marker_re"].match(l.strip()) for l in lines) if m]
    have = {k for k, v in media.scan_images().items() if v["versions"]}
    scenes = [(m.group(1), m.group(2)) for m in (kitcore.HEADER.match(l.strip()) for l in lines) if m]
    user = json.dumps(dict(inbox=[{k: f[k] for k in ("name", "size", "kind")} for f in inbox], pictures_without_file=[i for i in ids if i not in have],
                           picture_ids=ids, scenes=[dict(id=a, title=b) for a, b in scenes]), ensure_ascii=False)
    r = aicore.chat("place", _msgs("place", _cut(user)), json_mode=True)
    names = {f["name"] for f in inbox}
    out, seen = [], set()
    for m in _json(r["text"]).get("moves") or []:
        if not isinstance(m, dict) or m.get("file") not in names or m["file"] in seen:
            continue
        to = m.get("to")
        if not (to in ("music", "sfx", "videos", "scenario", "keep") or (isinstance(to, str) and to.startswith("image:") and to[6:] in ids)):
            continue
        seen.add(m["file"])
        why = " ".join(str(m.get("why_fa") or "").split())[:200]
        if not move_fits(m["file"], to):
            to, why = "keep", "نوع فایل با این مقصد نمی‌خواند؛ در inbox ماند"
        out.append(dict(file=m["file"], to=to, why_fa=why or (WHY["keep"] if to == "keep" else ("نسخهٔ تازهٔ %s است" % to[6:] if to.startswith("image:") else WHY[to]))))
    out += [dict(file=f["name"], to="keep", why_fa="هوش مصنوعی برای این فایل پیشنهادی نداد؛ در inbox ماند") for f in inbox if f["name"] not in seen]
    n_move = sum(1 for m in out if m["to"] != "keep")
    return _proposal("place", r, "%d فایل برای جابه‌جایی پیشنهاد شد." % n_move if n_move else NO_CHANGE, [], out)


HANDLERS = {"convert": convert, "ask": ask, "translate": translate, "review": review, "place": place}


def run(d):
    d = d or {}
    job = d.get("job")
    if job in ("voice", "image"):
        raise ValueError("این کار از دکمه‌های صدا و تصویر انجام می‌شود")
    if job not in HANDLERS:
        raise ValueError("کار ناشناخته است")
    p = HANDLERS[job](d)
    save(p)
    return p

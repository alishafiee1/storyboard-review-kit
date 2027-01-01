# -*- coding: utf-8 -*-
"""scene.json: one small data file per shot (scenario/fx/IMG###.scene.json) that says which effects the shot has. It is data, never code.
Schema v1: {"v":1,"shot","request_hash","style","speed","effects":[{"id","effect","type","params","start","end"}],"transition_out":{"effect","dur"}|null}
story.txt is never touched: the Persian «fx:» line stays the user's edit request, and request_hash remembers which text the effects were made for."""
import hashlib, json, os, re

from . import base

SHOT_RE = re.compile(r"^IMG\d{3,}$")
FX_DIR = os.path.join("scenario", "fx")
KEY_ORDER = ("v", "shot", "request_hash", "style", "speed", "hold_s", "effects", "sfx", "transition_in", "transition_out", "shot_dur", "dur_from", "voice_timing")
EFFECT_KEYS = ("id", "effect", "type", "params", "start", "end")
SFX_KEYS = ("file", "at", "gain_db", "loop", "manual", "fade_in", "fade_out", "lane", "mute")  # one row of the optional per-shot "sfx" list


class SceneError(ValueError):
    """A scene that is not valid. .field names the part (for example effects[1].params.count); str(e) is «field: plain message»."""

    def __init__(self, field, message):
        super().__init__("%s: %s" % (field, message))
        self.field = field


def check_shot(shot):
    if not isinstance(shot, str) or not SHOT_RE.match(shot):
        raise SceneError("shot", "شناسهٔ نما باید مثل IMG001 باشد / the shot id must look like IMG001")
    return shot


def scene_path(root, shot):
    return os.path.join(root, FX_DIR, check_shot(shot) + ".scene.json")


def request_hash(fx_text):
    return hashlib.sha1((fx_text or "").strip().encode("utf-8")).hexdigest()


def empty_scene(shot, fx_text=""):
    return {"v": 1, "shot": check_shot(shot), "request_hash": request_hash(fx_text) if (fx_text or "").strip() else "", "style": "", "speed": 1.0, "hold_s": 0, "effects": [], "transition_in": None, "transition_out": None}


def canonical(scene):
    """The scene with its keys in the fixed order (params sorted): what is written to disk and hashed."""
    out = {}
    fill = {"request_hash": "", "style": "", "speed": 1.0, "hold_s": 0, "v": 1}
    for k in KEY_ORDER:
        if k == "effects":
            out[k] = [{ek: (dict(sorted(e.get("params", {}).items())) if ek == "params" else e.get(ek, 0.0 if ek == "start" else None)) for ek in EFFECT_KEYS} for e in scene.get("effects", [])]
        elif k == "sfx":
            if scene.get("sfx") is not None:  # absent stays absent (old scenes are written as before); an empty list is kept
                out[k] = [{sk: r[sk] for sk in SFX_KEYS if sk in r} for r in scene["sfx"]]
        elif k in ("shot_dur", "dur_from", "voice_timing"):
            if scene.get(k) is not None:
                out[k] = scene[k]
        elif k in ("transition_in", "transition_out"):
            t = scene.get(k)
            out[k] = "none" if (k == "transition_in" and t == "none") else None if not t else {kk: t[kk] for kk in ("effect", "dur", "params") if kk in t}
            if out[k] and "params" in out[k]:
                out[k]["params"] = dict(sorted(out[k]["params"].items()))
        else:
            out[k] = scene.get(k, fill.get(k))
    return out


def canonical_hash(scene):
    """sha1 of the canonical form: the same for any key order, different when any value changes."""
    return hashlib.sha1(json.dumps(canonical(scene), sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def is_stale(scene, fx_text):
    """True when the shot's «fx:» request text changed after the effects were set (a scene without a request hash is never stale)."""
    h = (scene or {}).get("request_hash") or ""
    return bool(h) and h != request_hash(fx_text)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validate(scene, catalog):
    """Raise SceneError (naming the field) when the scene is wrong. `catalog` = {effect id: entry} (fx.catalog.by_id())."""
    if not isinstance(scene, dict):
        raise SceneError("scene", "must be an object")
    if scene.get("v") != 1:
        raise SceneError("v", "must be 1")
    check_shot(scene.get("shot"))
    if not isinstance(scene.get("request_hash", ""), str):
        raise SceneError("request_hash", "must be text")
    if not isinstance(scene.get("style", ""), str):
        raise SceneError("style", "must be text")
    sp = scene.get("speed", 1.0)
    if not _num(sp) or not 0.1 <= sp <= 8:
        raise SceneError("speed", "must be a number between 0.1 and 8")
    hold = scene.get("hold_s", 0)
    if hold != "auto" and (not _num(hold) or not 0 <= hold <= 8):
        raise SceneError("hold_s", "must be a number between 0 and 8, or \"auto\" / مکث باید بین ۰ و ۸ ثانیه یا auto باشد")
    effs = scene.get("effects")
    if not isinstance(effs, list):
        raise SceneError("effects", "must be a list")
    seen = set()
    for i, e in enumerate(effs):
        w = "effects[%d]" % i
        if not isinstance(e, dict):
            raise SceneError(w, "must be an object")
        if not isinstance(e.get("id"), str) or not e["id"] or e["id"] in seen:
            raise SceneError(w + ".id", "must be a unique non-empty text")
        seen.add(e["id"])
        c = catalog.get(e.get("effect"))
        if c is None:
            raise SceneError(w + ".effect", "unknown effect %r / افکت ناشناخته" % (e.get("effect"),))
        if c["category"] == "transition":
            raise SceneError(w + ".effect", "a transition belongs in transition_out")
        if e.get("type") != c["type"]:
            raise SceneError(w + ".type", "must be %s for %s" % (c["type"], c["id"]))
        params = e.get("params", {})
        if not isinstance(params, dict):
            raise SceneError(w + ".params", "must be an object")
        for name, v in params.items():
            if name not in c["params"]:
                raise SceneError("%s.params.%s" % (w, name), "unknown parameter of %s" % c["id"])
            bad = base.check_param(name, c["params"][name], v)
            if bad:
                raise SceneError("%s.params.%s" % (w, name), bad)
        if e["effect"] == "kenburns":
            room = (max(params.get("zoom_from", 1.0), params.get("zoom_to", 1.12)) - 1.0) / 2
            for ax in ("pan_x", "pan_y"):
                if abs(params.get(ax, 0.0)) > room + 1e-9:
                    raise SceneError("%s.params.%s" % (w, ax), "جابه‌جایی بیشتر از حد مجاز است (حداکثر %.3f با این زوم)؛ لبهٔ سیاه می‌آید / pan too large for this zoom" % room)
        st, en = e.get("start", 0.0), e.get("end")
        if not _num(st) or st < 0:
            raise SceneError(w + ".start", "must be a number, 0 or more")
        if en is not None and (not _num(en) or en <= st):
            raise SceneError(w + ".end", "must be empty or later than start")
    sfx = scene.get("sfx")
    if sfx is not None:
        if not isinstance(sfx, list):
            raise SceneError("sfx", "must be a list")
        for i, r in enumerate(sfx):
            w = "sfx[%d]" % i
            if not isinstance(r, dict):
                raise SceneError(w, "must be an object")
            for k in r:
                if k not in SFX_KEYS:
                    raise SceneError("%s.%s" % (w, k), "unknown key / کلید ناشناخته")
            if not isinstance(r.get("file"), str) or not r["file"].strip():
                raise SceneError(w + ".file", "must be a non-empty file name / نام فایل صدا خالی است")
            if not _num(r.get("at")) or r["at"] < 0:
                raise SceneError(w + ".at", "must be a number, 0 or more (seconds inside the shot) / ثانیه باید صفر یا بیشتر باشد")
            if "gain_db" in r and not _num(r["gain_db"]):
                raise SceneError(w + ".gain_db", "must be a number")
            for bk in ("loop", "manual"):
                if bk in r and not isinstance(r[bk], bool):
                    raise SceneError("%s.%s" % (w, bk), "must be true or false")
            for fk in ("fade_in", "fade_out"):
                if fk in r and (not _num(r[fk]) or not 0 <= r[fk] <= 10):
                    raise SceneError("%s.%s" % (w, fk), "fade must be between 0 and 10 seconds")
            if "lane" in r and r["lane"] not in (1, 2):
                raise SceneError(w + ".lane", "lane must be 1 or 2")
            if "mute" in r and not isinstance(r["mute"], bool):
                raise SceneError(w + ".mute", "must be true or false")
    for key in ("transition_in", "transition_out"):
        t = scene.get(key)
        if t is None or (key == "transition_in" and t == "none"):
            continue
        c = catalog.get(t.get("effect")) if isinstance(t, dict) else None
        if c is None or c["category"] != "transition":
            raise SceneError(key + ".effect", "must be a transition effect")
        if not _num(t.get("dur")) or not 0.1 <= t["dur"] <= 3:
            raise SceneError(key + ".dur", "must be between 0.1 and 3 seconds")
        for name, v in (t.get("params") or {}).items():
            if name not in c["params"] or base.check_param(name, c["params"][name], v):
                raise SceneError("%s.params.%s" % (key, name), "not valid for %s" % c["id"])
    if "shot_dur" in scene and scene["shot_dur"] is not None:
        if not _num(scene["shot_dur"]) or not 0.2 <= scene["shot_dur"] <= 600:
            raise SceneError("shot_dur", "مدت تصویر باید بین ۰٫۲ و ۶۰۰ ثانیه باشد / shot duration must be between 0.2 and 600 seconds")
    if "dur_from" in scene and scene["dur_from"] is not None:
        if not isinstance(scene["dur_from"], str) or not scene["dur_from"].strip() or len(scene["dur_from"]) > 120:
            raise SceneError("dur_from", "منبع طول تصویر درست نیست / duration source is not valid")
    vt = scene.get("voice_timing")
    if vt is not None:
        if not isinstance(vt, dict):
            raise SceneError("voice_timing", "must be an object")
        for lang, row in vt.items():
            if lang not in ("fa", "en") or not isinstance(row, dict):
                raise SceneError("voice_timing", "must have fa or en objects")
            for k, v in row.items():
                if k not in ("at", "gain_db", "fade_in", "fade_out", "mute"):
                    raise SceneError("voice_timing.%s.%s" % (lang, k), "unknown key")
                if k == "mute":
                    if not isinstance(v, bool):
                        raise SceneError("voice_timing.%s.mute" % lang, "must be true or false")
                elif not _num(v):
                    raise SceneError("voice_timing.%s.%s" % (lang, k), "must be a number")
            if _num(row.get("at", 0)) and row.get("at", 0) < 0:
                raise SceneError("voice_timing.%s.at" % lang, "must be 0 or more")
    return scene


def cut_transition(prev_scene, cur_scene):
    """The transition on the cut between two shots: the later shot's transition_in, else the earlier shot's old transition_out, else None."""
    t = (cur_scene or {}).get("transition_in")
    if t == "none":
        return None
    if t:
        return t
    return (prev_scene or {}).get("transition_out") or None


def text_of(scene):
    return json.dumps(canonical(scene), ensure_ascii=False, indent=2) + "\n"


def write_atomic(path, text):
    """Temp file next to the target, then replace: a failure leaves the old file exactly as it was."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def save(root, scene, catalog):
    """Validate, then write scenario/fx/<shot>.scene.json (canonical order, indent 2, UTF-8, LF, trailing newline). Returns the path."""
    validate(scene, catalog)
    path = scene_path(root, scene["shot"])
    write_atomic(path, text_of(scene))
    return path


def load(root, shot):
    """The saved scene, or None when the shot has none. A damaged file raises SceneError (never a traceback in the page)."""
    path = scene_path(root, shot)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        raise SceneError("file", "فایل %s خراب است / the scene file is damaged" % os.path.basename(path))


# ----------------------------------------------------------------------------- project style
def project_path(root):
    return os.path.join(root, FX_DIR, "_project.json")


def get_style(root):
    try:
        with open(project_path(root), encoding="utf-8") as f:
            s = json.load(f).get("style", "")
        return s if isinstance(s, str) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def set_style(root, style, known):
    """Save the project style id (empty = none); `known` = the ids that exist."""
    if style and style not in known:
        raise SceneError("style", "سبک ناشناخته است / unknown style")
    write_atomic(project_path(root), json.dumps({"v": 1, "style": style}, ensure_ascii=False, indent=2) + "\n")
    return style


# ----------------------------------------------------------------------------- hold_s: the pause after the last text of a shot
READ_PER_CHAR, READ_MIN = 0.08, 1.5  # seconds of reading time per letter, and the least reading time


def _texts(e):
    """[(seconds after the effect starts, text)] of the labels a text effect shows, in order (callout / numbered: one by one, `stagger` apart; title: at once)."""
    p = e.get("params", {})
    if e.get("effect") == "title":
        return [(0.0, (p.get("text") or "") + (p.get("subtitle") or ""))]
    if e.get("effect") in ("callout", "numbered"):
        step = p.get("stagger", 0.6 if e["effect"] == "callout" else 0.35)
        return [(i * step, it.get("text", "")) for i, it in enumerate(p.get("items") or [])]
    return []


def last_text_end(scene):
    """When the reading of the last text of the shot ends: its start + max(1.5 s, 0.08 s per letter). 0 when the shot has no text."""
    end = 0.0
    for e in scene.get("effects", []):
        for at, text in _texts(e):
            if text:
                end = max(end, (e.get("start") or 0.0) + at + max(READ_MIN, READ_PER_CHAR * len(text)))
    return end


def hold_for(scene, dur):
    """Seconds to add to a shot of length `dur`: hold_s as a number, or for "auto" what is missing until the last text could be read."""
    h = (scene or {}).get("hold_s", 0)
    if h == "auto":
        return max(0.0, last_text_end(scene) - dur)
    return float(h) if _num(h) and 0 <= h <= 8 else 0.0

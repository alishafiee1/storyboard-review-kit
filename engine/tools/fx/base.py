# -*- coding: utf-8 -*-
"""Shared types and helpers of the effects library: META validation, parameter defaults, easing, the particle loop length."""
import copy, math, re

CATEGORIES = ("light_color", "motion", "particles", "transition", "texture", "text")
TYPES = ("baked", "live")
PARAM_TYPES = ("float", "int", "choice", "bool", "text", "position", "items")
BACKENDS = ("pillow_numpy", "opencv")
KINDS = {"render": "baked", "layer_rgba": "particle", "keyframes": "motion", "blend": "transition"}
LOOP = 8.0                 # seconds: particle loops repeat seamlessly
TAU = 2 * math.pi
ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
MOTION_PARAMS = ("scale", "rotation", "center_x", "center_y")


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_in(x):
    return clamp(x) ** 3


def ease_out(x):
    return 1 - (1 - clamp(x)) ** 3


def kind_of(mod):
    """'baked' | 'particle' | 'motion' | 'transition' from the function the effect file defines (exactly one)."""
    found = [k for fn, k in KINDS.items() if callable(getattr(mod, fn, None))]
    if len(found) != 1:
        raise ValueError("%s: define exactly one of render / layer_rgba / keyframes / blend (found %s)" % (getattr(mod, "__name__", "?"), found))
    return found[0]


def validate_meta(meta, mod=None):
    """Raise ValueError (naming the field) when an effect's META is incomplete or inconsistent."""
    if not isinstance(meta, dict):
        raise ValueError("META: must be a dict")
    for k in ("id", "category", "type", "title_fa", "title_en", "params", "backend", "fallback", "sample"):
        if k not in meta:
            raise ValueError("META.%s: missing" % k)
    if not isinstance(meta["id"], str) or not ID_RE.match(meta["id"]):
        raise ValueError("META.id: bad id %r" % (meta["id"],))
    if meta["category"] not in CATEGORIES:
        raise ValueError("META.category: %r is not one of %s" % (meta["category"], CATEGORIES))
    if meta["type"] not in TYPES:
        raise ValueError("META.type: must be baked or live")
    if meta["backend"] not in BACKENDS:
        raise ValueError("META.backend: must be pillow_numpy or opencv")
    if not isinstance(meta["fallback"], bool):
        raise ValueError("META.fallback: must be a bool")
    if meta["backend"] == "opencv" and not meta["fallback"]:
        raise ValueError("META.fallback: an opencv effect needs a numpy fallback")
    if not meta["title_fa"] or not meta["title_en"]:
        raise ValueError("META.title: both titles are needed")
    if not isinstance(meta["sample"], dict):
        raise ValueError("META.sample: must be a dict")
    for name, p in meta["params"].items():
        w = "META.params.%s" % name
        if not isinstance(p, dict) or p.get("type") not in PARAM_TYPES:
            raise ValueError("%s.type: must be one of %s" % (w, PARAM_TYPES))
        if "default" not in p or not p.get("label_fa"):
            raise ValueError("%s: default and label_fa are needed" % w)
        if p["type"] in ("float", "int"):
            if "min" not in p or "max" not in p or not p["min"] <= p["default"] <= p["max"]:
                raise ValueError("%s: default must lie inside min..max" % w)
        elif p["type"] == "choice":
            if not p.get("choices") or p["default"] not in p["choices"]:
                raise ValueError("%s: choice needs choices and a default among them" % w)
        elif p["type"] == "bool":
            if not isinstance(p["default"], bool):
                raise ValueError("%s.default: must be a bool" % w)
        else:  # text / position / items: the default must pass the parameter's own check
            bad = check_param(name, p, p["default"])
            if bad:
                raise ValueError("%s.default: %s" % (w, bad))
    for k in meta["sample"]:
        if k not in meta["params"]:
            raise ValueError("META.sample.%s: not a parameter" % k)
    if mod is not None:
        kind = kind_of(mod)
        if (meta["type"] == "baked") != (kind == "baked"):
            raise ValueError("META.type: %s effects must be %s" % (kind, "baked" if kind == "baked" else "live"))


def defaults(meta):
    return {k: copy.deepcopy(p["default"]) for k, p in meta["params"].items()}


def fill(meta, params):
    """The parameters with every missing one set to its default (unknown keys are kept out)."""
    out = defaults(meta)
    for k, v in (params or {}).items():
        if k in out:
            out[k] = v
    return out


def check_param(name, spec, value):
    """None when the value fits the parameter, else a plain message."""
    t = spec["type"]
    if t in ("text", "position", "items"):
        return _check_rich(t, spec, value)
    if t == "bool":
        return None if isinstance(value, bool) else "must be true or false"
    if t == "choice":
        return None if value in spec["choices"] else "must be one of %s" % ", ".join(spec["choices"])
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (t == "int" and not float(value).is_integer()):
        return "must be a number" if t == "float" else "must be a whole number"
    if not spec["min"] <= value <= spec["max"]:
        return "must be between %s and %s" % (spec["min"], spec["max"])
    return None


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_rich(t, spec, value):
    """text / position / items parameters (the text effects: callout, numbered, title)."""
    from . import positions
    if t == "text":
        if not isinstance(value, str):
            return "must be text"
        return None if len(value) <= spec.get("max_len", 120) else "must be at most %d characters" % spec.get("max_len", 120)
    if t == "position":
        return positions.check(value)
    if not isinstance(value, list):
        return "must be a list"
    if len(value) > spec.get("max_items", 8):
        return "حداکثر %d مورد مجاز است / at most %d items" % ((spec.get("max_items", 8),) * 2)
    for i, it in enumerate(value):
        w = "items[%d]" % i
        if not isinstance(it, dict):
            return "%s: must be an object {text, x, y}" % w
        bad = sorted(set(it) - {"text", "x", "y", "at"})
        if bad:
            return "%s.%s: unknown field (allowed: text, x, y, at)" % (w, bad[0])
        txt = it.get("text")
        if not isinstance(txt, str) or not txt.strip() or len(txt) > spec.get("max_len", 80):
            return "%s.text: needs a label of 1..%d characters" % (w, spec.get("max_len", 80))
        for k in ("x", "y"):
            if not _is_num(it.get(k)) or not 0 <= it[k] <= 1:
                return "%s.%s: must be a number between 0 and 1" % (w, k)
        if "at" in it and positions.check(it["at"]):
            return "%s.at: %s" % (w, positions.check(it["at"]))
    return None


def p_text(label, default="", max_len=120):
    return {"type": "text", "default": default, "max_len": max_len, "label_fa": label}


def p_position(label, default):
    return {"type": "position", "default": default, "label_fa": label}


def p_items(label, default, max_items=8, max_len=80):
    return {"type": "items", "default": default, "max_items": max_items, "max_len": max_len, "label_fa": label}


def rng(np, seed, tag=""):
    """Deterministic generator: a pure function of (seed, tag)."""
    return np.random.default_rng(int(seed) * 131 + sum(map(ord, tag)))


def p_float(label, default, lo, hi):
    return {"type": "float", "min": lo, "max": hi, "default": default, "label_fa": label}


def p_int(label, default, lo, hi):
    return {"type": "int", "min": lo, "max": hi, "default": default, "label_fa": label}


def p_choice(label, default, choices):
    return {"type": "choice", "choices": list(choices), "default": default, "label_fa": label}

# -*- coding: utf-8 -*-
"""Finds every eff_<id>.py next to this file (no list to maintain: a new effect is a new file)."""
import importlib, os, re

from . import base

_HERE = os.path.dirname(os.path.abspath(__file__))
_CACHE = {}


def files():
    return sorted(f for f in os.listdir(_HERE) if re.fullmatch(r"eff_[a-z0-9_]+\.py", f))


def load(refresh=False):
    """{effect id: module}. A broken effect file raises with its name (the tests catch it; the page never imports a half-written effect silently)."""
    if _CACHE and not refresh:
        return _CACHE
    out = {}
    for f in files():
        mod = importlib.import_module("%s.%s" % (__package__, f[:-3]))
        base.validate_meta(mod.META, mod)
        if mod.META["id"] in out:
            raise ValueError("%s: duplicate effect id %s" % (f, mod.META["id"]))
        out[mod.META["id"]] = mod
    _CACHE.clear()
    _CACHE.update(out)
    return _CACHE


def get(effect_id):
    mod = load().get(effect_id)
    if mod is None:
        raise KeyError(effect_id)
    return mod


def meta_all():
    return [m.META for m in load().values()]


def kind(effect_id):
    return base.kind_of(get(effect_id))

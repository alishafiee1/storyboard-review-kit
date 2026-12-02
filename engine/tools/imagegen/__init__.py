# -*- coding: utf-8 -*-
"""Pluggable image providers behind «ساخت تصویر».
Adding Gemini = one file tools/imagegen/gemini.py with a Provider subclass (name='gemini', label='Gemini', key_env='GEMINI_API_KEY',
start(root, items) / status()) + one line in the registry below (and its name in ENGINE.txt). The keys panel, the default-provider
choice and settings.save {key, service} pick it up from key_env by themselves."""
import os
from .base import Provider, env_key
from .flow import FlowProvider
from .mock import MockProvider
from .openrouter import OpenRouterProvider

PROVIDERS = {p.name: p() for p in (FlowProvider, OpenRouterProvider)}
if os.environ.get("STORYBOARD_IMAGEGEN_MOCK") == "1":
    PROVIDERS["mock"] = MockProvider()


def get(name):
    if name not in PROVIDERS:
        raise ValueError("سرویس تصویر ناشناخته است: %s" % name)
    return PROVIDERS[name]


def list():  # noqa: A001
    import kitcore
    out = []
    for p in PROVIDERS.values():
        ok, note = p.ready(kitcore.ROOT)
        out.append({"name": p.name, "label": p.label, "key_env": p.key_env, "ready": bool(ok), "note": note})
    return out


def key_envs():
    return {p.name: p.key_env for p in PROVIDERS.values() if p.key_env}

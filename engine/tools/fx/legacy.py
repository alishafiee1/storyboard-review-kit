# -*- coding: utf-8 -*-
"""Read-only bridge from the mimo scenario/fx-layers.json to scene.json: the old effect kinds and the camera spec become the new effect ids.
Nothing is written and the old file is never deleted (the page shows the result read-only, with a «convert to scene.json» button)."""
import json, os

from . import base

LAYERS = os.path.join("scenario", "fx-layers.json")


def _rng2(v, default):
    return tuple(v) if isinstance(v, (list, tuple)) and len(v) == 2 else default


def _kind_params(sp):
    """(new effect id, params dict) of one old effect spec, or None for an unknown kind. Values are clamped by the caller."""
    k = sp.get("kind")
    common = {"opacity": sp.get("opacity", 1.0)}
    if "seed" in sp:
        common["seed"] = sp["seed"]
    if k == "leaves_blow":
        y0, y1 = _rng2(sp.get("y"), (0.25, 0.8))
        return "leaves_fall", dict(common, mode="blow", count=sp.get("count", 5), y0=y0, y1=y1, direction="right" if sp.get("dir", 1) >= 0 else "left")
    if k == "leaves_fall":
        x0, x1 = _rng2(sp.get("x"), (0.4, 0.95))
        y0, y1 = _rng2(sp.get("y0"), (0.1, 0.25))
        return "leaves_fall", dict(common, mode="fall", count=sp.get("count", 5), x0=x0, x1=x1, y0=y0, y1=y1, y_end=sp.get("y_end", 0.85))
    if k == "fire_sparks":
        return "fire_sparks", dict(common, count=sp.get("count", 14), x=sp.get("x", 0.5), y=sp.get("y", 0.4), rise=sp.get("rise", 0.22), glow=sp.get("glow", 0.22), glow_r=sp.get("glow_r", 0.09))
    if k in ("stars_twinkle", "shimmer"):
        x0, y0, x1, y1 = sp.get("region", [0.05, 0.02, 0.95, 0.25] if k == "stars_twinkle" else [0.2, 0.18, 0.8, 0.3])
        return "shimmer", dict(common, style="stars" if k == "stars_twinkle" else "shimmer", count=sp.get("count", 9 if k == "stars_twinkle" else 12), x0=x0, y0=y0, x1=x1, y1=y1)
    if k in ("lamp_flicker", "glow_pulse"):
        r, g, b = (list(sp.get("color", (255, 224, 150))) + [0, 0, 0])[:3]
        mode = "flicker" if k == "lamp_flicker" and sp.get("mode", "flicker") == "flicker" else "pulse"
        return "glow_pulse", dict(opacity=common["opacity"], x=sp.get("x", 0.5), y=sp.get("y", 0.4), r=sp.get("r", 0.11), alpha=sp.get("alpha", 0.5), mode=mode,
                                  cycles=sp.get("cycles", 1), power=sp.get("power", 1.7), red=r, green=g, blue=b)
    if k == "bubbles_up":
        x0, x1 = _rng2(sp.get("x"), (0.3, 0.75))
        return "bubbles_up", dict(common, count=sp.get("count", 14), x0=x0, x1=x1, y_start=sp.get("y_start", 0.9), y_end=sp.get("y_end", 0.45))
    if k in ("smoke_puffs", "steam"):
        smoke = k == "smoke_puffs"
        return "smoke", dict(common, style="smoke" if smoke else "steam", x=sp.get("x", 0.5), y=sp.get("y", 0.6), count=sp.get("count", 6 if smoke else 5),
                             rise=sp.get("rise", 0.18 if smoke else 0.12), drift=sp.get("drift", -0.05 if smoke else 0.01))
    if k == "papers_fly":
        return "papers_fly", dict(common, count=sp.get("count", 7), x=sp.get("x", 0.5), y=sp.get("y", 0.5))
    if k == "wind_streaks":
        return "wind_streaks", dict(common, count=sp.get("count", 4), x=sp.get("x", 0.27), y=sp.get("y", 0.3), direction="right" if sp.get("dir", 1) >= 0 else "left")
    return None


def _cam_effects(cam):
    """The old camera spec ({"zoom":[a,b],"mode","focus","tilt","shake","punch_end"}) as (effect id, params) pairs."""
    out = []
    if "zoom" in cam or "punch_end" in cam or "focus" in cam or cam.get("mode") in ("in", "out", "in_out"):
        z0, z1 = cam["zoom"] if "zoom" in cam else ((1.0, 1.3) if cam.get("mode") in ("in_out", "out") else (1.0, 1.06))
        if "punch_end" in cam:
            z0, z1 = 1.0, cam["punch_end"]
        if cam.get("mode") == "out":
            z0, z1 = z1, z0
        p = {"zoom_from": z0, "zoom_to": z1, "ease": "in" if "punch_end" in cam else ("smooth" if cam.get("mode") in ("in_out", "out") else "linear")}
        if "focus" in cam:  # the focus point stays put while zooming: the centre moves the other way
            fx_, fy_ = cam["focus"]
            p["pan_x"], p["pan_y"] = (0.5 - fx_) * (z1 - 1), (0.5 - fy_) * (z1 - 1)
        out.append(("kenburns", p))
    if cam.get("tilt"):
        out.append(("rotate_drift", {"angle": abs(cam["tilt"])}))
    if cam.get("shake") is not None:
        out.append(("shake", {"delay": cam["shake"]}))
    return out


def _clamp(spec, params):
    out = {}
    for k, v in params.items():
        s = spec.get(k)
        if s is None:
            continue
        if s["type"] in ("float", "int") and isinstance(v, (int, float)) and not isinstance(v, bool):
            v = min(s["max"], max(s["min"], v))
            v = int(round(v)) if s["type"] == "int" else float(v)
        elif s["type"] == "choice" and v not in s["choices"]:
            v = s["default"]
        out[k] = v
    return out


def convert(root, shot, catalog):
    """The scene of `shot` made from fx-layers.json, or None when the file or the shot is not there."""
    path = os.path.join(root, LAYERS)
    try:
        with open(path, encoding="utf-8") as f:
            entry = json.load(f).get(shot)
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(entry, dict) or not (entry.get("fx") or entry.get("cam")):
        return None
    pairs = _cam_effects(entry.get("cam") or {}) + [x for x in (_kind_params(sp) for sp in entry.get("fx", []) if isinstance(sp, dict)) if x]
    effects = []
    for i, (eid, params) in enumerate(pairs):
        c = catalog[eid]
        effects.append({"id": "e%d" % (i + 1), "effect": eid, "type": c["type"], "params": _clamp(c["params"], params), "start": 0.0, "end": None})
    return {"v": 1, "shot": shot, "request_hash": "", "style": "", "speed": 1.0, "effects": effects, "transition_out": None}

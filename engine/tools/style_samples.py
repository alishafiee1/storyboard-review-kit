"""Make a 10-second silent sample video for every active edit style.

    python engine/tools/style_samples.py [--style id]

Output: engine/fx/styles/samples/<id>.mp4 and the key "sample" in engine/fx/styles/<id>.json.
"""
import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
STYLES = os.path.join(ROOT, "engine", "fx", "styles")
FIX = os.path.join(HERE, "tests", "fixture")
SIZE, FPS, SHOTS, TOTAL, TR_DUR = (640, 360), 20, 3, 10.0, 0.6


def pictures():
    imgs = [os.path.join(FIX, "still-cave.png")]
    imgs += sorted(glob.glob(os.path.join(FIX, "mimo-sample", "images", "scenes", "*.jpg")))
    return (imgs * SHOTS)[:SHOTS]


def plan_sample(style):
    """Three shots (~3.33 s each) that use the style's defaults and default transition. No rendering."""
    dur = round(TOTAL / SHOTS, 3)
    tr = style.get("transition_default")
    shots = []
    for i, path in enumerate(pictures()):
        effects = [dict(id="s%d" % (n + 1), effect=d["effect"], type=None, params=dict(d.get("params", {})), start=0.0, end=None)
                   for n, d in enumerate(style.get("defaults", []))]
        scene = dict(v=1, shot="IMG%03d" % (i + 1), style=style["id"], speed=1.0, effects=effects,
                     transition_out=dict(effect=tr, dur=TR_DUR, params={}) if tr and i < SHOTS - 1 else None)
        shots.append(dict(path=path, dur=dur, scene=scene))
    return dict(size=SIZE, fps=FPS, shots=shots)


def _frames(plan, ffmpeg):
    from fx import compose, registry
    from fx.base import fill
    size, fps = plan["size"], plan["fps"]
    rs = [compose.ShotRenderer(s["scene"], "image", s["path"], s["dur"], size, fps, ffmpeg) for s in plan["shots"]]
    n = round(plan["shots"][0]["dur"] * fps)
    h = round(TR_DUR * fps / 2)
    try:
        for k, r in enumerate(rs):
            tr = plan["shots"][k]["scene"]["transition_out"]
            for i in range(n):
                if tr and i >= n - h:
                    mod = registry.get(tr["effect"])
                    p = (i - (n - h)) / (2.0 * h)
                    yield mod.blend(r.frame(i / fps), rs[k + 1].frame((i - n) / fps + 0.0), p, fill(mod.META, tr.get("params")))
                elif k > 0 and plan["shots"][k - 1]["scene"]["transition_out"] and i < h:
                    prev = plan["shots"][k - 1]["scene"]["transition_out"]
                    mod = registry.get(prev["effect"])
                    p = (h + i) / (2.0 * h)
                    yield mod.blend(rs[k - 1].frame((n + i) / fps), r.frame(i / fps), p, fill(mod.META, prev.get("params")))
                else:
                    yield r.frame(i / fps)
    finally:
        for r in rs:
            r.close()


def build(style_id):
    from fx import compile as fxc
    path = os.path.join(STYLES, style_id + ".json")
    with open(path, encoding="utf-8") as f:
        style = json.load(f)
    ffmpeg = fxc.find_ffmpeg()
    if not ffmpeg:
        raise SystemExit("ffmpeg not found")
    out_dir = os.path.join(STYLES, "samples")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, style_id + ".mp4")
    plan = plan_sample(style)
    fxc.encode(_frames(plan, ffmpeg), plan["size"], plan["fps"], out, ffmpeg)
    style["sample"] = "samples/%s.mp4" % style_id
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(style, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return out


def active_ids():
    ids = []
    for p in sorted(glob.glob(os.path.join(STYLES, "*.json"))):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("status") == "active":
            ids.append(d["id"])
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--style")
    a = ap.parse_args()
    for sid in ([a.style] if a.style else active_ids()):
        print(sid, "->", build(sid), flush=True)


if __name__ == "__main__":
    main()

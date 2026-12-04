# -*- coding: utf-8 -*-
"""What the effects code needs to know about the project: the project root, the shots in story order (with their «fx:» text, picture, clip, length) and the scene of each.
The root is read from kitcore at call time (the tests point it at a temp folder). Nothing here writes a file."""
import glob, os

import kitcore
from . import scene as sc

CLIP_DIR = os.path.join("videos", "clips")


def root():
    return kitcore.ROOT


def story_shots(project_root=None):
    """[{id, fx, scene, off}] of every picture in story.txt (also the ones set aside), in story order."""
    import story
    r = project_root or root()
    path = os.path.join(r, "scenario", "story.txt")
    if not os.path.isfile(path):
        return []
    out = []
    for s in story.story_scenes(kitcore.read_lines(path)):
        for b in s["blocks"]:
            for im in b["images"]:
                out.append(dict(id=im["id"], fx=im.get("fx", ""), scene=s["id"], off=bool(im.get("off") or s.get("off"))))
    return out


def shot_info(shot, project_root=None):
    """The story entry of a shot, or ValueError (plain message) when the story has no such picture."""
    sc.check_shot(shot)
    for s in story_shots(project_root):
        if s["id"] == shot:
            return s
    raise ValueError("نمای %s در سناریو پیدا نشد / shot %s is not in the story" % (shot, shot))


def video_for_shot(shot, project_root=None):
    """The newest video of this shot in videos/clips (IMG008.mp4 or IMG008_anything.mp4), or None. The still image stays the shot's picture."""
    r = project_root or root()
    best = None
    for f in glob.glob(os.path.join(r, CLIP_DIR, "*")):
        stem, ext = os.path.splitext(os.path.basename(f))
        if ext.lower() in kitcore.VID_EXT and (stem == shot or stem.startswith(shot + "_")):
            if best is None or os.path.getmtime(f) > os.path.getmtime(best):
                best = f
    return best


def timeline(lang="fa", project_root=None):
    """premiere_export.timeline(): [{id, image, start, dur, fx, ...}] of the shots that are in the film, each with a «video» key (clip path or None)."""
    import premiere_export
    out = []
    for e in premiere_export.timeline(lang):
        out.append(dict(e, video=video_for_shot(e["id"], project_root)))
    return out


def scene_for(shot, fx_text="", cat=None, project_root=None):
    """(scene, source): the saved scene.json ('file'), else the old fx-layers.json converted in memory ('legacy'), else an empty one ('empty')."""
    from . import catalog
    r = project_root or root()
    cat = cat or catalog.by_id()
    s = sc.load(r, shot)
    if s is not None:
        return s, "file"
    s = sc.legacy_to_scene(r, shot, cat)
    if s is not None:
        return s, "legacy"
    return sc.empty_scene(shot, fx_text), "empty"


def input_of(entry):
    """('video', path) when the shot has a clip, else ('image', path); None when it has neither."""
    if entry.get("video"):
        return "video", entry["video"]
    if entry.get("image"):
        return "image", entry["image"]
    return None

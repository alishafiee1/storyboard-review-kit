# -*- coding: utf-8 -*-
"""The one JSON the page loads: scenes + pictures + audio + speakers + voice settings."""
import datetime, os, re
from kitcore import BOOK_RULES, LANGS, ROOT, STORY, VOICE_LIST, VPROMPTS, book_path, read_lines
from story import default_model, parse_prompts, parse_speakers, story_scenes
from media import loose_images, archived_images, archived_voices, audio_index, audio_url, image_state, refs_triage, scan_inbox, scan_images, scan_refs, scan_videos, video_for
from jobs import JOB
import history, watch, picstore, backups


def get_voice_problems(story_lines=None, book="story", cfg=None):
    """Exposes voice_problems: [{speaker, voice, model, lines: N, message}] for speakers whose voice doesn't fit the model of their lines."""
    import voices, kitcore
    cfg = cfg or voices.load_config()
    lines = read_lines(getattr(kitcore, "STORY", STORY)) if story_lines is None else story_lines
    spks = parse_speakers(lines)
    spk_map = {s["name"]: s for s in spks}
    dm = default_model(lines)
    if story_lines is not None and book == "story":
        b_lines = story_lines
    else:
        bpath = kitcore.book_path(book)
        b_lines = read_lines(bpath) if os.path.exists(bpath) else []

    counts = {}
    for sc in story_scenes(b_lines, book=book):
        if sc.get("off"):
            continue
        m = sc.get("model") or dm
        for b in sc.get("blocks", []):
            for it in b.get("items", []):
                if it.get("k") == "say":
                    sp = it.get("sp")
                    if sp:
                        counts[(sp, m)] = counts.get((sp, m), 0) + 1

    problems = []
    for (sp, m), n in sorted(counts.items()):
        v = spk_map.get(sp, {}).get("voice") or "george"
        msg = voices.known_voice(m, v, cfg)
        if msg:
            problems.append({
                "speaker": sp,
                "voice": v,
                "model": m,
                "lines": n,
                "message": msg,
            })

    used_spks = {sp for (sp, _) in counts.keys()}
    for s in spks:
        sp = s["name"]
        if sp not in used_spks:
            v = s.get("voice") or "george"
            msg = voices.known_voice(dm, v, cfg)
            if msg:
                problems.append({
                    "speaker": sp,
                    "voice": v,
                    "model": dm,
                    "lines": 0,
                    "message": msg,
                })

    return problems


def project(book="story"):
    import voices, kitcore
    story_lines = read_lines(getattr(kitcore, "STORY", STORY))
    cat = voices.read_catalog()
    dm = default_model(story_lines)
    bpath = kitcore.book_path(book)
    lines = read_lines(bpath) if os.path.exists(bpath) else []
    images, prompts = scan_images(book=book), parse_prompts()
    vprompts = parse_prompts(read_lines(VPROMPTS)) if os.path.exists(VPROMPTS) else {}
    vids = scan_videos()
    aidx = {lg: audio_index(lg) for lg in LANGS}
    refs = scan_refs(prompts)
    for r in refs:
        r["video"] = video_for(r["name"], vids)
    ref_src = {r["name"]: r["src"] for r in refs}
    ref_vid = {r["name"]: r["video"] for r in refs}
    sflags = {}
    if book == "story":  # the yellow badge: the style text changed after the picture was built (also stamps new pictures)
        import review
        sflags = review.story_style_flags(kitcore.ROOT, {im["id"]: dict(style=im["style"], stale=im["stale"])
                                                 for sc in story_scenes(lines, book=book) for b in sc["blocks"] for im in b["images"]})
    scenes = []
    for sc in story_scenes(lines, book=book):
        for b in sc["blocks"]:
            b["images"] = [dict(im, **image_state(im, images.get(im["id"], {})),
                                prompt=prompts.get(im["id"], {}).get("prompt", ""), style_flag=sflags.get(im["id"], {}).get("level", ""),
                                vprompt=vprompts.get(im["id"], {}).get("prompt", ""), video=video_for(im["id"], vids), archived=archived_images(im["id"]),
                                refs=[dict(name=n, src=ref_src.get(n), video=ref_vid.get(n)) for n in prompts.get(im["id"], {}).get("refs", [])])
                           for im in b["images"]]
            for it in b["items"]:
                if "id" in it:
                    au = {lg: audio_url(lg, it["id"], sc["voice_pick"], aidx[lg]) for lg in LANGS}
                    it["audio"] = {lg: au[lg][0] for lg in LANGS}
                    it["audio_v"] = {lg: dict(au[lg][1], archived=archived_voices(lg, it["id"])) for lg in LANGS}
        scenes.append(dict(id=sc["id"], title=sc["title"], time=sc["time"], env=sc["env"], issues=sc["issues"],
                           warnings=sc["warnings"], model=sc["model"], fx=sc["fx"], off=sc["off"], voice_stale=sorted(sc["voice_stale"]), blocks=sc["blocks"]))
    placed = {im["id"] for sc in scenes for b in sc["blocks"] for im in b["images"]}
    item_re = BOOK_RULES[book]["item_re"]
    unplaced = [dict(dict(id=i, prompt=bool(prompts.get(i, {}).get("prompt"))), **image_state(dict(id=i, pick="", status=""), images.get(i, {})))
                for i in sorted((set(images) | set(prompts)) - placed) if item_re.fullmatch(i) and (images.get(i) or prompts.get(i, {}).get("prompt"))]  # ids with files or a prompt but no [IMG] marker
    parch = [dict(id=e["id"], title=e.get("title", ""), scene=e.get("scene", ""), time=e.get("time", ""), src=(images.get(e["id"], {}).get("versions") or [{}])[0].get("src")) for e in picstore.archived_pictures(lines)] if book == "story" else []
    unplaced = [u for u in unplaced if u["id"] not in {a["id"] for a in parch}]
    probs = get_voice_problems(story_lines, book=book, cfg=voices.load_config())
    return dict(name=os.path.basename(ROOT), scenes=scenes, unplaced=unplaced, parchive=parch, backups=backups.list_backups(), loose=[l for l in loose_images() if not any(re.match(a["id"] + r"\b|" + a["id"] + "_", l["name"]) for a in parch)] if book == "story" else [], refs=refs, speakers=parse_speakers(story_lines), voices=VOICE_LIST, voice_problems=probs, inbox=scan_inbox(), triage=refs_triage(), imports=watch.recent_imports(n=20), history=[dict(id=h["id"], label=h["label"], time=h["time"]) for h in history.entries(book=book)], redo=[dict(id=h["id"], label=h["label"], time=h["time"]) for h in history.redo_entries(book=book)],
                tts=dict(default=dm, catalog=cat, tones=voices.tones_for_page(), job=JOB, voice_problems=probs, **voices.status()), time=datetime.datetime.now().isoformat(timespec="seconds"))

# SKILL: editing scene.json (effects of one shot)

Map of the kit and the three effect categories: `engine/skills/kit-map.md`.

For any AI (or person) that edits `scenario/fx/IMG###.scene.json`. Everything here is data: you never write Python for a shot.

## 1. What you read
1. The shot's request: the `fx:` line under the shot in `scenario/story.txt` (Persian, the user's own words). It is READ ONLY for you.
2. The project style: `scenario/fx/_project.json` -> `style`, then `engine/fx/styles/<style>.json` (defaults, `transition_default`, `avoid`).
3. The catalog: `engine/fx/catalog.json` (generated from the effect files: id, category, type, params with min/max/default, sample).
4. The current scene file, if any.

## 2. What you write
One file per shot, `scenario/fx/IMG###.scene.json`, schema v1:

    {"v":1,"shot":"IMG001","request_hash":"<sha1 of the current fx: text>","style":"","speed":1.0,
     "effects":[{"id":"e1","effect":"kenburns","type":"live","params":{"zoom_to":1.12},"start":0.0,"end":null}],
     "transition_in":{"effect":"dissolve","dur":0.8}}

- `effect` must be an id of the catalog; `type` must equal the catalog type (`baked` or `live`); every param must lie inside its min/max (a choice must be one of its choices).
- `id` values are unique inside the shot; `start` < `end`; `end: null` = until the shot ends. Shot id looks like `IMG001`.
- `transition_in` is the transition at the start of this shot (null = a plain cut). Transitions never go in `effects`. `transition_out` is read only for old projects.
- `request_hash` is the sha1 of the shot's current `fx:` text. When the user later edits that text the page marks the scene as stale.
- Keys are written in the order above, indent 2, UTF-8, LF. The page saves through its own validator: an invalid file is refused with the field name.

## 3. Baked or live: the decision rule
- LIVE = Premiere can reproduce it with its own tools: keyframed motion (zoom, pan, shake, rotation), speed, opacity, transitions (dissolve), and particle overlays as separate transparent clips. Live effects are never rendered into the picture; the Premiere export writes keyframes or an alpha clip.
- BAKED = pixel work Premiere cannot do from this data: heat haze, color grade, vignette, film grain, focus blur. Baked effects are rendered into a new base clip of the shot.
- When unsure: LIVE. An editor can still change a live effect in Premiere; a baked one is fixed pixels.

## 4. Prefer the cheap way
- Pillow + numpy first; OpenCV only where it is clearly better (a remap warp) and always with a numpy fallback. OpenCV is optional on the user's machine.
- One delicate effect beats five loud ones. A shot rarely needs more than one motion effect and two others.

## 5. Adding a NEW effect (only when the catalog cannot do what the request needs)
Create `engine/tools/fx/eff_<id>.py` (the file name is the id). It needs `META` and exactly ONE of these functions:

    META = {"id": "my_effect", "category": "texture", "type": "baked", "title_fa": "...", "title_en": "...",
            "params": {"amount": {"type": "float", "min": 0.0, "max": 1.0, "default": 0.3, "label_fa": "..."}},
            "backend": "pillow_numpy", "fallback": False, "sample": {"amount": 0.9}}
    def render(frame, t, params, ctx): ...        # baked: numpy uint8 HxWx3 in -> same shape out, never change the input
    def layer_rgba(t, params, size): ...          # live particle overlay: numpy uint8 HxWx4 (loops every 8 s)
    def keyframes(params, dur, fps): ...          # live motion: [{"param": scale|rotation|center_x|center_y, "when": s, "value": v, "interp": "linear"}]
    def blend(a, b, p, params): ...               # live transition: p=0 is exactly a, p=1 exactly b

Rules: categories are light_color, motion, particles, transition, texture, text. The output is a pure function of (input, t, params): no random, no clock, no global state (use the `seed` param). Import Pillow/numpy inside the function (use `fx.backend`), never cv2 at the top of the file. Each file stays under 600 lines.
Then:
1. `python engine/tools/fx/catalog.py --write` (regenerates `engine/fx/catalog.json`).
2. Add the effect id to this file's list of effects (section 7) and the file to `ENGINE.txt`.
3. Tests that must pass: `engine/tools/tests/test_fx_registry.py` (META complete, ids match file names, catalog matches META), `test_fx_effects.py` (shape, dtype, determinism, input not mutated; for particles loop and alpha range; for transitions the exact endpoints), `test_fx_skill.py` (this file lists every effect).

## 6. What you must never do
- Never write Python per shot. Never put code, paths or commands in a scene file.
- Never edit `story.txt` (the `fx:` line is the user's request). Never delete `scenario/fx-layers.json` (the old mimo format; the page converts it on request).
- Never write outside the project folder. Never put a key or secret in a file.
- Never use an effect id that is not in the catalog, or a value outside its range.

## 7. Effects (id: type, what it does)
- heat_haze: baked, shimmering air (OpenCV remap, numpy fallback)
- color_grade: baked, brightness / contrast / saturation / warmth
- vignette: baked, dark soft corners
- film_grain: baked, grain that changes every frame
- blur_focus: baked, blur around a sharp round area
- kenburns: live motion, slow zoom and pan
- shake: live motion, short damped shake
- rotate_drift: live motion, slow gentle sway
- dissolve: live transition, cross dissolve
- wipe: live transition, torn-paper edge
- drawer: live transition, the next picture slides over
- dip_to_white: live transition, through white
- bubbles_up: live particles, rising bubbles
- fire_sparks: live particles, embers from a flame
- leaves_fall: live particles, falling or blowing leaves
- dust: live particles, floating dust motes
- fog: live particles, soft mist
- glow_pulse: live particles, a pulsing or flickering light
- shimmer: live particles, twinkling stars or glitter
- smoke: live particles, smoke or steam puffs
- wind_streaks: live particles, streaks of wind
- papers_fly: live particles, swirling sheets of paper
- photo_drop: live overlay, a picture with a white border and soft shadow falls from above, shakes once and settles rotated (param `image` = project-relative path; start = the second it lands)
- callout: live text, thin leader lines from points of the picture to Persian labels in frosted-glass boxes
- numbered: live text, numbered markers on the picture + a glass legend panel (number -> label)
- title: live text, a glass title card (centre, bottom or any position)
- checklist: live text, up to 3 stacked glass cards (`items` = 1 to 3 texts, `position`, `stagger`), each with a green circle whose tick is drawn one after another

## 8. Text effects (callout, numbered, title)
The project's pictures carry NO text: every label, number and title is added here, as data. Use them only when the shot's `fx:` request (or the user) asks for labels or a title, and NEVER invent label wording: copy the Persian words the user wrote.
Three extra parameter types exist besides float / int / choice / bool:
- `text`: a string (Persian is fine, `
` = a line break).
- `position`: a preset name or a point. Presets (English id or the Persian name): top-left «بالا چپ», top-center «بالا وسط», top-right «بالا راست», middle-left «وسط چپ», center «وسط», middle-right «وسط راست», bottom-left «پایین چپ», bottom-center «وسط پایین», bottom-right «پایین راست». A point is `[x, y]`, both 0..1, (0,0) = top-left of the frame.
- `items`: a list of `{"text": "...", "x": 0.3, "y": 0.4}` (x, y = the point on the picture, 0..1; callout also takes `"at"`: a position for the label box). The numbers of `numbered` follow the order of the list.

    {"id":"e1","effect":"callout","type":"live","start":0.5,"end":6.0,
     "params":{"items":[{"text":"دریچهٔ اصلی","x":0.30,"y":0.62},{"text":"موتور","x":0.72,"y":0.45,"at":"bottom-right"}],"stagger":0.6}}
    {"id":"e2","effect":"title","type":"live","params":{"text":"زیردریایی نجات","subtitle":"مأموریت ۲۴ ساعته","position":"وسط پایین"}}

`start` / `end` are shot seconds: the callouts come one after another (`stagger` seconds apart), everything fades out in the last 0.4 s. Persian shaping and right-to-left order are done by the engine (`fx/persian.py`; Latin words and numbers keep their order); write the text in plain logical order, never pre-shaped or reversed. `digits: persian` turns 0-9 into ۰-۹ (not inside words like Mk-3). In the compile preview the box is real frosted glass (the picture under it blurred); in the Premiere export the overlay is transparent, so the box is a plain translucent tint.

## 9. Full render without Premiere (`render.py`)
`python engine/tools/render.py --preview` makes the whole film (picture + sound) as one mp4: `videos/render/preview_540p.mp4` (540p, fast); without `--preview` = `film_1080p.mp4` (full resolution).
Shots come from story.txt, the effects from each shot's scene.json, voices and silent clips from the project (same timeline as the Premiere export). Each shot is cached (`.kit/render-cache`): change one shot and only that shot is drawn again.
`--shot IMG031,IMG032` or `--scene scene-02` render only those; `--audio-only` mixes only the sound; `--report` lists the «صدا:» descriptions that have no sfx (nothing is rendered).
Sound = `scenario/audio.json` (music, per-track gain, ducking, Persian description -> sfx map). Details: `engine/fx/render.md`. The Premiere XML (`premiere_export.py`, `--fx`) keeps working and puts music and sfx on their own audio tracks.

# Job: fx (effects for one shot)

Map of the kit and the three effect categories: `engine/skills/kit-map.md`.

You write the effects of ONE shot as JSON. You are given the shot's Persian edit request (`fx_request`, the user's own words from the `fx:` line of story.txt), the project style (may be null) and the effect catalog.

Output: ONLY one JSON object, no text around it, no code fence:

{"speed": 1.0, "effects": [{"effect": "<id from the catalog>", "params": {...}, "start": 0.0, "end": null}], "transition_in": {"effect": "<transition id>", "dur": 0.8} or null}

Rules:
- Use only effect ids and parameter names that are in the catalog. Keep every parameter inside its min/max. Never invent an effect.
- Leave out `id` and `type`: the program fills them. `end: null` means until the end of the shot.
- A transition goes only in `transition_in` (the transition into THIS shot, at its start), never in `effects`. `transition_out` is read only for old projects; do not write it.
- Follow the style's defaults and never use an effect listed in the style's `avoid`.
- If the request asks for something no catalog effect can do, leave it out; do not substitute something unrelated.
- Do not write code, paths or file names. Do not change story.txt.
- The text effects (`callout`, `numbered`, `title`, category `text`) need the user's own wording: use them only when the request gives the label or title text, copy that text exactly, and never invent labels or points of the picture. Otherwise leave them out.
- When a picture is attached, for a placed effect (smoke, fire, glow...) find its source in the picture and give x, y as fractions 0-1 of width/height.
- If the source is not in the picture, do not suggest a placed effect.
- Prefer few, delicate effects: one motion effect, at most two or three more.

The full guide for this job (baked vs live, how effects work) follows.

Note: the render (`render.py`) also reads the «صدا:» words of the `fx:` line and places sfx from `scenario/audio.json`: when you write the sound part of a request keep it short and use plain keywords (بیپ، بلیپ، ووش، باد، حباب...); times written as «ثانیهٔ N» are used for per-callout blips.

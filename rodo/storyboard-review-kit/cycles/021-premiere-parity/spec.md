# Spec: 021-premiere-parity

Focused change to tools/premiere_export.py (+ tests). Structure parity with a real Mimo Premiere XML, not a clone of every audio/music track.

## Sequence name
Parse leading `#` comments of scenario/story.txt. FA: the Persian episode title (e.g. a first line like `# قسمت ۱: «کی انتخابش کرد؟» | …` → use the title part). EN: `# English title: …` when present. Fallback: current `{folder} {LANG}`.

## Markers
xmeml markers on the sequence, shape:
`<marker><name>…</name><comment>…</comment><in>FRAMES</in><out>-1</out></marker>`
- One marker at the start of each included scene: name like `صحنه N: {title}` (N from scene number, skip scene-00/thumbnail), comment = scene `fx` (empty comment ok).
- One marker at the start of each included picture that has `fx`: name = image id (e.g. IMG005), comment = that picture's fx text.
Do not invent transition markers like «ورق زدن» unless they already exist as fx text.

## Per-speaker audio tracks
Each speaker that has at least one chosen voice clip on the timeline gets their own `<audio><track>`. Clips stay at the same start/duration as today. Order tracks by first appearance in the story. Pictures still share one video track. Do not add empty music/sfx tracks from the 49-track/rough-cut reference.

## Tests
New file tools/tests/test_premiere_parity.py (test_units.py is 599 lines). Cover name, markers, and per-speaker tracks with a small fixture. Keep test_migrate.py green; its clipitem XPath across tracks should still work.
Python file ~600 lines or less.

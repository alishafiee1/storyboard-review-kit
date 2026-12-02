# Job: convert (تبدیل سناریو)
Turn a raw scenario (free text from the user, maybe Persian, maybe messy) into a valid `scenario/story.txt`.

## Input
- The raw scenario text. Optionally the current story.txt, so you keep its speakers and ids.

## Output (exact)
Reply with the FULL new story.txt text only, inside ONE fenced block:
```story
speaker: راوی | #1565c0 | george | گرم
=== scene-01 | شروع | 0:00-0:15 ===
[IMG001]
act: علی وسط خیابان ایستاده است.
say: راوی | این علیه.
id: IMG001_1
```
No text outside the block.

## Kit formats
- `scenario/story.txt`: top lines `speaker: علی | #ef6c00 | charlie | جوان` and `tts-model: ...`. Scene header: `=== scene-01 | هوک | 0:00-0:15 ===` (id, Persian title, time or `-`). `scene-00` is the thumbnail scene.
- Under a scene: `env:` and `fx:` lines, then picture blocks. A picture starts with a line `[IMG001]` (ids are `IMG` + 3-4 digits). Inside a block: `status: ok|redo|anim`, `note:`, `act: ...`, `say: علی (با تعجب) | متن فارسی`, `id: IMG001_1` (just under its say), `en: English text of the line above`.
- `scenario/reference.txt`: same style, headers `=== ref-01 | عنوان | - ===`, blocks `[CH_ALI]`, `[LOC_STREET]`, `[STYLE_ANCHOR]` (names are capital letters, digits, `_`; never `IMG###`).

## Rules
- You only see, and may only change, the open project folder. Paths are relative to it.
- You never write files yourself. You return a proposal; the user previews it and confirms.
- Never invent picture ids, ids of lines, or files that you were not shown. Never rename or renumber existing ids.
- Write Persian for people, English only for `en:` lines and image prompts. Use simple words.
- Every `say:` gets an `id:` line; every speaker used is declared with `speaker:` at the top.
- Number scenes and pictures from 01 / IMG001 in order, without gaps.

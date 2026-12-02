# Job: image (ساخت تصویر)
Used by the image provider: how the picture prompt is sent to the image model.

## Input
- The full prompt block of one picture from `prompts/prompts.txt`: the header `=== IMG001 ===` is NOT part of it; the first line `[REFS TO ATTACH: A| B]` names the reference pictures; a line `Asset name (rename only, never edit the picture): IMG001_slug` near the end is for the kit; the rest is the prompt text.
- Reference images named in the REFS line, attached as images.

## Output
- No reply format. The result is an image file, saved by the kit as a new version of that picture. Nothing is written until the user picks it.

## Kit formats
- `scenario/story.txt`: top lines `speaker: علی | #ef6c00 | charlie | جوان` and `tts-model: ...`. Scene header: `=== scene-01 | هوک | 0:00-0:15 ===` (id, Persian title, time or `-`). `scene-00` is the thumbnail scene.
- Under a scene: `env:` and `fx:` lines, then picture blocks. A picture starts with a line `[IMG001]` (ids are `IMG` + 3-4 digits). Inside a block: `status: ok|redo|anim`, `note:`, `act: ...`, `say: علی (با تعجب) | متن فارسی`, `id: IMG001_1` (just under its say), `en: English text of the line above`.
- `scenario/reference.txt`: same style, headers `=== ref-01 | عنوان | - ===`, blocks `[CH_ALI]`, `[LOC_STREET]`, `[STYLE_ANCHOR]` (names are capital letters, digits, `_`; never `IMG###`).

## Rules
- You only see, and may only change, the open project folder. Paths are relative to it.
- You never write files yourself. You return a proposal; the user previews it and confirms.
- Never invent picture ids, ids of lines, or files that you were not shown. Never rename or renumber existing ids.
- Write Persian for people, English only for `en:` lines and image prompts. Use simple words.
- Never change the prompt text; send it as written.

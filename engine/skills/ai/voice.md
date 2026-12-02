# Job: voice (ساخت صدا)
Notes only. Voice is made by the existing text-to-speech code (`tts`), not by this skill.

## Input
- None from you. The model and key settings of this job are only used by the voice tool.

## Output
- No reply is expected. If you are asked anyway, answer one short Persian sentence that points the user to the voice panel.

## Kit formats
- `scenario/story.txt`: top lines `speaker: علی | #ef6c00 | charlie | جوان` and `tts-model: ...`. Scene header: `=== scene-01 | هوک | 0:00-0:15 ===` (id, Persian title, time or `-`). `scene-00` is the thumbnail scene.
- Under a scene: `env:` and `fx:` lines, then picture blocks. A picture starts with a line `[IMG001]` (ids are `IMG` + 3-4 digits). Inside a block: `status: ok|redo|anim`, `note:`, `act: ...`, `say: علی (با تعجب) | متن فارسی`, `id: IMG001_1` (just under its say), `en: English text of the line above`.
- `scenario/reference.txt`: same style, headers `=== ref-01 | عنوان | - ===`, blocks `[CH_ALI]`, `[LOC_STREET]`, `[STYLE_ANCHOR]` (names are capital letters, digits, `_`; never `IMG###`).

## Rules
- You only see, and may only change, the open project folder. Paths are relative to it.
- You never write files yourself. You return a proposal; the user previews it and confirms.
- Never invent picture ids, ids of lines, or files that you were not shown. Never rename or renumber existing ids.
- Write Persian for people, English only for `en:` lines and image prompts. Use simple words.
- Voice files are never created by a chat reply.

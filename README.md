# Storyboard Review Kit

**A free, single-page storyboard and review tool for AI-made videos and animations.** Keep your scenario, picture prompts, generated images and narration in plain text files, review everything on one page, edit it in the browser, and generate voice-over per speaker. No database, no build step, no account: just Python and a browser.

[فارسی](README.fa.md) · [Website](https://alishafiee1.github.io/storyboard-review-kit/) · [Workflow](WORKFLOW.md) · [Changelog](rodo/storyboard-review-kit/CHANGELOG.md) · License: MIT

## The workflow in one look
The kit tidies the whole path of an AI video, and your AI coding assistant (such as Claude Code) learns from the guide inside the project how to work with it:

**script → picture prompts → pictures in Flow → review → voices → subtitles and editor hand-over**

1. Give your script to the AI to tidy and enrich.
2. Make an empty folder, tell the AI to create the kit there and rewrite the script in the kit's format.
3. Read and edit the story on the review page; feed the prompts to Flow; the pictures file themselves.
4. Stop on the best version, flag problems, and build the voices.

The full guide, with a ready-made prompt for the AI, is in [WORKFLOW.md](WORKFLOW.md).

## What it does
- **One scrolling review page** (`review.html`): every picture is a "page" of a long list (picture on one side, its dialogue on the other). Scroll through the story, or use the ‹ › buttons and the ← → keys. A gallery of all pictures lets you drag to reorder. On phones it is one picture per screen with a bottom action bar.
- **Everything about a picture sits under it**: flag, note and edit advice, image prompt, video prompt.
- **Plain-text project**: `scenario/story.txt` and `prompts/prompts.txt` are the only sources of truth. Edit them in the page or in any editor; git-friendly.
- **Picture-based model**: a scene is only a marker line; every picture (`[IMG045]`) owns its dialogue lines (`IMG045-1`, `IMG045-2`, ...). Move pictures or scene markers and no file is renamed.
- **Bilingual lines** (Persian + English, right-to-left friendly), coloured speakers, a tone per line.
- **Voice-over**: choose a text-to-speech model and voice per speaker and per line (ElevenLabs, Gemini, Qwen, ... through one [OpenRouter](https://openrouter.ai) key); several takes per line, you keep the one you stop on; only changed lines are rebuilt.
- **Versions**: several pictures for one shot sit side by side (Flow's random ids, 2K/4K). The version you stop on is the approved one.
- **Automatic downloads**: when the review server runs it watches your `Downloads` folder and moves Flow files that belong to this project into `images/scenes/bNN/` or `images/refs/` by itself (turn off with `"watch_downloads": false` in `kit-config.json`). Odd files go to `inbox/`.
- **Archive**: the archive icon under a picture sends the shown version to `images/archive/` (nothing is deleted); the archive icon next to it opens a popup of the archived versions to browse and bring back.
- **Undo**: structural changes (add, delete, move) are snapshotted in `.kit/history`; press **Ctrl+Z** or the undo icon in the top bar.
- **Video prompts and clips**, **edit advice** (`fx:`), **subtitles** (`fa.srt` / `en.srt`, timed by the voice files), **batch prompts** for Flow (`python engine/tools/batch.py b05`).
- **Premiere hand-over**: `python engine/tools/premiere_export.py` writes a timeline. Menu → **Export for the editor** (or `python engine/tools/pack.py`) zips the review page, the scenario and only the chosen pictures and voices, plus the Premiere package and a README; the editor installs Python and opens the page.
- **Effects per shot**: the menu's *Effects and preview* panel builds a small preview of one shot with its effects (cached) and plays it; effects live in `scenario/fx/IMG###.scene.json`. `python engine/tools/premiere_export.py --fx` writes `premiere/premiere_<lang>_fx.xml` + `premiere/media/`: motion, speed, particles and dissolves stay live (keyframes, alpha overlays), only pixel effects are rendered into a clip. `premiere_check.py` verifies the structure.
- **Safe updates**: `python engine/tools/update.py` replaces only the tool files (and the AI guide); your scenario, prompts, images and audio are never touched. It installs the latest GitHub Release (version = the git tag `vX.Y.Z`). The page also checks for a newer release and shows a **«نیاز به به‌روزرسانی»** button; one click updates and restarts the panel. Old projects can still run `python tools/update.py` (a tiny shim forwards to the new updater and tidies the folder).

## Quick start (Windows, macOS, Linux)
Needs Python 3.9+ (no packages to install). `ffmpeg` is needed only for a few voice models that answer raw audio.

```bash
# 1) create a project folder from the latest version
python -c "import urllib.request as u;exec(u.urlopen('https://raw.githubusercontent.com/alishafiee1/storyboard-review-kit/main/engine/tools/update.py').read())" --new my-video

# 2) open the review page
cd my-video
python engine/tools/serve.py        # Windows: double-click click-for-review.bat
```
Then open the URL it prints (usually http://127.0.0.1:8765/review.html; several projects get 8766, 8767...). The server stops by itself about 90 seconds after you close the page.

**`CERTIFICATE_VERIFY_FAILED` on a fresh Windows?** Python could not find a root certificate. Since 2.6 the updater retries by itself with `curl.exe` / PowerShell (they use the Windows store). If that still fails: update Windows, or `pip install certifi`, or download the zip of this repository in your browser, unzip it and run `python engine/tools/update.py --new my-video` from the unzipped folder.

## Add it to an existing project
Copy `engine/tools/update.py` from this repository into the project's `engine/tools/` folder (create it) once, then run it from the project root:
```bash
cd my-video
python engine/tools/update.py          # replaces everything in engine/ (page, tools, AI guide) and click-for-review.bat
python engine/tools/update.py --check  # only tells you if a newer version exists
```
Replaced files are copied to `.engine-backup/` first. If the project is in the old format, the updater says so: run `python engine/tools/migrate.py` (a dry run, nothing changes), then `python engine/tools/migrate.py --apply` if the report looks right (it makes a backup and can be undone with `--undo`).

## Working with an AI assistant
Every project carries a short guide for AI coding assistants: `skills/how-to-write-prompts-for-flow.md` (the rules, the `story.txt` format, file naming, the review loop) plus a `CLAUDE.md` that points to it and holds your project's own rules (style, narrator tone, characters). The guide is an engine file, so `update.py` keeps it current. Tell your assistant to read `AGENTS.md` first (the entry file for every assistant; `CLAUDE.md` points to it).

## Settings and voice-over (optional)
Open the menu (top right) → **Settings** and paste your OpenRouter key (it is saved to `.env` next to the project, git-ignored and never shown again; a "test key" button checks it). The same panel switches the Downloads watcher on or off and changes its folder. Then open **Voices & speakers**, pick a voice per speaker, and build the voices of a line or scene. The last menu row, **Help**, shows short cards of how the kit works with a "more" button each. Nothing is generated (and nothing is charged) until you press a button. Tones (the Persian word after a speaker's name, e.g. `علی (مرموز)`) map to English audio tags in `voices/voice-config.json`; `python engine/tools/voice_test.py` shows which models, voices and tones work (it shows the cost first; add `--yes` to generate).

## Folder layout
| Path | What |
|---|---|
| `engine/` (page, tools, AI guide), `click-for-review.bat` | the tool (updated by `update.py`) |
| `scenario/story.txt` | scenes, dialogue, speakers, notes, flags |
| `prompts/prompts.txt`, `prompts/video-prompts.txt` | one complete image / image-to-video prompt per picture |
| `images/scenes/bNN/`, `images/refs/<KIND>/` | pictures (10 per batch folder) and references |
| `inbox/` | loose files for the AI to sort |
| `audio/fa`, `audio/en`, `voices/` | narration, voice models and tones |
| `videos/clips/`, `subtitles/`, `premiere/` | clips, subtitles, editor hand-over |
| `.kit/` | undo history and import logs (do not edit) |

## Development
The code map, the file format, the API and a checklist for new features are in [rodo/storyboard-review-kit/project/architecture.md](rodo/storyboard-review-kit/project/architecture.md). The page is `review.html` (shell) + `tools/ui/` (style and scripts) + `tools/*.py` (server, voices, subtitles). Unit tests: `python -m unittest discover -s engine/tools/tests -p "test_*.py"`. Browser tests: `pip install playwright`, then `python engine/tools/tests/run.py` (they run on a temporary copy of a small project; nothing is generated or charged). After changing the page on purpose, refresh the recorded page with `python engine/tools/tests/run.py --update-baseline` and read the diff in `tools/tests/baseline/`.

## Keywords
storyboard tool, AI video production, text-to-speech voice-over, scenario editor, image prompt manager, animation pipeline, Persian / Farsi RTL, OpenRouter, ElevenLabs, Google Flow, review page, YouTube video planning.

## License
[MIT](LICENSE): free for personal and commercial use.

# Spec: 019-small-fixes

## R1 update.py
`--help`/`-h` prints usage, exit 0, no network, no file writes.
Unknown flag or extra positional: usage + error, exit 2, no side effects.
No args: existing update(). `--new FOLDER`: existing new_project(). Keep `--check` (prints versions, no write).
Factor argv handling so tests call a parse/main function with argv; tests must never call fetch() or write.

## R2 favicon
Add `<link rel="icon" href="data:image/svg+xml,...">` in review.html (tiny inline SVG, no new binary).
`GET /favicon.ico` in tools/serve.py returns 204 (no 404).

## R3 help panel
`GET /api/help` returns `{guide: text|null, scripts: text|null}` from the project skills files if present; missing file is null, never 404.
drawer.js help fetch uses this endpoint (once, can cache). Missing guide shows a short Persian note, not an empty panel. Stop fetching `/skills/how-to-write-prompts-for-flow.md` and `/skills/project-scripts.md` from the page (those 404 when absent).

## R4 premiere path
CLI default and docstrings: `premiere/premiere_<lang>.xml` (same as jobs.py api_premiere_export).
Update README.md / README.fa.md / WORKFLOW*.md only if they mention `videos/final/premiere`.
Existing tests that assert the old default path must be updated. `test_migrate.py` fixtures that already contain a file under `videos/final/` may stay if they pass an explicit `-o` / `out=`.

## R5 progress counts
Gallery `#gst` / `#gpct` and drawer filter count for «تأیید‌شده»: count only pictures with an image file (`m.src`) and approved (`status === 'ok'` and not `off`).
A picture with `status: ok` but no file counts as «ساخته‌نشده» (`missing`), not approved.
`matchFilter` in tools/ui/core.js must follow the same rule.

## R6 Flow chrome / start
After «باز کردن کروم», show success or error in the panel (not only toast) and clear any stale previous error.
Poll status a few times after launch so the Chrome badge updates.
«شروع» is disabled while `chrome_connected` is false, with `title` tooltip «اول کروم رو باز کن»; enabled when connected (and not already running, existing logic).
Badge «قطع/وصل» is a status chip, not a button.

## R7 Persian digits
User-visible numbers in the Flow panel use existing `fa()` in tools/ui/core.js: port ۹۲۲۲ in the description, progress «دسته ۱ از ۱ | ۰ از ۳ تصویر ساخته شد (۰٪)».
Update tests that asserted the old English progress text.

## Limits
JS < 700 lines, Python ~600 or less. New unit tests go in a new file (test_units.py is already 599). Do not list rodo/, AGENTS.md, CLAUDE.md, or .agents/ in ENGINE.txt.

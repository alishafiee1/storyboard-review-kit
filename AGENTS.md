<!-- rodo:start -->
This repo uses the RODO method (kit 2.6.0). Before any work: read `.agents/skills/rodo/SKILL.md`,
run `rodo sync`, then `rodo resume`. At the end of every session run `rodo sync`.
RODO projects: see `rodo/*/project.json`. Never write secrets into rodo files. Never create boards.
Never run `git pull`, `git fetch`, `git merge` or `git rebase`. If the repo is behind, tell the user once.
<!-- rodo:end -->

## Invariants
- Every JavaScript file in `engine/tools/ui/*.js` must stay under 700 lines; split a module before it reaches the limit.
- `ENGINE.txt` is the allow-list that `engine/tools/update.py` copies into storyboard projects. Never add `AGENTS.md`, `CLAUDE.md`, `.agents/`, `rodo/`, tests, or other development docs to it.
- Unit tests: `python -m unittest discover -s engine/tools/tests -p "test_*.py"`
- Browser tests: `python engine/tools/tests/run.py`
- Known pre-existing unit failure (do not "fix" in unrelated work): `test_settings.StarterFolders.test_the_starter_has_the_working_folders_and_no_premiere_folder` (starter `audio/fa`).
- Versions: the git tag is the single source of truth. Every cycle ends with an annotated tag `vX.Y.Z` on the cycle's last commit (bump the patch for fixes, the minor for features), pushed to `main`. `.github/workflows/release.yml` then builds the engine zip with `VERSION` generated from the tag and publishes a GitHub Release. Never edit `VERSION` / `engine/VERSION` by hand (they stay `0.0.0-dev` in the repo).
- `engine/tools/update.py` is the ONLY updater (it downloads the latest release zip, falling back to the latest tag, then to `main.zip`). The root `tools/update.py` is a tiny shim that only forwards to it, so old projects can keep using `python tools/update.py`. Do not add other updater files.

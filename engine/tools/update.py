# -*- coding: utf-8 -*-
"""Updates the review tool inside a project (or creates a new project) from the latest version on GitHub. No git needed.
  python engine/tools/update.py                 update THIS project: only the tool files listed in ENGINE.txt are replaced
                                         (review.html, tools/*.py, click-for-review.bat). Your scenario, prompts, images,
                                         audio and voices are never touched. Replaced files are copied to .engine-backup/ first.
  python engine/tools/update.py --new FOLDER    create a new project in FOLDER (tool files + a small starter project)
  python engine/tools/update.py --check         only say whether a newer version exists
  python engine/tools/update.py --tidy          old projects: move the old root copies of the tool into engine/ (with undo)
Old projects (before the engine/ folder) use `python tools/update.py`; that tiny shim forwards to this file.
The git tag vX.Y.Z is the version; the newest GitHub release (or tag) is downloaded, main only if there is none.
Set STORYBOARD_KIT_REPO=owner/name to use a fork."""
import io, json, os, re, shutil, ssl, subprocess, sys, tempfile, time, urllib.error, urllib.request, zipfile

REPO = os.environ.get("STORYBOARD_KIT_REPO", "alishafiee1/storyboard-review-kit")
LEGACY_SHIM = "tools/update.py"  # listed in ENGINE.txt only so OLD updaters install it; new ones skip it unless it already exists
FETCHED = {"version": "", "source": ""}
ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(globals().get("__file__") or "engine/tools/update.py")))
ROOT = os.path.dirname(ENGINE) if os.path.basename(ENGINE) == "engine" else ENGINE  # (no __file__ when started with python -c)
MARK = "# --- storyboard-review-kit ignore rules: added once, edit or delete any line freely ---"
IGNORE = [".env", "kit-config.json", ".engine-backup/", "__pycache__/", "*.tmp", "graphify-out/",
          "videos/", "*_renders/", "*.mp4", "*.mov", "*.mkv", "*.avi", "*.webm", "*.m4v", "*.rar", "*.zip", "*.7z",
          "archive/", "audio/_samples/", "audio/_tests/", ".kit/history/", ".kit/undone/", ".kit/migrate-report-*.md",
          ".kit/review.git/", ".kit/review-media.json", ".kit/review-snapshot/"]  # pictures (images/) and voices (audio/) are NOT ignored: they belong in git


UA = {"User-Agent": "storyboard-review-kit-updater"}


def _ssl_trouble(e):
    return isinstance(e, ssl.SSLError) or isinstance(getattr(e, "reason", None), ssl.SSLError)


def _ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


def parse_version(s):
    """'v2.9.0' / '2.9.0' / '2.9' -> (2, 9, 0); '0.0.0-dev' -> (0, 0, 0); anything else -> None."""
    m = re.fullmatch(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-+][0-9A-Za-z.\-+]*)?", str(s or "").strip())
    return tuple(int(x or 0) for x in m.groups()) if m else None


def is_newer(remote, local):
    r = parse_version(remote)
    if r is None or r == (0, 0, 0):
        return False
    l = parse_version(local)
    if l is None or l == (0, 0, 0):
        return True
    return r > l


def _get_json(url, timeout):
    req = urllib.request.Request(url, headers=dict(UA, Accept="application/vnd.github+json"))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def latest_release(timeout=5):
    """{"version", "tag", "zip_url", "source": "release"|"tag"} for the newest release (else the highest tag), or None. Never raises."""
    api = os.environ.get("STORYBOARD_KIT_API") or "https://api.github.com/repos/" + REPO
    try:
        rel = _get_json(api + "/releases/latest", timeout)
        tag = str(rel.get("tag_name") or "")
        if parse_version(tag) is not None:
            zips = [a.get("browser_download_url") for a in rel.get("assets") or [] if str(a.get("name", "")).endswith(".zip") and a.get("browser_download_url")]
            url = zips[0] if zips else rel.get("zipball_url")
            if url:
                return {"version": tag.lstrip("vV"), "tag": tag, "zip_url": url, "source": "release"}
    except Exception:
        pass
    try:
        tags = [str(t.get("name") or "") for t in _get_json(api + "/tags", timeout)]
        tags = [t for t in tags if parse_version(t) is not None]
        if tags:
            tag = max(tags, key=parse_version)
            return {"version": tag.lstrip("vV"), "tag": tag, "source": "tag",
                    "zip_url": "https://github.com/%s/archive/refs/tags/%s.zip" % (REPO, tag)}
    except Exception:
        pass
    return None


def download(url, timeout=60):
    """The bytes of an https address. On a fresh Windows (or behind a filtering proxy) Python can fail with CERTIFICATE_VERIFY_FAILED because a
    root certificate is missing from the store Python reads. Then, in this order: the `certifi` bundle if it is installed, curl.exe and PowerShell
    (both use the Windows certificate store and fetch missing roots by themselves). Certificate checking is never switched off."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, ssl.SSLError, OSError) as e:
        if not _ssl_trouble(e):
            raise
        first = e
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout, context=ctx) as r:
            return r.read()
    except Exception:
        pass
    fd, tmp = tempfile.mkstemp(suffix=".download")
    os.close(fd)
    tries = [[("curl.exe" if os.name == "nt" else "curl"), "-L", "-f", "-sS", "--retry", "2", "-A", UA["User-Agent"], "-o", tmp, url]]
    if os.name == "nt":
        tries.append(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                      "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; "
                      "Invoke-WebRequest -UseBasicParsing -Uri %s -OutFile %s" % (_ps_quote(url), _ps_quote(tmp))])
    try:
        for cmd in tries:
            try:
                if subprocess.run(cmd, capture_output=True, timeout=180).returncode == 0 and os.path.getsize(tmp) > 0:
                    print("(Python could not verify the certificate; downloaded with %s instead)" % cmd[0])
                    return open(tmp, "rb").read()
            except (OSError, subprocess.SubprocessError):
                continue
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    sys.exit("Could not download %s\n%s\nThe certificate of this computer does not know the site. Try one of:\n"
             "  1) open the address in your browser, save the zip, unzip it and run python engine/tools/update.py --new there; or\n"
             "  2) pip install certifi   (then run the command again); or\n"
             "  3) update Windows (Settings > Windows Update) so it learns the new root certificates." % (url, first))


def fetch():
    """Download the newest release (else tag, else main) as a zip -> (zipfile, top folder prefix). Sets FETCHED."""
    rel = latest_release()
    if rel:
        try:
            z = zipfile.ZipFile(io.BytesIO(download(rel["zip_url"])))
            FETCHED.update(version=rel["version"], source=rel["source"])
            return z, z.namelist()[0].split("/")[0] + "/"
        except Exception:
            pass
    z = zipfile.ZipFile(io.BytesIO(download(f"https://github.com/{REPO}/archive/refs/heads/main.zip")))
    pre = z.namelist()[0].split("/")[0] + "/"
    FETCHED.update(version=read(z, pre, "VERSION").strip(), source="main")
    return z, pre


def read(z, pre, name):
    try:
        return z.read(pre + name).decode("utf-8")
    except KeyError:
        return ""


def safe(rel):
    """A path from the manifest must stay inside the project."""
    return rel and not os.path.isabs(rel) and ".." not in rel.replace("\\", "/").split("/")


def local_version():
    for p in (os.path.join(ENGINE, "VERSION"), os.path.join(ROOT, "VERSION")):
        if os.path.exists(p):
            return open(p, encoding="utf-8").read().strip()
    return "none"


def old_format_reasons(root):
    """What in this project is still in the pre-image format (nothing is changed): [] when story.txt and the audio folder are current."""
    out, story = [], os.path.join(root, "story.txt")
    if os.path.exists(story):
        lines = [l.strip() for l in open(story, encoding="utf-8").read().splitlines()]
        in_scene, seen_img, no_id, scene_level = False, False, False, False
        pending = None  # a say: line still waiting for its id:
        for l in lines + ["=== end ==="]:
            if l.startswith("===") or re.fullmatch(r"\[IMG\d+\]", l) or l.startswith("say:"):
                if pending:
                    no_id = True
                pending = True if l.startswith("say:") else None
            elif l.startswith("id:"):
                pending = None
            if l.startswith("==="):
                in_scene, seen_img = True, False
            elif re.fullmatch(r"\[IMG\d+\]", l):
                seen_img = True
            elif in_scene and not seen_img and l.startswith(("voice-pick:", "voice-stale:")):
                scene_level = True
        if no_id:
            out.append("dialogue lines without id:")
        if scene_level:
            out.append("scene-level voice-pick: / voice-stale:")
    for _, _, names in os.walk(os.path.join(root, "audio")):
        if any(re.fullmatch(r"IMG\d+_\d+(\..*)?\.\w+", n) for n in names):
            out.append("audio files named IMGnnn_k")
            break
    return out


def migrate_hint(root):
    reasons = old_format_reasons(root)
    if reasons:
        print("This project still has old-format data (" + "; ".join(reasons) + ").")
        print("See what migrating would change first (a dry run, nothing is touched):")
        print("  python engine/tools/migrate.py")


def write(z, pre, rel, dest_root):
    data = z.read(pre + rel)
    dest = os.path.join(dest_root, *rel.split("/"))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    open(dest, "wb").write(data)


def ensure_ignore(root):
    p = os.path.join(root, ".gitignore")
    """Add the kit's ignore rules to the project's .gitignore ONCE (marked by a comment). Later updates never touch the file again,
    so lines the project removed or added stay as they are."""
    cur = open(p, encoding="utf-8").read().splitlines() if os.path.exists(p) else []
    if MARK in cur:
        return
    add = [x for x in IGNORE if x not in cur]
    open(p, "a", encoding="utf-8", newline="").write(("\n" if cur and cur[-1] else "") + MARK + "\n" + "\n".join(add) + "\n")


def is_old_layout(root):
    return os.path.isfile(os.path.join(root, "tools", "serve.py")) and os.path.isfile(os.path.join(root, "engine", "tools", "serve.py"))


def tidy(from_panel=False):
    here = os.path.join(ENGINE, "tools")
    if here not in sys.path:
        sys.path.insert(0, here)
    import layout
    r = layout.apply(ROOT, ignore_live=from_panel)
    print(r["msg"])
    return r


def update(check=False, from_panel=False):
    if check:
        FETCHED.update(version="", source="")
        rel = latest_release()
        if rel:
            new_v = rel["version"]
        else:
            z, pre = fetch()
            new_v = FETCHED["version"] or read(z, pre, "VERSION").strip()
        old_v = local_version()
        if is_newer(new_v, old_v):
            print(f"installed: {old_v} | latest: {new_v}  (update available: python engine/tools/update.py)")
            print("نیاز به به‌روزرسانی")
        else:
            print(f"installed: {old_v} | latest: {new_v}  (up to date)")
            print("نسخه به‌روز است")
        return
    FETCHED.update(version="", source="")
    z, pre = fetch()
    new_v = FETCHED["version"] or read(z, pre, "VERSION").strip()
    files = [l.strip() for l in read(z, pre, "ENGINE.txt").splitlines() if l.strip() and not l.startswith("#")]
    if not files:
        sys.exit("ENGINE.txt not found in the download; nothing changed.")
    old_v = local_version()
    stamp = os.path.join(ROOT, ".engine-backup", time.strftime("%Y%m%d-%H%M%S") + "-v" + old_v)
    changed = []
    for rel in files:
        if not safe(rel):
            sys.exit("Unsafe path in ENGINE.txt: " + rel)
        if rel == "engine/VERSION" and FETCHED["source"] in ("release", "tag"):
            continue  # written below from the tag
        if rel == LEGACY_SHIM and not os.path.exists(os.path.join(ROOT, *rel.split("/"))):
            continue
        cur = os.path.join(ROOT, *rel.split("/"))
        new = z.read(pre + rel)
        if os.path.exists(cur) and open(cur, "rb").read() == new:
            continue
        if os.path.exists(cur):
            os.makedirs(os.path.dirname(os.path.join(stamp, *rel.split("/"))), exist_ok=True)
            shutil.copy2(cur, os.path.join(stamp, *rel.split("/")))
        write(z, pre, rel, ROOT)
        changed.append(rel)
    if FETCHED["source"] in ("release", "tag") and new_v:
        vp = os.path.join(ENGINE, "VERSION")
        if not os.path.exists(vp) or open(vp, encoding="utf-8").read() != new_v + "\n":
            os.makedirs(ENGINE, exist_ok=True)
            open(vp, "w", encoding="utf-8", newline="").write(new_v + "\n")
            changed.append("engine/VERSION")
    ensure_ignore(ROOT)
    if not changed:
        print(f"Already up to date (version {new_v}).")
    else:
        print(f"Updated {old_v} -> {new_v}: " + ", ".join(changed))
        print("Old copies of replaced files are in", os.path.relpath(stamp, ROOT))
        print("Restart the review server (close its window, then click click-for-review.bat again).")
        if "engine/tools/migrate.py" in files:
            print("New voices and dialogue ids are named after the picture (IMG045-1). To bring an old project's voices over, first see what it would change (nothing is touched):")
            print("  python engine/tools/migrate.py")
    migrate_hint(ROOT)
    if is_old_layout(ROOT):
        r = tidy(from_panel)
        if not r.get("ok") and r.get("code") == 3:
            print("بعد از بستن سرور این دستور را بزنید / after closing the server run:")
            print("  python tools/update.py --tidy")


def new_project(folder):
    folder = os.path.abspath(folder)
    FETCHED.update(version="", source="")
    if os.path.exists(folder) and [n for n in os.listdir(folder) if n not in (".git", ".claude")]:  # an AI assistant may have made .git / .claude already
        sys.exit("The folder is not empty: " + folder)
    z, pre = fetch()
    files = [l.strip() for l in read(z, pre, "ENGINE.txt").splitlines() if l.strip() and not l.startswith("#")]
    for rel in files:
        if safe(rel) and rel != LEGACY_SHIM:
            write(z, pre, rel, folder)
    if FETCHED["source"] in ("release", "tag") and FETCHED["version"]:
        open(os.path.join(folder, "engine", "VERSION"), "w", encoding="utf-8", newline="").write(FETCHED["version"] + "\n")
    sdir = "engine/starter/" if any(n.startswith(pre + "engine/starter/") for n in z.namelist()) else "starter/"  # (old zips: starter/)
    for n in z.namelist():  # engine/starter/... -> project root
        rel = n[len(pre) + len(sdir):]
        if n.startswith(pre + sdir) and rel and not n.endswith("/") and safe(rel):
            dest = os.path.join(folder, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, "wb").write(z.read(n))
    ensure_ignore(folder)
    print("New project created:", folder)
    print("Start it with click-for-review.bat (Windows) or: python engine/tools/serve.py")


USAGE = """Usage:
  python engine/tools/update.py                 update this project
  python engine/tools/update.py --check         only say whether a newer version exists
  python engine/tools/update.py --new FOLDER    create a new project in FOLDER
  python engine/tools/update.py --tidy          old project: move the old root copies into engine/
  (old projects: python tools/update.py ... forwards here)
  python engine/tools/update.py --help          show this text"""


def main(argv):
    """Parse argv (without the program name) and run. Returns the exit code; nothing is fetched or written for --help or a bad command line."""
    if argv in (["--help"], ["-h"]):
        print(USAGE)
        return 0
    if argv == [] or argv == ["--check"]:
        update(check=bool(argv))
        return 0
    if argv == ["--from-panel"]:
        update(check=False, from_panel=True)
        return 0
    if argv in (["--tidy"], ["--tidy", "--from-panel"]):
        return tidy("--from-panel" in argv).get("code", 1)
    if len(argv) == 2 and argv[0] == "--new" and not argv[1].startswith("-"):
        new_project(argv[1])
        return 0
    print(("Unknown or misplaced argument: " + " ".join(argv) + "\n" if argv else "") + USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main(sys.argv[1:]))
    except (urllib.error.URLError, OSError) as _e:  # offline: one clear line instead of a traceback
        sys.exit("به GitHub وصل نشد؛ اینترنت را بررسی کن. / Could not reach GitHub (%s). Nothing was changed." % _e)

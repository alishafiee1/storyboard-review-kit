# -*- coding: utf-8 -*-
"""Tools-dialog endpoints (registered by api.py importing this module):
POST /api/open {target} (fixed whitelist, opens on the server machine) · POST /api/update {check} (SLOW, runs tools/update.py)"""
import hashlib, os, re, shutil, subprocess, sys, threading, time
import update
from api import route
from jobs import SLOW
from kitcore import ENGINE, ROOT

OPENED = []  # test hook: absolute paths "opened" when STORYBOARD_NO_OPEN=1
# target -> (relative path, is_file)
TARGETS = {
    "project": ("", False), "images": ("images", False), "audio": ("audio", False), "voices": ("voices", False),
    "inbox": ("inbox", False), "docs": ("docs", False), "scenario": ("scenario/story.txt", True),
    "reference": ("scenario/reference.txt", True), "prompts": ("prompts/prompts.txt", True),
}


def launch(path):
    if os.environ.get("STORYBOARD_NO_OPEN") == "1":
        OPENED.append(path)
    elif sys.platform.startswith("win"):
        os.startfile(path)  # noqa: B606
    elif sys.platform == "darwin" or shutil.which("xdg-open"):
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        raise ValueError("روی این سیستم باز کردن پوشه ممکن نیست")


@route("/api/open")
def open_route(d):
    t = (d or {}).get("target")
    if not isinstance(t, str) or t not in TARGETS:
        raise ValueError("مقصد نامعتبر است")
    rel, is_file = TARGETS[t]
    path = os.path.join(ROOT, *rel.split("/")) if rel else ROOT
    try:
        if is_file:
            if not os.path.isfile(path):
                raise ValueError("فایل پیدا نشد")
        else:
            os.makedirs(path, exist_ok=True)
        launch(path)
    except OSError as e:
        raise ValueError("باز نشد: %s" % e)
    return {"ok": True, "path": os.path.relpath(path, ROOT).replace(os.sep, "/") if rel else "."}


def run_update(check, extra=()):
    script = os.environ.get("STORYBOARD_UPDATE_SCRIPT") or os.path.join(ENGINE, "tools", "update.py")
    cmd = [sys.executable, script] + (["--check"] if check else []) + list(extra)
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=180, stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
    except subprocess.TimeoutExpired:
        raise ValueError("زمان به‌روزرسانی تمام شد")
    text = (p.stdout + p.stderr).decode("utf-8", errors="replace")
    return p.returncode, text


def fingerprint():
    """sha1 over relative path + bytes of every engine file (no caches/tests/tmp) and click-for-review.bat."""
    h = hashlib.sha1()
    files = []
    # old layout (engine files in the project root): only the engine parts, never the pictures and voices of the whole project
    tops = [ENGINE] if os.path.normcase(ENGINE) != os.path.normcase(ROOT) else [os.path.join(ROOT, "tools"), os.path.join(ROOT, "review.html")]
    for top in tops:
        if os.path.isfile(top):
            files.append(top)
            continue
        for dp, dn, fn in os.walk(top):
            dn[:] = sorted(x for x in dn if x not in ("__pycache__", "tests"))
            files += [os.path.join(dp, f) for f in sorted(fn) if not f.endswith(".tmp")]
    files.append(os.path.join(ROOT, "click-for-review.bat"))
    for f in files:
        try:
            with open(f, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        h.update(os.path.relpath(f, os.path.dirname(ENGINE) if f.startswith(ENGINE) else ROOT).replace(os.sep, "/").encode("utf-8") + b"\0" + data + b"\0")
    return h.hexdigest()


CACHE = {"at": 0.0, "latest": None, "source": None}
RESTART = [None]  # serve.py puts its request_restart here (tests replace it)


def _disabled():
    if os.environ.get("STORYBOARD_NO_UPDATE_CHECK") == "1":
        return True
    dev = os.path.isdir(os.path.join(ENGINE, "tools", "tests"))
    return dev and os.environ.get("STORYBOARD_UPDATE_CHECK") != "force"


def update_status(force=False):
    """Cached (6 h) look at the newest release; never raises, never touches the network when disabled."""
    import settings
    installed = settings.version()
    out = {"installed": installed, "latest": None, "newer": False, "checked": None, "source": None, "disabled": False}
    if _disabled():
        out["disabled"] = True
        return out
    now = time.time()
    if force or ((not CACHE["at"] or now - CACHE["at"] > 6 * 3600) and now - CACHE.get("failed", 0) > 600):  # a failed look (offline) is not repeated for 10 min
        try:
            r = update.latest_release(timeout=4)
        except Exception:
            r = None
        if r:
            CACHE.update(at=time.time(), latest=r.get("version"), source=r.get("source"))
        else:
            CACHE["failed"] = time.time()
    if CACHE["latest"]:
        out.update(latest=CACHE["latest"], source=CACHE["source"], checked=CACHE["at"], newer=bool(update.is_newer(CACHE["latest"], installed)))
    return out


def api_update(d):
    d = d or {}
    if d.get("check"):
        st = update_status(force=True)
        if st["disabled"] or not st["latest"]:
            raise ValueError("به‌روزرسانی انجام نشد: بررسی نسخهٔ جدید ممکن نیست")
        return {"installed": st["installed"], "latest": st["latest"], "up_to_date": not st["newer"]}
    if not d.get("apply"):
        raise ValueError("به‌روزرسانی انجام نشد")
    before = fingerprint()
    rc, text = run_update(False, ["--from-panel"])
    changed = fingerprint() != before
    restart = rc == 0 and (changed or os.environ.get("STORYBOARD_UPDATE_FORCE_RESTART") == "1")
    if rc == 0:
        CACHE.update(at=0.0, latest=None, source=None)
    if restart:
        threading.Timer(0.8, lambda: RESTART[0] and RESTART[0]()).start()
    return {"ok": rc == 0, "output": text[-4000:], "restart": restart, "changed": changed}


SLOW["/api/update"] = api_update

# -*- coding: utf-8 -*-
"""Tools-dialog endpoints (registered by api.py importing this module):
POST /api/open {target} (fixed whitelist, opens on the server machine) · POST /api/update {check} (SLOW, runs tools/update.py)"""
import hashlib, os, re, shutil, subprocess, sys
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


def run_update(check):
    script = os.environ.get("STORYBOARD_UPDATE_SCRIPT") or os.path.join(ENGINE, "tools", "update.py")
    cmd = [sys.executable, script] + (["--check"] if check else [])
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


def api_update(d):
    check = bool((d or {}).get("check"))
    before = None if check else fingerprint()
    rc, text = run_update(check)
    if check:
        m = re.search(r"installed:\s*(\S+)\s*\|\s*latest:\s*(\S+)", text)
        if not m:
            raise ValueError((text.strip().splitlines() or ["خطا"])[-1])
        return {"installed": m.group(1), "latest": m.group(2), "up_to_date": m.group(1) == m.group(2)}
    changed = fingerprint() != before
    return {"ok": rc == 0, "output": text[-4000:], "restart": rc == 0 and changed, "changed": changed}


SLOW["/api/update"] = api_update

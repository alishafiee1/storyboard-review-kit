"""Tidy an old project into the engine/ layout: remove the legacy engine copies from the root (with undo).
  python engine/tools/layout.py            dry run
  python engine/tools/layout.py --apply    do it (a backup goes to .engine-backup/layout-*)
  python engine/tools/layout.py --undo     put back the last tidy-up
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {".git", ".engine-backup", "__pycache__"}


def _default_root():
    eng = os.path.dirname(HERE)
    return os.path.dirname(eng) if os.path.basename(eng) == "engine" else eng


def _sha(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def legacy_files(root):
    """Legacy root paths (posix, relative) of every engine file: ENGINE.txt lines plus the files found under engine/."""
    out = set()
    lst = os.path.join(root, "ENGINE.txt")
    if os.path.isfile(lst):
        with open(lst, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith("engine/"):
                    out.add(line[len("engine/"):])
    eng = os.path.join(root, "engine")
    for d, dirs, files in os.walk(eng):
        dirs[:] = [x for x in dirs if x not in ("tests", "__pycache__")]
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), eng).replace(os.sep, "/")
            top = rel.split("/")[0]
            if top in ("tools", "skills", "review.html", "VERSION") and (top != "skills" or rel.endswith(".md")):
                out.add(rel)
    out.discard("tools/update.py")  # the root shim stays; the real updater lives in engine/
    return sorted(out)


def _p(root, rel):
    return os.path.join(root, *rel.split("/"))


def _data_hashes(root, legacy):
    leg = set(legacy)
    res = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not (d == root and x == "engine")]
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
            if rel not in leg:
                res.append("%s:%s" % (rel, _sha(os.path.join(d, f))))
    return sorted(res)


def _sha_list(lst):
    return hashlib.sha1("\n".join(lst).encode("utf-8")).hexdigest()


def plan(root):
    files, kept = [], []
    for r in legacy_files(root):
        if os.path.isfile(_p(root, r)):
            (files if os.path.isfile(_p(root, "engine/" + r)) else kept).append(r)
    return {"root": root, "files": files, "kept": kept, "count": len(files),
            "engine_ok": os.path.isfile(os.path.join(root, "engine", "tools", "serve.py"))}


def live_server(root):
    """True when the port in .kit/server.json answers, unless /api/whoami clearly names a different root."""
    try:
        with open(os.path.join(root, ".kit", "server.json"), encoding="utf-8") as fh:
            port = int(json.load(fh)["port"])
    except Exception:
        return False
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        raw = op.open("http://127.0.0.1:%d/api/whoami" % port, timeout=1).read()
    except urllib.error.HTTPError:
        return True  # it answered
    except Exception:
        return False  # refused / timeout / unreachable
    try:
        theirs = json.loads(raw)["root"]
        return os.path.normcase(os.path.realpath(theirs)) == os.path.normcase(os.path.realpath(root))
    except (KeyError, TypeError):
        return True
    except Exception:
        return True


def _prune(root, rel):
    d = os.path.dirname(_p(root, rel))
    while os.path.abspath(d) != os.path.abspath(root) and os.path.isdir(d):
        if any(x != "__pycache__" for x in os.listdir(d)):
            return
        shutil.rmtree(d, ignore_errors=True)
        if os.path.isdir(d):
            return
        d = os.path.dirname(d)


def _import_ok(root):
    code = "import sys; sys.path.insert(0, sys.argv[1]); import serve"
    env = dict(os.environ, STORYBOARD_NO_WATCH="1")
    try:
        return subprocess.run([sys.executable, "-c", code, os.path.join(root, "engine", "tools")], cwd=root, env=env, capture_output=True, timeout=120).returncode == 0
    except Exception:
        return False


LIVE_MSG = "سرور این پروژه باز است؛ اول ببندیدش. / A server is running for this project; close it first."


def refusal(root, pl=None, ignore_live=False):
    """The error result apply would refuse with, or None."""
    pl = pl or plan(root)
    if not ignore_live and live_server(root):
        return {"ok": False, "code": 3, "msg": LIVE_MSG}
    if not pl["engine_ok"]:
        return {"ok": False, "code": 3, "msg": "engine/tools/serve.py نیست. / engine/tools/serve.py is missing."}
    return None


def apply(root, ignore_live=False):
    pl = plan(root)
    bad = refusal(root, pl, ignore_live)
    if bad:
        return bad
    files = pl["files"]
    if not files:
        return {"ok": True, "code": 0, "count": 0, "msg": "چیزی برای مرتب کردن نیست. / Nothing to tidy."}
    legacy = legacy_files(root)
    before = _data_hashes(root, legacy)
    name = "layout-" + time.strftime("%Y%m%d-%H%M%S")
    bdir = os.path.join(root, ".engine-backup", name)
    n = 1
    while os.path.exists(bdir):
        n += 1
        bdir = os.path.join(root, ".engine-backup", "%s-%d" % (name, n))
    for rel in files:
        dst = os.path.join(bdir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(_p(root, rel), dst)
    with open(os.path.join(bdir, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"files": files, "data_count": len(before), "data_sha": _sha_list(before),
                   "when": time.strftime("%Y-%m-%d %H:%M:%S")}, fh, indent=1)
    try:
        for rel in files:
            os.remove(_p(root, rel))
        for rel in files:
            _prune(root, rel)
        ok = _data_hashes(root, legacy) == before and _import_ok(root)
        err = "" if ok else "check failed"
    except Exception as e:
        err = "%s: %s" % (type(e).__name__, e)
    if err:
        try:
            back = undo(root, force=True, check_live=False).get("ok")
        except Exception:
            back = False
        if not back:
            return {"ok": False, "code": 5, "backup": bdir, "msg": "بررسی ناموفق بود (%s) و برگرداندن هم کامل نشد؛ فایل‌ها در %s هستند. / Check failed and the rollback did not finish; copy the files back from %s." % (err, bdir, bdir)}
        return {"ok": False, "code": 4, "msg": "بررسی ناموفق بود (%s)؛ همه‌چیز برگشت. / Check failed (%s); everything was put back." % (err, err)}
    return {"ok": True, "code": 0, "count": len(files), "data_count": len(before), "backup": bdir,
            "msg": "%d فایل مرتب شد / files tidied. فایل‌های داده بدون تغییر / data files unchanged: %d\nنسخهٔ پشتیبان / backup: %s\nبرگرداندن / undo: python engine/tools/layout.py --undo" % (len(files), len(before), bdir)}


def undo(root, force=False, check_live=True):
    if check_live and live_server(root):
        return {"ok": False, "code": 3, "msg": LIVE_MSG}
    base = os.path.join(root, ".engine-backup")
    dirs = sorted(d for d in (os.listdir(base) if os.path.isdir(base) else [])
                  if d.startswith("layout-") and not d.endswith("-undone") and os.path.isfile(os.path.join(base, d, "manifest.json")))
    if not dirs:
        return {"ok": False, "code": 1, "msg": "چیزی برای برگرداندن نیست. / Nothing to undo."}
    bdir = os.path.join(base, dirs[-1])
    with open(os.path.join(bdir, "manifest.json"), encoding="utf-8") as fh:
        files = json.load(fh)["files"]
    clash = [r for r in files if os.path.isfile(_p(root, r)) and _sha(_p(root, r)) != _sha(os.path.join(bdir, *r.split("/")))]
    if clash and not force:
        return {"ok": False, "code": 2, "clash": clash, "msg": "این فایل‌ها فرق دارند (با --force): / These files differ (use --force): " + ", ".join(clash[:5])}
    for r in files:
        dst = _p(root, r)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(bdir, *r.split("/")), dst)
    os.rename(bdir, bdir + "-undone")
    return {"ok": True, "code": 0, "count": len(files), "msg": "%d فایل برگشت. / files restored." % len(files)}


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # a redirected Windows console is cp1252
    ap = argparse.ArgumentParser(description="Tidy an old project into the engine/ layout.")
    ap.add_argument("--apply", action="store_true", help="do it")
    ap.add_argument("--undo", action="store_true", help="put back the last tidy-up")
    ap.add_argument("--force", action="store_true", help="with --undo: overwrite differing files")
    ap.add_argument("--root", default=_default_root())
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root)
    if a.undo:
        r = undo(root, a.force)
    elif a.apply:
        r = apply(root)
    else:
        pl = plan(root)
        for f in pl["files"]:
            print("  " + f)
        for f in pl["kept"]:
            print("  kept, no engine copy / می‌ماند، نسخهٔ engine ندارد: " + f)
        bad = refusal(root, pl)
        if bad:
            print("apply would refuse / --apply رد می‌شود: " + bad["msg"])
        print("%d فایل جابه‌جا می‌شود (فقط نمایش) / files would be tidied (dry run). برای انجام: --apply" % pl["count"])
        return 0
    print(r["msg"])
    return r["code"]


if __name__ == "__main__":
    sys.exit(main())

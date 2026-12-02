# -*- coding: utf-8 -*-
"""Projects endpoints (registered by api.py importing this module): recent list, new project, open project.
GET /api/projects · POST /api/projects/new {parent,name} · POST /api/projects/open {path} (SLOW) · POST /api/projects/forget {path}"""
import json, os, re, shutil, subprocess, sys, threading, time, urllib.request
from api import route
from jobs import SLOW
from kitcore import ENGINE, ROOT

MAX_RECENT = 20
BAT = ("@echo off\r\nchcp 65001 >nul\r\ncd /d \"%~dp0\"\r\nfor %%I in (\"%~dp0.\") do set \"NAME=%%~nxI\"\r\ntitle \"Review: %NAME%\"\r\n"
       "start \"Review: %NAME%\" /min python engine\\tools\\serve.py --open\r\nexit\r\n")
BAD_NAME = re.compile(r'[/\\:*?"<>|\x00-\x1f]')
RESERVED = set(["CON", "PRN", "AUX", "NUL"] + ["COM%d" % i for i in range(1, 10)] + ["LPT%d" % i for i in range(1, 10)])
_LOCK = threading.Lock()


def _key(p):
    return os.path.normcase(os.path.realpath(p))


def home_dir():
    return os.environ.get("STORYBOARD_HOME") or os.path.join(os.path.expanduser("~"), ".storyboard-review-kit")


def _file():
    return os.path.join(home_dir(), "recent.json")


def load():
    try:
        with open(_file(), encoding="utf-8") as fh:
            items = json.load(fh)
        return [i for i in items if isinstance(i, dict) and isinstance(i.get("path"), str)]
    except Exception:
        return []


def save(items):
    os.makedirs(home_dir(), exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (_file(), os.getpid(), threading.get_ident())
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(items[:MAX_RECENT], fh, ensure_ascii=False, indent=1)
        os.replace(tmp, _file())
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def remember(path):
    """Put a project on top of the recent list. Never raises (the file may not be writable)."""
    try:
        path = os.path.abspath(path)
        with _LOCK:
            items = [i for i in load() if _key(i["path"]) != _key(path)]
            items.insert(0, dict(path=path, name=os.path.basename(path.rstrip("/\\")) or path, opened=int(time.time())))
            save(items)
    except Exception:
        pass


def serve_script(path):
    for rel in (("engine", "tools", "serve.py"), ("tools", "serve.py")):
        p = os.path.join(path, *rel)
        if os.path.isfile(p):
            return p
    return None


def is_project(path):
    return bool(path) and os.path.isdir(path) and (serve_script(path) is not None or os.path.isfile(os.path.join(path, "scenario", "story.txt")))


def live_port(root):
    """The port of a live server of project `root` (its .kit/server.json + /api/whoami), else None."""
    try:
        with open(os.path.join(root, ".kit", "server.json"), encoding="utf-8") as fh:
            port = int(json.load(fh)["port"])
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        w = json.load(direct.open("http://127.0.0.1:%d/api/whoami" % port, timeout=1))
        return port if _key(w["root"]) == _key(root) else None
    except Exception:
        return None


def _url(port):
    return "http://127.0.0.1:%d/review.html" % port


def _path(d):
    p = (d or {}).get("path")
    if not isinstance(p, str) or not p.strip():
        raise ValueError("مسیر نامعتبر است")
    return os.path.abspath(os.path.expanduser(p.strip()))


@route("/api/projects")
def api_projects(d):
    items = []
    for i in load():
        p = i["path"]
        items.append(dict(path=p, name=i.get("name") or os.path.basename(p), opened=i.get("opened", 0), exists=os.path.isdir(p), is_project=is_project(p), current=_key(p) == _key(ROOT)))
    return {"current": ROOT, "items": items}


def _ignore(src, names):
    out = [n for n in names if n == "__pycache__" or n.endswith(".tmp")]
    if os.path.normcase(os.path.realpath(src)) == os.path.normcase(os.path.realpath(os.path.join(ENGINE, "tools"))) and "tests" in names:
        out.append("tests")
    return out


def _inside(a, b):
    a, b = _key(a), _key(b)
    return a == b or a.startswith(b.rstrip("/\\") + os.sep)


def _copy_engine(target):
    shutil.copytree(ENGINE, os.path.join(target, "engine"), ignore=_ignore, dirs_exist_ok=True)
    bat = os.path.join(os.path.dirname(ENGINE), "click-for-review.bat")
    dst = os.path.join(target, "click-for-review.bat")
    if os.path.basename(ENGINE) == "engine" and os.path.isfile(bat):
        shutil.copy2(bat, dst)
    else:
        with open(dst, "w", encoding="utf-8", newline="") as fh:
            fh.write(BAT)
    starter = os.path.join(ENGINE, "starter")
    if os.path.isdir(starter):
        shutil.copytree(starter, target, dirs_exist_ok=True)


@route("/api/projects/new")
def api_new(d):
    d = d or {}
    parent, name = d.get("parent"), d.get("name")
    if not isinstance(name, str) or not isinstance(parent, str):
        raise ValueError("نام یا پوشه نامعتبر است")
    raw, name = name, name.strip()
    if raw != raw.rstrip(" ") or not 1 <= len(name) <= 60 or BAD_NAME.search(name) or name in (".", "..") or name.endswith((".", " ")) or name.split(".")[0].rstrip().upper() in RESERVED:
        raise ValueError("نام پروژه نامعتبر است")
    parent = os.path.expanduser(parent.strip())
    if not os.path.isabs(parent) or not os.path.isdir(parent):
        raise ValueError("پوشهٔ مقصد پیدا نشد")
    target = os.path.join(os.path.abspath(parent), name)
    if _inside(target, ENGINE) or _inside(target, os.path.join(ROOT, "engine")):
        raise ValueError("پروژهٔ تازه را داخل پوشهٔ موتور نسازید")
    if os.path.exists(target) and (not os.path.isdir(target) or os.listdir(target)):
        raise ValueError("این پوشه از قبل هست و خالی نیست")
    created = not os.path.exists(target)
    try:
        os.makedirs(target, exist_ok=True)
        _copy_engine(target)
    except Exception as e:
        if created:
            shutil.rmtree(target, ignore_errors=True)
        raise ValueError("ساخته نشد: %s" % e)
    remember(target)
    return {"ok": True, "path": target}


def child_env():
    """Env of a child server: ours minus PORT (STORYBOARD_NO_OPEN only if the parent had it)."""
    return {k: v for k, v in os.environ.items() if k != "PORT"}


def _own_port():
    b = getattr(sys.modules.get("__main__"), "BOUND", None)
    if isinstance(b, list) and b and b[0]:
        return b[0]
    return live_port(ROOT)


def _last_line(f):
    try:
        with open(f, encoding="utf-8", errors="replace") as fh:
            lines = [x.strip() for x in fh.read().splitlines() if x.strip()]
        return lines[-1] if lines else ""
    except OSError:
        return ""


def api_open(d):
    path = _path(d)
    if not is_project(path):
        raise ValueError("این پوشه پروژهٔ کیت نیست")
    if _key(path) == _key(ROOT):
        port = _own_port()
        return {"ok": True, "url": _url(port) if port else "/review.html", "port": port, "same": True}
    port = live_port(path)
    if not port:
        script = serve_script(path)
        if not script:
            raise ValueError("این پوشه پروژهٔ کیت نیست")
        os.makedirs(os.path.join(path, ".kit"), exist_ok=True)
        errf = os.path.join(path, ".kit", "last-start.log")  # kept (the child keeps writing to it; Windows cannot delete an open file)
        fd = os.open(errf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        try:
            kw = dict(cwd=path, env=child_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=fd)
            if os.name == "nt":
                kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                kw["start_new_session"] = True
            try:
                proc = subprocess.Popen([sys.executable, script], **kw)
            except OSError as e:
                raise ValueError("اجرا نشد: %s" % e)
            end = time.time() + 15
            while time.time() < end and not port:
                time.sleep(0.2)
                port = live_port(path)
                if not port and proc.poll() is not None:
                    port = live_port(path) if proc.returncode == 0 else None  # 0 = it found this project's server already running
                    if not port:
                        raise ValueError("پروژه باز نشد: %s" % _last_line(errf))
            if not port:
                proc.kill()  # never leave a half-started server behind (a retry would start a second one)
                raise ValueError("پروژه باز نشد")
        finally:
            os.close(fd)
    remember(path)
    return {"ok": True, "url": _url(port), "port": port}


SLOW["/api/projects/open"] = api_open


@route("/api/projects/forget")
def api_forget(d):
    path = _path(d)
    try:
        with _LOCK:
            save([i for i in load() if _key(i["path"]) != _key(path)])
    except OSError as e:
        raise ValueError("ذخیره نشد: %s" % e)
    return {"ok": True}

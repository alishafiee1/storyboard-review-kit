# -*- coding: utf-8 -*-
"""Review server for review.html. Reads and edits two plain-text files:
  scenario/story.txt     (scenes, dialogue FA + optional en: lines, notes, flags, format-issue notes)
  prompts/prompts.txt    (one complete Flow prompt per image / reference)
Run:  python engine/tools/serve.py [--open]   (or double-click click-for-review.bat)
Port: env PORT if set (exact; error if busy), else the first free one of 8765..8799 (several projects can run at once; nothing is ever killed).
Writes .kit/server.json {pid, port, root, name, started}; if this project already has a live server (/api/whoami), it only prints/opens its URL.
Listens on 127.0.0.1 only and stops by itself ~90 s after the page is closed (then frees the port and removes server.json).
This file is only the HTTP layer; the logic lives in kitcore / story / media / edits / jobs / project (see rodo/storyboard-review-kit/project/architecture.md)."""
import atexit, functools, http.server, json, os, subprocess, sys, threading, time, urllib.parse, urllib.request, webbrowser
from kitcore import Conflict, ENGINE, HIDDEN, IDLE, LOCK, PORT, PORT_BASE, ROOT
from api import handle
from jobs import JOB, SLOW
from project import project
import batch, watch
import settings as kitsettings  # (the star imports below bring in another name «settings»)
from flowname import config
import flow_api

# Older project scripts do «from serve import ROOT, spoken_lines, ...» (serve.py used to hold everything). Keep those names importable from here.
from kitcore import *  # noqa: F401,F403,E402
from story import *  # noqa: F401,F403,E402
from media import *  # noqa: F401,F403,E402
from edits import *  # noqa: F401,F403,E402
from lineedits import *  # noqa: F401,F403,E402
from promptedits import *  # noqa: F401,F403,E402

last_ping, seen_ping = [time.time()], [False]
SERVER_JSON = os.path.join(ROOT, ".kit", "server.json")
BOUND = [None]


def whoami():
    return dict(root=ROOT, name=os.path.basename(ROOT), port=BOUND[0], pid=os.getpid())


def _same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def running_here():
    """The port of a live server of THIS project (from .kit/server.json + /api/whoami), else None. A stale file is ignored."""
    try:
        with open(SERVER_JSON, encoding="utf-8") as fh:
            port = int(json.load(fh)["port"])
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a system proxy
        w = json.load(direct.open("http://127.0.0.1:%d/api/whoami" % port, timeout=1))
        return port if _same(w["root"], ROOT) else None
    except Exception:
        return None


class Server(http.server.ThreadingHTTPServer):
    # http.server turns SO_REUSEADDR on; on Windows that lets a second server bind a port that is already listening, so a busy port would not be noticed
    allow_reuse_address = os.name != "nt"


RESTART = [False]


def request_restart():
    RESTART[0] = True
    threading.Thread(target=lambda: srv.shutdown(), daemon=True).start()


def bind(handler):
    if PORT:
        end = time.time() + (15 if os.environ.get("STORYBOARD_RESTARTED") == "1" else 0)
        while True:
            try:
                return Server(("127.0.0.1", PORT), handler)
            except OSError as e:
                if time.time() < end:
                    time.sleep(0.3)
                    continue
                sys.exit("port %d is busy (%s); free it or unset PORT" % (PORT, e))
    for port in range(PORT_BASE, PORT_BASE + 35):
        try:
            return Server(("127.0.0.1", port), handler)
        except OSError:
            continue
    sys.exit("no free port in %d..%d" % (PORT_BASE, PORT_BASE + 34))


def write_server_json(port):
    os.makedirs(os.path.dirname(SERVER_JSON), exist_ok=True)
    tmp = SERVER_JSON + ".%d.tmp" % os.getpid()
    json.dump(dict(pid=os.getpid(), port=port, root=ROOT, name=os.path.basename(ROOT), started=time.time()), open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, SERVER_JSON)


def remove_server_json():
    try:
        if json.load(open(SERVER_JSON, encoding="utf-8")).get("pid") == os.getpid():
            os.remove(SERVER_JSON)
    except (OSError, ValueError):
        pass


def open_later(url):
    if os.environ.get("STORYBOARD_NO_OPEN") != "1":
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
WATCHING = [False]  # True while the Downloads watcher thread runs (on by default; the settings panel or kit-config.json "watch_downloads": false switches it)


class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):  # the page and its scripts live in engine/, the project data in the project root
        p = urllib.parse.unquote(urllib.parse.urlparse(path).path)
        if p == "/review.html" or p.startswith("/tools/"):
            rel = [x for x in p.split("/") if x and x not in (".", "..")]
            return os.path.join(ENGINE, *rel)
        return super().translate_path(path)

    def send_head(self):  # GET and HEAD of a file: judge the file that would really be opened (Windows short names such as ENV~1, links), and never list a folder
        full = os.path.realpath(self.translate_path(self.path))
        root = os.path.realpath(ROOT)
        rel = os.path.relpath(full, root) if full.startswith(root + os.sep) else os.path.basename(full)
        if os.path.isdir(full) or HIDDEN.search(rel.replace(os.sep, "/").lower()):
            self.send_error(404)
            return None
        return super().send_head()

    def do_HEAD(self):
        if self._host_ok():
            super().do_HEAD()

    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _host_ok(self):
        h = self.headers.get("Host")
        if not h:
            return True
        h = h.strip()
        name = h[1:h.find("]")] if h.startswith("[") and "]" in h else h.rsplit(":", 1)[0] if h.count(":") == 1 else h
        if name.lower() in ("127.0.0.1", "localhost", "::1"):
            return True
        self._json(403, {"error": "forbidden host"})
        return False

    def do_GET(self):
        if not self._host_ok():
            return
        p = self.path.split("?")[0]
        if p == "/api/whoami":
            return self._json(200, whoami())
        if p == "/api/project":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            book = (q.get("book") or ["story"])[0]
            if book not in ("story", "refs"):
                book = "story"
            return self._json(200, project(book=book))
        if p == "/api/imports":
            return self._json(200, dict(imports=watch.recent_imports(), watching=WATCHING[0], downloads=watch.downloads_dir()))
        if p == "/api/batch":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                r = batch.batch_text((q.get("b") or [""])[0])
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            if (q.get("format") or [""])[0] == "text":
                b = r["text"].encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            return self._json(200, r)
        if p == "/api/settings":
            return self._json(200, dict(kitsettings.get(), watching=WATCHING[0]))
        if p in ("/api/imagegen/providers", "/api/imagegen/status"):
            import imagegenapi
            return self._json(200, imagegenapi.providers() if p.endswith("providers") else imagegenapi.status((urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("provider") or [None])[0]))
        if p == "/api/update/status":
            import toolsapi
            return self._json(200, toolsapi.update_status(force="fresh=1" in self.path.partition("?")[2].split("&")))
        if p == "/api/job":
            return self._json(200, JOB)
        if p.startswith("/api/fx/book/"):  # bundled live book-turn preview
            import fxapi
            return fxapi.send_book(self)
        if p == "/api/fx/file":  # the compiled effects preview (only files inside .kit/fx-cache)
            import fxapi
            return fxapi.send_file(self)
        if p.startswith("/api/fx/sample/"):  # the 10-second sample video of an active edit style
            import fxapi
            return fxapi.send_sample(self)
        if p == "/api/sample/file":  # a stored voice sample (only a bare .mp3 name inside the samples folder)
            import samples
            sp = samples.file_path((urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("n") or [""])[0])
            if not sp:
                return self._json(404, {"error": "sample not found"})
            b = open(sp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if p == "/api/projects":
            import projects
            return self._json(200, projects.api_projects({}))
        if p == "/api/tts/estimate":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            d = {}
            for k in ("scene", "image", "id", "model", "book"):
                if k in q and q[k]:
                    d[k] = q[k][0]
            if "langs" in q:
                d["langs"] = [lg.strip() for val in q["langs"] for lg in val.split(",") if lg.strip()]
            import tts
            with LOCK:
                return self._json(200, tts.estimate(d))
        if p.startswith("/api/flow/"):
            res = flow_api.handle_get(p)
            if res is None or (isinstance(res, dict) and res.get("error") == "not found"):
                return self._json(404, {"error": "not found"})
            return self._json(200, res)
        if p == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if p == "/api/help":
            def text(n):
                try:
                    return open(os.path.join(ENGINE if n.startswith("how-to-write") else ROOT, "skills", n), encoding="utf-8").read()
                except OSError:
                    return None
            return self._json(200, {"guide": text("how-to-write-prompts-for-flow.md"), "scripts": text("project-scripts.md")})
        if p == "/api/ping":
            last_ping[0], seen_ping[0] = time.time(), True
            return self._json(200, {"ok": True})
        if HIDDEN.search(urllib.parse.unquote(p)):  # never serve .env, .git, .engine-backup, the server's own sources or temp files
            return self._json(404, {"error": "not found"})
        if p == "/":
            self.send_response(302)
            self.send_header("Location", "/review.html")
            self.end_headers()
            return
        return super().do_GET()

    def do_POST(self):
        if not self._host_ok():
            return
        o = self.headers.get("Origin")  # a web page of another site must not write to the project (the key, the folders)
        if o and urllib.parse.urlparse(o).hostname not in ("127.0.0.1", "localhost", "::1"):
            return self._json(403, {"error": "forbidden origin"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json(400, {"error": "bad size"})
        if n <= 0 or n > (30_000_000 if self.path == "/api/sound/upload" else 4_000_000 if self.path == "/api/scenario/upload" else 200000):
            left = min(n, 8_000_000)  # read the refused body first: closing with unread data resets the connection on Windows and the page never sees the answer
            while left > 0:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)
            return self._json(400, {"error": "bad size"})
        try:
            d = json.loads(self.rfile.read(n).decode("utf-8"))
            if self.path.startswith("/api/flow/"):
                return self._json(200, flow_api.handle_post(self.path, d))
            if self.path in SLOW:
                return self._json(200, SLOW[self.path](d))
            with LOCK:
                return self._json(200, handle(self.path, d))
        except Conflict as e:
            return self._json(409, {"error": str(e)})
        except (ValueError, KeyError, TypeError) as e:
            field = getattr(e, "field", None)  # a scene that is not valid names the part (effects[1].params.count)
            return self._json(400, dict({"error": str(e)}, **({"field": field} if field else {})))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    want_open = "--open" in sys.argv[1:]
    old = running_here()
    if old:
        url = "http://127.0.0.1:%d/review.html" % old
        print("این پروژه همین حالا روی پورت %d باز است" % old, flush=True)
        print(url, flush=True)
        if want_open and os.environ.get("STORYBOARD_NO_OPEN") != "1":
            webbrowser.open(url)
            time.sleep(0.5)
        sys.exit(0)
    srv = bind(functools.partial(H, directory=ROOT))
    BOUND[0] = srv.server_address[1]
    import toolsapi
    toolsapi.RESTART[0] = request_restart
    threading.Thread(target=toolsapi.update_status, daemon=True).start()
    url = "http://127.0.0.1:%d/review.html" % BOUND[0]
    write_server_json(BOUND[0])
    atexit.register(remove_server_json)
    try:
        import projects
        projects.remember(ROOT)
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW("Review: %s :%d" % (os.path.basename(ROOT), BOUND[0]))
        except Exception:
            pass
    print(url, flush=True)
    if want_open:
        open_later(url)

    def watchdog():  # page pings every 5 s; background tabs are slowed down, so wait IDLE s (3x before the first ping)
        while True:
            time.sleep(2)
            if time.time() - last_ping[0] > (IDLE if seen_ping[0] else IDLE * 3):
                srv.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()

    def watcher():  # the page can switch it on and off, so look at the setting on every pass
        while True:
            try:
                WATCHING[0] = kitsettings.watch_enabled()
                if WATCHING[0]:
                    watch.run_once(settle=1.0)
            except Exception as e:  # a bad file or a busy disk must not stop the watcher
                print("watch:", e, file=sys.stderr, flush=True)
            time.sleep(3.0)

    threading.Thread(target=watcher, daemon=True).start()
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
        remove_server_json()
    if RESTART[0]:
        kw = dict(creationflags=0x00000008 | 0x00000200) if os.name == "nt" else dict(start_new_session=True)
        subprocess.Popen([sys.executable, os.path.abspath(__file__)] + [a for a in sys.argv[1:] if a != "--open"], cwd=ROOT,
                         env=dict(os.environ, PORT=str(BOUND[0]), STORYBOARD_NO_OPEN="1", STORYBOARD_RESTARTED="1"),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        sys.exit(0)
    print("stopped (page closed)", flush=True)

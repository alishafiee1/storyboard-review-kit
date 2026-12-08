# -*- coding: utf-8 -*-
"""End-to-end tests of the review page + server, in a real browser (Playwright, using the Edge/Chrome already installed).
  pip install playwright                       (once; no browser download needed)
  python tools/tests/run.py                    run everything
  python tools/tests/run.py edit_dialogue fab  run only tests whose name contains one of these words
  python tools/tests/run.py --update-baseline  rewrite tools/tests/baseline/* from the current page (do this ONLY when the page is meant to look different)
Every test builds a fresh throw-away project in a temp folder (fixture/ + the tools of this checkout), starts its own server on a free port and
never touches a real project. Nothing here calls a paid service. This folder is not part of the engine (ENGINE.txt) and is not sent to projects."""
import argparse, contextlib, glob, json, os, re, shutil, socket, struct, subprocess, sys, tempfile, time, traceback, urllib.error, urllib.request, zlib

# The tests never use a real key (so they behave the same on every computer and can never spend money); the page only needs to see «a key exists».
os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = os.path.dirname(os.path.dirname(HERE))  # engine/
KIT = os.path.dirname(ENG)  # the repo (= a project root)
FIX, BASE = os.path.join(HERE, "fixture"), os.path.join(HERE, "baseline")
UPDATE = False
TESTS = []


def png():
    def ch(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xc9\x82\x2b" * 16 for _ in range(9))
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 16, 9, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


def build_project(root):
    """A small complete project: fixture texts, pictures, a few silent audio files, and the tools of this checkout."""
    for f in ("click-for-review.bat", "ENGINE.txt"):
        if os.path.exists(os.path.join(KIT, f)):
            shutil.copy2(os.path.join(KIT, f), root)
    shutil.copytree(ENG, os.path.join(root, "engine"), ignore=shutil.ignore_patterns("tests", "__pycache__"))
    for d, src in (("scenario", "story.txt"), ("prompts", "prompts.txt"), ("prompts", "video-prompts.txt"), ("voices", "catalog.txt")):
        os.makedirs(os.path.join(root, d), exist_ok=True)
        shutil.copy2(os.path.join(FIX, src), os.path.join(root, d, src))
    for rel in ("images/scenes/IMG001_start.png", "images/scenes/IMG002_sign.png", "images/scenes/IMG003_sea.png", "images/refs/CH/CH_ALI.png"):
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        open(os.path.join(root, rel), "wb").write(png())
    now = time.time()
    for rel in ("images/scenes/IMG001_start.png", "images/scenes/IMG002_sign.png", "images/scenes/IMG003_sea.png"):
        os.utime(os.path.join(root, rel), (now - 100, now - 100))
    open(os.path.join(root, "images/scenes/IMG001_start_a1b2c3.png"), "wb").write(png())  # the same picture asked for again: a second version
    if shutil.which("ffmpeg"):
        for lg in ("fa", "en"):
            os.makedirs(os.path.join(root, "audio", lg), exist_ok=True)
            for id_ in ("IMG001_1", "IMG001_2"):
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", "0.4",
                                os.path.join(root, "audio", lg, id_ + ".mp3")], check=True)
            for k, tag in enumerate(("eleven-v3", "eleven-v4")):  # the same line made again by two other models
                dst = os.path.join(root, "audio", lg, "IMG001_1.%s.mp3" % tag)
                shutil.copy2(os.path.join(root, "audio", lg, "IMG001_1.mp3"), dst)
                os.utime(dst, (now + 10 + k, now + 10 + k))


class Proj:
    """A temp project + its server. .root, .url; helpers to read what the page wrote to disk."""

    def __init__(self, name="proj", ai_mock=False, env=None):
        self.tmp = tempfile.mkdtemp(prefix="srk-test-")
        self.root = os.path.join(self.tmp, name)
        os.makedirs(self.root)
        build_project(self.root)
        with contextlib.closing(socket.socket()) as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = "http://127.0.0.1:%d" % self.port
        stub = os.path.join(self.tmp, "update_stub.py")
        with open(stub, "w", encoding="utf-8") as f:
            f.write("import sys, os\nif '--check' in sys.argv:\n    print('installed: 1.0.0 | latest: 1.1.0')\nelse:\n    open(os.path.join('engine', 'stub-mark.txt'), 'a').write('x')\n    print('Updated 3 files')\n")
        self.mock_file = os.path.join(self.tmp, "ai-mock.json")
        self.set_mock({})
        extra_env = env
        env = dict(os.environ, PORT=str(self.port), IDLE_SECONDS="3600", PYTHONIOENCODING="utf-8", STORYBOARD_NO_WATCH="1", STORYBOARD_NO_UPDATE_CHECK="1", STORYBOARD_IMAGEGEN_MOCK="1",
                   **({"STORYBOARD_AI_MOCK": "1", "STORYBOARD_AI_MOCK_FILE": self.mock_file} if ai_mock else {}),
                   STORYBOARD_NO_OPEN="1", STORYBOARD_UPDATE_SCRIPT=stub,
                   STORYBOARD_HOME=os.path.join(self.tmp, "home"))
        env.update(extra_env or {})
        self.proc = subprocess.Popen([sys.executable, os.path.join(self.root, "engine", "tools", "serve.py")], cwd=self.root, env=env,
                                     stdout=subprocess.DEVNULL, stderr=open(os.path.join(self.tmp, "server.log"), "wb"))  # a file: a pipe nobody reads can fill up and freeze the server
        end = time.time() + 30  # a busy Windows machine needs more than a few seconds to start Python
        while True:
            try:
                urllib.request.urlopen(self.url + "/api/ping", timeout=1)
                break
            except OSError:
                if self.proc.poll() is None and time.time() < end:
                    time.sleep(0.1)
                    continue
                log = open(os.path.join(self.tmp, "server.log"), "rb").read().decode("utf-8", "ignore")[-400:]
                self.close()
                raise RuntimeError("server did not start: " + log)

    def set_mock(self, replies):
        """Canned AI replies per job ({job: text or [texts]}) for a server started with ai_mock."""
        with open(self.mock_file, "w", encoding="utf-8") as f:
            json.dump(replies, f, ensure_ascii=False)

    def read(self, rel):
        p = os.path.join(self.root, *rel.split("/"))
        for _ in range(40):  # on Windows the server's atomic replace can lock the file for a moment
            try:
                return open(p, encoding="utf-8").read().replace("\r\n", "\n") if os.path.exists(p) else ""
            except PermissionError:
                time.sleep(0.05)
        raise PermissionError(p)

    def story(self):
        return self.read("scenario/story.txt")

    def wait(self, rel, text, absent=False, secs=6):
        """Wait until the file contains (or, with absent, no longer contains) text."""
        for _ in range(int(secs * 20)):
            if (text in self.read(rel)) != absent:
                return
            time.sleep(0.05)
        raise AssertionError("%s %s %r\n---\n%s" % (rel, "still has" if absent else "never got", text, self.read(rel)[:1500]))

    def wait_in(self, marker, text, absent=False, secs=6):
        """Like wait(), but only inside the block that starts with the marker line (e.g. [IMG002])."""
        def block():
            m = re.search(r"^%s\n(.*?)(?=^\[IMG|^===|\Z)" % re.escape(marker), self.story(), re.S | re.M)
            return m.group(1) if m else ""
        for _ in range(int(secs * 20)):
            if (text in block()) != absent:
                return
            time.sleep(0.05)
        raise AssertionError("%s block %s %r\n---\n%s" % (marker, "still has" if absent else "never got", text, block()))

    def api(self, path, body=None):
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8") or "null")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8") or "null")

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)


def settle(page, secs=4):
    """After a save the page fetches the project and re-draws itself (RELOADS counts those); wait for that before the next click,
    otherwise the click lands on elements that are about to be replaced."""
    try:
        page.wait_for_function("window.__kit.S.RELOADS>%d" % page._reloads, timeout=secs * 1000)
    except Exception:
        pass
    page._reloads = page.evaluate("window.__kit.S.RELOADS")
    page.wait_for_timeout(250)


def at(page, bid):
    """Show one picture. The page shows one at a time; a link like review.html#IMG002 (the address) is how a test (or a bookmark) goes to it."""
    page.evaluate("id => { location.hash = id }", bid)
    page.wait_for_selector('.blk.on[data-bid="%s"]' % bid)
    page.wait_for_timeout(200)


def atb(page, n):
    """Show block number n (the page keeps all blocks as #b0, #b1 ...; only the shown one is visible)."""
    bid = page.evaluate("n => document.querySelector('#b' + n).dataset.bid", n)
    at(page, bid)


def en(page, on=True):
    """The فا / EN pill: show (and play) the English lines."""
    if page.evaluate("document.querySelector('#showEN').checked") != on:
        page.click("#lang")
        settle(page)


def drawer(page, panel=None):
    """Open the paper drawer (and one of its panels; «spk» is the voices dialog)."""
    if panel == "spk":
        return voices_dlg(page)
    if not page.evaluate("document.body.classList.contains('dopen')"):
        page.click("#menuBtn")
    if panel:
        if page.is_visible("#dback"):
            page.click("#dback")
        page.click("#dmenu [data-panel=%s]" % panel)
        page.wait_for_selector("#drawer .dpanel:not([hidden])")


def voices_dlg(page, tab=None):
    """Open the voices dialog (through the menu if needed) and optionally one of its tabs."""
    if not page.is_visible("dialog.vdlg[open]"):
        if not page.evaluate("document.body.classList.contains('dopen')"):
            page.click("#menuBtn")
        if page.is_visible("#dback"):
            page.click("#dback")
        page.click("#dmenu [data-panel=spk]")
        page.wait_for_selector("dialog.vdlg[open]")
    if tab:
        page.click("[data-vtab=%s]" % tab)
        page.wait_for_selector('.vpane[data-pane=%s]:not([hidden])' % tab)


def tools_dlg(page, tab=None):
    """Open the tools dialog (through the menu if needed) and optionally one of its tabs."""
    if not page.is_visible("#toolsDlg[open]"):
        if not page.evaluate("document.body.classList.contains('dopen')"):
            page.click("#menuBtn")
        if page.is_visible("#dback"):
            page.click("#dback")
        page.click("#dmenu [data-panel=tools]")
        page.wait_for_selector("#toolsDlg[open]")
    if tab:
        page.click("#toolsDlg [data-vtab=%s]" % tab)
        page.wait_for_selector('#toolsDlg .vpane[data-pane=%s]:not([hidden])' % tab)


def close_vdlg(page):
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.vdlg", state="detached")


def _unk_idx(page):
    return page.evaluate("[...document.querySelectorAll('dialog.vdlg .vcard select[data-st]')].findIndex(s => s.value === 'عصبانی')")


def undrawer(page):
    page.keyboard.press("Escape")
    page.wait_for_function("!document.body.classList.contains('dopen')")


def more(page):
    """Open the picture «⋯» menu of the picture on show."""
    page.click(".blk.on figure.shot [data-pact='more']")
    page.wait_for_selector(".blk.on figure.shot .pop.menu:not([hidden])")


def smore(page):
    """Open the scene «⋯» menu of the current block."""
    page.click(".blk.on .pghead [data-smore]")
    page.wait_for_selector(".blk.on .pghead .pop.menu:not([hidden])")


def gsmore(page, sid):
    """Open the «⋯» menu of a scene header in the gallery (moving scenes and adding pictures/scenes live there)."""
    page.evaluate("location.hash = 'gallery'")
    page.wait_for_selector("#gallery .gsec[data-scene=%s] [data-smore]" % sid)
    page.click("#gallery .gsec[data-scene=%s] [data-smore]" % sid)
    page.wait_for_selector("#gallery .gsec[data-scene=%s] .pop.menu:not([hidden])" % sid)
    return "#gallery .gsec[data-scene=%s] .pop.menu" % sid


def ask_ok(page, needle=None):
    """Wait for our paper <dialog class="dlg ask"> and accept it."""
    page.wait_for_selector("dialog.ask[open]")
    txt = page.inner_text("dialog.ask")
    if needle:
        assert needle in txt, txt
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_selector("dialog.ask", state="detached")
    return txt


def label(page):
    return page.inner_text(".blk.on .slabel")


def use_story(proj, page, name="story-legacy.txt"):
    """Swap the project's story.txt for another fixture (the server re-reads it on every request) and reload the page."""
    shutil.copy2(os.path.join(FIX, name), os.path.join(proj.root, "scenario", "story.txt"))
    page.evaluate("history.replaceState(null, '', '#review')")  # the old address may name a picture the new story does not have (that would open the gallery)
    page.reload()
    page.wait_for_selector(".blk.on")
    page._reloads = 0


def story_bytes(proj):
    with open(os.path.join(proj.root, "scenario", "story.txt"), "rb") as f:
        return f.read()


def test(fn):
    TESTS.append(fn)
    return fn


def norm(html):
    """Page HTML without the parts that change between runs (file timestamps)."""
    html = re.sub(r"[۰-۹]{4}/[۰-۹]{1,2}/[۰-۹]{1,2}", "DATE", html)  # the voice list's date is «today»
    return re.sub(r"\?v=\d+", "?v=0", html).strip() + "\n"


def baseline(name, text):
    p = os.path.join(BASE, name)
    if UPDATE:
        os.makedirs(BASE, exist_ok=True)
        open(p, "w", encoding="utf-8", newline="\n").write(text)
        return
    assert os.path.exists(p), "no baseline %s (run with --update-baseline on a known-good version)" % name
    want = open(p, encoding="utf-8").read()
    if want != text:
        open(os.path.join(tempfile.gettempdir(), "srk-diff-" + name), "w", encoding="utf-8", newline="\n").write(text)
        a, b = want.split("\n"), text.split("\n")
        i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
        raise AssertionError("baseline %s differs at line %d:\n  want: %s\n  got : %s\n(full output: %s)" % (
            name, i + 1, (a[i] if i < len(a) else "<end>")[:300], (b[i] if i < len(b) else "<end>")[:300],
            os.path.join(tempfile.gettempdir(), "srk-diff-" + name)))


def open_page(browser, proj, errors, wait_ready=True):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="fa-IR")
    ctx.add_init_script("try { localStorage.getItem('showEN') === null && localStorage.setItem('showEN', '0') } catch (e) {}")  # the older tests start in Persian; en_on_by_default checks the real default
    page = ctx.new_page()
    page.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
    page.on("console", lambda m: errors.append("console.error: %s" % m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    page.on("response", lambda r: errors.append("HTTP %d %s" % (r.status, r.url)) if r.status >= 400 and not r.url.endswith("favicon.ico") else None)
    page._dialogs = []
    page._errors = errors
    page.on("dialog", lambda d: (page._dialogs.append(d.message), d.accept(d.default_value) if d.type == "prompt" else d.accept()))
    page.goto(proj.url + "/review.html#review")  # no address = the gallery; #review = the spread on the first picture
    page._reloads = 0
    if wait_ready:
        page.wait_for_selector(".blk.on")
    return page


# ---------------------------------------------------------------- the tests: every one gets (proj, page)
@test
def page_title_has_project_name(proj, page):
    """The tab title carries the project folder name."""
    page.wait_for_function("document.title.indexOf('بازبینی') > 0 && document.title.indexOf('·') > 0")
    assert page.title() == os.path.basename(proj.root) + " · بازبینی", page.title()


@test
def load_and_snapshot(proj, page):
    """The page loads, shows ONE picture at a time (all blocks are in the page, one is on show), and what it draws is exactly what the known-good version drew."""
    assert page.locator("section[data-scene]").count() == 3
    assert page.locator("figure.shot").count() == 4
    assert page.locator(".it.sp").count() == 4
    assert page.locator(".blk").count() == 4 and page.locator(".blk.on").count() == 1 and page.locator(".blk:visible").count() == 4  # v2.4: every picture is a page of one scrolling list
    assert page.inner_text("#pos").strip() == "۱ / ۴" and page.evaluate("document.fonts.check('16px Vazirmatn')")
    en(page)
    page.wait_for_selector(".blk .en", state="attached")
    page.wait_for_timeout(300)
    baseline("list-en.html", norm(page.inner_html("#list")))
    en(page, False)
    page.wait_for_timeout(300)
    baseline("list-fa.html", norm(page.inner_html("#list")))
    baseline("bar.html", norm(page.inner_html("#bar")))
    baseline("footer.html", norm(page.inner_html("#foot")))
    drawer(page)
    baseline("drawer-menu.html", norm(page.inner_html("#dmenu")))
    voices_dlg(page)
    baseline("speakers.html", norm(page.inner_html("dialog.vdlg")))
    close_vdlg(page)
    code, data = proj.api("/api/project")
    data.pop("time", None)
    data["tts"].pop("updated", None)  # file time of voice-config.json
    data["scenes"] = json.loads(re.sub(r"\?v=\d+", "?v=0", json.dumps(data["scenes"], ensure_ascii=False)))
    baseline("project.json", json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def typein(page, text):
    """In-place editing: the clicked element is the editor - select its text and type over it."""
    page.wait_for_selector(".v.editing")
    page.keyboard.press("Control+A")
    page.keyboard.type(text)


@test
def inline_edit_same_look(proj, page):
    atb(page, 1)
    sel = "#b1 .it.sp .fa .v >> nth=0"
    js = "e => { const c = getComputedStyle(e), r = e.getBoundingClientRect(); return [c.fontFamily, c.fontSize, c.color, c.backgroundColor, r.height] }"
    page.mouse.move(0, 0)
    before = page.eval_on_selector(sel, js)
    page.click(sel)
    page.wait_for_selector(".v.editing")
    page.mouse.move(0, 0)
    after = page.eval_on_selector(sel, js)
    assert before[:4] == after[:4] and abs(before[4] - after[4]) <= 2, (before, after)
    assert page.eval_on_selector(sel, "e => e.isContentEditable")
    page.keyboard.press("Control+A")
    page.keyboard.type("متن درجا")
    page.locator("h1, body").first.click(position={"x": 2, "y": 2})
    proj.wait("scenario/story.txt", "| متن درجا")
    settle(page)
    before = proj.story()
    page.click(sel)
    typein(page, "ذخیره نشود")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert proj.story() == before and page.locator(".v.editing").count() == 0
    assert "متن درجا" in page.inner_text(sel)


@test
def inline_edit_undo(proj, page):
    atb(page, 1)
    orig = proj.story()
    sel = "#b1 .it.sp .fa .v >> nth=0"
    page.click(sel)
    typein(page, "متن برگشتنی")
    page.locator("h1, body").first.click(position={"x": 2, "y": 2})
    proj.wait("scenario/story.txt", "| متن برگشتنی")
    settle(page)
    page.wait_for_function("!document.querySelector('#bUndo').disabled")
    page.keyboard.press("Control+z")
    page.wait_for_function("document.querySelector('#bUndo').disabled || true")
    for _ in range(50):
        if proj.story() == orig:
            break
        page.wait_for_timeout(100)
    assert proj.story() == orig


@test
def inline_paste_plain(proj, page):
    atb(page, 1)
    page.click("#b1 .it.sp .fa .v >> nth=0")
    page.wait_for_selector(".v.editing")
    page.keyboard.press("Control+A")
    page.evaluate("""() => { const d = new DataTransfer(); d.setData('text/html', '<b style="color:red">درشت</b>'); d.setData('text/plain', 'ساده');
      document.querySelector('.v.editing').dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true})); }""")
    assert page.inner_text(".v.editing") == "ساده"
    assert page.locator(".v.editing b").count() == 0
    page.keyboard.press("Escape")


@test
def inline_speaker_tab_completes(proj, page):
    atb(page, 1)
    name = page.eval_on_selector("#b1 .it.sp .nm >> nth=0", "e => e.dataset.old")
    page.click("#b1 .it.sp .nm >> nth=0")
    page.wait_for_selector(".v.editing")
    page.keyboard.press("Control+A")
    page.keyboard.type(name[:1])
    page.keyboard.press("Tab")
    assert page.inner_text(".v.editing").startswith(name[:1])
    page.keyboard.press("Escape")


@test
def edit_dialogue(proj, page):
    atb(page, 3)
    assert "voice-stale" not in proj.story().split("=== scene-02")[1]
    page.click("#b3 .it.sp .fa .v >> nth=0")
    typein(page, "متن تازهٔ راوی")
    page.keyboard.press("Enter")
    proj.wait("scenario/story.txt", "say: راوی (آهسته) | متن تازهٔ راوی")
    assert "voice-stale: fa" in proj.story().split("=== scene-02")[1]  # a changed line makes that scene's voice out of date
    page.wait_for_selector("text=متن تازهٔ راوی")


@test
def edit_cancel_with_escape(proj, page):
    atb(page, 1)
    before = proj.story()
    page.click("#b1 .it.sp .fa .v >> nth=0")
    typein(page, "چیزی که نباید ذخیره شود")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert proj.story() == before and page.locator(".v.editing").count() == 0


@test
def edit_env_and_act(proj, page):
    atb(page, 1)
    page.click(".blk.on .env .v >> nth=0")
    typein(page, "محیط تازه")
    page.keyboard.press("Enter")
    proj.wait("scenario/story.txt", "env: محیط تازه")
    settle(page)
    page.click(".blk.on .it.act .v >> nth=0")
    typein(page, "توضیح تازه")
    page.keyboard.press("Enter")
    proj.wait("scenario/story.txt", "act: توضیح تازه")


@test
def one_add_bar_and_right_grip(proj, page):
    at(page, "IMG001")
    assert page.locator(".blk.on .addbar").count() == 1
    assert page.evaluate("(()=>{const b=document.querySelector('.blk.on .addbar'),its=document.querySelectorAll('.blk.on .it');return !!(its[its.length-1].compareDocumentPosition(b)&4)})()")
    it = page.locator(".blk.on .it").first
    grip = it.locator(".lt-b.grip").first
    assert float(grip.evaluate("e=>getComputedStyle(e).opacity")) > 0.3
    g, r = grip.bounding_box(), it.bounding_box()
    assert g["x"] + g["width"] >= r["x"] + r["width"] - 40
    grip.click()
    page.wait_for_selector(".blk.on .lmw .menu:not([hidden])")


@test
def add_and_delete_dialogue(proj, page):
    atb(page, 2)
    page.click("#b2 .addbar button[data-add=say] >> nth=-1")
    page.fill(".cmp input.nm", "علی")
    page.fill(".cmp textarea", "دیالوگ اضافه‌شده")
    page.press(".cmp textarea", "Enter")
    proj.wait("scenario/story.txt", "say: علی | دیالوگ اضافه‌شده")
    page.wait_for_selector("text=دیالوگ اضافه‌شده")
    settle(page)
    page.locator(".it.sp", has_text="دیالوگ اضافه‌شده").locator("[data-del]").click()
    ask_ok(page, "حذف")
    proj.wait("scenario/story.txt", "دیالوگ اضافه‌شده", absent=True)


@test
def move_line_and_voice_resolves(proj, page):
    """Moving a line with ↑/↓ or drag keeps its id: so voice still resolves/plays, and Ctrl+Z restores."""
    at(page, "IMG001")
    settle(page)
    say1 = page.locator("#b1 .it.sp", has_text="این علیه")
    say2 = page.locator("#b1 .it.sp", has_text="این دیگه از کجا")
    assert say1.count() == 1 and say2.count() == 1
    ab1 = say1.locator(".ab[data-lg=fa]")
    orig_src = ab1.get_attribute("data-src")
    assert orig_src and "IMG001" in orig_src

    # 1. Move second line UP using ↑ button in grip menu
    say2.locator(".grip").click()
    page.wait_for_selector(".pop.menu:not([hidden]) [data-lmv='-1']")
    page.click(".pop.menu:not([hidden]) [data-lmv='-1']")

    proj.wait_in("[IMG001]", "این دیگه از کجا")
    settle(page)
    st = proj.story()
    assert st.index("این دیگه از کجا") < st.index("این علیه"), "second line moved before first line"

    # Voice button still resolves and matches the line
    say1_after = page.locator("#b1 .it.sp", has_text="این علیه")
    assert say1_after.locator(".ab[data-lg=fa]").get_attribute("data-src") == orig_src

    # 2. Move line DOWN past end of picture onto neighbor picture (IMG002)
    say1_after.locator(".grip").click()
    page.wait_for_selector(".pop.menu:not([hidden]) [data-lmv='1']")
    page.click(".pop.menu:not([hidden]) [data-lmv='1']")

    proj.wait_in("[IMG002]", "این علیه")
    settle(page)
    st2 = proj.story()
    assert st2.index("[IMG002]") < st2.index("این علیه")

    # Voice still resolves in the new picture!
    at(page, "IMG002")
    settle(page)
    say1_in_b2 = page.locator("#b2 .it.sp", has_text="این علیه")
    assert say1_in_b2.locator(".ab[data-lg=fa]").get_attribute("data-src") == orig_src

    # 3. Ctrl+Z undo restores previous file bytes
    page.keyboard.press("Control+z")
    proj.wait_in("[IMG002]", "این علیه", absent=True)
    proj.wait_in("[IMG001]", "این علیه")
    settle(page)
    st3 = proj.story()
    assert st3.index("این دیگه از کجا") < st3.index("این علیه")

    # Second undo restores initial order
    page.keyboard.press("Control+z")
    settle(page)
    st4 = proj.story()
    assert st4.index("این علیه") < st4.index("این دیگه از کجا")


@test
def add_translation(proj, page):
    en(page)
    at(page, "IMG002")
    page.wait_for_selector(".blk.on [data-aden]")
    page.click(".blk.on [data-aden] >> nth=0")
    page.fill(".ie textarea", "A new translation")
    page.press(".ie textarea", "Enter")
    proj.wait("scenario/story.txt", "en: A new translation")


@test
def change_speaker_and_tone(proj, page):
    atb(page, 1)
    page.click("#b1 .it.sp .nm >> nth=0")
    page.click("#b1 .it.sp .tn >> nth=0")
    typein(page, "آهسته")
    page.keyboard.press("Enter")
    proj.wait("scenario/story.txt", "say: راوی (آهسته) | این علیه.")


@test
def unknown_tone_is_flagged(proj, page):
    page.wait_for_selector(".msg.tonewarn")
    assert page.locator(".msg.tonewarn").count() == 1 and "عصبانی" in page.inner_text(".msg.tonewarn")
    voices_dlg(page, "spk")
    page.wait_for_selector("dialog.vdlg select[data-st]")
    i = _unk_idx(page)
    assert i >= 0
    page.locator("dialog.vdlg select[data-st]").nth(i).select_option("آهسته")
    proj.wait("scenario/story.txt", "| aura-2-thalia-en | آهسته")
    page.wait_for_function("!document.querySelector('.msg.tonewarn')")


@test
def status_and_note(proj, page):
    """The note is in the pencil popover of the picture on show; Enter saves it; the old text buttons are gone."""
    at(page, "IMG002")
    f = "figure.shot[data-id=IMG002]"
    for gone in ("[data-m=ok]", "[data-m=redo]", "[data-nt]"):
        assert page.locator(f + " " + gone).count() == 0, gone + " buttons were removed from the page"
    assert page.get_attribute(f + " textarea.nt", "placeholder").startswith("یادداشت برای این صحنه")
    assert page.is_hidden(f + " .nbox") and "has" not in (page.get_attribute("#bNote", "class") or "")
    page.click("#bNote")
    page.wait_for_selector(f + " dialog.nbox[open]")
    page.fill(f + " textarea.nt", "یادداشت تست")
    page.press(f + " textarea.nt", "Enter")
    proj.wait_in("[IMG002]", "note: یادداشت تست")
    settle(page)
    assert page.is_hidden(f + " .nbox"), "Enter saves and closes the note dialog"
    assert page.locator("#bNote.has").count() == 1, "a picture with a note shows the pencil in the accent colour"
    page.click("#bNote")
    page.fill(f + " textarea.nt", "")
    page.mouse.click(5, 5)  # a click on the backdrop saves and closes the dialog
    proj.wait_in("[IMG002]", "note:", absent=True)
    assert page.is_hidden(f + " .nbox")


@test
def note_dialog_centered_and_closes_on_save(proj, page):
    """The shot note is a floating dialog in the middle of the viewport (not stuck at 0,0), and the ذخیره button closes it; also at 390px."""
    at(page, "IMG002")
    f = "figure.shot[data-id=IMG002]"
    for w, h in ((1280, 800), (390, 844)):
        page.set_viewport_size({"width": w, "height": h})
        page.click("#bNote" if w > 600 else "[data-fwd=bNote]")
        page.wait_for_selector(f + " dialog.nbox[open]")
        b = page.locator(f + " dialog.nbox").bounding_box()
        assert b["x"] > 5 and b["y"] > 5 and b["x"] + b["width"] <= w + 1 and b["y"] + b["height"] <= h + 1, b
        assert abs((b["x"] + b["width"] / 2) - w / 2) < 3 and abs((b["y"] + b["height"] / 2) - h / 2) < 3, (w, b)
        page.fill(f + " textarea.nt", "نت %d" % w)
        page.click(f + " dialog.nbox [data-sn]")
        proj.wait_in("[IMG002]", "note: نت %d" % w)
        page.wait_for_selector(f + " dialog.nbox", state="hidden")


@test
def edit_advice_fx(proj, page):
    assert page.locator("[data-sfx], .fxs").count() == 0, "the whole-scene edit box was removed (each picture has its own edit)"
    at(page, "IMG003")
    page.click("#bNote")
    page.fill("figure.shot[data-id=IMG003] .nbox textarea.fx", "زوم سریع")
    page.press("figure.shot[data-id=IMG003] .nbox textarea.fx", "Enter")
    proj.wait("scenario/story.txt", "fx: زوم سریع")


@test
def prompts_save(proj, page):
    """The prompt card: references on top, a big textarea, بستن / رونوشت / ذخیره; Esc and the close button ask first when something is unsaved."""
    at(page, "IMG003")
    page.click("#bPrompt")
    dlg = "dialog.pm"
    page.wait_for_selector(dlg + "[open]")
    assert "پرامپت تصویر" in page.inner_text(dlg + " h3") and "قابل ویرایش" in page.inner_text(dlg + " .sub")
    assert page.locator(dlg + " .prefs [data-attach=IMG003]").count() == 1 and page.locator(dlg + " .prefs .chip").count() >= 2
    box = page.locator(dlg).bounding_box()
    assert 700 <= box["width"] <= 780 and 480 <= box["height"] <= 580, box
    assert page.input_value(dlg + " textarea") == "[REFS TO ATTACH: STYLE_ANCHOR| CH_ALI]\nPrompt of picture 3."
    page.keyboard.press("Escape")  # nothing changed: Esc just closes
    page.wait_for_selector(dlg, state="detached")
    page.click("#bPrompt")
    page.fill(dlg + " textarea", "[REFS TO ATTACH: STYLE_ANCHOR| CH_ALI]\nA brand new prompt.")
    assert page.locator(dlg + " [data-psave].dirty").count() == 1
    page.keyboard.press("Escape")  # unsaved: the page asks with a paper dialog
    ask_ok(page, "ذخیره‌نشده")
    page.wait_for_selector(dlg, state="detached")
    assert "A brand new prompt." not in proj.read("prompts/prompts.txt")
    page.click("#bPrompt")
    page.fill(dlg + " textarea", "[REFS TO ATTACH: STYLE_ANCHOR| CH_ALI]\nA brand new prompt.")
    page.click(dlg + " [data-pcopy]")
    page.wait_for_function("document.querySelector('dialog.pm [data-pcopy]').textContent.includes('کپی شد')")
    page.click(dlg + " [data-psave]")
    proj.wait("prompts/prompts.txt", "A brand new prompt.")
    proj.wait("scenario/story.txt", "image-stale: yes")
    settle(page)
    assert page.locator(dlg + " [data-psave].dirty").count() == 0
    page.click(dlg + " [data-pclose]")
    page.wait_for_selector(dlg, state="detached")
    at(page, "IMG002")
    page.click("#bVprompt")
    assert "پرامپت ویدیو" in page.inner_text(dlg + " h3") and page.locator(dlg + " .prefs").count() == 0
    page.fill(dlg + " textarea", "[START FRAME: IMG002]\nA video prompt.")
    page.click(dlg + " [data-psave]")
    proj.wait("prompts/video-prompts.txt", "A video prompt.")
    settle(page)
    page.click(dlg + " [data-pclose]")
    assert proj.api("/api/prompt", {"id": "IMG003", "old": "stale text", "new": "x"})[0] == 409


@test
def format_issue_flag(proj, page):
    atb(page, 1)
    page.click(".blk.on .it.sp [data-fl] >> nth=0")
    ask_ok(page)
    proj.wait("scenario/story.txt", "format-issue:")
    page.wait_for_selector(".blk.on .issue")
    page.click(".blk.on .issue [data-clr] >> nth=0")
    proj.wait("scenario/story.txt", "format-issue:", absent=True)
    settle(page)
    page.click("#bFlag")  # the flag in the top bar marks the picture itself
    ask_ok(page)
    proj.wait("scenario/story.txt", "format-issue:")
    page.wait_for_selector(".blk.on figure.shot .issue")
    page.click(".blk.on figure.shot .issue [data-clr]")
    proj.wait("scenario/story.txt", "format-issue:", absent=True)


@test
def drawer_panels_filter_search_jump(proj, page):
    """The drawer replaces the old tabs: references, scene list (jump), filter, search, speed, voices; ‹ goes back, Esc and the dimmed page close it."""
    drawer(page)
    assert page.locator("#dmenu .drow").count() == 9 and page.is_hidden("#dback")
    labels = page.locator("#dmenu .rt").all_inner_texts()
    assert labels[:2] == ["فیلتر و جست‌وجو", "نسخه و آرشیو"] and "کپی پرامپت‌های دسته" not in labels
    drawer(page, "filter")
    assert page.locator("#fopts [data-filter]").count() == 0
    page.fill("#q", "قهوه")  # search in the lines, speakers and notes
    page.wait_for_timeout(200)
    assert page.locator(".blk:not(.hide)").count() == 1 and page.get_attribute(".blk.on", "data-bid") == "IMG001"
    assert page.locator("#fopts [data-qf]").count() >= 2
    assert any(ch in page.inner_text("#fopts [data-qf]:has-text('دیالوگ فارسی'), #fopts [data-qf]:has-text('توضیح تصویر')") for ch in "۱۲۳۴۵۶۷۸۹")
    assert page.locator("#fopts h4:text-is('وضعیت')").count() == 0
    page.fill("#q", "picture 2")
    page.wait_for_timeout(200)
    assert page.locator("#fopts [data-qf=prompt]").count() == 1 and page.locator(".blk:not(.hide)").count() >= 1
    page.click("#fopts [data-qf=prompt]")
    assert "sel" in page.get_attribute("#fopts [data-qf=prompt]", "class")
    page.fill("#q", "")
    assert page.locator("#fopts [data-qf]").count() == 0
    assert page.locator(".blk:not(.hide)").count() == 4
    page.click("#dback")
    page.click("[data-panel=spk]")
    page.wait_for_selector("dialog.vdlg[open]")
    assert page.locator('dialog.vdlg .vpane[data-pane=spk] .vcard').count() >= 3
    assert not page.evaluate("document.body.classList.contains('dopen')")
    close_vdlg(page)
    drawer(page)
    page.mouse.click(100, 400)  # the dimmed page
    page.wait_for_function("!document.body.classList.contains('dopen')")


@test
def lightbox(proj, page):
    """A reference chip in the prompt card opens the big picture above the card; Esc closes only the picture."""
    at(page, "IMG001")
    page.click("#bPrompt")
    page.click("dialog.pm .prefs button.chip.ref >> nth=0")
    page.wait_for_selector("#lb", state="visible")
    page.keyboard.press("Escape")
    page.wait_for_selector("#lb", state="hidden")
    assert page.locator("dialog.pm[open]").count() == 1
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.pm", state="detached")


@test
def transport_and_keyboard(proj, page):
    """Prev / play / next under the picture, the thin progress and the time in Persian digits; Space plays; ← → move between pictures."""
    play = page.locator("#play")
    assert play.get_attribute("aria-label") == "پخش خودکار" and page.locator("#play svg").count() == 2
    box = play.bounding_box()
    assert abs(box["width"] - box["height"]) < 1 and box["width"] >= 30
    assert re.fullmatch(r"[۰-۹]:[۰-۹]{2} / [۰-۹]:[۰-۹]{2}", page.inner_text("#ttime").strip()), page.inner_text("#ttime")
    play.click()
    page.wait_for_function("document.querySelector('#play').classList.contains('playing')")
    assert play.get_attribute("aria-label") == "توقف پخش"
    play.click()
    page.wait_for_function("!document.querySelector('#play').classList.contains('playing')")
    page.keyboard.press("Space")  # the space bar plays too
    page.wait_for_function("document.querySelector('#play').classList.contains('playing')")
    page.keyboard.press("Space")
    assert page.is_disabled("#navPrev") and page.is_disabled("#prev") and page.inner_text("#pos").strip() == "۱ / ۴"
    page.keyboard.press("ArrowRight")  # next picture (→), previous (←)
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG001'")
    assert page.inner_text("#pos").strip() == "۲ / ۴" and page.evaluate("location.hash") == "#IMG001"
    page.click("#navNext")
    page.click("#next")
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG003'")
    assert page.is_disabled("#next") and page.is_disabled("#navNext")
    page.keyboard.press("ArrowLeft")
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG002'")
    page.click("#prev")
    page.click("#navPrev")
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG000'")
    page.evaluate("location.hash = 'IMG003'")  # a link to a picture
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG003'")
    page.evaluate("document.querySelector('#prog').value = 1; document.querySelector('#prog').dispatchEvent(new Event('input', {bubbles: true}))")  # the tick line
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG001'")
    assert page.locator("#apr.show").count() == 1 and "تأیید شده" in page.inner_text("#apr")  # IMG001 is approved


@test
def line_audio_buttons(proj, page):
    atb(page, 1)
    if not shutil.which("ffmpeg"):
        print("   (skipped: no ffmpeg to make test audio)", end="")
        return
    assert page.locator(".blk.on .ab").count() >= 4
    page.click("#b1 .ab[data-lg=fa] >> nth=0")
    page.wait_for_function("document.querySelector('.ab.on')!==null||true")


@test
def subtitles_button(proj, page):
    tools_dlg(page, "export")
    page.click("#toolsDlg [data-ex=subs]")
    for lg in ("fa", "en"):
        proj.wait("subtitles/%s.srt" % lg, "-->")


@test
def speaker_voices_with_dashes(proj, page):
    """Voices like aura-2-thalia-en must parse, save and survive (they used to break the speaker line)."""
    code, _ = proj.api("/api/speaker", {"name": "علی", "voice": "aura-2-apollo-en"})
    assert code == 200
    proj.wait("scenario/story.txt", "speaker: علی | #ef6c00 | aura-2-apollo-en")
    _, data = proj.api("/api/project")
    assert {s["name"]: s["voice"] for s in data["speakers"]}["علی"] == "aura-2-apollo-en"
    page.reload()
    page.wait_for_selector(".blk.on")


@test
def model_and_voice_pickers(proj, page):
    code, data = proj.api("/api/project")
    ids = [m["id"] for m in data["tts"]["catalog"]]
    assert ids == sorted(ids) and "deepgram/aura-2" in ids and len(data["tts"]["tones"]) >= 10
    assert page.locator("[data-scm]").count() == 0, "the per-scene model picker was removed"
    voices_dlg(page, "key")
    page.select_option("dialog.vdlg .vpane[data-pane=key] [data-dm]", "google/gemini-2.5-flash-tts")
    proj.wait("scenario/story.txt", "tts-model: google/gemini-2.5-flash-tts")
    assert (proj.root and os.path.exists(os.path.join(proj.root, "voices", "voice-config.json")))


@test
def tone_tags_logic(proj, page):
    sys.path.insert(0, os.path.join(proj.root, "engine", "tools"))
    import importlib
    voices = importlib.import_module("voices")
    tags = lambda t: voices.tone_tags(t)
    assert tags("شوخ‌طبع") == (["[playfully]"], True)
    assert tags("با تعجب و ترس") == (["[surprised]", "[scared]"], True)
    assert tags("طبیعی و صمیمی") == ([], True) and tags("") == ([], True)
    assert tags("عصبانی") == ([], False)
    assert len(tags("آهسته و مرموز و نگران")[0]) == 2  # at most two tags


@test
def server_hides_secrets_and_rejects_junk(proj, page):
    open(os.path.join(proj.root, ".env"), "w").write("OPENROUTER_API_KEY=secret\n")
    for path in ("/.env", "/tools/serve.py", "/.git/config", "/voices/x.tmp"):
        try:
            urllib.request.urlopen(proj.url + path)
            raise AssertionError(path + " was served")
        except urllib.error.HTTPError as e:
            assert e.code == 404, (path, e.code)
    assert urllib.request.urlopen(proj.url + "/scenario/story.txt").status == 200
    assert proj.api("/api/nothing", {})[0] == 400
    assert proj.api("/api/speaker", {"name": "x|y"})[0] == 400
    assert proj.api("/api/speaker", {"name": "ok", "voice": "bad voice!"})[0] == 400


@test
def server_rejects_foreign_host_and_bad_length(proj, page):
    import http.client
    def req(method, path, headers):
        c = http.client.HTTPConnection("127.0.0.1", proj.port, timeout=10)
        c.putrequest(method, path, skip_host=True)
        for k, v in headers.items():
            c.putheader(k, v)
        c.endheaders()
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data
    assert req("GET", "/api/project", {"Host": "evil.example"})[0] == 403
    assert req("GET", "/api/project", {"Host": "localhost:%d" % proj.port})[0] == 200
    st, data = req("POST", "/api/undo", {"Host": "127.0.0.1:%d" % proj.port, "Content-Length": "abc"})
    assert st == 400 and "error" in json.loads(data)
    assert page.locator("figure.shot").count() > 0


@test
def picture_versions_pick(proj, page):
    """Every file of the same IMG### is a version; the one the user stops on is the chosen (approved) one; no file is touched.
    The arrows sit on the picture (‹ ›), the counter and the check mark too; ↑ ↓ do the same from the keyboard."""
    at(page, "IMG001")
    f = "figure.shot[data-id=IMG001]"
    assert page.inner_text(f + " .vc").strip() == "۲/۲" and page.locator("figure.shot[data-id=IMG002] [data-vn]").count() == 0
    assert page.locator(f + " .frame [data-vn]").count() == 2, "the arrows are on the picture itself"
    assert "a1b2c3" in page.get_attribute(f + " img", "src")  # no pick yet: the newest is shown
    page.click(f + " [data-vn='-1']")
    proj.wait_in("[IMG001]", "pick: IMG001_start.png")
    assert "status: ok" not in proj.story().split("[IMG002]")[0], "choosing a picture replaces the old plain «ok» mark"
    page.wait_for_function("(() => { const f = document.querySelector('%s'); return !f.querySelector('img').src.includes('a1b2c3') && f.querySelector('.vok') && f.querySelector('.vc').textContent.trim() === '۱/۲'; })()" % f)
    page.click(f + " [data-vn='1']")
    proj.wait_in("[IMG001]", "pick: IMG001_start_a1b2c3.png")
    page.wait_for_function("document.querySelector('figure.shot[data-id=IMG001] .vc').textContent.trim() === '۲/۲'")
    page.keyboard.press("ArrowUp")  # ↑ = the version before, ↓ = the one after
    proj.wait_in("[IMG001]", "pick: IMG001_start.png")
    page.wait_for_function("document.querySelector('figure.shot[data-id=IMG001] .vc').textContent.trim() === '۱/۲'")
    page.keyboard.press("ArrowDown")
    proj.wait_in("[IMG001]", "pick: IMG001_start_a1b2c3.png")
    assert page.locator("#approve").count() == 0  # no approve button: stopping on a version is the approval
    assert proj.api("/api/image", {"id": "IMG001", "pick": ""})[0] == 200  # un-choosing is still possible through the API
    proj.wait_in("[IMG001]", "pick:", absent=True)
    for name in ("IMG001_start.png", "IMG001_start_a1b2c3.png"):
        assert os.path.exists(os.path.join(proj.root, "images", "scenes", name))
    code, data = proj.api("/api/project")
    assert code == 200 and proj.api("/api/image", {"id": "IMG001", "pick": "nope.png"})[0] == 400
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.get_attribute(".blk.on", "data-bid") == "IMG001", "the address keeps the picture on show across a reload"


@test
def flow_versions_browse(proj, page):
    """Flow file names: qualities of one random id are ONE version (‹ › counts versions), a « (1)» copy is ignored, sub-folders are read, pick: keeps the random id,
    and a 4K that arrives later replaces the shown file without touching the pick."""
    now = time.time()
    def add(rel, age):
        p = os.path.join(proj.root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(png())
        os.utime(p, (now - age, now - age))
    add("images/scenes/part01/IMG002_sign_aaaa1111_2K.png", 50)
    add("images/scenes/part01/IMG002_sign_aaaa1111.png", 60)
    add("images/scenes/part01/IMG002_sign_aaaa1111 (1).png", 40)
    add("images/scenes/b01/IMG002_sign_bbbb2222_2K.png", 30)
    add("images/scenes/b01/IMG0021_other.png", 20)  # another picture (IMG0021), not a version of IMG002
    page.evaluate("location.hash = 'IMG002'")
    page.reload()
    page.wait_for_selector(".blk.on")
    f = "figure.shot[data-id=IMG002]"
    assert page.inner_text(f + " .vc").strip() == "۳/۳", page.inner_text(f + " .vc")  # IMG002_sign.png, aaaa1111, bbbb2222: files are not counted
    _, data = proj.api("/api/project")
    im = next(i for sc in data["scenes"] for b in sc["blocks"] for i in b["images"] if i["id"] == "IMG002")
    assert [v["id"] for v in im["versions"]] == ["IMG002_sign.png", "aaaa1111", "bbbb2222"] and im["batch"] == "b01"
    assert next(v for v in im["versions"] if v["id"] == "aaaa1111")["name"].endswith("aaaa1111_2K.png")  # 2K beats the normal file
    page.click(f + " [data-vn='-1']")
    proj.wait_in("[IMG002]", "pick: aaaa1111")
    page.wait_for_function("(() => { const f = document.querySelector('figure.shot[data-id=IMG002]'); return f.querySelector('.vok') && f.querySelector('.vq').textContent.trim() === '2K'; })()")
    add("images/scenes/b01/IMG002_sign_aaaa1111_4K.png", 0)  # a 4K of the chosen version arrives
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.inner_text(f + " .vc").strip() == "۲/۳" and page.inner_text(f + " .vq").strip() == "4K" and page.locator(f + " .vok").count() == 1
    assert "aaaa1111_4K" in page.get_attribute(f + " img", "src")
    assert "pick: aaaa1111" in proj.story()  # nothing in story.txt changed
    assert proj.api("/api/image", {"id": "IMG002", "pick": "IMG002_sign_aaaa1111_2K.png"})[0] == 200  # the old way (a file name) still works ...
    proj.wait_in("[IMG002]", "pick: aaaa1111")  # ... and is stored as the random id
    assert proj.api("/api/image", {"id": "IMG002", "pick": "bbbb2222"})[0] == 200
    proj.wait_in("[IMG002]", "pick: bbbb2222")
    assert proj.api("/api/image", {"id": "IMG002", "pick": "ffff0000"})[0] == 400
    for name in os.listdir(os.path.join(proj.root, "images", "scenes", "part01")):
        assert os.path.exists(os.path.join(proj.root, "images", "scenes", "part01", name))  # no file was renamed or removed


@test
def voice_variants_pick(proj, page):
    """A line made by several models keeps every file; the last one the user stops on is the final voice (voice-pick:)."""
    if not shutil.which("ffmpeg"):
        print("   (skipped: no ffmpeg to make test audio)", end="")
        return
    atb(page, 1)
    btn = "#b1 .vv[data-vv=fa] >> nth=0"
    assert page.inner_text(btn).strip() == "‹۱/۳›"  # default, eleven-v3, eleven-v4 (no pick yet: the old default plays)
    page.click(btn)
    proj.wait("scenario/story.txt", "voice: fa=eleven-v3")
    page.click(btn)
    proj.wait("scenario/story.txt", "voice: fa=eleven-v4")
    page.click(btn)
    proj.wait("scenario/story.txt", "voice: fa=default")
    _, data = proj.api("/api/project")
    line = data["scenes"][1]["blocks"][0]["items"][1]
    assert line["id"] == "IMG001_1" and line["audio_v"]["fa"]["chosen"] == "default" and len(line["audio_v"]["fa"]["names"]) == 3
    assert proj.api("/api/voicepick", {"scene": "scene-01", "id": "IMG001_1", "lang": "fa", "variant": "nope"})[0] == 400
    assert proj.api("/api/voicepick", {"scene": "scene-01", "id": "IMG001_1", "lang": "fa", "variant": ""})[0] == 200
    proj.wait("scenario/story.txt", "voice: fa=", absent=True)
    for tag in ("eleven-v3", "eleven-v4"):
        assert os.path.exists(os.path.join(proj.root, "audio", "fa", "IMG001_1.%s.mp3" % tag))


@test
def voice_files_per_model(proj, page):
    """tts.py names a file after the model (so voices never overwrite each other) and the voice just made becomes the chosen one."""
    code = ("import sys; sys.path.insert(0,'engine/tools'); import media, edits, tts\n"
            "print(media.variant_tag('elevenlabs/eleven-v4-turbo'), media.variant_tag('x-ai/grok-voice-tts-1.0'))\n"
            "its=[dict(id='IMG003_1', scene='scene-02', model='elevenlabs/eleven-v3')]\n"
            "edits.pick_made(its, {'IMG003_1':'ok'}, 'en')\n"
            "print(media.audio_variants('fa','IMG001_1')[0]['name'])")
    out = subprocess.run([sys.executable, "-c", code], cwd=proj.root, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr[-400:]
    assert out.stdout.split("\n")[0] == "eleven-v4-turbo grok-voice-tts-1-0", out.stdout
    assert "voice: en=eleven-v3" in proj.story() and "voice-pick" not in proj.story()  # per-line form, written under the line


@test
def scene_off_and_back(proj, page):
    """A scene set aside keeps its text, pictures and audio; it just leaves the final order (off: yes). Bringing it back is in «نسخه و آرشیو» of the drawer."""
    before = proj.story()
    at(page, "IMG003")
    smore(page)
    page.click(".blk.on .pghead [data-soff]")
    ask_ok(page, "کنار گذاشته")
    proj.wait("scenario/story.txt", "off: yes")
    assert "و روز تمام شد." in proj.story() and "[IMG003]" in proj.story()
    page.wait_for_function("document.querySelectorAll('section[data-scene=scene-02]').length===0")
    assert page.locator("section[data-scene=scene-02] .blk").count() == 0
    assert page.get_attribute(".blk.on", "data-bid") == "IMG002", "the page moves to the picture before"
    assert proj.api("/api/project")[1]["scenes"][2]["off"] is True
    drawer(page, "archive")  # bring it back from «صحنه‌های کنار گذاشته» in «نسخه و آرشیو»
    page.click('#pSOff [data-soffback="scene-02"]')
    proj.wait("scenario/story.txt", "off: yes", absent=True)
    assert proj.story() == before, "setting aside and bringing back must leave the file exactly as it was"
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG003'")


@test
def picture_set_aside(proj, page):
    at(page, "IMG003")
    f = "figure.shot[data-id=IMG003]"
    assert page.locator("#foot #aside[data-ioff]").count() == 1, "«set aside» sits under the text page"
    page.click("#aside")
    proj.wait_in("[IMG003]", "off: yes")
    page.wait_for_selector(f + ".off")
    assert os.path.exists(os.path.join(proj.root, "images", "scenes", "IMG003_sea.png"))
    assert "برگردان" in page.inner_text("#aside")
    # Ctrl+Z brings the picture back
    page.keyboard.press("Control+z")
    proj.wait_in("[IMG003]", "off: yes", absent=True)
    page.wait_for_selector(f + ":not(.off)")
    assert "کنار بگذار" in page.inner_text("#aside")
    # Setting aside again and using drawer undo brings it back too
    page.click("#aside")
    proj.wait_in("[IMG003]", "off: yes")
    settle(page)
    drawer(page, "archive")
    assert page.locator("#pUndo .hist li").count() >= 1 and "تصویر" in page.inner_text("#pUndo .hist")
    page.click("#pUndo [data-undo]")
    undrawer(page)
    proj.wait_in("[IMG003]", "off: yes", absent=True)
    settle(page)
    more(page)  # the image menu has it too
    page.click(".blk.on figure.shot [data-ioff]")
    proj.wait_in("[IMG003]", "off: yes")
    settle(page)
    page.click("#aside")
    proj.wait_in("[IMG003]", "off: yes", absent=True)


@test
def move_scenes(proj, page):
    """Reordering moves whole blocks; ids and file names never change, the shown scene numbers follow the order."""
    at(page, "IMG003")
    assert label(page).startswith("صحنه ۲ · پایان")
    page.click(gsmore(page, "scene-02") + " [data-smv='-1']")
    page.wait_for_function("window.__kit.S.P.scenes[1].id === 'scene-02'")
    at(page, "IMG003")
    assert label(page).startswith("صحنه ۱")
    st = proj.story()
    assert st.index("=== scene-02") < st.index("=== scene-01") and "\n\n=== scene-01" in st
    at(page, "IMG001")
    assert label(page).startswith("صحنه ۲ · شروع")
    for needle in ("[IMG001]", "[IMG002]", "[IMG003]", "say: تست | یک خط"):
        assert needle in st
    page.click(gsmore(page, "scene-02") + " [data-smv='1']")
    page.wait_for_function("window.__kit.S.P.scenes[1].id === 'scene-01'")
    at(page, "IMG003")
    assert label(page).startswith("صحنه ۲")
    assert proj.story().index("=== scene-01") < proj.story().index("=== scene-02")
    assert proj.api("/api/scenemove", {"scene": "scene-01", "step": -1})[0] == 400  # the thumbnail stays first
    assert proj.api("/api/scenemove", {"scene": "scene-02", "step": 1})[0] == 400  # nothing below the last scene


@test
def picture_title_shown_and_searchable(proj, page):
    """A picture can have a human title (title: line); shown beside its id, kept when moved, found by search."""
    at(page, "IMG001")
    more(page)
    page.click(".blk.on figure.shot [data-ititle]")
    page.wait_for_selector("dialog.ask[open] input")
    page.fill("dialog.ask input", "قهوهٔ صبح")
    ask_ok(page)
    st = proj.story()
    assert "[IMG001]\n" in st and "title: قهوهٔ صبح" in st.split("[IMG001]")[1].split("[IMG002]")[0].split("say:")[0], st
    page.wait_for_function("document.querySelector('.blk.on .idrow').innerText.includes('قهوهٔ صبح')")
    assert "IMG001" in page.inner_text(".blk.on .idrow")
    code, _ = proj.api("/api/move", {"ids": ["IMG001"], "after": "IMG002"})
    assert code == 200
    st = proj.story()
    assert "[IMG001]" in st and "title: قهوهٔ صبح" in st
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "filter")
    page.fill("#q", "صبح")
    page.wait_for_timeout(200)
    assert page.locator("#fopts [data-qf]:has-text('نام تصویر')").count() == 1


@test
def search_words_and_title_keys(proj, page):
    """Search takes several words found in different fields; picture-name and scene-title chips are separate; gallery shows result chips; the magnifier opens the filter."""
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "filter")
    page.fill("#q", "قهوه IMG001")
    page.wait_for_timeout(200)
    assert page.locator("#fopts [data-qf='']").count() == 1 and "چیزی پیدا نشد" not in page.inner_text("#fopts")
    page.fill("#q", "قهوه ناموجودکلمه")
    page.wait_for_timeout(200)
    assert "چیزی پیدا نشد" in page.inner_text("#fopts")
    code, _ = proj.api("/api/move", {"ids": ["IMG001"], "after": "IMG002"})
    assert code == 200
    page.fill("#q", "")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    at(page, "IMG001")
    more(page)
    page.click(".blk.on figure.shot [data-ititle]")
    page.wait_for_selector("dialog.ask[open] input")
    page.fill("dialog.ask input", "قهوهٔ صبح")
    ask_ok(page)
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "filter")
    page.fill("#q", "قهوهٔ")
    page.wait_for_timeout(200)
    page.click("#fopts [data-qf=ptitle]")
    assert page.get_attribute("#fopts [data-qf=ptitle]", "aria-pressed") == "true"
    assert page.locator("#fopts [data-qf=sctitle][aria-pressed=true]").count() == 0
    page.click("#dsearch")
    assert page.is_visible("#pFilter")
    assert page.evaluate("document.activeElement.id") == "q"
    page.keyboard.press("Escape")
    page.goto(page.url.split("#")[0] + "#gallery")
    page.click("#gSearch")
    page.fill("#gq", "قهوهٔ")
    page.wait_for_timeout(200)
    assert page.locator("#gqres [data-qf]").count() >= 1
    assert any(ch in page.inner_text("#gqres") for ch in "۱۲۳۴۵۶۷۸۹")


@test
def search_typed_key_by_key_keeps_space(proj, page):
    """Typing a multi-word search key by key keeps the space in the drawer box and in the gallery box."""
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "filter")
    page.click("#q")
    page.keyboard.type("قهوه IMG001", delay=30)
    page.wait_for_timeout(200)
    assert page.input_value("#q") == "قهوه IMG001" and "چیزی پیدا نشد" not in page.inner_text("#fopts")
    page.keyboard.press("Escape")
    page.goto(page.url.split("#")[0] + "#gallery")
    page.wait_for_selector("#gSearch")
    page.click("#gSearch")
    page.fill("#gq", "")
    page.click("#gq")
    page.keyboard.type("قهوه IMG001", delay=30)
    assert page.input_value("#gq") == "قهوه IMG001"


@test
def version_hint_explains_approve(proj, page):
    """A multi-version picture shows a muted hint explaining that resting on a version approves it."""
    at(page, "IMG001")
    assert page.locator(".blk.on .vhint").first.is_visible()
    assert "تأیید" in page.inner_text(".blk.on .vhint")
    assert page.locator("figure.shot .vhint").count() == page.locator("figure.shot .va.l").count()


@test
def right_click_opens_picture_menu(proj, page):
    """Right-click on a picture opens its ⋯ menu (also from a gallery tile); on a line the browser menu stays."""
    at(page, "IMG001")
    page.click(".blk.on figure.shot .frame", button="right")
    page.wait_for_selector(".blk.on figure.shot .pop.menu:not([hidden])")
    assert "کپی شناسه" in page.inner_text(".blk.on figure.shot .pop.menu")
    page.keyboard.press("Escape")
    if page.query_selector(".blk.on .it"):
        assert not page.evaluate("() => { const ev = new MouseEvent('contextmenu', {bubbles: true, cancelable: true}); document.querySelector('.blk.on .it').dispatchEvent(ev); return ev.defaultPrevented }")
    page.evaluate("() => { location.hash = 'gallery' }")
    page.wait_for_selector('#ggrid .tile[data-id="IMG002"]')
    page.click('#ggrid .tile[data-id="IMG002"]', button="right")
    page.wait_for_selector('.blk.on[data-bid="IMG002"] figure.shot .pop.menu:not([hidden])')


@test
def image_menu_has_archive_copy_items(proj, page):
    """The per-picture «⋯» menu lists set-aside, archive this version, archive of the picture, copy prompt and copy id; the counter stays on one line at 390px."""
    page.set_viewport_size({"width": 390, "height": 844})
    at(page, "IMG001")
    page.click(".blk.on figure.shot [data-pact='more']")
    txt = page.inner_text(".blk.on figure.shot .pop.menu")
    for label in ("کنار بگذار", "آرشیو کردن این نسخه", "نسخه‌های بایگانی‌شده", "آرشیو کامل تصویر", "کپی پرامپت تصویر", "کپی شناسه (IMG001)"):
        assert label in txt, (label, txt)
    assert page.evaluate("() => { const p = document.querySelector('#pos'); return getComputedStyle(p).whiteSpace === 'nowrap' && p.getBoundingClientRect().height < 40 }")
    page.keyboard.press("Escape")
    for w, h in ((390, 844), (1280, 800)):
        page.set_viewport_size({"width": w, "height": h})
        r = page.evaluate("""() => { const f = document.querySelector('.blk.on figure.shot'), b = f.querySelector('[data-pact=more]').getBoundingClientRect(), fr = f.querySelector('.frame').getBoundingClientRect();
          return {dl: b.left - fr.left, db: fr.bottom - b.bottom, w: b.width, h: b.height, tape: getComputedStyle(f.querySelector('.mount .tape.a')).display} }""")
        assert abs(r["dl"]) <= 14 and abs(r["db"]) <= 14 and r["w"] >= 40 and r["h"] >= 40 and r["tape"] != "none", (w, r)
        more(page)
        r = page.evaluate("""() => { const f = document.querySelector('.blk.on figure.shot'), n = f.nextElementSibling && f.nextElementSibling.matches('figure.shot') ? f.nextElementSibling : null, q = f.querySelector('.pop.menu').getBoundingClientRect(), it = f.querySelector('.pop.menu [role=menuitem]').getBoundingClientRect(), fr = n && n.querySelector('.frame').getBoundingClientRect(), b = f.querySelector('[data-pact=more]').getBoundingClientRect(), bar = document.querySelector('#bar');
          return {up: q.bottom <= b.top + 1, top: q.top, barb: bar ? bar.getBoundingClientRect().bottom : 0, hit: !!fr && q.left < fr.right && q.right > fr.left && q.top < fr.bottom && q.bottom > fr.top, iw: it.width, ih: it.height} }""")
        assert r["up"] and r["top"] >= r["barb"] and not r["hit"] and r["iw"] > 0 and r["ih"] > 0, (w, r)
        page.keyboard.press("Escape")


@test
def scene_menu_and_add_image(proj, page):
    """One «⋯» popover on the page; Esc and outside clicks close it; «new picture» appends an empty slot to the scene and shows it."""
    pop = gsmore(page, "scene-01")
    sm = "#gallery .gsec[data-scene=scene-01] [data-smore]"
    assert page.get_attribute(sm, "aria-expanded") == "true" and page.locator(pop + " [role=menuitem]").count() >= 5
    page.keyboard.press("Escape")
    assert page.locator(pop).is_hidden() and page.get_attribute(sm, "aria-expanded") == "false"
    pop = gsmore(page, "scene-01")
    page.click("#title")
    assert page.locator(pop).is_hidden()
    pop = gsmore(page, "scene-01")
    page.click(pop + " [data-addimg=scene-01]")
    proj.wait("scenario/story.txt", "[IMG004]")
    st = proj.story()
    assert st.index("[IMG002]") < st.index("[IMG004]") < st.index("=== scene-02"), "the new slot goes to the end of that scene"
    assert "\n\n=== scene-02" in st
    page.wait_for_selector("#gallery .tile[data-id=IMG004]")  # and the gallery shows it
    assert proj.api("/api/addimage", {"scene": "scene-77"})[0] == 400
    assert proj.api("/api/addimage", {"scene": "bad"})[0] == 400


@test
def assign_loose_image_from_picker(proj, page):
    d = os.path.join(proj.root, "images", "scenes", "b01")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "hero_shot.png"), "wb").write(png())
    os.makedirs(os.path.join(proj.root, "inbox"), exist_ok=True)
    open(os.path.join(proj.root, "inbox", "x.png"), "wb").write(png())
    page.reload()
    at(page, "IMG001")
    page.click(".blk.on figure.shot[data-id=IMG001] [data-pact=more]")
    page.click(".blk.on figure.shot[data-id=IMG001] [data-iassign]")
    page.click(".gpick .pktile[data-file$='hero_shot.png']")
    proj.wait("scenario/story.txt", "pick:")
    assert not os.path.exists(os.path.join(d, "hero_shot.png"))
    assert any(re.fullmatch(r"IMG001_[0-9a-f]{8}\.png", f) for f in os.listdir(d)), os.listdir(d)
    page.wait_for_selector("figure.shot[data-id=IMG001] img")
    # inbox «+»
    r = proj.api("/api/assign", {"file": "inbox/x.png", "after": "IMG001"})
    assert r[0] == 200 and not os.path.exists(os.path.join(proj.root, "inbox", "x.png"))
    assert "[%s]" % r[1]["id"] in proj.story()


@test
def pick_from_all_images_copies(proj, page):
    d = os.path.join(proj.root, "images", "scenes", "b01")
    os.makedirs(d, exist_ok=True)
    src = os.path.join(d, "IMG001_hook_edfa6fe0.png")
    open(src, "wb").write(png())
    page.reload()
    at(page, "IMG002")
    page.click(".blk.on figure.shot[data-id=IMG002] [data-pact=more]")
    page.click(".blk.on figure.shot[data-id=IMG002] [data-iassign]")
    page.fill("#pkq", "IMG001")
    page.wait_for_function("[...document.querySelectorAll('#pjGrid .pktile')].filter(b=>!b.hidden).length===1")
    page.fill("#pkq", "zzzqqq")
    page.wait_for_function("[...document.querySelectorAll('.pktile')].filter(b=>b.offsetParent!==null).length===0")
    assert "چیزی پیدا نشد" in page.inner_text("#pkNone")
    page.fill("#pkq", "IMG001")
    page.wait_for_function("[...document.querySelectorAll('#pjGrid .pktile')].filter(b=>!b.hidden).length===1")
    page.click("#pjGrid .pktile:not([hidden])")
    proj.wait("scenario/story.txt", "pick:")
    assert os.path.exists(src)
    assert any(re.fullmatch(r"IMG002_[0-9a-f]{8}\.png", f) for f in os.listdir(d)), os.listdir(d)
    page.wait_for_selector("figure.shot[data-id=IMG001] img")


@test
def gallery_moves_scenes_and_storyboard_menus_slim(proj, page):
    """Scenes and pictures move in the gallery (handles); the storyboard menus only point there."""
    at(page, "IMG001")
    more(page)
    pop = ".blk.on figure.shot .pop.menu"
    txt = page.inner_text(pop)
    for gone in ("یک تصویر بالاتر", "تصویر جدید بعد از این", "انتخاب یا جابه‌جایی به بعد…"):
        assert gone not in txt, gone
    assert "جابه‌جایی و افزودن در گالری" in txt
    page.click(pop + " [data-togal]")
    page.wait_for_selector("#gallery .tile[data-id=IMG001]:visible")
    assert page.locator("#gallery").is_visible()
    page.evaluate("location.hash = 'IMG001'")
    page.wait_for_selector(".blk.on")
    smore(page)
    assert "یک صحنه بالاتر" not in page.inner_text(".blk.on .pghead .pop.menu")
    pop = gsmore(page, "scene-02")
    assert "یک صحنه بالاتر" in page.inner_text(pop)
    page.keyboard.press("Escape")
    assert page.locator("#gallery .tile[data-id] .ghandle").count() >= 3
    assert page.locator("#gallery .gsec[data-scene=scene-00] .ghandle").count() == 0
    hb = page.locator("#gallery .gsec[data-scene=scene-01] .gshandle").bounding_box()
    nb = page.locator("#gallery .gsec[data-scene=scene-01] .gsnum").bounding_box()
    assert abs((hb["x"] + hb["width"] / 2) - (nb["x"] + nb["width"] / 2)) < 60, (hb, nb)
    orig = story_bytes(proj)
    h = page.locator("#gallery .gsec[data-scene=scene-02] .gshandle").bounding_box()
    t = page.locator("#gallery .gsec[data-scene=scene-01]").bounding_box()
    page.mouse.move(h["x"] + h["width"] / 2, h["y"] + h["height"] / 2)
    page.mouse.down()
    page.mouse.move(h["x"] + 5, (h["y"] + t["y"] + 4) / 2, steps=5)
    page.mouse.move(h["x"] + 5, t["y"] + 4, steps=8)
    page.mouse.up()
    page.wait_for_function("window.__kit.S.P.scenes[1].id === 'scene-02'")
    st = proj.story()
    assert st.index("=== scene-02") < st.index("=== scene-01")
    assert proj.api("/api/undo", {})[0] == 200
    assert story_bytes(proj) == orig


@test
def add_scene(proj, page):
    page.click(gsmore(page, "scene-01") + " [data-addscene=scene-01]")  # unified paper dialog for title + image count
    ask_ok(page)
    proj.wait("scenario/story.txt", "=== scene-03 | صحنهٔ جدید | - ===")
    st = proj.story()
    assert st.index("=== scene-01") < st.index("=== scene-03") < st.index("=== scene-02"), "new scene goes right after the chosen one"
    assert "[IMG004]\n\n=== scene-02" in st
    page.wait_for_selector("#gallery .gsec[data-scene=scene-03]", state="attached")
    code, data = proj.api("/api/addscene", {"after": "scene-03", "title": "دو تایی", "images": 2})
    assert code == 200 and data["scene"] == "scene-04"
    assert "[IMG005]\n[IMG006]" in proj.story()
    assert proj.api("/api/addscene", {"after": "scene-01", "title": "a|b", "images": 1})[0] == 400
    assert proj.api("/api/addscene", {"after": "scene-01", "title": "x", "images": 99})[0] == 400
    assert proj.api("/api/addscene", {"after": "scene-77", "title": "x", "images": 1})[0] == 400


@test
def gallery_new_scene_template(proj, page):
    """The «صحنهٔ جدید» card in the gallery: drag it between scenes, or click for the top."""
    page.evaluate("location.hash = 'gallery'")
    page.wait_for_selector("#gallery .gnewsc")
    box = page.locator("#gallery .gnewsc").bounding_box()
    sec = page.locator("#gallery .gsec[data-scene=scene-01]").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + 40, box["y"] + 30, steps=4)
    page.mouse.move(sec["x"] + sec["width"] / 2, sec["y"] + sec["height"] - 4, steps=8)
    page.mouse.up()
    page.wait_for_selector("dialog.ask[open]")
    page.fill("dialog.ask [data-ns=title]", "صحنهٔ تست")
    ask_ok(page)
    proj.wait("scenario/story.txt", "| صحنهٔ تست |")
    st = proj.story()
    i = st.index("| صحنهٔ تست")
    assert st.index("=== scene-01") < i < st.index("=== scene-02"), st
    page.wait_for_selector("#gallery .gsec[data-scene=scene-03]", state="attached")
    page.click("#gallery .gnewsc")
    page.fill("dialog.ask [data-ns=title]", "بالا")
    ask_ok(page)
    proj.wait("scenario/story.txt", "| بالا |")
    st = proj.story()
    assert st.index("=== scene-00") < st.index("| بالا") < st.index("=== scene-01"), st


@test
def voice_dialog_manage(proj, page):
    """One dialog per line: choose a voice, archive it (file moves, pick is cleared), bring it back. No network is used."""
    at(page, "IMG001")
    if not shutil.which("ffmpeg"):
        print("   (skipped: no ffmpeg to make test audio)", end="")
        return
    page.click("[data-vgen=IMG001_1]")
    dlg = "dialog.dlg"
    page.wait_for_selector(dlg + " [data-dpick=fa]")
    assert page.locator(dlg + " [data-dpick=fa]").count() == 3 and page.locator(dlg + " #dmodel option").count() >= 2
    page.click(dlg + " [data-dpick=fa][value=eleven-v3]")
    proj.wait("scenario/story.txt", "voice: fa=eleven-v3")
    page.wait_for_selector(dlg + " [data-dpick=fa][value=eleven-v3]:checked")
    page.click(dlg + " [data-darch=fa][data-n=eleven-v4]")
    page.wait_for_selector(dlg + " [data-drest=fa][data-n=eleven-v4]", state="attached")
    assert os.path.exists(os.path.join(proj.root, "audio", "fa", "archive", "IMG001_1.eleven-v4.mp3"))
    assert not os.path.exists(os.path.join(proj.root, "audio", "fa", "IMG001_1.eleven-v4.mp3"))
    assert page.locator(dlg + " [data-dpick=fa]").count() == 2
    page.click(dlg + " [data-darch=fa][data-n=eleven-v3]")  # archiving the chosen voice also clears the pick
    proj.wait("scenario/story.txt", "voice: fa=", absent=True)
    page.wait_for_selector(dlg + " [data-drest=fa][data-n=eleven-v3]", state="attached")
    page.click(dlg + " details summary")  # the archive list is folded
    page.click(dlg + " [data-drest=fa][data-n=eleven-v3]")
    page.wait_for_selector(dlg + " [data-dpick=fa][value=eleven-v3]")
    assert os.path.exists(os.path.join(proj.root, "audio", "fa", "IMG001_1.eleven-v3.mp3"))
    page.click(dlg + " [data-dclose]")
    page.wait_for_selector(dlg, state="detached")
    assert proj.api("/api/linevoice", {"scene": "scene-01", "id": "IMG001_1", "model": "x y", "langs": ["fa"]})[0] == 400
    assert proj.api("/api/linevoice", {"scene": "scene-01", "id": "IMG001_1", "model": "elevenlabs/eleven-v3", "langs": []})[0] == 400
    assert proj.api("/api/archive", {"kind": "voice", "id": "IMG001_1", "lang": "fa", "name": "nope"})[0] == 400
    assert proj.api("/api/restore", {"kind": "voice", "id": "IMG001_1", "lang": "fa", "name": "nope"})[0] == 400


@test
def making_again_keeps_every_take(proj, page):
    """tts.make writes <id>_<rid>.mp3 with a random 8-hex id: making a line again adds a take next to the older one (nothing is replaced or archived),
    and voices.tsv records model / voice / tone / time of each (the network is faked here)."""
    code = ("import sys, os; sys.path.insert(0,'engine/tools'); import tts\n"
            "tts.synth=lambda *a: b'x'*6000; tts.load_key=lambda: 'k'; tts.voice_problem=lambda m,v: None\n"
            "it=dict(id='IMG003-1', scene='scene-02', speaker='راوی', voice='george', model='elevenlabs/eleven-v3', spoken='سلام', tone='')\n"
            "os.makedirs('audio/fa',exist_ok=True)\n"
            "print(tts.make([it],'fa',force=True), it['variant']); print(tts.make([it],'fa',force=True), it['variant'])\n"
            "print(sorted(os.listdir('audio/fa')))")
    out = subprocess.run([sys.executable, "-c", code], cwd=proj.root, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr[-400:]
    rids = re.findall(r"'ok'\} ([0-9a-f]{8})", out.stdout)
    assert len(rids) == 2 and rids[0] != rids[1], out.stdout
    for r in rids:
        assert os.path.exists(os.path.join(proj.root, "audio", "fa", "IMG003-1_%s.mp3" % r))
    assert not os.path.exists(os.path.join(proj.root, "audio", "fa", "archive"))
    tsv = proj.read("audio/fa/voices.tsv").split("\n")
    assert tsv[0] == "file\tmodel\tvoice\ttone\ttime" and len([l for l in tsv[1:] if l]) == 2


@test
def picture_archive_and_back(proj, page):
    """Archive the shown version from the image menu; the archive list (and «bring back») is in the drawer's versions panel."""
    at(page, "IMG001")
    f = "figure.shot[data-id=IMG001]"
    page.click(f + " [data-vn='-1']")  # choose the older picture, then archive the newest one
    proj.wait_in("[IMG001]", "pick: IMG001_start.png")
    page.click(f + " [data-vn='1']")
    proj.wait_in("[IMG001]", "pick: IMG001_start_a1b2c3.png")
    assert page.locator(f + " [data-pact=archlist].has").count() == 0
    page.click(f + " [data-pact=arch]")  # archiving the chosen picture clears the pick
    proj.wait_in("[IMG001]", "pick:", absent=True)
    page.wait_for_function("document.querySelectorAll('figure.shot[data-id=IMG001] [data-vn]').length===0")  # one version left
    assert os.path.exists(os.path.join(proj.root, "images", "archive", "IMG001_start_a1b2c3.png"))
    assert not os.path.exists(os.path.join(proj.root, "images", "scenes", "IMG001_start_a1b2c3.png"))
    page.click(f + " [data-pact=archlist]")  # «archive (1)» opens the archive popup: a grid, then one picture with «bring back»
    page.wait_for_selector("dialog.archdlg .atile")
    assert page.locator("dialog.archdlg .atile").count() == 1
    page.click("dialog.archdlg .atile")
    page.wait_for_selector("dialog.archdlg .aview img")
    page.click("dialog.archdlg [data-ar=restore]")
    page.wait_for_selector(f + " [data-vn]")
    assert os.path.exists(os.path.join(proj.root, "images", "scenes", "IMG001_start_a1b2c3.png"))
    page.click("dialog.archdlg [data-ar=close]")
    drawer(page, "archive")  # the drawer's versions panel can still show and approve a version
    page.wait_for_selector("#pVers [data-vpick]")
    assert page.locator("#pVers [data-irestore]").count() == 0
    page.click("#pVers [data-vpick='0']")  # the panel can also show and approve a version
    proj.wait_in("[IMG001]", "pick: IMG001_start.png")
    page.click("#pVers [data-varch] >> nth=1")  # archiving a version that is not the chosen one keeps the pick
    page.wait_for_function("document.querySelectorAll('#pVers [data-irestore]').length===1")
    assert os.path.exists(os.path.join(proj.root, "images", "archive", "IMG001_start_a1b2c3.png")) and "pick: IMG001_start.png" in proj.story()
    undrawer(page)
    assert proj.api("/api/archive", {"kind": "image", "id": "IMG001", "name": "nope.png"})[0] == 400


@test
def attach_references(proj, page):
    """The reference row of the image prompt card opens the attach dialog; saving rewrites only the REFS line of that prompt and marks the picture stale."""
    at(page, "IMG003")
    f = "figure.shot[data-id=IMG003]"
    page.click("#bPrompt")
    page.click("dialog.pm [data-attach=IMG003]")
    dlg = "dialog.dlg:not(.pm)"
    page.wait_for_selector(dlg + " [data-aref=CH_ALI]:checked")
    assert page.locator(dlg + " [data-aref]").count() >= 2
    page.click(dlg + " [data-aref=CH_ALI]")  # untick
    page.click(dlg + " [data-dsaverefs]")
    proj.wait("prompts/prompts.txt", "[REFS TO ATTACH: STYLE_ANCHOR]\nPrompt of picture 3.")
    proj.wait_in("[IMG003]", "image-stale: yes")
    page.wait_for_selector(dlg, state="detached")
    page.wait_for_function("document.querySelectorAll('dialog.pm .prefs .chip.ref, dialog.pm .prefs .chip.miss').length===1")  # the card's chips follow
    page.click("dialog.pm [data-attach=IMG003]")
    page.click(dlg + " [data-aref=CH_ALI]")  # tick it again
    page.click(dlg + " [data-dsaverefs]")
    proj.wait("prompts/prompts.txt", "[REFS TO ATTACH: STYLE_ANCHOR| CH_ALI]\nPrompt of picture 3.")
    page.keyboard.press("Escape")
    code, data = proj.api("/api/addimage", {"scene": "scene-02"})
    assert proj.api("/api/refs", {"id": data["id"], "refs": ["STYLE_ANCHOR"]})[0] == 200
    assert "=== %s ===\n[REFS TO ATTACH: STYLE_ANCHOR]" % data["id"] in proj.read("prompts/prompts.txt")
    assert proj.api("/api/refs", {"id": "IMG003", "refs": ["NOPE_NOT_THERE"]})[0] == 400
    assert proj.api("/api/refs", {"id": "IMG003", "refs": ["bad name"]})[0] == 400
    assert proj.api("/api/refs", {"id": "IMG003", "refs": ["CH_ALI", "CH_ALI"]})[0] == 400


@test
def premiere_check_and_pack(proj, page):
    """premiere_check: every file the XML points to must exist (relative paths). pack: one zip without videos, renders, archives, .env."""
    root = proj.root

    def touch(rel, data=b"x"):
        f = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, "wb").write(data)

    def xml(rel, urls):
        touch(rel, ("<xmeml>" + "".join("<file><pathurl>%s</pathurl></file>" % u for u in urls) + "</xmeml>").encode("utf-8"))

    def run(*args):
        o = subprocess.run([sys.executable] + list(args), cwd=root, capture_output=True, text=True, encoding="utf-8")
        return o.returncode, o.stdout + o.stderr

    touch("premiere/media/overlays/a.mov")
    xml("premiere/EP01_FA_premiere.xml", ["./media/overlays/a.mov", "../images/scenes/IMG001_start.png", "../images/scenes/NOPE.png"])
    code, out = run("engine/tools/premiere_check.py")
    assert code == 1 and "NOPE.png" in out and "1 missing" in out, out
    touch("images/scenes/NOPE.png")
    code, out = run("engine/tools/premiere_check.py")
    assert code == 0 and "OK" in out and "0 with an absolute path" in out, out
    xml("premiere/EP01_EN_premiere.xml", ["file://localhost/D%3a/nowhere/x.png"])
    code, out = run("engine/tools/premiere_check.py", "premiere/EP01_EN_premiere.xml")
    assert code == 1 and "absolute" in out, out
    os.remove(os.path.join(root, "premiere", "EP01_EN_premiere.xml"))
    for rel in (".env", "videos/final/EP01_FA_renders/x.mp4", "videos/final/EP01_FA_preview.mp4", "images/archive/z.png",
                "audio/fa/archive/q.mp3", "videos/clips/c.mp4", "audio/_tests/t.mp3"):
        touch(rel)
    zp = os.path.join(proj.tmp, "handoff.zip")
    code, out = run("-c", "import sys; sys.path.insert(0, 'engine/tools'); import pack; print(pack.problems()); print(pack.pack(out=sys.argv[1], selected=False)[1])", zp)
    assert code == 0 and out.startswith("[]"), out
    import zipfile
    names = [n.split("/", 1)[1] for n in zipfile.ZipFile(zp).namelist()]
    for want in ("scenario/story.txt", "premiere/EP01_FA_premiere.xml", "premiere/media/overlays/a.mov", "images/scenes/IMG001_start.png", "engine/tools/pack.py"):
        assert want in names, want
    for bad in (".env", "videos/final/EP01_FA_renders/x.mp4", "videos/final/EP01_FA_preview.mp4", "images/archive/z.png",
                "audio/fa/archive/q.mp3", "videos/clips/c.mp4", "audio/_tests/t.mp3"):
        assert bad not in names, bad
    xml("premiere/EP01_FA_premiere.xml", ["../videos/clips/c.mp4"])  # a file the XML needs that the zip leaves out is reported
    code, out = run("-c", "import sys; sys.path.insert(0, 'engine/tools'); import pack; print(pack.problems()); print(pack.problems(clips=True))")
    assert "would be left out" in out.split(chr(10))[0] and out.split(chr(10))[1].strip() == "[]", out


@test
def voices_follow_their_lines(proj, page):
    """Adding or deleting a dialogue line must not move the voices of the other lines (each line has its own id: line)."""
    if not shutil.which("ffmpeg"):
        print("   (skipped: no ffmpeg to make test audio)", end="")
        return

    def says():
        _, data = proj.api("/api/project")
        return [i for b in data["scenes"][1]["blocks"] for i in b["items"] if i["k"] == "say"]
    before = {i["id"]: i["audio"]["fa"] for i in says() if i["audio"]["fa"]}
    assert set(before) == {"IMG001_1", "IMG001_2"}  # the fixture has voices for these two lines
    first = says()[0]
    code, _ = proj.api("/api/add", {"scene": "scene-01", "after": first["ln"], "kind": "say", "speaker": "راوی", "text": "یک خط تازه وسط"})
    assert code == 200
    now = {i["id"]: i for i in says()}
    assert all(now[k]["audio"]["fa"] == v for k, v in before.items()), "old lines must keep their voice files"
    new = next(i for i in now.values() if i["fa"] == "یک خط تازه وسط")
    assert new["id"] == new["img"] + "-1" and new["audio"]["fa"] is None  # named after its picture: IMGnnn-k
    assert proj.story().count("id: ") == 4  # the three old ones were pinned, plus the new one
    code, _ = proj.api("/api/delete", {"scene": "scene-01", "index": first["ln"] + 1, "old": "یک خط تازه وسط"})
    assert code == 409  # that position is now an id: line, not the new dialogue: a stale page is refused, nothing is lost
    now = {i["id"]: i for i in says()}
    assert all(now[k]["audio"]["fa"] == v for k, v in before.items())
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.locator("#b1 .ab[data-lg=fa]").count() >= 2


@test
def old_project_keeps_its_voices_and_images_apart(proj, page):
    """A project from before 1.17 (a block of two pictures, lines without id:, scene-level voice-pick / voice-stale) opens without any file change:
    the pictures are shown apart, the old line names give the same voice files, and the old chosen voice still plays."""
    use_story(proj, page)
    assert story_bytes(proj) == open(os.path.join(FIX, "story-legacy.txt"), "rb").read(), "opening a project must not rewrite it"
    assert page.locator("section[data-scene=scene-01] .blk").count() == 3
    assert page.locator("section[data-scene=scene-01] .blk figure.shot").evaluate_all("els => els.map(e => e.dataset.id)") == ["IMG001", "IMG002", "IMG003"]
    assert page.locator("#b1 .it").count() == 0 and page.locator("#b2 .it.sp").count() == 2 and page.locator("#b2 .it.act").count() == 1
    assert page.locator("section[data-scene=scene-02] .blk.noimg .it.act").count() == 1  # the line above the first picture is still shown
    assert "before the first [IMG]" in json.dumps(proj.api("/api/project")[1]["scenes"][2]["warnings"], ensure_ascii=False)
    assert page.locator("#b2 .it.sp.vstale").count() == 2 and page.locator("#b3 .it.sp.vstale").count() == 1  # the old scene-level flag reaches every line
    assert page.locator("section[data-scene=scene-01] [data-regen]").count() == 0  # the scene voice button is gone (the selection bar makes voices)
    if shutil.which("ffmpeg"):
        items = {i["id"]: i for b in proj.api("/api/project")[1]["scenes"][1]["blocks"] for i in b["items"] if i["k"] == "say"}
        assert list(items) == ["IMG001_1", "IMG001_2", "L001"]
        assert items["IMG001_1"]["audio"]["fa"].startswith("audio/fa/IMG001_1.eleven-v3.mp3")  # the old scene-level voice-pick
        assert items["IMG001_2"]["audio"]["fa"].startswith("audio/fa/IMG001_2.mp3") and items["IMG001_2"]["audio"]["en"].startswith("audio/en/IMG001_2.mp3")


@test
def editing_in_a_shared_block_is_per_picture_and_per_line(proj, page):
    """Lines are sent by picture id; the changed line alone is marked out of date, and the old scene-level flag is moved onto the lines."""
    use_story(proj, page)
    sent = []
    page.on("request", lambda r: sent.append(r.post_data) if r.url.endswith("/api/line") else None)
    atb(page, 2)
    page.click("#b2 .it.sp .fa .v >> nth=0")
    typein(page, "متن تازهٔ بلوک مشترک")
    page.keyboard.press("Enter")
    proj.wait("scenario/story.txt", "say: راوی | متن تازهٔ بلوک مشترک")
    assert sent and '"image":"IMG002"' in sent[0] and '"scene"' not in sent[0], sent
    st = proj.story()
    head = st.split("[IMG001]")[0]
    assert "voice-stale" not in head, "the old scene-level flag was moved onto the lines"
    assert "voice-pick: IMG001_1.fa=eleven-v3, IMG001_2.en=default" in head  # the old picks are not touched by a text edit
    assert st.count("voice-stale: fa") == 3 and "voice-stale: fa, en" in st  # every line of the scene got the flag it had before
    page.wait_for_selector("text=متن تازهٔ بلوک مشترک")
    assert page.locator("section[data-scene=scene-01] .it.sp.vstale").count() == 3
    red = page.evaluate("""() => { const c = getComputedStyle(document.querySelector('section[data-scene=scene-01] .it.sp.vstale .vgen')).color.match(/\\d+/g).map(Number); return c; }""")
    assert red[0] > red[1] + 60 and red[0] > red[2] + 60, red
    assert "کهنه" in page.get_attribute("section[data-scene=scene-01] .it.sp.vstale .vgen", "aria-label")
    assert page.evaluate("getComputedStyle(document.querySelector('.it.sp.vstale .who'), '::after').content") in ("none", "normal", '""')
    fresh = page.locator(".it.sp:not(.vstale) .vgen")
    if fresh.count():
        c = fresh.first.evaluate("e => getComputedStyle(e).color.match(/\\d+/g).map(Number)")
        assert not (c[0] > c[1] + 60 and c[0] > c[2] + 60), c


@test
def choosing_a_voice_is_written_under_its_line(proj, page):
    """The ‹2/3› button writes «voice: fa=...» under the dialogue line and takes only that entry out of the old scene-level voice-pick."""
    if not shutil.which("ffmpeg"):
        print("   (skipped: no ffmpeg to make test audio)", end="")
        return
    use_story(proj, page)
    atb(page, 2)
    btn = "#b2 .vv[data-vv=fa] >> nth=0"
    assert page.inner_text(btn).strip() == "‹۲/۳›"  # the old voice-pick (eleven-v3) is what plays
    page.click(btn)
    proj.wait("scenario/story.txt", "en: This is Ali.\nvoice: fa=eleven-v4")
    st = proj.story()
    i = st.index("say: راوی | این علیه.")
    assert st[i:].split("\n")[1:3] == ["en: This is Ali.", "voice: fa=eleven-v4"], st[i:i + 200]
    head = st.split("[IMG001]")[0]
    assert "voice-pick: IMG001_2.en=default" in head and "IMG001_1.fa" not in head
    page.click(btn)  # ‹1/3›: the plain old file
    proj.wait("scenario/story.txt", "voice: fa=default")
    assert proj.api("/api/voicepick", {"id": "IMG001_2", "lang": "en", "variant": ""})[0] == 200  # no scene needed any more
    proj.wait("scenario/story.txt", "voice-pick", absent=True)
    assert proj.api("/api/voicepick", {"id": "NOPE_1", "lang": "en", "variant": ""})[0] == 400


@test
def line_endpoints_take_a_picture_id(proj, page):
    """/api/line, /add, /delete and /issue address a line by picture id (index counted from its [IMG] line); the old scene form still works."""
    use_story(proj, page)
    base = {"image": "IMG002"}
    code, r = proj.api("/api/line", dict(base, index=3, old="این علیه. صبح‌ها بدون قهوه آدم نیست.", new="با شناسهٔ تصویر", op="edit"))
    assert code == 200
    proj.wait_in("[IMG002]", "say: راوی | با شناسهٔ تصویر")
    assert proj.api("/api/line", dict(base, index=3, old="چیز دیگر", new="x", op="edit"))[0] == 409
    assert proj.api("/api/line", dict(base, index=40, old="x", new="x"))[0] == 400
    assert proj.api("/api/line", {"image": "IMG001", "index": 1, "old": "x", "new": "x"})[0] == 400  # IMG001 owns no lines
    assert proj.api("/api/line", {"image": "bad", "index": 1, "old": "x", "new": "x"})[0] == 400
    assert proj.api("/api/add", dict(base, after=5, kind="act", text="توضیح تازه"))[0] == 200
    proj.wait_in("[IMG002]", "act: توضیح تازه")
    assert "act: توضیح تازه" not in proj.story().split("[IMG003]")[1], "the new line belongs to the picture it was added to"
    assert proj.api("/api/issue", dict(base, index=2, message="نگاه کن"))[0] == 200
    proj.wait_in("[IMG002]", "format-issue: نگاه کن")
    assert proj.api("/api/issue", dict(base, index=3, clear=True))[0] == 200
    proj.wait_in("[IMG002]", "format-issue:", absent=True)
    _, data = proj.api("/api/project")
    act = next(i for b in data["scenes"][1]["blocks"] for i in b["items"] if i["k"] == "act" and i["fa"] == "توضیح تازه")
    assert proj.api("/api/delete", dict(base, index=act["ln"] - data["scenes"][1]["blocks"][1]["images"][0]["ln"], old="توضیح تازه"))[0] == 200
    proj.wait_in("[IMG002]", "توضیح تازه", absent=True)
    data = proj.api("/api/project")[1]
    old_form = next(i for b in data["scenes"][1]["blocks"] for i in b["items"] if i["k"] == "say" and i["id"] == "L001")
    assert proj.api("/api/line", {"scene": "scene-01", "index": old_form["ln"], "old": "خطی که شناسهٔ خودش را دارد.", "new": "فرم قدیمی", "op": "edit"})[0] == 200
    proj.wait_in("[IMG003]", "say: راوی | فرم قدیمی")
    assert proj.api("/api/flag", {"id": "L001", "lang": "fa", "value": False})[0] == 200
    assert proj.api("/api/flag", {"id": "NOPE_1", "lang": "fa", "value": True})[0] == 400
    assert proj.api("/api/regen", {"scene": "bad"})[0] == 400 and proj.api("/api/regen", {"image": "IMG9"})[0] == 400


@test
def undo_restores_story_byte_for_byte(proj, page):
    """Every structural edit keeps the file as it was in .kit/history/ (30 at most); POST /api/undo puts the newest back, byte for byte."""
    use_story(proj, page, "story.txt")
    orig = story_bytes(proj)
    assert proj.api("/api/undo", {})[0] == 400 and proj.api("/api/project")[1]["history"] == []
    assert proj.api("/api/addimage", {"scene": "scene-01"})[0] == 200
    step1 = story_bytes(proj)
    assert proj.api("/api/sceneoff", {"scene": "scene-02", "off": True})[0] == 200
    assert proj.api("/api/addscene", {"after": "scene-01", "title": "تازه", "images": 1})[0] == 200
    assert proj.api("/api/scenemove", {"scene": "scene-02", "step": -1})[0] == 200
    assert proj.api("/api/add", {"scene": "scene-01", "after": 5, "kind": "act", "text": "خط تازه"})[0] == 200
    assert proj.api("/api/delete", {"scene": "scene-01", "index": 5, "old": "علی با یک لیوان قهوه رد می‌شود."})[0] in (200, 409)
    assert proj.api("/api/addimage", {"scene": "scene-77"})[0] == 400  # a failed edit leaves no snapshot
    hist = proj.api("/api/project")[1]["history"]
    assert [h["label"] for h in hist][:5] == ["addimage", "sceneoff", "addscene", "scenemove", "add"], hist
    assert proj.api("/api/image", {"id": "IMG001", "note": "ordinary edits keep no snapshot"})[0] == 200
    assert len(proj.api("/api/project")[1]["history"]) == len(hist)
    code, r = proj.api("/api/undo", {})
    assert code == 409 and "force" in r["error"], "the file was edited after the last structural edit: refuse unless forced"
    assert proj.api("/api/undo", {"id": "20000101-000000-000000_add_00000000"})[0] == 409
    assert proj.api("/api/undo", {"force": True})[0] == 200
    assert os.path.isdir(os.path.join(proj.root, ".kit", "undone")) and os.listdir(os.path.join(proj.root, ".kit", "undone"))
    while proj.api("/api/project")[1]["history"]:
        assert proj.api("/api/undo", {"id": proj.api("/api/project")[1]["history"][-1]["id"]})[0] == 200
    assert story_bytes(proj) == orig, "undoing every structural edit gives back the very first file"
    assert step1 != orig
    for i in range(32):
        assert proj.api("/api/addimage", {"scene": "scene-01"})[0] == 200
    hist = proj.api("/api/project")[1]["history"]
    assert len(hist) == 30
    names = os.listdir(os.path.join(proj.root, ".kit", "history"))
    assert ".gitignore" in names and len([n for n in names if n.endswith(".txt")]) == 30
    for path in ("/.kit/history/%s.txt" % hist[0]["id"], "/.kit/history/.gitignore", "/.kit/"):
        try:
            urllib.request.urlopen(proj.url + path)
            raise AssertionError(path + " was served")
        except urllib.error.HTTPError as e:
            assert e.code == 404, (path, e.code)
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.locator("figure.shot").count() == 4 + 32


@test
def undo_after_a_page_edit(proj, page):
    """The page's own add / delete go through the same snapshot: delete a dialogue line in the page, undo, and the file is the one before."""
    before = story_bytes(proj)
    atb(page, 3)
    page.locator("#b3 .it.sp [data-del]").click()
    ask_ok(page, "حذف")
    proj.wait("scenario/story.txt", "و روز تمام شد.", absent=True)
    assert [h["label"] for h in proj.api("/api/project")[1]["history"]] == ["delete"]
    assert proj.api("/api/undo", {})[0] == 200
    assert story_bytes(proj) == before
    page.reload()
    page.wait_for_selector("text=و روز تمام شد.")


@test
def redo_after_undo_buttons_and_keys(proj, page):
    """A structural edit, then undo / redo from the buttons and the keys; keys are ignored inside a text box."""
    orig = story_bytes(proj)
    assert proj.api("/api/addimage", {"scene": "scene-01"})[0] == 200
    edited = story_bytes(proj)
    assert edited != orig
    page.reload()
    page.wait_for_selector("#bUndo:not([disabled])")
    assert page.locator("#bRedoEdit").is_disabled()
    page.click("#bUndo")
    page.wait_for_selector("#bRedoEdit:not([disabled])")
    assert story_bytes(proj) == orig
    page.click("#bRedoEdit")
    page.wait_for_selector("#bRedoEdit[disabled]")
    assert story_bytes(proj) == edited
    page.locator("body").press("Control+z")
    page.wait_for_selector("#bRedoEdit:not([disabled])")
    assert story_bytes(proj) == orig
    page.locator("body").press("Control+Shift+z")
    page.wait_for_selector("#bRedoEdit[disabled]")
    assert story_bytes(proj) == edited
    page.click("#bUndo")
    page.wait_for_selector("#bRedoEdit:not([disabled])")
    drawer(page, "filter")
    page.focus("#q")
    page.keyboard.press("Control+y")
    page.wait_for_timeout(400)
    assert story_bytes(proj) == orig and page.locator("#bRedoEdit").is_enabled()


@test
def regen_makes_only_the_stale_lines(proj, page):
    """Making voices works per stale line: all of them, or only the lines of one picture. A made line loses its flag, the others keep theirs
    (the old scene-level flag is moved onto the lines first). The network is faked here."""
    use_story(proj, page)
    head = ("import sys, os; sys.path.insert(0,'engine/tools'); import tts, jobs\n"
            "tts.synth=lambda *a: b'x'*6000; tts.load_key=lambda: 'k'; tts.voice_problem=lambda m,v: None\n")
    out = subprocess.run([sys.executable, "-c", head + "jobs.regen_job(image='IMG003'); print(jobs.JOB['state'], jobs.JOB['errors'])"],
                         cwd=proj.root, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0 and out.stdout.strip() == "done []", out.stdout + out.stderr[-400:]
    st = proj.story()
    made = lambda lg, id_: glob.glob(os.path.join(proj.root, "audio", lg, id_ + "_????????.mp3"))
    assert len(made("fa", "L001")) == 1 and len(made("en", "L001")) == 1  # the new name: <id>_<8 hex>.mp3, one take per language
    assert not made("fa", "IMG001_1")
    fa, en = [re.search(r"_([0-9a-f]{8})\.mp3", made(lg, "L001")[0]).group(1) for lg in ("fa", "en")]
    assert "voice: fa=%s, en=%s" % (fa, en) in st
    assert "voice-stale: en" not in st and st.count("voice-stale: fa") == 2 and "voice-stale" not in st.split("[IMG001]")[0]
    out = subprocess.run([sys.executable, "-c", head + "jobs.regen_job(); print('end')"], cwd=proj.root, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr[-400:]
    st = proj.story()
    assert "voice-stale" not in st
    assert len(made("fa", "IMG001_2")) == 1
    assert re.search(r"voice: fa=[0-9a-f]{8}", st) and "IMG001_1.fa" not in st


@test
def image_menu_moves_and_scene_marks(proj, page):
    """The «⋯» popover of a picture: one image up / down (over a scene header too), a slot after it, start a scene here, join the scene above.
    Everything is a text move in story.txt; undo gives the bytes back."""
    use_story(proj, page, "story.txt")
    orig = story_bytes(proj)
    fig = lambda i: "figure.shot[data-id=%s]" % i
    pop = ".blk.on figure.shot .pop.menu"
    at(page, "IMG001")
    more(page)
    assert page.get_attribute(".blk.on figure.shot [data-pact='more']", "aria-expanded") == "true"
    for gone in ("data-imv", "data-ipick", "data-iadd"):
        assert not page.locator(pop + " [%s]" % gone).count()
    assert not page.locator(pop + " [data-imerge]").count()
    page.keyboard.press("Escape")
    at(page, "IMG000")
    more(page)
    assert not page.locator(pop + " [data-togal]").count(), "the thumbnail picture has no move items"
    page.keyboard.press("Escape")
    at(page, "IMG001")
    more(page)
    page.click(pop + " [data-togal]")  # moving and adding pictures happens in the gallery
    page.wait_for_selector("#gallery .tile[data-id=IMG001]")
    page.evaluate("history.replaceState(null, '', '#review')")
    page.reload()
    page.wait_for_selector(".blk.on")
    at(page, "IMG002")
    more(page)
    assert page.locator(pop + " [data-isc]").count() == 1
    page.keyboard.press("Escape")
    at(page, "IMG001")
    more(page)
    assert page.locator(pop + " [data-isc]").count() == 0
    page.keyboard.press("Escape")
    at(page, "IMG002")
    more(page)
    page.click(pop + " [data-isc]")
    ask_ok(page)
    page.wait_for_selector("section[data-scene=scene-03] " + fig("IMG002"), state="attached")
    st = proj.story()
    assert "\n\n=== scene-03 | صحنهٔ جدید | - ===\n[IMG002]" in st and st.index("=== scene-03") < st.index("=== scene-02")
    assert label(page).startswith("صحنه ۲ · صحنهٔ جدید")
    at(page, "IMG003")
    assert label(page).startswith("صحنه ۳ · پایان")
    at(page, "IMG002")
    smore(page)
    spop = ".blk.on .pghead .pop.menu"
    assert page.locator(spop + " [data-imerge]").count() == 1
    page.click(spop + " [data-imerge]")  # join the scene above: only the header goes
    ask_ok(page, "ادغام")
    page.wait_for_function("document.querySelectorAll('section[data-scene=scene-01] figure.shot').length===2")
    assert page.locator("section[data-scene=scene-03]").count() == 0
    st = proj.story()
    assert "=== scene-03" not in st and "id: IMG001_1" in st and "id: IMG002_1" in st, "the old line ids were written out before the scene header moved"
    assert [h["label"] for h in proj.api("/api/project")[1]["history"]] == ["scenemark", "scenemark"]
    at(page, "IMG003")  # the first picture of the scene below: it can be joined to the one above (that scene has env text: asked)
    smore(page)
    page.click(spop + " [data-imerge]")
    ask_ok(page, "ادغام")
    page.wait_for_function("document.querySelectorAll('section[data-scene=scene-01] figure.shot').length===3")
    st = proj.story()
    assert "=== scene-02" not in st and "[IMG002]\nimage-stale: yes" in st and "env: غروب، کنار دریا." not in st
    assert proj.api("/api/undo", {})[0] == 200
    assert "env: غروب، کنار دریا." in proj.story()
    while proj.api("/api/project")[1]["history"]:
        assert proj.api("/api/undo", {})[0] == 200
    assert story_bytes(proj) == orig


@test
def move_endpoints_stale_and_four_digit(proj, page):
    """POST /api/move, /api/scenemark and /api/addimage from outside the page: positions, an existing id, a four-digit id, 409 for a stale page."""
    use_story(proj, page, "story.txt")
    orig = story_bytes(proj)
    code, r = proj.api("/api/move", {"ids": ["IMG003", "IMG001"], "before": "IMG002"})
    assert code == 200 and r["scene"] == "scene-01" and r["moved"] == 2
    st = proj.story()
    assert st.index("[IMG001]") < st.index("[IMG003]") < st.index("[IMG002]") and "=== scene-02" in st and "\n\n=== scene-02" in st
    page.evaluate("history.replaceState(null, '', '#review')")
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.locator("section[data-scene=scene-01] figure.shot").count() == 3
    assert page.locator("section[data-scene=scene-02] figure.shot").count() == 0
    code, r = proj.api("/api/move", {"ids": ["IMG001"], "before": "IMG001"})
    assert code == 200 and r["moved"] == 0
    assert [h["label"] for h in proj.api("/api/project")[1]["history"]] == ["move"], "a move onto itself keeps no snapshot"
    assert proj.api("/api/move", {"ids": ["IMG999"], "before": "IMG001"})[0] == 409
    assert proj.api("/api/move", {"ids": ["IMG001"], "after": "IMG999"})[0] == 409
    assert proj.api("/api/move", {"ids": ["IMG001"]})[0] == 400
    assert proj.api("/api/move", {"ids": ["IMG001"], "before": "IMG002", "after": "IMG003"})[0] == 400
    assert proj.api("/api/move", {"ids": ["IMG001"], "after": "IMG000"})[0] == 400, "nothing goes into the thumbnail scene"
    assert proj.api("/api/scenemark", {"op": "remove", "scene": "scene-77"})[0] == 409
    assert proj.api("/api/scenemark", {"op": "remove", "scene": "scene-02"})[0] == 400, "it has an env line: only with force"
    assert proj.api("/api/scenemark", {"op": "remove", "scene": "scene-02", "force": True})[0] == 200
    code, r = proj.api("/api/scenemark", {"op": "insert", "before": "IMG002", "title": "غار", "env": "تاریک"})
    assert code == 200 and r["scene"] == "scene-02", "the next free number (scene-02 was just removed)"
    assert proj.api("/api/scenemark", {"op": "edit", "scene": "scene-02", "title": "غار ۲", "fx": "برش"})[0] == 200
    assert "=== scene-02 | غار ۲ | - ===\nenv: تاریک\nfx: برش\n[IMG002]" in proj.story()
    code, r = proj.api("/api/addimage", {"before": "IMG002", "id": "IMG1000"})
    assert code == 200 and r["id"] == "IMG1000"
    assert proj.api("/api/addimage", {"before": "IMG002", "id": "IMG1000"})[0] == 409
    assert proj.api("/api/addimage", {"after": "IMG1000"})[1]["id"] == "IMG1001"
    page.evaluate("history.replaceState(null, '', '#review')")
    page.reload()
    page.wait_for_selector("figure.shot[data-id=IMG1000]", state="attached")
    assert page.locator("section[data-scene=scene-02] figure.shot").count() == 3
    code, r = proj.api("/api/image", {"id": "IMG1000", "note": "چهار رقمی"})
    assert code == 200 and "note: چهار رقمی" in proj.story()
    n = len(proj.api("/api/project")[1]["history"])
    while proj.api("/api/project")[1]["history"]:
        assert proj.api("/api/undo", {"force": True})[0] == 200
    assert n >= 6 and story_bytes(proj) == orig


PROBE = """async () => {
  const out = [];
  for (const b of document.querySelectorAll('button.ab[data-src]')) {
    const src = b.dataset.src, buf = await (await fetch(src)).arrayBuffer();
    const h = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-1', buf))).map(x => x.toString(16).padStart(2, '0')).join('').slice(0, 10);
    const dur = await new Promise(ok => { const a = new Audio(src); a.onloadedmetadata = () => ok(a.duration); a.onerror = () => ok(-1); });
    out.push([b.dataset.lg, src.split('?')[0], h, dur > 0.1]);
  }
  return out;
}"""


@test
def migrated_fixture_loads_and_plays_the_same_audio(proj, page):
    """An old project in the style of 1-mimo-white-head (old voice names, shared block, scene-level voice-pick, Premiere XML with D:/ paths) is migrated
    with tools/migrate.py --apply: the page loads, every 🔊 button plays (a real decodable mp3) the same bytes as before, from the new file names;
    --undo brings the old names back and the page shows the old files again."""
    sys.path.insert(0, HERE)
    import mimo
    for d in ("audio", "scenario"):  # (the default pictures stay: the open page may still ask for them)
        shutil.rmtree(os.path.join(proj.root, d), ignore_errors=True)
    mimo.build(proj.root, tools=False)
    page.reload()
    page.wait_for_selector(".blk.on")
    before = page.evaluate(PROBE)
    assert len(before) >= 10 and all(x[3] for x in before), before
    assert any("/IMG001_1" in x[1] or "IMG001_1." in x[1] for x in before) and not any("IMG001-1" in x[1] for x in before)
    run = lambda *a: subprocess.run([sys.executable, "engine/tools/migrate.py"] + list(a), cwd=proj.root, capture_output=True, text=True, encoding="utf-8")
    dry = run()
    assert dry.returncode == 0 and "IMG001-1" in dry.stdout and os.path.exists(os.path.join(proj.root, "audio", "en", "IMG001_1.mp3"))
    done = run("--apply")
    assert done.returncode == 0, done.stdout[-500:] + done.stderr[-500:]
    stamp = re.search(r"--undo (\d{8}-\d{6})", done.stdout).group(1)
    page.reload()
    page.wait_for_selector(".blk.on")
    after = page.evaluate(PROBE)
    assert [(x[0], x[2], x[3]) for x in after] == [(x[0], x[2], x[3]) for x in before], "every button plays the same audio"
    assert any("IMG001-1" in x[1] for x in after) and not any("IMG001_1" in x[1] or "/L007" in x[1] for x in after)
    assert "id: IMG006-1" in proj.story()
    assert run("--undo", stamp).returncode == 0
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.evaluate(PROBE) == before


@test
def intake_inbox_imports_batch(proj, page):
    """Inbox files, odd files of refs/ and the import log are in the project JSON and listed in the references tab; GET /api/batch gives the copy-ready batch text;
    with "watch_downloads": true the server moves a matching download by itself."""
    def put(rel, data):
        p = os.path.join(proj.root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data)
    put("inbox/sub/stray.jpg", png())
    put("images/refs/Engineering_sketch_a…_be66d232 (1).jpg", png())
    put(".kit/imports.tsv", "2026-11-24T10:00:00\tD:/Downloads/IMG001_x.jpg\timages/scenes/b01/IMG001_x.jpg\t9\n".encode("utf-8"))
    P = json.loads(urllib.request.urlopen(proj.url + "/api/project").read().decode("utf-8"))
    assert [(f["name"], f["kind"]) for f in P["inbox"]] == [("sub/stray.jpg", "image")], P["inbox"]
    assert [t["name"] for t in P["triage"]] == ["Engineering_sketch_a…_be66d232 (1).jpg"] and "Engineering" not in " ".join(r["name"] for r in P["refs"])
    assert P["imports"][0]["to"] == "images/scenes/b01/IMG001_x.jpg"
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "inbox")
    assert page.locator("#pInbox ul[data-inbox] li").count() == 1 and page.locator("#pInbox ul[data-triage] li").count() == 1 and page.locator("#pInbox ul[data-imports] li").count() == 1
    assert page.locator("#dmenu [data-panel=batch]").count() == 0 and page.locator("#pBatch").count() == 0  # the batch panel is gone (the gallery batch buttons stay)
    undrawer(page)
    code, b = proj.api("/api/batch?b=b01")
    assert code == 200 and b["ids"][:2] == ["IMG001", "IMG002"] and "=== IMG001 ===" in b["text"] and "[REFS TO ATTACH: STYLE_ANCHOR| CH_ALI]" in b["text"], b
    assert "Output name: IMG001" in b["text"]
    assert proj.api("/api/batch?b=zz")[0] == 400
    txt = urllib.request.urlopen(proj.url + "/api/batch?b=b01&format=text").read().decode("utf-8")
    assert txt == b["text"]
    # the server's own watcher thread
    dl = os.path.join(proj.tmp, "dl")
    os.makedirs(dl)
    open(os.path.join(proj.root, "kit-config.json"), "w").write(json.dumps({"watch_downloads": True, "downloads": dl}))
    proj.proc.terminate()
    proj.proc.wait(5)
    env = dict(os.environ, PORT=str(proj.port), IDLE_SECONDS="3600", PYTHONIOENCODING="utf-8")
    proj.proc = subprocess.Popen([sys.executable, os.path.join(proj.root, "engine", "tools", "serve.py")], cwd=proj.root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(50):
        try:
            urllib.request.urlopen(proj.url + "/api/ping", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    open(os.path.join(dl, "IMG002_sign_a1b2c3d4_2K.png"), "wb").write(png() + b"\0")
    open(os.path.join(dl, "IMG002_other_ep_a1b2c3d5.png"), "wb").write(png() + b"\1")
    dst = os.path.join(proj.root, "images", "scenes", "b01", "IMG002_sign_a1b2c3d4_2K.png")
    for _ in range(100):
        if os.path.exists(dst):
            break
        time.sleep(0.1)
    assert os.path.exists(dst) and not os.path.exists(os.path.join(dl, "IMG002_sign_a1b2c3d4_2K.png"))
    assert os.path.exists(os.path.join(dl, "IMG002_other_ep_a1b2c3d5.png"))  # another slug: left alone
    code, imp = proj.api("/api/imports")
    assert code == 200 and imp["watching"] is True and imp["imports"][0]["to"].endswith("IMG002_sign_a1b2c3d4_2K.png"), imp


def _inbox_put(proj, rel, data):
    p = os.path.join(proj.root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(data)


def _project(proj):
    return json.loads(urllib.request.urlopen(proj.url + "/api/project").read().decode("utf-8"))


@test
def inbox_list_shows_kinds_and_previews(proj, page):
    """The inbox panel lists image / audio / video rows (thumb, icons), hides a .csv with one muted line; the image opens the preview, audio plays inline."""
    _inbox_put(proj, "inbox/pic.png", png())
    _inbox_put(proj, "inbox/song.mp3", b"ID3" + b"\0" * 64)
    _inbox_put(proj, "inbox/clip.mp4", b"\0" * 64)
    _inbox_put(proj, "inbox/notes.csv", b"hi")
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "inbox")
    assert page.locator("#pInbox ul[data-inbox] li").count() == 3
    shown = page.locator("#pInbox ul[data-inbox] li").count() + page.locator("#pInbox ul[data-triage] li").count()
    trail = page.inner_text("#dmenu [data-panel=inbox] .trail").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    assert trail == str(shown), (trail, shown)
    xs = page.evaluate("[...document.querySelectorAll('#pInbox ul[data-inbox] [data-isend]')].map(b => b.getBoundingClientRect().x)")
    assert len(xs) == 3 and max(xs) - min(xs) < 1, xs
    assert page.locator("#pInbox li[data-kind=image] img.thumb[loading=lazy]").count() == 1
    assert page.locator("#pInbox li[data-kind=audio] svg").count() >= 1 and page.locator("#pInbox li[data-kind=video] svg").count() >= 1
    assert "notes.csv" not in page.inner_text("#pInbox") and "نشان داده نشد" in page.inner_text("#pInbox")
    page.click("#pInbox li[data-kind=image] [data-iprev]")
    page.wait_for_selector("#lb:not(.hide) img:not(.hide)")
    page.keyboard.press("Escape")
    page.click("#pInbox li[data-kind=audio] [data-iprev]")
    page.wait_for_selector("#pInbox li[data-kind=audio] audio[controls]")
    undrawer(page)


@test
def inbox_send_image_to_empty_slot(proj, page):
    """«بفرست به…» → «یک جای خالی…» → pick: the empty picture gets the file; #bUndo takes it back."""
    code, r = proj.api("/api/addimage", {"scene": "scene-01"})
    assert code == 200, r
    empty = r.get("id") or next(m["id"] for sc in _project(proj)["scenes"] if sc["id"] != "scene-00" for b in sc["blocks"] for m in b["images"] if not m.get("src"))
    _inbox_put(proj, "inbox/pic.png", png())
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "inbox")
    page.click("#pInbox [data-isend]")
    page.click("button[data-pick=slot]")
    page.click('button[data-pick="%s"]' % empty)
    for _ in range(40):
        m = next(m for sc in _project(proj)["scenes"] for b in sc["blocks"] for m in b["images"] if m["id"] == empty)
        if m.get("src"): break
        page.wait_for_timeout(100)
    assert m.get("src") and m["picked"], m
    undrawer(page)
    page.click("#bUndo")
    page.wait_for_timeout(600)
    m = next(m for sc in _project(proj)["scenes"] for b in sc["blocks"] for m in b["images"] if m["id"] == empty)
    assert not m["picked"], m  # undo reverts story.txt (the file stays where assign put it, as for any assign)


@test
def inbox_bulk_send_audio_and_undo(proj, page):
    """Tick two audio files, send them to music, then «برگردان» puts them back in inbox/."""
    _inbox_put(proj, "inbox/a.mp3", b"ID3" + b"\0" * 64)
    _inbox_put(proj, "inbox/b.mp3", b"ID3" + b"\0" * 64)
    page.reload()
    page.wait_for_selector(".blk.on")
    drawer(page, "inbox")
    page.check("#pInbox li[data-name='a.mp3'] [data-ipick]")
    page.check("#pInbox li[data-name='b.mp3'] [data-ipick]")
    page.click("[data-ibulk]")
    page.click("button[data-pick=music]")
    page.wait_for_function("document.querySelector('#toast button')")
    assert os.path.isfile(os.path.join(proj.root, "audio", "music", "a.mp3")) and os.path.isfile(os.path.join(proj.root, "audio", "music", "b.mp3"))
    page.click("#toast button")
    page.wait_for_timeout(500)
    assert os.path.isfile(os.path.join(proj.root, "inbox", "a.mp3")) and os.path.isfile(os.path.join(proj.root, "inbox", "b.mp3"))
    assert not os.path.exists(os.path.join(proj.root, "audio", "music", "a.mp3"))


@test
def scene_label_edits_title_env_fx(proj, page):
    """The scene label on the left page opens a small dialog for the title, the environment and the edit advice (POST /api/scenemark edit);
    Esc asks before throwing away edits; a scene changed outside the page gives a 409 and nothing is overwritten."""
    at(page, "IMG001")
    page.click(".blk.on .slabel")
    dlg = "dialog.dlg[data-kind=scene]"
    page.wait_for_selector(dlg + "[open]")
    assert page.input_value(dlg + " [data-sf=title]") == "شروع" and page.input_value(dlg + " [data-sf=env]") == "یک خیابان شلوغ، صبح." and page.input_value(dlg + " [data-sf=fx]") == "فید از سیاه"
    page.fill(dlg + " [data-sf=title]", "چیزی که ذخیره نمی‌شه")
    page.keyboard.press("Escape")  # unsaved: asks with paper dialog
    ask_ok(page, "ذخیره‌نشده")
    page.wait_for_selector(dlg, state="detached")
    assert "چیزی که ذخیره نمی‌شه" not in proj.story()
    page.click(".blk.on .slabel")
    page.fill(dlg + " [data-sf=title]", "آغاز تازه")
    page.fill(dlg + " [data-sf=env]", "یک کوچهٔ خلوت\nصبح زود")
    page.fill(dlg + " [data-sf=fx]", "زوم آهسته")
    page.click(dlg + " [data-ssave]")
    proj.wait("scenario/story.txt", "fx: زوم آهسته")
    assert "=== scene-01 | آغاز تازه | 0:00-0:15 ===\nenv: یک کوچهٔ خلوت" in proj.story()  # (two lines of the box are one env: line, like the inline editor)
    page.wait_for_selector(dlg, state="detached")
    page.wait_for_function("document.querySelector('.blk.on .slabel').textContent.includes('آغاز تازه')")
    page.click(".blk.on .slabel")
    page.wait_for_selector(dlg + "[open]")
    assert proj.api("/api/scenemark", {"op": "edit", "scene": "scene-01", "title": "عنوان بیرونی"})[0] == 200  # changed outside the page
    page.fill(dlg + " [data-sf=fx]", "چیز دیگر")
    page.click(dlg + " [data-ssave]")
    ask_ok(page, "عوض شده")
    page._errors[:] = [e for e in page._errors if "409" not in e]  # the refusal is the point of this test
    assert "=== scene-01 | عنوان بیرونی |" in proj.story() and "fx: چیز دیگر" not in proj.story()
    page.keyboard.press("Escape")
    assert proj.api("/api/scenemark", {"op": "edit", "scene": "scene-01", "title": ""})[0] == 400


@test
def language_pill_and_active_line(proj, page):
    """فا / EN shows the English lines; a click on a line makes it the active one (olive wash, counter «خط ۲ از ۲»); playing moves the wash along."""
    at(page, "IMG001")
    assert page.locator("#lang.en").count() == 0 and page.locator(".blk.on .en").count() == 0
    assert page.inner_text(".blk.on .cnt").strip() == "خط ۲ از ۳" and page.locator(".blk.on .it.cur").count() == 1  # the first spoken line is the active one
    en(page)
    assert page.locator("#lang.en").count() == 1 and page.locator(".blk.on .en").count() >= 2
    assert page.get_attribute(".blk.on", "data-bid") == "IMG001", "a reload keeps the picture on show"
    page.click(".blk.on .it >> nth=2", position={"x": 8, "y": 8})
    assert page.inner_text(".blk.on .cnt").strip() == "خط ۳ از ۳"
    assert page.locator(".blk.on .it.cur").count() == 1 and page.evaluate("getComputedStyle(document.querySelector('.blk.on .it.cur')).backgroundColor") != "rgba(0, 0, 0, 0)"
    en(page, False)
    assert page.locator(".blk.on .en").count() == 0


@test
def autoplay_goes_picture_by_picture(proj, page):
    """Auto-play shows each picture while its lines play, then moves to the next one; the time under the picture counts."""
    if not shutil.which("ffmpeg"):
        print("   (skipped: no ffmpeg to make test audio)", end="")
        return
    at(page, "IMG001")
    page.click("#play")
    page.wait_for_function("document.querySelector('#play').classList.contains('playing')")
    page.wait_for_function("document.querySelector('.blk.on .it.cur') && document.querySelector('.blk.on .it.cur').matches('.sp')")
    page.wait_for_function("document.querySelector('.blk.on').dataset.bid==='IMG002'", timeout=12000)  # on to the next picture by itself
    page.click("#play")
    page.wait_for_function("!document.querySelector('#play').classList.contains('playing')")
    assert page.get_attribute(".blk.on", "data-bid") == "IMG002"


@test
def keys_do_not_steal_typing(proj, page):
    """← → ↑ ↓ and Space only move between pictures / versions when you are not typing."""
    at(page, "IMG001")
    page.click("#bNote")
    page.focus("figure.shot[data-id=IMG001] textarea.nt")
    for k in ("ArrowRight", "ArrowDown", "Space"):
        page.keyboard.press(k)
    assert page.get_attribute(".blk.on", "data-bid") == "IMG001" and page.locator("#play.playing").count() == 0
    page.keyboard.press("Escape")
    page.click(".blk.on .it.sp .fa .v >> nth=0")
    page.keyboard.press("ArrowLeft")
    assert page.get_attribute(".blk.on", "data-bid") == "IMG001"
    page.keyboard.press("Escape")


@test
def archive_buttons_under_the_picture_and_the_old_rejected_folder(proj, page):
    """Two icons under the picture: «archive» sends the shown version to the archive (a toast brings it back), «the archive» opens a popup grid with
    ‹ › and «bring back»; files of an old `_rejected/` folder show up there too, and the «rejected» link under the picture is gone."""
    at(page, "IMG001")
    f = "figure.shot[data-id=IMG001]"
    rej = os.path.join(proj.root, "images", "scenes", "_rejected")
    os.makedirs(rej, exist_ok=True)
    shutil.copy2(os.path.join(proj.root, "images", "scenes", "IMG001_start.png"), os.path.join(rej, "IMG001_old_deadbeef.png"))
    page.reload()
    page.wait_for_selector(f)
    assert page.locator(f + " .rj").count() == 0  # no more «ردشده‌ها» link
    assert page.locator(f + " [data-pact=arch]").is_visible() and page.locator(f + " [data-pact=archlist]").is_visible()
    assert page.evaluate("document.querySelector('figure.shot[data-id=IMG001] .pacts').parentElement.matches('figure.shot')")  # the icons sit under the picture they act on
    page.click(f + " [data-pact=arch]")
    page.wait_for_selector("#toast button")
    assert os.path.exists(os.path.join(proj.root, "images", "archive", "IMG001_start_a1b2c3.png")) or os.path.exists(os.path.join(proj.root, "images", "archive", "IMG001_start.png"))
    page.click("#toast button")  # «بازگردانی» puts it back
    page.wait_for_function("document.querySelectorAll('figure.shot[data-id=IMG001] [data-vn]').length > 0")
    assert not os.path.exists(os.path.join(proj.root, "images", "archive", "IMG001_start_a1b2c3.png"))
    page.click(f + " [data-pact=archlist]")
    page.wait_for_selector("dialog.archdlg .atile")
    assert page.locator("dialog.archdlg .atile").count() == 1  # the file of the old _rejected folder
    page.click("dialog.archdlg .atile")
    page.wait_for_selector("dialog.archdlg .aview img")
    page.click("dialog.archdlg [data-ar=list]")
    page.wait_for_selector("dialog.archdlg .agrid")
    page.click("dialog.archdlg [data-ar=close]")
    page.click(f + " [data-pact=archlist]")
    page.click("dialog.archdlg .atile")
    page.click("dialog.archdlg [data-ar=restore]")  # an old rejected file comes back as a version
    page.wait_for_function("document.querySelectorAll('figure.shot[data-id=IMG001] [data-vn]').length > 0")
    page.wait_for_function("document.querySelector('figure.shot[data-id=IMG001] img').src.includes('IMG001_old_deadbeef')")  # and it is the one on show
    assert not os.path.exists(os.path.join(rej, "IMG001_old_deadbeef.png"))
    assert os.path.exists(os.path.join(proj.root, "images", "scenes", "IMG001_old_deadbeef.png"))


@test
def voices_panel_has_three_sections_and_tones_can_be_added_marked_and_removed(proj, page):
    """Voices panel: default model, speakers, tones. A tone is added with a Persian name and an English tag, marked works / does not work for the
    default model, removed again; the tone list of the per-line menu shows the Persian name only (no English tag as a label)."""
    voices_dlg(page)
    assert page.locator("dialog.vdlg [data-vtab]").count() == 4
    assert page.locator("dialog.vdlg .vpane[data-pane=spk] .vcard").count() >= 2
    voices_dlg(page, "tone")
    assert page.locator("#tonel option[label]").count() == 0  # the English tag used to be the label of every option
    page.fill("#tnfa", "غمگین")
    page.fill("#tntag", "[sad]")
    page.click("[data-tadd]")
    page.wait_for_selector('dialog.vdlg .vpane[data-pane=tone] .vcard:has-text("غمگین")')
    assert '"[sad]"' in proj.read("voices/voice-config.json")
    assert page.locator('#tonel option[value="غمگین"]').count() == 1
    code, body = proj.api("/api/tone", {"op": "add", "fa": "غمگین", "tag": "[sad]"})  # the same tone again is refused
    assert code == 400, (code, body)
    code, body = proj.api("/api/tone", {"op": "add", "fa": "x", "tag": "sad"})  # a tag must look like [word]
    assert code == 400
    cid = json.loads(proj.read("voices/voice-config.json"))["tones"][-1]["id"]
    code, _ = proj.api("/api/voicetest", {"model": json.loads(proj.read("voices/voice-config.json"))["models"] and list(json.loads(proj.read("voices/voice-config.json"))["models"])[0], "tone": cid, "result": "good"})
    assert code == 200
    page.click('dialog.vdlg .vpane[data-pane=tone] .vcard:has-text("غمگین") [data-tdel]')
    ask_ok(page, "حذف")
    page.wait_for_function("!document.querySelector('dialog.vdlg .vpane[data-pane=tone]').innerText.includes('غمگین')")
    assert '"[sad]"' not in proj.read("voices/voice-config.json")


@test
def export_for_the_editor_holds_only_the_chosen_files(proj, page):
    """Menu «خروجی برای ادیتور»: one zip with the review page, the scenario and ONLY the chosen picture versions and voice takes, plus a README for the editor."""
    import zipfile
    on_disk = [n for n in os.listdir(os.path.join(proj.root, "images", "scenes")) if n.startswith("IMG001")]
    assert len(on_disk) == 2  # two versions of IMG001 on disk
    tools_dlg(page, "export")
    page.wait_for_selector("[data-ex=go]")
    page.click("[data-ex=go]")
    page.wait_for_function("document.querySelector('[data-r=zip]') && document.querySelector('[data-r=zip]').innerText.includes('آماده شد')", timeout=90000)
    z = os.path.join(os.path.dirname(proj.root), os.path.basename(proj.root) + "-for-editor.zip")
    names = zipfile.ZipFile(z).namelist()
    base = os.path.basename(proj.root) + "/"
    for want in ("README-FOR-EDITOR.txt", "engine/review.html", "click-for-review.bat", "scenario/story.txt", "prompts/prompts.txt", "engine/tools/serve.py"):
        assert base + want in names, want
    assert len([n for n in names if "/images/scenes/IMG001" in n]) == 1  # one of the two versions
    assert base + ".env" not in names and not any("/archive/" in n for n in names)
    if shutil.which("ffmpeg"):
        disk = [n for n in os.listdir(os.path.join(proj.root, "audio", "fa")) if n.endswith(".mp3")]
        assert len([n for n in names if "/audio/fa/" in n and n.endswith(".mp3")]) < len(disk)  # the other takes stay out


@test
def help_panel_shows_the_guide_cards_with_more(proj, page):
    """Help in the drawer: the cards of skills/how-to-write-prompts-for-flow.md (one-line summary, «more» opens the rest), the version at the end, and a project's own scripts card."""
    os.makedirs(os.path.join(proj.root, "skills"), exist_ok=True)
    shutil.copy2(os.path.join(ENG, "skills", "how-to-write-prompts-for-flow.md"), os.path.join(proj.root, "skills"))
    open(os.path.join(proj.root, "skills", "project-scripts.md"), "w", encoding="utf-8").write("# x" + chr(10) * 2 + "## خروجی پریمیر" + chr(10) + "- **دستور:** `python tools/export_premiere.py`" + chr(10))
    drawer(page, "help")
    page.wait_for_selector("#pHelp .hcard")
    n = page.locator("#pHelp [data-hmore]").count()
    assert n >= 9, n  # the cards of the guide + the project's own scripts
    assert "اسکریپت‌های این پروژه" in page.inner_text("#pHelp")
    assert page.locator("#pHelp .hbody:visible").count() == 0  # only summaries at first
    page.click("#pHelp [data-hmore] >> nth=1")
    page.wait_for_selector("#pHelp .hbody:visible")
    assert "دستور" in page.inner_text("#pHelp .hbody:visible") and page.locator("#pHelp .hbody:visible").count() == 1
    assert "نسخهٔ کیت" in page.inner_text("#pHelp")


@test
def approved_filter_needs_a_picture_file_and_help_uses_api(proj, page):
    """«تأیید‌شده» counts only a picture with a file, status ok and not set aside; help comes from /api/help."""
    r = page.evaluate("""async () => { const c = await import('/tools/ui/core.js'); const f = m => c.matchFilter(m, 'ok');
      return [f({ src: 'a.png', status: 'ok' }), f({ status: 'ok' }), f({ src: 'a.png', status: 'ok', off: true }), f({ src: 'a.png', status: 'redo' })]; }""")
    assert r == [True, False, False, False], r
    h = page.evaluate("fetch('/api/help').then(r => r.json())")
    assert set(h) == {"guide", "scripts"}, h
    assert page.evaluate("fetch('/favicon.ico').then(r => r.status)") == 204


@test
def en_on_by_default_and_the_choice_is_remembered(proj, page):
    """t82: a new user (nothing saved) sees the English lines; the فا / EN choice is remembered over a reload."""
    ctx = page.context.browser.new_context(viewport={"width": 1280, "height": 900}, locale="fa-IR")
    try:
        p = ctx.new_page()
        p.goto(proj.url + "/review.html#IMG001")
        p.wait_for_selector(".blk.on")
        assert p.evaluate("document.querySelector('#showEN').checked") is True
        p.click("#lang")
        p.wait_for_timeout(500)
        assert p.evaluate("localStorage.getItem('showEN')") == "0"
        p.reload()
        p.wait_for_selector(".blk.on")
        assert p.evaluate("document.querySelector('#showEN').checked") is False
    finally:
        ctx.close()


@test
def settings_panel_writes_the_key_and_the_watcher_switch(proj, page):
    """Settings in the drawer: the key goes to .env (never shown again), the Downloads folder and the watcher switch go to kit-config.json, a foreign origin is refused."""
    drawer(page, "keys")
    page.wait_for_selector('[data-sset="keyopen"]')
    assert page.is_hidden("#skey")  # the key field is not always open: it opens with «افزودن کلید» / «تغییر»
    page.click('[data-sset="keyopen"]')
    page.wait_for_selector("#skey", state="visible")
    page.fill("#skey", "sk-or-v1-testtesttest1234")
    page.click('[data-sset="key"]')
    page.wait_for_function("document.querySelector('#skey') && document.querySelector('#skey').value === ''")
    assert "OPENROUTER_API_KEY=sk-or-v1-testtesttest1234" in open(os.path.join(proj.root, ".env"), encoding="utf-8").read()
    assert "testtesttest1234" not in page.content() and "testtesttest1234" not in json.dumps(proj.api("/api/settings")[1])
    drawer(page, "settings")
    assert page.locator("#pSettings #skey").count() == 0
    page.wait_for_selector("#swatch")
    page.check("#swatch")  # the switch saves by itself (the test server starts with the watcher off)
    proj.wait("kit-config.json", '"watch_downloads": true')
    page.uncheck("#swatch")
    proj.wait("kit-config.json", '"watch_downloads": false')
    assert proj.api("/api/settings")[1]["watch"] is False
    req = urllib.request.Request(proj.url + "/api/settings", data=b"{}", headers={"Origin": "http://evil.example"})
    try:
        urllib.request.urlopen(req, timeout=5)
        raise AssertionError("a foreign origin was accepted")
    except urllib.error.HTTPError as e:
        assert e.code == 403


@test
def keys_test_button_visible_and_reports(proj, page):
    """After a key is saved the «تست کلید» button is visible without opening the box, and its result shows in a status line."""
    drawer(page, "keys")
    page.click('[data-sset="keyopen"]')
    page.fill("#skey", "sk-or-v1-testtesttest1234")
    page.click('[data-sset="key"]')
    page.wait_for_selector('[data-sset="test"]', state="visible")
    page.wait_for_selector("#skey", state="hidden")
    page.route("**/api/settings/testkey", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "message": "کلید درسته"})))
    page.click('[data-sset="test"]')
    page.wait_for_function("document.querySelector('#sktr') && document.querySelector('#sktr').textContent.includes('درسته')")
    assert page.get_attribute("#sktr", "role") == "status"


def _look_open(page):
    drawer(page, "settings")
    page.wait_for_selector("#look [data-theme-pick]")


def _lum(rgb):
    c = [int(x) / 255 for x in re.findall(r"\d+", rgb)[:3]]
    c = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def _body_lum(page):
    return _lum(page.evaluate("getComputedStyle(document.body).backgroundColor"))


@test
def look_theme_switch_and_persist(proj, page):
    """Pick «تیره»: html[data-theme=dark], a dark body, kept after reload; «کاغذی» brings the default back."""
    _look_open(page)
    page.click('[data-theme-pick=dark]')
    assert page.get_attribute("html", "data-theme") == "dark"
    assert page.get_attribute('[data-theme-pick=dark]', "aria-pressed") == "true"
    assert _body_lum(page) < 0.2
    page.reload()
    page.wait_for_function("window.__kit && window.__kit.S")
    assert page.get_attribute("html", "data-theme") == "dark" and _body_lum(page) < 0.2
    _look_open(page)
    page.click('[data-theme-pick=paper]')
    assert page.get_attribute("html", "data-theme") == "paper" and _body_lum(page) > 0.5


@test
def look_font_size_changes_text(proj, page):
    """Large font: the dialogue text is >10% bigger and the choice survives a reload."""
    fa = "parseFloat(getComputedStyle(document.querySelector('.fa')).fontSize)"
    page.wait_for_selector(".fa")
    base = page.evaluate(fa)
    _look_open(page)
    page.click('#look label:has(input[value=l])')
    assert page.evaluate(fa) > base * 1.1
    page.reload()
    page.wait_for_selector(".fa")
    assert page.evaluate(fa) > base * 1.1
    _look_open(page)
    page.click('#look label:has(input[value=m])')
    assert abs(page.evaluate(fa) - base) < 0.5


@test
def look_high_contrast_text_contrast(proj, page):
    """High contrast: dialogue text against its background is at least 7:1."""
    _look_open(page)
    page.click('[data-theme-pick=hc]')
    page.wait_for_selector(".fa")
    fg, bg = page.evaluate("""() => { const e = document.querySelector('.fa'); let b = e, bg = 'rgba(0, 0, 0, 0)';
      while (b && /, 0\\)|transparent/.test(bg)) { bg = getComputedStyle(b).backgroundColor; b = b.parentElement; }
      return [getComputedStyle(e).color, bg]; }""")
    a, b = sorted([_lum(fg) + .05, _lum(bg) + .05])
    assert b / a >= 7, (fg, bg, b / a)
    _look_open(page)
    page.click('[data-theme-pick=paper]')


@test
def tools_dialog_tabs_and_actions(proj, page):
    """«ابزارها» dialog: five tabs, folder buttons call /api/open with the right paths, update check/apply, Esc, singleton, both themes fit 390px."""
    tools_dlg(page)
    assert page.get_attribute("#toolsDlg [data-vtab=projects]", "aria-selected") == "true"
    tools_dlg(page, "flow")
    assert page.locator("dialog.vdlg").count() == 1
    tabs = page.locator("#toolsDlg [role=tab]")
    assert tabs.count() == 7 and page.locator("#toolsDlg [role=tablist]").count() == 1
    assert page.get_attribute("#toolsDlg [data-vtab=flow]", "aria-selected") == "true"
    page.focus("#toolsDlg [data-vtab=flow]")
    page.keyboard.press("ArrowLeft")  # RTL: left = next tab
    assert page.get_attribute("#toolsDlg [data-vtab=export]", "aria-selected") == "true"
    assert page.evaluate("document.activeElement.dataset.vtab") == "export"
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.dataset.vtab") == "flow"
    page.keyboard.press("End")
    assert page.evaluate("document.activeElement.dataset.vtab") == "update"
    page.keyboard.press("Home")
    assert page.get_attribute("#toolsDlg [data-vtab=projects]", "aria-selected") == "true"
    tools_dlg(page, "folders")
    want = {"project": ".", "images": "images", "audio": "audio", "voices": "voices", "inbox": "inbox", "docs": "docs",
            "scenario": "scenario/story.txt", "reference": "scenario/reference.txt", "prompts": "prompts/prompts.txt"}
    assert page.locator("#toolsDlg [data-open]").count() == 9
    rf = os.path.join(proj.root, "scenario", "reference.txt")
    if not os.path.exists(rf):
        open(rf, "w", encoding="utf-8").write("REF\n")
    for k, rel in want.items():
        with page.expect_response(lambda r: r.url.endswith("/api/open")) as ri:
            page.click("#toolsDlg [data-open=%s]" % k)
        j = ri.value.json()
        assert j["ok"] and j["path"] == rel, (k, j)
        page.wait_for_function("document.querySelector('#toast') && document.querySelector('#toast').innerText.includes('باز شد')")
    tools_dlg(page, "update")
    assert page.inner_text("#toolsDlg [data-ver]").strip()
    page.click("#toolsDlg [data-t=check]")  # (the update tab itself is tested in run_update.py)
    page.wait_for_selector("#toolsDlg [data-upstate]")
    page.wait_for_function("!document.querySelector('#toolsDlg [data-t=check]').disabled")
    assert page.is_enabled("#toolsDlg [data-t=update]") and page.is_enabled("#toolsDlg [data-t=check]")
    page.evaluate("document.querySelector('#menuBtn').click()")  # modal: a second open must not duplicate
    page.evaluate("import('/tools/ui/toolsdlg.js').then(m => m.openToolsDialog('export'))")
    assert page.locator("dialog.vdlg").count() == 1
    assert page.locator("#toolsDlg [data-ex]").count() >= 4
    page.set_viewport_size({"width": 390, "height": 800})
    for theme in ("light", "dark"):
        page.emulate_media(color_scheme=theme)
        for tb in ("projects", "flow", "export", "folders", "update"):
            page.click("#toolsDlg [data-vtab=%s]" % tb)
            assert page.evaluate("(() => { const d = document.querySelector('#toolsDlg'); return d.scrollWidth <= d.clientWidth + 1; })()"), (theme, tb)
    page.keyboard.press("Escape")
    page.wait_for_selector("#toolsDlg", state="detached")


@test
def tools_dialog_ai_tab(proj, page):
    """AI tab: 7 job cards, a model change is kept in kit-config.json, an own key goes to .env (never in the page), off removes it."""
    tools_dlg(page, "ai")
    page.wait_for_selector("#toolsDlg [data-job=translate]")
    assert page.locator("#toolsDlg [data-job]").count() == 7
    page.fill("#toolsDlg [data-job=translate] [data-ai-model]", "google/gemini-3.1-flash-lite")
    page.press("#toolsDlg [data-job=translate] [data-ai-model]", "Tab")
    page.wait_for_function("document.querySelector('[data-aistat]').innerText.includes('ذخیره شد')")
    proj.wait("kit-config.json", "google/gemini-3.1-flash-lite")
    page.reload()
    tools_dlg(page, "ai")
    page.wait_for_selector("#toolsDlg [data-job=translate]")
    assert page.input_value("#toolsDlg [data-job=translate] [data-ai-model]") == "google/gemini-3.1-flash-lite"
    page.check("#toolsDlg [data-job=translate] [data-ai-own]")
    page.fill("#toolsDlg [data-job=translate] [data-ai-key]", "sk-or-v1-ownkeytest9999")
    page.click("#toolsDlg [data-job=translate] [data-ai=save]")
    proj.wait(".env", "OPENROUTER_API_KEY_TRANSLATE=")
    assert "sk-or-v1-ownkeytest9999" not in page.content()
    page.wait_for_function("document.querySelector('[data-job=translate] [data-ai-key]').value === ''")
    page.uncheck("#toolsDlg [data-job=translate] [data-ai-own]")
    page.wait_for_function("!document.querySelector('[data-job=translate] [data-ai-own]').checked")
    page.wait_for_timeout(500)
    assert "OPENROUTER_API_KEY_TRANSLATE" not in open(os.path.join(proj.root, ".env"), encoding="utf-8").read()


@test
def tools_dialog_ai_keeps_other_key(proj, page):
    """AI tab: saving one card keeps a key typed in another card and the focus; the key box clears only after success."""
    tools_dlg(page, "ai")
    page.wait_for_selector("#toolsDlg [data-job=translate]")
    page.check("#toolsDlg [data-job=image] [data-ai-own]")
    page.fill("#toolsDlg [data-job=image] [data-ai-key]", "typed-not-saved")
    page.fill("#toolsDlg [data-job=translate] [data-ai-model]", "openai/gpt-4o-mini")
    page.press("#toolsDlg [data-job=translate] [data-ai-model]", "Tab")
    page.wait_for_function("document.querySelector('[data-aistat]').innerText.includes('ذخیره شد')")
    assert page.input_value("#toolsDlg [data-job=image] [data-ai-key]") == "typed-not-saved"
    assert page.is_checked("#toolsDlg [data-job=image] [data-ai-own]")


@test
def tools_dialog_ai_bad_model(proj, page):
    """AI tab: an empty or invalid model is not sent; the field goes back and a Persian message shows."""
    tools_dlg(page, "ai")
    page.wait_for_selector("#toolsDlg [data-job=translate]")
    old = page.input_value("#toolsDlg [data-job=translate] [data-ai-model]")
    for bad in ("", "a b"):
        page.fill("#toolsDlg [data-job=translate] [data-ai-model]", bad)
        page.press("#toolsDlg [data-job=translate] [data-ai-model]", "Tab")
        page.wait_for_function("document.querySelector('[data-aistat]').innerText.includes('نام مدل درست نیست')")
        assert page.input_value("#toolsDlg [data-job=translate] [data-ai-model]") == old


@test
def tools_tabs_phone_one_row(proj, page):
    """At 390px the tools tab strip is one scrolling row; the last tab still opens its pane."""
    page.set_viewport_size({"width": 390, "height": 844})
    try:
        tools_dlg(page)
        r = page.evaluate("(() => { const n = document.querySelector('#toolsDlg .vtabs'); return [n.getBoundingClientRect().height, n.scrollWidth, n.clientWidth]; })()")
        assert r[0] < 60 and r[1] > r[2], r
        page.click("#toolsDlg [data-vtab=update]")
        assert page.is_visible("#toolsDlg .vpane[data-pane=update]")
    finally:
        page.set_viewport_size({"width": 1280, "height": 800})


@test
def tools_dialog_export_busy(proj, page):
    """Export tab: a held /api/pack keeps the zip button disabled + busy text after close/reopen; result shows after; clips checkbox persists."""
    held = []
    page.route("**/api/pack", lambda route: held.append(route))
    try:
        tools_dlg(page, "export")
        page.check("#toolsDlg [data-r=clips]")
        page.click("#toolsDlg [data-ex=go]")
        close_vdlg(page)
        tools_dlg(page, "export")
        assert page.is_disabled("#toolsDlg [data-ex=go]")
        assert "در حال ساخت زیپ" in page.inner_text("#toolsDlg [data-r=zip]")
        assert page.is_checked("#toolsDlg [data-r=clips]")
        page.wait_for_timeout(1500)
        assert len(held) == 1
        held[0].continue_()
        page.wait_for_function("document.querySelector('#toolsDlg [data-r=zip]').innerText.includes('آماده شد')", timeout=60000)
        assert page.is_enabled("#toolsDlg [data-ex=go]")
        assert page.is_checked("#toolsDlg [data-r=clips]")
        assert page.evaluate("localStorage.getItem('srk.export.clips')") == "1"
    finally:
        page.unroute("**/api/pack")
        page.evaluate("localStorage.removeItem('srk.export.clips')")


@test
def tools_dialog_projects(proj, page):
    """Tools > پروژه‌ها: current project listed; create «فیلم تازه», accept confirm, window.open gets another port whose /api/whoami is the new root."""
    tools_dlg(page, "projects")
    page.wait_for_selector("#tdProjList .vcard")
    assert os.path.basename(proj.root) in page.inner_text("#tdProjList") and "همین" in page.inner_text("#tdProjList")
    assert proj.root in page.inner_text("#toolsDlg [data-cur]")
    page.evaluate("window.__opened = []; window.open = (u, t) => { if (t === '_blank') window.__opened.push(u); return null; }")
    parent = os.path.join(proj.tmp, "parents")
    os.makedirs(parent)
    page.fill("#tdProjParent", parent)
    page.fill("#tdProjName", "فیلم تازه")
    page.click("#tdProjNewBtn")
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_function("window.__opened.length === 1", timeout=30000)
    url = page.evaluate("window.__opened[0]")
    assert url, page.inner_text("#tdProjMsg")
    root = os.path.join(parent, "فیلم تازه")
    try:
        origin = "http://" + url.split("//", 1)[1].split("/")[0]
        assert origin != proj.url, url
        who = json.load(urllib.request.urlopen(origin + "/api/whoami", timeout=5))
        assert who["root"].endswith("فیلم تازه"), who
    finally:
        try:
            pid = json.load(open(os.path.join(root, ".kit", "server.json"), encoding="utf-8"))["pid"]
            os.kill(pid, 15)
        except Exception:
            pass
    page.click("#tdProjOpenBtn")  # empty path: a local hint, no request
    assert "مسیر" in page.inner_text("#tdProjMsg")
    page.set_viewport_size({"width": 390, "height": 800})
    assert page.evaluate("(() => { const d = document.querySelector('#toolsDlg'); return d.scrollWidth <= d.clientWidth + 1; })()")


@test
def project_open_message_when_tab_opens(proj, page):
    """A real window.open gives a page: the message says the tab opened (not «بست»)."""
    tools_dlg(page, "projects")
    page.wait_for_selector("#tdProjList .vcard")
    parent = os.path.join(proj.tmp, "parents2")
    os.makedirs(parent)
    page.fill("#tdProjParent", parent)
    page.fill("#tdProjName", "second")
    root = os.path.join(parent, "second")
    try:
        with page.context.expect_page(timeout=40000) as pi:
            page.click("#tdProjNewBtn")
            page.click("dialog.ask [data-ask=ok]")
        pi.value.close()
        page.wait_for_function("document.querySelector('#tdProjMsg').innerText.includes('زبانهٔ تازه باز شد')", timeout=10000)
    finally:
        try:
            pid = json.load(open(os.path.join(root, ".kit", "server.json"), encoding="utf-8"))["pid"]
            os.kill(pid, 15)
        except Exception:
            pass


@test
def bulk_remake_confirm_names_missing_prompt(proj, page):
    """The bulk «بساز» confirm itself names the pictures without a prompt."""
    pp = os.path.join(proj.root, "prompts", "prompts.txt")
    txt = open(pp, encoding="utf-8").read()
    open(pp, "w", encoding="utf-8").write(re.sub(r"=== IMG002 ===\n.*?\n\n", "", txt, flags=re.S))
    page.reload()
    at(page, "IMG001")
    page.click("figure.shot[data-id=IMG001] .pcheck")
    at(page, "IMG002")
    page.click("figure.shot[data-id=IMG002] .pcheck")
    page.wait_for_timeout(400)
    if not page.is_visible("#galBtn"):
        page.click("#moreBtn")
    page.click("#galBtn")
    page.wait_for_selector("#ggrid .tile.sel")
    page.click("#selbar [data-sel=img]")
    page.wait_for_selector("dialog.ask[open]")
    assert "پرامپت ندارد" in page.inner_text("dialog.ask") and "IMG002" in page.inner_text("dialog.ask")
    page.click("dialog.ask [data-ask=cancel]")


@test
def tools_dialog_upload_scenario(proj, page):
    """Tools > folders: upload a valid story (asks first, replaces story.txt, new title shows), then a plain text goes to inbox/."""
    sp = os.path.join(proj.root, "scenario", "story.txt")
    old = open(sp, encoding="utf-8").read()
    new = old.replace("| شروع |", "| آغازِ آپلودی |", 1)
    assert new != old
    tools_dlg(page, "folders")
    assert page.locator("#tdUpload").count() == 1
    page.set_input_files("#tdUpFile", files=[{"name": "story.txt", "mimeType": "text/plain", "buffer": new.encode("utf-8")}])
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_function("document.querySelector('[data-upl]').innerText.includes('جایگزین شد')")
    assert "آغازِ آپلودی" in open(sp, encoding="utf-8").read()
    page.wait_for_function("document.body.innerText.includes('آغازِ آپلودی')")
    before = open(sp, "rb").read()
    page.set_input_files("#tdUpFile", files=[{"name": "plain.txt", "mimeType": "text/plain", "buffer": b"hello world"}])  # not a kit story: no question, straight to inbox/
    page.wait_for_function("document.querySelector('[data-upl]').innerText.includes('inbox')")
    assert open(sp, "rb").read() == before
    assert any(f.endswith("_plain.txt") for f in os.listdir(os.path.join(proj.root, "inbox")))
    page.keyboard.press("Escape")


@test
def drawer_has_tools_group(proj, page):
    """The drawer menu has a «ابزارها» group with Flow and export; settings no longer holds the key."""
    page.click("#menuBtn")
    page.wait_for_selector("#dmenu .dgrp")
    groups = page.eval_on_selector_all("#dmenu .dgrp", "e => e.map(x => x.textContent)")
    assert "ابزارها" in groups
    nxt = page.evaluate("""() => { const g = [...document.querySelectorAll('#dmenu .dgrp')].find(x => x.textContent === 'ابزارها'); const r = []; for (let e = g.nextElementSibling; e && !e.classList.contains('dgrp'); e = e.nextElementSibling) r.push(e.dataset.panel); return r; }""")
    assert nxt == ["tools"], nxt
    page.click('[data-panel="settings"]')
    page.wait_for_selector("#swatch")
    assert page.locator("#pSettings #skey").count() == 0


@test
def gallery_undo_redo_buttons_and_keys(proj, page):
    """Undo/redo work in the gallery: both buttons are visible there, and Ctrl+Z / Ctrl+Shift+Z repaint the grid."""
    ids = lambda: page.eval_on_selector_all("#ggrid .tile[data-id]", "e => e.map(x => x.dataset.id)")
    orig = story_bytes(proj)
    code, _ = proj.api("/api/addimage", {"scene": "scene-01"})
    assert code == 200
    moved = story_bytes(proj)
    assert moved != orig
    page.goto(proj.url + "/review.html#gallery")
    page.reload()
    page.set_viewport_size({"width": 1500, "height": 900})  # the gallery button now stays in the bar, so it needs a little more room
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.wait_for_function("!document.querySelector('#bUndo').disabled")
    assert page.is_visible("#bUndo") and page.is_visible("#bRedoEdit")
    first = ids()
    page.click("#bUndo")
    page.wait_for_function("(a) => document.querySelector('#ggrid .tile[data-id]') && [...document.querySelectorAll('#ggrid .tile[data-id]')].map(x => x.dataset.id).join() !== a", arg=",".join(first))
    assert story_bytes(proj) == orig
    assert not page.is_disabled("#bRedoEdit") and page.is_disabled("#bUndo")
    page.click("#bRedoEdit")
    page.wait_for_function("(a) => [...document.querySelectorAll('#ggrid .tile[data-id]')].map(x => x.dataset.id).join() === a", arg=",".join(first))
    assert story_bytes(proj) == moved
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Control+z")
    page.wait_for_function("(a) => [...document.querySelectorAll('#ggrid .tile[data-id]')].map(x => x.dataset.id).join() !== a", arg=",".join(first))
    assert story_bytes(proj) == orig
    page.keyboard.press("Control+Shift+z")
    page.wait_for_function("(a) => [...document.querySelectorAll('#ggrid .tile[data-id]')].map(x => x.dataset.id).join() === a", arg=",".join(first))
    assert story_bytes(proj) == moved


@test
def undo_from_the_drawer(proj, page):
    """Undo last change: the drawer lists the snapshots (newest first) and one button puts the file back byte for byte; a file edited since asks first."""
    before = story_bytes(proj)
    at(page, "IMG003")
    page.locator("#b3 .it.sp [data-del]").click()
    ask_ok(page, "حذف")
    proj.wait("scenario/story.txt", "و روز تمام شد.", absent=True)
    settle(page)
    drawer(page)
    drawer(page, "archive")
    assert page.locator("#pUndo li").count() == 1
    assert page.locator("#pUndo .hist li").count() == 1 and "حذف خط" in page.inner_text("#pUndo .hist")
    proj.api("/api/image", {"id": "IMG001", "note": "edited after the delete"})  # the file changed since: refuse unless forced
    page.click("#pUndo [data-undo]")
    ask_ok(page, "force")
    page._errors[:] = [e for e in page._errors if "409" not in e]  # the refused first try is the point of this test
    page.wait_for_function("document.querySelectorAll('#pUndo .hist li').length===0 || document.querySelector('#toast').textContent.includes('برگشت')")
    proj.wait("scenario/story.txt", "و روز تمام شد.")
    assert "edited after the delete" not in proj.story() and story_bytes(proj) == before
    page.wait_for_selector("text=و روز تمام شد.", state="attached")
    undrawer(page)


@test
def noimg_block_and_icons_need_a_picture(proj, page):
    """A text above the first picture (old projects) has no picture: the picture icons and the stamp are off, and the lines still show."""
    use_story(proj, page)
    noimg = page.evaluate("document.querySelector('.blk.noimg').dataset.bid")
    at(page, noimg)
    assert page.locator(".blk.on figure.shot").count() == 0
    assert page.is_disabled("#aside")
    assert page.locator(".blk.on .it.act").count() == 1 and page.locator(".blk.on .ph").count() == 1
    assert page.locator("#apr.show").count() == 0
    page.keyboard.press("ArrowRight")
    page.wait_for_function("!document.querySelector('.blk.on').classList.contains('noimg')")
    assert page.locator(".blk.on figure.shot").count() == 1
    assert not page.is_disabled("#aside")


@test
def mobile_stack_and_drawer(proj, page):
    """Phone (390x844): one fixed page (bar, picture, playback line, scrolling text, action bar), the drawer takes ~80% from the right, the prompt is a
    bottom sheet, nothing scrolls sideways and every control is at least 44px."""
    ctx = page.context.browser.new_context(viewport={"width": 390, "height": 844}, locale="fa-IR", has_touch=True)
    ctx.add_init_script("try { localStorage.getItem('showEN') === null && localStorage.setItem('showEN', '0') } catch (e) {}")  # the older tests start in Persian; en_on_by_default checks the real default
    m = ctx.new_page()
    errs = []
    m.on("pageerror", lambda e: errs.append(str(e)))
    m.goto(proj.url + "/review.html#IMG001")
    m.wait_for_selector(".blk.on")
    m.wait_for_timeout(300)
    bar, img, txt = m.locator("#bar").bounding_box(), m.locator(".blk.on .imgs").bounding_box(), m.locator(".blk.on .txt").bounding_box()
    act = m.locator("#prev").bounding_box()
    assert bar["height"] <= 60 and bar["y"] < img["y"] < txt["y"] < act["y"], (bar, img, txt, act)
    assert img["width"] > 340 and txt["width"] > 340 and act["y"] + act["height"] <= 844 + 1
    assert m.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "no sideways scrolling"
    assert m.evaluate("document.body.scrollHeight <= innerHeight + 1"), "the page itself does not scroll; only the text does"
    assert m.locator("#approve").count() == 0 and m.locator("#aside").is_hidden()
    assert m.locator("#bPrompt").is_hidden() and m.locator("[data-fwd=bPrompt]").is_visible()

    def small():  # every visible control (buttons, inputs, selects) under 44px
        return m.evaluate("""() => [...document.querySelectorAll('button,input:not([type=hidden]):not([type=range]),select,summary,[role=button]')]
          .filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !e.closest('[hidden]'))
          .map(e => [e.id || e.className || e.tagName, Math.round(e.getBoundingClientRect().width), Math.round(e.getBoundingClientRect().height)])
          .filter(x => x[1] < 44 || x[2] < 44)""")
    assert not small(), small()
    m.click("[data-fwd=bPrompt]")  # the prompt as a bottom sheet
    m.wait_for_selector("dialog.pm[open]")
    m.wait_for_timeout(350)
    d = m.locator("dialog.pm").bounding_box()
    assert d["width"] >= 389 and abs(d["y"] + d["height"] - 844) < 2 and 0.7 * 844 <= d["height"] <= 0.8 * 844, d
    assert not small(), small()
    m.keyboard.press("Escape")
    m.wait_for_selector("dialog.pm", state="detached")
    m.click("#menuBtn")
    m.wait_for_function("document.body.classList.contains('dopen')")
    m.wait_for_timeout(300)
    d = m.locator("#drawer").bounding_box()
    assert 0.78 * 390 <= d["width"] <= 0.82 * 390 and d["x"] + d["width"] >= 389 and d["x"] > 50, d
    assert not small(), small()
    m.keyboard.press("Escape")  # Esc closes the drawer
    m.wait_for_function("!document.body.classList.contains('dopen')")
    m.click("#menuBtn")
    m.click("#dclose")
    m.wait_for_function("!document.body.classList.contains('dopen')")
    m.keyboard.press("ArrowRight")  # the keys still move between pictures
    m.wait_for_function("document.querySelector('.blk.on').dataset.bid!=='IMG001'")
    m.click("[data-fwd=bNote]")  # the bottom bar forwards to the real buttons
    m.wait_for_selector("dialog.nbox[open]")
    assert not errs, errs
    ctx.close()


@test
def delete_empty_slot(proj, page):
    """An empty slot can be deleted entirely (undo brings it back); a picture with a file only offers «set aside»."""
    st, res = proj.api("/api/addimage", {"after": "IMG001"})
    assert st == 200, res
    nid = res["id"]
    page.reload()
    page.wait_for_selector("figure.shot")
    at(page, nid)
    more(page)
    menu = page.inner_text(".blk.on figure.shot .pop.menu")
    assert "حذف جای خالی" in menu and "کنار بگذار" not in menu, menu
    page.click(".blk.on figure.shot .pop.menu [data-idel]")
    ask_ok(page, "این جای خالی حذف شود؟")
    proj.wait("scenario/story.txt", "[%s]" % nid, absent=True)
    settle(page)
    page.click("#bUndo")
    proj.wait("scenario/story.txt", "[%s]" % nid)
    at(page, "IMG001")
    more(page)
    menu = page.inner_text(".blk.on figure.shot .pop.menu")
    assert "کنار بگذار" in menu and "حذف جای خالی" not in menu, menu
    st, res = proj.api("/api/image", {"id": nid, "off": True})
    assert st == 200, res
    page.reload()
    page.wait_for_selector("figure.shot")
    at(page, nid)
    more(page)
    menu = page.inner_text(".blk.on figure.shot .pop.menu")
    assert "برگردان تصویر" in menu and "حذف جای خالی" not in menu, menu


@test
def engine_manifest_is_complete(proj, page):
    files = [l.strip() for l in open(os.path.join(KIT, "ENGINE.txt"), encoding="utf-8") if l.strip() and not l.startswith("#")]
    missing = [f for f in files if not os.path.exists(os.path.join(KIT, *f.split("/")))]
    assert not missing, "listed in ENGINE.txt but missing: %s" % missing
    import glob
    for pat in ("engine/tools/*.py", "engine/tools/*.json", "engine/tools/ui/*.js"):  # every shipped-type file must be listed
        for p in glob.glob(os.path.join(KIT, *pat.split("/"))):
            rel = os.path.relpath(p, KIT).replace(os.sep, "/")
            assert rel in files, "%s exists in KIT but ENGINE.txt does not list it" % rel
    html = open(os.path.join(ENG, "review.html"), encoding="utf-8").read()
    for ref in re.findall(r'(?:src|href)="(tools/[^"]+)"', html):  # everything the page loads must be shipped to projects
        assert "engine/" + ref in files, "review.html loads %s but ENGINE.txt does not list it" % ref
    css = open(os.path.join(ENG, "tools", "ui", "review.css"), encoding="utf-8").read()
    for ref in re.findall(r'@import url\("([^"]+)"\)', css):  # the style parts too
        assert "engine/tools/ui/" + ref in files, "review.css imports %s but ENGINE.txt does not list it" % ref


@test
def gallery_toolbar_search_filter_reorder_a11y(proj, page):
    """Gallery top bar: «n / m تأیید شده» with a bar and percent, search by id/text, the filter icon opens the filter panel, a reorder toggle; icon buttons are named;
    Esc closes the drawer."""
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    assert "تأیید شده" in page.inner_text("#gst") and "٪" in page.inner_text("#gpct") and page.locator("#gstat .gbar").is_visible()
    lg = page.locator(".glegend")
    assert lg.is_visible() and "نیاز به بازسازی" in lg.inner_text() and "شروع صحنه" in lg.inner_text()
    assert page.locator(".tile .dot[title]").count() >= 1
    assert all(t == "تأیید شده" for t in page.locator(".tile.ok .dot").evaluate_all("e=>e.map(x=>x.title)"))
    assert page.locator('.tile .sbar[title="شروع صحنه"]').count() >= 1
    n = page.locator("#ggrid .tile[data-id]").count()
    page.click("#gSearch")
    page.fill("#gq", "img001")
    assert page.locator("#ggrid .tile[data-id]:visible").count() == 1
    page.fill("#gq", "")
    assert page.locator("#ggrid .tile[data-id]:visible").count() == n
    page.click("#gSearch")
    assert page.locator("#gq").is_hidden()
    page.click("#gFilter")
    page.wait_for_function("document.body.classList.contains('dopen')")
    assert page.locator("#pFilter").is_visible()
    page.keyboard.press("Escape")
    page.wait_for_function("!document.body.classList.contains('dopen')")
    page.click("#gMove")
    assert page.locator("#gallery.reorder").count() == 1 and page.get_attribute("#gMove", "aria-pressed") == "true"
    bare = page.evaluate("""() => [...document.querySelectorAll('button')].filter(b => b.getClientRects().length && !b.textContent.trim() && !b.getAttribute('aria-label')).map(b => b.id || b.className)""")
    assert not bare, bare
    page.goto(proj.url + "/review.html#IMG001")
    page.wait_for_selector(".blk.on")
    bare = page.evaluate("""() => [...document.querySelectorAll('button')].filter(b => b.getClientRects().length && !b.textContent.trim() && !b.getAttribute('aria-label') && !b.title).map(b => b.id || b.className)""")
    assert not bare, bare


@test
def gallery_drag_edge_autoscroll_is_continuous(proj, page):
    page.set_viewport_size({"width": 1280, "height": 500})
    for _ in range(12):
        proj.api("/api/addimage", {"scene": "scene-01"})
    page.goto(proj.url + "/review.html")
    page.wait_for_selector("#ggrid .tile[data-id]")
    st = lambda: page.evaluate("document.querySelector('#gallery').scrollTop")
    page.locator('#ggrid .tile[data-id="IMG001"]').scroll_into_view_if_needed()
    a = page.locator('#ggrid .tile[data-id="IMG001"]').bounding_box()
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(a["x"] + a["width"] / 2 + 12, a["y"] + a["height"] / 2 + 12, steps=3)
    assert page.evaluate("document.body.classList.contains('gdrag')"), "drag did not start"
    r = page.locator("#gallery").bounding_box()
    page.mouse.move(r["x"] + r["width"] / 2, r["y"] + r["height"] - 10, steps=4)
    s0 = st()
    page.wait_for_timeout(600)
    assert st() > s0 + 60, (s0, st())
    page.mouse.move(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2, steps=4)
    page.wait_for_timeout(100)
    s1 = st()
    page.wait_for_timeout(300)
    assert abs(st() - s1) <= 2, (s1, st())
    page.mouse.up()
    page.wait_for_timeout(300)
    assert not page._errors, page._errors


@test
def gallery_drop_line_one_per_position_and_no_noop(proj, page):
    page.goto(proj.url + "/review.html")
    page.wait_for_selector("#ggrid .tile[data-id]")
    box = lambda i: page.locator('#ggrid .tile[data-id="%s"]' % i).bounding_box()
    vis = lambda: page.locator("#ggrid .gline:not([hidden])").count()
    def hover(i, f):
        b = box(i)
        page.mouse.move(b["x"] + b["width"] * f, b["y"] + b["height"] / 2, steps=4)
    def start(i):
        a = box(i)
        page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
        page.mouse.down()
        page.mouse.move(a["x"] + a["width"] / 2 + 12, a["y"] + a["height"] / 2 + 12, steps=3)
    def pos():
        return page.locator("#ggrid .gline").evaluate("e=>[e.style.left,e.style.top]")
    before = story_bytes(proj)
    start("IMG001")
    for i, f in (("IMG001", 0.8), ("IMG001", 0.2), ("IMG002", 0.8)):
        hover(i, f)
        assert vis() == 0, (i, f)
    hover("IMG003", 0.8)
    assert vis() == 1
    page.mouse.move(box("IMG001")["x"] + 5, box("IMG001")["y"] + 5, steps=4)
    page.mouse.up()
    page.wait_for_timeout(500)
    assert story_bytes(proj) == before, "a no-op drop must not change the story"
    start("IMG003")
    hover("IMG001", 0.2)  # after IMG001 == before IMG002
    a = pos()
    assert vis() == 1
    hover("IMG002", 0.8)
    assert vis() == 1 and pos() == a, (a, pos())
    page.mouse.up()
    page.wait_for_timeout(600)
    page.goto(proj.url + "/review.html")
    page.wait_for_selector("#ggrid .tile[data-id]")
    g = page.locator('#ggrid .gshead[data-scene="scene-01"] .gshandle').bounding_box()
    page.mouse.move(g["x"] + g["width"] / 2, g["y"] + g["height"] / 2)
    page.mouse.down()
    s = page.locator('#ggrid .gsec[data-scene="scene-01"]').bounding_box()
    page.mouse.move(g["x"] + 12, g["y"] + 12, steps=3)
    page.mouse.move(s["x"] + s["width"] / 2, s["y"] + s["height"] / 2, steps=6)
    assert page.locator("#ggrid .gsec.drop-before, #ggrid .gsec.drop-after").count() == 0
    page.mouse.up()


@test
def gallery_open_tiles_drag_picker_batch(proj, page):
    """The app opens on the gallery (#gallery); a tile opens the spread; drag reorders within a scene and across a scene boundary (/api/move);
    unplaced pictures are placed by the + button; the + tile's picker adds a slot; batch buttons copy the batch text; the menu item opens the same picker."""
    def order():
        P = proj.api("/api/project")[1]
        return [(sc["id"], im["id"]) for sc in P["scenes"] for b in sc["blocks"] for im in b["images"]]

    def drag(src, dst, right_half):
        a, b = page.locator('#ggrid .tile[data-id="%s"]' % src).bounding_box(), page.locator('#ggrid .tile[data-id="%s"]' % dst).bounding_box()
        page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
        page.mouse.down()
        page.mouse.move(a["x"] + a["width"] / 2 + 12, a["y"] + a["height"] / 2 + 12, steps=3)
        page.mouse.move(b["x"] + b["width"] * (0.8 if right_half else 0.2), b["y"] + b["height"] / 2, steps=8)
        assert page.locator("#ggrid .gline:not([hidden])").count() == 1, "the drop line shows while dragging"
        page.mouse.up()
        page.wait_for_timeout(600)
    page.goto(proj.url + "/review.html")
    page.wait_for_selector("#ggrid .tile[data-id]")
    assert page.evaluate("location.hash") == "#gallery" and page.locator("#ggrid .tile[data-id]").count() == 4
    assert page.locator("#list").is_hidden() and page.locator("#galBtn").is_visible()
    assert page.locator('#ggrid .tile[data-id="IMG001"] .gvc').count() == 1 and page.locator('#ggrid .tile[data-id="IMG002"] .gvc').count() == 0  # versions count only when > 1
    assert page.locator('#ggrid .tile[data-id="IMG003"].sb').count() == 1  # first picture of scene 2 carries the boundary tick
    page.click('#ggrid .tile[data-id="IMG002"]')  # a tile opens the spread on that picture
    page.wait_for_function("document.querySelector('.blk.on') && document.querySelector('.blk.on').dataset.bid === 'IMG002'")
    assert page.evaluate("location.hash") == "#IMG002" and page.locator("#gallery").is_hidden() and page.locator(".blk.on").get_attribute("data-bid") == "IMG002"
    page.click("#galBtn")
    page.wait_for_selector("#ggrid .tile[data-id]")
    assert page.evaluate("location.hash") == "#gallery" and page.locator("#list").is_hidden()
    drag("IMG002", "IMG001", True)  # right half = before (right-to-left page): within the scene
    assert order() == [("scene-00", "IMG000"), ("scene-01", "IMG002"), ("scene-01", "IMG001"), ("scene-02", "IMG003")], order()
    drag("IMG001", "IMG003", False)  # left half of the first picture of the next scene = after it: across the boundary
    assert order() == [("scene-00", "IMG000"), ("scene-01", "IMG002"), ("scene-02", "IMG003"), ("scene-02", "IMG001")], order()
    page.click("#gSel")  # select mode: two tiles, dragged together
    page.click('#ggrid .tile[data-id="IMG003"]')
    page.click('#ggrid .tile[data-id="IMG001"]')
    assert page.locator("#ggrid .tile.sel").count() == 2 and page.evaluate("location.hash") == "#gallery"
    drag("IMG003", "IMG002", True)
    assert order() == [("scene-00", "IMG000"), ("scene-01", "IMG003"), ("scene-01", "IMG001"), ("scene-01", "IMG002")], order()
    # pictures with a prompt or files but no marker
    open(os.path.join(proj.root, "prompts", "prompts.txt"), "a", encoding="utf-8").write("\n=== IMG010 ===\nA prompt without a place.\n")
    open(os.path.join(proj.root, "images", "scenes", "IMG011_x.png"), "wb").write(png())
    page.reload()
    page.wait_for_selector("#ggrid .tile[data-id]")
    assert [u["id"] for u in proj.api("/api/project")[1]["unplaced"]] == ["IMG010", "IMG011"], proj.api("/api/project")[1]["unplaced"]
    assert page.locator(".gun .uit").count() == 2
    page.click('[data-gun="IMG011"]')
    page.wait_for_selector('#ggrid .tile[data-id="IMG011"]')
    assert order()[-1] == ("scene-01", "IMG011"), order()  # after the last picture (scene 2 is empty by now)
    u = page.locator('.gun .uit[data-uid="IMG010"]').bounding_box()
    t = page.locator('#ggrid .tile[data-id="IMG011"]').bounding_box()
    page.mouse.move(u["x"] + 20, u["y"] + 10)
    page.mouse.down()
    page.mouse.move(u["x"] + 30, u["y"] - 20, steps=3)
    page.mouse.move(t["x"] + t["width"] * 0.2, t["y"] + t["height"] / 2, steps=8)
    page.mouse.up()
    page.wait_for_selector('#ggrid .tile[data-id="IMG010"]')
    assert order()[-1] == ("scene-01", "IMG010"), order()  # left half of IMG011 = after it; scene-00 does not take a new picture
    # the + tile: picker with a new empty slot
    n = len(order())
    page.locator("#ggrid [data-gdrop='scene-01']").click()
    page.wait_for_selector("dialog.gpick[open]")
    assert page.locator("dialog.gpick [data-pk=new]").count() == 1 and page.locator("dialog.gpick .pktile").count() == n
    page.click("dialog.gpick [data-pk=new]")
    page.wait_for_function("document.querySelectorAll('#ggrid .tile[data-id]').length == %d" % (n + 1))
    assert len(order()) == n + 1 and order()[-1][0] == "scene-01"
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=proj.url)
    page.click("[data-gbatch=b01]")
    page.wait_for_function("document.querySelector('#toast') && !document.querySelector('#toast').hidden && document.querySelector('#toast').textContent.includes('b01')")
    assert "=== IMG001 ===" in page.evaluate("navigator.clipboard.readText()")


@test
def gallery_scene_end_drop_and_keyboard_reorder(proj, page):
    """Gallery grouped by scene: drop zone at the end of each scene places picture via to_end_of_scene (/api/move);
    keyboard reorder with Alt+←/→ moves the focused/selected tile."""
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    assert page.locator("#ggrid .gsec").count() >= 2
    assert page.locator('#ggrid .gsec[data-scene="scene-01"] .gshead .gstitle').is_visible()
    assert page.locator('#ggrid .gsec[data-scene="scene-01"] [data-smore="scene-01"]').is_visible()
    assert page.locator('#ggrid [data-gdrop="scene-00"]').count() == 0
    assert page.locator('#ggrid [data-gdrop="scene-02"]').count() == 1

    def order():
        P = proj.api("/api/project")[1]
        return [(sc["id"], im["id"]) for sc in P["scenes"] for b in sc["blocks"] for im in b["images"]]

    a = page.locator('#ggrid .tile[data-id="IMG001"]').bounding_box()
    dz = page.locator('#ggrid [data-gdrop="scene-02"]').bounding_box()
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(a["x"] + a["width"] / 2 + 10, a["y"] + a["height"] / 2 + 10, steps=3)
    page.mouse.move(dz["x"] + dz["width"] / 2, dz["y"] + dz["height"] / 2, steps=8)
    page.mouse.up()
    page.wait_for_timeout(600)
    cur = order()
    assert ("scene-02", "IMG001") in cur, cur
    assert cur[-1] == ("scene-02", "IMG001"), cur

    page.focus('#ggrid .tile[data-id="IMG001"]')
    page.keyboard.press("Alt+ArrowRight")
    page.wait_for_timeout(600)
    cur = order()
    s2_imgs = [i for sc, i in cur if sc == "scene-02"]
    assert s2_imgs == ["IMG001", "IMG003"], s2_imgs
    page.keyboard.press("Alt+ArrowLeft")
    page.wait_for_timeout(600)
    cur = order()
    s2_imgs = [i for sc, i in cur if sc == "scene-02"]
    assert s2_imgs == ["IMG003", "IMG001"], s2_imgs


@test
def voice_rid_takes_play_from_srcs(proj, page):
    """New <id>_<rid>.mp3 takes (even in subfolders) resolve to their real path in both the voice dialog and the .vv switcher."""
    if not shutil.which("ffmpeg"):
        print("   (skipped: no ffmpeg to make test audio)", end="")
        return
    sub = os.path.join(proj.root, "audio", "fa", "b01")
    os.makedirs(sub, exist_ok=True)
    shutil.copy2(os.path.join(proj.root, "audio", "fa", "IMG001_1.mp3"), os.path.join(sub, "IMG001_1_a1b2c3d4.mp3"))
    page.reload()
    at(page, "IMG001")
    page.click("[data-vgen=IMG001_1]")
    page.wait_for_selector("dialog.dlg [data-dpick=fa][value=a1b2c3d4]")
    play_src = page.get_attribute("dialog.dlg [data-dpick=fa][value=a1b2c3d4] >> xpath=../..//button[@data-dplay]", "data-dplay")
    assert play_src == "audio/fa/b01/IMG001_1_a1b2c3d4.mp3", play_src
    assert urllib.request.urlopen(proj.url + "/" + play_src).status == 200
    page.click("dialog.dlg [data-dclose]")
    page.wait_for_selector("dialog.dlg", state="detached")
    btn = "#b1 .vv[data-vv=fa] >> nth=0"
    for _ in range(4):
        page.click(btn)
        page.wait_for_timeout(200)
        if "a1b2c3d4" in proj.story():
            break
    proj.wait("scenario/story.txt", "voice: fa=a1b2c3d4")
    ab_src = page.get_attribute("#b1 .ab[data-lg=fa] >> nth=0", "data-src")
    assert ab_src.startswith("audio/fa/b01/IMG001_1_a1b2c3d4.mp3?v="), ab_src


@test
def redo_gallery_filter_inbox_preview_and_regen_all(proj, page):
    """#bRedo & #morePop mark status: redo; gallery tiles & filter sync with S.filter/S.q and #fltChip; inbox images show previews; #spk offers regen-all."""
    at(page, "IMG001")
    page.click(".blk.on [data-pact=redo]")
    proj.wait_in("[IMG001]", "status: redo")
    page.wait_for_selector(".blk.on [data-pact=redo].has")
    page.wait_for_selector("#apr.show.redo")
    page.click(".blk.on [data-pact=redo]")
    proj.wait_in("[IMG001]", "status: redo", absent=True)
    page.click(".blk.on [data-pact=redo]")
    proj.wait_in("[IMG001]", "status: redo")
    os.makedirs(os.path.join(proj.root, "inbox"), exist_ok=True)
    open(os.path.join(proj.root, "inbox", "inb_pic.png"), "wb").write(png())
    page.evaluate("location.hash = 'gallery'")
    page.reload()
    page.wait_for_selector('#ggrid .tile.redo[data-id="IMG001"]')
    assert page.get_attribute('.uit img[data-inbzoom]', 'src') == 'inbox/inb_pic.png'
    page.click('.uit img[data-inbzoom]')
    page.wait_for_selector('#lb:not(.hide)')
    page.keyboard.press('Escape')
    page.wait_for_selector('#lb.hide', state='attached')
    page.click("#gFilter")
    page.fill("#q", "IMG001")
    page.wait_for_timeout(300)
    assert page.locator("#ggrid .tile[data-id]:visible").count() == 1  # only IMG001 matches the search
    assert page.locator("#fltChip:visible").count() == 1
    page.keyboard.press("Escape")
    page.click("#fltChip")
    assert page.locator("#ggrid .tile[data-id]:visible").count() == 4
    assert page.locator("#fltChip").is_hidden()
    voices_dlg(page, "build")
    assert page.locator("dialog.vdlg [data-ball]").count() == 1
    close_vdlg(page)


@test
def workspace_speed_premiere_export_and_bulk_gallery(proj, page):
    """Footer speed control [−] label [+]; the tools dialog builds & checks Premiere XML; #morePop has section headers; gallery bulk redo works."""
    at(page, "IMG001")
    assert page.inner_text(".ftp .spdl").strip() == "۱×"
    page.click(".ftp [data-spd='inc']")
    assert page.inner_text(".ftp .spdl").strip() == "۱٫۲۵×"
    assert page.evaluate("window.__kit.S.speed") == 1.25
    page.click(".ftp [data-spd='dec']")
    assert page.inner_text(".ftp .spdl").strip() == "۱×"
    assert page.evaluate("window.__kit.S.speed") == 1.0
    more(page)
    assert page.locator(".blk.on figure.shot .pop.menu .mhead").count() == 1
    page.keyboard.press("Escape")
    smore(page)
    assert page.locator(".blk.on .pghead .pop.menu .mhead").count() == 1
    page.keyboard.press("Escape")
    tools_dlg(page, "export")
    page.click("[data-ex=px-fa]")
    page.wait_for_function("document.querySelector('[data-r=px]') && document.querySelector('[data-r=px]').innerText.includes('premiere_fa.xml')")
    assert os.path.exists(os.path.join(proj.root, "premiere", "premiere_fa.xml"))
    page.click("[data-ex=pchk]")
    page.wait_for_function("document.querySelector('[data-r=px]') && document.querySelector('[data-r=px]').innerText.includes('سالم')")
    page.keyboard.press("Escape")
    page.wait_for_selector("#toolsDlg", state="detached")
    page.click("#galBtn")
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.click("#gSel")
    page.click('#ggrid .tile[data-id="IMG001"]')
    page.click('#ggrid .tile[data-id="IMG002"]')
    page.click('#selbar [data-sel=redo]')
    proj.wait_in("[IMG001]", "status: redo")
    proj.wait_in("[IMG002]", "status: redo")
    settle(page)
    # Both are redo: button offers clear redo (لغو بازسازی)
    page.click('#ggrid .tile[data-id="IMG001"]')
    page.click('#ggrid .tile[data-id="IMG002"]')
    assert page.get_attribute('#selbar [data-sel=redo]', "aria-label") == "لغو علامت بازسازی"
    page.click('#selbar [data-sel=redo]')
    proj.wait_in("[IMG001]", "status: redo", absent=True)
    proj.wait_in("[IMG002]", "status: redo", absent=True)
    settle(page)
    # Ctrl+Z undo restores redo status
    page.keyboard.press("Control+z")
    proj.wait_in("[IMG001]", "status: redo")
    proj.wait_in("[IMG002]", "status: redo")
    settle(page)
    # Next Ctrl+Z undo restores state before the bulk redo
    page.keyboard.press("Control+z")
    proj.wait_in("[IMG001]", "status: redo", absent=True)
    proj.wait_in("[IMG002]", "status: redo", absent=True)
    settle(page)


@test
def speed_control_stepper_clamp_reset_persistence_and_audio_rates(proj, page):
    """Speed control next to footer: + and − steps of 0.25, clamps at 0.5 and 2.0, label click resets to 1, localStorage persistence, and audio/LA playbackRate sync."""
    at(page, "IMG001")
    assert page.inner_text(".ftp .spdl").strip() == "۱×"
    assert page.evaluate("window.__kit.S.speed") == 1.0

    def hear():
        if page.evaluate("window.__kit.LA === null"):
            page.click(".blk.on .ab[data-lg=fa] >> nth=0")
            page.wait_for_function("window.__kit.LA !== null")

    hear()

    # + increment by 0.25: 1.0 -> 1.25
    page.click(".ftp [data-spd='inc']")
    hear()
    assert page.inner_text(".ftp .spdl").strip() == "۱٫۲۵×"
    assert page.evaluate("window.__kit.S.speed") == 1.25
    assert page.evaluate("window.__kit.audio.playbackRate") == 1.25
    assert page.evaluate("window.__kit.LA.playbackRate") == 1.25

    # - decrement by 0.25: 1.25 -> 1.0
    page.click(".ftp [data-spd='dec']")
    hear()
    assert page.inner_text(".ftp .spdl").strip() == "۱×"
    assert page.evaluate("window.__kit.S.speed") == 1.0
    assert page.evaluate("window.__kit.audio.playbackRate") == 1.0
    assert page.evaluate("window.__kit.LA.playbackRate") == 1.0

    # Step down to 0.75 then 0.5 (bound clamp at 0.5)
    page.click(".ftp [data-spd='dec']")
    assert page.evaluate("window.__kit.S.speed") == 0.75
    page.click(".ftp [data-spd='dec']")
    assert page.evaluate("window.__kit.S.speed") == 0.5
    assert page.inner_text(".ftp .spdl").strip() == "۰٫۵×"
    assert page.is_disabled(".ftp [data-spd='dec']")
    page.click(".ftp [data-spd='dec']", force=True)
    assert page.evaluate("window.__kit.S.speed") == 0.5

    # Step up to 2.0 (bound clamp at 2.0)
    for _ in range(6):
        page.click(".ftp [data-spd='inc']")
    assert page.evaluate("window.__kit.S.speed") == 2.0
    assert page.inner_text(".ftp .spdl").strip() == "۲×"
    assert page.is_disabled(".ftp [data-spd='inc']")
    page.click(".ftp [data-spd='inc']", force=True)
    assert page.evaluate("window.__kit.S.speed") == 2.0

    # Clicking label resets to 1x
    page.click(".ftp .spdl")
    hear()
    assert page.evaluate("window.__kit.S.speed") == 1.0
    assert page.inner_text(".ftp .spdl").strip() == "۱×"
    assert page.evaluate("window.__kit.audio.playbackRate") == 1.0
    assert page.evaluate("window.__kit.LA.playbackRate") == 1.0

    # Persistence across reload via localStorage
    page.click(".ftp [data-spd='inc']")
    assert page.evaluate("window.__kit.S.speed") == 1.25
    assert page.evaluate("localStorage.getItem('speed')") == "1.25"
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.evaluate("window.__kit.S.speed") == 1.25
    assert page.inner_text(".ftp .spdl").strip() == "۱٫۲۵×"
    assert page.evaluate("window.__kit.audio.playbackRate") == 1.25

    # Reset back to 1.0
    page.click(".ftp .spdl")
    assert page.evaluate("window.__kit.S.speed") == 1.0


@test
def paper_dialogs_no_native_alerts_and_chips(proj, page):
    """Confirm / prompt / alert use paper <dialog class="dlg ask"> with quick chips and never trigger native browser alert/confirm/prompt."""
    page._dialogs.clear()
    at(page, "IMG001")
    page.click("#bFlag")
    page.wait_for_selector("dialog.ask [data-askchip]")
    page.click("dialog.ask [data-askchip] >> nth=0")
    chip_text = page.input_value("dialog.ask input")
    page.click("dialog.ask [data-ask=ok]")
    proj.wait_in("[IMG001]", "format-issue: " + chip_text)
    assert not page._dialogs, page._dialogs


@test
def scene_actions_on_no_picture_block(proj, page):
    """The per-scene menu works on blocks with no picture: title/env edit, new picture at end, new scene, set aside."""
    use_story(proj, page)
    noimg = page.evaluate("document.querySelector('.blk.noimg').dataset.bid")
    at(page, noimg)
    assert page.locator(".blk.on.noimg").count() == 1
    sid = page.evaluate("document.querySelector('.blk.on').closest('section[data-scene]').dataset.scene")
    smore(page)
    assert page.locator(".blk.on .pghead .pop.menu [data-togal]").count() == 1 and page.locator(".blk.on .pghead .pop.menu [data-addimg]").count() == 0
    page.keyboard.press("Escape")
    spop = gsmore(page, sid)
    assert page.locator(spop + " [data-sedit]").count() == 1
    assert page.locator(spop + " [data-addimg]").count() == 1
    assert page.locator(spop + " [data-addscene]").count() == 1
    assert page.locator(spop + " [data-soff]").count() == 1
    page.click(spop + " [data-addimg]")
    page.wait_for_function("window.__kit.S.P.scenes.find(s => s.id === '%s').blocks.some(b => b.images.length)" % sid)


@test
def refs_seed_empty_state_storyboard(proj, page):
    """Refs book with no reference.txt shows the empty card; the seed button builds the spreads; refs add-picture opens the picker."""
    rf = os.path.join(proj.root, "scenario", "reference.txt")
    if os.path.exists(rf):
        os.remove(rf)
    page.click("#bookPill")
    page.wait_for_function("window.__kit.S.book === 'refs'")
    page.wait_for_selector("#refsSeed")
    page.click("#refsSeed")
    page.wait_for_selector(".blk.on figure.shot[data-id=CH_ALI]")
    assert page.locator(".blk.on .txt").count() >= 1
    txt = open(rf, encoding="utf-8").read()
    assert "[CH_ALI]" in txt and "[IMG" not in txt
    page.evaluate("location.hash = 'refs/gallery'")
    page.wait_for_selector("#gallery .gsec [data-smore]")
    page.click("#gallery .gsec [data-smore]")
    page.click("#gallery .gsec .pop.menu:not([hidden]) [data-addimg]")
    page.wait_for_selector("dialog.gpick")
    assert "[IMG" not in open(rf, encoding="utf-8").read()


@test
def refs_mode_browser(proj, page):
    """Toggle between story and refs mode via #bookPill; unplaced ref discovery; no-say footer; add/undo in refs."""
    assert page.evaluate("window.__kit.S.book") == "story"
    assert page.locator("#bookPill:not(.refs)").count() == 1
    page.click("#bookPill")
    page.wait_for_function("window.__kit.S.book === 'refs' && window.__kit.S.P && window.__kit.S.P.unplaced && window.__kit.S.P.unplaced.length > 0")
    assert page.locator("#bookPill.refs").count() == 1
    assert "refs" in page.evaluate("location.hash")
    unplaced = page.evaluate("[...(window.__kit.S.P ? window.__kit.S.P.unplaced : [])].map(x => x.id)")
    assert "CH_ALI" in unplaced
    assert proj.api("/api/addscene", {"book": "refs", "title": "کاراکترها"})[0] == 200
    assert proj.api("/api/addimage", {"book": "refs", "scene": "ref-01", "id": "CH_ALI"})[0] == 200
    page.goto(page.url.split("#")[0] + "#refs/CH_ALI")
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.locator("#foot.no-say").count() == 1
    assert proj.api("/api/add", {"book": "refs", "image": "CH_ALI", "after": 0, "kind": "say", "speaker": "سارا", "text": "تست صدا"})[0] == 200
    page.reload()
    page.wait_for_selector(".blk.on")
    assert page.locator("#foot:not(.no-say)").count() == 1
    orig_story = proj.story()
    page.click("#bUndo")
    page.wait_for_timeout(300)
    assert proj.story() == orig_story
    page.click("#bookPill")
    page.wait_for_function("window.__kit.S.book === 'story'")
    assert page.locator("#bookPill:not(.refs)").count() == 1


@test
def flow_panel_menu_and_controls(proj, page):
    """Drawer exposes 'ساخت با Flow' under 'تولید و رسانه', opening dedicated modal with Chrome and Flow controls."""
    flow_calls = {
        "launch": 0,
        "start": 0,
        "pause": 0,
        "resume": 0,
        "resend": 0,
    }

    mock_job = {
        "state": "idle",
        "chrome_connected": True,
        "active_batch": 2,
        "total_batches": 4,
        "done": 14,
        "total": 36,
        "percent": 38,
        "progress_text": "Batch 2/4 | 14/36 images generated (38%)",
        "step_elapsed": 5.2,
        "current_step": "batch_2",
        "current_item": "IMG014",
        "failed_items": [
            {"output_name": "IMG005", "error": "timed_out", "reason": "خطا در تولید"}
        ],
        "self_heal": {
            "paused": True,
            "timestamp": "20261128T102500",
            "diagnostic_dir": ".kit/flow-errors/20261128T102500",
        },
    }

    def handle_flow_route(route):
        url = route.request.url
        if "/api/flow/status" in url or "/api/flow/job" in url:
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(mock_job),
            )
        elif "/api/flow/launch-chrome" in url:
            flow_calls["launch"] += 1
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "already_connected": True}))
        elif "/api/flow/start" in url:
            flow_calls["start"] += 1
            mock_job["state"] = "running"
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "state": "running"}))
        elif "/api/flow/pause" in url:
            flow_calls["pause"] += 1
            mock_job["state"] = "paused"
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "state": "paused"}))
        elif "/api/flow/resume" in url:
            flow_calls["resume"] += 1
            mock_job["state"] = "running"
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "state": "running"}))
        elif "/api/flow/resend" in url:
            flow_calls["resend"] += 1
            mock_job["failed_items"] = []
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "output_name": "IMG005", "status": "queued"}))
        else:
            route.continue_()

    page.route("**/api/flow/*", handle_flow_route)

    # 1. Open drawer via top menu button
    drawer(page)
    page.wait_for_selector("#dmenu [data-panel=tools]")

    # 2. Tools dialog -> «باز کردن پنل Flow»
    page.click("#dmenu [data-panel=tools]")
    page.click("#toolsDlg [data-vtab=flow]")  # the first tab is «پروژه‌ها»
    page.click("#toolsDlg [data-t=flow]")
    page.wait_for_selector("#flowModal[open]")

    # 3. Assert Chrome controls & click Launch Chrome
    assert page.locator("#flowLaunchChrome").count() == 1
    assert page.locator("#flowChromeBadge").count() == 1
    page.click("#flowLaunchChrome")
    page.wait_for_function("document.querySelector('#flowChromeBadge').textContent.includes('متصل')")
    assert flow_calls["launch"] >= 1

    # 4. Click Start
    page.wait_for_selector("#flowStart:not([disabled])")
    page.click("#flowStart")
    page.wait_for_function("document.querySelector('#flowJobState').textContent.includes('در حال اجرا')")
    assert flow_calls["start"] >= 1

    # 5. Click Pause
    page.wait_for_selector("#flowPause:not([disabled])")
    page.click("#flowPause")
    page.wait_for_function("document.querySelector('#flowJobState').textContent.includes('متوقف')")
    assert flow_calls["pause"] >= 1

    # 6. Click Resume
    page.wait_for_selector("#flowResume:not([disabled])")
    page.click("#flowResume")
    page.wait_for_function("document.querySelector('#flowJobState').textContent.includes('در حال اجرا')")
    assert flow_calls["resume"] >= 1

    # 7. Assert Progress text & bar
    page.wait_for_function("document.querySelector('#flowProgText').textContent.includes('دسته ۲ از ۴')")
    assert page.locator("#flowProgFill").count() == 1

    # 8. Assert Failed list and click Resend button
    page.wait_for_selector("#flowFailedList [data-resend='IMG005']")
    page.click("#flowFailedList [data-resend='IMG005']")
    page.wait_for_function("() => true")
    assert flow_calls["resend"] >= 1

    # 9. Assert Self-heal pause badge
    page.wait_for_selector("#flowSelfHealBox:not([hidden])")
    assert "20261128T102500" in page.locator("#flowHealTimestamp").text_content()

    # 10. Close panel
    page.click("#flowClose")
    page.wait_for_function("!document.querySelector('#flowModal')?.open")


@test
def job_errors_dialog_shows_labelled_persian(proj, page):
    """When /api/job returns errors, the alert dialog shows labelled Persian lines with line ID, language, RTL layout, and bdi wrapping."""
    mock_errors = [
        "IMG001_1 (فارسی): کلید OpenRouter نامعتبره یا تنظیم نشده (Invalid API key)",
        "IMG001_2 (انگلیسی): درخواست رد شد: invalid voice model",
        "IMG001_1 (فارسی): کلید OpenRouter نامعتبره یا تنظیم نشده (Invalid API key)",
        "IMG002_1 (فارسی): اعتبار حساب OpenRouter تموم شده",
        "IMG002_2 (فارسی): محدودیت تعداد درخواست؛ بعداً دوباره امتحان کن",
        "IMG003_1 (فارسی): سرویس صدا موقتاً در دسترس نیست",
        "IMG003_2 (انگلیسی): اتصال به سرویس صدا برقرار نشد",
        "IMG004_1 (فارسی): خطای اضافی هفتم",
    ]

    def handle_job_route(route):
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({
                "state": "failed",
                "scene": "scene-01",
                "done": 7,
                "total": 7,
                "errors": mock_errors,
                "warnings": []
            })
        )

    page.route("**/api/job", handle_job_route)
    page.evaluate("() => { import('./tools/ui/core.js').then(m => m.pollJob()); }")

    page.wait_for_selector("dialog.ask[open]")
    dialog = page.locator("dialog.ask[open]")
    assert dialog.count() == 1

    assert "بعضی خط‌ها ساخته نشدن" in dialog.locator("h3").text_content()

    askmsg = dialog.locator(".askmsg")
    assert askmsg.get_attribute("dir") == "rtl"
    content = askmsg.text_content()

    assert "IMG001_1" in content
    assert "فارسی" in content
    assert "کلید OpenRouter نامعتبره یا تنظیم نشده" in content
    assert "IMG001_2" in content
    assert "انگلیسی" in content
    assert "درخواست رد شد" in content
    assert "اعتبار حساب OpenRouter تموم شده" in content
    assert "محدودیت تعداد درخواست" in content
    assert "سرویس صدا موقتاً در دسترس نیست" in content

    # Deduplication & overflow: 7 unique errors -> 6 shown + "و ۱ مورد دیگر"
    assert "و ۱ مورد دیگر" in content or "و 1 مورد دیگر" in content
    assert "خطای اضافی هفتم" not in content

    # Verify <bdi> elements exist for bidirectional text safety
    bdis = askmsg.locator("bdi")
    assert bdis.count() >= 2
    bdi_texts = [bdis.nth(i).text_content() for i in range(bdis.count())]
    assert any("IMG001_1" in t for t in bdi_texts)

    # Click OK to dismiss dialog
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_selector("dialog.ask", state="hidden")


@test
def named_text_backup_and_restore(proj, page):
    """The drawer's «نسخه‌های ذخیره» saves the texts under a name and puts them back; an archived picture's placeholder offers to take it out of the archive."""
    saved = story_bytes(proj)
    drawer(page, "archive")
    page.fill("#bkName", "پیش از تست")
    page.click("[data-bksave]")
    page.wait_for_function("document.querySelectorAll('#pBackups [data-bkrest]').length===1")
    assert proj.api("/api/addimage", {"after": "IMG001"})[0] == 200 and story_bytes(proj) != saved
    page.reload()
    page.wait_for_selector("#menuBtn")
    drawer(page, "archive")
    page.click("#pBackups [data-bkrest]")
    page.click("[data-ask=ok]")
    page.wait_for_function("document.querySelectorAll('#pBackups [data-bkrest]').length===2")
    assert story_bytes(proj) == saved
    assert "پیش از بازگردانی" in page.inner_text("#pBackups")
    undrawer(page)
    assert proj.api("/api/archive", {"kind": "image", "id": "IMG003", "name": "IMG003_sea.png"})[0] == 200
    page.reload()
    at(page, "IMG003")
    ph = "figure.shot[data-id=IMG003] .ph"
    page.wait_for_selector(ph)
    assert "این تصویر آرشیو است" in page.inner_text(ph) and "بیرون آوردن از آرشیو" in page.inner_text(ph)


@test
def move_line_to_any_picture_and_gallery_bulk(proj, page):
    """A line goes to ANY picture via the search dialog; gallery bulk archive (one undo) and move to scene."""
    at(page, "IMG001")
    settle(page)
    page.locator("#b1 .it.sp", has_text="این علیه").locator(".grip").click()
    page.click(".pop.menu:not([hidden]) [data-lpic]")
    page.fill(".pksearch", "IMG003")
    page.click(".pkrow:not([hidden])")
    proj.wait_in("[IMG003]", "این علیه")
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile")
    page.click("#gSel")
    page.click('#ggrid .tile[data-id="IMG002"]')
    page.click('#ggrid .tile[data-id="IMG003"]')
    page.click('#selbar [data-sel=arch]')
    page.click("[data-ask=ok]")
    page.wait_for_function("!document.querySelector('#ggrid .tile[data-id=IMG002]') && !document.querySelector('#ggrid .tile[data-id=IMG003]')")
    assert sorted(a["id"] for a in proj.api("/api/project")[1]["parchive"]) == ["IMG002", "IMG003"]
    proj.api("/api/undo", {})
    page.reload()
    page.wait_for_selector('#ggrid .tile[data-id="IMG003"]')
    assert page.locator('#ggrid .tile[data-id="IMG002"]').count() == 1
    page.click("#gSel")
    page.click('#ggrid .tile[data-id="IMG001"]')
    page.click('#ggrid .tile[data-id="IMG002"]')
    assert page.is_visible("#selbar") and page.locator("#gBulk").count() == 0
    before = proj.story()
    page.click('#selbar [data-sel=scene]')
    page.fill(".pksearch", "02")
    page.click(".pkrow:not([hidden])")
    page.wait_for_timeout(500)
    st = proj.story()
    sc2 = st.split("=== scene-02")[1]
    assert sc2.rstrip().split("[IMG")[-1].startswith("002"), "IMG002 is last of scene-02"
    page.click("#toast button")
    page.wait_for_timeout(500)
    assert proj.story() == before
    # the same from the storyboard page
    page.goto(proj.url + "/review.html#review")
    at(page, "IMG001")
    page.click("figure.shot[data-id=IMG001] .pcheck")
    page.click('#selbar [data-sel=scene]')
    page.fill(".pksearch", "02")
    page.click(".pkrow:not([hidden])")
    page.wait_for_timeout(500)
    assert proj.story().split("=== scene-02")[1].rstrip().split("[IMG")[-1].startswith("001")
    page.click("#toast button")
    page.wait_for_timeout(500)
    assert proj.story() == before
    page.goto(proj.url + "/review.html#review")
    page.wait_for_selector("#bUndo")
    drawer(page, "help")
    page.wait_for_function("document.querySelector('#pHelp').dataset.ready === '1'")
    t = page.text_content("#pHelp")
    assert "Ctrl+Y" in t and "Alt+" in t


@test
def gallery_thumbnail_not_selectable(proj, page):
    """The scene-00 thumbnail tile cannot be selected or bulk-archived."""
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile")
    page.click("#gSel")
    page.click('#ggrid .tile[data-id="IMG000"]')
    page.click('#ggrid .tile[data-id="IMG002"]')
    assert "sel" not in (page.get_attribute('#ggrid .tile[data-id="IMG000"]', "class") or "").split()
    assert "sel" in page.get_attribute('#ggrid .tile[data-id="IMG002"]', "class").split()
    page.click('#selbar [data-sel=arch]')
    page.click("[data-ask=ok]")
    page.wait_for_timeout(500)
    assert [a["id"] for a in proj.api("/api/project")[1]["parchive"]] == ["IMG002"]


@test
def gallery_thumbnail_not_draggable(proj, page):
    """The scene-00 thumbnail tile has no grip and cannot be dragged (no /api/move, no 400)."""
    def order():
        P = proj.api("/api/project")[1]
        return [(sc["id"], im["id"]) for sc in P["scenes"] for b in sc["blocks"] for im in b["images"]]
    before = order()
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile")
    a, b = page.locator('#ggrid .tile[data-id="IMG000"]').bounding_box(), page.locator('#ggrid .tile[data-id="IMG002"]').bounding_box()
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(a["x"] + a["width"] / 2 + 12, a["y"] + a["height"] / 2 + 12, steps=3)
    page.mouse.move(b["x"] + b["width"] * 0.2, b["y"] + b["height"] / 2, steps=8)
    page.mouse.up()
    page.wait_for_timeout(600)
    assert order() == before, order()


@test
def thumbnail_menu_has_no_set_aside_or_archive(proj, page):
    """the story-book thumbnail picture has no «کنار بگذار» / «آرشیو کامل تصویر»; ordinary pictures keep both."""
    at(page, "IMG000")
    more(page)
    txt = page.inner_text(".blk.on figure.shot .menu") if page.locator(".blk.on figure.shot .menu").count() else page.inner_text("body")
    assert "کنار بگذار" not in txt and "آرشیو کامل تصویر" not in txt, txt
    assert not page.locator("#aside").is_visible()
    at(page, "IMG001")
    more(page)
    txt = page.inner_text("body")
    assert "کنار بگذار" in txt and "آرشیو کامل تصویر" in txt, txt


def picture_archive_full(proj, page):
    """«آرشیو کامل تصویر» takes the picture and its lines off the page; the drawer lists it; undo/redo/restore work."""
    at(page, "IMG002")
    f = "figure.shot[data-id=IMG002]"
    more(page)
    page.on("dialog", lambda d: d.accept())
    page.click(".blk.on figure.shot [data-ipa]")
    page.click("[data-ask=ok]")
    page.wait_for_function("!document.querySelector('%s')" % f)
    P = proj.api("/api/project")[1]
    assert [a["id"] for a in P["parchive"]] == ["IMG002"] and "IMG002" not in [u["id"] for u in P["unplaced"]]
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile")
    assert page.locator('#ggrid .tile[data-id="IMG002"]').count() == 0
    assert "IMG002" not in page.inner_text("#gallery")
    page.goto(proj.url + "/review.html#review")
    page.wait_for_selector("#bUndo")
    drawer(page, "archive")
    assert "IMG002" in page.inner_text("#pPArch")
    undrawer(page)
    page.click("#bUndo")
    page.wait_for_selector(f, state="attached")
    page.click("#bRedoEdit")
    page.wait_for_function("!document.querySelector('%s')" % f)
    drawer(page, "archive")
    page.click("#pPArch [data-punarch=IMG002]")
    page.wait_for_selector(f, state="attached")
    assert "say:" in re.search(r"^\[IMG002\]\n(.*?)(?=^\[IMG|^===|\Z)", proj.story(), re.S | re.M).group(1)


@test
def voice_validation_and_preflight_estimate_flow(proj, page):
    """Cycle 018: Speakers panel shows warning + select with «دیگر…» fallback; confirm dialog appears before regen and Cancel sends no /api/regen request."""
    # Setup speaker with incompatible voice (e.g. Gemini voice Erinome on ElevenLabs default model)
    proj.api("/api/speaker", {"name": "میمو", "voice": "Erinome"})
    story = proj.read("scenario/story.txt")
    # Add a line for میمو in scene-01
    story = story.replace("[IMG001]\n", "[IMG001]\nsay: میمو | سلام، صدای من توی این مدل نیست.\n")
    open(os.path.join(proj.root, "scenario", "story.txt"), "w", encoding="utf-8").write(story)
    page.reload()
    page.wait_for_selector(".blk.on")

    # 1. Check speakers panel warning and voice select
    voices_dlg(page, "spk")
    page.wait_for_selector("dialog.vdlg .vwarn.err")
    warn_text = page.locator("dialog.vdlg .vwarn.err:has-text('میمو')").text_content()
    assert "میمو" in warn_text and "Erinome" in warn_text

    # Verify select element exists with "دیگر…" option
    mimo_sel = page.locator("dialog.vdlg .vcard:has-text('میمو') select[data-sv-sel]")
    assert mimo_sel.count() == 1
    assert mimo_sel.locator("option[value='__other__']").count() == 1

    # Select "__other__" to reveal free-text input
    mimo_sel.select_option("__other__")
    mimo_inp = page.locator("dialog.vdlg .vcard:has-text('میمو') input[data-sv]")
    assert mimo_inp.is_visible()

    # Enter a custom voice and save
    mimo_inp.fill("george")
    mimo_inp.dispatch_event("change")
    proj.wait("scenario/story.txt", "george")
    close_vdlg(page)

    # Change back to Erinome to test voice dialog warning and pre-flight confirm
    proj.api("/api/speaker", {"name": "میمو", "voice": "Erinome"})
    proj.wait("scenario/story.txt", "Erinome")
    page.reload()
    page.wait_for_selector(".blk.on")

    # 2. Voice dialog shows warning above "ساخت صدا" button
    vgen_btn = page.locator(".itw:has-text('میمو') [data-vgen]")
    vgen_btn.click()
    page.wait_for_selector("#dVoiceWarn:not([style*='display: none'])")
    dlg_warn = page.locator("#dVoiceWarn").text_content()
    assert "Erinome" in dlg_warn
    page.click("dialog[data-kind='voice'] [data-dclose]")
    page.wait_for_selector("dialog[data-kind='voice']", state="hidden")

    # 3. Confirm dialog before regen and Cancel sends no request
    regen_calls = []
    page.on("request", lambda r: regen_calls.append(r.url) if "/api/regen" in r.url else None)

    # Click scene regen
    voices_dlg(page, "build")
    page.click("dialog.vdlg [data-ball]")
    page.wait_for_selector("dialog.ask[open]")
    askmsg = page.locator("dialog.ask .askmsg").text_content()
    assert "خط" in askmsg and "حرف" in askmsg
    assert "رد می‌شود" in askmsg or "نادیده" in askmsg

    # Click Cancel -> no /api/regen request sent
    page.click("dialog.ask [data-ask=cancel]")
    page.wait_for_selector("dialog.ask", state="hidden")
    assert len(regen_calls) == 0

    # Click scene regen again and Confirm -> /api/regen is sent
    page.click("dialog.vdlg [data-ball]")
    page.wait_for_selector("dialog.ask[open]")
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_selector("dialog.ask", state="hidden")
    page.wait_for_timeout(300)
    assert len(regen_calls) == 1


@test
def lang_and_book_toggles_expose_aria_pressed(proj, page):
    """Cycle 028: the «فا/EN» button and the story/refs pill keep aria-pressed equal to the real state."""
    for _ in range(2):
        before = page.evaluate("document.getElementById('showEN').checked")
        assert page.get_attribute("#lang", "aria-pressed") == ("true" if before else "false")
        page.click("#lang")
        page.wait_for_selector(".blk.on")
        after = page.evaluate("document.getElementById('showEN').checked")
        assert after != before
        assert page.get_attribute("#lang", "aria-pressed") == ("true" if after else "false")
    assert page.evaluate("document.getElementById('showEN').getAttribute('aria-pressed')") is None
    assert page.get_attribute("#bookPill", "aria-pressed") == "false"
    page.click("#bookPill")
    page.wait_for_function("document.getElementById('bookPill').classList.contains('refs')")
    assert page.get_attribute("#bookPill", "aria-pressed") == "true"
    page.click("#bookPill")
    page.wait_for_function("!document.getElementById('bookPill').classList.contains('refs')")
    assert page.get_attribute("#bookPill", "aria-pressed") == "false"


@test
def voice_single_line_shows_estimate_before_generating(proj, page):
    """Cycle 028: making one line's voice first asks with letters and cost (estimate mocked); no paid call before OK."""
    story = proj.read("scenario/story.txt").replace("[IMG001]\n", "[IMG001]\nsay: میمو | سلام دنیا.\n", 1)
    open(os.path.join(proj.root, "scenario", "story.txt"), "w", encoding="utf-8").write(story)
    page.reload()
    page.wait_for_selector(".blk.on")
    est_calls, made = [], []
    page.route("**/api/tts/estimate", lambda r: (est_calls.append(r.request.post_data), r.fulfill(
        status=200, content_type="application/json",
        body='{"lines":1,"chars":11,"cost_usd":0.02,"by_model":[],"problems":0}')))
    page.route("**/api/linevoice", lambda r: (made.append(1), r.fulfill(
        status=200, content_type="application/json", body='{"ok":true}')))
    page.locator(".itw:has-text('میمو') [data-vgen]").first.click()
    page.wait_for_selector("dialog[data-kind='voice'] [data-dmake]")
    page.click("dialog[data-kind='voice'] [data-dmake]")
    page.wait_for_selector("dialog.ask[open]")
    msg = page.locator("dialog.ask .askmsg").text_content()
    assert "حرف" in msg and "حدود $0.02" in msg, msg
    assert est_calls and not made
    page.click("dialog.ask [data-ask=cancel]")
    page.wait_for_timeout(200)
    assert not made


@test
def help_tip_hover_and_more_modal(proj, page):
    """Hover shows one short tip next to the tool; its link opens the long help dialog; a touch long-press shows it without firing the tool."""
    page.evaluate("document.querySelector('#bUndo').disabled = false")  # a disabled tool gets no pointer events
    page.hover("#bUndo")
    page.wait_for_timeout(900)
    short = page.evaluate("async()=> (await import('/tools/ui/help_texts.js')).HELP.bUndo.short")
    tip = page.locator("#helpTip")
    assert tip.is_visible() and short in tip.text_content()
    a, b = tip.bounding_box(), page.locator("#bUndo").bounding_box()
    assert abs(a["y"] - (b["y"] + b["height"])) < 60 or abs(b["y"] - (a["y"] + a["height"])) < 60, (a, b)
    page.click("#helpTip [data-helpmore]")
    assert "برای چه ساخته شده" in page.locator("dialog.helpdlg[open]").text_content()
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog.helpdlg[open]", state="detached")
    ctx = page.context.browser.new_context(viewport={"width": 390, "height": 844}, locale="fa-IR", has_touch=True)
    ctx.add_init_script("try { localStorage.getItem('showEN') === null && localStorage.setItem('showEN', '0') } catch (e) {}")  # the older tests start in Persian; en_on_by_default checks the real default
    m = ctx.new_page()
    m.goto(proj.url + "/review.html#IMG001")
    m.wait_for_selector(".blk.on")
    m.wait_for_timeout(300)
    m.evaluate("document.querySelector('#galBtn').dispatchEvent(new PointerEvent('pointerdown',{pointerType:'touch',bubbles:true,clientX:5,clientY:5}))")
    m.wait_for_timeout(800)
    assert m.locator("#helpTip").is_visible()
    assert "gallery" not in m.evaluate("location.hash")
    ctx.close()


@test
def every_tool_has_help_text(proj, page):
    """Every visible tool (button / data-help / data-drag) in each state has a HELP entry; every entry is complete."""
    js = """async () => { const h = await import('/tools/ui/helptip.js'); const t = await import('/tools/ui/help_texts.js');
      const out = [], keys = []; document.querySelectorAll(h.HELP_SELECTOR + ', [id]').forEach(el => { if (!el.getClientRects().length) return; const k = h.helpKey(el);
      if (k) keys.push(k);
      if (!el.matches(h.HELP_SELECTOR) || el.closest(h.HELP_OFF)) return;
      if (!k && el.closest(h.HELP_SKIP)) return;
      if (k && t.HELP[k]) return;
      const lab = (el.getAttribute('aria-label') || el.getAttribute('title') || el.dataset.title || el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 50);
      out.push((k || 'NOKEY:' + el.tagName + '.' + (el.className || '')) + ' | ' + lab); }); return [out, keys]; }"""
    seen = set()
    miss = {}
    def grab(where):
        out, keys = page.evaluate(js)
        seen.update(keys)
        for m in out:
            miss.setdefault(m, where)
    grab("story")
    at(page, "IMG001"); grab("IMG001")
    more(page); grab("picmenu"); page.keyboard.press("Escape")
    smore(page); grab("scenemenu"); page.keyboard.press("Escape")
    page.locator(".blk.on .it .lt-b.grip").first.click(); page.wait_for_timeout(200); grab("linemenu"); page.keyboard.press("Escape")
    drawer(page); grab("drawer")
    for pn in page.evaluate("[...document.querySelectorAll('#dmenu [data-panel]')].map(b=>b.dataset.panel)"):
        try:
            if pn == "tools":
                sib = os.path.join(proj.tmp, "sib"); os.makedirs(sib)
                urllib.request.urlopen(urllib.request.Request(proj.url + "/api/projects/new", json.dumps({"parent": sib, "name": "other"}).encode(), {"Content-Type": "application/json"}), timeout=60)
                for tb in ("projects", "flow", "export", "services", "ai", "folders", "update"):
                    tools_dlg(page, tb); page.wait_for_timeout(400)
                    if tb == "ai": page.check("#toolsDlg [data-ai-own] >> nth=0")
                    grab("panel tools " + tb)
                tools_dlg(page, "flow"); page.click("#toolsDlg [data-t=flow]"); page.wait_for_selector("#flowModal[open]"); page.wait_for_timeout(300)
                grab("panel flow"); page.keyboard.press("Escape"); page.wait_for_timeout(200)
                drawer(page)
                continue
            if pn == "spk":
                voices_dlg(page)
                for tb in ("spk", "tone", "key", "build"):
                    voices_dlg(page, tb); grab("panel spk " + tb)
                close_vdlg(page); undrawer(page)
                drawer(page)
                continue
            drawer(page, pn); page.wait_for_timeout(300)
        except Exception as e:
            raise AssertionError("panel %s did not open: %s" % (pn, str(e)[:80]))
        grab("panel " + pn)
    undrawer(page)
    page.goto(proj.url + "/review.html#gallery"); page.wait_for_selector("#ggrid .tile[data-id]"); grab("gallery")
    page.click("#gSel"); page.click('#ggrid .tile[data-id="IMG001"]'); grab("gallery sel")
    page.click("#gSel")
    gsmore(page, "scene-01"); grab("gallery scenemenu")
    assert not miss, "ابزار تازه؟ متن راهنمایش را در tools/ui/help_texts.js اضافه کن:\n" + "\n".join("%s  [%s]" % (k, w) for k, w in miss.items())
    bad = page.evaluate("""async () => { const t = await import('/tools/ui/help_texts.js');
      return Object.entries(t.HELP).filter(([k, v]) => !(v.short && v.long && v.long.purpose && v.long.how && v.long.benefits)).map(e => e[0]); }""")
    assert not bad, "HELP entries incomplete: %s" % bad
    # keys whose tool only exists in a state this walk does not reach (needs a job running / a filter on / a stale-key warning / a flow state)
    later = {"jobPill", "fltChip", "addtone", "inboxpick", "inboxbulk", "inboxprev", "inboxsend", "svcopen", "svckey", "svcclose", "simgdef", "gokeys",
             "vrefresh", "vdColor", "vdDefTone", "vdBuildScene", "flowPause", "flowResume", "flowStart", "flowLaunchChrome", "sset:keyopen", "sset:key", "sset:keyclose",
             "sset:test", "sset:dlopen", "sset:dl", "sset:dlclose", "dsearch", "dback", "spd:dec", "spd:inc", "spd:reset", "vpick", "varch", "soffback", "moreBtn", "updBtn",
             "aiSend", "aiJobAsk", "aiJobConvert", "aiJobTranslate", "aiJobTranslateAll", "aiJobReview", "aiJobPlace", "aiApply", "aiDiscard", "aiMoves", "aiConvertNext", "inboxAiConvert", "inboxAiPlace"}
    allk = page.evaluate("async () => Object.keys((await import('/tools/ui/help_texts.js')).HELP)")
    orphan = [k for k in allk if k not in seen and k not in later]
    assert not orphan, "HELP entries no tool uses (delete them from help_texts.js): %s" % orphan


@test
def help_off_areas_have_no_tip(proj, page):
    """No help tip on picture cards / ⋯ buttons, gallery tiles or line grips; the main-menu button still gets one."""
    at(page, "IMG001")
    def none_on(sel):
        page.hover(sel); page.wait_for_timeout(1200)
        assert page.locator("#helpTip").count() == 0, "tip shown on " + sel
        page.mouse.move(2, 2); page.wait_for_timeout(400)
    none_on("figure.shot .pacts button")
    none_on(".blk.on .it .lt-b.grip")
    page.goto(proj.url + "/review.html#gallery"); page.wait_for_selector("#ggrid .tile[data-id]")
    none_on('#ggrid .tile[data-id="IMG001"]')
    page.hover("#menuBtn"); page.wait_for_timeout(1000)
    assert page.locator("#helpTip").is_visible()


def _sel_ids(page):
    return page.evaluate("[...document.querySelectorAll('.pcheck[aria-pressed=true]')].map(b => b.dataset.pcheck)")


@test
def select_check_and_ctrl_click(proj, page):
    """The round check on a card selects it (the picture does not open); Ctrl+click on a card selects too; scene-00 has no check; Escape clears."""
    at(page, "IMG001")
    page.click("figure.shot[data-id=IMG001] .pcheck")
    at(page, "IMG002")
    page.click("figure.shot[data-id=IMG002] .pcheck")
    assert page.is_visible("#selbar") and "۲" in page.inner_text("#selcount")
    at(page, "IMG003")
    h = page.evaluate("location.hash")
    page.click("figure.shot[data-id=IMG003] .frame", modifiers=["Control"], position={"x": 20, "y": 20})
    assert "۳" in page.inner_text("#selcount") and page.evaluate("location.hash") == h
    assert page.locator("dialog[open]").count() == 0 and "psel" in page.get_attribute("figure.shot[data-id=IMG003]", "class")
    assert page.locator("figure.shot[data-id=IMG000] .pcheck").count() == 0 and page.locator('#ggrid .tile[data-id="IMG000"] .pcheck').count() == 0
    page.keyboard.press("Escape")
    assert page.is_hidden("#selbar") and not _sel_ids(page)


@test
def select_shared_with_gallery(proj, page):
    """The storyboard selection is the gallery selection; clearing in the gallery clears the storyboard marks."""
    at(page, "IMG001")
    page.click("figure.shot[data-id=IMG001] .pcheck")
    at(page, "IMG002")
    page.click("figure.shot[data-id=IMG002] .pcheck")
    page.wait_for_timeout(400)
    if not page.is_visible("#galBtn"):  # the full selection bar fills the top bar: the gallery button waits in the «بیشتر» menu
        page.click("#moreBtn")
    page.click("#galBtn")
    page.wait_for_selector("#ggrid .tile[data-id]")
    assert page.locator("#ggrid .tile.sel").evaluate_all("e => e.map(x => x.dataset.id)") == ["IMG001", "IMG002"]
    assert page.is_visible("#selbar")
    page.click('#selbar [data-sel=clear]')
    assert page.locator("#ggrid .tile.sel").count() == 0 and page.is_hidden("#selbar")
    page.click('#ggrid .tile[data-id="IMG003"] .pcheck')
    assert page.locator("#ggrid .tile.sel").count() == 1
    at(page, "IMG003")
    assert "psel" in page.get_attribute("figure.shot[data-id=IMG003]", "class")
    page.click("#selbar [data-sel=clear]")
    assert "psel" not in page.get_attribute("figure.shot[data-id=IMG003]", "class")


@test
def select_make_images_confirms_count(proj, page):
    """«ساخت تصویر» on the bar: tick two pictures (one has no prompt), the confirm shows the count of those with a prompt, the request carries both ids."""
    reqs = []
    page.on("request", lambda r: reqs.append(r.post_data) if "/api/imagegen/start" in r.url else None)
    page.route("**/api/imagegen/providers", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"default": "mock", "providers": [{"name": "mock", "label": "آزمایشی", "key_env": None, "ready": True, "note": ""}]})))
    at(page, "IMG001")
    page.click("figure.shot[data-id=IMG001] .pcheck")
    at(page, "IMG002")
    page.click("figure.shot[data-id=IMG002] .pcheck")
    page.click("#selbar [data-sel=img]")
    page.wait_for_selector("dialog[open] .askmsg")
    assert "۲" in page.inner_text("dialog[open] .askmsg") and "آزمایشی" in page.inner_text("dialog[open] .askmsg")
    page.click("dialog[open] [data-ask=ok]")
    page.wait_for_timeout(500)
    assert len(reqs) == 3, reqs  # count, cost estimate for the chosen service, then the real start
    for r in reqs:
        b = json.loads(r)
        assert b["ids"] == ["IMG001", "IMG002"], b
    assert json.loads(reqs[0])["count_only"] is True and json.loads(reqs[1])["count_only"] is True
    assert "count_only" not in json.loads(reqs[2])


@test
def keys_panel_has_voice_and_image_parts(proj, page):
    """The «سرویس‌ها و کلیدها» panel holds the voice key box and one row per image provider with a default-provider select."""
    drawer(page, "keys")
    page.wait_for_selector("#pKeys #skst")
    assert page.locator("#pKeys #skeybox").count() == 1
    heads = page.locator("#pKeys h4").all_inner_texts()
    assert heads[:2] == ["صدا", "تصویر"], heads
    page.wait_for_selector("#simgdef")
    opts = page.eval_on_selector_all("#simgdef option", "e => e.map(x => x.value)")
    assert "flow" in opts and "mock" in opts, opts


@test
def spk_has_link_to_keys(proj, page):
    """The voices dialog's key tab shows the OpenRouter status and the Change/Add button; the key box is hidden until then."""
    voices_dlg(page, "key")
    page.wait_for_selector("dialog.vdlg #dskst")
    assert page.locator("dialog.vdlg [data-sset=keyopen]").count() == 1
    assert page.locator("dialog.vdlg #dskey").count() == 1 and not page.is_visible("dialog.vdlg #dskey")
    page.click("dialog.vdlg [data-sset=keyopen]")
    page.wait_for_selector("dialog.vdlg #dskey", state="visible")
    page.fill("#dskey", "sk-or-v1-testtesttest1234")
    page.click('dialog.vdlg [data-sset="key"]')
    page.wait_for_selector("dialog.vdlg #dskey", state="hidden")
    page.wait_for_selector('dialog.vdlg [data-sset="test"]', state="visible")
    page.route("**/api/settings/testkey", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "message": "کلید درسته"})))
    page.click('dialog.vdlg [data-sset="test"]')
    page.wait_for_function("(document.querySelector('#dsktr')||{}).textContent?.includes('درسته')")
    assert "تنظیم نشده" not in page.inner_text("#dskst")
    close_vdlg(page)


@test
def select_copy_prompts(proj, page):
    """The copy button puts the prompts of the selected pictures (with their output names) on the clipboard."""
    page.evaluate("window.__clip = ''; navigator.clipboard.writeText = async t => { window.__clip = t }; document.execCommand = () => false")
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async t => { window.__clip = t }}, configurable: true})")
    page.click('#ggrid .tile[data-id="IMG001"] .pcheck')
    page.click('#ggrid .tile[data-id="IMG002"] .pcheck')
    page.click("#selbar [data-sel=copy]")
    page.wait_for_function("window.__clip")
    txt = page.evaluate("window.__clip")
    assert "Output name: IMG001" in txt and "Output name: IMG002" in txt and "IMG003" not in txt, txt[:300]


@test
def select_all_key_and_copy_reference_prompts(proj, page):
    """Ctrl+A in the gallery ticks every visible tile (never the thumbnail, not while typing in the search); in the refs gallery the copy
    button copies the references' prompts instead of failing on their CH_ names."""
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.click("#gSearch")
    page.fill("#gq", "zzz-none")
    page.press("#gq", "Control+a")
    assert not _sel_ids(page)
    page.fill("#gq", "")
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Control+a")
    want = page.evaluate("[...document.querySelectorAll('#ggrid .tile .pcheck')].map(b => b.dataset.pcheck)")
    assert want and set(_sel_ids(page)) == set(want) and "IMG000" not in want, (want, _sel_ids(page))
    page.click("#selbar [data-sel=clear]")
    with open(os.path.join(proj.root, "prompts", "prompts.txt"), "a", encoding="utf-8") as f:
        f.write("\n=== CH_ALI ===\nAli reference sheet, front and side\n")
    assert proj.api("/api/addscene", {"book": "refs", "title": "کاراکترها"})[0] == 200
    assert proj.api("/api/addimage", {"book": "refs", "scene": "ref-01", "id": "CH_ALI"})[0] == 200
    page.goto(proj.url + "/review.html#refs/gallery")
    page.wait_for_selector('#ggrid .tile[data-id="CH_ALI"]')
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async t => { window.__clip = t }}, configurable: true}); window.__clip = ''")
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Control+a")
    assert "CH_ALI" in _sel_ids(page)
    page.click("#selbar [data-sel=copy]")
    page.wait_for_function("window.__clip")
    txt = page.evaluate("window.__clip")
    assert "=== CH_ALI ===" in txt and "Ali reference sheet" in txt, txt[:300]


@test
def select_archive_is_undoable(proj, page):
    """Archive the selected pictures from the bar; undo brings them back."""
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.click('#ggrid .tile[data-id="IMG001"] .pcheck')
    page.click('#ggrid .tile[data-id="IMG002"] .pcheck')
    page.click("#selbar [data-sel=arch]")
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_function("document.querySelectorAll('#ggrid .tile[data-id=IMG001]').length === 0")
    P = proj.api("/api/project")[1]
    assert sorted(a["id"] for a in P["parchive"]) == ["IMG001", "IMG002"] and page.is_hidden("#selbar")
    page.wait_for_selector("#bUndo:not([disabled])")
    page.click("#bUndo")
    page.wait_for_selector('#ggrid .tile[data-id="IMG002"]')
    P = proj.api("/api/project")[1]
    assert not P["parchive"] and {"IMG001", "IMG002"} <= {i["id"] for s in P["scenes"] for b in s["blocks"] for i in b["images"]}


@test
def select_voice_confirms_line_count(proj, page):
    """The voice button asks the server how many lines are out of date (count_only), confirms with that number, then sends the images."""
    calls = []
    def regen(route):
        body = json.loads(route.request.post_data or "{}")
        calls.append(body)
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"lines": 3} if body.get("count_only") else {"ok": True}))
    page.route("**/api/regen", regen)
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.click('#ggrid .tile[data-id="IMG001"] .pcheck')
    page.click('#ggrid .tile[data-id="IMG002"] .pcheck')
    page.click("#selbar [data-sel=voice]")
    page.wait_for_selector("dialog.ask[open]")
    assert "۳" in page.inner_text("dialog.ask .askmsg")
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_timeout(400)
    assert len(calls) == 2 and calls[0]["count_only"] and calls[1]["images"] == ["IMG001", "IMG002"] and "count_only" not in calls[1], calls


def ai_open(page):
    page.wait_for_timeout(300)  # let the header fit (rAF) move controls first
    if not page.locator("#aiBtn").is_visible():  # the narrow header keeps it in «بیشتر»
        page.click("#moreBtn")
    page.click("#aiBtn")
    page.wait_for_selector("dialog#aiDlg[open]")


def ai_send(page, text, job="ask"):
    page.click("#aiDlg [data-aijob=%s]" % job)
    page.fill("#aiText", text)
    page.keyboard.press("Control+Enter")


@test
def ai_chat_context(proj, page):
    """Ask from the chat with a picture selected: the server got book, lang and the picture id; the reply shows with its cost."""
    proj.set_mock({"ask": "پاسخ آزمایشی"})
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.click('#ggrid .tile[data-id="IMG001"] .pcheck')
    ai_open(page)
    assert "IMG001" in page.inner_text("#aiCtx") and "صفحه: گالری" in page.inner_text("#aiCtx"), page.inner_text("#aiCtx")
    ai_send(page, "سلام")
    page.wait_for_selector("#aiMsgs .aim.bot:has-text('پاسخ آزمایشی')")
    assert "هزینه" in page.inner_text("#aiMsgs .aim.bot")
    calls = json.loads(proj.read(".kit/ai/mock-calls.json"))
    user = calls[-1]["messages"][-1]["content"]
    ctx = json.loads(user.split("Context:\n", 1)[1].split("\n\n", 1)[0])
    assert ctx["book"] == "story" and ctx["lang"] in ("fa", "en") and ctx["images"] == ["IMG001"] and ctx["view"] == "gallery", ctx


ai_chat_context.ai_mock = True


@test
def ai_chat_preview_apply_undo(proj, page):
    """A story block in the reply shows a red and a green line; nothing is written until «اعمال» + confirm; the toast «برگردان» brings the exact old bytes; «رد» keeps the file."""
    old = open(os.path.join(proj.root, "scenario", "story.txt"), "rb").read()
    new = proj.story().replace("=== scene-01 | شروع |", "=== scene-01 | آغاز نو |", 1)
    assert new != proj.story()
    proj.set_mock({"ask": ["عنوان عوض شد\n```story\n" + new + "\n```", "```story\n" + new.replace("آغاز نو", "دیگر") + "\n```"]})
    page.goto(proj.url + "/review.html")
    at(page, "IMG001")
    ai_open(page)
    ai_send(page, "عنوان صحنه را عوض کن")
    page.wait_for_selector("#aiMsgs .aidiff .aid.add")
    assert page.locator("#aiMsgs .aidiff .aid.del").count() >= 1
    assert open(os.path.join(proj.root, "scenario", "story.txt"), "rb").read() == old
    page.click("#aiMsgs [data-aiapply]")
    page.wait_for_selector("dialog.ask[open]")
    assert "story.txt" in page.inner_text("dialog.ask .askmsg")
    assert open(os.path.join(proj.root, "scenario", "story.txt"), "rb").read() == old
    page.click("dialog.ask [data-ask=ok]")
    proj.wait("scenario/story.txt", "آغاز نو")
    page.wait_for_selector("#toast:has-text('برگردان')")
    page.click("#toast button")
    proj.wait("scenario/story.txt", "آغاز نو", absent=True)
    assert open(os.path.join(proj.root, "scenario", "story.txt"), "rb").read() == old
    ai_open(page) if not page.locator("dialog#aiDlg[open]").count() else None
    ai_send(page, "دوباره")
    page.wait_for_selector("#aiMsgs .aim.bot:nth-of-type(4) [data-aidiscard], #aiMsgs [data-aidiscard]:not([disabled])")
    page.locator("#aiMsgs [data-aidiscard]:not([disabled])").last.click()
    page.wait_for_selector("#aiMsgs .aim.bot:has-text('رد شد')")
    assert open(os.path.join(proj.root, "scenario", "story.txt"), "rb").read() == old


ai_chat_preview_apply_undo.ai_mock = True


@test
def ai_inbox_place(proj, page):
    """«پیشنهاد جای فایل‌ها»: mp3 -> music is applied, the txt can be turned into a scenario with the AI."""
    ib = os.path.join(proj.root, "inbox")
    os.makedirs(ib, exist_ok=True)
    open(os.path.join(ib, "tune.mp3"), "wb").write(b"ID3" + b"\0" * 64)
    open(os.path.join(ib, "plan.txt"), "w", encoding="utf-8").write("متن سناریو")
    proj.set_mock({"place": json.dumps({"moves": [{"file": "tune.mp3", "to": "music", "why_fa": "موسیقی است"}, {"file": "plan.txt", "to": "scenario", "why_fa": "سناریو است"}]}, ensure_ascii=False)})
    page.goto(proj.url + "/review.html")
    at(page, "IMG001")
    drawer(page, "inbox")
    page.wait_for_selector("[data-iplace]")
    assert page.locator("[data-iconv]").count() == 1
    page.click("[data-iplace]")
    page.wait_for_selector("dialog#aiDlg[open] [data-aimv]")
    assert page.locator("#aiMsgs [data-aimv]").count() == 2
    page.click("#aiMsgs [data-aiapply]")
    page.wait_for_selector("dialog.ask[open]")
    page.click("dialog.ask [data-ask=ok]")
    page.wait_for_selector("#aiMsgs [data-help=aiConvertNext]")
    assert os.path.isfile(os.path.join(proj.root, "audio", "music", "tune.mp3")) and not os.path.exists(os.path.join(ib, "tune.mp3"))
    assert "plan.txt" in page.inner_text("#aiMsgs [data-help=aiConvertNext]")


ai_inbox_place.ai_mock = True


@test
def redo_button_cost_confirm(proj, page):
    """«دوباره بساز»: the confirm shows the estimated cost (or Flow), OpenRouter (mock) makes files in inbox/ and a toast says so."""
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile[data-id]")
    page.click('#ggrid .tile[data-id="IMG001"] .pcheck')
    page.click('#ggrid .tile[data-id="IMG002"] .pcheck')
    page.click("#selbar [data-sel=img]")
    page.wait_for_selector("dialog.ask[open]")
    if page.locator("dialog.ask [data-pv]").count():
        page.select_option("dialog.ask [data-pv]", "openrouter")
        page.click("dialog.ask [data-pvok]")
    page.wait_for_selector("dialog.ask .askmsg:has-text('دوباره ساختن')")
    txt = page.inner_text("dialog.ask .askmsg")
    assert "هزینهٔ تقریبی" in txt or "Flow" in txt, txt
    assert "OpenRouter" in txt, txt
    page.click("dialog.ask [data-ask=ok]")
    try:
        page.wait_for_selector("#toast:has-text('در inbox است')", timeout=15000)
    except Exception:
        raise AssertionError("toast: " + page.inner_text("#toast") + " | " + json.dumps(proj.api("/api/imagegen/status")[1] if False else urllib.request.urlopen(proj.url + "/api/imagegen/status").read().decode()))
    assert glob.glob(os.path.join(proj.root, "inbox", "*.png")), "no png in inbox/"


redo_button_cost_confirm.ai_mock = True


@test
def voices_dialog_tabs_esc_focus_rtl(proj, page):
    """The voices dialog: four tabs (speakers first), Esc / close button / backdrop close it, focus stays inside, RTL with tabs on the right."""
    voices_dlg(page)
    assert page.get_attribute("dialog.vdlg [data-vtab].on", "data-vtab") == "spk"
    for tb in ("tone", "key", "build", "spk"):
        voices_dlg(page, tb)
        assert page.locator(".vpane:not([hidden])").count() == 1
    assert page.evaluate("document.querySelector('dialog.vdlg').dir") == "rtl"
    tx = page.evaluate("document.querySelector('dialog.vdlg .vtabs').getBoundingClientRect().x")
    px = page.evaluate("document.querySelector('dialog.vdlg .vpane:not([hidden])').getBoundingClientRect().x")
    assert tx > px, (tx, px)
    close_vdlg(page)
    voices_dlg(page)
    for _ in range(4):
        page.keyboard.press("Tab")
    assert page.evaluate("!!document.activeElement.closest('dialog.vdlg')")
    page.click("dialog.vdlg [data-vclose]")
    page.wait_for_selector("dialog.vdlg", state="detached")
    voices_dlg(page)
    page.mouse.click(3, 3)  # the backdrop
    page.wait_for_selector("dialog.vdlg", state="detached")


@test
def voices_dialog_build_cost_and_scene(proj, page):
    """Build tab: stale / fresh numbers, a cost estimate, per-scene build asks first (lines + letters) and Cancel sends nothing."""
    proj.api("/api/speaker", {"name": "میمو", "voice": "Erinome"})
    regen = []
    page.on("request", lambda r: regen.append(r.url) if "/api/regen" in r.url else None)
    sid = proj.api("/api/project")[1]["scenes"][0]["id"]
    r = proj.api("/api/scenemark", {"op": "edit", "scene": sid, "title": "عنوان‌بلند" * 6})
    assert r[0] == 200, r
    page.reload()
    page.wait_for_selector('#pages, .it', state='attached')
    voices_dlg(page, "build")
    assert page.locator(".vpane[data-pane=build] .vbig").count() >= 2
    assert re.search(r"[0-9۰-۹]", page.inner_text(".vpane[data-pane=build] .vsum"))
    page.wait_for_function("(t => t.includes('$') || t.includes('قیمت'))(document.querySelector('[data-est]').textContent)")
    page.wait_for_timeout(400)  # a late redraw may restart the estimate
    page.wait_for_function("(t => t.includes('$') || t.includes('قیمت'))(document.querySelector('[data-est]').textContent)")
    est = page.inner_text("[data-est]")
    assert "$" in est or "قیمت" in est, est
    assert page.locator("[data-bscene]").count() >= 1
    page.wait_for_selector(".vpane[data-pane=build] .vsn")
    rows = page.evaluate("""() => [...document.querySelectorAll('.vpane[data-pane=build] .vr')].filter(r => r.querySelector('.vsn')).map(r => [r.getBoundingClientRect().height, r.querySelector('.vsn').scrollWidth > r.querySelector('.vsn').clientWidth])""")
    assert any(x[1] for x in rows), rows
    if len(rows) > 1:
        assert abs(rows[0][0] - rows[-1][0]) <= 2, rows
    btn = page.locator("[data-bscene]:not([disabled])")
    assert btn.count() >= 1
    btn.first.click()
    page.wait_for_selector("dialog.ask[open]")
    msg = page.locator("dialog.ask .askmsg").text_content()
    assert "خط" in msg and "حرف" in msg
    page.click("dialog.ask [data-ask=cancel]")
    page.wait_for_selector("dialog.ask", state="hidden")
    page.wait_for_timeout(200)
    assert not regen


@test
def voices_dialog_follows_theme_and_font(proj, page):
    """The dialog takes its colours from the theme and its text size from the font setting."""
    voices_dlg(page)
    bg = "getComputedStyle(document.querySelector('dialog.vdlg')).backgroundColor"
    fs = "parseFloat(getComputedStyle(document.querySelector('dialog.vdlg .vpane:not([hidden])')).fontSize)"
    assert page.evaluate(bg) and page.evaluate(fs) > 0
    page.evaluate("document.documentElement.dataset.theme = 'paper'")
    paper = page.evaluate(bg)
    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    assert page.evaluate(bg) != paper
    page.evaluate("document.documentElement.dataset.theme = 'paper'")
    h = "document.documentElement.classList"
    page.evaluate("%s.remove('font-m','font-l'); %s.add('font-s')" % (h, h))
    small = page.evaluate(fs)
    page.evaluate("%s.remove('font-s'); %s.add('font-l')" % (h, h))
    assert page.evaluate(fs) > small


def _bar_checks(page):
    ok = page.evaluate("""() => { const b = document.getElementById('bar'); return b.scrollWidth <= b.clientWidth + 1; }""")
    assert ok, "header overflows"
    boxes = page.evaluate("""() => [...document.querySelectorAll('#bar button, #bar input:not([hidden]), #bar nav')].filter(e => e.offsetParent && !e.closest('#moreMenu'))
        .map(e => { const r = e.getBoundingClientRect(); return [e.id || e.tagName, r.left, r.top, r.right, r.bottom]; }).filter(x => x[3] - x[1] > 0)""")
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a[0] in ("nav", "NAV") or b[0] in ("nav", "NAV"):
                continue
            ov = min(a[3], b[3]) - max(a[1], b[1]) > 1 and min(a[4], b[4]) - max(a[2], b[2]) > 1
            assert not ov, "header controls overlap: %s %s" % (a, b)


@test
def topbar_more_menu_on_narrow(proj, page):
    """On a narrow screen the top bar moves controls into the «بیشتر» menu (also at the biggest font) and puts them back when wide."""
    ids = lambda: page.evaluate("[...document.querySelector('#bar .be').children].map(e => e.id).filter(i => i && i !== 'moreBtn' && i !== 'moreMenu')")
    page.set_viewport_size({"width": 1200, "height": 800})
    page.wait_for_timeout(300)
    wide = ids()
    assert not page.locator("#moreBtn").is_visible()
    for font in ("m", "l"):
        page.evaluate("f => { localStorage.setItem('fontSize', f); document.documentElement.classList.remove('font-s','font-m','font-l'); document.documentElement.classList.add('font-' + f); }", font)
        page.evaluate("document.getElementById('title').textContent = 'یک نام بلند برای پروژهٔ آزمایشی'")  # the test project's own title is short
        page.set_viewport_size({"width": 360, "height": 640})
        page.wait_for_timeout(400)
        assert page.locator("#moreBtn").is_visible(), font
        _bar_checks(page)
        page.click("#moreBtn")
        assert page.locator("#moreMenu").is_visible()
        assert page.get_attribute("#moreBtn", "aria-expanded") == "true"
        page.keyboard.press("Escape")
        assert not page.locator("#moreMenu").is_visible()
        page.click("#moreBtn")
        before = page.get_attribute("#lang", "aria-pressed")
        page.click("#moreMenu #lang")
        page.wait_for_function("b => document.getElementById('lang').getAttribute('aria-pressed') !== b", arg=before)
        if page.locator("#moreMenu #galBtn").count():
            page.click("#moreBtn")
            page.click("#moreMenu #galBtn")
        else:
            page.click("#galBtn")
        page.wait_for_selector("#ggrid")
        _bar_checks(page)
        page.evaluate("location.hash = '#review'")
        page.wait_for_timeout(300)
        page.click("#moreBtn") if page.locator("#moreMenu").is_visible() else None
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 1200, "height": 800})
        page.wait_for_timeout(400)
        assert not page.locator("#moreBtn").is_visible()
        assert ids() == wide, (ids(), wide)
    page.evaluate("localStorage.removeItem('fontSize')")


@test
def topbar_no_overlap_with_selection_bar(proj, page):
    """With 2 gallery tiles selected the header blocks (.bs, #gstat, #nav, each .be child) never intersect (2 viewports x 2 font sizes)."""
    page.evaluate("location.hash = '#gallery'")
    page.wait_for_selector("#ggrid .tile .pcheck")
    page.evaluate("document.getElementById('title').textContent = 'یک نام بلند برای پروژهٔ آزمایشی که خیلی طولانی است'")
    page.click('#ggrid .tile[data-id="IMG001"] .pcheck')
    page.click('#ggrid .tile[data-id="IMG002"] .pcheck')
    boxes = """() => {
        const vis = e => { if (!e || getComputedStyle(e).visibility === 'hidden') return null; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 ? [e.id || e.className, r] : null; };
        const be = document.querySelector('#bar .be');
        const list = [vis(document.querySelector('#bar .bs')), vis(document.getElementById('gstat')), vis(document.getElementById('nav')), ...[...be.children].map(vis)].filter(Boolean);
        const bad = [];
        for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
          const a = list[i][1], b = list[j][1];
          if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) bad.push(list[i][0] + '/' + list[j][0]);
        }
        return bad;
    }"""
    for font in ("m", "l"):
        page.evaluate("f => { document.documentElement.classList.remove('font-s','font-m','font-l'); document.documentElement.classList.add('font-' + f); }", font)
        for w, h in ((1280, 800), (900, 700)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(400)
            assert page.is_visible("#selbar")
            assert page.evaluate(boxes) == [], (font, w, page.evaluate(boxes))
    page.evaluate("document.documentElement.classList.remove('font-l'); document.documentElement.classList.add('font-m')")
    page.keyboard.press("Escape")
    page.set_viewport_size({"width": 1200, "height": 800})


@test
def gallery_tile_badges_do_not_overlap(proj, page):
    """a tile with every badge: no two badges intersect and all stay inside the tile (3 font sizes x 3 widths)."""
    assert proj.api("/api/image", {"id": "IMG001", "status": "", "stale": True})[0] == 200
    sel = '#ggrid .tile[data-id="IMG001"]'
    js = """() => { const t = document.querySelector('%s'), T = t.getBoundingClientRect(), out = {};
      for (const c of ['no', 'ghandle', 'pcheck', 'dot', 'gvc', 'gstl', 'tid', 'sbar']) {
        const e = t.querySelector('.' + c); if (!e) { out[c] = null; continue; }
        const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) continue;
        const r = e.getBoundingClientRect(); out[c] = [r.left, r.top, r.right, r.bottom]; }
      return {T: [T.left, T.top, T.right, T.bottom], out}; }""" % sel
    bad = []
    for f in "sml":
        for w in (1200, 700, 360):
            page.set_viewport_size({"width": w, "height": 900})
            page.goto(proj.url + "/review.html#gallery")
            page.evaluate("f => localStorage.setItem('fontSize', f)", f)
            page.reload()
            page.wait_for_selector(sel)
            page.locator(sel).scroll_into_view_if_needed()
            page.hover(sel)
            page.wait_for_timeout(250)
            r = page.evaluate(js)
            T, o = r["T"], r["out"]
            for k in ("no", "ghandle", "pcheck", "dot", "gvc", "gstl", "sbar"):
                assert o.get(k), f"{k} missing {f}{w}"
            names = [k for k, v in o.items() if v]
            for k in names:
                b = o[k]
                if k != "sbar" and (b[0] < T[0] - .5 or b[1] < T[1] - .5 or b[2] > T[2] + .5 or b[3] > T[3] + .5):
                    bad.append(f"{f}{w}:{k} outside")
            for i, a in enumerate(names):
                for c in names[i + 1:]:
                    A, B = o[a], o[c]
                    if A[0] < B[2] - .5 and B[0] < A[2] - .5 and A[1] < B[3] - .5 and B[1] < A[3] - .5:
                        bad.append(f"{f}{w}:{a}x{c}")
    assert not bad, (bad, o, T)


@test
def selbar_mobile_does_not_cover_header(proj, page):
    """At 390px the selection bar is a bottom strip: the menu button, undo, more and the count stay inside the screen and clear of it."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile")
    page.click("#gSel")
    page.click('#ggrid .tile[data-id="IMG001"]')
    page.click('#ggrid .tile[data-id="IMG002"]')
    page.wait_for_selector("#selbar:not([hidden])")
    box = lambda sel: page.evaluate("s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return r.width ? [r.left, r.top, r.right, r.bottom] : null }", sel)
    assert box("#bUndo") is None or box("#bUndo")[2] <= 390
    for sel in ("#menuBtn", "#selcount"):
        b = box(sel)
        assert b and b[0] >= 0 and b[1] >= 0 and b[2] <= 390 and b[3] <= 844, (sel, b)
    mb = box("#moreBtn")
    assert mb is None or (mb[0] >= 0 and mb[2] <= 390), mb
    menu = box("#menuBtn")
    for r in page.evaluate("() => [...document.querySelectorAll('#selbar button')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom] })"):
        assert r[2] <= menu[0] or r[0] >= menu[2] or r[3] <= menu[1] or r[1] >= menu[3], (r, menu)


@test
def gallery_button_returns_to_review(proj, page):
    """In the gallery the gallery button stays, is pressed, and a click goes back to the review page."""
    page.goto(proj.url + "/review.html#gallery")
    page.wait_for_selector("#ggrid .tile")
    assert page.is_visible("#galBtn")
    assert page.get_attribute("#galBtn", "aria-pressed") == "true"
    page.click("#galBtn")
    page.wait_for_function("location.hash === '#review'")
    page.wait_for_selector("#list", state="visible")
    assert page.get_attribute("#galBtn", "aria-pressed") == "false"


def _fx_open(page):
    atb(page, 1)  # block 0 is the thumbnail (IMG000), not a shot of the film
    drawer(page, "fx")
    page.wait_for_selector("#pFx [data-testid=fx-compile]")
    page.wait_for_selector("#pFx [data-testid=fx-list] [data-eff]", state="attached")  # the form is drawn after the shot's data arrived
    page.wait_for_timeout(200)
    return page.inner_text("#pFx bdi").strip()


@test
def fx_play_hidden_until_output(proj, page):
    """Effects panel: compile button there, Play hidden while the shot has neither a compiled output nor a video; the still picture stays on the page."""
    _fx_open(page)
    assert page.is_visible("#pFx [data-testid=fx-compile]")
    assert not page.is_visible("#pFx [data-testid=fx-play]") and not page.is_visible("#pFx [data-testid=fx-player]")
    assert page.locator("figure.shot img").count() >= 1, "the still image stays"


@test
def fx_play_shown_for_video_shot(proj, page):
    """A video in videos/clips named after the shot shows Play, beside the still picture; Play fills the player."""
    shot = _fx_open(page)
    d = os.path.join(proj.root, "videos", "clips")
    os.makedirs(d, exist_ok=True)
    clip = os.path.join(d, shot + ".mp4")
    with open(clip, "wb") as f:
        f.write(b"\0" * 64)
    try:
        page.click("#dback")
        page.click("#dmenu [data-panel=fx]")
        page.wait_for_selector("#pFx [data-testid=fx-play]:not([hidden])")
        page.click("#pFx [data-testid=fx-play]")
        assert page.get_attribute("#pFx [data-testid=fx-player]", "src").endswith("/videos/clips/%s.mp4" % shot)
        assert page.locator("figure.shot img").count() >= 1
    finally:
        page.evaluate("() => { const v = document.querySelector('#pFx [data-testid=fx-player]'); v.removeAttribute('src'); v.load(); }")
        page.wait_for_timeout(300)
        os.remove(clip)


@test
def fx_compile_progress_then_play(proj, page):
    """Compile this shot (real ffmpeg when installed): progress text, then the result message and a Play button that loads the compiled file."""
    import shutil
    if not shutil.which("ffmpeg"):
        return
    _fx_open(page)
    page.click("#pFx [data-testid=fx-compile]")
    page.wait_for_selector("#pFx [data-testid=fx-play]:not([hidden])", timeout=60000)
    assert "آماده" in page.inner_text("#pFx [data-testid=fx-msg]")
    page.click("#pFx [data-testid=fx-play]")
    assert "/api/fx/file?p=" in page.get_attribute("#pFx [data-testid=fx-player]", "src")


def _fx_scene_file(proj, shot):
    return os.path.join(proj.root, "scenario", "fx", shot + ".scene.json")


@test
def fx_checkbox_writes_scene_json(proj, page):
    """Ticking an effect and pressing Save writes scenario/fx/IMG###.scene.json (and nothing is written before Save); story.txt stays as it was."""
    shot = _fx_open(page)
    before = story_bytes(proj)
    assert page.is_visible("#pFx [data-testid=fx-empty]")
    page.check("#pFx [data-eff=vignette]")
    assert page.is_visible("#pFx [data-eff=vignette] >> xpath=ancestor::div[contains(@class,'fxrow')]//input[@type='number']")
    assert not os.path.exists(_fx_scene_file(proj, shot))
    page.click("#pFx [data-testid=fx-save]")
    try:
        page.wait_for_function("document.querySelector('#pFx [data-testid=fx-msg]').textContent.includes('ذخیره شد')", timeout=8000)
    except Exception:
        raise AssertionError("save message: " + page.inner_text("#pFx [data-testid=fx-msg]"))
    data = json.load(open(_fx_scene_file(proj, shot), encoding="utf-8"))
    assert [e["effect"] for e in data["effects"]] == ["vignette"] and data["effects"][0]["type"] == "baked", data
    assert story_bytes(proj) == before


@test
def fx_param_range_error_inline(proj, page):
    """A value outside min/max is refused next to the input with a plain message, and nothing is saved."""
    shot = _fx_open(page)
    page.check("#pFx [data-eff=kenburns]")
    page.fill('#pFx [data-p="kenburns.zoom_to"]', "99")
    page.click("#pFx [data-testid=fx-save]")
    assert "باید بین" in page.inner_text("#pFx [data-testid=fx-msg]")
    assert page.evaluate("document.querySelector('#pFx [data-p=\"kenburns.zoom_to\"]').classList.contains('bad')")
    assert not os.path.exists(_fx_scene_file(proj, shot)) or "kenburns" not in open(_fx_scene_file(proj, shot), encoding="utf-8").read()


@test
def fx_text_effects_form_writes_items_and_position(proj, page):
    """Text effects in the form: «callout» takes one line per label (متن | x | y), a bad line is refused inline, «title» takes a Persian position name; Save writes real lists into scene.json."""
    shot = _fx_open(page)
    page.check("#pFx [data-eff=callout]")
    page.check("#pFx [data-eff=title]")
    assert page.is_visible('#pFx textarea[data-p="callout.items"]') and page.is_visible('#pFx input[data-p="title.position"]')
    good = "دریچهٔ اصلی | 0.3 | 0.6\n" + "موتور Mk-3 | 0.7 | 0.4 | پایین راست"
    page.fill('#pFx input[data-p="title.text"]', "زیردریایی نجات")
    page.fill('#pFx input[data-p="title.position"]', "وسط پایین")
    page.fill('#pFx textarea[data-p="callout.items"]', "دریچه | 3 | 0.6")
    page.click("#pFx [data-testid=fx-save]")
    assert "خط 1" in page.inner_text("#pFx [data-testid=fx-msg]")
    assert page.evaluate("document.querySelector('#pFx [data-p=" + chr(92) + '"callout.items' + chr(92) + '"]' + "').classList.contains('bad')")
    assert not os.path.exists(_fx_scene_file(proj, shot))
    page.fill('#pFx textarea[data-p="callout.items"]', good)
    page.click("#pFx [data-testid=fx-save]")
    page.wait_for_function("document.querySelector('#pFx [data-testid=fx-msg]').textContent.includes('ذخیره شد')", timeout=8000)
    data = json.load(open(_fx_scene_file(proj, shot), encoding="utf-8"))
    by = {e["effect"]: e["params"] for e in data["effects"]}
    assert by["callout"]["items"] == [{"text": "دریچهٔ اصلی", "x": 0.3, "y": 0.6}, {"text": "موتور Mk-3", "x": 0.7, "y": 0.4, "at": "پایین راست"}], by
    assert by["title"]["text"] == "زیردریایی نجات" and by["title"]["position"] == "وسط پایین", by
    page.click("#dback")
    page.click("#dmenu [data-panel=fx]")
    page.wait_for_selector('#pFx textarea[data-p="callout.items"]')
    assert "موتور Mk-3 | 0.7 | 0.4 | پایین راست" in page.input_value('#pFx textarea[data-p="callout.items"]')  # the lines come back from scene.json


@test
def fx_style_select_persists(proj, page):
    """The project style chosen in the pane is saved and shown again after reopening the pane."""
    _fx_open(page)
    first = page.evaluate("[...document.querySelectorAll('#pFx [data-testid=fx-style] option')].map(o => o.value).filter(Boolean)[0]")
    page.select_option("#pFx [data-testid=fx-style]", first)
    page.wait_for_timeout(500)
    page.click("#dback")
    page.click("#dmenu [data-panel=fx]")
    page.wait_for_function("document.querySelector('#pFx [data-testid=fx-style]') && document.querySelector('#pFx [data-testid=fx-style]').value !== ''")
    assert page.input_value("#pFx [data-testid=fx-style]") == first


def main():
    global UPDATE
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--update-baseline", action="store_true")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    UPDATE = a.update_baseline
    import run_update
    run_update.register(globals())
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("pip install playwright   (then run again)")
    todo = [t for t in TESTS if not a.names or any(n in t.__name__ for n in a.names)]
    failed = []
    with sync_playwright() as p:
        browser = None
        for ch in ("msedge", "chrome", None):
            try:
                browser = p.chromium.launch(channel=ch, headless=not a.headed)
                break
            except Exception:
                continue
        if not browser:
            sys.exit("no browser found: install Edge/Chrome or run: playwright install chromium")
        for t in todo:
            proj, errors, t0, page = None, [], time.time(), None
            try:
                proj = Proj(ai_mock=getattr(t, "ai_mock", False))
                page = open_page(browser, proj, errors)
                t(proj, page)
                page.wait_for_timeout(150)
                assert not errors, "browser errors: %s" % errors[:3]
                print("PASS %-34s %.1fs" % (t.__name__, time.time() - t0))
            except Exception:
                failed.append(t.__name__)
                if page is not None and getattr(page, "_dialogs", None):
                    print("   dialogs shown by the page:", page._dialogs)
                if errors:
                    print("   browser errors:", errors[:3])
                print("FAIL %s\n%s" % (t.__name__, traceback.format_exc()))
            finally:
                if page is not None:
                    page.context.close()  # an open page keeps pinging and eats memory for the rest of the run
                if proj is not None:
                    proj.close()
        browser.close()
    print("\n%d passed, %d failed%s" % (len(todo) - len(failed), len(failed), (": " + ", ".join(failed)) if failed else ""))
    sys.exit(1 if failed else 0)


@test
def archive_section_has_all_parts_and_brings_back_a_scene(proj, page):
    """One archive section holds five parts; a scene set aside can be brought back from it."""
    drawer(page, "archive")
    heads = page.locator("#pArchive h4").all_inner_texts()
    assert heads == ["نسخه‌های ذخیرهٔ متن", "آرشیو تصویرها", "تغییرهای اخیر برای برگرداندن", "نسخه‌های این تصویر", "صحنه‌های کنار گذاشته"], heads
    undrawer(page)
    proj.api("/api/sceneoff", {"scene": "scene-02", "off": True})
    page.reload()
    page.wait_for_selector("#bUndo")
    drawer(page, "archive")
    page.click("#pSOff [data-soffback=scene-02]")
    page.wait_for_function("!document.querySelector('#pSOff [data-soffback]')")
    code, data = proj.api("/api/project")
    sc = [x for x in data["scenes"] if x["id"] == "scene-02"][0]
    assert not sc.get("off")


@test
def phone_line_keeps_speaker_name_and_wraps_long_words(proj, page):
    """On a phone the speaker chip shows the whole name (the tone gives way first) and an unbroken word wraps instead of being cut off."""
    p = os.path.join(proj.root, "scenario", "story.txt")
    s = open(p, encoding="utf-8").read().replace("en: And the day was over.", "en: " + "x" * 160)
    open(p, "w", encoding="utf-8").write(s)
    en(page)  # the pill is a wide-screen control
    page.set_viewport_size({"width": 375, "height": 812})
    page.reload()
    page.wait_for_selector(".blk.on")
    at(page, "IMG001")
    cut = page.evaluate("[...document.querySelectorAll('.blk.on .who .nm')].filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent)")
    assert not cut, cut
    row = page.evaluate("[...document.querySelectorAll('.blk.on .who')].map(e => e.scrollWidth - e.clientWidth)")
    assert max(row) <= 8, row
    at(page, "IMG003")
    over = page.evaluate("[...document.querySelectorAll('.blk.on .en')].map(e => e.scrollWidth - e.clientWidth)")
    assert over and max(over) <= 1, over


if __name__ == "__main__":
    main()

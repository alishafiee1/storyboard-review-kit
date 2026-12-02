# -*- coding: utf-8 -*-
"""Browser tests of the update badge, the update tab and the restart + automatic reload. run.py calls register(globals()) so they join its list."""
import http.server, json, os, signal, threading, time, urllib.request


def register(R):
    Proj, open_page, tools_dlg, test = R["Proj"], R["open_page"], R["tools_dlg"], R["test"]

    class Mock(http.server.BaseHTTPRequestHandler):
        tag = "v9.9.9"

        def do_GET(self):
            body = json.dumps({"tag_name": self.tag, "assets": [{"name": "x.zip", "browser_download_url": "http://127.0.0.1:1/x.zip"}]}).encode()
            self.send_response(200 if self.path.endswith("/releases/latest") else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    def mock(tag):
        h = type("H", (Mock,), {"tag": tag})
        srv = http.server.HTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, "http://127.0.0.1:%d" % srv.server_port

    def pid_of(proj):
        try:
            return json.load(urllib.request.urlopen(proj.url + "/api/whoami", timeout=2)).get("pid")
        except OSError:
            return None

    def with_proj(page, api_url, extra, fn):
        errors = []
        env = {"STORYBOARD_KIT_API": api_url, "STORYBOARD_UPDATE_CHECK": "force", "STORYBOARD_NO_UPDATE_CHECK": "0"}
        env.update(extra)
        p = Proj(env=env)
        try:
            pg = open_page(page.context.browser, p, errors)
            fn(p, pg, errors)
            assert not errors, errors[:3]
        finally:
            pid = pid_of(p)
            if pid and pid != p.proc.pid:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            p.close()

    @test
    def update_badge_and_reload_after_restart(proj, page):
        """A newer release shows the badge; «به‌روزرسانی» + confirm shows progress, the server restarts by itself and the page reloads."""
        srv, url = mock("v9.9.9")
        stub = os.path.join(proj.tmp, "ok_stub.py")
        open(stub, "w").write("print('ok')\n")

        def run(p, pg, errors):
            pg.wait_for_function("!document.getElementById('updBtn').hidden")
            assert pg.inner_text("#updBtn").strip() == "نیاز به به‌روزرسانی"
            old = pid_of(p)
            pg.evaluate("window.__marker = 1")
            if not pg.locator("#updBtn").is_visible():
                pg.click("#moreBtn")
                pg.wait_for_selector("#updBtn", state="visible")
            pg.click("#updBtn")
            assert "9.9.9" in pg.inner_text("dialog.ask .askmsg")
            pg.click("dialog.ask [data-ask=ok]")
            pg.wait_for_selector("#updProg")
            assert "در حال" in pg.inner_text("#updProg")
            pg.wait_for_function("window.__marker === undefined", timeout=40000)
            pg.wait_for_selector(".blk.on")
            pg.wait_for_function("!document.getElementById('updBtn').hidden")
            new = pid_of(p)
            assert new and new != old, (old, new)
            errors.clear()  # the old server went away on purpose
        try:
            with_proj(page, url, {"STORYBOARD_UPDATE_SCRIPT": stub, "STORYBOARD_UPDATE_FORCE_RESTART": "1"}, run)
        finally:
            srv.shutdown()

    @test
    def update_tab_up_to_date_and_offline(proj, page):
        """Equal/older release: no badge, tab says «به‌روز است». Unreachable API: no badge, no error, tab says «نامشخص»."""
        srv, url = mock("v0.0.0")

        def uptodate(p, pg, errors):
            pg.wait_for_timeout(1500)
            assert pg.is_hidden("#updBtn")
            tools_dlg(pg, "update")
            pg.wait_for_function("document.querySelector('[data-upstate]') && document.querySelector('[data-upstate]').innerText.includes('به‌روز است')")
        try:
            with_proj(page, url, {}, uptodate)
        finally:
            srv.shutdown()

        def offline(p, pg, errors):
            pg.wait_for_timeout(1500)
            assert pg.is_hidden("#updBtn") and pg.locator("dialog.ask").count() == 0
            tools_dlg(pg, "update")
            pg.wait_for_function("document.querySelector('[data-upstate]') && document.querySelector('[data-upstate]').innerText.includes('نامشخص')")
        with_proj(page, "http://127.0.0.1:1", {}, offline)

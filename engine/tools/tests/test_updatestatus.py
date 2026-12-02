# -*- coding: utf-8 -*-
"""Update status (cached), apply + restart request, and a real self-restart of a subprocess server."""
import json, os, shutil, socket, subprocess, sys, tempfile, time, unittest, urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from run import build_project  # noqa: E402
import toolsapi, update  # noqa: E402

REL = {"version": "9.9.9", "tag": "v9.9.9", "zip_url": "x", "source": "release"}


class Status(unittest.TestCase):
    def setUp(self):
        toolsapi.CACHE.clear(); toolsapi.CACHE.update(at=0.0, latest=None, source=None)
        self.env = mock.patch.dict(os.environ, {"STORYBOARD_UPDATE_CHECK": "force"})
        self.env.start()
        os.environ.pop("STORYBOARD_NO_UPDATE_CHECK", None)

    def tearDown(self):
        self.env.stop()

    def test_newer_equal_offline(self):
        with mock.patch("settings.version", return_value="2.0.0"), mock.patch.object(update, "latest_release", return_value=REL):
            s = toolsapi.update_status(force=True)
            self.assertTrue(s["newer"]); self.assertEqual(s["latest"], "9.9.9"); self.assertEqual(s["source"], "release")
        with mock.patch("settings.version", return_value="9.9.9"), mock.patch.object(update, "latest_release", return_value=REL):
            self.assertFalse(toolsapi.update_status(force=True)["newer"])
        toolsapi.CACHE.clear(); toolsapi.CACHE.update(at=0.0, latest=None, source=None)
        with mock.patch.object(update, "latest_release", return_value=None):
            s = toolsapi.update_status(force=True)
            self.assertIsNone(s["latest"]); self.assertFalse(s["newer"])

    def test_cache(self):
        with mock.patch.object(update, "latest_release", return_value=REL) as m:
            toolsapi.update_status(); toolsapi.update_status()
            self.assertEqual(m.call_count, 1)
            toolsapi.update_status(force=True)
            self.assertEqual(m.call_count, 2)
        with mock.patch.object(update, "latest_release", return_value=None):
            self.assertEqual(toolsapi.update_status(force=True)["latest"], "9.9.9")  # previous value kept

    def test_disabled(self):
        with mock.patch.object(update, "latest_release", return_value=REL) as m:
            os.environ.pop("STORYBOARD_UPDATE_CHECK")
            s = toolsapi.update_status()
            self.assertTrue(s["disabled"]); self.assertFalse(s["newer"]); m.assert_not_called()
            os.environ["STORYBOARD_UPDATE_CHECK"] = "force"
            self.assertFalse(toolsapi.update_status()["disabled"])
            os.environ["STORYBOARD_NO_UPDATE_CHECK"] = "1"
            self.assertTrue(toolsapi.update_status()["disabled"])


def stub(d):
    p = os.path.join(d, "stub.py")
    open(p, "w").write("print('ok')\n")
    return p


class Apply(unittest.TestCase):
    def test_apply_requests_restart(self):
        d = tempfile.mkdtemp()
        try:
            calls = []
            env = {"STORYBOARD_UPDATE_SCRIPT": stub(d), "STORYBOARD_UPDATE_FORCE_RESTART": "1"}
            with mock.patch.dict(os.environ, env), mock.patch.object(toolsapi, "RESTART", [lambda: calls.append(1)]), mock.patch("threading.Timer", lambda t, f: mock.Mock(start=f)):
                r = toolsapi.api_update({"apply": True})
            self.assertTrue(r["ok"]); self.assertTrue(r["restart"]); self.assertEqual(calls, [1])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class RealRestart(unittest.TestCase):
    def test_restart(self):
        tmp = tempfile.mkdtemp(prefix="srk-rs-")
        pid2 = None
        try:
            root = os.path.join(tmp, "p"); os.makedirs(root); build_project(root)
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
            env = dict(os.environ, PORT=str(port), STORYBOARD_NO_OPEN="1", STORYBOARD_NO_WATCH="1", STORYBOARD_UPDATE_SCRIPT=stub(tmp),
                       STORYBOARD_UPDATE_FORCE_RESTART="1", IDLE_SECONDS="600", STORYBOARD_NO_UPDATE_CHECK="1")
            p = subprocess.Popen([sys.executable, os.path.join(root, "engine", "tools", "serve.py")], cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            url = "http://127.0.0.1:%d" % port

            def who():
                try:
                    return json.load(op.open(url + "/api/whoami", timeout=1))["pid"]
                except Exception:
                    return None
            end = time.time() + 15
            while not who() and time.time() < end:
                time.sleep(0.2)
            pid1 = who(); self.assertTrue(pid1)
            req = urllib.request.Request(url + "/api/update", json.dumps({"apply": True}).encode(), {"Content-Type": "application/json"})
            self.assertTrue(json.load(op.open(req, timeout=30))["restart"])
            end = time.time() + 20
            while time.time() < end:
                pid2 = who()
                if pid2 and pid2 != pid1:
                    break
                time.sleep(0.3)
            self.assertTrue(pid2 and pid2 != pid1)
            self.assertEqual(json.load(open(os.path.join(root, ".kit", "server.json")))["pid"], pid2)
        finally:
            if pid2:
                try:
                    os.kill(pid2, 9)
                except OSError:
                    pass
            try:
                p.kill(); p.wait()
            except Exception:
                pass
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""Several projects at once: each gets its own port, a second start of the same project reuses it, idle shutdown cleans up."""
import contextlib, json, os, shutil, socket, subprocess, sys, tempfile, time, unittest, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run import build_project  # noqa: E402


def free_base():
    for b in range(18765, 19800, 40):
        try:
            for k in range(35):
                with contextlib.closing(socket.socket()) as s:
                    s.bind(("127.0.0.1", b + k))
            return b
        except OSError:
            continue
    raise RuntimeError("no free port base")


class MultiServe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-multi-")
        self.procs = []
        self.base = free_base()
        self.env = {k: v for k, v in os.environ.items() if k != "PORT"}
        self.env.update(SRK_PORT_BASE=str(self.base), IDLE_SECONDS="4", STORYBOARD_NO_WATCH="1", PYTHONIOENCODING="utf-8")
        self.roots = []
        for i in range(3):
            r = os.path.join(self.tmp, "p%d" % i)
            os.makedirs(r)
            build_project(r)
            self.roots.append(r)

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
            p.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, root):
        p = subprocess.Popen([sys.executable, os.path.join(root, "engine", "tools", "serve.py")], cwd=root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.procs.append(p)
        return p

    def sj(self, root):
        return os.path.join(root, ".kit", "server.json")

    def who(self, port):
        return json.load(urllib.request.urlopen("http://127.0.0.1:%d/api/whoami" % port, timeout=2))

    def wait_json(self, root):
        for _ in range(100):
            if os.path.exists(self.sj(root)):
                try:
                    return json.load(open(self.sj(root)))
                except ValueError:
                    pass
            time.sleep(0.1)
        self.fail("no server.json")

    def test_three_projects(self):
        ps = [self.start(r) for r in self.roots]
        infos = [self.wait_json(r) for r in self.roots]
        self.assertEqual(len({i["port"] for i in infos}), 3)
        for r, i in zip(self.roots, infos):
            w = self.who(i["port"])
            self.assertEqual(os.path.realpath(w["root"]), os.path.realpath(r))
            self.assertEqual(os.path.realpath(i["root"]), os.path.realpath(r))
            self.assertEqual((w["port"], w["pid"]), (i["port"], i["pid"]))
        again = self.start(self.roots[0])
        out, _ = again.communicate(timeout=5)
        self.assertEqual(again.returncode, 0)
        self.assertIn(str(infos[0]["port"]), out.decode("utf-8"))
        self.assertEqual(self.wait_json(self.roots[0])["pid"], infos[0]["pid"])
        for _ in range(3):  # nothing new listens
            with self.assertRaises(OSError):
                urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % (max(i["port"] for i in infos) + 1), timeout=1)
        for p in ps:  # idle (no pings): they all stop and clean up
            p.wait(timeout=30)
        for r in self.roots:
            self.assertFalse(os.path.exists(self.sj(r)))

    def test_stale_file_is_ignored(self):
        r = self.roots[0]
        os.makedirs(os.path.dirname(self.sj(r)))
        json.dump(dict(pid=999999, port=self.base + 30, root=r, name="x", started=0), open(self.sj(r), "w"))
        self.start(r)
        i = self.wait_json(r)
        for _ in range(50):
            if i["pid"] == self.procs[0].pid:
                break
            time.sleep(0.1)
            i = self.wait_json(r)
        self.assertEqual(i["pid"], self.procs[0].pid)
        self.assertEqual(self.who(i["port"])["pid"], i["pid"])


if __name__ == "__main__":
    unittest.main()

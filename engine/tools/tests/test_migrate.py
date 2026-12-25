# -*- coding: utf-8 -*-
"""Unit tests: the new voice names of tts.py (+ voices.tsv), image-based ids of new dialogue lines, the premiere_check rename log.
Everything runs on throw-away copies of the «1-mimo-white-head» fixture (tests/mimo.py).
Run:  python -m unittest discover -s engine/tools/tests -p "test_*.py" """
import json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import mimo  # noqa: E402
import premiere_check  # noqa: E402


def run(root, *args, code=None):
    """Run a tool of the copy as a program. Returns CompletedProcess (text)."""
    cmd = [sys.executable, "-c", code] if code else [sys.executable] + list(args)
    return subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-mig-")
        self.root = os.path.join(self.tmp, "1-mimo-white-head")
        os.makedirs(self.root)
        mimo.build(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    def read(self, rel):
        return open(self.path(rel), encoding="utf-8").read()



class PremiereFix(Base):
    def test_log_chains_are_followed(self):
        os.makedirs(self.path(".kit"))
        open(self.path(".kit/renames.tsv"), "w").write("t1\ta/x.mp3\ta/y.mp3\nt2\ta/y.mp3\ta/z.mp3\n")
        self.assertEqual(premiere_check.read_renames(self.root), {"a/x.mp3": "a/z.mp3", "a/y.mp3": "a/z.mp3"})


class NewVoiceNames(Base):
    CODE = ("import sys, os, json; sys.path.insert(0,'engine/tools'); import tts, media\n"
            "tts.synth=lambda *a: b'x'*6000; tts.load_key=lambda: 'k'; tts.voice_problem=lambda m,v: None\n"
            "it=dict(id='IMG003-1', scene='scene-01', speaker='راوی', voice='george', model='elevenlabs/eleven-v3', spoken='سلام', tone='آرام')\n"
            "r1=tts.make([it],'fa',force=True); v1=it['variant']; r2=tts.make([it],'fa',force=True); v2=it['variant']\n"
            "r3=tts.make([dict(it)],'fa')\n"
            "print(json.dumps([r1,r2,r3,v1,v2,sorted(os.listdir('audio/fa'))]))")

    def test_every_take_is_a_new_file_with_a_random_id_and_is_logged(self):
        r = run(self.root, code=self.CODE)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        r1, r2, r3, v1, v2, names = json.loads(r.stdout)
        self.assertEqual((r1, r2, r3), ({"IMG003-1": "ok"}, {"IMG003-1": "ok"}, {"IMG003-1": "cached"}))  # without force a line that has this model is skipped
        self.assertTrue(re.fullmatch(r"[0-9a-f]{8}", v1) and v1 != v2)
        self.assertIn("IMG003-1_%s.mp3" % v1, names)
        self.assertIn("IMG003-1_%s.mp3" % v2, names)
        rows = [l.split("\t") for l in self.read("audio/fa/voices.tsv").split("\n") if l]
        self.assertEqual(rows[0], ["file", "model", "voice", "tone", "time"])
        self.assertEqual([r[:4] for r in rows[1:]], [["IMG003-1_%s.mp3" % v, "elevenlabs/eleven-v3", "george", "آرام"] for v in (v1, v2)])
        self.assertTrue(re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", rows[1][4]))

    def test_a_line_above_the_first_picture_keeps_the_old_form(self):
        code = ("import sys, json; sys.path.insert(0,'engine/tools'); import lineedits\n"
                "ls=['=== scene-01 | a | - ===', 'act: x', '[IMG001]']\n"
                "lineedits.add_line(ls, 'scene-01', 1, 'say', 'علی', 'متن')\n"
                "print(json.dumps(ls))")
        out = json.loads(run(self.root, code=code).stdout)
        self.assertTrue(any(re.fullmatch(r"id: L\d{3}", l) for l in out), out)


if __name__ == "__main__":
    unittest.main()

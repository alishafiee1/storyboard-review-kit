# -*- coding: utf-8 -*-
"""Card 035: the sound library routes, called in-process on a throw-away project."""
import base64, json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import fxapi, soundlib  # noqa: E402

B = lambda b: base64.b64encode(b).decode()


class LibTests(unittest.TestCase):
    def lib(self):
        return soundlib.library({})

    def test_defaults_listed(self):
        with K.project():
            r = self.lib()
            self.assertEqual(sum(x["kind"] == "music" for x in r["library"]), 6)
            self.assertEqual(sum(x["kind"] == "sfx" for x in r["library"]), 8)
            self.assertEqual(r["used"], [])

    def test_used_by(self):
        with K.project() as root:
            os.makedirs(os.path.join(root, "audio", "music"))
            fxapi.sound_save({"shot": "IMG002", "music": {"track": "chill_guitar.mp3", "from_shot": "IMG002"}})
            fxapi.sound_save({"shot": "IMG001", "sfx": [{"file": "click_2.wav", "at": 0}]})
            used = {x["file"]: x["used_by"] for x in self.lib()["used"]}
            self.assertEqual(used["click_2.wav"], ["IMG001"])
            self.assertEqual(used["chill_guitar.mp3"], ["موسیقی از IMG002"])

    def test_upload_remove(self):
        with K.project() as root:
            r = soundlib.upload({"kind": "music", "name": "my song.mp3", "data": B(b"abc")})
            p = os.path.join(root, "audio", "music", "my song.mp3")
            self.assertTrue(os.path.isfile(p))
            self.assertIn("my song.mp3", [x["file"] for x in self.lib()["library"] if x["origin"] == "user"])
            with self.assertRaises(ValueError):  # same name again
                soundlib.upload({"kind": "music", "name": "my song.mp3", "data": B(b"x")})
            with self.assertRaises(ValueError):
                soundlib.upload({"kind": "music", "name": "x.exe", "data": B(b"x")})
            with self.assertRaises(ValueError):
                soundlib.upload({"kind": "music", "name": "..", "data": B(b"x")})
            soundlib.upload({"kind": "sfx", "name": "..\\..\\evil.wav", "data": B(b"x")})  # path part is dropped
            self.assertTrue(os.path.isfile(os.path.join(root, "audio", "sfx", "evil.wav")))
            self.assertEqual([n for n in os.listdir(root) if n.endswith(".wav")], [])
            self.assertTrue(soundlib.remove({"kind": "music", "file": "my song.mp3"})["ok"])
            self.assertFalse(os.path.exists(p))

    def test_hide_restore_default(self):
        with K.project() as root:
            f = os.path.join(soundlib.kitcore.ENGINE, "audio", "music", "chill_guitar.mp3")
            r = soundlib.remove({"kind": "music", "file": "chill_guitar.mp3"})
            self.assertTrue(r["hidden"])
            self.assertTrue(os.path.isfile(f))
            r = self.lib()
            self.assertNotIn("chill_guitar.mp3", [x["file"] for x in r["library"]])
            self.assertEqual([x["id"] for x in r["hidden"]], ["chill_guitar"])
            soundlib.restore({"id": "chill_guitar"})
            self.assertIn("chill_guitar.mp3", [x["file"] for x in self.lib()["library"]])

    def test_remove_used_needs_confirm(self):
        with K.project() as root:
            soundlib.upload({"kind": "sfx", "name": "hit.wav", "data": B(b"x")})
            fxapi.sound_save({"shot": "IMG001", "sfx": [{"file": "hit.wav", "at": 0}]})
            r = soundlib.remove({"kind": "sfx", "file": "hit.wav"})
            self.assertEqual((r["ok"], r["used"], r["used_by"]), (False, True, ["IMG001"]))
            self.assertTrue(os.path.isfile(os.path.join(root, "audio", "sfx", "hit.wav")))
            self.assertTrue(soundlib.remove({"kind": "sfx", "file": "hit.wav", "confirm": True})["ok"])
            self.assertFalse(os.path.isfile(os.path.join(root, "audio", "sfx", "hit.wav")))

    def test_save_copies_default(self):
        with K.project() as root:
            self.assertIn("chill_guitar.mp3", fxapi.sound_get({"shot": "IMG002"})["music_files"])
            self.assertFalse(os.path.exists(os.path.join(root, "audio", "music", "chill_guitar.mp3")))
            fxapi.sound_save({"shot": "IMG002", "music": {"track": "chill_guitar.mp3", "from_shot": "IMG002"}})
            self.assertTrue(os.path.isfile(os.path.join(root, "audio", "music", "chill_guitar.mp3")))


if __name__ == "__main__":
    unittest.main()

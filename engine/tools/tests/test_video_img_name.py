# -*- coding: utf-8 -*-
"""Card 41: a downloaded IMG###_slug.mp4 goes to videos/clips/ by itself and is found as the video of its picture; an old VID### clip still is read."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import media
import watch


def _write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


class VideoImgName(unittest.TestCase):
    def test_mp4_moves_to_clips(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as dl:
            _write(os.path.join(root, "prompts", "prompts.txt"), "=== IMG010 ===\n[OUTPUT NAME: IMG010_race]\nhello\n".encode())
            _write(os.path.join(dl, "IMG010_race_edfa6fe0.mp4"), b"video-bytes")
            rep = watch.run_once(root=root, downloads=dl, settle=0)
            self.assertEqual([r["action"] for r in rep], ["moved"], rep)
            self.assertTrue(os.path.isfile(os.path.join(root, "videos", "clips", "IMG010_race_edfa6fe0.mp4")))
            self.assertFalse(os.path.exists(os.path.join(dl, "IMG010_race_edfa6fe0.mp4")))
            # a second, different file with the same name is not overwritten
            _write(os.path.join(dl, "IMG010_race_edfa6fe0.mp4"), b"other-bytes")
            rep = watch.run_once(root=root, downloads=dl, settle=0)
            self.assertEqual(rep[0]["action"], "moved")
            self.assertEqual(len(os.listdir(os.path.join(root, "videos", "clips"))), 2)

    def test_video_for_img_and_old_vid(self):
        vids = [("IMG010_race_edfa6fe0", "videos/clips/IMG010_race_edfa6fe0.mp4"), ("VID004_old", "videos/clips/VID004_old.mp4")]
        self.assertEqual(media.video_for("IMG010", vids), "videos/clips/IMG010_race_edfa6fe0.mp4")
        self.assertEqual(media.video_for("VID004", vids), "videos/clips/VID004_old.mp4")


if __name__ == "__main__":
    unittest.main()

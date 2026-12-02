# -*- coding: utf-8 -*-
"""Cycle 021: premiere export parity (episode title as sequence name, scene/image fx markers, one audio track per speaker)."""
import os, sys, tempfile, unittest
import xml.etree.ElementTree as ET
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import premiere_export as pe

STORY = """# قسمت ۱: «کی انتخابش کرد؟» | توضیح
# English title: Who Chose Him?

speaker: راوی | #1565c0 | george | گرم
speaker: علی | #ef6c00 | charlie | کنجکاو

=== scene-00 | تامبنیل | - ===
[IMG000]
act: x

=== scene-01 | هوک | 0:00-0:15 ===
fx: فید از سیاه
[IMG001]
fx: زوم آهسته
say: علی | سلام به همه.
en: Hi.
say: راوی | سلام.
en: Hello.
[IMG002]
say: علی | یک دو سه چهار پنج.
en: One.

=== scene-02 | پایان | 0:15-0:30 ===
[IMG003]
say: راوی | تمام شد.
en: End.
"""


class Parity(unittest.TestCase):
    def build(self, lang="fa"):
        tmp = tempfile.mkdtemp()
        story = os.path.join(tmp, "story.txt")
        open(story, "w", encoding="utf-8").write(STORY)
        def resolve(kind, id, pick, lang=None, idx=None, scan=None):
            return {"path": os.path.join(tmp, id + ".mp3" if kind == "voice" else id + ".png")}
        with mock.patch.object(pe, "STORY", story), mock.patch.object(pe, "scan_images", lambda: {}), \
                mock.patch.object(pe, "audio_index", lambda l: {}), mock.patch.object(pe, "resolve", resolve):
            out, _ = pe.build(lang, out=os.path.join(tmp, "o.xml"))
        return ET.parse(out).getroot().find("sequence")

    def test_name_markers_and_tracks(self):
        seq = self.build()
        self.assertEqual(seq.find("name").text, "قسمت ۱: «کی انتخابش کرد؟»".split(": ", 1)[1])
        marks = [(m.find("name").text, m.find("comment").text, m.find("in").text) for m in seq.findall("marker")]
        self.assertEqual(marks[0], ("صحنه 01: هوک", "فید از سیاه", "0"))
        self.assertEqual(marks[1][:2], ("IMG001", "زوم آهسته"))
        self.assertEqual(marks[1][2], "0")
        self.assertEqual(marks[2][0], "صحنه 02: پایان")
        self.assertEqual(len(marks), 3)  # no IMG000 / scene-00, no fx-less picture markers
        tracks = seq.findall("media/audio/track")
        self.assertEqual([len(t.findall("clipitem")) for t in tracks], [2, 2])  # علی: 2 clips, راوی: 2 clips
        self.assertEqual(len(seq.findall("media/video/track")), 1)

    def test_english_title_and_fallback(self):
        self.assertEqual(self.build("en").find("name").text, "Who Chose Him?")
        self.assertIsNone(pe.sequence_name("fa", ["=== scene-01 | a | b ==="]))


if __name__ == "__main__":
    unittest.main()

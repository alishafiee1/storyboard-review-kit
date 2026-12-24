import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AUDIO = ROOT / "engine" / "audio"
EXTS = {".mp3", ".wav", ".ogg"}


class AudioCatalogTest(unittest.TestCase):
    def setUp(self):
        self.cat = json.loads((AUDIO / "catalog.json").read_text(encoding="utf-8"))

    def test_rows(self):
        ids = []
        for kind in ("music", "sfx"):
            cats = {c["id"] for c in self.cat["categories"][kind]}
            for row in self.cat[kind]:
                ids.append(row["id"])
                self.assertIn(row["category"], cats, row["id"])
                self.assertTrue((AUDIO / row["file"]).is_file(), row["file"])
                self.assertTrue(row["title_fa"] and row["license"] == "CC0")
        self.assertEqual(len(ids), len(set(ids)))

    def test_files_in_engine_txt(self):
        listed = set((ROOT / "ENGINE.txt").read_text(encoding="utf-8").split())
        for p in AUDIO.rglob("*"):
            if p.suffix in EXTS:
                self.assertIn(p.relative_to(ROOT).as_posix(), listed)


if __name__ == "__main__":
    unittest.main()

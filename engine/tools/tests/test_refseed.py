# -*- coding: utf-8 -*-
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import edits  # noqa: E402
from refseed import seed_refs  # noqa: E402

REFS = [dict(name="CH_ALI", kind="CH", prompt="Ali is tall. More."), dict(name="LOC_CAVE", kind="LOC", prompt="")]


class SeedRefs(unittest.TestCase):
    def test_seed(self):
        lines = []
        self.assertEqual(seed_refs(lines, REFS), 2)
        text = "\n".join(lines)
        self.assertIn("(CH) |", text)
        self.assertIn("(LOC) |", text)
        self.assertIn("[CH_ALI]", text)
        self.assertIn("[LOC_CAVE]", text)
        self.assertIn("act: Ali is tall.\n", text + "\n")
        self.assertNotIn("More", text)
        self.assertEqual(seed_refs(lines, REFS), 0)

    def test_add_image_refs(self):
        with self.assertRaises(ValueError):
            edits.add_image(["=== ref-01 | x | - ==="], "ref-01", book="refs")


if __name__ == "__main__":
    unittest.main()

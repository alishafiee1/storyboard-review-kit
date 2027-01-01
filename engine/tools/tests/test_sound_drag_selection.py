# -*- coding: utf-8 -*-
"""Dragging sound blocks must not select dialog text; only the timeline and an active drag disable selection."""
import os
import unittest

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "soundtiming.js")


class SoundDragSelection(unittest.TestCase):
    def setUp(self):
        with open(SRC, encoding="utf-8") as f:
            self.src = f.read()

    def test_drag_prevents_selection_and_captures_timeline(self):
        self.assertIn("dialog.sndt .sndtl, dialog.sndt .sndtl *", self.src)
        self.assertIn("user-select:none", self.src)
        drag = self.src.split('st.tl.addEventListener("pointerdown"', 1)[1].split('el.addEventListener("change"', 1)[0]
        self.assertLess(drag.index("if (!end && !blk)"), drag.index("e.preventDefault()"))
        self.assertIn("tl.setPointerCapture(pointer)", drag)
        self.assertIn("tl.releasePointerCapture(pointer)", drag)
        self.assertIn('"pointercancel"', drag)
        self.assertIn('el.classList.remove("snd-dragging")', drag)
        self.assertIn("*:not(input)", self.src)


if __name__ == "__main__":
    unittest.main()

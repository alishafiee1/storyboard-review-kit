"""Card 15: pickXY (fxparams.js) - Python mirror of the logic plus checks that the JS source really has it."""
import pathlib
import unittest

UI = pathlib.Path(__file__).resolve().parents[1] / 'ui'


def pick_xy(cx, cy, rect):
    def f(v, o, s):
        return round(min(1, max(0, (v - o) / s if s else 0)) * 100) / 100
    return f(cx, rect['left'], rect['width']), f(cy, rect['top'], rect['height'])


R = {'left': 100, 'top': 50, 'width': 400, 'height': 200}


class PickXY(unittest.TestCase):
    def test_inside(self):
        self.assertEqual(pick_xy(300, 150, R), (0.5, 0.5))

    def test_outside_clamps(self):
        self.assertEqual(pick_xy(0, 1000, R), (0, 1))
        self.assertEqual(pick_xy(900, -5, R), (1, 0))

    def test_rounding(self):
        self.assertEqual(pick_xy(100 + 133, 50 + 100, R)[0], 0.33)

    def test_js_source(self):
        js = (UI / 'fxparams.js').read_text(encoding='utf-8')
        self.assertIn('export function pickXY', js)
        self.assertIn('Math.min(1, Math.max(0,', js)
        self.assertIn('* 100) / 100', js)
        self.assertIn('fx-pick-', js)
        self.assertIn("'Escape'", js)
        self.assertIn('target:', (UI / 'icons.js').read_text(encoding='utf-8'))
        self.assertIn('fxpick:', (UI / 'help_texts.js').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()

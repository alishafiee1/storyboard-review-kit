"""Focused checks for the night UI polish: Persian picture-style labels and the voices footer text."""
import os
import unittest

UI = os.path.join(os.path.dirname(__file__), '..', 'ui')


def _read(*parts):
    with open(os.path.join(UI, *parts), encoding='utf-8') as f:
        return f.read()


class StyleLabelTests(unittest.TestCase):
    def setUp(self):
        self.src = _read('stylebar.js')

    def test_three_styles_have_persian_labels(self):
        self.assertIn("'cinematic': 'سینمایی'", self.src)
        self.assertIn("'flat-vector': 'برداری ساده'", self.src)
        self.assertIn("'watercolor': 'آبرنگی'", self.src)

    def test_option_value_stays_style_name(self):
        self.assertIn("new Option('سبک تصویر: ' + styleLabel(s), s.name)", self.src)

    def test_other_styles_fall_back_to_name(self):
        self.assertIn("STYLE_LABEL_FA[s.name] || s.name", self.src)


class VoicesFootTests(unittest.TestCase):
    def test_footer_has_no_question_mark(self):
        src = _read('voicesdlg.js')
        self.assertIn('تغییر مدل یا صدا، صدای خط‌های مربوط را کهنه می‌کند.', src)
        self.assertNotIn('؟ تغییر مدل یا صدا', src)


if __name__ == '__main__':
    unittest.main()

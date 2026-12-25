"""Card 42: typing a picture number in the counter (jumpIndex in ui/player.js)."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest

SRC = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'player.js').read_text(encoding='utf-8')


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class JumpIndex(unittest.TestCase):
    def run_js(self, raw):
        m = re.search(r'const toLatin = .*?\n(export function jumpIndex.*?\n})', SRC, re.S)
        self.assertTrue(m)
        code = m.group(0).replace('export function', 'function') + \
            '\nconsole.log(JSON.stringify(jumpIndex(%s, [10,20,30,40,50])));' % json.dumps(raw)
        return json.loads(subprocess.run(['node', '-e', code], capture_output=True, text=True, check=True).stdout)

    def test_latin_and_persian_digits(self):
        self.assertEqual(self.run_js('3'), 30)
        self.assertEqual(self.run_js('۴'), 40)
        self.assertEqual(self.run_js('٢'), 20)

    def test_clamped(self):
        self.assertEqual(self.run_js('0'), 10)
        self.assertEqual(self.run_js('۹۹۹'), 50)

    def test_empty_is_none(self):
        self.assertIsNone(self.run_js(''))
        self.assertIsNone(self.run_js('abc'))


if __name__ == '__main__':
    unittest.main()

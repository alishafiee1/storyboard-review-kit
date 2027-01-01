"""Card 051: soft snapping only near the top of a picture block (ui/softscroll.js)."""
import json
import pathlib
import shutil
import subprocess
import unittest

SRC = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'softscroll.js').read_text(encoding='utf-8')


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class SoftScroll(unittest.TestCase):
    def targets(self, positions):
        code = SRC.split('// soft-snap-start')[1].split('// soft-snap-end')[0].replace('export function', 'function')
        code += """
const blocks = [0, 1, 2].map(i => ({ i, top: 36 + i * 800, height: 800 }));
console.log(JSON.stringify(%s.map(p => { const b = softSnapTarget(36 + p, blocks); return b ? b.i : null; })));
""" % json.dumps(positions)
        return json.loads(subprocess.run(['node', '-e', code], capture_output=True, text=True, check=True).stdout)

    def test_near_edges_snap_and_middle_stays(self):
        self.assertEqual(self.targets([0, 160, 240, 241, 400, 559, 560, 640, 800, 1040, 1041, 1360, 1600]),
                         [0, 0, 0, None, None, None, 1, 1, 1, 1, None, 2, 2])


if __name__ == '__main__':
    unittest.main()

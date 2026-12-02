# -*- coding: utf-8 -*-
"""Old projects (before the engine/ folder) were updated with `python tools/update.py`. That command still works: this tiny file only forwards to engine/tools/update.py."""
import os, runpy, sys

REAL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine", "tools", "update.py")
if not os.path.isfile(REAL):
    sys.exit("engine/tools/update.py is missing. Run the old command once more: python tools/update.py")
sys.argv[0] = REAL
runpy.run_path(REAL, run_name="__main__")

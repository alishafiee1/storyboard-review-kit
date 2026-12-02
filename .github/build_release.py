# -*- coding: utf-8 -*-
"""Build the release zip: python .github/build_release.py <tag> <out.zip>
Contains every file listed in ENGINE.txt, ENGINE.txt itself and VERSION files holding the tag's version (no tests, rodo, .github)."""
import os, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build(tag, out):
    import re
    version = tag[1:] if tag[:1] in ("v", "V") else tag
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("Bad tag (want vX.Y.Z): %r" % tag)
    with open(os.path.join(ROOT, "ENGINE.txt"), encoding="utf-8") as fh:
        files = [l.strip() for l in fh.read().splitlines() if l.strip() and not l.startswith("#")]
    top = "storyboard-review-kit-%s/" % version
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in files:
            if rel.startswith(("/", "..")) or ".." in rel.split("/"):
                raise SystemExit("Unsafe path in ENGINE.txt: " + rel)
            if rel in ("engine/VERSION", "VERSION"):
                continue
            z.write(os.path.join(ROOT, *rel.split("/")), top + rel)
        z.write(os.path.join(ROOT, "ENGINE.txt"), top + "ENGINE.txt")
        z.writestr(top + "engine/VERSION", version + "\n")
        z.writestr(top + "VERSION", version + "\n")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python .github/build_release.py <tag> <out.zip>")
    build(sys.argv[1], sys.argv[2])
    print("Built", sys.argv[2])

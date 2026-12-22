"""Syntax-check the game's inline ES module without a browser.

The page is one `<script type="module">` inside the built HTML, so a stray brace
in a patch produces a blank page with no error anywhere: `build_arena.py` prints
"escrito ... KB" and the publish workflow only checks that files exist. This
extracts the module and runs `node --check` on it. It has caught more broken
builds than any other check in this repo, so it lives in a file instead of a
one-liner in a terminal history.

Usage: python tools/check_module.py [--html PATH]
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=os.path.join(ROOT, "demo/ccarf-arena-demo.html"))
    args = ap.parse_args(argv)

    html = open(args.html, encoding="utf-8").read()
    modulos = re.findall(r'<script type="module">(.*?)</script>', html, re.S)
    if not modulos:
        sys.exit("check_module: no <script type=module> in %s" % args.html)
    cuerpo = modulos[-1]
    fd, ruta = tempfile.mkstemp(suffix=".mjs")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(cuerpo)
        res = subprocess.run(["node", "--check", ruta], capture_output=True, text=True)
    finally:
        os.unlink(ruta)
    if res.returncode:
        print(res.stderr.strip()[:2000])
        sys.exit("check_module: syntax error in the module (%d bytes)" % len(cuerpo))
    print("check_module: OK (%d bytes, %d module script%s)" % (
        len(cuerpo), len(modulos), "" if len(modulos) == 1 else "s"))


if __name__ == "__main__":
    main()

"""Extract the game's <script type="module"> payload so `node --check` can read it.

  python tools/extract_module.py [--html demo/ccarf-arena-demo.html] [--out FILE]
"""
import re
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    html_path = os.path.join(ROOT, "demo", "ccarf-arena-demo.html")
    out_path = os.path.join(ROOT, "demo", ".module.mjs")
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--html":
            html_path = args[i + 1]; i += 2
        elif args[i] == "--out":
            out_path = args[i + 1]; i += 2
        else:
            raise SystemExit("unknown flag " + args[i])
    html = open(html_path, encoding="utf-8").read()
    bloques = re.findall(r'<script type="module">(.*?)</script>', html, re.S)
    if not bloques:
        raise SystemExit("no module script found in " + html_path)
    src = max(bloques, key=len)
    open(out_path, "w", encoding="utf-8").write(src)
    print("wrote", out_path, len(src), "bytes,", src.count("\n") + 1, "lines")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build site/ for GitHub Pages: landing page, game and only the models it uses.

The published entry point is game.html. juego.html is kept as a permanent
redirect stub because that URL was shared before the rename and must keep
working forever; it costs twelve lines and one extra file per deploy.

The build takes no options: the only flags are -h/--help
(`python tools/make_site.py --help`).
"""

import argparse
import json
import os
import re
import shutil
import struct

import pwa

import vendor_three

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
GAME = os.path.join(ROOT, "demo", "ccarf-arena-demo.html")
LANDING = os.path.join(ROOT, "tools", "landing_template.html")
HERO = os.path.join(ROOT, "demo", "hero.jpg")

# old URL -> new URL. Never delete an entry from this table.
LEGACY = {"juego.html": "game.html"}


def _extensions(path):
    """extensionsUsed of a GLB, read from its JSON chunk (no dependencies)."""
    data = open(path, "rb").read()
    magic, _ver, total = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        return []
    off = 12
    while off < total:
        clen, ctype = struct.unpack("<II", data[off: off + 8])
        if ctype == 0x4E4F534A:
            return json.loads(data[off + 8: off + 8 + clen]).get("extensionsUsed") or []
        off += 8 + clen + (-clen % 4)
    return []

REDIRECT = """<!doctype html>
<meta charset="utf-8">
<title>moved — ccarf-rpg</title>
<link rel="canonical" href="{new}">
<meta http-equiv="refresh" content="0; url={new}">
<meta name="robots" content="noindex">
<p>This page moved to <a href="{new}">{new}</a>.</p>
"""


def main():
    html = open(GAME, encoding="utf-8").read()

    if os.path.isdir(SITE):
        # wipe the contents but never .git: the Pages repo lives here
        for n in os.listdir(SITE):
            if n == ".git":
                continue
            full = os.path.join(SITE, n)
            shutil.rmtree(full) if os.path.isdir(full) else os.remove(full)
    os.makedirs(os.path.join(SITE, "models"), exist_ok=True)

    # only the models the game really references
    refs = sorted(set(re.findall(r"models/([\w.\-]+\.glb)", html)))
    missing = [r for r in refs if not os.path.exists(os.path.join(ROOT, "demo", "models", r))]
    if missing:
        raise SystemExit("missing referenced models: %s" % ", ".join(missing))
    # a raw GLB would ship megabytes and silently undo the compression: the gate
    # is here because this is the only place a model reaches the published site
    sin_comprimir = [r for r in refs
                     if "EXT_meshopt_compression" not in _extensions(os.path.join(ROOT, "demo", "models", r))]
    if sin_comprimir:
        raise SystemExit(
            "uncompressed models in demo/models: %s\n"
            "run: mise exec python@3.14.6 -- python tools/glb_optimize.py"
            % ", ".join(sin_comprimir))
    for r in refs:
        shutil.copy2(os.path.join(ROOT, "demo", "models", r), os.path.join(SITE, "models", r))
    peso_modelos = sum(os.path.getsize(os.path.join(SITE, "models", r)) for r in refs)

    open(os.path.join(SITE, "game.html"), "w", encoding="utf-8").write(html)
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(
        open(LANDING, encoding="utf-8").read())
    open(os.path.join(SITE, ".nojekyll"), "w").write("")

    for old, new in LEGACY.items():
        open(os.path.join(SITE, old), "w", encoding="utf-8").write(REDIRECT.format(new=new))

    if os.path.exists(HERO):
        shutil.copy2(HERO, os.path.join(SITE, "hero.jpg"))
    else:
        print("warning: demo/hero.jpg is missing (the landing page will have no image)")

    vendor_files = vendor_three.publish(os.path.join(SITE, "vendor", "three"))
    # [P1#33] the second visit installs: manifest + icons, still no service worker
    pwa_files = pwa.publish(SITE)

    total = 0
    for dp, dirs, fs in os.walk(SITE):
        dirs[:] = [d for d in dirs if d != ".git"]   # the Pages repo is not part of the site
        total += sum(os.path.getsize(os.path.join(dp, f)) for f in fs)
    print("site/ ready: %d models (%.1f MB), %d vendor files, %d pwa files, %.1f MB"
          % (len(refs), peso_modelos / 1e6, vendor_files, pwa_files, total / 1e6))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=("Construye site/ para GitHub Pages: index.html (landing), "
                     "game.html (el juego, punto de entrada publicado), juego.html "
                     "(stub de redireccion), .nojekyll, hero.jpg, vendor three r169 "
                     "descargado de assets/vendor/three y solo los models/*.glb que "
                     "el juego referencia. No acepta flags aparte de -h/--help: el "
                     "uso normal es `python tools/make_site.py`."),
        add_help=False)
    parser.add_argument("-h", "--help", action="help",
                        help="muestra esta ayuda y sale")
    parser.parse_args()
    main()

#!/usr/bin/env python3
"""Monta site/ listo para GitHub Pages: landing + juego + solo los modelos usados."""

import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
GAME = os.path.join(ROOT, "demo", "ccarf-arena-demo.html")
LANDING = os.path.join(ROOT, "tools", "landing_template.html")
HERO = os.path.join(ROOT, "demo", "hero.jpg")


def main():
    html = open(GAME, encoding="utf-8").read()

    if os.path.isdir(SITE):
        # se vacía el contenido pero nunca .git: el repo de Pages vive aquí
        for n in os.listdir(SITE):
            if n == ".git":
                continue
            full = os.path.join(SITE, n)
            shutil.rmtree(full) if os.path.isdir(full) else os.remove(full)
    os.makedirs(os.path.join(SITE, "models"), exist_ok=True)

    # solo los modelos que el juego referencia de verdad
    refs = sorted(set(re.findall(r"models/([\w.\-]+\.glb)", html)))
    faltan = [r for r in refs if not os.path.exists(os.path.join(ROOT, "demo", "models", r))]
    if faltan:
        raise SystemExit("faltan modelos referenciados: %s" % ", ".join(faltan))
    for r in refs:
        shutil.copy2(os.path.join(ROOT, "demo", "models", r), os.path.join(SITE, "models", r))

    open(os.path.join(SITE, "juego.html"), "w", encoding="utf-8").write(html)
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(
        open(LANDING, encoding="utf-8").read())
    open(os.path.join(SITE, ".nojekyll"), "w").write("")

    if os.path.exists(HERO):
        shutil.copy2(HERO, os.path.join(SITE, "hero.jpg"))
    else:
        print("aviso: falta demo/hero.jpg (la portada saldrá sin imagen)")

    total = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _, fs in os.walk(SITE) for f in fs)
    print("site/ listo: %d modelos, %.1f MB" % (len(refs), total / 1e6))


if __name__ == "__main__":
    main()

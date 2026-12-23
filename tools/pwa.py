#!/usr/bin/env python3
"""Manifest e iconos: la segunda visita ya se instala ([P1#33]).

Copia a la raíz que se sirve lo que hace instalable la página sin tocar el
juego:

  manifest.webmanifest   nombre, colores, `start_url`, `display: standalone`
  icons/*.png            192, 512, 512 `maskable` y el `apple-touch-icon` de iOS

Fuente: `assets/pwa/`. Los PNG son artefactos comprometidos, no se regeneran en
el build (`tools/make_icons.py` es el paso de un solo uso que los dibuja), así
que publicar sigue necesitando sólo Python.

**No hay service worker a propósito.** [P1#33] pide manifest para la segunda
visita, no caché agresiva: Chromium ofrece "instalar" desde la 108/112 sin SW y
un SW que gestione actualizaciones es justo lo que la tarjeta prohíbe. La caché
larga depende de [P3#53] y de un host que honre cabeceras, no de este módulo.
"""

import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "pwa")
MANIFEST = os.path.join(SRC, "manifest.webmanifest")
ICONS = os.path.join(SRC, "icons")


def publish(dest: str) -> int:
    """Escribe manifest + iconos en `dest`; devuelve cuántos ficheros copió."""
    if not os.path.isfile(MANIFEST):
        raise SystemExit("falta assets/pwa/manifest.webmanifest")
    shutil.copy2(MANIFEST, os.path.join(dest, "manifest.webmanifest"))
    copiados = 1
    iconos = sorted(n for n in os.listdir(ICONS) if n.endswith(".png"))
    if not iconos:
        raise SystemExit("assets/pwa/icons/ está vacío: ejecuta tools/make_icons.py")
    os.makedirs(os.path.join(dest, "icons"), exist_ok=True)
    for n in iconos:
        shutil.copy2(os.path.join(ICONS, n), os.path.join(dest, "icons", n))
        copiados += 1
    return copiados

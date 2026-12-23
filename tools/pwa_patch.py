#!/usr/bin/env python3
"""Cabecera instalable del juego: manifest e iconos ([P1#33]).

La página no tiene `<head>`: el bloque entra pegado a `<meta charset>`, igual
que el viewport de [P1#30] y el sello de build. Sólo añade metadatos, ni una
línea de juego:

* `link rel="manifest"` — el manifest que escribe `tools/pwa.py` (nombre,
  colores, `start_url` a la propia página, iconos 192/512/maskable).
* `theme-color` — la barra del navegador en tinta, como la landing.
* `apple-touch-icon` y los `apple-mobile-web-app-*` — en iOS no hay manifest:
  el icono de la pantalla de inicio sale de aquí.
* `mobile-web-app-capable` — Android antiguo, mismo significado que `display:
  standalone`.

**Sin service worker.** [P1#33] lo prohíbe expresamente más allá de una caché
trivial: el juego se actualiza con la recarga normal y el manifest es
declarativo. `tools/check_pwa.py` falla si aparece un `serviceWorker`.
"""

META = """<!-- [P1#33] instalable en la segunda visita: manifest + iconos, sin service worker -->
<meta name="theme-color" content="#0d1014">
<link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Reino CCAR-F">"""

ANCLA = '<meta charset="utf-8">'


def apply(out: str) -> str:
    if out.count(ANCLA) != 1:
        raise SystemExit("pwa_patch: %s -> %d coincidencias"
                         % ("<meta charset>", out.count(ANCLA)))
    return out.replace(ANCLA, ANCLA + "\n" + META, 1)

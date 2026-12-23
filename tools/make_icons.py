#!/usr/bin/env python3
"""Genera los iconos del manifest ([P1#33]) a partir del glifo de la marca.

Paso de un solo uso, como `tools/glb_optimize.py`: **los PNG son artefactos
comprometidos** y el build no los regenera, porque publicar no debe necesitar
`rsvg-convert` ni una sesión gráfica (el workflow de Pages sólo tiene Python).

  mise exec python@3.14.6 -- python tools/make_icons.py

Escribe `assets/pwa/*.svg` (fuente editable) y, en `assets/pwa/icons/`, los PNG
que `make_site.py` copia a `site/icons/`:

  icon-192.png            propósito "any": cuadrado redondeado, esquinas libres
  icon-512.png            idem, el que Chromium exige además del de 192
  icon-maskable-512.png   fondo a sangre y glifo al 72 % (zona segura de Android)
  apple-touch-icon.png    180 px, a sangre: iOS aplica su propia máscara

El glifo es la espada del favicon (⚔) dibujada como SVG: nada de emoji, que
sale distinto en cada plataforma. Paleta del juego: tinta #0d1014 y oro #e0b64a.
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PWA = os.path.join(ROOT, "assets", "pwa")
ICONS = os.path.join(PWA, "icons")

# (svg, lado en px)
SALIDAS = (
    ("icon.svg", 192, "icon-192.png"),
    ("icon.svg", 512, "icon-512.png"),
    ("icon-maskable.svg", 512, "icon-maskable-512.png"),
    ("apple-touch-icon.svg", 180, "apple-touch-icon.png"),
)

GLIFO = """
  <g transform="translate(256 256) scale({escala}) translate(-256 -256)">
    <polygon points="256,64 276,118 276,304 236,304 236,118"
             fill="url(#oro)" stroke="#6d5015" stroke-width="4" stroke-linejoin="round"/>
    <polygon points="256,86 256,304 236,304 236,118" fill="#fff6d8" opacity=".35"/>
    <rect x="146" y="300" width="220" height="30" rx="12"
          fill="url(#oro)" stroke="#6d5015" stroke-width="4"/>
    <circle cx="146" cy="315" r="15" fill="url(#oro)" stroke="#6d5015" stroke-width="3"/>
    <circle cx="366" cy="315" r="15" fill="url(#oro)" stroke="#6d5015" stroke-width="3"/>
    <rect x="236" y="330" width="40" height="86" rx="10"
          fill="#4a3520" stroke="#6d5015" stroke-width="4"/>
    <g stroke="#c79a2f" stroke-width="5" opacity=".8">
      <line x1="240" y1="348" x2="272" y2="356"/>
      <line x1="240" y1="370" x2="272" y2="378"/>
      <line x1="240" y1="392" x2="272" y2="400"/>
    </g>
    <circle cx="256" cy="432" r="24" fill="url(#oro)" stroke="#6d5015" stroke-width="4"/>
  </g>"""

DEFS = """    <radialGradient id="fondo" cx="50%" cy="32%" r="78%">
      <stop offset="0%" stop-color="#1d2b3a"/>
      <stop offset="58%" stop-color="#121a23"/>
      <stop offset="100%" stop-color="#0a0e13"/>
    </radialGradient>
    <linearGradient id="oro" x1="0" y1="0" x2="0.35" y2="1">
      <stop offset="0%" stop-color="#f8eecb"/>
      <stop offset="45%" stop-color="#e0b64a"/>
      <stop offset="100%" stop-color="#a97f22"/>
    </linearGradient>"""


def svg(radio: int, escala: float) -> str:
    """radio 0 = fondo a sangre (maskable/iOS); >0 = cuadrado redondeado."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <defs>
{DEFS}
  </defs>
  <rect x="0" y="0" width="512" height="512" rx="{radio}" ry="{radio}" fill="url(#fondo)"/>
  <circle cx="256" cy="256" r="{int(196 * escala)}" fill="none"
          stroke="#e0b64a" stroke-width="6" opacity=".38"/>
  <circle cx="256" cy="256" r="{int(216 * escala)}" fill="none"
          stroke="#e0b64a" stroke-width="2" opacity=".16"/>
{GLIFO.format(escala=escala)}
</svg>
"""


SVGS = {
    # pantalla de inicio: el sistema recorta; el glifo va algo más pequeño
    "icon.svg": svg(112, 0.92),
    # maskable: Android recorta un círculo del 80 % -> glifo al 72 %
    "icon-maskable.svg": svg(0, 0.72),
    # iOS redondea por su cuenta y no admite transparencia: a sangre
    "apple-touch-icon.svg": svg(0, 0.86),
}


def main():
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        sys.exit("rsvg-convert no está instalado (brew install librsvg)")
    os.makedirs(ICONS, exist_ok=True)
    for nombre, texto in SVGS.items():
        open(os.path.join(PWA, nombre), "w", encoding="utf-8").write(texto)
    for svg_name, lado, destino in SALIDAS:
        subprocess.run([rsvg, "-w", str(lado), "-h", str(lado),
                        os.path.join(PWA, svg_name), "-o", os.path.join(ICONS, destino)],
                       check=True)
        print("escrito assets/pwa/icons/%s (%d px)" % (destino, lado))


if __name__ == "__main__":
    main()

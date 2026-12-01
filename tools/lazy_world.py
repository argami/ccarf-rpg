#!/usr/bin/env python3
"""Carga diferida del mundo: la creación de personaje no construye el terreno.

Mueve el bloque de geometría del mundo (terreno, caminos, flora, montañas) a
una función que se ejecuta al entrar al reino, no al abrir la página. Las
funciones puras (h, cauce, ZONES) se quedan disponibles desde el principio
porque las necesita la previsualización del avatar.
"""

START = "const geo = new THREE.PlaneGeometry(SIZE, SIZE, SEG, SEG);"
END = "const ringGeo = new THREE.TorusGeometry(1.05,.06,8,26);"

WRAPPER_HEAD = """
// ---------------- mundo (se construye al entrar) ----------------
let mundoListo = false;
"""


def apply(html: str) -> str:
    out = html

    i = out.index(START)
    j = out.index(END)
    block = out[i:j]

    # h(), cauce() y RIVER_PTS se quedan globales: los necesita la previsualización
    try:
        r0 = block.index("// ================= río")
        r1 = block.index("const cSand")
        puro = block[r0:r1]
        block = block[:r0] + block[r1:]
    except ValueError:
        puro = ""
    # las funciones de bioma también se necesitan fuera (HUD de zona)
    try:
        z0 = block.index("const ZONE_COL")
        z1 = block.index("const p = geo.attributes.position")
        puro += block[z0:z1]
        block = block[:z0] + block[z1:]
    except ValueError:
        pass

    header = WRAPPER_HEAD + puro + "function construirMundo(){\n"
    out = out[:i] + header + block + "\n}\n" + out[j:]

    # la fauna de las zonas espera a que exista el mundo
    out = out.replace("  if(!SHOT) gestionarZonas();", "  if(!SHOT && mundoListo) gestionarZonas();", 1)

    # construir el mundo justo al entrar, antes de colocar al jugador
    out = out.replace("""  jugando = true;
  document.body.classList.remove('enchg');""",
                      """  if(!mundoListo){ construirMundo(); mundoListo = true; }
  jugando = true;
  document.body.classList.remove('enchg');""", 1)

    return out

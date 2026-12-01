#!/usr/bin/env python3
"""Lazy loading of the world: character creation does not build the terrain.

Moves the world geometry block (terrain, paths, flora, mountains) into a
function that runs on entering the kingdom, not when the page opens. The pure
functions (h, cauce, ZONES) stay available from the start because the avatar
preview needs them.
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

    # h(), cauce() and RIVER_PTS stay global: the preview needs them
    try:
        r0 = block.index("// ================= río")
        r1 = block.index("const cSand")
        puro = block[r0:r1]
        block = block[:r0] + block[r1:]
    except ValueError:
        puro = ""
    # the biome functions are also needed outside (zone HUD)
    try:
        z0 = block.index("const ZONE_COL")
        z1 = block.index("const p = geo.attributes.position")
        puro += block[z0:z1]
        block = block[:z0] + block[z1:]
    except ValueError:
        pass

    header = WRAPPER_HEAD + puro + "function construirMundo(){\n"
    out = out[:i] + header + block + "\n}\n" + out[j:]

    # zone wildlife waits for the world to exist
    out = out.replace("  if(!SHOT) gestionarZonas();", "  if(!SHOT && mundoListo) gestionarZonas();", 1)

    # build the world right on entry, before placing the player
    out = out.replace("""  jugando = true;
  document.body.classList.remove('enchg');""",
                      """  if(!mundoListo){ construirMundo(); mundoListo = true; }
  jugando = true;
  document.body.classList.remove('enchg');""", 1)

    return out

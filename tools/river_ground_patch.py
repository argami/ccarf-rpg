
# ---------------- el río sigue al suelo ----------------
# Antes: agua plana 3,9 m sobre un cauce de 6,2 m (flotaba) y el cauce no se podía
# cruzar. Ahora: vaguada de 2,2 m, el agua se apoya en el terreno, se puede vadear,
# ni un árbol dentro y el puente cruza de orilla a orilla.

REPL = [
    # cauce: fondo llano de 6 m y orillas suaves
    ("  if(d < 8) return 6.2;\n  const t = (d - 8) / 20;\n  return 6.2 * (1 - t*t*(3-2*t));",
     "  if(d < 6) return 2.2;\n  const t = (d - 6) / 18;\n  return 2.2 * (1 - t*t*(3-2*t));"),
    # la lámina de agua se apoya en el terreno
    ("  const nivel = h(x, z) + 3.9;          // dentro del cauce excavado",
     "  const nivel = h(x, z) + .45;          // apoyada en el terreno, no flotando"),
    ("  const N = 160, ANCHO = 11;", "  const N = 160, ANCHO = 12;"),
    # ni un árbol, cactus ni roca dentro del agua: solo a los lados
    ("if(!zn || zn.biome!=='pradera' || cercaPosada(x,z)) continue;",
     "if(!zn || zn.biome!=='pradera' || cercaPosada(x,z) || distRio(x,z) < 9) continue;"),
    ("if(!zn || zn.biome!=='desierto' || cercaPosada(x,z)) continue;",
     "if(!zn || zn.biome!=='desierto' || cercaPosada(x,z) || distRio(x,z) < 9) continue;"),
    ("if(!zn || zn.biome!=='nieve' || cercaPosada(x,z)) continue;",
     "if(!zn || zn.biome!=='nieve' || cercaPosada(x,z) || distRio(x,z) < 9) continue;"),
    ("if(!zn || zn.biome!=='bosque' || cercaPosada(x,z)) continue;",
     "if(!zn || zn.biome!=='bosque' || cercaPosada(x,z) || distRio(x,z) < 9) continue;"),
    ("if(!zn || zn.biome!=='sabana' || cercaPosada(x,z)) continue;",
     "if(!zn || zn.biome!=='sabana' || cercaPosada(x,z) || distRio(x,z) < 9) continue;"),
    ("const rocks = inst(rockG, '#a8a190', 260);\nfor(let i=0;i<260;i++){\n"
     "  const x=(rnd3()-.5)*1900, z=(rnd3()-.5)*1900;\n  const zn = zoneAt(x,z);",
     "const rocks = inst(rockG, '#a8a190', 260);\nfor(let i=0;i<260;i++){\n"
     "  let x, z;\n  do { x=(rnd3()-.5)*1900; z=(rnd3()-.5)*1900; } while(distRio(x,z) < 9);\n"
     "  const zn = zoneAt(x,z);"),
]

def apply(out):
    for old, new in REPL:
        n = out.count(old)
        if n != 1:
            raise ValueError("ancla ambigua (%d): %r" % (n, old[:60]))
        out = out.replace(old, new)
    return out

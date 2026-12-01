
# ---------------- the river follows the ground ----------------
# Before: water flat 3.9 m above a 6.2 m channel (it floated) and the channel could
# not be crossed. Now: a 2.2 m hollow, the water rests on the terrain, it can be forded,
# not a single tree inside and the bridge crosses from bank to bank.

REPL = [
    # channel: flat 6 m bed and gentle banks
    ("  if(d < 8) return 6.2;\n  const t = (d - 8) / 20;\n  return 6.2 * (1 - t*t*(3-2*t));",
     "  if(d < 6) return 2.2;\n  const t = (d - 6) / 18;\n  return 2.2 * (1 - t*t*(3-2*t));"),
    # the sheet of water rests on the terrain
    ("  const nivel = h(x, z) + 3.9;          // dentro del cauce excavado",
     "  const nivel = h(x, z) + .45;          // apoyada en el terreno, no flotando"),
    ("  const N = 160, ANCHO = 11;", "  const N = 160, ANCHO = 12;"),
    # no tree, cactus or rock inside the water: only on the sides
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

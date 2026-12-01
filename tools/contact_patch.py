"""No automatic ambush: the creature stands in front of you, it does not start the duel.

Before, as soon as an aggressive creature got within attack range it opened the
duel on its own. With a beast glued to you there was no time to click: the
screen filled with combat before you could select anything.
Now it chases, stops in front of you and waits. The player starts the fight
with a click (or with E over the selected creature).
"""

OLD = """    } else {
      m.aggro = false; m.cool = 16;
      toast2(m.name + ' te ha visto');
      empezarDuelo('mob', m);
    }"""

NEW = """    } else {
      // se planta delante y espera: el combate lo empieza el jugador con un clic
      setAct(m, 'Idle');
      m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz) + Math.PI, dt, 4);
      if(!m.aviso){ m.aviso = true; toast2(m.name + ' te ha visto'); }
    }"""


def apply(out):
    assert OLD in out, "bloque de emboscada no encontrado"
    out = out.replace(OLD, NEW)
    # the help bar said "E talk": E is for fighting
    out = out.replace("<b>E</b> hablar", "<b>E</b> hablar")   # fighting is already automatic

    # the player walks on the bridge deck, not below or through it
    out = out.replace("me.root.position.set(me.pos.x, h(me.pos.x, me.pos.z), me.pos.z);",
                      "me.root.position.set(me.pos.x, suelo(me.pos.x, me.pos.z), me.pos.z);")
    out = out.replace("const groundY = h(me.pos.x, me.pos.z);",
                      "const groundY = suelo(me.pos.x, me.pos.z);")
    # this is what actually places the player every frame
    out = out.replace("pl.root.position.set(pl.pos.x, h(pl.pos.x, pl.pos.z), pl.pos.z);",
                      "pl.root.position.set(pl.pos.x, suelo(pl.pos.x, pl.pos.z), pl.pos.z);")

    # neither trees nor rocks block the bridge corridor (their colliders are
    # created after the bridge, as each zone loads)
    out = out.replace("""      const c = l[k], dx = x-c.x, dz = z-c.z, rr = c.r + PR_R;
      if(dx*dx + dz*dz < rr*rr) return true;""",
"""      const c = l[k], dx = x-c.x, dz = z-c.z, rr = c.r + PR_R;
      if(corredorPuente(c.x, c.z, 0.8)) continue;
      if(dx*dx + dz*dz < rr*rr) return true;""")
    # the stream water follows its own height; only what you walk on changes
    assert "suelo(me.pos.x, me.pos.z)" in out, "no se pudo enganchar el suelo del puente"
    try:
        out = out.replace("window.__dbg.mundo = {", "window.__dbg.mundo = { suelo, get puente(){ return { ...PUENTE }; },", 1)
    except Exception:
        pass
    return out

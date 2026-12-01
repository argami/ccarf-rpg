"""Sin emboscada automatica: la criatura se te planta delante, no te abre el duelo.

Antes, en cuanto una criatura agresiva llegaba a distancia de ataque abria el
duelo por su cuenta. Con un bicho pegado no daba tiempo a hacer clic: la
pantalla se llenaba del combate antes de poder seleccionar nada.
Ahora persigue, se para delante de ti y espera. El combate lo empieza el
jugador con un clic (o con E sobre la criatura seleccionada).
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
    # la barra de ayuda decia "E hablar": la E es para pelear
    out = out.replace("<b>E</b> hablar", "<b>E</b> hablar")   # la pelea ya es automatica

    # el jugador camina sobre el tablero del puente, no por debajo ni a traves
    out = out.replace("me.root.position.set(me.pos.x, h(me.pos.x, me.pos.z), me.pos.z);",
                      "me.root.position.set(me.pos.x, suelo(me.pos.x, me.pos.z), me.pos.z);")
    out = out.replace("const groundY = h(me.pos.x, me.pos.z);",
                      "const groundY = suelo(me.pos.x, me.pos.z);")
    # esto es lo que de verdad coloca al jugador cada fotograma
    out = out.replace("pl.root.position.set(pl.pos.x, h(pl.pos.x, pl.pos.z), pl.pos.z);",
                      "pl.root.position.set(pl.pos.x, suelo(pl.pos.x, pl.pos.z), pl.pos.z);")

    # ni arboles ni rocas frenan en el corredor del puente (sus colliders se
    # crean despues que el puente, al cargar cada zona)
    out = out.replace("""      const c = l[k], dx = x-c.x, dz = z-c.z, rr = c.r + PR_R;
      if(dx*dx + dz*dz < rr*rr) return true;""",
"""      const c = l[k], dx = x-c.x, dz = z-c.z, rr = c.r + PR_R;
      if(corredorPuente(c.x, c.z, 0.8)) continue;
      if(dx*dx + dz*dz < rr*rr) return true;""")
    # el agua del cauce sigue a su altura; solo cambia por donde se pisa
    assert "suelo(me.pos.x, me.pos.z)" in out, "no se pudo enganchar el suelo del puente"
    try:
        out = out.replace("window.__dbg.mundo = {", "window.__dbg.mundo = { suelo, get puente(){ return { ...PUENTE }; },", 1)
    except Exception:
        pass
    return out

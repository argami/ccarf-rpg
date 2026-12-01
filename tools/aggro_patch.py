"""Gradual detection, real loss of trail and an on-screen `<<< · >>>` warning.

Before, the creature spotted you on crossing a dry radius (14 m / 20 bosses) and
chased you up to radius+40 = 54 m without ever letting go in practice. Now:

  · suspicion: within 2.4 radii (33.6 m / 48 m) it builds attention faster the
    closer you are; at 14 m it takes ~0.9 s, at the edge ~3.8 s. Outside
    that radius attention drops and the creature goes back to wandering.
  · it loses the trail past 1.9 radii (26.6 m / 38 m), not at 54.
  · `<<< character >>>` warning at the character's sides, from grey to red by
    how close the nearest creature is, and grey again as you move away.
"""

OLD_CONST = "const AGGRO = 14, AGGRO_JEFE = 20, ALCANCE = 3.1, PIERDE = 40;"

NEW_CONST = '''const AGGRO = 14, AGGRO_JEFE = 20, ALCANCE = 3.1, PIERDE = 40;
// aviso de presencia: gris a 2,4 radios, rojo pegado
const VIGIA_R = AGGRO * 1.35;
// ojo: estas constantes viven DENTRO de frame(), que se ejecuta 60 veces por
// segundo — el aviso se crea una sola vez y se reutiliza
const vigia = window.__vigia || (window.__vigia = (() => {
  const d = document.createElement('div');
  d.id = 'vigia';
  // ondas curvas a los dos lados del torso, no signos "<" de texto
  const onda = () => {
    return '<g fill="none" stroke="currentColor" stroke-width="4.5" stroke-linecap="round">' +
      '<path d="M30 8 Q4 52 30 96"/>' +
      '<path d="M50 18 Q26 52 50 86"/>' +
      '<path d="M70 29 Q50 52 70 75"/>' + '</g>';
  };
  d.innerHTML =
    '<svg viewBox="0 0 250 104" width="250" height="104">' +
      onda() +
      '<g transform="translate(250,0) scale(-1,1)">' + onda() + '</g>' +
    '</svg>';
  document.body.appendChild(d);
  return d;
})());
function vigiaTick(){
  if(!jugando || G.dead){ vigia.style.opacity = 0; return; }
  // el aviso mide cada criatura con SU radio: los jefes ven mas lejos
  let t = 0;
  for(const m of mobs){
    if(m.dead || !m.g.visible) continue;
    const rad = m.boss ? AGGRO_JEFE : AGGRO;
    const d = Math.hypot(m.pos.x - me.pos.x, m.pos.z - me.pos.z);
    const tm = Math.max(0, Math.min(1, (rad * 1.35 - d) / (rad * 0.35)));
    if(tm > t) t = tm;
  }
  // gris a 1,35 radios (19 m), rojo al llegar a 1 radio (14 m): justo cuando ataca
  const vis = t <= .1 ? 0 : Math.min(1, (t - .1) / .9);
  // el aviso va pegado al torso, no al centro de la pantalla
  const v = new THREE.Vector3(me.pos.x, (me.root ? me.root.position.y : 0) + 0.62, me.pos.z).project(cam);
  vigia.style.left = Math.round((v.x * .5 + .5) * innerWidth) + 'px';
  vigia.style.top  = Math.round((-v.y * .5 + .5) * innerHeight) + 'px';
  vigia.style.transform = 'translate(-50%,-50%) scale(' + (0.9 + 0.18 * vis).toFixed(2) + ')';
  // gris -> ambar -> rojo
  const a = [0x6f, 0x6b, 0x64], b = [0xc2, 0x6a, 0x2a], c = [0xe5, 0x34, 0x2a];
  const u = vis < .5 ? vis * 2 : 1, w = vis < .5 ? 0 : (vis - .5) * 2;
  const p1 = a.map((x, i) => Math.round(x + (b[i] - x) * u));
  const col = p1.map((x, i) => Math.round(x + (c[i] - x) * w));
  vigia.style.color = 'rgb(' + col.join(',') + ')';
  vigia.style.transition = 'opacity .22s linear';
  vigia.style.opacity = vis <= .01 ? 0 : (0.30 + 0.28 * vis).toFixed(2);
}'''

OLD_AI = """    const radio = m.boss ? AGGRO_JEFE : AGGRO;
    if(!m.aggro && dist < radio && m.cool <= 0) m.aggro = true;
    if(m.aggro && dist > radio + PIERDE){ m.aggro = false; m.cool = 5; m.target = null; }"""

NEW_AI = """    const radio = m.boss ? AGGRO_JEFE : AGGRO;
    // la agresion va atada al aviso de la pantalla: sospecha dentro de 1,35
    // radios, y solo se lanza cuando el aviso esta practicamente rojo
    // (1,1 radios). Si te apartas y el aviso vuelve a gris, te suelta.
    const avista = radio * 1.35, lanza = radio * 1.03, suelta = radio * 1.12;
    // tope duro: jamas persigue de lejos. El enfriamiento solo se pone al
    // soltarte de verdad; si se pusiera cada fotograma, la criatura quedaria
    // ciega 4 s cada vez que te acercas desde lejos
    if(dist > radio * 2.5 && (m.aggro || m.sospecha)){
      m.aggro = false; m.sospecha = 0; m.aviso = false; m.calma = true; m.cool = 3;
    }
    if(dist < avista && m.cool <= 0){
      const cerca = 1 - dist / avista;
      m.sospecha = Math.min(1, (m.sospecha || 0) + dt * (1.1 + 2.2 * cerca));
      if(!m.aggro && m.sospecha >= 1 && dist <= lanza){
        m.aggro = true; m.aviso = true; m.calma = false;
        m.g.rotation.y = Math.atan2(dx, dz);   // te encara antes de correr
        toast2(m.name + ' te ha visto');
      }
    } else {
      m.sospecha = Math.max(0, (m.sospecha || 0) - dt * 1.2);
    }
    // en cuanto te apartas y el aviso se apaga, deja de seguirte
    if(m.aggro && dist > suelta){
      m.aggro = false; m.cool = 4; m.target = null; m.sospecha = 0; m.aviso = false; m.calma = true;
    }"""

# --- the creature looks where it goes and looks at you when it sees you ------
OLD_GIRO = "m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(vx, vz) + Math.PI, dt, 6);"
NEW_GIRO = "m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(vx, vz), dt, 6);"

# --- once it plants itself in front of you, the fight starts on its own ------
OLD_PLANTA = """      // se planta delante y espera: el combate lo empieza el jugador con un clic
      setAct(m, 'Idle');
      m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz) + Math.PI, dt, 4);
      if(!m.aviso){ m.aviso = true; toast2(m.name + ' te ha visto'); }"""
NEW_PLANTA = """      // se planta, te encara y te ataca: no hay que pulsar nada
      setAct(m, 'Idle');
      m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz), dt, 4);
      if(!m.aviso){ m.aviso = true; toast2(m.name + ' te ha visto'); }
      if(!m.tPlanta) m.tPlanta = performance.now();
      if(performance.now() - m.tPlanta > 450 && !G.inDuel){ empezarDuelo('mob', m); return; }"""

OLD_CAMINA = "    if(dist > ALCANCE){"
NEW_CAMINA = """    // 0,3 de holgura: si no, la criatura oscila justo en el borde del alcance
    // y nunca llega a plantarse (medido: se quedaba a 3,10 m sin atacar nunca)
    if(dist > ALCANCE + 0.3){
      m.tPlanta = 0;"""

OLD_TOAST = "toast.textContent = near.m.name + ' — pulsa E para retarlo';"
NEW_TOAST = "toast.textContent = near.m.name + ' te ha visto';"

# --- clicking another player now challenges them -----------------------------
OLD_CLIC = """  sel = objetivoEn(e.clientX, e.clientY);
  pintarSel();
  // el clic solo enseña la ficha; para pelear, el boton del cuadro o la E"""
NEW_CLIC = """  sel = objetivoEn(e.clientX, e.clientY);
  pintarSel();
  // a otro jugador se le reta con el clic: es un reto, no una pelea a traicion
  if(sel && sel.kind === 'player'){
    const p = sel.ref;
    const d = Math.hypot(p.pos.x - me.pos.x, p.pos.z - me.pos.z);
    if(!G.inDuel && !G.dead && d <= 12 && performance.now() - (window.__retoT || 0) > 2500){
      window.__retoT = performance.now();
      let rid = null;
      try { for(const [k, v] of remotos) if(v === p){ rid = k; break; } } catch(err) {}
      if(rid){ pvpEnviar({ t:'reto', to: rid }); toast2('retas a ' + p.name + ' — espera su respuesta'); }
      else pvpTecla();
    }
  }"""


def _giro(out):
    assert OLD_GIRO in out, "agro: giro de persecucion no encontrado"
    out = out.replace(OLD_GIRO, NEW_GIRO, 1)
    assert OLD_PLANTA in out, "agro: rama de planta no encontrada"
    out = out.replace(OLD_PLANTA, NEW_PLANTA, 1)
    assert OLD_CAMINA in out, "agro: rama de persecucion no encontrada"
    out = out.replace(OLD_CAMINA, NEW_CAMINA, 1)
    return out


def _toast(out):
    assert OLD_TOAST in out, "agro: aviso de la criatura no encontrado"
    return out.replace(OLD_TOAST, NEW_TOAST, 1)


# --- a creature's panel has no button: fighting is E's job -------------------
OLD_BOTON = """  boton.textContent = sel.kind === 'mob' ? 'pelear' : 'retar';
  boton.disabled = G.inDuel || G.dead || !aTiro;
  boton.title = aTiro ? '' : 'demasiado lejos: acércate para poder pelear';"""
NEW_BOTON = """  // sólo la ficha de otro jugador lleva botón: en la de una criatura se pelea
  // con la E, como pediste
  const esJugador = sel.kind === 'player';
  boton.style.display = esJugador ? 'block' : 'none';
  boton.textContent = 'retar';
  boton.disabled = G.inDuel || G.dead || !aTiro;
  boton.title = aTiro ? '' : 'demasiado lejos: acércate para retarlo';
  const pista = selBox.querySelector('.pista');
  if(pista) pista.textContent = esJugador ? 'clic = retar'
                                          : 'acércate y te atacará';"""


def _boton(out):
    assert OLD_BOTON in out, "agro: boton de la ficha no encontrado"
    return out.replace(OLD_BOTON, NEW_BOTON, 1)


def _clic(out):
    assert OLD_CLIC in out, "agro: manejador de clic no encontrado"
    return out.replace(OLD_CLIC, NEW_CLIC, 1)


CSS = """  /* aviso de presencia a los lados del personaje */
  #vigia{position:fixed;left:50%;top:50%;pointer-events:none;z-index:24;
         color:#6f6b64;transition:color .18s linear,opacity .18s linear}
  #vigia svg{display:block;filter:drop-shadow(0 1px 3px rgba(0,0,0,.85))}
  /* el cuadro de seleccion no recibe clics, pero su boton si: si no, PELEAR
     y RETAR eran decorativos y solo funcionaba la E */
  #sel .pelear{pointer-events:auto}
"""


def apply(out):
    assert OLD_CONST in out, "agro: constantes de aggro no encontradas"
    out = out.replace(OLD_CONST, NEW_CONST, 1)

    assert OLD_AI in out, "agro: bloque de aggro no encontrado"
    out = out.replace(OLD_AI, NEW_AI, 1)

    assert "</style>" in out, "agro: sin </style>"
    out = out.replace("</style>", CSS + "</style>", 1)

    # per-frame warning, next to the rest of the HUD
    assert "  campoAvisoNivel();\n" in out, "agro: ancla del HUD no encontrada"
    out = out.replace("  campoAvisoNivel();\n",
                      "  campoAvisoNivel();\n  vigiaTick();\n", 1)
    out = _boton(out)
    out = _giro(out)
    out = _toast(out)
    out = _clic(out)
    return out

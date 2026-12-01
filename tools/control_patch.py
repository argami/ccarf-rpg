"""Three control fixes: walking backwards without turning around, looking up,
and doubling the castle force field."""

def apply(out):

    # 1) walking backwards does NOT turn the body: it keeps facing forward
    viejo = "      me.heading = turnTo(me.heading, camYaw + Math.PI, dt, 6);"
    nuevo = "      me.heading = turnTo(me.heading, camYaw, dt, 6);   // de espaldas, mirando al frente"
    if viejo in out:
        out = out.replace(viejo, nuevo, 1)

    # 2) the camera can look up
    viejo = "camPitch  = Math.max(-0.06, Math.min(1.15, camPitch + (e.clientY - lastY) * 0.0042));"
    nuevo = "camPitch  = Math.max(-0.95, Math.min(1.15, camPitch + (e.clientY - lastY) * 0.0042));"
    if viejo in out:
        out = out.replace(viejo, nuevo, 1)

    # 3) the force field, doubled: 24 -> 48 m (the plaza already opens at level 5)
    for a, b in (
        ("const CASTILLO_R = 24;", "const CASTILLO_R = 78;"),
        ("ANILLO_R = 34, ANILLO_R0 = 29, ANILLO_R1 = 39", "ANILLO_R = 40, ANILLO_R0 = 35, ANILLO_R1 = 48"),
        ("h(CASTILLO.x, CASTILLO.z) + 15, CASTILLO.z));", "h(CASTILLO.x, CASTILLO.z) + 26, CASTILLO.z));"),
        ("new THREE.CylinderGeometry(CASTILLO_R, CASTILLO_R, 34, 72, 1, true)",
         "new THREE.CylinderGeometry(CASTILLO_R, CASTILLO_R, 54, 120, 1, true)"),
    ):
        if a in out:
            out = out.replace(a, b, 1)


    # 4) the guardians orbit: their position is set AFTER the creature AI
    out = out.replace("  campoMuro();\n  guardianesCirculan(dt);\n  if(G.inDuel) tickDuelo(dt);",
                      "  campoMuro();\n  if(G.inDuel) tickDuelo(dt);", 1)
    out = out.replace("  encuentrosTick(dt);\n",
                      "  guardianesCirculan(dt);   // after the AI: the field orbit rules\n  encuentrosTick(dt);\n", 1)
    out = out.replace("    if(!m.castillo || m.dead || m.aggro) continue;",
                      "    if(!m.castillo || m.dead || G.inDuel) continue;", 1)

    # 5) the orbit is driven by its own accumulator: field and guardians turn together
    out = out.replace("let campo = null, campoAro = null, campoAviso = 0, campoAng = 0;",
                      "let campo = null, campoAro = null, campoAviso = 0, campoAng = 0;\nlet orbitaAng = 0;", 1)
    out = out.replace("""function guardianesCirculan(dt){
  for(let i = 0; i < mobs.length; i++){
    const m = mobs[i];
    if(!m.castillo || m.dead || m.aggro) continue;
    const dir = 1;
    m.ang = campoAng + (m.a0 || 0);          // they turn with the field, not on their own""",
"""function guardianesCirculan(dt){
  if(!mobs.length) return;
  orbitaAng += dt * .06;                    // the same turn as the field
  if(campo){
    campo.rotation.y = orbitaAng;
    const rej = campo.userData.rejilla;
    if(rej) rej.rotation.y = orbitaAng;
  }
  for(let i = 0; i < mobs.length; i++){
    const m = mobs[i];
    if(!m.castillo || m.dead || m.aggro) continue;
    m.ang = orbitaAng + (m.a0 || 0);          // they turn WITH the field, not on their own""", 1)
    out = out.replace("    setAct(m, 'Walk');\n\n    const tx", "")
    out = out.replace("""    m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(tx, tz), dt, 2.2);
    setAct(m, 'Walk');""",
"""    m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(tx, tz), dt, 2.2);
    if(m.acts && m.acts.Walk && m.curAct !== 'Walk'){
      const prev = m.acts[m.curAct]; if(prev) prev.fadeOut(.2);
      m.acts.Walk.reset().fadeIn(.2).play(); m.curAct = 'Walk';
    }""", 1)

    out = out.replace("</style>", """
#campoAviso{position:fixed;left:50%;bottom:86px;transform:translate(-50%,10px);z-index:60;
  padding:.55em .95em;border-radius:10px;background:rgba(10,32,66,.82);color:#cfe4ff;
  border:1px solid rgba(120,180,255,.45);font-size:14px;letter-spacing:.02em;
  opacity:0;pointer-events:none;transition:opacity .25s ease,transform .25s ease}
#campoAviso.on{opacity:1;transform:translate(-50%,0)}
@media(max-width:720px){#campoAviso{bottom:74px;font-size:13px}}
</style>""", 1)

    # 5) the field warns you as you get close and clears up with the level
    out = out.replace("""    m.ang = campoAng + (m.a0 || 0);          // they turn with the field, not on their own""",
"""    if(m.a0 === undefined){ m.a0 = (window.__orbN = (window.__orbN || 0) + 1) * 2.094 - 2.094; }
    m.ang = campoAng + m.a0;                  // they turn with the field, not on their own""", 1)

    out = out.replace("""function campoLatido(t){
  if(!campo) return;
  const pulso = .10 + .03 * Math.sin(t * 1.7);""",
"""function campoLatido(t){
  if(!campo) return;
  // the higher the level, the more transparent: at 5 you can cross
  const nv = Math.min(1, Math.max(0, ((G.lvl || 1) - 1) / (CASTILLO_NIVEL - 1)));
  const pulso = (.60 - .50 * nv) + .03 * Math.sin(t * 1.7);""", 1)
    out = out.replace("if(rej) rej.material.opacity = .34 + .10 * Math.sin(t * 1.7 + .8);",
                      "if(rej) rej.material.opacity = (.44 - .36 * nv) + .06 * Math.sin(t * 1.7 + .8);", 1)
    out = out.replace("if(campoAro) campoAro.material.opacity = .45 + .18 * Math.sin(t * 1.7);",
                      "if(campoAro) campoAro.material.opacity = (.55 + .15 * Math.sin(t * 1.7)) * (.35 + .65 * nv);", 1)

    # warning when you get CLOSE (12 m from the field), not only on impact
    out = out.replace("""function campoMuro(){""",
"""let campoAvisoEl = null;
const CAMPO_AVISO_M = 14;      // it warns at 14 m from the field

function campoAvisoNivel(){
  if(!campoAvisoEl){
    campoAvisoEl = document.createElement('div');
    campoAvisoEl.id = 'campoAviso';
    campoAvisoEl.textContent = 'campo de fuerza: hace falta nivel ' + CASTILLO_NIVEL;
    document.body.appendChild(campoAvisoEl);
  }
  const d = Math.hypot(me.pos.x - CASTILLO.x, me.pos.z - CASTILLO.z);
  const cerca = !puedeEntrarCastillo() && d < CASTILLO_R + CAMPO_AVISO_M && d > CASTILLO_R - 2;
  campoAvisoEl.classList.toggle('on', cerca);   // it stays up as long as you do not move away
}

function campoMuro(){""", 1)
    out = out.replace("  guardianesCirculan(dt);   // after the AI: the field orbit rules",
                      "  campoAvisoNivel();\n  guardianesCirculan(dt);   // after the AI: the field orbit rules", 1)

    # 6) the guardians walk facing forward, not dragged backwards
    out = out.replace("""      setAct(m, 'Walk');
      return;
    }""",
"""      return;                                  // placed by guardianesCirculan
    }""", 1)
    out = out.replace("m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(tx, tz), dt, 2.2);",
                      "m.g.rotation.y = Math.atan2(tx, tz);   // facing where it walks\n"
                      "    if(m.mixer) m.mixer.update(dt);   // they do not go through the creature loop", 1)

    return out

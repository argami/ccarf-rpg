#!/usr/bin/env python3
"""The castle, sealed: a blue force field that lets nobody through until the
last level, and inside, the guardians — the biggest creatures in the game,
which live only there.
"""

BLOQUE = r"""
// ================== el castillo: campo de fuerza y guardianes ==================
const CASTILLO_R = 24;            // radio del campo (la muralla está en 18,7)
const CASTILLO_NIVEL = 5;         // el nivel máximo: aquí se acaba el juego
let campo = null, campoAro = null, campoAviso = 0, campoAng = 0;
let GUARDIANES_OK = false;

function texturaRejilla(){
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const x = c.getContext('2d');
  x.clearRect(0, 0, 256, 256);
  x.strokeStyle = 'rgba(38,88,168,.9)'; x.lineWidth = 1.6;
  for(let i = 0; i <= 256; i += 32){
    x.beginPath(); x.moveTo(i, 0); x.lineTo(i, 256); x.stroke();
    x.beginPath(); x.moveTo(0, i); x.lineTo(256, i); x.stroke();
  }
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(9, 3);
  return t;
}

function construirCampo(){
  const geo = new THREE.CylinderGeometry(CASTILLO_R, CASTILLO_R, 34, 72, 1, true);

  // cuerpo: un velo azul tenue
  const velo = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({
    color: '#0a2551', transparent: true, opacity: .52, side: THREE.DoubleSide,
    depthWrite: false }));
  velo.position.set(CASTILLO.x, h(CASTILLO.x, CASTILLO.z) + 15, CASTILLO.z);
  velo.renderOrder = 3;
  scene.add(velo);

  // rejilla: es lo que hace que se lea como un campo de fuerza
  const rejilla = new THREE.Mesh(geo.clone(), new THREE.MeshBasicMaterial({
    map: texturaRejilla(), transparent: true, opacity: .40, side: THREE.DoubleSide,
    depthWrite: false }));
  rejilla.position.copy(velo.position);
  rejilla.scale.setScalar(1.004);
  rejilla.renderOrder = 4;
  scene.add(rejilla);

  velo.userData.rejilla = rejilla;
  campo = velo;

  const aro = new THREE.Mesh(
    new THREE.RingGeometry(CASTILLO_R - .6, CASTILLO_R + .4, 96),
    new THREE.MeshBasicMaterial({ color: '#2f6bb5', transparent: true, opacity: .75,
      side: THREE.DoubleSide, depthWrite: false }));
  aro.rotation.x = -Math.PI / 2;
  aro.position.set(CASTILLO.x, h(CASTILLO.x, CASTILLO.z) + .12, CASTILLO.z);
  aro.renderOrder = 4;
  scene.add(aro);
  campoAro = aro;
}

function puedeEntrarCastillo(){ return G.lvl >= CASTILLO_NIVEL; }

/** el campo empuja hacia fuera mientras no tengas el nivel */
function campoMuro(){
  if(puedeEntrarCastillo() || !campo) return;
  const dx = me.pos.x - CASTILLO.x, dz = me.pos.z - CASTILLO.z;
  const d = Math.hypot(dx, dz);
  if(d >= CASTILLO_R || d < .001) return;
  me.pos.x = CASTILLO.x + dx / d * CASTILLO_R;
  me.pos.z = CASTILLO.z + dz / d * CASTILLO_R;
  const ahora = performance.now();
  if(ahora - campoAviso > 5000){
    campoAviso = ahora;
    toast2('el campo de fuerza cede al nivel ' + CASTILLO_NIVEL);
  }
}

function campoLatido(t){
  if(!campo) return;
  const pulso = .10 + .03 * Math.sin(t * 1.7);
  campo.material.opacity = pulso;
  const rej = campo.userData.rejilla;
  if(rej) rej.material.opacity = .34 + .10 * Math.sin(t * 1.7 + .8);
  if(campoAro) campoAro.material.opacity = .45 + .18 * Math.sin(t * 1.7);
  campo.rotation.y = t * .06;
  campoAng = t * .06;
  if(rej) rej.rotation.y = t * .06;
}

// --- los guardianes: dan vueltas al castillo por fuera, en un anillo que no pueden
// cruzar. Nadie entra ahí dentro: ni el jugador (campo) ni ellos (anillo fijo).
const ANILLO_R = 34, ANILLO_R0 = 29, ANILLO_R1 = 39;

function sectorAnillo(cx, cz, r0, r1, a0, a1, n){
  const pts = [];
  for(let i = 0; i <= n; i++){ const a = a0 + (a1 - a0) * i / n; pts.push([cx + Math.cos(a) * r1, cz + Math.sin(a) * r1]); }
  for(let i = n; i >= 0; i--){ const a = a0 + (a1 - a0) * i / n; pts.push([cx + Math.cos(a) * r0, cz + Math.sin(a) * r0]); }
  return pts;
}

const GUARDIANES = [
  { id:'Z9lddNpM1M', a0: 0,     h: 7.6 },
  { id:'TX8r9WBXpe', a0: 2.094, h: 8.2 },
  { id:'ceRHrn8HHE', a0: 4.189, h: 9.2 },
];

async function cargarGuardianes(){
  if(GUARDIANES_OK) return;
  GUARDIANES_OK = true;
  for(const g of GUARDIANES){
    const src = await cargarModelo(g.id);
    if(!src) continue;
    const am = g.a0;
    try {
      crearMob({
        id: g.id, boss: true, castillo: true, circula: true, sinLinea: true,
        dir: (Math.random() < .5 ? -1 : 1),
        x: CASTILLO.x + Math.cos(am) * ANILLO_R,
        z: CASTILLO.z + Math.sin(am) * ANILLO_R,
        h: g.h, zone: { id: 0 },
        poly: sectorAnillo(CASTILLO.x, CASTILLO.z, ANILLO_R0, ANILLO_R1, g.a0 - .9, g.a0 + .9, 16),
      });
      const m = mobs[mobs.length - 1];
      if(m){
        // crearMob no copia estas marcas: se ponen aquí o el bicho se pone a pasear
        m.circula = true; m.castillo = true; m.boss = true;
        m.ang = am; m.a0 = g.a0;
      }
    } catch(e) { console.warn('guardián', g.id, e); }
  }
}

/** dan vueltas alrededor del castillo, siempre en el anillo, nunca hacia dentro */
function guardianesCirculan(dt){
  for(let i = 0; i < mobs.length; i++){
    const m = mobs[i];
    if(!m.castillo || m.dead || m.aggro) continue;
    const dir = 1;
    m.ang = campoAng + (m.a0 || 0);          // giran con el campo, no por su cuenta
    const x = CASTILLO.x + Math.cos(m.ang) * ANILLO_R;
    const z = CASTILLO.z + Math.sin(m.ang) * ANILLO_R;
    m.pos.set(x, 0, z);
    m.g.position.set(x, h(x, z), z);
    const tx = -Math.sin(m.ang) * dir, tz = Math.cos(m.ang) * dir;
    m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(tx, tz), dt, 2.2);
    setAct(m, 'Walk');
  }
}

try { window.__dbg.castillo = {
  get lvl(){ return G.lvl; }, set lvl(v){ G.lvl = v; syncHUD(); },
  R: CASTILLO_R, nivel: CASTILLO_NIVEL,
  get campo(){ return campo; },
  guardianes(){ return mobs.filter(m => m.castillo).length; },
  cargar: cargarGuardianes,
  get estado(){ return { ok: GUARDIANES_OK, cargados: Object.keys(MON_GLTF) }; },
  dentro(){ return Math.hypot(me.pos.x - CASTILLO.x, me.pos.z - CASTILLO.z) < CASTILLO_R; }
}; } catch(e) {}
"""


def apply(out):
    # 1) a ring colour for the guardians (they have no domain)
    out = out.replace("const RINGCOL = {1:'#7fa85c',",
                      "const RINGCOL = {0:'#8fdcff', 1:'#7fa85c',", 1)

    # 2) the creature knows whether it belongs to the castle
    out = out.replace('boss:!!d.boss, zone:d.zone,',
                      'boss:!!d.boss, zone:d.zone, castillo:!!d.castillo,', 1)

    # 2b) the castle sits on the terrain: base down to the lowest point of its footprint
    viejo_y = "  const y0 = h(CASTILLO.x, CASTILLO.z) + .1;"
    nuevo_y = (
        "  // nada de castillos flotando: se baja hasta el punto más bajo de su huella\n"
        "  let yMin = h(CASTILLO.x, CASTILLO.z);\n"
        "  for(let i = 0; i < 32; i++){\n"
        "    const a = i / 32 * Math.PI * 2;\n"
        "    yMin = Math.min(yMin, h(CASTILLO.x + Math.cos(a) * 18.5, CASTILLO.z + Math.sin(a) * 18.5));\n"
        "  }\n"
        "  const y0 = yMin - .35;\n"
        "  const falda = new THREE.Mesh(new THREE.CylinderGeometry(18.45, 18.95, 10, 8), piedraOsc);\n"
        "  falda.position.y = -5.2; falda.receiveShadow = true; g.add(falda);")
    if viejo_y in out:
        out = out.replace(viejo_y, nuevo_y, 1)

    # 3) raise the field with the world
    out = out.replace("  construirCastillo();\n", "  construirCastillo();\n  construirCampo();\n", 1)

    # 4) the field pushes the player without the level
    out = out.replace("      me.speed = sp;\n", "      me.speed = sp;\n      campoMuro();          // el campo de fuerza del castillo\n", 1)

    # 5) heartbeat in the loop
    orbita = (
      "function wanderMob(m, dt){\n"
      "    if(m.circula){\n"
      "      // orbita solidaria con el campo de fuerza: mismo giro, mismo radio\n"
      "      m.ang = campoAng + (m.a0 || 0);\n"
      "      const x = CASTILLO.x + Math.cos(m.ang) * ANILLO_R;\n"
      "      const z = CASTILLO.z + Math.sin(m.ang) * ANILLO_R;\n"
      "      m.pos.set(x, 0, z);\n"
      "      m.g.position.set(x, h(x, z), z);\n"
      "      m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(-Math.sin(m.ang), Math.cos(m.ang)), dt, 2.2);\n"
      "      setAct(m, 'Walk');\n"
      "      return;\n"
      "    }")
    if "function wanderMob(m, dt){" in out:
        out = out.replace("function wanderMob(m, dt){", orbita, 1)
    out = out.replace("  campoMuro();\n  if(G.inDuel) tickDuelo(dt);",
                      "  campoMuro();\n  guardianesCirculan(dt);\n  if(G.inDuel) tickDuelo(dt);", 1)
    out = out.replace("  if(G.inDuel) tickDuelo(dt);",
                      "  campoLatido(clock.elapsedTime);\n  campoMuro();\n  if(G.inDuel) tickDuelo(dt);", 1)

    # 6) the guardians show up when the world is ready
    out = out.replace("  if(!SHOT && mundoListo) gestionarZonas();",
                      "  if(!SHOT && mundoListo) gestionarZonas();\n  if(jugando && mundoListo && !GUARDIANES_OK) cargarGuardianes();", 1)

    # 7) the inside of the castle is no refuge: that is where the fighting happens
    viejo = ("const enCiudad = (x, z) =>\n"
             "  INNS.some(p => Math.hypot(p.x-x, p.z-z) < TOWN_R) ||\n"
             "  Math.hypot(x, z) < PLAZA_R + 10;      // la plaza también es refugio")
    nuevo = ("const enCiudad = (x, z) => {\n"
             "  if(INNS.some(p => Math.hypot(p.x-x, p.z-z) < TOWN_R)) return true;\n"
             "  const d0 = Math.hypot(x, z);\n"
             "  return d0 < PLAZA_R + 10 && d0 > CASTILLO_R;   // la plaza es refugio, el castillo no\n"
             "};")
    if viejo in out:
        out = out.replace(viejo, nuevo, 1)

    # 8) the support block
    ancla = "// ---------------- vida: se recupera con el tiempo"
    assert ancla in out, "ancla del bloque de vida"
    out = out.replace(ancla, BLOQUE.strip() + "\n\n" + ancla, 1)
    return out


def post_patch(out):
    return out

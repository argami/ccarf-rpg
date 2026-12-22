#!/usr/bin/env python3
"""The first minute: a creature you cannot miss, an objective, and the price of failing ([P1#24]).

The funnel data says the game is lost before it starts: 202 of 206 saves stay at
level 1, and the reason is visible in the code — a new player spawns *inside* a
refuge town (TOWN_R = 30 around the inn, where nothing may attack) and the only
way to meet a creature was a random encounter that needs 120-200 m walked **and**
a 45 % coin. Measured with tools/probe.py on the previous build: three sessions
walking 60 s and ~230 m straight out of the inn, zero creatures (`primera_criatura`
= -1 in all three session events).

What this patch adds, in the order the player lives it:

  * a guided first creature (`FM.guia`), placed just outside the refuge, in front
    of a walking player, a one-question small one, re-placed while nobody has
    fought yet, with a golden ring on the ground so it is obvious which one it
    is. It walks slowly towards the player and chases at 4.6 m/s: a walk is
    3.8 m/s and wild creatures chase at 2.4, so "walk normally into the world"
    would otherwise outrun every creature in the game;
  * an objective on the HUD (`#fmObj`) that stays until the first creature is
    beaten: "leave the inn and look for your first creature", then
    "beat your first creature · 24 m";
  * the first fight explained step by step (`#fmDuelo` inside the duel card):
    what wins, what a miss costs, that escaping is always allowed;
  * the price of failing written where it is read (`#death`): you lose half your
    life and wake at the inn; you keep experience, claudes and your code.

Not touched here: damage numbers (DMG) belong to [P1#25]. Starting HP is 100 and
a creature miss costs 10, so two misses leave 80: the first minute cannot kill a
fresh player, which this card only has to keep true (verified in a real probe:
Yeti, two misses, 100 -> 90 -> 80, alive).

Anchors are exact strings of the built page; the build fails loud (`ancla`) when
one moves.
"""

CSS = r"""  /* ---------- the first minute (P1#24) ---------- */
  #fmObj{position:fixed;left:14px;top:120px;z-index:24;max-width:238px;
         padding:7px 10px 8px;border-radius:9px;display:none;
         background:rgba(14,12,10,.84);border:1px solid rgba(212,172,86,.45);
         color:#e8dcc0;font-size:10.5px;line-height:1.45;letter-spacing:.02em;
         pointer-events:none;box-shadow:0 2px 10px rgba(0,0,0,.45)}
  #fmObj.on{display:block}
  #fmObj b{display:block;font-size:8.5px;letter-spacing:.22em;color:#e2b95e;
           text-transform:uppercase;margin-bottom:3px}
  #fmObj .o{display:none}
  #fmObj.uno #fmO1{display:inline}
  #fmObj.dos #fmO2{display:inline}
  #fmObj i{font-style:normal;color:#f6e2ac;font-variant-numeric:tabular-nums}
  #fmObj u{text-decoration:none;color:#c2b597}
  body:has(#duel.on) #fmObj,
  body:has(#death.on) #fmObj,
  body:has(#keys.on) #fmObj{display:none}
  #fmDuelo{display:none;margin:0 0 9px;padding:8px 10px 9px;border-radius:8px;
           background:rgba(200,162,74,.10);border:1px solid rgba(212,172,86,.42);
           color:#e8dcc0;font-size:10px;line-height:1.5;text-align:left}
  #fmDuelo.on{display:block}
  #fmDuelo b{display:block;font-size:8.5px;letter-spacing:.2em;color:#e2b95e;
             text-transform:uppercase;margin-bottom:4px}
  #fmDuelo ul{margin:0;padding-left:14px}
  #fmDuelo li{margin:1px 0}
  #deathLose{margin-top:9px;font-size:10px;line-height:1.5;color:#e7d9bb;
             max-width:340px;letter-spacing:.02em}
  #deathLose span{display:block}
  #deathLose b{color:#f2c98a;font-weight:400}
</style>"""

HTML_OBJ = r"""
<div id="fmObj">
  <b>objetivo</b>
  <span class="o" id="fmO1">sal de la posada y busca tu primera criatura</span>
  <span class="o" id="fmO2">vence a tu primera criatura · <i id="fmDist">0</i> <u>m</u></span>
</div>"""

HTML_DUELO = r"""    <div id="fmDuelo">
      <b>tu primer combate</b>
      <ul>
        <li>Lee la pregunta y elige la respuesta que creas correcta.</li>
        <li>Acertar la mitad o más de las preguntas vence a la criatura.</li>
        <li>Cada fallo te cuesta vida; si el tiempo llega a cero cuenta como fallo.</li>
        <li>Puedes salir del combate con el botón escapar: cuesta 10 de experiencia, nunca un nivel.</li>
        <li>Si te quedas sin vida despiertas en la posada con la mitad de la vida: no pierdes experiencia, ni claudes, ni tu código.</li>
      </ul>
    </div>
"""

VIEJO_MUERTE = ('<div id="death"><div>TE HAN VENCIDO</div>'
                '<div id="deathSub" style="font-size:10px;opacity:.7">despertando en la posada…</div></div>')

NUEVO_MUERTE = r"""<div id="death"><div>TE HAN VENCIDO</div>
  <div id="deathSub" style="font-size:10px;opacity:.7">despertando en la posada…</div>
  <div id="deathLose">
    <span>Pierdes la mitad de la vida y despiertas en la posada.</span>
    <span><b>Conservas la experiencia, los claudes y tu código.</b></span>
  </div>
</div>"""

ANCLA_JS = "// ---------------- travelling state"

JS = r"""
// ================= the first minute (P1#24) =================
// The funnel is lost before the first creature: a new player wakes inside a
// refuge town (nothing may attack within TOWN_R of an inn) and the encounter
// system needs 120-200 m walked plus a 45 % coin before anything shows up.
// Measured: three probe sessions walked 60 s out of the inn and met nobody.
// Here the first creature is not a lottery: it waits just outside the refuge,
// marked on the ground, and the HUD keeps asking for it until it falls.
const FM_KEY = 'ccarf_fm_v1';
const FM = (window.__fm = window.__fm || {
  t0: 0,          // performance.now() when the player entered the kingdom
  creada: -1,     // ms from t0 to the guided creature existing in the world
  duelo: -1,      // ms from t0 to the first creature fight opening
  guia: null,     // the guided creature
  anillo: null,   // its mark on the ground
  ultimo: 0,      // last placement: the guide is not moved every frame
  gano: false,    // first creature beaten (persisted)
  hud: '',        // last HUD state painted: no writes while nothing changes
  px: 0, pz: 0,   // last position, to read where the player is heading
  vx: 0, vz: 0,   // smoothed walking direction (m/s)
});
function fmCargar(){
  try{ const o = JSON.parse(localStorage.getItem(FM_KEY) || 'null'); return !!(o && o.gano); }
  catch(e){ return false; }
}
function fmGuardar(){
  try{ localStorage.setItem(FM_KEY, JSON.stringify({ gano: true })); }catch(e){}
}
// the flag is a fast path, the log is the truth: both say "already won one"
function fmGano(){
  if(FM.gano) return true;
  try{ if((window.__revs || []).some(r => r && r.res === 'gana')) return true; }catch(e){}
  return false;
}
function fmDistGuia(){
  const g = FM.guia;
  if(!g || g.dead) return Infinity;
  return Math.hypot(g.pos.x - me.pos.x, g.pos.z - me.pos.z);
}
// the guided creature's own cell: generous, so it can follow the player and
// never gives up at a polygon border a few metres away
function fmCelda(x, z, r){
  const p = [];
  for(let i = 0; i < 8; i++){
    const a = i / 8 * Math.PI * 2;
    p.push([x + Math.cos(a) * r, z + Math.sin(a) * r]);
  }
  return p;
}
// a species whose model is already loaded: crearMob gives up in silence otherwise
function fmEspecie(){
  const listo = m => m && !m.dead && m.poly && m.zone && MON_GLTF[m.id];
  const hay = mobs.filter(listo);
  const peque = hay.filter(m => (m.qs || 1) <= 1);   // one question: a short first fight
  const pool = peque.length ? peque : hay;
  return pool.length ? pool[Math.floor(Math.random() * pool.length)] : null;
}
// where the player is heading, smoothed: a creature placed *there* is met,
// which matters because a walk (3.8 m/s) outruns a creature's chase (2.4 m/s)
function fmRumbo(dt){
  const dx = me.pos.x - FM.px, dz = me.pos.z - FM.pz;
  const paso = Math.hypot(dx, dz);
  FM.px = me.pos.x; FM.pz = me.pos.z;
  if(paso > 8){ FM.vx = 0; FM.vz = 0; return null; }        // teleport: no heading
  const k = Math.min(1, dt * 6);
  FM.vx += (dx / Math.max(dt, .001) - FM.vx) * k;
  FM.vz += (dz / Math.max(dt, .001) - FM.vz) * k;
  const v = Math.hypot(FM.vx, FM.vz);
  return v < 0.8 ? null : { x: FM.vx / v, z: FM.vz / v };
}
// a point the player reaches in seconds: outside the refuge, walkable and free,
// and in front of them when they are walking
function fmPunto(desde, r0, r1, rumbo){
  const intento = conRumbo => {
    for(let k = 0; k < 60; k++){
      let a = Math.random() * Math.PI * 2;
      if(conRumbo && rumbo) a = Math.atan2(rumbo.z, rumbo.x) + (Math.random() - .5) * 1.1;
      const r = r0 + Math.random() * (r1 - r0);
      const x = desde.x + Math.cos(a) * r, z = desde.z + Math.sin(a) * r;
      if(!isFinite(h(x, z))) continue;
      if(colisiona(x, z)) continue;
      if(enCiudad(x, z)) continue;                   // a refuge is not a hunting ground
      return { x, z };
    }
    return null;
  };
  return intento(true) || intento(false);            // a wall in front is not a wall everywhere
}
function fmAnillo(g){
  try{
    if(!FM.anillo){
      FM.anillo = new THREE.Mesh(new THREE.RingGeometry(1.5, 1.95, 48),
        new THREE.MeshBasicMaterial({ color: 0xf0c76a, transparent: true, opacity: .8,
          side: THREE.DoubleSide, depthWrite: false }));
      FM.anillo.rotation.x = -Math.PI / 2;
      scene.add(FM.anillo);
    }
    FM.anillo.visible = true;
    FM.anillo.position.set(g.pos.x, h(g.pos.x, g.pos.z) + .09, g.pos.z);
  }catch(e){}
}
function fmAnilloOff(){
  try{ if(FM.anillo) FM.anillo.visible = false; }catch(e){}
}
// the guided one comes to meet you: a creature that only reacts inside 14 m is
// half a minute of walking when it landed at 20. It walks slowly towards the
// player (never into the refuge, never through scenery) and the normal aggro
// takes over the moment it is close enough to plant itself
function fmAcercar(dt, d){
  const g = FM.guia;
  if(!g || g.dead || g.aggro || !(d < 34) || !(d > 5)) return;
  if(g.cool > 6) return;          // a truce after losing the fight is respected
  if(g.cool > 0) g.cool = 0;      // close by it does not sulk: a give-up cooldown
                                  // would leave the first fight waiting 6 s more
  const paso = 1.6 * dt;
  const nx = g.pos.x + (me.pos.x - g.pos.x) / d * paso;
  const nz = g.pos.z + (me.pos.z - g.pos.z) / d * paso;
  if(!isFinite(h(nx, nz))) return;
  if(colisiona(nx, nz)) return;
  if(enCiudad(nx, nz)) return;                       // it does not walk into a refuge
  g.pos.set(nx, 0, nz);
  g.g.position.set(nx, h(nx, nz), nz);
  g.poly = fmCelda(nx, nz, 60);   // the cell travels with it: the chase is never cut
  g.target = null;                                   // it is not wandering right now
}
function fmColocar(enPueblo, rumbo){
  const base = fmEspecie();
  if(!base) return false;                            // models still loading: try next tick
  // in town the creature waits past the refuge border; outside it lands a few
  // seconds ahead of a player who is walking, or close by one who is standing
  const pt = rumbo && !enPueblo ? fmPunto({ x: me.pos.x, z: me.pos.z }, 15, 20, rumbo)
           : enPueblo ? fmPunto({ x: me.pos.x, z: me.pos.z }, 30, 46, rumbo)
           : fmPunto({ x: me.pos.x, z: me.pos.z }, 16, 28);
  if(!pt) return false;
  const celda = fmCelda(pt.x, pt.z, 60);
  let g = FM.guia;
  if(g && !g.dead && mobs.indexOf(g) >= 0){
    g.pos.set(pt.x, 0, pt.z);
    g.g.position.set(pt.x, h(pt.x, pt.z), pt.z);
    g.home = { x: pt.x, z: pt.z };
    g.poly = celda;
    g.target = null; g.aggro = false; g.sospecha = 0; g.aviso = false;
    if(!(g.cool > 0)) g.cool = 0;
  }else{
    const antes = mobs.length;
    crearMob({ zone: base.zone, id: base.id, boss: false, x: pt.x, z: pt.z,
               h: 2.0, poly: celda, sinLinea: true });   // h 2.0 = one question
    if(mobs.length === antes) return false;          // no model: nothing beats a ghost
    g = mobs[mobs.length - 1];
    g.efimero = true; g.guia = true;
    FM.guia = g;
    FM.creada = Math.round(performance.now() - FM.t0);
  }
  fmAnillo(g);
  return true;
}
// the objective stays until the first creature falls; two states, no prose from
// code: the sentences are static nodes the language switch already translates
function fmHUD(mostrar, enPueblo, d){
  const el = document.getElementById('fmObj');
  if(!el) return;
  const estado = !mostrar ? 'no' : (enPueblo ? 'uno' : 'dos');
  if(FM.hud !== estado){
    FM.hud = estado;
    el.classList.toggle('on', estado !== 'no');
    el.classList.toggle('uno', estado === 'uno');
    el.classList.toggle('dos', estado === 'dos');
  }
  if(estado === 'dos'){
    const n = document.getElementById('fmDist');
    const v = Math.max(0, Math.round(isFinite(d) ? d : 0));
    if(n && n.textContent !== String(v)) n.textContent = String(v);
  }
}
// the first fight is explained until one is won: every failure is cheap and
// recoverable, and the player has to know that before answering anything
function fmPrimerDuelo(kind){
  if(kind === 'mob' && FM.duelo < 0) FM.duelo = Math.round(performance.now() - FM.t0);
  const el = document.getElementById('fmDuelo');
  if(!el) return;
  el.classList.toggle('on', kind === 'mob' && !fmGano());
}
function fmFinDuelo(kind, res){
  if(kind !== 'mob') return;                         // a mirror duel is not the objective
  if(FM.duelo < 0) FM.duelo = Math.round(performance.now() - FM.t0);
  if(res !== 'gana' || fmGano()) return;
  FM.gano = true;
  fmGuardar();
  if(FM.guia) FM.guia.guia = false;   // back to a normal creature and its normal pace
  fmHUD(false);
  fmAnilloOff();
  toast2('primera criatura vencida — objetivo cumplido');
}
function fmEntrar(){
  FM.t0 = performance.now();
  FM.creada = -1; FM.duelo = -1; FM.guia = null; FM.hud = '';
  FM.ultimo = FM.t0 - 1e6;   // the first placement is not delayed by the throttle
  FM.px = me.pos.x; FM.pz = me.pos.z; FM.vx = 0; FM.vz = 0;
  FM.gano = fmCargar();
  fmAnilloOff();
  fmHUD(!fmGano(), true, 0);
}
function fmTick(dt){
  if(!jugando) return;
  if(!FM.t0) FM.t0 = performance.now();
  const rumbo = fmRumbo(dt);
  if(fmGano()){ fmHUD(false); fmAnilloOff(); return; }
  const enPueblo = enCiudad(me.pos.x, me.pos.z);
  const d = fmDistGuia();
  fmHUD(true, enPueblo, d);
  if(G.inDuel || G.dead || tiendaAbierta) return;    // paused: the guide waits
  if(FM.guia && (FM.guia.dead || mobs.indexOf(FM.guia) < 0)){ FM.guia = null; fmAnilloOff(); }
  if(FM.guia) fmAnillo(FM.guia);                     // the mark never lags behind
  fmAcercar(dt, d);                                  // it comes to meet you
  const ahora = performance.now();
  if(!FM.guia || d > (enPueblo ? 70 : 45)){
    if(ahora - FM.ultimo > 900 && fmColocar(enPueblo, rumbo)) FM.ultimo = ahora;
  }
}
"""


def _sub(out: str, old: str, new: str, name: str) -> str:
    assert out.count(old) == 1, "first_minute: ancla %s x%d" % (name, out.count(old))
    return out.replace(old, new, 1)


def apply(out: str) -> str:
    s = out

    s = _sub(s, "</style>", CSS + "\n", "css")

    # the objective, under the HUD (the HUD is written by hud_patch: go after it)
    s = _sub(s, '<div id="mini"></div>', HTML_OBJ + '\n<div id="mini"></div>', "hud objetivo")

    # the first fight explained, inside the duel card, above the clock
    s = _sub(s, '<div class="dtimer"><i id="dTimer"></i></div>',
             HTML_DUELO + '    <div class="dtimer"><i id="dTimer"></i></div>', "aviso duelo")

    # what failing costs, on the screen where it happens
    s = _sub(s, VIEJO_MUERTE, NUEVO_MUERTE, "pantalla de muerte")

    # the payload: same anchor as the milestones block, which reads leerSync
    s = _sub(s, ANCLA_JS, JS + "\n" + ANCLA_JS, "js")

    # entering the kingdom: the clock starts and the objective appears
    s = _sub(s, "if (!leerSync() || !leerSync().code) asegurarCodigo();",
             "if (!leerSync() || !leerSync().code) asegurarCodigo();\n  fmEntrar();",
             "entrarAlReino")

    # one tick per frame, right after the encounter system decides
    s = _sub(s, "  encuentrosTick(dt);",
             "  encuentrosTick(dt);\n  fmTick(dt);", "bucle")

    # the duel opens: explain the first one
    s = _sub(s, "  pintarDuelo();\n  preguntar();",
             "  pintarDuelo();\n  fmPrimerDuelo(kind);\n  preguntar();", "empezarDuelo")

    # the guided creature runs a little faster than the wild ones: a player who
    # walks (3.8 m/s) outruns a chase of 2.4 and would never be caught. It is
    # still slower than a sprint (7.6), so running away stays a real choice
    s = _sub(s, "const vx = dx/dist, vz = dz/dist, paso = (m.boss ? 3.1 : 2.4) * dt;",
             "const vx = dx/dist, vz = dz/dist, paso = (m.boss ? 3.1 : (m.guia ? 4.6 : 2.4)) * dt;",
             "velocidad del guia")

    # the duel closes: was it the first creature?
    s = _sub(s, "  window.__rev = { d, res };",
             "  fmFinDuelo(d.kind, res);\n  window.__rev = { d, res };", "terminar")

    return s

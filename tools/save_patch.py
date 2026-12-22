#!/usr/bin/env python3
"""Player code and saved game in the world.

Flow: a gate with two doors (enter a code / create a character). With a code
the save comes down from the Worker (`/p/<code>`) and you enter where you left
off. Without one, character creation makes a new code —same Crockford alphabet
and same XXXXX-XXXXX format as the flashcards— and shows it a single time.

The state is written only when it changed and only up to once a minute while
you play; idle, the cadence stretches to five minutes. A write that cannot go
up waits in a localStorage outbox and goes up on the next boot or when the
network returns. `pagehide` still forces one last keepalive write so closing
the tab does not lose the current spot.

The payload is versioned (`v`) and carries per-domain answer counters
(`dominio: {'1': {ok, ko}, …}`). `migrar(payload)` runs a version chain on
restore, so a save written by an older build comes forward without losing
anything; adding a field means adding a step to `MIGRACIONES` and raising
`V_SAVE`, never touching a published step. The beaten ledger (`vencidos[]`)
is capped at `TOPE_VENCIDOS` because it rides in every save, and the misses
notebook (`fallos[]`, [P1#28]) is capped at `TOPE_FALLOS` for the same reason.
"""

CSS = """  /* ---------- portal: player code ---------- */
  #gate{position:fixed;inset:0;z-index:70;display:flex;align-items:center;justify-content:center;
        background:radial-gradient(1200px 700px at 50% 40%,rgba(28,22,16,.86),rgba(6,9,13,.97));backdrop-filter:blur(3px)}
  #gate.off{display:none}
  .gt{width:min(400px,90vw);background:linear-gradient(180deg,rgba(28,23,17,.99),rgba(16,13,10,.99));
      border:1px solid rgba(200,162,74,.35);border-radius:16px;padding:26px 26px 22px;color:#e8ddc6;
      box-shadow:0 30px 80px rgba(0,0,0,.7);font-size:13px}
  .gt h1{margin:0 0 6px;font-size:15px;letter-spacing:.2em;color:#e2b95e;font-weight:600}
  .gt p{margin:0 0 16px;color:#8d8272;font-size:11.5px;letter-spacing:.06em;line-height:1.55}
  .gt input{width:100%;box-sizing:border-box;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.16);
            color:#f2e8cf;border-radius:9px;padding:12px 14px;font:inherit;font-size:17px;letter-spacing:.22em;
            text-align:center;text-transform:uppercase;outline:none;font-family:ui-monospace,monospace}
  .gt input:focus{border-color:rgba(200,162,74,.6)}
  .gt .row{display:flex;gap:8px;margin-top:10px}
  .gt button{flex:1;padding:11px;border-radius:10px;cursor:pointer;font:inherit;font-weight:600;
             letter-spacing:.12em;font-size:12px;border:0}
  .gt .pri{background:linear-gradient(180deg,#e0b64a,#b3892c);color:#20180c}
  .gt .gho{background:rgba(255,255,255,.06);color:#cbbfa6;border:1px solid rgba(255,255,255,.14)}
  .gt .err{margin:10px 0 0;color:#e08a7a;font-size:11.5px;min-height:15px;letter-spacing:.03em}
  .gt .sep{margin:18px 0 12px;border-top:1px solid rgba(255,255,255,.10)}
  .gt .mini{color:#6f675a;font-size:10.5px;letter-spacing:.08em;line-height:1.6}
  /* card with the freshly created code, inside the game */
  #codeCard{position:fixed;left:50%;top:22px;transform:translateX(-50%);z-index:65;display:none;
            background:linear-gradient(180deg,rgba(30,25,18,.98),rgba(18,15,11,.98));
            border:1px solid rgba(200,162,74,.45);border-radius:14px;padding:14px 18px;color:#e8ddc6;
            box-shadow:0 18px 50px rgba(0,0,0,.6);font-size:12px;text-align:center;max-width:330px}
  #codeCard.on{display:block}
  #codeCard b{display:block;font-family:ui-monospace,monospace;font-size:19px;letter-spacing:.2em;
              color:#f4d489;margin:6px 0 8px}
  #codeCard small{display:block;color:#8d8272;font-size:10.5px;line-height:1.55;letter-spacing:.04em}
  #codeCard button{margin-top:10px;padding:7px 12px;border-radius:8px;border:1px solid rgba(255,255,255,.16);
                   background:rgba(255,255,255,.06);color:#d8ccb4;font:inherit;font-size:11px;cursor:pointer;letter-spacing:.1em}
"""

HTML = """<div id="gate">
  <div class="gt">
    <h1>EL REINO DE LAS CARTAS</h1>
    <p>Si ya tienes tu código, entra donde lo dejaste. Si es tu primera vez, crea un personaje y te damos uno.</p>
    <input id="gtCode" maxlength="11" placeholder="XXXXX-XXXXX" autocomplete="off" spellcheck="false">
    <div class="row">
      <button class="pri" id="gtGo">ENTRAR</button>
    </div>
    <p class="err" id="gtErr"></p>
    <div class="sep"></div>
    <div class="row">
      <button class="gho" id="gtNew">CREAR UN PERSONAJE</button>
    </div>
    <p class="mini" style="margin-top:12px">El código es tu única llave: guárdalo. Sirve también para tus flashcards.</p>
  </div>
</div>

<div id="codeCard">
  <span>TU CÓDIGO DE JUGADOR</span>
  <b id="ccText">·····-·····</b>
  <small>Apúntalo. Con él vuelves a tu partida desde cualquier navegador, y también abre tus flashcards.</small>
  <button id="ccCopy">COPIAR</button>
  <button id="ccClose">YA LO TENGO</button>
</div>
"""

JS = r"""
// ================= identity and saved game =================
const RPGBASE = 'https://ccarf-rpg-sync.ccarflashcards.workers.dev';
const SKEY = 'ccarf_rpg_sync_v1';      // { code, rev, last }
const DEVKEY2 = 'ccarf_rpg_dev_v1';
const OKEY = 'ccarf_rpg_outbox_v1';    // the save that did not make it up: { code, rev, ts, payload }
const ALF = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';   // Crockford base32, without I L O U

function devId(){
  try{
    let d = localStorage.getItem(DEVKEY2);
    if(!d){
      const b = crypto.getRandomValues(new Uint8Array(8));
      d = [...b].map(x=>x.toString(16).padStart(2,'0')).join('');
      localStorage.setItem(DEVKEY2, d);
    }
    return d;
  }catch(e){ return ''; }
}
function leerSync(){ try{ return JSON.parse(localStorage.getItem(SKEY)||'null'); }catch(e){ return null; } }
function escribirSync(o){ try{ localStorage.setItem(SKEY, JSON.stringify(o)); }catch(e){} }

// ---------------- outbox ----------------
// One slot for the save that could not go up (network down at the moment of
// writing). At the next boot, or the moment the network comes back, it starts
// the same upload path as a live save.
function outboxPoner(payload){
  try{
    const s = leerSync();
    if(!s || !s.code) return;
    localStorage.setItem(OKEY, JSON.stringify({ code: s.code, rev: s.rev || 0, ts: Date.now(), payload }));
  }catch(e){}
}
function outboxLeer(){ try{ return JSON.parse(localStorage.getItem(OKEY) || 'null'); }catch(e){ return null; } }
function outboxQuitar(){ try{ localStorage.removeItem(OKEY); }catch(e){} }

function codigoNuevo(){
  const b = crypto.getRandomValues(new Uint8Array(10));
  let c = '';
  for(let i=0;i<10;i++) c += ALF[b[i] & 31];
  return c;
}
const conGuion = c => c.slice(0,5) + '-' + c.slice(5);
// accepts lowercase, dashes, spaces and the usual alphabet confusions
function limpiarCodigo(s){
  return (s||'').toUpperCase().replace(/[^0-9A-Z]/g,'')
    .replace(/O/g,'0').replace(/[IL]/g,'1').replace(/U/g,'V');
}

async function bajarPartida(code){
  const r = await fetch(RPGBASE + '/p/' + code,
    { headers: { 'x-dev': devId() }, cache: 'no-store' });
  if(r.status === 404) return { existe:false };
  if(!r.ok) throw new Error('http ' + r.status);
  const j = await r.json();
  return { existe:true, rev:j.rev, payload:j.payload };
}
async function subirPartida(code, rev, payload, keepalive){
  const r = await fetch(RPGBASE + '/p/' + code, {
    method:'PUT',
    headers:{ 'content-type':'application/json', 'x-dev': devId() },
    body: JSON.stringify({ rev, payload }),
    keepalive: !!keepalive
  });
  if(r.status === 409){ const j = await r.json().catch(()=>({})); return { rev: j.rev, conflicto:true }; }
  if(!r.ok) throw new Error('http ' + r.status);
  const j = await r.json();
  return { rev:j.rev };
}

// ---------------- payload v2: counters and versioned migration ----------------
// The payload travels versioned so one written by an older build can be brought
// forward on restore. MIGRACIONES[n] upgrades v:n to v:(n+1); a new field means
// a new step plus V_SAVE++, never an edit to a step already published.
const V_SAVE = 3;
const TOPE_VENCIDOS = 30;      // the beaten ledger rides in every save: cap it
const CTR_DOMS = ['1', '2', '3', '4', '5'];

let contadorDominios = null;   // { '1':{ok,ko}, … }: answers counted by domain
let vencidosSesion = null;     // beaten keys, oldest first, capped

function cuentaBien(n){
  n = Number(n);
  return (isFinite(n) && n > 0) ? Math.floor(n) : 0;
}
// Always the five domains, always {ok,ko} numbers: the progress panel reads
// this shape and a payload coming from the wild is not trusted to have it.
function normalizarDominios(src){
  const out = {};
  CTR_DOMS.forEach(d=>{
    const c = (src && typeof src === 'object') ? src[d] : null;
    out[d] = { ok: cuentaBien(c && c.ok), ko: cuentaBien(c && c.ko) };
  });
  return out;
}
function dominiosActuales(){
  if(!contadorDominios) contadorDominios = normalizarDominios(null);
  return contadorDominios;
}
// One answer, counted by the domain of the question. Running out of time counts
// as a ko: the duel already charges life for it, so accuracy has to see it too.
function anotarRespuesta(dominio, ok){
  const d = String(dominio == null ? '' : dominio);
  if(CTR_DOMS.indexOf(d) < 0) return;
  const c = dominiosActuales()[d];
  if(ok) c.ok++; else c.ko++;
  marcarSucio();
}

// Oldest first, no duplicates, never longer than TOPE_VENCIDOS: trimming the
// oldest is what keeps the payload bounded while the newest kills stay.
function recortarVencidos(lista){
  const vistas = [], out = [];
  (Array.isArray(lista) ? lista : []).forEach(k=>{
    if(typeof k !== 'string' || !k || vistas.indexOf(k) >= 0) return;
    vistas.push(k); out.push(k);
  });
  return out.length > TOPE_VENCIDOS ? out.slice(-TOPE_VENCIDOS) : out;
}
// The live marks come from the creatures themselves; the list is kept between
// calls so its order is the order of the kills, not the order of the spawns.
function listaVencidos(){
  if(!vencidosSesion) vencidosSesion = [];
  (typeof mobs !== 'undefined' ? mobs : []).forEach(m=>{
    if(!m || !m.beaten || !m.clave) return;
    if(vencidosSesion.indexOf(m.clave) >= 0) return;
    vencidosSesion.push(m.clave);
  });
  vencidosSesion = recortarVencidos(vencidosSesion);
  return vencidosSesion.slice();
}

const MIGRACIONES = {
  // v1 -> v2: per-domain counters ([P1#26]) and a bounded beaten ledger
  // ([P1#59]). A v1 save never knew which domains were answered, so the
  // counters start at zero; nothing else is dropped.
  1: function(st){
    st.dominio = normalizarDominios(st.dominio);
    st.vencidos = recortarVencidos(st.vencidos);
    st.v = 2;
    return st;
  },
  // v2 -> v3: the misses notebook ([P1#28]). An older save simply has no
  // misses recorded; the notebook arrives with the first fight after the load
  // and rides the payload from then on, bounded by TOPE_FALLOS.
  2: function(st){
    st.fallos = recortarFallos(st.fallos);
    st.v = 3;
    return st;
  }
};
function migrar(payload){
  const orig = (payload && typeof payload === 'object') ? payload : {};
  const st = {};
  Object.keys(orig).forEach(k=>{ st[k] = orig[k]; });   // the caller's payload is not mutated
  let v = Number(st.v);
  if(!isFinite(v) || v < 1) v = 1;      // a payload with no `v` is the oldest one we ever wrote
  while(v < V_SAVE){
    const paso = MIGRACIONES[v];
    if(!paso) break;                    // no step for this version: keep the data, do not guess
    const hecho = paso(st);
    if(hecho && hecho !== st){
      Object.keys(hecho).forEach(k=>{ st[k] = hecho[k]; });
    }
    const sube = Number(st.v);
    v = (sube > v) ? sube : v + 1;
  }
  if(Number(st.v) !== v) st.v = v;
  return st;
}

// ---------------- travelling state ----------------
function estadoActual(){
  return {
    v: V_SAVE, ts: Date.now(),
    nombre: me.nombre || 'errante',
    personaje: personajeElegido,
    altura: alturaElegida,
    zona: zonaElegida,
    pos: [Math.round(me.pos.x*100)/100, Math.round(me.pos.z*100)/100],
    rumbo: Math.round(me.heading*1000)/1000,
    hp: Math.round(G.hp), exp: G.exp, lvl: G.lvl, coins: G.coins,
    // creatures are identified by instance key (zone:slot), never by name:
    // names repeat across zones, a name mark would beat out the homonyms too.
    // Bounded: the list rides in every save ([P1#59]).
    vencidos: listaVencidos(),
    // answers counted by the domain of the question ([P1#26])
    dominio: normalizarDominios(contadorDominios),
    // the misses notebook ([P1#28]): bounded, normalised, keyed by question
    fallos: fallosParaGuardar()
  };
}

function marcarVencidos(claves){
  if(!Array.isArray(claves) || !claves.length) return;
  (typeof mobs !== 'undefined' ? mobs : []).forEach(m=>{
    if(m.beaten || !m.clave || claves.indexOf(m.clave) < 0) return;
    m.beaten = true; m.dead = true; m.aggro = false;
    if(m.g) m.g.visible = false;
    if(m.ring) m.ring.visible = false;
    if(m.el) m.el.style.display = 'none';
  });
}

// ---------------- writing ----------------
let guardando = false, guardarPendiente = false, sucio = false;
let ultimoEnvio = 0;
let reintentoTras = 0;             // real storage failure: no save attempt before this
const RETRASO_FALLO = 15000;       // backoff window
let actividad = 0;          // last input of the player, to stretch the cadence
let hashEnviado = null;     // signature of the payload the last write left on the server
// The volatile ts does not count: two builds of the same state must have the
// same signature, or an idle player with the mouse moved would still write.
function firmaDe(payload){
  const copia = Object.assign({}, payload);
  delete copia.ts;
  return JSON.stringify(copia);
}

async function guardarPartida(keepalive, payloadPreparado){
  const s = leerSync();
  if(!s || !s.code) return;
  if(Date.now() < reintentoTras) return;   // real failure: back off, the next cycle retries
  if(guardando){ guardarPendiente = true; return; }
  guardando = true;
  let payload = null;
  try{
    payload = payloadPreparado || estadoActual();
    const firma = firmaDe(payload);
    if(firma === hashEnviado){            // nothing changed since the last write
      sucio = false;
      const ob = outboxLeer();
      if(ob && ob.code === s.code && firmaDe(ob.payload) === firma) outboxQuitar();
      return;
    }
    if(!payloadPreparado && !navigator.onLine){   // the copy is staged now, at the next boot it goes up
      outboxPoner(payload);
      ultimoEnvio = Date.now();
      return;
    }
    let r = await subirPartida(s.code, s.rev || 0, payload, keepalive);
    if(r.conflicto){                      // another tab/device wrote: it re-attaches
      s.rev = r.rev || 0;
      r = await subirPartida(s.code, s.rev, payload, keepalive);
    }
    if(r.conflicto) return;   // a second 409 in a row: nothing was written, sucio stays on
    if(r.rev != null){ s.rev = r.rev; s.last = Date.now(); escribirSync(s); }
    ultimoEnvio = Date.now(); sucio = false; reintentoTras = 0;
    hashEnviado = firma;
    outboxQuitar();
  }catch(e){
    // real failure (network or the Worker answering 5xx): the copy waits in
    // the outbox for the next boot or for the next time the network comes
    // back, and the next cycle waits out the backoff window
    ultimoEnvio = Date.now();
    reintentoTras = Date.now() + RETRASO_FALLO;
    if(payload && !payloadPreparado) outboxPoner(payload);
  }finally{
    guardando = false;
    if(guardarPendiente){ guardarPendiente = false; guardarPartida(); }
  }
}

function marcarSucio(){ sucio = true; }
// The shared D1 quota is 100,000 written rows a day for the WHOLE account and
// the flashcard decks write into it too. Two levers keep a player far from
// it: write only when the payload changed (an idle player produces zero new
// rows) and stretch the cadence to five minutes while the player does nothing.
const CADA_GUARDADO = 60000;            // playing: at most one write a minute
const CADA_PAUSA = 60000 * 5;           // idle: no more often than one in five
const ACTIVIDAD_VIVA = CADA_GUARDADO * 2;   // input in the last two minutes: playing
// the outbox goes up through the same path as a live save: same rev handling,
// same single-flight guard, so a pending copy never writes twice
async function enviarOutbox(){
  const ob = outboxLeer();
  if(!ob || !ob.payload) return;
  const s = leerSync();
  if(!s || !s.code || ob.code !== s.code){ outboxQuitar(); return; }   // another character
  await guardarPartida(false, ob.payload);
}
function tickGuardado(){
  if(!jugando || !sucio) return;
  const debido = (Date.now() - actividad < ACTIVIDAD_VIVA) ? CADA_GUARDADO : CADA_PAUSA;
  if(Date.now() - ultimoEnvio >= debido) guardarPartida();
}
setInterval(tickGuardado, 10000);
addEventListener('pagehide', ()=>{ if(jugando) guardarPartida(true); });
addEventListener('visibilitychange', ()=>{ if(document.visibilityState === 'hidden' && jugando) guardarPartida(true); });
addEventListener('online', ()=>{ if(jugando){ enviarOutbox(); guardarPartida(); } });

// ---------------- portal ----------------
function mostrarCodigo(code){
  const box = document.getElementById('codeCard');
  if(!box) return;
  document.getElementById('ccText').textContent = conGuion(code);
  box.classList.add('on');
}
(function montarCodigo(){
  const copy = document.getElementById('ccCopy');
  const close = document.getElementById('ccClose');
  if(copy) copy.onclick = ()=>{
    const t = document.getElementById('ccText').textContent;
    navigator.clipboard && navigator.clipboard.writeText(t);
    copy.textContent = 'COPIADO';
    setTimeout(()=>{ copy.textContent = 'COPIAR'; }, 1400);
  };
  if(close) close.onclick = ()=> document.getElementById('codeCard').classList.remove('on');
})();

function abrirGate(){
  document.getElementById('gate').classList.remove('off');
  document.getElementById('chargen').classList.add('off');
  const inp = document.getElementById('gtCode');
  setTimeout(()=>{ try{ inp.focus(); }catch(e){} }, 200);
}

function cerrarGate(){
  document.getElementById('gate').classList.add('off');
}

async function entrarConCodigo(texto){
  const err = document.getElementById('gtErr');
  const code = limpiarCodigo(texto);
  if(code.length !== 10){
    err.textContent = 'Un código tiene 10 caracteres. Ejemplo: 7KD2M-9QWRT';
    return;
}
  err.textContent = 'buscando tu partida…';
  let r;
  try{ r = await bajarPartida(code); }
  catch(e){ err.textContent = 'no se pudo conectar. Revisa la conexión e inténtalo otra vez.'; return; }
  if(!r.existe){
    err.textContent = 'no existe ninguna partida con ese código.';
    return;
  }
  err.textContent = '';
  cerrarGate();
  escribirSync({ code, rev: r.rev || 0, last: Date.now() });
  aplicarPartida(r.payload || {});
}

// ---------------- boot ----------------
function aplicarPartida(st){
  // an old payload comes forward here, once, before anything reads it; the
  // migrated shape is what the next write puts back on the server, so the
  // migration itself is worth a write (it happens once per old save)
  const versionPrevia = Number(st && st.v) || 1;
  st = migrar(st);
  contadorDominios = normalizarDominios(st.dominio);
  vencidosSesion = recortarVencidos(st.vencidos);
  // [P1#28] the notebook merges what the server keeps with this browser's
  // mirror, so a save written by another device never loses a local miss
  cargarFallos(st.fallos);
  if(versionPrevia < V_SAVE) marcarSucio();
  // what the server just gave us is already there: an identical first save
  // must not be written back (hashEnviado starts with the loaded payload)
  try{ hashEnviado = firmaDe(st); }catch(e){}
  if(st.personaje && PERSONAJES.some(p=>p.id === st.personaje)) personajeElegido = st.personaje;
  if(st.altura) alturaElegida = st.altura;
  if(st.zona) zonaElegida = st.zona;
  // level goes first: the max HP depends on it, so a level-5 save must not
  // be clamped against the max of the level you have while loading
  if(typeof st.lvl === 'number'){ G.lvl = st.lvl; G.hpMax = hpMaxDe(st.lvl); }
  if(typeof st.hp === 'number') G.hp = Math.max(1, Math.min(G.hpMax, st.hp));
  if(typeof st.exp === 'number') G.exp = st.exp;
  if(typeof st.coins === 'number') G.coins = st.coins;

  const nombre = st.nombre || 'errante';
  const pos = (Array.isArray(st.pos) && st.pos.length === 2) ? st.pos : null;
  const rumbo = (typeof st.rumbo === 'number') ? st.rumbo : null;

  alEntrar = { pos, rumbo, silencioso: true };

  // the chosen model loads before entering so you do not appear as the other one
  const lista = PERSONAJES.find(p=>p.id === personajeElegido);
  if(lista && personajeElegido !== PERSONAJE_BASE){
    cambiarPersonaje(personajeElegido).then(()=> entrarAlReino(nombre))
      .catch(()=> entrarAlReino(nombre));
  } else {
    entrarAlReino(nombre);
  }
  // the marks ride the lazy loads for a bounded window; a key only matches its
  // own creature, so zones that never load inside it are simply ignored
  const claves = vencidosSesion.slice();
  if(claves.length){
    let intentos = 0;
    const reloj = setInterval(()=>{
      marcarVencidos(claves);
      if(++intentos >= 12) clearInterval(reloj);
    }, 600);
  }
}

async function iniciarSesion(){
  const s = leerSync();
  if(s && s.code){
    await enviarOutbox();   // the save left pending goes up before anything else
    try{
      const r = await bajarPartida(s.code);
      if(r.existe){
        s.rev = r.rev || 0; escribirSync(s);
        aplicarPartida(r.payload || {});
        return;
      }
      // the saved code no longer exists on the server: back to the portal
      escribirSync({ code:null, rev:0 });
    }catch(e){ /* offline: decided at the portal */ }
  }
  abrirGate();
}
"""

GATE_WIRING = """
(function cablearGate(){
  const go = document.getElementById('gtGo');
  const nw = document.getElementById('gtNew');
  const inp = document.getElementById('gtCode');
  go.onclick = ()=> entrarConCodigo(inp.value);
  inp.addEventListener('keydown', e=>{ if(e.key === 'Enter') entrarConCodigo(inp.value); });
  inp.addEventListener('input', ()=>{
    const v = inp.value.toUpperCase().replace(/[^0-9A-Z]/g,'').slice(0,10);
    inp.value = v.length > 5 ? v.slice(0,5) + '-' + v.slice(5) : v;
  });
  nw.onclick = ()=>{
    cerrarGate();
    document.getElementById('chargen').classList.remove('off');
  };
})();
// [P1#26] a PvP round is an answer too, and the mirror duel has its own
// responder (pvp_patch): wrap it so the counters see every question, whoever
// asks it. A function declaration is already initialised here, so the wrap is
// in place before the first duel.
try {
  const respPvp = pvpResponder;
  pvpResponder = function(idx){
    try {
      const c = (pvp && pvp.preguntas) ? pvp.preguntas[pvp.r] : null;
      if(c && !pvp.locked) anotarRespuesta(c.d, idx === c.c);
    } catch(e) {}
    return respPvp(idx);
  };
} catch(e) {}
iniciarSesion();
// test hook: the arm reads the save state and the outbox (no live handles)
window.__save = {
  estado: ()=>({ sucio, guardando, ultimoEnvio, actividad, online: navigator.onLine }),
  outbox: ()=>outboxLeer(),
  firma: ()=>(typeof me !== 'undefined' && jugando) ? firmaDe(estadoActual()) : null,
  payload: ()=>estadoActual(),
  dominio: ()=>normalizarDominios(contadorDominios),
  vencidos: ()=>listaVencidos(),
  migrar: (p)=>migrar(p),
  guardar: (keepalive)=>guardarPartida(!!keepalive),
  stage: (payload)=>outboxPoner(payload),
  enviar: ()=>enviarOutbox()
};
"""


def apply(s: str) -> str:
    out = s

    def swap(old, new, name):
        nonlocal out
        assert old in out, "save: no encontrado " + name
        out = out.replace(old, new, 1)

    # gate CSS and HTML
    swap("  /* ---------- character creation ---------- */", CSS + "  /* ---------- character creation ---------- */", "css")
    swap('<div id="chargen">', HTML + '<div id="chargen">', "html portal")

    # creation is no longer the first screen
    swap('<div id="chargen">', '<div id="chargen" class="off">', "chargen oculto")

    # the new JS is mounted right before the entry into the world
    swap("pintarAvatar();\n\n// ---------------- entry",
         "pintarAvatar();\n" + JS + GATE_WIRING + "\n// ---------------- entry", "js")

    # entrarAlReino accepts a saved destination and stores the game
    swap("""  me.pos.set(p.x + 4, 0, p.z + 9);
  me.heading = Math.PI;
  me.root.rotation.y = Math.PI;""",
         """  cerrarGate();                 // you do not enter the world with the portal in front
  document.body.classList.remove('enchg');   // the HUD is opaque again
  const destino = (alEntrar && alEntrar.pos) ? alEntrar.pos : [p.x + 4, p.z + 9];
  me.pos.set(destino[0], 0, destino[1]);
  me.heading = (alEntrar && alEntrar.rumbo != null) ? alEntrar.rumbo : Math.PI;
  me.root.rotation.y = me.heading + GIRO;
  me.root.position.set(me.pos.x, h(me.pos.x, me.pos.z), me.pos.z);""", "destino al entrar")

    swap("""  toast2('despiertas en la ' + p.nombre + ', ' + me.nombre);""",
         """  if (alEntrar && alEntrar.silencioso) toast2('vuelves al reino, ' + me.nombre);
  else toast2('despiertas en la ' + p.nombre + ', ' + me.nombre);
  if (!leerSync() || !leerSync().code) asegurarCodigo();
  guardarPartida();
  alEntrar = null;""", "guardado al entrar")

    # movement keys must not swallow what is typed into a field
    swap("""addEventListener('keydown', e=>{
  const k = KEYMAP[e.code]; if(!k) return;
  keys[k] = true; e.preventDefault();
});""",
         """const enCampo = t => !!t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable);
addEventListener('keydown', e=>{
  if(!jugando || enCampo(e.target)) return;   // writing does not move the character
  const k = KEYMAP[e.code]; if(!k) return;
  keys[k] = true; e.preventDefault();
}, true);""", "teclas vs campos de texto")

    # global destination state and base code of the started model
    swap("let jugando = false;",
         "let jugando = false;\nlet alEntrar = null;\nlet PERSONAJE_BASE = 'knight';", "globals")

    # the heading is applied with the offset everywhere
    n = out.count("me.root.rotation.y = me.heading;")
    assert n >= 2, "save: heading assignments not found (%d)" % n
    out = out.replace("me.root.rotation.y = me.heading;", "me.root.rotation.y = me.heading + GIRO;")

    # a place to read your code again: the HUD, next to the zone
    swap("""  <div id="zone">D1 · AGENTES</div>""",
         """  <div id="zone">D1 · AGENTES</div>
  <button id="myCode" title="tu código de jugador">CÓDIGO</button>""", "botón de código")

    swap("""  #codeCard{position:fixed;""",
         """  #myCode{position:absolute;right:0;top:34px;background:rgba(255,255,255,.06);
          border:1px solid rgba(255,255,255,.16);color:#cbbfa6;border-radius:8px;
          padding:5px 9px;font:inherit;font-size:9.5px;letter-spacing:.16em;cursor:pointer}
  #myCode:hover{color:#f4d489;border-color:rgba(224,182,74,.45)}
  #codeCard{position:fixed;""", "css button")

    swap("""  if(copy) copy.onclick = ()=>{""",
         """  const mine = document.getElementById('myCode');
  if(mine) mine.onclick = ()=>{
    const s = leerSync();
    if(s && s.code) mostrarCodigo(s.code);
  };
  if(copy) copy.onclick = ()=>{""", "cablear botón")

    # any relevant action marks the game as dirty
    swap("function marcarSucio(){ sucio = true; }",
         """function marcarSucio(){ sucio = true; }
function asegurarCodigo(){
  let s = leerSync();
  if(s && s.code) return s.code;
  const code = codigoNuevo();
  escribirSync({ code, rev: 0, last: 0 });
  mostrarCodigo(code);
  return code;
}
// everything that changes the game goes through here; input also keeps the
// adaptive cadence in its "playing" tier
['pointerdown','keydown','keyup'].forEach(ev => addEventListener(ev, ()=>{
  if(jugando){ actividad = Date.now(); marcarSucio(); }
}, true));""", "asegurarCodigo")

    # levelling up is exactly the moment the design forces a save on
    swap("""    toast2('subes a nivel ' + lvl + ' — vida máxima ' + G.hpMax);
  }
  syncHUD();
}""",
         """    toast2('subes a nivel ' + lvl + ' — vida máxima ' + G.hpMax);
    guardarPartida();            // a level takes hours: saved the moment it lands
  }
  syncHUD();
}
try{ if(window.__dbg) window.__dbg.darExp = darExp; }catch(e){}""", "guardado al subir de nivel")

    # an answer counts in the domain of its question ([P1#26])
    swap("  const acierto = idx === c.c;\n",
         "  const acierto = idx === c.c;\n"
         "  anotarRespuesta(c.d, acierto);   // [P1#26] the answer counts in its domain\n",
         "per-domain counter")

    # running out of time is a miss in that same domain: the duel charges it
    swap("""function agotado(){
  if(!D || D.locked) return;
  D.locked = true;""",
         """function agotado(){
  if(!D || D.locked) return;
  D.locked = true;
  const cSinTiempo = D.preguntas[D.i];
  if(cSinTiempo) anotarRespuesta(cSinTiempo.d, false);   // [P1#26] no answer is a ko""",
         "counter on timeout")

    return out

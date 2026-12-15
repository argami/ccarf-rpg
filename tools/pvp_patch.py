#!/usr/bin/env python3
"""Real PvP: the E key challenges another player and the Durable Object referees the duel.

The server hands out the health, validates every round and pays the prize in EXP, so
the result is not decided by the client. The questions come from a seed that
the server sends: both players see exactly the same five.
"""

BLOQUE = r"""
// ================== real PvP: E against another player ==================
const PVP_RONDAS = 5, PVP_T = 12;
let pvp = null;              // duel in progress
let retoPend = null;         // challenge received, waiting for E

// [P0#7] other players' names reach innerHTML (the log and the duel result):
// escape any name that travels from the realm before painting it.
function escHTML(s){
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function pvpEnviar(o){
  try { if(wsReino && wsReino.readyState === 1) wsReino.send(JSON.stringify(o)); } catch(e) {}
}
function pvpOtro(){          // nearest remote player, within 4 m
  let best = null;
  try {
    for(const [rid, r] of remotos){
      if(!r || !r.pos) continue;
      const d = Math.hypot(r.pos.x - me.pos.x, r.pos.z - me.pos.z);
      if(d < 4 && (!best || d < best.d)) best = { id: rid, name: r.name || 'rival', d };
    }
  } catch(e) {}
  return best;
}
// E challenges (or accepts); returns true if it already handled the key
function pvpTecla(){
  if(retoPend){
    const r = retoPend; retoPend = null;
    pvpEnviar({ t:'acepta', to: r.de });
    toast2('aceptas el reto de ' + r.nombre);
    return true;
  }
  const otro = pvpOtro();
  if(!otro) return false;
  pvpEnviar({ t:'reto', to: otro.id });
  toast2('retas a ' + otro.name + ' — espera su respuesta');
  return true;
}
// same questions for both: LCG with the server seed
function pvpPreguntas(seed){
  let x = (seed >>> 0) || 1;
  const rnd = () => (x = (x * 1664525 + 1013904223) >>> 0) / 4294967296;
  const usadas = new Set(), out = [];
  let guard = 0;
  while(out.length < PVP_RONDAS && guard++ < 800){
    const i = Math.floor(rnd() * POOL.length);
    if(usadas.has(i)) continue;
    usadas.add(i); out.push(POOL[i]);
  }
  return out;
}
function pvpRecibe(d){
  if(d.t === 'reto'){
    retoPend = { de: d.de, nombre: d.nombre || 'rival', t: 8 };
    toast2((d.nombre || 'alguien') + ' te reta — pulsa E para aceptar');
    return;
  }
  if(d.t === 'retoMal'){
    // the challenge is dead (expired or already used): say it and drop it.
    // retoMal only carries the id, but the name arrived with the reto itself —
    // take it from the pending record before clearing it.
    const nombre = retoPend && retoPend.nombre;
    retoPend = null;
    toast2('el reto de ' + (nombre || d.de || 'alguien') + ' ya no vale');
    return;
  }
  if(d.t === 'duelo'){
    if(G.inDuel) return;
    retoPend = null;           // dueling now: any older pending reto is stale
    pvp = {
      id: d.d, seed: d.seed, host: d.host, guest: d.guest,
      otro: d.host === miIdReino ? d.guest : d.host,
      nombres: d.nombres || {}, preguntas: pvpPreguntas(d.seed),
      r: 0, t: PVP_T, locked: true, vida: Object.assign({}, d.vida), res: []
    };
    G.inDuel = true; document.body.classList.add('induell');
    duelEl.classList.add('on');
    $('dFoeName').textContent = String(pvp.nombres[pvp.otro] || 'RIVAL').toUpperCase();
    $('dKind').textContent = 'duelo real · ' + PVP_RONDAS + ' preguntas';
    pvpPintar(); pvpPreguntar();
    return;
  }
  if(d.t === 'ronda'){
    if(!pvp) return;
    pvp.vida = Object.assign({}, d.vida);
    // the round bits are keyed by seat (okHost/okGuest); pvp.host/pvp.guest are
    // player ids from the 'duelo' message, so each client takes its own bit.
    const yoHost = pvp.host === miIdReino;
    const mio = yoHost ? d.okHost : d.okGuest;
    const foe = yoHost ? d.okGuest : d.okHost;
    pvp.res[d.ronda] = mio;
    pvpPintar();
    const linea = 'tú ' + (mio ? 'aciertas' : 'fallas') + ' · rival ' + (foe ? 'acierta' : 'falla');
    $('dRes').innerHTML = '<b>' + linea + '.</b> vida ' + d.vida[miIdReino] + '–' + d.vida[pvp.otro];
    if(d.fin){ pvpFin(d.fin); return; }
    pvp.r = d.ronda + 1; pvp.t = PVP_T; pvp.locked = true;
    setTimeout(()=>{ if(pvp && pvp.r === d.ronda + 1){ pvpPreguntar(); } }, 1600);
    return;
  }
}
function pvpPintar(){
  if(!pvp) return;
  $('dhpMe').style.width = Math.max(0, pvp.vida[miIdReino] || 0) + '%';
  $('dhpFoe').style.width = Math.max(0, pvp.vida[pvp.otro] || 0) + '%';
  $('dRounds').innerHTML = Array.from({length: PVP_RONDAS}, (_, i)=>{
    const r = pvp.res[i];
    return '<b class="' + (r === 1 ? 'hit' : r === 0 ? 'miss' : '') + '"></b>';
  }).join('');
}
function pvpPreguntar(){
  if(!pvp) return;
  const c = pvp.preguntas[pvp.r];
  if(!c) return;
  $('dDom').textContent = 'D' + c.d;
  $('dNo').textContent = (pvp.r + 1) + '/' + PVP_RONDAS;
  $('dSc').textContent = c.s;
  $('dQ').textContent = c.q;
  const box = $('dOpts'); box.innerHTML = '';
  c.o.forEach((txt, i)=>{
    const b = document.createElement('button');
    b.className = 'dopt'; b.innerHTML = '<b>' + 'ABCDE'[i] + '</b>' + txt;
    b.onclick = ()=> pvpResponder(i);
    box.appendChild(b);
  });
  $('dRes').textContent = '';
  pvp.locked = false; pvp.t = PVP_T;
  $('dTimer').style.width = '100%';
}
function pvpResponder(idx){
  if(!pvp || pvp.locked) return;
  pvp.locked = true;
  const c = pvp.preguntas[pvp.r];
  [...$('dOpts').children].forEach((b, i)=>{
    b.disabled = true;
    if(i === c.c) b.classList.add('ok');
    if(i === idx && idx !== c.c) b.classList.add('bad');
  });
  pvpEnviar({ t:'resp', d: pvp.id, r: pvp.r, ok: idx === c.c ? 1 : 0 });
  $('dRes').innerHTML = 'esperando al rival…';
}
function pvpTick(dt){
  if(retoPend){ retoPend.t -= dt; if(retoPend.t <= 0) retoPend = null; }
  if(!pvp || pvp.locked) return;
  pvp.t -= dt;
  $('dTimer').style.width = Math.max(0, pvp.t / PVP_T * 100) + '%';
  if(pvp.t <= 0){ pvp.locked = true; pvpEnviar({ t:'timeout', d: pvp.id, r: pvp.r }); }
}
function pvpFin(fin){
  const d = pvp; pvp = null;
  const gane = fin.ganador === miIdReino;
  const empate = fin.ganador === 'empate';
  if(gane){ darExp(fin.exp || 60); G.coins += (fin.coins || 5); }
  else if(!empate){ herir(10); }
  syncHUD();
  $('dRes').innerHTML = empate
    ? '<b>empate.</b> nadie cede: sin premio.'
    : gane
      ? '<b>ganas el duelo.</b> +' + (fin.exp || 60) + ' experiencia, +' + (fin.coins || 5) + ' monedas.'
      : '<b>pierdes el duelo.</b> ' + escHTML((d && d.nombres[d.otro]) || 'el rival') + ' se lleva la experiencia.';
  $('dOpts').innerHTML = '<button class="dopt" id="dClose" style="text-align:center">continuar</button>';
  $('dClose').onclick = ()=>{
    duelEl.classList.remove('on');
    document.body.classList.remove('induell');
    G.inDuel = false;
  };
}
try { window.__dbg.pvp = {
  get estado(){ return pvp; }, get reto(){ return retoPend; },
  tecla: pvpTecla, responder: pvpResponder, recibir: pvpRecibe
}; } catch(e) {}
"""


def apply(out):
    out = _socket(out)
    out = _tecla(out)
    out = _tick(out)
    out = _bloque(out)
    return out


def _socket(out):
    viejo = "    if(d.t === 'join') crearRemoto(d);"
    # NOTE: the shared dispatch line (`reto|duelo|ronda`) is the anchor later
    # patches build on (pvp_exit_patch.py); retoMal gets its own line so the
    # original line survives untouched for whoever composes this build.
    nuevo = ("    if(d.t === 'reto' || d.t === 'duelo' || d.t === 'ronda'){ pvpRecibe(d); return; }\n"
             "    if(d.t === 'retoMal'){ pvpRecibe(d); return; }\n"
             "    if(d.t === 'join') crearRemoto(d);")
    assert viejo in out, "ancla mensajes de presencia"
    return out.replace(viejo, nuevo, 1)


def _tecla(out):
    viejo = """  const dp = posadaCerca ? posadaCerca.d : 1e9;
  const dm = near ? near.d : 1e9;"""
    nuevo = """  if(pvpTecla()) return;          // challenge or accept a duel with another player
  const dp = posadaCerca ? posadaCerca.d : 1e9;
  const dm = near ? near.d : 1e9;"""
    assert viejo in out, "ancla tecla E"
    return out.replace(viejo, nuevo, 1)


def _tick(out):
    viejo = "  if(G.inDuel) tickDuelo(dt);"
    nuevo = "  if(G.inDuel) tickDuelo(dt);\n  pvpTick(dt);"
    assert viejo in out, "duel tick anchor"
    return out.replace(viejo, nuevo, 1)


def _bloque(out):
    ancla = "// E key: challenge the nearby creature"
    assert ancla in out, "ancla bloque"
    return out.replace(ancla, BLOQUE.strip() + "\n\n" + ancla, 1)


def post_patch(out):
    return out

#!/usr/bin/env python3
"""Real other players: presence over WebSocket.

The world used to be full of filler bots, and they were removed precisely because
"only real players enter the world". But with no live channel, each player
saw their own world: two different codes = two parallel games.

Here a WebSocket is opened against the Worker (`/reino/<zona>`, one room per
domain) and the position is sent five times per second. The Worker relays it to
the others, who show up with their real character, their name and their dot on
the minimap. Changing zone means changing room; when the connection drops it
retries with increasing backoff.

The save code is the identity and the code is a secret: it does not ride the
WebSocket URL — the first message of every connection
({t:'hola', c:<code>, tok:<token?>}) carries both ([P0#17]+[P0#18]): the code
and the room's minted proof together. An old server that ignores `hola` still
works: it answers with an ephemeral id and presence degrades (unstable id)
instead of breaking. A server refused with 4001 clears its stored token and
backs off: the room is not ours to hammer.

The server does not know who you are beyond the name you typed: your presence
identity is an id derived from the code. Proof of possession ([P0#18]): the
room mints a secret the first time the code claims its avatar; the client
keeps it in localStorage (never inside the save) and presents it in that same
first message. A second client that only knows the code stays mute: the
avatar of whoever is playing is not up for grabs.
"""

ANCHOR = "// ---------------- portal ----------------"

BLOCK = r'''// ---------------- other players (live presence) ----------------
// One room in the Worker. First the token proves who we are (hola); the room
// answers 'yo' and from then on only what arrives is drawn.
const remotos = new Map();       // ephemeral id -> remote player
const cachePj = new Map();       // character -> glb promise (loaded once)
let wsReino = null, wsEspera = 0, reinoProx = 0, miIdReino = null;

// the room's proof of possession ([P0#18]): keyed by code, kept in its own
// store so it never travels inside the save payload
function tokenReino(code){
  let t;
  try{ t = JSON.parse(localStorage['ccarf_reino_tok'] || '{}'); }catch(e){}
  return t && t[code] || '';
}
function guardarTokenReino(code, tok){
  if(!code || !tok) return;
  let t;
  try{ t = JSON.parse(localStorage['ccarf_reino_tok'] || '{}'); }catch(e){}
  t = t || {};
  t[code] = tok;
  try{ localStorage['ccarf_reino_tok'] = JSON.stringify(t); }catch(e){}
}
function borrarTokenReino(code){
  let t;
  try{ t = JSON.parse(localStorage['ccarf_reino_tok'] || '{}'); }catch(e){}
  if(t && t[code]){
    delete t[code];
    try{ localStorage['ccarf_reino_tok'] = JSON.stringify(t); }catch(e){}
  }
}

function escalaAltura(a){ return a === 'bajo' ? .9 : a === 'alto' ? 1.1 : 1; }
function modeloDe(id){
  const k = PERSONAJES.some(p=> p.id === id) ? id : PERSONAJES[0].id;
  if(!cachePj.has(k)){
    const pj = PERSONAJES.find(p=> p.id === k);
    cachePj.set(k, loader.loadAsync(pj.src).catch(e=>{ console.warn('remoto sin modelo', pj.src, e); return null; }));
  }
  return cachePj.get(k);
}

async function crearRemoto(a){
  if(!a || remotos.has(a.id)) return;
  const g = await modeloDe(a.personaje);
  if(!g || remotos.has(a.id) || !jugando) return;

  const root = skeletonClone(g.scene);
  root.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(root);
  const talla = bb.max.y - bb.min.y;
  const base = (isFinite(talla) && talla > .01) ? 1.72 / talla : 1;
  root.traverse(o=>{ if(o.isMesh){ o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false; } });
  root.scale.setScalar(base * escalaAltura(a.altura));

  const pick = (x, y)=> clipBy(g.animations, x) || (y && clipBy(g.animations, y)) || g.animations[0];
  const mixer = new THREE.AnimationMixer(root);
  const acts = {
    idle: mixer.clipAction(pick('Idle')),
    walk: mixer.clipAction(pick('Walking', 'Walk')),
    run:  mixer.clipAction(pick('Running', 'Run')),
  };
  acts.idle.play();

  const el = document.createElement('div');
  el.className = 'tag';
  el.textContent = a.nombre;
  el.style.color = '#9fd2ff';
  document.body.appendChild(el);

  const pl = {
    name: a.nombre, id: a.id, isMe: false,
    root, mixer, acts, cur: 'idle', el,
    pos: new THREE.Vector3(a.px, 0, a.pz),
    destino: new THREE.Vector3(a.px, 0, a.pz),
    heading: a.r || 0, rumbo: a.r || 0, hp: a.hp, lvl: a.lvl,
  };
  root.rotation.y = pl.heading + GIRO;
  root.position.set(a.px, h(a.px, a.pz), a.pz);
  scene.add(root);

  players.push(pl);
  pl.dot = makeDot('#9fd2ff', 6);
  dots.push(pl.dot);                 // the minimap indexes by position: it stays aligned
  remotos.set(a.id, pl);
  toast2(a.nombre + ' anda por el reino');
}

function quitarRemoto(id){
  const pl = remotos.get(id);
  if(!pl) return;
  remotos.delete(id);
  const i = players.indexOf(pl);
  if(i >= 0){ players.splice(i, 1); dots.splice(i, 1); }
  scene.remove(pl.root);
  try{ pl.mixer.stopAllAction(); }catch(e){}
  pl.root.traverse(o=>{ if(o.geometry) o.geometry.dispose(); });
  pl.el.remove();
  if(pl.dot) pl.dot.remove();
}

function reinoEnviar(ws){
  if(!ws || ws.readyState !== 1) return;
  ws.send(JSON.stringify({
    t: 'pos',
    px: Math.round(me.pos.x * 10) / 10,
    pz: Math.round(me.pos.z * 10) / 10,
    r: Math.round(me.heading * 100) / 100,
    hp: Math.round(G.hp), lvl: G.lvl,
  }));
}

function reinoCerrar(){
  const w = wsReino;
  wsReino = null;
  miIdReino = null;                  // next connection proofs from zero
  remotos.forEach((pl, id)=> quitarRemoto(id));
  if(w){ try{ w.close(); }catch(e){} }
}

function reinoConectar(){
  const s = leerSync();
  if(!s || !s.code) return;                    // no code, nobody to present
  const zn = zoneAt(me.pos.x, me.pos.z);
  const q = new URLSearchParams({
    z: zn ? zn.id : 0,
    n: me.nombre || 'errante', p: personajeElegido, a: alturaElegida,
    px: Math.round(me.pos.x), pz: Math.round(me.pos.z),
    r: me.heading, hp: Math.round(G.hp), lvl: G.lvl,
  });
  const url = RPGBASE.replace(/^http/, 'ws') + '/reino/0?' + q.toString();
  let ws;
  try{ ws = new WebSocket(url); }catch(e){ return; }
  wsReino = ws;
  ws.onopen = ()=>{
    wsEspera = 0;
    // one first message carries the whole identity and the proof
    // ([P0#17]+[P0#18]): the code never rides the URL, and the token — empty
    // when this browser never claimed the code (the room mints then and
    // hands it back) — proves possession.
    try{ ws.send(JSON.stringify({ t: 'hola', c: s.code, tok: tokenReino(s.code) })); }catch(e){}
  };
  ws.onmessage = ev=>{
    let d; try{ d = JSON.parse(ev.data); }catch(e){ return; }
    if(!miIdReino && d.t !== 'yo') return;      // before the proof grants an id, nothing draws
    if(d.t === 'yo'){
      miIdReino = d.id;
      if(d.tok) guardarTokenReino(s.code, d.tok);   // minted: keep it out of the save
      return;
    }
    if(d.id && d.id === miIdReino){          // it is me: I never draw myself
      if(d.t === 'bye') quitarRemoto(d.id);
      return;
    }
    if(d.t === 'join') crearRemoto(d);
    else if(d.t === 'pos'){
      const pl = remotos.get(d.id);
      if(!pl) return;
      pl.destino.set(d.px, 0, d.pz);
      pl.rumbo = d.r || 0; pl.hp = d.hp; pl.lvl = d.lvl;
    }
    else if(d.t === 'bye') quitarRemoto(d.id);
  };
  ws.onclose = ev=>{
    if(wsReino !== ws) return;
    wsReino = null;
    remotos.forEach((pl, id)=> quitarRemoto(id));
    if(!jugando) return;
    wsEspera = Math.min(15000, wsEspera ? wsEspera * 2 : 1000);
    if(ev && ev.code === 4001){              // refused: the token was not honoured
      borrarTokenReino(s.code);              // next try re-claims fresh
      wsEspera = 20000;                      // and stays away: the room is not ours to hammer
    }
    setTimeout(()=>{ if(jugando && !wsReino) reinoConectar(); }, wsEspera);
  };
  ws.onerror = ()=>{ try{ ws.close(); }catch(e){} };
}

// called every frame, before moving the players
function reinoTick(dt){
  if(!jugando) return;
  if(!wsReino && !wsEspera && performance.now() > reinoProx) reinoConectar();

  const ahora = performance.now();
  // we only speak after the room granted our identity ('yo')
  if(miIdReino && wsReino && wsReino.readyState === 1 && ahora - reinoProx > 200){
    reinoProx = ahora;
    reinoEnviar(wsReino);
  }
  if(!remotos.size) return;
  remotos.forEach(pl=>{
    pl.pos.lerp(pl.destino, Math.min(1, dt * 10));
    const falta = pl.pos.distanceTo(pl.destino);
    setClip(pl, falta > .25 ? 'walk' : 'idle');
    if(falta > .05){
      const want = Math.atan2(pl.destino.x - pl.pos.x, pl.destino.z - pl.pos.z) + Math.PI;
      pl.heading = turnTo(pl.heading, want, dt, 10);
    } else if(pl.rumbo != null){
      pl.heading = turnTo(pl.heading, pl.rumbo, dt, 8);
    }
    pl.root.rotation.y = pl.heading + GIRO;
  });
}

addEventListener('pagehide', ()=> reinoCerrar());

// debug surface (the module exposes nothing globally)
if(typeof window !== 'undefined'){
  (window.__dbg = window.__dbg || {}).reino = {
    remotos, get ws(){ return wsReino; }, conectar: reinoConectar, cerrar: reinoCerrar,
    get yo(){ return miIdReino; },
  };
}

'''

TICK_OLD = """  players.forEach(pl=>{
    pl.root.position.set(pl.pos.x, h(pl.pos.x, pl.pos.z), pl.pos.z);
    pl.mixer.update(dt);
  });"""
TICK_NEW = """  reinoTick(dt);                      // other players: interpolate and notify

  players.forEach(pl=>{
    pl.root.position.set(pl.pos.x, h(pl.pos.x, pl.pos.z), pl.pos.z);
    pl.mixer.update(dt);
  });"""

# coming back to the realm means reconnecting (the room may have changed)
ENTRAR_OLD = """  if (!leerSync() || !leerSync().code) asegurarCodigo();
  guardarPartida();
  alEntrar = null;"""
ENTRAR_NEW = """  if (!leerSync() || !leerSync().code) asegurarCodigo();
  guardarPartida();
  miIdReino = null;                   // on entry, presence at zero
  alEntrar = null;"""


def apply(html):
    for anchor, name in ((ANCHOR, "portal"), (TICK_OLD, "bucle"), (ENTRAR_OLD, "entrada")):
        n = html.count(anchor)
        if n != 1:
            raise ValueError(f"ancla ambigua ({n}): {name}")
    html = html.replace(ANCHOR, BLOCK + ANCHOR, 1)
    html = html.replace(TICK_OLD, TICK_NEW, 1)
    html = html.replace(ENTRAR_OLD, ENTRAR_NEW, 1)
    return html


if __name__ == "__main__":
    import pathlib
    p = pathlib.Path("demo/ccarf-arena-demo.html")
    p.write_text(apply(p.read_text()))
    print("presence applied")

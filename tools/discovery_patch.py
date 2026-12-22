#!/usr/bin/env python3
"""Discovery ([P1#37]): "N players nearby" on the HUD, and a challenge by name.

The room already knows who is proven and in which zone ([P0#18] gave presence
its proof of possession). What it did not publish is the *number* of people
around: this patch paints it (`{"t":"cerca","n"}`) and opens a small panel so a
player can challenge by TYPED NAME instead of only clicking the avatar in front
of them. The name is resolved by the Durable Object (same zone, level window);
the client never receives a roster, an id list or anybody's coordinates.

What it touches:

  * the HUD: one row `● N cerca` under the name/claudes line, which is also the
    door to the panel;
  * a panel `#busca` (name field + RETAR) that sends {"t":"reto","n":...};
  * the presence socket: `pos` now carries the zone, and the dispatch handles
    `cerca` and `retoNo`;
  * two guards so typing a name does not trigger E or the 1/2 slots.
"""

CSS = """  /* ---------- discovery: N nearby + challenge by name ---------- */
  #hNear{display:flex;align-items:center;gap:6px;align-self:flex-start;font:inherit;font-size:10px;
         letter-spacing:.14em;text-transform:uppercase;cursor:pointer;color:#d8cbb0;
         background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.14);
         border-radius:8px;padding:4px 8px}
  #hNear:hover{color:#f0e6ca;border-color:rgba(212,172,86,.55)}
  #hNear i{display:block;width:7px;height:7px;border-radius:50%;background:#7fd18a;
           box-shadow:0 0 6px rgba(127,209,138,.75)}
  #hNear.vacio i{background:#6b6459;box-shadow:none}
  #hNear b{font-weight:600;font-variant-numeric:tabular-nums}
  #busca{position:fixed;left:18px;top:132px;z-index:38;display:none;width:238px;
         padding:11px 12px 12px;border-radius:10px;background:rgba(14,12,10,.94);
         border:1px solid rgba(169,140,68,.45);box-shadow:0 12px 30px rgba(0,0,0,.55)}
  #busca.on{display:block}
  #busca b{display:block;font-size:10px;letter-spacing:.16em;text-transform:uppercase;
           color:#e6dcc4;margin-bottom:3px}
  #busca p{margin:0 0 8px;font-size:10px;line-height:1.35;color:#a99d86}
  #busca input{width:100%;box-sizing:border-box;padding:6px 8px;border-radius:7px;
               border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);
               color:#f2e9d6;font:inherit;font-size:11px;letter-spacing:.06em}
  #busca input:focus{outline:none;border-color:rgba(212,172,86,.65)}
  #busca .bb{display:flex;gap:7px;margin-top:9px}
  #busca button{font:inherit;font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;
                cursor:pointer;padding:6px 10px;border-radius:7px;
                border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#cbbfa6}
  #busca button.pri{color:#20180a;background:#d4b25e;border-color:#e4c77e;font-weight:600}
  @media(max-width:720px){#busca{width:calc(100vw - 36px)}}
"""

HUD_OLD = """  <div id="zone">D1 · AGENTES</div>"""
HUD_NEW = """  <button id="hNear" title="jugadores cerca · retar por nombre"><i></i><b id="hNearN">0</b><span>cerca</span></button>
  <div id="zone">D1 · AGENTES</div>"""

PANEL_OLD = """<div id="log"><div id="logIn"></div></div>"""
PANEL_NEW = """<div id="busca">
  <b>retar por nombre</b>
  <p>solo rivales de tu zona a tu nivel o uno de diferencia</p>
  <input id="buscaN" maxlength="16" autocomplete="off" spellcheck="false" placeholder="nombre del rival">
  <div class="bb"><button class="pri" id="buscaOk">RETAR</button><button id="buscaNo">cerrar</button></div>
</div>
<div id="log"><div id="logIn"></div></div>"""

JS = r"""// ---------------- discovery: who is around, and a challenge by name ----------------
// The room sends {"t":"cerca","n"}: how many OTHER proven players stand in my
// zone ([P1#37]). It is a number and nothing else — no ids, no positions — so
// the HUD can show it without telling anybody where the others are. A typed
// name travels to the room too: the object resolves it (same zone, level
// window) and answers either with a challenge for that player or with the one
// uniform {"t":"retoNo"}, never with a roster.
let cercaN = 0;
let discoveryListo = false;          // the wiring waits for the HUD and for $ (TDZ)

function cercaPintar(n){
  const q = Math.round(Number(n));
  cercaN = Math.max(0, Number.isFinite(q) ? q : 0);
  const num = $('hNearN'); if(num) num.textContent = cercaN;
  const btn = $('hNear');  if(btn) btn.classList.toggle('vacio', cercaN === 0);
}

// the zone we announce: the module already has zonaActual() (errors_patch);
// the room counts the neighbourhood from it, not from a distance to anybody

function buscaAbrir(on){
  const p = $('busca'); if(!p) return;
  p.classList.toggle('on', !!on);
  if(!on) return;
  const i = $('buscaN');
  if(i){ i.value = ''; setTimeout(()=>{ try{ i.focus(); }catch(e){} }, 0); }
}

function buscaRetar(){
  const i = $('buscaN');
  const n = String((i && i.value) || '').trim().replace(/\s+/g, ' ').slice(0, 16);
  if(n.length < 2){ toast2('escribe el nombre del rival'); return; }
  buscaAbrir(false);
  pvpEnviar({ t: 'reto', n });
  toast2('retas a ' + n + ' — espera su respuesta');
}

// one entry point for the socket dispatch
function discoveryRecibir(d){
  if(!d) return false;
  if(d.t === 'cerca'){ cercaPintar(d.n); return true; }
  if(d.t === 'retoNo'){
    // nothing left the room: unknown name, another zone or a level out of the
    // window answer the same thing, so this line never confirms who is online
    toast2('no hay ningún rival así en tu zona y a tu nivel');
    return true;
  }
  return false;
}

function discoveryWiring(){
  if(discoveryListo) return;
  const btn = $('hNear'); if(!btn) return;    // the HUD is painted by now
  discoveryListo = true;
  btn.onclick = ()=>{ const p = $('busca'); buscaAbrir(!(p && p.classList.contains('on'))); };
  const ok = $('buscaOk');  if(ok) ok.onclick = ()=> buscaRetar();
  const no = $('buscaNo');  if(no) no.onclick = ()=> buscaAbrir(false);
  const inp = $('buscaN');
  if(inp) inp.onkeydown = ev=>{
    if(ev.key === 'Enter'){ ev.preventDefault(); ev.stopPropagation(); buscaRetar(); }
    else if(ev.key === 'Escape'){ ev.stopPropagation(); buscaAbrir(false); }
  };
  addEventListener('keydown', ev=>{
    if(ev.key !== 'Escape') return;
    const p = $('busca');
    if(p && p.classList.contains('on')) buscaAbrir(false);
  });
  cercaPintar(cercaN);
}

try{ (window.__dbg = window.__dbg || {}).discovery = {
  cercaPintar, discoveryRecibir, buscaRetar, buscaAbrir, wiring: discoveryWiring,
  get n(){ return cercaN; }
}; }catch(e){}
"""

# the position we announce now says which zone we are in: the room counts the
# neighbourhood from it, not from a distance to anybody
POS_OLD = """  ws.send(JSON.stringify({
    t: 'pos',
    px: Math.round(me.pos.x * 10) / 10,
    pz: Math.round(me.pos.z * 10) / 10,
    r: Math.round(me.heading * 100) / 100,
    hp: Math.round(G.hp), lvl: G.lvl,
  }));"""
POS_NEW = """  ws.send(JSON.stringify({
    t: 'pos',
    px: Math.round(me.pos.x * 10) / 10,
    pz: Math.round(me.pos.z * 10) / 10,
    r: Math.round(me.heading * 100) / 100,
    hp: Math.round(G.hp), lvl: G.lvl, z: zonaActual(),
  }));"""

# the socket: two new messages, on their own lines (the shared dispatch line is
# an anchor other stories build on, so it is never rewritten)
DISPATCH_OLD = "    if(d.t === 'join') crearRemoto(d);"
DISPATCH_NEW = ("    if(d.t === 'cerca' || d.t === 'retoNo'){ discoveryRecibir(d); return; }\n"
                "    if(d.t === 'join') crearRemoto(d);")

# leaving the room empties the neighbourhood: zero, never the last number
CERRAR_OLD = """function reinoCerrar(){
  const w = wsReino;"""
CERRAR_NEW = """function reinoCerrar(){
  cercaPintar(0);                    // out of the realm: nobody is around
  const w = wsReino;"""

CIERRE_OLD = """  ws.onclose = ev=>{
    if(wsReino !== ws) return;
    wsReino = null;"""
CIERRE_NEW = """  ws.onclose = ev=>{
    if(wsReino !== ws) return;
    wsReino = null;
    cercaPintar(0);                    // the socket is gone: the number too"""

# typing a name must not walk, nor spend a duel/escape slot
TECLA_E_OLD = """addEventListener('keydown', e=>{
  if(e.code !== 'KeyE') return;
  if(!jugando) return;"""
TECLA_E_NEW = """addEventListener('keydown', e=>{
  if(e.code !== 'KeyE') return;
  if(!jugando || enCampo(e.target)) return;   // writing a name is not a key command"""

TECLA_12_OLD = """addEventListener('keydown', function(ev){
  if(ev.key === '1' || ev.key === '2'){"""
TECLA_12_NEW = """addEventListener('keydown', function(ev){
  if(enCampo(ev.target)) return;              // the name field owns the keys
  if(ev.key === '1' || ev.key === '2'){"""

# the frame loop is the one place that runs after the module (and $) is ready:
# the HUD line gets its handlers there, once
TICK_OLD = """function reinoTick(dt){
  if(!jugando) return;"""
TICK_NEW = """function reinoTick(dt){
  if(!jugando) return;
  discoveryWiring();                 // the HUD line gets its handlers once"""


def apply(out):
    for anchor, name in ((HUD_OLD, "hud"), (PANEL_OLD, "panel"), (POS_OLD, "pos"),
                         (DISPATCH_OLD, "dispatch"), (CERRAR_OLD, "cerrar"),
                         (CIERRE_OLD, "cierre"), (TECLA_E_OLD, "tecla E"),
                         (TECLA_12_OLD, "teclas 1/2"), (TICK_OLD, "reinoTick")):
        n = out.count(anchor)
        if n != 1:
            raise ValueError(f"ancla ambigua ({n}): {name}")

    # the panel styles go last, after the HUD's
    out = out.replace("</style>", CSS + "</style>", 1)
    out = out.replace(HUD_OLD, HUD_NEW, 1)
    out = out.replace(PANEL_OLD, PANEL_NEW, 1)
    out = out.replace(POS_OLD, POS_NEW, 1)
    out = out.replace(DISPATCH_OLD, DISPATCH_NEW, 1)
    out = out.replace(CERRAR_OLD, CERRAR_NEW, 1)
    out = out.replace(CIERRE_OLD, CIERRE_NEW, 1)
    out = out.replace(TECLA_E_OLD, TECLA_E_NEW, 1)
    out = out.replace(TECLA_12_OLD, TECLA_12_NEW, 1)
    out = out.replace(TICK_OLD, TICK_NEW, 1)

    # the block itself: right before the portal, after presence's block
    ancla = "// ---------------- portal ----------------"
    if out.count(ancla) != 1:
        raise ValueError(f"ancla ambigua ({out.count(ancla)}): portal")
    out = out.replace(ancla, JS + "\n" + ancla, 1)
    return out


if __name__ == "__main__":
    import pathlib
    p = pathlib.Path("demo/ccarf-arena-demo.html")
    p.write_text(apply(p.read_text()))
    print("discovery applied")

"""Daily challenge: one seeded challenge per UTC day, with a streak ([P1#36]).

The challenge is a pure function of the date: five questions, one per domain,
picked by a mulberry32 seeded with the FNV-1a hash of `YYYY-MM-DD` (UTC), so
every player on the same day sees the same five and tomorrow sees others.
Nothing about the challenge is stored.

What has to survive a browser change is the streak, and that lives on the
server (sync/worker.js, `GET/POST /reto/<code>`), keyed by the player's code:
this module only reads it, paints it and posts the completion. The day the
client plays is the day it asks the server to mark, and the server refuses any
day but its own — so moving the system clock shows another challenge but
cannot make it count, and the same day completed twice is `nueva:false`.

UI: one small slot in the action bar (the star), a modal in the same visual
grammar as the settings card, and the duel card reused for the challenge
(`kind === 'daily'`).
"""

CSS = r"""
/* ---------- daily challenge ([P1#36]) ---------- */
#barra .b.reto{
  border-color:#8a6a2a; background:linear-gradient(180deg,#3a2f18,#1d180d)
}
#barra .b.reto .gl{ color:#f2d27a }
#barra .b.reto.done{
  border-color:rgba(106,138,90,.8); background:linear-gradient(180deg,#22301f,#121a11)
}
#barra .b.reto.done .gl{ color:#a8d8b0 }
#daily{
  position:fixed; inset:0; z-index:64; display:none;
  align-items:center; justify-content:center; padding:20px;
  background:rgba(4,6,10,.78); backdrop-filter:blur(3px)
}
#daily.on{ display:flex }
#daily .dw{
  width:min(430px,94vw); box-sizing:border-box; color:#cfc4ab;
  background:linear-gradient(180deg,#161b26,#0e1219);
  border:1px solid rgba(200,162,74,.5); border-radius:12px; overflow:hidden;
  box-shadow:0 24px 60px rgba(0,0,0,.65)
}
#daily .dhead{
  display:flex; align-items:center; justify-content:space-between;
  padding:12px 16px; border-bottom:1px solid rgba(200,162,74,.22);
  font-size:10px; letter-spacing:.18em; text-transform:uppercase; color:#c79a1f
}
#daily .dhead button{
  background:none; border:0; color:#a29a86; font:inherit; font-size:16px;
  line-height:1; cursor:pointer; padding:0 4px
}
#daily .dhead button:hover{ color:#f2e3b6 }
#daily .dbody{ padding:14px 18px 18px }
#daily .ddia{
  margin:0 0 10px; font-size:11px; letter-spacing:.14em; color:#7f9bb5
}
#daily .dlin{ margin:0 0 9px; font-size:12.5px; line-height:1.6 }
#daily .dlin b{ color:#ecd9a5 }
#daily .draya{ display:flex; gap:6px; margin:2px 0 12px }
#daily .draya i{
  flex:1; height:6px; border-radius:3px;
  background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.09)
}
#daily .draya i.on{
  background:linear-gradient(90deg,#b98c1c,#e2c46f); border-color:#e0b64a
}
#daily .dgo{
  width:100%; margin-top:4px; font:inherit; font-size:11px; letter-spacing:.16em;
  text-transform:uppercase; padding:11px 16px; border-radius:8px; cursor:pointer;
  background:rgba(200,162,74,.18); border:1px solid #d4ac56; color:#f2e3b6
}
#daily .dgo:hover:not(:disabled){ border-color:#e0b64a; color:#f6e9c8 }
#daily .dgo:disabled{
  opacity:.42; cursor:default; border-color:rgba(212,172,86,.35); color:#a89f8b
}
body.tactil #barra .b.reto{ min-width:44px; min-height:44px }
body.tactil #daily .dgo{ min-height:44px }
body.tactil #daily .dhead button{ min-width:44px; min-height:44px }
"""

HTML = r"""
<div id="daily"><div class="dw">
  <div class="dhead"><span>reto diario</span><button id="rdClose" title="cerrar">&times;</button></div>
  <div class="dbody">
    <p class="ddia" id="rdFecha"></p>
    <p class="dlin" id="rdRacha"></p>
    <div class="draya" id="rdDias"></div>
    <p class="dlin" id="rdEstado"></p>
    <p class="dlin" id="rdNota">una pregunta de cada dominio &middot; cinco en total &middot; el d&iacute;a cambia a las 00:00 UTC</p>
    <button class="dgo" id="rdGo">empezar el reto</button>
  </div>
</div></div>
"""

JS = r"""
// ================= daily challenge [P1#36] =================
// The challenge is a function of the day, so it is the same for everyone; the
// streak is the server's (GET/POST /reto/<code>), so it survives a browser.
const RETO_N = 5;
const RETO_KEY = 'ccarf_reto_v1:';
const RETO = { dia:'', hecho:false, racha:0, ayer:'', error:'', codigo:'' };

function retoDia(ms){
  const d = new Date(ms == null ? Date.now() : Number(ms));
  return d.toISOString().slice(0, 10);          // YYYY-MM-DD, UTC
}
function retoSemilla(dia){
  let h = 2166136261 >>> 0;                     // FNV-1a of the day string
  const s = String(dia);
  for(let i = 0; i < s.length; i++){ h ^= s.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
  return h >>> 0;
}
function retoAzar(semilla){                     // mulberry32
  let a = semilla >>> 0;
  return function(){
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
// One question per domain, always D1..D5: the daily covers the whole exam, and
// the same day gives the same five to every player.
function retoPreguntas(dia){
  const rnd = retoAzar(retoSemilla(dia));
  const out = [];
  for(let d = 1; d <= RETO_N; d++){
    const banco = POOL.filter(function(c){ return c.d === String(d); });
    if(!banco.length) continue;
    out.push(banco[Math.floor(rnd() * banco.length) % banco.length]);
  }
  return out;
}
function retoCodigo(){
  try{ const s = leerSync(); return (s && s.code) || ''; }catch(e){ return ''; }
}
function retoCargar(){
  RETO.codigo = retoCodigo();
  if(!RETO.codigo) return;
  try{
    const o = JSON.parse(localStorage.getItem(RETO_KEY + RETO.codigo) || 'null');
    if(!o) return;
    RETO.racha = o.racha | 0;
    if(o.dia === retoDia()){ RETO.dia = o.dia; RETO.hecho = !!o.hecho; RETO.ayer = o.ayer || ''; }
  }catch(e){}
}
function retoGuardar(){
  if(!RETO.codigo) return;
  try{
    localStorage.setItem(RETO_KEY + RETO.codigo, JSON.stringify({
      dia: RETO.dia, hecho: RETO.hecho, racha: RETO.racha, ayer: RETO.ayer
    }));
  }catch(e){}
}
function retoPintar(){
  const dia = RETO.dia || retoDia();
  const racha = RETO.racha | 0;
  // singular and plural are picked before the sink so the copy is one word per
  // node for the translator (the two literals never merge into 'díadías')
  const etiqueta = racha === 1 ? 'día' : 'días';
  const fecha = $('rdFecha');
  if(fecha) fecha.textContent = dia + ' · UTC';
  const fila = $('rdRacha');
  if(fila) fila.innerHTML = 'racha: <b>' + racha + '</b> ' + etiqueta;
  const tiras = $('rdDias');
  if(tiras){
    let html = '';
    for(let i = 0; i < 7; i++) html += '<i class="' + (i < Math.min(7, racha) ? 'on' : '') + '"></i>';
    tiras.innerHTML = html;
  }
  const estado = $('rdEstado');
  if(estado){
    estado.textContent = RETO.error ? 'sin conexión con el servidor: la racha no se puede comprobar'
      : RETO.hecho ? 'hecho hoy · vuelve mañana'
      : 'te falta el reto de hoy';
  }
  // the bar slot first: its class token is not copy, and keeping it out of the
  // button's string window keeps the i18n checker honest
  const b = $('bDaily');
  if(b){
    b.classList.toggle('done', !!RETO.hecho && !RETO.error);
    b.title = RETO.error ? 'reto diario · sin conexión'
      : RETO.hecho ? 'reto diario · hecho hoy' : 'reto diario · pendiente';
    b.disabled = !!(typeof G !== 'undefined' && G && G.inDuel);
  }
  const go = $('rdGo');
  if(go){
    go.disabled = !!RETO.error || !!RETO.hecho || !RETO.codigo;
    go.textContent = RETO.hecho ? 'hecho por hoy' : 'empezar el reto';
  }
}
async function retoSincronizar(){
  RETO.codigo = retoCodigo();
  if(!RETO.codigo) return;
  try{
    const r = await fetch(RPGBASE + '/reto/' + RETO.codigo,
      { headers: { 'x-dev': devId() }, cache: 'no-store' });
    if(!r.ok) throw new Error('http ' + r.status);
    const j = await r.json();
    RETO.dia = j.dia || retoDia();
    RETO.hecho = !!j.hecho;
    RETO.racha = j.racha | 0;
    RETO.ayer = j.ayer || '';
    RETO.error = '';
    retoGuardar();
  }catch(e){
    RETO.error = 'sin conexion';
  }
  retoPintar();
}
async function retoCompletar(dia){
  RETO.codigo = retoCodigo();
  if(!RETO.codigo){
    toast2('sin código de jugador el reto no se puede registrar');
    return false;
  }
  try{
    const r = await fetch(RPGBASE + '/reto/' + RETO.codigo, {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-dev': devId() },
      body: JSON.stringify({ dia: String(dia || retoDia()) })
    });
    if(!r.ok) throw new Error('http ' + r.status);
    const j = await r.json();
    RETO.dia = j.dia || String(dia || retoDia());
    RETO.hecho = !!j.hecho;
    RETO.racha = j.racha | 0;
    RETO.error = '';
    retoGuardar();
    if(j.nueva){
      darExp(25); G.coins += 3;
      try{ syncHUD(); }catch(e){}
      toast2('reto diario completado · racha ' + RETO.racha);
    } else {
      toast2('el reto de hoy ya estaba hecho · racha ' + RETO.racha);
    }
    try{ evEnviar('reto_diario', [j.nueva ? 1 : 0, RETO.racha], [RETO.dia]); }catch(e){}
    retoPintar();
    return true;
  }catch(e){
    RETO.error = 'sin conexion';
    toast2('no se pudo registrar el reto: sin conexión');
    retoPintar();
    return false;
  }
}
function retoAbrir(){
  const k = $('daily');
  if(!k) return;
  k.classList.add('on');
  retoCargar();
  retoPintar();
  retoSincronizar();
}
function retoCerrar(){ const k = $('daily'); if(k) k.classList.remove('on'); }
function retoEmpezar(){
  retoCargar();
  retoPintar();
  if(RETO.hecho){ toast2('el reto de hoy ya está hecho'); return false; }
  if(RETO.error){ toast2('sin conexión: el reto no se puede registrar ahora'); return false; }
  if(typeof G !== 'undefined' && (G.inDuel || G.dead)) return false;
  const preguntas = retoPreguntas(retoDia());
  if(preguntas.length < RETO_N){ toast2('el reto de hoy no está disponible'); return false; }
  retoCerrar();
  empezarDuelo('daily', { name: 'Reto diario', reto: true });
  return true;
}
try{
  window.__reto = {
    dia: retoDia, preguntas: retoPreguntas, estado: function(){ return RETO; },
    sincronizar: retoSincronizar, completar: retoCompletar, pintar: retoPintar,
    abrir: retoAbrir, cerrar: retoCerrar, empezar: retoEmpezar,
  };
}catch(e){}
"""


def _sub(out, old, new, label):
    if out.count(old) != 1:
        raise SystemExit('daily_patch: %s -> %d coincidencias' % (label, out.count(old)))
    return out.replace(old, new)


def apply(out: str) -> str:
    out = _sub(out, '</style>', CSS + '</style>', 'css')
    out = _sub(out, '<button class="b lit" id="bConf"',
               '<button class="b lit reto" id="bDaily" title="reto diario"><span class="gl">&#9733;</span></button>\n'
               '  <button class="b lit" id="bConf"', 'boton')
    out = _sub(out, '<div id="keys"><div class="kw">', HTML + '<div id="keys"><div class="kw">', 'html')
    out = _sub(out, 'function pestanaKeys(cual){', JS + '\nfunction pestanaKeys(cual){', 'js')

    # the panel's own wiring (not in the payload: the payload stays free of timers)
    out = _sub(out, 'barraTick();\nrestaurarLog();',
               'barraTick();\nrestaurarLog();\n'
               "try{ retoCargar(); retoPintar(); }catch(e){}\n"
               "setTimeout(function(){ try{ retoSincronizar(); }catch(e){} }, 2500);\n"
               "setInterval(function(){ try{ retoSincronizar(); }catch(e){} }, 60000);\n"
               "try{\n"
               "  var rdAbrir = $('bDaily'); if(rdAbrir) rdAbrir.onclick = function(){ retoAbrir(); };\n"
               "  var rdCerrar = $('rdClose'); if(rdCerrar) rdCerrar.onclick = function(){ retoCerrar(); };\n"
               "  var rdGo = $('rdGo'); if(rdGo) rdGo.onclick = function(){ retoEmpezar(); };\n"
               "  var rdPanel = $('daily');\n"
               "  if(rdPanel) rdPanel.onclick = function(e){ if(e.target && e.target.id === 'daily') retoCerrar(); };\n"
               "}catch(e){}",
               'arranque')

    # the challenge itself: its own five questions, its own result, no foe
    out = _sub(out,
               "  const nPreg = kind === 'pvp' ? 3 : Math.max(1, Math.min(3, (foe && foe.qs) || 3));\n"
               "  for(let i = 0; i < nPreg; i++){",
               "  const nPreg = kind === 'pvp' ? 3 : kind === 'daily' ? RETO_N\n"
               "    : Math.max(1, Math.min(3, (foe && foe.qs) || 3));\n"
               "  if(kind === 'daily'){ retoPreguntas(retoDia()).forEach(function(c){ preguntas.push(c); }); }\n"
               "  else for(let i = 0; i < nPreg; i++){",
               'reto-preguntas')
    out = _sub(out,
               "  $('dKind').textContent = kind==='pvp' ? 'duelo espejo' :\n"
               "    'criatura · ' + nPreg + (nPreg === 1 ? ' pregunta' : ' preguntas');",
               "  $('dKind').textContent = kind==='pvp' ? 'duelo espejo'\n"
               "    : kind==='daily' ? 'reto diario · ' + nPreg + ' preguntas'\n"
               "    : 'criatura · ' + nPreg + (nPreg === 1 ? ' pregunta' : ' preguntas');",
               'reto-cabecera')
    out = _sub(out, '  evPelea(kind, foe, dom, nPreg);',
               "  if(kind !== 'daily') evPelea(kind, foe, dom, nPreg);   // the funnel's first creature is a creature",
               'reto-evpelea')

    # the bar shows the challenge's progress, not the foe's life
    out = _sub(out,
               "  const foePct = D.kind==='pvp' ? 100 : Math.min(100, D.aciertos / D.necesarias * 100);",
               "  const foePct = D.kind==='daily' ? Math.min(100, D.aciertos / D.nPreg * 100)\n"
               "    : D.kind==='pvp' ? 100 : Math.min(100, D.aciertos / D.necesarias * 100);",
               'reto-barra')

    # answering: like a creature (a miss does not cost life) but without a foe
    out = _sub(out,
               "  if(D.kind === 'mob'){\n"
               "    if(acierto){ D.aciertos++; D.rondaRes[D.i]=1; }",
               "  if(D.kind === 'daily'){\n"
               "    if(acierto){ D.aciertos++; D.rondaRes[D.i] = 1; }\n"
               "    else { D.fallos++; D.rondaRes[D.i] = 0; }\n"
               "    $('dRes').innerHTML = (acierto?'<b>correcto.</b> ':'<b>fallo.</b> ') + c.w;\n"
               "    pintarDuelo();\n"
               "    setTimeout(()=>{\n"
               "      if(!D) return;\n"
               "      D.i++;\n"
               "      if(D.i >= D.nPreg) terminar(D.aciertos >= D.necesarias ? 'gana' : 'pierde');\n"
               "      else { pintarDuelo(); preguntar(); }\n"
               "    }, 1900);\n"
               "  } else if(D.kind === 'mob'){\n"
               "    if(acierto){ D.aciertos++; D.rondaRes[D.i]=1; }",
               'reto-responder')
    out = _sub(out,
               "  if(D.kind === 'mob'){\n"
               "    D.fallos++; D.rondaRes[D.i] = 0; herir(DMG.mob);",
               "  if(D.kind === 'daily'){\n"
               "    D.fallos++; D.rondaRes[D.i] = 0;\n"
               "    $('dRes').innerHTML = '<b>sin respuesta.</b> el tiempo se agotó — cuenta como fallo.';\n"
               "    pintarDuelo();\n"
               "    setTimeout(()=>{\n"
               "      if(!D) return;\n"
               "      D.i++;\n"
               "      if(D.i >= D.nPreg) terminar(D.aciertos >= D.necesarias ? 'gana' : 'pierde');\n"
               "      else { pintarDuelo(); preguntar(); }\n"
               "    }, PAUSA);\n"
               "  } else if(D.kind === 'mob'){\n"
               "    D.fallos++; D.rondaRes[D.i] = 0; herir(DMG.mob);",
               'reto-agotado')

    # closing: no EXP inside the duel (the server pays, once, when it says the
    # day is new), and the completion is posted when the outcome is known
    out = _sub(out,
               "  if(res === 'gana'){\n"
               "    if(d.kind === 'pvp'){ darExp(60); G.coins += 5; }",
               "  if(res === 'gana' && d.kind !== 'daily'){\n"
               "    if(d.kind === 'pvp'){ darExp(60); G.coins += 5; }",
               'reto-premio')
    out = _sub(out,
               "  $('dRes').innerHTML = lines[res];",
               "  $('dRes').innerHTML = d.kind === 'daily'\n"
               "    ? (res === 'gana'\n"
               "        ? '<b>reto diario completado.</b> ' + (d.aciertos || 0) + ' de ' + d.nPreg + ' correctas.'\n"
               "        : '<b>reto diario sin completar.</b> ' + (d.aciertos || 0) + ' de ' + d.nPreg +\n"
               "          ' correctas: puedes volver a intentarlo hoy.')\n"
               "    : lines[res];",
               'reto-lineas')
    out = _sub(out, "  if(res === 'muerte') setTimeout(()=>cerrarDuelo('muerte'), 1400);",
               "  if(res === 'muerte') setTimeout(()=>cerrarDuelo('muerte'), 1400);\n"
               "  if(d.kind === 'daily' && res === 'gana'){\n"
               "    try{ window.__reto && window.__reto.completar(retoDia()); }catch(e){}\n"
               "  }",
               'reto-completar')

    # the toast after closing knows what was just played
    out = _sub(out,
               "  toast2(res==='gana' ? 'duelo ganado' : res==='pierde' ? 'duelo perdido'\n"
               "        : res==='escapa' ? 'escapas del combate' : 'empate');",
               "  toast2((window.__rev && window.__rev.d && window.__rev.d.kind === 'daily')\n"
               "        ? (res==='gana' ? 'reto diario completado' : 'reto diario sin completar')\n"
               "        : res==='gana' ? 'duelo ganado' : res==='pierde' ? 'duelo perdido'\n"
               "        : res==='escapa' ? 'escapas del combate' : 'empate');",
               'reto-toast')
    return out

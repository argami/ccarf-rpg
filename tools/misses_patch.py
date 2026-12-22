"""Misses notebook: the questions you got wrong, kept beyond the 12-fight log.

The fight log (`tools/action_bar_patch.py`) keeps the last 12 fights in
localStorage. That is a history and it dies with the browser: a study game
needs the misses to come back with the player's code, which is the retention
mechanism flashcards already have.

So the notebook — one entry per wrong question, with how many times it was
missed and whether it has since been answered right — rides **in the save
payload** (`fallos`, bounded by `TOPE_FALLOS`). That earns the whole D1/rev/
outbox machinery of the save for free: no new table, no new route, no KV
write quota. It is mirrored to localStorage as well, so a reload with no
network still knows the misses before the save arrives.

Two surfaces come from this module:

- a note at the top of the fight log (`#logNota`) with the pending count and
  the `repasar` link — the review is still reached from the log, never from a
  dedicated button;
- the review modal (`#repaso`): it offers the most-missed question first,
  retires a question as soon as it is answered right (META_ACIERTOS = 1) and
  puts it back the moment it is missed again.

The payload field and its version step live in `tools/save_patch.py`
(`fallos`, v2 -> v3); the content nodes are added to the translator's
SIN_TOCAR list so the question text stays English in both languages.
"""

CSS = r"""
/* ---------- misses notebook: the note in the log ---------- */
#log .ln.nota{
  display:block; opacity:.9; color:#c9b98d;
  padding-bottom:2px; margin-bottom:3px;
  border-bottom:1px solid rgba(169,140,68,.22)
}
#log:hover .ln.nota{ opacity:1 }
#log .ln.nota b{ color:#efe4c9 }

/* ---------- misses notebook: the review modal ---------- */
#repaso{
  position:fixed; inset:0; z-index:63; display:none;
  align-items:center; justify-content:center; padding:20px;
  background:rgba(4,6,10,.78); backdrop-filter:blur(3px)
}
#repaso.on{ display:flex }
#repaso .rpw{
  width:min(620px,94vw); max-height:86vh; box-sizing:border-box;
  display:flex; flex-direction:column;
  background:linear-gradient(180deg,#161b26,#0e1219);
  border:1px solid rgba(200,162,74,.5); border-radius:12px;
  box-shadow:0 24px 60px rgba(0,0,0,.65); overflow:hidden
}
#repaso h2{
  margin:0; padding:16px 22px 10px; font-size:12px; letter-spacing:.2em;
  text-transform:uppercase; color:#e2b95e; font-weight:600;
  border-bottom:1px solid rgba(200,162,74,.22)
}
#repaso .rps{
  padding:12px 22px 14px; font-size:12.5px; line-height:1.7; color:#cfc4ab;
  border-bottom:1px solid rgba(200,162,74,.14)
}
#repaso .rps b{ color:#ecd9a5; font-weight:600 }
#repaso .rpcuerpo{ padding:14px 22px 6px; overflow-y:auto; overscroll-behavior:contain }
#repaso .rpq{ margin:0 0 12px; font-size:14px; line-height:1.55; color:#e6dcc4 }
#repaso .rpd{
  display:inline-block; margin-bottom:8px; font-size:9.5px; letter-spacing:.16em;
  text-transform:uppercase; color:#8d8371
}
#repaso .rpo{
  display:block; width:100%; box-sizing:border-box; margin:0 0 7px; padding:10px 13px;
  text-align:left; font:inherit; font-size:12.5px; line-height:1.45; cursor:pointer;
  color:#d8ccb4; background:rgba(255,255,255,.045); border:1px solid rgba(255,255,255,.14);
  border-radius:8px
}
#repaso .rpo:hover{ border-color:rgba(224,182,74,.8); color:#f2e8cf }
#repaso .rpi-ok{ border-color:rgba(127,192,138,.75); color:#b9dcc0 }
#repaso .rpi-bad{ border-color:rgba(226,116,95,.75); color:#e8b6a8 }
#repaso .rpfin{ margin:4px 0 10px; font-size:12.5px; line-height:1.65; color:#cfc4ab }
#repaso .rpfin b{ color:#ecd9a5 }
#repaso .rpfin b.ok{ color:#9fd0a7 }
#repaso .rpfin b.bad{ color:#e2745f }
#repaso .rpw2{
  margin:9px 0 12px; padding-left:10px; border-left:2px solid rgba(200,162,74,.35);
  font-size:11.5px; line-height:1.55; color:#9a907c
}
#repaso .rpvacio{ margin:6px 0 10px; font-size:12.5px; line-height:1.6; color:#a99f8b }
#repaso .rpnext{
  font:inherit; font-size:10px; letter-spacing:.16em; text-transform:uppercase;
  padding:7px 16px; border-radius:7px; cursor:pointer;
  background:rgba(200,162,74,.16); border:1px solid rgba(212,172,86,.6); color:#f2e3b6
}
#repaso .rpfoot{ padding:12px 22px 16px; text-align:right; border-top:1px solid rgba(200,162,74,.16) }
#repaso .rpfoot button{
  font:inherit; font-size:10px; letter-spacing:.16em; text-transform:uppercase;
  padding:7px 16px; border-radius:7px; cursor:pointer;
  background:rgba(200,162,74,.16); border:1px solid rgba(212,172,86,.6); color:#f2e3b6
}
"""

HTML = r"""
<div id="repaso"><div class="rpw">
  <h2>cuaderno de fallos</h2>
  <div class="rps" id="rpEstado"></div>
  <div class="rpcuerpo" id="rpCuerpo"></div>
  <div class="rpfoot"><button id="rpCerrar">cerrar</button></div>
</div></div>
"""

JS = r"""
// ================= misses notebook =================
// The log keeps the last 12 fights as history; the notebook keeps the questions
// you got wrong, how many times, and whether you have since answered them
// right. It rides in the save payload (`fallos`) so the same code brings it
// back on any browser, and is mirrored here so a reload with no network keeps
// it too. One entry: {q: <question key>, n: <misses>, k: <right in a row>, t: <last seen>}.
const TOPE_FALLOS = 100;      // documented cap: the log's 12 fights are no longer the ceiling
const META_ACIERTOS = 1;      // one right answer in a row retires the question
const FALLOS_KEY = 'ccarf_fallos_v1';

function cajonFallos(){
  if(!window.__fallos_cajon) window.__fallos_cajon = {};
  return window.__fallos_cajon;
}

// FNV-1a over the question text. The text is the only stable identity a
// question has: the POOL index moves whenever the bank is regenerated.
function clavePregunta(c){
  const s = String((c && c.q) || '');
  if(!s) return '';
  let h = 0x811c9dc5;
  for(let i = 0; i < s.length; i++){
    h ^= s.charCodeAt(i);
    h = (h + (h << 1) + (h << 4) + (h << 7) + (h << 8) + (h << 24)) >>> 0;
  }
  return h.toString(16);
}

// POOL is declared further down the module, so during the first boot (the save
// arrives before the bank is initialised) looking a question up must not blow
// up: no question yet simply means "not offerable", never an exception.
function preguntaDe(clave){
  if(!clave) return null;
  try{
    const banco = (typeof POOL !== 'undefined') ? POOL : [];
    for(let i = 0; i < banco.length; i++){
      if(clavePregunta(banco[i]) === clave) return banco[i];
    }
  }catch(e){}
  return null;
}

// Bounded, deduplicated and normalised: the payload and the localStorage mirror
// both go through here, so a payload coming from the wild cannot break a save.
function recortarFallos(lista){
  const porClave = {}, orden = [];
  (Array.isArray(lista) ? lista : []).forEach(function(x){
    if(!x || typeof x.q !== 'string' || !x.q) return;
    const clave = x.q.slice(0, 16);
    const n = Math.max(1, Math.floor(Number(x.n) || 0));
    const k = Math.max(0, Math.min(9, Math.floor(Number(x.k) || 0)));
    const t = Math.max(0, Math.floor(Number(x.t) || 0));
    const prev = porClave[clave];
    if(!prev){
      porClave[clave] = { q: clave, n: n, k: k, t: t };
      orden.push(clave);
      return;
    }
    prev.n = Math.max(prev.n, n);
    if(t >= prev.t){ prev.k = k; prev.t = t; }   // the most recent answer owns the streak
  });
  const todos = orden.map(function(c){ return porClave[c]; });
  if(todos.length <= TOPE_FALLOS) return todos;
  // over the cap the retired questions go first, then the ones waiting longest
  const fuera = {};
  let sobran = todos.length - TOPE_FALLOS;
  const porFecha = function(a, b){ return a.t - b.t; };
  todos.filter(function(e){ return e.k >= META_ACIERTOS; }).sort(porFecha)
    .forEach(function(e){ if(sobran > 0){ fuera[e.q] = 1; sobran--; } });
  todos.filter(function(e){ return e.k < META_ACIERTOS; }).sort(porFecha)
    .forEach(function(e){ if(sobran > 0){ fuera[e.q] = 1; sobran--; } });
  return todos.filter(function(e){ return !fuera[e.q]; });
}

function listaFallos(){
  const cajon = cajonFallos();
  return Object.keys(cajon).map(function(k){ return cajon[k]; });
}
function entradaFallos(clave){ return cajonFallos()[clave] || null; }

function espejoFallos(){
  try{ localStorage.setItem(FALLOS_KEY, JSON.stringify(recortarFallos(listaFallos()))); }catch(e){}
}
function leerEspejoFallos(){
  try{
    const crudo = localStorage.getItem(FALLOS_KEY);
    if(!crudo) return [];
    const a = JSON.parse(crudo);
    return Array.isArray(a) ? a : [];
  }catch(e){ return []; }
}

// Rewrites the box from its own normalised copy, so counters are always numbers
// and the cap is always respected.
function depurarFallos(){
  const lista = recortarFallos(listaFallos());
  const cajon = {};
  lista.forEach(function(e){ cajon[e.q] = e; });
  window.__fallos_cajon = cajon;
  return lista;
}

function anotarFallo(c){
  const clave = clavePregunta(c);
  if(!clave) return null;
  const cajon = cajonFallos();
  const prev = cajon[clave] || { q: clave, n: 0, k: 0, t: 0 };
  cajon[clave] = { q: clave, n: (Number(prev.n) || 0) + 1, k: 0, t: Date.now() };
  depurarFallos(); espejoFallos(); pintarNota();
  try{ marcarSucio(); }catch(e){}
  return entradaFallos(clave);
}

// A right answer only matters for a question the notebook already knows: a
// question you have never missed is not news.
function anotarAcierto(c){
  const clave = clavePregunta(c);
  if(!clave) return null;
  const prev = cajonFallos()[clave];
  if(!prev) return null;
  prev.k = Math.min(9, (Number(prev.k) || 0) + META_ACIERTOS);
  prev.t = Date.now();
  depurarFallos(); espejoFallos(); pintarNota();
  try{ marcarSucio(); }catch(e){}
  return entradaFallos(clave);
}

// Every finished fight leaves its misses here: a wrong answer and an unanswered
// question both count (the duel charges life for both).
function registrarFallos(rev){
  const d = (rev && rev.d) || null;
  if(!d) return 0;
  const preg = d.preguntas || [], mias = d.mias || [];
  let nuevos = 0;
  preg.forEach(function(c, i){
    if(!c || !c.q) return;
    if(mias[i] == null || mias[i] !== c.c){ anotarFallo(c); nuevos++; }
    else anotarAcierto(c);
  });
  return nuevos;
}

// The review queue: pending questions, the most-missed first, ties to the one
// that has been waiting longest. A question the bank no longer has is skipped
// (it keeps its counters, it just cannot be asked).
function colaFallos(){
  const out = [];
  listaFallos().forEach(function(e){
    if(e.k >= META_ACIERTOS) return;
    const c = preguntaDe(e.q);
    if(!c) return;
    out.push({ q: e.q, n: e.n, k: e.k, t: e.t, c: c });
  });
  out.sort(function(a, b){
    if(b.n !== a.n) return b.n - a.n;
    if(a.t !== b.t) return a.t - b.t;
    return a.q < b.q ? -1 : (a.q > b.q ? 1 : 0);
  });
  return out;
}

// The payload field: bounded and normalised, never the raw box.
function fallosParaGuardar(){ return recortarFallos(listaFallos()); }

// The server copy and the local mirror are merged, never one overwriting the
// other: this browser may know misses the last save did not carry (offline, or
// a write that lost the race for the rev).
function cargarFallos(src){
  const juntos = (Array.isArray(src) ? src : []).concat(leerEspejoFallos());
  const lista = recortarFallos(juntos);
  const cajon = {};
  lista.forEach(function(e){ cajon[e.q] = e; });
  window.__fallos_cajon = cajon;
  espejoFallos(); pintarNota();
  return lista;
}

function pendientesFallos(){
  return listaFallos().filter(function(e){ return e.k < META_ACIERTOS; }).length;
}

// The note lives outside #logIn so the log's own 40-line trim cannot eat it.
function pintarNota(){
  const nota = $('logNota');
  if(!nota) return;
  const pend = pendientesFallos();
  if(!pend){ nota.style.display = 'none'; nota.innerHTML = ''; return; }
  nota.style.display = '';
  nota.innerHTML = '[cuaderno] <b>' + pend + '</b> ' + (pend === 1 ? 'fallo' : 'fallos') +
                   ' sin repasar · <a data-repaso="1">repasar</a>';
}

// ---------------- the review ----------------
let repasoAbierto = false, repasoCur = null, repasoUltimo = null, repasoHecho = {};

function escRP(s){
  return String(s == null ? '' : s).replace(/[&<>"]/g, function(c){
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
  });
}

function repasoActual(){
  if(!repasoCur) return null;
  const c = repasoCur.c || preguntaDe(repasoCur.q);
  return c ? { clave: repasoCur.q, c: c } : null;
}

function pintarRepaso(){
  const estado = $('rpEstado'), cuerpo = $('rpCuerpo');
  if(!cuerpo) return;
  const pend = colaFallos().length;
  const retiradas = listaFallos().filter(function(e){ return e.k >= META_ACIERTOS; }).length;
  if(estado){
    estado.innerHTML = (pend ? '<b>' + pend + '</b> por repasar' : 'sin fallos pendientes') +
                       ' · ' + retiradas + (retiradas === 1 ? ' repasada' : ' repasadas');
  }
  if(!repasoCur){
    cuerpo.innerHTML = '<p class="rpvacio">no te quedan fallos que repasar. ' +
                       'lo que falles en la próxima pelea vuelve aquí solo.</p>';
    return;
  }
  const c = repasoCur.c || preguntaDe(repasoCur.q);
  if(!c){
    cuerpo.innerHTML = '<p class="rpvacio">esta pregunta ya no está en el temario.</p>';
    return;
  }
  let h = '<span class="rpd">D' + escRP(c.d) + ' · fallada ' + (repasoCur.n || 1) +
          ((repasoCur.n || 1) === 1 ? ' vez' : ' veces') + '</span>';
  h += '<p class="rpq rpc">' + escRP(c.q) + '</p>';
  if(repasoUltimo && repasoUltimo.clave === repasoCur.q){
    const bien = !!repasoUltimo.bien;
    h += '<p class="rpfin">' + (bien ? 'la clavaste: <b class="ok">correcta</b>'
                                    : 'fallo: <b class="bad">la buena era</b>') + ' <b class="rpc">' +
         escRP(c.o[c.c]) + '</b></p>';
    h += '<p class="rpw2 rpc">' + escRP(c.w) + '</p>';
    h += '<button class="rpnext" id="rpSig">siguiente</button>';
  } else {
    (c.o || []).forEach(function(o, i){
      h += '<button class="rpo" data-op="' + i + '"><span class="rpc">' + escRP(o) + '</span></button>';
    });
  }
  cuerpo.innerHTML = h;
}

function siguienteRepaso(){
  repasoUltimo = null;
  const pend = colaFallos().filter(function(e){ return !repasoHecho[e.q]; });
  repasoCur = pend.length ? pend[0] : null;
  pintarRepaso();
  return repasoCur ? repasoCur.q : null;
}

function abrirRepaso(){
  repasoHecho = {}; repasoUltimo = null; repasoCur = null;
  repasoAbierto = true;
  const m = $('repaso');
  if(m) m.classList.add('on');
  siguienteRepaso();
  return pendientesFallos();
}

function cerrarRepaso(){
  repasoAbierto = false; repasoUltimo = null; repasoCur = null;
  const m = $('repaso');
  if(m) m.classList.remove('on');
  pintarNota();
}

// An answer inside the review counts exactly like one inside a fight: right
// retires the question, wrong puts it back with one more miss.
function responderRepaso(idx){
  if(!repasoCur) return null;
  const c = repasoCur.c || preguntaDe(repasoCur.q);
  if(!c){ repasoHecho[repasoCur.q] = 1; return null; }
  const bien = (Number(idx) === c.c);
  if(bien) anotarAcierto(c); else anotarFallo(c);
  repasoHecho[repasoCur.q] = 1;
  repasoUltimo = { clave: repasoCur.q, bien: bien };
  pintarRepaso();
  return bien;
}

(function cablearNotebook(){
  const m = $('repaso');
  if(m) m.onclick = function(e){
    const t = (e && e.target) || {};
    const op = t.getAttribute ? t.getAttribute('data-op') : null;
    if(op != null && op !== ''){ responderRepaso(op); return; }
    if(t.id === 'rpSig'){ siguienteRepaso(); return; }
    if(t.id === 'rpCerrar' || t.id === 'repaso'){ cerrarRepaso(); return; }
  };
  const log = $('log');
  if(log && log.addEventListener) log.addEventListener('click', function(e){
    const t = (e && e.target) || {};
    const a = (t.closest && t.closest('a[data-repaso]')) || null;
    if(!a) return;
    if(e.preventDefault) e.preventDefault();
    abrirRepaso();
  });
})();

addEventListener('keydown', function(ev){
  if(!repasoAbierto) return;
  if(ev.key === 'Escape'){ cerrarRepaso(); return; }
  // the action bar listens for 1/2: behind the modal they must not fire
  if(ev.key === '1' || ev.key === '2'){
    if(ev.stopPropagation) ev.stopPropagation();
    if(ev.preventDefault) ev.preventDefault();
  }
}, true);

cargarFallos([]);   // the mirror first: the save may take a moment to arrive

// test hook: the notebook and its review, no live handles
window.__fallos = {
  lista: function(){ return listaFallos(); },
  cola: function(){ return colaFallos(); },
  pendientes: function(){ return pendientesFallos(); },
  clave: clavePregunta,
  anotar: function(c){ return anotarFallo(c); },
  acierto: function(c){ return anotarAcierto(c); },
  registrar: function(rev){ return registrarFallos(rev); },
  guardar: function(){ return fallosParaGuardar(); },
  cargar: function(l){ return cargarFallos(l); },
  abrir: function(){ return abrirRepaso(); },
  cerrar: function(){ return cerrarRepaso(); },
  actual: function(){ return repasoActual(); },
  responder: function(i){ return responderRepaso(i); },
  siguiente: function(){ return siguienteRepaso(); }
};
"""

SIN_TOCAR_VIEJO = "const SIN_TOCAR = '#dQ,#dSc,#dRounds,#rpList,#cgZonas,#dOpts .dopt:not(#dClose)';"
SIN_TOCAR_NUEVO = ("const SIN_TOCAR = '#dQ,#dSc,#dRounds,#rpList,#cgZonas,#dOpts .dopt:not(#dClose)," +
                   "#repaso .rpc';")


def _sub(out, old, new, label):
    if out.count(old) != 1:
        raise SystemExit('misses_patch: %s -> %d coincidencias' % (label, out.count(old)))
    return out.replace(old, new)


def apply(out: str) -> str:
    out = _sub(out, "</style>", CSS + "</style>", "css")
    out = _sub(out, '<div id="repa">', HTML + '<div id="repa">', "html modal")
    # the note sits before #logIn, so the log's 40-line trim cannot drop it
    out = _sub(out, '<div id="log"><div id="logIn"></div></div>',
               '<div id="log"><div id="logNota" class="ln nota"></div>'
               '<div id="logIn"></div></div>', "html nota")

    # the notebook and its review, before the modal they extend
    out = _sub(out, "function abrirRevision(rev){", JS + "\nfunction abrirRevision(rev){", "js")

    # every finished fight feeds the notebook
    out = _sub(out, "  window.__revs.push(rev);\n",
               "  window.__revs.push(rev);\n  try{ registrarFallos(rev); }catch(e){}\n",
               "hook combate")

    # the question text and the options are content: never translated
    out = _sub(out, SIN_TOCAR_VIEJO, SIN_TOCAR_NUEVO, "sin tocar")
    return out


def post_patch(out: str) -> str:
    return out

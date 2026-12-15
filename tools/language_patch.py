"""Interface language: Spanish or English, chosen at the start and changeable
at any moment from the corner switch.

It does not touch the questions, options or explanations (they already come in
English): the question containers stay out of the translator. Everything else
goes through an es->en pair table (tools/i18n.json) and is applied with an
observer, so it works the same for the fixed HTML texts and for the ones painted
later (toasts, panel, duel result, log...).
"""

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSS = r"""
/* ---------- language switch ---------- */
#idioma{
  position:fixed; right:14px; bottom:14px; z-index:72;
  display:none; align-items:center; gap:2px; padding:3px 5px; border-radius:7px;
  background:rgba(12,16,22,.82); border:1px solid rgba(169,140,68,.35);
  font:inherit; font-size:9px; letter-spacing:.14em; text-transform:uppercase
}
#idioma button{
  font:inherit; font-size:9px; letter-spacing:.14em; cursor:pointer;
  padding:3px 6px; border-radius:5px; border:1px solid transparent;
  background:transparent; color:#8d8371
}
#idioma button:hover{ color:#e6dcc4 }
#idioma button.on{
  color:#f2e6c6; background:rgba(200,162,74,.16); border-color:rgba(212,172,86,.5)
}
#idioma i{ font-style:normal; color:#4e4a40 }
/* only on the entry screen: inside the game the language lives in settings */
body:has(#gate:not(.off)) #idioma{ display:flex }
/* it steps aside when something is in front: face-off, review, help, confirmation */
body:has(#duel.on) #idioma,
body:has(#repa.on) #idioma,
body:has(#keys.on) #idioma,
body:has(#confirm.on) #idioma{ display:none }
@media (max-width:720px){ #idioma{ bottom:64px; right:10px } }
"""

HTML = r"""
<div id="idioma"><button data-l="es">es</button><i>·</i><button data-l="en">en</button></div>
"""

JS_TMPL = r"""
// ================= language (es / en) =================
const I18N_KEY = 'ccarf_idioma';
const DICC = __DICC__;
let IDIOMA = 'es';
try{ IDIOMA = (localStorage.getItem(I18N_KEY) === 'en') ? 'en' : 'es'; }catch(e){}

const _esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const _conEspacio = [], _sueltas = [];
for(const k in DICC){ (k.indexOf(' ') >= 0 ? _conEspacio : _sueltas).push(k); }
_conEspacio.sort((a,b)=>b.length-a.length);
_sueltas.sort((a,b)=>b.length-a.length);
const RXA = _conEspacio.length ? new RegExp(_conEspacio.map(_esc).join('|'), 'g') : null;
const RXB = _sueltas.length
  ? new RegExp('(?<![\\p{L}\\p{N}])(?:' + _sueltas.map(_esc).join('|') + ')(?![\\p{L}\\p{N}])', 'gu')
  : null;

// nothing inside the question is translated: it already comes in English
// #dOpts keeps only its option buttons excluded: the result/escape continue
// button (#dClose) lives in there too and has to translate like the rest
const SIN_TOCAR = '#dQ,#dSc,#dRounds,#rpList,#cgZonas,#dOpts .dopt:not(#dClose)';

function tr(txt){
  if(IDIOMA === 'es' || !txt) return txt;
  let out = txt;
  if(RXA) out = out.replace(RXA, m => (DICC[m] === undefined ? m : DICC[m]));
  if(RXB) out = out.replace(RXB, m => (DICC[m] === undefined ? m : DICC[m]));
  return out;
}

const _ORIG = new WeakMap();
function _texto(nodo){
  if(!nodo || !nodo.nodeValue || !nodo.parentElement) return;
  if(nodo.parentElement.closest && nodo.parentElement.closest(SIN_TOCAR)) return;
  if(!_ORIG.has(nodo)) _ORIG.set(nodo, nodo.nodeValue);
  const base = _ORIG.get(nodo);
  let nuevo;
  if(IDIOMA === 'en'){
    // compared without line breaks or indentation: the HTML splits the sentences
    const limpio = base.replace(/[ \t\n\r]+/g, ' ').trim();
    if(!limpio) return;
    // keys decorated with edge spaces (' subes a nivel ', '— vida al ') never
    // match a trimmed node at its border: try padded and drop the pads, so
    // phrases on either edge translate like mid-string ones
    const acolchado = ' ' + limpio + ' ';
    nuevo = tr(acolchado);
    if(nuevo === acolchado) nuevo = limpio;
    else nuevo = nuevo.slice(1).replace(/ $/, '');
    if(nuevo === limpio && DICC[limpio] !== undefined) nuevo = DICC[limpio];
    if(/^\s/.test(base)) nuevo = ' ' + nuevo;
    if(/\s$/.test(base)) nuevo = nuevo + ' ';
  }else{
    nuevo = base;
  }
  if(nodo.nodeValue !== nuevo) nodo.nodeValue = nuevo;
}
function _atributos(el){
  if(!el || el.nodeType !== 1) return;
  ['title', 'placeholder', 'aria-label'].forEach(function(a){
    if(!el.hasAttribute(a)) return;
    const clave = '_i18n' + a;
    const ahora = el.getAttribute(a);
    let base = el.dataset[clave];
    if(base === undefined){
      base = ahora;
      el.dataset[clave] = base;
    } else if(IDIOMA === 'en' && base !== ahora){
      // reescrito por fuera: si sigue habiendo español detrás, rebautizamos;
      // si ya es inglés (nuestra escritura o la del código con T()), sólo
      // recolocamos el original en español desde el diccionario
      if(tr(ahora) === ahora){
        const _rev = Object.keys(DICC).find(function(k){ return DICC[k] === ahora; });
        if(_rev && _rev !== base){ base = _rev; el.dataset[clave] = base; }
        return;
      }
      base = ahora;
      el.dataset[clave] = base;
    }
    const nuevo = tr(base);
    if(el.getAttribute(a) !== nuevo) el.setAttribute(a, nuevo);
  });
}
function _recorrer(raiz){
  if(!raiz) return;
  if(raiz.nodeType === 3){ _texto(raiz); return; }
  if(raiz.nodeType !== 1) return;
  if(raiz.id === 'idioma') return;
  if(raiz.closest && raiz.closest(SIN_TOCAR)) return;
  _atributos(raiz);
  const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT, null);
  const nodos = [];
  while(w.nextNode()) nodos.push(w.currentNode);
  nodos.forEach(_texto);
  raiz.querySelectorAll ? raiz.querySelectorAll('[title],[placeholder],[aria-label]').forEach(_atributos) : 0;
}

let _ocupado = false;
const _MO = new MutationObserver(function(lista){
  // synchronous on purpose: records that waited for a rAF were being dropped
  // when two paints landed in the same frame (and a stalled rAF left the
  // watcher deaf forever); translating inline has no re-entrancy thanks to
  // _ocupado and no lost batch
  if(_ocupado || IDIOMA === 'es') return;
  _ocupado = true;
  try{
    lista.forEach(function(m){
      if(m.type === 'childList'){ m.addedNodes.forEach(_recorrer); }
      else if(m.type === 'characterData'){ _texto(m.target); }
      else if(m.type === 'attributes'){ _atributos(m.target); }
    });
  }catch(e){}finally{ _ocupado = false; }
});

function marcarIdioma(){
  document.documentElement.lang = IDIOMA;
  document.querySelectorAll('[data-l]').forEach(function(b){
    b.classList.toggle('on', b.dataset.l === IDIOMA);
  });
}

function ponerIdioma(l){
  IDIOMA = (l === 'en') ? 'en' : 'es';
  try{ localStorage.setItem(I18N_KEY, IDIOMA); }catch(e){}
  marcarIdioma();
  _recorrer(document.body);
}

(function arrancarIdioma(){
  marcarIdioma();
  // ?lang=en|es forces the language for this page load only: the corner
  // switch and the settings tab stay the persistent way to choose
  let LQS = null;
  try{ LQS = new URLSearchParams(location.search).get('lang'); }catch(e){}
  if(LQS === 'en' || LQS === 'es'){
    IDIOMA = LQS;
    marcarIdioma();
  }
  // any button with data-l changes the language (entry corner and in-game settings)
  document.addEventListener('click', function(ev){
    const b = ev.target && ev.target.closest ? ev.target.closest('[data-l]') : null;
    if(b) ponerIdioma(b.dataset.l);
  });
  if(IDIOMA === 'en') _recorrer(document.body);
  _MO.observe(document.body, { childList:true, subtree:true, characterData:true,
    attributes:true, attributeFilter:['title','placeholder','aria-label'] });
  window.__idioma = { get: function(){ return IDIOMA; }, set: ponerIdioma, tr: tr };
})();
"""


def apply(out: str) -> str:
    dicc = json.load(open(os.path.join(ROOT, 'tools', 'i18n.json'), encoding='utf-8'))
    js = JS_TMPL.replace('__DICC__', json.dumps(dicc, ensure_ascii=False))

    if out.count('</style>') != 1:
        raise SystemExit('language_patch: </style> x%d' % out.count('</style>'))
    out = out.replace('</style>', CSS + '</style>')

    if out.count('<div id="toast">') != 1:
        raise SystemExit('language_patch: #toast x%d' % out.count('<div id="toast">'))
    out = out.replace('<div id="toast">', HTML + '<div id="toast">')

    ancla = 'const QS = new URLSearchParams(location.search);'
    if out.count(ancla) != 1:
        raise SystemExit('language_patch: JS anchor x%d' % out.count(ancla))
    out = out.replace(ancla, js + '\n' + ancla)
    return out


def post_patch(out: str) -> str:
    return out

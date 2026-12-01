"""Idioma de la interfaz: espanol o ingles, elegido al empezar y cambiable en
cualquier momento desde el conmutador de la esquina.

No toca las preguntas, opciones ni explicaciones (ya vienen en ingles): los
contenedores de la pregunta quedan fuera del traductor. Todo lo demas pasa por
una tabla de pares es->en (tools/i18n.json) y se aplica con un observador, asi
que vale igual para los textos fijos del HTML y para los que se pintan luego
(toasts, ficha, resultado del duelo, registro...).
"""

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSS = r"""
/* ---------- conmutador de idioma ---------- */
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
/* solo en la pantalla de entrada: dentro del juego el idioma vive en ajustes */
body:has(#gate:not(.off)) #idioma{ display:flex }
/* se aparta cuando hay algo delante: careo, repaso, ayuda, confirmacion */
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
// ================= idioma (es / en) =================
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

// no se traduce nada de dentro de la pregunta: ya viene en ingles
const SIN_TOCAR = '#dQ,#dSc,#dOpts,#dRounds,#rpList,#cgZonas';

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
    // se compara sin saltos de linea ni sangria: el HTML parte las frases
    const limpio = base.replace(/[ \t\n\r]+/g, ' ').trim();
    if(!limpio) return;
    nuevo = tr(limpio);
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
    if(el.dataset[clave] === undefined) el.dataset[clave] = el.getAttribute(a);
    const base = el.dataset[clave];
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
  if(_ocupado || IDIOMA === 'es') return;
  _ocupado = true;
  requestAnimationFrame(function(){
    try{
      lista.forEach(function(m){
        if(m.type === 'childList'){ m.addedNodes.forEach(_recorrer); }
        else if(m.type === 'characterData'){ _texto(m.target); }
      });
    }catch(e){}finally{ _ocupado = false; }
  });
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
  // cualquier boton con data-l cambia el idioma (esquina de la entrada y ajustes del juego)
  document.addEventListener('click', function(ev){
    const b = ev.target && ev.target.closest ? ev.target.closest('[data-l]') : null;
    if(b) ponerIdioma(b.dataset.l);
  });
  if(IDIOMA === 'en') _recorrer(document.body);
  _MO.observe(document.body, { childList:true, subtree:true, characterData:true });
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
        raise SystemExit('language_patch: ancla JS x%d' % out.count(ancla))
    out = out.replace(ancla, js + '\n' + ancla)
    return out


def post_patch(out: str) -> str:
    return out

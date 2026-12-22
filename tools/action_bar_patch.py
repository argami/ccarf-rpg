"""Centred action bar + combat log at the bottom left.

- Drops the bottom strip (#foot) and the HUD EXP bar.
- Centred action bar: 3 big buttons (pvp duel, flee, review)
  and 3 small ones (log, minimap, keys).
- Read-only log: plain text, no frame until you hover it.
  Each fight carries in its detail the link that opens the review modal.
- Keys modal with what the bottom strip used to hold.
"""

CSS = r"""
/* ---------- bottom strip and exp bar gone ---------- */
#foot{ display:none !important }
#dFlee{ display:none !important }   /* flee now lives in the action bar */
#myCode{ display:none !important }  /* the code is requested from the action bar */

/* ---------- fight log (read only) ---------- */
#log{
  position:fixed; left:18px; bottom:22px; width:276px; padding:9px 11px;
  box-sizing:border-box; z-index:40;
  background:transparent; border:1px solid transparent; border-radius:6px;
  font:inherit; font-size:10.5px; line-height:1.7; color:#c9c0ac;
  transition:background .18s ease, border-color .18s ease, box-shadow .18s ease;
  pointer-events:auto
}
#log:hover{
  background:linear-gradient(180deg,rgba(24,32,42,.92),rgba(14,20,27,.95));
  border-color:rgba(169,140,68,.5);
  box-shadow:0 0 0 1px rgba(0,0,0,.5), 0 12px 26px rgba(0,0,0,.45)
}
#log.off{ display:none }
#log .ln{
  display:block; opacity:.8;
  /* legibility without a plate: a tight dark halo plus a wide one, so the line reads
     over savanna sand and over snow (the log carries no background until you hover it) */
  text-shadow:0 1px 2px rgba(0,0,0,.98), 0 0 5px rgba(0,0,0,.92), 0 0 12px rgba(0,0,0,.66);
  transition:opacity .18s ease
}
#log:hover .ln{ opacity:1; text-shadow:none }
#log .ln .k{ color:#7f9bb5 }
#log .ln b{ color:#efe4c9; font-weight:600 }
#log .ln.win{ color:#a8d8b0 }
#log .ln.loss{ color:#e8a48c }
#log .ln.sys{ color:#8f9aa4 }
#log .ln.pvp{ color:#c9b5e8 }
#log .ln .sub{
  display:none; color:#8a8270; padding-left:12px;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis
}
#log:hover .ln .sub{ display:block }
#log .ln a{
  color:#e2c887; text-decoration:none; cursor:pointer;
  border-bottom:1px dotted rgba(226,200,135,.55)
}

/* ---------- centred action bar ---------- */
#barra{
  position:fixed; left:50%; bottom:18px; transform:translateX(-50%);
  display:flex; align-items:flex-end; gap:9px; padding:8px 10px; z-index:41;
  border-radius:8px; user-select:none;
  background:linear-gradient(180deg,rgba(20,26,33,.9),rgba(10,14,18,.94));
  border:1px solid rgba(169,140,68,.45); box-shadow:0 12px 30px rgba(0,0,0,.5)
}
#barra .b{
  position:relative; width:46px; height:46px; box-sizing:border-box; padding:0 2px 3px;
  display:flex; flex-direction:column; align-items:center; justify-content:center; gap:1px;
  border-radius:5px; cursor:pointer; font:inherit; color:#e2cf9d;
  background:linear-gradient(180deg,#2a3239,#151b21);
  border:1px solid #6a5a33; box-shadow:inset 0 0 12px rgba(0,0,0,.6)
}
#barra .b:hover:not(:disabled){ border-color:rgba(224,182,74,.85) }
#barra .b:disabled{ opacity:.36; cursor:default; filter:grayscale(.55) }
#barra .b:disabled .gl{ color:#8e8570 }
#barra .b .gl{ font-size:15px; line-height:1; color:#f0e0b4 }
#barra .b small{
  font-size:6.5px; line-height:1.1; letter-spacing:.08em; text-transform:uppercase;
  color:#c9b98d; text-align:center
}
#barra .b .k{
  position:absolute; right:3px; top:1px; font-size:7.5px; color:#d8c58d;
  text-shadow:0 1px 2px #000
}
#barra .b.esc{
  display:none; border-color:#b8452f;
  background:linear-gradient(180deg,#3d211a,#1d100d)
}
#barra .b.esc .gl{ color:#f3c0b0 }
#barra .b.esc.on{ display:flex }
#barra .b.lit{
  width:30px; height:30px; padding:0; font-size:11px; color:#a9a193;
  border-color:rgba(255,255,255,.22); background:rgba(18,22,28,.92)
}
#barra .sep{ width:1px; align-self:stretch; margin:2px; background:rgba(169,140,68,.3) }

/* ---------- keys modal ---------- */
#keys{
  position:fixed; inset:0; z-index:64; display:none;
  align-items:center; justify-content:center; padding:20px;
  background:rgba(4,6,10,.78); backdrop-filter:blur(3px)
}
#keys.on{ display:flex }
#keys .kw{
  width:min(540px,94vw); box-sizing:border-box;
  background:linear-gradient(180deg,#161b26,#0e1219);
  border:1px solid rgba(200,162,74,.5); border-radius:12px; overflow:hidden;
  box-shadow:0 24px 60px rgba(0,0,0,.65)
}
#keys .ktabs{
  display:flex; gap:2px; padding:10px 14px 0; border-bottom:1px solid rgba(200,162,74,.22)
}
#keys .kt{
  padding:6px 16px 7px; cursor:pointer; font-size:10px; letter-spacing:.18em;
  text-transform:uppercase; color:#8d8371;
  border:1px solid transparent; border-bottom:0; border-radius:6px 6px 0 0
}
#keys .kt:hover{ color:#cbbfa6 }
#keys .kt.on{
  color:#f2e6c6; background:rgba(200,162,74,.12);
  border-color:rgba(200,162,74,.4); margin-bottom:-1px
}
#keys .kbody{ padding:14px 22px 18px; max-height:min(64vh,470px); overflow-y:auto }
#keys .kpane{ display:none }
#keys .kpane.on{ display:block }
#keys .kl{ margin:0 0 10px; font-size:12.5px; line-height:1.65; color:#cfc4ab }
#keys .kl b{ color:#ecd9a5 }
#keys .klist{ margin:0; padding-left:16px; font-size:12px; line-height:1.6; color:#b8ad96 }
#keys .klist li{ margin-bottom:7px }
#keys .klist b{ color:#e2c887; font-weight:600 }
#keys .klangs{ display:flex; gap:10px; margin-top:4px }
#keys .klangs button{
  font:inherit; font-size:12px; letter-spacing:.12em; padding:9px 18px; border-radius:8px;
  cursor:pointer; background:rgba(200,162,74,.1); border:1px solid rgba(212,172,86,.45);
  color:#cfc4ab
}
#keys .klangs button:hover{ border-color:rgba(224,182,74,.9); color:#f2e3b6 }
#keys .klangs button.on{
  background:rgba(200,162,74,.24); border-color:#e0b64a; color:#f6e9c8
}
#keys .klist i{ color:#e6dcc4 }
#keys .kdl{
  margin:0; display:grid; grid-template-columns:auto 1fr; gap:7px 14px; font-size:12px
}
#keys .kdl dt{ color:#c79a1f; white-space:nowrap }
#keys .kdl dd{ margin:0; color:#cfc4ab }
#keys .kfoot{ padding:10px 20px 14px; text-align:right; border-top:1px solid rgba(200,162,74,.16) }
#keys .kfoot button{
  font:inherit; font-size:10px; letter-spacing:.16em; text-transform:uppercase;
  padding:7px 16px; border-radius:7px; cursor:pointer;
  background:rgba(200,162,74,.16); border:1px solid rgba(212,172,86,.6); color:#f2e3b6
}
@media (max-width:720px){
  #log{ width:200px; font-size:10px; left:12px; bottom:74px }
  #barra{ gap:6px; padding:6px 8px; bottom:12px }
  #barra .b{ width:40px; height:40px }
}
"""

HTML = r"""
<div id="log"><div id="logIn"></div></div>
<div id="barra">
  <button class="b" id="bPvp" title="retar a otro jugador"><span class="k">1</span><span class="gl">&#9876;</span><small>duelo<br>pvp</small></button>
  <button class="b esc" id="bEsc" title="salir del combate"><span class="k">2</span><span class="gl">&#8634;</span><small>escapar</small></button>
  <span class="sep"></span>
  <button class="b lit" id="bConf" title="ajustes">&#9881;</button>
  <button class="b lit" id="bCod" title="tu codigo de jugador">&#35;</button>
  <button class="b lit" id="bHelp" title="ayuda y teclas">?</button>
</div>
<div id="keys"><div class="kw">
  <div class="ktabs">
    <span class="kt on" data-tab="reino">el reino</span>
    <span class="kt" data-tab="teclas">teclas</span>
    <span class="kt" data-tab="idioma">idioma</span>
  </div>
  <div class="kbody">
    <div class="kpane" id="kIdioma">
      <p class="kl">Elige el idioma de la interfaz. Las preguntas y las explicaciones
      siguen en ingl&eacute;s.</p>
      <div class="klangs">
        <button data-l="es">espa&ntilde;ol</button>
        <button data-l="en">english</button>
      </div>
    </div>
    <div class="kpane on" id="kReino">
      <p class="kl"><b>Eres aspirante a Nombrado Caballero CCAR-F.</b> Este es el Anthropic
      Kingdom, y aqu&iacute; el nombre no se regala: se gana cazando criaturas y batiendo a
      otros aspirantes.</p>
      <ul class="klist">
        <li><b>El reino es el temario.</b> Cinco dominios, los mismos del examen
        &mdash;fundamentos, contexto, seguridad, despliegue y evaluaci&oacute;n&mdash;,
        uno por regi&oacute;n.</li>
        <li><b>Cazar.</b> Cada criatura guarda una pregunta de su dominio. Te ve, se acerca y
        te planta cara: una pregunta, sesenta segundos. Aciertas y cae; fallas y te quita vida.
        Los jefes aguantan varios asaltos y pagan m&aacute;s.</li>
        <li><b>Retar.</b> Contra otro jugador son cinco preguntas y 25 de da&ntilde;o por fallo,
        con la vida que llev&aacute;is. Pulsa <b>1</b> con alguien cerca.</li>
        <li><b>Crecer.</b> Cada acierto deja experiencia: 144 por nivel, hasta el nivel 5.
        Al llegar se te nombra <b>Caballero CCAR-F</b>.</li>
        <li><b>Caer.</b> Despiertas en la posada con la mitad de la vida, y cualquier pelea
        en curso se cancela.</li>
        <li><b>Repasar.</b> Cada pelea queda en el registro de abajo a la izquierda; el enlace
        <i>ver combate</i> abre lo que contestaste, lo correcto y por qu&eacute;.</li>
      </ul>
    </div>
    <div class="kpane" id="kTeclas">
      <dl class="kdl">
        <dt>&#8593; &#8595; &#8592; &#8594;</dt><dd>mover</dd>
        <dt>rat&oacute;n</dt><dd>girar la c&aacute;mara</dd>
        <dt>rueda</dt><dd>zoom</dd>
        <dt>Shift</dt><dd>correr</dd>
        <dt>E</dt><dd>hablar en la posada &middot; aceptar un reto</dd>
        <dt>clic</dt><dd>seleccionar criatura o jugador</dd>
        <dt>1</dt><dd>retar a otro jugador</dd>
        <dt>2</dt><dd>escapar del combate</dd>
        <dt>Esc</dt><dd>soltar la selecci&oacute;n</dd>
      </dl>
    </div>
  </div>
  <div class="kfoot"><button id="keysClose">cerrar</button></div>
</div></div>
"""

JS = r"""
// ================= action bar + fight log =================
const LOG_MAX = 40;
window.__revs = window.__revs || [];

function logLinea(cls, html){
  const box = $('logIn'); if(!box) return;
  const s = document.createElement('div');
  s.className = 'ln ' + (cls || '');
  s.innerHTML = html;
  box.appendChild(s);
  while(box.children.length > LOG_MAX) box.removeChild(box.firstChild);
}

const LOG_KEY = 'ccarf_log_v1';

function pintarCombate(rev, i){
  try{
    if(!rev || !rev.d) return;
    const d = rev.d, preg = d.preguntas || [], mias = d.mias || [];
    if(!preg.length) return;
    let ok = 0, ko = 0, mudo = 0;
    const fallos = [];
    preg.forEach(function(c,i){
      if(mias[i] == null){ mudo++; return; }
      if(mias[i] === c.c) ok++;
      else { ko++; fallos.push('D' + c.d); }
    });
    const rival = (d.foe && d.foe.name) || (d.kind === 'pvp' ? 'otro jugador' : 'la criatura');
    const res = rev.res || 'fin';
    const cls = res === 'gana' ? 'win' : (res === 'pierde' || res === 'muerte') ? 'loss' : 'sys';
    const verbo = res === 'gana' ? 'venciste a'
                : res === 'pierde' ? 'perdiste con'
                : res === 'muerte' ? 'ca&iacute;ste ante'
                : res === 'escapa' ? 'escapaste de' : 'empataste con';
    let det = [];
    if(fallos.length) det.push('fallaste ' + fallos.join(' '));
    if(mudo) det.push(mudo + (mudo === 1 ? ' sin responder' : ' sin responder'));
    if(!det.length) det.push('sin fallos');
    logLinea(cls, '[combate] ' + verbo + ' <b>' + rival + '</b> · ' + ok + '/' + preg.length +
      '<span class="sub">' + det.join(' · ') + ' · <a data-rev="' + i + '">ver combate</a></span>');
  }catch(e){}
}

function revSlim(rev){
  const d = rev.d || {};
  return {
    res: rev.res || 'fin',
    d: {
      kind: d.kind, necesarias: d.necesarias, mias: d.mias || [],
      foe: { name: (d.foe && d.foe.name) || null },
      preguntas: (d.preguntas || []).map(function(c){
        return { d: c.d, q: c.q, o: c.o, c: c.c, w: c.w };
      })
    }
  };
}

function guardarLog(){
  try{
    const slim = window.__revs.slice(-12).map(revSlim);
    localStorage.setItem(LOG_KEY, JSON.stringify(slim));
  }catch(e){}
}

// every finished duel leaves its line and keeps the review for the link
function registrarCombate(rev){
  if(!rev || !rev.d) return;
  window.__revs.push(rev);
  pintarCombate(rev, window.__revs.length - 1);
  guardarLog();
}

// on returning to the realm, the log stays where you left it
function restaurarLog(){
  try{
    const crudo = localStorage.getItem(LOG_KEY);
    if(!crudo) return;
    const arr = JSON.parse(crudo) || [];
    window.__revs = arr;
    arr.forEach(function(r,i){ pintarCombate(r, i); });
  }catch(e){}
}


function toggleLog(){ const l = $('log'); if(l) l.classList.toggle('off'); }
function toggleMap(){
  const m = $('mini'), z = $('mmZona'); if(!m) return;
  const oculto = m.style.display !== 'none';
  m.style.display = oculto ? 'none' : '';
  if(z) z.style.display = oculto ? 'none' : '';
}
function pestanaKeys(cual){
  document.querySelectorAll('#keys .kt').forEach(function(x){ x.classList.toggle('on', x.dataset.tab === cual); });
  document.querySelectorAll('#keys .kpane').forEach(function(p){
    p.classList.toggle('on', p.id === 'k' + cual.charAt(0).toUpperCase() + cual.slice(1));
  });
}
function toggleKeys(force, cual){
  const k = $('keys'); if(!k) return;
  const on = (force === undefined) ? !k.classList.contains('on') : !!force;
  k.classList.toggle('on', on);
  if(on && cual) pestanaKeys(cual);
}

function hayCodigo(){
  try{ const s = leerSync(); return !!(s && s.code); }catch(e){ return false; }
}
function hayRival(){
  try{
    if(retoPend) return true;
    if(typeof pvpOtro === 'function' && pvpOtro()) return true;
  }catch(e){}
  return false;
}
function barraTick(){
  const enDuelo = !!(typeof G !== 'undefined' && G.inDuel);
  const esc = $('bEsc');
  if(esc) esc.classList.toggle('on', enDuelo);
  // nothing can be clicked with a modal in front (except flee, which opens no modal)
  const bloqueado = typeof modalAbierto !== 'undefined' ? !!modalAbierto : false;
  // titles are written already translated when the page runs in English: the
  // language observer would otherwise flip them back every tick
  const T = s => (window.__idioma && window.__idioma.get() === 'en') ? window.__idioma.tr(s) : s;
  const pvpB = $('bPvp');
  if(pvpB){ pvpB.disabled = bloqueado || !hayRival();
    pvpB.title = T(hayRival() ? 'retar a otro jugador' : 'no hay nadie a quien retar cerca'); }
  if(esc) esc.disabled = bloqueado || !enDuelo;
  const codB = $('bCod');
  if(codB){ const hay = hayCodigo(); codB.disabled = !hay;
    codB.title = T(hay ? 'tu codigo de jugador' : 'todavia no tienes codigo'); }
  const confB = $('bConf'); if(confB) confB.disabled = bloqueado;
}
setInterval(barraTick, 120);
barraTick();
restaurarLog();

addEventListener('keydown', function(ev){
  if(ev.key === '1' || ev.key === '2'){
    const m = { '1': $('bPvp'), '2': $('bEsc') }[ev.key];
    if(!m || m.disabled || m.style.display === 'none') return;
    ev.preventDefault(); m.click();
  }
});

(function conectarBarra(){
  const pvpB = $('bPvp'), escB = $('bEsc');
  if(pvpB) pvpB.onclick = function(){ try{ pvpTecla(); }catch(e){} };
  if(escB) escB.onclick = function(){ try{ pedirEscape(); }catch(e){} };
  const codB = $('bCod');
  if(codB) codB.onclick = function(){
    const m = $('myCode');
    if(m){ try{ m.click(); }catch(e){} }
  };
  const confB = $('bConf'); if(confB) confB.onclick = function(){ toggleKeys(true, 'idioma'); };
  const helpB = $('bHelp'); if(helpB) helpB.onclick = function(){ toggleKeys(true, 'teclas'); };
  const kc = $('keysClose'); if(kc) kc.onclick = function(){ toggleKeys(false); };
  document.querySelectorAll('#keys .kt').forEach(function(t){
    t.onclick = function(){
      document.querySelectorAll('#keys .kt').forEach(function(x){ x.classList.toggle('on', x === t); });
      document.querySelectorAll('#keys .kpane').forEach(function(p){
        p.classList.toggle('on', p.id === 'k' + t.dataset.tab.charAt(0).toUpperCase() + t.dataset.tab.slice(1));
      });
    };
  });
  const ks = $('keys');
  if(ks) ks.onclick = function(e){ if(e.target && e.target.id === 'keys') toggleKeys(false); };
  window.__log = { revs: ()=>window.__revs, restaurar: restaurarLog, linea: logLinea };
  const log = $('log');
  if(log) log.onclick = function(e){
    const el = e.target.closest ? e.target.closest('a[data-rev],a[data-acepta]') : null;
    if(!el) return;
    if(el.hasAttribute('data-acepta')){ try{ pvpTecla(); }catch(err){} return; }
    const r = window.__revs[+el.getAttribute('data-rev')];
    if(r){ try{ abrirRevision(r); }catch(err){} }
  };
})();
"""


def _sub(out, old, new, label):
    if out.count(old) != 1:
        raise SystemExit('action_bar_patch: %s -> %d coincidencias' % (label, out.count(old)))
    return out.replace(old, new)


def apply(out: str) -> str:
    out = _sub(out, '</style>', CSS + '</style>', 'css')
    out = _sub(out, '<div id="toast">', HTML + '<div id="toast">', 'html')
    out = _sub(out, 'function abrirRevision(rev){', JS + '\nfunction abrirRevision(rev){', 'js')

    # every finished duel goes into the log
    out = _sub(out, 'window.__rev = { d, res };',
               'window.__rev = { d, res };\n  try{ registrarCombate(window.__rev); }catch(e){}',
               'hook-combate')

    # other players' challenges too
    out = _sub(out, "    retoPend = { de: d.de, nombre: d.nombre || 'rival', t: 8 };",
               "    retoPend = { de: d.de, nombre: d.nombre || 'rival', t: 8 };\n"
               "    try{ logLinea('pvp', '[pvp] <b>' + escHTML(retoPend.nombre) + '</b> te reta · "
               "<a data-acepta=\"1\">aceptar</a>'); }catch(e){}",
               'hook-reto')
    return out


def post_patch(out: str) -> str:
    return out

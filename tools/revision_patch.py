"""Repaso del combate: al terminar un duelo se abre un modal con las preguntas,
lo que contestaste, la respuesta buena y la explicacion.

Tambien sube el reloj de cada pregunta de 20 s a 60 s.
"""
import sys

CSS = """
/* ---------- repaso del combate ---------- */
#repa{
  position:fixed; inset:0; z-index:62; display:none;
  align-items:center; justify-content:center; padding:20px;
  background:rgba(4,6,10,.78); backdrop-filter:blur(3px)
}
#repa.on{ display:flex }
#repa .rpw{
  width:min(600px,94vw); max-height:86vh; box-sizing:border-box;
  display:flex; flex-direction:column;
  background:linear-gradient(180deg,#161b26,#0e1219);
  border:1px solid rgba(200,162,74,.5); border-radius:12px;
  box-shadow:0 24px 60px rgba(0,0,0,.65); overflow:hidden
}
#repa h2{
  margin:0; padding:16px 22px 10px; font-size:12px; letter-spacing:.2em;
  text-transform:uppercase; color:#e2b95e; font-weight:600;
  border-bottom:1px solid rgba(200,162,74,.22)
}
#repa .rpsum{
  padding:12px 22px 14px; font-size:12.5px; line-height:1.7; color:#cfc4ab;
  border-bottom:1px solid rgba(200,162,74,.14)
}
#repa .rpsum b{ color:#ecd9a5; font-weight:600 }
#repa .rplist{ padding:6px 22px 4px; overflow-y:auto; overscroll-behavior:contain }
#repa .rpi{ padding:12px 0 13px; border-bottom:1px solid rgba(200,162,74,.1) }
#repa .rpi:last-child{ border-bottom:0 }
#repa .rph{
  display:flex; justify-content:space-between; gap:10px;
  font-size:9.5px; letter-spacing:.16em; text-transform:uppercase; color:#8d8371
}
#repa .rpi-ok .rpv{ color:#7fc08a }
#repa .rpi-bad .rpv{ color:#e2745f }
#repa .rpq{ margin:7px 0 8px; font-size:13px; line-height:1.5; color:#e6dcc4 }
#repa .rpa{ margin:0 0 4px; font-size:12px; line-height:1.5; color:#a99f8b }
#repa .rpa b{ color:#e6dcc4; font-weight:500 }
#repa .rpc b{ color:#9fd0a7 }
#repa .rpw2{
  margin:7px 0 0; padding-left:10px; border-left:2px solid rgba(200,162,74,.35);
  font-size:11.5px; line-height:1.55; color:#9a907c
}
#repa .rpfoot{ padding:12px 22px 16px; text-align:right; border-top:1px solid rgba(200,162,74,.16) }
#repa .rpfoot button{
  font:inherit; font-size:10px; letter-spacing:.16em; text-transform:uppercase;
  padding:7px 16px; border-radius:7px; cursor:pointer;
  background:rgba(200,162,74,.16); border:1px solid rgba(212,172,86,.6); color:#f2e3b6
}
"""

HTML = """
<div id="repa"><div class="rpw">
  <h2>Repaso del combate</h2>
  <div class="rpsum" id="rpSum"></div>
  <div class="rplist" id="rpList"></div>
  <div class="rpfoot"><button id="rpClose">cerrar</button></div>
</div></div>
"""

JS = r"""
// repaso del combate: que preguntaron, que contestaste y que era correcto
function abrirRevision(rev){
  if(!rev || !rev.d) return;
  const d = rev.d, res = rev.res || 'fin';
  const preg = d.preguntas || [];
  if(!preg.length) return;
  const et = { gana:'ganado', pierde:'perdido', empate:'empate',
               muerte:'caíste', escapa:'escapaste' }[res] || res;
  const mias = d.mias || [];
  let ok = 0, ko = 0, mudo = 0;
  preg.forEach((c,i)=>{
    if(mias[i] == null) mudo++;
    else if(mias[i] === c.c) ok++;
    else ko++;
  });
  const rival = (d.foe && d.foe.name) || (d.kind === 'pvp' ? 'otro jugador' : 'la criatura');
  let sum = 'contra <b>' + rival + '</b> · resultado: <b>' + et + '</b> · ' +
            'aciertos <b>' + ok + '</b> de <b>' + preg.length + '</b>';
  if(ko) sum += ' · fallos <b>' + ko + '</b>';
  if(mudo) sum += ' · sin responder <b>' + mudo + '</b>';
  if(d.kind === 'mob' && ko)
    sum += '<br>cada fallo te costó <b>vida</b>; bastaba' +
           (d.necesarias === 1 ? ' <b>1 acierto</b>' : ' <b>' + d.necesarias + ' aciertos</b>') +
           ' para ganar.';
  if(!ko && !mudo) sum += '<br>sin un solo fallo: nada que corregir.';
  $('rpSum').innerHTML = sum;

  const list = $('rpList'); list.innerHTML = '';
  preg.forEach((c,i)=>{
    const mi = mias[i];
    const bien = mi === c.c;
    const it = document.createElement('div');
    it.className = 'rpi ' + (mi == null ? 'rp0' : bien ? 'rpi-ok' : 'rpi-bad');
    let h = '<div class="rph"><span>pregunta ' + (i+1) + ' de ' + preg.length +
            ' · D' + c.d + '</span><span class="rpv">' +
            (mi == null ? 'sin responder' : bien ? '✓ correcta' : '× fallo') + '</span></div>';
    h += '<p class="rpq">' + c.q + '</p>';
    h += '<p class="rpa">tu respuesta: <b>' + (mi == null ? '—' : c.o[mi]) + '</b></p>';
    if(!bien) h += '<p class="rpa rpc">la buena: <b>' + c.o[c.c] + '</b></p>';
    h += '<p class="rpw2">' + c.w + '</p>';
    it.innerHTML = h;
    list.appendChild(it);
  });
  $('repa').classList.add('on');
  $('rpClose').onclick = ()=> $('repa').classList.remove('on');
  $('repa').onclick = e=>{ if(e.target && e.target.id === 'repa') $('repa').classList.remove('on'); };
}

function revisionTick(){}
"""


def _sub(out, old, new, label):
    if out.count(old) != 1:
        sys.exit('revision_patch: %s -> %d coincidencias' % (label, out.count(old)))
    return out.replace(old, new)


def apply(out: str) -> str:
    out = _sub(out, "</body>", CSS_HTML + "</body>", "css/html") if False else out
    # CSS + HTML
    out = _sub(out, "</style>", CSS + "</style>", "css")
    out = _sub(out, '<div id="confirm">', HTML + '<div id="confirm">', "html")

    # reloj: 60 s por pregunta
    out = _sub(out, "const T_PREGUNTA = 20;", "const T_PREGUNTA = 60;", "reloj")

    # guardar que contestaste en cada pregunta
    out = _sub(out,
        "  const c = D.preguntas[D.i];\n  const acierto = idx === c.c;",
        "  const c = D.preguntas[D.i];\n  D.mias = D.mias || []; D.mias[D.i] = idx;\n"
        "  const acierto = idx === c.c;",
        "mias")

    # el repaso se arma con la copia del duelo que se acaba de cerrar
    out = _sub(out, "  const d = D; D = null;", "  const d = D; D = null;\n  window.__rev = { d, res };", "rev")

    # funcion del modal
    out = _sub(out, "function confirmar(", JS + "\nfunction confirmar(", "js")

    # abrir el repaso al cerrar el duelo (y tambien si te matan)
    out = _sub(out,
        "  try{ if(jugando) guardarPartida(); }catch(e){}   // el combate se guarda al momento",
        "  try{ abrirRevision(window.__rev); }catch(e){}\n"
        "  try{ if(jugando) guardarPartida(); }catch(e){}   // el combate se guarda al momento",
        "abrir")
    out = _sub(out,
        "    toast2('despiertas en la posada con la mitad de la vida');",
        "    toast2('despiertas en la posada con la mitad de la vida');\n"
        "    setTimeout(()=>{ try{ abrirRevision(window.__rev); }catch(e){} }, 600);",
        "abrir-muerte")
    return out


def post_patch(out: str) -> str:
    return out


CSS_HTML = ""

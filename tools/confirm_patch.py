"""Confirmation modals: leaving the fight and accepting a real duel.

Escape no longer fires on the first press: it asks first, and the question
timer stops while you decide (same as the received challenge timer).
Same when accepting another player's challenge: no accidental brawls.
"""

HTML_OLD = """<div id="gate">"""

HTML_NEW = """<div id="confirm"><div class="cfw">
  <h2 id="cfTitle"></h2>
  <p id="cfText"></p>
  <div class="cfrow">
    <button class="gho" id="cfNo"></button>
    <button class="pri" id="cfYes"></button>
  </div>
</div></div>
<div id="gate">"""

CSS = """
/* ---------- modal de confirmacion ---------- */
#confirm{
  position:fixed; inset:0; z-index:60; display:none;
  align-items:center; justify-content:center;
  background:rgba(4,6,10,.72); backdrop-filter:blur(2px)
}
#confirm.on{ display:flex }
#confirm .cfw{
  width:min(430px,86vw); box-sizing:border-box;
  background:linear-gradient(180deg,#161b26,#0e1219);
  border:1px solid rgba(200,162,74,.5); border-radius:12px;
  padding:22px 24px 18px; text-align:center;
  box-shadow:0 24px 60px rgba(0,0,0,.6)
}
#confirm h2{
  margin:0 0 10px; font-size:13px; letter-spacing:.18em; text-transform:uppercase;
  color:#e2b95e; font-weight:600
}
#confirm p{
  margin:0 0 18px; font-size:13.5px; line-height:1.55; color:#cfc4ab; letter-spacing:.02em
}
#confirm p b{ color:#f2e3b6 }
#confirm .cfrow{ display:flex; gap:10px; justify-content:center }
#confirm button{
  font:inherit; font-size:11px; letter-spacing:.14em; text-transform:uppercase;
  padding:9px 16px; border-radius:8px; cursor:pointer
}
#confirm .gho{
  background:transparent; border:1px solid rgba(255,255,255,.22); color:#b6ab95
}
#confirm .gho:hover{ border-color:rgba(255,255,255,.4); color:#e8dcc2 }
#confirm .pri{
  background:rgba(200,162,74,.16); border:1px solid rgba(212,172,86,.75); color:#f2e3b6
}
#confirm .pri:hover{ background:rgba(200,162,74,.3) }
</style>"""

JS = """
// ---------------- modales de confirmacion ----------------
let modalAbierto = false;
function confirmar(titulo, texto, si, no, onSi, onNo){
  $('cfTitle').textContent = titulo;
  $('cfText').innerHTML = texto;
  $('cfYes').textContent = si;
  $('cfNo').textContent = no;
  $('confirm').classList.add('on');
  modalAbierto = true;
  const cerrar = ()=>{
    $('confirm').classList.remove('on');
    modalAbierto = false;
    $('cfYes').onclick = null; $('cfNo').onclick = null; $('confirm').onclick = null;
  };
  $('cfYes').onclick = ()=>{ cerrar(); if(onSi) onSi(); };
  $('cfNo').onclick  = ()=>{ cerrar(); if(onNo) onNo(); };
  $('confirm').onclick = e=>{ if(e.target && e.target.id === 'confirm'){ cerrar(); if(onNo) onNo(); } };
  window.__cfCancelar = ()=>{ cerrar(); if(onNo) onNo(); };
}

function pedirEscape(){
  if(!D || D.kind !== 'mob' || modalAbierto) return;
  const suelo = (G.lvl - 1) * EXP_NIVEL;
  const coste = Math.round(G.exp - Math.max(suelo, G.exp - COSTE_ESCAPE));
  confirmar('Dejar el combate',
    coste > 0
      ? 'Vas a escaparte del combate y perder <b>' + coste + ' de experiencia</b>. La criatura no muere: solo te alejas.'
      : 'Vas a escaparte sin perder experiencia, porque ya estás en el suelo de tu nivel. La criatura no muere.',
    'escapar', 'seguir luchando',
    ()=> escaparDuelo());
}

try{
  if($('dFlee')) $('dFlee').onclick = ()=> pedirEscape();
  // gancho de prueba: simula un reto de otro jugador
  window.__cfSimulaReto = (nombre)=> pvpRecibe({ t:'reto', de:'remoto-1', nombre: nombre || 'gama' });
}catch(e){}
"""


def apply(out):
    # flee button: it now asks for confirmation (and finally responds to clicks)
    old_key = """document.addEventListener('keydown', e=>{
  if(e.key === 'Escape' && D && D.kind === 'mob'){ e.preventDefault(); escaparDuelo(); }
});"""
    new_key = """document.addEventListener('keydown', e=>{
  if(e.key !== 'Escape') return;
  if(modalAbierto){ e.preventDefault(); if(window.__cfCancelar) window.__cfCancelar(); return; }
  if(D && D.kind === 'mob'){ e.preventDefault(); pedirEscape(); }
});"""
    assert old_key in out, "gancho de Escape no encontrado"
    out = out.replace(old_key, new_key)

    assert HTML_OLD in out
    out = out.replace(HTML_OLD, HTML_NEW, 1)
    out = out.replace("</style>", CSS, 1)

    # accepting another player's challenge goes through the modal
    old_accept = """  if(retoPend){
    const r = retoPend; retoPend = null;
    pvpEnviar({ t:'acepta', to: r.de });
    toast2('aceptas el reto de ' + r.nombre);
    return true;
  }"""
    new_accept = """  if(retoPend){
    if(modalAbierto) return true;
    const r = retoPend;
    confirmar('Reto de ' + r.nombre,
      'Te reta a un duelo de ' + PVP_RONDAS + ' preguntas. Los dos peleáis con la vida que lleváis: cada fallo duele.',
      'aceptar', 'rechazar',
      ()=>{ retoPend = null; pvpEnviar({ t:'acepta', to: r.de }); toast2('aceptas el reto de ' + r.nombre); },
      ()=>{ retoPend = null; toast2('rechazas el reto de ' + r.nombre); });
    return true;
  }"""
    assert old_accept in out, "aceptar reto no encontrado"
    out = out.replace(old_accept, new_accept)

    # with the modal open neither the question clock nor the challenge clock runs
    out = out.replace("function tickDuelo(dt){\n  if(!D || D.locked) return;",
                      "function tickDuelo(dt){\n  if(!D || D.locked || modalAbierto) return;")
    out = out.replace("if(retoPend){ retoPend.t -= dt; if(retoPend.t <= 0) retoPend = null; }",
                      "if(retoPend && !modalAbierto){ retoPend.t -= dt; if(retoPend.t <= 0) retoPend = null; }")

    assert "\nsyncHUD();" in out
    out = out.replace("\nsyncHUD();", JS + "\nsyncHUD();", 1)
    return out

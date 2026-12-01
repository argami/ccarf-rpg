"""Morir cancela cualquier pelea en curso.

Si caes con mas de una criatura encima, el duelo se corta en el acto, se cierra
la ficha, se anula el reto PvP pendiente y todas las que te perseguian sueltan y
se apartan, para que al despertar en la posada no sigas enganchado a nada.
"""

JS = r"""
// ---- morir corta el combate y suelta a todo el que te iba detras ----
function cancelarCombates(){
  try{
    // el duelo de criatura se corta aqui mismo y se cierra el careo
    if(typeof D !== 'undefined' && D) D = null;
    if(typeof G !== 'undefined') G.inDuel = false;
    const dv = $('duel'); if(dv) dv.classList.remove('on');
    document.body.classList.remove('induell');
    const fl = $('dFlee'); if(fl) fl.classList.remove('on');
    const dt = $('dTimer'); if(dt) dt.style.width = '0%';
    const dr = $('dRes'); if(dr) dr.textContent = '';
    const dop = $('dOpts'); if(dop) dop.innerHTML = '';
    const dq = $('dQ'); if(dq) dq.textContent = '';
    if(typeof ultimoMob !== 'undefined') ultimoMob = null;

    // el PvP en curso se da por perdido y se limpia
    if(typeof pvp !== 'undefined' && pvp){
      try{ pvpEnviar({ t:'timeout', d: pvp.id, r: pvp.r }); }catch(e){}
      pvp = null;
    }
    if(typeof retoPend !== 'undefined') retoPend = null;

    // todas las criaturas que te estaban persiguiendo sueltan y se alejan
    const lista = (window.__dbg && __dbg.mobs) ? __dbg.mobs : [];
    lista.forEach(function(m){
      if(!m || m.dead) return;
      if(m.aggro || m.cerca || m.target){
        m.cerca = 0; m.target = null;
        try{ apartarDelCombate(m); }catch(e){ m.aggro = false; m.cool = 25; }
      }
    });
  }catch(e){}
}
"""


def _sub(out, old, new, label):
    if out.count(old) != 1:
        raise SystemExit('muerte_patch: %s -> %d coincidencias' % (label, out.count(old)))
    return out.replace(old, new)


def apply(out: str) -> str:
    out = _sub(out, 'function morir(){', JS + '\nfunction morir(){', 'js')
    out = _sub(out,
        "function morir(){\n  G.dead = true; G.inDuel = false;\n  duelEl.classList.remove('on');",
        "function morir(){\n  G.dead = true; G.inDuel = false;\n  duelEl.classList.remove('on');\n"
        "  cancelarCombates();   // caer cancela la pelea y suelta a los que te acosaban",
        'llamada')
    # gancho para poder probarlo
    out = _sub(out, "try { window.__dbg.pvp = {",
               "try { window.__dbg.cancelarCombates = cancelarCombates; window.__dbg.morir = morir; window.__dbg.pvp = {",
               'debug')
    return out


def post_patch(out: str) -> str:
    return out

"""Dying cancels any fight in progress.

If you fall with more than one creature on you, the duel is cut at once, the
panel closes, the pending PvP challenge is voided and every pursuer lets go and
steps away, so that waking up at the inn you are not still tied to anything.

The wake-up at the inn is also the moment the punished state (half the health,
back at the inn) is written to the save: `morir()` calls `guardarPartida()`
right after the punishment is applied.
"""

JS = r"""
// ---- dying cuts the fight and releases everyone chasing you ----
function cancelarCombates(){
  try{
    // the creature duel is cut right here and the face-off closes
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

    // the PvP in progress is counted as lost and cleared
    if(typeof pvp !== 'undefined' && pvp){
      try{ pvpEnviar({ t:'timeout', d: pvp.id, r: pvp.r }); }catch(e){}
      pvp = null;
    }
    if(typeof retoPend !== 'undefined') retoPend = null;

    // all creatures that were chasing you let go and back away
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
        raise SystemExit('death_patch: %s -> %d matches' % (label, out.count(old)))
    return out.replace(old, new)


def apply(out: str) -> str:
    out = _sub(out, 'function morir(){', JS + '\nfunction morir(){', 'js')
    out = _sub(out,
        "function morir(){\n  G.dead = true; G.inDuel = false;\n  duelEl.classList.remove('on');",
        "function morir(){\n  G.dead = true; G.inDuel = false;\n  duelEl.classList.remove('on');\n"
        "  cancelarCombates();   // falling cancels the fight and releases those harassing you",
        'llamada')
    # the punished state (half HP, back at the inn) is the one that persists:
    # the save fires the moment the punishment is applied, not when you fall
    out = _sub(out,
        "    toast2('despiertas en la posada con la mitad de la vida');\n"
        "    setTimeout(()=>{ try{ abrirRevision(window.__rev); }catch(e){} }, 600);",
        "    toast2('despiertas en la posada con la mitad de la vida');\n"
        "    guardarPartida();   // half HP at the inn is saved at once, before any reload\n"
        "    setTimeout(()=>{ try{ abrirRevision(window.__rev); }catch(e){} }, 600);",
        'guardado')
    # hook so it can be tested
    out = _sub(out, "try { window.__dbg.pvp = {",
               "try { window.__dbg.cancelarCombates = cancelarCombates; window.__dbg.morir = morir; window.__dbg.pvp = {",
               'debug')
    return out


def post_patch(out: str) -> str:
    return out

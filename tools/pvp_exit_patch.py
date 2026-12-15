"""A way out of a real PvP duel.

Two bugs, one hole: if the rival vanishes (closed tab, left the world) the
client stays locked on "waiting for the rival" because the referee only moves
the duel forward when both seats answer, and Escape did nothing there — it was
wired to creature duels only. Also, every closure the Durable Object decides by
itself (stale-draw expiry, a rival that walked away) arrives as a standalone
`fin` message the client never listened for.

1. Escape in a real duel opens the same confirm modal the creature duel uses;
   conceding exits the card at once (the referee resolves the rival's side).
2. A standalone `fin` from the Durable Object closes the card like a normal
   round-fin, so expiry and leaves also release the remaining player.
"""

DISPATCH_VIEJO = "    if(d.t === 'reto' || d.t === 'duelo' || d.t === 'ronda'){ pvpRecibe(d); return; }"
DISPATCH_NUEVO = "    if(d.t === 'reto' || d.t === 'duelo' || d.t === 'ronda' || d.t === 'fin'){ pvpRecibe(d); return; }"

FIN_VIEJO = """function pvpRecibe(d){
  if(d.t === 'reto'){"""
FIN_NUEVO = """function pvpRecibe(d){
  if(d.t === 'fin'){            // the server closed the duel: expiry, or the rival left
    if(!pvp || pvp.id !== d.d) return;
    pvpFin(d.fin || { ganador: 'empate' });
    return;
  }
  if(d.t === 'reto'){"""

ESCAPE_VIEJO = """  if(D && D.kind === 'mob'){ e.preventDefault(); pedirEscape(); }
});"""
ESCAPE_NUEVO = """  if(D && D.kind === 'mob'){ e.preventDefault(); pedirEscape(); }
  if(pvp){ e.preventDefault(); pedirEscapePvp(); }
});"""

CONFIRM_FIN_VIEJO = """  window.__cfSimulaReto = (nombre)=> pvpRecibe({ t:'reto', de:'remoto-1', nombre: nombre || 'gama' });
}catch(e){}"""

SALIDA = """
// ---------------- real duel exit: concede with Escape, obey the referee ----------------
function pvpAbandonar(){
  if(!pvp) return;
  pvpEnviar({ t:'abandona', d: pvp.id });   // the referee closes it for the rival
  pvp = null;
  $('dTimer').style.width = '0%';
  $('dRes').innerHTML = '<b>sales del duelo.</b> el rival se queda con él.';
  const b = document.createElement('button');
  b.className = 'dopt'; b.id = 'dClose'; b.style.textAlign = 'center'; b.textContent = 'continuar';
  b.onclick = ()=>{
    duelEl.classList.remove('on');
    document.body.classList.remove('induell');
    G.inDuel = false;
  };
  $('dOpts').innerHTML = '';
  $('dOpts').appendChild(b);
}

function pedirEscapePvp(){
  if(!pvp || modalAbierto) return;
  confirmar('Abandonar el duelo',
    'Sales del duelo y <b>el rival conserva la victoria</b>. Úsalo si el rival desapareció o dejó de contestar.',
    'abandonar', 'seguir peleando',
    ()=> pvpAbandonar());
}
"""

DBG_VIEJO = """try { window.__dbg.pvp = {
  get estado(){ return pvp; }, get reto(){ return retoPend; },
  tecla: pvpTecla, responder: pvpResponder, recibir: pvpRecibe
}; } catch(e) {}"""
DBG_NUEVO = """try { window.__dbg.pvp = {
  get estado(){ return pvp; }, get reto(){ return retoPend; },
  tecla: pvpTecla, responder: pvpResponder, recibir: pvpRecibe,
  escapa: pedirEscapePvp, abandona: pvpAbandonar
}; } catch(e) {}"""


def apply(out):
    assert DISPATCH_VIEJO in out, "dispatch pvp no encontrado"
    out = out.replace(DISPATCH_VIEJO, DISPATCH_NUEVO, 1)

    assert FIN_VIEJO in out, "pvpRecibe no encontrado"
    out = out.replace(FIN_VIEJO, FIN_NUEVO, 1)

    assert ESCAPE_VIEJO in out, "gancho Escape del modal no encontrado"
    out = out.replace(ESCAPE_VIEJO, ESCAPE_NUEVO, 1)

    # the exit functions land right after the confirm block's output so
    # `confirmar` and `modalAbierto` are already declared above
    assert CONFIRM_FIN_VIEJO in out, "bloque confirm no encontrado"
    out = out.replace(CONFIRM_FIN_VIEJO, CONFIRM_FIN_VIEJO + SALIDA, 1)

    assert DBG_VIEJO in out, "exposición __dbg.pvp no encontrada"
    out = out.replace(DBG_VIEJO, DBG_NUEVO, 1)
    return out

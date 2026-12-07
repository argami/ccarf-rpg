#!/usr/bin/env python3
"""Player metrics read from the existing game state only. Read-only: zero
writes to the Worker/D1/KV, no new save columns, no new log events.

window.__stats() -> { porMazo: {D1..D5}, racha: int, tiempoMedio: seconds|null }

- porMazo: every entry with res==='gana' in window.__log.revs() (the slim copy
  persisted in localStorage['ccarf_log_v1']) adds +1 to EACH distinct deck seen
  in its questions (d.preguntas[].d, decks D1..D5). It is the only duel-to-deck
  link the saved data carries, and PvP counts the same way.
- racha: consecutive res==='gana' entries counted from the newest one
  backwards. pierde / empate / muerte / sin-respuesta cut it; escapes never
  reach the register (cerrarDuelo does not call registrarCombate), so there is
  nothing in the state to break it with.
- tiempoMedio: mean duration of the duels finished IN THIS SESSION. Nothing in
  the existing state records a duration (the save carries a single ts), so the
  patch measures the pair in memory: empezarDuelo stamps a start, and
  registrarCombate — the one door every finished duel goes through — closes
  it. Milliseconds; exposed as seconds with one decimal, null when empty (the
  panel prints the dash). Never persisted.
"""

STATS = r"""
// ---------------- player stats: metrics read from the existing state
// read-only: everything below reads state that already exists
// (ccarf_log_v1 through window.__log.revs()); no new save fields, no writes.
window.__stats = function(){
  const revs = (window.__log && window.__log.revs && window.__log.revs()) || [];
  const porMazo = { D1: 0, D2: 0, D3: 0, D4: 0, D5: 0 };
  for(const r of revs){
    if(!r || r.res !== 'gana') continue;
    const dek = [];                                          // one win counts each distinct deck it touched
    ((r.d && r.d.preguntas) || []).forEach(function(c){
      if(c && c.d >= 1 && c.d <= 5 && dek.indexOf(c.d) < 0) dek.push(c.d);
    });
    dek.forEach(function(k){ porMazo['D' + k]++; });
  }
  let racha = 0;                                             // trailing consecutive wins, newest backwards
  for(let i = revs.length - 1; i >= 0 && revs[i] && revs[i].res === 'gana'; i--) racha++;
  const durs = window.__dDur || [];
  const tiempoMedio = durs.length
    ? Math.round(durs.reduce(function(a, b){ return a + b; }, 0) / durs.length / 100) / 10
    : null;                                                  // seconds (1 decimal); session-only, dash when null
  return { porMazo: porMazo, racha: racha, tiempoMedio: tiempoMedio };
};
window.__dDur = [];          // durations (ms) of the duels finished this session; never persisted
"""


def _sub(out, old, new, label):
    if out.count(old) != 1:
        raise SystemExit('stats_data_patch: %s -> %d coincidencias' % (label, out.count(old)))
    return out.replace(old, new)


def apply(out):
    # duration pair, side 1: a real duel start (past the guard) opens the clock
    out = _sub(out,
               "function empezarDuelo(kind, foe){\n  if(G.inDuel || G.dead) return;",
               "function empezarDuelo(kind, foe){\n  if(G.inDuel || G.dead) return;\n"
               "  window.__dStart = performance.now();   // duel duration: closed by registrarCombate",
               'ancla empezarDuelo')

    # the gancho and side 2 of the pair, injected at the duel register itself
    cierre = ("  try{ if(window.__dStart != null){ "
              "(window.__dDur = window.__dDur || []).push(performance.now() - window.__dStart); "
              "window.__dStart = null; } }catch(e){}")
    out = _sub(out,
               "// every finished duel leaves its line and keeps the review for the link\n"
               "function registrarCombate(rev){\n  if(!rev || !rev.d) return;",
               STATS + "\n// every finished duel leaves its line and keeps the review for the link\n"
               "function registrarCombate(rev){\n  if(!rev || !rev.d) return;\n" + cierre,
               'ancla registrarCombate')
    return out

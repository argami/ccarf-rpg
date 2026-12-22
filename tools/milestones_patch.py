#!/usr/bin/env python3
"""Playable milestones: the funnel, measured instead of guessed ([P1#23]).

Until now the kingdom only counted sync: "202 of 206 players are level 1"
could be read from the saves table, but not *why*. This adds the other half —
what a player actually reaches — as one Analytics Engine point per milestone,
sent to `POST /ev` the moment it happens:

    creado          a new save code was created
    pelea_iniciada  a duel screen opened (kind, questions, boss, domain)
    respuesta       a question was answered (ok/ko, domain, milliseconds)
    muerte          the player died (level, zone)
    duelo           a mirror (PvP) duel resolved (won/lost)
    sube_nivel      a level was reached (the level)
    sesion          ONE summary per session, the A8 minimum:
                    {creado, primera_criatura, primer_duelo, primer_nivel,
                    minutos} — minutes since the session started, -1 = never.
                    Its second label (P1#30) is 'movil' or 'escritorio', which
                    is how the funnel answers "how many phones land and never
                    fight"; default 'escritorio' when the touch layer is absent.

Identity: `sha256(code)` truncated to 16 hex, computed in the browser with the
same digest the Worker uses for the sync events, so a milestone and a save are
the same row (`blob1`) and the funnel joins both streams. The code itself
never leaves the browser for these events, and no new storage appears: the
dataset is the warehouse and `/stats` reads it.

Volume is bounded by construction: an event per milestone, never per frame.
The session summary goes once per page load (pagehide/visibilitychange), and
if the tab dies without either, only that summary is lost — the milestones
themselves already left.

Deliberately not instrumented here: the sync itself (`/p/<code>` already
writes `rpg-pull/new/push` with the same hash) and errors (`/err`, `rpg-err`).
"""

ANCLA_JS = "// ---------------- travelling state"

JS = r"""
// ================= playable milestones (P1#23) =================
// The funnel is measured, not guessed: one Analytics Engine point each time a
// player reaches something, plus one summary per session. The identity is
// sha256(code) truncated to 16 hex — the hash the Worker already writes next
// to every save — so the funnel and the saves count the same people. The code
// itself never leaves the browser for these events.
const EV = {
  t0: Date.now(),
  creado: 0, criatura: -1, duelo: -1, nivel: -1,
  enviada: false,      // the session summary goes once per page load
  cola: null,          // one send at a time, in order
  hash: null, cache: null,
};
// minutes since the session started, two decimals: enough to read a funnel,
// small enough to stay a number in the dataset
function evMinuto(){
  return Math.round((Date.now() - EV.t0) / 600) / 100;
}
function evCodigo(){
  try{ const s = leerSync(); return (s && s.code) ? s.code : null; }catch(e){ return null; }
}
function evHash(code){
  if(EV.hash && EV.cache === code) return Promise.resolve(EV.hash);
  return crypto.subtle.digest('SHA-256', new TextEncoder().encode(code)).then(buf=>{
    EV.hash = [...new Uint8Array(buf)].slice(0, 8)
      .map(b=>b.toString(16).padStart(2, '0')).join('');
    EV.cache = code;
    return EV.hash;
  });
}
// one point per milestone, never per frame. Sends are chained so they arrive in
// the order they happened; any failure is swallowed — a lost milestone cannot
// cost a player a save or a frame.
function evEnviar(ev, dobles, etiquetas){
  try{
    const code = evCodigo();
    if(!code) return;                 // no save, no row: an anonymous milestone
                                      // is noise in every funnel query
    const cuerpo = { ev: ev, d: (dobles || []).slice(0, 5), b: (etiquetas || []).slice(0, 2) };
    EV.cola = (EV.cola || Promise.resolve())
      .then(()=> evHash(code))
      .then(h=>{
        cuerpo.h = h;
        return fetch(RPGBASE + '/ev', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(cuerpo),
          keepalive: true,
        });
      })
      .catch(()=>{});
  }catch(e){}
}
function evBuild(){
  try{ return (typeof selloBuild === 'function') ? selloBuild() : ''; }catch(e){ return ''; }
}
function evZona(){
  try{
    const z = zoneAt(me.pos.x, me.pos.z);
    return (z && z.id != null) ? String(z.id) : '';
  }catch(e){ return ''; }
}
// ---- the hooks the game calls, one per milestone ----
function evCreado(){
  EV.creado = 1;
  evEnviar('creado', [1], [String(personajeElegido || '')]);
}
function evPelea(kind, foe, dom, nPreg){
  if(kind === 'pvp'){ if(EV.duelo < 0) EV.duelo = evMinuto(); }
  else if(EV.criatura < 0) EV.criatura = evMinuto();
  evEnviar('pelea_iniciada', [nPreg || 0, (foe && foe.boss) ? 1 : 0],
           [kind || '', String(dom || '')]);
}
function evRespuesta(pregunta, ok, ms){
  evEnviar('respuesta', [ok ? 1 : 0, Math.round(ms || 0)],
           [String((pregunta && pregunta.d) || '')]);
}
function evMuerte(){
  evEnviar('muerte', [G.lvl || 1], [evZona()]);
}
function evDuelo(d, res){
  evEnviar('duelo', [res === 'gana' ? 1 : 0], [(d && d.kind) || 'pvp']);
}
function evNivel(lvl){
  if(EV.nivel < 0) EV.nivel = evMinuto();
  evEnviar('sube_nivel', [lvl || 0], [evZona()]);
}
// the A8 minimum: one row per session, sent when the tab closes
function evSesion(){
  if(EV.enviada) return;
  EV.enviada = true;
  evEnviar('sesion', [EV.creado, EV.criatura, EV.duelo, EV.nivel, evMinuto()],
           [evBuild(), evPlataforma()]);
}
// [P1#30] which device the session came from, as the second label of the one
// row per session: "share of mobile sessions, and how many of them ever open a
// fight" is a GROUP BY on this label, not a second series. Coarse pointer is a
// phone or a tablet; a desktop with a mouse reports 'escritorio' (and the touch
// layer is what answers, so there is one definition, not two).
function evPlataforma(){
  try{
    return (window.__tactil && __tactil.plataforma) ? __tactil.plataforma() : 'escritorio';
  }catch(e){ return 'escritorio'; }
}
addEventListener('pagehide', evSesion);
addEventListener('visibilitychange', ()=>{ if(document.visibilityState === 'hidden') evSesion(); });
"""


def _sub(out: str, old: str, new: str, name: str) -> str:
    assert out.count(old) == 1, "milestones: anchor %s x%d" % (name, out.count(old))
    return out.replace(old, new, 1)


def apply(out: str) -> str:
    s = out

    # the payload lives with the save code: it reads leerSync/RPGBASE/devId
    s = _sub(s, ANCLA_JS, JS + "\n" + ANCLA_JS, "js")

    # a new character: the moment the code exists
    s = _sub(s,
             "  escribirSync({ code, rev: 0, last: 0 });\n  mostrarCodigo(code);",
             "  escribirSync({ code, rev: 0, last: 0 });\n  mostrarCodigo(code);\n"
             "  evCreado();",
             "creado")

    # a fight opens: creature or mirror duel, with the domain it will ask about
    s = _sub(s,
             "locked:false, t: T_PREGUNTA, out:null };\n  duelEl.classList.add('on');",
             "locked:false, t: T_PREGUNTA, out:null };\n"
             "  evPelea(kind, foe, dom, nPreg);\n  duelEl.classList.add('on');",
             "pelea_iniciada")

    # every question carries its own clock: the ms in `respuesta` is the time
    # the player spent on it, not the time since the fight started
    s = _sub(s,
             "  D.locked = false; D.t = T_PREGUNTA;",
             "  D.locked = false; D.t = T_PREGUNTA; D.q0 = Date.now();",
             "reloj pregunta")

    s = _sub(s,
             "  const acierto = idx === c.c;",
             "  const acierto = idx === c.c;\n"
             "  evRespuesta(c, acierto, D.q0 ? Date.now() - D.q0 : 0);",
             "respuesta")

    # running out of time is an answer too: ok=0 with the full window spent
    s = _sub(s,
             "  [...$('dOpts').children].forEach(b=> b.disabled = true);\n  if(D.kind === 'mob'){",
             "  [...$('dOpts').children].forEach(b=> b.disabled = true);\n"
             "  evRespuesta(D.preguntas[D.i], 0, D.q0 ? Date.now() - D.q0 : T_PREGUNTA * 1000);\n"
             "  if(D.kind === 'mob'){",
             "agotado")

    # a mirror duel is `duelo`; creature fights are already `pelea_iniciada`
    s = _sub(s,
             "  const d = D; D = null;\n  window.__rev = { d, res };",
             "  const d = D; D = null;\n  if(d.kind === 'pvp') evDuelo(d, res);\n"
             "  window.__rev = { d, res };",
             "duelo")

    s = _sub(s,
             "function morir(){\n  G.dead = true; G.inDuel = false;",
             "function morir(){\n  evMuerte();\n  G.dead = true; G.inDuel = false;",
             "muerte")

    # a level takes hours: the milestone that says the funnel is not a wall
    s = _sub(s,
             "    guardarPartida();            // a level takes hours: saved the moment it lands",
             "    guardarPartida();            // a level takes hours: saved the moment it lands\n"
             "    evNivel(lvl);",
             "sube_nivel")

    return s

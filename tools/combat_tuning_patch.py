#!/usr/bin/env python3
"""Combat tuned with data: one block of numbers and a clock that reads ([P1#25]).

The premise of the card was "25 damage per miss over 100 HP and 60 s per
question punish the beginner". Measured against the product's own data it holds
only in part, and this patch follows the data:

  * the 25 is the **mirror** (PvP) miss; a creature miss is 10, and with 1.2
    HP/s of regeneration outside a fight two misses of 20 never kill anyone
    (measured on 515 saves: 2 deaths in eleven days);
  * the **clock** does punish: the bank's questions run 138 words at the median
    and 170 at p95, which is 55-68 s of reading at 150 wpm *before* thinking,
    and a timeout counts as a miss (damage, no experience). 60 s was charging
    for reading speed;
  * what actually walls the beginner is the **experience curve**: 144 per level
    at 12 per creature win is 12 wins for the first level, and 90.9% of the
    saves (468 of 515) never beat a single creature, 89.5% have exactly 0 exp.

So: EXP_NIVEL 144 -> 60 with 15 per win (four wins per level), DMG.pvp 25 -> 15,
DMG.mob 10 -> 8, and a per-question clock of `30 s + words / 150 wpm` clamped to
45-120 s (median budget 85 s, p95 98 s, max 106 s) instead of a flat 60.

Nothing here is a loose number: life, damage, prizes, the clock's reading rate
and its margin are named constants, and `tools/test_combat_tuning.mjs` fails if
any of them is duplicated back into the page. The prose that quotes a number
(the help screen's "60 por nivel", the flee button's "−10 exp") is checked
against those constants for the same reason.
"""

# the template's constants sit in one line; the new block replaces them
OLD = """const G = { hp:100, hpMax:100, exp:0, lvl:1, coins:0, inDuel:false, dead:false, jugando:false };
const EXP_NIVEL = 144, NIVEL_TOPE = 5;
const DMG = { pvp:25, mob:10 };
const T_PREGUNTA = 60;"""

NEW = """// ================= combat tuning (P1#25) =================
// Every number a duel charges, its clock and its prize lives in this block:
// tuning is a one-block edit, and the tests read these names, not guesses.
const HP_BASE = 100, HP_NIVEL = 20;             // life, and life per level
const EXP_NIVEL = 60, NIVEL_TOPE = 5;           // four creature wins per level
const DMG = { mob: 8, pvp: 15, pvpCierre: 10 }; // life per missed question
const EXP_PREMIO = { mob: 15, pvp: 60, huir: 10 };
const MON_PREMIO = { mob: 2, pvp: 5 };
const CURA_PREMIO = 15;                         // life back after winning
// The clock reads the question. 150 wpm is what this audience gets out of
// English technical prose, 30 s is the thinking margin, and the clamps stop a
// one-line question from becoming a reflex test or a paragraph from eating a
// whole fight.
const T_LECTURA = { wpm: 150, margen: 30, min: 45, max: 120 };
const T_PREGUNTA = 90;                          // fallback: a question with no text
function relojDe(c){
  const texto = c ? ((c.s || '') + ' ' + (c.q || '') + ' ' + ((c.o || []).join(' '))) : '';
  const palabras = texto.split(/\\s+/).filter(Boolean).length;
  const seg = T_LECTURA.margen + palabras / T_LECTURA.wpm * 60;
  return Math.round(Math.min(T_LECTURA.max, Math.max(T_LECTURA.min, seg)));
}

const G = { hp:HP_BASE, hpMax:HP_BASE, exp:0, lvl:1, coins:0, inDuel:false, dead:false, jugando:false };"""


def _sub(out: str, old: str, new: str, name: str) -> str:
    assert out.count(old) == 1, "combat_tuning: anchor %s x%d" % (name, out.count(old))
    return out.replace(old, new, 1)


def apply(out: str) -> str:
    s = out

    # ---- 1. one block of numbers (life, damage, prizes, the clock) ----
    s = _sub(s, OLD, NEW, "bloque")

    # life per level reads the same base
    s = _sub(s,
             "function hpMaxDe(lvl){ return 100 + 20*(lvl-1); }",
             "function hpMaxDe(lvl){ return HP_BASE + HP_NIVEL*(lvl-1); }",
             "hpMaxDe")

    # ---- 2. the clock of a question is the question's own clock ----
    # milestones_patch owns the `D.q0` half of this line; the budget is ours
    s = _sub(s,
             "  D.locked = false; D.t = T_PREGUNTA; D.q0 = Date.now();",
             "  D.locked = false; D.t = D.t0 = relojDe(c); D.q0 = Date.now();",
             "reloj pregunta")

    s = _sub(s,
             "  $('dTimer').style.width = Math.max(0, D.t / T_PREGUNTA * 100) + '%';",
             "  $('dTimer').style.width = Math.max(0, D.t / (D.t0 || T_PREGUNTA) * 100) + '%';",
             "barra reloj")

    # a timeout reports the window the question actually had
    s = _sub(s,
             "evRespuesta(D.preguntas[D.i], 0, D.q0 ? Date.now() - D.q0 : T_PREGUNTA * 1000);",
             "evRespuesta(D.preguntas[D.i], 0, D.q0 ? Date.now() - D.q0"
             " : (D.t0 || T_PREGUNTA) * 1000);",
             "agotado ms")

    # ---- 3. prizes name their constants (text and wallet stay in step) ----
    s = _sub(s,
             "    gana:  d.kind==='pvp'\n"
             "      ? 'Has ganado. <b>+60 experiencia</b>, <b>+5 claudes</b>.'\n"
             "      : 'Criatura vencida. <b>+12 experiencia</b>, <b>+2 claudes</b>.',",
             "    gana:  d.kind==='pvp'\n"
             "      ? 'Has ganado. <b>+' + EXP_PREMIO.pvp + ' experiencia</b>, '\n"
             "        + '<b>+' + MON_PREMIO.pvp + ' claudes</b>.'\n"
             "      : 'Criatura vencida. <b>+' + EXP_PREMIO.mob + ' experiencia</b>, '\n"
             "        + '<b>+' + MON_PREMIO.mob + ' claudes</b>.',",
             "texto premio")

    s = _sub(s,
             "    if(d.kind === 'pvp'){ darExp(60); G.coins += 5; }",
             "    if(d.kind === 'pvp'){ darExp(EXP_PREMIO.pvp); G.coins += MON_PREMIO.pvp; }",
             "premio pvp")

    s = _sub(s,
             "      if(d.foe && !d.foe.beaten){ d.foe.beaten = true; darExp(12); }\n"
             "      G.coins += 2;",
             "      if(d.foe && !d.foe.beaten){ d.foe.beaten = true; darExp(EXP_PREMIO.mob); }\n"
             "      G.coins += MON_PREMIO.mob;",
             "premio criatura")

    s = _sub(s,
             "    G.hp = Math.min(G.hpMax, G.hp + 15);",
             "    G.hp = Math.min(G.hpMax, G.hp + CURA_PREMIO);",
             "curacion")

    # ---- 4. the mirror duel: its prize and its closing penalty ----
    s = _sub(s,
             "  if(gane){ darExp(fin.exp || 60); G.coins += (fin.coins || 5); }\n"
             "  else if(!empate){ herir(10); }",
             "  if(gane){ darExp(fin.exp || EXP_PREMIO.pvp); G.coins += (fin.coins || MON_PREMIO.pvp); }\n"
             "  else if(!empate){ herir(DMG.pvpCierre); }",
             "pvp cierre")

    # ---- 5. fleeing costs the named prize, not a stray 10 ----
    s = _sub(s,
             "const COSTE_ESCAPE = 10;",
             "const COSTE_ESCAPE = EXP_PREMIO.huir;",
             "huir")

    # ---- 6. the prose that quotes a number follows the constant ----
    s = _sub(s,
             "Cada acierto deja experiencia: 144 por nivel, hasta el nivel 5.",
             "Cada acierto deja experiencia: 60 por nivel, hasta el nivel 5.",
             "ayuda nivel")

    # the clock is no longer a flat 60 s: the help cannot promise one either
    s = _sub(s,
             "te planta cara: una pregunta, sesenta segundos. Aciertas y cae; fallas y te quita vida.",
             "te planta cara: una pregunta y el tiempo que pide leerla. Aciertas y cae; fallas y te quita vida.",
             "ayuda reloj")

    # the mirror duel's damage is a constant, and the help quotes the constant
    s = _sub(s,
             "cinco preguntas y 25 de da&ntilde;o por fallo",
             "cinco preguntas y 15 de da&ntilde;o por fallo",
             "ayuda pvp")

    # ---- 7. a handle for the measurement: the live values, not the source ----
    s = _sub(s,
             "    Object.assign(window.__dbg.duelo, { escapar: escaparDuelo });",
             "    Object.assign(window.__dbg.duelo, { escapar: escaparDuelo });\n"
             "    window.__dbg.combate = {\n"
             "      get hp(){ return G.hp; }, get hpMax(){ return G.hpMax; },\n"
             "      get exp(){ return G.exp; }, get lvl(){ return G.lvl; },\n"
             "      get hpBase(){ return HP_BASE; }, get expNivel(){ return EXP_NIVEL; },\n"
             "      dmg: Object.assign({}, DMG), premios: Object.assign({}, EXP_PREMIO),\n"
             "      monedas: Object.assign({}, MON_PREMIO), cura: CURA_PREMIO,\n"
             "      lectura: Object.assign({}, T_LECTURA), relojDe,\n"
             "    };",
             "gancho combate")

    return s

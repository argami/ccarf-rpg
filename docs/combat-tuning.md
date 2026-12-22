# Combat tuned with data ([P1#25])

The card said: *25 damage per miss over 100 HP and 60 s per question punish the
beginner*. Half of that is the game; the other half is the mirror duel, which a
first-timer rarely meets. This documents what the product's own data says, the
five values that changed, and the same-script measurement that shows the change.

## What the data says (three sources, none of them an opinion)

### 1. Production saves — the experience curve is the wall

Real rows from the RPG D1 (`partidas`), read on 2026-12-22. 515 saves over
eleven days:

| level | saves | exp at that level | what it means |
|---|---|---|---|
| 1 | 507 (98.4 %) | 461 saves at **0 exp**, 47 at 12-59, 2 at 60-143, max **96** | nobody reaches the first level in a session |
| 3 | 1 | 288 | the only save past a level by playing |
| 4-5 | 7 | none / 0 | test rows, not play |

**468 saves (90.9 %) never beat a single creature** (`vencidos` = 0); 44 beat
one or more. Coins: 460 saves at 0. That is not a damage curve, that is a
progress curve: 12 experience per creature win against **144 per level** is
twelve wins for the first level, and a win is 2 of 3 questions.

The query, for the record:

```sql
SELECT json_extract(payload,'$.lvl') lvl, count(*) n,
       min(json_extract(payload,'$.exp')) min_exp,
       round(avg(json_extract(payload,'$.exp')),1) avg_exp,
       max(json_extract(payload,'$.exp')) max_exp
  FROM partidas GROUP BY lvl ORDER BY lvl;
```

### 2. The shared question bank — real answer accuracy

The flashcards deck (`ccarf-cards.mazos`, 62 decks) grades the *same* 301
questions for the *same* audience: **1227 graded answers, 940 right, 287 wrong =
76.6 %**. Per domain: D1 73.3 %, D2 74.4 %, D3 75.8 %, D4 78.7 %, D5 81.2 %.

76.6 % per question is 86.6 % of 3-question fights won (`2 of 3`), so a
beginner wins most creature fights and still spends the session at level 1: the
curve, not the sword.

### 3. The question bank itself — 60 s was reading time

The duel asks the scenario, the question and four long options. Measured on the
301 questions actually shipped:

| words | p50 | p75 | p90 | p95 | max |
|---|---|---|---|---|---|
| | 138 | 146 | 159 | 170 | 191 |

At **150 wpm** — a fair rate for English technical prose read by a Spanish
speaker — that is 55 s at the median and 68 s at p95 **just to read**, before
thinking. **18 % of the bank cannot even be read in 60 s**; at 120 wpm it is
90 %. A timeout is a miss (damage and no experience), so the old clock was
charging for reading speed, not for knowledge.

And the 25? That is the *mirror* (PvP) miss; a creature miss is 10. Two
creature misses cost 20 of 100 and the page regenerates 1.2 HP/s outside a
fight, so PvE damage was never what killed anybody (2 deaths in 515 saves show
as `hp: 50`). The 25 lives in a 5-round duel against another player, where two
misses are half your life and four are a respawn.

## The values

All of them live in one block at the top of the duel section
(`tools/combat_tuning_patch.py`), and `tools/test_combat_tuning.mjs` fails if any
of them is written again as a literal:

| constant | before | after | why |
|---|---|---|---|
| `EXP_NIVEL` | 144 | **60** | 4 creature wins per level instead of 12. Level 5 at 240 exp (16 wins), so the castle is a goal of a few sessions, not a month |
| `EXP_PREMIO.mob` | 12 | **15** | one fight = a quarter of a level; the level-up is the rematch |
| `EXP_PREMIO.pvp` | 60 | 60 | a mirror duel is 4× a creature fight; unchanged on purpose |
| `EXP_PREMIO.huir` | 10 (literal) | 10 (`EXP_PREMIO.huir`) | named, so the flee button text can be checked against it |
| `DMG.mob` | 10 | **8** | measured: never fatal at 76.6 %, but a 50 % beginner bottomed at 42 HP in 8 fights; 8 keeps the cost and lifts that floor to 81 |
| `DMG.pvp` | 25 | **15** | the card's "25 over 100 HP": two misses are 30 % of life instead of 50 %, four are 60 % instead of a death |
| `DMG.pvpCierre` | 10 (literal in `pvp_patch`) | 10 (`DMG.pvpCierre`) | the closing penalty of a lost mirror duel was a stray `herir(10)` |
| `CURA_PREMIO` | 15 (literal) | 15 (`CURA_PREMIO`) | life back after a win |
| `MON_PREMIO` | 2 / 5 (literals) | 2 / 5 (`MON_PREMIO`) | claudes per win |
| `HP_BASE`, `HP_NIVEL` | 100 / 20 (literals) | 100 / 20 | "25 over 100 HP" is now a visible ratio, and `hpMaxDe` reads the same base |
| the clock | `T_PREGUNTA = 60` flat | **`30 s + words / 150 wpm`, clamped 45-120 s** | a question gets the time it takes to read it plus a thinking margin (median 85 s, p95 98 s, max 106 s) |

The clock is `relojDe(c)` (`T_LECTURA = { wpm: 150, margen: 30, min: 45, max: 120 }`),
it is computed per question in `preguntar()`, the bar divides by `D.t0`, and a
timeout reports `D.t0` milliseconds instead of a global 60 s. `T_PREGUNTA = 90`
survives only as the fallback for a question with no text.

The prose that quotes a number follows it: the help screen ("60 por nivel",
"una pregunta y el tiempo que pide leerla", "quince de daño por fallo"), the
flee button (−10 exp) and the landing (ES/EN) were updated in the same commit,
and the test asserts the two in-page numbers.

## The measurement (same script, both arms)

`tools/combat_bot.js` plays the page as a beginner: stands next to a creature,
answers with a **seeded** coin at the measured accuracy, closes the result
screen, repeats. It reads the player through hooks both arms already have, so
the base branch runs the same file.

```bash
# one session, 8 fights, 76.6 % accuracy, seed 11
mise exec python@3.14.6 -- python tools/probe.py --player T25D --ev --nosave \
  --js "window.__btp={acc:0.766,duelos:8,seed:11}" \
  --jsfile tools/combat_bot.js \
  --waitfor "window.__bt && window.__bt.fin" 330 \
  --js "JSON.stringify(window.__bt)" \
  --js "window.dispatchEvent(new Event('pagehide'))"
```

`--ev` keeps the milestones out of Analytics Engine; `--nosave` (new) answers
the save routes locally, so a measurement session leaves **no D1 row** for a
test character. Both are documented in `tools/probe.py`.

Fourteen sessions, seven per arm — four at the measured 76.6 %, three at 50 %
(a struggling beginner):

| arm | acc | fights | deaths | level-ups | HP floor (worst) | final exp | final level | first level (min) |
|---|---|---|---|---|---|---|---|---|
| before | 0.766 | 8 × 4 | 0 | **0.0** | 100 | 96 | 1.0 | never |
| after | 0.766 | 8 × 4 | 0 | **2.0** | 100 | 120 | 3.0 | 0.52-1.01 |
| before | 0.50 | 8 × 3 | 0 | **0.0** | **42** | 72 | 1.0 | never |
| after | 0.50 | 8 × 3 | 0 | **1.0** | **81** | 95 | 2.0 | 0.54-0.90 |

The `sesion` event ([P1#23]) says the same thing on the wire: `primer_nivel` is
`-1` in all seven `before` sessions and `0.52`-`1.01` minutes in all seven
`after` ones; `sube_nivel` fires twice per 76.6 % session instead of never.

Live checks on the built page:

- two deliberate misses: `hp 100 → 92 → 84`, still on your feet, no death
  screen (the old value would have left 80);
- the clock is per question: 138 words → **85 s**, 120 → 78, 144 → 88,
  178 → 101 (the formula, read from `D.t0` in a real fight);
- `__dbg.combate` exposes the live constants, so a reviewer reads the tuning the
  page is actually running, not the patch source.

## What this does not prove

- **Deaths did not go down; they were already zero.** At 76.6 % and 50 % per
  question the beginner never died of creature damage in either arm, with 10 or
  with 8 — the 1.2 HP/s of regeneration covers two misses per fight. The card's
  "25 damage per miss" is the mirror duel, and that is what dropped to 15. The
  real "rematch" lever the data pointed at is experience, and that is what the
  session table moves: 0 → 2 level-ups per session.
- **The PvP clock is still 12 s per round.** It is a synchronous, Durable
  Object-refereed duel (the DO closes an idle round at 45 s), so moving it means
  changing the server side too: out of this card's front scope, named
  `PVP_T` in `pvp_patch.py` for the card that takes it.
- **`respuesta.ms` is not human yet.** P1#23 is merged but not deployed, so no
  live milliseconds exist; the clock was chosen from the question text (words at
  150 wpm) and the same script will re-measure with p95 ms after the deploy.
  The bot answers in ~0.5 s, so its own `ms` are harness timings, not evidence of
  reading speed.
- **Existing saves re-level on their next win.** Level is derived from exp
  (`nivelDe`), so the 47 saves sitting at 12-59 exp will jump to level 2 the next
  time they win, and the one at 288 to level 5. That is a gift from the cheaper
  curve, not a bug, but it is a visible side effect.
- `tools/test_save_protocol.mjs` fails on the base branch too (`window is not
  defined` in its payload harness): pre-existing, not touched here.

## Re-running it

```bash
# both arms: the base branch in a git worktree, built with tools/build_arena.py
probe () {  # <repo-dir> <player> <seed> <acc>
  ( cd "$1" && mise exec python@3.14.6 -- python tools/probe.py \
      --player "$2" --ev --nosave \
      --js "window.__btp={acc:$4,duelos:8,seed:$3}" \
      --jsfile tools/combat_bot.js \
      --waitfor "window.__bt && window.__bt.fin" 330 \
      --js "JSON.stringify(window.__bt)" \
      --js "window.dispatchEvent(new Event('pagehide'))" )
}
probe ../base T25B 11 0.766     # before
probe .      T25D 11 0.766     # after
node tools/test_combat_tuning.mjs   # constants, clock, prose, stray literals
python tools/check_i18n.py          # the new prose is translated
```

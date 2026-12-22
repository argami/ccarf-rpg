# [P1#29] The cheat path, accepted: this is a study game

**Decision (2026-12-22): accepted and documented — option A.** The owner answered on the kanban card
`t_13adff3e` ("[P1#29] Validate answers server-side — PRODUCT DECISION"), after a decision brief with
three options:

- **A — accept and document** ← chosen. No code change; this page is the record.
- B — make the Durable Object validate the PvP round (recipe in §4, kept for the day it is reopened).
- C — move the whole correction to the Worker (questions served without answers, level/EXP/coins
  owned by the server).

Everything below was measured in the tree, not quoted from the plan: `main` @ `f1eedbc`.

## 1. What the client owns today

| What | Where | Measured |
|---|---|---|
| The whole item bank with the correct index ships inside the page | `demo/ccarf-arena-demo.html:4396` (`const POOL`, generated from the seed `demo/ccarf-arena-demo.html.bak:629`) | 301 questions on one line, 327,016 B = 56 % of a 589,020 B page; gzipped 112,491 B of 195,000 B = 58 % |
| The five PvP questions are derived from a server seed, and the correct index is computable from it | `tools/pvp_patch.py:50-61` — `pvpPreguntas(seed)`: LCG over `POOL`, options never shuffled, so `c` is the right index | a pure function of `(seed, round, POOL)` |
| The verdict of a round is a bit the client sends | `tools/pvp_patch.py:148` → `{t:'resp', d, r, ok: idx === c.c ? 1 : 0}` | — |
| The Durable Object believes that bit | `sync/worker.js:1152` → `acierto: d.t === "resp" && d.ok === 1` | — |
| The DO holds no answer key: a duel record is `{id, host, guest, ronda, ok, vida, nombres, seed}` | `sync/worker.js:1121-1126`; the seed goes to both seats at `:1130` | — |
| Damage, winner and the payout amounts are decided server-side | `ronda()` at `sync/worker.js:901-914` (hit 10, miss 5, floored at 0); end-of-duel at `:1155` and the winner at `:1159-1160`; `exp: 60, coins: 5` at `:1142` and `:1161` | — |
| But the payout is applied by the client | `tools/pvp_patch.py:162` → `if(gane){ darExp(fin.exp || 60); G.coins += (fin.coins || 5); }` | — |
| And the save is stored verbatim: no field in the payload is inspected | written by `tools/save_patch.py:147-161` (`hp, exp, lvl, coins, vencidos`); stored by `sync/worker.js:1283-1327` as `JSON.stringify(body.payload)`; the only edit is `sanearNombreEnSave` (`:1291`) | size cap only (`MAX_BYTES`) |

The honest summary: the Worker already arbitrates the duel — damage, winner, expiry, the save `rev` —
except the one bit that decides it. And even a perfect round validator would not make *progression*
honest, because level, EXP and coins live in a payload the client writes.

## 2. What a player can do from the console, in three lines

1. **Read the answer.** The 301 questions with their correct index are in the HTML the browser
   downloaded (`const POOL`), so any parser gets the whole key. In play it is closer still: a creature
   duel keeps the entries in `__dbg.duelo.D.preguntas` — question and correct index `c` together
   (`tools/world_rules_patch.py:387`) — and a PvP duel derives its five from the server seed with an
   LCG anyone can re-run on the same pool (`tools/pvp_patch.py:50-61`).
2. **Win a PvP round.** Send `{t:'resp', d:<duel>, r:<n>, ok:1}` over the realm socket; there is no key
   on the other side to contradict it. The reward is applied locally by `pvp_patch.py:162`, and
   `__dbg.darExp` is wired on purpose (`tools/save_patch.py:505`), so the duel is not even needed to
   collect it.
3. **Rewrite the save.** `PUT /p/<code>` with `{"rev":<live rev>,"payload":{...}}` is accepted as long
   as it is JSON under `MAX_BYTES`: level, EXP, HP, coins and the list of defeated creatures are
   whatever the client says.

## 3. Why we accept it

- **It is a study game.** The thing cheating buys is the answer to the question you were supposed to
  learn; there is no ranking, no prize and no shared economy. Nobody is compared against anybody.
- **The currency does not leave the session.** `claudes` buy inn services only — drink, ration, hot
  plate, bed — which restore HP (`tools/inns_patch.py:54-59`, `:155-165`). The whole shop is a slower
  walk back to the inn.
- **What must not be wrong is already server-side.** Damage per round, the winner, the 45 s duel
  expiry (`DUELO_VENCIMIENTO`, `sync/worker.js:35`) and the optimistic `rev` of a save are decided by
  the Worker. Those are arbitration between two players; the answer bit is not.
- **B alone does not buy an honest progression** (§1, last row), and **C trades the offline game** —
  `localStorage` plus an outbox that retries — for an anti-cheat nobody asked for in a study game: a
  Worker hiccup would stop all combat.
- **The exposure has a price worth stating**: a PvP duel is 5 questions
  (`PVP_RONDAS`, `tools/pvp_patch.py:11`), a win pays 60 EXP and 5 coins, and one level is 144 EXP
  (`DESIGN.md:228`). The worst a cheater can do is level up faster in a game they are playing against
  themselves.

**Trigger to reopen this decision:** a prize, a ranking or a tournament attached to PvP, or cheating
observed between players. At that point §4 is the patch, not a re-analysis.

## 4. Recipe B — validate PvP rounds in the Durable Object (~half a day)

Kept here so that reopening costs a diff and not an investigation.

1. **Protocol.** `tools/pvp_patch.py:148` sends the chosen index (`i: idx`) instead of the verdict;
   the worker rejects anything that is not an integer in `0..3` (`sync/worker.js:1147-1152`).
2. **Key.** The DO needs the 301 correct indices — 301 B, ~100 B gzipped, against the 327 KB of `POOL`
   that must *not* travel — and the LCG of `tools/pvp_patch.py:50-61` reproduced in `sync/worker.js`:
   round `r` is the r-th draw of `(seed, r)`, and `acierto = i === clave[q]`.
   - The key has to be **generated** from the same `POOL` order at build time (a module imported by
     `sync/worker.js`; the DO cannot fetch the page), never typed by hand.
   - Order is the contract: until `content/item-bank.json` is the only generator of `POOL`
     (P1#34/#39), a regenerated pool shifts every index silently.
3. **Verdict.** Replace `acierto: d.t === "resp" && d.ok === 1` at `sync/worker.js:1152` with the key
   comparison. Keep the `timeout` branch: a timeout is a legitimate miss.
4. **Drift gate.** A test that derives the key from the built page and compares it to the worker's
   table, failing on any difference. Without it a desync turns correct answers into losses with no
   error anywhere — the worst failure mode this change can have.
5. **What B does not buy.** An honest save. If progression ever matters, that is option C: the Worker
   owns level/EXP/coins and the page asks for the questions.

## 5. Out of scope of this page

- **PvE duels (creatures).** Question, answer and outcome are local by design; there is no server in
  that path to validate.
- **The save payload.** Client-asserted on purpose (see §3); it is a portable progress file, not a
  scoreboard.

## 6. Where this surfaces

`README.md` points here from *Gameplay*; [P3#55] (gameplay README + *Diagnostics*) references this page
instead of repeating it.

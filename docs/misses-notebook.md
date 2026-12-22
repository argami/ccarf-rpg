# Misses notebook (P1#28)

The fight log keeps the **last 12 fights** in `localStorage['ccarf_log_v1']`: it is a
history, it is bounded by design and it dies with the browser. The misses — the
questions you got wrong — are the one thing a study game must not lose, so they
get their own store, keyed by the player code and bounded by their own cap.

## Where it lives

| layer | key | why |
|---|---|---|
| save payload (`PUT /p/<code>`, D1 `partidas`) | `fallos[]`, payload `v: 3` | survives the browser: the same code brings it back on any device |
| browser mirror | `localStorage['ccarf_fallos_v1']` | a reload with no network, or the seconds before the save arrives |

The payload was the cheapest correct vehicle: the notebook inherits the
existing rev/CAS protocol, the outbox and the D1 write budget without a new
table, a new route or a KV write. `tools/misses_patch.py` owns the notebook;
`tools/save_patch.py` owns the field (`fallos: fallosParaGuardar()`) and the
`v2 -> v3` migration step.

One entry, always the same shape:

```json
{ "q": "91a8a85c", "n": 2, "k": 0, "t": 1797956309884 }
```

- `q` — FNV-1a hash of the question text. The text is the only stable identity
  a question has: the `POOL` index moves whenever the bank is regenerated.
- `n` — times missed (wrong **or** unanswered: the duel charges life for both).
- `k` — right answers in a row. `k >= META_ACIERTOS` (1) retires the question.
- `t` — last touched, used for priority and for the trim.

Questions themselves are not stored: the notebook keeps keys and resolves them
against `POOL` when the review opens. An entry whose question left the bank
keeps its counters but is never offered.

## The review

Reached from the log: a note at the top of the register (`#logNota`, outside
`#logIn` so the 40-line trim cannot eat it) reads `[cuaderno] N fallo(s) sin
repasar · repasar`. There is still **no dedicated button** — the register is
the door, as with the per-fight review.

The modal (`#repaso`) offers one question at a time:

1. **priority**: pending first; the most-missed question first; ties go to the
   one that has been waiting longest;
2. answering **right** retires the question (`k = 1`), answering **wrong** puts
   it back with `n + 1` and `k = 0`;
3. a question answered in the round is not offered again in the same round, so
   a wrong answer does not trap the player in a loop.

A right answer inside a normal fight also retires it: the review and the duel
share one notebook.

## Bounds

- `TOPE_FALLOS = 100` entries. Over the cap, retired questions are dropped
  first (oldest first), then the pending ones that have been waiting longest —
  the freshest misses always survive. The 12-fight limit of the log is no
  longer any part of this mechanism's ceiling.
- Payload cost: ~45 bytes per entry, so ~4.5 KB at the cap, well inside the
  worker's 256 KB `MAX_BYTES`.
- `recortarFallos()` normalises everything that comes from the wild (payload,
  mirror): non-numeric counters fall to zero, duplicates are merged
  (`n = max`, the most recent `k` wins), the cap applies on the way in.

## Offline and two devices

- Offline, a miss marks the save dirty and the whole payload — notebook
  included — waits in the outbox; coming back online flushes it (verified).
- On load the server copy and the mirror are **merged**, not overwritten, so a
  save written by another device does not erase a local miss. Concurrent
  writes still resolve last-writer-wins on the payload as a whole: that is the
  save's existing contract, not something the notebook changes.

## Verification

```bash
node tools/test_misses.mjs                                     # 14/14
node tools/test_save_protocol.mjs                              # 15/15 (sibling harness, adapted to v3)
mise exec python@3.14.6 -- python tools/check_i18n.py            # OK
mise exec python@3.14.6 -- python tools/build_arena.py           # escrito … KB
```

Probe, against the production worker (`ccarf-rpg-sync`):

1. record — fight a creature, answer wrong, close the duel:
   `[put] … v=3 … bytes=407 fallos=1`, notebook `[{q:'91a8a85c',n:1,k:0}]`;
2. another browser, same code (`--code D3H2TQTFS6`): `[get] … fallos=1`, the
   note appears and the review offers the question (`shots/p1-28-repaso.png`);
3. answered right inside the review: `k: 1`, pending 0, question retired
   (`shots/p1-28-repaso-ok.png`);
4. offline: the miss lands in the outbox payload (`fallos: 1`) and the outbox
   flushes on reconnect (`[put] … rev=2 … fallos=1`, empty outbox).

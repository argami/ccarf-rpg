# The first minute ([P1#24])

The funnel dies before the game starts. `202 of 206` saves never leave level 1,
and the code says why: a new player wakes **inside** a refuge town (`TOWN_R = 30`
around an inn, where nothing may attack), and the only way to meet a creature was
`encuentrosTick`, which needs **120-200 m walked and a 45 % coin**. On top of
that, a walk is `3.8 m/s` and a creature chase is `2.4 m/s`: walking normally,
nobody could ever be caught.

This card changes the first minute; the measurement below is the part that says
whether it worked, and it is the same protocol before and after.

## What changed

| | before | after |
|---|---|---|
| first creature | random encounter: 120-200 m + 45 % | a guided one, outside the refuge, in front of a walking player (`FM.guia`), re-placed while nobody has fought |
| its speed | chase 2.4 m/s (a walk outruns it) | chase 4.6 m/s for this one only (a sprint at 7.6 still escapes) |
| on screen | a red dot on the minimap | plus a golden ring on the ground and a live distance |
| what to do | nothing on the HUD | `#fmObj` objective until the first creature falls |
| the first fight | no explanation | `#fmDuelo` step by step: what wins, what a miss costs, that fleeing is allowed |
| failing | "TE HAN VENCIDO" | plus what is lost and what is kept (`#deathLose`) |

Damage is **not** tuned here ([P1#25] owns `DMG`). Starting HP is 100 and a
creature miss costs 10, so two misses leave 80: the first minute cannot kill a
fresh player, and that is verified below rather than assumed.

## The protocol (one script, both branches)

`tools/probe.py` gained the two steps this measurement needs:

- `--waitfor EXPR SEGS` — polls every 100 ms and prints **how long it took**.
- `--ev` — records `POST /ev`, prints the body and answers 204 locally: the
  funnel numbers without writing Analytics Engine rows from a probe.

Playing normally means: create a character, then walk straight out of the inn
towards the zone centre in 6 s chunks, up to 60 s. The number compared is
`primera_criatura` from the `sesion` event ([P1#23]), in minutes since page load
(so it includes the loading screen and the probe's own boot waits), plus
`__fm.duelo`, which is measured in the page from the moment the player enters the
kingdom.

```bash
# baseline (main, before this card) and after (this branch), same script:
python tools/probe.py --player <NAME> --ev \
  --js "<aim at the zone centre>" \
  --walk w 6 --js "<state>" ... --walk w 6 --js "<state>" \
  --js "window.dispatchEvent(new Event('pagehide'))" --wait 1 --duel-close
```

## Results

`primera_criatura` (minutes since page load, `-1` = never). Baseline: three
sessions on `main`. After: four sessions on this branch, same script, fresh
characters:

| session | baseline (main) | after (P1#24) |
|---|---|---|
| 1 | -1 | 0.23 |
| 2 | -1 | 0.25 |
| 3 | -1 | 0.33 |
| 4 | — | 0.35 |
| **reached** | **0 / 3** | **4 / 4** |

Baseline detail: 60 s and ~230 m walked per session; the encounter counter reached
its 120-200 m target once per session, the 45 % coin failed, and nothing
appeared.

The page-load clock carries the loading screen and the probe's own boot waits
(~5 s), so the honest number for AC1 is the one measured inside the page,
`__fm`:

- `creada` = **4-8 ms** — the guided creature exists on the first game tick after
  entering (it cannot exist earlier: models load during the loading screen).
- `duelo` = **12.8 s and 13.3 s** — first creature fight, with the player walking
  6 s and the creature closing the rest.

Two probes of the first build stalled against scenery (the scripted walk holds
`W` into a fence and never steps around it, which a human does), which showed two
real defects that are now fixed and tested: a creature parked outside its own
cell polygon could be cut off mid-chase, and an AI give-up cooldown could leave
the first fight waiting six more seconds. After that fix: 4 / 4, and the guided
creature also walks towards the player (`fmAcercar`, 1.6 m/s) instead of waiting
at 20 m.

## The other acceptance criteria

- **HP survives two misses.** Real probe, real creature (Yeti, 3 questions):
  `100 -> 90 -> 80`, `hpMax 100`, death screen never shown.
- **What failing costs, where it is read.** The death screen now says
  "pierdes la mitad de la vida y despiertas en la posada" and "conservas la
  experiencia, los claudes y tu código". The first-fight panel says the same
  before the first answer.
- **The objective is visible until the first victory.** `#fmObj` has two states
  ("sal de la posada…" inside the refuge, "vence a tu primera criatura · N m"
  outside) and disappears on the first creature win, remembered in
  `localStorage['ccarf_fm_v1']` and backed by the combat log (`res === 'gana'`).

## What is still open

`primer_nivel` needs 144 experience (twelve creature wins), so the part of the
funnel from `primera_criatura` to `primer_nivel` is not measurable inside a
single session; this card moves the first step and leaves the experience curve
(damage, rewards, level pacing) to [P1#25].

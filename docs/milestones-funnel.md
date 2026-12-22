# Playable milestones: the funnel ([P1#23])

The panel used to answer "how many players exist" (the `partidas` table) and
"who moved" (`rpg-*` sync events). It could not answer **how far they get**:
"202 of 206 players are level 1" was readable, the reason was not.

This documents the other half: the game reports each milestone it reaches, and
`/stats` (plus three SQL queries) reconstructs the funnel.

## The route

```
POST /ev   {h, ev, d?, b?}   -> 204, one Analytics Engine point, nothing stored
```

- `h` — `sha256(code)` truncated to 16 lowercase hex. **The browser computes
  it**, with the same digest the Worker uses for `rpg-pull/new/push`, so a
  milestone and a save are the same `blob1`. The code never rides this route.
- `ev` — one of `creado`, `pelea_iniciada`, `respuesta`, `muerte`, `duelo`,
  `sube_nivel`, `sesion`. Anything else is a 400: the allowlist keeps a typo
  from inventing a series the panel would have to explain.
- `d` — up to five numbers (padded with 0), `b` — up to two labels of 24 chars.
- Rate limit: shares the `sync` bucket (60/min per IP), like `/err`.

Analytics Engine columns, positional, per event:

| `blob2` | blob3 | blob4 | double1 | double2 | double3 | double4 | double5 |
|---|---|---|---|---|---|---|---|
| `rpg-creado` | character id | — | 1 | 0 | 0 | 0 | 0 |
| `rpg-pelea_iniciada` | `mob` \| `pvp` | domain asked | questions | is-boss | 0 | 0 | 0 |
| `rpg-respuesta` | domain of the question | — | ok (0/1) | milliseconds | 0 | 0 | 0 |
| `rpg-muerte` | zone | — | level | 0 | 0 | 0 | 0 |
| `rpg-duelo` | `pvp` | — | won (0/1) | 0 | 0 | 0 | 0 |
| `rpg-sube_nivel` | zone | — | level reached | 0 | 0 | 0 | 0 |
| `rpg-sesion` | build stamp | — | creado | primera_criatura | primer_duelo | primer_nivel | minutos |

Session fields are **minutes since the session started, `-1` = never** (a `0`
would mean "reached at minute 0"). One `sesion` point per page load, sent on
`pagehide`/`visibilitychange`.

Volume is bounded by construction: one point per milestone, never per frame.
A long session is ~50 points (the per-answer events dominate); a `respuesta`
is the only one that repeats.

## The queries (analytics_engine SQL API, dataset `ccarf_rpg_sync`)

Players per milestone — this is the funnel:

```sql
SELECT blob2 AS hito, count(DISTINCT blob1) AS players, count() AS times
  FROM ccarf_rpg_sync
 WHERE blob2 IN ('rpg-creado','rpg-pelea_iniciada','rpg-respuesta',
                 'rpg-muerte','rpg-duelo','rpg-sube_nivel')
   AND blob1 NOT IN (<EXCLUDE>)
 GROUP BY hito ORDER BY players DESC;
```

Session conversion (the A8 minimum: `{creado, primera_criatura, primer_duelo,
primer_nivel, minutos}`):

```sql
SELECT count() AS sessions,
       countIf(double1 = 1)  AS created,
       countIf(double2 >= 0) AS first_creature,
       countIf(double3 >= 0) AS first_duel,
       countIf(double4 >= 0) AS first_level,
       avg(double5)          AS minutes
  FROM ccarf_rpg_sync
 WHERE blob2 = 'rpg-sesion' AND blob1 NOT IN (<EXCLUDE>);
```

Answers per domain (feeds [P1#24], [P1#25], [P1#30]):

```sql
SELECT blob3 AS domain, count() AS answers,
       avg(double1) * 100 AS pct_ok, avg(double2) AS ms
  FROM ccarf_rpg_sync
 WHERE blob2 = 'rpg-respuesta' AND blob1 NOT IN (<EXCLUDE>)
 GROUP BY domain ORDER BY answers DESC;
```

`<EXCLUDE>` is the same list the panel uses (`RPG_NOT_EXCLUDED`): the author's
code and the test codes, by truncated hash. The Worker runs all three in
parallel with the rest of `rpgStats()` and serves them as
`data.rpg.funnel.{milestones,sessions,answers}` (JSON) and the
"Embudo del juego / Funnel" section of the HTML panel.

Per device ([P1#30] — how much of the audience arrives on a phone and never
fights). `blob4` of the session row is `movil` or `escritorio`; rows written
before the touch layer existed carry an empty label and are kept as their own
group:

```sql
SELECT blob4 AS plataforma, count() AS sessions,
       countIf(double1 = 1)  AS created,
       countIf(double2 >= 0) AS first_creature,
       countIf(double3 >= 0) AS first_duel,
       countIf(double4 >= 0) AS first_level,
       avg(double5)          AS minutes
  FROM ccarf_rpg_sync
 WHERE blob2 = 'rpg-sesion' AND blob1 NOT IN (<EXCLUDE>)
 GROUP BY plataforma ORDER BY sessions DESC;
```

`first_creature >= 0` is the touch-relevant number: the session summary writes
`-1` until the first fight opens, so a phone that lands, walks and finds nothing
stays at `-1` forever. Shared as `data.rpg.funnel.platforms` and as the
"Por dispositivo / By device" table next to the funnel.

Reading the funnel with the saves table: `blob1` is the same hash on both
sides, so `rpg-creado` (or any milestone) and `SELECT code, payload FROM
partidas` count the same players. "202 of 206 at level 1" now has a
denominator with stages: created → first creature fight → first mirror duel →
first level.

## Client side

`tools/milestones_patch.py` (in the patch chain after `death_patch`) adds the
hooks and calls them where the game already has the moment:

| hook | where |
|---|---|
| `evCreado()` | `asegurarCodigo()`, the first time a code exists |
| `evPelea(kind, foe, dom, nPreg)` | `empezarDuelo()`, once per fight |
| `evRespuesta(q, ok, ms)` | `responder()` and `agotado()` (a timeout is an answer with ok=0) |
| `evDuelo(d, res)` | `terminar()`, only for `kind === 'pvp'` |
| `evMuerte()` | `morir()` |
| `evNivel(lvl)` | `darExp()`, after the level-up save |
| `evSesion()` | `pagehide` / `visibilitychange`, once per page load |

The sends are chained (order preserved), `keepalive: true`, and every failure
is swallowed: a lost milestone can never cost a save or a frame. The question
clock (`D.q0`) starts in `preguntar()`, so `respuesta.ms` is the time spent on
that question, not since the fight started.

## Verifying it is on

1. Play one session; the Worker log shows `POST /ev` → 204.
2. `GET /stats?k=<STATS_KEY>&format=json` → `data.rpg.funnel` is not empty.
3. The HTML panel shows the *Funnel* section with the milestone bars.
4. After a deploy, the first points appear within seconds (AE ingests
   immediately; the SQL API lags a minute or two).

## What is NOT instrumented here

- The sync itself: `/p/<code>` already writes `rpg-pull/new/push` with the
  same hash.
- Errors: `/err` writes `rpg-err`.
- The `duelo` (PvP) milestone needs a second player in the room: it is unit
  tested (`tools/test_milestones.mjs`) and appears in the panel the day two
  people duel, but it cannot be produced by one browser alone.

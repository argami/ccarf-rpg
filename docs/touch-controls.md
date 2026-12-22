# Touch controls: a pad and three buttons ([P1#30])

The game was built for a keyboard, and a phone has none. This card adds the other
input without touching the first one: `tools/touch_patch.py` (a new patch at the
end of the chain, before `language_patch`), a viewport meta, a phone layout, and
the device label that makes the funnel answer "how much of the audience arrives on
a phone and never fights".

## What a phone gets

| element | where | what it does |
|---|---|---|
| `#joy` + `#joyKnob` | bottom left, 132 px (116 px in landscape) | analog stick. Writes `{x, y, mag}`; pushed past 92 % of the rim it sprints |
| `#tAct` (**E**, acción) | bottom right, 68 px | the keydown `KeyE`: talk at the inn, challenge a player |
| `#tBack` (↰, atrás) | right, above E | `Escape`: closes the shop, flees a duel, asks the confirm the modal owns |
| `#tMap` (**M**, mapa) | right | `KeyM`: the big map |
| `#barra` | portrait: right edge column; landscape: bottom centre | unchanged bar (PvP duel, flee, settings, code, help) |
| duel answers | one column, 44 px minimum | tap the option, tap *continuar* |

The buttons **do not reimplement anything**: they dispatch a real `keydown` on
`document` with `code` + `key` + `bubbles`, so the listeners that already exist
(inns, minimap, duel, confirm, action bar) run their single implementation. Nothing
in those patches knows that touch exists.

## Detection, not a switch

`body.tactil` is what the CSS keys off, and it is set by detection:

- `(pointer: coarse)` → phone or tablet: on at load, before the first tap.
- `(hover: none)` **and** `maxTouchPoints > 0` → same (tablets without a mouse).
- a hybrid laptop with a touch screen and a real mouse: **off at load**, and the
  first `pointerdown` with `pointerType === 'touch'` turns it on. The mouse never
  does. Once on, it stays on (no flicker between inputs).
- `?touch=1` / `?touch=0` force it — that is how the probe measures the baseline.
- The keyboard path is never removed. The pad only wins while a finger holds it:
  with the stick at rest `__tactil.stick()` returns `null` and the loop falls back
  to `keys[...]`, byte for byte the old expression.

The movement hook is one block in `frame()`: the pad and the keyboard build the
same `v`, and the backpedal rule (`×0,55` speed, walk animation reversed) works on
both — for the stick it is "pushed back more than half, without much sideways".

## Measuring it without a keyboard

`tools/probe.py` grew three steps (they need `--mobile`, which is a real phone:
390×844 or 844×390, `has_touch`, `is_mobile`, mobile UA, device scale 3):

```bash
python tools/probe.py --mobile --player MOB1 --ev --out shots \
  --stick 0 -60 6                       # push the stick up 60 px and hold 6 s
  --waitfor "!!(__sel.estado2()||{}).duel" 25 \
  --tapsel 'js:"#dOpts .dopt:nth-child(" + (__dbg.duelo.D.preguntas[__dbg.duelo.D.i].c+1) + ")"' \
  --tapsel "js:\"#dOpts button\""       # continuar
```

- `--stick DX DY SEG`: real touch (`Input.dispatchTouchEvent` through CDP) on the
  pad's centre, slid to `centre + (DX, DY)`, held `SEG` seconds, released. It
  prints the vector the game saw and **the metres the character walked**.
- `--tapsel SEL`: real touch tap on the centre of an element, printing its size
  (that is the tap-target evidence). A selector starting with `js:` is evaluated
  in the page first, so the correct answer can be tapped without hardcoding it.
- `--tdrag X1 Y1 X2 Y2`: a finger across the scene, printing `camYaw` before and
  after — the camera turns with touch because it already listened to Pointer
  Events (measured 0.35 → −0.146 rad), and `scrollY` stays 0 thanks to
  `touch-action` and the viewport meta.
- `--ev` keeps `POST /ev` local (204), so measuring never writes an Analytics
  Engine row.

`tools/test_touch.mjs` (17 tests) covers the layer without a browser: detection
matrix, the analog maths and the rim clamp, one finger owning the stick, the
keydowns the buttons fire, idempotent wiring, and the artifact contract (viewport
meta, `#joy` hidden by default, keyboard expression still present).

## Before / after, same protocol

Mobile emulation (390×844, touch only), fresh character, walk out of the refuge for
~18 s, then 25 s more: the "before" is `kanban/p1-24-first-minute` (the base), the
"after" is this branch. Both with the same `tools/probe.py` and `--ev`.

| | before (base) | after (this branch) |
|---|---|---|
| pad / action buttons in the page | `#joy` false, `#tAct` false | present, `body.tactil` true |
| can the character move? | `[stick] no #joy` — **0 m** | **70 m** with three stick pushes |
| `pelea_iniciada` | never | fired at ~25 s of play |
| answer | — | tapped the option (348×99 px), `respuesta` ok=1 |
| session summary `d=[creado, primera_criatura, primer_duelo, primer_nivel, min]` | `[1, -1, -1, -1, 0.49]` | `[1, 0.24, -1, -1, 0.52]` |
| session label `b=[build, device]` | `[build]` (no label) | `[build, "movil"]` |

So the phone that lands, walks and never fights is exactly the `-1` in the
baseline. Production numbers come from the panel once this is deployed: the
"Por dispositivo / By device" table next to the funnel, or the SQL in
[`docs/milestones-funnel.md`](milestones-funnel.md) (`GROUP BY blob4`).

Desktop is unchanged and measured: `body.tactil` false, `#joy`/`#acciones`
`display:none`, `__tactil.plataforma()` = `escritorio`, `W` still walks, the mouse
still turns the camera.

## Layout decisions worth keeping

- **A phone needs the viewport meta.** Without it the page renders at 980 px and
  the camera drag scrolls the document. It is injected next to `<meta charset>`
  because the page has no `<head>` — and `maximum-scale` is left alone on purpose
  (zoom stays a browser feature; `touch-action:none` on the canvas and the pad
  keeps pinch out of the play area).
- **The pad sits at `z-index:39`, below `#duel` (40) and `#shop` (45).** That is
  not cosmetic: with a thumb resting on the stick, a pad above the duel would move
  the character through the modal and answer nothing. The action bar stays above
  `#duel` on purpose (fleeing happens during a fight), so during a touch duel the
  bar moves **below the card** (`#duel` gets `padding-bottom:78px` and the card
  `max-height:calc(100vh - 104px)` with `box-sizing:border-box` — without the
  border-box the padding is added on top and the card still overlapped the bar).
- **The shop has no close button of its own** (Escape or E only), so with the shop
  open the back button rises above it (`z-index:66`, a wide pill) and M/E hide.
- **Portrait has no room for the bar at the bottom**: 132 px of pad + a 200 px bar
  + three buttons do not fit in 390 px, so the bar becomes a right-edge column
  above the buttons. Landscape keeps it centred at the bottom — measured at
  844×390, everything is reachable.
- **The HUD and the minimap shrink only when `body.tactil`** is on, so a desktop
  window narrowed to phone width does not get a compact HUD for no reason.
- `env(safe-area-inset-bottom)` on every control: the home indicator of a modern
  phone otherwise sits on top of the E button.

## Not done here

- Real hardware (iOS Safari, Android Chrome) was not in the loop: everything above
  is Chromium device emulation. `pointerdown`/Pointer Events are the same API,
  but the safe-area insets and the address-bar resize are worth a real phone pass.
- No gesture beyond the controls: no double-tap to sprint (the stick's rim does
  it), no pinch to zoom the camera (the wheel and the map zoom buttons remain).
- The first hint a player sees at the inn still says *"pulsa E para entrar"*. With
  a big **E · acción** button on screen it reads fine, and it is the same text the
  desktop sees; changing it per device is a copy job for the i18n card.

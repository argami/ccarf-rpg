#!/usr/bin/env python3
"""Touch controls: a stick to walk and three buttons to act ([P1#30]).

The game was designed for a keyboard, and half the people who open the link
carry none. This adds the other input without touching the first one:

* `#joy` — a virtual stick, bottom left. It is analog (direction, and a push
  past 92 % of the rim sprints) and it feeds the same `v` the keyboard builds,
  so walking, turning and the backpedal rule are the same code.
* `#acciones` — bottom right: **E** (talk at the inn, challenge a player),
  **M** (map) and back (closes a modal, flees a duel). They do not reimplement
  anything: they fire the keydown the page already listens to, so every handler
  (inns, minimap, duel, confirm modal) keeps one implementation.
* A viewport meta and `touch-action`, without which a phone renders the page at
  980 px and drags the camera through a page scroll.
* A phone layout: the HUD and the minimap shrink, the action bar climbs the
  right edge in portrait (there is no room left of the pad), and the duel card
  becomes one column with 44 px answer buttons.

Coexistence is by detection, not by a switch: `(pointer: coarse)` is a phone or
a tablet, and the first *finger* that touches the screen wakes the controls on a
hybrid laptop. The mouse never does, and the keyboard path is never removed —
the pad only wins while a finger holds it.
"""

CSS = r"""
/* ---------- touch controls: a stick and three buttons (P1#30) ---------- */
#joy, #acciones{ display:none }
body.tactil #joy{ display:block }
body.tactil #acciones{ display:flex }
body.tactil canvas{ touch-action:none }
body.tactil{ overscroll-behavior:none }

#joy{
  position:fixed; left:14px; bottom:calc(16px + env(safe-area-inset-bottom));
  width:132px; height:132px; box-sizing:border-box; z-index:39;
  border-radius:50%; border:1px solid rgba(200,162,74,.38);
  background:radial-gradient(circle at 50% 50%, rgba(28,36,46,.55), rgba(10,14,18,.34));
  box-shadow:inset 0 0 22px rgba(0,0,0,.5);
  touch-action:none; user-select:none; -webkit-user-select:none;
  -webkit-tap-highlight-color:transparent
}
#joy::after{
  content:""; position:absolute; left:50%; top:50%; width:26px; height:26px;
  margin:-13px 0 0 -13px; border-radius:50%;
  border:1px dashed rgba(200,162,74,.22)
}
#joyKnob{
  position:absolute; left:50%; top:50%; width:54px; height:54px; margin:-27px 0 0 -27px;
  border-radius:50%; pointer-events:none;
  background:radial-gradient(circle at 38% 32%, #f6e6b8, #d8b25e 46%, #7d5f1c);
  box-shadow:0 6px 16px rgba(0,0,0,.55), inset 0 0 10px rgba(255,255,255,.28);
  transition:transform .05s linear
}
/* a duel freezes the world: the pad would only look alive */
body.induell #joy{ opacity:.2 }
body.induell #joyKnob{ transform:none !important }

#acciones{
  position:fixed; right:12px; bottom:calc(16px + env(safe-area-inset-bottom));
  z-index:39; flex-direction:column; align-items:center; gap:9px
}
#acciones .tbtn{
  display:flex; flex-direction:column; align-items:center; justify-content:center;
  width:48px; height:48px; padding:0; box-sizing:border-box; border-radius:50%;
  font:inherit; color:#f0e0b4; cursor:pointer;
  background:linear-gradient(180deg,rgba(42,50,57,.94),rgba(18,23,29,.95));
  border:1px solid rgba(200,162,74,.5); box-shadow:0 6px 18px rgba(0,0,0,.5);
  touch-action:manipulation; user-select:none; -webkit-user-select:none;
  -webkit-tap-highlight-color:transparent
}
#acciones .tbtn b{ font-size:13px; line-height:1; letter-spacing:.04em }
#acciones .tbtn small{
  font-size:6.5px; letter-spacing:.1em; text-transform:uppercase;
  color:#c9b98d; margin-top:2px
}
#acciones .tbtn:active{
  background:linear-gradient(180deg,#e8c162,#a8842c); color:#1a1408;
  border-color:#f0d78e
}
#acciones #tAct{
  width:68px; height:68px; border-color:rgba(224,182,74,.85)
}
#acciones #tAct b{ font-size:20px }
/* inside a duel E does nothing: the answers and the bar do the work */
body.induell #acciones #tAct{ opacity:.28 }

/* nothing to steer before the kingdom exists */
body:has(#load:not(.off)) #joy, body:has(#load:not(.off)) #acciones,
body:has(#gate:not(.off)) #joy, body:has(#gate:not(.off)) #acciones{ display:none }

/* ---------- the duel: the card gets the whole width, the bar goes below ---- */
/* #duel (40) is above the pad on purpose: the world is frozen and a thumb
   resting on the stick must not answer a question by accident. The bar stays
   above it (41) because fleeing happens during a fight, so it moves out of the
   card instead of over it. */
body.tactil.induell #duel{ align-items:flex-start; padding:6px 6px 78px }
body.tactil.induell .dwrap{ max-height:calc(100vh - 104px); width:100%; box-sizing:border-box }
body.tactil.induell #barra{
  left:50%; right:auto; transform:translateX(-50%); flex-direction:row;
  align-items:flex-end; gap:6px; padding:6px 8px;
  bottom:calc(10px + env(safe-area-inset-bottom))
}
body.tactil.induell #barra .b{ width:44px; height:44px }
body.tactil.induell #barra .b.lit{ width:34px; height:34px }
body.tactil.induell #barra .sep{ width:1px; height:auto; align-self:stretch; margin:2px }

/* ---------- the shop has no close button: back must reach it ------------- */
/* the shop (45) covers the bar and the pad, and Escape is the only way out
   that a phone can press, so the back button comes up above it */
body.tactil:has(#shop.on) #acciones{
  z-index:66; right:auto; left:50%; transform:translateX(-50%);
  flex-direction:row; bottom:calc(10px + env(safe-area-inset-bottom))
}
body.tactil:has(#shop.on) #acciones #tMap,
body.tactil:has(#shop.on) #acciones #tAct{ display:none }
body.tactil:has(#shop.on) #acciones #tBack{ width:auto; height:46px; padding:0 18px; border-radius:23px }
body.tactil:has(#shop.on) .swrap{ max-height:calc(100vh - 96px) }

/* ---------- the phone layout (portrait, the narrow one) ---------- */
@media (max-width:560px){
  body.tactil #hud{
    width:170px; left:10px; top:8px; padding:8px 10px; font-size:11px; gap:5px
  }
  body.tactil #hud .row{
    grid-template-columns:24px 1fr auto; gap:6px; font-size:9px; letter-spacing:.1em
  }
  body.tactil #hud .num{ font-size:9px }
  body.tactil #mini{ width:96px; height:96px; right:10px; top:10px; border-radius:6px }
  body.tactil #log{
    left:10px; bottom:calc(198px + env(safe-area-inset-bottom));
    width:168px; font-size:9.5px; padding:6px 8px
  }
  /* no room beside the pad: the bar climbs the right edge, above the buttons */
  body.tactil #barra{
    left:auto; right:10px; transform:none; flex-direction:column; align-items:center;
    gap:5px; padding:7px 6px; bottom:calc(198px + env(safe-area-inset-bottom))
  }
  body.tactil #barra .b{ width:44px; height:44px }
  body.tactil #barra .b.lit{ width:40px; height:40px }
  body.tactil #barra .sep{ width:100%; height:1px; align-self:stretch; margin:1px 0 }
  body.tactil #toast{ bottom:calc(210px + env(safe-area-inset-bottom)); font-size:11px; max-width:88vw }
  body.tactil .dwrap{ width:96vw; max-height:96vh; padding:14px 14px 16px; border-radius:12px }
  body.tactil .dq{ font-size:13.5px; margin:6px 0 10px }
  body.tactil .dsc{ font-size:11.5px }
  body.tactil .dopt{ padding:12px 12px; font-size:13px; min-height:44px }
  body.tactil #duel{ padding:8px }
  body.tactil #keys .kbody{ padding:12px 14px 16px; max-height:min(70vh,470px) }
  body.tactil #keys .kw{ width:96vw }
}
/* modal controls are tapped with a thumb too: 44 px, the same rule as an answer */
body.tactil #keys .kt{ padding:14px 14px 13px; font-size:11px }
body.tactil #keys .klangs button{ min-height:44px; padding:12px 18px }
body.tactil #keys .kfoot button{ min-height:44px; padding:12px 20px }

/* ---------- landscape and tablets: everything fits side by side ---------- */
@media (min-width:561px){
  body.tactil #joy{
    width:116px; height:116px; left:12px; bottom:calc(12px + env(safe-area-inset-bottom))
  }
  body.tactil #joyKnob{ width:48px; height:48px; margin:-24px 0 0 -24px }
  body.tactil #log{
    left:12px; bottom:calc(136px + env(safe-area-inset-bottom)); width:180px; font-size:9.5px
  }
  body.tactil #barra{
    bottom:calc(12px + env(safe-area-inset-bottom)); gap:6px; padding:6px 8px
  }
  body.tactil #barra .b{ width:42px; height:42px }
  body.tactil #acciones{ bottom:calc(12px + env(safe-area-inset-bottom)) }
  body.tactil .dopt{ min-height:44px; padding:12px 12px }
}
</style>"""

HTML = r"""
<div id="joy" aria-hidden="true"><i id="joyKnob"></i></div>
<div id="acciones">
  <button class="tbtn" id="tMap" title="mapa"><b>M</b><small>mapa</small></button>
  <button class="tbtn" id="tBack" title="cerrar o escapar del combate"><b>&#8630;</b><small>atr&aacute;s</small></button>
  <button class="tbtn" id="tAct" title="hablar en la posada &middot; retar"><b>E</b><small>acci&oacute;n</small></button>
</div>"""

JS = r"""
// ================= touch controls (P1#30) =================
// A phone has no WASD. The stick writes one analog vector and three buttons
// replay the keydown the page already handles, so nothing that works with a
// keyboard gets a second implementation. Detected, not chosen: coarse pointer
// is a phone; on a hybrid laptop the first finger wakes them, the mouse never
// does. The keyboard path stays: the pad only wins while a finger holds it.
const TOUCH_R = 46;          // px of travel that means "all the way"
const TOUCH_MUERTA = 0.22;   // under this the stick is at rest
const TACTIL = window.__tactil || (window.__tactil = {});
TACTIL.activo = false;
TACTIL.x = 0; TACTIL.y = 0; TACTIL.mag = 0;
TACTIL.id = null;
TACTIL.enganchado = false;

function tactilEs(){
  const qs = new URLSearchParams(location.search);
  const forzado = qs.get('touch');       // ?touch=1 / ?touch=0: what the probe uses
  if(forzado === '1') return true;
  if(forzado === '0') return false;
  try{
    const fino = matchMedia('(pointer: coarse)').matches;
    const sinHover = matchMedia('(hover: none)').matches;
    return fino || (sinHover && (navigator.maxTouchPoints || 0) > 0);
  }catch(e){
    return (navigator.maxTouchPoints || 0) > 0;
  }
}

function tactilPlataforma(){
  return tactilEs() ? 'movil' : 'escritorio';
}

// the stick as the game loop reads it: null when nobody holds it, so the
// keyboard code path is untouched
function tactilStick(){
  if(!TACTIL.activo || TACTIL.mag < TOUCH_MUERTA) return null;
  return { x: TACTIL.x, y: TACTIL.y, mag: TACTIL.mag };
}

function tactilPinta(){
  const knob = document.getElementById('joyKnob');
  if(!knob) return;
  const r = TOUCH_R;
  knob.style.transform = 'translate(' + (TACTIL.x * r).toFixed(1) + 'px,' +
                         (TACTIL.y * r).toFixed(1) + 'px)';
}

function tactilMueve(ev){
  const pad = document.getElementById('joy');
  if(!pad) return;
  const caja = pad.getBoundingClientRect();
  const cx = caja.left + caja.width / 2, cy = caja.top + caja.height / 2;
  const radio = Math.max(12, caja.width / 2);
  let dx = ev.clientX - cx, dy = ev.clientY - cy;
  const n = Math.hypot(dx, dy);
  if(n > radio){ dx = dx * radio / n; dy = dy * radio / n; }
  TACTIL.x = dx / radio;
  TACTIL.y = dy / radio;
  TACTIL.mag = Math.min(1, Math.hypot(TACTIL.x, TACTIL.y));
  tactilPinta();
}

function tactilSuelta(){
  TACTIL.id = null;
  TACTIL.x = 0; TACTIL.y = 0; TACTIL.mag = 0;
  tactilPinta();
}

// the buttons do not reimplement anything: they fire the same keydown the
// listeners on window and document already read
const TACTIL_TECLA = {
  KeyE: 'e', KeyM: 'm', KeyW: 'w', KeyA: 'a', KeyS: 's', KeyD: 'd',
  KeyQ: 'q', Digit1: '1', Digit2: '2', Escape: 'Escape',
};
function tactilPulsa(code){
  try{
    const ev = new KeyboardEvent('keydown', {
      code: code, key: TACTIL_TECLA[code] || code, bubbles: true, cancelable: true,
    });
    document.dispatchEvent(ev);
    return true;
  }catch(e){ return false; }
}

function tactilBoton(el, code){
  if(!el) return;
  el.addEventListener('pointerdown', function(ev){
    ev.preventDefault();
    try{ el.setPointerCapture && el.setPointerCapture(ev.pointerId); }catch(e){}
    tactilPulsa(code);
  });
}

// wiring is done once: activating twice (detection, then a finger) must not
// stack handlers, or one tap would fire E twice
function tactilEnganchar(){
  if(TACTIL.enganchado) return true;
  const pad = document.getElementById('joy');
  if(!pad) return false;
  pad.addEventListener('pointerdown', function(ev){
    if(TACTIL.id !== null) return;            // one finger owns the stick
    ev.preventDefault();
    TACTIL.id = ev.pointerId;
    try{ pad.setPointerCapture && pad.setPointerCapture(ev.pointerId); }catch(e){}
    tactilMueve(ev);
  });
  pad.addEventListener('pointermove', function(ev){
    if(ev.pointerId !== TACTIL.id) return;
    ev.preventDefault();
    tactilMueve(ev);
  });
  pad.addEventListener('pointerup', function(ev){
    if(ev.pointerId !== TACTIL.id) return;
    tactilSuelta();
  });
  pad.addEventListener('pointercancel', function(ev){
    if(ev.pointerId !== TACTIL.id) return;
    tactilSuelta();
  });
  tactilBoton(document.getElementById('tAct'), 'KeyE');
  tactilBoton(document.getElementById('tMap'), 'KeyM');
  tactilBoton(document.getElementById('tBack'), 'Escape');
  TACTIL.enganchado = true;
  return true;
}

function tactilActivar(){
  if(!TACTIL.activo){
    TACTIL.activo = true;
    document.body.classList.add('tactil');
  }
  tactilEnganchar();
  return true;
}

function tactilParar(){
  TACTIL.activo = false;
  tactilSuelta();
  document.body.classList.remove('tactil');
  return true;
}

// the same object the loop and the funnel read
TACTIL.activar = tactilActivar;
TACTIL.parar = tactilParar;
TACTIL.stick = tactilStick;
TACTIL.pulsa = tactilPulsa;
TACTIL.plataforma = tactilPlataforma;
TACTIL.estado = function(){
  return { activo: TACTIL.activo, x: TACTIL.x, y: TACTIL.y, mag: TACTIL.mag,
           plataforma: tactilPlataforma() };
};

// the wake-up: a finger anywhere turns them on, a mouse does not
addEventListener('pointerdown', function(ev){
  if(!ev || ev.pointerType !== 'touch') return;
  if(!TACTIL.activo) tactilActivar();
}, { passive: true });

if(tactilEs()) tactilActivar();
"""

# the walking code already builds one vector from the keys; the pad feeds that
# same vector instead of a second movement system
MOVER_VIEJO = """    const v = new THREE.Vector3()
      .addScaledVector(fwd, (keys['up']?1:0) - (keys['down']?1:0))
      .addScaledVector(rgt, (keys['right']?1:0) - (keys['left']?1:0));
    const sprint = keys['run'];
    const fwdKey = (keys['up']?1:0) - (keys['down']?1:0);
    const sideKey = (keys['right']?1:0) - (keys['left']?1:0);
    const backpedal = (fwdKey < 0 && sideKey === 0);"""

MOVER_NUEVO = """    // [P1#30] two ways to steer, one movement: the pad is analog and wins while
    // a finger holds it; let go and the keyboard takes over again
    const pal = (window.__tactil && __tactil.stick) ? __tactil.stick() : null;
    const kFwd = (keys['up']?1:0) - (keys['down']?1:0);
    const kSide = (keys['right']?1:0) - (keys['left']?1:0);
    const fwdKey = pal ? -pal.y : kFwd;      // screen y grows downwards
    const sideKey = pal ? pal.x : kSide;
    const v = new THREE.Vector3();
    if(pal){ v.addScaledVector(fwd, fwdKey).addScaledVector(rgt, sideKey); }
    else { v.addScaledVector(fwd, kFwd).addScaledVector(rgt, kSide); }
    const sprint = keys['run'] || !!(pal && pal.mag > .92);
    const backpedal = pal ? (fwdKey < -.55 && Math.abs(sideKey) < .35)
                          : (fwdKey < 0 && sideKey === 0);"""

VIEWPORT = ('<meta name="viewport" content="width=device-width,initial-scale=1,'
            'viewport-fit=cover">')

ANCLA_JS = "// ================= playable milestones (P1#23) ================="


def _sub(out: str, old: str, new: str, label: str) -> str:
    if out.count(old) != 1:
        raise SystemExit("touch_patch: %s -> %d coincidencias" % (label, out.count(old)))
    return out.replace(old, new, 1)


def apply(out: str) -> str:
    # a phone needs the viewport meta or it renders 980 px wide and drags
    # the camera through a page scroll. The page has no <head>: it goes next
    # to the charset, exactly like the build stamp.
    out = _sub(out, '<meta charset="utf-8">',
               '<meta charset="utf-8">\n' + VIEWPORT, "viewport")
    out = _sub(out, '</style>', CSS, "css")
    out = _sub(out, '<div id="toast">', HTML + '\n<div id="toast">', "html")
    # before the milestones block: the funnel asks the touch layer for the
    # platform in its session summary
    out = _sub(out, ANCLA_JS, JS + "\n" + ANCLA_JS, "js")
    out = _sub(out, MOVER_VIEJO, MOVER_NUEVO, "movimiento")
    return out

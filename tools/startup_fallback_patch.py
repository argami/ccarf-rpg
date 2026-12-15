"""Startup fallbacks: the page explains itself instead of a black screen.

Two gates, both plain HTML/CSS so they paint before any three.js module
import (script tag order: this markup sits right after the stylesheet, the
importmap comes later in the document):

- <noscript>: with JavaScript disabled the browser cannot build the world
  either way, so the page itself says what the game is and what it needs
  (JavaScript + WebGL).
- #noGL hidden copy shipped at the top of the implicit <body>: a classic
  inline script tests WebGL synchronously; with WebGL missing it unhides
  the copy before any module runs, with WebGL healthy it deletes the copy
  from the DOM so the normal flow renders exactly as before.

The in-module check in gl_patch.py stays untouched as the safety net for a
context that dies at renderer-creation time; its sinWebGL() sees an already
painted #noGL and does not duplicate it, and in the healthy-WebGL edge case
(copy already removed) it keeps painting its own notice as before.
"""

CSS = r"""
/* ---------- startup gates: no-WebGL before three + no-JS ---------- */
#noGL[hidden]{display:none}
#noJS{position:fixed;inset:0;z-index:130;display:flex;align-items:center;justify-content:center;
      padding:24px;background:radial-gradient(120% 90% at 50% 0%,#141c26,#0a0d12 70%)}
#noJS .ngb{width:min(520px,94vw);box-sizing:border-box;padding:22px 24px 20px;
      background:linear-gradient(180deg,rgba(28,36,48,.96),rgba(14,19,26,.98));
      border:1px solid rgba(200,162,74,.45);border-radius:12px;
      box-shadow:0 24px 60px rgba(0,0,0,.6);color:#cfc4ab;font-size:13px;line-height:1.65}
#noJS h2{margin:0 0 10px;font-size:12px;letter-spacing:.2em;text-transform:uppercase;
      color:#e2b95e;font-weight:600}
#noJS p{margin:0 0 10px}
#noJS b{color:#ecd9a5;font-weight:600}
"""

# The WebGL copy mirrors gl_patch.sinWebGL() markup so the message looks the
# same whichever gate paints it; the [hidden] attribute keeps it inert here.
MARKUP = r"""
<!-- startup gates: painted from plain HTML only, before any module import -->
<div id="noGL" hidden><div class="ng">
  <h2>este navegador no puede dibujar en 3d</h2>
  <p>El Reino de las Cartas necesita <b>WebGL</b> y aquí está desactivado,
  así que no hay manera de montar el mundo.</p>
  <ol>
    <li>Activa la <b>aceleración por hardware</b> en los ajustes del navegador
        y vuelve a abrir esta página.</li>
    <li>En Chrome o Edge: <code>chrome://settings/system</code>
        → «Usar gráficos acelerados cuando estén disponibles».</li>
    <li>Si estás en un escritorio remoto, una máquina virtual o con los
        controladores gráficos bloqueados, prueba en otro equipo.</li>
    <li>En Safari: Ajustes → Avanzado → «Usar aceleración por hardware».</li>
  </ol>
</div></div>
<noscript>
<div id="noJS"><div class="ngb">
  <h2>este juego necesita javascript</h2>
  <p><b>El Reino de las Cartas</b> es un RPG de arena en 3D que corre en tu navegador:
  recorres un reino con biomas, completas misiones con criaturas y ganas sus duelos de cartas.</p>
  <p>Para arrancar necesita <b>JavaScript</b> activado y un navegador con soporte de <b>WebGL</b>.</p>
  <p>Activa JavaScript en este sitio y recarga la página para entrar al reino.</p>
</div></div>
</noscript>
<script>
// pre-three gate: with WebGL missing the notice paints before any module import
(function(){
  const g = document.getElementById('noGL');
  if(!g) return;
  try{
    const c = document.createElement('canvas');
    const ok = window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'));
    if(ok) g.remove();
    else g.hidden = false;
  }
  catch(e){ g.hidden = false; }
})();
</script>"""


def apply(out: str) -> str:
    if out.count("</style>") != 1:
        raise SystemExit("startup_fallback_patch: </style> -> %d matches" % out.count("</style>"))
    out = out.replace("</style>", CSS + "\n</style>" + MARKUP, 1)

    # self-checks: the gates exist exactly once and sit before the importmap,
    # so no three.js import can beat them to the screen
    for anchor, label in (
        ('<div id="noGL" hidden>', "#noGL copy"),
        ("<noscript>", "noscript"),
        ("id=\"noJS\"", "#noJS panel"),
    ):
        if out.count(anchor) != 1:
            raise SystemExit("startup_fallback_patch: %s -> %d matches" % (label, out.count(anchor)))
    if out.index("<div id=\"noGL\" hidden>") > out.index('type="importmap"'):
        raise SystemExit("startup_fallback_patch: gates must precede the importmap")
    return out


def post_patch(out: str) -> str:
    return out

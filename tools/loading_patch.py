"""Pantalla de carga de verdad.

Antes el portal (#gate) estaba visible desde el primer fotograma y #load se
ocultaba en cuanto terminaba de cargar el GLB del personaje: mientras
`iniciarSesion()` preguntaba al servidor si tu codigo del localStorage seguia
vivo, se veia el portal (o la forja de personaje) un instante y luego saltaba
al reino.

Ahora #gate arranca con `off`, #load queda por encima de todo (z-index 95) y
solo se retira en los dos desenlaces posibles: entrar al reino o abrir el
portal.
"""
import sys

OLD_CSS = """  #load{position:fixed;inset:0;display:grid;place-items:center;background:#0d1520;
        font-size:12px;letter-spacing:.14em;opacity:.85}"""

NEW_CSS = """  #load{position:fixed;inset:0;z-index:95;display:grid;place-items:center;
        background:radial-gradient(60% 50% at 50% 40%,#141c28,#080c12 75%);
        font-size:12px;letter-spacing:.14em;transition:opacity .22s ease}
  #load.off{display:none}
  #load .ldin{text-align:center}
  #load .ldin b{
    display:block;font-size:12px;letter-spacing:.34em;text-transform:uppercase;
    color:#e2b95e;font-weight:600}
  #load .ldin span{
    display:block;margin-top:12px;font-size:10px;letter-spacing:.22em;
    text-transform:uppercase;color:#7f7767}
  #load .ldbar{
    display:block;width:190px;height:2px;margin:18px auto 0;border-radius:2px;
    background:rgba(200,162,74,.16);overflow:hidden}
  #load .ldbar u{
    display:block;height:100%;width:45%;
    background:linear-gradient(90deg,transparent,#d4ac56,transparent);
    animation:lslide 1.35s linear infinite}
  @keyframes lslide{ from{transform:translateX(-130%)} to{transform:translateX(330%)} }"""

OLD_HTML = '<div id="load">CARGANDO EL MUNDO…</div>'
NEW_HTML = """<div id="load"><div class="ldin"><b>El Reino de las Cartas</b><span id="ldTxt">cargando el mundo</span><i class="ldbar"><u></u></i></div></div>"""

OLD_HIDE = "document.getElementById('load').style.display = 'none';"
NEW_HIDE = """function ocultarCarga(){
  const el = document.getElementById('load');
  if(!el || el.classList.contains('off')) return;
  el.classList.add('off');
  el.style.display = 'none';
}
function textoCarga(t){
  const el = document.getElementById('ldTxt');
  if(el) el.textContent = t;
}"""

OLD_GATE = '<div id="gate">'
NEW_GATE = '<div id="gate" class="off">'


def apply(out: str) -> str:
    for old, new, name in ((OLD_CSS, NEW_CSS, 'css'),
                           (OLD_HTML, NEW_HTML, 'html'),
                           (OLD_HIDE, NEW_HIDE, 'ocultarCarga'),
                           (OLD_GATE, NEW_GATE, 'gate oculto')):
        n = out.count(old)
        if n != 1:
            sys.exit('loading_patch: %s -> %d coincidencias' % (name, n))
        out = out.replace(old, new, 1)

    # el portal retira la pantalla de carga al aparecer
    old = "function abrirGate(){\n  document.getElementById('gate').classList.remove('off');"
    new = "function abrirGate(){\n  ocultarCarga();\n  document.getElementById('gate').classList.remove('off');"
    assert out.count(old) == 1, 'loading_patch: abrirGate no encontrado'
    out = out.replace(old, new, 1)

    # y entrar al reino tambien (partida recuperada desde el localStorage)
    old = "  if (alEntrar && alEntrar.silencioso) toast2('vuelves al reino, ' + me.nombre);"
    new = ("  ocultarCarga();\n"
           "  if (alEntrar && alEntrar.silencioso) toast2('vuelves al reino, ' + me.nombre);")
    assert out.count(old) == 1, 'loading_patch: entrarAlReino no encontrado'
    out = out.replace(old, new, 1)

    # y se apaga el perro en los dos desenlaces
    old = "        aplicarPartida(r.payload || {});\n        return;"
    new = "        aplicarPartida(r.payload || {});\n        clearTimeout(perro);\n        return;"
    assert out.count(old) == 1, 'loading_patch: aplicarPartida+return no encontrado'
    out = out.replace(old, new, 1)
    old = "  abrirGate();\n}"
    new = "  clearTimeout(perro);\n  abrirGate();\n}"
    assert out.count(old) == 1, 'loading_patch: cierre de iniciarSesion no encontrado'
    out = out.replace(old, new, 1)

    # mensaje mientras se busca la partida guardada
    old = "async function iniciarSesion(){\n  const s = leerSync();\n  if(s && s.code){"
    new = ("async function iniciarSesion(){\n  const s = leerSync();\n"
           "  textoCarga(s && s.code ? 'buscando tu partida' : 'preparando el reino');\n"
           "  // si el servidor no contesta, el portal aparece igual: la pantalla de\n"
           "  // carga no puede quedarse girando para siempre\n"
           "  const perro = setTimeout(()=>{ if(!jugando) abrirGate(); }, 8000);\n"
           "  if(s && s.code){")
    assert out.count(old) == 1, 'loading_patch: iniciarSesion no encontrado'
    out = out.replace(old, new, 1)
    return out


def post_patch(out: str) -> str:
    return out

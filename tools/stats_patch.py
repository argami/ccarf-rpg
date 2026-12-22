#!/usr/bin/env python3
"""Duel-end stats panel: the three player metrics shown when a fight ends.

Strictly read-only: one close button, no text inputs, no state mutations, no
writes to sync. Values are painted by calling window.__stats() (see
stats_data_patch) live on EVERY repaint — nothing is computed here twice and
nothing is cached.

Placement rules honored: this is NOT a modal. z-index 46 stays below #death
(50), #confirm (60), #repa (62) and #keys (64), so the combat review may open
on top of it and closing the review reveals the panel again. It sits in the
free right-hand rail under #mini (which ends at ~202px), touching neither the
#log (bottom-left) nor the action bar (bottom-centre). #foot, #dFlee, #myCode
and the HUD are never removed or hidden by this patch.

Lifecycle: shows when the duel card closes (gana / pierde / empate / escapa,
hooked at the end of cerrarDuelo) and on the death path (same 600 ms
setTimeout the review uses, so #death has already cleared). Hides when a new
duel starts (hooked inside empezarDuelo, after the guard) or when the player
presses its only control, cerrar.
"""

CSS = """
/* ---------- duel-end stats panel: read-only ---------- */
#stStats{ position:fixed; right:18px; top:212px; width:230px; box-sizing:border-box;
  z-index:46; display:none; padding:10px 12px 11px;
  background:rgba(14,12,10,.86); border:1px solid rgba(200,162,74,.35);
  border-radius:10px; box-shadow:0 10px 30px rgba(0,0,0,.5); color:#cfc4ab }
#stStats.on{ display:block }
#stStats h2{ margin:0 0 5px; padding:0 0 6px; font-size:9.5px; letter-spacing:.2em;
  text-transform:uppercase; color:#e2b95e; font-weight:600;
  border-bottom:1px solid rgba(200,162,74,.22);
  display:flex; justify-content:space-between; align-items:center }
#stStats .stsub{ font-size:8.5px; letter-spacing:.16em; text-transform:uppercase;
  color:#8d8371; margin:2px 0 1px }
#stStats .strow{ display:flex; justify-content:space-between; gap:6px;
  font-size:11px; line-height:1.6 }
#stStats .strow .stv{ color:#ecd9a5; font-weight:600 }
#stStats .stb{ border-top:1px solid rgba(200,162,74,.14); margin-top:5px; padding-top:4px }
#stStats button{ font:inherit; font-size:8.5px; letter-spacing:.14em; text-transform:uppercase;
  padding:2px 8px; border-radius:6px; cursor:pointer;
  background:rgba(200,162,74,.16); border:1px solid rgba(212,172,86,.6); color:#f2e3b6 }
@media(max-width:720px){ #stStats{ right:12px; top:170px; width:176px; font-size:10px } }
</style>"""

HTML = """
<div id="stStats"><h2>tus estadísticas<button id="stClose">cerrar</button></h2>
<div class="stsub">victorias por mazo</div><div id="stBody"></div></div>
"""

JS = r"""
// ---------------- duel-end stats panel: painted live from window.__stats(); read-only
const ST_ZONAS = [['D1','AGENTES'],['D2','HERRAMIENTAS'],['D3','CONFIGURACIÓN'],
                  ['D4','PROMPTING'],['D5','CONTEXTO']];   // HUD nomenclature
function abrirEstadisticas(){
  try{ pintarEstadisticas(); }catch(e){}
  $('stStats').classList.add('on');
}
function cerrarEstadisticas(){
  const el = $('stStats'); if(el) el.classList.remove('on');
}
function pintarEstadisticas(){
  let s = null;
  try{ s = window.__stats(); }catch(e){}
  const pm = (s && s.porMazo) || {};
  let h = '';
  ST_ZONAS.forEach(function(z){
    h += '<div class="strow"><span>' + z[0] + ' · ' + z[1] + '</span>' +
         '<span class="stv">' + (pm[z[0]] || 0) + '</span></div>';
  });
  h += '<div class="stb"></div>';
  h += '<div class="strow"><span>racha actual</span>' +
       '<span class="stv">' + ((s && s.racha) || 0) + '</span></div>';
  const tm = s && s.tiempoMedio;
  h += '<div class="strow"><span>tiempo medio de partida</span>' +
       '<span class="stv">' + (tm == null ? '—' : tm + ' s') + '</span></div>';
  $('stBody').innerHTML = h;
}
setTimeout(function(){                            // $ is a const: deferred, never TDZ
  const c = $('stClose'); if(c) c.onclick = cerrarEstadisticas;
}, 0);

window.__stats = function(){"""


def _sub(out, old, new, label):
    if out.count(old) != 1:
        raise SystemExit('stats_patch: %s -> %d coincidencias' % (label, out.count(old)))
    return out.replace(old, new)


CERRAR_FIN = ("  try{ abrirRevision(window.__rev); }catch(e){}\n"
              "  try{ if(jugando) guardarPartida(); }catch(e){}   // the fight is saved on the spot")

MUERTE = ("    toast2('despiertas en la posada con la mitad de la vida');\n"
          "    guardarPartida();   // half HP at the inn is saved at once, before any reload\n"
          "    setTimeout(()=>{ try{ abrirRevision(window.__rev); }catch(e){} }, 600);")

RELOJ_D1 = "  window.__dStart = performance.now();   // duel duration: closed by registrarCombate"


def apply(out: str) -> str:
    # own CSS block (single style tag in the page)
    out = _sub(out, "</style>", CSS, "css")

    # own markup, next to the other overlays
    out = _sub(out, '<div id="confirm">', HTML + '<div id="confirm">', "html")

    # the panel API, right before the metrics hook it consumes
    out = _sub(out, "window.__stats = function(){", JS, "js")

    # show when the duel card closes (gana / pierde / empate / escapa)
    out = _sub(out, CERRAR_FIN, CERRAR_FIN + "\n  try{ abrirEstadisticas(); }catch(e){}", "mostrar")

    # show on the death path once the death screen has cleared (3.2 s) + 600 ms
    out = _sub(out, MUERTE,
               "    toast2('despiertas en la posada con la mitad de la vida');\n"
               "    guardarPartida();   // half HP at the inn is saved at once, before any reload\n"
               "    setTimeout(()=>{ try{ abrirRevision(window.__rev); }catch(e){} "
               "try{ abrirEstadisticas(); }catch(e){} }, 600);",
               "mostrar-muerte")

    # hide when the next duel starts (consuming what stats_data_patch created)
    out = _sub(out, RELOJ_D1, RELOJ_D1 + "\n  try{ cerrarEstadisticas(); }catch(e){}", "ocultar")
    return out

#!/usr/bin/env python3
"""In-game progress panel: ⚙ → progreso ([P1#27]).

The panel reads the per-domain counters the save already carries
(`dominio:{'1':{ok,ko},…}`, [P1#26]) and the beaten ledger (`vencidos[]`,
[P1#59]) and paints the same grammar the flashcards deck uses in its stats
view: one bar per domain, **worst accuracy first**, green/amber/red by band,
and `pct (n)` on the right. The guardian of each domain — the boss creature of
its zone — is listed under the bars with its state.

Nothing here writes: the panel is a reader of `contadorDominios` and
`vencidosSesion`, both owned by save_patch. A save written by an older build
migrates to all-zero counters, so the panel has to survive a payload with no
answers at all: no rows, an explicit "you have not answered yet" line, and the
guardians still listed from the ledger.

`progFilas`, `progTotal`, `progBanda`, `progGuardianes` and `progAcierto` are
pure (no DOM, no game handles) and are exercised by tools/test_progress.mjs.
"""

CSS = """/* ---------- progress panel (⚙ → progreso) ---------- */
#keys .pgTop{ display:flex; align-items:baseline; gap:12px; margin:2px 0 4px }
#keys .pgPct{ font-size:30px; font-weight:700; letter-spacing:-.02em; color:#f2e6c6; line-height:1 }
#keys .pgSub{ font-size:11px; letter-spacing:.06em; color:#8d8371 }
#keys .pgSub b{ color:#d8cbb0; font-weight:600 }
#keys .pgSect{
  font-size:10px; letter-spacing:.16em; text-transform:uppercase; color:#8d8371;
  margin:16px 0 8px; padding-bottom:5px; border-bottom:1px solid rgba(200,162,74,.16); font-weight:600
}
#keys .pgRows{ display:flex; flex-direction:column; gap:7px }
#keys .pgRow{ display:grid; grid-template-columns:152px 1fr 74px; gap:10px; align-items:center; font-size:11.5px }
#keys .pgG{ grid-template-columns:1fr auto; font-size:12px }
#keys .pgLbl{ color:#cfc4ab; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
#keys .pgTrack{ height:9px; background:rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.14); border-radius:4px; overflow:hidden }
#keys .pgFill{ height:100%; width:0; border-radius:3px; background:#6f9e5a }
#keys .pgFill.medio{ background:#d9a63c }
#keys .pgFill.bajo{ background:#c0553f }
#keys .pgVal{ color:#d8cbb0; text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums }
#keys .pgVal.medio{ color:#e0b45c }
#keys .pgVal.bajo{ color:#d97a63 }
#keys .pgVal i{ color:#8d8371; font-style:normal }
#keys .pgVac{ color:#8d8371; font-size:11.5px; line-height:1.6 }
#keys .pgRow.empty .pgLbl{ color:#9c9280 }
#keys .pgRow.empty .pgTrack{ opacity:.55 }
#keys .pgState{ font-size:11px; letter-spacing:.06em; white-space:nowrap; color:#8d8371 }
#keys .pgState.ok{ color:#e2c887 }
"""

# inserted as a sibling of the other panes: the tab switcher walks `.kpane`
PANE = """    <div class="kpane" id="kProgreso">
      <div class="pgTop">
        <div class="pgPct" id="pgPct">&mdash;</div>
        <div class="pgSub" id="pgSub"></div>
      </div>
      <div class="pgSect">acierto por dominio</div>
      <div class="pgRows" id="pgRows"></div>
      <div class="pgSect">guardianes</div>
      <div class="pgRows" id="pgGuards"></div>
    </div>
"""

JS = r"""
// ================= progress panel (⚙ → progreso) =================
// Readers only: the counters live in save_patch (contadorDominios,
// vencidosSesion) and nothing here writes to the save.

// ---- pure: numbers, order and bands. No DOM, no game handles. ----
const PROG_DOMS = ['1', '2', '3', '4', '5'];
// planZona() creates the boss of a zone before any other creature, and the
// instance key is '<zone>:<index in the zone>', so the guardian of a domain is
// always '<d>:0'. This is what lets the panel know a guardian is beaten even
// when its zone has never been loaded in this session.
function progClaveGuardian(d){ return String(d) + ':0'; }
function progNumero(n){
  n = Number(n);
  return (isFinite(n) && n > 0) ? Math.floor(n) : 0;
}
function progAcierto(c){
  const ok = progNumero(c && c.ok), ko = progNumero(c && c.ko), n = ok + ko;
  return { ok: ok, ko: ko, n: n, pct: n ? Math.round(100 * ok / n) : null };
}
// The flashcards bands: 80+ clean, 65-79 mid, below that low. null (nothing
// answered) carries no band at all, it is not a red bar.
function progBanda(pct){
  if(pct == null) return '';
  return pct >= 80 ? '' : pct >= 65 ? 'medio' : 'bajo';
}
// Worst first, like the deck's stats. A domain with no answers is not "the
// worst one", so unanswered domains go after the measured ones, by zone order.
function progFilas(dominios){
  const filas = PROG_DOMS.map(function(d, i){
    const a = progAcierto(dominios && typeof dominios === 'object' ? dominios[d] : null);
    return { d: d, i: i, ok: a.ok, ko: a.ko, n: a.n, pct: a.pct, banda: progBanda(a.pct) };
  });
  filas.sort(function(x, y){
    if(!x.n && !y.n) return x.i - y.i;
    if(!x.n) return 1;
    if(!y.n) return -1;
    return (x.pct - y.pct) || (y.n - x.n) || (x.i - y.i);
  });
  return filas;
}
function progTotal(dominios){
  let ok = 0, ko = 0;
  PROG_DOMS.forEach(function(d){
    const a = progAcierto(dominios && typeof dominios === 'object' ? dominios[d] : null);
    ok += a.ok; ko += a.ko;
  });
  const n = ok + ko;
  return { ok: ok, ko: ko, n: n, pct: n ? Math.round(100 * ok / n) : null };
}
// One entry per domain guardian, beaten or not, straight from the ledger.
function progGuardianes(vencidos){
  const lista = Array.isArray(vencidos) ? vencidos : [];
  return PROG_DOMS.map(function(d, i){
    const clave = progClaveGuardian(d);
    return { d: d, i: i, clave: clave, vencido: lista.indexOf(clave) >= 0, visto: false };
  });
}

// ---- the pane ----
function progEsc(s){
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
// Domain label and guardian name come from the world's own tables; the panel
// does not keep a second copy of the five names.
function progDom(d){
  const n = Number(d);
  const z = (typeof ZONES !== 'undefined' && Array.isArray(ZONES))
    ? ZONES.filter(function(x){ return x.id === n; })[0] : null;
  const criatura = (z && typeof MON_NAME !== 'undefined' && MON_NAME[z.boss]) ? MON_NAME[z.boss] : '';
  return { dom: z ? z.dom : ('D' + n), criatura: criatura };
}
// A guardian whose zone is loaded reports from the creature itself (the mark
// set when you win); the ledger covers the zones that never loaded.
function progGuardianVivo(d){
  const lista = (typeof mobs !== 'undefined' && Array.isArray(mobs)) ? mobs : [];
  for(let i = 0; i < lista.length; i++){
    const m = lista[i];
    if(!m || !m.boss || m.castillo) continue;
    const dom = (m.dom != null) ? m.dom : (m.zone ? m.zone.id : null);
    if(Number(dom) !== Number(d)) continue;
    return { nombre: m.name || '', vencido: !!m.beaten };
  }
  return null;
}
function pintarProgreso(){
  const pane = document.getElementById('kProgreso');
  if(!pane) return;
  let dominios = null, vencidos = [];
  try{
    if(typeof normalizarDominios === 'function'){
      dominios = normalizarDominios(typeof contadorDominios === 'undefined' ? null : contadorDominios);
    } else if(typeof dominiosActuales === 'function'){
      dominios = dominiosActuales();
    }
  }catch(e){ dominios = null; }
  try{
    vencidos = (typeof listaVencidos === 'function')
      ? listaVencidos()
      : ((typeof vencidosSesion !== 'undefined' && Array.isArray(vencidosSesion)) ? vencidosSesion : []);
  }catch(e){ vencidos = []; }

  const filas = progFilas(dominios);
  const total = progTotal(dominios);
  const guards = progGuardianes(vencidos);

  const pctEl = document.getElementById('pgPct');
  if(pctEl) pctEl.textContent = (total.pct == null) ? '—' : (total.pct + '%');
  const subEl = document.getElementById('pgSub');
  if(subEl){
    const vencidosNum = guards.filter(function(g){ return g.vencido; }).length;
    subEl.innerHTML = '<b>' + total.ok + '/' + total.n + '</b> respuestas · '
      + '<b>' + vencidosNum + '/' + guards.length + '</b> guardianes';
  }

  const rows = document.getElementById('pgRows');
  if(rows){
    if(!total.n){
      rows.innerHTML = '<div class="pgVac">Todavía no hay respuestas. Responde preguntas en el reino y aquí verás tu acierto por dominio.</div>';
    } else {
      rows.innerHTML = filas.map(function(f){
        const nom = progDom(f.d);
        const pct = (f.pct == null) ? '—' : (f.pct + '%');
        const n = f.n ? ('(' + f.n + ')') : '';
        return '<div class="pgRow' + (f.n ? '' : ' empty') + '"><span class="pgLbl">D' + f.d + ' · ' + progEsc(nom.dom) + '</span>'
          + '<div class="pgTrack"><div class="pgFill ' + f.banda + '" style="width:' + (f.pct == null ? 0 : f.pct) + '%"></div></div>'
          + '<span class="pgVal ' + f.banda + '">' + pct + ' <i>' + n + '</i></span></div>';
      }).join('');
    }
  }

  const gbox = document.getElementById('pgGuards');
  if(gbox){
    gbox.innerHTML = guards.map(function(g){
      const nom = progDom(g.d);
      const vivo = progGuardianVivo(g.d);
      const vencido = g.vencido || !!(vivo && vivo.vencido);
      const criatura = (vivo && vivo.nombre) ? vivo.nombre : nom.criatura;
      const estado = vencido ? 'vencido' : 'en pie';
      return '<div class="pgRow pgG"><span class="pgLbl">D' + g.d + ' · ' + progEsc(criatura) + '</span>'
        + '<span class="pgState ' + (vencido ? 'ok' : '') + '">' + estado + '</span></div>';
    }).join('');
  }
}

// the pane is painted when it is opened, not at load: the counters and the
// beaten marks move while you play
try {
  const progAbrirAntes = toggleKeys;
  toggleKeys = function(force, cual){
    progAbrirAntes(force, cual);
    try { if($('keys') && $('keys').classList.contains('on')) pintarProgreso(); } catch(e){}
  };
} catch(e) {}
try {
  document.querySelectorAll('#keys .kt').forEach(function(t){
    if(t.dataset && t.dataset.tab === 'progreso') t.addEventListener('click', function(){ pintarProgreso(); });
  });
} catch(e) {}
try {
  window.__prog = {
    pintar: pintarProgreso,
    filas: function(){ return progFilas(typeof normalizarDominios === 'function' ? normalizarDominios(contadorDominios) : null); },
    total: function(){ return progTotal(typeof normalizarDominios === 'function' ? normalizarDominios(contadorDominios) : null); },
    guardianes: function(){ return progGuardianes(typeof listaVencidos === 'function' ? listaVencidos() : []); },
    filasDe: progFilas, totalDe: progTotal, guardianesDe: progGuardianes, banda: progBanda
  };
} catch(e) {}
"""


def apply(s: str) -> str:
    out = s

    def swap(old, new, name):
        assert out.count(old) == 1, "progress: ancla repetida o ausente " + name
        return out.replace(old, new, 1)

    # 1) styles, right above the modal they live in
    out = swap("/* ---------- keys modal ---------- */",
               CSS + "/* ---------- keys modal ---------- */", "css")

    # 2) the tab, between "el reino" and "teclas"
    out = swap('<span class="kt" data-tab="teclas">teclas</span>',
               '<span class="kt" data-tab="progreso">progreso</span>\n    '
               '<span class="kt" data-tab="teclas">teclas</span>', "pestana")

    # 3) the pane, a sibling of the other panes so the switcher finds it
    out = swap('<div class="kpane" id="kTeclas">', PANE + '    <div class="kpane" id="kTeclas">', "panel")

    # 4) the logic, after the bar that opens the modal
    out = swap("window.__log = { revs: ()=>window.__revs, restaurar: restaurarLog, linea: logLinea };",
               "window.__log = { revs: ()=>window.__revs, restaurar: restaurarLog, linea: logLinea };\n"
               + JS, "js")

    # 5) the gear opens the progress pane (it used to open the language tab,
    #    which is still one tab away inside the same modal)
    out = swap("const confB = $('bConf'); if(confB) confB.onclick = function(){ toggleKeys(true, 'idioma'); };",
               "const confB = $('bConf'); if(confB) confB.onclick = function(){ toggleKeys(true, 'progreso'); };",
               "bConf")

    # 6) and its tooltip says what it opens now
    out = swap('id="bConf" title="ajustes"', 'id="bConf" title="progreso y ajustes"', "titulo")

    return out

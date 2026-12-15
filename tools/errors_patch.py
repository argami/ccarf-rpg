#!/usr/bin/env python3
"""Global error capture: the last net so an exception is not a black screen.

Installs two channels at the very top of the module, before any game code:
`window.onerror` for what nobody catches (a broken line inside frame(), a
null that only happens on the first boot) and `unhandledrejection` for
rejected promises without `.catch` (a model that 404s, a save offline).

Each report goes out as `POST <RPGBASE>/err` with {kind, msg, stack, build,
zona} — the build read from the `<!-- build 2026-12-15 18:00 UTC -->` stamp —
and a per-session cap (`TAPA = 10`) so a hot loop cannot flood the Worker.
The reporter never throws of its own, does not silence the normal console
log (onerror does not return true) and reuses `RPGBASE` so a dev redirect of
that base carries the reports to the dev Worker too.
"""

ANCLA = "import { clone as skeletonClone } from 'three/addons/utils/SkeletonUtils.js';"

JS = r"""
// ================= global errors: the last net =================
// an exception nobody catches was a black screen with no signal at all.
// From here both channels (uncaught error + unhandledrejection) report to
// the Worker (`POST /err` with {kind, msg, stack, build, zona}), capped at
// 10 per session so a hot loop cannot flood the sync. The reporter never
// throws on its own and does not silence the console (onerror keeps the
// default logging).
const ERR_TAPA = 10;
let errEnviados = 0;
function zonaActual(){
  try{
    const z = zoneAt(me.pos.x, me.pos.z);
    return (z && z.id != null) ? z.id : null;
  }catch(e){ return null; }
}
function selloBuild(){
  try{
    // Chromium builds an implicit <head>: the <!-- build --> stamp lives
    // there, with documentElement as the fallback
    for(const lista of [document.head, document.documentElement]){
      for(const n of lista.childNodes){
        if(n.nodeType === 8 && /^\s*build\s/.test(n.data))
          return n.data.replace(/^\s*build\s*/, '').trim();
      }
    }
  }catch(e){}
  return 'desconocido';
}
function informarError(kind, msg, stack){
  if(errEnviados >= ERR_TAPA) return;
  errEnviados++;
  try{
    let base;
    try{ base = RPGBASE; }catch(e){ base = 'https://ccarf-rpg-sync.ccarflashcards.workers.dev'; }
    fetch(base + '/err', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-dev': devId() },
      body: JSON.stringify({
        kind: kind,
        msg: String(msg || '').slice(0, 400),
        stack: String(stack || '').slice(0, 1400),
        build: selloBuild(),
        zona: zonaActual()
      }),
      keepalive: true
    }).catch(()=>{ /* offline stays quiet: the cap does not return */ });
  }catch(e){ /* the reporter cannot break the game */ }
}
window.onerror = function(m, src, l, c, e){
  informarError('error', m, (e && e.stack) ? e.stack : (src ? src + ':' + l + ':' + c : ''));
};
addEventListener('unhandledrejection', ev => {
  const r = (ev && ev.reason !== undefined) ? ev.reason : '';
  informarError('unhandledrejection',
    (r && typeof r.message === 'string' && r.message) ? r.message : String(r).slice(0, 400),
    (r && r.stack) ? r.stack : '');
});
"""


def apply(out: str) -> str:
    assert out.count(ANCLA) == 1, "errors: import anchor x%d" % out.count(ANCLA)
    return out.replace(ANCLA, ANCLA + JS, 1)

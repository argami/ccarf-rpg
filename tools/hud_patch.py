"""Top-left HUD: level in a circle, name, claudes with an icon and the code on
the right. Monsters are no longer called coins."""

CSS = """  /* ---------- HUD: level, name, claudes ---------- */
  #hud .top{display:flex;align-items:center;gap:9px;margin-bottom:2px}
  #hud .lvl{width:23px;height:23px;flex:0 0 auto;border-radius:50%;display:grid;place-items:center;
            font-size:11px;line-height:1;color:#f6e2ac;border:1px solid rgba(212,172,86,.9);
            background:radial-gradient(circle at 35% 28%,rgba(224,182,74,.28),rgba(8,7,5,.70));
            box-shadow:0 0 0 1px rgba(0,0,0,.45), inset 0 0 6px rgba(0,0,0,.45)}
  #hud .who{flex:1 1 auto;min-width:0;font-size:13px;letter-spacing:.12em;color:#f4ebd6;
            white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  #hud .coins{display:flex;align-items:center;gap:5px;color:#e9ca79;font-size:12px;
              font-variant-numeric:tabular-nums;letter-spacing:.04em}
  #hud .coins i{display:block;width:11px;height:11px;border-radius:50%;
                background:radial-gradient(circle at 34% 30%,#fff0c0,#dcb75c 55%,#8a6a1f);
                box-shadow:0 0 0 1px rgba(0,0,0,.45), inset 0 0 3px rgba(255,255,255,.5)}
  #hud .coins b{font-weight:400}
  #myCode{position:static;margin-left:4px;background:rgba(255,255,255,.06);
          border:1px solid rgba(255,255,255,.16);color:#cbbfa6;border-radius:8px;
          padding:5px 8px;font:inherit;font-size:9.5px;letter-spacing:.16em;cursor:pointer}
  #zone{display:none!important}
  /* the zone sign over the map: glyph + name on its own plate, so it reads on snow
     and on savanna and does not depend on the colour of the terrain below */
  #mmZona{position:fixed;right:18px;top:16px;width:186px;text-align:center;z-index:23;
          pointer-events:none;font-size:9px;letter-spacing:.14em;opacity:.97}
  #mmZona .badge{display:inline-flex;align-items:center;gap:5px;
          padding:3px 9px;border-radius:999px;font-weight:600;color:#f4ecd6;
          background:rgba(12,10,8,.84);border:1px solid rgba(255,255,255,.20);
          text-shadow:0 1px 3px rgba(0,0,0,.95);white-space:nowrap;
          box-shadow:0 2px 10px rgba(0,0,0,.5)}
  /* the plate steps aside for the modals, like the language switch does */
  body:has(#duel.on) #mmZona,
  body:has(#repa.on) #mmZona,
  body:has(#keys.on) #mmZona,
  body:has(#confirm.on) #mmZona{opacity:0}
  @media(max-width:720px){#mmZona{width:132px;right:12px;top:12px;font-size:8px}}
</style>"""

VIEJO_HUD = """<div id="hud">
  <div id="zone">D1 · AGENTES</div>
  <button id="myCode" title="tu código de jugador">CÓDIGO</button>"""

NUEVO_HUD = """<div id="hud">
  <div class="top">
    <span class="lvl" id="hLvl" title="nivel">1</span>
    <span class="who" id="hName">jugador</span>
    <span class="coins" title="claudes"><i></i><b id="hCoins">0</b></span>
    <button id="myCode" title="tu código de jugador">CÓDIGO</button>
  </div>
  <div id="zone">D1 · AGENTES</div>"""

# the zone sign is painted, not typed: the glyph is the domain's shape, the text its name
PINTAR_ZONA = """/* the zone sign: one shape per domain, next to the domain name (accessibility:
   without it the only cue in the HUD would be the colour of the ground) */
function pintarZona(txt){
  const el = $('mmZona');
  if(!el) return;
  const n = parseInt(String(txt || '').slice(1), 10);   // 'D5 · CONTEXTO · SABANA' -> 5
  const dentro = isFinite(n) && typeof glifoDom === 'function';
  const glifo = dentro ? glifoDom(n - 1, '#f4ecd6', 10)
                       : '<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"' +
                         ' style="flex:0 0 auto;display:block"><circle cx="5" cy="5" r="3.2"' +
                         ' fill="none" stroke="#f4ecd6" stroke-width="1.4"/></svg>';
  el.innerHTML = '<span class="badge">' + glifo + '<span></span></span>';
  el.querySelector('.badge > span').textContent = txt || '';
}

function syncHUD(){"""


def apply(out):
    out = out.replace("</style>", CSS + "\n", 1)
    out = out.replace(VIEJO_HUD, NUEVO_HUD, 1)

    # the zone moves to the minimap
    out = out.replace('<div id="mini"></div>', '<div id="mini"></div>\n<div id="mmZona">D1 · AGENTES</div>', 1)

    # no zone in the HUD: level, name and claudes
    out = out.replace("  $('zone').textContent = zonaEtiqueta + '   ·   ' + G.coins + ' monedas';",
"""  const lvlEl = $('hLvl');   if(lvlEl) lvlEl.textContent = G.lvl;
  const nmEl  = $('hName');  if(nmEl)  nmEl.textContent = (me && me.nombre) || 'jugador';
  const coEl  = $('hCoins'); if(coEl)  coEl.textContent = G.coins;
  pintarZona(zonaEtiqueta);""", 1)

    # the zone sign: the painter goes in front of syncHUD, which is the only caller
    assert "function syncHUD(){" in out, "hud: syncHUD anchor"
    out = out.replace("function syncHUD(){", PINTAR_ZONA, 1)

    # coins are now called claudes
    out = out.replace(" monedas", " claudes").replace(" moneda", " claude")

    # HP instead of HEALTH, and EXP without the level in front
    out = out.replace('<span class="lbl">VIDA</span>', '<span class="lbl">PV</span>')
    out = out.replace('<span class="num">nivel 1 · 0/144</span>', '<span class="num">0/144</span>')
    out = out.replace("    (G.lvl>=NIVEL_TOPE ? 'nivel 5 · tope' : 'nivel '+G.lvl+' · '+Math.round(enNivel)+'/'+EXP_NIVEL);",
                      "    Math.round(enNivel) + '/' + EXP_NIVEL;")

    # bars up to the numbers and darker texts
    out = out.replace("#hud .row{display:grid;grid-template-columns:32px 1fr 96px",
                      "#hud .row{display:grid;grid-template-columns:26px 1fr auto")
    out = out.replace("#hud .lbl{color:#8d8272}", "#hud .lbl{color:#6d6353}")
    out = out.replace("#hud .num{color:#9a9082", "#hud .num{color:#7b7160")

    # the text has to be readable: slightly more opaque box, legible labels and deeper golds
    out = out.replace("background:rgba(18,15,12,.62);", "background:rgba(14,12,10,.86);")
    out = out.replace("#hud .lbl{color:#6d6353}", "#hud .lbl{color:#c2b597;font-weight:400}")
    out = out.replace("#hud .num{color:#7b7160", "#hud .num{color:#d8cbb0")
    out = out.replace("#foot b{color:#e2b95e}", "#foot b{color:#c79a1f}")
    out = out.replace("color:#e9ca79;font-size:12px;", "color:#c9a63c;font-size:12px;")
    out = out.replace("color:#f6e2ac;border:1px solid rgba(212,172,86,.9);",
                      "color:#f6e2ac;border:1px solid rgba(176,138,44,.95);")
    out = out.replace("#myCode:hover{color:#f4d489;", "#myCode:hover{color:#c79a1f;")
    out = out.replace("color:#e9ca79;", "color:#c9a63c;")

    return out

"""HUD de arriba a la izquierda: nivel en círculo, nombre, claudes con icono y
el code a la derecha. Los monstruos ya no se llaman monedas."""

CSS = """  /* ---------- HUD: nivel, nombre, claudes ---------- */
  #hud .top{display:flex;align-items:center;gap:9px;margin-bottom:2px}
  #hud .lvl{width:23px;height:23px;flex:0 0 auto;border-radius:50%;display:grid;place-items:center;
            font-size:11px;line-height:1;color:#f6e2ac;border:1px solid rgba(212,172,86,.9);
            background:radial-gradient(circle at 35% 28%,rgba(224,182,74,.32),rgba(224,182,74,.06));
            box-shadow:0 0 0 1px rgba(0,0,0,.35), inset 0 0 6px rgba(255,225,150,.18)}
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
  #mmZona{position:fixed;right:18px;top:24px;width:186px;text-align:center;z-index:23;
          pointer-events:none;font-size:9px;letter-spacing:.15em;color:#f0e6ca;
          text-shadow:0 1px 3px rgba(0,0,0,.95);opacity:.92}
  @media(max-width:720px){#mmZona{width:132px;right:12px;top:20px;font-size:8px}}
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


def apply(out):
    out = out.replace("</style>", CSS + "\n", 1)
    out = out.replace(VIEJO_HUD, NUEVO_HUD, 1)

    # la zona pasa al minimapa
    out = out.replace('<div id="mini"></div>', '<div id="mini"></div>\n<div id="mmZona">D1 · AGENTES</div>', 1)

    # sin zona en el HUD: nivel, nombre y claudes
    out = out.replace("  $('zone').textContent = zonaEtiqueta + '   ·   ' + G.coins + ' monedas';",
"""  const lvlEl = $('hLvl');   if(lvlEl) lvlEl.textContent = G.lvl;
  const nmEl  = $('hName');  if(nmEl)  nmEl.textContent = (me && me.nombre) || 'jugador';
  const coEl  = $('hCoins'); if(coEl)  coEl.textContent = G.coins;
  const znEl  = $('mmZona'); if(znEl)  znEl.textContent = zonaEtiqueta;""", 1)

    # las monedas ahora se llaman claudes
    out = out.replace(" monedas", " claudes").replace(" moneda", " claude")

    # PV en vez de VIDA, y la EXP sin el nivel delante
    out = out.replace('<span class="lbl">VIDA</span>', '<span class="lbl">PV</span>')
    out = out.replace('<span class="num">nivel 1 · 0/144</span>', '<span class="num">0/144</span>')
    out = out.replace("    (G.lvl>=NIVEL_TOPE ? 'nivel 5 · tope' : 'nivel '+G.lvl+' · '+Math.round(enNivel)+'/'+EXP_NIVEL);",
                      "    Math.round(enNivel) + '/' + EXP_NIVEL;")

    # barras hasta los números y textos más oscuros
    out = out.replace("#hud .row{display:grid;grid-template-columns:32px 1fr 96px",
                      "#hud .row{display:grid;grid-template-columns:26px 1fr auto")
    out = out.replace("#hud .lbl{color:#8d8272}", "#hud .lbl{color:#6d6353}")
    out = out.replace("#hud .num{color:#9a9082", "#hud .num{color:#7b7160")
    out = out.replace("#mmZona{position:fixed;right:18px;top:24px;width:186px;text-align:center;z-index:23;\n          pointer-events:none;font-size:9px;letter-spacing:.15em;color:#f0e6ca;\n          text-shadow:0 1px 3px rgba(0,0,0,.95);opacity:.92}",
                      "#mmZona{position:fixed;right:18px;top:24px;width:186px;text-align:center;z-index:23;\n          pointer-events:none;font-size:9px;font-weight:600;letter-spacing:.15em;color:#3a2f1c;\n          text-shadow:0 1px 0 rgba(255,255,255,.35);opacity:.95}")

    # el texto tiene que verse: caja algo más opaca, etiquetas legibles y dorados más hondos
    out = out.replace("background:rgba(18,15,12,.62);", "background:rgba(14,12,10,.86);")
    out = out.replace("#hud .lbl{color:#6d6353}", "#hud .lbl{color:#c2b597;font-weight:400}")
    out = out.replace("#hud .num{color:#7b7160", "#hud .num{color:#d8cbb0")
    out = out.replace("#foot b{color:#e2b95e}", "#foot b{color:#c79a1f}")
    out = out.replace("color:#e9ca79;font-size:12px;", "color:#c9a63c;font-size:12px;")
    out = out.replace("color:#f6e2ac;border:1px solid rgba(212,172,86,.9);",
                      "color:#d9b64a;border:1px solid rgba(176,138,44,.95);")
    out = out.replace("#myCode:hover{color:#f4d489;", "#myCode:hover{color:#c79a1f;")
    out = out.replace("color:#e9ca79;", "color:#c9a63c;")

    return out

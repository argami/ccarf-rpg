"""Exit rules for the creature duel.

1. When you lose, draw or flee you are moved 46-64 m away from the creature
   and it stays non-aggressive for 25 s. Without this the beast stayed beside
   you, re-engaged and the same fight repeated: two rounds of questions for a
   single encounter.
2. Winning never moves you: the creature dies right there, and being teleported
   after a victory looked like a random teleport to the player.
3. You can flee mid-fight with Esc or the "escapar" button, losing a little
   experience (never below the floor for your level).
"""

COSTE_ESCAPE = 10

OLD_CERRAR = """function cerrarDuelo(res){
  duelEl.classList.remove('on');
  document.body.classList.remove('induell');
  G.inDuel = false;
  if(res === 'muerte'){ morir(); return; }
  toast2(res==='gana' ? 'duelo ganado' : res==='pierde' ? 'duelo perdido' : 'empate');
}"""

NEW_CERRAR = """function apartarDelCombate(m){
  // the creature is left behind and unwilling to fight for a few seconds
  if(m){ m.aggro = false; m.cool = 25; }
  const x0 = m ? m.pos.x : me.pos.x, z0 = m ? m.pos.z : me.pos.z;
  let destino = null;
  for(let k = 0; k < 40 && !destino; k++){
    const ang = Math.random() * Math.PI * 2;
    const d = 46 + Math.random() * 18;
    const x = x0 + Math.cos(ang) * d, z = z0 + Math.sin(ang) * d;
    if(!isFinite(h(x, z))) continue;
    if(colisiona(x, z)) continue;
    destino = [x, z];
  }
  if(!destino) destino = [ultimaPosada.x, ultimaPosada.z + 4];
  me.pos.set(destino[0], 0, destino[1]);
  me.heading = Math.atan2(x0 - destino[0], z0 - destino[1]);
  syncHUD();
}

function cerrarDuelo(res){
  duelEl.classList.remove('on');
  document.body.classList.remove('induell');
  G.inDuel = false;
  if(res === 'muerte'){ morir(); return; }
  // winning keeps you in place: the creature has just died
  if(ultimoMob){ if(res !== 'gana') apartarDelCombate(ultimoMob); ultimoMob = null; }
  toast2(res==='gana' ? 'duelo ganado' : res==='pierde' ? 'duelo perdido'
        : res==='escapa' ? 'escapas del combate' : 'empate');
  try{ if(jugando) guardarPartida(); }catch(e){}   // the fight is saved on the spot
}"""

HTML_OLD = """    <div class="dtimer"><i id="dTimer"></i></div>
    <div class="dres" id="dRes"></div>"""

HTML_NEW = """    <div class="dtimer"><i id="dTimer"></i></div>
    <div class="dres" id="dRes"></div>
    <button id="dFlee" title="salir del combate perdiendo un poco de experiencia">escapar <b>\u2212$exp exp</b></button>"""

CSS = """
/* ---------- fleeing the duel ---------- */
#duel .dcard{ position:relative }
#dFlee{
  display:none; position:absolute; right:12px; top:10px; z-index:3;
  background:rgba(0,0,0,.45); border:1px solid rgba(200,162,74,.45);
  color:#c9a63c; border-radius:7px; padding:4px 9px;
  font:inherit; font-size:9.5px; letter-spacing:.14em; text-transform:uppercase;
  cursor:pointer
}
#dFlee b{ color:#e8d7a8; font-weight:600 }
#dFlee:hover{ background:rgba(200,162,74,.18); border-color:rgba(212,172,86,.85); color:#e2b95e }
#dFlee.on{ display:inline-block }
</style>"""

ESCAPAR = """
const COSTE_ESCAPE = $exp;
function escaparDuelo(){
  if(!D || D.kind !== 'mob') return;
  const suelo = (G.lvl - 1) * EXP_NIVEL;
  const nuevo = Math.max(suelo, G.exp - COSTE_ESCAPE);
  const coste = Math.round(G.exp - nuevo);
  G.exp = nuevo;
  ultimoMob = D.foe;
  D = null;
  syncHUD();
  const fl = $('dFlee'); if(fl) fl.classList.remove('on');
  $('dOpts').innerHTML = '';
  $('dTimer').style.width = '0%';
  $('dRes').innerHTML = coste
    ? 'Te escabulles del combate. <b>\u2212' + coste + ' experiencia</b> y a otra cosa.'
    : 'Te escabulles del combate sin perder experiencia: estabas en el suelo del nivel.';
  const b = document.createElement('button');
  b.className = 'dopt'; b.id = 'dClose'; b.style.textAlign = 'center'; b.textContent = 'seguir';
  b.onclick = ()=> cerrarDuelo('escapa');
  $('dOpts').appendChild(b);
}

document.addEventListener('keydown', e=>{
  if(e.key === 'Escape' && D && D.kind === 'mob'){ e.preventDefault(); escaparDuelo(); }
});

setTimeout(()=>{
  try{
    Object.assign(window.__dbg.duelo, { escapar: escaparDuelo });
    Object.defineProperty(window.__dbg.duelo, 'exp', {
      get(){ return G.exp; }, set(v){ G.exp = v; syncHUD(); }, configurable: true,
    });
  }catch(e){}
}, 0);


syncHUD();"""


def apply(out):
    assert OLD_CERRAR in out, "cerrarDuelo no encontrado"
    out = out.replace(OLD_CERRAR, NEW_CERRAR)

    old2 = """  if(!D) return;
  const d = D; D = null;"""
    new2 = """  if(!D) return;
  const d = D; D = null;
  if(d.kind === 'mob' && d.foe) ultimoMob = d.foe;"""
    if "ultimoMob = d.foe" not in out:
        assert old2 in out, "terminar no encontrado"
        out = out.replace(old2, new2)

    if "let ultimoMob = null;" not in out:
        out = out.replace("function terminar(res){", "let ultimoMob = null;\nfunction terminar(res){", 1)

    # the question counter showed 1/3 even when the creature only had one
    out = out.replace("  const total = D.kind==='pvp' ? 5 : 3;",
                      "  const total = D.kind==='pvp' ? 5 : D.nPreg;")
    out = out.replace("  $('dNo').textContent = (D.kind==='pvp' ? D.ronda+1 : D.i+1) + '/' + (D.kind==='pvp'?5:3);",
                      "  $('dNo').textContent = (D.kind==='pvp' ? D.ronda+1 : D.i+1) + '/' + (D.kind==='pvp' ? 5 : D.nPreg);")
    out = out.replace("color:#c9a63c; border-radius:7px; padding:4px 9px;",
                      "color:#e2b95e; border-radius:7px; padding:4px 9px;")
    out = out.replace("#dFlee b{ color:#e8d7a8; font-weight:600 }",
                      "#dFlee b{ color:#f6ecd0; font-weight:600 }")

    if "dFlee" not in out:
        assert HTML_OLD in out, "duel highlight not found"
        out = out.replace(HTML_OLD, HTML_NEW.replace("$exp", str(COSTE_ESCAPE)))
        out = out.replace("</style>", CSS, 1)

        out = out.replace(
            "  D.locked = false; D.t = T_PREGUNTA;\n  $('dTimer').style.width = '100%';",
            "  D.locked = false; D.t = T_PREGUNTA;\n  $('dTimer').style.width = '100%';\n"
            "  if($('dFlee')) $('dFlee').classList.toggle('on', D.kind === 'mob');",
        )
        out = out.replace(
            "  $('dRes').innerHTML = lines[res];\n",
            "  if($('dFlee')) $('dFlee').classList.remove('on');\n  $('dRes').innerHTML = lines[res];\n",
        )
        out = out.replace(
            "    setTimeout(()=>{\n      D.i++;",
            "    setTimeout(()=>{\n      if(!D) return;\n      D.i++;",
        )
        assert "\nsyncHUD();" in out
        out = out.replace("\nsyncHUD();", ESCAPAR.replace("$exp", str(COSTE_ESCAPE)), 1)
    return out

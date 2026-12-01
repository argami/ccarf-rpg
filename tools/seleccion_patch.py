"""Sin nombres flotando: al hacer clic sobre una criatura u otro jugador se
abre un cuadro con su nombre y su nivel, como el de la vida propia."""

CSS = """  /* ---------- selección: nada de nombres flotando ---------- */
  .tag{display:none!important}
  #sel{position:fixed;left:16px;bottom:104px;z-index:26;min-width:186px;display:none;
       padding:9px 11px 10px;border-radius:10px;
       background:linear-gradient(180deg,rgba(26,35,49,.96),rgba(18,24,34,.96));
       border:1px solid rgba(200,162,74,.35);box-shadow:0 8px 22px rgba(0,0,0,.45);
       font-size:11px;letter-spacing:.08em;color:#e8dcc0;pointer-events:none}
  #sel.on{display:block}
  #sel .nom{color:#ffd98a;letter-spacing:.14em;font-size:12px;margin-bottom:5px;
            white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:200px}
  #sel .ln{display:flex;justify-content:space-between;gap:12px;color:#9a9082;font-size:10px}
  #sel .ln b{color:#d8c9a6;font-weight:400}
  #sel .bar{height:7px;border-radius:4px;background:rgba(0,0,0,.55);margin-top:7px;
            overflow:hidden;box-shadow:inset 0 0 0 1px rgba(200,162,74,.18)}
  #sel .bar i{display:block;height:100%;background:#b7452f;transition:width .2s ease}
  #sel .pista{color:#7f7768;font-size:9px;letter-spacing:.1em;margin-top:6px}
  #sel .pelear{display:block;width:100%;margin-top:9px;padding:6px 8px;border-radius:7px;
               font:inherit;font-size:10px;letter-spacing:.16em;text-transform:uppercase;cursor:pointer;
               background:rgba(200,162,74,.16);border:1px solid rgba(212,172,86,.6);color:#f2e3b6}
  #sel .pelear:hover{background:rgba(200,162,74,.3)}
  #sel .pelear:disabled{background:rgba(255,255,255,.04);border-color:rgba(255,255,255,.16);
                        color:#7c7364;cursor:not-allowed}
  @media(max-height:620px){#sel{bottom:88px}}
</style>"""


JS = """
// ================== selección con el ratón ==================
// ni jugadores ni criaturas llevan nombre flotando: se pulsa sobre ellos y sale un cuadro
let sel = null;                                  // { kind:'mob'|'player', ref }

const selBox = (() => {
  const d = document.createElement('div');
  d.id = 'sel';
  d.innerHTML = '<div class="nom"></div>' +
                '<div class="ln"><span data-k="tipo"></span><span data-k="nivel"></span></div>' +
                '<div class="bar"><i style="width:100%"></i></div>' +
                '<button class="pelear" id="selPelear">pelear</button>' +
                '<div class="pista">clic = ficha · E o el botón = pelear</div>';
  document.body.appendChild(d);
  return d;
})();

// el boton del cuadro es la unica via (aparte de la E) para empezar el combate
selBox.querySelector('#selPelear').onclick = () => {
  if(!sel) return;
  if(sel.kind === 'mob'){
    const m = sel.ref;
    if(m.dead || G.inDuel || G.dead) return;
    const d = Math.hypot(m.pos.x - me.pos.x, m.pos.z - me.pos.z);
    if(d > 20){ toast2('demasiado lejos: acércate para pelear'); return; }
    empezarDuelo('mob', m);
  } else {
    pvpTecla();                       // reta al jugador que tengas al lado
  }
};

const nivelDeMob = m => m.boss ? 5 : (m.qs === 1 ? 1 : m.qs === 2 ? 2 : 4);
const DIST_SELECCION = 20;       // ~6 veces el alcance de ataque (3,1 m)
  const DIST_SELECCION_GUARD = 56; // guardianes: giran a 40 m, fuera del alcance normal

const rayo = new THREE.Raycaster();
let pulsX = 0, pulsY = 0;

function objetivoEn(cx, cy){
  const r = canvasEl.getBoundingClientRect();
  rayo.setFromCamera(new THREE.Vector2(
    ((cx - r.left) / r.width) * 2 - 1,
    -((cy - r.top) / r.height) * 2 + 1), cam);
  const grupos = [];
  // los guardianes del castillo giran a 40 m y el campo de fuerza te frena antes,
  // asi que se les da mas alcance: si no, no habia forma de clicarlos nunca
  const alcance = m => m && m.circula ? DIST_SELECCION_GUARD : DIST_SELECCION;
  const cerca = (m) => Math.hypot(m.pos.x - me.pos.x, m.pos.z - me.pos.z) <= alcance(m);
  const cercaDeMi = (x, z) => Math.hypot(x - me.pos.x, z - me.pos.z) <= DIST_SELECCION;
  for(const m of mobs){ if(!m.dead && m.g.visible && cerca(m)) grupos.push(m.g); }
  for(const p of players){ if(p.root && !p.isMe && cercaDeMi(p.pos.x, p.pos.z)) grupos.push(p.root); }
  const hits = rayo.intersectObjects(grupos, true);
  for(const h of hits){
    let o = h.object;
    while(o){
      for(const m of mobs) if(m.g === o) return { kind:'mob', ref:m };
      for(const p of players) if(p.root === o) return { kind:'player', ref:p };
      o = o.parent;
    }
  }

  // segunda pasada: los modelos animados no siempre coinciden con su caja, así que
  // también vale pulsar cerca de donde se ve la criatura en pantalla
  let mejor = null, mejorD = 70;
  const ver = (x, y, z, obj, kind) => {
    const p = new THREE.Vector3(x, y, z).project(cam);
    if(p.z > 1) return;
    const sx = (p.x * .5 + .5) * r.width + r.left, sy = (-p.y * .5 + .5) * r.height + r.top;
    const d = Math.hypot(sx - cx, sy - cy);
    if(d < mejorD){ mejorD = d; mejor = { kind, ref: obj }; }
  };
  for(const m of mobs){
    if(m.dead || !m.g.visible || !cerca(m)) continue;
    const alto = Math.max(1, (m.talla || 2) * .5);
    ver(m.pos.x, m.g.position.y + alto, m.pos.z, m, 'mob');
  }
  for(const p of players){
    if(!p.root || p.isMe || !cercaDeMi(p.pos.x, p.pos.z)) continue;
    ver(p.pos.x, p.root.position.y + 1.1, p.pos.z, p, 'player');
  }
  // tercera pasada: lo que se te pega encima. Si nada ha respondido y hay una
  // criatura a menos de 6 m, vale la que esté más cerca del clic en pantalla
  if(!mejor){
    let cand = null, candD = Infinity;
    for(const m of mobs){
      if(m.dead || !m.g.visible) continue;
      const d3 = Math.hypot(m.pos.x - me.pos.x, m.pos.z - me.pos.z);
      if(d3 > 6) continue;
      const alto = Math.max(1, (m.talla || 2) * .5);
      const p = new THREE.Vector3(m.pos.x, m.g.position.y + alto, m.pos.z).project(cam);
      if(p.z > 1) continue;
      const sx = (p.x * .5 + .5) * r.width + r.left, sy = (-p.y * .5 + .5) * r.height + r.top;
      const d2 = Math.hypot(sx - cx, sy - cy);
      const tope = d3 < 2 ? Infinity : 260;      // pegado: cualquier punto de la pantalla vale
      if(d2 > tope) continue;
      if(d2 < candD){ candD = d2; cand = m; }
    }
    if(cand) mejor = { kind:'mob', ref: cand };
  }
  return mejor;
}

function cantarSeleccion(){
  const s = sel;
  if(s && s.kind === 'mob') cantarSelec(s.ref.name);
  else if(s && s.kind === 'player') cantarSelec(s.ref.name + ' · jugador');
}
function cantarSelec(txt){ toast2('seleccionado: ' + txt); }
function pintarSel(){
  if(!sel){ selBox.classList.remove('on'); return; }
  const o = sel.ref;
  const vivo = sel.kind === 'mob' ? (!o.dead && o.g.visible) : players.indexOf(o) >= 0;
  if(!vivo){ sel = null; selBox.classList.remove('on'); return; }
  const nombre = (sel.kind === 'mob' ? o.name : o.name) || '—';
  const nivel  = sel.kind === 'mob' ? nivelDeMob(o) : (o.lvl || 1);
  selBox.querySelector('.nom').textContent = String(nombre).toUpperCase();
  selBox.querySelector('[data-k=tipo]').textContent = sel.kind === 'mob'
    ? (o.boss ? 'jefe' : 'criatura · ' + o.qs + (o.qs === 1 ? ' pregunta' : ' preguntas'))
    : 'jugador';
  selBox.querySelector('[data-k=nivel]').innerHTML = 'nivel <b>' + nivel + '</b>';
  const pct = sel.kind === 'player'
    ? Math.max(0, Math.min(100, (o.hp || 0) / 100 * 100))
    : 100;
  selBox.querySelector('.bar i').style.width = pct + '%';
  // el clic solo enseña la ficha: pelear es cosa del boton (o de la E)
  const boton = selBox.querySelector('#selPelear');
  const dObj = Math.hypot(o.pos.x - me.pos.x, o.pos.z - me.pos.z);
  const aTiro = sel.kind === 'mob' ? dObj <= 20 : dObj <= 12;
  boton.textContent = sel.kind === 'mob' ? 'pelear' : 'retar';
  boton.disabled = G.inDuel || G.dead || !aTiro;
  boton.title = aTiro ? '' : 'demasiado lejos: acércate para poder pelear';
  selBox.classList.add('on');
}

// aro de resalte: al pasar por encima y al dejar seleccionado
function aroResalte(color, op){
  const a = new THREE.Mesh(new THREE.RingGeometry(.88, 1.14, 44),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: op,
      side: THREE.DoubleSide, depthWrite: false, depthTest: false }));
  a.rotation.x = -Math.PI / 2;
  a.renderOrder = 999;   // que no se lo coma el terreno ni el propio modelo
  a.visible = false;
  scene.add(a);
  return a;
}
const anilloHover = aroResalte('#ffe6ae', .9);
const anilloSel   = aroResalte('#bfe4ff', .75);
let hover = null, hoverT = 0;

function ponerAro(aro, obj, kind){
  if(!obj){ aro.visible = false; return; }
  const alto = kind === 'mob' ? Math.max(1, obj.talla || 2) : 2;
  aro.position.set(obj.pos.x, h(obj.pos.x, obj.pos.z) + .08, obj.pos.z);
  const r = Math.max(1.1, alto * .55);
  aro.scale.setScalar(r);
  aro.visible = true;
}

try {
  window.__sel = {
    prueba: (x, y) => objetivoEn(x, y),
    estado: () => sel, hover: () => hover,
    anillos: () => [anilloHover.visible, anilloSel.visible],
    estado2: () => ({ jugando, duel: G.inDuel, muerto: G.dead, dist: DIST_SELECCION, clics: nClics }),
    guardDist: () => DIST_SELECCION_GUARD,
  };
  window.__proyecta = (x, y, z) => {
    const v = new THREE.Vector3(x, y, z).project(cam);
    return [(v.x * .5 + .5) * innerWidth, (-v.y * .5 + .5) * innerHeight];
  };
} catch(e) {}

canvasEl.addEventListener('pointermove', e => {
  if(dragging || !jugando) return;
  const ahora = performance.now();
  if(ahora - hoverT < 55) return;           // no hace falta a cada píxel
  hoverT = ahora;
  hover = objetivoEn(e.clientX, e.clientY);
  canvasEl.style.cursor = hover ? 'pointer' : 'grab';
});
canvasEl.addEventListener('pointerleave', () => {
  hover = null;
  canvasEl.style.cursor = 'grab';
});
addEventListener('keydown', e => {
  if(e.key === 'Escape' && sel && !G.inDuel){ sel = null; pintarSel(); }
});

let nClics = 0;
canvasEl.addEventListener('pointerdown', e => { pulsX = e.clientX; pulsY = e.clientY; }, true);
canvasEl.addEventListener('pointerup', e => {
  nClics++;
  if(Math.hypot(e.clientX - pulsX, e.clientY - pulsY) > 10) return;   // ha sido arrastre de cámara
  if(!jugando || G.inDuel || G.dead) return;
  sel = objetivoEn(e.clientX, e.clientY);
  pintarSel();
  // el clic solo enseña la ficha; para pelear, el boton del cuadro o la E
});
"""


def apply(out):
    out = out.replace("</style>", CSS + "\n", 1)

    # el código de selección, dentro del módulo del juego
    ancla = "addEventListener('resize', ()=>{\n  W = innerWidth;"
    if ancla in out:
        out = out.replace(ancla, JS.strip() + "\n\n" + ancla, 1)

    # refrescar el cuadro cada fotograma
    out = out.replace("  campoAvisoNivel();\n",
        "  campoAvisoNivel();\n"
        "  if(sel && sel.kind === 'mob'){\n"
        "    const o = sel.ref, d = Math.hypot(o.pos.x - me.pos.x, o.pos.z - me.pos.z);\n"
        "    if(o.dead || d > 24){ sel = null; selBox.classList.remove('on'); }\n"
        "  }\n"
        "  if(sel) pintarSel();\n"
        "  ponerAro(anilloHover, (hover && hover.ref && !hover.ref.dead) ? hover.ref : null, hover && hover.kind);\n"
        "  ponerAro(anilloSel, (sel && sel.ref) ? sel.ref : null, sel && sel.kind);\n", 1)

    # la E pelea contra el bicho seleccionado si está a tiro
    out = out.replace("""  if(dp <= dm && posadaCerca){ abrirTienda(posadaCerca.p); return; }
  if(near) empezarDuelo('mob', near.m);""",
"""  if(dp <= dm && posadaCerca){ abrirTienda(posadaCerca.p); return; }
  const elegido = (sel && sel.kind === 'mob' && !sel.ref.dead &&
                   Math.hypot(sel.ref.pos.x - me.pos.x, sel.ref.pos.z - me.pos.z) < 8) ? sel.ref : null;
  if(elegido){ empezarDuelo('mob', elegido); return; }
  if(near) empezarDuelo('mob', near.m);""", 1)

    return out

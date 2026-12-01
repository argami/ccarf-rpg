#!/usr/bin/env python3
"""Añade las posadas y la tienda de comida a la arena ya generada.

Se aplica sobre el HTML construido por build_arena.py (se llama desde allí).
Las seis posadas son geometría estática; la tienda es un panel HTML que cobra
en monedas y devuelve vida.
"""
import re

SHOP_CSS = """  /* ---------- posada / tienda ---------- */
  #shop{position:fixed;inset:0;z-index:45;display:none;
        background:rgba(10,8,6,.72);backdrop-filter:blur(3px);
        align-items:center;justify-content:center;padding:24px}
  #shop.on{display:flex}
  #shop .swrap{width:min(560px,94vw)}
  #shop .dopts{display:grid;gap:8px}
  .sitem{display:flex;justify-content:space-between;align-items:center;gap:12px;
         background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.12);
         color:#e8ddc6;padding:10px 13px;border-radius:9px;font:inherit;font-size:12.5px;
         cursor:pointer;transition:.15s;text-align:left}
  .sitem:hover:not([disabled]){background:rgba(200,162,74,.14);border-color:rgba(200,162,74,.5)}
  .sitem[disabled]{opacity:.38;cursor:default}
  .sitem .p{color:#e0b64a;font-variant-numeric:tabular-nums}
  .sitem .k{color:#8d8272;margin-right:8px}
"""

SHOP_HTML = """<div id="shop"><div class="dwrap swrap">
  <div class="dtop">
    <div class="fighter">TÚ<div class="hpb"><i id="shHp"></i></div></div>
    <div class="vs">✦</div>
    <div class="fighter r"><span id="shLugar">POSADA</span><div class="hpb foe"><i id="shCoins"></i></div></div>
  </div>
  <div class="dcard">
    <div class="dchip"><b id="shId">P1</b><span id="shSub">posada</span><span id="shZone"></span></div>
    <p class="dq" id="shTitle">¿Qué te pongo?</p>
    <div class="dopts" id="shOpts"></div>
    <div class="dres" id="shRes"></div>
  </div>
</div></div>
"""

INNS_JS = r"""
// ================= posadas =================
// seis, estáticas: una en la puerta de cada zona y una en la plaza
const INNS = [
  {id:'P1', zone:1, nombre:'Posada de la Pradera', x:0,   z:182},
  {id:'P2', zone:2, nombre:'Posada del Desierto',  x:170, z:56},
  {id:'P3', zone:3, nombre:'Posada de la Nieve',   x:-170, z:56},
  {id:'P4', zone:4, nombre:'Posada del Bosque',    x:106, z:-146},
  {id:'P5', zone:5, nombre:'Posada de la Sabana',  x:-176, z:-222},
  {id:'P0', zone:0, nombre:'Posada de la Plaza',   x:0,   z:0},
];

const MERCA = [
  {k:'bebida', nombre:'Bebida',         precio:2,  pct:.15, canal:0,  txt:'un trago rápido'},
  {k:'racion', nombre:'Ración',         precio:5,  pct:.30, canal:10, txt:'comes con calma'},
  {k:'plato',  nombre:'Plato caliente', precio:9,  pct:.50, canal:10, txt:'comes caliente'},
  {k:'cama',   nombre:'Cama',           precio:14, pct:1,   canal:0,  txt:'duermes hasta el alba'},
];

function construirPosadas(){
  const madera = new THREE.MeshStandardMaterial({color:'#6b4f33', roughness:.95});
  const viga   = new THREE.MeshStandardMaterial({color:'#3d2c1d', roughness:.95});
  const teja   = new THREE.MeshStandardMaterial({color:'#4a3b32', roughness:.9, flatShading:true});
  const cal    = new THREE.MeshStandardMaterial({color:'#d9cdb4', roughness:1});
  INNS.forEach(p=>{
    const g = new THREE.Group();
    const y = h(p.x, p.z);
    const cuerpo = new THREE.Mesh(new THREE.BoxGeometry(5.6, 3.2, 4.4), cal);
    cuerpo.position.y = 1.5; cuerpo.castShadow = true; cuerpo.receiveShadow = true; g.add(cuerpo);
    [-2.6, 2.6].forEach(dx=>{
      [2.1, -2.1].forEach(dz=>{
        const v = new THREE.Mesh(new THREE.BoxGeometry(.28,3.0,.34), viga);
        v.position.set(dx,1.5,dz); g.add(v);
      });
    });
    const dintel = new THREE.Mesh(new THREE.BoxGeometry(5.3,.3,4.3), viga);
    dintel.position.y = 3.0; g.add(dintel);
    const techo = new THREE.Mesh(new THREE.ConeGeometry(4.35, 1.7, 4), teja);
    techo.rotation.y = Math.PI/4; techo.position.y = 4.05; techo.castShadow = true; g.add(techo);
    const puerta = new THREE.Mesh(new THREE.BoxGeometry(1.4,2.3,.22), madera);
    puerta.position.set(0,1.15,2.16); g.add(puerta);
    // umbral iluminado: se ve desde lejos y marca la entrada
    const umbral = new THREE.Mesh(new THREE.PlaneGeometry(2.0,2.6),
      new THREE.MeshStandardMaterial({color:'#ffcf8a', emissive:'#ffb347', emissiveIntensity:.85,
        transparent:true, opacity:.85, roughness:1}));
    umbral.rotation.x = -Math.PI/2; umbral.position.set(0,.03,3.2); g.add(umbral);
    const vent = new THREE.Mesh(new THREE.BoxGeometry(.8,.8,.16),
      new THREE.MeshStandardMaterial({color:'#f7d489', emissive:'#ffb347', emissiveIntensity:1.3, roughness:.6}));
    vent.position.set(1.65,1.85,2.24); g.add(vent);
    const vent2 = vent.clone(); vent2.position.set(-1.65,1.85,2.24); g.add(vent2);
    const ventL = vent.clone(); ventL.position.set(2.85,1.85,0); ventL.rotation.y = Math.PI/2; g.add(ventL);
    const ventR = vent.clone(); ventR.position.set(-2.85,1.85,0); ventR.rotation.y = Math.PI/2; g.add(ventR);
    const farol = new THREE.Mesh(new THREE.SphereGeometry(.22,10,8),
      new THREE.MeshStandardMaterial({color:'#ffe0a0', emissive:'#ffb347', emissiveIntensity:2.6}));
    farol.position.set(1.0,2.75,2.5); g.add(farol);
    const farol2 = farol.clone(); farol2.position.set(-1.0,2.75,2.5); g.add(farol2);
    const luz = new THREE.PointLight('#ffb14d', 26, 26, 2);
    luz.position.set(0,2.6,2.7); g.add(luz);
    const poste = new THREE.Mesh(new THREE.CylinderGeometry(.08,.08,2.4,6), viga);
    poste.position.set(3.4,1.2,2.6); g.add(poste);
    const tabla = new THREE.Mesh(new THREE.BoxGeometry(1.5,.7,.1), madera);
    tabla.position.set(3.4,2.3,2.6); tabla.rotation.y = -.35; g.add(tabla);
    g.position.set(p.x, y, p.z);
    g.rotation.y = Math.atan2(-p.x, -p.z);
    scene.add(g);
  });
}
construirPosadas();

// ---------------- tienda ----------------
const shopEl = document.getElementById('shop');
let tiendaAbierta = false, posadaActual = null;
// cada jugador despierta en una de las cinco posadas de zona, nunca en la plaza
const semillaNombre = [...(QS.get('p') || 'jugador')].reduce((a,c)=>a + c.charCodeAt(0), 0);
const POSADA_INICIAL = INNS[semillaNombre % 5];
let ultimaPosada = POSADA_INICIAL;

function pintarTienda(){
  if(!posadaActual) return;
  document.getElementById('shId').textContent = posadaActual.id;
  document.getElementById('shSub').textContent = 'posada';
  document.getElementById('shLugar').textContent = posadaActual.nombre;
  document.getElementById('shZone').textContent = G.coins + ' monedas';
  document.getElementById('shHp').style.width = Math.max(0,Math.min(100,G.hp/G.hpMax*100)) + '%';
  document.getElementById('shCoins').style.width = Math.max(0,Math.min(100,G.coins/40*100)) + '%';
  const opts = document.getElementById('shOpts');
  opts.innerHTML = '';
  MERCA.forEach((m,i)=>{
    const b = document.createElement('button');
    b.className = 'sitem';
    b.innerHTML = '<span><span class="k">' + (i+1) + '</span>' + m.nombre +
      ' · ' + Math.round(m.pct*100) + ' %</span><span class="p">✦ ' + m.precio + '</span>';
    b.disabled = G.coins < m.precio || (G.hp >= G.hpMax && m.k !== 'cama');
    b.onclick = ()=> comprar(m);
    opts.appendChild(b);
  });
}

function abrirTienda(p){
  if(G.inDuel || G.dead) return;
  if(p.zone === 0 && G.lvl < 5){
    toast2('la plaza abre al nivel 5');
    return;
  }
  posadaActual = p; tiendaAbierta = true; G.comiendo = null;
  shopEl.classList.add('on');
  document.getElementById('shRes').textContent = '';
  pintarTienda();
}
function cerrarTienda(){
  tiendaAbierta = false; posadaActual = null;
  shopEl.classList.remove('on');
}
function comprar(m){
  if(!m || G.coins < m.precio) return;
  G.coins -= m.precio;
  ultimaPosada = posadaActual;
  const res = document.getElementById('shRes');
  if(m.canal > 0){
    G.comiendo = { t: m.canal, pct: m.pct, nombre: m.nombre };
    res.innerHTML = m.txt + ' — <b>' + m.canal + ' s</b> sin que te reten';
  } else {
    G.hp = Math.min(G.hpMax, G.hp + Math.round(G.hpMax * m.pct));
    res.innerHTML = m.txt + ' — vida al <b>' + Math.round(G.hp) + '/' + G.hpMax + '</b>';
  }
  syncHUD(); pintarTienda();
}
"""


def apply(html: str) -> str:
    out = html

    def swap(old, new):
        nonlocal out
        assert old in out, "inns: no encontrado " + old[:60]
        out = out.replace(old, new, 1)

    swap("  #death{position:fixed;", SHOP_CSS + "  #death{position:fixed;")
    swap('<div id="death">', SHOP_HTML + '<div id="death">')
    swap("const players = [];", INNS_JS + "\nconst players = [];")

    # tecla E: posada si está más cerca que la criatura
    swap("""addEventListener('keydown', e=>{
  if(e.code !== 'KeyE') return;
  if(G.inDuel || G.dead || !near) return;
  empezarDuelo('mob', near.m);
});""",
         """addEventListener('keydown', e=>{
  if(e.code !== 'KeyE') return;
  if(tiendaAbierta){ cerrarTienda(); return; }
  if(G.inDuel || G.dead) return;
  const dp = posadaCerca ? posadaCerca.d : 1e9;
  const dm = near ? near.d : 1e9;
  if(dp <= dm && posadaCerca){ abrirTienda(posadaCerca.p); return; }
  if(near) empezarDuelo('mob', near.m);
});
addEventListener('keydown', e=>{
  if(e.code === 'Escape' && tiendaAbierta){ cerrarTienda(); return; }
  if(!tiendaAbierta) return;
  const m = /^Digit([1-4])$/.exec(e.code);
  if(m) comprar(MERCA[parseInt(m[1],10)-1]);
});""")

    # muerte: despierta en la última posada usada
    swap("""    me.pos.set(0, 0, 6);            // posada (placeholder: el punto de salida)""",
         """    me.pos.set(ultimaPosada.x, 0, ultimaPosada.z + 4);
    me.heading = Math.PI;""")

    # etiqueta de zona sin pisar el contador de monedas
    swap("""  $('zone').textContent = 'D1 · AGENTES   ·   ✦ ' + G.coins;""",
         """  $('zone').textContent = zonaEtiqueta + '   ·   ' + G.coins + ' monedas';""")

    return out


def post_patch(html: str) -> str:
    """Segunda pasada: necesita ver el código ya insertado (posadaCerca, zonaEtiqueta)."""
    out = html

    def swap(old, new):
        nonlocal out
        assert old in out, "inns(2): no encontrado " + old[:60]
        out = out.replace(old, new, 1)

    swap("const shopEl = document.getElementById('shop');",
         "const shopEl = document.getElementById('shop');\nlet zonaEtiqueta = 'D1 · AGENTES';\nlet posadaCerca = null;")

    # bucle: distancia a la posada más próxima + canalización de la comida
    swap("""  if(near && !SHOT && !G.inDuel && !G.dead){
    toast.style.display='block';
    toast.textContent = near.m.name + ' — pulsa E para retarlo';
  } else if(!G.inDuel && !G.dead && toastT <= 0) toast.style.display='none';""",
         """  // posada más cercana: respawn, referencia y tienda
  posadaCerca = null;
  INNS.forEach(p=>{
    const d = Math.hypot(p.x - me.pos.x, p.z - me.pos.z);
    if(!posadaCerca || d < posadaCerca.d) posadaCerca = {p, d};
  });
  if(posadaCerca && posadaCerca.d > 5.5) posadaCerca = null;

  if(posadaCerca && !SHOT && !G.inDuel && !G.dead && !tiendaAbierta){
    toast.style.display='block';
    toast.textContent = posadaCerca.p.nombre + ' — pulsa E para entrar';
  } else if(near && !SHOT && !G.inDuel && !G.dead && !tiendaAbierta){
    toast.style.display='block';
    toast.textContent = near.m.name + ' — pulsa E para retarlo';
  } else if(!G.inDuel && !G.dead && toastT <= 0) toast.style.display='none';

  // comer: canalización que se pierde si te retan
  if(G.comiendo){
    if(G.inDuel){ G.comiendo = null; toast2('se te ha caído la comida'); }
    else {
      G.comiendo.t -= dt;
      if(G.comiendo.t <= 0){
        G.hp = Math.min(G.hpMax, G.hp + Math.round(G.hpMax * G.comiendo.pct));
        toast2(G.comiendo.nombre + ' — vida al ' + Math.round(G.hp) + '/' + G.hpMax);
        G.comiendo = null; syncHUD();
      }
    }
  }""")

    # el HUD de zona ya no machaca el rótulo
    swap("""  if(znId !== znHud){
    znHud = znId;
    zoneEl.textContent = znNow
      ? 'D' + znNow.id + ' · ' + znNow.dom + ' · ' + znNow.biome.toUpperCase()
      : 'CAMINO · ENTRE ZONAS';
  }""",
         """  if(znId !== znHud){
    znHud = znId;
    zonaEtiqueta = znNow
      ? 'D' + znNow.id + ' · ' + znNow.dom + ' · ' + znNow.biome.toUpperCase()
      : 'CAMINO · ENTRE ZONAS';
    syncHUD();
  }""")

    # ---------------- minimapa: todo el mundo ----------------
    swap(
        """mobs.forEach(()=>{ const d=document.createElement('div'); d.className='dot';
  d.style.background='#ff9a8a'; mini.appendChild(d); });""",
        """// minimapa: el mundo entero, de -1000 a +1000
const MM = 132, MM_HALF = 520, MM_S = MM / (MM_HALF*2);
function makeDot(color, size){
  const d = document.createElement('div');
  d.className = 'dot';
  d.style.background = color;
  d.style.width = d.style.height = (size || 6) + 'px';
  d.style.borderRadius = '50%';
  mini.appendChild(d);
  return d;
}
function mmAt(el, x, z){
  const half = parseFloat(el.style.width)/2 || 3;
  el.style.left = ((x + MM_HALF) * MM_S - half) + 'px';
  el.style.top  = ((z + MM_HALF) * MM_S - half) + 'px';
}
ZONES.forEach(zn=>{
  const b = document.createElement('div');
  const d = zn.r*2*MM_S;
  b.style.cssText = 'position:absolute;border-radius:50%;pointer-events:none;' +
    'width:' + d + 'px;height:' + d + 'px;left:' + ((zn.cx+MM_HALF)*MM_S - d/2) + 'px;' +
    'top:' + ((zn.cz+MM_HALF)*MM_S - d/2) + 'px;background:' + zn.accent +
    ';opacity:.34;border:1px solid ' + zn.accent;
  mini.appendChild(b);
});
const castleDot = makeDot('#e8e2d2', 7);
castleDot.style.borderRadius = '2px';
castleDot.style.boxShadow = '0 0 0 1px #8a7f6a';
const innDots = INNS.map(()=> makeDot('#ffd479', 5));""")

    # fondo opaco para que el mapa se lea sobre el mundo
    swap("#mini{position:fixed;right:18px;top:16px;width:132px;height:132px;border-radius:8px;\n        background:rgba(18,15,12,.58);border:1px solid rgba(255,255,255,.13)}",
         "#mini{position:fixed;right:18px;top:16px;width:132px;height:132px;border-radius:8px;\n        background:rgba(14,12,10,.86);border:1px solid rgba(255,255,255,.18);overflow:hidden}")
    # el jugador, en blanco: no confundirlo con una posada
    swap("d.style.background = pl.isMe ? '#ffd98a' : '#8fb0d8';",
         "d.style.background = pl.isMe ? '#ffffff' : '#8fb0d8';")

    swap(
        """  // minimapa
  players.forEach((pl,i)=>{
    dots[i].style.left = (66 + pl.pos.x/600*128) + 'px';
    dots[i].style.top  = (66 + pl.pos.z/600*128) + 'px';
  });""",
        """  // minimapa: todo el mapa, siempre
  players.forEach((pl,i)=> mmAt(dots[i], pl.pos.x, pl.pos.z));
  mmAt(castleDot, 0, 0);
  INNS.forEach((p,i)=>{
    mmAt(innDots[i], p.x, p.z);
    innDots[i].style.display = (p.zone === 0 && G.lvl < 5) ? 'none' : 'block';
  });
  mobs.forEach(m=>{
    if(!m.mm) m.mm = makeDot('#ff9a8a', 4);
    mmAt(m.mm, m.g.position.x, m.g.position.z);
    m.mm.style.display = (m.g.parent && !m.dead) ? 'block' : 'none';
  });""")

    return out

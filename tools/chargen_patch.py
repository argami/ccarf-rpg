#!/usr/bin/env python3
"""Character creation screen: name, appearance and starting zone."""

CSS = """  /* ---------- character creation ---------- */
  #chargen{position:fixed;inset:0;z-index:60;display:flex;align-items:center;justify-content:flex-end;
           background:linear-gradient(90deg,rgba(6,9,13,.10) 0%,rgba(6,9,13,.10) 46%,rgba(6,9,13,.72) 62%,rgba(6,9,13,.92) 100%);
           padding:20px 34px 20px 20px;pointer-events:none}
  #chargen .cg{pointer-events:auto}
  body.enchg #hud, body.enchg #mini, body.enchg #foot{opacity:.10}
  body.enchg .tag{display:none!important}
  #chargen.off{display:none}
  .cg{width:min(430px,46vw);max-height:94vh;overflow:auto;background:linear-gradient(180deg,rgba(28,23,17,.98),rgba(16,13,10,.98));
      border:1px solid rgba(200,162,74,.35);border-radius:16px;padding:22px 24px 20px;
      box-shadow:0 24px 60px rgba(0,0,0,.6);color:#e8ddc6;font-size:13px}
  .cg h1{margin:0 0 4px;font-size:16px;letter-spacing:.18em;color:#e2b95e;font-weight:600}
  .cg p.sub{margin:0 0 18px;color:#8d8272;font-size:11.5px;letter-spacing:.08em}
  .cg label{display:block;font-size:10px;letter-spacing:.16em;color:#8d8272;margin:14px 0 6px}
  .cg input{width:100%;box-sizing:border-box;background:rgba(255,255,255,.05);
            border:1px solid rgba(255,255,255,.16);color:#f2e8cf;border-radius:9px;
            padding:9px 12px;font:inherit;font-size:13px;outline:none}
  .cg input:focus{border-color:rgba(200,162,74,.6)}
  .zonas{display:grid;grid-template-columns:repeat(auto-fit,minmax(104px,1fr));gap:8px}
  .zz{padding:10px 8px;border-radius:9px;cursor:pointer;text-align:center;
      background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.13);
      font-size:11.5px;letter-spacing:.06em;transition:.15s}
  .zz:hover{background:rgba(200,162,74,.12)}
  .zz.on{border-color:#e2b95e;background:rgba(200,162,74,.18)}
  .zz b{display:block;font-size:10px;color:#8d8272;letter-spacing:.14em;margin-bottom:3px}
  .cg .go{margin-top:20px;width:100%;padding:11px;border-radius:10px;cursor:pointer;
          background:linear-gradient(180deg,#e0b64a,#b3892c);border:0;color:#20180c;
          font:inherit;font-weight:600;letter-spacing:.14em;font-size:12.5px}
  .cg .go:disabled{opacity:.4;cursor:default}
"""

HTML = """<div id="chargen">
  <div class="cg">
    <h1>FORJA TU AVATAR</h1>
    <p class="sub">Elige nombre, aspecto y en qué posada despiertas.</p>

    <label>NOMBRE</label>
    <input id="cgName" maxlength="14" placeholder="cómo te llamas" autocomplete="off">

    <label>ARMADURA</label>
    <div class="swatches" id="cgSw"></div>

    <label>VISOR</label>
    <div class="swatches" id="cgVisor"></div>

    <label>CAPA</label>
    <div class="swatches" id="cgCapa"></div>

    <label>SOMBRERO</label>
    <div class="zonas" id="cgSombrero"></div>

    <label>ARMA</label>
    <div class="zonas" id="cgArma"></div>

    <label>ALTURA</label>
    <div class="zonas" id="cgAltura"></div>

    <label>ZONA DE SALIDA</label>
    <div class="zonas" id="cgZonas"></div>

    <button class="go" id="cgGo">ENTRAR AL REINO</button>
  </div>
</div>
"""

JS = r"""
// ================= character creation =================
const ASPECTOS = ['#c86a52','#5b8fd0','#5ec27a','#e0b64a','#9d7bd8','#d8d2c0','#c86fa0'];
const VISORES = ['#8fe3ff','#ffd166','#ff7b7b','#b6ff9e','#c9a7ff','#ffffff'];
const CAPAS   = ['#00000000','#7a2f2f','#2f4f7a','#3d6b3d','#6a4a9a','#8a7440'];
const SOMBREROS = [['ninguno','NINGUNO'],['capucha','CAPUCHA'],['mago','MAGO'],['corona','CORONA']];
const ARMAS     = [['ninguna','NINGUNA'],['baston','BASTÓN'],['espada','ESPADA'],['hacha','HACHA']];
const ALTURAS   = [['bajo','BAJO'],['medio','MEDIO'],['alto','ALTO']];
// initial roll: each game proposes a different avatar
const alAzar = n => Math.floor(Math.random()*n);
const iArm = alAzar(ASPECTOS.length), iVis = alAzar(VISORES.length), iCap = 1 + alAzar(CAPAS.length-1);
const iSom = alAzar(SOMBREROS.length), iArm2 = alAzar(ARMAS.length), iAlt = alAzar(ALTURAS.length);
let visorElegido = VISORES[iVis], capaElegida = CAPAS[iCap];
let sombreroElegido = SOMBREROS[iSom][0], armaElegida = ARMAS[iArm2][0], alturaElegida = ALTURAS[iAlt][0];
const ZONAS_INICIO = [
  {id:1, nombre:'Pradera',  bioma:'pradera'},
  {id:2, nombre:'Desierto', bioma:'desierto'},
  {id:3, nombre:'Nieve',    bioma:'nieve'},
  {id:4, nombre:'Bosque',   bioma:'bosque'},
  {id:5, nombre:'Sabana',   bioma:'sabana'},
];
let aspectoElegido = ASPECTOS[iArm];
let zonaElegida = 1 + alAzar(5);

let jugando = false;

(function montarChargen(){
  const sw = document.getElementById('cgSw');
  ASPECTOS.forEach((c,i)=>{
    const b = document.createElement('div');
    b.className = 'sw' + (i === iArm ? ' on' : '');
    b.style.background = c;
    b.onclick = ()=>{
      aspectoElegido = c;
      [...sw.children].forEach(x=>x.classList.remove('on'));
      b.classList.add('on');
      aplicarAvatar();
    };
    sw.appendChild(b);
  });

  const mkSwatches = (host, colores, setter, inicial)=>{
    const box = document.getElementById(host);
    colores.forEach((c,i)=>{
      const b = document.createElement('div');
      b.className = 'sw' + (i === inicial ? ' on' : '');
      if(c === '#00000000'){
        b.style.background = 'repeating-linear-gradient(45deg,#333 0 6px,#222 6px 12px)';
        b.title = 'sin capa';
      } else b.style.background = c;
      b.onclick = ()=>{
        setter(c);
        [...box.children].forEach(x=>x.classList.remove('on'));
        b.classList.add('on');
        aplicarAvatar();
      };
      box.appendChild(b);
    });
  };
  mkSwatches('cgVisor', VISORES, c=> visorElegido = c, iVis);
  mkSwatches('cgCapa',  CAPAS,   c=> capaElegida  = c, iCap);

  const mkOpciones = (host, opciones, setter, inicial)=>{
    const box = document.getElementById(host);
    opciones.forEach(([val, txt])=>{
      const b = document.createElement('div');
      b.className = 'zz' + (val === inicial ? ' on' : '');
      b.textContent = txt;
      b.onclick = ()=>{
        setter(val);
        [...box.children].forEach(x=>x.classList.remove('on'));
        b.classList.add('on');
        aplicarAvatar();
      };
      box.appendChild(b);
    });
  };
  mkOpciones('cgSombrero', SOMBREROS, v=> sombreroElegido = v, sombreroElegido);
  mkOpciones('cgArma',     ARMAS,     v=> armaElegida     = v, armaElegida);
  mkOpciones('cgAltura',   ALTURAS,   v=> alturaElegida   = v, alturaElegida);

  const zz = document.getElementById('cgZonas');
  ZONAS_INICIO.forEach(z=>{
    const b = document.createElement('div');
    b.className = 'zz' + (z.id === zonaElegida ? ' on' : '');
    b.innerHTML = '<b>D' + z.id + '</b>' + z.nombre;
    b.onclick = ()=>{
      zonaElegida = z.id;
      [...zz.children].forEach(x=>x.classList.remove('on'));
      b.classList.add('on');
      pintarAvatar();
    };
    zz.appendChild(b);
  });

  const nombre = document.getElementById('cgName');
  const go = document.getElementById('cgGo');
  nombre.addEventListener('input', ()=>{ go.textContent = nombre.value.trim().length < 2 ? 'ENTRAR AL REINO' : 'ENTRAR COMO ' + nombre.value.trim().toUpperCase(); });
  go.onclick = ()=> entrarAlReino(nombre.value.trim() || 'errante');
})();

function aplicarAvatar(){
  // colours: body and visor are different meshes
  me.root.traverse(o=>{
    if(!o.isMesh || !o.material || !o.material.color) return;
    const n = (o.material.name || '') + ' ' + (o.name || '');
    if(/visor/i.test(n)) o.material.color.set(visorElegido);
    else o.material.color.set(aspectoElegido);
  });

  limpiarExtras();

  // cape
  if(capaElegida !== '#00000000'){
    const capa = pieza(new THREE.PlaneGeometry(.62, .95, 4, 4),
      capaElegida, {side:THREE.DoubleSide, roughness:.95});
    const pos = capa.geometry.attributes.position;
    for(let i=0;i<pos.count;i++){
      const x = pos.getX(i), y = pos.getY(i);
      pos.setZ(i, -Math.abs(x)*.22 - (y+.575)*.06);   // falls backwards
    }
    capa.geometry.computeVertexNormals();
    capa.rotation.y = Math.PI;          // the cloth face looks backwards
    pegarA('mixamorig:Spine2', capa, -.02, -.16, 0);
  }

  // hat
  if(sombreroElegido === 'capucha'){
    pegarA('mixamorig:Head', pieza(new THREE.SphereGeometry(.19, 12, 10, 0, Math.PI*2, 0, Math.PI*.62),
      '#2b2b30', {side:THREE.DoubleSide}), .03, 0, 0);
  } else if(sombreroElegido === 'mago'){
    const ala = pieza(new THREE.CylinderGeometry(.24, .24, .02, 14), '#39304a');
    pegarA('mixamorig:Head', ala, .2, 0, 0);
    const copa = pieza(new THREE.ConeGeometry(.13, .3, 12), '#39304a');
    pegarA('mixamorig:Head', copa, .35, 0, 0);
  } else if(sombreroElegido === 'corona'){
    const aro = pieza(new THREE.CylinderGeometry(.16, .17, .07, 12), '#e0b64a', {metalness:.6, roughness:.35});
    pegarA('mixamorig:Head', aro, .15, 0, 0);
    for(let i=0;i<5;i++){
      const a = i/5*Math.PI*2;
      const pua = pieza(new THREE.ConeGeometry(.035, .12, 6), '#e0b64a', {metalness:.6, roughness:.35});
      pegarA('mixamorig:Head', pua, .2, Math.sin(a)*.15, Math.cos(a)*.15);
    }
  }

  // weapon in the right hand
  if(armaElegida === 'baston'){
    const palo = pieza(new THREE.CylinderGeometry(.024, .024, 1.5, 8), '#5a4326');
    pegarA('mixamorig:RightHand', palo, .25, .02, .04);      // vertical, resting on the hand
    const orbe = pieza(new THREE.SphereGeometry(.075, 10, 8), '#7fd8ff', {emissive:'#3fa8d8', emissiveIntensity:1.4});
    pegarA('mixamorig:RightHand', orbe, 1.02, .02, .04);
  } else if(armaElegida === 'espada'){
    const hoja = pieza(new THREE.BoxGeometry(.05, .95, .012), '#c8d2dc', {metalness:.75, roughness:.25});
    pegarA('mixamorig:RightHand', hoja, .5, .02, .04);
    const guarda = pieza(new THREE.BoxGeometry(.22, .04, .05), '#8a7440', {metalness:.5});
    pegarA('mixamorig:RightHand', guarda, .06, .02, .04);
  } else if(armaElegida === 'hacha'){
    const mango = pieza(new THREE.CylinderGeometry(.024, .024, .72, 8), '#5a4326');
    pegarA('mixamorig:RightHand', mango, .3, 0, .02);
    const filo = pieza(new THREE.ConeGeometry(.17, .3, 3), '#b9c2cc', {metalness:.65, roughness:.3});
    filo.rotation.z = Math.PI/2;
    pegarA('mixamorig:RightHand', filo, .62, 0, .02);
  }

  // height
  const k = alturaElegida === 'bajo' ? .9 : alturaElegida === 'alto' ? 1.1 : 1;
  me.root.scale.setScalar(k);
}

function pintarAvatar(){
  aplicarAvatar();
  const z = ZONAS_INICIO.find(x=>x.id === zonaElegida);
  const p = INNS[z.id - 1];
  me.pos.set(p.x + 7, 0, p.z + 17);
  me.heading = 0;
  me.root.rotation.y = 0;      // facing the camera: so you see yourself while choosing
  me.root.position.set(me.pos.x, h(me.pos.x, me.pos.z), me.pos.z);
  aplicarAvatar();
}

function entrarAlReino(nombre){
  aplicarAvatar();
  me.nombre = nombre || 'jugador';
  me.el.textContent = me.nombre;
  const z = ZONAS_INICIO.find(x=>x.id === zonaElegida);
  const p = INNS[z.id - 1];
  ultimaPosada = p;
  me.pos.set(p.x + 4, 0, p.z + 9);
  me.heading = Math.PI;
  me.root.rotation.y = Math.PI;
  jugando = true;
  document.getElementById('chargen').classList.add('off');
  const zlDom = (typeof ZONES !== 'undefined' && ZONES.find(x=>x.id === z.id));
  zonaEtiqueta = 'D' + z.id + ' · ' + ((zlDom && zlDom.dom) || z.nombre.toUpperCase())
               + ' · ' + z.bioma.toUpperCase();
  syncHUD();
  toast2('despiertas en la ' + p.nombre + ', ' + me.nombre);
}

pintarAvatar();
"""


def apply(html: str) -> str:
    out = html

    def swap(old, new):
        nonlocal out
        assert old in out, "chargen: no encontrado " + old[:70]
        out = out.replace(old, new, 1)

    swap("  /* ---------- inn / shop ---------- */", CSS + "  /* ---------- inn / shop ---------- */")
    swap('<div id="shop">', HTML + '<div id="shop">')

    # the game state starts stopped and unnamed
    swap("""let camDist = QS.has('dist') ? parseFloat(QS.get('dist')) : 8.2;""",
         """let camDist = QS.has('dist') ? parseFloat(QS.get('dist')) : 8.2;
// creation portrait: camera close and head-on
if(!jugando){ camDist = 5.0; camPitch = 0.22; camYaw = 0.35; document.body.classList.add('enchg'); }""")
    swap("const G = { hp:100, hpMax:100, exp:0, lvl:1, coins:0, inDuel:false, dead:false };",
         "const G = { hp:100, hpMax:100, exp:0, lvl:1, coins:0, inDuel:false, dead:false, jugando:false };")

    # no moving or talking until you enter
    swap("  if(!SHOT && !G.inDuel && !G.dead){",
         "  if(!SHOT && !G.inDuel && !G.dead && jugando){")
    swap("""addEventListener('keydown', e=>{
  if(e.code !== 'KeyE') return;
  if(tiendaAbierta){ cerrarTienda(); return; }""",
         """addEventListener('keydown', e=>{
  if(e.code !== 'KeyE') return;
  if(!jugando) return;
  if(tiendaAbierta){ cerrarTienda(); return; }""")

    # the creation screen, after me, INNS and h() exist
    swap("// ---------------- entry", JS + "\n// ---------------- entry")

    # the river, a bit lower (the bridge already sits flush with the bank)
    swap("const nivel = h(x, z) + 4.3;", "const nivel = h(x, z) + 3.9;")

    return out

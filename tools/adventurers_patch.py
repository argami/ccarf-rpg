#!/usr/bin/env python3
"""Selector de personaje con el pack KayKit Character Pack: Adventurers (CC0).

Sustituye el menú de cosméticos por piezas (armadura/visor/capa/sombrero/arma),
que no encajaban con un modelo ya vestido, por una elección de personaje real:
caballero, bárbaro, pícaro encapuchado y mago. Cada uno trae su propio equipo y
sus 76 animaciones, así que se cargan con texturas originales (sin teñir) y el
cambio en el menú reemplaza el modelo en caliente, sin recargar la página.
"""


PERSONAJES = """const PERSONAJES = [
  {id:'knight',    nombre:'CABALLERO', src:'models/adv_knight.glb'},
  {id:'barbarian', nombre:'BÁRBARO',   src:'models/adv_barbarian.glb'},
  {id:'rogue',     nombre:'PÍCARO',    src:'models/adv_rogue_hooded.glb'},
  {id:'mage',      nombre:'MAGO',      src:'models/adv_mage_adv.glb'},
];
"""

# --- 1. modelo base: el caballero en vez del esqueleto ---------------------
DATA_OLD = "const DATA = 'models/kk_warrior.glb';"
DATA_NEW = ("const DATA = 'models/adv_knight.glb';\n"
            "// los modelos del pack miran hacia +Z; el mundo razona en -Z\n"
            "const GIRO = Math.PI;")

# --- 2. spawn(): no teñir los modelos que ya traen texturas ----------------
TINT_OLD = """  root.traverse(
    o=>{
    if(o.isMesh){
      o.castShadow = true; o.receiveShadow = true;"""
TINT_NEW = """  root.traverse(
    o=>{
    if(o.isMesh){
      o.castShadow = true; o.receiveShadow = true;"""

SPAWN_TINT_OLD = """  root.traverse(o=>{
    if(o.isMesh){
      o.castShadow = true; o.receiveShadow = true;
      o.material = o.material.clone();
      o.material.metalness = 0.0;
      o.material.roughness = .82;
      o.material.color = new THREE.Color(color);
      o.material.emissive = new THREE.Color(color).multiplyScalar(.10);
    }
  });"""
SPAWN_TINT_NEW = """  root.traverse(o=>{
    if(o.isMesh){
      o.castShadow = true; o.receiveShadow = true;
      if(!color) return;                 // modelo con texturas propias: no se tiñe
      o.material = o.material.clone();
      o.material.metalness = 0.0;
      o.material.roughness = .82;
      o.material.color = new THREE.Color(color);
      o.material.emissive = new THREE.Color(color).multiplyScalar(.10);
    }
  });"""

ME_OLD = "const me = spawn('tú', '#c86a52',"
ME_NEW = "const me = spawn('tú', null,"

# --- 3. HTML del menú -----------------------------------------------------
HTML_OLD = """    <label>ARMADURA</label>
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
    <div class="zonas" id="cgAltura"></div>"""

HTML_NEW = """    <label>PERSONAJE</label>
    <div class="zonas" id="cgPers"></div>

    <label>ALTURA</label>
    <div class="zonas" id="cgAltura"></div>"""

SUB_OLD = """    <p class="sub">Elige nombre, aspecto y en qué posada despiertas.</p>"""
SUB_NEW = """    <p class="sub">Elige nombre, personaje y en qué posada despiertas.</p>"""

# --- 4. constantes JS -----------------------------------------------------
CONST_OLD = """const ASPECTOS = ['#c86a52','#5b8fd0','#5ec27a','#e0b64a','#9d7bd8','#d8d2c0','#c86fa0'];
const VISORES = ['#8fe3ff','#ffd166','#ff7b7b','#b6ff9e','#c9a7ff','#ffffff'];
const CAPAS   = ['#00000000','#7a2f2f','#2f4f7a','#3d6b3d','#6a4a9a','#8a7440'];
const SOMBREROS = [['ninguno','NINGUNO'],['capucha','CAPUCHA'],['mago','MAGO'],['corona','CORONA']];
const ARMAS     = [['ninguna','NINGUNA'],['baston','BASTÓN'],['espada','ESPADA'],['hacha','HACHA']];
const ALTURAS   = [['bajo','BAJO'],['medio','MEDIO'],['alto','ALTO']];
// tirada inicial: cada partida propone un avatar distinto
const alAzar = n => Math.floor(Math.random()*n);
const iArm = alAzar(ASPECTOS.length), iVis = alAzar(VISORES.length), iCap = 1 + alAzar(CAPAS.length-1);
const iSom = alAzar(SOMBREROS.length), iArm2 = alAzar(ARMAS.length), iAlt = alAzar(ALTURAS.length);
let visorElegido = VISORES[iVis], capaElegida = CAPAS[iCap];
let sombreroElegido = SOMBREROS[iSom][0], armaElegida = ARMAS[iArm2][0], alturaElegida = ALTURAS[iAlt][0];"""

CONST_NEW = PERSONAJES + """const ALTURAS   = [['bajo','BAJO'],['medio','MEDIO'],['alto','ALTO']];
// tirada inicial: cada partida propone un personaje distinto
const alAzar = n => Math.floor(Math.random()*n);
const iPj = alAzar(PERSONAJES.length), iAlt = alAzar(ALTURAS.length);
let personajeElegido = PERSONAJES[iPj].id, alturaElegida = ALTURAS[iAlt][0];"""

ASPECTO_OLD = "let aspectoElegido = ASPECTOS[iArm];\n"
ASPECTO_NEW = ""

# --- 5. pickers del menú --------------------------------------------------
PICK_OLD = """  const sw = document.getElementById('cgSw');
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

  const mkOpciones"""

PICK_NEW = """  const mkOpciones"""

PICK2_OLD = """  mkOpciones('cgSombrero', SOMBREROS, v=> sombreroElegido = v, sombreroElegido);
  mkOpciones('cgArma',     ARMAS,     v=> armaElegida     = v, armaElegida);
  mkOpciones('cgAltura',   ALTURAS,   v=> alturaElegida   = v, alturaElegida);"""

PICK2_NEW = """  mkOpciones('cgPers',   PERSONAJES.map(p=>[p.id, p.nombre]),
             v=>{ personajeElegido = v; cambiarPersonaje(v); }, personajeElegido);
  mkOpciones('cgAltura', ALTURAS,     v=> alturaElegida   = v, alturaElegida);"""

# --- 6. aplicarAvatar(): solo altura; los cosméticos ya no existen --------
APLICAR_OLD_START = "function aplicarAvatar(){"
APLICAR_OLD_END = "function pintarAvatar(){"

APLICAR_NEW = """function aplicarAvatar(){
  // el personaje ya viene vestido: aquí solo se ajusta su altura
  const k = alturaElegida === 'bajo' ? .9 : alturaElegida === 'alto' ? 1.1 : 1;
  me.root.scale.setScalar(k * (me.root.userData.escalaBase || 1));
}

// ---------------- cambio de personaje en caliente ----------------
let cambioPj = 0;
async function cambiarPersonaje(id){
  const pj = PERSONAJES.find(p=> p.id === id);
  if(!pj) return;
  const token = ++cambioPj;
  let g = null;
  try{
    g = await loader.loadAsync(pj.src);
  }catch(e){
    console.warn('no se pudo cargar el personaje', pj.src, e);
    return;
  }
  if(token !== cambioPj) return;          // se eligió otro mientras cargaba

  const viejo = me.root;
  const pos = viejo.position.clone(), rot = viejo.rotation.y;

  const root = g.scene;
  root.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(root);
  const talla = bb.max.y - bb.min.y;
  root.userData.escalaBase = (isFinite(talla) && talla > .01) ? 1.72 / talla : 1;
  root.traverse(o=>{
    if(o.isMesh){ o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false; }
  });
  root.position.copy(pos);
  root.rotation.y = rot;
  root.scale.setScalar(root.userData.escalaBase);
  scene.add(root);

  me.mixer.stopAllAction();
  me.root = root;
  me.mixer = new THREE.AnimationMixer(root);
  const pick = (a, b)=> clipBy(g.animations, a) || (b && clipBy(g.animations, b)) || g.animations[0];
  me.acts = {
    idle: me.mixer.clipAction(pick('Idle')),
    walk: me.mixer.clipAction(pick('Walking', 'Walk')),
    run:  me.mixer.clipAction(pick('Running', 'Run')),
  };
  me.cur = 'idle';
  me.acts.idle.play();
  aplicarAvatar();

  scene.remove(viejo);
  viejo.traverse(o=>{ if(o.isMesh && o.geometry) o.geometry.dispose(); });
}

"""


def apply(s: str) -> str:
    out = s

    def swap(old, new, name):
        nonlocal out
        assert old in out, "adventurers: no encontrado " + name
        out = out.replace(old, new, 1)

    swap(DATA_OLD, DATA_NEW, "DATA")
    swap(SPAWN_TINT_OLD, SPAWN_TINT_NEW, "tintado de spawn()")
    swap(ME_OLD, ME_NEW, "spawn del jugador")
    swap(HTML_OLD, HTML_NEW, "campos del menú")
    swap(SUB_OLD, SUB_NEW, "subtítulo del menú")
    swap(CONST_OLD, CONST_NEW, "constantes de cosméticos")
    swap(ASPECTO_OLD, ASPECTO_NEW, "aspectoElegido")
    swap(PICK_OLD, PICK_NEW, "swatches del menú")
    swap(PICK2_OLD, PICK2_NEW, "opciones del menú")

    i = out.index(APLICAR_OLD_START)
    j = out.index(APLICAR_OLD_END, i)
    out = out[:i] + APLICAR_NEW + out[j:]
    return out

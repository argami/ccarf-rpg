#!/usr/bin/env python3
"""Adds a river: a channel carved into the terrain, water and a stone bridge.

The channel is made by subtracting height in `h()`, so terrain, vegetation and
creatures adapt on their own. The water is a ribbon that follows the curve.
"""

RIVER_JS = r"""
// ================= río =================
// cruza por la costura sur y sale por el oeste, sin tocar plaza ni posadas
const RIVER_PTS = [
  [ 40, -820], [ 18, -620], [  0, -430], [-24, -300],
  [-70, -190], [-150, -80], [-260,  10], [-400,  90], [-560, 160], [-720, 210]
];

function segDist(px, pz, ax, az, bx, bz){
  const vx = bx-ax, vz = bz-az;
  const wx = px-ax, wz = pz-az;
  const c1 = vx*wx + vz*wz;
  const c2 = vx*vx + vz*vz;
  const t = c2 > 0 ? Math.max(0, Math.min(1, c1/c2)) : 0;
  return Math.hypot(px - (ax+vx*t), pz - (az+vz*t));
}
function distRio(x, z){
  let d = 1e9;
  for(let i=0;i<RIVER_PTS.length-1;i++){
    const a = RIVER_PTS[i], b = RIVER_PTS[i+1];
    d = Math.min(d, segDist(x, z, a[0], a[1], b[0], b[1]));
  }
  return d;
}
// perfil del cauce: fondo plano de 5.5 m y orillas que suben hasta 28 m
function cauce(x, z){
  const d = distRio(x, z);
  if(d > 28) return 0;
  if(d < 8) return 6.2;
  const t = (d - 8) / 20;
  return 6.2 * (1 - t*t*(3-2*t));
}
"""

WATER_JS = r"""
function construirRio(){
  // cinta de agua siguiendo la curva, con el nivel del cauce
  const N = 160, ANCHO = 11;
  const pos = [], idx = [], uvs = [];
  for(let i=0;i<N;i++){
    const t = i/(N-1);
    // Catmull-Rom sobre la polilínea
    const f = t*(RIVER_PTS.length-1);
    const i0 = Math.max(0, Math.min(RIVER_PTS.length-2, Math.floor(f)));
    const local = f - i0;
    const a = RIVER_PTS[Math.max(0,i0-1)], b = RIVER_PTS[i0];
    const c = RIVER_PTS[Math.min(RIVER_PTS.length-1,i0+2)], d = RIVER_PTS[i0+1];
    const cr = (p0,p1,p2,p3,t)=> .5*((2*p1) + (-p0+p2)*t + (2*p0-5*p1+4*p2-p3)*t*t + (-p0+3*p1-3*p2+p3)*t*t*t);
    const x = cr(a[0],b[0],d[0],c[0],local);
    const z = cr(a[1],b[1],d[1],c[1],local);
    // tangente para el ancho
    const x2 = cr(a[0],b[0],d[0],c[0],Math.min(1,local+.02));
    const z2 = cr(a[1],b[1],d[1],c[1],Math.min(1,local+.02));
    let tx = x2-x, tz = z2-z;
    const L = Math.hypot(tx,tz) || 1; tx/=L; tz/=L;
    const nx = -tz, nz = tx;
    const nivel = h(x, z) + 4.3;          // dentro del cauce excavado
    pos.push(x + nx*ANCHO/2, nivel, z + nz*ANCHO/2,
             x - nx*ANCHO/2, nivel, z - nz*ANCHO/2);
    uvs.push(0, t*26, 1, t*26);
    if(i < N-1){
      const k = i*2;
      idx.push(k, k+1, k+2, k+1, k+3, k+2);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos,3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uvs,2));
  g.setIndex(idx);
  g.computeVertexNormals();

  const agua = new THREE.Mesh(g, new THREE.MeshStandardMaterial({
    color:'#3d7e96', roughness:.12, metalness:.25, transparent:true, opacity:.88,
    side:THREE.DoubleSide, envMapIntensity:1 }));
  agua.renderOrder = 1;
  scene.add(agua);

  // espuma en la orilla: dos cintas finas algo más claras
  const espuma = new THREE.Mesh(g, new THREE.MeshStandardMaterial({
    color:'#cfe6ee', roughness:.6, transparent:true, opacity:.18,
    side:THREE.DoubleSide, depthWrite:false }));
  espuma.scale.set(1.03, 1, 1.03);
  espuma.position.y = .05;
  scene.add(espuma);
}

let PUENTE = { x:0, z:0, ang:0, top:-1e9, largo:0, ancho:0 };

function enPuente(x, z){ return Math.hypot(x-PUENTE.x, z-PUENTE.z) < PUENTE.largo / 2 + 2; }

// altura del tablero si el punto cae sobre el puente (si no, -infinito)
function alturaPuente(x, z){
  if(PUENTE.top < -1e8) return -Infinity;
  const wx = x - PUENTE.x, wz = z - PUENTE.z;
  const c = Math.cos(PUENTE.ang), s = Math.sin(PUENTE.ang);
  const lz = wx * s + wz * c;          // a lo largo del puente (cruza el río)
  const lx = wx * c - wz * s;          // a lo ancho
  if(Math.abs(lx) > PUENTE.ancho / 2 || Math.abs(lz) > PUENTE.largo / 2) return -Infinity;
  return PUENTE.top;
}

// suelo de verdad: terreno o tablero, lo que esté más alto
function suelo(x, z){ return Math.max(h(x, z), alturaPuente(x, z)); }

// corredor del puente (tablero + un margen): ahi no hay arboles ni rocas
function corredorPuente(x, z, extra){
  const P = PUENTE;
  if(!P || P.top < -1e8) return false;
  const ex = extra || 0;
  const wx = x - P.x, wz = z - P.z;
  const c = Math.cos(P.ang), s = Math.sin(P.ang);
  const lz = wx * s + wz * c, lx = wx * c - wz * s;
  return Math.abs(lx) <= P.ancho / 2 + 1.8 + ex && Math.abs(lz) <= P.largo / 2 + 2.5 + ex;
}

// quita del medio los arboles, cactus y rocas que caen sobre el puente;
// las zonas cargan por detras, asi que se repite cada pocos segundos
function despejarPuente(){
  if(!PUENTE || PUENTE.top < -1e8) return;
  const m4 = new THREE.Matrix4(), vp = new THREE.Vector3(), vq = new THREE.Quaternion(), vs = new THREE.Vector3();
  scene.traverse(o => {
    if(!o.isInstancedMesh) return;
    let tocado = false;
    for(let i = 0; i < o.count; i++){
      o.getMatrixAt(i, m4);
      vp.setFromMatrixPosition(m4);
      if(!corredorPuente(vp.x, vp.z)) continue;
      vp.setFromMatrixPosition(m4);
      m4.decompose(vp, vq, vs);
      if(vs.x < 0.01) continue;                 // ya estaba quitado
      m4.compose(vp, vq, new THREE.Vector3(0.0001, 0.0001, 0.0001));
      o.setMatrixAt(i, m4);
      tocado = true;
    }
    if(tocado) o.instanceMatrix.needsUpdate = true;
  });
}

function construirPuente(){
  // cruce de piedra en el punto medio del río, perpendicular al cauce y a la
  // altura de la orilla: antes quedaba 4,5 m sobre el terreno (se pasaba por
  // debajo) y sin suelo propio (se atravesaba)
  const i = Math.floor(RIVER_PTS.length/2) - 1;
  const a = RIVER_PTS[i], b = RIVER_PTS[i+1];
  const cx = (a[0]+b[0])/2, cz = (a[1]+b[1])/2;
  let dx = b[0]-a[0], dz = b[1]-a[1];
  const Lr = Math.hypot(dx,dz) || 1; dx/=Lr; dz/=Lr;

  // el puente cruza: su eje es perpendicular a la corriente
  const ux = dz, uz = -dx;
  const ang = Math.atan2(ux, uz);

  const LARGO = 34, ANCHO = 7;
  // altura de la orilla: lo más alto del terreno a ambos lados del cauce
  let orilla = -Infinity;
  for(const lado of [-1, 1]){
    for(const d of [7, 10, 13, 16]){
      const y = h(cx + ux * d * lado, cz + uz * d * lado);
      if(isFinite(y)) orilla = Math.max(orilla, y);
    }
  }
  if(!isFinite(orilla)) orilla = h(cx, cz);
  const TOP = orilla + 0.12;          // el tablero queda a ras de la orilla

  const piedra = new THREE.MeshStandardMaterial({color:'#b9b2a4', roughness:.85, flatShading:true});
  const g = new THREE.Group();

  const tablero = new THREE.Mesh(new THREE.BoxGeometry(ANCHO, .6, LARGO), piedra);
  tablero.position.y = -0.3;         // la cara de arriba justo en y=0 del grupo
  tablero.castShadow = true; tablero.receiveShadow = true; g.add(tablero);

  // pretiles a los dos lados, con hueco en el centro por si hay que empujar
  [-1, 1].forEach(lado=>{
    const baranda = new THREE.Mesh(new THREE.BoxGeometry(.42, 1.15, LARGO), piedra);
    baranda.position.set(lado * (ANCHO/2 - .2), .57, 0);
    baranda.castShadow = true; g.add(baranda);
  });

  // dos pilas de piedra bajo el tablero (mejor que arcos enterrados)
  [-6.5, 6.5].forEach(dzr=>{
    const pila = new THREE.Mesh(new THREE.BoxGeometry(ANCHO - 1.6, 3.4, 1.7), piedra);
    pila.position.set(0, -2.0, dzr); pila.castShadow = true; g.add(pila);
  });

  // estribos en las dos bocas: tapan el hueco entre el tablero y el suelo
  [-1, 1].forEach(lado=>{
    const estribo = new THREE.Mesh(new THREE.BoxGeometry(ANCHO + .8, 4.2, 3.2), piedra);
    estribo.position.set(0, -2.4, lado * (LARGO/2 - 1.4));
    estribo.castShadow = true; estribo.receiveShadow = true;
    g.add(estribo);
  });

  PUENTE = { x:cx, z:cz, ang, top:TOP, largo:LARGO, ancho:ANCHO };
  g.position.set(cx, TOP, cz);
  g.rotation.y = ang;
  scene.add(g);

  despejarPuente();
  setInterval(despejarPuente, 4000);   // por si la zona carga mas tarde
}

construirRio();
construirPuente();
"""


def apply(html: str) -> str:
    out = html

    def swap(old, new):
        nonlocal out
        assert old in out, "rio: no encontrado " + old[:70]
        out = out.replace(old, new, 1)

    # 1) the channel goes into the height function: everything else adapts
    swap("""function h(x,z){
  return 5.2*Math.sin(x*0.011)*Math.cos(z*0.009)
       + 3.4*Math.sin((x+z)*0.017)
       + 1.8*Math.cos(x*0.031)*Math.sin(z*0.026)
       + 0.6*Math.sin(x*0.07+z*0.05);
}""",
         RIVER_JS + """
function hBase(x,z){
  return 5.2*Math.sin(x*0.011)*Math.cos(z*0.009)
       + 3.4*Math.sin((x+z)*0.017)
       + 1.8*Math.cos(x*0.031)*Math.sin(z*0.026)
       + 0.6*Math.sin(x*0.07+z*0.05);
}
function h(x,z){ return hBase(x,z) - cauce(x,z); }""")

    # 2) the water and the bridge, after the inns (scene and h already exist)
    swap("// ================= duelo =================",
         WATER_JS + "\n// ================= duelo =================")

    return out

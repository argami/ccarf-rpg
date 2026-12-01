#!/usr/bin/env python3
"""Plaza central: suelo de mármol y castillo en el centro.

Se aplica después de inns_patch. Mueve la posada de la plaza al borde del
enlosado (el centro lo ocupa el castillo) y recoloca el punto de salida.
"""

PLAZA_JS = r"""
// ================= plaza: mármol y castillo =================
const PLAZA_R = 46;          // medio lado del enlosado
const CASTILLO = { x:0, z:0 };

function texturaMarfil(){
  const c = document.createElement('canvas');
  c.width = c.height = 512;
  const g = c.getContext('2d');
  g.fillStyle = '#efeae1'; g.fillRect(0,0,512,512);
  // vetas
  let semilla = 3;
  const rnd = ()=> (semilla = (semilla*16807) % 2147483647) / 2147483647;
  for(let i=0;i<26;i++){
    g.beginPath();
    let x = rnd()*512, y = rnd()*512;
    g.moveTo(x,y);
    for(let s=0;s<7;s++){
      x += (rnd()-.5)*150; y += (rnd()-.5)*150;
      g.lineTo(x,y);
    }
    g.strokeStyle = 'rgba(' + (150+Math.floor(rnd()*40)) + ',' +
                                (148+Math.floor(rnd()*35)) + ',' +
                                (145+Math.floor(rnd()*40)) + ',' + (.05+rnd()*.12) + ')';
    g.lineWidth = .6 + rnd()*2.2;
    g.stroke();
  }
  // juntas de losas
  g.strokeStyle = 'rgba(150,150,150,.35)'; g.lineWidth = 1.4;
  for(let i=0;i<=4;i++){
    const p = i*128;
    g.beginPath(); g.moveTo(p,0); g.lineTo(p,512); g.stroke();
    g.beginPath(); g.moveTo(0,p); g.lineTo(512,p); g.stroke();
  }
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function construirPlaza(){
  const tex = texturaMarfil();
  tex.repeat.set(10,10);
  const g = new THREE.PlaneGeometry(PLAZA_R*2, PLAZA_R*2, 48, 48);
  const pos = g.attributes.position;
  for(let i=0;i<pos.count;i++){
    const x = pos.getX(i), z = pos.getZ(i);
    pos.setZ(i, -h(CASTILLO.x + x, CASTILLO.z + z) - .18);   // se ajusta al terreno
  }
  g.computeVertexNormals();
  const suelo = new THREE.Mesh(g, new THREE.MeshStandardMaterial({
    map: tex, color:'#ffffff', roughness:.35, metalness:.06 }));
  suelo.rotation.x = -Math.PI/2;
  suelo.position.set(CASTILLO.x, 0, CASTILLO.z);
  suelo.receiveShadow = true;
  scene.add(suelo);

  // medallón central y borde
  const marmol = new THREE.MeshStandardMaterial({map: tex, roughness:.3, metalness:.05});
  const borde = new THREE.Mesh(new THREE.RingGeometry(15.5, 17.2, 64),
    new THREE.MeshStandardMaterial({color:'#cfc7b8', roughness:.45, metalness:.1}));
  borde.rotation.x = -Math.PI/2;
  borde.position.set(CASTILLO.x, h(CASTILLO.x, CASTILLO.z)+.06, CASTILLO.z);
  scene.add(borde);

  const rim = new THREE.MeshStandardMaterial({color:'#b9ae9b', roughness:.7});
  [[PLAZA_R,0],[ -PLAZA_R,0],[0,PLAZA_R],[0,-PLAZA_R]].forEach(([dx,dz])=>{
    const largo = PLAZA_R*2 + .8;
    const b = new THREE.Mesh(new THREE.BoxGeometry(dx ? .8 : largo, .5, dz ? .8 : largo), rim);
    const px = CASTILLO.x + dx, pz = CASTILLO.z + dz;
    b.position.set(px, h(px,pz)+.15, pz);
    b.castShadow = true; b.receiveShadow = true;
    scene.add(b);
  });
}

function construirCastillo(){
  const piedra = new THREE.MeshStandardMaterial({color:'#cfc9bd', roughness:.85, flatShading:true});
  const piedraOsc = new THREE.MeshStandardMaterial({color:'#a8a196', roughness:.9, flatShading:true});
  const tejado = new THREE.MeshStandardMaterial({color:'#3f4c63', roughness:.7, flatShading:true});
  const hierro = new THREE.MeshStandardMaterial({color:'#2f3238', roughness:.6, metalness:.5});
  const madera = new THREE.MeshStandardMaterial({color:'#5c4128', roughness:.9});

  const g = new THREE.Group();
  const y0 = h(CASTILLO.x, CASTILLO.z) + .1;

  // basamento
  const base = new THREE.Mesh(new THREE.CylinderGeometry(17.5, 18.5, 2.2, 8), piedraOsc);
  base.position.y = 1.1; base.castShadow = base.receiveShadow = true; g.add(base);

  // muralla octogonal con almenas
  const muro = new THREE.Mesh(new THREE.CylinderGeometry(15.4, 15.6, 6.4, 8), piedra);
  muro.position.y = 5.2; muro.castShadow = true; muro.receiveShadow = true; g.add(muro);
  const almenaG = new THREE.BoxGeometry(1.5, 1.25, 1.1);
  for(let i=0;i<24;i++){
    const a = i/24*Math.PI*2;
    const almena = new THREE.Mesh(almenaG, piedra);
    almena.position.set(Math.cos(a)*15.3, 8.9, Math.sin(a)*15.3);
    almena.rotation.y = -a;
    almena.castShadow = true;
    g.add(almena);
  }

  // torres en las esquinas
  for(let i=0;i<4;i++){
    const a = i/4*Math.PI*2 + Math.PI/4;
    const tx = Math.cos(a)*13.4, tz = Math.sin(a)*13.4;
    const torre = new THREE.Mesh(new THREE.CylinderGeometry(2.9, 3.1, 15, 8), piedra);
    torre.position.set(tx, 8.4, tz); torre.castShadow = true; g.add(torre);
    const cucurucho = new THREE.Mesh(new THREE.ConeGeometry(3.6, 5.4, 8), tejado);
    cucurucho.position.set(tx, 18.6, tz); cucurucho.castShadow = true; g.add(cucurucho);
    const aguja = new THREE.Mesh(new THREE.CylinderGeometry(.05,.05,1.8,5), hierro);
    aguja.position.set(tx, 21.9, tz); g.add(aguja);
    const bandera = new THREE.Mesh(new THREE.PlaneGeometry(1.5,.9),
      new THREE.MeshStandardMaterial({color:'#8f3d33', roughness:.9, side:THREE.DoubleSide}));
    bandera.position.set(tx + .8, 22.4, tz); g.add(bandera);
  }

  // torre del homenaje
  const torreon = new THREE.Mesh(new THREE.BoxGeometry(9.5, 17, 9.5), piedra);
  torreon.position.y = 10.5; torreon.castShadow = true; g.add(torreon);
  const almenaG2 = new THREE.BoxGeometry(1.4, 1.4, 1.2);
  for(let i=0;i<4;i++){
    for(let k=0;k<3;k++){
      const almena = new THREE.Mesh(almenaG2, piedra);
      const lado = [[0,-4.9],[0,4.9],[-4.9,0],[4.9,0]][i];
      const off = (k-1)*3.1;
      almena.position.set(lado[0] + (lado[0] ? 0 : off), 19.7, lado[1] + (lado[1] ? 0 : off));
      almena.rotation.y = lado[0] ? Math.PI/2 : 0;
      g.add(almena);
    }
  }
  const tejadoTorreon = new THREE.Mesh(new THREE.ConeGeometry(7.4, 6.2, 4), tejado);
  tejadoTorreon.rotation.y = Math.PI/4; tejadoTorreon.position.y = 24.2;
  tejadoTorreon.castShadow = true; g.add(tejadoTorreon);

  // puerta principal, orientada a +z (la entrada de la plaza)
  const arco = new THREE.Mesh(new THREE.BoxGeometry(4.6, 6.2, 1.4), piedraOsc);
  arco.position.set(0, 3.2, 15.2); g.add(arco);
  const hoja = new THREE.Mesh(new THREE.BoxGeometry(3.6, 5.2, .5), madera);
  hoja.position.set(0, 2.7, 15.9); g.add(hoja);
  const dintel = new THREE.Mesh(new THREE.BoxGeometry(5.6, .9, 1.8), piedra);
  dintel.position.set(0, 6.6, 15.3); g.add(dintel);
  [-2.6, 2.6].forEach(dx=>{
    const antorcha = new THREE.Mesh(new THREE.SphereGeometry(.32, 8, 6),
      new THREE.MeshStandardMaterial({color:'#ffd9a0', emissive:'#ff9d3d', emissiveIntensity:2.4}));
    antorcha.position.set(dx, 5.4, 16.1); g.add(antorcha);
    const luz = new THREE.PointLight('#ff9d3d', 22, 20, 2);
    luz.position.set(dx, 5.4, 16.6); g.add(luz);
  });

  // escalinata de entrada
  for(let i=0;i<4;i++){
    const esc = new THREE.Mesh(new THREE.BoxGeometry(8 - i*1.1, .4, 1.6), marmolPiedra());
    esc.position.set(0, .2 + i*.4, 19.6 + i*1.5);
    esc.castShadow = esc.receiveShadow = true;
    g.add(esc);
  }

  g.scale.setScalar(1.7);
  g.position.set(CASTILLO.x, y0, CASTILLO.z);
  scene.add(g);
}

function marmolPiedra(){
  return new THREE.MeshStandardMaterial({color:'#dcd6c9', roughness:.5, metalness:.05});
}

construirPlaza();
construirCastillo();
"""


def apply(html: str) -> str:
    out = html

    def swap(old, new):
        nonlocal out
        assert old in out, "plaza: no encontrado " + old[:70]
        out = out.replace(old, new, 1)

    # el castillo ocupa el centro: la posada de la plaza se va al borde
    swap("{id:'P0', zone:0, nombre:'Posada de la Plaza',   x:0,   z:0},",
         "{id:'P0', zone:0, nombre:'Posada de la Plaza',   x:0,   z:32},")

    # construir plaza y castillo justo antes de las posadas
    swap("// ================= posadas =================",
         PLAZA_JS + "\n// ================= posadas =================")

    return out

#!/usr/bin/env python3
"""Takes the models out of the HTML and loads them per zone on demand.

- Writes each GLB as a file under demo/models/ — **only if it is missing**.
  Those files are a committed artifact now: `tools/glb_optimize.py` rewrites
  them compressed (meshopt + the player clips the game actually plays), which
  takes Node and a network round trip, and the publish workflow has neither.
  Regenerating them from the template on every build would silently undo the
  compression and ship ~14 MB again. Set REBUILD_MODELS=1 to re-extract the raw
  payloads from the template (that is how a pack upgrade is staged).
- MON_SRC becomes paths, not data URIs.
- The arena loads a zone's wildlife as you come close and removes it as you
  walk away, so the HTML drops from ~12 MB to a few hundred KB.
"""
import base64
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "demo/models")
REBUILD = os.environ.get("REBUILD_MODELS") == "1"

NEW_LOADER = r"""
const MON_PEND = {};
const ZONE_MOBS = {};
const RADIO_CARGA = 330, RADIO_DESCARGA = 460;

async function cargarModelo(id){
  if(MON_GLTF[id]) return MON_GLTF[id];
  if(!MON_PEND[id]){
    MON_PEND[id] = new GLTFLoader().loadAsync(MON_SRC[id]).then(g=>{
      // the pack ships colours in very dark linear values: they are brightened once
      g.scene.traverse(o=>{
        if(o.isMesh && o.material && o.material.color){
          o.material.color.convertLinearToSRGB();
          if(o.material.emissive) o.material.emissive.convertLinearToSRGB();
          o.material.needsUpdate = true;
        }
      });
      MON_GLTF[id] = g;
      return g;
    }).catch(e=>{ console.warn('criatura', id, 'no carga', e); return null; });
  }
  return MON_PEND[id];
}

function planZona(z){
  const defs = [];
  z.species.forEach((id,i)=>{
    const boss = id === z.boss;
    const a = i*2.1 + z.id*0.7 + 0.4;
    const rr = z.r*(boss ? .18 : (.34 + (i%3)*.2));
    defs.push({zone:z, id, boss,
      x: z.cx + Math.cos(a)*rr,
      z: z.cz + Math.sin(a)*rr,
      h: boss ? 4.6 : 2.1 + (i%3)*0.45});
  });
  return defs;
}

function crearMob(d){
  const src = MON_GLTF[d.id];
  if(!src) return;
  const root = skeletonClone(src.scene);
  root.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(root);
  const talla0 = bb.max.y - bb.min.y;
  root.scale.setScalar((isFinite(talla0) && talla0 > .01) ? d.h / talla0 : 1);
  root.position.set(d.x, h(d.x,d.z), d.z);
  root.traverse(o=>{
    if(o.isMesh){
      o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false;
      if(o.material){ o.material.side = THREE.FrontSide; o.material.metalness = 0; }
    }
  });
  scene.add(root);

  const mixer = new THREE.AnimationMixer(root);
  const acts = {
    Idle: mixer.clipAction(clipBy(src.animations,'Idle') || src.animations[0]),
    Walk: mixer.clipAction(clipBy(src.animations,'Walk') || src.animations[0]),
    Attack: mixer.clipAction(clipBy(src.animations,'Bite_Front') || src.animations[0]),
    Death: mixer.clipAction(clipBy(src.animations,'Death') || src.animations[0]),
    Hit: mixer.clipAction(clipBy(src.animations,'HitRecieve') || src.animations[0]),
  };
  acts.Idle.play();

  let ring = null, el = null;
  if(d.boss){
    ring = new THREE.Mesh(ringGeo, new THREE.MeshStandardMaterial({
      color: RINGCOL[d.zone.id], emissive: RINGCOL[d.zone.id], emissiveIntensity: .6, roughness: .5 }));
    ring.scale.setScalar(1.6); ring.rotation.x = Math.PI/2;
    ring.position.set(d.x, h(d.x,d.z)+.07, d.z);
    scene.add(ring);
    el = document.createElement('div');
    el.className = 'tag'; el.textContent = MON_NAME[d.id].toUpperCase();
    el.style.color = '#ffd7b0';
    document.body.appendChild(el);
  }

  const mob = {
    g:root, ring, mixer, acts, el, boss:!!d.boss, zone:d.zone,
    name: MON_NAME[d.id], dom:d.zone.id, beaten:false,
    talla:d.h, pos:new THREE.Vector3(d.x,0,d.z), home:{x:d.x,z:d.z},
    wanderT: 1 + Math.random()*3, target:null,
    curAct:'Idle', aggro:false, cool:0, dead:false,
    die(){
      if(this.dead) return;
      this.dead = true; this.aggro = false;
      const a = this.acts.Death;
      if(this.acts.Idle) this.acts.Idle.stop();
      if(this.acts.Walk) this.acts.Walk.stop();
      if(a){ a.reset(); a.setLoop(THREE.LoopOnce,1); a.clampWhenFinished = true; a.play(); }
      const self = this;
      setTimeout(()=>{
        self.g.visible = false;
        if(self.ring) self.ring.visible = false;
        if(self.el) self.el.style.display = 'none';
      }, 1400);
      setTimeout(()=>{
        self.dead = false; self.g.visible = true;
        if(self.ring) self.ring.visible = true;
        if(self.el) self.el.style.display = 'block';
        if(self.acts.Idle) self.acts.Idle.reset().play();
        self.curAct = 'Idle'; self.cool = 8;
      }, 180000);
    }
  };
  (ZONE_MOBS[d.zone.id] = ZONE_MOBS[d.zone.id] || []).push(mob);
  mobs.push(mob);
}

async function cargarZona(z){
  if(z.estado === 'cargando' || z.estado === 'lista') return;
  z.estado = 'cargando';
  await Promise.all(z.species.map(cargarModelo));
  if(z.estado !== 'cargando') return;
  planZona(z).forEach(crearMob);
  z.estado = 'lista';
}

function descargarZona(z){
  (ZONE_MOBS[z.id] || []).forEach(m=>{
    scene.remove(m.g);
    if(m.ring){ scene.remove(m.ring); m.ring.material.dispose(); }
    if(m.el) m.el.remove();
    const i = mobs.indexOf(m);
    if(i >= 0) mobs.splice(i,1);
    if(near && near.m === m) near = null;
  });
  ZONE_MOBS[z.id] = [];
  z.estado = 'fuera';
}

// loads the fauna of the zone you are in and unloads the rest
function gestionarZonas(){
  ZONES.forEach(z=>{
    const d = Math.hypot(z.cx - me.pos.x, z.cz - me.pos.z);
    if(d < RADIO_CARGA && (!z.estado || z.estado === 'fuera')) cargarZona(z);
    else if(d > RADIO_DESCARGA && z.estado === 'lista' && !G.inDuel) descargarZona(z);
  });
}
"""


def escribir(nombre, raw):
    """Writes a model unless it is already on disk (see the module docstring:
    the files are compressed artifacts and a rebuild must not undo that)."""
    ruta = os.path.join(MODELS, nombre)
    if not REBUILD and os.path.exists(ruta):
        return False
    with open(ruta, "wb") as fh:
        fh.write(raw)
    return True


def apply(html: str) -> str:
    os.makedirs(MODELS, exist_ok=True)
    out = html
    escritos, saltados = 0, 0

    # 1) player model to a file
    m = re.search(r'const DATA = "data:model/gltf-binary;base64,([A-Za-z0-9+/=]+)";', out)
    if m:
        raw = base64.b64decode(m.group(1))
        if escribir("player.glb", raw):
            escritos += 1
        else:
            saltados += 1
        out = out[:m.start()] + "const DATA = 'models/player.glb';" + out[m.end():]

    # 2) monsters to a file
    def repl(mo):
        nonlocal escritos, saltados
        mid, b64 = mo.group(1), mo.group(2)
        if escribir(f"{mid}.glb", base64.b64decode(b64)):
            escritos += 1
        else:
            saltados += 1
        return "'%s':'models/%s.glb'" % (mid, mid)

    out, n = re.subn(r"'([A-Za-z0-9]{8,12})':'data:model/gltf-binary;base64,([A-Za-z0-9+/=]+)'", repl, out)
    print(f"  models on disk: {escritos} written, {saltados} kept"
          f" (REBUILD_MODELS=1 to re-extract the raw payloads)")

    # 3) per-zone plan + on-demand loading
    i = out.index("function planMonstruos(){")
    j = out.index("async function cargarMonstruos(){")
    k = out.index("// ================= inns =================")
    out = out[:i] + out[j:j] + out[k:]        # removes planMonstruos and cargarMonstruos
    out = out[:i] + NEW_LOADER + "\n" + out[i:]

    # 4) the loop queries the zones
    out = out.replace("""function frame(){
  const dt = Math.min(clock.getDelta(), .05);""",
                      """function frame(){
  const dt = Math.min(clock.getDelta(), .05);
  if(!SHOT) gestionarZonas();""", 1)

    # 5) the global loader is no longer called
    out = out.replace("frame();\ncargarMonstruos();", "frame();\ngestionarZonas();", 1)

    return out

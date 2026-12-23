#!/usr/bin/env python3
"""Reconstruye la arena: 5 zonas con bioma propio y su grupo de criaturas.

Toma demo/ccarf-arena-demo.html, sustituye el bloque de monstruos, colorea el
terreno por bioma, siembra vegetación distinta en cada zona y reparte las
criaturas del catálogo Ultimate Monsters (una familia por zona).

Uso: mise exec python@3.14.6 -- python tools/build_arena.py
"""
import base64
import json
import os
import re
import shutil

import vendor_three

import pwa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "demo/ccarf-arena-demo.html")
UM_SRC = os.path.join(ROOT, "assets/quaternius/um")
UM = os.path.join(ROOT, "assets/quaternius/um_opt")

NAME_OF = json.load(open(os.path.join(UM_SRC, "names.json")))

# --- split: every zone is a closed family of creatures ----------------------
ZONES = [
    dict(id=1, dom="AGENTES", biome="pradera", cx=0, cz=300, r=165,
         ground=("#7d9c55", "#95ae65"), accent="#7fa85c",
         species=["x59pqJscry",   # Glub
                  "Z9lddNpM1M",   # Glub Evolved
                  "37wofOCOzG",   # Frog
                  "zjr7CmWGER",   # Hywirl
                  "42djT5zJnx"],  # Armabee
         boss="Z9lddNpM1M"),
    dict(id=2, dom="HERRAMIENTAS", biome="desierto", cx=285, cz=93, r=165,
         ground=("#e2cb92", "#cdb077"), accent="#d8b878",
         species=["IGn9lhdama",   # Cactoro
                  "t91lDHaqRW",   # Tribal
                  "71gomWolax",   # Goleling
                  "TX8r9WBXpe",   # Ghost Skull
                  "RRliSQBP7r",   # Alien
                  "Iip30bDHmu"],  # Ghost
         boss="TX8r9WBXpe"),
    dict(id=3, dom="CONFIGURACIÓN", biome="nieve", cx=-285, cz=93, r=165,
         ground=("#edf3f8", "#d7e3ee"), accent="#cfe0ef",
         species=["AQ8zbFoDln",   # Alpaking
                  "UdJudob66v",   # Alpaking Evolved
                  "ceRHrn8HHE",   # Yeti
                  "iHEuXiH6Aj",   # Goleling Evolved
                  "S7jYW6Amye"],  # Blue Demon
         boss="ceRHrn8HHE"),
    dict(id=4, dom="PROMPTING", biome="bosque", cx=177, cz=-243, r=165,
         ground=("#4d6a44", "#5f7b4d"), accent="#4f7a52",
         species=["grnFTziU8u",   # Mushroom King
                  "GcttdvsqsQ",   # Armabee Evolved
                  "j4rVPvxyLg",   # Monkroose
                  "54QyRcsogk",   # Squidle
                  "ypEYhCImAB",   # Fish
                  "LnfIziKv4o"],  # Demon
         boss="grnFTziU8u"),
    dict(id=5, dom="CONTEXTO", biome="sabana", cx=-177, cz=-243, r=165,
         ground=("#c8b273", "#ad9457"), accent="#c2a961",
         species=["5vO2YJsPEf",   # Orc
                  "wuerCFCWNR",   # Dino
                  "3rUm1cN3yp",   # Dragon
                  "LlwD0QNUPj",   # Dragon Evolved
                  "xGYmeDpfTu",   # Ninja
                  "Mo2ky6vkf8"],  # Demon
         boss="LlwD0QNUPj"),
]


def data_uri(model_id):
    raw = open(os.path.join(UM, f"{model_id}.glb"), "rb").read()
    return "data:model/gltf-binary;base64," + base64.b64encode(raw).decode()


INN_SPOTS = [[0,182],[170,56],[-170,56],[106,-146],[-176,-222],[0,120]]


def js_zone_block():
    zs = []
    for z in ZONES:
        zs.append(
            "{id:%d,dom:'%s',biome:'%s',cx:%d,cz:%d,r:%d,"
            "ground:['%s','%s'],accent:'%s',boss:'%s',species:[%s]}"
            % (z["id"], z["dom"], z["biome"], z["cx"], z["cz"], z["r"],
               z["ground"][0], z["ground"][1], z["accent"], z["boss"],
               ",".join("'%s'" % s for s in z["species"]))
        )
    spots = ",".join("[%d,%d]" % (x, z) for x, z in INN_SPOTS)
    return ("const ZONES = [\n  " + ",\n  ".join(zs) + "\n];\n"
            "const INN_SPOTS = [" + spots + "];\n"
            "function cercaPosada(x, z){ return INN_SPOTS.some(s=>Math.hypot(s[0]-x, s[1]-z) < 16); }\n")


def js_model_block():
    ids = sorted({s for z in ZONES for s in z["species"]})
    lines = []
    for i in ids:
        lines.append("  '%s':'%s'" % (i, data_uri(i)))
    names = ",".join("'%s':'%s'" % (i, NAME_OF[i]) for i in ids)
    return ("const MON_SRC = {\n" + ",\n".join(lines) + "\n};\n"
            "const MON_NAME = {%s};\n" % names)


def main():
    src = open(HTML + ".bak", encoding="utf-8").read()
    out = src

    # 1) MOB_DEF -> generated from the zones
    old_def = re.search(r"const MOB_DEF = \[.*?\];\n", out, re.S).group(0)
    out = out.replace(old_def, "const MOB_DEF = [];\n")
    anchor = "const SIZE = 600, SEG = 130;\n"
    assert anchor in out
    out = out.replace(anchor, "const SIZE = 2000, SEG = 240;\n" + js_zone_block(), 1)

    # 2) MON_SRC (5 models) -> full catalogue of the zones
    old_src = re.search(r"const MON_SRC = \{.*?\};\n", out, re.S).group(0)
    out = out.replace(old_src, js_model_block())

    # 3) resto de sustituciones
    def swap(old, new, count=1):
        nonlocal out
        assert old in out, "no encontrado: " + old[:70]
        out = out.replace(old, new, count)

    # per-biome colours on the terrain
    swap(
        """const cSand = new THREE.Color('#ded0a8'), cDry = new THREE.Color('#c8b586'), cMoss = new THREE.Color('#8f9c72');""",
        """const cSand = new THREE.Color('#ded0a8'), cDry = new THREE.Color('#c8b586'), cMoss = new THREE.Color('#8f9c72');
const ZONE_COL = ZONES.map(z=>[new THREE.Color(z.ground[0]), new THREE.Color(z.ground[1])]);
// weight of each zone at a point (1 inside, 0 fully outside)
function zoneWeight(z, x, zz){
  const d = Math.hypot(x-z.cx, zz-z.cz);
  const inner = z.r*.55, outer = z.r*1.12;
  if(d <= inner) return 1;
  if(d >= outer) return 0;
  const t = (d-inner)/(outer-inner);
  return 1 - t*t*(3-2*t);
}
function zoneAt(x, zz){
  let best = null, bw = 0;
  ZONES.forEach((z,i)=>{
    const w = zoneWeight(z, x, zz);
    if(w > bw){ bw = w; best = z; }
  });
  return bw > .25 ? best : null;
}""",
    )

    swap(
        """  const t = THREE.MathUtils.clamp((y+7)/13,0,1);
  const patch = .5+.5*Math.sin(x*.045)*Math.cos(z*.038);
  const c = cSand.clone().lerp(cMoss, THREE.MathUtils.clamp(t*.6+patch*.55,0,1));
  c.lerp(cDry, (.5+.5*Math.sin(x*.9+z*.7))*.18);""",
        """  const t = THREE.MathUtils.clamp((y+7)/13,0,1);
  const patch = .5+.5*Math.sin(x*.045)*Math.cos(z*.038);
  const c = cSand.clone().lerp(cMoss, THREE.MathUtils.clamp(t*.6+patch*.55,0,1));
  c.lerp(cDry, (.5+.5*Math.sin(x*.9+z*.7))*.18);
  // biome: the ground rules inside each zone
  ZONES.forEach((zn,zi)=>{
    const w = zoneWeight(zn, x, z);
    if(w <= 0) return;
    const grain = .5+.5*Math.sin(x*.31+zi)*Math.cos(z*.27);
    const zc = ZONE_COL[zi][0].clone().lerp(ZONE_COL[zi][1], grain*.75);
    c.lerp(zc, Math.min(1, w*1.15));
  });""",
    )

    # 4) vegetation: every biome keeps its own flora, no stray trees
    old_props = re.search(
        r"const trunkG = new THREE\.CylinderGeometry.*?scene\.add\(rocks\);\n", out, re.S
    ).group(0)
    new_props = """const trunkG = new THREE.CylinderGeometry(.22,.34,2.4,6);
const leafG  = new THREE.ConeGeometry(2.1,4.4,7);
const m4 = new THREE.Matrix4();
const rnd3 = ()=> r01();

function inst(geo, color, n, cast=true){
  const m = new THREE.InstancedMesh(geo, new THREE.MeshStandardMaterial({color, roughness:1, flatShading:true}), n);
  m.castShadow = cast; m.receiveShadow = true; scene.add(m); return m;
}

// ---------- flora per biome ----------
// prairie: clumps of tall grass
{
  const g = new THREE.ConeGeometry(.34, 1.5, 5);
  const mesh = inst(g, '#8fae62', 1900, false);
  let n=0, guard=0;
  while(n<1900 && guard++<120000){
    const x=(rnd3()-.5)*1900, z=(rnd3()-.5)*1900;
    const zn = zoneAt(x,z);
    if(!zn || zn.biome!=='pradera' || cercaPosada(x,z)) continue;
    m4.compose(new THREE.Vector3(x, h(x,z)+.5, z),
      new THREE.Quaternion().setFromEuler(new THREE.Euler(0, rnd3()*6.28, (rnd3()-.5)*.3)),
      new THREE.Vector3(1, .7+rnd3()*.9, 1));
    mesh.setMatrixAt(n++, m4);
  }
  mesh.count = n;
}
// desert: saguaro cacti
{
  const g = new THREE.CylinderGeometry(.34,.42,3.1,7);
  const mesh = inst(g, '#6f8f52', 700);
  const armG = new THREE.CylinderGeometry(.2,.22,1.2,6);
  const arms = inst(armG, '#6f8f52', 1400);
  let n=0, na=0, guard=0;
  while(n<700 && guard++<120000){
    const x=(rnd3()-.5)*1900, z=(rnd3()-.5)*1900;
    const zn = zoneAt(x,z);
    if(!zn || zn.biome!=='desierto' || cercaPosada(x,z)) continue;
    const y = h(x,z), s = .8+rnd3()*.7;
    m4.compose(new THREE.Vector3(x,y+1.55*s,z), new THREE.Quaternion(),
      new THREE.Vector3(s,s,s));
    mesh.setMatrixAt(n++, m4);
    for(let a=0;a<2;a++){
      const side = a? 1 : -1;
      m4.compose(new THREE.Vector3(x+side*.55*s, y+(1.9+a*.35)*s, z),
        new THREE.Quaternion().setFromEuler(new THREE.Euler(0,0,side*Math.PI/2.4)),
        new THREE.Vector3(s*.9,s,s*.9));
      arms.setMatrixAt(na++, m4);
    }
  }
  mesh.count = n; arms.count = na;
}
// snow: firs and snowfields
{
  const g = new THREE.ConeGeometry(1.9, 5.2, 7);
  const mesh = inst(g, '#dfe9f2', 950);
  const tG = new THREE.CylinderGeometry(.2,.3,1.6,6);
  const tr = inst(tG, '#5d5348', 950);
  let n=0, guard=0;
  while(n<950 && guard++<120000){
    const x=(rnd3()-.5)*1900, z=(rnd3()-.5)*1900;
    const zn = zoneAt(x,z);
    if(!zn || zn.biome!=='nieve' || cercaPosada(x,z)) continue;
    const y = h(x,z), s = .85+rnd3()*.6;
    m4.compose(new THREE.Vector3(x,y+2.9*s,z), new THREE.Quaternion(),
      new THREE.Vector3(s,s,s));
    mesh.setMatrixAt(n, m4);
    m4.compose(new THREE.Vector3(x,y+.8*s,z), new THREE.Quaternion(),
      new THREE.Vector3(s,s,s));
    tr.setMatrixAt(n, m4);
    n++;
  }
  mesh.count = n; tr.count = n;
}
// forest: dense grove + mushrooms
{
  const g = new THREE.ConeGeometry(2.1, 4.6, 7);
  const mesh = inst(g, '#3f5f3c', 620);
  const tG = new THREE.CylinderGeometry(.22,.34,2.6,6);
  const tr = inst(tG, '#5a4630', 620);
  let n=0, guard=0;
  while(n<620 && guard++<90000){
    const x=(rnd3()-.5)*1900, z=(rnd3()-.5)*1900;
    const zn = zoneAt(x,z);
    if(!zn || zn.biome!=='bosque' || cercaPosada(x,z)) continue;
    const y = h(x,z), s = .8+rnd3()*.8;
    m4.compose(new THREE.Vector3(x,y+3.2*s,z), new THREE.Quaternion(),
      new THREE.Vector3(s,s,s));
    mesh.setMatrixAt(n, m4);
    m4.compose(new THREE.Vector3(x,y+1.3*s,z), new THREE.Quaternion(),
      new THREE.Vector3(s,s,s));
    tr.setMatrixAt(n, m4);
    n++;
  }
  mesh.count = n; tr.count = n;
}
// savanna: flat-topped acacias
{
  const g = new THREE.CylinderGeometry(1.9, 2.1, .55, 8);
  const mesh = inst(g, '#8d9a4e', 620);
  const tG = new THREE.CylinderGeometry(.24,.4,3.2,6);
  const tr = inst(tG, '#6b5233', 620);
  let n=0, guard=0;
  while(n<620 && guard++<120000){
    const x=(rnd3()-.5)*1900, z=(rnd3()-.5)*1900;
    const zn = zoneAt(x,z);
    if(!zn || zn.biome!=='sabana' || cercaPosada(x,z)) continue;
    const y = h(x,z), s = .9+rnd3()*.7;
    m4.compose(new THREE.Vector3(x,y+3.5*s,z), new THREE.Quaternion(),
      new THREE.Vector3(2.2*s,1,.9*s));
    mesh.setMatrixAt(n, m4);
    m4.compose(new THREE.Vector3(x,y+1.7*s,z), new THREE.Quaternion(),
      new THREE.Vector3(s,s,s));
    tr.setMatrixAt(n, m4);
    n++;
  }
  mesh.count = n; tr.count = n;
}
// loose rocks all over the map
const rockG = new THREE.IcosahedronGeometry(1.1,0);
const rocks = inst(rockG, '#a8a190', 260);
for(let i=0;i<260;i++){
  const x=(rnd3()-.5)*1900, z=(rnd3()-.5)*1900;
  const zn = zoneAt(x,z);
  const tint = !zn ? '#a8a190' : (zn.biome==='nieve' ? '#cfd8e2' : zn.biome==='desierto' ? '#c8ab7c' : '#9d9a83');
  rocks.setColorAt(i, new THREE.Color(tint));
  m4.compose(new THREE.Vector3(x,h(x,z)+.4,z),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(r01()*3,r01()*6,r01()*3)),
    new THREE.Vector3(.7+r01(),.7+r01()*.9,.7+r01()));
  rocks.setMatrixAt(i,m4);
}
rocks.instanceColor.needsUpdate = true;
"""
    out = out.replace(old_props, new_props)

    # 4b) free movement for creatures that are not guardians
    swap(
        """  function setAct(m, name){
    if(m.curAct === name || !m.acts[name]) return;
    const prev = m.acts[m.curAct];
    if(prev) prev.fadeOut(.2);
    m.acts[name].reset().fadeIn(.2).play();
    m.curAct = name;
  }""",
        """  function setAct(m, name){
    if(m.curAct === name || !m.acts[name]) return;
    const prev = m.acts[m.curAct];
    if(prev) prev.fadeOut(.2);
    m.acts[name].reset().fadeIn(.2).play();
    m.curAct = name;
  }
  // zone creature roaming: they wander inside their biome
  function wanderMob(m, dt){
    m.wanderT -= dt;
    if(m.wanderT <= 0){
      m.wanderT = 2.5 + Math.random()*5;
      if(Math.random() < .3){ m.target = null; }
      else {
        const a = Math.random()*6.283, rr = Math.random()*m.zone.r*.82;
        m.target = {x: m.zone.cx + Math.cos(a)*rr, z: m.zone.cz + Math.sin(a)*rr};
      }
    }
    if(!m.target){ setAct(m, 'Idle'); return; }
    const dx = m.target.x - m.pos.x, dz = m.target.z - m.pos.z;
    const d = Math.hypot(dx, dz);
    if(d < .7){ m.target = null; setAct(m, 'Idle'); return; }
    const sp = .95 + (m.dom % 3)*.12;
    m.pos.x += dx/d*sp*dt; m.pos.z += dz/d*sp*dt;
    m.g.position.set(m.pos.x, h(m.pos.x, m.pos.z), m.pos.z);
    m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz), dt, 3.4);
    setAct(m, 'Walk');
  }""",
    )

    # 4c) loop: keep the guardians apart from the rest
    swap(
        """  mobs.forEach(m=>{
    m.mixer.update(dt);
    m.ring.rotation.z += dt*1.1;
    if(m.cool > 0) m.cool -= dt;

    const gx = m.g.position.x, gzp = m.g.position.z;
    const dx = me.pos.x - gx, dz = me.pos.z - gzp;
    const dist = Math.hypot(dx, dz);

    if(m.dead || G.inDuel || G.dead){ m.aggro = false; return; }""",
        """  mobs.forEach(m=>{
    m.mixer.update(dt);
    if(m.ring) m.ring.rotation.z += dt*1.1;
    if(m.cool > 0) m.cool -= dt;

    const gx = m.g.position.x, gzp = m.g.position.z;
    const dx = me.pos.x - gx, dz = me.pos.z - gzp;
    const dist = Math.hypot(dx, dz);

    if(m.dead || G.inDuel || G.dead){ m.aggro = false; return; }
    if(!m.boss){ wanderMob(m, dt); return; }""",
    )

    # 4c2) etiquetas de criatura: solo cerca
    swap(
        """  mobs.forEach(m=>{
    if(!m.el) return;
    if(m.dead){ m.el.style.display = 'none'; return; }
    const v = new THREE.Vector3(m.g.position.x, m.g.position.y + m.talla + 1.0, m.g.position.z).project(cam);
    m.el.style.left = ((v.x*.5+.5)*W)+'px';
    m.el.style.top  = ((-v.y*.5+.5)*H)+'px';
    m.el.style.display = (v.z > 1) ? 'none' : 'block';
  });""",
        """  mobs.forEach(m=>{
    if(!m.el) return;
    if(m.dead){ m.el.style.display = 'none'; return; }
    const md = Math.hypot(m.g.position.x - me.pos.x, m.g.position.z - me.pos.z);
    if(md > 42){ m.el.style.display = 'none'; return; }
    const v = new THREE.Vector3(m.g.position.x, m.g.position.y + m.talla + 1.0, m.g.position.z).project(cam);
    m.el.style.left = ((v.x*.5+.5)*W)+'px';
    m.el.style.top  = ((-v.y*.5+.5)*H)+'px';
    m.el.style.display = (v.z > 1) ? 'none' : 'block';
  });""",
    )

    # 4d) HUD: name of the zone under your feet
    swap(
        """const toast = document.getElementById('toast');""",
        """const toast = document.getElementById('toast');
const zoneEl = document.getElementById('zone');
let znHud = 0;""",
    )
    swap(
        """  // labels
  cam.updateMatrixWorld();""",
        """  // current zone in the HUD
  const znNow = zoneAt(me.pos.x, me.pos.z);
  const znId = znNow ? znNow.id : 0;
  if(znId !== znHud){
    znHud = znId;
    zoneEl.textContent = znNow
      ? 'D' + znNow.id + ' · ' + znNow.dom + ' · ' + znNow.biome.toUpperCase()
      : 'CAMINO · ENTRE ZONAS';
  }

  // labels
  cam.updateMatrixWorld();""",
    )

    # 4e) teleport for screenshots: ?at=x,z
    swap(
        """const me = spawn('tú', '#c86a52', 0, 6, true);""",
        """const AT = (QS.get('at')||'').split(',').map(Number);
const me = spawn('tú', '#c86a52',
                  (AT.length===2 && isFinite(AT[0])) ? AT[0] : POSADA_INICIAL.x + 4,
                  (AT.length===2 && isFinite(AT[1])) ? AT[1] : POSADA_INICIAL.z + 8, true);
ultimaPosada = POSADA_INICIAL;""",
    )

    # 4g) velocidad de mundo grande y cauce infranqueable
    swap("""      const sp = (sprint ? 6.2 : 3.1) * (backpedal ? 0.55 : 1);
      me.pos.addScaledVector(v, sp*dt);
      me.speed = sp;""",
         """      const sp = (sprint ? 7.6 : 3.8) * (backpedal ? 0.55 : 1);
      const px0 = me.pos.x, pz0 = me.pos.z;
      me.pos.addScaledVector(v, sp*dt);
      // the channel is deep: you cannot cross except by the bridge
      if(cauce(me.pos.x, me.pos.z) > 1.8 && !enPuente(me.pos.x, me.pos.z)){
        me.pos.x = px0; me.pos.z = pz0;
      }
      me.speed = sp;""",
    )

    # 5) the whole creatures block
    start = out.index("const MON_GLTF = {};")
    end = out.index("const players = [];")
    new_mobs = """const MON_GLTF = {};
const RINGCOL = {1:'#7fa85c',2:'#d8b878',3:'#cfe0ef',4:'#4f7a52',5:'#c2a961'};

// clip by suffix: the Quaternius packs name them "CharacterArmature|Walk"
function clipBy(animations, suffix){
  return animations.find(c=> c.name.toLowerCase().endsWith('|'+suffix.toLowerCase()))
      || animations.find(c=> c.name.toLowerCase().includes(suffix.toLowerCase()));
}

function planMonstruos(){
  const defs = [];
  ZONES.forEach(z=>{
    z.species.forEach((id,i)=>{
      const boss = id === z.boss;
      const a = i*2.1 + z.id*0.7 + 0.4;
      const rr = z.r*(boss ? .18 : (.34 + (i%3)*.2));
      defs.push({zone:z, id, boss,
        x: z.cx + Math.cos(a)*rr,
        z: z.cz + Math.sin(a)*rr,
        h: boss ? 4.6 : 2.1 + (i%3)*0.45,
        label: MON_NAME[id] + (boss ? ' · guardián de ' + z.biome : '')});
    });
  });
  return defs;
}

async function cargarMonstruos(){
  const defs = planMonstruos();
  const ids = [...new Set(defs.map(d=>d.id))];
  await Promise.all(ids.map(async id=>{
    try{
      const g = await new GLTFLoader().loadAsync(MON_SRC[id]);
      // the pack ships colours in very dark linear values: they are brightened only once
      g.scene.traverse(o=>{
        if(o.isMesh && o.material && o.material.color){
          o.material.color.convertLinearToSRGB();
          if(o.material.emissive) o.material.emissive.convertLinearToSRGB();
          o.material.needsUpdate = true;
        }
      });
      MON_GLTF[id] = g;
    }
    catch(e){ console.warn('criatura', id, 'no carga', e); }
  }));

  defs.forEach(d=>{
    const src = MON_GLTF[d.id];
    if(!src) return;
    const root = skeletonClone(src.scene);
    root.updateMatrixWorld(true);
    const bb = new THREE.Box3().setFromObject(root);
    const talla0 = bb.max.y - bb.min.y;
    const sc = (isFinite(talla0) && talla0 > .01) ? d.h / talla0 : 1;
    root.scale.setScalar(sc);
    root.position.set(d.x, h(d.x,d.z), d.z);
    root.traverse(o=>{
      if(o.isMesh){
        o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false;
        const m = o.material;
        if(m){ m.side = THREE.FrontSide; m.metalness = 0; }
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

    mobs.push({
      g:root, ring, mixer, acts, el, boss:!!d.boss, zone:d.zone,
      name: MON_NAME[d.id], dom:d.zone.id, beaten:false,
      talla:d.h, pos:new THREE.Vector3(d.x,0,d.z), home:{x:d.x,z:d.z},
      wanderT: 1 + Math.random()*3, target:null,
      curAct:'Idle', aggro:false, cool:0, dead:false, face:Math.random()*6.28,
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
    });
  });
  if(QS.get('kill') === '1'){
    const target = mobs.find(m=>m.boss);
    if(target) target.die();
  }
}

"""
    out = out[:start] + new_mobs + out[end:]

    import inns_patch, item_bank_patch, lazy_models, plaza_patch, river_patch, chargen_patch, lazy_world, log_patch, fantasy_patch, adventurers_patch, no_bots, save_patch, recovery_patch, collide_patch, river_ground_patch, mobs_territory_patch, world_rules_patch, zones_geo_patch, presence_patch, pvp_patch, minimap_patch, health_patch, castle_patch, control_patch, mobs_double_patch, selection_patch, hud_patch, duel_patch, confirm_patch, pvp_exit_patch, contact_patch, aggro_patch, review_patch, loading_patch, action_bar_patch, discovery_patch, gl_patch, death_patch, touch_patch, first_minute_patch, milestones_patch, language_patch, startup_fallback_patch, errors_patch, stats_data_patch, stats_patch, weight_patch, progress_patch, misses_patch, combat_tuning_patch, pwa_patch, daily_patch
    # 0) POOL -> generated from the single content source (content/item-bank.json)
    import item_bank_patch
    out = item_bank_patch.apply(out)

    out = inns_patch.post_patch(inns_patch.apply(out))
    out = lazy_models.apply(out)
    out = plaza_patch.apply(out)
    out = river_patch.apply(out)
    out = chargen_patch.apply(out)
    out = lazy_world.apply(out)
    out = log_patch.apply(out)
    out = fantasy_patch.apply(out)
    out = adventurers_patch.apply(out)
    out = no_bots.apply(out)
    out = save_patch.apply(out)
    out = recovery_patch.apply(out)    # reads save_patch's card and boot
    out = collide_patch.apply(out)
    out = river_ground_patch.apply(out)
    out = mobs_territory_patch.apply(out)
    out = world_rules_patch.apply(out)
    out = zones_geo_patch.apply(out)
    out = presence_patch.apply(out)
    out = pvp_patch.apply(out)
    out = minimap_patch.apply(out)
    out = health_patch.apply(out)
    out = castle_patch.apply(out)
    out = control_patch.apply(out)
    out = mobs_double_patch.apply(out)
    out = selection_patch.apply(out)
    out = hud_patch.apply(out)
    out = duel_patch.apply(out)
    out = confirm_patch.apply(out)
    out = pvp_exit_patch.apply(out)
    out = contact_patch.apply(out)
    out = aggro_patch.apply(out)
    out = review_patch.apply(out)
    out = action_bar_patch.apply(out)
    out = discovery_patch.apply(out)     # needs action_bar's 1/2 keys and hud's markup
    out = progress_patch.apply(out)
    out = gl_patch.apply(out)
    out = death_patch.apply(out)
    out = milestones_patch.apply(out)
    # P1#24: after the milestones (same JS anchor) and before language_patch, so
    # the new static sentences are in the DOM when the translator installs
    out = first_minute_patch.apply(out)
    out = touch_patch.apply(out)
    # P1#36: the daily challenge. After the action bar (its slot and its
    # `pestanaKeys` anchor) and after touch (so the 44 px rules win), before
    # language_patch so the modal's static copy is there when the translator
    # installs.
    out = daily_patch.apply(out)
    out = language_patch.apply(out)
    out = combat_tuning_patch.apply(out)
    out = pwa_patch.apply(out)
    out = loading_patch.apply(out)
    out = startup_fallback_patch.apply(out)
    out = errors_patch.apply(out)
    out = stats_data_patch.apply(out)
    out = stats_patch.apply(out)
    out = misses_patch.apply(out)
    # last: it retargets the loader and the zone management of everything above
    out = weight_patch.apply(out)

    # build stamp: the page itself says which version the site is serving
    import datetime
    sello = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = out.replace('<meta charset="utf-8">',
                      '<meta charset="utf-8">\n<!-- build %s -->' % sello, 1)

    # the demo root serves the same import map as site/: vendor first, then HTML
    vendor_files = vendor_three.publish(os.path.join(ROOT, "demo/vendor/three"))
    # [P1#33] the demo root is served by tools/probe.py, so it carries the same
    # manifest and icons as site/: an installable page in dev too, and no 404
    pwa_files = pwa.publish(os.path.join(ROOT, "demo"))
    print("pwa -> demo (%d files)" % pwa_files)
    print("vendor three -> demo/vendor/three (%d files)" % vendor_files)

    open(os.path.join(ROOT, "demo/_build_check.txt"), "w").write("ok")
    if not os.path.exists(HTML + ".bak"):
        shutil.copy(HTML, HTML + ".bak")
    open(HTML, "w", encoding="utf-8").write(out)
    print("escrito", HTML, len(out)//1024, "KB")


if __name__ == "__main__":
    main()

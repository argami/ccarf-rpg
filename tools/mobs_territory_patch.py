
# ---------------- creature territories ----------------
# Every creature (except the boss) has a circle marked on the ground and walks
# inside it, like the old bots with their orbit. If it chases and leaves the
# circle, it stops chasing and goes back.

ANILLO = r"""// territorio de una criatura: círculo doble dibujado sobre el terreno
function anilloTerritorio(m){
  const g = new THREE.Group();
  [1, .962].forEach((f, k)=>{
    const N = 80, pts = [];
    for(let i=0;i<=N;i++){
      const a = i/N*Math.PI*2;
      const x = m.terr.x + Math.cos(a)*m.terr.r*f;
      const z = m.terr.z + Math.sin(a)*m.terr.r*f;
      pts.push(new THREE.Vector3(x, h(x,z) + .38 + k*.02, z));
    }
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    const l = new THREE.Line(geo, new THREE.LineBasicMaterial({
      color: '#ffe9b0', transparent:true, opacity: k ? .5 : .2, depthWrite:false }));
    l.renderOrder = 2;
    g.add(l);
  });
  scene.add(g);
  return g;
}

function planZona(z){"""

REPL = [
    ("function planZona(z){", ANILLO),
    ("    const a = i*2.1 + z.id*0.7 + 0.4;", "    const a = i*2.6 + z.id*0.7 + 0.4;   // sin dos criaturas en el mismo punto"),
    # the territory lives in the creature
    ("talla:d.h, pos:new THREE.Vector3(d.x,0,d.z), home:{x:d.x,z:d.z},",
     "talla:d.h, pos:new THREE.Vector3(d.x,0,d.z), home:{x:d.x,z:d.z},\n"
     "    terr:{x:d.x, z:d.z, r: 13 + (d.zone.id % 3)*3},"),
    ("  (ZONE_MOBS[d.zone.id] = ZONE_MOBS[d.zone.id] || []).push(mob);\n  mobs.push(mob);",
     "  if(!mob.boss) mob.terrLine = anilloTerritorio(mob);\n"
     "  (ZONE_MOBS[d.zone.id] = ZONE_MOBS[d.zone.id] || []).push(mob);\n  mobs.push(mob);"),
    ("    if(m.ring){ scene.remove(m.ring); m.ring.material.dispose(); }",
     "    if(m.ring){ scene.remove(m.ring); m.ring.material.dispose(); }\n"
     "    if(m.terrLine){ scene.remove(m.terrLine);\n"
     "      m.terrLine.traverse(o=>{ if(o.geometry) o.geometry.dispose(); if(o.material) o.material.dispose(); }); }"),
    # wandering inside the territory, not across the whole zone
    ("        const a = Math.random()*6.283, rr = Math.random()*m.zone.r*.82;\n"
     "        m.target = {x: m.zone.cx + Math.cos(a)*rr, z: m.zone.cz + Math.sin(a)*rr};",
     "        const a = Math.random()*6.283, rr = Math.sqrt(Math.random())*m.terr.r*.76;\n"
     "        m.target = {x: m.terr.x + Math.cos(a)*rr, z: m.terr.z + Math.sin(a)*rr};"),
    ("    m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz), dt, 3.4);\n    setAct(m, 'Walk');",
     "    m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz), dt, 3.4);\n"
     "    // si el paseo lo ha sacado del círculo, vuelve a casa\n"
     "    const ox = m.pos.x - m.terr.x, oz = m.pos.z - m.terr.z;\n"
     "    if(Math.hypot(ox, oz) > m.terr.r) m.target = {x: m.terr.x, z: m.terr.z};\n"
     "    setAct(m, 'Walk');"),
    # it does not chase outside its territory
    ("    if(m.aggro){\n      if(dist > ALCANCE){",
     "    if(m.aggro){\n"
     "      const lejos = Math.hypot(m.pos.x - m.terr.x, m.pos.z - m.terr.z) > m.terr.r;\n"
     "      if(lejos){ m.aggro = false; m.cool = 6; m.target = null; }\n"
     "      else if(dist > ALCANCE){"),
]

def apply(out):
    for old, new in REPL:
        n = out.count(old)
        if n != 1:
            raise ValueError("ancla ambigua (%d): %r" % (n, old[:60]))
        out = out.replace(old, new)
    return out

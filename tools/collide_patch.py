
# ---------------- world collisions ----------------
# Nothing in the scenery can be walked through: trees, cacti, rocks, the castle
# and the inns. The river already had its rule (you only cross it by the bridge).
COLS_HTML = r"""// ---------------- colisiones ----------------
// círculos (árboles, rocas, castillo) y cajas orientadas (posadas)
const COLS = [], COLS_BOX = [], COLS_GRID = new Map();
const CGRID = 18, PR_R = 0.42;              // lado de celda y radio del cuerpo
function cKey(i,j){ return i + ',' + j; }
function addCol(x, z, r){
  const c = {x, z, r}; COLS.push(c);
  const i0 = Math.floor((x-r)/CGRID), i1 = Math.floor((x+r)/CGRID);
  const j0 = Math.floor((z-r)/CGRID), j1 = Math.floor((z+r)/CGRID);
  for(let i=i0;i<=i1;i++) for(let j=j0;j<=j1;j++){
    const k = cKey(i,j);
    let l = COLS_GRID.get(k); if(!l) COLS_GRID.set(k, l = []);
    l.push(c);
  }
}
function addBox(x, z, ang, hw, hd){
  COLS_BOX.push({x, z, c:Math.cos(ang), s:Math.sin(ang), hw, hd});
}
function colisiona(x, z){
  const i = Math.floor(x/CGRID), j = Math.floor(z/CGRID);
  for(let a=i-1;a<=i+1;a++) for(let b=j-1;b<=j+1;b++){
    const l = COLS_GRID.get(cKey(a,b)); if(!l) continue;
    for(let k=0;k<l.length;k++){
      const c = l[k], dx = x-c.x, dz = z-c.z, rr = c.r + PR_R;
      if(dx*dx + dz*dz < rr*rr) return true;
    }
  }
  for(let k=0;k<COLS_BOX.length;k++){
    const o = COLS_BOX[k], dx = x-o.x, dz = z-o.z;
    const lx =  dx*o.c + dz*o.s;            // a espacio de la posada
    const lz = -dx*o.s + dz*o.c;
    if(Math.abs(lx) < o.hw + PR_R && Math.abs(lz) < o.hd + PR_R) return true;
  }
  return false;
}
// el decorado bajo (hierba, setas) se pisa; lo demás bloquea
function registrarInstancias(){
  const mat = new THREE.Matrix4(), v = new THREE.Vector3(),
        q = new THREE.Quaternion(), sc = new THREE.Vector3();
  scene.traverse(o=>{
    if(!o.isInstancedMesh) return;
    const g = o.geometry;
    if(!g.boundingBox) g.computeBoundingBox();
    const bb = g.boundingBox;
    if(bb.max.y - bb.min.y < 2) return;
    const hw = (bb.max.x - bb.min.x)/2, hd = (bb.max.z - bb.min.z)/2;
    for(let i=0;i<o.count;i++){
      o.getMatrixAt(i, mat); mat.decompose(v, q, sc);
      const r = Math.min(1.1, Math.max(.4, Math.max(hw,hd) * Math.max(sc.x, sc.z)));
      addCol(v.x, v.z, r);
    }
  });
}
"""

INY_MOD = ("function construirMundo(){", COLS_HTML + "\nfunction construirMundo(){")
INY_TRAVES = ("// criaturas: guardianes de dominio (se instancian tras cargar el modelo)\n\n}",
              "// criaturas: guardianes de dominio (se instancian tras cargar el modelo)\n"
              "registrarInstancias();\n}")
INY_POSADAS = ("    g.rotation.y = Math.atan2(-p.x, -p.z);\n    scene.add(g);",
               "    g.rotation.y = Math.atan2(-p.x, -p.z);\n"
               "    addBox(p.x, p.z, g.rotation.y, 2.9, 2.3);   // la casa no se atraviesa\n"
               "    scene.add(g);")
INY_CASTILLO = ("  const y0 = h(CASTILLO.x, CASTILLO.z) + .1;",
                "  addCol(CASTILLO.x, CASTILLO.z, 18.7);       // la muralla no se atraviesa\n"
                "  const y0 = h(CASTILLO.x, CASTILLO.z) + .1;")
MOV_OLD = """      const px0 = me.pos.x, pz0 = me.pos.z;
      me.pos.addScaledVector(v, sp*dt);
      // el cauce es profundo: no se cruza salvo por el puente
      if(cauce(me.pos.x, me.pos.z) > 1.8 && !enPuente(me.pos.x, me.pos.z)){
        me.pos.x = px0; me.pos.z = pz0;
      }"""
MOV_NEW = """      const px0 = me.pos.x, pz0 = me.pos.z;
      // el decorado es sólido; el río se puede vadear
      const muro = (x,z)=> colisiona(x,z);
      const nx = px0 + v.x*sp*dt, nz = pz0 + v.z*sp*dt;
      if(muro(px0,pz0)){ me.pos.x = nx; me.pos.z = nz; }   // si ya estaba dentro, que pueda salir
      else if(!muro(nx,nz)){ me.pos.x = nx; me.pos.z = nz; }
      else if(!muro(nx,pz0)){ me.pos.x = nx; }             // deslizar a lo largo de la pared
      else if(!muro(px0,nz)){ me.pos.z = nz; }"""

DBG_OLD = "window.__dbg = { me, cam, scene, mobs: (typeof mobs!=='undefined'?mobs:[]), bots };"
DBG_NEW = ("window.__dbg = { me, cam, scene, mobs: (typeof mobs!=='undefined'?mobs:[]), bots,\n"
           "  cols: COLS, boxes: COLS_BOX, colisiona, cauce, enPuente, h, distRio,\n"
           "  get camYaw(){ return camYaw; }, set camYaw(v){ camYaw = v; } };")

def apply(out):
    for old, new in (INY_MOD, INY_TRAVES, INY_POSADAS, INY_CASTILLO, (MOV_OLD, MOV_NEW), (DBG_OLD, DBG_NEW)):
        if out.count(old) != 1:
            raise ValueError("ancla ambigua: %r (%d)" % (old[:48], out.count(old)))
        out = out.replace(old, new)
    return out

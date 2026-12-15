#!/usr/bin/env python3
"""World rules: territories in cells, refuge cities, border mountains,
aggro by distance, death with respawn, fleeing and random encounters.

The polygons come from tools/make_map.py (demo/map.json) and are baked in here as
fixed data: the layout is not recomputed on every load.
"""
TERRITORIOS = r'''{"1":[["x59pqJscry","Glub",0,0.0,300.0,[[52.7,352.1],[-52.4,353.0],[-52.4,259.1],[52.7,262.7]]],["Z9lddNpM1M","Glub Evolved",1,-104.9,300.0,[[-112.0,412.9],[-112.4,412.4],[-119.5,404.8],[-126.1,396.8],[-132.2,388.3],[-137.7,379.5],[-142.6,370.3],[-146.9,360.8],[-150.6,351.1],[-153.6,341.2],[-155.9,331.0],[-157.6,320.8],[-158.7,310.4],[-159.0,300.0],[-158.7,289.6],[-157.6,279.2],[-155.9,269.0],[-153.6,258.8],[-150.6,248.9],[-146.9,239.2],[-142.6,229.7],[-137.7,220.5],[-132.2,211.7],[-126.1,203.2],[-119.5,195.2],[-112.4,187.6],[-107.6,183.1],[-52.4,259.1],[-52.4,353.0]]],["37wofOCOzG","Frog",0,2.7,221.9,[[-107.6,183.1],[-104.8,180.5],[-96.8,173.9],[-88.3,167.8],[-79.5,162.3],[-70.3,157.4],[-60.8,153.1],[-51.1,149.4],[-41.2,146.4],[-31.0,144.1],[-20.8,142.4],[-10.4,141.3],[-0.0,141.0],[10.4,141.3],[20.8,142.4],[31.0,144.1],[41.2,146.4],[51.1,149.4],[60.8,153.1],[70.3,157.4],[79.5,162.3],[88.3,167.8],[96.8,173.9],[104.8,180.5],[110.9,186.2],[52.7,262.7],[-52.4,259.1]]],["zjr7CmWGER","Hywirl",0,0.9,405.1,[[112.9,412.0],[112.4,412.4],[104.8,419.5],[96.8,426.1],[88.3,432.2],[79.5,437.7],[70.3,442.6],[60.8,446.9],[51.1,450.6],[41.2,453.6],[31.0,455.9],[20.8,457.6],[10.4,458.7],[0.0,459.0],[-10.4,458.7],[-20.8,457.6],[-31.0,455.9],[-41.2,453.6],[-51.1,450.6],[-60.8,446.9],[-70.3,442.6],[-79.5,437.7],[-88.3,432.2],[-96.8,426.1],[-104.8,419.5],[-112.0,412.9],[-52.4,353.0],[52.7,352.1]]],["42djT5zJnx","Armabee",0,105.3,300.0,[[159.0,300.0],[158.7,310.4],[157.6,320.8],[155.9,331.0],[153.6,341.2],[150.6,351.1],[146.9,360.8],[142.6,370.3],[137.7,379.5],[132.2,388.3],[126.1,396.8],[119.5,404.8],[112.9,412.0],[52.7,352.1],[52.7,262.7],[110.9,186.2],[112.4,187.6],[119.5,195.2],[126.1,203.2],[132.2,211.7],[137.7,220.5],[142.6,229.7],[146.9,239.2],[150.6,248.9],[153.6,258.8],[155.9,269.0],[157.6,279.2],[158.7,289.6]]]],"2":[["IGn9lhdama","Cactoro",0,285.2,93.3,[[333.2,140.5],[254.7,153.2],[218.7,83.0],[273.9,26.9],[344.7,62.0]]],["t91lDHaqRW","Tribal",0,188.2,143.0,[[213.6,235.0],[205.5,230.7],[196.7,225.2],[188.2,219.1],[180.2,212.5],[172.6,205.4],[165.5,197.8],[158.9,189.8],[152.8,181.3],[147.3,172.5],[142.4,163.3],[138.1,153.8],[134.4,144.1],[131.4,134.2],[129.1,124.0],[127.4,113.8],[126.3,103.4],[126.0,93.0],[126.3,82.6],[127.4,72.2],[127.9,69.3],[218.7,83.0],[254.7,153.2]]],["71gomWolax","Goleling",0,333.6,-4.4,[[344.7,62.0],[273.9,26.9],[258.8,-63.7],[264.2,-64.6],[274.6,-65.7],[285.0,-66.0],[295.4,-65.7],[305.8,-64.6],[316.0,-62.9],[326.2,-60.6],[336.1,-57.6],[345.8,-53.9],[355.3,-49.6],[364.5,-44.7],[373.3,-39.2],[381.8,-33.1],[389.8,-26.5],[397.4,-19.4],[404.5,-11.8],[411.1,-3.8],[417.2,4.7],[422.7,13.5],[426.0,19.6]]],["TX8r9WBXpe","Ghost Skull",1,302.6,200.4,[[398.2,204.6],[397.4,205.4],[389.8,212.5],[381.8,219.1],[373.3,225.2],[364.5,230.7],[355.3,235.6],[345.8,239.9],[336.1,243.6],[326.2,246.6],[316.0,248.9],[305.8,250.6],[295.4,251.7],[285.0,252.0],[274.6,251.7],[264.2,250.6],[254.0,248.9],[243.8,246.6],[233.9,243.6],[224.2,239.9],[214.7,235.6],[213.6,235.0],[254.7,153.2],[333.2,140.5]]],["RRliSQBP7r","Alien",0,392.8,109.1,[[444.0,93.0],[443.7,103.4],[442.6,113.8],[440.9,124.0],[438.6,134.2],[435.6,144.1],[431.9,153.8],[427.6,163.3],[422.7,172.5],[417.2,181.3],[411.1,189.8],[404.5,197.8],[398.2,204.6],[333.2,140.5],[344.7,62.0],[426.0,19.6],[427.6,22.7],[431.9,32.2],[435.6,41.9],[438.6,51.8],[440.9,62.0],[442.6,72.2],[443.7,82.6]]],["Iip30bDHmu","Ghost",0,207.3,16.7,[[127.9,69.3],[129.1,62.0],[131.4,51.8],[134.4,41.9],[138.1,32.2],[142.4,22.7],[147.3,13.5],[152.8,4.7],[158.9,-3.8],[165.5,-11.8],[172.6,-19.4],[180.2,-26.5],[188.2,-33.1],[196.7,-39.2],[205.5,-44.7],[214.7,-49.6],[224.2,-53.9],[233.9,-57.6],[243.8,-60.6],[254.0,-62.9],[258.8,-63.7],[273.9,26.9],[218.7,83.0]]]],"3":[["AQ8zbFoDln","Alpaking",0,-285.0,93.0,[[-232.3,145.1],[-337.4,146.0],[-337.4,40.0],[-232.3,40.9]]],["UdJudob66v","Alpaking Evolved",0,-389.9,93.0,[[-397.0,205.9],[-397.4,205.4],[-404.5,197.8],[-411.1,189.8],[-417.2,181.3],[-422.7,172.5],[-427.6,163.3],[-431.9,153.8],[-435.6,144.1],[-438.6,134.2],[-440.9,124.0],[-442.6,113.8],[-443.7,103.4],[-444.0,93.0],[-443.7,82.6],[-442.6,72.2],[-440.9,62.0],[-438.6,51.8],[-435.6,41.9],[-431.9,32.2],[-427.6,22.7],[-422.7,13.5],[-417.2,4.7],[-411.1,-3.8],[-404.5,-11.8],[-397.4,-19.4],[-397.0,-19.9],[-337.4,40.0],[-337.4,146.0]]],["ceRHrn8HHE","Yeti",1,-284.1,-12.1,[[-397.0,-19.9],[-389.8,-26.5],[-381.8,-33.1],[-373.3,-39.2],[-364.5,-44.7],[-355.3,-49.6],[-345.8,-53.9],[-336.1,-57.6],[-326.2,-60.6],[-316.0,-62.9],[-305.8,-64.6],[-295.4,-65.7],[-285.0,-66.0],[-274.6,-65.7],[-264.2,-64.6],[-254.0,-62.9],[-243.8,-60.6],[-233.9,-57.6],[-224.2,-53.9],[-214.7,-49.6],[-205.5,-44.7],[-196.7,-39.2],[-188.2,-33.1],[-180.2,-26.5],[-172.6,-19.4],[-172.1,-19.0],[-232.3,40.9],[-337.4,40.0]]],["iHEuXiH6Aj","Goleling Evolved",0,-284.1,198.1,[[-172.1,205.0],[-172.6,205.4],[-180.2,212.5],[-188.2,219.1],[-196.7,225.2],[-205.5,230.7],[-214.7,235.6],[-224.2,239.9],[-233.9,243.6],[-243.8,246.6],[-254.0,248.9],[-264.2,250.6],[-274.6,251.7],[-285.0,252.0],[-295.4,251.7],[-305.8,250.6],[-316.0,248.9],[-326.2,246.6],[-336.1,243.6],[-345.8,239.9],[-355.3,235.6],[-364.5,230.7],[-373.3,225.2],[-381.8,219.1],[-389.8,212.5],[-397.0,205.9],[-337.4,146.0],[-232.3,145.1]]],["S7jYW6Amye","Blue Demon",0,-179.7,93.0,[[-126.0,93.0],[-126.3,103.4],[-127.4,113.8],[-129.1,124.0],[-131.4,134.2],[-134.4,144.1],[-138.1,153.8],[-142.4,163.3],[-147.3,172.5],[-152.8,181.3],[-158.9,189.8],[-165.5,197.8],[-172.1,205.0],[-232.3,145.1],[-232.3,40.9],[-172.1,-19.0],[-165.5,-11.8],[-158.9,-3.8],[-152.8,4.7],[-147.3,13.5],[-142.4,22.7],[-138.1,32.2],[-134.4,41.9],[-131.4,51.8],[-129.1,62.0],[-127.4,72.2],[-126.3,82.6]]]],"4":[["grnFTziU8u","Mushroom King",1,177.2,-242.7,[[225.2,-195.5],[146.7,-182.8],[110.7,-253.0],[165.9,-309.1],[236.7,-274.0]]],["GcttdvsqsQ","Armabee Evolved",0,80.2,-193.0,[[105.6,-101.0],[97.5,-105.3],[88.7,-110.8],[80.2,-116.9],[72.2,-123.5],[64.6,-130.6],[57.5,-138.2],[50.9,-146.2],[44.8,-154.7],[39.3,-163.5],[34.4,-172.7],[30.1,-182.2],[26.4,-191.9],[23.4,-201.8],[21.1,-212.0],[19.4,-222.2],[18.3,-232.6],[18.0,-243.0],[18.3,-253.4],[19.4,-263.8],[19.9,-266.7],[110.7,-253.0],[146.7,-182.8]]],["j4rVPvxyLg","Monkroose",0,225.6,-340.4,[[236.7,-274.0],[165.9,-309.1],[150.8,-399.7],[156.2,-400.6],[166.6,-401.7],[177.0,-402.0],[187.4,-401.7],[197.8,-400.6],[208.0,-398.9],[218.2,-396.6],[228.1,-393.6],[237.8,-389.9],[247.3,-385.6],[256.5,-380.7],[265.3,-375.2],[273.8,-369.1],[281.8,-362.5],[289.4,-355.4],[296.5,-347.8],[303.1,-339.8],[309.2,-331.3],[314.7,-322.5],[318.0,-316.4]]],["54QyRcsogk","Squidle",0,194.6,-135.6,[[290.2,-131.4],[289.4,-130.6],[281.8,-123.5],[273.8,-116.9],[265.3,-110.8],[256.5,-105.3],[247.3,-100.4],[237.8,-96.1],[228.1,-92.4],[218.2,-89.4],[208.0,-87.1],[197.8,-85.4],[187.4,-84.3],[177.0,-84.0],[166.6,-84.3],[156.2,-85.4],[146.0,-87.1],[135.8,-89.4],[125.9,-92.4],[116.2,-96.1],[106.7,-100.4],[105.6,-101.0],[146.7,-182.8],[225.2,-195.5]]],["ypEYhCImAB","Fish",0,284.8,-226.9,[[336.0,-243.0],[335.7,-232.6],[334.6,-222.2],[332.9,-212.0],[330.6,-201.8],[327.6,-191.9],[323.9,-182.2],[319.6,-172.7],[314.7,-163.5],[309.2,-154.7],[303.1,-146.2],[296.5,-138.2],[290.2,-131.4],[225.2,-195.5],[236.7,-274.0],[318.0,-316.4],[319.6,-313.3],[323.9,-303.8],[327.6,-294.1],[330.6,-284.2],[332.9,-274.0],[334.6,-263.8],[335.7,-253.4]]],["LnfIziKv4o","Demon",0,99.3,-319.3,[[19.9,-266.7],[21.1,-274.0],[23.4,-284.2],[26.4,-294.1],[30.1,-303.8],[34.4,-313.3],[39.3,-322.5],[44.8,-331.3],[50.9,-339.8],[57.5,-347.8],[64.6,-355.4],[72.2,-362.5],[80.2,-369.1],[88.7,-375.2],[97.5,-380.7],[106.7,-385.6],[116.2,-389.9],[125.9,-393.6],[135.8,-396.6],[146.0,-398.9],[150.8,-399.7],[165.9,-309.1],[110.7,-253.0]]]],"5":[["5vO2YJsPEf","Orc",0,-177.6,-262.0,[[-201.7,-194.0],[-244.0,-253.1],[-190.7,-324.8],[-113.1,-276.2],[-136.7,-203.3]]],["wuerCFCWNR","Dino",0,-273.8,-193.0,[[-248.4,-101.0],[-256.5,-105.3],[-265.3,-110.8],[-273.8,-116.9],[-281.8,-123.5],[-289.4,-130.6],[-296.5,-138.2],[-303.1,-146.2],[-309.2,-154.7],[-314.7,-163.5],[-319.6,-172.7],[-323.9,-182.2],[-327.6,-191.9],[-330.6,-201.8],[-332.9,-212.0],[-334.6,-222.2],[-335.7,-232.6],[-336.0,-243.0],[-335.7,-253.4],[-334.6,-263.8],[-334.1,-266.7],[-244.0,-253.1],[-201.7,-194.0]]],["3rUm1cN3yp","Dragon",0,-128.4,-340.4,[[-113.1,-276.2],[-190.7,-324.8],[-203.2,-399.7],[-197.8,-400.6],[-187.4,-401.7],[-177.0,-402.0],[-166.6,-401.7],[-156.2,-400.6],[-146.0,-398.9],[-135.8,-396.6],[-125.9,-393.6],[-116.2,-389.9],[-106.7,-385.6],[-97.5,-380.7],[-88.7,-375.2],[-80.2,-369.1],[-72.2,-362.5],[-64.6,-355.4],[-57.5,-347.8],[-50.9,-339.8],[-44.8,-331.3],[-39.3,-322.5],[-36.0,-316.4]]],["LlwD0QNUPj","Dragon Evolved",1,-159.4,-135.6,[[-63.8,-131.4],[-64.6,-130.6],[-72.2,-123.5],[-80.2,-116.9],[-88.7,-110.8],[-97.5,-105.3],[-106.7,-100.4],[-116.2,-96.1],[-125.9,-92.4],[-135.8,-89.4],[-146.0,-87.1],[-156.2,-85.4],[-166.6,-84.3],[-177.0,-84.0],[-187.4,-84.3],[-197.8,-85.4],[-208.0,-87.1],[-218.2,-89.4],[-228.1,-92.4],[-237.8,-96.1],[-247.3,-100.4],[-248.4,-101.0],[-201.7,-194.0],[-136.7,-203.3]]],["xGYmeDpfTu","Ninja",0,-69.2,-226.9,[[-18.0,-243.0],[-18.3,-232.6],[-19.4,-222.2],[-21.1,-212.0],[-23.4,-201.8],[-26.4,-191.9],[-30.1,-182.2],[-34.4,-172.7],[-39.3,-163.5],[-44.8,-154.7],[-50.9,-146.2],[-57.5,-138.2],[-63.8,-131.4],[-136.7,-203.3],[-113.1,-276.2],[-36.0,-316.4],[-34.4,-313.3],[-30.1,-303.8],[-26.4,-294.1],[-23.4,-284.2],[-21.1,-274.0],[-19.4,-263.8],[-18.3,-253.4]]],["Mo2ky6vkf8","Demon",0,-254.7,-319.3,[[-334.1,-266.7],[-332.9,-274.0],[-330.6,-284.2],[-327.6,-294.1],[-323.9,-303.8],[-319.6,-313.3],[-314.7,-322.5],[-309.2,-331.3],[-303.1,-339.8],[-296.5,-347.8],[-289.4,-355.4],[-281.8,-362.5],[-273.8,-369.1],[-265.3,-375.2],[-256.5,-380.7],[-247.3,-385.6],[-237.8,-389.9],[-228.1,-393.6],[-218.2,-396.6],[-208.0,-398.9],[-203.2,-399.7],[-190.7,-324.8],[-244.0,-253.1]]]]}'''


def apply(out):
    out = _montanas(out)
    out = _territorios(out)
    out = _crear_mob(out)
    out = _bucle(out)
    out = _terminar(out)
    out = _debug(out)
    out = _plaza(out)
    return out


def _montanas(out):
    viejo = """// mountains
const mtnM = new THREE.MeshStandardMaterial({color:'#8d99a4', roughness:1, flatShading:true});
for(let i=0;i<16;i++){
  const a=i/16*Math.PI*2+.2, r=430+(i%3)*45;
  const m = new THREE.Mesh(new THREE.ConeGeometry(110+(i%4)*30, 95+(i%5)*40, 5), mtnM);
  m.position.set(Math.cos(a)*r, 14, Math.sin(a)*r); m.rotation.y=a; scene.add(m);
}"""
    nuevo = """// mountains: border ring at 700-780 m (before 430-520, on top of the domains)
// and a solid base: the cones cannot be walked through
const mtnM = new THREE.MeshStandardMaterial({color:'#8d99a4', roughness:1, flatShading:true});
for(let i=0;i<16;i++){
  const a=i/16*Math.PI*2+.2, r=700+(i%3)*40;
  const R=110+(i%4)*30, HH=95+(i%5)*40;
  const m = new THREE.Mesh(new THREE.ConeGeometry(R, HH, 5), mtnM);
  m.position.set(Math.cos(a)*r, 14, Math.sin(a)*r); m.rotation.y=a; scene.add(m);
  const bx=Math.cos(a)*r, bz=Math.sin(a)*r;
  addCol(bx, bz, R*0.92);
  addCol(bx, bz, R*0.62);
}"""
    assert viejo in out, "mountains anchor"
    return out.replace(viejo, nuevo, 1)


def _territorios(out):
    ancla = "function planZona(z){"
    assert ancla in out, "ancla planZona"
    cabecera = """// ---------------- territories: one cell per creature ----------------
// [id, name, boss, x, z, polygon] baked from tools/make_map.py
const TERRITORIOS = """ + TERRITORIOS.strip() + """;
const TOWN_R = 30;                       // radius of the refuge town around each inn
const enPoligono = (x, z, poly) => {
  let c = false;
  for(let i=0, n=poly.length; i<n; i++){
    const x1=poly[i][0], z1=poly[i][1], x2=poly[(i+1)%n][0], z2=poly[(i+1)%n][1];
    if(((z1>z)!==(z2>z)) && (x < (x2-x1)*(z-z1)/(z2-z1)+x1)) c = !c;
  }
  return c;
};
const enCiudad = (x, z) => INNS.some(p => Math.hypot(p.x-x, p.z-z) < TOWN_R);
function puntoLibre(m){
  if(!m.poly) return null;
  let x0=1e9,x1=-1e9,z0=1e9,z1=-1e9;
  for(const q of m.poly){ x0=Math.min(x0,q[0]); x1=Math.max(x1,q[0]); z0=Math.min(z0,q[1]); z1=Math.max(z1,q[1]); }
  for(let i=0;i<30;i++){
    const x = x0 + Math.random()*(x1-x0), z = z0 + Math.random()*(z1-z0);
    if(!enPoligono(x,z,m.poly)) continue;
    if(enCiudad(x,z)) continue;
    return {x, z};
  }
  return null;
}
function lineaTerritorio(m){
  if(!m.poly || m.poly.length < 3) return null;
  const pts = m.poly.map(q => new THREE.Vector3(q[0], h(q[0], q[1]) + .38, q[1]));
  pts.push(pts[0].clone());
  const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),
    new THREE.LineBasicMaterial({color:'#ffe9b0', transparent:true, opacity:.5}));
  line.frustumCulled = false;
  scene.add(line);
  return line;
}

function planZona(z){
  const t = TERRITORIOS[z.id] || [];
  return t.map(q => ({ zone:z, id:q[0], boss:!!q[2], x:q[3], z:q[4],
                       h: q[2] ? 4.6 : 2.1 + (z.id % 3) * 0.45, poly:q[5] }));
}"""
    # replaces the whole function (up to the closing brace followed by two newlines)
    i = out.index(ancla)
    j = out.index("\n}\n", i) + 2
    return out[:i] + cabecera + out[j:]


def _crear_mob(out):
    out = out.replace(
        "    name: MON_NAME[d.id], dom:d.zone.id, beaten:false,",
        """    id: d.id, name: MON_NAME[d.id], dom:d.zone.id, beaten:false,
    clave: d.zone.id + ':' + (ZONE_MOBS[d.zone.id] || []).length,""", 1)
    out = out.replace(
        "    terr:{x:d.x, z:d.z, r: 13 + (d.zone.id % 3)*3},",
        "    terr:{x:d.x, z:d.z, r: 14}, poly: d.poly || null,", 1)
    out = out.replace(
        "  if(!mob.boss) mob.terrLine = anilloTerritorio(mob);",
        "  if(!d.sinLinea) mob.terrLine = lineaTerritorio(mob);", 1)

    viejo_die = """    die(){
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
    }"""
    nuevo_die = """    die(){
      if(this.dead) return;
      this.dead = true; this.aggro = false; this.target = null;
      const a = this.acts.Death;
      if(this.acts.Idle) this.acts.Idle.stop();
      if(this.acts.Walk) this.acts.Walk.stop();
      if(a){ a.reset(); a.setLoop(THREE.LoopOnce,1); a.clampWhenFinished = true; a.play(); }
      const self = this;
      setTimeout(()=>{
        self.g.visible = false;
        if(self.ring) self.ring.visible = false;
        if(self.el) self.el.style.display = 'none';
        if(self.efimero && self.terrLine){ scene.remove(self.terrLine); self.terrLine = null; }
      }, 1400);
      // 90 s to come back, and always away from where the player is
      setTimeout(()=>{
        if(self.efimero){                      // encounter ones do not come back
          scene.remove(self.g);
          const ix = mobs.indexOf(self);
          if(ix >= 0) mobs.splice(ix, 1);
          const iz = ZONE_MOBS[self.zone.id] || [];
          const k2 = iz.indexOf(self); if(k2 >= 0) iz.splice(k2, 1);
          if(self.el) self.el.remove();
          return;
        }
        let spot = null;
        for(let i=0;i<40 && !spot;i++){
          const c = puntoLibre(self);
          if(!c) break;
          if(Math.hypot(c.x - me.pos.x, c.z - me.pos.z) > 20) spot = c;
        }
        if(spot){
          self.pos.set(spot.x, 0, spot.z);
          self.g.position.set(spot.x, h(spot.x, spot.z), spot.z);
          self.home = {x: spot.x, z: spot.z};
        }
        self.dead = false; self.g.visible = true; self.beaten = false;
        if(self.ring) self.ring.visible = true;
        if(self.el) self.el.style.display = 'block';
        if(self.acts.Idle) self.acts.Idle.reset().play();
        self.curAct = 'Idle'; self.cool = 6; self.target = null;
      }, 90000);
    }"""
    assert viejo_die in out, "ancla die()"
    out = out.replace(viejo_die, nuevo_die, 1)
    return out


def _bucle(out):
    viejo = """  // creatures: they float and turn
  const AGGRO = 12, LEASH = 24, ALCANCE = 3.1;"""
    nuevo = """  // creatures: they float and turn
  const AGGRO = 14, AGGRO_JEFE = 20, ALCANCE = 3.1, PIERDE = 40;"""
    assert viejo in out, "ancla constantes aggro"
    out = out.replace(viejo, nuevo, 1)

    viejo_w = """  // zone creature roaming: they wander inside their biome
  function wanderMob(m, dt){
    m.wanderT -= dt;
    if(m.wanderT <= 0){
      m.wanderT = 2.5 + Math.random()*5;
      if(Math.random() < .3){ m.target = null; }
      else {
        const a = Math.random()*6.283, rr = Math.sqrt(Math.random())*m.terr.r*.76;
        m.target = {x: m.terr.x + Math.cos(a)*rr, z: m.terr.z + Math.sin(a)*rr};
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
    // if roaming took it out of the circle, it goes back home
    const ox = m.pos.x - m.terr.x, oz = m.pos.z - m.terr.z;
    if(Math.hypot(ox, oz) > m.terr.r) m.target = {x: m.terr.x, z: m.terr.z};
    setAct(m, 'Walk');
  }"""
    nuevo_w = """  // roaming: it covers its whole cell, never standing still (max pause 2 s)
  function wanderMob(m, dt){
    m.wanderT -= dt;
    if(!m.target){
      if(m.wanderT > 0){ setAct(m, 'Idle'); return; }
      const p = puntoLibre(m);
      if(!p){ m.wanderT = 1; setAct(m, 'Idle'); return; }
      m.target = p; setAct(m, 'Walk');
    }
    const dx = m.target.x - m.pos.x, dz = m.target.z - m.pos.z;
    const d = Math.hypot(dx, dz);
    if(d < .8){ m.target = null; m.wanderT = .3 + Math.random()*1.7; setAct(m, 'Idle'); return; }
    const sp = 1.15 + (m.dom % 3)*.15;
    m.pos.x += dx/d*sp*dt; m.pos.z += dz/d*sp*dt;
    m.g.position.set(m.pos.x, h(m.pos.x, m.pos.z), m.pos.z);
    m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz), dt, 3.4);
    if(m.poly && !enPoligono(m.pos.x, m.pos.z, m.poly)){ m.target = null; m.wanderT = .2; }
    setAct(m, 'Walk');
  }
  // encounters: if no other player is near, the world picks a fight with you
  // the state lives outside the frame: a let here would reset 60 times a second
  const E = (window.__enc = window.__enc || {
    dist: 0, meta: 120 + Math.random()*80, cool: 10, x: me.pos.x, z: me.pos.z });
  function encuentrosTick(dt){
    // paused (duel/dead/shop): do not measure, but keep the anchor on the player
    if(!jugando || G.inDuel || G.dead || tiendaAbierta){ E.x = me.pos.x; E.z = me.pos.z; return; }
    // the step is measured against the PREVIOUS frame's anchor, and the anchor is
    // only overwritten after summing: re-syncing it at block entry made dist grow by 0
    const paso = Math.hypot(me.pos.x - E.x, me.pos.z - E.z);
    if(paso > 30){ E.x = me.pos.x; E.z = me.pos.z; return; }  // teleport: nobody walked that
    E.dist += paso;
    E.x = me.pos.x; E.z = me.pos.z;
    if(E.cool > 0) E.cool -= dt;
    if(E.dist < E.meta || E.cool > 0) return;
    E.dist = 0; E.meta = 120 + Math.random()*80; E.cool = 1.5;
    if(enCiudad(me.pos.x, me.pos.z)) return;
    try {
      for(const r of remotos.values()){
        if(Math.hypot(r.pos.x - me.pos.x, r.pos.z - me.pos.z) < 40) return;
      }
    } catch(e) {}
    if(Math.random() > .45) return;
    aparecerEncuentro();
  }
  function aparecerEncuentro(){
    const zona = zoneAt(me.pos.x, me.pos.z);
    if(!zona) return;
    // only species whose model is already loaded, or crearMob cannot instantiate it
    const listo = m => !m.dead && m.poly && MON_GLTF[m.id];
    const enCelda = mobs.filter(m => listo(m) && enPoligono(me.pos.x, me.pos.z, m.poly));
    const base = enCelda.length ? enCelda[Math.floor(Math.random()*enCelda.length)]
               : mobs.filter(m => listo(m) && m.dom === zona.id)[0];
    if(!base) return;
    // the spawn lands INSIDE the pursuit radius: with the aggro pre-set, a
    // spawn past suelta (radio * 1.12 = 15.7 m) let go the next frame and
    // never reached the player
    let spot = null;
    for(let i=0;i<80 && !spot;i++){
      // sample a ring around the player (10-15.5 m: inside the suelta bound,
      // radio * 1.12 = 15.7 m, so the pre-set aggro holds next frame) and
      // validate the point in the cell, the same rules puntoLibre applies
      const a = Math.random()*Math.PI*2, r = 10 + Math.random()*5.5;
      const x = me.pos.x + Math.cos(a)*r, z = me.pos.z + Math.sin(a)*r;
      if(!enPoligono(x, z, base.poly)) continue;
      if(enCiudad(x, z)) continue;
      spot = {x, z};
    }
    if(!spot) return;                          // better nothing than a spawn that cannot chase
    const antes = mobs.length;
    crearMob({zone: base.zone, id: base.id, boss: false, x: spot.x, z: spot.z,
              h: base.talla, poly: base.poly, sinLinea: true});
    if(mobs.length === antes) return;          // could not be created: better nothing than a ghost
    const nuevo = mobs[mobs.length-1];
    nuevo.efimero = true; nuevo.aggro = true; nuevo.cool = 0;
    toast2('algo se mueve entre la maleza');
  }
  try { window.__dbg.enc = {
    get dist(){ return E.dist; }, get meta(){ return E.meta; }, get cool(){ return E.cool; },
    forzar(){ E.dist = 1e9; E.cool = 0; }, spawn(){ aparecerEncuentro(); }
  }; } catch(e) {}"""
    assert viejo_w in out, "ancla wanderMob"
    out = out.replace(viejo_w, nuevo_w, 1)

    viejo_b = """  if (jugando) mobs.forEach(m=>{
    m.mixer.update(dt);
    if(m.ring) m.ring.rotation.z += dt*1.1;
    if(m.cool > 0) m.cool -= dt;

    const gx = m.g.position.x, gzp = m.g.position.z;
    const dx = me.pos.x - gx, dz = me.pos.z - gzp;
    const dist = Math.hypot(dx, dz);

    if(m.dead || G.inDuel || G.dead){ m.aggro = false; return; }
    if(!m.boss){ wanderMob(m, dt); return; }

    // it gets angry if you come close, and attacks when it reaches you
    if(!m.aggro && dist < AGGRO && m.cool <= 0) m.aggro = true;
    if(m.aggro && dist > LEASH){ m.aggro = false; m.cool = 4; }

    if(m.aggro){
      const lejos = Math.hypot(m.pos.x - m.terr.x, m.pos.z - m.terr.z) > m.terr.r;
      if(lejos){ m.aggro = false; m.cool = 6; m.target = null; }
      else if(dist > ALCANCE){
        const vx = dx/dist, vz = dz/dist;
        m.pos.x += vx * 2.8 * dt;  m.pos.z += vz * 2.8 * dt;
        m.g.position.set(m.pos.x, h(m.pos.x, m.pos.z), m.pos.z);
        m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(vx, vz) + Math.PI, dt, 6);
        if(m.acts.Walk) setAct(m, 'Walk');
      } else {
        m.aggro = false; m.cool = 14;
        toast2(m.name + ' te ha visto');
        empezarDuelo('mob', m);
      }
    } else if(dist < 6){
      m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(dx, dz) + Math.PI, dt, 2.2);
      if(m.acts.Idle) setAct(m, 'Idle');
    }
  });"""
    nuevo_b = """  if (jugando) mobs.forEach(m=>{
    m.mixer.update(dt);
    if(m.ring) m.ring.rotation.z += dt*1.1;
    if(m.cool > 0) m.cool -= dt;

    const gx = m.g.position.x, gzp = m.g.position.z;
    const dx = me.pos.x - gx, dz = me.pos.z - gzp;
    const dist = Math.hypot(dx, dz);

    if(m.dead || G.inDuel || G.dead){ m.aggro = false; return; }

    // the town is a refuge: no aggro, no chasing
    if(enCiudad(me.pos.x, me.pos.z)){ m.aggro = false; wanderMob(m, dt); return; }

    const radio = m.boss ? AGGRO_JEFE : AGGRO;
    if(!m.aggro && dist < radio && m.cool <= 0) m.aggro = true;
    if(m.aggro && dist > radio + PIERDE){ m.aggro = false; m.cool = 5; m.target = null; }

    if(!m.aggro){ wanderMob(m, dt); return; }

    if(dist > ALCANCE){
      const vx = dx/dist, vz = dz/dist, paso = (m.boss ? 3.1 : 2.4) * dt;
      const nx = m.pos.x + vx*paso, nz = m.pos.z + vz*paso;
      if(m.poly && !enPoligono(nx, nz, m.poly)){
        // it does not leave its territory: it gives up and strolls again
        m.aggro = false; m.cool = 6; m.target = null;
        return;
      }
      m.pos.x = nx; m.pos.z = nz;
      m.g.position.set(m.pos.x, h(m.pos.x, m.pos.z), m.pos.z);
      m.g.rotation.y = turnTo(m.g.rotation.y, Math.atan2(vx, vz) + Math.PI, dt, 6);
      setAct(m, 'Walk');
    } else {
      m.aggro = false; m.cool = 16;
      toast2(m.name + ' te ha visto');
      empezarDuelo('mob', m);
    }
  });
  encuentrosTick(dt);"""
    assert viejo_b in out, "ancla bucle de criaturas"
    out = out.replace(viejo_b, nuevo_b, 1)
    return out


def _terminar(out):
    viejo = "    else { if(!d.foe.beaten){ d.foe.beaten = true; darExp(12); } G.coins += 2; }"
    nuevo = """    else {
      if(d.foe && !d.foe.beaten){ d.foe.beaten = true; darExp(12); }
      G.coins += 2;
      if(d.foe && d.foe.die) d.foe.die();       // the creature dies and takes a while to return
    }"""
    assert viejo in out, "ancla premio"
    return out.replace(viejo, nuevo, 1)


def _debug(out):
    viejo = "syncHUD();\n// capture hooks"
    nuevo = """syncHUD();
try {
  window.__dbg.mundo = { enCiudad, enPoligono, puntoLibre, TERRITORIOS, TOWN_R };
  window.__dbg.duelo = { get D(){ return D; }, responder, terminar };
} catch(e) {}
// capture hooks"""
    assert viejo in out, "ancla debug"
    return out.replace(viejo, nuevo, 1)


def _plaza(out):
    # --- the plaza has no inn, and it is still a refuge
    viejo_inn = "  {id:'P0', zone:0, nombre:'Posada de la Plaza',   x:0,   z:32},\n"
    if viejo_inn in out:
        out = out.replace(viejo_inn, "")
    viejo_ciudad = "const enCiudad = (x, z) => INNS.some(p => Math.hypot(p.x-x, p.z-z) < TOWN_R);"
    nuevo_ciudad = ("const enCiudad = (x, z) =>\n"
                    "  INNS.some(p => Math.hypot(p.x-x, p.z-z) < TOWN_R) ||\n"
                    "  Math.hypot(x, z) < PLAZA_R + 10;      // the plaza is a refuge too")
    assert viejo_ciudad in out, "ancla enCiudad"
    out = out.replace(viejo_ciudad, nuevo_ciudad, 1)
    assert viejo_inn not in out, "the plaza inn is still there"
    return out


def post_patch(out):
    return out

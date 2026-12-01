#!/usr/bin/env python3
"""The world is no longer five discs: the domains become geographical
regions that split up the whole terrain. The border is the perpendicular bisector
between two centres, deformed by noise, so every point on the map falls in one
domain and no "nobody's" land is left around.
"""

NOISE = r"""
// ---------------- regiones geográficas: el mundo entero repartido ----------------
function geoHash(ix, iz){
  let h = (ix | 0) * 374761393 + (iz | 0) * 668265263;
  h = (h ^ (h >> 13)) * 1274126177;
  return ((h ^ (h >> 16)) >>> 0) / 4294967296;
}
function geoNoise(x, z){
  const ix = Math.floor(x), iz = Math.floor(z);
  const fx = x - ix, fz = z - iz;
  const sx = fx * fx * (3 - 2 * fx), sz = fz * fz * (3 - 2 * fz);
  const a = geoHash(ix, iz), b = geoHash(ix + 1, iz), c = geoHash(ix, iz + 1), d = geoHash(ix + 1, iz + 1);
  return a + (b - a) * sx + (c - a) * sz + (a - b - c + d) * sx * sz;
}
function geoFbm(x, z){
  return geoNoise(x / 140, z / 140) * .60 + geoNoise(x / 58, z / 58) * .28 + geoNoise(x / 23, z / 23) * .12;
}

/** Relieve local con un radio de ~22 m: > 0 cresta, < 0 vaguada. */
function geoLap(x, zz, d){
  d = d || 45;
  return (h(x, zz) * 4 - h(x + d, zz) - h(x - d, zz) - h(x, zz + d) - h(x, zz - d)) / 4;
}

/** [dominio más cercano, segundo, mezcla]. 0 = bien dentro del primero,
 *  1 = justo en la frontera (los dos colores se funden). Sin huecos: cada
 *  punto del mundo pertenece a alguien. */
function dominioMezcla(x, zz, lap){
  if(lap === undefined) lap = geoLap(x, zz);
  // el desplazamiento se apaga junto a cada centro: así ningún dominio pierde su
  // capital, y en cambio en las fronteras el ruido manda
  let dmin = 1e9;
  for(let i = 0; i < ZONES.length; i++){
    const zn = ZONES[i];
    dmin = Math.min(dmin, Math.hypot(x - zn.cx, zz - zn.cz));
  }
  const peso = Math.min(1, dmin / 120);
  const wx = x  + (geoFbm(x * .010 + 11, zz * .010 + 3) - .5) * 300 * peso;
  const wz = zz + (geoFbm(x * .010 + 57, zz * .010 + 29) - .5) * 300 * peso;
  // dos escalas de ruido más: la frontera se abre en bahías y se cierra en cabos,
  // en vez de salir recta entre dos centros
  // ondulación de la frontera: crece desde el centro (donde vale 0, así el centro
  // de cada dominio siempre queda dentro) hasta el borde de la región
  const roncha = (geoNoise(x / 78, zz / 78) - .5) * 2 * .55
               + (geoNoise(x / 34, zz / 34) - .5) * 2 * .26
               + (geoNoise(x / 15, zz / 15) - .5) * 2 * .08;
  let i0 = 0, i1 = 0, d0 = 1e9, d1 = 1e9;
  for(let i = 0; i < ZONES.length; i++){
    const zn = ZONES[i];
    const raw = Math.hypot(wx - zn.cx, wz - zn.cz) / zn.r;
    // el relieve empuja la frontera: los pares se pegan a las divisorias y las
    // vaguadas, los impares se apartan, así el borde serpentea con el terreno
    const relieve = Math.tanh(lap * .55);
    const d = raw * (1 + (i % 2 ? -roncha : roncha) * .30 * Math.min(1, raw / .34))
                  * (1 + (i % 2 ? -1 : 1) * .20 * Math.min(1, raw / .30) * relieve);
    if(d < d0){ d1 = d0; i1 = i0; d0 = d; i0 = i; }
    else if(d < d1){ d1 = d; i1 = i; }
  }
  const banda = .34;                                       // ~55 m de degradado entre biomas
  const t = Math.min(1, Math.max(0, (d1 - d0) / banda));
  return [i0, i1, t];
}
function dominioIdx(x, zz){ return dominioMezcla(x, zz)[0]; }
"""

ZONEAT = """function zoneAt(x, zz){
  const m = dominioMezcla(x, zz);
  return ZONES[m[0]] || null;
}"""

COLOR_VIEJO = """  // bioma: el suelo manda dentro de cada zona
  ZONES.forEach((zn,zi)=>{
    const w = zoneWeight(zn, x, z);
    if(w <= 0) return;
    const grain = .5+.5*Math.sin(x*.31+zi)*Math.cos(z*.27);
    const zc = ZONE_COL[zi][0].clone().lerp(ZONE_COL[zi][1], grain*.75);
    c.lerp(zc, Math.min(1, w*1.15));
  });"""

COLOR_NUEVO = """  // bioma: cada punto pertenece a un dominio y la frontera es una franja corta
  {
    const m = dominioMezcla(x, z), b0 = m[0], b1 = m[1], bt = m[2];
    const gr0 = .5 + .5 * Math.sin(x * .31 + b0 * 2.1) * Math.cos(z * .27 + b0);
    const gr1 = .5 + .5 * Math.sin(x * .31 + b1 * 2.1) * Math.cos(z * .27 + b1);
    const zc0 = ZONE_COL[b0][0].clone().lerp(ZONE_COL[b0][1], gr0 * .8);
    const zc1 = ZONE_COL[b1][0].clone().lerp(ZONE_COL[b1][1], gr1 * .8);
    const zc = zc1.lerp(zc0, .5 + .5 * bt);
    c.lerp(zc, .92);
  }"""


def apply(out):
    ancla = "function zoneAt(x, zz){"
    assert ancla in out, "ancla zoneAt"
    out = out.replace(ancla, NOISE.strip() + "\n\n" + ancla, 1)
    i = out.find("function zoneAt(x, zz){")
    j = out.find("\n}", i) + 2
    out = out[:i] + ZONEAT + out[j:]
    assert COLOR_VIEJO in out, "ancla del color del terreno"
    out = out.replace(COLOR_VIEJO, COLOR_NUEVO, 1)
    return out


def post_patch(out):
    return out

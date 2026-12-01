#!/usr/bin/env python3
"""The world is no longer five discs: the domains become geographical
regions that split up the whole terrain. The border is the perpendicular bisector
between two centres, deformed by noise, so every point on the map falls in one
domain and no "nobody's" land is left around.
"""

NOISE = r"""
// ---------------- geographic regions: the whole world divided ----------------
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

/** Local relief with a radius of ~22 m: > 0 ridge, < 0 hollow. */
function geoLap(x, zz, d){
  d = d || 45;
  return (h(x, zz) * 4 - h(x + d, zz) - h(x - d, zz) - h(x, zz + d) - h(x, zz - d)) / 4;
}

/** [nearest domain, second, blend]. 0 = well inside the first,
 *  1 = right on the border (both colours blend). No gaps: every
 *  point of the world belongs to someone. */
function dominioMezcla(x, zz, lap){
  if(lap === undefined) lap = geoLap(x, zz);
  // the offset fades out near each centre: so no domain loses its
  // capital, while at the borders the noise rules
  let dmin = 1e9;
  for(let i = 0; i < ZONES.length; i++){
    const zn = ZONES[i];
    dmin = Math.min(dmin, Math.hypot(x - zn.cx, zz - zn.cz));
  }
  const peso = Math.min(1, dmin / 120);
  const wx = x  + (geoFbm(x * .010 + 11, zz * .010 + 3) - .5) * 300 * peso;
  const wz = zz + (geoFbm(x * .010 + 57, zz * .010 + 29) - .5) * 300 * peso;
  // two more noise scales: the border opens into bays and closes into capes,
  // instead of running straight between two centres
  // border wobble: it grows from the centre (where it is 0, so the centre
  // of each domain always stays inside) up to the region border
  const roncha = (geoNoise(x / 78, zz / 78) - .5) * 2 * .55
               + (geoNoise(x / 34, zz / 34) - .5) * 2 * .26
               + (geoNoise(x / 15, zz / 15) - .5) * 2 * .08;
  let i0 = 0, i1 = 0, d0 = 1e9, d1 = 1e9;
  for(let i = 0; i < ZONES.length; i++){
    const zn = ZONES[i];
    const raw = Math.hypot(wx - zn.cx, wz - zn.cz) / zn.r;
    // the relief pushes the border: even pairs stick to divides and
    // hollows, odd pairs step aside, so the edge meanders with the terrain
    const relieve = Math.tanh(lap * .55);
    const d = raw * (1 + (i % 2 ? -roncha : roncha) * .30 * Math.min(1, raw / .34))
                  * (1 + (i % 2 ? -1 : 1) * .20 * Math.min(1, raw / .30) * relieve);
    if(d < d0){ d1 = d0; i1 = i0; d0 = d; i0 = i; }
    else if(d < d1){ d1 = d; i1 = i; }
  }
  const banda = .34;                                       // ~55 m of gradient between biomes
  const t = Math.min(1, Math.max(0, (d1 - d0) / banda));
  return [i0, i1, t];
}
function dominioIdx(x, zz){ return dominioMezcla(x, zz)[0]; }
"""

ZONEAT = """function zoneAt(x, zz){
  const m = dominioMezcla(x, zz);
  return ZONES[m[0]] || null;
}"""

COLOR_VIEJO = """  // biome: the ground rules inside each zone
  ZONES.forEach((zn,zi)=>{
    const w = zoneWeight(zn, x, z);
    if(w <= 0) return;
    const grain = .5+.5*Math.sin(x*.31+zi)*Math.cos(z*.27);
    const zc = ZONE_COL[zi][0].clone().lerp(ZONE_COL[zi][1], grain*.75);
    c.lerp(zc, Math.min(1, w*1.15));
  });"""

COLOR_NUEVO = """  // biome: every point belongs to a domain and the border is a short band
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
    assert COLOR_VIEJO in out, "terrain colour anchor"
    out = out.replace(COLOR_VIEJO, COLOR_NUEVO, 1)
    return out


def post_patch(out):
    return out

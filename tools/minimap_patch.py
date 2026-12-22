#!/usr/bin/env python3
"""A real minimap: shaded relief, contour lines every 2 m, river,
cities, territories and creatures. With zoom (wheel), panning (drag) and a big
view (M). The map is baked once from h(x,z): there is no image to load and it
always matches the real terrain.
"""

CSS_VIEJO = """  #mini{position:fixed;right:18px;top:16px;width:132px;height:132px;border-radius:8px;
        background:rgba(14,12,10,.86);border:1px solid rgba(255,255,255,.18);overflow:hidden}
  .dot{position:absolute;width:6px;height:6px;border-radius:3px}"""

CSS_NUEVO = """  #mini{position:fixed;right:18px;top:16px;width:186px;height:186px;border-radius:50%;
        background:#0e120e;border:1px solid rgba(255,255,255,.18);overflow:hidden;
        box-shadow:0 0 0 1px rgba(255,255,255,.22), 0 12px 34px rgba(0,0,0,.55);
        cursor:grab;touch-action:none}
  #mini.big{width:min(560px,52vw);height:min(560px,52vw);border-radius:50%;cursor:grab}
  #mini canvas{position:absolute;inset:0;width:100%;height:100%;image-rendering:auto}
  #mini .mmbtn{position:absolute;bottom:6px;width:22px;height:22px;border-radius:6px;
        background:rgba(14,12,10,.72);border:1px solid rgba(255,255,255,.22);color:#f0e8d4;
        font-size:12px;line-height:20px;text-align:center;cursor:pointer;user-select:none;z-index:3}
  #mini .mmbtn:hover{background:rgba(232,185,94,.28)}
  #mmCen{left:calc(50% - 26px);bottom:13px} #mmBig{left:calc(50% + 4px);bottom:13px}
  #mmLeyenda{position:fixed;transform:translateX(-50%);display:none;align-items:center;
        gap:9px;font-size:9px;letter-spacing:.22em;text-transform:uppercase;
        color:#f4ecd6;z-index:5;pointer-events:none;white-space:nowrap;
        background:rgba(12,10,8,.82);border:1px solid rgba(255,255,255,.14);
        border-radius:999px;padding:4px 11px;
        text-shadow:0 1px 4px rgba(0,0,0,.95)}
  #mmLeyenda.on{display:flex}
  #mmLeyenda i{width:7px;height:7px;border-radius:50%;display:inline-block;
        box-shadow:0 0 0 1px rgba(0,0,0,.6)}
  #mmLeyenda b{font-weight:400;opacity:.55;font-size:8px}
  /* the hint under the map rides on the same dark plate as the zone badge: as bare text
     over the bright map it measured 1.06:1 (WCAG AA wants 4.5), and the plate is what
     makes it readable on savanna and on snow alike */
  #mini .mmpie{position:absolute;left:50%;transform:translateX(-50%);bottom:42px;
        font-size:9px;letter-spacing:.1em;white-space:nowrap;color:#f4ecd6;
        background:rgba(12,10,8,.84);border:1px solid rgba(255,255,255,.20);
        border-radius:999px;padding:2px 9px;pointer-events:none;z-index:3;
        text-shadow:0 1px 3px rgba(0,0,0,.95);box-shadow:0 2px 10px rgba(0,0,0,.5)}
  #mini .mmpie:empty{display:none}   /* no hint in the small panel: no empty pill either */
  .dot{position:absolute;width:6px;height:6px;border-radius:3px;display:none}"""

JS_VIEJO_INI = "// ---------------- HUD labels and minimap"
JS_VIEJO_FIN = "const innDots = INNS.map(()=> makeDot('#ffd479', 5));"

JS_NUEVO = r"""// ---------------- HUD labels and minimap (relief map) ----------------
const mini = document.getElementById('mini');

/* compatibility: the rest of the game still creates "dots" and calls mmAt,
   but the map is now painted on a canvas and those dots are unused. */
const dots = [];
function makeDot(){ const d = document.createElement('div'); d.className = 'dot'; return d; }
function mmAt(){}
const castleDot = makeDot(), innDots = INNS.map(()=> makeDot());

const MM_X0 = -570, MM_Z0 = -570, MM_SPAN = 1140;   // baked window, in metres
const MM_VIEW_MINI = 260;                            // the small panel shows 260 m around you
const MM_N = 1280;                                   // baked resolution (0.89 m/px)
const MMB = { listo: false, alto: null, img: null, contornos: null };

const mmc = document.createElement('canvas');
mini.appendChild(mmc);
const mmbCen = document.createElement('div'); mmbCen.className = 'mmbtn'; mmbCen.id = 'mmCen'; mmbCen.textContent = '◎';
const mmbBig = document.createElement('div'); mmbBig.className = 'mmbtn'; mmbBig.id = 'mmBig'; mmbBig.textContent = '⤢';
const mmPie = document.createElement('div'); mmPie.className = 'mmpie';
mini.append(mmbCen, mmbBig, mmPie);
const mmctx = mmc.getContext('2d');

const mm = {
  W: 186, H: 186, dpr: 1,
  esc: 186 / MM_SPAN,          // pixels per metre
  cx: 0, cz: 0,                // view centre
  siguiendo: true,             // centred on the player
  arrastrando: false, x0: 0, z0: 0,
};

function mmMedir(){
  const r = mini.getBoundingClientRect();
  mm.dpr = Math.min(2, devicePixelRatio || 1);
  mm.W = Math.max(80, Math.round(r.width));
  mm.H = Math.max(80, Math.round(r.height));
  mmc.width = Math.round(mm.W * mm.dpr);
  mmc.height = Math.round(mm.H * mm.dpr);
  const vista = mini.classList.contains('big') ? MM_SPAN : MM_VIEW_MINI;
  mm.escMin = mm.W / vista;                   // big: the whole map · mini: around you
  mm.escTope = mm.W / 90;                     // up to ~90 m wide
  if(!mm.zoom) mm.zoom = 1;
  mm.esc = mm.escMin * mm.zoom;
  if(typeof mmLeyendaPos === 'function') mmLeyendaPos();
}

/* --- domain marks: a shape per domain, so the colour is not the only cue --- */
const GLIFO_DOM = [
  '4.2,0.6 8.4,7.6 0,7.6',                                            // triangle
  '0.6,0.6 7.8,0.6 7.8,7.8 0.6,7.8',                                  // square
  '4.2,0 8.4,4.2 4.2,8.4 0,4.2',                                      // diamond
  '4.2,0 5.4,3 8.4,3.2 6.1,5.2 6.8,8.2 4.2,6.6 1.6,8.2 2.3,5.2 0,3.2 3,3', // star
  '0,2.4 2.4,0 6,0 8.4,2.4 8.4,6 6,8.4 2.4,8.4 0,6'                   // octagon
];
function glifoDom(i, color, tam){
  const t = tam || 10;
  return '<svg width="' + t + '" height="' + t + '" viewBox="-0.4 -0.4 9.2 9.2" aria-hidden="true" ' +
         'style="flex:0 0 auto;display:block"><polygon points="' + GLIFO_DOM[i % GLIFO_DOM.length] +
         '" fill="' + (color || '#f4ecd6') + '" stroke="rgba(0,0,0,.55)" stroke-width="1"/></svg>';
}
try { window.__glifoDom = glifoDom; } catch(e) {}

/* --- cheap noise (value + fBm): so borders are not circles --- */
function mmHash(ix, iz){
  let h = (ix | 0) * 374761393 + (iz | 0) * 668265263;
  h = (h ^ (h >> 13)) * 1274126177;
  return ((h ^ (h >> 16)) >>> 0) / 4294967296;
}
function mmNoise(x, z){
  const ix = Math.floor(x), iz = Math.floor(z);
  const fx = x - ix, fz = z - iz;
  const sx = fx * fx * (3 - 2 * fx), sz = fz * fz * (3 - 2 * fz);
  const a = mmHash(ix, iz), b = mmHash(ix + 1, iz), c = mmHash(ix, iz + 1), d = mmHash(ix + 1, iz + 1);
  return a + (b - a) * sx + (c - a) * sz + (a - b - c + d) * sx * sz;
}
function mmFbm(x, z){
  return mmNoise(x / 110, z / 110) * .55 + mmNoise(x / 44, z / 44) * .30 + mmNoise(x / 17, z / 17) * .15;
}

/* --- colours by height: from the hollow to the top --- */
const MM_RAMPA = [
  [-9, [46, 62, 58]], [-6, [58, 84, 66]], [-3, [82, 108, 74]],
  [0, [116, 140, 86]], [2.5, [150, 168, 100]], [5, [190, 186, 128]],
  [7, [166, 158, 140]], [9.2, [198, 202, 198]], [10.6, [238, 244, 248]]
];
function mmColor(hh){
  for(let i = 1; i < MM_RAMPA.length; i++){
    const [h1, c1] = MM_RAMPA[i], [h0, c0] = MM_RAMPA[i-1];
    if(hh <= h1){
      const t = Math.max(0, Math.min(1, (hh - h0) / (h1 - h0)));
      return [c0[0] + (c1[0]-c0[0])*t, c0[1] + (c1[1]-c0[1])*t, c0[2] + (c1[2]-c0[2])*t];
    }
  }
  return MM_RAMPA[MM_RAMPA.length-1][1];
}
function mmHex(v){
  const n = parseInt(v.replace('#',''), 16);
  return [(n>>16)&255, (n>>8)&255, n&255];
}
const MM_ZONAS = (typeof ZONES !== 'undefined' ? ZONES : []).map(z=>({
  cx: z.cx, cz: z.cz, r: z.r,
  g0: mmHex((z.ground && z.ground[0]) || z.accent || '#7d9c55'),
  g1: mmHex((z.ground && z.ground[1]) || z.accent || '#95ae65'),
}));
const MM_TIERRA = MM_ZONAS.map(z=>[z.g0, z.g1]);

/* --- one hatch per domain, baked into the map: the regions still read in greyscale --- */
const MM_MARCA = .26;                                 // how hard the hatch bites (+-13 %)
function mmMarca(i, x, z){
  const a = x * .58 + z * .42, b = z * .58 - x * .42;  // rotated axes: no screen-aligned grid
  // wavelengths of roughly 14-22 m (2*pi/(0.58*0.5) = 21.7 m): ~10-15 px on the small panel
  // and ~7-11 px at full view, so the hatch survives the downscale instead of turning into
  // grey noise; the axes are rotated so the pattern never lines up with the screen grid
  switch(i % 5){
    case 0:  return Math.max(0, Math.cos(a * .60) * Math.cos(b * .60));  // dots
    case 1:  return .5 + .5 * Math.sin(a * .50);                         // stripes /
    case 2:  return .5 + .5 * Math.cos(a * .50) * Math.cos(b * .50);     // cross-hatch
    case 3:  return .5 + .5 * Math.sin(b * .55);                         // stripes \
    default: return .5 + .5 * Math.sin((a + Math.abs(b)) * .45);         // chevrons
  }
}

/* --- map baking: 16 bands so the game does not freeze --- */
function mmHornear(){
  if(MMB.llamado) return; MMB.llamado = true;
  const alto = new Float32Array(MM_N * MM_N);
  MMB.alto = alto;
  MMB.img = mmctx.createImageData(MM_N, MM_N);
  const px = MMB.img.data;
  const paso = MM_SPAN / MM_N;
  const sr = Math.max(2, Math.round(45 / paso));   // relief radius, in pixels
  let y = 0, fase = 0;                             // 0: heights · 1: colour
  const banda = ()=>{
    if(fase === 0){                                // terrain first, so ridges can be read
      const fin = Math.min(MM_N, y + 128);
      for(; y < fin; y++){
        const wz = MM_Z0 + (y + .5) * paso;
        for(let x = 0; x < MM_N; x++) alto[y * MM_N + x] = h(MM_X0 + (x + .5) * paso, wz);
      }
      if(y >= MM_N){ y = 0; fase = 1; }
      requestAnimationFrame(banda);
      return;
    }
    const fin = Math.min(MM_N, y + 48);
    for(; y < fin; y++){
      const wz = MM_Z0 + (y + .5) * paso;
      for(let x = 0; x < MM_N; x++){
        const wx = MM_X0 + (x + .5) * paso;
        const i2 = y * MM_N + x;
        const hh = alto[i2];
        // local relief taken from the grid itself (same ridges as the world)
        const xa = Math.max(0, x - sr), xb = Math.min(MM_N - 1, x + sr);
        const ya = Math.max(0, y - sr), yb = Math.min(MM_N - 1, y + sr);
        const lap = (4 * hh - alto[y * MM_N + xa] - alto[y * MM_N + xb]
                          - alto[ya * MM_N + x] - alto[yb * MM_N + x]) / 4;
        let c = mmColor(hh);
        // the map uses the SAME function as the 3D terrain (dominioMezcla), relief
        // included: the map borders and the world borders cannot disagree
        let wr = 0, wg = 0, wb = 0, wt = 0;
        if(typeof dominioMezcla === 'function'){
          const dz2 = dominioMezcla(wx, wz, lap);
          const gr0 = .5 + .5 * Math.sin(wx * .21 + dz2[0] * 1.7) * Math.cos(wz * .19 + dz2[0]);
          const gr1 = .5 + .5 * Math.sin(wx * .21 + dz2[1] * 1.7) * Math.cos(wz * .19 + dz2[1]);
          const A = MM_TIERRA[dz2[0]] || MM_TIERRA[0], B = MM_TIERRA[dz2[1]] || MM_TIERRA[0];
          const mz = .5 + .5 * (dz2[2] * dz2[2] * (3 - 2 * dz2[2]));   // smooth step, no cut
          for(let k = 0; k < 3; k++){
            const c0 = A[0][k] + (A[1][k] - A[0][k]) * (gr0 * .8);
            const c1 = B[0][k] + (B[1][k] - B[0][k]) * (gr1 * .8);
            const cc = c1 + (c0 - c1) * mz;
            if(k === 0) wr = cc; else if(k === 1) wg = cc; else wb = cc;
          }
          // the domain hatch rides on its own tint, blended so the border keeps its gradient
          const marca = mmMarca(dz2[0], wx, wz) * mz + mmMarca(dz2[1], wx, wz) * (1 - mz);
          const tono = 1 + (marca - .5) * MM_MARCA;
          wr *= tono; wg *= tono; wb *= tono;
          wt = .92;
        }
        // texture: fine grain and medium blotches, like map paper
        const rx = wx * .8 - wz * .6, rz = wx * .6 + wz * .8;   // rotated, so the grid is not visible
        const grano = mmNoise(rx / 11, rz / 11);
        const mancha = mmNoise(rx / 26, rz / 26);
        const tex = .955 + .055 * grano + .045 * mancha + (Math.random() - .5) * .05;
        c = [c[0] * tex, c[1] * tex, c[2] * tex];
        if(wt > 0){
          const w = Math.min(1, wt);
          c = [c[0]*(1-w) + (wr/wt)*w, c[1]*(1-w) + (wg/wt)*w, c[2]*(1-w) + (wb/wt)*w];
        } else {
          const lum = c[0]*.299 + c[1]*.587 + c[2]*.114;
          c = [c[0]*.45 + lum*.55, c[1]*.45 + lum*.55, c[2]*.45 + lum*.55];
        }
        const o = i2 * 4;
        px[o] = c[0]; px[o+1] = c[1]; px[o+2] = c[2]; px[o+3] = 255;
      }
    }
    if(y < MM_N){ requestAnimationFrame(banda); return; }
    mmSombra(px, alto);
    mmVectores(px);
    MMB.listo = true;
  };
  requestAnimationFrame(banda);
}

/* --- relief shading + contour lines every 2 m --- */
function mmSombra(px, alto){
  const az = 315 * Math.PI / 180, alt = 42 * Math.PI / 180;
  const lx = Math.cos(alt) * Math.cos(az), ly = Math.cos(alt) * Math.sin(az), lz = Math.sin(alt);
  const paso = MM_SPAN / MM_N;
  for(let y = 1; y < MM_N - 1; y++){
    for(let x = 1; x < MM_N - 1; x++){
      const i = y * MM_N + x;
      const dz = (alto[i + MM_N] - alto[i - MM_N]) / (2 * paso);
      const dx = (alto[i + 1] - alto[i - 1]) / (2 * paso);
      // surface normal
      const nx = -dx, ny = -dz, nz = 1;
      const len = Math.hypot(nx, ny, nz) || 1;
      let luz = (nx*lx + ny*ly + nz*lz) / len;
      luz = .55 + .45 * Math.max(0, luz);
      const o = i * 4;
      px[o] *= luz; px[o+1] *= luz; px[o+2] *= luz;
    }
  }
}

/* --- river, towns, territories, castle and plaza --- */
function mmVectores(){
  const m = MM_N / MM_SPAN;
  const P = (x, z)=> [ (x - MM_X0) * m, (z - MM_Z0) * m ];
  const c = document.createElement('canvas'); c.width = c.height = MM_N;
  const g = c.getContext('2d');
  g.putImageData(MMB.img, 0, 0);

  // river: wide channel and a thin water line
  if(typeof RIVER_PTS !== 'undefined'){
    const traza = (w, col)=>{
      g.beginPath();
      RIVER_PTS.forEach((p, i)=>{ const q = P(p[0], p[1]); i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); });
      g.lineWidth = w; g.strokeStyle = col; g.lineJoin = 'round'; g.lineCap = 'round'; g.stroke();
    };
    traza(13 * m, 'rgba(58,104,120,.75)');
    traza(9 * m, 'rgba(96,146,166,.9)');
    traza(2.4 * m, 'rgba(150,196,214,.95)');
  }
  // creature territories
  // inns: the walled compound, drawn as a village and not as a circle
  INNS.forEach(p=>{
    const q = P(p.x, p.z);
    const r = Math.max(4, 13 * m);
    g.fillStyle = 'rgba(58,44,26,.28)';
    g.fillRect(q[0]-r, q[1]-r, r*2, r*2);
    g.strokeStyle = 'rgba(255,226,160,.85)'; g.lineWidth = Math.max(1.2, 1.6*m);
    g.strokeRect(q[0]-r, q[1]-r, r*2, r*2);
    // roofs: three building blobs
    g.fillStyle = 'rgba(60,44,24,.75)';
    const b = Math.max(1.4, 3.4*m);
    g.fillRect(q[0]-r*.55, q[1]-r*.55, b*2, b*2);
    g.fillRect(q[0]+r*.05, q[1]-r*.15, b*2, b*2);
    g.fillRect(q[0]-r*.30, q[1]+r*.30, b*2, b*2);
  });
  // cobbled plaza: it is square, so it is drawn square
  if(typeof PLAZA_R !== 'undefined'){
    const q = P(0, 0), r = PLAZA_R * m;
    g.fillStyle = 'rgba(214,206,186,.30)';
    g.fillRect(q[0]-r, q[1]-r, r*2, r*2);
    g.strokeStyle = 'rgba(235,229,214,.75)'; g.lineWidth = Math.max(1, 1.4*m);
    g.strokeRect(q[0]-r, q[1]-r, r*2, r*2);
  }
  MMB.contornos = c;
}

/* --- keep the view inside the baked map --- */
function mmClamp(){
  const hw = mm.W / (2 * mm.esc), hh = mm.H / (2 * mm.esc);
  const x0 = MM_X0 + hw, x1 = MM_X0 + MM_SPAN - hw;
  const z0 = MM_Z0 + hh, z1 = MM_Z0 + MM_SPAN - hh;
  mm.cx = (x0 > x1) ? MM_X0 + MM_SPAN/2 : Math.max(x0, Math.min(x1, mm.cx));
  mm.cz = (z0 > z1) ? MM_Z0 + MM_SPAN/2 : Math.max(z0, Math.min(z1, mm.cz));
}

/* --- on-screen contour lines: drawn as vectors, so zooming does not
   pixelates. They are recomputed only when the view really changes. --- */
let curvasCache = null;
function mmCurvas(g, W, H){
  const ahora = performance.now();
  if(curvasCache && curvasCache.W === W && curvasCache.H === H &&
     Math.abs(curvasCache.esc - mm.esc) < mm.esc * .002 &&
     Math.abs(curvasCache.cx - mm.cx) < 6 && Math.abs(curvasCache.cz - mm.cz) < 6 &&
     ahora - curvasCache.t < 600){
    g.drawImage(curvasCache.cv, 0, 0, W, H);
    return;
  }
  const cv = document.createElement('canvas');
  cv.width = Math.round(W * mm.dpr); cv.height = Math.round(H * mm.dpr);
  const cg = cv.getContext('2d');
  cg.setTransform(mm.dpr, 0, 0, mm.dpr, 0, 0);
  cg.lineCap = 'round';

  const S = Math.max(3, Math.round(4 / Math.max(.6, mm.zoom * .5)));   // px between samples
  const nx = Math.ceil((W + S) / S), nz = Math.ceil((H + S) / S);
  const A = new Float32Array(nx * nz);
  const dw = S / mm.esc;
  const wx0 = mm.cx - W / (2 * mm.esc), wz0 = mm.cz - H / (2 * mm.esc);
  for(let j = 0; j < nz; j++){
    const wz = wz0 + j * dw;
    for(let i = 0; i < nx; i++) A[j * nx + i] = h(wx0 + i * dw, wz);
  }
  cg.lineWidth = 1;
  // the interval adapts to zoom: if the lines fell closer than ~6 px they
  // pile up into a mesh, so they are spaced out
  const pasoM = Math.max(2, Math.ceil((6 / mm.esc) / 2) * 2);
  const maestraCada = pasoM * 5;
  for(let j = 0; j < nz - 1; j++){
    for(let i = 0; i < nx - 1; i++){
      const a = A[j*nx+i], b = A[j*nx+i+1], c = A[(j+1)*nx+i], d = A[(j+1)*nx+i+1];
      const mn = Math.min(a, b, c, d), mx = Math.max(a, b, c, d);
      if(mx - mn > 12) continue;                       // too vertical: skipped
      const x1 = i*S, y1 = j*S, x2 = (i+1)*S, y2 = (j+1)*S;
      for(let L = Math.ceil(mn / pasoM) * pasoM; L <= mx; L += pasoM){
        const pts = [];
        const inter = (h1, h2, ax, az, bx, bz)=>{
          const t = (L - h1) / (h2 - h1 || 1e-6);
          return [ax + (bx-ax)*t, az + (bz-az)*t];
        };
        if((a < L) !== (b < L)) pts.push(inter(a, b, x1, y1, x2, y1));
        if((b < L) !== (d < L)) pts.push(inter(b, d, x2, y1, x2, y2));
        if((c < L) !== (d < L)) pts.push(inter(c, d, x1, y2, x2, y2));
        if((a < L) !== (c < L)) pts.push(inter(a, c, x1, y1, x1, y2));
        if(pts.length < 2) continue;
        const maestra = (L % maestraCada === 0);
        cg.strokeStyle = maestra ? 'rgba(88,95,78,.40)' : 'rgba(88,95,78,.18)';
        cg.beginPath(); cg.moveTo(pts[0][0], pts[0][1]); cg.lineTo(pts[1][0], pts[1][1]); cg.stroke();
      }
    }
  }
  curvasCache = { cv, W, H, esc: mm.esc, cx: mm.cx, cz: mm.cz, t: ahora };
  g.drawImage(cv, 0, 0, W, H);
}

/* --- world -> panel pixel projection --- */
function mmA(x, z){
  return [ (x - mm.cx) * mm.esc + mm.W / 2, (z - mm.cz) * mm.esc + mm.H / 2 ];
}
function mmEscalaBonita(){
  const objetivo = mm.esc * 90;                 // ~90 m reference
  const ops = [10, 20, 25, 50, 100, 200, 250, 500, 1000];
  let mejor = ops[0], dif = 1e9;
  ops.forEach(v=>{ const d = Math.abs(v * mm.esc - objetivo); if(d < dif){ dif = d; mejor = v; } });
  return mejor;
}

function mmDibujar(){
  if(!MMB.llamado && mundoListo && jugando) mmHornear();
  if(!mm.W) mmMedir();
  if(mini.clientWidth !== mm.W || mini.clientHeight !== mm.H) mmMedir();
  mmLeyendaMarca();
  const g = mmctx, W = mm.W, H = mm.H;
  g.setTransform(mm.dpr, 0, 0, mm.dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  const RADIO = Math.min(W, H) / 2;
  g.save();
  g.beginPath(); g.arc(W / 2, H / 2, RADIO, 0, Math.PI * 2); g.clip();
  g.fillStyle = '#0b0f0b'; g.fillRect(0, 0, W, H);

  if(mm.siguiendo){ mm.cx = me.pos.x; mm.cz = me.pos.z; }
  mmClamp();

  if(MMB.listo && MMB.contornos){
    // the baked map, scaled with the zoom
    const esc = mm.esc, k = MM_SPAN / MM_N;          // metres per baked pixel
    const [ox, oy] = mmA(MM_X0, MM_Z0);
    g.imageSmoothingEnabled = true;
    g.drawImage(MMB.contornos, ox, oy, MM_SPAN * esc, MM_SPAN * esc);
  } else {
    g.fillStyle = '#12180f'; g.fillRect(0, 0, W, H);
    g.fillStyle = '#cfd8c8'; g.font = '10px monospace';
    g.fillText('levantando el mapa…', 8, H - 12);
  }

  if(MMB.listo) mmCurvas(g, W, H);

  // a very faint 100 m grid when zoomed in
  if(mm.esc > .5){
    g.strokeStyle = 'rgba(255,255,255,.06)'; g.lineWidth = 1;
    const paso = 100;
    const x0 = Math.floor((mm.cx - W/(2*mm.esc)) / paso) * paso;
    const z0 = Math.floor((mm.cz - H/(2*mm.esc)) / paso) * paso;
    for(let x = x0; x < mm.cx + W/(2*mm.esc); x += paso){
      const [px2] = mmA(x, 0);
      g.beginPath(); g.moveTo(px2, 0); g.lineTo(px2, H); g.stroke();
    }
    for(let z = z0; z < mm.cz + H/(2*mm.esc); z += paso){
      const [, py2] = mmA(0, z);
      g.beginPath(); g.moveTo(0, py2); g.lineTo(W, py2); g.stroke();
    }
  }

  const k = Math.max(.62, Math.min(1, W / 420));      // in the small panel, thinner marks
  // inns
  INNS.forEach(p=>{
    const [x, y] = mmA(p.x, p.z);
    const r = 4.5 * k;
    g.beginPath(); g.moveTo(x, y-r); g.lineTo(x+r, y); g.lineTo(x, y+r); g.lineTo(x-r, y);
    g.closePath();
    g.fillStyle = (p.zone === 0 && G.lvl < 5) ? 'rgba(255,212,121,.35)' : '#ffd479';
    g.fill(); g.strokeStyle = 'rgba(60,40,10,.85)'; g.lineWidth = 1; g.stroke();
  });
  // the inn under the cursor is highlighted
  if(typeof mm.hoverInn === 'number' && mm.hoverInn >= 0 && INNS[mm.hoverInn]){
    const p2 = INNS[mm.hoverInn];
    const [x, y] = mmA(p2.x, p2.z);
    g.beginPath(); g.arc(x, y, 9 * k, 0, Math.PI*2);
    g.strokeStyle = 'rgba(255,212,121,.95)'; g.lineWidth = 1.6;
    g.stroke();
  }
  // castle
  {
    const [x, y] = mmA(0, 0);
    const r = 4 * k;
    g.fillStyle = '#efe9d8'; g.fillRect(x-r, y-r, r*2, r*2);
    g.strokeStyle = '#6d6350'; g.lineWidth = 1; g.strokeRect(x-r, y-r, r*2, r*2);
  }
  // creature territories: only when there is zoom to read them
  if(mm.esc > .62 && typeof TERRITORIOS !== 'undefined'){
    Object.keys(TERRITORIOS).forEach(dom=>{
      TERRITORIOS[dom].forEach(t=>{
        const poly = t[5]; if(!poly || poly.length < 3) return;
        g.beginPath();
        poly.forEach((p, i)=>{ const q = mmA(p[0], p[1]); i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]); });
        g.closePath();
        g.strokeStyle = t[2] ? 'rgba(255,170,96,.55)' : 'rgba(255,238,196,.34)';
        g.lineWidth = t[2] ? 1.8 : 1;
        g.setLineDash(t[2] ? [5, 4] : []);
        g.stroke(); g.setLineDash([]);
      });
    });
  }

  // loaded creatures
  if(jugando) mobs.forEach(m=>{
    if(m.dead || !m.g.parent) return;
    const [x, y] = mmA(m.g.position.x, m.g.position.z);
    if(x < -8 || y < -8 || x > W+8 || y > H+8) return;
    const rr = (m.boss ? 4.6 : 3.1) * k;
    g.beginPath(); g.arc(x, y, rr, 0, Math.PI*2);
    g.fillStyle = '#e5342a';                       // all enemies, in red
    g.fill();
    const anillo = m.aggro ? Math.min(1, mm.esc * 1.4) : 0;
    g.beginPath(); g.arc(x, y, rr + 2.2 * k + anillo * 2, 0, Math.PI*2);
    g.strokeStyle = m.aggro ? 'rgba(255,214,120,.95)' : 'rgba(255,255,255,.55)';
    g.lineWidth = 1.2 * k + (m.boss ? .8 : 0);
    g.stroke();
  });
  // other players
  for(const [rid, pl] of remotos){
    if(!pl || !pl.pos) continue;
    const [x, y] = mmA(pl.pos.x, pl.pos.z);
    g.beginPath(); g.arc(x, y, 3.6 * k, 0, Math.PI*2);
    g.fillStyle = '#8fd6ff'; g.fill();
    g.strokeStyle = 'rgba(10,20,30,.85)'; g.lineWidth = 1; g.stroke();
  }
  // me: arrow towards where I look
  {
    const [x, y] = mmA(me.pos.x, me.pos.z);
    const ang = Math.atan2(-Math.cos(camYaw), -Math.sin(camYaw));   // camera heading
    g.beginPath(); g.arc(x, y, 5.5 * k, 0, Math.PI*2);
    g.fillStyle = 'rgba(255,255,255,.22)'; g.fill();
    g.save(); g.translate(x, y); g.rotate(ang);
    g.beginPath(); g.moveTo(7, 0); g.lineTo(-4.5, 4.6); g.lineTo(-2, 0); g.lineTo(-4.5, -4.6);
    g.closePath();
    g.fillStyle = '#ffffff'; g.fill();
    g.strokeStyle = 'rgba(0,0,0,.7)'; g.lineWidth = 1.2; g.stroke();
    g.restore();
  }

  // compass rose and scale (the N clears the zone plate that sits over the map top)
  g.fillStyle = 'rgba(240,236,220,.92)'; g.font = 'bold 11px monospace';
  g.textAlign = 'center'; g.fillText('N', W / 2, 30);
  g.beginPath(); g.moveTo(W/2, 34); g.lineTo(W/2, 44); g.strokeStyle = 'rgba(240,236,220,.55)';
  g.lineWidth = 1; g.stroke();
  if(W >= 300){                     // the scale bar does not fit in the small panel
    const esc = mmEscalaBonita(), ancho = esc * mm.esc;
    const bx = Math.round(W * .17), by = Math.round(H * .79);
    g.strokeStyle = 'rgba(240,236,220,.85)'; g.lineWidth = 2;
    g.beginPath(); g.moveTo(bx, by); g.lineTo(bx + ancho, by); g.stroke();
    g.beginPath(); g.moveTo(bx, by - 3); g.lineTo(bx, by + 3); g.moveTo(bx+ancho, by - 3); g.lineTo(bx+ancho, by + 3); g.stroke();
    g.font = '10px monospace'; g.textAlign = 'left';
    g.fillStyle = 'rgba(240,236,220,.9)';
    g.fillText(esc + ' m', bx + 2, by - 6);
  }

  // the domain under the cursor lights up and tells its name
  if(typeof mm.hoverZona === 'number' && mm.hoverZona >= 0 && mm.hover){
    // the whole region lights up as it is, not a circle around the centre
    g.imageSmoothingEnabled = true;
    g.imageSmoothingQuality = 'high';
    g.drawImage(mmMascara(mm.hoverZona, W, H), 0, 0, W, H);

  }

  // labels: only in the big view, otherwise they pile up
  if(mini.classList.contains('big')){
    g.textAlign = 'center';
    const puestos = [];
    const choca = (x, y, w, h)=> puestos.some(r=> Math.abs(r[0]-x) < (r[2]+w)/2 && Math.abs(r[1]-y) < (r[3]+h)/2);
    const letrero = (txt, x, y, px, col, borde, sombra)=>{
      const w = txt.length * px * .62, h = px + 4;
      let yy = y;
      if(choca(x, y, w, h)){
        if(!choca(x, y + 14, w, h)) yy = y + 14;
        else if(!choca(x, y - 14, w, h)) yy = y - 14;
        else return false;
      }
      y = yy;
      puestos.push([x, y, w, h]);
      g.font = 'bold ' + px + 'px monospace';
      g.lineWidth = 3; g.strokeStyle = sombra; g.strokeText(txt, x, y);
      g.fillStyle = col; g.fillText(txt, x, y);
      if(borde){ g.strokeStyle = borde; g.lineWidth = 1; g.strokeText(txt, x, y); }
      return true;
    };
    // and then the inns, only when there is room (at full view they do not fit)
    if(mm.esc > .44) INNS.forEach(p=>{
      const [x, y] = mmA(p.x, p.z);
      if(x < -60 || y < -20 || x > W+60 || y > H+20) return;
      letrero(p.nombre || ('P' + p.zone), x, y - 10, 10, 'rgba(255,226,160,.98)', null, 'rgba(12,16,10,.85)');
    });
    g.textAlign = 'start';
  }

  g.restore();

  // footer: zone and controls hint
  const zn = (typeof zonaAt === 'function') ? zonaAt(me.pos.x, me.pos.z) : null;
  mmPie.textContent = mini.classList.contains('big')
    ? 'rueda · arrastra · M'
    : '';
  g.textAlign = 'start';
}

const mmLey = document.createElement('div');
mmLey.id = 'mmLeyenda';
document.body.appendChild(mmLey);
function mmLeyendaPos(){
  const r = mini.getBoundingClientRect();
  mmLey.style.top = Math.round(r.bottom + 6) + 'px';
  mmLey.style.left = Math.round(r.left + r.width / 2) + 'px';
}
/* a single line, glued to the map and only while you point at a zone */
function mmLeyendaMarca(){
  let clave = null, txt = null;
  if(typeof mm.hoverInn === 'number' && mm.hoverInn >= 0 && INNS[mm.hoverInn]){
    const p2 = INNS[mm.hoverInn];
    clave = 'inn' + mm.hoverInn;
    const nom = p2.nombre || ('Posada ' + p2.id);
    txt = '<i style="background:#ffd479;border-radius:2px"></i><span>' + nom + '</span>';
  } else {
    const i = mm.hoverZona;
    // the domain index doubles as the ZONES index (ZONES runs D1..D5 in order), so the same
    // number drives the glyph, the hatch and the name; pintarZona derives it from the 'D<n>' label
    if(typeof i === 'number' && i >= 0 && ZONES[i]){
      const z = ZONES[i];
      clave = 'zona' + i;
      // the glyph rides with the name: shape plus label, not only the biome colour
      txt = glifoDom(i, (z.ground && z.ground[1]) || z.accent || '#888', 9) +
            '<span>' + (z.dom || '') + '</span>';
    }
  }
  if(!txt){ mmLey.classList.remove('on'); return; }
  if(mmLey.dataset.i !== clave){ mmLey.innerHTML = txt; mmLey.dataset.i = clave; }
  mmLey.classList.add('on');
  mmLeyendaPos();
}

try { window.__dbg.mm = mm; window.__dbg.zonas = { idx: dominioIdx, mezcla: dominioMezcla, ZONES }; window.__dbg.inns = INNS; } catch(e) {}

/* --- mask of a region: pixels that really belong to that domain --- */
let mascCache = null;
function mmMascara(idx, W, H){
  const N = 288;
  if(mascCache && mascCache.idx === idx && mascCache.W === W && mascCache.H === H &&
     Math.abs(mascCache.esc - mm.esc) < mm.esc * .01 &&
     Math.abs(mascCache.cx - mm.cx) < 8 && Math.abs(mascCache.cz - mm.cz) < 8) return mascCache.cv;
  const cv = document.createElement('canvas'); cv.width = cv.height = N;
  const g2 = cv.getContext('2d');
  const img = g2.createImageData(N, N), d = img.data;
  const anchoW = W / mm.esc, altoW = H / mm.esc;
  for(let y = 0; y < N; y++){
    const wz = mm.cz + (y / (N - 1) - .5) * altoW;
    for(let x = 0; x < N; x++){
      const wx = mm.cx + (x / (N - 1) - .5) * anchoW;
      const o = (y * N + x) * 4;
      // soft alpha: the domain blend band itself acts as the gradient,
      // so the highlight edge has no steps
      let dentro = 0;
      if(typeof dominioMezcla === 'function'){
        const m = dominioMezcla(wx, wz);
        if(m[0] === idx) dentro = m[2];
        else if(m[1] === idx) dentro = 1 - m[2];
      }
      const alfa = dentro * dentro * (3 - 2 * dentro);      // smoothstep
      d[o] = 255; d[o+1] = 246; d[o+2] = 214;
      d[o+3] = Math.round(alfa * 92);
    }
  }
  g2.putImageData(img, 0, 0);
  mascCache = { cv, idx, W, H, esc: mm.esc, cx: mm.cx, cz: mm.cz };
  return cv;
}

/* --- which domain is under the cursor --- */
function mmZonaEn(x, z){
  return (typeof dominioIdx === 'function') ? dominioIdx(x, z) : -1;
}
mini.addEventListener('pointermove', e=>{
  if(mm.arrastrando){ mm.hoverZona = -1; return; }
  const r = mini.getBoundingClientRect();
  const px2 = e.clientX - r.left, py2 = e.clientY - r.top;
  mm.hover = { x: px2, y: py2 };
  const wx2 = mm.cx + (px2 - r.width/2) / mm.esc;
  const wz2 = mm.cz + (py2 - r.height/2) / mm.esc;
  mm.hoverZona = mmZonaEn(wx2, wz2);
  // is there an inn right under the finger? (threshold in metres, but never under 9 px)
  const radio = Math.max(12, 9 / mm.esc);
  mm.hoverInn = -1;
  let bd = 1e9;
  INNS.forEach((p2, i)=>{
    const d2 = Math.hypot(wx2 - p2.x, wz2 - p2.z);
    if(d2 < radio && d2 < bd){ bd = d2; mm.hoverInn = i; }
  });
});
mini.addEventListener('pointerleave', ()=>{ mm.hover = null; mm.hoverZona = -1; mm.hoverInn = -1; });

/* --- controls --- */
mmMedir();
addEventListener('resize', ()=>{ mmMedir(); });
new ResizeObserver(()=>{ const w = mini.getBoundingClientRect().width;
  if(Math.abs(w - mm.W) > 1){ mmMedir(); } }).observe(mini);

mini.addEventListener('wheel', e=>{
  e.preventDefault();
  const r = mini.getBoundingClientRect();
  const mx = e.clientX - r.left - r.width/2, my = e.clientY - r.top - r.height/2;
  const antes = mm.esc;
  const zmax = mm.escTope / mm.escMin;
  mm.zoom = Math.max(1, Math.min(zmax, mm.zoom * (e.deltaY < 0 ? 1.18 : 1/1.18)));
  mm.esc = mm.escMin * mm.zoom;
  if(typeof mmLeyendaPos === 'function') mmLeyendaPos();
  // the point under the cursor stays still
  if(mm.esc > mm.escMin * 1.001){
    mm.cx += -mx / antes + mx / mm.esc;
    mm.cz += -my / antes + my / mm.esc;
    mm.siguiendo = (mm.zoom <= 1.02);
  }
  if(Math.abs(mm.zoom - 1) < .04){ mm.siguiendo = true; }
  mmClamp();
}, {passive:false});

mini.addEventListener('pointerdown', e=>{
  if(e.target.classList.contains('mmbtn')) return;
  mm.arrastrando = true; mm.siguiendo = false;
  mm.x0 = e.clientX; mm.z0 = e.clientY;
  mini.style.cursor = 'grabbing';
  mini.setPointerCapture?.(e.pointerId);
});
addEventListener('pointerup', ()=>{ mm.arrastrando = false; mini.style.cursor = 'grab'; });
addEventListener('pointermove', e=>{
  if(!mm.arrastrando) return;
  mm.cx -= (e.clientX - mm.x0) / mm.esc;
  mm.cz -= (e.clientY - mm.z0) / mm.esc;
  mm.x0 = e.clientX; mm.z0 = e.clientY;
  mmClamp();
});
mmbCen.onclick = ()=>{ mm.siguiendo = true; mm.cx = me.pos.x; mm.cz = me.pos.z; };
const mmAlternar = ()=>{
  mini.classList.toggle('big');
  mm.zoom = 1; mm.siguiendo = true;
  mmMedir();
  if(!mini.classList.contains('big')){ mm.cx = me.pos.x; mm.cz = me.pos.z; }
};
mmbBig.onclick = mmAlternar;
addEventListener('keydown', e=>{
  if(e.target && /input|textarea|select/i.test(e.target.tagName)) return;
  if(e.code === 'KeyM' && jugando){ mmAlternar(); }
});
"""

FRAME_VIEJO = """  // minimap: the whole map, always
  players.forEach((pl,i)=> mmAt(dots[i], pl.pos.x, pl.pos.z));
  mmAt(castleDot, 0, 0);
  INNS.forEach((p,i)=>{
    mmAt(innDots[i], p.x, p.z);
    innDots[i].style.display = (p.zone === 0 && G.lvl < 5) ? 'none' : 'block';
  });
  if (jugando) mobs.forEach(m=>{
    if(!m.mm) m.mm = makeDot('#ff9a8a', 4);
    mmAt(m.mm, m.g.position.x, m.g.position.z);
    m.mm.style.display = (m.g.parent && !m.dead) ? 'block' : 'none';
  })"""

FRAME_NUEVO = """  // relief minimap
  mmDibujar();"""


def apply(out):
    assert CSS_VIEJO in out, "minimap CSS anchor"
    out = out.replace(CSS_VIEJO, CSS_NUEVO, 1)

    i = out.find(JS_VIEJO_INI)
    assert i > 0, "ancla bloque minimapa"
    j = out.find(JS_VIEJO_FIN, i)
    assert j > 0, "end of the minimap block"
    j += len(JS_VIEJO_FIN)
    out = out[:i] + JS_NUEVO.strip() + out[j:]

    assert FRAME_VIEJO in out, "minimap loop anchor"
    out = out.replace(FRAME_VIEJO, FRAME_NUEVO, 1)
    return out


def post_patch(out):
    return out

/**
 * First-minute tests for the client half of [P1#24].
 *
 * The onboarding lives inside tools/first_minute_patch.py as the `JS` payload
 * literal. This harness extracts it, runs it against stubs of the world
 * (player, creatures, refuge towns, terrain, the DOM nodes it paints) and drives
 * the three things the funnel depends on:
 *
 *   1. the guided first creature exists, outside the refuge, a one-question one,
 *      and it comes back when the player walks away — "first creature < 20 s
 *      playing normally" is this, not a coin flip every 120-200 m;
 *   2. the objective on the HUD lives exactly as long as the first victory is
 *      missing, and the first fight is explained until one is won;
 *   3. failing is spelled out where it is read, and the artifact carries the
 *      anchors that put every piece in the page.
 *
 * Run: node tools/test_first_minute.mjs
 */
import { readFileSync } from "node:fs";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const py = readFileSync(join(here, "first_minute_patch.py"), "utf8");

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`first_minute_patch.py: block "${name}" not found`);
  return m[2];
}

const TOWN_R = 30;
const INNS = [{ x: 0, z: 0 }];        // the inn the player wakes next to
const SPAWN = { x: 4, z: 9 };         // 9.8 m from it: inside the refuge

const PREAMBLE = `
/* ---- the world, as small as the payload needs it ---- */
globalThis.window = globalThis;      // the payload writes window.__fm
const TOWN_R = ${TOWN_R};
const INNS = [{ x: 0, z: 0 }];
const enCiudad = (x, z) => INNS.some(p => Math.hypot(p.x - x, p.z - z) < TOWN_R);
const h = (x, z) => (isFinite(x) && isFinite(z) ? 0 : NaN);
let COLISIONES = [];
const colisiona = (x, z) => COLISIONES.some(c => Math.hypot(c.x - x, c.z - z) < c.r);
/* the game's own point-in-polygon (ray casting), copied so the cell checks mean
   the same thing here as in the page */
const enPoligono = (x, z, poly) => {
  let c = false;
  for (let i = 0, n = poly.length; i < n; i++) {
    const x1 = poly[i][0], z1 = poly[i][1], x2 = poly[(i + 1) % n][0], z2 = poly[(i + 1) % n][1];
    if (((z1 > z) !== (z2 > z)) && (x < (x2 - x1) * (z - z1) / (z2 - z1) + x1)) c = !c;
  }
  return c;
};
const me = { nombre: 'tester', pos: { x: ${SPAWN.x}, z: ${SPAWN.z} } };
const scene = { children: [], add(o) { this.children.push(o); } };
class RingGeometry { constructor(a, b, n) { this.a = a; this.b = b; this.n = n; } }
class MeshBasicMaterial { constructor(o) { Object.assign(this, o || {}); } }
class Mesh {
  constructor(geo, mat) { this.geo = geo; this.mat = mat; this.visible = false;
    this.rotation = { x: 0, y: 0, z: 0 }; this.position = { x: 0, y: 0, z: 0 }; }
}
const THREE = { RingGeometry, MeshBasicMaterial, Mesh, DoubleSide: 2 };
const MON_GLTF = {};
let NEXT_MODEL = 'lobo';
/* crearMob: the real one gives up in silence when the model is missing */
const mobs = [];
function crearMob(d) {
  if (!MON_GLTF[d.id]) return;
  const m = {
    id: d.id, zone: d.zone, boss: !!d.boss, dead: false, aggro: false, cool: 0,
    talla: d.h, poly: d.poly, qs: d.h >= 4 ? 3 : d.h >= 2.4 ? 2 : 1,
    name: d.id, target: null, sospecha: 0, aviso: false,
    pos: { x: d.x, z: d.z, set(x, y, z) { this.x = x; this.z = z; } },
    g: { position: { set(x, y, z) { this.x = x; this.y = y; this.z = z; } } },
  };
  mobs.push(m);
  return m;
}
/* the zone as the player finds it: one territory creature with its model loaded.
   That is what the guide borrows its species from (the real game has ~36). */
function poblar() {
  MON_GLTF[NEXT_MODEL] = { scene: {} };
  crearMob({ zone: { id: 1 }, id: NEXT_MODEL, boss: false, x: 300, z: 0, h: 2.0,
             poly: [[250, -60], [350, -60], [350, 60], [250, 60]], sinLinea: true });
}
/* ---- the DOM nodes the payload paints ---- */
function nodo(id) {
  const clases = new Set();
  return {
    id, textContent: '', clases,
    classList: {
      add: c => clases.add(c), remove: c => clases.delete(c),
      toggle: (c, on) => { if (on === undefined) { clases.has(c) ? clases.delete(c) : clases.add(c); }
                           else if (on) clases.add(c); else clases.delete(c); },
      contains: c => clases.has(c),
    },
  };
}
const NODOS = (globalThis.NODOS = globalThis.NODOS || {});
globalThis.document = {
  getElementById: id => (NODOS[id] = NODOS[id] || nodo(id)),
};
/* ---- the rest of the page ---- */
const __store = (globalThis.__STORE = globalThis.__STORE || new Map());
globalThis.localStorage = {
  getItem: k => (__store.has(k) ? __store.get(k) : null),
  setItem: (k, v) => { __store.set(k, String(v)); },
  removeItem: k => { __store.delete(k); },
};
globalThis.__TOASTS = [];
const toast2 = t => globalThis.__TOASTS.push(t);
let jugando = true;
let tiendaAbierta = false;
const G = { inDuel: false, dead: false };
`;

const EXPORTS = `
export { FM, fmEntrar, fmTick, fmColocar, fmFinDuelo, fmPrimerDuelo, fmHUD,
         fmEspecie, fmPunto, fmGano, fmDistGuia, fmAcercar };
export const world = { me, mobs, MON_GLTF, INNS, NODOS, G, poblar, enPoligono,
  setJugando: v => { jugando = v; }, setTienda: v => { tiendaAbierta = v; },
  setColisiones: v => { COLISIONES = v; } };
`;

const dir = mkdtempSync(join(tmpdir(), "first-minute-"));
const payloadSrc = PREAMBLE + "\n" + block("JS") + "\n" + EXPORTS + "\n";

/* a clock the harness moves by hand: the payload measures "how long to..." */
const realNow = performance.now.bind(performance);
let nowOff = 0;
performance.now = () => realNow() + nowOff;
const advance = (ms) => { nowOff += ms; };

let fresh = 0;
async function page() {
  const copy = join(dir, `payload-${++fresh}.mjs`);
  writeFileSync(copy, payloadSrc);
  nowOff = 0;
  globalThis.__TOASTS = [];
  globalThis.NODOS = {};              // fresh DOM for every page load
  (globalThis.__STORE = globalThis.__STORE || new Map()).clear();
  return import(pathToFileURL(copy).href);
}

/** A seeded Math.random so placements are reproducible. */
function sembrar(semilla) {
  let s = semilla;
  Math.random = () => {
    s = (s * 1103515245 + 12345) % 2147483648;
    return s / 2147483648;
  };
}

/** One tick of the game loop. */
const tick = (m, dt = 1 / 60) => m.fmTick(dt);

await test("entering the kingdom arms the objective at the inn", async () => {
  const m = await page();
  m.world.poblar();
  m.fmEntrar();
  const obj = m.world.NODOS["fmObj"];
  assert.ok(obj.classList.contains("on"), "the objective is visible on entry");
  assert.ok(obj.classList.contains("uno"), "inside the refuge it asks to leave the inn");
  assert.ok(Math.abs(m.FM.t0 - realNow()) < 50, "the stopwatch starts on entry");
  assert.equal(m.FM.creada, -1);
});

await test("the guided creature appears outside the refuge, one question", async () => {
  const m = await page();
  sembrar(7);
  m.world.poblar();
  m.fmEntrar();
  advance(1200);
  tick(m);
  const g = m.FM.guia;
  assert.ok(g, "the guide exists after a tick");
  assert.equal(g.guia, true);
  assert.equal(g.qs, 1, "a one-question creature: the first fight is short");
  assert.equal(g.efimero, true, "it does not respawn like a territory creature");
  assert.ok(g.poly && g.poly.length === 8, "it has its own cell, big enough to follow");
  const d = Math.hypot(g.pos.x - m.world.me.pos.x, g.pos.z - m.world.me.pos.z);
  assert.ok(d >= 16 && d <= 62, `placed a short walk away (got ${d.toFixed(1)} m)`);
  assert.equal(m.world.INNS.some(p => Math.hypot(p.x - g.pos.x, p.z - g.pos.z) < TOWN_R),
    false, "never inside the refuge: there it could not attack");
  assert.ok(m.FM.creada >= 0, "the moment is measured, not guessed");
  assert.ok(m.FM.anillo && m.FM.anillo.visible, "the mark on the ground is on");
});

await test("the guide follows a player who walks away, so 20 s is not a lottery", async () => {
  const m = await page();
  sembrar(11);
  m.world.poblar();
  m.fmEntrar();
  advance(1000);
  tick(m);
  const primero = m.FM.guia;
  // the player walks 120 m past it, outside the refuge and in the same zone
  m.world.me.pos.x += 120; m.world.me.pos.z += 40;
  advance(2000);
  tick(m);
  assert.ok(m.FM.guia, "still there");
  const d = Math.hypot(m.FM.guia.pos.x - m.world.me.pos.x, m.FM.guia.pos.z - m.world.me.pos.z);
  assert.ok(d <= 46, `re-placed within reach (got ${d.toFixed(1)} m)`);
  assert.equal(m.world.mobs.filter(x => x.guia).length, 1,
    "it is moved, not cloned: one guide at a time");
  assert.equal(m.FM.guia, primero);
});

await test("a creature the model cannot build is not a ghost", async () => {
  const m = await page();
  m.fmEntrar();
  advance(1200);
  tick(m);                       // MON_GLTF is empty: crearMob gives up
  assert.equal(m.FM.guia, null, "no silent half-creature");
  assert.equal(m.world.mobs.length, 0);
  assert.ok(m.world.NODOS["fmObj"].classList.contains("on"),
    "the objective stays: the player is not left without a goal");
  // the model arrives a second later: the next tick places it
  m.world.poblar();
  advance(1200);
  tick(m);
  assert.ok(m.FM.guia, "the retry works once the model is loaded");
});

await test("the placement refuses refuge ground, even when that is all there is", async () => {
  const m = await page();
  m.world.poblar();
  // every point of this ring is inside the town: nothing may be placed there,
  // or the first creature could never attack (the refuge cancels aggro)
  assert.equal(m.fmPunto({ x: 0, z: 0 }, 2, 10), null);
  const fuera = m.fmPunto({ x: 0, z: 0 }, 31, 33);
  assert.ok(fuera, "just outside the border it does place one");
  assert.ok(Math.hypot(fuera.x, fuera.z) >= TOWN_R);
});

await test("a walking player gets the creature in front, not behind a faster chase", async () => {
  const m = await page();
  sembrar(19);
  m.world.poblar();
  m.world.me.pos.x = 80; m.world.me.pos.z = 0;   // open field, outside the refuge
  m.fmEntrar();
  // walking west: a chase of 2.4 m/s never catches 3.8 m/s, so the placement
  // has to be ahead of the walk
  assert.ok(m.fmColocar(false, { x: -1, z: 0 }), "placed");
  const g = m.FM.guia;
  const dx = g.pos.x - m.world.me.pos.x, dz = g.pos.z - m.world.me.pos.z;
  assert.ok(dx < 0, `ahead of the walk (dx=${dx.toFixed(1)}, dz=${dz.toFixed(1)})`);
  const d = Math.hypot(dx, dz);
  assert.ok(-dx / d >= Math.cos(0.56),
    `inside the forward cone (cos=${(-dx / d).toFixed(2)})`);
  assert.ok(d >= 16 && d <= 24, `and close enough to meet (${d.toFixed(1)} m)`);
  // the same placement without a heading spreads around the player
  assert.ok(m.fmColocar(false, null));
  assert.ok(m.FM.guia);
  const d2 = Math.hypot(m.FM.guia.pos.x - m.world.me.pos.x, m.FM.guia.pos.z - m.world.me.pos.z);
  assert.ok(d2 >= 16 && d2 <= 28, `standing still, the ring widens (${d2.toFixed(1)} m)`);
});

await test("the guide closes the distance instead of waiting at 20 m", async () => {
  const m = await page();
  sembrar(31);
  m.world.poblar();
  m.world.me.pos.x = 80; m.world.me.pos.z = 0;
  m.fmEntrar();
  m.fmColocar(false, null);
  const antes = m.fmDistGuia();
  for (let i = 0; i < 120; i++) tick(m);      // 2 s of game time
  const despues = m.fmDistGuia();
  assert.ok(despues < antes - 2,
    `it walks towards the player (${antes.toFixed(1)} -> ${despues.toFixed(1)} m)`);
  // and it never steps into the refuge to do it
  m.world.me.pos.x = 2; m.world.me.pos.z = 2;     // the player runs to the inn
  for (let i = 0; i < 240; i++) tick(m);
  const g = m.FM.guia;
  assert.ok(!g || Math.hypot(g.pos.x, g.pos.z) >= TOWN_R,
    "the guide stops at the refuge border");
});

await test("the guide keeps its cell around itself and never sulks while close", async () => {
  const m = await page();
  sembrar(37);
  m.world.poblar();
  m.world.me.pos.x = 80; m.world.me.pos.z = 0;
  m.fmEntrar();
  m.fmColocar(false, null);
  const g = m.FM.guia;
  g.cool = 6;                       // a give-up cooldown from the AI
  for (let i = 0; i < 60; i++) tick(m);
  assert.equal(g.cool, 0, "no cooldown stands between the player and the first fight");
  const dentro = m.world.enPoligono(g.pos.x, g.pos.z, g.poly);
  assert.equal(dentro, true, "its cell moved with it: the chase cannot be cut by a border");
  // the post-loss truce is untouched: the creature keeps its 25 s and its ground
  m.world.me.pos.x = g.pos.x + 30;
  g.cool = 25;
  const antesPos = g.pos.x;
  for (let i = 0; i < 10; i++) tick(m);
  assert.equal(g.cool, 25, "after a lost fight it still keeps its truce");
  assert.equal(g.pos.x, antesPos, "and it does not follow you through the truce");
  // a short AI cooldown, on the other hand, is not a reason to wait
  g.cool = 6;
  for (let i = 0; i < 5; i++) tick(m);
  assert.equal(g.cool, 0, "a give-up cooldown does not delay the fight");
});

await test("no placement ever lands in a town or in a collider", async () => {
  const m = await page();
  m.world.poblar();
  m.world.setColisiones([{ x: 40, z: 0, r: 12 }]);
  m.fmEntrar();
  for (const semilla of [3, 5, 9, 13, 21, 34]) {
    sembrar(semilla);
    advance(1000);
    tick(m);
    const g = m.FM.guia;
    assert.ok(g, "a guide is placed");
    const enPueblo = m.world.INNS.some(p => Math.hypot(p.x - g.pos.x, p.z - g.pos.z) < TOWN_R);
    assert.equal(enPueblo, false, `seed ${semilla}: outside the refuge`);
    const choque = m.world.me && Math.hypot(40 - g.pos.x, 0 - g.pos.z) < 12;
    assert.equal(choque, false, `seed ${semilla}: not inside a collider`);
    m.world.me.pos.x += 200;      // force the next placement
  }
});

await test("the objective points at the creature once the player is out", async () => {
  const m = await page();
  sembrar(17);
  m.world.poblar();
  m.fmEntrar();
  advance(1000);
  tick(m);
  m.world.me.pos.x = m.FM.guia.pos.x - 10;   // outside the refuge, 10 m from it
  m.world.me.pos.z = m.FM.guia.pos.z;
  advance(1000);
  tick(m);
  const obj = m.world.NODOS["fmObj"];
  assert.ok(obj.classList.contains("dos"), "outside the inn it asks for the fight");
  assert.equal(obj.classList.contains("uno"), false);
  const dist = m.world.NODOS["fmDist"];
  assert.equal(dist.textContent, "10", "with the distance in metres, live");
});

await test("winning the first creature closes the objective and persists it", async () => {
  const m = await page();
  sembrar(23);
  m.world.poblar();
  m.fmEntrar();
  advance(9000);
  tick(m);
  m.fmFinDuelo("mob", "gana");
  assert.equal(m.FM.gano, true);
  assert.equal(m.world.NODOS["fmObj"].classList.contains("on"), false,
    "the objective is gone after the first victory");
  assert.ok(globalThis.__TOASTS.join(" | ").includes("objetivo cumplido"));
  assert.ok(m.FM.duelo > 0, "the first-fight moment is recorded");
  assert.equal(m.FM.anillo.visible, false, "the mark is switched off");
  assert.equal(m.FM.guia.guia, false, "it goes back to being a normal creature");
  // a reload: the flag survives, the objective does not come back
  const m2 = await page();
  globalThis.localStorage.setItem("ccarf_fm_v1", JSON.stringify({ gano: true }));
  m2.fmEntrar();
  assert.equal(m2.FM.gano, true);
  assert.equal(m2.world.NODOS["fmObj"].classList.contains("on"), false);
});

await test("a mirror duel is not the objective, and it does not close it", async () => {
  const m = await page();
  m.world.poblar();
  m.fmEntrar();
  m.fmFinDuelo("pvp", "gana");
  assert.equal(m.FM.gano, false);
  assert.ok(m.world.NODOS["fmObj"].classList.contains("on"));
  assert.equal(m.FM.duelo, -1, "a mirror duel is not the first creature");
});

await test("the first fight is explained until one is won, and never for PvP", async () => {
  const m = await page();
  m.world.poblar();
  m.fmEntrar();
  m.fmPrimerDuelo("mob");
  assert.ok(m.world.NODOS["fmDuelo"].classList.contains("on"), "guided first fight");
  m.fmPrimerDuelo("pvp");
  assert.equal(m.world.NODOS["fmDuelo"].classList.contains("on"), false,
    "a mirror duel has its own rules");
  m.fmFinDuelo("mob", "gana");
  m.fmPrimerDuelo("mob");
  assert.equal(m.world.NODOS["fmDuelo"].classList.contains("on"), false,
    "once the creature falls, the explanation is gone");
});

await test("nothing happens while the game is paused, in a duel or dead", async () => {
  const m = await page();
  sembrar(29);
  m.world.poblar();
  m.fmEntrar();
  m.world.setJugando(false);
  advance(3000);
  tick(m);
  assert.equal(m.FM.guia, null, "not in the kingdom, no creature");
  m.world.setJugando(true);
  m.world.G.inDuel = true;
  advance(3000);
  tick(m);
  assert.equal(m.FM.guia, null, "a duel in progress is not interrupted");
  m.world.G.inDuel = false;
  m.world.G.dead = true;
  advance(3000);
  tick(m);
  assert.equal(m.FM.guia, null, "nobody is placed while the player is down");
  m.world.G.dead = false;
  m.world.setTienda(true);
  advance(3000);
  tick(m);
  assert.equal(m.FM.guia, null, "the shop is a pause too");
  m.world.setTienda(false);
  advance(3000);
  tick(m);
  assert.ok(m.FM.guia, "and it comes back when the game resumes");
});

/* ---- the artifact: every piece is really in the built page ---- */
const html = readFileSync(join(here, "..", "demo", "ccarf-arena-demo.html"), "utf8");
const build = readFileSync(join(here, "build_arena.py"), "utf8");
const count = (s) => html.split(s).length - 1;

await test("the built page carries the objective, the explanation and the price", () => {
  assert.equal(count('<div id="fmObj">'), 1);
  assert.equal(count('id="fmO1"'), 1);
  assert.equal(count('id="fmO2"'), 1);
  assert.equal(count('id="fmDist"'), 1);
  assert.equal(count('<div id="fmDuelo">'), 1, "the first fight is explained in the duel card");
  assert.match(html, /<div id="fmDuelo">[\s\S]{0,900}<div class="dtimer">/,
    "the explanation sits above the clock, inside the card");
  assert.equal(count('id="deathLose"'), 1);
  assert.match(html, /Pierdes la mitad de la vida y despiertas en la posada\./);
  assert.match(html, /Conservas la experiencia, los claudes y tu código\./);
});

await test("the hooks are wired once, where the game runs them", () => {
  assert.equal(count("fmTick(dt);"), 1, "one tick per frame");
  assert.match(html, /encuentrosTick\(dt\);\n  fmTick\(dt\);/);
  assert.equal(count("  fmEntrar();"), 1, "the clock starts on entering the kingdom");
  assert.match(html, /asegurarCodigo\(\);\n  fmEntrar\(\);/);
  assert.equal(count("  fmPrimerDuelo(kind);"), 1);
  assert.match(html, /pintarDuelo\(\);\n  fmPrimerDuelo\(kind\);\n  preguntar\(\);/);
  assert.equal(count("  fmFinDuelo(d.kind, res);"), 1);
  assert.match(html, /fmFinDuelo\(d\.kind, res\);\n  window\.__rev = \{ d, res \};/);
  assert.equal(count("const FM_KEY = 'ccarf_fm_v1';"), 1);
});

await test("the guided creature is the only one that can catch a walker", () => {
  assert.equal(count("(m.guia ? 4.6 : 2.4)"), 1,
    "the chase speed is per creature: wild ones keep 2.4");
  assert.equal(count("(m.boss ? 3.1 : 2.4)"), 0, "and no creature was left behind");
});

await test("the patch is in the build chain, after the milestones and before language", () => {
  assert.match(build, /import [^\n]*first_minute_patch[^\n]*/);
  const iMiles = build.indexOf("out = milestones_patch.apply(out)");
  const iFM = build.indexOf("out = first_minute_patch.apply(out)");
  const iLang = build.indexOf("out = language_patch.apply(out)");
  assert.ok(iMiles >= 0 && iFM > iMiles && iLang > iFM,
    `order: milestones (${iMiles}) -> first minute (${iFM}) -> language (${iLang})`);
});

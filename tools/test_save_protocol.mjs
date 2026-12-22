/**
 * Tests for the game's save code: retry protocol ([P0#8+#9]) and the versioned
 * payload with per-domain counters and a bounded `vencidos[]`
 * ([P1#26+#59·A7]).
 *
 * The save code lives inside tools/save_patch.py as the `JS` and `GATE_WIRING`
 * payload literals. This harness extracts them, runs them in a stubbed DOM with
 * a scripted fetch and drives the real functions. Run:
 * node tools/test_save_protocol.mjs
 *
 * Protocol:
 *   1. a second consecutive 409 is never mistaken for a success: the save
 *      stays dirty and the foreign rev is not adopted without a write;
 *   2. a real storage failure backs off instead of hot-retrying;
 *   3. the happy path still commits the rev only after a confirmed write.
 *
 * Payload v2:
 *   4. `migrar` takes a v1 payload with no counters to v2 without losing data;
 *   5. the chain is idempotent and never downgrades a newer save;
 *   6. answering counts ok/ko by domain and the counters land in the payload;
 *   7. a restored save keeps its counters and keeps counting on top of them;
 *   8. `vencidos[]` is capped: a hundred wins still ship a bounded payload,
 *      and the cap keeps the newest entries.
 */
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));

/** Extract one triple-quoted payload block from a patch file. */
function block(name, file = "save_patch.py") {
  const py = readFileSync(join(here, file), "utf8");
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`${file}: block "${name}" not found`);
  return m[2];
}

const PREAMBLE = `
/* ---- browser stubs (the payload assumes a page around it) ---- */
const __store = new Map();
globalThis.localStorage = {
  getItem: (k) => (__store.has(k) ? __store.get(k) : null),
  setItem: (k, v) => { __store.set(k, String(v)); },
  removeItem: (k) => { __store.delete(k); },
};
globalThis.addEventListener = () => {};
globalThis.setInterval = () => 0;
globalThis.window = globalThis;   // the payload hangs its test hook on window
// guardarPartida stages the save when the browser is offline; node's own
// navigator is a getter, so it is replaced with defineProperty
Object.defineProperty(globalThis, "navigator", {
  value: { onLine: true }, configurable: true, writable: true,
});
const __el = () => ({
  classList: { add(){}, remove(){}, toggle(){}, contains(){ return false; } },
  addEventListener(){}, focus(){}, style: {},
  textContent: '',
  onclick: null,
});
globalThis.document = {
  getElementById: () => __el(),
  addEventListener: () => {},
  visibilityState: 'visible',
  body: { classList: { add(){}, remove(){} } },
};

/* ---- real clock, shiftable so the backoff assertions are instant ---- */
const __realNow = Date.now.bind(Date);
let __nowOff = 0;
Date.now = () => __realNow() + __nowOff;
globalThis.__advance = (ms) => { __nowOff += ms; };
globalThis.__nowOff = () => __nowOff;

/* ---- scripted fetch: each armed step answers the next request ---- */
globalThis.__CALLS = [];
globalThis.__SCRIPT = [];
globalThis.fetch = async (url, opts) => {
  const body = JSON.parse((opts && opts.body) || 'null');
  globalThis.__CALLS.push({ url: String(url), method: (opts && opts.method) || 'GET', body });
  const step = globalThis.__SCRIPT.shift();
  if (step && step.fail) throw new Error(step.fail);
  const st = step ? step.status : 200;
  const data = step ? step.json : { rev: 1 };
  return { ok: st < 400, status: st, json: async () => data };
};

/* ---- game globals the save code reads but does not define ---- */
const me = { nombre: 'tester', pos: { x: 1.234, z: 5.678 }, heading: 0.5 };
const G = { hp: 80, exp: 5, lvl: 2, coins: 3, hpMax: 100 };
const mobs = [{ name: 'mob1', beaten: true }, { name: 'mob2', beaten: false }];
const PERSONAJES = [{ id: 'knight' }];
const PERSONAJE_BASE = 'knight';
let jugando = true;
let personajeElegido = 'knight', alturaElegida = 'medio', zonaElegida = '1';
let alEntrar = null;
// only the shape matters here; the game computes the max HP from the level
const hpMaxDe = (lvl) => 100 + (lvl - 1) * 44;
const __entrar = [];
const cambiarPersonaje = () => Promise.resolve();
const entrarAlReino = (nombre) => { __entrar.push(nombre); };
const toast2 = () => {};
/* [P1#28] the misses notebook rides the same payload: its module reads $ and
 * looks questions up in the bank (empty here: no question is offered). */
const $ = (id) => globalThis.document.getElementById(id);
const POOL = [];
`;

const EXPORTS = `
export { guardarPartida, marcarSucio, leerSync, escribirSync, subirPartida, bajarPartida };
export { migrar, estadoActual, anotarRespuesta, aplicarPartida, listaVencidos, dominiosActuales };
export const dbg = {
  get sucio(){ return sucio; },
  get guardando(){ return guardando; },
  get pendiente(){ return guardarPendiente; },
  get ultimo(){ return ultimoEnvio; },
  get backoff(){ try { return reintentoTras; } catch { return undefined; } },
  set backoff(v){ try { reintentoTras = v; } catch {} },
  get tope(){ return TOPE_VENCIDOS; },
  get version(){ return V_SAVE; },
  get firmaEnviada(){ return hashEnviado; },
  set firmaEnviada(v){ hashEnviado = v; },
  set sucio(v){ sucio = !!v; },
};
export const reiniciar = () => {
  contadorDominios = null;
  vencidosSesion = null;
  window.__fallos_cajon = {};          // [P1#28] the notebook starts empty too
  try { localStorage.removeItem('ccarf_fallos_v1'); } catch (e) {}
  mobs.length = 0;
  __entrar.length = 0;
  alEntrar = null;
  G.hp = 80; G.exp = 5; G.lvl = 2; G.coins = 3; G.hpMax = 100;
  personajeElegido = 'knight'; alturaElegida = 'medio'; zonaElegida = '1';
  me.nombre = 'tester'; me.pos.x = 1.234; me.pos.z = 5.678; me.heading = 0.5;
};
export const entrarLlamadas = __entrar;
export const alEntrarAhora = () => alEntrar;
export const addMob = (m) => { mobs.push(m); return m; };
`;

const dir = mkdtempSync(join(tmpdir(), "saveproto-"));
const modPath = join(dir, "payload.mjs");
writeFileSync(
  modPath,
  PREAMBLE + "\n" + block("JS") + "\n" + block("GATE_WIRING") + "\n" +
    block("JS", "misses_patch.py") + "\n" + EXPORTS + "\n"
);
const payload = await import(pathToFileURL(modPath).href);
const {
  guardarPartida, marcarSucio, leerSync, escribirSync, dbg,
  migrar, estadoActual, anotarRespuesta, aplicarPartida, listaVencidos,
  dominiosActuales, reiniciar, entrarLlamadas, addMob, alEntrarAhora,
} = payload;

/** Arm the next responses, clear the request log and reset the clock.
 *  It deliberately does NOT touch the backoff: tests clear it explicitly. */
function arm(steps) {
  globalThis.__SCRIPT = steps.slice();
  globalThis.__CALLS.length = 0;
  globalThis.__advance(-globalThis.__nowOff()); // back to the real clock
}
/** Fresh state for the start of a test. */
function reset() {
  dbg.backoff = 0;
  // the signature of the last confirmed write belongs to the previous test:
  // leaving it set would swallow this test's write as "nothing changed"
  dbg.firmaEnviada = null;
}
/** Seed a saved game. */
function seed(rev) {
  escribirSync({ code: "AB12TEST9", rev });
}

test("double conflict: nothing written, save stays dirty, foreign rev not adopted", async () => {
  reset();
  arm([{ status: 409, json: { rev: 5 } }, { status: 409, json: { rev: 6 } }]);
  seed(3); // two clients sit on rev 3
  marcarSucio();
  await guardarPartida();

  const calls = globalThis.__CALLS;
  assert.equal(calls.length, 2, "exactly one honest retry, no cascade of PUTs");
  assert.equal(calls[0].body.rev, 3, "first PUT uses the saved rev");
  assert.equal(calls[1].body.rev, 5, "retry uses the rev the first conflict reported");
  assert.notEqual(
    calls[1].body.rev,
    6,
    "no PUT is issued with the second conflict's rev: nobody wins without writing"
  );

  const s = leerSync();
  assert.equal(s.rev, 3, "the stored rev is NOT rewritten to the foreign one");
  assert.equal(s.last, undefined, "no success timestamp is recorded");
  assert.equal(dbg.sucio, true, "the save is still dirty: it was never written");
});

test("single conflict: the honest retry commits the new rev (unchanged behaviour)", async () => {
  reset();
  arm([{ status: 409, json: { rev: 5 } }, { status: 200, json: { rev: 6 } }]);
  seed(3);
  marcarSucio();
  await guardarPartida();

  const calls = globalThis.__CALLS;
  assert.equal(calls.length, 2);
  assert.equal(calls[1].body.rev, 5, "the retry carried the fresh rev");
  const s = leerSync();
  assert.equal(s.rev, 6, "the confirmed write advances the stored rev");
  assert.equal(typeof s.last, "number", "success is recorded");
  assert.equal(dbg.sucio, false, "dirty clears after a confirmed write");
});

test("plain success: one PUT, rev advances only after the write (unchanged behaviour)", async () => {
  reset();
  arm([{ status: 200, json: { rev: 4 } }]);
  seed(3);
  marcarSucio();
  await guardarPartida();

  assert.equal(globalThis.__CALLS.length, 1);
  const s = leerSync();
  assert.equal(s.rev, 4);
  assert.equal(typeof s.last, "number");
  assert.equal(dbg.sucio, false);
});

test("real storage failure: backs off instead of hot-retrying", async () => {
  reset();
  arm([{ fail: "connection reset (test)" }]);
  seed(3);
  marcarSucio();
  await guardarPartida(); // throws inside; the failure is remembered
  assert.equal(globalThis.__CALLS.length, 1, "only the first attempt reaches the network");

  marcarSucio();
  await guardarPartida(); // immediately, inside the backoff window
  assert.equal(globalThis.__CALLS.length, 1, "the hot retry is blocked by the backoff");

  arm([{ status: 200, json: { rev: 4 } }]);
  globalThis.__advance(16000); // past the backoff window: the cycle may save again
  marcarSucio();
  await guardarPartida();
  assert.equal(globalThis.__CALLS.length, 1, "once the backoff passes it saves again");
  assert.equal(leerSync().rev, 4);
  assert.equal(dbg.backoff, 0, "a confirmed write clears the backoff");
  assert.equal(dbg.sucio, false);
});

/* ===================================================================== *
 *  Payload v2: versioned migration, per-domain counters, bounded list    *
 * ===================================================================== */

/** A save exactly as v1 shipped it: `v: 1`, no counters, no cap. */
function fixtureV1(extra) {
  return Object.assign({
    v: 1,
    ts: 1700000000000,
    nombre: 'veterano',
    personaje: 'knight',
    altura: 'alto',
    zona: '3',
    pos: [-120.5, 240.25],
    rumbo: 1.25,
    hp: 60, exp: 300, lvl: 3, coins: 14,
    vencidos: ['2:3', '5:1', '1:0'],
  }, extra || {});
}

const SIN_CONTAR = {
  '1': { ok: 0, ko: 0 }, '2': { ok: 0, ko: 0 }, '3': { ok: 0, ko: 0 },
  '4': { ok: 0, ko: 0 }, '5': { ok: 0, ko: 0 },
};

test("migrate: a v1 payload with no counters becomes v2 without losing data", () => {
  reiniciar();
  const v1 = fixtureV1();
  const antes = JSON.stringify(v1);
  const st = migrar(v1);

  assert.equal(st.v, dbg.version, "the payload carries the current version");
  assert.equal(JSON.stringify(v1), antes, "the incoming payload is not mutated in place");
  for (const campo of ["ts", "nombre", "personaje", "altura", "zona", "hp", "exp", "lvl", "coins"]) {
    assert.deepEqual(st[campo], v1[campo], `the v1 field "${campo}" survives the migration`);
  }
  assert.deepEqual(st.pos, v1.pos, "the position survives");
  assert.equal(st.rumbo, v1.rumbo, "the heading survives");
  assert.deepEqual(st.vencidos, v1.vencidos, "a short vencidos list is left as it is");
  assert.deepEqual(st.dominio, SIN_CONTAR,
    "counters start at zero: a v1 save never knew which domains were answered");
});

test("migrate: a payload without `v` at all is a v1", () => {
  const viejo = { nombre: 'sin version', exp: 12 };
  const st = migrar(viejo);
  assert.equal(st.v, dbg.version);
  assert.equal(st.exp, 12);
  assert.deepEqual(st.dominio, SIN_CONTAR);
});

test("migrate: idempotent, and it never downgrades a newer save", () => {
  const uno = migrar(fixtureV1());
  const dos = migrar(JSON.parse(JSON.stringify(uno)));
  assert.deepEqual(dos, uno, "a v2 payload goes through unchanged");

  const futuro = { v: 4, dominio: { '1': { ok: 7, ko: 2 } }, exp: 9, otraCosa: [1] };
  const st = migrar(futuro);
  assert.equal(st.v, 4, "a save from a newer build keeps its version");
  assert.deepEqual(st.dominio, futuro.dominio, "and keeps the counters it brought");
  assert.equal(st.exp, 9);
  assert.equal(st.altura, undefined, "the migration invents no fields");
});

test("migrate: junk counters and junk vencidos are normalised, not trusted", () => {
  const st = migrar({
    v: 1,
    dominio: { '1': { ok: 'x', ko: -3 }, '9': { ok: 5, ko: 5 } },
    vencidos: ['2:1', '2:1', null, 7, '', '3:2'],
  });
  assert.deepEqual(st.dominio['1'], { ok: 0, ko: 0 }, "non-numeric counters fall to zero");
  assert.equal(st.dominio['9'], undefined, "a domain outside 1..5 is dropped");
  assert.deepEqual(Object.keys(st.dominio).sort(), ['1', '2', '3', '4', '5'],
    "the counters always have exactly the five domains");
  assert.deepEqual(st.vencidos, ['2:1', '3:2'], "duplicates and non-strings are dropped");
});

test("migrate: a v1 save longer than the cap is trimmed to the newest entries", () => {
  const muchos = Array.from({ length: 60 }, (_, i) => `c:${i}`);
  const st = migrar(fixtureV1({ vencidos: muchos }));
  assert.equal(st.vencidos.length, 30, "the cap applies on the way in too");
  assert.equal(st.vencidos[0], 'c:30', "the thirty oldest are dropped");
  assert.equal(st.vencidos[29], 'c:59', "the newest one stays");
});

test("counters: answering updates ok/ko by the domain of the question", () => {
  reiniciar();
  dbg.sucio = false;

  const st0 = estadoActual();
  assert.equal(st0.v, dbg.version, "estadoActual emits the current version");
  assert.deepEqual(st0.dominio, SIN_CONTAR, "a fresh game starts every domain at zero");

  anotarRespuesta('1', true);
  anotarRespuesta('1', true);
  anotarRespuesta('1', false);
  anotarRespuesta('4', false);
  anotarRespuesta('9', true);      // not a domain of the game
  anotarRespuesta(null, true);     // no question at all

  const dom = estadoActual().dominio;
  assert.deepEqual(dom['1'], { ok: 2, ko: 1 }, "D1: two answers right, one wrong");
  assert.deepEqual(dom['4'], { ok: 0, ko: 1 }, "D4: one answered, wrong");
  assert.deepEqual(dom['2'], { ok: 0, ko: 0 }, "a domain nobody asked about stays at zero");
  assert.equal(dbg.sucio, true, "an answer marks the game dirty so it is saved");
});

test("restore: a current save keeps its counters and keeps counting on top", () => {
  reiniciar();
  dbg.sucio = false;
  aplicarPartida({
    v: dbg.version, ts: 1, nombre: 'veterano', exp: 300, lvl: 3, hp: 40, coins: 7,
    pos: [10, 20], rumbo: 0.5, vencidos: ['1:0', '1:1'], zona: '2',
    dominio: { '1': { ok: 5, ko: 1 }, '2': { ok: 0, ko: 4 },
               '3': { ok: 0, ko: 0 }, '4': { ok: 0, ko: 0 }, '5': { ok: 0, ko: 0 } },
  });

  const tras = estadoActual();
  assert.equal(tras.lvl, 3, "the level is applied");
  assert.equal(tras.exp, 300, "the experience is applied");
  assert.equal(tras.coins, 7, "the claudes are applied");
  assert.equal(tras.hp, 40, "the health is applied");
  // the position is not written onto `me` here: aplicarPartida hands it to the
  // entry routine (the real one teleports the player with it)
  assert.deepEqual(alEntrarAhora().pos, [10, 20], "the position is handed to the entry");
  assert.equal(dbg.sucio, false, "a current payload is not marked dirty: nothing to migrate");
  assert.deepEqual(tras.dominio['1'], { ok: 5, ko: 1 }, "the loaded counters are live");
  assert.deepEqual(tras.vencidos, ['1:0', '1:1'], "the restored marks are kept");
  assert.deepEqual(entrarLlamadas.slice(-1), ['veterano'], "the kingdom is entered with that save");

  anotarRespuesta('2', true);
  assert.deepEqual(estadoActual().dominio['2'], { ok: 1, ko: 4 },
    "answering adds to the loaded counters instead of resetting them");
});

test("restore: a v1 save migrates on the way in and plays", () => {
  reiniciar();
  dbg.sucio = false;
  aplicarPartida(fixtureV1());

  assert.equal(dbg.sucio, true, "an old payload is marked dirty: the migration gets written back");

  const st = estadoActual();
  assert.equal(st.v, dbg.version, "the restored payload is at the current version");
  assert.equal(st.exp, 300);
  assert.equal(st.lvl, 3);
  assert.equal(st.coins, 14);
  assert.deepEqual(alEntrarAhora().pos, [-120.5, 240.25], "the old position is restored");
  assert.equal(alEntrarAhora().rumbo, 1.25, "the old heading is restored");
  assert.deepEqual(st.dominio, SIN_CONTAR, "counters exist from the moment it loads");
  assert.deepEqual(st.vencidos, ['2:3', '5:1', '1:0'], "the creature marks survive");
  assert.deepEqual(entrarLlamadas.slice(-1), ['veterano'], "the game plays straight away");

  anotarRespuesta('5', true);
  assert.deepEqual(estadoActual().dominio['5'], { ok: 1, ko: 0 },
    "the migrated counters work like any other");
});

test("vencidos: a hundred wins still ship a bounded payload", () => {
  reiniciar();
  for (let i = 0; i < 100; i++) addMob({ name: 'm' + i, clave: `z${i}:${i}`, beaten: true });

  const st = estadoActual();
  assert.equal(st.vencidos.length, dbg.tope, "capped at the top of the list");
  assert.equal(st.vencidos[0], 'z70:70', "the oldest beyond the cap is gone");
  assert.equal(st.vencidos[st.vencidos.length - 1], 'z99:99', "the newest win is kept");

  const bytes = JSON.stringify(st).length;
  assert.ok(bytes < 1200, `payload stays small after 100 wins (${bytes} bytes)`);
});

test("vencidos: the cap keeps the newest, also across a save and reload", () => {
  reiniciar();
  const lleno = Array.from({ length: 30 }, (_, i) => `a:${i}`);
  aplicarPartida({ v: 2, vencidos: lleno, dominio: SIN_CONTAR });
  addMob({ name: 'nuevo', clave: 'b:1', beaten: true });

  const st = estadoActual();
  assert.equal(st.vencidos.length, 30, "one more win does not grow the list");
  assert.ok(st.vencidos.includes('b:1'), "the fresh win is in");
  assert.ok(!st.vencidos.includes('a:0'), "the oldest mark falls out");
});

test("payload: the counters and the version travel in the PUT body", async () => {
  reiniciar();
  reset();
  arm([{ status: 200, json: { rev: 5 } }]);
  seed(4);
  anotarRespuesta('3', true);
  marcarSucio();
  await guardarPartida();

  assert.equal(globalThis.__CALLS.length, 1, "one write");
  const enviado = globalThis.__CALLS[0].body.payload;
  assert.equal(enviado.v, dbg.version, "the payload that goes up is at the current version");
  assert.deepEqual(enviado.dominio['3'], { ok: 1, ko: 0 }, "the counters go up with it");
  assert.ok(Array.isArray(enviado.vencidos), "vencidos still travels");
});

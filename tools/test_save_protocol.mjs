/**
 * Save retry protocol tests for the game's save code (card [P0#8+#9], client half).
 *
 * The save protocol lives inside tools/save_patch.py as the `JS` and
 * `GATE_WIRING` payload literals. This harness extracts them, runs them in a
 * stubbed DOM with a scripted fetch and drives `guardarPartida` through the
 * card's cases. Run: node tools/test_save_protocol.mjs
 *
 *   1. a second consecutive 409 is never mistaken for a success: the save
 *      stays dirty and the foreign rev is not adopted without a write;
 *   2. a real storage failure backs off instead of hot-retrying;
 *   3. the happy path still commits the rev only after a confirmed write.
 */
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const py = readFileSync(join(here, "save_patch.py"), "utf8");

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`save_patch.py: block "${name}" not found`);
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
const cambiarPersonaje = () => Promise.resolve();
const entrarAlReino = () => {};
const toast2 = () => {};
`;

const EXPORTS = `
export { guardarPartida, marcarSucio, leerSync, escribirSync, subirPartida, bajarPartida };
export const dbg = {
  get sucio(){ return sucio; },
  get guardando(){ return guardando; },
  get pendiente(){ return guardarPendiente; },
  get ultimo(){ return ultimoEnvio; },
  get backoff(){ try { return reintentoTras; } catch { return undefined; } },
  set backoff(v){ try { reintentoTras = v; } catch {} },
};
`;

const dir = mkdtempSync(join(tmpdir(), "saveproto-"));
const modPath = join(dir, "payload.mjs");
writeFileSync(
  modPath,
  PREAMBLE + "\n" + block("JS") + "\n" + block("GATE_WIRING") + "\n" + EXPORTS + "\n"
);
const payload = await import(pathToFileURL(modPath).href);
const { guardarPartida, marcarSucio, leerSync, escribirSync, dbg } = payload;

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

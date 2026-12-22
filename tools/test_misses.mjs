/**
 * Misses notebook tests for card [P1#28].
 *
 * The notebook lives inside the save payload (`fallos[]`) and is mirrored to
 * localStorage so it survives a reload with no network. The code is split
 * between tools/misses_patch.py (the notebook and its review) and
 * tools/save_patch.py (payload field, payload version, restore). This harness
 * extracts both payload literals, runs them in a stubbed DOM with a scripted
 * fetch, and drives the card's cases:
 *
 *   1. a miss is recorded once and counted; a right answer resolves it and
 *      stops it being offered; a later miss reopens it;
 *   2. the review offers the most-missed first, then the oldest, and a
 *      question answered right leaves the queue;
 *   3. the notebook rides the save (payload `fallos`), comes back on another
 *      browser from the same code, merges with the local mirror instead of
 *      overwriting it, and survives offline through the outbox;
 *   4. a question that is no longer in the bank is never offered.
 *
 * Run: node tools/test_misses.mjs
 */
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));

/** The three questions the harness plays with (the same ones the page's POOL holds). */
const BANCO = [
  { d: '1', s: 'scenario one', q: 'question one?', o: ['a', 'b', 'c', 'd'], c: 1, w: 'why one' },
  { d: '2', s: 'scenario two', q: 'question two?', o: ['a', 'b', 'c', 'd'], c: 0, w: 'why two' },
  { d: '3', s: 'scenario three', q: 'question three?', o: ['a', 'b', 'c', 'd'], c: 3, w: 'why three' },
];
const [Q1, Q2, Q3] = BANCO;

/** Extract one triple-quoted payload block from a patch file. */
function block(file, name) {
  const py = readFileSync(join(here, file), "utf8");
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`${file}: block "${name}" not found`);
  return m[2];
}

const PREAMBLE = `
/* ---- browser stubs (both payloads assume a page around them) ---- */
const __store = new Map();
globalThis.__store = __store;
globalThis.localStorage = {
  getItem: (k) => (__store.has(k) ? __store.get(k) : null),
  setItem: (k, v) => { __store.set(k, String(v)); },
  removeItem: (k) => { __store.delete(k); },
};
/* the save code asks the browser whether it is online */
Object.defineProperty(globalThis, 'navigator', {
  value: { onLine: true }, writable: true, configurable: true,
});
globalThis.addEventListener = () => {};
globalThis.setInterval = () => 0;
globalThis.window = globalThis;   // both payloads hang their test hooks on window
const $ = (id) => globalThis.document.getElementById(id);
const __nodo = () => ({
  classList: { add(){}, remove(){}, toggle(){}, contains(){ return false; } },
  addEventListener(){}, focus(){}, style: {}, dataset: {},
  textContent: '', innerHTML: '', onclick: null, children: [],
  appendChild(c){ this.children.push(c); }, removeChild(){},
  querySelectorAll(){ return []; }, closest(){ return null; },
});
const __els = new Map();
globalThis.document = {
  getElementById: (id) => { if (!__els.has(id)) __els.set(id, __nodo()); return __els.get(id); },
  createElement: () => __nodo(),
  createDocumentFragment: () => __nodo(),
  querySelectorAll: () => [],
  addEventListener: () => {},
  visibilityState: 'visible',
  body: { classList: { add(){}, remove(){} } },
};
globalThis.__el = (id) => globalThis.document.getElementById(id);

/* ---- real clock, shiftable ---- */
const __realNow = Date.now.bind(Date);
let __nowOff = 0;
const __base = 1797900000000;                 // a fixed "now" so ordering is stable
Date.now = () => __base + __nowOff;
globalThis.__advance = (ms) => { __nowOff += ms; };
globalThis.__resetClock = () => { __nowOff = 0; };

/* ---- scripted fetch ---- */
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

/* ---- game globals the payloads read but do not define ---- */
const me = { nombre: 'tester', pos: { x: 1.234, z: 5.678 }, heading: 0.5 };
const G = { hp: 80, exp: 5, lvl: 2, coins: 3, hpMax: 100 };
const mobs = [{ name: 'mob1', beaten: true, clave: '1:1' }];
const PERSONAJES = [{ id: 'knight' }];
let PERSONAJE_BASE = 'knight';
let jugando = true;
let personajeElegido = 'knight', alturaElegida = 'medio', zonaElegida = '1';
let alEntrar = null;
const cambiarPersonaje = () => Promise.resolve();
const entrarAlReino = () => {};
const toast2 = () => {};
const hpMaxDe = (lvl) => 100 + (Number(lvl) || 1) * 10;   // the save clamps hp against it on load

/* ---- the question bank: three questions, enough for the notebook ---- */
const POOL = ${JSON.stringify(BANCO)};
const Q1 = POOL[0], Q2 = POOL[1], Q3 = POOL[2];
`;

const EXPORTS = `
export { guardarPartida, marcarSucio, leerSync, escribirSync, estadoActual, aplicarPartida, migrar, V_SAVE };
export { clavePregunta, anotarFallo, anotarAcierto, registrarFallos, listaFallos, colaFallos,
         fallosParaGuardar, cargarFallos, recortarFallos, preguntaDe, TOPE_FALLOS,
         abrirRepaso, responderRepaso, siguienteRepaso, repasoActual, cerrarRepaso, pintarNota };
export const dbg = {
  get sucio(){ return sucio; },
  get backoff(){ try { return reintentoTras; } catch { return undefined; } },
  set backoff(v){ try { reintentoTras = v; } catch {} },
  get repasoAbierto(){ try { return repasoAbierto; } catch { return undefined; } },
  get repasoHecho(){ try { return repasoHecho; } catch { return undefined; } },
};
`;

const dir = mkdtempSync(join(tmpdir(), "misses-"));
const modPath = join(dir, "payload.mjs");
writeFileSync(
  modPath,
  PREAMBLE +
    "\n" +
    block("save_patch.py", "JS") +
    "\n" +
    block("save_patch.py", "GATE_WIRING") +
    "\n" +
    block("misses_patch.py", "JS") +
    "\n" +
    EXPORTS +
    "\n"
);
const M = await import(pathToFileURL(modPath).href);

/** Empty the notebook and the save state between tests. */
function limpiar() {
  __store.clear();
  M.cargarFallos([]);              // no payload: the notebook starts empty
  M.escribirSync({ code: "AB12TEST9", rev: 3 });
  M.dbg.backoff = 0;
  globalThis.__SCRIPT = [];
  globalThis.__CALLS.length = 0;
  globalThis.__resetClock();
}
const claves = () => M.listaFallos().map((e) => e.q);
const cola = () => M.colaFallos().map((e) => e.q);
const entrada = (q) => M.listaFallos().find((e) => e.q === q);

/* ------------------------------------------------------------ the notebook --- */

test("a miss is recorded once and accumulates; nothing else touches it", () => {
  limpiar();
  M.anotarFallo(Q1);
  M.anotarFallo(Q1);
  const e = entrada(M.clavePregunta(Q1));
  assert.equal(M.listaFallos().length, 1, "one entry per question, not one per miss");
  assert.equal(e.n, 2, "the miss count accumulates");
  assert.equal(e.k, 0, "it is still pending review");
  assert.equal(M.dbg.sucio, true, "a new miss marks the save dirty");
});

test("an unanswered question is a miss too (the duel charges it)", () => {
  limpiar();
  M.registrarFallos({ d: { preguntas: [Q1, Q2], mias: [undefined, 0] }, res: 'pierde' });
  assert.deepEqual(claves().sort(), [M.clavePregunta(Q1)].sort(), "only the unanswered one is a miss");
});

test("answering it right resolves it: out of the queue, kept in the notebook", () => {
  limpiar();
  M.anotarFallo(Q1);
  M.anotarAcierto(Q1);
  assert.equal(entrada(M.clavePregunta(Q1)).k, 1, "the streak carries the resolution");
  assert.deepEqual(cola(), [], "a resolved question is not offered again");
  assert.equal(M.listaFallos().length, 1, "it stays in the notebook as history");
});

test("a later miss reopens it and counts again", () => {
  limpiar();
  M.anotarFallo(Q1);
  M.anotarAcierto(Q1);
  M.anotarFallo(Q1);
  const e = entrada(M.clavePregunta(Q1));
  assert.equal(e.k, 0, "the streak resets on a new miss");
  assert.equal(e.n, 2, "the old misses are not forgotten");
  assert.deepEqual(cola(), [M.clavePregunta(Q1)], "it is offered again");
});

test("the queue offers the most-missed first, then the oldest", () => {
  limpiar();
  M.anotarFallo(Q2);              // t0, n=1
  globalThis.__advance(1000);
  M.anotarFallo(Q3);              // t1, n=1
  globalThis.__advance(1000);
  M.anotarFallo(Q1); M.anotarFallo(Q1); M.anotarFallo(Q1);   // t2, n=3
  assert.deepEqual(
    cola(),
    [M.clavePregunta(Q1), M.clavePregunta(Q2), M.clavePregunta(Q3)],
    "3 misses first, then the two single misses oldest first"
  );
});

test("the cap is 100 and drops resolved entries before pending ones", () => {
  limpiar();
  assert.equal(M.TOPE_FALLOS, 100, "the documented cap");
  const banco = [];
  for (let i = 0; i < 101; i++) banco.push({ d: '1', q: 'q' + i, o: ['a', 'b'], c: 0, w: 'w' });
  banco.forEach((c, i) => { globalThis.__advance(10); M.anotarFallo(c); });
  assert.equal(M.listaFallos().length, 100, "never longer than the cap");
  assert.equal(entrada(M.clavePregunta(banco[0])), undefined, "the oldest pending one goes first when none is resolved");

  limpiar();
  M.anotarFallo(banco[0]);          // oldest, will be resolved
  M.anotarAcierto(banco[0]);
  for (let i = 1; i <= 100; i++) { globalThis.__advance(10); M.anotarFallo(banco[i]); }
  assert.equal(M.listaFallos().length, 100);
  assert.equal(entrada(M.clavePregunta(banco[0])), undefined, "the resolved one is trimmed before a pending miss");
  assert.notEqual(entrada(M.clavePregunta(banco[1])), undefined, "the oldest pending miss survives");
});

test("a question no longer in the bank is kept but never offered", () => {
  limpiar();
  M.cargarFallos([{ q: 'deadbeef', n: 4, k: 0, t: 1 }]);
  assert.equal(M.listaFallos().length, 1, "the entry survives the round trip");
  assert.deepEqual(cola(), [], "the review cannot ask a question it cannot find");
  assert.equal(M.preguntaDe('deadbeef'), null);
});

/* -------------------------------------------------------- review (the UI) --- */

test("the review asks the priority question and resolves it when answered right", () => {
  limpiar();
  M.anotarFallo(Q1); M.anotarFallo(Q1);
  M.anotarFallo(Q2);
  M.abrirRepaso();
  const cur = M.repasoActual();
  assert.equal(cur.c.q, Q1.q, "the most-missed question comes first");
  M.responderRepaso(Q1.c);                       // right
  assert.equal(entrada(M.clavePregunta(Q1)).k, 1, "the answer resolves it");
  M.siguienteRepaso();
  assert.equal(M.repasoActual().c.q, Q2.q, "the next pending question follows");
  M.responderRepaso((Q2.c + 1) % 4);             // wrong
  assert.equal(entrada(M.clavePregunta(Q2)).k, 0, "a wrong answer keeps it pending");
  assert.equal(entrada(M.clavePregunta(Q2)).n, 2, "and counts as a new miss");
  M.siguienteRepaso();
  assert.equal(M.repasoActual(), null, "nothing left: the round is over");
  M.cerrarRepaso();
});

/* ------------------------------------------------------ persistence (AC1/AC3) --- */

test("the notebook rides the save payload", () => {
  limpiar();
  M.anotarFallo(Q1);
  const st = M.estadoActual();
  assert.equal(st.v, M.V_SAVE);
  assert.equal(st.fallos.length, 1);
  assert.equal(st.fallos[0].q, M.clavePregunta(Q1));
  assert.deepEqual(Object.keys(st.fallos[0]).sort(), ['k', 'n', 'q', 't']);
});

test("another browser restores the notebook from the same code", () => {
  limpiar();
  M.anotarFallo(Q1); M.anotarFallo(Q1); M.anotarFallo(Q2);
  const guardado = M.estadoActual();

  // a brand new browser: no mirror, only what the server hands over
  __store.clear();
  M.cargarFallos([]);
  assert.deepEqual(claves(), [], "nothing local to start from");
  M.aplicarPartida(JSON.parse(JSON.stringify(guardado)));
  assert.deepEqual(claves().sort(), [M.clavePregunta(Q1), M.clavePregunta(Q2)].sort());
  assert.deepEqual(cola(), [M.clavePregunta(Q1), M.clavePregunta(Q2)], "and in priority order");
});

test("the local mirror and the server payload merge instead of overwriting", () => {
  limpiar();
  M.anotarFallo(Q1); M.anotarFallo(Q1);         // only this browser knows the second miss
  const servidor = [{ q: M.clavePregunta(Q1), n: 1, k: 0, t: 1 },
                    { q: M.clavePregunta(Q2), n: 1, k: 0, t: 2 }];
  M.cargarFallos(servidor);
  assert.equal(entrada(M.clavePregunta(Q1)).n, 2, "the higher miss count wins");
  assert.equal(entrada(M.clavePregunta(Q2)).n, 1, "the server-only entry is kept");
});

test("a v2 save migrates to v3 keeping everything it had", () => {
  limpiar();
  const out = M.migrar({ v: 2, exp: 120, lvl: 3, dominio: { '1': { ok: 2, ko: 1 } },
                         fallos: [{ q: 'ab01', n: 2, k: 0, t: 5 }] });
  assert.equal(out.v, M.V_SAVE, "the payload comes forward to the current version");
  assert.equal(out.exp, 120, "progress is untouched");
  assert.equal(out.dominio['1'].ok, 2, "the per-domain counters survive");
  assert.equal(out.fallos.length, 1, "and the notebook arrives intact");
});

test("offline: a miss still lands in the outbox payload", async () => {
  limpiar();
  const antes = globalThis.navigator;
  globalThis.navigator = { onLine: false };
  try {
    M.anotarFallo(Q1);
    await M.guardarPartida();
    const ob = globalThis.__store.has('ccarf_rpg_outbox_v1')
      ? JSON.parse(globalThis.__store.get('ccarf_rpg_outbox_v1')) : null;
    assert.ok(ob, "the save waits in the outbox");
    assert.equal(ob.payload.fallos.length, 1, "carrying the miss");
    assert.equal(ob.payload.fallos[0].q, M.clavePregunta(Q1));
  } finally {
    globalThis.navigator = antes;
  }
});

/* -------------------------------------------- the chrome in EN (AC: i18n) --- */

/* The review's own chrome is painted by pintarRepaso and translated by the
 * same es->en dictionary as the rest of the interface (tools/i18n.json). The
 * gate (check_i18n.py) only flags leftover words that are keys of the
 * dictionary, so a chrome string with no key at all slips through it: this
 * test pins the two states the review shows on its normal path. */
const DICC = JSON.parse(readFileSync(join(here, 'i18n.json'), 'utf8'));
const __esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const __frases = Object.keys(DICC).filter((k) => k.includes(' ')).sort((a, b) => b.length - a.length);
const __sueltas = Object.keys(DICC).filter((k) => !k.includes(' ')).sort((a, b) => b.length - a.length);
const __RXA = __frases.length ? new RegExp(__frases.map(__esc).join('|'), 'g') : null;
const __RXB = __sueltas.length
  ? new RegExp('(?<![\\p{L}\\p{N}])(?:' + __sueltas.map(__esc).join('|') + ')(?![\\p{L}\\p{N}])', 'gu')
  : null;
/** The live translator (language_patch._texto), edge padding included. */
function tr(txt) {
  const pad = ' ' + txt + ' ';
  let out = pad;
  if (__RXA) out = out.replace(__RXA, (m) => (DICC[m] === undefined ? m : DICC[m]));
  if (__RXB) out = out.replace(__RXB, (m) => (DICC[m] === undefined ? m : DICC[m]));
  if (out === pad) return DICC[txt] === undefined ? txt : DICC[txt];
  return out.slice(1).replace(/ $/, '');
}
const RESTO_ES = /\b(sin|fallos?|pendientes|siguiente|repasar|repasadas?)\b/i;

test("EN mode: the review chrome has no Spanish left in it", () => {
  const py = readFileSync(join(here, 'misses_patch.py'), 'utf8');
  // the two chrome strings pintarRepaso paints on its normal path
  assert.ok(py.includes("'sin fallos pendientes'"), "the empty-queue status is still painted");
  assert.ok(py.includes('>siguiente</button>'), "the next button is still painted");
  // ...and both translate whole, with no Spanish word left behind
  assert.equal(tr('sin fallos pendientes'), 'no mistakes pending');
  assert.equal(tr('siguiente'), 'next');
  // the status line as pintarRepaso composes it, after the last question
  assert.equal(tr('sin fallos pendientes · 1 repasada'), 'no mistakes pending · 1 reviewed');
  for (const es of ['sin fallos pendientes', 'siguiente']) {
    assert.doesNotMatch(tr(es), RESTO_ES, `"${es}" renders "${tr(es)}" in EN`);
  }
});

test("the notebook mirror survives a reload with no network", () => {
  limpiar();
  M.anotarFallo(Q1);
  const mirror = JSON.parse(__store.get('ccarf_fallos_v1') || '[]');
  assert.equal(mirror.length, 1, "the notebook is mirrored locally");
  M.cargarFallos([]);                            // simulate the boot with no save yet
  assert.deepEqual(cola(), [M.clavePregunta(Q1)], "and it is what the review offers before the save arrives");
});

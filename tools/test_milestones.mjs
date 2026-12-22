/**
 * Milestone instrumentation tests for the game's client half ([P1#23]).
 *
 * The instrumentation lives inside tools/milestones_patch.py as the `JS`
 * payload literal. This harness extracts it, runs it against browser stubs
 * (localStorage, a recording fetch, a shiftable clock) and drives every hook
 * the patched game calls. Run: node tools/test_milestones.mjs
 *
 * Pinned here:
 *   1. identity: sha256(code) truncated to 16 hex — the very hash the worker
 *      writes for the sync events, so the funnel joins both streams and the
 *      code never leaves the browser;
 *   2. the per-answer event carries ok/ko, the question's domain and the
 *      milliseconds the player took;
 *   3. one session event per page load, carrying the five A8 fields
 *      {creado, primera_criatura, primer_duelo, primer_nivel, minutos};
 *   4. bounded volume: nothing without a save code, and the session summary
 *      fires once even when `pagehide` and `visibilitychange` both land.
 */
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createHash } from "node:crypto";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const py = readFileSync(join(here, "milestones_patch.py"), "utf8");

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`milestones_patch.py: block "${name}" not found`);
  return m[2];
}

const CODE = "7KD2M9QWRT";
const sha16 = (s) => createHash("sha256").update(s).digest("hex").slice(0, 16);

const PREAMBLE = `
/* ---- browser stubs (the payload assumes a page around it) ---- */
const __store = new Map([['ccarf_rpg_sync_v1', JSON.stringify({ code: '${CODE}', rev: 3 })]]);
globalThis.localStorage = {
  getItem: (k) => (__store.has(k) ? __store.get(k) : null),
  setItem: (k, v) => { __store.set(k, String(v)); },
  removeItem: (k) => { __store.delete(k); },
};
/* listeners are captured so the harness can fire pagehide/visibilitychange */
globalThis.__LISTENERS = {};
globalThis.addEventListener = (ev, fn) => { (__LISTENERS[ev] = __LISTENERS[ev] || []).push(fn); };
globalThis.__fire = (ev) => (__LISTENERS[ev] || []).forEach((fn) => fn({}));
const __el = () => ({
  classList: { add(){}, remove(){}, toggle(){}, contains(){ return false; } },
  addEventListener(){}, focus(){}, style: {}, textContent: '', onclick: null,
});
globalThis.document = {
  getElementById: () => __el(),
  addEventListener: () => {},
  visibilityState: 'hidden',
  body: { classList: { add(){}, remove(){} } },
};

/* ---- recording fetch: every POST is kept verbatim ---- */
globalThis.__CALLS = [];
globalThis.fetch = async (url, opts) => {
  globalThis.__CALLS.push({
    url: String(url),
    method: (opts && opts.method) || 'GET',
    headers: (opts && opts.headers) || {},
    body: (opts && opts.body) ? JSON.parse(opts.body) : null,
    keepalive: !!(opts && opts.keepalive),
  });
  return { ok: true, status: 204, json: async () => ({}) };
};

/* ---- game globals the payload reads but does not define ---- */
const RPGBASE = 'https://ccarf-rpg-sync.test';
const T_PREGUNTA = 60;
const G = { hp: 100, hpMax: 100, exp: 0, lvl: 1, coins: 0 };
const me = { nombre: 'tester', pos: { x: 0, z: 0 } };
let personajeElegido = 'knight';
const zoneAt = () => ({ id: 3 });
const selloBuild = () => '2026-12-22 09:00 UTC';
const leerSync = () => { try { return JSON.parse(localStorage.getItem('ccarf_rpg_sync_v1') || 'null'); } catch (e) { return null; } };
`;

const EXPORTS = `
export { evCreado, evPelea, evRespuesta, evMuerte, evDuelo, evNivel, evSesion };
export const dbg = { get sesion(){ return EV; } };
`;

const dir = mkdtempSync(join(tmpdir(), "milestones-"));
const payloadSrc = PREAMBLE + "\n" + block("JS") + "\n" + EXPORTS + "\n";

/* ---- the clock, patched once: the payload reads Date.now, and wrapping the
 * already-wrapped clock once per page load would stack offsets ---- */
const realNow = Date.now.bind(Date);
let nowOff = 0;
Date.now = () => realNow() + nowOff;
const advance = (ms) => { nowOff += ms; };

/** Every test loads the payload again: one page load, fresh module state. */
let fresh = 0;
async function page() {
  const copy = join(dir, `payload-${++fresh}.mjs`);
  writeFileSync(copy, payloadSrc);
  globalThis.__CALLS = [];
  nowOff = 0;
  return import(pathToFileURL(copy).href);
}

/** Let the queue drain: the identity digest is async, the sends are serial. */
const flush = () => new Promise((r) => setTimeout(r, 30));
const posts = () => globalThis.__CALLS.filter((c) => c.url.endsWith("/ev"));
const evs = () => posts().map((c) => c.body.ev);

await test("a respuesta reports ok/ko, the question's domain and the ms spent", async () => {
  const m = await page();
  m.evRespuesta({ d: "3" }, 1, 830);
  m.evRespuesta({ d: "5" }, 0, 12400);
  await flush();
  const [a, b] = posts().map((c) => c.body);
  assert.equal(a.ev, "respuesta");
  assert.deepEqual(a.d, [1, 830], "ok first, then the milliseconds");
  assert.equal(a.b[0], "3", "the domain of the question, not the player's zone");
  assert.deepEqual(b.d, [0, 12400], "a miss is a 0, never an absent field");
  assert.equal(b.b[0], "5", "answers keep their order");
  assert.ok(posts().every((c) => c.method === "POST" && c.keepalive),
    "milestones survive the tab closing");
});

await test("identity is sha256(code) truncated to 16 hex: the worker's own hash", async () => {
  const m = await page();
  m.evRespuesta({ d: "1" }, 1, 1000);
  await flush();
  const h = posts()[0].body.h;
  assert.equal(h, sha16(CODE), "same hash the sync events carry, so the streams join");
  assert.match(h, /^[0-9a-f]{16}$/);
  assert.ok(!JSON.stringify(posts()).includes(CODE), "the code itself never goes out");
});

await test("pelea_iniciada carries kind, question count, boss flag and domain", async () => {
  const m = await page();
  m.evPelea("mob", { qs: 2, boss: true }, "4", 2);
  m.evPelea("pvp", { qs: 0 }, "2", 3);
  await flush();
  const [a, b] = posts().map((c) => c.body);
  assert.equal(a.ev, "pelea_iniciada");
  assert.deepEqual(a.d, [2, 1], "questions asked, is-boss");
  assert.deepEqual(a.b, ["mob", "4"]);
  assert.deepEqual(b.b, ["pvp", "2"]);
});

await test("creado, muerte, duelo and sube_nivel fire once per occurrence", async () => {
  const m = await page();
  m.evCreado();
  m.evMuerte();
  m.evDuelo({ kind: "pvp" }, "gana");
  m.evNivel(3);
  await flush();
  assert.deepEqual(evs(), ["creado", "muerte", "duelo", "sube_nivel"]);
  assert.equal(posts().find((c) => c.body.ev === "sube_nivel").body.d[0], 3,
    "the level reached");
});

await test("one session event per page load with the five A8 fields", async () => {
  const m = await page();
  advance(24000);            // 0.4 min
  m.evCreado();
  m.evPelea("mob", { qs: 1 }, "1", 1);   // first creature fight
  advance(84000);            // 1.8 min
  m.evPelea("pvp", { qs: 0 }, "2", 3);   // first mirror duel
  advance(90000);            // 3.3 min
  m.evNivel(2);
  advance(60000);            // 4.3 min
  m.evSesion();
  await flush();
  const ses = posts().filter((c) => c.body.ev === "sesion");
  assert.equal(ses.length, 1, "exactly one summary per load");
  assert.equal(ses[0].body.b[0], "2026-12-22 09:00 UTC", "the build rides along");
  assert.equal(ses[0].body.b[1], "escritorio",
    "no touch layer on the page: the session is a desktop one (P1#30)");
  assert.deepEqual(ses[0].body.d, [1, 0.4, 1.8, 3.3, 4.3],
    "creado, minute of the first creature fight, of the first duel, of the first level, total minutes");

  // pagehide + visibilitychange both land on a real tab close
  globalThis.__fire("visibilitychange");
  globalThis.__fire("pagehide");
  await flush();
  assert.equal(posts().filter((c) => c.body.ev === "sesion").length, 1,
    "a second chance to send is not a second row");
});

await test("the session says which device it came from (P1#30)", async () => {
  // the touch layer answers: a phone reports 'movil' on the same session row,
  // which is the label the panel groups by
  globalThis.window = globalThis;
  globalThis.__tactil = { plataforma: () => "movil" };
  const m = await page();
  advance(1000);
  m.evSesion();
  await flush();
  const ses = posts().filter((c) => c.body.ev === "sesion");
  assert.equal(ses.length, 1);
  assert.equal(ses[0].body.b[1], "movil", "the device rides as the second label");
  assert.equal(ses[0].body.b[0], "2026-12-22 09:00 UTC", "and the build is still blob3");
  delete globalThis.__tactil;
  delete globalThis.window;
});

await test("a session where nothing was reached says so with -1, not zeros", async () => {
  const m = await page();
  advance(30000);
  m.evSesion();
  await flush();
  assert.deepEqual(posts()[0].body.d, [0, -1, -1, -1, 0.5],
    "-1 for every milestone not reached: a 0 would mean 'reached at minute 0'");
});

await test("no save code, no milestone: nothing is sent", async () => {
  const m = await page();
  localStorage.removeItem("ccarf_rpg_sync_v1");
  m.evRespuesta({ d: "1" }, 1, 500);
  m.evSesion();
  await flush();
  assert.equal(posts().length, 0, "an anonymous row is noise in every query");
});

await test("the pagehide hook is wired: closing the tab sends the summary", async () => {
  const m = await page();
  advance(120000);
  globalThis.__fire("pagehide");
  await flush();
  const ses = posts().filter((c) => c.body.ev === "sesion");
  assert.equal(ses.length, 1, "the listener is registered by the payload itself");
  assert.equal(ses[0].body.d[4], 2, "two minutes on the clock");
  assert.equal(m.dbg.sesion.enviada, true, "and it will not fire twice");
});

await test("a dead network never breaks the game nor the next event", async () => {
  const m = await page();
  const realFetch = globalThis.fetch;
  globalThis.fetch = async () => { throw new Error("offline"); };
  try {
    m.evCreado();
    m.evRespuesta({ d: "1" }, 1, 100);
    await flush();
  } finally {
    globalThis.fetch = realFetch;
  }
  m.evNivel(2);
  await flush();
  assert.deepEqual(evs(), ["sube_nivel"], "the queue survives a failed send");
});

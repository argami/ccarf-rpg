/**
 * Daily challenge tests for [P1#36].
 *
 * The challenge half of the feature lives in tools/daily_patch.py as one
 * `JS` payload literal plus a modal. This harness extracts the payload, runs
 * it against stubs of the page (a small question bank, a localStorage, a
 * fetch that answers like the worker) and drives what the card asks for:
 *
 *   1. the challenge is a function of the day: two players on the same UTC
 *      day get the same five questions, and tomorrow is a different set;
 *   2. the day completed is the day the server names; the streak comes back
 *      from the server and survives a browser change (it is not in this
 *      browser's storage at all);
 *   3. a completed day cannot be played again: the button is disabled and a
 *      second completion is answered `nueva:false`, which pays nothing.
 *
 * Run: node tools/test_daily.mjs
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const py = readFileSync(join(here, "daily_patch.py"), "utf8");

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`daily_patch.py: block "${name}" not found`);
  return m[2];
}

/* ------------------------------------------------------------- fixtures -- */

/** A bank of 8 questions per domain, with stable, readable ids. */
const BANK = [];
for (let d = 1; d <= 5; d++) {
  for (let i = 0; i < 8; i++) {
    BANK.push({ d: String(d), q: `d${d}q${i}`, s: `s${d}${i}`, o: ["a", "b", "c", "d"], c: 0, w: `w${d}${i}` });
  }
}

/* The seed the payload must use, implemented again here: FNV-1a over the day
 * string and mulberry32 as the generator. Written independently of the patch
 * so a silent change of algorithm (which would hand every player a different
 * challenge mid-day) fails this test. */
function fnv1a(txt) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < txt.length; i++) {
    h ^= txt.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}
function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function esperado(dia, bank = BANK) {
  const rnd = mulberry32(fnv1a(String(dia)));
  const out = [];
  for (let d = 1; d <= 5; d++) {
    const pool = bank.filter((c) => c.d === String(d));
    out.push(pool[Math.floor(rnd() * pool.length) % pool.length].q);
  }
  return out;
}

/* --------------------------------------------------------------- stubs --- */

const storage = () =>
  new Map();

function nodo(id) {
  const clases = new Set();
  return {
    id, textContent: "", innerHTML: "", title: "", disabled: false, dataset: {},
    style: {}, children: [], onclick: null,
    classList: {
      add: (c) => clases.add(c),
      remove: (c) => clases.delete(c),
      contains: (c) => clases.has(c),
      toggle: (c, on) => {
        const v = on === undefined ? !clases.has(c) : !!on;
        if (v) clases.add(c); else clases.delete(c);
        return v;
      },
    },
  };
}

/** Build the payload's world: node registry, storage, fetch and page globals. */
function mundo({ fetchImpl } = {}) {
  const nodos = new Map();
  const store = storage();
  const pedidos = [];
  const toasts = [];
  const exp = [];
  const eventos = [];
  const m = {
    POOL: BANK,
    RPGBASE: "https://sync.test",
    G: { coins: 0, lvl: 1, exp: 0, hp: 100, hpMax: 100, inDuel: false },
    jugando: true,
    devId: () => "0123456789abcdef",
    leerSync: () => ({ code: "AB12CD34EF", rev: 3 }),
    darExp: (n) => exp.push(n),
    toast2: (t) => toasts.push(t),
    syncHUD: () => {},
    evEnviar: (...a) => eventos.push(a),
    empezarDuelo: (...a) => eventos.push(["empezarDuelo", ...a]),
    $: (id) => {
      if (!nodos.has(id)) nodos.set(id, nodo(id));
      return nodos.get(id);
    },
    document: {
      querySelectorAll: () => [],
      getElementById: (id) => m.$(id),
      createElement: () => nodo("nuevo"),
    },
    localStorage: {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: (k) => store.delete(k),
    },
    fetch: async (url, init = {}) => {
      pedidos.push({ url: String(url), init });
      if (fetchImpl) return fetchImpl(String(url), init);
      return new Response(JSON.stringify({ dia: "2026-12-22", hecho: false, racha: 0, ayer: "" }), { status: 200 });
    },
  };
  return { m, nodos, store, pedidos, toasts, exp, eventos };
}

/* Run one payload block in a scope that has the stubs above. The block is the
 * same source the game gets, evaluated as a module body, and it returns the
 * hooks the payload exports through `window.__reto`. */
async function cargar(bloque, ctx) {
  const nombres = Object.keys(ctx.m);
  const cuerpo = `${bloque}\n;return window.__reto;`;
  // eslint-disable-next-line no-new-func
  const fn = new Function(...nombres, "window", cuerpo);
  return fn(...nombres.map((n) => ctx.m[n]), {});
}

const JS = block("JS");

test("the day is UTC: 23:30 local on the 22nd is still the 22nd", async () => {
  const ctx = mundo();
  const R = await cargar(JS, ctx);
  assert.equal(R.dia(Date.UTC(2026, 11, 22, 0, 0, 0)), "2026-12-22");
  assert.equal(R.dia(Date.UTC(2026, 11, 22, 23, 59, 59)), "2026-12-22");
  assert.equal(R.dia(Date.UTC(2026, 11, 23, 0, 0, 1)), "2026-12-23");
});

test("same day, same challenge; one question per domain in order", async () => {
  const ctx = mundo();
  const R = await cargar(JS, ctx);
  const a = R.preguntas("2026-12-22");
  const b = R.preguntas("2026-12-22");
  assert.deepEqual(a.map((c) => c.q), b.map((c) => c.q), "two clients ask the same five questions");
  assert.deepEqual(a.map((c) => c.d), ["1", "2", "3", "4", "5"], "one per domain, in order");
  assert.equal(new Set(a.map((c) => c.q)).size, 5, "no repeats inside one challenge");
  assert.deepEqual(a.map((c) => c.q), esperado("2026-12-22"),
    "the selection is the seed's: FNV-1a of the day into a mulberry32 generator");
});

test("the next day is another challenge, for 30 days running", async () => {
  const ctx = mundo();
  const R = await cargar(JS, ctx);
  for (let i = 0; i < 30; i++) {
    const dia = R.dia(Date.UTC(2026, 0, 1) + i * 86400000);
    const sig = R.dia(Date.UTC(2026, 0, 1) + (i + 1) * 86400000);
    const hoy = R.preguntas(dia).map((c) => c.q);
    const manana = R.preguntas(sig).map((c) => c.q);
    assert.notDeepEqual(hoy, manana, `${dia} and ${sig} cannot be the same challenge`);
    assert.deepEqual(hoy, esperado(dia), "and it is the seeded one, not a random draw");
  }
});

test("with no server answer the panel still opens and says so", async () => {
  const ctx = mundo({
    fetchImpl: async () => new Response(JSON.stringify({ error: "not found" }), { status: 404 }),
  });
  const R = await cargar(JS, ctx);
  await R.sincronizar();
  assert.equal(R.estado().hecho, false);
  assert.equal(R.estado().racha, 0);
  assert.ok(R.estado().error, "an unreachable server is stated, not hidden");
});

test("a 404 must not look like a pending challenge the server blessed", async () => {
  const ctx = mundo({
    fetchImpl: async () => new Response(JSON.stringify({ error: "not found" }), { status: 404 }),
  });
  const R = await cargar(JS, ctx);
  await R.sincronizar();
  assert.equal(ctx.m.$("rdGo").disabled, true, "without a server the reto cannot be trusted to count");
});

test("the streak comes from the server and is cached for the next paint", async () => {
  const ctx = mundo({
    fetchImpl: async () => new Response(
      JSON.stringify({ dia: "2026-12-22", hecho: true, racha: 4, ayer: "2026-12-22" }), { status: 200 }),
  });
  const R = await cargar(JS, ctx);
  await R.sincronizar();
  assert.equal(R.estado().racha, 4);
  assert.equal(R.estado().hecho, true);
  const guardado = JSON.parse(ctx.store.get("ccarf_reto_v1:AB12CD34EF"));
  assert.equal(guardado.racha, 4, "the cache is per code: another browser starts from the server");
  assert.equal(guardado.dia, "2026-12-22");
});

test("completing posts the day and pays only when the server says it is new", async () => {
  let respuesta = { dia: "2026-12-22", hecho: true, nueva: true, racha: 3 };
  const ctx = mundo({ fetchImpl: async () => new Response(JSON.stringify(respuesta), { status: 200 }) });
  const R = await cargar(JS, ctx);
  R.estado().dia = "2026-12-22";
  await R.completar("2026-12-22");
  const post = ctx.pedidos.find((p) => (p.init.method || "GET") === "POST");
  assert.ok(post, "the completion is a POST");
  assert.deepEqual(JSON.parse(post.init.body), { dia: "2026-12-22" }, "the day the client played");
  assert.deepEqual(ctx.exp, [25], "the first completion of the day pays the experience");
  assert.equal(ctx.m.G.coins, 3);
  assert.equal(R.estado().racha, 3);

  respuesta = { dia: "2026-12-22", hecho: true, nueva: false, racha: 3 };
  await R.completar("2026-12-22");
  assert.deepEqual(ctx.exp, [25], "a second completion the same day pays nothing");
  assert.equal(ctx.m.G.coins, 3);
  assert.equal(R.estado().racha, 3, "and the streak does not move");
});

test("a completed day cannot be started again", async () => {
  const ctx = mundo({
    fetchImpl: async () => new Response(
      JSON.stringify({ dia: "2026-12-22", hecho: true, racha: 2, ayer: "2026-12-22" }), { status: 200 }),
  });
  const R = await cargar(JS, ctx);
  await R.sincronizar();
  assert.equal(R.estado().hecho, true);
  assert.equal(ctx.m.$("rdGo").disabled, true, "today is done: the button is disabled");
  R.abrir();
  await R.empezar();
  assert.equal(ctx.eventos.filter((e) => e[0] === "empezarDuelo").length, 0,
    "and no duel is created even if the button is forced");
});

test("a failed completion leaves the day pending, not done", async () => {
  const ctx = mundo({ fetchImpl: async () => new Response("{}", { status: 503 }) });
  const R = await cargar(JS, ctx);
  await R.completar("2026-12-22");
  assert.equal(R.estado().hecho, false, "no server, no streak: the day stays open");
  assert.ok(ctx.toasts.some((t) => /sin conexi/i.test(t)), "and the player is told why");
});

test("the panel writes the date, the streak and the state", async () => {
  const ctx = mundo({
    fetchImpl: async () => new Response(
      JSON.stringify({ dia: "2026-12-22", hecho: false, racha: 4, ayer: "2026-12-21" }), { status: 200 }),
  });
  const R = await cargar(JS, ctx);
  const hoy = R.dia();
  await R.sincronizar();
  R.pintar();
  assert.match(ctx.m.$("rdFecha").textContent, /^\d{4}-\d{2}-\d{2}( · UTC)?$/);
  assert.match(ctx.m.$("rdRacha").innerHTML, /4/);
  assert.match(ctx.m.$("rdEstado").textContent.toLowerCase(), /(falta|pendiente)/);
  assert.equal(ctx.m.$("rdGo").disabled, false, "pending and reachable: it can start");
  assert.ok(hoy, "the paint works whatever day the run happens on");
});

/**
 * Client half of discovery ([P1#37]): the HUD's "N nearby" line and the
 * by-name challenge, tested without a browser.
 *
 * The block lives inside tools/discovery_patch.py as the `JS` payload literal;
 * this harness extracts it, runs it against a stub DOM and the stub `pvpEnviar`
 * the real page provides, and drives the message handler, the panel and the
 * challenge send. The Durable Object side is covered by
 * sync/test/routes.probe.mjs (hermetic) and sync/test/e2e.test.mjs (real).
 *
 *   node tools/test_discovery.mjs
 *
 * Cases:
 *   1. "N nearby" is painted from the room's number, and 0 is a real value;
 *   2. an incoming `cerca` message updates the HUD;
 *   3. a `retoNo` says the same thing to everyone: no name, no reason, so the
 *      screen never confirms who is online;
 *   4. the challenge by name trims, caps and sends {t:'reto', n} — and refuses
 *      to send an empty name;
 *   5. the panel opens from the HUD line, submits with Enter, closes with
 *      Escape.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const py = readFileSync(join(here, "discovery_patch.py"), "utf8");
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)\"\"\"([\\s\\S]*?)\"\"\"\\s*(?:\\n|$)`));
  if (!m) throw new Error(`discovery_patch.py: block "${name}" not found`);
  return m[2];
}

/* ---------------------------------------------------------------- harness -- */
const els = new Map();
function el(id) {
  if (els.has(id)) return els.get(id);
  const e = {
    id, textContent: "", value: "", dataset: {}, disabled: false, style: {},
    focused: false, handlers: {}, onclick: null, onkeydown: null,
    classList: {
      _s: new Set(),
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
      toggle(c, on) {
        if (on === undefined) { this._s.has(c) ? this._s.delete(c) : this._s.add(c); }
        else if (on) this._s.add(c); else this._s.delete(c);
      },
      contains(c) { return this._s.has(c); },
    },
    addEventListener(t, fn) { this.handlers[t] = fn; },
    focus() { this.focused = true; },
  };
  els.set(id, e);
  return e;
}

const doc = {
  getElementById: el,
  addEventListener() {},
  body: { classList: { add() {}, remove() {}, toggle() {} } },
};

const PREAMBLE = `
/* ---- page stubs (the payload assumes the game around it) ---- */
globalThis.window = globalThis;
globalThis.addEventListener = () => {};
globalThis.document = __doc;
globalThis.__sent = [];
globalThis.__toasts = [];
function $(id){ return __doc.getElementById(id); }
function pvpEnviar(o){ globalThis.__sent.push(o); }
function toast2(t){ globalThis.__toasts.push(t); }
`;

const source = PREAMBLE + "\n" + block("JS") + "\nreturn window.__dbg.discovery;";
const run = new Function("__doc", source)(doc);

/* -------------------------------------------------------------- the cases -- */
test("1. the HUD paints the real number, zero included", () => {
  run.cercaPintar(3);
  assert.equal(el("hNearN").textContent, 3);
  run.cercaPintar(0);
  assert.equal(el("hNearN").textContent, 0);
  run.cercaPintar(-5);
  assert.equal(el("hNearN").textContent, 0, "a negative number is never painted");
});

test("2. an incoming cerca message reaches the HUD", () => {
  assert.equal(run.discoveryRecibir({ t: "cerca", n: 2 }), true);
  assert.equal(el("hNearN").textContent, 2);
  assert.equal(run.discoveryRecibir({ t: "pos", id: "x" }), false, "other messages are not ours");
});

test("3. the refusal is uniform: no name, no reason", () => {
  globalThis.__toasts.length = 0;
  run.discoveryRecibir({ t: "retoNo" });
  assert.equal(globalThis.__toasts.length, 1);
  const t = globalThis.__toasts[0];
  assert.match(t, /nivel|level/i, "it explains the window, not who is online");
  assert.doesNotMatch(t, /Beto|Ana|nadie|Nobody/i, "no name travels back");
});

test("4. the challenge by name trims, caps and sends {t:'reto', n}", () => {
  globalThis.__sent.length = 0;
  el("buscaN").value = "  Beto  ";
  run.buscaRetar();
  assert.deepEqual(globalThis.__sent, [{ t: "reto", n: "Beto" }]);

  globalThis.__sent.length = 0;
  el("buscaN").value = "x".repeat(40);
  run.buscaRetar();
  assert.equal(globalThis.__sent[0].n.length, 16, "the name is capped before it travels");

  globalThis.__sent.length = 0;
  globalThis.__toasts.length = 0;
  el("buscaN").value = "  ";
  run.buscaRetar();
  assert.equal(globalThis.__sent.length, 0, "an empty name sends nothing");
  assert.equal(globalThis.__toasts.length, 1, "and the screen asks for one");
});

test("5. the panel opens from the HUD and closes with Escape", async () => {
  run.wiring();
  run.buscaAbrir(false);
  assert.equal(el("busca").classList.contains("on"), false);
  el("hNear").onclick();
  assert.equal(el("busca").classList.contains("on"), true, "the HUD line is the door");
  await new Promise((r) => setTimeout(r, 5));
  assert.equal(el("buscaN").focused, true, "the field takes the focus");

  el("buscaN").value = "Bet o";
  globalThis.__sent.length = 0;
  el("buscaN").onkeydown({ key: "Enter", stopPropagation() {}, preventDefault() {} });
  assert.deepEqual(globalThis.__sent, [{ t: "reto", n: "Bet o" }]);
  assert.equal(el("busca").classList.contains("on"), false, "sending closes the panel");

  el("hNear").onclick();
  el("buscaN").onkeydown({ key: "Escape", stopPropagation() {}, preventDefault() {} });
  assert.equal(el("busca").classList.contains("on"), false, "Escape closes it");
});

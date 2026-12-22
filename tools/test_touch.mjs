/**
 * Touch controls tests for [P1#30].
 *
 * The mobile half of the game lives in tools/touch_patch.py as CSS, HTML and a
 * `JS` payload literal. This harness extracts the payload, runs it against
 * stubs of the page (one pad, one knob, three buttons, a coarse or fine
 * pointer) and drives the things the card asks for:
 *
 *   1. a phone shows the pad and moves the character with it;
 *   2. the buttons do what the keyboard did (E, M, Esc) by firing the same
 *      keydown the page already listens to, so no handler is duplicated;
 *   3. a desktop never sees the pad unless somebody touches the screen, and
 *      the keyboard path is left alone when it does.
 *
 * Run: node tools/test_touch.mjs
 */
import { readFileSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const repo = join(here, "..");
const py = readFileSync(join(here, "touch_patch.py"), "utf8");

/* node owns a read-only navigator: replace the property, do not assign it */
const setNavegador = (n) =>
  Object.defineProperty(globalThis, "navigator", { value: n, configurable: true, writable: true });

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`touch_patch.py: block "${name}" not found`);
  return m[2];
}

/* ------------------------------------------------------------------ stubs -- */

const PAD = { left: 14, top: 700, width: 132, height: 132 };   // a pad on a phone

function nodo(id) {
  const clases = new Set();
  const oyentes = {};
  return {
    id, style: {}, datos: {}, oyentes,
    getBoundingClientRect: () => ({
      left: PAD.left, top: PAD.top, width: PAD.width, height: PAD.height,
      right: PAD.left + PAD.width, bottom: PAD.top + PAD.height,
      x: PAD.left, y: PAD.top,
    }),
    addEventListener: (tipo, fn) => { (oyentes[tipo] = oyentes[tipo] || []).push(fn); },
    removeEventListener: () => {},
    setPointerCapture: () => {},
    releasePointerCapture: () => {},
    classList: {
      add: (c) => clases.add(c),
      remove: (c) => clases.delete(c),
      contains: (c) => clases.has(c),
      toggle: (c, on) => {
        const v = on === undefined ? !clases.has(c) : !!on;
        v ? clases.add(c) : clases.delete(c);
        return v;
      },
    },
  };
}

/** Fires a listener the payload registered on a node. */
function disparar(nodo, tipo, ev) {
  const lista = (nodo.oyentes[tipo] || []).slice();
  for (const fn of lista) fn(ev);
}

function puntero(extra = {}) {
  return {
    pointerId: 1, pointerType: "touch", clientX: 0, clientY: 0,
    preventDefault() {}, stopPropagation() {}, ...extra,
  };
}

/* --------------------------------------------------------------- the page -- */

const PREAMBLE = `
/* ---- the page, as small as the payload needs it ---- */
globalThis.window = globalThis;
const NODOS = (globalThis.NODOS = {});
const OYENTES = (globalThis.OYENTES = { doc: {}, win: {} });
const LLAVES = (globalThis.LLAVES = []);      // every keydown the page sees
globalThis.document = {
  body: { classList: (() => {
    const s = new Set();
    return { add: c => s.add(c), remove: c => s.delete(c),
             contains: c => s.has(c), toggle: (c, on) => on ? s.add(c) : s.delete(c),
             _set: s };
  })() },
  getElementById: id => (NODOS[id] = NODOS[id] || null),
  addEventListener: (tipo, fn) => { (OYENTES.doc[tipo] = OYENTES.doc[tipo] || []).push(fn); },
  dispatchEvent: ev => {
    (OYENTES.doc[ev.type] || []).forEach(fn => fn(ev));
    (OYENTES.win[ev.type] || []).forEach(fn => fn(ev));
    return true;
  },
};
globalThis.addEventListener = (tipo, fn) => { (OYENTES.win[tipo] = OYENTES.win[tipo] || []).push(fn); };
class KeyboardEvent {
  constructor(type, o) { this.type = type; Object.assign(this, o || {}); }
}
globalThis.KeyboardEvent = KeyboardEvent;
let MEDIA = globalThis.MEDIA_INICIAL || { '(pointer: coarse)': false, '(hover: none)': false };
globalThis.setMedia = (m) => { MEDIA = m; };
globalThis.matchMedia = q => ({ matches: !!MEDIA[q], media: q,
  addEventListener() {}, removeEventListener() {} });
let BUSQUEDA = globalThis.QS_INICIAL || '';
globalThis.setQS = (q) => { BUSQUEDA = q; };
globalThis.location = { get search() { return BUSQUEDA; } };
/* the nodes the payload wires: the pad, its knob and the three buttons */
globalThis.crearNodos = () => {
  const n = globalThis.nodo;
  Object.assign(NODOS, {
    joy: n("joy"), joyKnob: n("joyKnob"),
    tAct: n("tAct"), tMap: n("tMap"), tBack: n("tBack"),
  });
};
`;

const EXPORTS = `
export { TOUCH_R, TOUCH_MUERTA, TACTIL, tactilEs, tactilActivar, tactilParar,
         tactilStick, tactilPulsa, tactilPlataforma, tactilEnganchar };
export const page = { NODOS, OYENTES, LLAVES, document: globalThis.document,
  crearNodos: globalThis.crearNodos, setMedia: globalThis.setMedia, setQS: globalThis.setQS };
`;

const dir = mkdtempSync(join(tmpdir(), "touch-"));
const payloadSrc = PREAMBLE + "\n" + block("JS") + "\n" + EXPORTS + "\n";
globalThis.nodo = nodo;

let fresh = 0;
async function page({ coarse = true, qs = "", tactil = 0 }) {
  setNavegador({ maxTouchPoints: tactil });
  globalThis.MEDIA_INICIAL = { "(pointer: coarse)": coarse, "(hover: none)": coarse };
  globalThis.QS_INICIAL = qs;
  const copy = join(dir, `payload-${++fresh}.mjs`);
  writeFileSync(copy, payloadSrc);
  const m = await import(pathToFileURL(copy).href);
  m.page.setMedia({ "(pointer: coarse)": coarse, "(hover: none)": coarse });
  m.page.setQS(qs);
  m.page.crearNodos();
  return m;
}

/* ------------------------------------------------------------- detection -- */

await test("a phone is recognised, a desktop with a mouse is not", async () => {
  assert.equal((await page({ coarse: true })).tactilEs(), true);
  assert.equal((await page({ coarse: false })).tactilEs(), false,
    "fine pointer and no touch points: no pad, the keyboard is the input");
});

await test("a touch screen on a laptop counts only when it is the main input", async () => {
  // primary input is the mouse but the screen has fingers: not a phone
  assert.equal((await page({ coarse: false, tactil: 10 })).tactilEs(), false);
  // a tablet whose primary input is the finger, hover none and no mouse
  assert.equal((await page({ coarse: true, tactil: 5 })).tactilEs(), true);
});

await test("?touch=1 / ?touch=0 force it, which is what the probe uses", async () => {
  assert.equal((await page({ coarse: false, qs: "?touch=1" })).tactilEs(), true);
  assert.equal((await page({ coarse: true, qs: "?touch=0" })).tactilEs(), false);
});

await test("platform classification is what the funnel will count", async () => {
  assert.equal((await page({ coarse: true })).tactilPlataforma(), "movil");
  assert.equal((await page({ coarse: false })).tactilPlataforma(), "escritorio");
});

await test("a phone shows the controls by itself, before any tap", async () => {
  const m = await page({ coarse: true });
  assert.equal(m.TACTIL.activo, true, "detection alone is enough");
  assert.equal(m.page.document.body.classList.contains("tactil"), true);
  // and the pad works as soon as it exists in the DOM
  assert.equal(m.tactilEnganchar(), true);
  assert.equal(m.tactilEnganchar(), true, "wiring twice is a no-op");
});

await test("?touch=0 keeps a phone keyboard-only, which is the baseline probe", async () => {
  const m = await page({ coarse: true, qs: "?touch=0" });
  assert.equal(m.TACTIL.activo, false);
  assert.equal(m.page.document.body.classList.contains("tactil"), false);
});

/* ------------------------------------------------------------ the pad -- */

await test("at rest the stick is nothing, so the keyboard keeps the wheel", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  assert.equal(m.tactilStick(), null, "a pad that has not been touched moves nobody");
});

await test("a full push to the right is (1, 0) and past the rim it stays 1", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  const joy = m.page.NODOS.joy;
  const cx = PAD.left + PAD.width / 2, cy = PAD.top + PAD.height / 2;
  disparar(joy, "pointerdown", puntero({ clientX: cx, clientY: cy }));
  assert.equal(m.tactilStick(), null, "the centre is still the dead zone");
  disparar(joy, "pointermove", puntero({ clientX: cx + PAD.width / 2, clientY: cy }));
  const s = m.tactilStick();
  assert.ok(s, "a push past the dead zone produces a vector");
  assert.ok(Math.abs(s.x - 1) < 1e-6, `x=${s.x}`);
  assert.ok(Math.abs(s.y) < 1e-6, `y=${s.y}`);
  assert.ok(Math.abs(s.mag - 1) < 1e-6, `mag=${s.mag}`);
  // pushed far outside the pad the magnitude saturates at 1 instead of growing
  disparar(joy, "pointermove", puntero({ clientX: cx + PAD.width * 3, clientY: cy }));
  const lejos = m.tactilStick();
  assert.ok(Math.abs(lejos.mag - 1) < 1e-6, `clamped: mag=${lejos.mag}`);
  assert.ok(Math.abs(lejos.x - 1) < 1e-6, "direction preserved");
});

await test("the stick is analog, and up is forward (screen y grows downwards)", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  const joy = m.page.NODOS.joy;
  const cx = PAD.left + PAD.width / 2, cy = PAD.top + PAD.height / 2;
  disparar(joy, "pointerdown", puntero({ clientX: cx, clientY: cy - PAD.height / 4 }));
  const s = m.tactilStick();
  assert.ok(s.y < -0.4, `up is negative y (got ${s.y})`);
  assert.ok(Math.abs(s.x) < 1e-6);
  assert.ok(s.mag > 0.4 && s.mag < 0.6, `half way is half (got ${s.mag})`);
});

await test("letting go stops the character", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  const joy = m.page.NODOS.joy;
  const cx = PAD.left + PAD.width / 2, cy = PAD.top + PAD.height / 2;
  disparar(joy, "pointerdown", puntero({ clientX: cx + 40, clientY: cy }));
  assert.ok(m.tactilStick(), "moving");
  disparar(joy, "pointerup", puntero({ clientX: cx + 40, clientY: cy }));
  assert.equal(m.tactilStick(), null, "released: no vector");
  assert.ok(Math.abs(m.TACTIL.x) < 1e-9 && Math.abs(m.TACTIL.y) < 1e-9);
});

await test("a second finger does not steal the stick", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  const joy = m.page.NODOS.joy;
  const cx = PAD.left + PAD.width / 2, cy = PAD.top + PAD.height / 2;
  disparar(joy, "pointerdown", puntero({ pointerId: 7, clientX: cx + 60, clientY: cy }));
  disparar(joy, "pointermove", puntero({ pointerId: 9, clientX: cx - 60, clientY: cy }));
  const s = m.tactilStick();
  assert.ok(s.x > 0.8, `the first finger keeps it (x=${s.x})`);
  disparar(joy, "pointerup", puntero({ pointerId: 9 }));
  assert.ok(m.tactilStick(), "the wrong finger lifting does not release it");
  disparar(joy, "pointerup", puntero({ pointerId: 7 }));
  assert.equal(m.tactilStick(), null);
});

/* --------------------------------------------------------- the buttons -- */

await test("the action button fires the same keydown the page already listens to", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  let visto = null;
  m.page.OYENTES.doc.keydown = [(ev) => { visto = ev; }];
  disparar(m.page.NODOS.tAct, "pointerdown", puntero());
  assert.ok(visto, "one keydown reached the page");
  assert.equal(visto.code, "KeyE", "E: talk at the inn, challenge a player");
  assert.equal(visto.key, "e");
  assert.equal(visto.bubbles, true, "it must reach window listeners too");
});

await test("map and back do what M and Esc did", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  const vistos = [];
  m.page.OYENTES.doc.keydown = [(ev) => vistos.push(ev.code + "/" + ev.key)];
  disparar(m.page.NODOS.tMap, "pointerdown", puntero());
  disparar(m.page.NODOS.tBack, "pointerdown", puntero());
  assert.deepEqual(vistos, ["KeyM/m", "Escape/Escape"]);
});

/* --------------------------------------------------------- coexistence -- */

await test("nothing is shown on a desktop until a finger touches the screen", async () => {
  const m = await page({ coarse: false });
  assert.equal(m.tactilEs(), false);
  assert.equal(m.page.document.body.classList.contains("tactil"), false);
  assert.equal(m.TACTIL.activo, false);
  // a hybrid laptop: the first touch wakes the controls, the mouse never does
  const dedoGlobal = m.page.OYENTES.win.pointerdown || [];
  assert.ok(dedoGlobal.length, "the page listens for the wake-up touch");
  for (const fn of dedoGlobal) fn(puntero({ pointerType: "mouse" }));
  assert.equal(m.TACTIL.activo, false, "the mouse does not wake them");
  for (const fn of dedoGlobal) fn(puntero({ pointerType: "touch" }));
  assert.equal(m.TACTIL.activo, true, "the finger does");
  assert.equal(m.page.document.body.classList.contains("tactil"), true);
});

await test("activating twice is harmless and stopping resets the stick", async () => {
  const m = await page({ coarse: true });
  assert.equal(m.tactilActivar(), true);
  assert.ok(m.tactilActivar(), "idempotent");
  const joy = m.page.NODOS.joy;
  const cx = PAD.left + PAD.width / 2, cy = PAD.top + PAD.height / 2;
  disparar(joy, "pointerdown", puntero({ clientX: cx + 40, clientY: cy }));
  m.tactilParar();
  assert.equal(m.TACTIL.activo, false);
  assert.equal(m.tactilStick(), null);
  assert.equal(m.page.document.body.classList.contains("tactil"), false);
});

await test("the pad is wired only once, however many times it is activated", async () => {
  const m = await page({ coarse: true });
  m.tactilActivar();
  const antes = (m.page.NODOS.joy.oyentes.pointerdown || []).length;
  m.tactilActivar();
  const despues = (m.page.NODOS.joy.oyentes.pointerdown || []).length;
  assert.equal(despues, antes, `handlers must not pile up (${antes} -> ${despues})`);
});

// the movement hook is what turns the stick into walking: it is page code, not
// payload code, so it is asserted on the built artifact rather than here
await test("the artifact carries the pad, the buttons and the movement hook", async () => {
  const html = readFileSync(join(repo, "demo/ccarf-arena-demo.html"), "utf8");
  assert.ok(html.includes('name="viewport"'), "a phone needs the viewport meta");
  assert.ok(/name="viewport"[^>]*width=device-width/.test(html), "width=device-width");
  assert.ok(html.includes('id="joy"'), "the pad is in the page");
  assert.ok(html.includes('id="joyKnob"'), "with its knob");
  assert.ok(html.includes('id="tAct"') && html.includes('id="tMap"') && html.includes('id="tBack"'),
    "the three action buttons");
  assert.match(html, /#joy[^{]*\{[^}]*display:none/, "the pad is hidden by default");
  assert.ok(html.includes("body.tactil #joy"), "and shown by the body class");
  assert.ok(html.includes("__tactil.stick()"), "the game loop asks the stick for a vector");
  assert.ok(html.includes("(keys['up']?1:0) - (keys['down']?1:0)"),
    "the keyboard path is still there: touch adds, it does not replace");
  assert.match(html, /touch-action\s*:\s*none/, "no page scroll while playing");
  assert.ok(html.includes("env(safe-area-inset-bottom)"),
    "the controls stay off the home indicator");
});

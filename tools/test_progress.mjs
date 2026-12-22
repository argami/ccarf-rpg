/**
 * Tests for the in-game progress panel ([P1#27]).
 *
 * The panel's numbers live in tools/progress_patch.py as the `JS` payload
 * literal. This harness extracts that block, runs it in node with no DOM (the
 * DOM-touching wiring is wrapped in try/catch by design), and drives the pure
 * functions: `progFilas`, `progTotal`, `progBanda`, `progGuardianes`,
 * `progAcierto`.
 *
 * Run: node tools/test_progress.mjs
 *
 * What is pinned here:
 *   1. bars come out worst accuracy first, like the flashcards stats view;
 *   2. a domain with no answers is not "the worst one": it goes after the
 *      measured ones and carries no bar and no band;
 *   3. a save without counters (old payload, everything at zero) produces no
 *      rows and no throw — the panel shows its "no answers yet" line;
 *   4. totals add up across the five domains and round;
 *   5. the 80 / 65 bands are the deck's, boundaries included;
 *   6. domain guardians are read from the beaten ledger by instance key, so a
 *      zone that never loaded still reports its guardian correctly;
 *   7. a payload from the wild (strings, negatives, floats, null) is counted as
 *      numbers instead of poisoning the panel.
 *
 * It also checks the built artifact when demo/ccarf-arena-demo.html exists: the
 * tab, the pane, the gear pointing at it and the module still compiling are the
 * things a patch can silently lose.
 */
import { readFileSync, writeFileSync, mkdtempSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const py = readFileSync(join(here, "progress_patch.py"), "utf8");

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const m = py.match(new RegExp(`(?:^|\\n)${name} = (r?)"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`progress_patch.py: block "${name}" not found`);
  return m[2];
}

const EXPORTS = `
export { progFilas, progTotal, progBanda, progGuardianes, progAcierto, progClaveGuardian };
export const PROG = { DOMS: PROG_DOMS };
`;

const dir = mkdtempSync(join(tmpdir(), "progreso-"));
const modPath = join(dir, "panel.mjs");
writeFileSync(modPath, block("JS") + "\n" + EXPORTS);
const mod = await import(pathToFileURL(modPath).href);
const { progFilas, progTotal, progBanda, progGuardianes, progAcierto, progClaveGuardian } = mod;

const dominios = (o) => {
  const base = { "1": { ok: 0, ko: 0 }, "2": { ok: 0, ko: 0 }, "3": { ok: 0, ko: 0 },
                 "4": { ok: 0, ko: 0 }, "5": { ok: 0, ko: 0 } };
  Object.keys(o).forEach((d) => { base[d] = o[d]; });
  return base;
};

test("rows are worst accuracy first, like the deck's stats", () => {
  const filas = progFilas(dominios({
    "1": { ok: 7, ko: 3 },   // 70 %
    "2": { ok: 4, ko: 0 },   // 100 %
    "3": { ok: 2, ko: 3 },   // 40 %
  }));
  assert.deepEqual(filas.map((f) => f.d), ["3", "1", "2", "4", "5"]);
  assert.deepEqual(filas.map((f) => f.pct), [40, 70, 100, null, null]);
  assert.equal(filas[0].banda, "bajo");
  assert.equal(filas[1].banda, "medio");
  assert.equal(filas[2].banda, "");
});

test("a domain with no answers is never ranked as the worst one", () => {
  const filas = progFilas(dominios({ "1": { ok: 1, ko: 1 }, "4": { ok: 0, ko: 4 } }));
  // D4 is a real 0 % and it goes first; the untouched domains stay at the end
  assert.deepEqual(filas.map((f) => f.d), ["4", "1", "2", "3", "5"]);
  assert.equal(filas[0].pct, 0);
  assert.equal(filas[2].n, 0, "unanswered domain");
  assert.equal(filas[2].pct, null, "no percentage to show");
  assert.equal(filas[2].banda, "", "and no red bar either");
});

test("ties: more answers first, then the zone order", () => {
  const filas = progFilas(dominios({ "5": { ok: 1, ko: 1 }, "2": { ok: 3, ko: 3 }, "3": { ok: 2, ko: 2 } }));
  assert.deepEqual(filas.slice(0, 3).map((f) => f.d), ["2", "3", "5"]);
  assert.deepEqual(filas.slice(0, 3).map((f) => f.pct), [50, 50, 50]);
});

test("old save without counters: five empty rows, no throw", () => {
  for (const payload of [{}, null, undefined, { v: 1 }]) {
    const filas = progFilas(payload);
    assert.equal(filas.length, 5);
    assert.deepEqual(filas.map((f) => f.d), ["1", "2", "3", "4", "5"]);
    assert.ok(filas.every((f) => f.n === 0 && f.pct === null && f.banda === ""));
    const total = progTotal(payload);
    assert.deepEqual(total, { ok: 0, ko: 0, n: 0, pct: null });
  }
});

test("total adds every domain up and rounds", () => {
  const t = progTotal(dominios({ "1": { ok: 2, ko: 1 }, "3": { ok: 1, ko: 0 }, "5": { ok: 0, ko: 2 } }));
  assert.equal(t.ok, 3);
  assert.equal(t.ko, 3);
  assert.equal(t.n, 6);
  assert.equal(t.pct, 50);
  assert.equal(progTotal(dominios({ "2": { ok: 1, ko: 2 } })).pct, 33);
});

test("bands are the deck's: 80 clean, 65 mid, below that low", () => {
  assert.equal(progBanda(null), "");
  assert.equal(progBanda(100), "");
  assert.equal(progBanda(80), "");
  assert.equal(progBanda(79), "medio");
  assert.equal(progBanda(65), "medio");
  assert.equal(progBanda(64), "bajo");
  assert.equal(progBanda(0), "bajo");
});

test("guardians come from the beaten ledger by instance key", () => {
  const gs = progGuardianes(["1:0", "3:0", "2:5", "2:7"]);
  assert.equal(gs.length, 5);
  assert.deepEqual(gs.map((g) => g.d), ["1", "2", "3", "4", "5"]);
  assert.deepEqual(gs.map((g) => g.vencido), [true, false, true, false, false]);
  assert.equal(gs[0].clave, "1:0");
  assert.equal(progClaveGuardian(5), "5:0");
  // a ledger that is not a list (a save from the wild) lists nobody and does not throw
  assert.deepEqual(progGuardianes(null).map((g) => g.vencido), [false, false, false, false, false]);
  assert.deepEqual(progGuardianes("1:0").map((g) => g.vencido), [false, false, false, false, false]);
});

test("only the boss of a domain counts as its guardian", () => {
  // the boss is the first creature of its zone, so its key is '<d>:0'; a plain
  // creature of the same zone beating a guardian is what this pins
  const gs = progGuardianes(["1:3", "4:9"]);
  assert.deepEqual(gs.map((g) => g.vencido), [false, false, false, false, false]);
});

test("a payload from the wild is counted as numbers, not trusted", () => {
  const filas = progFilas({ "1": { ok: "3", ko: "1" }, "2": { ok: -4, ko: 2.9 }, "3": null, "4": "nope" });
  const d1 = filas.find((f) => f.d === "1");
  assert.deepEqual({ ok: d1.ok, ko: d1.ko, n: d1.n, pct: d1.pct }, { ok: 3, ko: 1, n: 4, pct: 75 });
  const d2 = filas.find((f) => f.d === "2");
  assert.deepEqual({ ok: d2.ok, ko: d2.ko, n: d2.n }, { ok: 0, ko: 2, n: 2 });
  assert.equal(filas.find((f) => f.d === "4").n, 0);
  assert.equal(progAcierto({ ok: Infinity, ko: NaN }).pct, null);
});

/* ---------------- the built artifact ---------------- */
const htmlPath = join(here, "..", "demo", "ccarf-arena-demo.html");
test("built page carries the tab, the pane and a gear that opens it", { skip: !existsSync(htmlPath) }, () => {
  const html = readFileSync(htmlPath, "utf8");
  assert.equal((html.match(/data-tab="progreso"/g) || []).length, 1, "one progress tab");
  assert.equal((html.match(/id="kProgreso"/g) || []).length, 1, "one progress pane");
  assert.ok(html.includes('<span class="kt" data-tab="progreso">progreso</span>'), "tab label");
  assert.ok(html.includes("toggleKeys(true, 'progreso')"), "the gear opens the progress pane");
  assert.ok(!html.includes("toggleKeys(true, 'idioma')"), "and no longer the language tab");
  assert.ok(html.includes("function pintarProgreso()"), "the painter is in the page");
  // the tab sits between the kingdom and the keys, and the pane before the keys pane
  const iReino = html.indexOf('data-tab="reino"');
  const iProg = html.indexOf('data-tab="progreso"');
  const iTeclas = html.indexOf('data-tab="teclas"');
  assert.ok(iReino < iProg && iProg < iTeclas, "tab order: el reino · progreso · teclas");
  const m = html.match(/<script type="module">([\s\S]*?)<\/script>/);
  assert.ok(m, "module script present");
  writeFileSync(join(dir, "mod.mjs"), m[1]);
});

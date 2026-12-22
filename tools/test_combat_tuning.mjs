/**
 * Combat tuning tests ([P1#25]).
 *
 * The tuning is a block of named constants plus a clock that reads the
 * question. This harness reads the built page (not the patch source) and
 * proves three things a reviewer cannot eyeball:
 *
 *   1. the constants are the tuned values, and they are the ONLY place the
 *      numbers live: every old literal (`darExp(12)`, `herir(10)`,
 *      `G.coins += 5`, `EXP_NIVEL = 144`, a flat `T_PREGUNTA = 60`...) is gone;
 *   2. the clock really is per question and really is `margen + words/wpm`,
 *      including the clamps — executed, not grepped;
 *   3. the prose that quotes a number (help screen, flee button) still quotes
 *      the constant, so tuning cannot leave the game lying to the player.
 *
 * Run: node tools/test_combat_tuning.mjs
 */
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const page = readFileSync(join(here, "..", "demo", "ccarf-arena-demo.html"), "utf8");

/** The block the page ships, from `const HP_BASE` to the end of relojDe. */
function bloque() {
  const start = page.indexOf("// ================= combat tuning (P1#25)");
  assert.ok(start > 0, "the tuning block is in the built page");
  const end = page.indexOf("\nconst G = {", start);
  assert.ok(end > start, "the block ends before the player state");
  return page.slice(start, end);
}
const BLOQUE = bloque();

/** Run an expression of the block in a scope that only has the block. */
function evaluar(expr) {
  const fn = new Function(BLOQUE + "\nreturn (" + expr + ");");
  return fn();
}

const valores = evaluar("({ HP_BASE, HP_NIVEL, EXP_NIVEL, NIVEL_TOPE, DMG, EXP_PREMIO," +
                        "  MON_PREMIO, CURA_PREMIO, T_LECTURA, T_PREGUNTA })");

test("the tuned constants are the measured values", () => {
  assert.equal(valores.HP_BASE, 100);
  assert.equal(valores.HP_NIVEL, 20);
  assert.equal(valores.EXP_NIVEL, 60, "four creature wins per level");
  assert.equal(valores.NIVEL_TOPE, 5);
  assert.deepEqual(valores.DMG, { mob: 8, pvp: 15, pvpCierre: 10 });
  assert.deepEqual(valores.EXP_PREMIO, { mob: 15, pvp: 60, huir: 10 });
  assert.deepEqual(valores.MON_PREMIO, { mob: 2, pvp: 5 });
  assert.equal(valores.CURA_PREMIO, 15);
  assert.deepEqual(valores.T_LECTURA, { wpm: 150, margen: 30, min: 45, max: 120 });
});

test("no combat number is hard-coded outside the block", () => {
  const fuera = page.slice(0, page.indexOf("// ================= combat tuning (P1#25)")) +
                page.slice(page.indexOf("\nconst G = {"));
  const prohibidos = [
    "EXP_NIVEL = 144", "pvp:25", "mob:10", "T_PREGUNTA = 60",
    "darExp(12)", "darExp(60)", "darExp(fin.exp || 60)",
    "herir(10)", "G.coins += 5", "G.coins += 2", "G.hp + 15",
    "100 + 20*(lvl-1)", "144 por nivel",
  ];
  for (const p of prohibidos) {
    assert.equal(fuera.includes(p), false, `still hard-coded: ${p}`);
  }
});

test("the clock reads the question: margen + words / wpm, clamped", () => {
  const reloj = evaluar("relojDe");
  const preg = (palabras) => ({ s: "x ".repeat(palabras - 2), q: "y", o: ["z"] });
  // the bank's real sizes: 138 words median, 170 at p95, 191 max, 50 min
  assert.equal(reloj(preg(138)), 85);   // 30 + 138/150*60 = 85.2
  assert.equal(reloj(preg(170)), 98);   // 30 + 68 = 98
  assert.equal(reloj(preg(191)), 106);  // 30 + 76.4
  assert.equal(reloj(preg(50)), 50);    // 30 + 20 = 50
  assert.equal(reloj(preg(10)), 45, "clamped up to T_LECTURA.min");
  assert.equal(reloj(preg(1000)), 120, "clamped down to T_LECTURA.max");
  assert.equal(reloj(null), 45, "no question, no crash: the floor");
});

test("every question starts its own clock and the bar divides by it", () => {
  assert.match(page, /D\.t = D\.t0 = relojDe\(c\);/);
  assert.match(page, /D\.t \/ \(D\.t0 \|\| T_PREGUNTA\) \* 100/);
  // a timeout reports the window the question had, not a global 60 s
  assert.match(page, /\(D\.t0 \|\| T_PREGUNTA\) \* 1000/);
});

test("prizes quote the constants in the wallet and in the text", () => {
  assert.match(page, /darExp\(EXP_PREMIO\.mob\)/);
  assert.match(page, /darExp\(EXP_PREMIO\.pvp\)/);
  assert.match(page, /G\.coins \+= MON_PREMIO\.mob;/);
  assert.match(page, /G\.coins \+= MON_PREMIO\.pvp;/);
  assert.match(page, /G\.hp \+ CURA_PREMIO/);
  assert.match(page, /herir\(DMG\.pvpCierre\)/);
  assert.match(page, /const COSTE_ESCAPE = EXP_PREMIO\.huir;/);
  assert.match(page, /'Criatura vencida\. <b>\+' \+ EXP_PREMIO\.mob/);
  assert.match(page, /'Has ganado\. <b>\+' \+ EXP_PREMIO\.pvp/);
});

test("the prose that quotes a number follows the constant", () => {
  assert.match(page, /Cada acierto deja experiencia: 60 por nivel/);
  assert.equal(page.includes("144 por nivel"), false);
  assert.match(page, /cinco preguntas y 15 de da&ntilde;o por fallo/);
  assert.equal(page.includes("25 de da&ntilde;o por fallo"), false);
  // the flee button prints the cost it charges
  assert.match(page, /escapar <b>−10 exp<\/b>/);
  assert.equal(/COSTE_ESCAPE = 10;/.test(page), false);
});

test("the measurement handle exposes the live values", () => {
  assert.match(page, /window\.__dbg\.combate = \{/);
  for (const campo of ["get hp()", "get exp()", "get lvl()", "get expNivel()",
                       "dmg:", "premios:", "monedas:", "cura:", "lectura:", "relojDe"]) {
    assert.ok(page.includes(campo), `handle is missing ${campo}`);
  }
});

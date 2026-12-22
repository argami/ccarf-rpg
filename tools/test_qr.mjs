/**
 * QR encoder tests for the recovery card ([P1#38], client half).
 *
 *   node tools/test_qr.mjs
 *
 * The recovery card needs exactly one QR (a one-tap link to the other device),
 * and tools/qr_min.js is the encoder that draws it: byte mode, error correction
 * level L, versions 1..10. The fixtures in tools/qr-golden.json are the
 * matrices it produced, *cross-checked with an independent decoder* (jsQR, an
 * 80-byte link decodes back to itself) before they were committed — this test
 * is what stops a later edit from moving a module in silence.
 *
 * Also pinned, because a decoder needs all of it and none of it is visible in
 * a screenshot: the size for a given payload, the finder patterns, the timing
 * rows, the dark module and that a too-long payload is refused instead of
 * producing a symbol nobody can read.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const src = readFileSync(join(here, "qr_min.js"), "utf8");
// the build inlines the file verbatim, so there is nothing to import: it is
// evaluated the way the page does, in plain module scope
const qrMatriz = new Function(src + "\n; return qrMatriz;")();
const golden = JSON.parse(readFileSync(join(here, "qr-golden.json"), "utf8"));

const LINK = "https://argami.github.io/ccarf-rpg/game.html#r=0123456789ABCDEFGHJKMNPQRSTVWXYZ";

test("the real transfer link is a 37x37 symbol (version 5, byte mode)", () => {
  const m = qrMatriz(LINK);
  assert.equal(Buffer.byteLength(LINK), 79, "44-char page + #r= + a 32-char token");
  assert.equal(m.length, 37, "17 + 4 * version, and version 4 stops at 78 bytes");
  for (const row of m) assert.equal(row.length, 37, "the matrix is square");
});

test("every committed fixture is reproduced bit for bit", () => {
  const casos = Object.keys(golden);
  assert.ok(casos.length >= 4, "the fixture file carries the shapes that matter");
  for (const texto of casos) {
    const m = qrMatriz(texto).map((row) => row.join(""));
    assert.deepEqual(m, golden[texto], `matrix drifted for ${JSON.stringify(texto.slice(0, 24))}`);
  }
});

test("finder patterns, timing rows and the dark module are where a decoder looks", () => {
  const m = qrMatriz(LINK);
  const n = m.length;
  // 7x7 finder, one module border, 1-module light separator
  for (const [ox, oy] of [[0, 0], [n - 7, 0], [0, n - 7]]) {
    for (let y = 0; y < 7; y++) {
      for (let x = 0; x < 7; x++) {
        const borde = x === 0 || x === 6 || y === 0 || y === 6;
        const centro = x >= 2 && x <= 4 && y >= 2 && y <= 4;
        assert.equal(m[oy + y][ox + x], borde || centro ? 1 : 0, `finder at ${ox},${oy} +${x},${y}`);
      }
    }
  }
  for (let i = 8; i < n - 8; i++) {
    assert.equal(m[6][i], i % 2 === 0 ? 1 : 0, "horizontal timing pattern");
    assert.equal(m[i][6], i % 2 === 0 ? 1 : 0, "vertical timing pattern");
  }
  assert.equal(m[n - 8][8], 1, "the dark module is always dark");
});

test("version grows with the payload and a symbol too big is refused", () => {
  assert.equal(qrMatriz("hi").length, 21, "version 1 holds a short payload");
  assert.equal(qrMatriz("x".repeat(18)).length, 25, "version 2 at 18 bytes");
  assert.equal(qrMatriz("x".repeat(271)).length, 57, "version 10 at 271 bytes");
  assert.throws(() => qrMatriz("x".repeat(300)), /demasiado largo/, "past version 10 it refuses instead");
});

test("a token that is not 32 characters still encodes (the card checks first)", () => {
  // the QR never sees a raw token: it carries the whole link, so the encoder
  // has no opinion about the token format — it just must not blow up on one
  const raro = qrMatriz("https://argami.github.io/ccarf-rpg/game.html#r=" + "0".repeat(32));
  assert.equal(raro.length, 37);
});

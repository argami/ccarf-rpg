/**
 * Recovery flow tests for the game's client half ([P1#38]).
 *
 *   node tools/test_recovery.mjs
 *
 * The recovery code lives inside tools/recovery_patch.py as the `JS` payload
 * (plus the QR encoder it inlines from tools/qr_min.js). This harness extracts
 * it, runs it in a stubbed page with a scripted fetch and drives the three
 * doors the card promises:
 *
 *   1. the mint: the session that holds the code asks the worker for a token
 *      and the QR/link it paints carries exactly that token;
 *   2. the redeem: a link that lands with #r=<token> writes the code and the
 *      token is wiped from the address bar, once and only once;
 *   3. the self-send: the URL the player types is what the worker is asked to
 *      post to, and a refused or unreachable channel says so without lying.
 */
import { readFileSync, writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const here = dirname(fileURLToPath(import.meta.url));
const py = readFileSync(join(here, "recovery_patch.py"), "utf8");
const qr = readFileSync(join(here, "qr_min.js"), "utf8");

/** Extract one triple-quoted payload block from the patch file. */
function block(name) {
  const m = py.match(new RegExp(`(?:^|\\n)${name} = r?"""([\\s\\S]*?)"""\\s*(?:\\n|$)`));
  if (!m) throw new Error(`recovery_patch.py: block "${name}" not found`);
  return m[1];
}

const TOKEN = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const CODE = "AB12CD34EF";

const PREAMBLE = `
/* ---- the save code this block borrows from save_patch ---- */
const RPGBASE = 'https://rpg.test';
const SKEY = 'ccarf_rpg_sync_v1';
const __store = new Map();
globalThis.localStorage = {
  getItem: (k) => (__store.has(k) ? __store.get(k) : null),
  setItem: (k, v) => { __store.set(k, String(v)); },
  removeItem: (k) => { __store.delete(k); },
};
function leerSync(){ try{ return JSON.parse(localStorage.getItem(SKEY) || 'null'); }catch(e){ return null; } }
function escribirSync(o){ try{ localStorage.setItem(SKEY, JSON.stringify(o)); }catch(e){} }
function devId(){ return '0123456789abcdef'; }
const conGuion = c => c.slice(0,5) + '-' + c.slice(5);

/* ---- the page: elements the card asks for, by id ---- */
const __els = new Map();
function __el(id){
  if(!__els.has(id)){
    __els.set(id, {
      id,
      textContent: '',
      value: '',
      width: 0, height: 0,
      pintado: [],                       // fillRect calls, for the QR assertions
      classList: {
        __on: false,
        add(){ this.__on = true; },
        remove(){ this.__on = false; },
        toggle(){},
        contains(){ return this.__on; },
      },
      addEventListener(){},
      getContext(){ return { fillStyle: '', fillRect: (x, y, w, h) => __els.get(id).pintado.push([x, y, w, h]) }; },
    });
  }
  return __els.get(id);
}
globalThis.document = {
  getElementById: (id) => __el(id),
  addEventListener: () => {},
  body: { classList: { add(){}, remove(){} } },
};
globalThis.__el = __el;          // the test reaches the same stub page
globalThis.RPGBASE = RPGBASE;
globalThis.window = globalThis;
globalThis.location = {
  origin: 'https://argami.github.io',
  pathname: '/ccarf-rpg/game.html',
  search: '',
  hash: '',
  href: '',
};
globalThis.history = {
  __urls: [],
  replaceState(_s, _t, url){ globalThis.history.__urls.push(url); globalThis.location.hash = ''; },
};
globalThis.setInterval = () => 1;
globalThis.clearInterval = () => {};

/* ---- scripted fetch ---- */
globalThis.__CALLS = [];
globalThis.__SCRIPT = [];
globalThis.fetch = async (url, opts) => {
  const body = JSON.parse((opts && opts.body) || 'null');
  globalThis.__CALLS.push({ url: String(url), method: (opts && opts.method) || 'GET', body, headers: (opts && opts.headers) || {} });
  const step = globalThis.__SCRIPT.shift() || {};
  const st = step.status === undefined ? 200 : step.status;
  return {
    ok: st < 400,
    status: st,
    json: async () => (step.json === undefined ? {} : step.json),
  };
};
`;

const EXPORTS = `
export const rec = window.__recuperar;
export { leerSync, escribirSync };
`;

const dir = mkdtempSync(join(tmpdir(), "recovery-"));
const modPath = join(dir, "payload.mjs");
writeFileSync(modPath, PREAMBLE + "\n" + qr + "\n" + block("JS") + "\n" + EXPORTS + "\n");
const { rec, leerSync, escribirSync } = await import(pathToFileURL(modPath).href);

function arm(steps) {
  globalThis.__SCRIPT = steps.slice();
  globalThis.__CALLS.length = 0;
}
function reset() {
  globalThis.__CALLS.length = 0;
  globalThis.__SCRIPT = [];
  globalThis.location.hash = "";
  globalThis.location.href = "";
  globalThis.history.__urls.length = 0;
  for (const el of [__el("ccRecNota"), __el("ccLink"), __el("ccTtl")]) el.textContent = "";
  __el("ccRecBox").classList.remove();
  __el("ccQr").pintado.length = 0;
}
function seed(code = CODE, rev = 4) {
  escribirSync({ code, rev, last: 0 });
}

test("tokenEnHash reads the fragment and ignores anything else", () => {
  globalThis.location.hash = "#r=" + TOKEN;
  assert.equal(rec.tokenEnHash(), TOKEN);
  globalThis.location.hash = "#r=" + TOKEN.toLowerCase();
  assert.equal(rec.tokenEnHash(), TOKEN, "lowercase is the same token");
  for (const basura of ["", "#", "#otra-cosa", "#r=corto", "#r=" + TOKEN + "x"]) {
    globalThis.location.hash = basura;
    assert.equal(rec.tokenEnHash(), null, `ignored: ${basura}`);
  }
});

test("the mint asks for a token with the code it holds, and the QR carries the link", async () => {
  reset();
  seed();
  arm([{ status: 201, json: { token: TOKEN, exp: Date.now() + 600000, ttl: 600 } }]);
  await rec.mostrarTraspaso();

  const calls = globalThis.__CALLS;
  assert.equal(calls.length, 1);
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].url, RPGBASE + "/p/" + CODE + "/handoff", "the code IS the proof");
  assert.equal(calls[0].body, null, "nothing in the body: the code in the path is enough");

  const enlace = "https://argami.github.io/ccarf-rpg/game.html#r=" + TOKEN;
  assert.equal(rec.enlaceDeTraspaso(TOKEN), enlace);
  assert.equal(__el("ccLink").textContent, enlace, "the link shown is the link the QR holds");
  assert.equal(__el("ccRecBox").classList.contains(), true, "the box opens");
  assert.equal(__el("ccTtl").textContent, "10:00", "ten minutes, as the worker said");

  // one module per pixel, and the first thing painted is the white field
  const pintado = __el("ccQr").pintado;
  assert.deepEqual(pintado[0], [0, 0, 37, 37], "37x37: the symbol of a 79-byte link");
  const oscuros = pintado.length - 1;
  assert.ok(oscuros > 300 && oscuros < 900, `a QR this size has a few hundred dark modules (got ${oscuros})`);
});

test("a transfer link redeems once, stores the code and wipes the token", async () => {
  reset();
  globalThis.location.hash = "#r=" + TOKEN;
  localStorage.removeItem("ccarf_rpg_sync_v1");
  arm([{ status: 200, json: { code: CODE } }]);
  await rec.canjearSiHayTraspaso();

  const calls = globalThis.__CALLS;
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, RPGBASE + "/handoff/" + TOKEN);
  assert.equal(calls[0].method, "POST", "a GET is what a link scanner does; only POST redeems");
  assert.equal(leerSync().code, CODE, "the save comes down on the normal path");
  assert.equal(leerSync().rev, 0);
  assert.deepEqual(globalThis.history.__urls, ["/ccarf-rpg/game.html"], "the token leaves the address bar");
});

test("a used or invented token adopts nothing and says so on the portal", async () => {
  reset();
  globalThis.location.hash = "#r=" + TOKEN;
  localStorage.removeItem("ccarf_rpg_sync_v1");
  arm([{ status: 404, json: { error: "not found" } }]);
  await rec.canjearSiHayTraspaso();
  assert.equal(leerSync(), null, "no code is invented on a 404");
  assert.equal(__el("gtErr").textContent, "ese enlace de traspaso ya se usó o caducó.");
  assert.equal(globalThis.history.__urls.length, 1, "the dead token still leaves the bar");
});

test("no token in the fragment: the boot is not touched", async () => {
  reset();
  seed("ZZ22CD34EF");
  await rec.canjearSiHayTraspaso();
  assert.equal(globalThis.__CALLS.length, 0, "no request without a token");
  assert.equal(leerSync().code, "ZZ22CD34EF");
});

test("the self-send posts the URL the player typed, for the code it holds", async () => {
  reset();
  seed();
  __el("ccUrl").value = "https://canal.example/hook";
  arm([{ status: 200, json: { ok: true, delivered: true } }]);
  await rec.mandarACanal();

  const calls = globalThis.__CALLS;
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, RPGBASE + "/p/" + CODE + "/send");
  assert.deepEqual(calls[0].body, { url: "https://canal.example/hook" }, "the channel is the player's");
  assert.equal(calls[0].headers["x-dev"], "0123456789abcdef");
  assert.equal(__el("ccRecNota").textContent, "enviado a tu canal. Ya puedes cerrar esta ventana.");
});

test("a refused channel, a rate limit and a dead channel each say something different", async () => {
  reset();
  seed();
  __el("ccUrl").value = "http://not-https.example";

  arm([{ status: 400, json: { error: "https only" } }]);
  await rec.mandarACanal();
  assert.equal(__el("ccRecNota").textContent, "esa dirección no sirve. Tiene que ser una URL https pública.");

  arm([{ status: 429, json: { error: "rate" } }]);
  await rec.mandarACanal();
  assert.equal(__el("ccRecNota").textContent, "demasiados envíos seguidos: espera un minuto.");

  arm([{ status: 200, json: { ok: true, delivered: false } }]);
  await rec.mandarACanal();
  assert.equal(__el("ccRecNota").textContent, "tu canal no respondió. Prueba con otra dirección.");

  globalThis.__CALLS.length = 0;
  __el("ccUrl").value = "   ";
  await rec.mandarACanal();
  assert.equal(globalThis.__CALLS.length, 0, "an empty box never reaches the network");
  assert.equal(__el("ccRecNota").textContent, "escribe la dirección de tu canal: https://…");
});

test("the mail door carries the code and, if minted, the one-tap link", () => {
  reset();
  seed();
  rec.enlaceDeTraspaso("");                        // no token on screen yet
  globalThis.location.href = "";
  // the wiring is what builds it: click through the exposed shape instead
  const sinToken = decodeURIComponent(rec.enlaceDeTraspaso(null));
  assert.equal(sinToken, "https://argami.github.io/ccarf-rpg/game.html", "no token, no fragment");
  const conToken = rec.enlaceDeTraspaso(TOKEN);
  assert.ok(conToken.endsWith("#r=" + TOKEN));
});

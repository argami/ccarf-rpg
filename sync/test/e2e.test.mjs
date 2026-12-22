#!/usr/bin/env node
/**
 * The kingdom's worker, end to end against a local `wrangler dev`.
 *
 *   cd sync && node test/e2e.test.mjs
 *   node test/e2e.test.mjs --port 9187 --wrangler wrangler@4.173.1
 *
 * Requires Node >= 22 (built-in WebSocket + fetch) and network on the first
 * run (npx fetches wrangler). Hermetic: D1 and the Durable Object persist into
 * a throwaway directory, the rate budgets come in through --var so the burst
 * scenario can use a tiny one. No production access.
 */
import { spawn, spawnSync } from 'node:child_process';
import { mkdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { strict as assert } from 'node:assert';
import { createHash } from 'node:crypto';

const flag = (name, def) => {
  const i = process.argv.indexOf(name);
  return i > 0 ? process.argv[i + 1] : def;
};
const PORT = Number(flag('--port', 9187));
const WRANGLER = String(flag('--wrangler', 'wrangler@4.173.1'));
const HERE = new URL('..', import.meta.url).pathname;
const BASE = `http://127.0.0.1:${PORT}`;

const KEY = 'e2e-stats-key';
const CODE = 'AB12CD34EF';
const CODE2 = 'ZZ12CD34EF';
const sha8 = (s) => createHash('sha256').update(s).digest('hex').slice(0, 8);

const stateDir = `${tmpdir()}/rpg-sync-${Date.now()}`;
mkdirSync(stateDir, { recursive: true });

const wrangler = (args) => spawnSync('npx', ['--yes', WRANGLER, ...args], {
  cwd: HERE,
  env: { ...process.env, CI: '1', WRANGLER_SEND_METRICS: 'false' },
  encoding: 'utf8',
  stdio: ['ignore', 'pipe', 'pipe'],
});

/* the schema: the same table production already has (migrations/0001) */
{
  const m = wrangler(['d1', 'migrations', 'apply', 'RPG_DB', '--local', '--persist-to', stateDir]);
  assert.equal(m.status, 0, `d1 migrations apply failed:\n${m.stdout}\n${m.stderr}`);
  console.log('[e2e] local D1 schema applied');
}

/* ------------------------------------------------------------------ boot -- */
const child = spawn('npx', [
  '--yes', WRANGLER,
  'dev', '--port', String(PORT), '--ip', '127.0.0.1',
  '--persist-to', stateDir,
  '--var', `STATS_KEY:${KEY}`,
  '--var', 'RATE_SYNC:40',
  '--var', 'RATE_ADMIN:40',
  '--var', 'RATE_REALM:40',
  '--var', 'RATE_RECOVER:40',
], { cwd: HERE, env: { ...process.env, CI: '1', WRANGLER_SEND_METRICS: 'false' } });

let ready;
const bootOut = [];
const readyP = new Promise((res, rej) => {
  ready = res;
  setTimeout(() => rej(new Error(`wrangler dev did not boot:\n${bootOut.join('')}`)), 180000);
});
const onData = (d) => {
  bootOut.push(String(d));
  if (/Ready on/.test(String(d))) ready(BASE);
};
child.stdout.on('data', onData);
child.stderr.on('data', onData);

/* any failure kills the child first: a leftover wrangler dev makes the next
 * run wait for the boot only to find the port already taken */
const die = (e) => {
  console.error('FAIL:', (e && e.stack) || e);
  try { child.kill('SIGTERM'); } catch {}
  process.exit(1);
};
process.on('uncaughtException', die);
process.on('unhandledRejection', die);

await readyP;
console.log(`[e2e] worker ready on ${BASE}`);

const done = (label) => console.log('[e2e] ' + label + ' OK');

/* ---------------------------------------------------------------- saves -- */
/* The 409 protocol against a real D1: the rev check is the lock. */
{
  const empty = await fetch(`${BASE}/p/${CODE}`);
  assert.equal(empty.status, 404);
  assert.deepEqual(await empty.json(), { error: 'empty' });

  const put = (body) => fetch(`${BASE}/p/${CODE}`, {
    method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  });

  const created = await put({ rev: 0, payload: { v: 1, lvl: 1, nombre: 'ANA', zona: '2' } });
  assert.equal(created.status, 200);
  assert.equal((await created.json()).rev, 1);

  const read = await fetch(`${BASE}/p/${CODE}`);
  assert.equal(read.status, 200);
  assert.equal(read.headers.get('cache-control'), 'no-store');
  const saved = await read.json();
  assert.equal(saved.rev, 1);
  assert.equal(saved.payload.lvl, 1);

  const pushed = await put({ rev: 1, payload: { v: 1, lvl: 2, nombre: 'ANA', zona: '2' } });
  assert.equal((await pushed.json()).rev, 2);

  const stale = await put({ rev: 1, payload: { v: 1, lvl: 9, nombre: 'ANA' } });
  assert.equal(stale.status, 409, 'a stale rev is a conflict, never a silent overwrite');
  assert.deepEqual(await stale.json(), { error: 'conflict', rev: 2 });

  const after = await (await fetch(`${BASE}/p/${CODE}`)).json();
  assert.equal(after.payload.lvl, 2, 'the stale write never landed');
  done('save PUT/GET round-trip + 409 with the live rev');
}

/* ------------------------------------------------------- name at the door */
{
  const r = await fetch(`${BASE}/p/${CODE2}`, {
    method: 'PUT', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ rev: 0, payload: { v: 1, nombre: '<b>BOB</b>', lvl: 1 } }),
  });
  assert.equal(r.status, 200);
  const back = await (await fetch(`${BASE}/p/${CODE2}`)).json();
  assert.equal(back.payload.nombre, 'b BOB b', 'markup cannot travel inside a save');
  done('payload.nombre sanitized on the way in');
}

/* ------------------------------------------------- the flashcards routes -- */
{
  for (const p of [`/s/${CODE}`, '/s', '/healthz']) {
    const r = await fetch(BASE + p);
    assert.equal(r.status, 404, `${p} must not be served by this worker`);
  }
  const put = await fetch(`${BASE}/s/${CODE}`, {
    method: 'PUT', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ rev: 0, payload: { cards: {} } }),
  });
  assert.equal(put.status, 404);
  done('/s/, /healthz absent');
}

/* ----------------------------------------------------------------- /err --- */
{
  const g = await fetch(`${BASE}/err`);
  assert.equal(g.status, 405, '/err is POST only');
  const p = await fetch(`${BASE}/err`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ kind: 'boom', msg: 'e2e', build: 'test', zona: '3' }),
  });
  assert.equal(p.status, 204);
  done('/err 405 on GET, 204 on POST');
}

/* ------------------------------------------------------------------ /ev --- */
{
  const g = await fetch(`${BASE}/ev`);
  assert.equal(g.status, 405, '/ev is POST only');
  const p = await fetch(`${BASE}/ev`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      h: createHash('sha256').update(CODE).digest('hex').slice(0, 16),
      ev: 'sesion', d: [1, 0.4, -1, 2.1, 12.5], b: ['e2e'],
    }),
  });
  assert.equal(p.status, 204, 'a milestone answers 204 through the real runtime');
  const bad = await fetch(`${BASE}/ev`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ h: 'nope', ev: 'sesion' }),
  });
  assert.equal(bad.status, 400, 'the identity must be the 16-hex hash');
  done('/ev 405 on GET, 204 on POST, 400 on a bad hash');
}

/* ---------------------------------------------------------------- /podar -- */
{
  const g = await fetch(`${BASE}/podar?k=${KEY}&ns=p`);
  assert.equal(g.status, 405, 'GET /podar is gone');
  const noKey = await fetch(`${BASE}/podar`, { method: 'POST' });
  assert.equal(noKey.status, 401);
  const wrong = await fetch(`${BASE}/podar`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ k: 'wrong-key-but-same-len', ns: 'p', dry: true }),
  });
  assert.equal(wrong.status, 401, 'a wrong key and a missing key answer the same');
  const good = await fetch(`${BASE}/podar`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ k: KEY, ns: 'p', dry: true }),
  });
  assert.equal(good.status, 503, 'no old KV declared: the migration route degrades to 503');
  assert.deepEqual(await good.json(), { error: 'sin KV viejo', ns: 'p' });
  done('/podar POST-only + key in the body (then the documented 503)');
}

/* ---------------------------------------------------------------- /stats -- */
{
  const bad = await fetch(`${BASE}/stats?k=that-is-not-the-key`);
  assert.equal(bad.status, 404, 'a wrong key keeps the panel a 404');
  assert.equal(await bad.text(), 'not found');
  const good = await fetch(`${BASE}/stats?k=${encodeURIComponent(KEY)}`);
  assert.equal(good.status, 500, 'the right key reaches the panel (500 = no CF_AE_TOKEN in dev)');
  done('/stats key gate');
}

/* ------------------------------------------------------------- presence --- */
const TOKS = new Map();
function connect(url, code = null, firstText = null) {
  return new Promise((resolve) => {
    const ws = new WebSocket(url);
    const c = { ws, msgs: [], closed: null, id: null, tok: null };
    const finish = () => { if (!c.res) { c.res = true; resolve(c); } };
    ws.addEventListener('message', (ev) => {
      let d; try { d = JSON.parse(ev.data); } catch { return; }
      c.msgs.push(d);
      if (d.t === 'yo') {
        c.id = d.id;
        if (d.tok) { c.tok = d.tok; if (code) TOKS.set(code, d.tok); }
      }
    });
    ws.addEventListener('close', (ev) => { c.closed = { code: ev.code, reason: ev.reason || '' }; finish(); });
    ws.addEventListener('error', () => {});
    ws.addEventListener('open', () => {
      try {
        const tok = code ? TOKS.get(code) : null;
        const msg = firstText || (code ? JSON.stringify(tok ? { t: 'hola', c: code, tok } : { t: 'hola', c: code }) : null);
        if (msg) ws.send(msg);
      } catch {}
    });
    setTimeout(finish, 9000);
    c.wait = (ms) => new Promise((r) => setTimeout(r, ms));
  });
}
const room = async () => (await (await fetch(`${BASE}/reino/0`)).json()).en_la_zona;

{
  // the first message must be the hola; anything else is a closed violation
  const a = await connect(`ws://127.0.0.1:${PORT}/reino/0?n=Prober`, null, JSON.stringify({ t: 'pos', px: 1, pz: 2 }));
  assert.equal(a.closed && a.closed.code, 4003, 'a socket whose first message is not hola closes 4003');

  // a hola whose code is not a code is 4003 as well
  const b = await connect(`ws://127.0.0.1:${PORT}/reino/0`, null, JSON.stringify({ t: 'hola', c: 'short' }));
  assert.equal(b.closed && b.closed.code, 4003, 'hola with an invalid code closes 4003');
  done('presence: hola-only handshake');

  // the honest handshake: the code rides the message, never the query; a
  // tokenless first claim mints the token the client keeps in localStorage
  const c = await connect(`ws://127.0.0.1:${PORT}/reino/0?c=${CODE}&n=Prober&px=1&pz=2`, CODE);
  assert.equal(c.closed, null, 'a valid hola keeps the socket open');
  assert.equal(c.id, sha8(CODE), 'the id is sha256(code)[:8], from the hola code and nothing else');
  assert.match(c.tok || '', /^[0-9a-f]{32}$/, 'the first claim mints a 32-hex proof token');
  done('presence: code out of the query, token minted');

  // a second connection proving a wrong token is a ghost (4001), and a ghost
  // that never proves anything does not count as a player
  const ghost = await connect(`ws://127.0.0.1:${PORT}/reino/0?n=Ghost`);
  const liar = await connect(`ws://127.0.0.1:${PORT}/reino/0?n=Liar`, null,
    JSON.stringify({ t: 'hola', c: CODE2, tok: 'f'.repeat(32) }));
  assert.equal(liar.closed && liar.closed.code, 4001, 'a hola that does not prove possession closes 4001');
  assert.equal(await room(), 1, 'the live count is proven sockets only');
  ghost.ws.close(1000);
  c.ws.close(1000);
  await new Promise((r) => setTimeout(r, 400));
  assert.equal(await room(), 0, 'leaving the room empties it');
  done('presence: 4001 without the proof, live count is proven sockets');
}

/* ------------------------------------------------------------ discovery --- */
/* The neighbourhood and the by-name challenge, against the real Durable
 * Object: the HUD's number is the room's count (not an estimate) and a
 * challenge resolves a typed name only inside the same zone and the same
 * level window. */
{
  const W = `ws://127.0.0.1:${PORT}`;
  const join = (url, code) => new Promise((resolve) => {
    const ws = new WebSocket(url);
    const c = { ws, msgs: [], id: null };
    ws.addEventListener('message', (ev) => {
      let d; try { d = JSON.parse(ev.data); } catch { return; }
      c.msgs.push(d);
      if (d.t === 'yo') { c.id = d.id; resolve(c); }
    });
    ws.addEventListener('error', () => {});
    ws.addEventListener('open', () => {
      try { ws.send(JSON.stringify({ t: 'hola', c: code })); } catch {}
    });
    setTimeout(() => resolve(c), 6000);
  });
  const until = async (fn, ms = 5000) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) {
      const v = fn();
      if (v) return v;
      await new Promise((r) => setTimeout(r, 60));
    }
    return null;
  };
  const cerca = (c, n) => c.msgs.filter((m) => m.t === 'cerca').pop() || null;

  const ana = await join(`${W}/reino/0?n=Ana`, 'DD12CD34EF');
  const beto = await join(`${W}/reino/0?n=Beto`, 'EE12CD34EF');
  const dana = await join(`${W}/reino/0?n=Dana`, 'FF12CD34EF');
  assert.ok(ana.id && beto.id && dana.id, 'the three players prove themselves');

  ana.ws.send(JSON.stringify({ t: 'pos', px: 1, pz: 2, z: 1, lvl: 1 }));
  beto.ws.send(JSON.stringify({ t: 'pos', px: 3, pz: 4, z: 1, lvl: 2 }));
  dana.ws.send(JSON.stringify({ t: 'pos', px: 5, pz: 6, z: 1, lvl: 5 }));

  const nAna = await until(() => { const m = cerca(ana, 2); return m && m.n === 2 ? m : null; });
  assert.ok(nAna, `two other players in the zone raise the number (got ${JSON.stringify(ana.msgs)})`);
  assert.deepEqual(Object.keys(nAna).sort(), ['n', 't'],
    'the count carries no positions and no ids');
  done('discovery: "N nearby" is the room\'s real count for the zone');

  /* a name nobody carries answers exactly like a level mismatch */
  beto.ws.send(JSON.stringify({ t: 'reto', n: 'Ana' }));       // levels 1 and 2
  const reto = await until(() => ana.msgs.find((m) => m.t === 'reto'));
  assert.ok(reto, 'a typed name reaches the matching player');
  assert.equal(reto.de, beto.id, 'and it arrives from the challenger');
  assert.equal(reto.nombre, 'Beto');

  dana.ws.send(JSON.stringify({ t: 'reto', n: 'Ana' }));       // levels 1 and 5
  const no = await until(() => dana.msgs.find((m) => m.t === 'retoNo'));
  assert.ok(no, 'a level 5 cannot challenge a level 1');
  assert.deepEqual(Object.keys(no).sort(), ['t'], 'the refusal reveals nothing');
  assert.equal(ana.msgs.filter((m) => m.t === 'reto').length, 1, 'nothing reached Ana');

  dana.ws.send(JSON.stringify({ t: 'reto', n: 'Nobody' }));
  const no2 = await until(() => {
    const all = dana.msgs.filter((m) => m.t === 'retoNo');
    return all.length >= 2 ? all[all.length - 1] : null;
  });
  assert.deepEqual(no2, no, 'an unknown name answers exactly like the level mismatch');
  done('discovery: challenge by name is level-matched, refusals are uniform');

  /* leaving the zone lowers the number of whoever stays */
  dana.ws.close(1000);
  const nBet = await until(() => { const m = cerca(beto, 1); return m && m.n === 1 ? m : null; });
  assert.ok(nBet, `closing a client lowers the number of the others (got ${JSON.stringify(beto.msgs)})`);
  ana.ws.close(1000); beto.ws.close(1000);
  await new Promise((r) => setTimeout(r, 300));
  done('discovery: leaving the zone updates the count');
}
/* ------------------------------------------------------------- recovery -- */
/* [P1#38] The token is the only way to carry the code without retyping it:
 * minted from the session that holds the code, redeemed once on the other
 * device, worth nothing afterwards. Real D1, real SQL, no stubs. */
{
  const mint = (code) => fetch(`${BASE}/p/${code}/handoff`, { method: 'POST' });
  const redeem = (t) => fetch(`${BASE}/handoff/${t}`, { method: 'POST' });

  const g = await fetch(`${BASE}/p/${CODE}/handoff`);
  assert.equal(g.status, 405, 'minting is POST only');

  const m = await mint(CODE);
  assert.equal(m.status, 201);
  const { token, exp, ttl } = await m.json();
  assert.match(token, /^[0-9A-HJKMNP-TV-Z]{32}$/, '32 Crockford chars');
  assert.equal(ttl, 600);
  assert.ok(exp > Date.now(), 'the token carries its expiry');

  const r = await redeem(token);
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { code: CODE }, 'the token hands back the code');

  const twice = await redeem(token);
  assert.equal(twice.status, 404, 'a real D1 keeps the single use');

  const fresh = await (await mint(CODE)).json();
  assert.notEqual(fresh.token, token, 'every mint is a new 160-bit token');
  assert.equal((await fetch(`${BASE}/handoff/${fresh.token}`)).status, 405,
    'a scanner GETting the link never burns it');
  done('handoff: mint -> redeem once -> 404, over real D1');
}

/* ------------------------------------------------------ HTTP burst (last) */
{
  const statuses = [];
  for (let i = 0; i < 70; i++) {
    const r = await fetch(`${BASE}/p/${CODE}`);
    statuses.push(r.status);
    if (r.status === 429) assert.equal(r.headers.get('retry-after'), '60', '429 answers carry the window');
  }
  assert.ok(statuses.includes(429), `the burst hits the rate limit (statuses: ${statuses})`);
  assert.ok(statuses.filter((s) => s === 429).length >= 3, 'once limited, the burst stays limited');
  done('per-IP rate limit: 429 + retry-after');
}

child.kill('SIGTERM');
try { rmSync(stateDir, { recursive: true, force: true }); } catch {}
console.log('\n[e2e] all scenarios passed');

#!/usr/bin/env node
/**
 * Route surface and protocol probe for the kingdom's worker.
 *
 *   cd sync && node test/routes.probe.mjs
 *
 * Hermetic: imports worker.js with stub bindings (in-memory D1, KV, analytics
 * and Durable Object) and drives the dispatch table and the save protocol. No
 * network, no wrangler, no storage. `wrangler dev` covers the same ground with
 * the real runtime in test/e2e.test.mjs.
 *
 * Every check names what it pins, so a cut that leaks a flashcards route — or
 * an accidental change in the 409 protocol — fails here instead of in the
 * panel.
 */
import { strict as assert } from 'node:assert';

const KEY = 'probe-stats-key';
const CODE = 'AB12CD34EF';
const CODE2 = 'ZZ12CD34EF';

/* baseDe() caches its bindings in a module global, so a scenario that needs a
 * different D1/KV configuration imports the module again (`?fresh=N`). */
const load = (n) => import(new URL('../worker.js?fresh=' + n, import.meta.url));
const { default: worker, Reino } = await load(0);

/* ----------------------------------------------------- in-memory D1 ------ */
/* Enough of D1 to run the real statements of ESQL.p: `first`, `all` and a
 * `run` that honours the optimistic `UPDATE ... AND rev = ?` so the 409
 * protocol is the worker's, not the stub's. Two tables: the saves (`partidas`)
 * and the recovery tokens (`handoffs`). */
function d1() {
  const rows = new Map();
  const handoffs = new Map();
  return {
    rows,
    handoffs,
    prepare(sql) {
      const st = { sql, args: [] };
      st.bind = (...a) => { st.args = a; return st; };
      st.first = async () => {
        if (sql.startsWith('SELECT code, exp, used FROM handoffs')) {
          return handoffs.get(st.args[0]) || null;
        }
        if (sql.startsWith('SELECT ts FROM handoffs')) {
          const mine = [...handoffs.values()].filter((h) => h.code === st.args[0]);
          return mine.sort((a, b) => b.ts - a.ts)[0] || null;
        }
        return rows.get(st.args[0]) || null;
      };
      st.all = async () => ({ results: [...rows.entries()].map(([code, r]) => ({ code, ...r })) });
      st.run = async () => {
        const a = st.args;
        if (sql.startsWith('INSERT INTO handoffs')) {
          if (handoffs.has(a[0])) throw new Error('UNIQUE constraint failed: handoffs.token');
          handoffs.set(a[0], { code: a[1], ts: a[2], exp: a[3], used: null });
          return { meta: { changes: 1 } };
        }
        if (sql.startsWith('UPDATE handoffs')) {          // used is the lock
          const h = handoffs.get(a[1]);
          if (!h || h.used != null || h.exp <= a[0]) return { meta: { changes: 0 } };
          h.used = a[0];
          return { meta: { changes: 1 } };
        }
        if (sql.startsWith('DELETE FROM handoffs')) {
          let n = 0;
          for (const [t, h] of handoffs) if (h.exp < a[0]) { handoffs.delete(t); n++; }
          return { meta: { changes: n } };
        }
        if (sql.includes('VALUES(?1, 1, ?2, ?3)')) {
          if (rows.has(a[0])) throw new Error('UNIQUE constraint failed: partidas.code');
          rows.set(a[0], { rev: 1, ts: a[1], payload: a[2] });
          return { meta: { changes: 1 } };
        }
        if (sql.includes('ON CONFLICT(code) DO NOTHING')) {
          if (!rows.has(a[0])) rows.set(a[0], { rev: a[1], ts: a[2], payload: a[3] });
          return { meta: { changes: rows.has(a[0]) ? 1 : 0 } };
        }
        if (sql.includes('ON CONFLICT(code) DO UPDATE')) {
          const cur = rows.get(a[0]);
          if (!cur || a[1] > cur.rev) rows.set(a[0], { rev: a[1], ts: a[2], payload: a[3] });
          return { meta: { changes: 1 } };
        }
        if (sql.startsWith('UPDATE partidas')) {          // rev is the lock
          const cur = rows.get(a[2]);
          if (!cur || cur.rev !== a[3]) return { meta: { changes: 0 } };
          rows.set(a[2], { rev: a[3] + 1, ts: a[0], payload: a[1] });
          return { meta: { changes: 1 } };
        }
        if (sql.startsWith('DELETE FROM partidas')) {
          let n = 0;
          for (const [code, r] of rows) if (r.ts < a[0]) { rows.delete(code); n++; }
          return { meta: { changes: n } };
        }
        throw new Error('unexpected statement: ' + sql);
      };
      return st;
    },
  };
}

const kvStore = (map = {}) => ({
  map,
  async get(k) { return map[k] === undefined ? null : JSON.parse(map[k]); },
  async put(k, v) { map[k] = v; },
  async delete(k) { delete map[k]; },
  async list({ prefix = '' } = {}) {
    const keys = Object.keys(map).filter((k) => k.startsWith(prefix)).map((name) => ({ name }));
    return { keys, list_complete: true };
  },
});

/* ------------------------------------------------------------- harness --- */
const points = [];
const AE = { writeDataPoint: (p) => points.push(p) };

function makeEnv(extra = {}) {
  return {
    RPG_DB: d1(),
    CCARF_RPG_KV: kvStore(),
    AE,
    REINO: { idFromName: (n) => n, get: () => ({ fetch: async () => new Response(JSON.stringify({ en_la_zona: 2 })) }) },
    STATS_KEY: KEY,
    ...extra,
  };
}

let env = makeEnv();
let ipp = 100;
const ip = () => '10.9.' + Math.floor(ipp / 250) + '.' + (ipp++ % 250);
const req = (path, init = {}) => new Request('https://rpg.test' + path, init);
const hit = (path, init = {}) => worker.fetch(req(path, init), env, {});
const GET = (path) => hit(path, { headers: { 'cf-connecting-ip': ip() } });
const POST = (path, body, headers = {}) => hit(path, {
  method: 'POST',
  headers: { 'cf-connecting-ip': ip(), 'content-type': 'application/json', ...headers },
  body: typeof body === 'string' ? body : JSON.stringify(body),
});
const PUT = (path, body) => hit(path, {
  method: 'PUT',
  headers: { 'cf-connecting-ip': ip(), 'content-type': 'application/json' },
  body: JSON.stringify(body),
});
const jsonOf = async (r) => JSON.parse(await r.text());

const pass = [];
const ok = (label) => pass.push(label);

/* 1. the flashcards surface must be gone -------------------------------- */
{
  const r = await GET('/healthz');
  assert.equal(r.status, 404, '/healthz stays absent (no new route was invented)');
  assert.deepEqual(await jsonOf(r), { error: 'not found' });
  ok('GET /healthz -> 404 (absent, no new route)');

  for (const path of ['/s/' + CODE, '/s', '/x/' + CODE]) {
    const rr = await GET(path);
    assert.equal(rr.status, 404, `only p: is a key space (${path} -> ${rr.status})`);
  }
  const s = await GET('/s/' + CODE);
  assert.deepEqual(await jsonOf(s), { error: 'not found' }, '/s/<code> is not a key space any more');
  const sPut = await PUT('/s/' + CODE, { rev: 0, payload: { cards: {} } });
  assert.equal(sPut.status, 404, 'PUT /s/<code> is gone too');
  ok('GET/PUT /s/<code> -> 404 (only p: is a key space)');
}

/* 2. CORS preflight ------------------------------------------------------ */
{
  const r = await hit('/p/' + CODE, { method: 'OPTIONS', headers: { 'cf-connecting-ip': ip() } });
  assert.equal(r.status, 204);
  assert.equal(r.headers.get('access-control-allow-methods'), 'GET,PUT,POST,OPTIONS');
  assert.equal(r.headers.get('access-control-allow-origin'), '*');
  ok('OPTIONS any -> 204 + CORS');
}

/* 3. the save protocol: optimistic rev, 409 with the live rev ---------- */
{
  const empty = await GET('/p/' + CODE);
  assert.equal(empty.status, 404);
  assert.deepEqual(await jsonOf(empty), { error: 'empty' });

  const created = await PUT('/p/' + CODE, { rev: 0, payload: { lvl: 1, nombre: 'ANA', zona: '2' } });
  assert.equal(created.status, 200);
  assert.equal((await jsonOf(created)).rev, 1);

  const read = await GET('/p/' + CODE);
  assert.equal(read.status, 200);
  assert.equal(read.headers.get('cache-control'), 'no-store');
  const saved = await jsonOf(read);
  assert.equal(saved.rev, 1);
  assert.equal(saved.payload.nombre, 'ANA');

  const pushed = await PUT('/p/' + CODE, { rev: 1, payload: { lvl: 2, nombre: 'ANA', zona: '2' } });
  assert.equal((await jsonOf(pushed)).rev, 2, 'rev increments on every accepted write');

  const stale = await PUT('/p/' + CODE, { rev: 1, payload: { lvl: 9 } });
  assert.equal(stale.status, 409, 'a stale rev is a conflict, never a silent overwrite');
  assert.deepEqual(await jsonOf(stale), { error: 'conflict', rev: 2 });

  const noPayload = await PUT('/p/' + CODE, { rev: 2 });
  assert.equal(noPayload.status, 400);
  const badJson = await PUT('/p/' + CODE, '{nope');
  assert.equal(badJson.status, 400);
  const badCode = await GET('/p/not-a-code');
  assert.equal(badCode.status, 400);
  assert.deepEqual(await jsonOf(badCode), { error: 'bad code' });
  const deep = await GET('/p/' + CODE + '/extra');
  assert.equal(deep.status, 404);
  ok('save protocol: create/push/409-with-live-rev, 400s, depth-2 only');
}

/* 4. the player name is cleaned at the door (P0#7) ---------------------- */
{
  const r = await PUT('/p/' + CODE2, { rev: 0, payload: { nombre: '<b>BOB</b>', lvl: 1 } });
  assert.equal(r.status, 200);
  const back = await jsonOf(await GET('/p/' + CODE2));
  assert.equal(back.payload.nombre, 'b BOB b', 'markup cannot travel inside a save');
  ok('PUT /p sanitizes payload.nombre');
}

/* 5. analytics: rpg- kinds, positional doubles, hashed code ------------- */
{
  const kinds = points.map((p) => p.blobs[1]);
  assert.ok(kinds.includes('rpg-pull'), 'reads are rpg-pull');
  assert.ok(kinds.includes('rpg-new'), 'the first write is rpg-new');
  assert.ok(kinds.includes('rpg-push'), 'later writes are rpg-push');
  for (const p of points) {
    assert.equal(p.blobs[0], p.indexes[0], 'blob1 == the hash index');
    assert.match(p.blobs[0], /^[0-9a-f]{16}$/, 'the code is never in the clear');
    assert.equal(p.doubles[1], 0, 'double2 (flashcards: progress) stays 0');
    assert.equal(p.doubles[2], 0, 'double3 (flashcards: answers) stays 0');
  }
  ok('AE kinds rpg-pull/new/push, doubles [rev,0,0], 16-hex hash only');
}

/* 6. /err: POST only, one point, nothing stored ------------------------- */
{
  const before = points.length;
  const g = await GET('/err');
  assert.equal(g.status, 405);
  const p = await POST('/err', { kind: 'boom', msg: 'x', zona: '3' });
  assert.equal(p.status, 204);
  assert.equal(points.length, before + 1);
  assert.equal(points[points.length - 1].blobs[1], 'rpg-err');
  const big = await POST('/err', 'x'.repeat(5000), { 'content-length': '5000' });
  assert.equal(big.status, 413);
  ok('POST /err -> 204 + rpg-err (405 on GET, 413 when too big)');
}

/* 7. the panel: key gate, then the analytics token gate ---------------- */
{
  const noKey = await GET('/stats');
  assert.equal(noKey.status, 404, 'no key: a plain 404, not an oracle');
  assert.equal(await noKey.text(), 'not found');
  const wrong = await GET('/stats?k=nope');
  assert.equal(wrong.status, 404);
  const noToken = await GET('/stats?k=' + KEY);
  assert.equal(noToken.status, 500, 'with the key but no CF_AE_TOKEN the panel says so');
  ok('GET /stats: 404 without the key, 500 without CF_AE_TOKEN');
}

/* 8. /podar is POST with the key in the body; /copiar keeps the query ---
 * The old flashcards KV (`CCARF_KV`) is not declared in this worker's
 * wrangler.toml, so both migration routes are the documented 503: the body
 * travels verbatim and story #4 removes it. The body itself is exercised in
 * group 9, with the binding present. */
{
  const g = await GET('/podar?k=' + KEY + '&ns=p');
  assert.equal(g.status, 405, 'GET /podar is gone');
  const noKey = await POST('/podar', { ns: 'p' });
  assert.equal(noKey.status, 401);
  const wrong = await POST('/podar', { k: 'wrong-key-but-same-len', ns: 'p' });
  assert.equal(wrong.status, 401, 'a wrong key and a missing key answer the same');
  const dry = await POST('/podar', { k: KEY, ns: 'p', dry: true });
  assert.equal(dry.status, 503, 'no old KV declared: /podar degrades to 503');
  assert.deepEqual(await jsonOf(dry), { error: 'sin KV viejo', ns: 'p' });

  assert.equal((await GET('/copiar')).status, 401);
  const copiar = await GET('/copiar?k=' + KEY);
  assert.equal(copiar.status, 503, '/copiar answers the same uniform 503');
  ok('POST /podar 405/401 matrix, then 503 without the old KV; /copiar 401 then 503');
}

/* 9. the migration body still works when the old KV is declared --------- */
{
  const fresh = await load(1);
  const e = makeEnv({
    CCARF_KV: kvStore({
      ['p:' + CODE2]: JSON.stringify({ rev: 5, ts: 1700000000000, payload: { lvl: 5 } }),
      ['s:ZZQQ7W3K9M']: JSON.stringify({ rev: 1, ts: 1700000000000, payload: { cards: {} } }),
    }),
  });
  const call = (body) => fresh.default.fetch(req('/podar', {
    method: 'POST',
    headers: { 'cf-connecting-ip': ip(), 'content-type': 'application/json' },
    body: JSON.stringify(body),
  }), e, {});
  const dry = await call({ k: KEY, ns: 'p', dry: true });
  assert.equal(dry.status, 200);
  const j = await jsonOf(dry);
  assert.equal(j.seco, true);
  assert.equal(j.listadas, 1, 'only the p: keys of the requested space are walked');
  assert.equal(j.copiadas, 1, 'the row missing in D1 would be copied');
  const s = await call({ k: KEY, ns: 's' });
  assert.equal(s.status, 503, 'ns:"s" has no D1 any more: the s: half is dead, not served');
  ok('POST /podar {k,ns,dry} 200 with the old KV (body verbatim, s: half inert)');
}

/* 10. /reino goes to the one room --------------------------------------- */
{
  let name = null;
  const e = makeEnv({ REINO: { idFromName: (n) => (name = n), get: () => ({ fetch: async () => new Response('do') }) } });
  const r = await worker.fetch(req('/reino/2', { headers: { 'cf-connecting-ip': ip() } }), e, {});
  assert.equal(await r.text(), 'do');
  assert.equal(name, 'mundo', 'one room for the whole world');
  ok('GET /reino/<zona> -> REINO.idFromName("mundo")');
}

/* 11. per-IP rate limits: three independent groups --------------------- */
{
  const e = makeEnv({ RATE_SYNC: '2' });
  const at = (path) => worker.fetch(req(path, { headers: { 'cf-connecting-ip': '10.7.7.8' } }), e, {});
  const s = [(await at('/p/' + CODE)).status, (await at('/p/' + CODE)).status, (await at('/p/' + CODE)).status];
  assert.deepEqual(s, [200, 200, 429], 'sync budget 2/min, then 429');
  const r429 = await at('/p/' + CODE);
  assert.equal(r429.headers.get('retry-after'), '60');
  assert.deepEqual(await jsonOf(r429), { error: 'rate' });
  ok('sync burst -> 429 + retry-after (60 s window)');

  const e2 = makeEnv({ RATE_REALM: '1', RATE_ADMIN: '1' });
  const realm = [];
  for (let i = 0; i < 2; i++) {
    realm.push((await worker.fetch(req('/reino/1', { headers: { 'cf-connecting-ip': '10.8.8.1' } }), e2, {})).status);
  }
  assert.deepEqual(realm, [200, 429], 'realm group has its own budget');
  const e3 = makeEnv({ RATE_ADMIN: '1' });
  const admin = [];
  for (let i = 0; i < 2; i++) {
    admin.push((await worker.fetch(req('/stats', { headers: { 'cf-connecting-ip': '10.8.8.2' } }), e3, {})).status);
  }
  assert.deepEqual(admin, [404, 429], 'admin group has its own budget');
  ok('realm and admin budgets trip independently of sync');

  const errBudget = makeEnv({ RATE_SYNC: '1' });
  const e1 = await worker.fetch(req('/err', { headers: { 'cf-connecting-ip': '10.8.8.3' } }), errBudget, {});
  const e2s = await worker.fetch(req('/p/' + CODE, { headers: { 'cf-connecting-ip': '10.8.8.3' } }), errBudget, {});
  assert.deepEqual([e1.status, e2s.status], [405, 429], '/err rides the sync bucket, not admin');
  ok('/err rides the sync budget (a crashing client cannot spend the admin one)');
}

/* 12. the Durable Object class ----------------------------------------- */
{
  assert.equal(typeof Reino, 'function');
  const state = {
    storage: {
      get: async () => null, put: async () => {}, delete: async () => {},
      list: async () => new Map(), setAlarm: async () => {},
    },
    getWebSockets: () => [
      { deserializeAttachment: () => ({ id: 'aaaa1111', pr: 1 }) },
      { deserializeAttachment: () => ({ nombre: 'ghost', pr: 0 }) },
    ],
    acceptWebSocket: () => {},
    blockConcurrencyWhile: (fn) => fn(),
  };
  const doObj = new Reino(state, {});
  const r = await doObj.fetch(new Request('https://reino.internal/'));
  assert.deepEqual(await r.json(), { en_la_zona: 1 }, 'only proven sockets are "in the room"');
  ok('Reino.fetch(non-WS) -> {en_la_zona} counts proven sockets');
}

/* 13. the KV fallback still serves a save when D1 is not bound ---------- */
{
  const fresh = await load(2);
  const e = makeEnv({
    CCARF_RPG_KV: kvStore({ ['p:' + CODE]: JSON.stringify({ rev: 3, ts: 1700000000000, payload: { lvl: 4 } }) }),
  });
  delete e.RPG_DB;
  const r = await fresh.default.fetch(req('/p/' + CODE, { headers: { 'cf-connecting-ip': '10.4.4.4' } }), e, {});
  assert.equal(r.status, 200, 'no RPG_DB: the new KV namespace answers');
  assert.equal((await r.json()).rev, 3);
  ok('GET /p falls back to CCARF_RPG_KV when RPG_DB is absent');
}

/* 14. the panel renders: JSON and HTML, with the AE SQL API stubbed ------ */
/* The two gates are covered above; here the panel body runs, so a broken
 * template or a label the realm block reads fails in the probe and not in
 * production. `fetch` is stubbed: the probe stays hermetic. */
{
  const realFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ data: [] }), { status: 200 });
  try {
    const e = { ...env, CF_AE_TOKEN: 'token', CF_ACCOUNT: 'acct' };
    const at = (path) => worker.fetch(req(path, { headers: { 'cf-connecting-ip': ip() } }), e, {});

    const j = await at('/stats?k=' + KEY + '&format=json');
    assert.equal(j.status, 200);
    const data = await j.json();
    assert.ok(data.data && data.data.rpg, 'the JSON carries the kingdom block');
    assert.equal(data.lang, 'es');
    assert.equal(data.data.rpg.now, 2, 'live connections come from the Durable Object');
    assert.equal(data.data.rpg.db.players, 2, 'saves come from D1');
    assert.deepEqual(data.data.rpg.db.by_zone,
      [{ zona: '2', players: 1 }, { zona: '—', players: 1 }],
      'the by-zone table reads the save column, not the name');

    const h = await at('/stats?k=' + KEY + '&lang=en');
    assert.equal(h.status, 200);
    assert.equal(h.headers.get('cache-control'), 'no-store');
    assert.equal(h.headers.get('x-robots-tag'), 'noindex');
    const page = await h.text();
    assert.match(page, /Kingdom · the game/, 'the realm section is there');
    assert.match(page, /In play right now/);
    assert.match(page, /By zone/);
    assert.doesNotMatch(page, /New codes per week|Saved answers per day|By country/,
      'no flashcards chart survived the cut');
    ok('GET /stats renders JSON + HTML (realm block, no flashcards sections)');
  } finally {
    globalThis.fetch = realFetch;
  }
}

/* 15. account-free recovery: a single-use handoff token ------------------ */
/* The code is the identity, so the only thing a lost-device flow can add is a
 * *carrier*: a random, short-lived, single-use token the owner mints from the
 * session that still holds the code. Minting needs the code (possession),
 * redeeming needs the token (never the code), and no endpoint answers "give me
 * the code of X". */
{
  const g = await GET('/p/' + CODE + '/handoff');
  assert.equal(g.status, 405, 'minting is POST only (no code in a URL a log can keep)');

  const badCode = await POST('/p/NOTACODEAA/handoff', {});
  assert.equal(badCode.status, 400, 'a malformed code is a 400, as everywhere else');

  const minted = await POST('/p/' + CODE + '/handoff', {});
  assert.equal(minted.status, 201);
  assert.equal(minted.headers.get('cache-control'), 'no-store');
  const { token, exp, ttl } = await jsonOf(minted);
  assert.match(token, /^[0-9A-HJKMNP-TV-Z]{32}$/, '32 Crockford chars = 160 bits');
  assert.ok(exp > Date.now(), 'the token carries its expiry');
  assert.equal(ttl, 600, 'ten minutes to get to the other device');

  const redeemed = await POST('/handoff/' + token, {});
  assert.equal(redeemed.status, 200);
  assert.deepEqual(await jsonOf(redeemed), { code: CODE }, 'the token hands back the code');
  assert.equal(redeemed.headers.get('cache-control'), 'no-store');

  const again = await POST('/handoff/' + token, {});
  assert.equal(again.status, 404, 'single use: a photographed QR is worth nothing after it');
  assert.deepEqual(await jsonOf(again), { error: 'not found' });

  const linkPreview = await GET('/handoff/' + token);
  assert.equal(linkPreview.status, 405, 'a mail scanner GETting the link never burns it');

  const junk = await POST('/handoff/nope', {});
  const guessed = await POST('/handoff/' + 'A'.repeat(32), {});
  assert.equal(junk.status, 404);
  assert.equal(guessed.status, 404, 'an unknown token and a used one answer the same');

  // an expired token is a 404 too, and it is pruned by the next mint
  const expired = 'B'.repeat(32);
  env.RPG_DB.handoffs.set(expired, { code: CODE, ts: Date.now() - 7200000, exp: Date.now() - 3600000, used: null });
  const late = await POST('/handoff/' + expired, {});
  assert.equal(late.status, 404, 'expired is not a valid token');
  await POST('/p/' + CODE2 + '/handoff', {});
  assert.equal(env.RPG_DB.handoffs.has(expired), false, 'minting sweeps the expired rows');

  const cleartext = points.some((p) => JSON.stringify(p).includes(token));
  assert.equal(cleartext, false, 'the token is never written to analytics in the clear');
  assert.ok(points.some((p) => p.blobs[1] === 'rpg-handoff'), 'mints are counted as rpg-handoff');
  assert.ok(points.some((p) => p.blobs[1] === 'rpg-handoff-use'), 'redemptions as rpg-handoff-use');
  ok('handoff token: mint needs the code, redeem once, 404 uniform, expired pruned, never logged');
}

/* 16. the self-send channel is validated, owner-only and never a relay -- */
/* `/p/<code>/send {url}` delivers the code (and a one-tap link) to a channel
 * the player controls. The caller must know the code, so it cannot be used to
 * fetch someone else's; the target is validated (https, public host, no
 * credentials) because this is a fetch from inside Cloudflare, and the
 * target's answer is never relayed back. */
{
  const realFetch = globalThis.fetch;
  const calls = [];
  const CODE3 = 'QQ12CD34EF';
  globalThis.fetch = async (u, init) => { calls.push({ url: String(u), init }); return new Response('landed', { status: 200 }); };
  try {
    const bad = [
      ['http://insecure.example/hook', 'https only'],
      ['https://127.0.0.1/hook', 'no ip literals'],
      ['https://[::1]/hook', 'no ip literals'],
      ['https://localhost/hook', 'no local hosts'],
      ['https://printer.local/hook', 'no local hosts'],
      ['https://user:pw@example.com/hook', 'no credentials in url'],
      ['https://' + 'a'.repeat(400) + '.com/hook', 'url too long'],
      ['not a url', 'bad url'],
      ['', 'missing url'],
    ];
    for (const [url, why] of bad) {
      const r = await POST('/p/' + CODE3 + '/send', { url });
      assert.equal(r.status, 400, `${url || '(empty)'} must be rejected`);
      assert.deepEqual(await jsonOf(r), { error: why }, `reason for ${url || '(empty)'}`);
    }
    assert.equal(calls.length, 0, 'a rejected target is never dialled');

    const sent = await POST('/p/' + CODE3 + '/send', { url: 'https://canal.example/hook' });
    assert.equal(sent.status, 200);
    const relayed = await sent.text();
    const out = JSON.parse(relayed);
    assert.equal(out.ok, true);
    assert.equal(out.delivered, true);
    assert.equal(calls.length, 1);
    const body = JSON.parse(calls[0].init.body);
    assert.equal(body.code, 'QQ12C-D34EF', 'the code travels grouped 5+5, as the player reads it');
    assert.match(body.link, /#r=[0-9A-HJKMNP-TV-Z]{32}$/, 'with a one-tap link for a phone');
    assert.equal(calls[0].init.method, 'POST');
    assert.ok(calls[0].init.signal, 'the subrequest carries a timeout');

    assert.doesNotMatch(relayed, /landed/, 'whatever the target answers is not relayed');

    globalThis.fetch = async () => { throw new Error('target down'); };
    const down = await POST('/p/' + 'WW12CD34EF' + '/send', { url: 'https://canal.example/hook' });
    assert.equal(down.status, 200, 'a dead channel is not an error for the caller');
    assert.equal((await jsonOf(down)).delivered, false);

    const spam = await POST('/p/' + CODE3 + '/send', { url: 'https://canal.example/hook' });
    assert.equal(spam.status, 429, 'one send per code per minute: no relay for a spam run');
    assert.equal(spam.headers.get('retry-after'), '60');
  } finally {
    globalThis.fetch = realFetch;
  }
  ok('self-send: https/public/credential-free target only, owner-only, no relay, 1/min per code');
}

/* 17. recovery rides its own rate budget -------------------------------- */
{
  const e = makeEnv({ RATE_RECOVER: '2' });
  const at = (path) => worker.fetch(req(path, {
    method: 'POST',
    headers: { 'cf-connecting-ip': '10.6.6.6', 'content-type': 'application/json' },
    body: '{}',
  }), e, {});
  const s = [(await at('/p/' + CODE + '/handoff')).status, (await at('/p/' + CODE + '/handoff')).status,
    (await at('/p/' + CODE + '/handoff')).status];
  assert.ok(s[0] < 400 && s[1] < 400, 'two mints fit the budget');
  assert.equal(s[2], 429, 'the third trips the recovery budget');
  const saves = await worker.fetch(req('/p/' + CODE, { headers: { 'cf-connecting-ip': '10.6.6.6' } }), e, {});
  assert.equal(saves.status, 200, 'the recovery budget is not the save budget');
  ok('recovery routes have their own per-IP budget (RATE_RECOVER)');
}

/* 18. discovery ([P1#37]): "N nearby" and challenge by name ------------- */
/* The room counts proven identities per zone — newest socket per code, the
 * same rule as voice — and the number is ALL it says about the others: no
 * positions, no ids. A challenge resolves a typed name to a player of a
 * comparable level in the same zone; a miss, a level mismatch and a player
 * in another zone answer one single uniform message, so the room never
 * confirms whether a name is online. */
{
  const store = new Map();
  const state = {
    storage: {
      get: async (k) => (store.has(k) ? store.get(k) : null),
      put: async (k, v) => { store.set(k, v); },
      delete: async (k) => { store.delete(k); },
      list: async () => new Map(),
      setAlarm: async () => {},
    },
    socks: [],
    getWebSockets() { return this.socks.slice(); },
    acceptWebSocket() {},
    blockConcurrencyWhile: (fn) => fn(),
  };
  const room = new Reino(state, {});
  let born = 1;
  const sock = (nombre, extra = {}) => {
    const ws = {
      att: { born: born++, nombre, personaje: 'knight', altura: 'medio',
             px: 0, pz: 0, r: 0, hp: 100, lvl: 1, pr: 0, ...extra },
      sent: [], closed: null,
      deserializeAttachment() { return { ...this.att }; },
      serializeAttachment(a) { this.att = { ...a }; },
      send(s) { this.sent.push(JSON.parse(s)); },
      close(code, reason) { this.closed = { code, reason }; },
    };
    state.socks.push(ws);
    return ws;
  };
  const say = (ws, o) => room.webSocketMessage(ws, JSON.stringify(o));
  /* the runtime drops a closed socket from getWebSockets(): mirror that, or a
   * dead tab keeps winning "newest socket of this id" */
  const bye = async (ws) => {
    await room.webSocketClose(ws, 1000, 'bye');
    state.socks = state.socks.filter((s) => s !== ws);
  };
  const last = (ws, t) => [...ws.sent].reverse().find((m) => m.t === t) || null;
  const count = (ws) => (last(ws, 'cerca') || {}).n;

  const A = sock('Ana');
  const B = sock('Beto', { lvl: 2 });
  await say(A, { t: 'hola', c: 'AB12CD34EF' });
  await say(B, { t: 'hola', c: 'ZZ12CD34EF' });
  assert.equal(A.att.pr, 1, 'a valid hola still proves the socket');

  await say(A, { t: 'pos', px: 1, pz: 2, z: 1, lvl: 1 });
  await say(B, { t: 'pos', px: 5, pz: 6, z: 1, lvl: 2 });
  assert.equal(count(A), 1, 'two players in the same zone: each one sees the other');
  assert.equal(count(B), 1, 'the number travels to both sides');
  {
    const m = last(A, 'cerca');
    assert.deepEqual(Object.keys(m).sort(), ['n', 't'],
      'the count message carries a number and nothing else (no px/pz/id)');
    assert.equal(m.n, 1);
  }
  ok('discovery: "N nearby" is a real count per zone, no positions in the message');

  {
    // a second tab of the same code is the same person: it adds nobody
    const tokA = (A.sent.find((m) => m.t === 'yo') || {}).tok;
    const A2 = sock('Ana');
    await say(A2, { t: 'hola', c: 'AB12CD34EF', tok: tokA });
    assert.equal(A2.att.pr, 1, 'the kept token re-proves the same identity');
    await say(A2, { t: 'pos', px: 1, pz: 2, z: 1, lvl: 1 });
    assert.equal(count(A), 1, 'two tabs of one player are one player nearby');
    await bye(A2);
    assert.equal(count(A), 1, 'closing the second tab leaves the first one counted');

    await say(B, { t: 'pos', px: 5, pz: 6, z: 2, lvl: 2 });
    assert.equal(count(A), 0, 'another zone is another neighbourhood');
    assert.equal(count(B), 0);
    await say(B, { t: 'pos', px: 5, pz: 6, z: 1, lvl: 2 });
    assert.equal(count(A), 1, 'coming back is counted again');
  }
  ok('discovery: one identity counts once, and the number follows the zone');

  {
    const G = sock('Fantasma');
    assert.equal(count(G), undefined, 'an unproven socket is told nothing');
    assert.equal(G.sent.length, 0);
    assert.equal(count(A), 1, 'and it never counts as a player');
  }

  const C = sock('Carla', { lvl: 4 });
  await say(C, { t: 'hola', c: 'QQ12CD34EF' });
  await say(C, { t: 'pos', px: 7, pz: 8, z: 1, lvl: 4 });
  assert.equal(count(A), 2, 'a third proven player in the zone raises the number');

  {
    const retosA = () => A.sent.filter((m) => m.t === 'reto').length;
    await say(B, { t: 'reto', n: 'ana' });             // typed name, any case
    const reto = last(A, 'reto');
    assert.ok(reto && reto.de === B.att.id, 'a typed name reaches the matching player');
    assert.equal(reto.nombre, 'Beto', 'the challenge carries the challenger name');
    assert.equal(B.sent.filter((m) => m.t === 'retoNo').length, 0,
      'and the challenger is not refused');

    const antes = retosA();                            // one challenge delivered so far
    const noLevel = C.sent.filter((m) => m.t === 'retoNo').length;
    await say(C, { t: 'reto', n: 'Ana' });             // level 4 vs level 1
    assert.equal(retosA(), antes, 'a level 4 cannot reach a level 1');
    const rechazo = last(C, 'retoNo');
    assert.ok(rechazo, 'the challenger is told the challenge did not leave');
    assert.deepEqual(Object.keys(rechazo).sort(), ['t'],
      'the refusal says nothing: not even a reason');

    await say(C, { t: 'reto', n: 'nadie-en-el-reino' });
    assert.deepEqual(last(C, 'retoNo'), rechazo,
      'a name nobody carries answers exactly like a level mismatch (no presence oracle)');

    await say(C, { t: 'reto', to: A.att.id });         // the id cannot dodge the window
    assert.equal(retosA(), antes, 'the level window also applies to an id-based challenge');
    assert.equal(C.sent.filter((m) => m.t === 'retoNo').length, noLevel + 3,
      'the three refusals are the same uniform message');
  }
  ok('discovery: challenge by name is level-matched and answers one uniform refusal');

  {
    await say(B, { t: 'pos', px: 5, pz: 6, z: 3, lvl: 2 });
    const retosA = () => A.sent.filter((m) => m.t === 'reto').length;
    const antes = retosA();
    await say(B, { t: 'reto', n: 'Ana' });             // same level, another zone
    assert.equal(retosA(), antes, 'a challenge crosses no zone: you reach who stands beside you');
    assert.ok(last(B, 'retoNo'), 'and the challenger is told, without detail');
    assert.equal(count(A), 1, 'the zone now holds only Carla beside Ana');
    assert.equal(count(B), 0);

    await bye(C);
    assert.equal(count(A), 0, 'the last player leaving empties the number');
  }
  ok('discovery: the neighbourhood is the zone, and leaving updates the count');

/* 15. /ev: one Analytics Engine point per playable milestone ----------- */
/* [P1#23] The game reports what a player actually reaches (`creado`,
 * `pelea_iniciada`, `respuesta`, `muerte`, `duelo`, `sube_nivel`, `sesion`).
 * The identity is the same truncated hash the sync events carry, so the
 * funnel joins both streams; nothing is stored, AE is the only sink. The
 * allowlist keeps a typo (or a stranger) from inventing event names the
 * panel would then have to explain. */
{
  const H = 'a1b2c3d4e5f60718';
  const before = points.length;

  const g = await GET('/ev');
  assert.equal(g.status, 405, 'GET /ev is not a thing');
  const opt = await hit('/ev', { method: 'OPTIONS', headers: { 'cf-connecting-ip': ip() } });
  assert.equal(opt.status, 204, 'preflight on /ev is the shared CORS answer');

  const r = await POST('/ev', { h: H, ev: 'respuesta', d: [1, 830], b: ['3', ''] });
  assert.equal(r.status, 204, 'a milestone answers 204: nothing to return');
  assert.equal(points.length, before + 1, 'exactly one point per milestone');
  const pt = points[points.length - 1];
  assert.deepEqual(pt.indexes, [H], 'the index is the truncated hash');
  assert.deepEqual(pt.blobs, [H, 'rpg-respuesta', '3', ''],
    'blobs: [hash, rpg-<event>, blob3, blob4]');
  assert.deepEqual(pt.doubles, [1, 830, 0, 0, 0],
    'doubles are positional and always five: ok, ms');
  assert.match(pt.blobs[0], /^[0-9a-f]{16}$/, 'the code never rides this route');

  const ses = await POST('/ev', { h: H, ev: 'sesion', d: [1, 0.4, -1, 2.1, 12.5], b: ['2026-12-22 09:00 UTC'] });
  assert.equal(ses.status, 204);
  const sp = points[points.length - 1];
  assert.equal(sp.blobs[1], 'rpg-sesion');
  assert.deepEqual(sp.doubles, [1, 0.4, -1, 2.1, 12.5],
    'the session summary carries the five A8 fields');

  const min = await POST('/ev', { h: H, ev: 'creado' });
  assert.equal(min.status, 204, 'a milestone with no numbers still counts');
  assert.deepEqual(points[points.length - 1].doubles, [0, 0, 0, 0, 0]);
  assert.deepEqual(points[points.length - 1].blobs, [H, 'rpg-creado', '', '']);

  for (const bad of [
    { ev: 'respuesta' },                                  // no identity
    { h: 'A1B2C3D4E5F60718', ev: 'respuesta' },            // not lowercase hex
    { h: 'a1b2', ev: 'respuesta' },                        // truncated wrong
    { h: H, ev: 'hack' },                                  // not a milestone
    { h: H, ev: 'rpg-creado' },                            // no double prefix
    { h: H },                                              // no event
    { h: H, ev: 'respuesta', d: 'nope' },                  // doubles must be a list
  ]) {
    const rr = await POST('/ev', bad);
    assert.equal(rr.status, 400, 'rejected: ' + JSON.stringify(bad));
  }
  const junk = await POST('/ev', { h: H, ev: 'respuesta', d: ['x', null, undefined, 7, 9, 11], b: ['a'.repeat(80), {x:1}, 'z'] });
  assert.equal(junk.status, 204);
  const jp = points[points.length - 1];
  assert.deepEqual(jp.doubles, [0, 0, 0, 7, 9], 'non-numbers become 0 and d is capped at five');
  assert.equal(jp.blobs[2], 'a'.repeat(24), 'blobs are capped at 24 chars');
  assert.equal(jp.blobs[3], '', 'a non-string blob is dropped, not stringified as [object Object]');

  const big = await POST('/ev', 'x'.repeat(5000), { 'content-length': '5000' });
  assert.equal(big.status, 413, 'a milestone is small: 4 KB is the ceiling');
  const badJson = await POST('/ev', '{nope');
  assert.equal(badJson.status, 400);
  ok('POST /ev -> 204 + rpg-<event> (allowlist, 5 doubles, 16-hex hash, 400/413/405)');
}

/* 16. /ev rides the sync budget; it never borrows the admin one ------- */
{
  const e = makeEnv({ RATE_SYNC: '1' });
  const at = (path) => worker.fetch(req(path, { headers: { 'cf-connecting-ip': '10.6.6.1' } }), e, {});
  const first = await at('/ev');
  const second = await at('/ev');
  assert.deepEqual([first.status, second.status], [405, 429],
    'the milestone route shares the sync bucket (a broken client cannot spend admin)');
  ok('/ev rides the sync rate budget');
}

/* 17. the funnel: what the panel reconstructs from the milestones ------ */
/* `202 of 206 at level 1` is the question this answers: how many players
 * reached each milestone, and what a session converts into. The stub reads
 * the SQL it is handed, so a query that stops selecting the right columns
 * fails here instead of showing zeros in production. */
{
  const realFetch = globalThis.fetch;
  const SQL = [];
  globalThis.fetch = async (url, init) => {
    const sql = String((init && init.body) || '');
    SQL.push(sql);
    let data = [];
    if (/countIf\(double1 = 1\)/.test(sql)) {
    if (/countIf\(double1 = 1\)/.test(sql) && /GROUP BY plataforma/.test(sql)) {
      data = [
        { plataforma: 'movil', sessions: 25, created: 8, first_creature: 11, first_duel: 1, first_level: 2, minutes: 4.2 },
        { plataforma: 'escritorio', sessions: 15, created: 4, first_creature: 6, first_duel: 1, first_level: 1, minutes: 9.1 },
      ];
    } else if (/countIf\(double1 = 1\)/.test(sql)) {
      data = [{ sessions: 40, created: 12, first_creature: 9, first_duel: 2, first_level: 3, minutes: 6.54 }];
    } else if (/AS hito/.test(sql)) {
      data = [
        { hito: 'rpg-creado', players: 30, times: 30 },
        { hito: 'rpg-respuesta', players: 8, times: 120 },
        { hito: 'rpg-pelea_iniciada', players: 9, times: 22 },
      ];
    } else if (/AS domain/.test(sql)) {
      data = [{ domain: '3', answers: 120, pct_ok: 71.53, ms: 8300.4 }];
    }
    return new Response(JSON.stringify({ data }), { status: 200 });
  };
  try {
    const e = { ...env, CF_AE_TOKEN: 'token', CF_ACCOUNT: 'acct' };
    const at = (path) => worker.fetch(req(path, { headers: { 'cf-connecting-ip': ip() } }), e, {});

    const j = await at('/stats?k=' + KEY + '&format=json');
    assert.equal(j.status, 200);
    const f = (await j.json()).data.rpg.funnel;
    assert.ok(f, 'the JSON carries the funnel block');
    assert.deepEqual(f.sessions,
      { sessions: 40, created: 12, first_creature: 9, first_duel: 2, first_level: 3, minutes: 6.5 },
      'the session block is the A8 summary, rounded to a decimal');
    assert.deepEqual(f.milestones.map((m) => m.hito),
      ['rpg-creado', 'rpg-respuesta', 'rpg-pelea_iniciada']);
    assert.equal(f.milestones[1].players, 8, 'players per milestone: the funnel itself');
    assert.equal(f.milestones[1].times, 120, 'and how many times it happened');
    assert.deepEqual(f.answers[0], { domain: '3', answers: 120, pct_ok: 71.5, ms: 8300.4 });
    assert.ok(SQL.some((s) => s.includes("blob2 = 'rpg-sesion'")), 'the session query names the event');
    /* [P1#30] the per-device block: the share of mobile sessions and how many
       of them ever got to a fight is the question the card had to answer */
    assert.deepEqual(f.platforms.map((p) => [p.platform, p.sessions, p.first_creature]),
      [['movil', 25, 11], ['escritorio', 15, 6]],
      'sessions per device, in the order the dataset returned them');
    assert.ok(SQL.some((s) => s.includes("blob2 = 'rpg-sesion'")), 'the session query names the event');
    assert.ok(SQL.some((s) => /blob4 AS plataforma/.test(s)),
      'the per-device query groups the session row by its device label');
    assert.ok(SQL.some((s) => /blob1 NOT IN/.test(s)), 'every funnel query skips the excluded codes');

    const h = await at('/stats?k=' + KEY + '&lang=en');
    const page = await h.text();
    assert.match(page, /Funnel/, 'the panel names the funnel');
    assert.match(page, /rpg-creado/);
    assert.match(page, /71\.5/, 'per-domain accuracy is rendered');
    ok('GET /stats funnel: JSON block + HTML section (per milestone, per session, per domain)');
    assert.match(page, /By device/, 'the panel shows the per-device funnel (P1#30)');
    assert.match(page, /phone \/ tablet/, 'the mobile row is named, not the raw label');
    assert.match(page, /62\.5/, 'and its share of the sessions (25 of 40)');
    ok('GET /stats funnel: JSON block + HTML section (per milestone, per session, per device, per domain)');
  } finally {
    globalThis.fetch = realFetch;
  }
}

console.log('PASS ' + pass.length + ' groups');
for (const p of pass) console.log('  ok  ' + p);
console.log('\nAE points: ' + points.length + ' (kinds: ' + [...new Set(points.map((p) => p.blobs[1]))].join(', ') + ')');

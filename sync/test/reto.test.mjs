#!/usr/bin/env node
/**
 * The daily challenge's storage protocol ([P1#36]).
 *
 *   cd sync && node test/reto.test.mjs
 *
 * Hermetic: imports worker.js with an in-memory D1 that answers the
 * `retos_diarios` statements and drives the two routes. What it pins:
 *
 *   1. the day is the server's, not the client's: a completion claimed for
 *      another day is refused, so moving the system clock cannot farm a
 *      streak;
 *   2. completing twice the same day is idempotent (nueva:false) and does not
 *      move the streak;
 *   3. the streak counts consecutive days ending today (or yesterday while
 *      today is still pending) and stops at the first gap;
 *   4. the code is the credential and the bad one is a 400, with the same
 *      shape the save route uses.
 */
import { strict as assert } from 'node:assert';
import test from 'node:test';

const KEY = 'probe-stats-key';
const CODE = 'AB12CD34EF';

const { default: worker, diaUTC, rachaDe } = await import('../worker.js?reto=1');

/* ------------------------------------------------------- in-memory D1 ---- */
/* Only the retos statements: any other SQL is a bug in the worker, and the
 * stub says so instead of pretending to work. */
function d1() {
  const rows = new Map();                       // `${code}|${dia}` -> {code,dia,ts}
  return {
    rows,
    prepare(sql) {
      const st = { sql, args: [] };
      st.bind = (...a) => { st.args = a; return st; };
      st.first = async () => {
        if (/FROM retos_diarios WHERE code = \?1 AND dia = \?2/.test(sql)) {
          return rows.get(st.args[0] + '|' + st.args[1]) || null;
        }
        throw new Error('unexpected first(): ' + sql);
      };
      st.all = async () => {
        if (/FROM retos_diarios WHERE code = \?1 ORDER BY dia DESC/.test(sql)) {
          const out = [...rows.values()]
            .filter((r) => r.code === st.args[0])
            .sort((a, b) => (a.dia < b.dia ? 1 : -1))
            .map((r) => ({ dia: r.dia }));
          return { results: out.slice(0, Number(st.args[1]) || 400) };
        }
        throw new Error('unexpected all(): ' + sql);
      };
      st.run = async () => {
        if (/INSERT INTO retos_diarios/.test(sql)) {
          const [code, dia, ts] = st.args;
          const k = code + '|' + dia;
          if (rows.has(k)) return { meta: { changes: 0 } };
          rows.set(k, { code, dia, ts });
          return { meta: { changes: 1 } };
        }
        throw new Error('unexpected run(): ' + sql);
      };
      return st;
    },
  };
}

const points = [];
const AE = { writeDataPoint: (p) => points.push(p) };
const env = { RPG_DB: d1(), AE, STATS_KEY: KEY };
let ipp = 10;
const req = (path, init = {}) => new Request('https://rpg.test' + path, init);
const GET = (path) => worker.fetch(req(path, { headers: { 'cf-connecting-ip': '10.1.0.' + ipp++ } }), env, {});
const POST = (path, body) => worker.fetch(req(path, {
  method: 'POST',
  headers: { 'cf-connecting-ip': '10.1.1.' + ipp++, 'content-type': 'application/json' },
  body: typeof body === 'string' ? body : JSON.stringify(body),
}), env, {});
const jsonOf = async (r) => JSON.parse(await r.text());

const HOY = diaUTC(Date.now());

/* ------------------------------------------------------- pure pieces ----- */

test('diaUTC is the UTC calendar day, not the local one', () => {
  assert.equal(diaUTC(Date.UTC(2026, 11, 22, 0, 0, 0)), '2026-12-22');
  assert.equal(diaUTC(Date.UTC(2026, 11, 22, 23, 59, 59)), '2026-12-22');
  assert.equal(diaUTC(Date.UTC(2026, 11, 23, 0, 0, 1)), '2026-12-23');
  // 23:30 in Madrid on the 22nd is still the 22nd in UTC; 00:30 local is too
  assert.equal(diaUTC(Date.UTC(2026, 11, 22, 22, 30)), '2026-12-22');
});

test('rachaDe counts back from today and stops at the first gap', () => {
  assert.equal(rachaDe([], '2026-12-22'), 0);
  assert.equal(rachaDe(['2026-12-22'], '2026-12-22'), 1);
  assert.equal(rachaDe(['2026-12-21', '2026-12-22'], '2026-12-22'), 2);
  assert.equal(rachaDe(['2026-12-20', '2026-12-21', '2026-12-22'], '2026-12-22'), 3);
  // a gap yesterday breaks it, however long the older run is
  assert.equal(rachaDe(['2026-12-10', '2026-12-20', '2026-12-22'], '2026-12-22'), 1);
  // today still pending: the run ending yesterday is alive, not dead
  assert.equal(rachaDe(['2026-12-20', '2026-12-21'], '2026-12-22'), 2);
  // pending and broken yesterday: nothing to show
  assert.equal(rachaDe(['2026-12-19', '2026-12-20'], '2026-12-22'), 0);
  // duplicate days cannot count twice
  assert.equal(rachaDe(['2026-12-21', '2026-12-21', '2026-12-22'], '2026-12-22'), 2);
});

/* --------------------------------------------------------- the routes ---- */

test('GET /reto/<code> before playing today: pending, streak 0', async () => {
  const r = await GET('/reto/' + CODE);
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('cache-control'), 'no-store');
  assert.deepEqual(await jsonOf(r), { dia: HOY, hecho: false, racha: 0, ayer: '' });
});

test('POST /reto/<code> completes today once and the streak becomes 1', async () => {
  const r = await POST('/reto/' + CODE, { dia: HOY });
  assert.equal(r.status, 200);
  assert.deepEqual(await jsonOf(r), { dia: HOY, hecho: true, nueva: true, racha: 1 });

  const again = await POST('/reto/' + CODE, { dia: HOY });
  assert.equal(again.status, 200, 'a duplicate is answered, not an error');
  assert.deepEqual(await jsonOf(again), { dia: HOY, hecho: true, nueva: false, racha: 1 },
    'the same day cannot inflate the streak');

  const state = await jsonOf(await GET('/reto/' + CODE));
  assert.deepEqual(state, { dia: HOY, hecho: true, racha: 1, ayer: HOY });
});

test('a completion claimed for another day is refused (clock changes do not pay)', async () => {
  const manana = diaUTC(Date.now() + 86_400_000);
  const r = await POST('/reto/' + CODE, { dia: manana });
  assert.equal(r.status, 409);
  assert.deepEqual(await jsonOf(r), { error: 'dia', dia: HOY }, 'the server names its own day');
  const ayer = diaUTC(Date.now() - 86_400_000);
  const r2 = await POST('/reto/' + CODE, { dia: ayer });
  assert.equal(r2.status, 409, 'yesterday cannot be back-filled either');
  const junk = await POST('/reto/' + CODE, { dia: 'nope' });
  assert.equal(junk.status, 400);
  const missing = await POST('/reto/' + CODE, {});
  assert.equal(missing.status, 400);
});

test('bad code and wrong method keep the save route\'s answers', async () => {
  const bad = await GET('/reto/not-a-code');
  assert.equal(bad.status, 400);
  assert.deepEqual(await jsonOf(bad), { error: 'bad code' });
  const del = await worker.fetch(req('/reto/' + CODE, { method: 'DELETE', headers: { 'cf-connecting-ip': '10.2.2.2' } }), env, {});
  assert.equal(del.status, 405);
  const deep = await GET('/reto/' + CODE + '/extra');
  assert.equal(deep.status, 404);
});

test('one Analytics Engine point per completion, hashed, rpg-reto', async () => {
  const mine = points.filter((p) => p.blobs[1] === 'rpg-reto');
  assert.equal(mine.length, 1, 'only the new day counts: a duplicate POST and the refused days leave no point');
  for (const p of mine) {
    assert.match(p.blobs[0], /^[0-9a-f]{16}$/, 'the code never travels to analytics');
    assert.equal(p.blobs[2], HOY, 'the day is the label');
    assert.deepEqual(p.doubles.slice(0, 3), [1, 0, 0]);
  }
});

test('no D1: the route says so instead of throwing', async () => {
  const sin = { ...env };
  delete sin.RPG_DB;
  const r = await worker.fetch(req('/reto/' + CODE, { headers: { 'cf-connecting-ip': '10.3.3.3' } }), sin, {});
  assert.equal(r.status, 503);
});

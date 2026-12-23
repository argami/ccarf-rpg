/**
 * ccarf-rpg-sync — the backend of El Reino de las Cartas (the CCAR-F RPG).
 *
 * One product, one worker: the kingdom's saves and the presence room that
 * serves them. The flashcards have their own worker (ccarf-sync) and their own
 * stores; the two games share the question bank, never the users.
 *
 *   GET  /p/<code>                -> 200 {rev, ts, payload} | 404 {error:"empty"}
 *   PUT  /p/<code>  {rev,payload} -> 200 {rev, ts} | 409 {error:"conflict", rev}
 *   POST /p/<code>/handoff        -> 201 {token, exp, ttl}   (recovery carrier)
 *   POST /handoff/<token>         -> 200 {code} | 404 {error:"not found"}
 *   POST /p/<code>/send {url}     -> 200 {ok, delivered}     (self-send to a channel)
 *   GET  /reino/<zona>  (Upgrade: websocket) -> the presence room (Durable Object)
 *   POST /err                     -> 204, one error report to the log + analytics
 *   POST /ev                      -> 204, one playable milestone (analytics only)
 *   GET  /reto/<code>             -> 200 {dia, hecho, racha, ayer}: today's state
 *   POST /reto/<code>  {dia}      -> 200 {dia, hecho, nueva, racha} | 409 {error:"dia"}
 *   GET  /stats?k=<STATS_KEY>     -> the kingdom's panel (&format=json for data)
 *   GET  /copiar?k=...&ns=p       -> KV -> D1 migration (dead without the old KV)
 *   POST /podar {k,ns,dry}        -> pruning of the saves table
 *
 * The code is the only credential: 10 Crockford base32 characters. Writes are
 * optimistic (compare-and-swap on `rev`), so two devices pushing at once don't
 * stomp on each other: the second gets a 409, re-reads, merges and retries.
 *
 * Every operation leaves one point in Analytics Engine, with the "rpg-" prefix
 * the kingdom has always used. The code is never stored in the clear: only its
 * sha256 truncated to 16 hex, which is good for counting and nothing else —
 * `/ev` receives that hash, never the code.
 */

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET,PUT,POST,OPTIONS",
  "access-control-allow-headers": "content-type, x-dev",
  "access-control-max-age": "86400",
};

const CODE_RE = /^[0-9A-HJKMNP-TV-Z]{10}$/; // Crockford base32, no I L O U
const MAX_BYTES = 256 * 1024;
const TTL_SECONDS = 60 * 60 * 24 * 180;      // 6 months without activity
const DUELO_VENCIMIENTO = 45_000;            // a duel nobody advances in 45 s closes as a draw
const DATASET = "ccarf_rpg_sync";

/* ------------------------------------------------------- rate limiting --- */
/* Per IP, per route group, in memory. This lives in the worker isolate: it
 * resets when the isolate does and is shared by whichever requests land on
 * it — a best-effort brake against hammering, not a WAF. The realm's socket
 * limits live in Reino (WS_* constants there). */

const RATE_DEFAULTS = { sync: 60, realm: 30, admin: 30, recover: 10 }; // requests per minute
const RATE_WINDOW_MS = 60000;
const RATE_MAP_MAX = 5000;      // entries before expired buckets are pruned

/** The one 429 the worker answers, so every budget looks the same to a client
 *  and carries the window it has to wait out. */
function demasiadas() {
  return new Response(JSON.stringify({ error: "rate" }), {
    status: 429,
    headers: {
      ...CORS,
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "retry-after": String(RATE_WINDOW_MS / 1000),
    },
  });
}

/** Fixed window with TTL. The map is pruned when it grows past RATE_MAP_MAX
 *  so a flood of one request per IP can't grow it unbounded either. */
export class Limitador {
  constructor(limits = RATE_DEFAULTS) {
    this.lim = { ...RATE_DEFAULTS, ...limits };
    this.m = new Map();
  }
  ok(bucket, ip, now = Date.now()) {
    const max = Number(this.lim[bucket]) || 0;
    if (max <= 0 || !ip) return true;
    const w = this.m.get(bucket + ":" + ip);
    if (!w || now >= w.reset) {
      this.m.set(bucket + ":" + ip, { reset: now + RATE_WINDOW_MS, n: 1 });
      if (this.m.size > RATE_MAP_MAX) this.poda(now);
      return true;
    }
    w.n++;
    return w.n <= max;
  }
  /** Drop the buckets whose window is already over. */
  poda(now) {
    for (const [k, w] of this.m) {
      if (w.reset <= now) this.m.delete(k);
    }
  }
}

/** Secrets (STATS_KEY) are never compared with ===: both sides are hashed to
 *  a fixed length first (so the length is not an oracle either) and compared
 *  timing-safely — the workers runtime ships crypto.subtle.timingSafeEqual;
 *  the fallback is a portable XOR accumulate (no early exit, node/tests). */
const TSE_NATIVA = typeof (crypto.subtle && crypto.subtle.timingSafeEqual) === "function";
function timeSafeEq(x, y) {
  if (TSE_NATIVA) return crypto.subtle.timingSafeEqual(x, y);
  const a = x instanceof Uint8Array ? x : new Uint8Array(x || 0);
  const b = y instanceof Uint8Array ? y : new Uint8Array(y || 0);
  if (a.byteLength !== b.byteLength) return false;
  let diff = 0;
  for (let i = 0; i < a.byteLength; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}
export async function mismaClave(a, b) {
  const va = typeof a === "string" ? a : "";
  const vb = typeof b === "string" ? b : "";
  if (!va || !vb) return false;
  const enc = new TextEncoder();
  return timeSafeEq(
    await crypto.subtle.digest("SHA-256", enc.encode(va)),
    await crypto.subtle.digest("SHA-256", enc.encode(vb))
  );
}

/** The worker-level limiter (one per isolate). env.RATE_<GROUP> overrides a
 *  group's per-minute budget: tests and wrangler dev use small numbers. */
const limitador = new Limitador();
function rateLimpio(env, bucket, request) {
  const over = Number(env["RATE_" + bucket.toUpperCase()]);
  if (Number.isInteger(over) && over > 0) limitador.lim[bucket] = over;
  return limitador.ok(bucket, request.headers.get("cf-connecting-ip") || "");
}

/**
 * Codes that don't count in the stats (yours, the test ones).
 * Only the truncated sha256: the clear-text code isn't stored anywhere.
 *   node -e "console.log(require('crypto').createHash('sha256').update('CZP2R3PEE2').digest('hex').slice(0,16))"
 */
const EXCLUDE = [
  "9d9bbb1b144fcf30", // CZP2R3PEE2 — the author's code doesn't count
  "35fec6be1ac1fcd3", // DB1CARDS01 — test of the move to D1
  "5c410891410b8716", // TESTAE0001
  "ddfa09061b63b3df", // TESTSTATS1
  "61bdb3487ed81633", // ZZZZZZZZZZ
  "1d65bf29403e4fb1", // AAAAAAAAAA
  "7d86384b92803db8", // V9MDJ8YWQ4
  "ebde9c372863a10e", // ZE4RDXX4WG
  "30742a12005c2ff2", // DEVTEST001
  "103ac2d508c4e2f5", // 0NCQJTQGTV
  "d22d592846478efd", // BSGYK45YVC
  "c34c663e1e32a30c", // W3E6A1BJHN
  "df30102c45c1c6d3", // AAQHK6JW58
  "922b52a04188dafa", // BHGKRXY5BQ
  "f54764679dc98e87", // 7ZP35H3S56
  "848548f4bf4a8189", // DBNNC95XGV
  "d3bcff8e793a820b", // 6J078GQKB1
  "094cc872bb40aa60", // G7YP52M8Z4
  "2bd1f1386314659a", // browser test (code not signed up)
  "c63b5730c2973133", // ZZQQ7W3K9M — counter test
  "bc40d8b663da1477", // ZZQQ7W3K9N — counter test
  "0e57598935fdaf03", // ZZQQ7W3K9P — country test
];

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      ...CORS,
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}

async function hashCode(code) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
  return [...new Uint8Array(buf)]
    .slice(0, 8)
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

/** Random browser id sent by the client (it identifies nobody). */
const DEV_RE = /^[0-9a-f]{16}$/;
function countryOf(request) {
  const c = request.cf && request.cf.country;
  return typeof c === "string" && /^[A-Z]{2}$/.test(c) ? c : "";
}

function devOf(request) {
  const d = (request.headers.get("x-dev") || "").toLowerCase();
  return DEV_RE.test(d) ? d : "";
}

/* [P0.5] Analytics Engine columns are positional: the two doubles after `rev`
 * belong to the flashcards (cards with progress, saved answers) and the kingdom
 * always wrote 0 in both, so the RPG queries — which read blob1..blob4 and
 * timestamp — see exactly the same shape as before the split. */
function log(env, ctx, h, kind, rev, payload, dev, country) {
  if (!env.AE) return;
  try {
    env.AE.writeDataPoint({
      indexes: [h],
      // blob4 = connection country (Cloudflare geo). Not identity, just
      // so we can say "someone from Mexico" without guessing.
      blobs: [h, kind, dev || "", country || ""],
      doubles: [rev, 0, 0],
    });
  } catch (e) {
    // analytics must never break the sync
    console.warn("ae write failed", e && e.message);
  }
}

/* ----------------------------------------------------------------- /err --- */
/** POST /err: one uncaught error from the game ({kind, msg, stack, build,
 *  zona}). Log-only, no storage: the Workers log (and one "rpg-err" data
 *  point in the analytics pipeline) is the sink, nothing else is kept.
 *  Never throws: a broken body just answers 400. */
function registrarError(request, env) {
  if (request.method !== "POST") return json({ error: "method" }, 405);
  const len = Number(request.headers.get("content-length") || "0");
  if (len > 4096) return json({ error: "too big" }, 413);
  return request.json()
    .then((d) => {
      if (!d || typeof d !== "object") return json({ error: "bad payload" }, 400);
      const dev = devOf(request);
      const kind = String(d.kind || "error").slice(0, 24);
      const msg = String(d.msg || "").slice(0, 400);
      const stack = String(d.stack || "").slice(0, 1400);
      const build = String(d.build || "").slice(0, 60);
      const zona = d.zona == null ? "" : String(d.zona).slice(0, 24);
      // the Workers log is the sink: `wrangler tail` / dashboard show [err]
      console.error("[err] " + JSON.stringify({ kind, msg, build, zona, stack }));
      if (env.AE) {
        try {
          env.AE.writeDataPoint({
            indexes: [dev || "-"],
            // same pipeline as the sync events: the "rpg-" prefix keeps the
            // flashcard numbers clean. One point per uncaught error.
            blobs: [dev || "-", "rpg-err", build, zona],
            doubles: [1],
          });
        } catch (e) {
          // analytics must never break the sync
        }
      }
      return new Response(null, { status: 204, headers: CORS });
    })
    .catch(() => json({ error: "bad payload" }, 400));
}

/* ---------------------------------------------------------------- /ev --- */
/* [P1#23] A playable milestone, reported by the game as it happens: the
 * funnel (created → first creature → first duel → first level) is measured,
 * not eyeballed. The body is {h, ev, d?, b?}:
 *
 *   h  sha256(code) truncated to 16 lowercase hex — the same identity the
 *      sync events carry, so both streams join on blob1. The browser hashes
 *      the code: it never reaches this route.
 *   ev one of EV_HITOS (an allowlist, so a typo cannot invent a series).
 *   d  up to five numbers, b up to two labels (24 chars), positional:
 *
 *   pelea_iniciada  d1 questions, d2 is-boss (0|1)   b1 'mob'|'pvp', b2 domain
 *   respuesta       d1 ok (0|1), d2 milliseconds     b1 domain of the question
 *   duelo           d1 result (1 won, 0 lost)        b1 'pvp'
 *   muerte          d1 level                         b1 zone
 *   sube_nivel      d1 level reached
 *   creado          (nothing else needed)
 *   reto_diario     d1 counted for the streak (1 new day, 0 repeat), d2 streak
 *                   b1 the UTC day played (P1#36; the challenge's seed)
 *   sesion          d1 created, d2/d3/d4 minutes of the first creature,
 *                   first duel and first level (-1 = never), d5 minutes played
 *                   b2 'movil'|'escritorio' (P1#30: the device of the session)
 *
 * One point per milestone, never per frame: the client sends when the thing
 * happens. Nothing is stored — the dataset is the whole warehouse and the
 * panel reads it. */
const EV_HITOS = ["creado", "pelea_iniciada", "respuesta", "muerte", "duelo", "sube_nivel", "sesion", "reto_diario"];
const EV_HASH_RE = /^[0-9a-f]{16}$/;

function hitoNumero(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}

function registrarHito(request, env) {
  if (request.method !== "POST") return json({ error: "method" }, 405);
  const len = Number(request.headers.get("content-length") || "0");
  if (len > 4096) return json({ error: "too big" }, 413);
  return request.json()
    .then((d) => {
      if (!d || typeof d !== "object") return json({ error: "bad payload" }, 400);
      const h = typeof d.h === "string" ? d.h : "";
      if (!EV_HASH_RE.test(h)) return json({ error: "bad hash" }, 400);
      const ev = typeof d.ev === "string" ? d.ev : "";
      if (!EV_HITOS.includes(ev)) return json({ error: "bad event" }, 400);
      if (d.d != null && !Array.isArray(d.d)) return json({ error: "bad doubles" }, 400);
      if (d.b != null && !Array.isArray(d.b)) return json({ error: "bad blobs" }, 400);
      const crudo = Array.isArray(d.d) ? d.d : [];
      const doubles = [0, 1, 2, 3, 4].map((i) => hitoNumero(crudo[i]));
      const etiquetas = [0, 1].map((i) => {
        const v = Array.isArray(d.b) ? d.b[i] : "";
        return typeof v === "string" ? v.slice(0, 24) : "";
      });
      if (env.AE) {
        try {
          env.AE.writeDataPoint({
            indexes: [h],
            blobs: [h, "rpg-" + ev, etiquetas[0], etiquetas[1]],
            doubles,
          });
        } catch (e) {
          // analytics must never break the game's reporting
        }
      }
      return new Response(null, { status: 204, headers: CORS });
    })
    .catch(() => json({ error: "bad payload" }, 400));
}

/* ---------------------------------------------------------------- /stats --- */

async function q(env, sql, ms = 8000) {
  const res = await fetch(
    `https://api.cloudflare.com/client/v4/accounts/${env.CF_ACCOUNT}/analytics_engine/sql`,
    {
      method: "POST",
      headers: { authorization: `Bearer ${env.CF_AE_TOKEN}` },
      body: sql,
      signal: AbortSignal.timeout(ms),
    }
  );
  const text = await res.text();
  let body;
  try {
    body = JSON.parse(text);
  } catch {
    throw new Error(`respuesta no JSON (${res.status}): ${text.slice(0, 200)}`);
  }
  if (!res.ok || body.errors) {
    throw new Error(JSON.stringify(body.errors || body).slice(0, 300));
  }
  return body.data || [];
}

function sinEpoch(v) {
  if (!v || String(v).startsWith("1970-01-01")) return null;
  return v;
}

/* ----------------------------------------------------------- RPG stats --- */
/* The kingdom writes its saves to D1 (partidas) and its activity to the same
 * Analytics Engine dataset with the "rpg-" prefix. Both are read here: the
 * table gives exact figures, the dataset gives who is moving and when.
 *
 * Nothing of this leaves the panel: /stats is behind STATS_KEY, no code is
 * ever shown (only the truncated hash is used to skip your own), and the live
 * count is the number of open sockets in the realm's Durable Object.
 */

/** The five exam domains, as the game names them on the map HUD. */
const ZONES = {
  "1": ["D1 · AGENTES", "D1 · AGENTS"],
  "2": ["D2 · HERRAMIENTAS", "D2 · TOOLS"],
  "3": ["D3 · CONFIGURACIÓN", "D3 · CONFIGURATION"],
  "4": ["D4 · PROMPTING", "D4 · PROMPTING"],
  "5": ["D5 · CONTEXTO", "D5 · CONTEXT"],
};

const RPG_NOT_EXCLUDED =
  " AND blob2 LIKE 'rpg-%'" +
  (EXCLUDE.length ? ` AND blob1 NOT IN (${EXCLUDE.map((h) => `'${h}'`).join(", ")})` : "");

/** Open connections in the realm, straight from the Durable Object. */
async function presenceNow(env) {
  if (!env.REINO) return null;
  try {
    const r = await env.REINO.get(env.REINO.idFromName("mundo")).fetch("https://reino.internal/");
    const j = await r.json();
    const n = Number(j && j.en_la_zona);
    return Number.isFinite(n) ? n : null;
  } catch (e) {
    return null;
  }
}

/** Exact figures from the save table: who exists and what their sheet says. */
async function rpgSql(env) {
  const db = baseDe(env, "p");
  if (!db) return null;
  const o = {
    players: 0, knights: 0, last_seen: null, first_seen: null,
    active: { h1: 0, h24: 0, d7: 0, d30: 0 },
    avg: { lvl: 0, exp: 0, hp: 0, coins: 0, beaten: 0, saves: 0 },
    by_zone: [], by_level: [], from_db: true,
  };
  try {
    const rs = await db.prepare("SELECT code, ts, rev, payload FROM partidas").all();
    const filas = (rs && rs.results) || [];
    const zonas = new Map(), niveles = new Map();
    const sum = { lvl: 0, exp: 0, hp: 0, coins: 0, beaten: 0, saves: 0 };
    let conFicha = 0, ultimo = 0, primero = Infinity;
    const ahora = Date.now();
    for (const f of filas) {
      if (EXCLUDE.includes(await hashCode(f.code))) continue;
      o.players++;
      const ts = Number(f.ts) || 0;
      if (ts > ultimo) ultimo = ts;
      if (ts && ts < primero) primero = ts;
      const hace = ahora - ts;
      if (hace <= 3600e3) o.active.h1++;
      if (hace <= 24 * 3600e3) o.active.h24++;
      if (hace <= 7 * 86400e3) o.active.d7++;
      if (hace <= 30 * 86400e3) o.active.d30++;
      let p = null;
      try { p = JSON.parse(f.payload); } catch (e) { p = null; }
      if (!p) continue;
      const lvl = Number(p.lvl) || 1;
      sum.lvl += lvl;
      sum.exp += Number(p.exp) || 0;
      sum.hp += Number(p.hp) || 0;
      sum.coins += Number(p.coins) || 0;
      sum.beaten += Array.isArray(p.vencidos) ? p.vencidos.length : 0;
      sum.saves += Number(f.rev) || 0;
      conFicha++;
      if (lvl >= 5) o.knights++;
      const z = String(p.zona || "—");
      zonas.set(z, (zonas.get(z) || 0) + 1);
      niveles.set(lvl, (niveles.get(lvl) || 0) + 1);
    }
    if (conFicha) {
      for (const k in sum) o.avg[k] = sum[k] / conFicha;
    }
    if (ultimo) o.last_seen = new Date(ultimo).toISOString().slice(0, 19).replace("T", " ");
    if (Number.isFinite(primero)) {
      o.first_seen = new Date(primero).toISOString().slice(0, 19).replace("T", " ");
    }
    o.by_zone = [...zonas.entries()].map(([zona, players]) => ({ zona, players }))
      .sort((a, b) => b.players - a.players);
    o.by_level = [...niveles.entries()].map(([level, players]) => ({ level, players }))
      .sort((a, b) => a.level - b.level);
    return o;
  } catch (e) {
    return null;
  }
}

async function rpgStats(env) {
  const out = { errors: {} };
  const safe = async (name, sql) => {
    try { return await q(env, sql); } catch (e) {
      out.errors[name] = String((e && e.message) || e);
      return [];
    }
  };
  const W = RPG_NOT_EXCLUDED;
  const [totals, c1h, c24h, c7d, c30d, daily, byCountry, milestones, sessions, answers, plataformas] = await Promise.all([
    safe("r_totals", `SELECT count(DISTINCT blob1) AS codes, count() AS eventos,
             min(timestamp) AS first_seen, max(timestamp) AS last_seen
        FROM ${DATASET} WHERE 1=1${W}`),
    safe("r_1h", `SELECT count(DISTINCT blob1) AS codes FROM ${DATASET}
       WHERE timestamp > now() - INTERVAL '1' HOUR${W}`),
    safe("r_24h", `SELECT count(DISTINCT blob1) AS codes FROM ${DATASET}
       WHERE timestamp > now() - INTERVAL '24' HOUR${W}`),
    safe("r_7d", `SELECT count(DISTINCT blob1) AS codes FROM ${DATASET}
       WHERE timestamp > now() - INTERVAL '7' DAY${W}`),
    safe("r_30d", `SELECT count(DISTINCT blob1) AS codes FROM ${DATASET}
       WHERE timestamp > now() - INTERVAL '30' DAY${W}`),
    safe("r_daily", `SELECT toDate(timestamp) AS day, count(DISTINCT blob1) AS players
        FROM ${DATASET} WHERE blob2 = 'rpg-new'${W} GROUP BY day ORDER BY day`),
    safe("r_country", `SELECT pais, count() AS players, max(ultima) AS last
        FROM (
          SELECT blob1, argMax(blob4, timestamp) AS pais, max(timestamp) AS ultima
            FROM ${DATASET} WHERE 1=1${W} GROUP BY blob1
        ) GROUP BY pais ORDER BY players DESC`),
    /* The funnel. `202 of 206 at level 1` is a question about how far players
       get, not about how many exist: these three queries are that answer.
       Players are counted per milestone on the truncated hash, which is the
       same blob1 the saves write, so a milestone and a save are one person. */
    safe("r_milestones", `SELECT blob2 AS hito, count(DISTINCT blob1) AS players,
             count() AS times
        FROM ${DATASET}
       WHERE blob2 IN ('rpg-creado', 'rpg-pelea_iniciada', 'rpg-respuesta',
                       'rpg-muerte', 'rpg-duelo', 'rpg-sube_nivel')${W}
       GROUP BY hito ORDER BY players DESC`),
    safe("r_sessions", `SELECT count() AS sessions,
             countIf(double1 = 1) AS created,
             countIf(double2 >= 0) AS first_creature,
             countIf(double3 >= 0) AS first_duel,
             countIf(double4 >= 0) AS first_level,
             avg(double5) AS minutes
        FROM ${DATASET} WHERE blob2 = 'rpg-sesion'${W}`),
    safe("r_answers", `SELECT blob3 AS domain, count() AS answers,
             avg(double1) * 100 AS pct_ok, avg(double2) AS ms
        FROM ${DATASET} WHERE blob2 = 'rpg-respuesta'${W}
       GROUP BY domain ORDER BY answers DESC`),
    /* [P1#30] The half of the audience the keyboard left out. blob4 of the
       session row is the device ('movil'|'escritorio', empty for rows written
       before this card); the same double1..double5 the session summary already
       carries answer "how many of them ever open a fight". Nothing new is
       stored: this is a GROUP BY over the one row per session. */
    safe("r_platform", `SELECT blob4 AS plataforma, count() AS sessions,
             countIf(double1 = 1) AS created,
             countIf(double2 >= 0) AS first_creature,
             countIf(double3 >= 0) AS first_duel,
             countIf(double4 >= 0) AS first_level,
             avg(double5) AS minutes
        FROM ${DATASET} WHERE blob2 = 'rpg-sesion'${W}
       GROUP BY plataforma ORDER BY sessions DESC`),
  ]);
  const n = (rows, key = "codes") => (rows[0] && Number(rows[0][key])) || 0;

  out.ae = {
    codes: n(totals), events: n(totals, "eventos"),
    active: { h1: n(c1h), h24: n(c24h), d7: n(c7d), d30: n(c30d) },
    first_seen: sinEpoch(totals[0] && totals[0].first_seen),
    last_seen: sinEpoch(totals[0] && totals[0].last_seen),
    daily_new: daily.map((r) => ({ day: String(r.day), players: Number(r.players) || 0 })),
    by_country: byCountry.map((r) => ({
      country: String(r.pais || "").trim() || "—",
      players: Number(r.players) || 0,
      last: sinEpoch(r.last),
    })),
  };
  out.now = await presenceNow(env);
  out.db = await rpgSql(env);
  /* [P1#23] The funnel: how many players reach each milestone and what a
   * session converts into. Milestones count the truncated hash, so the
   * numbers are people, not events; the session block counts sessions, which
   * is the only way to see "entered the world and did nothing else". */
  const uno = (v) => {
    const x = Number(v);
    return Number.isFinite(x) ? Math.round(x * 10) / 10 : null;
  };
  out.funnel = {
    milestones: milestones.map((r) => ({
      hito: String(r.hito || ""),
      players: Number(r.players) || 0,
      times: Number(r.times) || 0,
    })),
    sessions: {
      sessions: n(sessions, "sessions"),
      created: n(sessions, "created"),
      first_creature: n(sessions, "first_creature"),
      first_duel: n(sessions, "first_duel"),
      first_level: n(sessions, "first_level"),
      minutes: uno(sessions[0] && sessions[0].minutes),
    },
    answers: answers.map((r) => ({
      domain: String(r.domain || "").trim() || "—",
      answers: Number(r.answers) || 0,
      pct_ok: uno(r.pct_ok),
      ms: uno(r.ms),
    })),
    /* [P1#30] per device: sessions, how many of them got as far as a fight, and
       how long they lasted. Rows written before the card have an empty label:
       they are kept as their own group and named where the panel reads it. */
    platforms: plataformas.map((r) => ({
      platform: String(r.plataforma || "").trim(),
      sessions: n([r], "sessions"),
      created: n([r], "created"),
      first_creature: n([r], "first_creature"),
      first_duel: n([r], "first_duel"),
      first_level: n([r], "first_level"),
      minutes: uno(r.minutes),
    })),
  };
  return out;
}

/* The panel is the kingdom's: live connections, its players and the average
 * sheet. Analytics Engine keeps the event stream (who is moving and when) and
 * D1 keeps the state as of right now; rpgStats() merges the two. */
async function stats(env, format, lang) {
  const out = { errors: {}, lang: LANG_OK.includes(lang) ? lang : "es" };
  out.data = {};
  // the kingdom: live connections, its players and their average sheet
  out.data.rpg = await rpgStats(env);

  if (format === "json") {
    return json(out, 200);
  }
  return html(out, env);
}

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"]/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
  ));
}

/* ----------------------------------------------------------- languages --- */
/**
 * The panel reads in Spanish or English: `?lang=en`. Spanish is the usual
 * one, so it's the default.
 */
const LANG_OK = ["es", "en"];

const T = {
  subReino:  ["cifras del reino, en directo", "kingdom figures, live"],
  noData:    ["sin datos", "no data"],
  first:     ["primero", "first"],
  last:      ["último", "last"],
  gActive:   ["Activos", "Active"],
  // the by-country table of the kingdom block
  cCountry:  ["país", "country"],
  cLast:     ["última", "last"],

  /* ---- the kingdom (RPG): same panel, same key, its own section ---- */
  gReino:    ["Reino · el juego", "Kingdom · the game"],
  rNow:      ["En juego ahora", "In play right now"],
  rPlayers:  ["Jugadores", "Players"],
  rKnights:  ["Caballeros", "Knights"],
  rLevel:    ["Nivel medio", "Average level"],
  rBeaten:   ["Guardianes vencidos", "Guardians beaten"],
  nNow:      ["conexiones abiertas", "open connections"],
  nPlayers:  ["fichas en la base", "saves in the database"],
  nKnights:  ["nivel 5", "level 5"],
  nLevel:    ["media de todos", "average across all"],
  nBeaten:   ["media por jugador", "average per player"],
  rZone:     ["Por zona", "By zone"],
  rLevels:   ["Por nivel", "By level"],
  rDaily:    ["Altas por día", "New players per day"],
  rCountry:  ["Jugadores por país", "Players by country"],
  cZone:     ["zona", "zone"],
  nSaves:    ["guardados", "saves"],
  cLevel:    ["nivel", "level"],
  cPlayers:  ["jugadores", "players"],

  /* ---- the funnel: what players actually reach (P1#23) ---- */
  gEmbudo:   ["Embudo del juego", "Funnel · what players reach"],
  rFunnel:   ["Jugadores por hito", "Players per milestone"],
  rSessions: ["Sesiones", "Sessions"],
  rAnswers:  ["Respuestas por dominio", "Answers by domain"],
  hCreated:  ["creó personaje", "created a character"],
  hCreature: ["primera pelea", "first fight"],
  hDuel:     ["primer duelo (PvP)", "first duel (PvP)"],
  hLevel:    ["primer nivel", "first level-up"],
  cAnswers:  ["respuestas", "answers"],
  cPct:      ["% acierto", "% correct"],
  cMs:       ["ms medios", "avg ms"],
  nMinutes:  ["minutos medios por sesión", "average minutes per session"],

  /* ---- mobile support (P1#30): who arrives on a phone ---- */
  rPlatform: ["Por dispositivo", "By device"],
  pDevice:   ["dispositivo", "device"],
  pShare:    ["% del total", "% of total"],
  pMovil:    ["móvil / tableta", "phone / tablet"],
  pDesktop:  ["escritorio", "desktop"],
  pNoDevice: ["sin dato (antes del cambio)", "no label (before the change)"],
};

/** ISO code → country name. Intl ships with the runtime: no table needed. */
const NOMBRES = {};
function paisNombre(iso, lang) {
  const k = String(iso || "").toUpperCase();
  if (!k || k === "—") return "—";
  const loc = lang === "en" ? "en" : "es";
  try {
    if (!NOMBRES[loc]) NOMBRES[loc] = new Intl.DisplayNames([loc], { type: "region" });
    const nombre = NOMBRES[loc].of(k);
    if (nombre && nombre !== k) return nombre;
  } catch (e) {}
  return k;
}

/** The domain's name as the map HUD writes it, in the reader's language. */
function zonaNombre(z, lang) {
  const p = ZONES[String(z)];
  if (!p) return String(z);
  return lang === "en" ? p[1] : p[0];
}

/* [P1#23] The milestones the game reports, named for a human. The event keeps
 * its `rpg-` key beside the label: the panel is read by whoever writes the
 * query next. */
const HITO = {
  "rpg-creado": ["creó personaje", "created a character"],
  "rpg-pelea_iniciada": ["peleó", "fought"],
  "rpg-respuesta": ["respondió", "answered"],
  "rpg-muerte": ["murió", "died"],
  "rpg-duelo": ["dueló (PvP)", "duelled (PvP)"],
  "rpg-sube_nivel": ["subió de nivel", "levelled up"],
};
function hitoNombre(h, lang) {
  const p = HITO[h];
  return p ? (lang === "en" ? p[1] : p[0]) : String(h || "");
}

/** The kingdom's block inside the panel: live, players, averages, by zone. */

function rpgHtml(r, tr, card, esc, lang) {
  if (!r) return "";
  const db = r.db || {};
  const ae = r.ae || {};
  const avg = db.avg || {};
  const uno = (v) => (v == null || !Number.isFinite(Number(v)))
    ? "—" : String(Math.round(Number(v) * 10) / 10);
  const ent = (v) => (v == null || !Number.isFinite(Number(v))) ? "—" : String(Math.round(Number(v)));
  const act = db.active || {};
  const titulo = (txt) => `<h2 style="font:600 13px/1.4 ui-monospace,monospace;letter-spacing:.06em;
        text-transform:uppercase;color:#8a8578;margin:26px 0 8px">${txt}</h2>`;

  const zonas = (db.by_zone || []);
  const maxZ = Math.max(1, ...zonas.map((z) => z.players));
  const filasZona = zonas.length
    ? `<table>${zonas.map((z) => `<tr><td>${esc(zonaNombre(z.zona, lang))}</td>
        <td><span class="bar" style="width:${Math.round((z.players / maxZ) * 100)}%"></span></td>
        <td class="num">${esc(z.players)}</td></tr>`).join("")}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  const niveles = (db.by_level || []);
  const maxL = Math.max(1, ...niveles.map((l) => l.players));
  const filasNivel = niveles.length
    ? `<table>${niveles.map((l) => `<tr><td>${esc(tr("cLevel"))} ${esc(l.level)}</td>
        <td><span class="bar" style="width:${Math.round((l.players / maxL) * 100)}%"></span></td>
        <td class="num">${esc(l.players)}</td></tr>`).join("")}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  const dias = (ae.daily_new || []).slice(-30);
  const maxD = Math.max(1, ...dias.map((d) => d.players));
  const filasDia = dias.length
    ? `<table>${dias.map((d) => `<tr><td>${esc(String(d.day).slice(5))}</td>
        <td><span class="bar" style="width:${Math.round((d.players / maxD) * 100)}%"></span></td>
        <td class="num">${esc(d.players)}</td></tr>`).join("")}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  const paises = (ae.by_country || []).filter((c) => c.country && c.country !== "—");
  const filasPais = paises.length
    ? `<table><tr><td>${tr("cCountry")}</td><td class="num">${tr("cPlayers")}</td>
         <td>${tr("cLast")}</td></tr>
       ${paises.map((c) => `<tr><td>${esc(paisNombre(c.country, lang))}</td>
        <td class="num">${esc(c.players)}</td>
        <td>${esc(String(c.last || "—").slice(5, 16))}</td></tr>`).join("")}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  const ventanas = [
    ["1 h", act.h1], ["24 h", act.h24], ["7 d", act.d7], ["30 d", act.d30],
  ].map(([k, v]) => `<b>${esc(ent(v))}</b> ${k}`).join(" · ");

  /* [P1#23] The funnel: the question the plan calls "202 of 206 at level 1".
   * Each row is players (distinct truncated hashes) that reached that
   * milestone; the session table is the same thing per session, which is what
   * separates "nobody came" from "they came and left". */
  const fun = r.funnel || {};
  const hitos = fun.milestones || [];
  const maxH = Math.max(1, ...hitos.map((h) => h.players));
  const filasHito = hitos.length
    ? `<table>${hitos.map((h) => `<tr><td>${esc(hitoNombre(h.hito, lang))}
        <span class="n" style="margin-left:6px">${esc(h.hito)}</span></td>
        <td><span class="bar" style="width:${Math.round((h.players / maxH) * 100)}%"></span></td>
        <td class="num">${esc(h.players)}</td><td class="num">${esc(h.times)}</td></tr>`).join("")}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  const se = fun.sessions || {};
  const sesionesBase = Math.max(1, Number(se.sessions) || 0);
  const paso = (etiqueta, v) => `<tr><td>${etiqueta}</td>
      <td><span class="bar" style="width:${Math.round(((Number(v) || 0) / sesionesBase) * 100)}%"></span></td>
      <td class="num">${esc(ent(v))}</td></tr>`;
  const filasSes = Number(se.sessions)
    ? `<table>${paso(tr("rSessions"), se.sessions)}${paso(tr("hCreated"), se.created)}
        ${paso(tr("hCreature"), se.first_creature)}${paso(tr("hDuel"), se.first_duel)}
        ${paso(tr("hLevel"), se.first_level)}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  const respuestas = fun.answers || [];
  const filasResp = respuestas.length
    ? `<table><tr><td>${tr("cZone")}</td><td class="num">${tr("cAnswers")}</td>
         <td class="num">${tr("cPct")}</td><td class="num">${tr("cMs")}</td></tr>
       ${respuestas.map((a) => `<tr><td>${esc(zonaNombre(a.domain, lang))}</td>
        <td class="num">${esc(a.answers)}</td>
        <td class="num">${esc(uno(a.pct_ok))}</td>
        <td class="num">${esc(ent(a.ms))}</td></tr>`).join("")}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  /* [P1#30] Mobile vs desktop: the question this card had to make answerable is
     "how much of the audience arrives on a phone and never gets to fight", so
     the row shows the session count, the share of the total, and how many of
     those sessions reached a fight. */
  const plats = fun.platforms || [];
  const sesionesTodas = Math.max(1, plats.reduce((s, p) => s + (Number(p.sessions) || 0), 0));
  const platoNombre = (p) => {
    const k = String(p.platform || "").trim();
    if (k === "movil") return tr("pMovil");
    if (k === "escritorio") return tr("pDesktop");
    return tr("pNoDevice");
  };
  const filasPlat = plats.length
    ? `<table><tr><td>${tr("pDevice")}</td><td class="num">${tr("rSessions")}</td>
         <td class="num">${tr("pShare")}</td><td class="num">${tr("hCreature")}</td></tr>
       ${plats.map((p) => `<tr><td>${esc(platoNombre(p))}</td>
        <td class="num">${esc(ent(p.sessions))}</td>
        <td class="num">${esc(uno(((Number(p.sessions) || 0) / sesionesTodas) * 100))} %</td>
        <td class="num">${esc(ent(p.first_creature))}</td></tr>`).join("")}</table>`
    : `<div class="n">${tr("noData")}</div>`;

  return `
  <div class="grupo" style="margin-top:34px">${tr("gReino")}</div>
  <div class="grid">
    ${card(tr("rNow"), ent(r.now), tr("nNow"))}
    ${card(tr("rPlayers"), ent(db.players), tr("nPlayers"))}
    ${card(tr("rKnights"), ent(db.knights), tr("nKnights"))}
    ${card(tr("rLevel"), uno(avg.lvl), tr("nLevel"))}
    ${card(tr("rBeaten"), uno(avg.beaten), tr("nBeaten"))}
  </div>
  <div class="fila">
    <div>${titulo(tr("rZone"))}${filasZona}</div>
    <div>${titulo(tr("rLevels"))}${filasNivel}</div>
  </div>
  ${titulo(tr("rDaily"))}${filasDia}
  ${titulo(tr("rCountry"))}${filasPais}
  ${titulo(tr("gEmbudo"))}
  <div class="fila">
    <div>${titulo(tr("rFunnel"))}${filasHito}</div>
    <div>${titulo(tr("rSessions"))}${filasSes}</div>
  </div>
  ${titulo(tr("rAnswers"))}${filasResp}
  <div class="fila">
    <div>${titulo(tr("rPlatform"))}${filasPlat}</div>
    <div>${titulo(tr("rAnswers"))}${filasResp}</div>
  </div>
  <div class="sub" style="margin-top:6px">${tr("nMinutes")}:
    <b>${esc(uno(se.minutes))}</b></div>
  <div class="sub" style="margin-top:18px">
    ${tr("gActive")}: ${ventanas}
    · ${tr("last")}: ${esc(db.last_seen || ae.last_seen || tr("noData"))}
    · ${tr("first")}: ${esc(db.first_seen || ae.first_seen || tr("noData"))}
  </div>
  <div class="sub" style="margin-top:4px">
    exp ${esc(ent(avg.exp))} · hp ${esc(ent(avg.hp))} · coins ${esc(ent(avg.coins))}
    · ${esc(tr("nSaves"))} ${esc(ent(avg.saves))}
  </div>`;
}

function html(out, env) {
  const d = out.data || {};
  const errs = Object.entries((d.rpg && d.rpg.errors) || out.errors || {});
  const lang = out.lang || "es";

  const tr = (key) => {
    const p = T[key] || [key, key];
    return lang === "en" ? p[1] : p[0];
  };

  const card = (label, value, note) => `
    <div class="card"><div class="k">${label}</div>
      <div class="v">${esc(value)}</div><div class="n">${note || ""}</div></div>`;

  const enlace = (code, texto) =>
    `<a${code === lang ? ' class="on"' : ""} href="?k=${encodeURIComponent(env.STATS_KEY || "")}&lang=${code}">${texto}</a>`;

  return new Response(
    `<!doctype html><meta charset="utf-8"><title>CCAR-F · el reino</title>
<meta name="robots" content="noindex,nofollow">
<meta http-equiv="refresh" content="60">
<style>
 :root{color-scheme:light dark}
 body{font:15px/1.5 ui-sans-serif,system-ui,-apple-system,sans-serif;
      margin:0 auto;padding:28px;max-width:900px;
      background:#f6f4ef;color:#1a2b47}
 header{display:flex;align-items:baseline;justify-content:space-between;gap:14px}
 h1{font:600 20px/1.2 ui-monospace,SFMono-Regular,Menlo,monospace;margin:0 0 4px}
 .lang{display:flex;gap:10px;font:600 11px/1 ui-monospace,SFMono-Regular,Menlo,monospace;
       letter-spacing:.12em;white-space:nowrap}
 .lang a{color:#8a8578;text-decoration:none;padding-bottom:3px;border-bottom:1px solid transparent}
 .lang a.on{color:#1a2b47;border-bottom-color:#c8412f}
 .sub{color:#6b6b6b;font-size:13px;margin-bottom:22px}
 .grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin-bottom:26px}
 @media(max-width:780px){ .grid{grid-template-columns:repeat(3,minmax(0,1fr))} }
 @media(max-width:520px){ .grid{grid-template-columns:repeat(2,minmax(0,1fr))} }
 .fila{display:grid;grid-template-columns:3fr 2fr;gap:12px;align-items:start}
 @media(max-width:780px){ .fila{grid-template-columns:1fr} }
 .card{background:#fffefb;border:1px solid #e2ddd2;border-radius:10px;padding:14px 16px}
 .k{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#8a8578;
    min-height:2.6em;display:-webkit-box;-webkit-box-orient:vertical;
    -webkit-line-clamp:2;overflow:hidden}
 .grupo{font:600 12px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;
        letter-spacing:.12em;text-transform:uppercase;color:#8a8578;
        margin:0 0 9px;display:flex;align-items:center;gap:10px}
 .grupo:after{content:"";flex:1;height:1px;background:#e2ddd2}
 .v{font:600 30px/1.1 ui-monospace,SFMono-Regular,Menlo,monospace;margin:6px 0 2px;white-space:nowrap}
 .n{font-size:12px;color:#8a8578}
 table{border-collapse:collapse;width:100%;max-width:640px}
 td{padding:5px 10px 5px 0;font-size:13px;border-bottom:1px solid #eee9df}
 .num{text-align:right;font-variant-numeric:tabular-nums}
 .bar{display:block;height:9px;background:#c8412f;border-radius:5px;min-width:2px}
 .err{margin-top:20px;padding:10px 12px;border-left:3px solid #c8412f;background:#fdf0ee;
      font:12px/1.5 ui-monospace,monospace;white-space:pre-wrap}
 @media (prefers-color-scheme:dark){
   body{background:#121418;color:#dfe7f5}
   .card{background:#191c21;border-color:#2b3038}
   .k,.n,.sub{color:#8b94a5} td{border-color:#242a31}
   .lang a.on{color:#dfe7f5}
   .bar{background:#e8736a} .err{background:#241f14;border-color:#e8736a;color:#e6c48a}
 }
</style>
<header>
  <h1>CCAR-F · el reino</h1>
  <nav class="lang">${enlace("es", "ES")}${enlace("en", "EN")}</nav>
</header>
<div class="sub">${tr("subReino")} · <code>${DATASET}</code></div>
${rpgHtml(d.rpg, tr, card, esc, lang)}
${errs.length ? `<div class="err">${esc(errs.map(([k, v]) => `${k}: ${v}`).join("\n"))}</div>` : ""}`,
    {
      headers: {
        "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store",
        "x-robots-tag": "noindex",
      },
    }
  );
}

/* --------------------------------------------------------------- /reino --- */
/** [P0#7] Other browsers render player names as HTML (the fight log and the
 *  duel result use innerHTML), so a hostile name would execute there. Only
 *  letters, digits, spaces and the Spanish accent set survive; anything else
 *  becomes a space, whitespace collapses and the name is trimmed. */
const NOMBRE_VALIDO_RE = /[^a-zA-Z0-9 áéíóúñÁÉÍÓÚÑ]/g;
function sanearNombre(v, max) {
  return (String(v ?? "")
    .replace(NOMBRE_VALIDO_RE, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, max));
}
const NOMBRE_MAX = 18;

/** The saved name travels inside the payload blob of PUT /p/<code>: D1 serves
 *  it back to sessions (and any other surface reading the row), so it is
 *  cleaned at the door. Only the partidas side carries a player name. */
function sanearNombreEnSave(ns, p) {
  if (ns !== "p" || !p || typeof p !== "object" || typeof p.nombre !== "string") return;
  p.nombre = sanearNombre(p.nombre, NOMBRE_MAX) || "errante";
}

/**
 * Presence: one room for the whole world. You join with a WebSocket and
 * the object only relays positions to the others. It doesn't touch KV and it
 * doesn't store the code: the claim lives under the presence id (sha256 of
 * the code, 8 hex), never beside it.
 *
 *   GET /reino/<zona>  (Upgrade: websocket)   -> 101
 *     ?n=nombre&p=personaje&a=altura&px=&pz=&r=&hp=&lvl=     (display only)
 *
 *   1. Authentication is the FIRST message of every connection:
 *        {"t":"hola","c":<code>,"tok":"...?"}
 *      `c` is the save code — the identity; it does not ride the query
 *      ([P0#17]), and only this message proves it. `tok` is the proof the
 *      object minted when that code first claimed its avatar; the client
 *      keeps it in localStorage, never in the save ([P0#18]). Before the
 *      hola the socket is a nobody: no id, nothing received, nothing
 *      relayed, never counted.
 *   2. Proof granted: the object answers {"t":"yo",id[,"tok"]} (tok only when
 *      it minted a new one), sends the roster and relays positions. Voice
 *      ("activo") belongs to the newest PROVEN socket of each identity, so a
 *      second connection that only knows the code stays mute.
 *   3. An empty token only claims the identity when no proven socket is
 *      around and the claim is older than KEEP_MS (default 60 s), which is
 *      what lets a page reload (token in hand) and a fresh browser (no token
 *      yet) coexist with a live claim.
 *   4. Closures, one uniform reason per class ([P0#17]+[P0#18]): 4003
 *      "who are you" — the first user message is not a parseable hola or the
 *      code is missing/malformed; 4001 "presence-token" — a well-formed hola
 *      that did not prove possession (wrong token, or tokenless while the
 *      identity is claimed/kept); 4001 "presence-hola" — ten seconds without
 *      any hola. Neither 4003 nor 4001 reveals whether a code exists.
 *
 *   client messages: {"t":"pos",...} presence, and the duel verbs:
 *     {"t":"reto","to":id}    challenges a player; the object records it
 *                             (host, guest, expiry) and relays {"t":"reto","de":...}
 *                             A rival must be in the SAME ZONE and within the
 *                             level window (MATCH_LVL); anything else never
 *                             leaves the object.
 *     {"t":"reto","n":nombre} the same challenge by TYPED NAME ([P1#37]): the
 *                             object resolves the name itself, so by-name
 *                             discovery never hands out a roster
 *     {"t":"acepta","to":id}  accepts; it only starts a duel over a live reto
 *                             record of that pair (one reto, one duel),
 *                             otherwise the sender gets {"t":"retoMal","de":...}
 *     {"t":"resp"|"timeout","d":duel,...} answers of the duel in course
 *   server messages: {"t":"join"|"pos"|"bye","z",...}, {"t":"cerca","n"},
 *     {"t":"reto",...}, {"t":"retoNo"}, {"t":"retoMal",...},
 *     {"t":"duelo",seed,host,guest,...}, {"t":"ronda",...}
 * `pos` carries the zone the player stands in (the HUD's "N nearby" is a
 * count of proven identities in that zone, [P1#37]); {"t":"cerca","n"} is
 * that number and carries nothing else — no ids, no positions — so discovery
 * exposes nothing the room did not already show. {"t":"retoNo"} is the one
 * uniform refusal (unknown name, wrong level, another zone): it never says
 * which, so the object is not an oracle for who is online.
 * The ids are ephemeral (8 hex per code): two strangers see each other
 * knowing nothing about the other beyond the name they typed.
 *
 * Limits (P0#17): a client message is at most WS_MAX_BYTES (anything over
 * closes 1009) and the allowed rate is a token bucket (WS_BURST up front,
 * WS_POR_SEG refilled per second); messages while the bucket is empty are
 * dropped, and WS_DROP_LIMIT drops in a row close the socket with 4008.
 */

/* Socket limits for the realm. A real client sends pos five times a second
 * (~90 bytes a frame) and duels add a few tiny frames; both limits sit far
 * above anything legitimate. */
const WS_MAX_BYTES = 4096;
const WS_BURST = 30;            // messages a socket may send at once
const WS_POR_SEG = 20;          // tokens refilled per second
const WS_DROP_LIMIT = 60;       // drops in a row -> 4008

/* How long a challenge stays open for its `acepta`. The client affordance is
   8s (the countdown the guest sees); the server keeps a margin for slow links,
   and past this the challenge can't start a duel. */
const RETO_TTL_MS = 15 * 1000;

/* Discovery ([P1#37]): the level window of a challenge. The kingdom has five
   levels, so "level-matched" is the same level or the one next to it: a
   brand-new aspirant never faces a level-5 knight, and the window is wide
   enough that a lone player still finds a rival on a quiet server. */
const MATCH_LVL = 1;

function retoKey(host, guest) {
  return host + "|" + guest;
}

/** Level of a proven socket, clamped to the game's 1..5. */
function nivelSock(a) {
  const n = Math.round(Number(a && a.lvl));
  return Number.isFinite(n) ? Math.max(1, Math.min(5, n)) : 1;
}

/** The zone (domain id) a proven socket stands in. The client sends it with
 *  every pos; the handshake carries it as a first hint. */
function zonaSock(a) {
  const n = Math.round(Number(a && a.z));
  return Number.isFinite(n) ? n : 0;
}

/** Names are compared the way a player types them: case and stray spaces are
 *  not identity (the id is). */
function nombreClave(s) {
  return String(s == null ? "" : s).toLowerCase().replace(/\s+/g, " ").trim().slice(0, NOMBRE_MAX);
}

export class Reino {
  constructor(state, env) {
    this.state = state;
    this.env = env;
  }

  /** How long a claim survives with nobody around proving it ([P0#18]).
   *  Short on purpose: it bounds the window a thief would need to race a
   *  page reload, and any legit client proves itself with its token
   *  regardless of it. */
  keep() {
    const n = Number(this.env && this.env.KEEP_MS);
    return n > 0 ? n : 60000;
  }

  /** Any proven socket already carrying this identity (hibernated count). */
  probado(id) {
    for (const w of this.state.getWebSockets()) {
      const b = w.deserializeAttachment() || {};
      if (b.pr && b.id === id) return true;
    }
    return false;
  }

  /** The newest connection of each code is the one that counts. That way two
   *  open tabs don't fight or draw the same player twice. Voice only exists
   *  for proven sockets: identity first, freshness after ([P0#18]). */
  activo(ws) {
    const a = ws.deserializeAttachment() || {};
    if (!a.pr || !a.id) return false;
    let max = -1;
    for (const w of this.state.getWebSockets()) {
      const b = w.deserializeAttachment() || {};
      if (b.pr && b.id === a.id && (b.born || 0) > max) max = b.born || 0;
    }
    return (a.born || 0) >= max;
  }

  /** Most recent PROVEN socket of an id (the one in charge). */
  sock(id) {
    let best = null, born = -1;
    for (const ws of this.state.getWebSockets()) {
      const a = ws.deserializeAttachment() || {};
      if (a.pr && a.id === id && (a.born || 0) > born) { born = a.born || 0; best = ws; }
    }
    return best;
  }

  /** The room's census: one entry per proven identity (the newest socket, the
   *  same rule voice follows), with the zone, the level and the name it
   *  presents. `excluir` leaves a socket out — a departing one must not count
   *  itself while the others are being told ([P1#37]). */
  censo(excluir) {
    const m = new Map();
    for (const ws of this.state.getWebSockets()) {
      if (excluir && ws === excluir) continue;
      const a = ws.deserializeAttachment() || {};
      if (!a.pr || !a.id) continue;
      const prev = m.get(a.id);
      if (prev && (prev.born || 0) >= (a.born || 0)) continue;
      m.set(a.id, {
        id: a.id, z: zonaSock(a), lvl: nivelSock(a),
        nombre: a.nombre || "", born: a.born || 0,
      });
    }
    return m;
  }

  /** How many OTHER proven players stand in my zone. The neighbourhood is the
   *  zone (a domain), not a distance: it needs no coordinates, so the number
   *  can be told without telling where anybody is. */
  cerca(id, censo) {
    const c = censo || this.censo();
    const yo = c.get(id);
    if (!yo) return 0;
    let n = 0;
    for (const [otro, v] of c) if (otro !== id && v.z === yo.z) n++;
    return n;
  }

  /** Push {"t":"cerca","n"} to every proven socket whose number changed:
   *  somebody arrived, left or walked into another zone. It is never called
   *  per pos frame, so the count costs the room nothing in steady state. */
  avisarCerca(excluir) {
    const c = this.censo(excluir);
    for (const ws of this.state.getWebSockets()) {
      if (excluir && ws === excluir) continue;
      const a = ws.deserializeAttachment() || {};
      if (!a.pr || !a.id) continue;
      const n = this.cerca(a.id, c);
      if (a.cerca === n) continue;            // the screen already shows it
      ws.serializeAttachment({ ...a, cerca: n });
      try { ws.send(JSON.stringify({ t: "cerca", n })); } catch (e) {}
    }
  }

  /** The one uniform refusal of a challenge ([P1#37]): a name nobody carries,
  *  a level out of the window and a player in another zone answer the same
  *  bytes, so the room never confirms who is online. */
  retoCiego(ws) {
    try { ws.send(JSON.stringify({ t: "retoNo" })); } catch (e) {}
  }

  /** Resolve a TYPED NAME to a rival: in my zone (you challenge who stands
   *  beside you), comparable level (matchmaking) and never myself. Two
   *  players may type the same name — ids are the identity — and then the
   *  newest proven socket wins, the rule voice already follows. */
  porNombre(nombre, yo, censo) {
    const clave = nombreClave(nombre);
    if (!clave) return null;
    const c = censo || this.censo();
    const mio = c.get(yo.id);
    if (!mio) return null;
    const nivel = nivelSock(yo);
    let best = null;
    for (const [id, v] of c) {
      if (id === yo.id) continue;
      if (v.z !== mio.z) continue;
      if (nombreClave(v.nombre) !== clave) continue;
      if (Math.abs(v.lvl - nivel) > MATCH_LVL) continue;
      if (!best || v.born > best.born) best = { id, born: v.born };
    }
    return best ? best.id : null;
  }

  /** Ghost guard: an accepted socket that never proves anything is cut,
   *  whatever it is (an old client, a scanner holding a socket open). */
  temporizar(ws, ms) {
    this._reloj = this._reloj || new Map();
    this.quitarTemporizador(ws);
    const t = setTimeout(() => {
      this._reloj.delete(ws);
      const a = ws.deserializeAttachment() || {};
      if (!a.pr) {
        try { ws.close(4001, "presence-hola"); } catch (e) {}
      }
    }, ms);
    this._reloj.set(ws, t);
  }

  quitarTemporizador(ws) {
    if (!this._reloj) return;
    const t = this._reloj.get(ws);
    if (t) { clearTimeout(t); this._reloj.delete(ws); }
  }

  /** Proof of possession ([P0#18]) over the identity from the message
   *  ([P0#17]): the first hola, {"t":"hola","c":<code>,"tok":<token?>}. The
   *  token is what the object minted when this code first claimed the room;
   *  presenting it re-proves (and a claim older than KEEP_MS frees the
   *  identity for a fresh browser). A hola whose code isn't a code closes
   *  4003; a well-formed one that does not prove closes with 4001: knowing
   *  the code alone no longer gives you the avatar of whoever is playing. */
  async probar(ws, a, d) {
    if (a.pr) return;                     // already proven: later holas do nothing
    this.quitarTemporizador(ws);
    // The identity is carried by the message itself ([P0#17]) and the claim
    // lives under the presence id (sha256 of the code, 8 hex), never beside it.
    const codigo = String(d.c ?? "").toUpperCase();
    if (!CODE_RE.test(codigo)) return this.cortar(ws, 4003, "who are you");
    const id = (await hashCode(codigo)).slice(0, 8);
    const tok = typeof d.tok === "string" ? d.tok.slice(0, 64) : "";
    let granted = null;
    try {
      // one decision at a time: two tokenless hellos must not both mint
      await this.state.blockConcurrencyWhile(async () => {
        const key = "c:" + id;
        const st = (await this.state.storage.get(key)) || null;
        const now = Date.now();
        if (tok) {
          if (st && (tok === st.sec || (st.old || []).includes(tok))) {
            st.sec = tok;                       // proof, or reclaim of a past secret
            st.old = (st.old || []).filter((x) => x !== tok);
            st.last = now;
            await this.state.storage.put(key, st);
            granted = {};
          }
        } else {
          const libre = !st || now - (st.last || 0) > this.keep();
          if (libre && !this.probado(id)) {
            const nuevo = crypto.randomUUID().replace(/-/g, "");
            await this.state.storage.put(key, {
              sec: nuevo,
              old: st ? [st.sec].concat(st.old || []).slice(0, 3) : [],
              last: now,
            });
            granted = { tok: nuevo };
          }
        }
      });
    } catch (e) {
      granted = null;              // storage hiccup: fail closed
    }
    if (!granted) {
      try { ws.close(4001, "presence-token"); } catch (e) {}
      return;
    }
    const na = { ...a, id, pr: 1 };       // id and proof land together
    ws.serializeAttachment(na);
    try {
      ws.send(JSON.stringify(
        granted.tok ? { t: "yo", id, tok: granted.tok } : { t: "yo", id }
      ));
    } catch (e) {}
    // the room as it stands: proven members only
    for (const w of this.state.getWebSockets()) {
      if (w === ws) continue;
      const b = w.deserializeAttachment();
      if (b && b.pr && b.id) {
        const wire = { ...b };
        delete wire.pr;
        delete wire.cerca;              // our own count is ours, not part of who is here
        try { ws.send(JSON.stringify({ t: "join", ...wire })); } catch (e) {}
      }
    }
    const mio = { ...na };
    delete mio.cerca;
    this.difundir({ t: "join", ...mio, pr: undefined }, ws);
    this.avisarCerca();               // the neighbourhood just grew ([P1#37])
  }

  /** Duel state. The in-memory map is the play state; a minimal registry row
   *  (duelo:*) lives in durable storage so expiry and leaves can still close a
   *  duel even if the object hibernates mid-duel. */
  duelos() {
    if (!this._d) this._d = new Map();
    return this._d;
  }

  /** Challenges waiting for their `acepta`, keyed host|guest. This is what
   *  makes a duel consensual: without a live record here nobody can start
   *  one. Like the duels, they live in memory — a reto expires in seconds. */
  retos() {
    if (!this._c) this._c = new Map();
    return this._c;
  }

  /** The live challenge <host> threw at <guest>, or null. Expired records
   *  are pruned here, so age alone closes the door. */
  retoVivo(host, guest) {
    const key = retoKey(host, guest);
    const r = this.retos().get(key);
    if (!r) return null;
    if (r.exp <= Date.now()) {
      this.retos().delete(key);
      return null;
    }
    return r;
  }

  /** Damage of one round and the resulting health. A hit deals 10 to the
   *  rival; a miss costs 5 to yourself. The server decides, not the client. */
  ronda(duelo, r, ok) {
    if (!duelo.ok[r]) duelo.ok[r] = {};
    duelo.ok[r][ok.id] = ok.acierto ? 1 : 0;
    const [h, g] = [duelo.host, duelo.guest];
    if (duelo.ok[r][h] === undefined || duelo.ok[r][g] === undefined) return null;
    const ah = duelo.ok[r][h], ag = duelo.ok[r][g];
    if (ah) duelo.vida[g] -= 10;
    else duelo.vida[h] -= 5;
    if (ag) duelo.vida[h] -= 10;
    else duelo.vida[g] -= 5;
    duelo.vida[h] = Math.max(0, duelo.vida[h]);
    duelo.vida[g] = Math.max(0, duelo.vida[g]);
    return { r, okHost: ah, okGuest: ag, vida: { ...duelo.vida } };
  }

  difundir(msg, excepto) {
    const s = typeof msg === "string" ? msg : JSON.stringify(msg);
    for (const ws of this.state.getWebSockets()) {
      if (ws === excepto) continue;
      const a = ws.deserializeAttachment() || {};
      if (!a.pr) continue;           // unproven sockets receive nothing ([P0#18])
      try {
        ws.send(s);
      } catch (e) {}
    }
  }

  /** Expiry clock. Every live duel is re-armed when it is created and after
   *  each completed round; the durable registry rows carry the deadline. */
  dueloArma(duelo) {
    duelo.vence = Date.now() + DUELO_VENCIMIENTO;
    this.state.storage.put(`duelo:${duelo.id}`, { host: duelo.host, guest: duelo.guest, vence: duelo.vence });
    this.alarmasDuelo();
  }

  dueloBorrar(id) {
    this.duelos().delete(id);
    this.state.storage.delete(`duelo:${id}`);
    this.alarmasDuelo();
  }

  async alarmasDuelo() {
    let proxima = 0;
    for (const [, v] of await this.state.storage.list({ prefix: "duelo:" })) {
      if (v.vence && (!proxima || v.vence < proxima)) proxima = v.vence;
    }
    if (proxima) await this.state.setAlarm(proxima);
  }

  /** The referee's safety net: a duel nobody advanced within the window ends in
   *  a draw, both seats receive the closure even if the object hibernated. */
  async alarm() {
    const ahora = Date.now();
    for (const [k, v] of await this.state.storage.list({ prefix: "duelo:" })) {
      if (v.vence > ahora) continue;
      await this.state.storage.delete(k);
      const id = k.slice("duelo:".length);
      const duelo = this.duelos().get(id);
      if (duelo && duelo.fin) continue;       // resolved while we were asleep
      if (duelo) this.duelos().delete(id);
      this.difundirDuello({ t: "fin", d: id, fin: { ganador: "empate", vida: duelo ? { ...duelo.vida } : null } }, [v.host, v.guest]);
    }
    await this.alarmasDuelo();
  }

  /** A player who truly leaves abandons every live duel: the remaining seat
   *  keeps the win. The registry covers duels the object forgot on hibernation. */
  async abandonaDuelos(id) {
    for (const [k, v] of await this.state.storage.list({ prefix: "duelo:" })) {
      if (v.host !== id && v.guest !== id) continue;
      const did = k.slice("duelo:".length);
      const duelo = this.duelos().get(did);
      await this.state.storage.delete(k);
      if (duelo && duelo.fin) continue;
      if (duelo) this.duelos().delete(did);
      const otro = v.host === id ? v.guest : v.host;
      this.difundirDuello({ t: "fin", d: did, fin: { ganador: otro, vida: duelo ? { ...duelo.vida } : null, exp: 60, coins: 5 } }, [v.host, v.guest]);
    }
  }

  async fetch(request) {
    // the room count counts proven sockets only: a socket that opened but
    // never proved a code isn't "in" (the panel's live number stays honest)
    if ((request.headers.get("Upgrade") || "").toLowerCase() !== "websocket") {
      let enJuego = 0;
      for (const w of this.state.getWebSockets()) {
        const a = w.deserializeAttachment();
        if (a && a.id) enJuego++;
      }
      return json({ en_la_zona: enJuego });
    }
    const url = new URL(request.url);
    const q = (k, max) => String(url.searchParams.get(k) || "").slice(0, max);
    const num = (k, def) => {
      const v = Number(url.searchParams.get(k));
      return Number.isFinite(v) ? v : def;
    };

    const [client, server] = Object.values(new WebSocketPair());
    this.state.acceptWebSocket(server);

    // The code does not ride the query (P0#17): it arrives in the first
    // message, {"t":"hola","c":<code>,"tok":<token?>}, and only then the
    // socket gets an id — the same person in two tabs (or reloading) is one
    // avatar, not two, and the claim/proof rides it ([P0#18]). Until the
    // proof the socket is a nobody: it says nothing, is sent nothing, and is
    // not relayed the room. The display fields still ride the handshake —
    // they are not secrets (the name is sanitized at promotion, P0#7) — and
    // they are stored here for the hola step to pick them up.
    const yo = {
      born: Date.now() * 1000 + Math.floor(Math.random() * 999),
      nombre: sanearNombre(q("n"), NOMBRE_MAX) || "errante",
      personaje: q("p", 12) || "knight",
      altura: q("a", 6) || "medio",
      px: num("px", 0),
      pz: num("pz", 0),
      r: num("r", 0),
      hp: num("hp", 0),
      lvl: num("lvl", 1),
      z: num("z", 0),               // the zone the player stands in ([P1#37])
      pr: 0,
    };
    server.serializeAttachment(yo);
    this.temporizar(server, 10000);   // ten seconds without a hola: old client or scanner ([P0#18])

    return new Response(null, { status: 101, webSocket: client });
  }

  /** Message-rate control per socket: a token bucket (WS_BURST up front,
   *  WS_POR_SEG refilled per second) lets normal traffic through, drops
   *  what a flood sends, and closes a socket that keeps pumping (4008).
   *  The buckets live in a Map keyed by the socket; webSocketClose prunes. */
  manguera(ws) {
    if (!this._tr) this._tr = new Map();
    const now = Date.now();
    let tb = this._tr.get(ws);
    if (!tb) {
      this._tr.set(ws, { t: now, n: WS_BURST - 1, x: 0 });
      return true;
    }
    tb.n = Math.min(WS_BURST, tb.n + ((now - tb.t) / 1000) * WS_POR_SEG);
    tb.t = now;
    if (tb.dead) return false;         // closed for abuse: it stays closed
    if (tb.n < 1) {
      if (++tb.x > WS_DROP_LIMIT) {
        tb.dead = true;                // no fresh bucket behind ws.close()
        this.cortar(ws, 4008, "flood");
      }
      return false;
    }
    tb.n -= 1;
    tb.x = 0;
    return true;
  }

  /** Close and swallow the runtime's complaint (the socket may be gone). */
  cortar(ws, code, reason) {
    try {
      ws.close(code, reason);
    } catch (e) {}
  }

  async webSocketMessage(ws, raw) {
    // limit: no client message is ever big — oversized means hostile
    const size = typeof raw === "string" ? raw.length : (raw && raw.byteLength) || 0;
    if (size > WS_MAX_BYTES) return this.cortar(ws, 1009, "too big");
    // limit: past the token bucket the message is never acted on or relayed
    if (!this.manguera(ws)) return;

    const a = ws.deserializeAttachment() || {};
    let d = null;
    try { d = JSON.parse(raw); } catch (e) {}

    // auth ([P0#17]+[P0#18]): before the proof the ONLY legal message is the
    // first hola, {"t":"hola","c":<code>,"tok":<token?>}. The shape — some
    // other message, or a code that isn't one — closes 4003 (one uniform
    // reason, no existence oracle); a well-formed hola goes to the mint /
    // verify gate, where failing to prove closes with the 4001 class ([P0#18]).
    if (!a.id) {
      if (d && d.t === "hola") return this.probar(ws, a, d);
      return this.cortar(ws, 4003, "who are you");
    }
    if (!d) return;
    if (d.t !== "pos") return this.dueloMsg(ws, a, d);

    const px = Number(d.px), pz = Number(d.pz);
    if (!Number.isFinite(px) || !Number.isFinite(pz)) return;
    const r = Number(d.r) || 0, hp = Number(d.hp) || 0, lvl = Number(d.lvl) || 1;
    // an old client sends no zone: keep the last one it told us about
    const zr = Number(d.z);
    const z = (d.z !== null && d.z !== "" && Number.isFinite(zr)) ? Math.round(zr) : zonaSock(a);

    ws.serializeAttachment({ ...a, px, pz, r, hp, lvl, z });
    if (!this.activo(ws)) return;      // old tab of the same code: it doesn't speak
    this.difundir({ t: "pos", id: a.id, px, pz, r, hp, lvl, z }, ws);
    // walking into another zone changes who is around: tell the room once
    if (z !== zonaSock(a)) this.avisarCerca();
  }

  /** Challenges, answers and result. The server keeps track of health:
   *  it pays the EXP reward, so it can't be faked from the client. */
  dueloMsg(ws, a, d) {
    const aId = String(d.to || "").slice(0, 12);
    if (d.t === "reto") {
      // Discovery ([P1#37]): a challenge is by id (the avatar in front of
      // you) or by TYPED NAME (resolved here, never handed out as a roster).
      // Either way the rival has to stand in the same zone and inside the
      // level window; everything else gets the one uniform refusal.
      const censo = this.censo();
      const yo = { id: a.id, lvl: nivelSock(a) };
      let destino = null;
      if (d.n) {
        destino = this.porNombre(d.n, yo, censo);
      } else if (aId && aId !== a.id) {
        const otro = censo.get(aId), mio = censo.get(a.id);
        if (otro && mio && otro.z === mio.z && Math.abs(otro.lvl - mio.lvl) <= MATCH_LVL) destino = aId;
      }
      if (!destino) return this.retoCiego(ws);
      const dst = this.sock(destino);
      if (!dst) return this.retoCiego(ws);
      this.retos().set(retoKey(a.id, destino),
        { host: a.id, guest: destino, exp: Date.now() + RETO_TTL_MS });
      try { dst.send(JSON.stringify({ t: "reto", de: a.id, nombre: a.nombre })); } catch (e) {}
      return;
    }
    if (d.t === "acepta") {
      if (!aId || aId === a.id) return;
      // Consent gate: a duel starts only over a live challenge aimed from
      // <aId> (host) to this sender (guest). A reto expired, consumed or
      // never thrown leaves no duel — and a retoMal for the sender.
      if (!this.retoVivo(aId, a.id)) {
        const dst = this.sock(a.id);
        try { dst.send(JSON.stringify({ t: "retoMal", de: aId })); } catch (e) {}
        return;
      }
      const host = this.sock(aId);
      if (!host) return;
      const ha = host.deserializeAttachment() || {};
      const id = crypto.randomUUID().slice(0, 8);
      const duelo = {
        id, host: aId, guest: a.id, ronda: 0, ok: {},
        vida: { [aId]: 100, [a.id]: 100 },
        nombres: { [aId]: ha.nombre || "rival", [a.id]: a.nombre || "rival" },
        seed: Math.floor(Math.random() * 1e9),
      };
      this.retos().delete(retoKey(aId, a.id));   // one reto, one duel
      this.duelos().set(id, duelo);
      this.dueloArma(duelo);
      const msg = { t: "duelo", d: id, seed: duelo.seed, host: duelo.host, guest: duelo.guest,
                    rondas: 5, nombres: duelo.nombres, vida: duelo.vida };
      for (const s2 of [host, this.sock(a.id)]) {
        if (s2) try { s2.send(JSON.stringify(msg)); } catch (e) {}
      }
      return;
    }
    if (d.t === "abandona") {
      // the client conceded (Escape); the remaining seat keeps the win
      const duelo = this.duelos().get(String(d.d || ""));
      if (!duelo || duelo.fin) return;
      const fin = { ganador: duelo.host === a.id ? duelo.guest : duelo.host,
                    vida: { ...duelo.vida }, exp: 60, coins: 5 };
      this.dueloBorrar(duelo.id);
      this.difundirDuello({ t: "fin", d: duelo.id, fin }, [duelo.host, duelo.guest]);
      return;
    }
    if (d.t === "resp" || d.t === "timeout") {
      const duelo = this.duelos().get(String(d.d || ""));
      if (!duelo || duelo.fin) return;
      const r = Number(d.r);
      if (!Number.isFinite(r) || r !== duelo.ronda) return;
      const res = this.ronda(duelo, r, { id: a.id, acierto: d.t === "resp" && d.ok === 1 });
      if (!res) return;                        // the other one is missing; its answer is awaited
      const [h, g] = [duelo.host, duelo.guest];
      const fin = duelo.vida[h] <= 0 || duelo.vida[g] <= 0 || r >= 4;
      const out = { t: "ronda", d: duelo.id, ...res, ronda: r };
      if (fin) {
        duelo.fin = true;
        const ganador = duelo.vida[h] === duelo.vida[g] ? "empate"
          : duelo.vida[h] > duelo.vida[g] ? h : g;
        out.fin = { ganador, vida: { ...duelo.vida }, exp: 60, coins: 5 };
        this.dueloBorrar(duelo.id);
      } else {
        duelo.ronda = r + 1;
        this.dueloArma(duelo);
      }
      this.difundirDuello(out, [h, g]);
      return;
    }
  }

  difundirDuello(msg, ids) {
    const s = JSON.stringify(msg);
    for (const id of ids) {
      const ws = this.sock(id);
      if (ws) try { ws.send(s); } catch (e) {}
    }
  }

  olvidar(ws) {
    this.quitarTemporizador(ws);
    const a = ws.deserializeAttachment() || {};
    if (!a.pr || !a.id) return;          // a ghost never was here to forget
    for (const w of this.state.getWebSockets()) {
      if (w === ws) continue;
      const b = w.deserializeAttachment() || {};
      if (b.pr && b.id === a.id) return; // that person is still in through another tab
    }
    this.difundir({ t: "bye", id: a.id }, ws);
    this.abandonaDuelos(a.id);
    this.avisarCerca(ws);               // the neighbourhood shrank ([P1#37])
  }

  async webSocketClose(ws, code, reason) {
    this.olvidar(ws);
    if (this._tr) this._tr.delete(ws);   // drop the rate bucket with the socket
    try {
      ws.close(code === 1005 ? 1000 : code, reason);
    } catch (e) {}
  }

  async webSocketError(ws) {
    this.olvidar(ws);
  }
}

/* ---------------------------------------------------------------- storage --- */

/* The kingdom saves to D1 (database ccarf-rpg, table partidas). 100,000 rows
 * written a day on the free plan, against the 1,000 daily KV writes shared by
 * the whole account.
 *
 * While the migration lasts, KV is still read if the row doesn't exist yet, and
 * whatever is served from there is copied to D1 on the spot.
 */

const ESQL = {
  p: {
    leer: "SELECT rev, ts, payload FROM partidas WHERE code = ?",
    insert: "INSERT INTO partidas(code, rev, ts, payload) VALUES(?1, 1, ?2, ?3)",
    update: "UPDATE partidas SET rev = rev + 1, ts = ?1, payload = ?2 WHERE code = ?3 AND rev = ?4",
    copiar: "INSERT INTO partidas(code, rev, ts, payload) VALUES(?1, ?2, ?3, ?4) ON CONFLICT(code) DO NOTHING",
    copiarGana: "INSERT INTO partidas(code, rev, ts, payload) VALUES(?1, ?2, ?3, ?4) " +
      "ON CONFLICT(code) DO UPDATE SET rev = excluded.rev, ts = excluded.ts, payload = excluded.payload " +
      "WHERE excluded.rev > partidas.rev",
    podarViejos: "DELETE FROM partidas WHERE ts < ?1",
    // recovery tokens: a single-use carrier from the device that holds the
    // code to the device that does not (migrations/0002_handoffs.sql)
    mintHandoff: "INSERT INTO handoffs(token, code, ts, exp, used) VALUES(?1, ?2, ?3, ?4, NULL)",
    readHandoff: "SELECT code, exp, used FROM handoffs WHERE token = ?",
    useHandoff: "UPDATE handoffs SET used = ?1 WHERE token = ?2 AND used IS NULL AND exp > ?1",
    lastHandoff: "SELECT ts FROM handoffs WHERE code = ? ORDER BY ts DESC LIMIT 1",
    purgeHandoff: "DELETE FROM handoffs WHERE exp < ?1",
  },
  reto: {
    leerDias: "SELECT dia FROM retos_diarios WHERE code = ?1 ORDER BY dia DESC LIMIT ?2",
    marcar: "INSERT INTO retos_diarios(code, dia, ts) VALUES(?1, ?2, ?3) ON CONFLICT(code, dia) DO NOTHING",
  },
};

/* ------------------------------------------------ reto diario (P1#36) --- */
/* The only state the daily challenge keeps on the server: which UTC days a
 * player has completed. The challenge itself (its five questions) is derived
 * on the client from the day, so everyone gets the same one and nothing has
 * to be stored for it.
 *
 * The day is always the server's. A player who moves the system clock sees
 * another day's questions — that is how the deterministic seed is meant to
 * work — but cannot make them count: a completion claimed for any day but
 * today is refused. Completing the same day twice is idempotent (nueva:false)
 * and leaves the streak untouched. */

const RETO_DIAS = 400;      // past days read for the streak walk

/** YYYY-MM-DD in UTC. The calendar day of the game is UTC on purpose: it is
 *  the only boundary every player shares. */
export function diaUTC(ms) {
  return new Date(Number(ms) || 0).toISOString().slice(0, 10);
}

/** A YYYY-MM-DD string moved by n days, in UTC. */
function diaMas(dia, n) {
  const t = Date.parse(dia + "T00:00:00Z");
  if (!Number.isFinite(t)) return "";
  return diaUTC(t + n * 86400000);
}

/** Consecutive days ending today — or ending yesterday while today is still
 *  pending, so the run is "alive" until the day is over. */
export function rachaDe(dias, hoy) {
  const set = new Set(Array.isArray(dias) ? dias : []);
  let cursor = set.has(hoy) ? hoy : diaMas(hoy, -1);
  let n = 0;
  while (cursor && set.has(cursor)) { n++; cursor = diaMas(cursor, -1); }
  return n;
}

/** GET /reto/<code> -> {dia, hecho, racha, ayer}
 *  POST /reto/<code> {dia} -> {dia, hecho:true, nueva, racha} | 409 {error:"dia", dia} */
async function retoRoute(request, env, ctx, code) {
  const db = env.RPG_DB || null;
  if (!db) return json({ error: "sin almacen" }, 503);
  if (request.method !== "GET" && request.method !== "POST") {
    return json({ error: "method not allowed" }, 405);
  }
  const hoy = diaUTC(Date.now());
  const leerDias = async () => {
    const r = await db.prepare(ESQL.reto.leerDias).bind(code, RETO_DIAS).all();
    const filas = (r && r.results) || [];
    return filas.map((f) => String(f.dia || "")).filter(Boolean);
  };

  if (request.method === "GET") {
    const dias = await leerDias();
    return json({ dia: hoy, hecho: dias.includes(hoy), racha: rachaDe(dias, hoy), ayer: dias[0] || "" });
  }

  let body = null;
  try { body = await request.json(); } catch (e) {}
  const dia = body && typeof body.dia === "string" ? body.dia : "";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dia)) return json({ error: "dia" }, 400);
  if (dia !== hoy) return json({ error: "dia", dia: hoy }, 409);

  const antes = await leerDias();
  const nueva = !antes.includes(hoy);
  if (nueva) {
    await db.prepare(ESQL.reto.marcar).bind(code, hoy, Date.now()).run();
    // one point per completion, never per attempt: a repeated POST is not a
    // second day, and the panel counts days
    const h = await hashCode(code);
    if (env.AE) {
      try {
        env.AE.writeDataPoint({
          indexes: [h],
          blobs: [h, "rpg-reto", hoy, ""],
          doubles: [1, 0, 0],
        });
      } catch (e) {}
    }
  }
  const dias = nueva ? [hoy, ...antes] : antes;
  return json({ dia: hoy, hecho: true, nueva, racha: rachaDe(dias, hoy) });
}

let dbns = null;
function baseDe(env, ns) {
  if (!dbns) dbns = { p: env.RPG_DB };
  return dbns[ns] || null;
}
/** KV is only consulted as a migration fallback, and only when asked for. */
async function deKV(env, ns, code) {
  if (!env.CCARF_KV) return null;
  try {
    const o = await env.CCARF_KV.get(ns + ":" + code, { type: "json" });
    if (!o || typeof o.rev !== "number" || o.rev < 1) return null;
    return { rev: o.rev, ts: Number(o.ts) || 0, payload: JSON.stringify(o.payload) };
  } catch (e) {
    return null;
  }
}

async function leerFila(env, ns, code, mirarKV = true) {
  const db = baseDe(env, ns);
  if (db) {
    const fila = await db.prepare(ESQL[ns].leer).bind(code).first();
    if (fila) return fila;
  }
  if (!mirarKV) return null;
  // fallback: it exists in the old KV, bring it over and leave it copied to D1
  const vieja = await deKV(env, ns, code);
  if (!vieja) return null;
  if (db) {
    try {
      await db.prepare(ESQL[ns].copiar).bind(code, vieja.rev, vieja.ts, vieja.payload).run();
    } catch (e) {}
  }
  return vieja;
}

/** GET and PUT over the saves table (key space `ns`, 'p' here). */
async function storeD1(ns, request, env, ctx, code) {
  const db = baseDe(env, ns);
  if (!db) return json({ error: "sin almacen" }, 503);
  const sql = ESQL[ns];
  const pre = ns === "s" ? "" : "rpg-";   // prefix of the analytics events

  if (request.method === "GET") {
    const fila = await leerFila(env, ns, code);
    if (!fila) return json({ error: "empty" }, 404);
    let payload = null;
    try { payload = JSON.parse(fila.payload); } catch (e) {}
    const h = await hashCode(code);
    log(env, ctx, h, pre + "pull", fila.rev, payload, devOf(request), countryOf(request));
    return new Response(JSON.stringify({ rev: fila.rev, ts: fila.ts, payload }), {
      headers: { ...CORS, "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
    });
  }

  if (request.method === "PUT") {
    const text = await request.text();
    if (text.length > MAX_BYTES) return json({ error: "too big" }, 413);
    let body;
    try { body = JSON.parse(text); } catch (e) { return json({ error: "bad json" }, 400); }
    if (!body || typeof body !== "object" || !body.payload) {
      return json({ error: "missing payload" }, 400);
    }
    sanearNombreEnSave(ns, body.payload);

    const rev = Number.isInteger(body.rev) ? body.rev : -1;
    const fila = await leerFila(env, ns, code);
    const currentRev = fila && Number.isInteger(fila.rev) ? fila.rev : 0;
    if (rev !== currentRev) return json({ error: "conflict", rev: currentRev }, 409);

    const texto = JSON.stringify(body.payload);
    const ts = Date.now();
    let nuevoRev;
    if (fila) {
      const r = await db.prepare(sql.update).bind(ts, texto, code, currentRev).run();
      if (!r.meta || r.meta.changes !== 1) {           // someone wrote in between
        const otra = await db.prepare(sql.leer).bind(code).first();
        return json({ error: "conflict", rev: otra ? otra.rev : 0 }, 409);
      }
      nuevoRev = currentRev + 1;
    } else {
      try {
        await db.prepare(sql.insert).bind(code, ts, texto).run();
      } catch (e) {
        // Only a genuine race (another device created the row first) reads
        // back a row and answers conflict with its live rev; any other
        // failure stays a storage error, never a fake "409 rev:0" that would
        // make the client hot-retry against a dead database.
        let otra = null;
        try { otra = await db.prepare(sql.leer).bind(code).first(); } catch (e2) { otra = null; }
        if (otra && Number.isInteger(otra.rev)) return json({ error: "conflict", rev: otra.rev }, 409);
        return json({ error: "storage", detail: String((e && e.message) || e) }, 503);
      }
      nuevoRev = 1;
    }

    const h = await hashCode(code);
    log(env, ctx, h, pre + (currentRev === 0 ? "new" : "push"), nuevoRev, body.payload,
        devOf(request), countryOf(request));
    return json({ rev: nuevoRev, ts });
  }

  return json({ error: "method not allowed" }, 405);
}

/* ------------------------------------------------------------- recovery --- */
/* The code is the identity and the only credential, so losing the browser is
 * losing the character. With accounts out of the picture (the code already is
 * the identity), recovery cannot add an authority — it adds a *carrier*: the
 * session that still holds the code mints a random, single-use, ten-minute
 * token, and the other device redeems that token for the code.
 *
 * The shape is what keeps this from turning the code into a harvestable
 * secret: minting needs the code (so only its owner can start the flow),
 * redeeming needs the token (160 bits, never derived from the code), and no
 * route takes an identifier and answers with a code. Failures all answer the
 * same 404, so the pair is not an oracle for "does this code exist".
 */

const HANDOFF_ALF = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"; // Crockford base32, no I L O U
const HANDOFF_LEN = 32;                                // 32 * 5 = 160 bits
const HANDOFF_RE = /^[0-9A-HJKMNP-TV-Z]{32}$/;
const HANDOFF_TTL_MS = 10 * 60 * 1000;                 // ten minutes to reach the other device
const HANDOFF_MAX_URL = 300;
const SEND_MIN_MS = 60 * 1000;                         // one self-send per code per minute
const SEND_TIMEOUT_MS = 5000;
const SITE_FALLBACK = "https://argami.github.io/ccarf-rpg/game.html";

function handoffToken() {
  const b = new Uint8Array(HANDOFF_LEN);
  crypto.getRandomValues(b);
  let t = "";
  for (let i = 0; i < HANDOFF_LEN; i++) t += HANDOFF_ALF[b[i] & 31];  // 256 % 32 === 0: no bias
  return t;
}

/** The code as the player reads it: XXXXX-XXXXX. */
const agrupado = (code) => code.slice(0, 5) + "-" + code.slice(5);

/** Where the one-tap link points. A var, so a preview deploy can send links
 *  to itself instead of to production. */
function siteUrl(env) {
  const s = typeof env.SITE_URL === "string" ? env.SITE_URL.trim() : "";
  return /^https:\/\/[^\s"']+$/.test(s) ? s : SITE_FALLBACK;
}

/** Why a self-send target is unusable, or null when it is fine. The fetch
 *  leaves from Cloudflare's edge, so the target must be a public https host:
 *  IP literals, credentials in the URL and local names are refused, and the
 *  redirect is not followed either. */
function urlProblema(u) {
  if (!u) return "missing url";
  if (u.length > HANDOFF_MAX_URL) return "url too long";
  let p;
  try { p = new URL(u); } catch (e) { return "bad url"; }
  if (p.protocol !== "https:") return "https only";
  if (p.username || p.password) return "no credentials in url";
  const host = p.hostname.toLowerCase();
  if (host.startsWith("[") || /^\d{1,3}(\.\d{1,3}){3}$/.test(host)) return "no ip literals";
  if (host === "localhost" || !host.includes(".") ||
      host.endsWith(".local") || host.endsWith(".localhost") || host.endsWith(".internal")) {
    return "no local hosts";
  }
  return null;
}

/** Store one token row and sweep the expired ones (bounded: the table only
 *  ever holds the tokens of the last ten minutes). */
async function nuevoHandoff(env, code) {
  const db = baseDe(env, "p");
  if (!db) throw new Error("sin almacen");
  const now = Date.now();
  const token = handoffToken();
  const exp = now + HANDOFF_TTL_MS;
  await db.prepare(ESQL.p.mintHandoff).bind(token, code, now, exp).run();
  await db.prepare(ESQL.p.purgeHandoff).bind(now).run().catch(() => {});
  return { token, exp };
}

/** POST /p/<code>/handoff: the token the QR carries. */
async function mintHandoff(env, ctx, request, code) {
  let h;
  try { h = await nuevoHandoff(env, code); }
  catch (e) { return json({ error: "storage", detail: String((e && e.message) || e) }, 503); }
  log(env, ctx, await hashCode(code), "rpg-handoff", 0, null, devOf(request), countryOf(request));
  return json({ token: h.token, exp: h.exp, ttl: Math.round(HANDOFF_TTL_MS / 1000) }, 201);
}

/** POST /handoff/<token>: the other device's half. The single use is the
 *  UPDATE's own condition, so two phones scanning the same QR at once cannot
 *  both adopt the save. */
async function redeemHandoff(env, ctx, request, token) {
  if (!HANDOFF_RE.test(token)) return json({ error: "not found" }, 404);
  const db = baseDe(env, "p");
  if (!db) return json({ error: "sin almacen" }, 503);
  let row = null;
  try {
    row = await db.prepare(ESQL.p.readHandoff).bind(token).first();
    if (!row || row.used != null || Number(row.exp) <= Date.now()) return json({ error: "not found" }, 404);
    const r = await db.prepare(ESQL.p.useHandoff).bind(Date.now(), token).run();
    if (!r.meta || r.meta.changes !== 1) return json({ error: "not found" }, 404);
  } catch (e) {
    return json({ error: "storage", detail: String((e && e.message) || e) }, 503);
  }
  const code = String(row.code);
  log(env, ctx, await hashCode(code), "rpg-handoff-use", 0, null, devOf(request), countryOf(request));
  return json({ code });
}

/** POST /p/<code>/send {url}: mail the code (plus a one-tap link) to a channel
 *  the player controls. The caller has to know the code, so this can never
 *  fetch somebody else's; what the target answers is never relayed back, and a
 *  dead channel is a `delivered:false`, not an error. */
async function sendHandoff(env, ctx, request, code) {
  let body = null;
  try { body = await request.json(); } catch (e) {}
  const url = body && typeof body.url === "string" ? body.url.trim() : "";
  const problema = urlProblema(url);
  if (problema) return json({ error: problema }, 400);
  const db = baseDe(env, "p");
  if (!db) return json({ error: "sin almacen" }, 503);
  const now = Date.now();
  let h;
  try {
    // this route fetches, so it must not become a relay anybody can drive
    const last = await db.prepare(ESQL.p.lastHandoff).bind(code).first();
    if (last && now - Number(last.ts) < SEND_MIN_MS) return demasiadas();
    h = await nuevoHandoff(env, code);
  } catch (e) {
    return json({ error: "storage", detail: String((e && e.message) || e) }, 503);
  }
  let delivered = false;
  try {
    const r = await fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json; charset=utf-8" },
      body: JSON.stringify({
        app: "ccarf-rpg",
        code: agrupado(code),
        link: siteUrl(env) + "#r=" + h.token,
        exp: h.exp,
        note: "Tu código del Reino de las Cartas. Guarda este mensaje: es tu única llave.",
      }),
      redirect: "manual",
      signal: AbortSignal.timeout(SEND_TIMEOUT_MS),
    });
    delivered = !!r.ok;
  } catch (e) {
    delivered = false;
  }
  log(env, ctx, await hashCode(code), "rpg-handoff-send", 0, null, devOf(request), countryOf(request));
  return json({ ok: true, delivered, exp: h.exp });
}

/** Inactivity pruning: D1 has no TTL, so it's deleted by hand. */
async function podar(env, ns, dias = 180) {
  const db = baseDe(env, ns);
  if (!db) return 0;
  try {
    const r = await db.prepare(ESQL[ns].podarViejos).bind(Date.now() - dias * 86400000).run();
    return (r.meta && r.meta.changes) || 0;
  } catch (e) {
    return 0;
  }
}

export default {
  async fetch(request, env, ctx) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }

    const url = new URL(request.url);
    const parts = url.pathname.split("/").filter(Boolean);

    // rate limit per route group (sync: the save key space; realm: presence;
    // admin: the key-gated panel and the KV migration routes; recover: the
    // mint/redeem pair and the self-send, which is the only route that fetches
    // out). 429 answers carry the window in seconds so a polite client backs off.
    const recuperando = parts[0] === "handoff" || (parts[0] === "p" && parts.length === 3);
    const grupo = recuperando ? "recover"
      : parts[0] === "reino" ? "realm"
      : (parts[0] === "stats" || parts[0] === "copiar" || parts[0] === "podar")
        ? "admin"
        : "sync";
    if (!rateLimpio(env, grupo, request)) {
      return demasiadas();
    }

    if (parts.length === 1 && parts[0] === "stats") {
      const key = url.searchParams.get("k") || "";
      if (!env.STATS_KEY || !(await mismaClave(key, env.STATS_KEY))) {
        return new Response("not found", { status: 404 });
      }
      if (!env.CF_AE_TOKEN || !env.CF_ACCOUNT) {
        return new Response(
          "Falta configurar el token: npx wrangler secret put CF_AE_TOKEN (y CF_ACCOUNT en wrangler.toml)",
          { status: 500, headers: { "content-type": "text/plain; charset=utf-8" } }
        );
      }
      return stats(env, url.searchParams.get("format"),
        url.searchParams.get("lang"));
    }

    /* Game error reports: the client POSTs {kind, msg, stack, build, zona}
       (capped at 10 per session) so a crash stops being a silent black
       screen. Fire-and-forget: log it, answer 204, store nothing. */
    if (parts.length === 1 && parts[0] === "err") {
      return registrarError(request, env);
    }

    /* Playable milestones: {h, ev, d, b} from the game, one point each. Also
       fire-and-forget, also analytics-only: this is the funnel's raw data. */
    if (parts.length === 1 && parts[0] === "ev") {
      return registrarHito(request, env);
    }

    // RPG presence: one room per zone, without touching KV
    if (parts[0] === "reino" && parts.length <= 2) {
      if (!env.REINO) return json({ error: "sin presencia" }, 503);
      // a single room for everyone: with one per domain two friends
      // could be one step apart and never see each other
      return env.REINO.get(env.REINO.idFromName("mundo")).fetch(request);
    }

    /* Migration: /copiar brings from the old KV what's missing in D1 (GET,
       key in the query: not destructive, kept as-is). /podar is destructive,
       so it only exists as POST and the key travels in the JSON body — never
       in the query, never in a log line, never in a referrer. Body:
       {"k":<STATS_KEY>,"ns":"s"|"p","dry":true} (ns defaults to "p"). A
       missing or wrong key answers 401 uniformly: no oracle. */
    if (parts.length === 1 && (parts[0] === "copiar" || parts[0] === "podar")) {
      let key = "", ns = "p", seco = false;
      if (parts[0] === "podar") {
        if (request.method !== "POST") {
          return json({ error: "podar solo por POST, clave en el cuerpo" }, 405);
        }
        let body = null;
        try { body = await request.json(); } catch (e) {}
        key = body && typeof body.k === "string" ? body.k : "";
        if (body && (body.ns === "s" || body.ns === "p")) ns = body.ns;
        seco = body && body.dry === true;
      } else {
        key = url.searchParams.get("k") || "";
        ns = url.searchParams.get("ns") === "s" ? "s" : "p";
        seco = url.searchParams.get("dry") === "1";
      }
      const claveOk = !!env.STATS_KEY && (await mismaClave(key, env.STATS_KEY));
      if (!claveOk) {
        return json({ error: "unauthorized" }, 401);
      }
      const db = baseDe(env, ns);
      if (!db) return json({ error: "sin D1", ns }, 503);
      if (!env.CCARF_KV) return json({ error: "sin KV viejo", ns }, 503);
      const prefijo = ns + ":";
      try {
        let cursor;
        let listadas = 0, copiadas = 0, saltadas = 0, borradas = 0, sinTocar = 0;
        for (;;) {
          const page = await env.CCARF_KV.list({ prefix: prefijo, cursor });
          for (const k of page.keys) {
            listadas++;
            const code = k.name.slice(prefijo.length);
            const body = await env.CCARF_KV.get(k.name, { type: "json" });
            if (!body || typeof body.rev !== "number") { sinTocar++; continue; }
            const fila = await db.prepare(ESQL[ns].leer).bind(code).first();
            const alDia = fila && Number.isInteger(fila.rev) && fila.rev >= body.rev;
            if (!alDia) {
              if (!seco) {
                await db.prepare(ESQL[ns].copiarGana)
                  .bind(code, body.rev, Number(body.ts) || 0, JSON.stringify(body.payload)).run();
              }
              copiadas++;
            } else {
              saltadas++;
            }
            // pruning never copies: if the KV is authoritative, it stays where it is
            if (parts[0] === "podar" && alDia && !seco) {
              await env.CCARF_KV.delete(k.name);
              borradas++;
            }
          }
          if (page.list_complete) break;
          cursor = page.cursor;
        }
        return json({ ns, seco, listadas, copiadas, saltadas, borradas, sinTocar });
      } catch (e) {
        return json({ error: String((e && e.message) || e), ns, paso: parts[0] }, 500);
      }
    }

    /* Recovery [P1#38]: accounts are out, so nothing here answers "give me the
       code of X". The session that holds the code mints a token (handoff),
       the other device redeems it once, and the self-send mails that pair to a
       channel the player controls. */
    if (parts[0] === "handoff" && parts.length === 2) {
      if (request.method !== "POST") return json({ error: "method not allowed" }, 405);
      return redeemHandoff(env, ctx, request, parts[1].toUpperCase());
    }
    if (parts[0] === "p" && parts.length === 3 && (parts[2] === "handoff" || parts[2] === "send")) {
      if (request.method !== "POST") return json({ error: "method not allowed" }, 405);
      const codigo = parts[1].toUpperCase();
      if (!CODE_RE.test(codigo)) return json({ error: "bad code" }, 400);
      return parts[2] === "handoff" ? mintHandoff(env, ctx, request, codigo)
        : sendHandoff(env, ctx, request, codigo);
    }

    // the daily challenge: GET or POST /reto/<code>
    if (parts[0] === "reto") {
      if (parts.length !== 2) return json({ error: "not found" }, 404);
      const quien = parts[1].toUpperCase();
      if (!CODE_RE.test(quien)) return json({ error: "bad code" }, 400);
      try {
        return await retoRoute(request, env, ctx, quien);
      } catch (e) {
        return json({ error: "storage", detail: String((e && e.message) || e) }, 503);
      }
    }

    // one key space: p: = the RPG save
    if (parts.length !== 2 || parts[0] !== "p") {
      return json({ error: "not found" }, 404);
    }

    const ns = parts[0];
    const code = parts[1].toUpperCase();
    if (!CODE_RE.test(code)) return json({ error: "bad code" }, 400);
    const key = ns + ":" + code;

    // the saves live in their own D1 database
    if (ns === "p" && env.RPG_DB) {
      try {
        return await storeD1(ns, request, env, ctx, code);
      } catch (e) {
        // A real storage failure answers 5xx with a message — never an
        // uncaught exception (bare "error code: 1101") and never a fabricated
        // 409: the client backs off on 5xx and retries at its own cadence.
        return json({ error: "storage", detail: String((e && e.message) || e) }, 503);
      }
    }

    // fallback: KV, only if that space's D1 database isn't configured
    const kv = ns === "s" ? env.CCARF_KV : (env.CCARF_RPG_KV || env.CCARF_KV);
    const viejo = ns === "p" ? env.CCARF_KV : null;   // only while the migration lasts
    if (!kv) return json({ error: "sin almacen rpg" }, 503);

    // reads both and keeps the highest revision: the day the half-done copy
    // leaves an old copy in the new namespace, that one doesn't win
    const leerLosDos = async () => {
      const [a, b] = await Promise.all([
        kv.get(key, { type: "json" }).catch(() => null),
        viejo ? viejo.get(key, { type: "json" }).catch(() => null) : null,
      ]);
      const ra = a && Number.isInteger(a.rev) ? a.rev : -1;
      const rb = b && Number.isInteger(b.rev) ? b.rev : -1;
      return rb > ra ? { crudo: b, rev: rb } : { crudo: a, rev: ra };
    };

    if (request.method === "GET") {
      const { crudo } = await leerLosDos();
      if (crudo === null || crudo === undefined) return json({ error: "empty" }, 404);
      const raw = JSON.stringify(crudo);
      let parsed = null;
      try {
        parsed = JSON.parse(raw);
      } catch {}
      const h = await hashCode(code);
      log(env, ctx, h, ns === "s" ? "pull" : "rpg-pull", parsed ? parsed.rev : 0,
          parsed && parsed.payload, devOf(request), countryOf(request));
      return new Response(raw, {
        headers: {
          ...CORS,
          "content-type": "application/json; charset=utf-8",
          "cache-control": "no-store",
        },
      });
    }

    if (request.method === "PUT") {
      const text = await request.text();
      if (text.length > MAX_BYTES) return json({ error: "too big" }, 413);

      let body;
      try {
        body = JSON.parse(text);
      } catch {
        return json({ error: "bad json" }, 400);
      }
      if (!body || typeof body !== "object" || !body.payload) {
        return json({ error: "missing payload" }, 400);
      }

      const rev = Number.isInteger(body.rev) ? body.rev : -1;
      const { rev: revVisto } = await leerLosDos();
      const currentRev = revVisto > 0 ? revVisto : 0;
      if (rev !== currentRev) return json({ error: "conflict", rev: currentRev }, 409);

      const next = { rev: currentRev + 1, ts: Date.now(), payload: body.payload };
      try {
        await kv.put(key, JSON.stringify(next), { expirationTtl: TTL_SECONDS });
      } catch (e) {
        // daily write quota exhausted: try the old namespace and,
        // if that fails too, report back so the client retries later
        try {
          if (!viejo) throw e;
          await viejo.put(key, JSON.stringify(next), { expirationTtl: TTL_SECONDS });
        } catch (e2) {
          return json({ error: "sin cuota de escritura, reintenta luego" }, 503);
        }
      }

      const h = await hashCode(code);
      const kind = currentRev === 0 ? "new" : "push";
      log(env, ctx, h, ns === "s" ? kind : "rpg-" + kind, next.rev, body.payload,
          devOf(request), countryOf(request));

      return json({ rev: next.rev, ts: next.ts });
    }

    return json({ error: "method not allowed" }, 405);
  },
};

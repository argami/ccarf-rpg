# Recovering a lost save without an account

The ten-character code is the whole identity of a player: it is the only
credential, it is stored in `localStorage`, and it does not exist anywhere the
player can read it back. Losing the browser used to mean losing the character.
This is how that stops happening without adding accounts — the plan's §D keeps
"auth con cuentas" out because the code already *is* the identity.

## What the player gets

The code card (`#` in the action bar) grows a **RECOVER ON ANOTHER DEVICE**
block with three doors:

1. **A QR (and the link it encodes).** The page asks the worker for a token,
   paints `…/game.html#r=<token>` as a 37×37 symbol and shows the same link as
   text. Scanning it on a phone opens the game there; the token is redeemed
   once and the phone lands in the same character.
2. **Mail it to myself.** The phone's own mail app sends the code (plus the
   one-tap link, when a QR is on screen). Nothing passes through the worker.
3. **Send it to a URL I own.** `POST /p/<code>/send {url}` makes the worker
   post the code and the link to an https endpoint the player controls (their
   own webhook, a notes channel, whatever keeps it).

## The worker half

| route | answers | what it needs |
|---|---|---|
| `POST /p/<code>/handoff` | `201 {token, exp, ttl}` | the code (possession) |
| `POST /handoff/<token>` | `200 {code}` once, `404` after | the token |
| `POST /p/<code>/send {url}` | `200 {ok, delivered}` | the code (possession) |

- The token is 32 Crockford base32 characters (160 bits) from
  `crypto.getRandomValues`, single use, and lives ten minutes. It is stored in
  the `handoffs` table (`sync/migrations/0002_handoffs.sql`); the single use is
  the `UPDATE … WHERE used IS NULL AND exp > ?` condition itself, so two phones
  scanning the same QR at once cannot both adopt the save.
- Expired rows are swept on every mint, so the table only ever holds the tokens
  of the last ten minutes.

## Why this does not turn the code into a leakable secret

- **There is no route that takes an identifier and answers with a code.**
  Minting needs the code, which is exactly the credential the save already
  demands (`GET /p/<code>` hands out the whole save to anyone who has it).
  Redeeming needs a token that is never derived from the code.
- **Failures are uniform.** Unknown, used and expired tokens all answer the
  same `404 {error:"not found"}`; there is no "exists" oracle.
- **A GET never burns a token** (`405`), so a mail scanner or a chat client that
  previews the link cannot consume the QR before the player scans it. The token
  rides in the URL **fragment** (`#r=…`), which browsers never send to the
  server and which the page wipes with `history.replaceState` the moment it is
  redeemed, so a reload or a shared history entry cannot adopt the save again.
- **The self-send only dials a channel the caller controls.** The caller must
  know the code to call it, the body it POSTs is a fixed shape (app, code,
  link, expiry, note), the answer of the target is never relayed, the redirect
  is not followed, the request times out after 5 s, and it is allowed once per
  code per minute. Targets must be public https hosts: IP literals, credentials
  in the URL and `.local`/`.internal`/`localhost` names are refused.
- Recovery routes have their own per-IP budget (`recover`, 10/min, overridable
  with `RATE_RECOVER`), so they cannot be used to drain the save budget.
- The token and the code are never written anywhere: analytics only gets the
  same truncated `sha256(code)` every other event uses, plus the new kinds
  `rpg-handoff`, `rpg-handoff-use` and `rpg-handoff-send`.

## Landing it

1. Apply the schema (idempotent; the table is additive and holds nothing that
   outlives ten minutes):

   ```
   cd sync && npx wrangler d1 migrations apply RPG_DB --remote
   ```

   `0001_partidas.sql` is `IF NOT EXISTS` on purpose, so a database whose table
   was created by hand is not disturbed. Without this step the two new routes
   answer `503 {error:"storage"}` and everything else keeps working.
2. `cd sync && npx wrangler deploy` (owner gate, as always).
3. The site: a normal push to `main`, no new build step.

## How it is verified

- `cd sync && node test/routes.probe.mjs` — 20 groups; the recovery ones cover
  the mint/redeem lifecycle, the uniform 404s, the expiry and the sweep, the
  self-send validation matrix (9 refused targets, none dialled), the fixed body,
  the "no relay" rule, the spam brake and the separate rate budget.
- `cd sync && node test/e2e.test.mjs` — the same lifecycle against a real
  `wrangler dev` and a real D1 with the migration applied.
- `node tools/test_recovery.mjs` — the client block: the mint, the redeem that
  wipes the hash, the dead token, the self-send states.
- `node tools/test_qr.mjs` — the encoder, against fixtures cross-checked with an
  independent decoder (jsQR).
- The two-device flow end to end was walked with Playwright against a local
  worker and the built page: device A mints, device B opens the link with an
  empty `localStorage` and enters the same character, a third device opening
  the same link is sent back to the portal with "ese enlace de traspaso ya se
  usó o caducó."

-- Recovery tokens [P1#38]. The code is the identity and the only credential,
-- so a lost browser is a lost character; with no accounts, the way back is a
-- carrier: the session that still holds the code mints a random, single-use,
-- ten-minute token (the QR / the link), and the other device redeems it for
-- the code. `used` is the lock of the single use, `exp` sweeps the row.
CREATE TABLE IF NOT EXISTS handoffs (
  token TEXT PRIMARY KEY,
  code  TEXT NOT NULL,
  ts    INTEGER NOT NULL,
  exp   INTEGER NOT NULL,
  used  INTEGER
);
-- the self-send brake reads the newest row of one code
CREATE INDEX IF NOT EXISTS handoffs_code ON handoffs(code);
-- the sweep on every mint
CREATE INDEX IF NOT EXISTS handoffs_exp ON handoffs(exp);

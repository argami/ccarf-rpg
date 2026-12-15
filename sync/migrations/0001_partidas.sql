-- The kingdom's saves. The production database (ccarf-rpg) already has this
-- table: the migration exists so a local `wrangler dev` starts with the schema
-- the worker expects, and so the columns the payload relies on are written
-- down somewhere in the repo.
CREATE TABLE IF NOT EXISTS partidas (
  code    TEXT PRIMARY KEY,
  rev     INTEGER NOT NULL DEFAULT 0,
  ts      INTEGER NOT NULL,
  payload TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS partidas_ts ON partidas(ts);

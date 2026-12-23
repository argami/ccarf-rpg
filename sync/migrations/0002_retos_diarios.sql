-- The daily challenge ([P1#36]): one row per player and UTC day completed.
--
-- The challenge's questions are derived on the client from the date, so this
-- is the only state the server keeps: the streak is computed by walking these
-- rows back from today. `dia` is a UTC calendar day (YYYY-MM-DD) and the pair
-- (code, dia) is the primary key, which is what makes completing the same day
-- twice a no-op instead of a second streak step.
--
-- `code` is the player's 10-character Crockford code, exactly the key of
-- `partidas`: the daily challenge belongs to the save that already exists.
CREATE TABLE IF NOT EXISTS retos_diarios (
  code TEXT    NOT NULL,
  dia  TEXT    NOT NULL,        -- YYYY-MM-DD, UTC
  ts   INTEGER NOT NULL,
  PRIMARY KEY (code, dia)
);
CREATE INDEX IF NOT EXISTS retos_diarios_dia ON retos_diarios(dia);

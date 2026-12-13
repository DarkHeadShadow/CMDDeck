-- M3: elemzőverzió nyilvántartása és a dokumentációváltozások tudomásulvétele.
--
-- app_meta: kulcs–érték beállítások. A 'parser_version' alapján tudjuk, hogy a tárolt
-- szakaszok és kapcsolók melyik elemzővel készültek; új elemzőnél a nyers forrásból
-- (amely sosem változik) újra előállítjuk őket.
CREATE TABLE app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- A változás tudomásulvétele csak jelölés: a diff és mindkét pillanatkép megmarad.
ALTER TABLE doc_changes ADD COLUMN acknowledged_at TEXT;
CREATE INDEX idx_doc_changes_pending ON doc_changes(acknowledged_at, id);

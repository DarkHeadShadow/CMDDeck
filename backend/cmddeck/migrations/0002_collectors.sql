-- CMDDeck 2.0 – 0002: gépi gyűjtés (M2, terv 6. fejezet).

-- A forrás mellé kerül a gyűjtő azonosítója, a program verziója és a kilépési kód.
ALTER TABLE sources ADD COLUMN collector_id TEXT;
ALTER TABLE sources ADD COLUMN program_version TEXT;
ALTER TABLE sources ADD COLUMN exit_code INTEGER;

-- Gyűjtőnkénti eredmény futásonként. A sikertelen gyűjtés (nincs telepítve, nem
-- gyűjthető, időtúllépés…) CSAK ide kerül, a sources táblába nem: így hibás
-- gyűjtés soha nem írja felül és nem takarja el a korábbi érvényes forrást.
CREATE TABLE collection_results (
    id            INTEGER PRIMARY KEY,
    run_id        INTEGER NOT NULL REFERENCES collection_runs(id) ON DELETE CASCADE,
    collector_id  TEXT NOT NULL,
    variant_id    TEXT NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    runtime       TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL CHECK (status IN (
                      'ok', 'help_not_updated', 'unchanged', 'not_installed', 'not_collectable',
                      'timeout', 'too_large', 'error')),
    message       TEXT NOT NULL DEFAULT '',
    source_id     INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    change_id     INTEGER REFERENCES doc_changes(id) ON DELETE SET NULL,
    created_at    TEXT NOT NULL
);
CREATE INDEX idx_collection_results_variant ON collection_results(variant_id, created_at);
CREATE INDEX idx_collection_results_run ON collection_results(run_id);

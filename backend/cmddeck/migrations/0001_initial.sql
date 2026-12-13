-- CMDDeck 2.0 – 0001: első kör adatmodellje (terv 10. fejezet).
-- A db.py sorszám szerint, egyenként tranzakcióban futtatja a migrációkat.
-- Kiadott migrációt soha nem módosítunk; változáshoz új, nagyobb sorszámú fájl kell.

-- Adathalmazok: minden tartalomsor egy adathalmazhoz tartozik, így a katalógus,
-- a próbaadat, a gépi gyűjtés és az import sosem keveredik össze.
CREATE TABLE datasets (
    id               TEXT PRIMARY KEY,
    kind             TEXT NOT NULL CHECK (kind IN ('catalog', 'sample', 'collected', 'imported')),
    host_fingerprint TEXT NOT NULL DEFAULT '',   -- gépnév SHA-256 előtagja, sosem maga a gépnév
    os               TEXT,
    label            TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL
);

CREATE TABLE categories (
    id         TEXT PRIMARY KEY,
    parent_id  TEXT REFERENCES categories(id) ON DELETE CASCADE,
    name_hu    TEXT NOT NULL,
    name_en    TEXT NOT NULL,
    color      TEXT NOT NULL,                     -- arculati színkulcs: green, blue, yellow, purple, red
    icon       TEXT NOT NULL,
    ord        INTEGER NOT NULL DEFAULT 0,
    origin     TEXT NOT NULL DEFAULT 'builtin' CHECK (origin IN ('builtin', 'user'))
);

CREATE TABLE tools (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    summary_hu   TEXT NOT NULL DEFAULT '',
    summary_en   TEXT NOT NULL DEFAULT ''
);

-- Egy program több kategóriában is szerepelhet, de egyetlen programrekordja van.
CREATE TABLE tool_categories (
    tool_id     TEXT NOT NULL REFERENCES tools(id) ON DELETE CASCADE,
    category_id TEXT NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    ord         INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tool_id, category_id)
);

-- Platformonkénti változat. Ha egy név platformonként más programot jelent
-- (ping, netstat), az külön változat saját kapcsolólistával.
CREATE TABLE variants (
    id                TEXT PRIMARY KEY,
    tool_id           TEXT NOT NULL REFERENCES tools(id) ON DELETE CASCADE,
    os                TEXT NOT NULL CHECK (os IN ('linux', 'windows')),
    distro            TEXT CHECK (distro IN ('debian', 'ubuntu', 'kali')),  -- NULL: minden Linux
    shell             TEXT NOT NULL CHECK (shell IN ('bash', 'cmd', 'powershell')),
    subcommand        TEXT,
    package           TEXT,
    program_version   TEXT,
    module_name       TEXT,
    module_version    TEXT,
    syntax            TEXT NOT NULL DEFAULT '',
    -- A sheet 3–8 kiemelt kapcsolója magyarul. Változatonként tároljuk, mert a
    -- kapcsolók platformfüggők; a tool_categories helyett itt egyszerűbb a lekérdezés.
    key_options_json  TEXT NOT NULL DEFAULT '[]',
    dataset_id        TEXT NOT NULL REFERENCES datasets(id)
);
CREATE INDEX idx_variants_tool ON variants(tool_id);

-- A nyers forrás (raw) változatlan; a display_text a tisztított megjelenítési másolat.
CREATE TABLE sources (
    id                INTEGER PRIMARY KEY,
    variant_id        TEXT NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    dataset_id        TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    kind              TEXT NOT NULL CHECK (kind IN (
                          'man', 'info', 'program_help', 'bash_help', 'cmd_help', 'ps_get_help',
                          'pydoc', 'docker_help', 'tldr', 'imported_doc')),
    command           TEXT NOT NULL,             -- a rögzített gyűjtőparancs, csak tájékoztatás
    status            TEXT NOT NULL CHECK (status IN (
                          'ok', 'help_not_updated', 'incomplete', 'not_installed',
                          'not_collectable', 'timeout', 'too_large', 'error')),
    runtime           TEXT NOT NULL DEFAULT '',  -- pl. 'PowerShell 7.7.1'
    lang              TEXT NOT NULL DEFAULT 'en',
    encoding          TEXT NOT NULL,
    sha256            TEXT NOT NULL,
    raw               BLOB NOT NULL,
    display_text      TEXT NOT NULL,
    program_path      TEXT,
    program_sha256    TEXT,
    collected_at_utc  TEXT NOT NULL,
    license           TEXT NOT NULL DEFAULT 'unknown',
    -- Azonos forrás és tartalom nem duplikálódik (terv 6.2/6). A NOT NULL ''
    -- alapértékek miatt a UNIQUE NULL-értékek mellett is működik.
    UNIQUE (variant_id, dataset_id, kind, runtime, sha256)
);
CREATE INDEX idx_sources_variant ON sources(variant_id);

CREATE TABLE sections (
    id         INTEGER PRIMARY KEY,
    source_id  INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    ord        INTEGER NOT NULL,
    start_line INTEGER NOT NULL,
    text       TEXT NOT NULL
);

CREATE TABLE options (
    id          INTEGER PRIMARY KEY,
    source_id   INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    ord         INTEGER NOT NULL,
    short_form  TEXT,                            -- kis- és nagybetű-érzékeny: -h ≠ -H
    long_form   TEXT,
    value_type  TEXT,
    desc_en     TEXT NOT NULL DEFAULT '',
    desc_hu     TEXT NOT NULL DEFAULT '',
    start_line  INTEGER NOT NULL
);
CREATE INDEX idx_options_forms ON options(short_form, long_form);

CREATE TABLE explanations (
    id            INTEGER PRIMARY KEY,
    variant_id    TEXT NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    dataset_id    TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    tab           TEXT NOT NULL CHECK (tab IN ('overview', 'outputs', 'errors')),
    lang          TEXT NOT NULL DEFAULT 'hu',
    author        TEXT NOT NULL,
    review_status TEXT NOT NULL CHECK (review_status IN ('draft', 'reviewed', 'recheck')),
    source_sha256 TEXT,
    text          TEXT NOT NULL
);

CREATE TABLE examples (
    id            INTEGER PRIMARY KEY,
    variant_id    TEXT NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    dataset_id    TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    ord           INTEGER NOT NULL,
    command       TEXT NOT NULL,
    desc_hu       TEXT NOT NULL,
    expected_hu   TEXT NOT NULL DEFAULT '',
    effects_json  TEXT NOT NULL DEFAULT '["read"]',
    forensic      TEXT CHECK (forensic IN ('no_modify', 'may_modify')),
    review_status TEXT NOT NULL CHECK (review_status IN ('untested', 'tested', 'recheck'))
);

CREATE TABLE equivalents (
    linux_variant_id   TEXT NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    windows_variant_id TEXT NOT NULL REFERENCES variants(id) ON DELETE CASCADE,
    note_hu            TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (linux_variant_id, windows_variant_id)
);

CREATE TABLE doc_changes (
    id             INTEGER PRIMARY KEY,
    old_source_id  INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    new_source_id  INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    diff_text      TEXT NOT NULL,
    detected_at    TEXT NOT NULL
);

CREATE TABLE user_items (
    uuid        TEXT PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('note', 'favorite', 'command')),
    ref         TEXT,
    text        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE collection_runs (
    id           INTEGER PRIMARY KEY,
    collector    TEXT NOT NULL,
    started_at   TEXT NOT NULL,
    finished_at  TEXT,
    result       TEXT,
    log          TEXT
);

-- Újraépíthető keresőindex. A remove_diacritics 2 miatt a „halozat” megtalálja
-- a „hálózat” szót. A személyes adat (user_items) nem függ tőle.
CREATE VIRTUAL TABLE search_index USING fts5(
    tool_id UNINDEXED,
    content,
    tokenize = "unicode61 remove_diacritics 2"
);

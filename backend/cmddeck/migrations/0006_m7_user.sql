-- cmddeck: foreign_keys=off
-- CMDDeck 2.0 – 0006: saját tartalom (M7): saját parancsok, példák, kategóriák, jegyzetek, kedvencek.
-- Az első sor jelzi a db.py-nak, hogy ez táblaújraépítés: az SQLite előírt eljárása szerint
-- az idegen kulcsok ellenőrzése kikapcsolva fut, a végén foreign_key_check ellenőriz.

-- 1. Új adathalmaz-fajta: 'user' (a felhasználó saját tartalma). CHECK-et csak
--    táblaújraépítéssel lehet bővíteni; a hivatkozó táblák a név alapján az új táblára mutatnak.
CREATE TABLE datasets_new (
    id               TEXT PRIMARY KEY,
    kind             TEXT NOT NULL CHECK (kind IN ('catalog', 'sample', 'collected', 'imported', 'user')),
    host_fingerprint TEXT NOT NULL DEFAULT '',
    os               TEXT,
    label            TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL
);
INSERT INTO datasets_new (id, kind, host_fingerprint, os, label, created_at)
    SELECT id, kind, host_fingerprint, os, label, created_at FROM datasets;
DROP TABLE datasets;
ALTER TABLE datasets_new RENAME TO datasets;

-- A saját tartalom egyetlen, mindig létező adathalmaza.
INSERT INTO datasets (id, kind, label, created_at) VALUES ('user', 'user', 'Saját tartalom', datetime('now'));

-- 2. A program eredete: a katalógusbetöltő csak a beépítetthez nyúl, a sajátot sosem írja felül.
ALTER TABLE tools ADD COLUMN origin TEXT NOT NULL DEFAULT 'builtin' CHECK (origin IN ('builtin', 'user'));
ALTER TABLE tools ADD COLUMN updated_at TEXT;

-- 3. Kategóriabesorolás eredete: a felhasználó beépített programot is tehet saját kategóriába,
--    és ezt a katalógus újratöltése nem törölheti.
ALTER TABLE tool_categories ADD COLUMN origin TEXT NOT NULL DEFAULT 'builtin' CHECK (origin IN ('builtin', 'user'));

-- 4. Kedvencből programonként legfeljebb egy; a jegyzetek programra mutatnak (ref = tools.id).
CREATE UNIQUE INDEX idx_user_items_favorite ON user_items(ref) WHERE kind = 'favorite';
CREATE INDEX idx_user_items_ref ON user_items(kind, ref);

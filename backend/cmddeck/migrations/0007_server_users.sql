-- CMDDeck 2.0 – 0007: szerver mód (közös katalógus Proxmox LXC-n): felhasználói fiókok.
-- Helyi (asztali) módban a tábla üres marad és nem használjuk.
-- A jelszó csak scrypt-hash formában tárolódik (accounts.py); a munkamenetek memóriában vannak.

CREATE TABLE users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('reader', 'editor')),
    disabled      INTEGER NOT NULL DEFAULT 0 CHECK (disabled IN (0, 1)),
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

-- M5: angol tartalommezők (HU/EN váltás) és a tldr-példák licence.
-- A magyar és az angol szöveg külön mező (terv: „tartalomnál a magyar és az angol
-- szöveg külön mező”); hiányzó angol szövegnél a felület a magyart mutatja, jelölve.
ALTER TABLE examples ADD COLUMN desc_en TEXT NOT NULL DEFAULT '';
ALTER TABLE examples ADD COLUMN expected_en TEXT NOT NULL DEFAULT '';
ALTER TABLE examples ADD COLUMN tested_note_en TEXT;
-- Példánkénti licenc: a tldr-ből importált példa CC BY 4.0, forrásmegjelöléssel.
ALTER TABLE examples ADD COLUMN license TEXT NOT NULL DEFAULT '';
ALTER TABLE categories ADD COLUMN warning_en TEXT;
ALTER TABLE equivalents ADD COLUMN note_en TEXT NOT NULL DEFAULT '';
-- A szintaxis magyar helyőrzői ([kapcsolók], [eszköz…]) angolul; üres = azonos a magyarral.
ALTER TABLE variants ADD COLUMN syntax_en TEXT NOT NULL DEFAULT '';

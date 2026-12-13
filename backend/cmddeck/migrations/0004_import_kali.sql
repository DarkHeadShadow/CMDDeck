-- M4: kategóriaszintű figyelmeztetés és a példák kipróbálási jegyzete.
--
-- categories.warning_hu: a sheet tetején megjelenő figyelmeztetés (pl. Kali forenzikus
--   képalkotás: írásvédett csatolás, if=/of= ellenőrzése).
-- examples.tested_note_hu: hol és mikor próbáltuk ki a példát (pl. „Windows 11 26300,
--   2026-12-12, normál felhasználó”). Csak 'tested' állapotú példánál van kitöltve.
ALTER TABLE categories ADD COLUMN warning_hu TEXT;
ALTER TABLE examples ADD COLUMN tested_note_hu TEXT;

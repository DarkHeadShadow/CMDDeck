# Linux tesztlépések – Debian 12/13, Ubuntu 22.04/24.04

**Állapot: NEM FUTOTT.** Az első munkamenet Windows 11-en készült; Linux tesztgép nem volt elérhető.
Minden lépés eredményét rendszerenként külön kell rögzíteni: sikeres / hibás / nem futott / nem alkalmazható (indoklással).

## 0. Előkészítés

```bash
sudo apt install python3 python3-venv git
# Node.js csak a felület fordításához kell (fejlesztői gépen), a futtatáshoz nem.
# Debian/Ubuntu tárolóból gyakran régi; ajánlott a nodejs.org LTS bináris (≥ 20).
mkdir -p ~/"Projektek próba" && cp -r CMDDeck ~/"Projektek próba"/   # ékezet és szóköz az útvonalban
cd ~/"Projektek próba"/CMDDeck
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
(cd frontend && npm ci && npm run build)
```

## 1. Automatikus tesztek

```bash
.venv/bin/python -m pytest -q -rs           # várt: mind sikeres, 0 kihagyott
(cd frontend && npx tsc -b --noEmit && npx vitest run)   # várt: típushiba nincs, minden teszt sikeres
```

## 2. Indítás és offline használat

```bash
nmcli networking off            # vagy a VM hálózati adapterének leválasztása
.venv/bin/cmddeck               # vagy: .venv/bin/python -m cmddeck
```

Ellenőrizendő:

1. Megnyílik az alapértelmezett böngésző; a fejlécben: „Futtató gép: Linux (debian|ubuntu)”.
2. A kategóriafában a Linux mellett „futtató gép” jelzés látszik, és az nyílik meg alapból.
3. Platformszűrő: Debian / Ubuntu – az lsblk mindkettőn látszik (disztribúciófüggetlen változat).
4. Keresés: `lemezek` → első találat `lsblk`; `halozat` → hálózati bejegyzések; `-J` → lsblk; `-j` → nincs lsblk.
5. lsblk → adatlap: 8 fül; Áttekintés: Windows-megfelelő Get-Disk; Dokumentáció: két forrás „Próbaadat” jelvénnyel.
6. Példák fül → összeállító: alapból `lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE`; a „Foglaltság %” szürke.
7. Másolás billentyűzettel (Tab → Enter), majd beillesztés terminálba: karakterpontos egyezés.
8. Esc az adatlapon → a fókusz visszatér a bejegyzés nevére.
9. 360 px széles ablak (F12 → eszköznézet): nincs vízszintes görgetősáv, a kártyák olvashatók.
10. Nyomtatás gomb → nyomtatási előnézet: világos, kéthasábos A4.
11. Második `cmddeck` indítás → „A CMDDeck már fut”, és a meglévő felület nyílik meg új lapon.
12. `ss -ltnp | grep python` → kizárólag `127.0.0.1:<port>`.
13. Kilépés gomb → „A CMDDeck leállt”; a folyamat véget ér, az `instance.json` törlődik
    (`~/.local/share/cmddeck/`), és a jogosultsága leállás előtt `-rw-------` volt.
14. Debian: GNOME és Xfce alatt is; Ubuntu: az alapértelmezett böngészővel.

## M2 – helyi súgógyűjtés Linuxon (NEM FUTOTT)

A Linux-bejegyzések kilépési kódjait és csatornáit nem mértük; a `catalog/collectors.json` feltételezett értékeket tartalmaz.

1. `python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"`
2. `CMDDECK_DATA_DIR="$PWD/próba adat" python -m cmddeck collect --all`
3. Elvárt eredmény:
   - a man és a `--help` források állapota `ok`;
   - a nem telepített programok (pl. dig, ssh) állapota `not_installed`;
   - semmilyen lapozó vagy interaktív kérdés nem jelenik meg;
   - a futás 10 s × gyűjtő alatt véget ér.
4. Futtasd újra: minden sor `unchanged` legyen, ne keletkezzen új forrás.
5. Ha valamelyik kód eltér (például `ping -h` vagy `ip help`), írd át az `accept_exit`/`channel` értékét a jegyzékben.
6. `pytest -q`: a PowerShell-tesztek pwsh nélkül kimaradnak (skip).

## M3 – elemző és igazolás Linuxon (NEM FUTOTT)

1. Előbb gyűjts: `python -m cmddeck collect --all`.
2. Indítsd: `python -m cmddeck`. Nyisd meg az lsblk adatlapját.
3. Kapcsolók fül: a `-o`, `-f`, `-J` sorok legyenek „Helyben igazolt” jelölésűek, az angol leírás a man-oldalból jöjjön.
4. Példák fül, lsblk oszlopválasztó:
   - a fejléc szövege „Igazolás a gépen gyűjtött súgóból”;
   - a helyi util-linux által nem ismert oszlop legyen szürke;
   - a FSUSE% util-linux ≥ 2.33 esetén legyen választható.
5. Dokumentáció fül: a SYNOPSIS, DESCRIPTION és OPTIONS szakasz mellett jelenjen meg a magyar szöveg.

## M4 – hordozható gyűjtő Linuxon (LEFUTOTT, WSL-ben)

```bash
python3 -I cmddeck-collector.pyz --out "$(hostname).cmddeck.json"
```
Tényleges eredmény (2026-12-12):
- Kali 2026.2, Python 3.13: 108 rendben, 8 nincs telepítve, 8 súgó nem gyűjthető (nincs man-oldal).
- Ubuntu 24.04, Python 3.12: 77 rendben, 17 nincs telepítve, 30 nem gyűjthető.

A teljes alkalmazás (szerver + felület) Linuxon továbbra is **NEM FUTOTT**; natív (nem WSL) Debianon
a gyűjtő sem futott. Lépések: 0–2. szakasz, majd `cmddeck import <fájl>` és az Import panel ellenőrzése.

## M5 – nyelv, megfeleltetés, forenzikus szűrő, tldr Linuxon (NEM FUTOTT)

1. `pytest` – a `tests/test_m5.py` platformfüggetlen (a tldr-oldalakat a teszt maga írja).
2. Felület: `EN` gomb → a fejléc, a kategóriafa, egy sheet és egy adatlap minden füle angol;
   az újratöltés után is EN marad. Vissza `HU`.
3. „Forenzikus: Csak bizonyítékot nem módosító” → a Linux-sheetről eltűnik pl. a `mount`, `rm`;
   a Kali – forenzikus sheet kártyái megmaradnak.
4. „Megfeleltetés” → 26 pár; szűrés `grep`-re → Select-String és findstr.
5. tldr: `cmddeck import-tldr <tldr-zip vagy mappa> --release <x>` → a whois kártyáján
   „Importált (tldr x)”, a Példák fülön „tldr · CC BY 4.0”.

## M6 – .deb csomag (LEFUTOTT WSL Ubuntu 24.04-en; natív Debian 12/13, Ubuntu 22.04: NEM FUTOTT)

```bash
PYTHON=~/cmddeck-build/bin/python packaging/linux/build_deb.sh   # építés (Ubuntu 22.04-en!)
sudo apt install ./dist/release/cmddeck_2.0.0~b1_amd64.deb
cmddeck version                     # adatkönyvtár: ~/.local/share/cmddeck
export CMDDECK_DATA_DIR="/tmp/cmddeck próba é"   # ékezetes, szóközös útvonal
cmddeck collect --all               # várható: ok / not_installed / not_collectable sorok
cmddeck import "kali csomag.json" --yes
cmddeck &                           # böngésző: keresés, másolás, 360 px; majd:
cmddeck stop
cmddeck backup --out "/tmp/mentés é.sqlite3"
cmddeck restore "/tmp/mentés é.sqlite3" --yes    # futó példány mellett: elutasítja (kód 2)
sudo apt install ./cmddeck_….deb     # frissítés; adatok megmaradnak
sudo apt remove cmddeck              # /opt/cmddeck és /usr/bin/cmddeck törlődik, adatok maradnak
```

Várható: Debian 12 / Ubuntu 22.04 alatt a 24.04-en épült csomagot a dpkg a `libc6 (>= 2.39)`
függőség miatt elutasítja – ott helyben (vagy 22.04-en) épített csomag kell.

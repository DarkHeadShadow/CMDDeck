# M0 – leltár, adattípusok, mintakimenetek, hiánylista

Állapot: 2026-12-12, első munkamenet (nulláról, a `CMDDeck-plan-v2.0.md` szerint).

## 1. Projektváz és stack

| Elem | Állapot |
|---|---|
| Felület: React 19 + TypeScript + Vite 8 | kész (`frontend/`) |
| Helyi szerver: Python 3.12 + FastAPI + Uvicorn | kész (`backend/cmddeck/`) |
| Adatbázis: SQLite + FTS5, verziózott migráció | kész (`migrations/0001_initial.sql`) |
| Kategóriafa-séma (adat, nem kód) | kész (`catalog/categories.json`) |
| Tesztek: pytest, Vitest | kész; Playwright-alapú felületpróba csak kézi szkriptként futott (lásd README) |
| Csomagolás (PyInstaller, Inno Setup, .deb) | M6 |

## 2. Adattípusok és adathalmazok

| Adathalmaz (`datasets.kind`) | Tartalom | Honnan | „Helyben ellenőrzött”? |
|---|---|---|---|
| `catalog` | Programok, változatok, kiemelt kapcsolók, példák, magyar szöveg | `catalog/tools/*.json` | soha |
| `sample` | Próbaadat: saját írású, rövidített súgóminták (`[MINTA]`) | `catalog/sample/` | soha |
| `collected` | Gépi gyűjtés | M2-gyűjtők | csak ha a gépazonosító egyezik |
| `imported` | Más gépről (pl. Kali) importált csomag | M4 | soha |

A katalógus újratöltése csak a `catalog` és `sample` sorait cseréli, a többi adathalmaz érintetlen
(teszt: `test_reload_keeps_rows_of_other_datasets`).

## 3. Eredetjelölt próbaminták

| Rendszer | Forrás | Adathalmaz | Állapot |
|---|---|---|---|
| Linux (minta) | `man 8 lsblk` | sample | ok – saját írású minta |
| Linux (minta) | `lsblk --help` | sample | ok – saját írású minta |
| Windows (minta) | `Get-Help Get-Disk -Full` | sample | help_not_updated – az Update-Help előtti alapeset mintája |
| Windows 11 (valódi gép) | – | – | **nincs**: a gépi gyűjtő az M2 feladata |
| Debian 12/13, Ubuntu 22.04/24.04 (valódi gép) | – | – | **nincs**: nincs tesztgép, és a gyűjtő az M2-ben készül |

## 4. Katalógusleltár (első kör)

| Sheet | Bejegyzés | Teljes adatlap (Áttekintés, Kimenetek, Hibák magyarul) |
|---|---:|---|
| Linux | 32 | `lsblk` |
| Windows | 31 (a `ping` mindkét sheeten szerepel, külön változattal) | `Get-Disk`; a `robocopy` Hibák füle |
| Windows–Linux megfeleltetés | 23 pár | – |
| Összeállító | 4: `lsblk`, `Get-Disk`, `sc.exe query`, `curl.exe -I` | – |

Minden szöveg **piszkozat**, minden példa **„nem tesztelt”**: az ellenőrzés a T ütem feladata.

## 5. Hiánylista

- Korábbi CMDDeck: forrás és export nincs a projektmappában; a 2.0 nulláról indul (terv 13–14. fejezet).
- Valódi gépi mintakimenet egyik rendszerről sincs (M2-gyűjtő kell hozzá).
- Kali OSINT és forenzikus sheet, valamint a Windows Wi-Fi/jelszó/USB szakasz: M4.
- `get-volume`, `ip`, `find`, `nmap` összeállító: a terv első köréből hiányzik, M3.
- Angol felület (HU/EN): a gomb látszik, de az EN letiltva – M5.
- Playwright-tesztcsomag a projektben: csak kézi füstpróba futott (lásd README).
- A tartalom (T sor) szerzője és ellenőrzője nincs rögzítve (terv 14. fejezet).

## 6. Tesztgépek

| Gép | Állapot |
|---|---|
| Windows 11 Enterprise 10.0.26300 x64, PowerShell 5.1 + 7.7.1, Edge | elérhető; tesztek lefutottak |
| Debian 12/13 amd64 (GNOME, Xfce) | nincs előkészítve |
| Ubuntu 22.04/24.04 amd64 | nincs előkészítve |
| Kali (forrásgép) | nincs előkészítve (M4) |

## M2 állapot (2026-12-12)

- Gyűjtők:
  - `backend/cmddeck/collectors/` (contract, runner, adapters, service);
  - jegyzék: `catalog/collectors.json` (97 bejegyzés);
  - migráció: `0002_collectors.sql`.
- Windows: ezen a gépen mérve és lefuttatva.
- Linux: a jegyzékértékek feltételezettek (NEM FUTOTT).
- A pydoc és a Docker CLI gyűjtőtípusa támogatott, de a katalógusban még nincs hozzájuk program (M3/M4).

## M3 állapot (2026-12-12)

- Elemző (`parsing.py`, PARSER_VERSION 3), helyi igazolás (`evidence.py`), `compose.apply_evidence`.
- Migráció: `0003_parser_changes.sql` (app_meta, doc_changes.acknowledged_at).
- Felület: `ChangesPanel`, igazolt Kapcsolók fül, szakaszhoz igazított Dokumentáció fül, Verziók táblázat.
- Windowson a gépen gyűjtött 46 forráson kipróbálva. A Linux man-oldalak elemzése csak mintaszövegen tesztelt.

## M4 állapot (2026-12-12)

- Kész: Kali OSINT- és forenzikus sheet (35 eszköz), Windows Wi-Fi/fiók/USB szakasz (10 új eszköz),
  hordozható gyűjtő (`.pyz`), `cmddeck-bundle` v1 import előnézettel, adathalmaz-törlés.
- Elfogadás: Kali 2026.2 (WSL) csomag a Windows-gépen „Importált (Kali 2026.2)” jelzéssel jelent meg
  (108 forrás); Ubuntu 24.04 (WSL) külön adathalmazként (77 forrás). A 3.3 parancsai Windows 11-en
  (10.0.26300, normál jog) kipróbálva; a `netsh wlan export` és `net user <név> *` szándékosan nem futott.
- Talált és javított hiba: WSL-disztribúciók a Windows gépnevét öröklik → azonos ujjlenyomat;
  Linuxon az ujjlenyomat most `/etc/machine-id`-t is tartalmaz.

## M5 állapot (2026-12-12)

- Kész: HU/EN felület (i18n-szótárak, kétnyelvű katalógus: 661 szöveg + 86 szintaxis angolul,
  kétnyelvű szerverhibák), Windows–Linux megfeleltetési nézet (26 pár), forenzikus címke minden
  példán (162/162) és szűrő, tldr-import (parancssor és felület), migráció 0005.
- Elfogadás: a megfeleltetési nézet működik (Edge-próba); nyelvváltás után az összes vizsgált
  nézetben (4 sheet, 4 adatlap × 8 fül, Import, Változások, Megfeleltetés) nincs magyar felirat;
  a tldr-eredet látható (állapot: „Importált (… tldr …)”, „tldr · CC BY 4.0” jelvény, forrásmegjelölés).
- Szakmai javítások: `mount -o ro` → „módosíthat” (ext3/4 journal; javaslat: `ro,noload`),
  `ipconfig /flushdns` → „módosíthat” (illékony bizonyíték), `netsh wlan export` / `wlanreport` →
  „módosíthat”; `net user` helyőrzője `username` (a helyi súgó is így írja).
- Nyitott: valódi tldr-pages kiadás importja nem futott (nincs a gépen, letöltés nincs) – a terv
  11. nyitott kérdése („melyik tldr-kiadás”) továbbra is döntésre vár.

## M6 állapot (2026-12-12)

- Kész: PyInstaller-csomag (onedir, közös `packaging/cmddeck.spec`), Windows Inno Setup telepítő
  (felhasználói szint), hordozható ZIP (`portable.txt` → `data` mappa), Debian/Ubuntu .deb,
  `backup` / `restore` / `stop` / `version` parancs, frissítés előtti automatikus mentés,
  visszalépés elleni védelem (`SchemaTooNewError`), példányleállító végpont (példánytitokkal).
- Tesztmátrix (lefutott): Windows telepítő és ZIP ékezetes, szóközös útvonalon; helyi súgógyűjtés
  (Windows: 20 ok, 38 súgó nincs frissítve; Ubuntu WSL: 77 ok, 17 nincs telepítve); sc.exe-sablon;
  Kali-csomag importja mindkét csomagba (108 forrás); mentés, visszaállítás, frissítés (séma 3 → 5
  valódi M3-adatbázissal, futó példány melletti telepítővel is); keresés, másolás, nyomtatási nézet,
  billentyűzet, 360/1366 px; 0 konzolhiba, 0 külső kérés.
- Javított hibák a csomagolt próbán: relatív útvonalú mentésnél kivétel; pufferelt kimenet
  átirányításkor; futó példány mellett a telepítő frissítése megszakadt (Restart Manager nem zárja
  be a konzolos szervert) → `stop`; a gyűjtő-.pyz SHA-256-ja eltért Windows és Linux között.
- Nyitott: .deb építése Ubuntu 22.04-en (glibc 2.35); natív Debian 12/13 és Ubuntu 22.04 próba;
  hálózatról ténylegesen leválasztott (tűzfalas) futtatás; kódaláírás (SmartScreen figyelmeztet).

## M7 állapot (2026-12-12)

- Kész: saját parancsok (több platform, példák, áttekintés), saját példa beépített parancshoz, saját
  kategóriák (fa, alkategória, ciklusvédelem), jegyzetek (kereshetők), kedvencek, JSON-export/-import
  előnézettel (felület és CLI), migráció 0006 (`datasets` újraépítése `user` fajtával, eredetjelölés).
- Tesztek: pytest 239 (ebből M7: 32), vitest 53 (ebből M7: 12), Edge E2E valódi M5-adatbázis másolatán
  (0005 → 0006 migráció előtti mentéssel), EN-nézetben csak a saját tartalom magyar, 360 px túlcsordulás 0,
  0 konzolhiba, 0 külső kérés.
- Javított hibák a próbán: adatlap frissítéskor visszaugrott az Áttekintés fülre; új parancs nem volt
  menthető üres példasorral; keskeny kijelzőn a szerkesztő az adatlap alatt nyílt meg.
- Nyitott: a telepítők (2.0.0b1) még M6-os állapotúak – új kiadás kell (b2); .deb építése Ubuntu 22.04-en.

## 2.0.0b2 állapot (2026-12-12)

- Katalógus: Kali 86, Linux 35, Windows 40 program; 207 gyűjtőbejegyzés. pytest 239, vitest 53, tsc 0 hiba.
- Kiadás: Windows setup + hordozható ZIP, .deb (Ubuntu 24.04 WSL-ben építve és telepítve, majd eltávolítva).
- Javítva: build_deb.sh SIGPIPE (`ldd --version | head` pipefail mellett).
- NEM FUTOTT: valódi Debian/Ubuntu gépen telepítés; az új Kali programok súgójának gyűjtése a felhasználói gépen.

## M8 állapot (2026-12-12)

- Gyökér → rendszer: `WINDOWS_ROOTS` (windows, windows-cmd), `MIXED_ROOTS` (git, docker), minden más Linux.
- Tesztek: pytest 251 (ebből M8: 12), vitest 53, tsc 0 hiba; Edge E2E: hat új gyökér megnyitása, git adatlap, 360 px túlcsordulás 0,
  konzolhiba 0, külső kérés 0.
- Gyűjtés ezen a gépen (Windows 11): minden új CMD-, net-, PowerShell- és git-bejegyzés ok. Javítva: 7 súgó stderr-re ír
  (csatorna: both); a `find` a Windows find.exe-t teljes úttal hívja (a PATH-on a Git find-ja előbb lehet), kilépési kód 0.
- WSL (Ubuntu 24.04, Kali 2026.2): git man-oldalak, dpkg/apt-*, lsb_release, update-alternatives, dpkg-reconfigure, snap (Ubuntu) ok.
- Proxmox: a 12 man-gyűjtő Proxmox VE gazdagépen (Debian 13) a hordozható gyűjtővel ok, importálva (2026-12-12).
- NEM FUTOTT: Docker (nincs Docker sem Windowson, sem WSL-ben),
  debsums/needrestart/aptitude (nincsenek telepítve).

## M9 állapot (2026-12-12)

- Vezetett folyamatok: 5 folyamat, 33 lépés (`catalog/guides.json`), API: `GET /api/v1/guides[?os=]`, `GET /api/v1/guides/{id}`.
- Tesztek: pytest 261 (ebből M9: 10), vitest 59 (ebből M9: 6), tsc 0 hiba.
- Edge E2E: lista és Windows-szűrő, lépés pipálása (nyelvváltás után is megmarad), adatlap megnyitása lépésből, kapcsolódó link a
  Kali-sheetről, angol nézetben nincs magyar szöveg, 360 px túlcsordulás 0 (javítva: a lépésrács minmax(0, 1fr)), konzolhiba 0, külső kérés 0.
- NEM FUTOTT: a folyamatok parancsait nem futtattuk végig valódi hibahelyzetben (a CMDDeck nem futtat parancsot; a szintaxis a katalógus
  változataival egyezik).

## M10 állapot (2026-12-12)

- Verziók: `GET /api/v1/variants/{id}/versions`; AI: `GET/PUT /api/v1/settings/ollama`, `GET /api/v1/ollama/models`,
  `POST /api/v1/variants/{id}/ai-draft`, `POST /api/v1/variants/{id}/ai-approve`, `DELETE /api/v1/ai-texts/{id}`. Új modul: `ollama.py`.
- Tesztek: pytest 279 (ebből M10: 18 – loopback-szabály, proxy figyelmen kívül hagyása, piszkozat nem mentődik jóváhagyás nélkül,
  katalógus-újratöltés után megmarad), vitest 66 (ebből M10: 7), tsc 0 hiba.
- Edge E2E (hamis, 127.0.0.1-en futó Ollamával): távoli cím elutasítva, modellválasztás, piszkozat → szerkesztés → jóváhagyás → jelvény,
  verziótáblázat (Debian 12 / Ubuntu 24.04, 3 eltérő sor), angol nézet, törlés, 360 px túlcsordulás 0; a böngésző nem fordult
  sem külső címhez, sem közvetlenül az Ollamához.
- NEM FUTOTT: valódi Ollama-modell (ezen a gépen nincs Ollama telepítve); a válasz minősége ezért nem mért.

## Közös katalógus / szerver mód állapot (2026-12-13)

- Kész:
  - `0007_server_users` migráció; `accounts.py` (scrypt, belépésfékezés);
  - `cmddeck serve` / `cmddeck user`;
  - API-őr (bejelentkezés, szerepek, Origin, CSRF, letiltás, tiltott helyi végpontok);
  - belépőképernyő, felület olvasó szerephez;
  - `packaging/proxmox/create-cmddeck-lxc.sh` és README.
- Tesztek: pytest 306 (ebből szerver mód: 27), vitest 74 (ebből szerver mód: 8), tsc 0 hiba.
- E2E: helyi HTTPS-szerveren (127.0.0.1:18443, saját aláírású tanúsítvány), Edge-ben futott:
  - hibás belépés; olvasónál rejtett szerkesztőgombok, API-szinten 403;
  - kijelentkezés után 401; szerkesztői mentés 200;
  - EN felület; 360 px túlcsordulás nélkül; 0 konzolhiba, 0 külső kérés.
- Javítva: a Windows-sheet kulcskapcsoló-táblázata 360 px-en túlcsordult.
- Valódi Proxmox VE (2026-12-13), a felhasználó futtatta:
  - az LXC létrejött, és a szolgáltatás fut;
  - a belépés HTTPS-en, szerkesztő fiókkal működik;
  - a hálózat /24, az átjáró az alhálózaton kívül van (onlink): működött.
- Hiba és javítás: a `pct enter` után a `cmddeck-user` nem volt a PATH-ban (/usr/local/sbin).
  A segédparancs mostantól a /usr/bin-be kerül; a `--update` a meglévő konténert is javítja.
- A `--update` a 2.0.0b7-tel valódi Proxmox VE-n lefutott (a felhasználó futtatta): a konténerben
  2.0.0b7 fut.
- NEM FUTOTT: shellcheck (nincs telepítve; csak `bash -n` futott).

## Arculat (CMDDeck 2.0 Brand Kit) állapot (2026-12-13)

- Beépítve:
  - színek (lila szöveghez AA-kontrasztú árnyalat);
  - vízszintes logó a fejlécben, álló logó a belépőképernyőn;
  - favicon (SVG + ICO);
  - kategóriaikonok (felirattal; ahol nincs illő ikon, marad az emoji, pl. Docker, Git);
  - hatásikonok, figyelmeztető ikon;
  - Windows ICO, Linux hicolor ikonok (SVG + 9 PNG méret);
  - GitHub-banner.
- A régi `packaging/make_icons.py` megszűnt; az ikonok a kitből jönnek, a tárolóban vannak.
- Tesztek: pytest 306, vitest 74, tsc 0 hiba.
- E2E (Edge, helyi mód):
  - 159 kép betöltődik, 0 hiba, 0 CSP-hiba, 0 külső kérés, favicon.ico 200;
  - 360 px túlcsordulás nélkül; nyomtatási nézet rendben.
- Csomagépítés lefutott: .deb (10 hicolor ikonfájl) és Windows-telepítő.
- NEM FUTOTT:
  - az ikonok megjelenése a Windows Start menüben / GNOME, Xfce alkalmazásmenüben;

## Súgóadatok átvitele a szerverre (2026-12-13)

- Új: `cmddeck export-bundle [ADATHALMAZ ... | --all] [--out fájl|mappa]`.
  - Gyűjtött vagy importált adathalmazból `own_machines` csomagot ír.
  - Változatonként, forrásfajtánként és futtatókörnyezetenként csak a legutóbbi érvényes forrást írja ki.
  - A gépnév nem kerül bele, és meglévő fájlt nem ír felül.
  - A szerveren importálva ugyanaz az azonosító és címke jön létre; a helyben gyűjtött adat ott „importált”.
- Tesztek: `tests/test_export_bundle.py` (6).
- Valódi adatokkal:
  - a telepített CMDDeckből exportálva: Windows 166 forrás, Kali 2026.2 136 forrás;
  - friss adatbázisba próbaimportálva: 0 kihagyott forrás.
- NEM FUTOTT: az import a Proxmox-szerveren (a felhasználó végzi a böngészőben).

## Nyilvános közzététel előkészítése (2026-12-13)

- MIT licenc (`LICENSE`), amely a .deb, a telepítő és a hordozható ZIP része is.
- A saját IP-címek és a gépnév helyén általános példák állnak; a tesztekben kitalált gép-ujjlenyomatok vannak.
- A mintasúgók (`catalog/sample`) leírásait saját szavakkal fogalmaztuk át.
- A Windows-, Debian-, Ubuntu- és Kali-piktogramot és az előnézeti képeket védjegy miatt eltávolítottuk; helyettük semleges ikonok állnak.
- A git-előzmény új, tiszta kezdő committal indul; a régi kiadások (b1–b9) törölve.

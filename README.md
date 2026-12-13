# CMDDeck 2.0

![CMDDeck 2.0](docs/assets/github-banner.png)

Offline Linux- és Windows-parancsreferencia, magyar nyelvű rendszergazdai tudástár.
Terv: [CMDDeck-plan-v2.0.md](CMDDeck-plan-v2.0.md). Állapot: **2.0.0b10** (előzetes kiadás, M0–M10 és közös katalógus).

A program **nem futtat parancsot**: megmutatja, összeállítja és másolhatóvá teszi.

## Szerkezet

| Mappa | Tartalom |
|---|---|
| `backend/cmddeck/` | Indító, API, biztonság, SQLite + migrációk, katalógusbetöltő, keresés, összeállító |
| `frontend/` | React + TypeScript + Vite felület (kategóriafa, sheet, 8 fülű adatlap, összeállító) |
| `catalog/` | Kategóriák, programok (`tools/`), megfeleltetések, összeállítók, próbaadat (`sample/`) |
| `tests/` | pytest (adatbázis, betöltés, keresés, összeállító, API, feldolgozás) |
| `docs/` | M0-leltár és hiánylista, Linux tesztlépések |

## Telepítés és indítás

A kész csomagok a [GitHub-kiadások](https://github.com/DarkHeadShadow/CMDDeck/releases)
oldalán vannak. Mindegyik mellett ott a `SHA256SUMS.txt`; letöltés után érdemes ellenőrizni:

```powershell
Get-FileHash .\CMDDeck-<verzió>-setup-x64.exe -Algorithm SHA256   # Windows
```
```bash
sha256sum -c SHA256SUMS.txt --ignore-missing                       # Linux
```

Három telepítési mód van. Az első kettő egy gépen, egy felhasználónak szól, a harmadik közös:

| Mód | Fájl | Mikor válaszd |
|---|---|---|
| Windows telepítő | `CMDDeck-<verzió>-setup-x64.exe` | Windows 11 x64, saját gépre |
| Windows hordozható | `CMDDeck-<verzió>-portable-x64.zip` | telepítés nélkül, pl. USB-kulcsról |
| Debian / Ubuntu | `cmddeck_<verzió>_amd64.deb` | Debian 13 vagy Ubuntu 24.04 (glibc ≥ 2.39), amd64 |
| Közös katalógus (szerver) | `.deb` + `create-cmddeck-lxc.sh` | több felhasználó böngészőből, Proxmox LXC-ben – lásd [packaging/proxmox/README.md](packaging/proxmox/README.md) |

A helyi mód internetet nem használ, és csak a saját gépről (`127.0.0.1`) érhető el.

### Windows – telepítő

1. Futtasd a `CMDDeck-<verzió>-setup-x64.exe` fájlt. Rendszergazdai jog nem kell; a program
   a `%LOCALAPPDATA%\Programs\CMDDeck` mappába kerül.
2. A SmartScreen „Ismeretlen közzétevő” figyelmeztetést adhat (a telepítő nincs aláírva):
   **További információ → Futtatás mindenképp**.
3. Választható: asztali ikon. A telepítő végén a CMDDeck azonnal elindítható.

**Indítás:** Start menü → **CMDDeck** (vagy az asztali ikon). Megnyílik egy konzolablak és a
böngésző a CMDDeck felületével. A konzolablakot ne zárd be, amíg használod.

### Windows – hordozható ZIP

1. Bontsd ki egy írható mappába (pl. `D:\CMDDeck`). A `Program Files` alá ne tedd.
2. Indítás: a mappában a `cmddeck.exe`. Az adatok a mappán belüli `data` alá kerülnek.

### Debian / Ubuntu

```bash
sudo apt install ./cmddeck_<verzió>_amd64.deb
cmddeck                      # vagy az alkalmazásmenüből: CMDDeck
```
A program az `/opt/cmddeck` alá, az indító a `/usr/bin/cmddeck` helyre kerül. Régebbi glibc-vel
(Debian 12, Ubuntu 22.04) a csomag nem települ.

### Használat, leállítás

- **Leállítás:** a felület fejlécében a **Kilépés** gomb, vagy a konzolablak bezárása, vagy
  parancssorból `cmddeck stop`.
- **Ha már fut** és újra elindítod, nem indul második példány: új böngészőlap nyílik a futóhoz.
- **Böngésző nélkül:** `cmddeck --no-browser` csak kiírja az egyszer használható indító címet;
  ezt másold a böngészőbe. A cím egyszer használható – újabb laphoz indítsd újra a `cmddeck`-et.
- „Nincs érvényes munkamenet” üzenet: a lapot nem az indító nyitotta (pl. könyvjelzőből vagy
  a böngésző újraindítása után). Indítsd el újra a CMDDecket.

### Adatok helye

| Mód | Adatkönyvtár |
|---|---|
| Windows telepítő | `%LOCALAPPDATA%\CMDDeck` |
| Windows hordozható | `<a kibontott mappa>\data` |
| Linux | `~/.local/share/cmddeck` (vagy `$XDG_DATA_HOME/cmddeck`) |

Mindegyik felülírható a `CMDDECK_DATA_DIR` környezeti változóval. Az aktuális helyet a
`cmddeck version` írja ki. Mentés, visszaállítás és frissítés: lásd a
[Telepítők, mentés, frissítés](#telepítők-mentés-frissítés-m6) részt.

## Futtatás forrásból (fejlesztőknek)

Python 3.12 és – csak a felület fordításához – Node.js kell.

Windows 11 (PowerShell):
```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
cd frontend; npm ci; npm run build; cd ..
.venv\Scripts\cmddeck
```

Debian / Ubuntu:
```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
(cd frontend && npm ci && npm run build)
.venv/bin/cmddeck
```

## Tesztek

```bash
.venv/Scripts/python -m pytest -q                       # Linuxon: .venv/bin/python
cd frontend && npx tsc -b --noEmit && npx vitest run
```

## Fejlesztés élő újratöltéssel

```bash
.venv/Scripts/cmddeck --no-browser          # kiírja a portot és az indító URL-t
# másik terminálban (a portot a fenti kimenetből):
cd frontend && CMDDECK_API=http://127.0.0.1:<port> npm run dev
# majd a böngészőben: http://localhost:5173/launch?token=<a kiírt token>
```

## Biztonsági döntések

- Csak `127.0.0.1`-en, szabad porton figyel; Host-ellenőrzés (DNS-rebinding ellen).
- Egyszer használatos indító azonosító → HttpOnly, SameSite=Strict munkamenet-süti.
- Minden módosító kérés CSRF-tokent és saját Origint kér. Szigorú CSP: csak saját erőforrás.
- Nincs parancsot, útvonalat vagy URL-t futtató végpont; az összeállító csak szöveget ad,
  szabad értéket csak típusos, engedélyező listával ellenőrzött formában fogad.
- Windowson az álnévvel ütköző programok mindig `.exe` alakban jelennek meg (`sc.exe`, `curl.exe`, `where.exe`).

## Helyi súgógyűjtés (M2)

- Parancssorból: `cmddeck collect --all` vagy `cmddeck collect robocopy-help get-disk-ps`.
- A felületen: a **Gyűjtés** gomb.
- Csak a `catalog/collectors.json` rögzített, átnézett parancsai futnak:
  - shell nélkül, 10 s és 2 MiB korláttal;
  - internet, Update-Help és telepítés nélkül.
- A sikertelen gyűjtés nem írja felül a korábbi érvényes forrást.
- Az azonos tartalom nem duplikálódik.
- Változáskor új pillanatkép és diff készül, az ellenőrzött magyar szöveg pedig „Újraellenőrzendő” állapotba kerül.

## Elemző, igazolás, változások (M3)

- **Elemző:** man, `--help`, CMD `/?` (`/X`, `/X:érték`, `Címke:` és `:: Alcím :` szakaszok) és Get-Help.
  - Kinyeri a szintaxist a forrásból.
  - Ha az elemző változik (`PARSER_VERSION`), induláskor a tárolt nyers súgóból újraépíti a szakaszokat és a kapcsolókat.
- **Kapcsolók fül:** a katalógus magyar szövege és az eredeti angol leírás egymás mellett, három jelzéssel:
  - „Helyben igazolt”;
  - „Nem szerepel a helyi súgóban”;
  - „Nem igazolt” (nincs helyi súgó).
- **Dokumentáció fül:** a magyar szöveg szakaszonként az eredeti mellett, a megváltozott forrásnál „Mi változott?” gombbal.
- **Összeállító:** ha van ezen a gépen gyűjtött súgó, csak az abban szereplő kapcsoló és érték választható; az API ugyanezt ellenőrzi.
- **Változások gomb:** a gyűjtés által észlelt súgóváltozások listája, különbséggel és „Tudomásul vettem” jelöléssel. A diff megmarad.

## Kali-gyűjtő és import (M4)

```powershell
# 1. Hordozható gyűjtő építése (csak standard könyvtár, reprodukálható zip):
cmddeck build-collector            # -> dist/cmddeck-collector.pyz
```
```bash
# 2. Kalin (vagy más Linuxon), hálózat nélkül, telepítés nélkül:
python3 -I cmddeck-collector.pyz --list          # mit gyűjtene
python3 -I cmddeck-collector.pyz --out kali.cmddeck.json
```
```powershell
# 3. Vissza a CMDDeck-gépen: előnézet, majd megerősítés
cmddeck import kali.cmddeck.json   # vagy a felületen: Import gomb
```

- A csomag (`cmddeck-bundle` v1) „saját gépek” exportja: eredeti súgószöveget tartalmaz,
  **nem terjeszthető**. Csak gép-ujjlenyomatot visz, gépnevet nem.
- Az importált forrás mindig „Importált (Kali 2026.2)” jelzést kap, sosem „helyben ellenőrzött”.
- Minden forrásgép+disztribúció külön adathalmaz (`imported-<ujjlenyomat>-<disztró>`), a
  felületen az Import panelen törölhető. Az ismételt import csak a változást rögzíti.
- Új sheetek: Kali OSINT, Kali forenzika (figyelmeztető sávval), Windows Wi-Fi / fiókok / USB.

## Nyelv, megfeleltetés, forenzikus címke, tldr (M5)

- **HU/EN váltás:** a fejléc `HU` / `EN` gombja. A választás a böngészőben marad (localStorage).
  Felületi feliratok: `frontend/src/i18n/hu.ts` és `en.ts`; az angol szótár típusa kikényszeríti,
  hogy minden magyar kulcsnak legyen angol párja (hiány = `tsc`-hiba). A katalógustartalom külön
  `*_en` mezőkben (`en`, `summary_en`, `syntax_en`, `warning_en`, `note_en` …). Ami csak magyarul van
  meg (pl. a minta-magyarázatok), az angol felületen `HU` jellel és `lang="hu"` jelöléssel látszik.
  Az eredeti súgó mindig a saját nyelvén jelenik meg. A szerver hibaüzenetei: `detail` (magyar) és
  `detail_en`.
- **Windows–Linux megfeleltetés:** fejléc → „Megfeleltetés”: kétoszlopos, szűrhető nézet,
  shelljelvénnyel (CMD / PowerShell); névre kattintva nyílik az adatlap.
- **Forenzikus címke:** minden katalóguspélda `no_modify` („bizonyítékot nem módosít”) vagy
  `may_modify` („módosíthat”) – a katalógus betöltése enélkül hibát ad. A vizsgált adatot nézi
  (bemenet, eszköz, képfájl, élő rendszer); a kimenet külön célhelyre írása nem módosítás. A fejléc
  „Forenzikus” szűrője minden kategóriára és a keresésre is hat; a kártya csak a szűrőnek megfelelő
  példákat mutatja.
- **tldr-import (offline):** a CMDDeck nem tölt le semmit. A tldr-pages kiadás zip-fájlját vagy
  kibontott mappáját a felhasználó adja:

  ```powershell
  cmddeck import-tldr tldr.zip --release 2.3      # előnézet, majd megerősítés (vagy --yes)
  ```
  vagy a felületen: Import → „tldr-pages import”. Csak a katalógusban szereplő programok oldalai
  kerülnek be (Windows-változat: `windows/`, Linux: `linux/`, különben `common/`), „Importált (tldr
  2.3)” jelzéssel, CC BY 4.0 forrásmegjelöléssel. A tldr-példák hatása és forenzikus címkéje nincs
  besorolva („Hatás nincs besorolva”), állapotuk „Nem tesztelt”. Magyar fordítás (`pages.hu`) esetén
  a betűre egyező parancs magyar leírása is bekerül. Az adathalmaz az Import panelen törölhető.

## Telepítők, mentés, frissítés (M6)

Kiadott fájlok (`dist/release/`, ellenőrzőösszeg: `SHA256SUMS-*.txt`):

| Fájl | Rendszer | Program | Adatok |
|---|---|---|---|
| `CMDDeck-<v>-setup-x64.exe` | Windows 11 x64, rendszergazda nélkül | `%LOCALAPPDATA%\Programs\CMDDeck` | `%LOCALAPPDATA%\CMDDeck` |
| `CMDDeck-<v>-portable-x64.zip` | Windows 11 x64, telepítés nélkül | a kibontott mappa | `<mappa>\data` (a `portable.txt` jelzi) |
| `cmddeck_<v>_amd64.deb` | Debian/Ubuntu amd64 | `/opt/cmddeck`, indító `/usr/bin/cmddeck` | `~/.local/share/cmddeck` |

```text
cmddeck                      # indítás (a konzolablak bezárása leállítja)
cmddeck stop                 # a futó példány leállítása (a telepítő is ezt hívja frissítés előtt)
cmddeck backup [--out f]     # mentés futás közben is (SQLite backup API); alapból <adat>/backups
cmddeck restore <f> [--yes]  # csak leállított programmal; előtte automatikus pre-restore mentés
cmddeck version              # verzió, sémaverzió, adatkönyvtár
```

- **Frissítés:** Windowson az új telepítő a régire telepíthető (a futó példányt leállítja), ZIP-nél
  az új tartalom a régi mappára másolható (a `data` maradjon), Linuxon `sudo apt install ./cmddeck_….deb`.
  Az első induláskor a migráció előtt automatikus `pre-update-v<régi>` mentés készül.
- **Visszalépés:** újabb sémájú adatbázissal a régebbi program nem indul (kilépési kód 3), és újabb
  programból készült mentést sem állít vissza.
- **Eltávolítás** az adatokat sosem törli.

Építés (a build sem tölt le semmit, ha az eszközök megvannak):

```powershell
pwsh packaging\windows\build_windows.ps1        # PyInstaller + ZIP + Inno Setup 6
```
```bash
PYTHON=~/cmddeck-build/bin/python packaging/linux/build_deb.sh   # Linuxon / WSL-ben
```

A .deb csak az építő gépnél nem régebbi glibc-n fut (a `Depends: libc6 (>= …)` ezt rögzíti):
a minden célrendszert lefedő kiadást Ubuntu 22.04-en (glibc 2.35) kell építeni.

## Saját tartalom (M7)

- **Kedvencek:** ☆ gomb minden kártyán és adatlapon; a fa tetején „★ Kedvencek” nézet.
- **Saját jegyzetek** fül: jegyzetek bármely parancshoz (kereshetők), beépített parancs saját kategóriába sorolása.
- **Saját példa** a Példák fülön bármely parancshoz (hatás- és forenzikus címkével); csak a saját szerkeszthető/törölhető.
- **+ Új parancs:** saját parancs több platformváltozattal (Linux bash / Windows PowerShell, CMD), szintaxissal, példákkal.
  A CMDDeck ezt sem futtatja, csak tárolja és kimásolhatóvá teszi.
- **+ Saját kategória** a fa alján; szerkesztés/törlés a megnyitott saját kategória tetején.
- **JSON-mentés:** Import panel → „Saját adatok”: letöltés és visszatöltés előnézettel (új / frissül / változatlan / kihagyva).
  Ismételt import nem duplikál; jegyzetütközésnél az újabb módosítás marad.

```text
cmddeck export-user [--out fájl]     # saját tartalom JSON-ba
cmddeck import-user <fájl> [--yes]   # előnézet, majd véglegesítés
```

A saját tartalom külön adathalmazban (`user`) és `u-` előtagú azonosítókkal él: a katalógus
újratöltése, a gyűjtés és a tldr-import nem írja felül. Séma: 0006-os migráció (előtte automatikus mentés).

## Katalógusbővítés (2.0.0b2)

- Kali: 35 → 86 program. Új kategória **Kali – hálózati felderítés** (hálózat/forgalom, web/TLS; figyelmeztetés a lap tetején):
  nmap, netdiscover, arp-scan, masscan, tcpdump, tshark, traceroute, sslscan, sslyze, whatweb, wafw00f, nikto, gobuster, ffuf, dirb.
- OSINT: fierce, sublist3r, dnstwist, exiv2, mat2, valamint **GitHubról telepíthető** alkategória (telepítő paranccsal):
  subfinder, httpx, dnsx, katana, assetfinder, waybackurls, gau, waymore, photon, shodan, cloud_enum, osmedeus.
- Forenzika: ewfverify, guymager, hashdeep, ssdeep, fsstat, tsk_recover, mactime, scalpel, extundelete, ext4magic, pdfid, pdf-parser,
  olevba, steghide, regripper; új alkategória **Kártevő, rootkit, bináris**: chkrootkit, rkhunter, clamscan, radare2.
- Linux csomagfrissítés: apt update / list --upgradable / upgrade / full-upgrade / --simulate / autoremove; új: apt-get
  (update, upgrade, dist-upgrade, -s), do-release-upgrade (Ubuntu), unattended-upgrade --dry-run.
- Szándékosan kimaradt (terv, etika): jelszótörők (hydra, john, hashcat, medusa), hitelesítőadat-kinyerők (mimikatz, responder,
  h8mail, gitleaks/trufflehog mások tárolóin), személykeresők (sherlock, maigret, holehe, ghunt, social-analyzer), elárasztók (hping3 flood, slowloris).
- Új man-gyűjtők az új programokhoz; mérés Kali 2026.2 és Ubuntu 24.04 WSL-en (bejegyzésenként a note_hu-ban).

## Új kategóriák (M8)

- **Windows CMD** önálló gyökér (Windows-gyökérként kezelve): 42 új CMD-parancs (fájlok, szöveg, rendszer, lemezek, hálózat,
  jogok, parancssor), plusz a vegyes Windows sheet CMD-programjai és 9 hálózati parancs (net use/share/view/session, nbtstat,
  netsh interface/advfirewall/winhttp, w32tm). A ping, find, nslookup a meglévő program Windows-változata lett.
- **Windows hálózat (PowerShell)**: Get-NetAdapter, Get-NetTCPConnection, Get-NetUDPEndpoint, Get-NetRoute, Get-NetNeighbor,
  Get-DnsClientCache, Get-DnsClientServerAddress, Test-Connection, Get-NetFirewallRule/-Profile, Get-NetConnectionProfile,
  Get-SmbShare, Invoke-WebRequest.
- **Debian**: dpkg, dpkg-query, apt-cache, apt-mark, apt-file, aptitude, lsb_release, dpkg-reconfigure, update-alternatives,
  debsums, needrestart; az apt, apt-get, unattended-upgrade, systemctl, journalctl, sudo is ide kapcsolva. **snap** (Ubuntu).
- **Proxmox VE**: qm, pct, pvesm, vzdump, qmrestore, pveam, pvesh, pvecm, ha-manager, pveversion, pveperf, pvesubscription.
- **Docker** és **Git** vegyes gyökér (a platformszűrő választja a Linux/Windows változatot): 16 docker, 29 git alparancs.
- Gyűjtők: CMD `X /?`, `net help X`, PowerShell Get-Help, Linuxon man; Windowson `git <alparancs> -h` (a `git help`
  böngészőt nyitna), Docker `docker <alparancs> --help` (csak a CLI kell).

## Vezetett folyamatok (M9)

- A fában a **🧭 Vezetett folyamatok** elem: lépésenkénti útmutatók, a platformszűrő szerint (a disztribúciók Linuxnak számítanak).
  - Saját hálózat felmérése nmap-pel (6 lépés), forgalom rögzítése és elemzése tshark-kal (7),
    Windows: nincs internet – hálózati hibaelhárítás (8), Windows: rendszerfájlok és lemez javítása DISM → SFC → CHKDSK (6),
    Linux: megtelt a lemez (6).
- Lépésenként: magyarázat, másolható parancs, hatásjelvények, forenzikus címke, várható eredmény, „Adatlap” gomb.
  A CMDDeck a parancsokat nem futtatja.
- A pipált lépéseket a böngésző tárolja (localStorage, gépenként); „Újrakezdés” törli. A mentésbe nem kerül.
- A kapcsolódó kategória sheetjén (pl. Kali – hálózati felderítés) link mutat a folyamatra.
- Forrás: `catalog/guides.json`. Betöltéskor ellenőrizve: kétnyelvű szöveg, minden parancsos lépés hatás- és forenzikus
  besorolású, a hivatkozott változat és kategória létezik – hibás fájl esetén semmi nem íródik.

## Verziókülönbségek és AI-piszkozat (M10)

- **Verziók összevetése** (adatlap → Dokumentáció fül alja): ugyanannak a változatnak az azonos fajtájú súgóit
  (man a man-nel, --help a --help-pel) kapcsolószinten veti össze, gépenként/verziónként, időrendben (legfeljebb 6 oszlop).
  Kiemelve: ami nem minden verzióban van meg, vagy a leírása eltér. A próbaadat nem számít.
- **AI-piszkozat (opcionális, helyi Ollama)**: ⚙ Beállítások → bekapcsolás, cím, modell. Alapból kikapcsolva.
  - Csak a saját gépen futó Ollamához kapcsolódhat (127.0.0.1, localhost, ::1); a szerver minden más címet elutasít,
    rendszerproxyt és átirányítást nem követ – a súgó szövege nem hagyja el a gépet.
  - Áttekintés / Kimenetek / Hibák fülön „🤖 AI-piszkozat kérése”: a modell csak a helyben gyűjtött eredeti súgó alapján ír.
    Az eredmény „AI-piszkozat – nem ellenőrzött” jelzésű, szerkeszthető, és **csak kézi jóváhagyás után** mentődik
    (saját adatként, `ai:<modell>` szerzővel, „🤖 AI-szöveg, jóváhagyva” jelvénnyel); törölhető. Katalógusszöveg így nem törölhető.
  - A jóváhagyott AI-szöveg a teljes adatbázis-mentésbe bekerül, a saját tartalom JSON-exportjába (M7) nem.

## Közös katalógus – szerver mód (Proxmox LXC)

Egyetlen példány a helyi hálózaton, böngészőből, HTTPS-en, saját fiókokkal. A szerepek:
`reader` (olvasó) és `editor` (szerkesztő).

```
cmddeck serve --config /etc/cmddeck/server.json     # hostnames, port (8443), cert, key
cmddeck user add|list|passwd|role|disable|enable|delete
```

- Minden API-kérés bejelentkezést kér; kivétel az állapotlekérdezés és a belépés.
- Módosító kérésnél Origin- és CSRF-ellenőrzés van, a sütik Secure, HttpOnly és SameSite=Strict beállításúak.
- A fiók letiltása és a szerepváltás azonnal hat; 12 óra tétlenség után a munkamenet lejár.
- A belépés 5 hibás próbálkozás után egyre hosszabb ideig vár.
- A helyi mód indító és leállító végpontjai (`/launch`, `/api/v1/instance/*`, `/api/v1/shutdown`) szerver módban nem érhetők el.

Telepítő szkript és leírás: [packaging/proxmox/](packaging/proxmox/README.md).

## Arculat

A logók, ikonok és színek forrása a [CMDDeck-2.0-Brand-Kit](CMDDeck-2.0-Brand-Kit/BRAND_GUIDELINES.md).

| Hol | Mi |
|---|---|
| `frontend/src/styles.css` | a kit színei. A lila szöveghez világosabb árnyalat (`#b06bf8`), mert a kit `#a855f7` színe a kártyafelületen csak 4,4:1 kontrasztú. |
| `frontend/src/brand.tsx` | logók, kategória- és hatásikonok. Az ikon mellett mindig szöveges felirat áll. |
| `frontend/public/` | favicon |
| `packaging/windows/cmddeck.ico` | Windows-ikon (program, telepítő, parancsikonok) |
| `packaging/linux/cmddeck.svg`, `packaging/linux/icons/` | Linux hicolor ikonok, 16–512 px |
| `docs/assets/github-banner.png` | banner a README tetején |

A Windows-, Debian-, Ubuntu- és Kali-piktogram védjegy miatt nincs a tárolóban; ezeknél a rendszereknél
semleges ikon (terminál, PowerShell) áll, a név mindig ki van írva.
## Licenc

A CMDDeck forráskódja és katalógusa [MIT licencű](LICENSE).

| Összetevő | Licenc |
|---|---|
| JetBrains Mono betűkészlet (beépítve) | SIL Open Font License 1.1 |
| Python-futtatókörnyezet és könyvtárak (a telepítőkben) | PSF, MIT, BSD |
| Importált tldr-pages tartalom (nem része a tárolónak) | CC BY 4.0 |

A helyben gyűjtött vagy importált eredeti súgószöveg (man-oldalak, Microsoft-súgó) nem része a
tárolónak és a kiadásoknak. A licencük miatt csak saját gépek között használható.

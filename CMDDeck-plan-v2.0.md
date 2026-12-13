# CMDDeck – fejlesztési terv 2.0 (újrakezdés nulláról)

**2026. december 12. · Windows 11 / Debian / Ubuntu · Kali mint forrásgép · x86-64**

> **Mi ez?** Önálló, nulláról induló terv Szabi 2026-12-12-i leírása alapján. A korábbi változatok (1.0, 1.1, 1.2) és a kész M0/M1 kód megmaradnak a projektmappában. Ebből a tervből nem kötelező építeni rájuk, de a kód ugyanazzal a technológiával készült, így az M0 és M1 gyorsabb lehet, ha átveszünk belőle részeket (lásd 13. fejezet). Az 1.2-es tervből és a kritikai átnézésből a bevált tanulságok átkerültek.

## 1. Cél

Webes felületen futó, **offline** Linux- és Windows-parancsreferencia, kategóriákba rendezett cheat sheetekkel, magyar nyelven. A program a gépen telepített programok saját dokumentációjából (man, info, `--help`, `help`, `/?`, `Get-Help`, pydoc, Docker súgó) gyűjt, és ezt kézzel írt magyar magyarázattal párosítja. Idővel folyamatosan bővíthető, verziókövető **saját rendszergazdai tudástár** lesz belőle.

A program **nem futtat parancsot.** Megmutatja, összeállítja és kimásolhatóvá teszi, a felhasználó a saját terminálján futtatja. Kivétel a gyűjtő, de az is csak a katalógusban rögzített súgóparancsokat futtatja.

### Fő funkciók

- Automatikus MAN-, HELP- és PowerShell-dokumentációgyűjtés
- Kategorizált cheat sheetek: Linux, Windows, Kali OSINT, Kali forenzikus (a következő körben Proxmox, Docker, Git, Debian, Windows CMD külön)
- Egységes, 8 fülű programadatlap
- Interaktív parancsösszeállító jelölőnégyzetekkel
- Eredeti dokumentáció és magyar magyarázat párhuzamos megjelenítése
- Verziókövetés és dokumentációváltozás-figyelés
- Windows–Linux parancsmegfeleltetés
- Adatmódosító parancsok figyelmeztető jelölése, forenzikusan releváns parancsok külön jelölése
- Magyar és angol felület
- Saját parancsok, jegyzetek és kedvencek (a második körben)
- Teljes offline működés; opcionális helyi Ollama-integráció
- Sötét alap, neon kiemelések, futurisztikus megjelenés

### Hatókör és jogi keret

Oktatási és rendszergazdai segédlet **saját vagy írásban engedélyezett** rendszerekhez. A Wi-Fi-jelszó- és USB-előzmény-parancsok a saját gép vizsgálatára szolgálnak. Nem kerül be jelszótörés, mások hitelesítő adatainak kinyerése, személyek felkutatása (pl. sherlock) és idegen hálózat elárasztására alkalmas példa. Az illetéktelen hozzáférés és az erre készült eszköz terjesztése büntetendő (Btk. 423–424. §), személyes adat gyűjtésére a GDPR vonatkozik. Az OSINT- és a hálózati felderítő oldalak tetején ezt rövid szöveg jelzi; ez oktatási jelzés, jogi védelmet nem ad.

## 2. Felület és arculat

**Elrendezés.** Bal oldalon kategóriafa (rendszer → kategória → szakasz), középen a kiválasztott sheet kártyás táblázata, jobbra vagy teljes nézetben a programadatlap. Felül globális kereső, nyelvváltó (HU/EN), platformszűrő (Linux / Debian / Ubuntu / Kali / Windows) és a „futtató gép” jelzése.

**Arculat: sötét alap, neon kiemelés, futurisztikus.**

| Szín | Szerep |
|---|---|
| Háttér | Mélysötét kék-fekete (#0A0E14 körül), finom rácsminta, enyhe üvegpanel-hatás a kártyákon |
| Neon zöld | Linux kategória, „ellenőrzött” állapot, Áttekintés fül |
| Neon kék | Windows kategória, Szintaxis fül, linkek |
| Neon sárga | Kapcsolók fül, forenzikus kategória, keresési találat kiemelése |
| Neon lila | Kali OSINT kategória, Példák fül, összeállító |
| Neon piros | **Csak figyelmeztetésre:** adatmódosító, adatvesztés-kockázatos, emelt jogú parancs; Hibák fül |
| Narancs, fehér | Kimenetek fül, illetve Dokumentáció fül |

- Monospace betű a parancsokhoz (pl. JetBrains Mono, csomagolva, offline), modern sans-serif a szöveghez.
- Neon „glow” csak kiemelésen és fókuszon, nem az egész felületen. A `prefers-reduced-motion` beállításnál nincs animáció.
- A szín sosem egyedüli jelzés: minden kategória és jelvény ikont és szöveget is kap. A neon színek kontrasztja a sötét háttéren legalább WCAG AA.
- Nyomtatható nézet: világos, tintatakarékos, szakaszolt A4 (a SANS cheat sheetek mintájára).

## 3. Kategóriák és sheetek

### 3.1 Szerkezet

A kategóriafa adat, nem kód: a katalógusban él, és a második körben a felhasználó maga is bővítheti. Egy program több kategóriában is szerepelhet (pl. `exiftool` az OSINT-ban és a forenzikusban), de egy programrekord tartozik hozzá. Ha egy név platformonként más programot jelent (`ping`, `arp`, `route`, `netstat`, `nslookup`, `whois`), az külön változat, külön kapcsolólistával.

Egy sheet-bejegyzés: programnév (alparancsnál alparancs is, pl. `ip route`), platformjelvények, egysoros magyar leírás, szintaxissor, 3–8 kiemelt kapcsoló magyarul, 1–3 példa hatásjelvénnyel, forrás és verzió, állapot. Kattintásra a teljes adatlap nyílik.

**Állapotok:** helyben ellenőrzött · importált (gép vagy tldr, verzió) · katalógus (nem gyűjtött) · nincs ezen a gépen · súgó nem gyűjthető · súgó nem frissített (Windows) · újraellenőrzendő.

Jelölés lent: **L** = Debian/Ubuntu tárolóban elérhető, **K** = Debian/Ubuntu tárolóban nincs, Kalin van, **W** = csak Windows, **LW** = mindkettőn. *Külső* = külön telepítendő, a CMDDeck nem telepíti. A végleges L/K jelölést és a csomagnevet egy fejlesztői szkript tárolólekérdezésből állítja elő (Debian 12/13, Ubuntu 22.04/24.04).

### 3.2 Első kör

**Linux** (~40 bejegyzés)

| Szakasz | Programok |
|---|---|
| Fájlok, könyvtárak | `ls`, `cd`, `cp`, `mv`, `rm`, `mkdir`, `find`, `tar`, `chmod`, `chown`, `ln` |
| Szöveg | `cat`, `less`, `grep`, `sed`, `awk`, `sort`, `head`, `tail`, `wc` |
| Lemezek | `lsblk`, `df`, `du`, `mount`, `blkid` |
| Folyamatok, szolgáltatások | `ps`, `top`, `kill`, `systemctl`, `journalctl` |
| Felhasználók, jogok | `sudo`, `id`, `passwd`, `chage`, `useradd` |
| Csomagok | `apt`, `dpkg` |
| Hálózat | `ip`, `ss`, `ping`, `traceroute`, `dig`, `nmap`, `tshark`, `tcpdump`, `curl` |
| Távoli munka | `ssh`, `scp`, `rsync` |

**Windows** (~45 bejegyzés; CMD és PowerShell vegyesen, a következő körben a CMD külön kategória lesz)

| Szakasz | Programok |
|---|---|
| Fájlok | `dir`, `copy`, `robocopy`, `del`, `type`, `findstr`, `attrib`, `where.exe`; `Get-ChildItem`, `Copy-Item`, `Remove-Item`, `Get-Content`, `Select-String` |
| Lemezek | `chkdsk`, `diskpart` (interaktív, csak katalógusleírás), `fsutil`; `Get-Disk`, `Get-Volume`, `Get-Partition` |
| Rendszer, szolgáltatások | `systeminfo`, `tasklist`, `taskkill`, `sc.exe`, `sfc`, `dism`; `Get-Process`, `Stop-Process`, `Get-Service`, `Get-ComputerInfo` |
| Napló | `wevtutil`; `Get-WinEvent` |
| Hálózat | `ipconfig`, `ping`, `tracert`, `netstat`, `netsh`, `curl.exe`; `Test-NetConnection`, `Get-NetIPAddress`, `Resolve-DnsName` |
| **Wi-Fi-előzmények és mentett jelszavak** | lásd 3.3 |
| **Felhasználók és jelszavak** | lásd 3.3 |
| **USB-előzmények** | lásd 3.3 |

**Kali – OSINT** (~13 bejegyzés, mind hálózati adatküldés)

| Szakasz | Programok |
|---|---|
| Domain, DNS | `whois`, `dig`, `host` (L), `dnsrecon`, `dnsenum` (L), `nslookup` (LW), `Resolve-DnsName` (W) |
| Gyűjtő keretrendszerek | `theHarvester`, `recon-ng` (interaktív), `spiderfoot` (szervert indít), `amass` (K) |
| Metaadat | `exiftool` (L, csomag: `libimage-exiftool-perl`), `metagoofil` (K) |

**Kali – forenzikus** (~25 bejegyzés)

| Szakasz | Programok |
|---|---|
| Képalkotás, hash | `dd`, `dc3dd`, `dcfldd`, `ewfacquire`, `ewfinfo`, `sha256sum`, `md5sum` (L); `Get-FileHash`, `certutil -hashfile` (W) |
| Fájlrendszer | Sleuth Kit: `mmls`, `fls`, `icat`, `istat` (L) |
| Visszaállítás, carving | `foremost`, `photorec`, `testdisk`, `binwalk` (L), `bulk_extractor` (K) |
| Fájlvizsgálat | `file`, `strings`, `xxd`, `hexdump`, `exiftool`, `yara` (L) |
| Memória | `vol` – Volatility 3 (K) |
| Idővonal | Plaso `log2timeline.py`, `psort.py` (L régi kiadás, K friss) |

A képalkotó parancsok piros „adatvesztés-kockázat” és „emelt jog” jelvényt kapnak; a sheet tetején figyelmeztetés: írásvédett csatolás, `if=` és `of=` ellenőrzése.

### 3.3 Windows: Wi-Fi, jelszó és USB-előzmények

Ezek a parancsok a saját gép vizsgálatára valók, és egyben forenzikusan is relevánsak (kettős kategória). Érzékeny adatot mutatnak, ezért külön „érzékeny adat” jelvényt kapnak, és a példák nem kerülnek megosztható exportba a gépen kitöltött értékekkel. A parancsokat a T tartalmi ütemben Windows 11-en egyenként ki kell próbálni.

| Feladat | Parancs | Jelvény |
|---|---|---|
| Mentett Wi-Fi-profilok listája | `netsh wlan show profiles` | olvasás |
| Egy profil mentett jelszava | `netsh wlan show profile name="<SSID>" key=clear` (jelszó a „Key Content” sorban) | érzékeny adat, emelt jog |
| Profilok exportja | `netsh wlan export profile key=clear folder="<mappa>"` | érzékeny adat, fájlírás |
| Wi-Fi kapcsolódási előzmények, jelentés | `netsh wlan show wlanreport` (HTML jelentés a `C:\ProgramData\Microsoft\Windows\WlanReport\` alatt) | emelt jog, fájlírás |
| Wi-Fi-események | `Get-WinEvent -LogName "Microsoft-Windows-WLAN-AutoConfig/Operational"` | olvasás |
| Helyi felhasználók | `net user`, `Get-LocalUser` | olvasás |
| Saját jelszó módosítása / más fiók jelszava (rendszergazda) | `net user <név> *` | állapotmódosítás, emelt jog |
| Jelszóházirend | `net accounts` | olvasás |
| Mentett hitelesítő adatok listája (jelszó nélkül) | `cmdkey /list` | érzékeny adat |
| Csatlakoztatott USB-tárolók (registry) | `Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Enum\USBSTOR\*\*" \| Select-Object FriendlyName` és `reg query HKLM\SYSTEM\CurrentControlSet\Enum\USBSTOR /s` | olvasás |
| USB-eszközök, nem jelen lévőkkel együtt | `Get-PnpDevice -Class USB`, `Get-PnpDevice -Class DiskDrive` | olvasás |
| Első telepítés ideje | `Select-String -Path C:\Windows\INF\setupapi.dev.log -Pattern "USBSTOR"` | olvasás |
| Csatlakoztatási események | `Get-WinEvent -LogName "Microsoft-Windows-Kernel-PnP/Configuration"` | olvasás |

Megjegyzés: a „passwd parancsok” kérést így értelmeztem: Wi-Fi-jelszó a saját gépen, valamint a helyi fiókok jelszókezelése és -házirendje. Linuxon a `passwd` és a `chage` a Linux sheeten van. Más fiókok jelszavának vagy hash-ének kinyerése nem kerül be. Újabb Windows 11 kiadásokon egyes `netsh wlan` parancsok helymeghatározási engedélyt kérhetnek; ezt a kipróbáláskor rögzíteni kell.

### 3.4 Második kör

Saját parancsok felvétele és szerkesztése, valamint új kategóriák: **Proxmox** (`qm`, `pct`, `pvesm`, `pvesh`, `vzdump`; man a Proxmox gépen), **Docker** (`docker` alparancsok, `docker compose`), **Git** (`git` alparancsok, `git help`), **Debian** (apt, dpkg, rendszerkarbantartás részletesen), **Windows CMD** (önálló kategória a vegyes Windows sheetből). Később: **Hálózat** önálló kategóriaként és **vezetett folyamatok** (lépésenkénti útmutatók, pl. nmap és tshark; 11. fejezet).

## 4. Egységes programadatlap

| Fül | Tartalom | Forrás |
|---|---|---|
| 🟢 Áttekintés | Mire való, platformok, verzió, állapot, Windows/Linux megfelelője | Magyar szöveg, katalógus |
| 🔵 Szintaxis | A parancs felépítése, alparancsok | Helyi man SYNOPSIS / Usage / `Get-Help` szintaxis |
| 🟡 Kapcsolók | Kapcsolók magyar magyarázattal, mellette az eredeti angol leírás | Helyi forrásból bontva + magyar szöveg |
| 🟣 Példák | Gyakorlati példák hatásjelvénnyel, ellenőrzési státusszal, másolás gombbal | Saját, tldr-import (CC BY 4.0), katalógus |
| 🟠 Kimenetek | Annotált mintakimenet: mit látsz, melyik sor mit jelent | Magyar szöveg |
| 🔴 Hibák | Gyakori hibaüzenetek és megoldásuk | Magyar szöveg, man DIAGNOSTICS / EXIT STATUS |
| ⚪ Dokumentáció | Eredeti MAN, HELP, info változatlanul; forrásonként, verzióval; párhuzamos nézet a magyarral | Helyi gyűjtés vagy import |
| ⭐ Saját jegyzetek | Egyéni tapasztalatok, kedvenc | Felhasználói adat (2. kör) |

A magyar magyarázatból az eredeti szakaszra lehet ugrani. Ha a feldolgozás bizonytalan, a teljes eredeti szöveg mindig elérhető. A HTML-t tartalmazó súgó szövegként jelenik meg.

## 5. Interaktív parancsösszeállító

Támogatott diagnosztikai programoknál jelölőnégyzetekkel választhatók a paraméterek, és a parancs élőben áll össze. Példa:

- ☑ Eszköznév ☑ Méret ☑ Modell ☑ Sorozatszám ☑ Fájlrendszer ☐ UUID → `lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE`
- Windows-megfelelő: `Get-Disk | Select-Object Number, FriendlyName, Size, SerialNumber, PartitionStyle`

Szabályok:

- Csak az adott helyi verzióban igazolt kapcsoló választható; a többi szürke, „ebben a verzióban nincs” jelzéssel.
- Másolás előtt a teljes parancs látszik, a hatásjelvényekkel. Adatmódosító kapcsoló kiválasztásakor piros figyelmeztetés.
- Szabad szöveges mező csak típusos értékkel (fájlnév, IP-cím, eszköznév, felsorolás), engedélyező listával ellenőrizve. Idézőjelezés shellenként (Bash, CMD, PowerShell) külön, automatikus tesztekkel.
- Windowson a sablon mindig `.exe` alakot ad azoknál a programoknál, amelyeknek PowerShell-álneve van: `sc.exe`, `curl.exe`, `where.exe` (PowerShellben a `sc` a Set-Content, a `curl` az Invoke-WebRequest álneve).
- Első kör: `lsblk`, `Get-Disk`/`Get-Volume`, `ip`, `find`, `nmap` (alapból csak privát címtartomány; publikus címnél figyelmeztetés).

## 6. Dokumentációgyűjtés

### 6.1 Források

| Rendszer | Forrás | Megjegyzés |
|---|---|---|
| Linux | `man`, `info`, `--help`, `-h`, Bash `help` | `MANPAGER=cat`, `LC_ALL=C`; man és `--help` külön forrásként |
| Windows CMD | `help X`, `X /?` | Kódlap felderítése (`chcp`), nyers bájtok és kódolás rögzítése |
| PowerShell 5.1 és 7 | `Get-Help X -Full`, `Get-Command X` | Friss Windowson az `Update-Help` előtt csak automatikus szintaxis van: ez az alapeset, nem hiba |
| Kali Linux | Helyi man és `--help` a Kali gépen, hordozható gyűjtővel | A hivatalos online eszközdokumentáció (kali.org/tools) csak hivatkozásként szerepel, a program nem tölti le |
| Python | `python -m pydoc <modul>` | **A pydoc importálja a modult, vagyis kódot futtat.** Csak katalógusban rögzített standard könyvtári modulok, izolált módban (`python -I`) |
| Docker | `docker --help`, `docker <alparancs> --help` | Csak a CLI kell, a démon nem; a Docker-kategória a 2. körben teljes |

### 6.2 Szabályok

1. **Csak rögzített parancs.** A katalógus programonként (alparancsonként) rögzíti a pontos argumentumot, a verziólekérdezést, az elfogadott kilépési kódokat és a csatornát (stdout/stderr). Nincs találomra kipróbált súgókapcsoló, nincs shell-értelmezés.
2. **Átnézett mellékhatás.** A `--help` hívás is kódfuttatás. Minden gyűjtőbejegyzés `reviewed_side_effects` jelzést kap, csak az átnézett fut. Interaktív programot (`diskpart`, `recon-ng`, `ewfacquire`) és szervert indítót (`spiderfoot`) a gyűjtő nem futtat.
3. **Programhely.** PATH-on keres, a feloldott útvonal és a program SHA-256 értéke a forrás mellé kerül. Windowson a nem PATH-on lévő ismert programokhoz (Wireshark, Nmap) a katalógus rögzített telepítési helyet ad.
4. **Korlátok.** Forrásonként 10 s és 2 MiB; lapozó és interaktív kérdés nélkül. Időtúllépés, túlméret, hibakód, hiányzó súgó, **nincs telepítve** és **súgó nem gyűjthető** külön állapot. Hibás gyűjtés nem írja felül a korábbi érvényes változatot.
5. **Nyers és megjelenítési adat külön.** Az eredeti bájtok, a kódolás, a SHA-256 és a gyűjtési idő változatlanul tárolódik. Terminálvezérlő kód csak a megjelenítési másolatból törlődik.
6. **Változásfigyelés.** Azonos tartalom nem duplikálódik. Változáskor új pillanatkép és soronkénti különbség készül, az érintett magyar szöveg „Újraellenőrzendő” lesz.
7. **Nincs internet, nincs telepítés.** A program nem tölt le súgót, nem frissít (`Update-Help` sem), nem telepít csomagot. Leírhatja, hogy a felhasználó maga hogyan frissítheti a súgót (`Update-Help`, illetve offline `Save-Help`).
8. **Terjesztés és licenc.** A terjeszthető export saját magyar szöveget, metaadatot, forráshivatkozást és a CC BY 4.0 tldr-tartalmat tartalmazza forrásmegjelöléssel. Eredeti súgó csak helyben, illetve külön „saját gépek közötti, nem terjeszthető” exportban. Microsoft-súgó csak helyben.
9. **Kali.** Kalin nem a teljes alkalmazás fut, hanem hordozható gyűjtő-exportáló, hálózat nélkül. Az eredmény más gépen „importált (Kali, verzió)” jelzést kap, sosem „helyben ellenőrzött”-et.

## 7. További lehetőségek – megvalósítás

| Lehetőség | Hogyan |
|---|---|
| Teljes offline működés | Minden erőforrás (betűk, ikonok, adatbázis, tldr-kiadás) a csomagban; a helyi szerver csak 127.0.0.1-en figyel |
| Magyar–angol váltás | Felület i18n-fájlokkal; tartalomnál a magyar és az angol szöveg külön mező; az eredeti dokumentum mindig a saját nyelvén |
| Programverziók nyilvántartása | Változatonként OS, disztribúció, shell, program- és modulverzió |
| Dokumentációváltozás felismerése | SHA-256 + soronkénti különbség, „Újraellenőrzendő” jelzés (6.2/6) |
| Windows–Linux megfeleltetés | Megfeleltetési tábla (`ls` ↔ `Get-ChildItem`/`dir`, `grep` ↔ `Select-String`/`findstr`, `ip addr` ↔ `ipconfig`/`Get-NetIPAddress`, `lsblk` ↔ `Get-Disk` …), az Áttekintés fülön és kétoszlopos nézetben |
| Eredeti és magyar párhuzamosan | Dokumentáció fül osztott nézete, szakaszhoz igazított görgetéssel |
| Adatmódosító parancsok jelölése | Hatásjelvények: olvasás, fájlírás, állapotmódosítás, hálózati adatküldés, emelt jog, adatvesztés-kockázat, érzékeny adat; piros a veszélyesekre |
| Forenzikus relevancia | Külön címke: „bizonyítékot nem módosít” / „bizonyítékot módosíthat”; szűrhető minden kategóriában |
| Opcionális Ollama | Alapból kikapcsolva; csak piszkozatot ad, „AI-piszkozat” jelzéssel, kézi jóváhagyásig |

## 8. Technológiai javaslat

**Javaslat: React + TypeScript + Vite felület, Python + FastAPI helyi szerver, SQLite FTS5 adatbázis, PyInstaller csomagolás.**

Indoklás:

- **Python** a legerősebb a feladat nehéz részében: man/roff és súgószöveg-feldolgozás, folyamatfuttatás korlátokkal, kódolások kezelése, Windows- és Linux-gyűjtők egy nyelven. A PowerShell-adapter külön szkript, amelyet a Python hív.
- **SQLite FTS5** egyetlen fájlban tárolja a tudástárat, offline, mentése és visszaállítása egyszerű, a teljes szövegű keresés elég gyors (cél: 10 000 dokumentumon p95 ≤ 300 ms).
- **React + TypeScript** a kártyás, szűrős, többfülű felülethez és a neon arculathoz bevált, jól tesztelhető (Vitest, Playwright).
- **Webes felület helyi szerverrel:** a kért webes megjelenés, böngészőben fut, a második körben ugyanez szolgálhat ki egy Proxmox LXC-n futó közös katalógust is.

Megvizsgált alternatívák:

| Alternatíva | Miért nem első választás |
|---|---|
| Tauri (Rust) asztali ablakkal | Kisebb csomag, de a gyűjtők és a parser Rustban lassabban készülnek; később a felület átvihető, ha natív ablak kell |
| Go egyetlen binárisban | Kiváló csomagolás, de gyengébb szövegfeldolgozó ökoszisztéma; jó jelölt a hordozható Kali-gyűjtőhöz |
| Electron | Nagy csomag és memóriaigény, előnye ebben a feladatban nincs |
| Node.js háttér | Működne, de a gyűjtő és parser Pythonban egyszerűbb, és a végfelhasználónak nem kell Node |

A végfelhasználónál nem kell Node.js, Python, Docker vagy Ollama: a csomag mindent tartalmaz.

## 9. Architektúra és biztonság

| Összetevő | Feladat |
|---|---|
| `frontend/` | Kategóriafa, sheetek, adatlap 8 füllel, összeállító, keresés, i18n |
| `backend/` | Indító, API, adatbázis, migrációk, összeállító-renderelés |
| `collectors/` | Közös szerződés, Linux-, CMD-, PowerShell-, pydoc-, Docker-adapter, hordozható Kali-gyűjtő |
| `catalog/` | Kategóriák, programjegyzék, gyűjtőjegyzék, magyar tartalom, megfeleltetések |
| `tests/` | Parser-, API-, felület- és csomagtesztek, megtisztított minták |
| `packaging/` | Windows (Inno Setup) és Linux (.deb) build |

- A helyi szerver csak 127.0.0.1-en, szabad porton figyel; Host- és Origin-ellenőrzés, CSRF-védelem, egyszer használatos indító azonosító.
- Nincs tetszőleges parancsot, útvonalat vagy URL-t elfogadó végpont; a gyűjtés csak beépített azonosítóval indítható.
- A második példány a már futó felületet nyitja meg; külön Kilépés gomb.

## 10. Adatmodell (első kör)

| Tábla | Fontos mezők |
|---|---|
| datasets | fajta: katalógus / próba / gyűjtött / importált; gépazonosító-kivonat, OS, létrehozás |
| categories | stabil azonosító, szülő, magyar és angol név, szín, ikon, sorrend, eredet (beépített / saját) |
| tools | stabil azonosító, név, aliasok, magyar és angol összefoglaló |
| tool_categories | tool, kategória, szakasz, sorrend, kiemelt kapcsolók platformonként |
| variants | tool, OS, disztribúció (debian/ubuntu/kali), shell, program- és modulverzió, alparancs |
| sources | variant, típus (man, info, program_help, bash_help, cmd_help, ps_get_help, pydoc, docker_help, tldr, imported_doc), állapot, nyers tartalom, kódolás, SHA-256, programútvonal és -hash, gyűjtési idő, licenc |
| sections, options | forrás, szakasz, sorrend, rövid és hosszú alak (kis-nagybetű érzékeny), értéktípus, angol és magyar leírás |
| explanations | variant, fül (áttekintés, kimenetek, hibák), nyelv, szerző, ellenőrzési állapot, forrás-SHA-256 |
| examples | parancs, magyar leírás, várható eredmény, hatások, forenzikus címke, ellenőrzési státusz, eredet |
| equivalents | Linux-változat ↔ Windows-változat, megjegyzés |
| doc_changes | előző és új forrás, soronkénti különbség, időpont |
| user_items | UUID, fajta (jegyzet, kedvenc, saját parancs), hivatkozás, szöveg, időbélyegek — 2. körben bővül |
| collection_runs | gyűjtő, kezdés, vég, eredmény, megtisztított napló |

Verziózott migrációk az első naptól. A keresőindex újraépíthető, a személyes adat nem függ tőle. Csomagformátum: verziózott JSON (`cmddeck-bundle`), exporttípussal (terjeszthető / saját gépek közötti).

**Fő API-útvonalak:** `GET /api/v1/categories`, `GET /api/v1/categories/{id}/sheet`, `GET /api/v1/tools?q=`, `GET /api/v1/variants/{id}`, `GET /api/v1/sources/{id}`, `GET /api/v1/equivalents`, `POST /api/v1/compose` (paraméterekből parancsszöveg, soha nem futtat), `POST /api/v1/collections` (csak beépített gyűjtő), `GET /api/v1/changes`, import előnézet és véglegesítés, export, 2. körben `/api/v1/user-items`.

## 11. Mérföldkövek nulláról

A becslés egy fejlesztőre vonatkozik. Az első kör célja, hogy a lényeg (kategorizált sheet és adatlap) **2–3 héten belül kipróbálható** legyen, gyűjtő nélkül, katalógusadatból; a helyi dokumentációgyűjtés erre épül rá.

| Szakasz | Feladat | Akkor kész, ha… | Nap |
|---|---|---|---:|
| M0 | Projektváz, stack, migrációs keret, kategóriafa-séma, tesztgépek, mintakimenetek | A váz mindhárom rendszeren indul, van eredetjelölt próbaminta és hiánylista | 3–4 |
| **M1 – első kipróbálható szelet** | Neon arculat, kategóriafa, Linux és Windows sheet katalógusadatból (~2×30 bejegyzés), keresés (ékezet nélkül is), 8 fülű adatlap, `lsblk` és `Get-Disk` összeállító, nyomtatható nézet, offline | Szabi kipróbálta Windowson és Linuxon; a másolt parancs karakterpontos; a bejegyzésenkénti írási idő mérve | 8–11 |
| M2 | Gyűjtők: Linux (man, info, `--help`, `help`), CMD, PowerShell 5.1/7, pydoc, Docker CLI | A megismételt gyűjtés nem duplikál; a hibás adat nem írja felül az érvényeset; a 6.2 szabályai tesztelve | 7–10 |
| M3 | Parser, kapcsolók, párhuzamos nézet, verziók, változásfigyelés | Eredeti és magyar összevethető; forrásváltozás jelölt; az összeállító csak igazolt kapcsolót kínál | 6–8 |
| M4 | Kali OSINT- és forenzikus sheet, hordozható Kali-gyűjtő és import; Windows Wi-Fi/jelszó/USB szakasz | Kaliról importált csomag más gépen „importált” jelzéssel jelenik meg; a 3.3 parancsai Windows 11-en kipróbálva | 5–7 |
| M5 | Windows–Linux megfeleltetés, HU/EN váltás, forenzikus címke, tldr-import | Megfeleltetési nézet működik; nyelvváltás után minden felirat lefordított; tldr-eredet látható | 4–6 |
| M6 | Telepítők: Windows EXE + hordozható ZIP, Debian/Ubuntu .deb, frissítés, mentés, visszaállás | A tesztmátrix kötelező sorai teljesülnek, offline telepítéssel is | 5–8 |
| **T** | **Tartalom, párhuzamosan:** ~125 bejegyzés magyar szövege (tldr-ből fordítva, ahol lehet), gyűjtőbejegyzések kipróbálása rendszerenként, mintakimenetek | Minden bejegyzésnek van szerzője és ellenőrzője | 15–22 |

**Becslés az első kiadásig (M0–M6 + T): kb. 60–90 nap.** Fejlesztés 38–54, tartalom 15–22, tesztmátrix 3–5, tartalék kb. 10% (5–8). A T sor felelőseit (ki írja, ki ellenőrzi) M1 előtt rögzíteni kell. M1 végén a mért idő alapján újrabecslés.

**Második kör**

| Szakasz | Feladat | Nap |
|---|---|---:|
| M7 | Saját parancsok felvétele, szerkesztése, kedvencek, jegyzetek, saját kategóriák, JSON-mentés és -import | 4–6 |
| M8 | Új kategóriák: Proxmox, Docker, Git, Debian, Windows CMD külön (gyűjtőbejegyzések + tartalom) | 5–8 + tartalom |
| M9 | Vezetett folyamatok: lépésenkénti útmutatók (nmap, tshark, Windows-hibaelhárítás) | 5–7 |
| M10 | Opcionális Ollama-piszkozat, verziókülönbségek kiemelése | 3–5 |
| Később | Proxmox LXC-n futó közös katalógus, többfelhasználós jogosultság | külön projekt |

## 12. Kiadások és tesztmátrix

| Rendszer | Telepítő | Adatkönyvtár |
|---|---|---|
| Windows 11 x64 | EXE (Inno Setup, felhasználónkénti) és hordozható ZIP | `%LOCALAPPDATA%\CMDDeck`, hordozhatónál saját `data` mappa |
| Debian 12/13 amd64 | .deb | `/opt/cmddeck`, adat: `~/.local/share/cmddeck` |
| Ubuntu 22.04/24.04 LTS amd64 | .deb | mint Debiannál |
| Kali (forrásgép) | hordozható gyűjtő-exportáló | nem kiadási cél |

| Próba | Windows 11 | Debian 12/13 | Ubuntu 22.04/24.04 |
|---|---|---|---|
| Tiszta offline telepítés és indítás | EXE és ZIP | .deb | .deb |
| Helyi súgógyűjtés | CMD, PS 5.1, PS 7 ha van | man, info, help | man, info, help |
| Súgó nem frissített (`Update-Help` nélkül) | Kötelező | – | – |
| `sc.exe`, `curl.exe`, `where.exe` sablon | Kötelező | – | – |
| Hiányzó / nem telepített program | Kötelező | Kötelező | Kötelező |
| Kaliról importált csomag | Kötelező | Kötelező | Kötelező |
| Ékezet és szóköz az útvonalban | Kötelező | Kötelező | Kötelező |
| Mentés, visszaállítás, frissítés | Kötelező | Kötelező | Kötelező |
| Hálózat nélkül keresés, másolás, nyomtatás | Kötelező | Kötelező | Kötelező |
| 360 és 1366 px szélesség, billentyűzetes használat | Kötelező | Kötelező | Kötelező |

## 13. Kapcsolat a meglévő kóddal

A projektmappában lévő M0/M1 kód (React/TS/Vite, FastAPI, SQLite FTS5, migrációk, `cmddeck-bundle` v1, `lsblk`/`Get-Disk` adatlap) ugyanerre a stackre épül. Nulláról kezdve ebből átvehető: a migrációs keret, az adathalmaz-elválasztás (katalógus / próba / gyűjtött / importált), a kereső ékezetkezelése és a gyűjtő szerződése. A szerződést a 6.2 szabályai szerint át kell írni (stderr-csatorna, elfogadott kilépési kódok, `not_installed`, programútvonal és -hash). Ha átvesszük, az M0–M1 kb. 4–6 nappal rövidebb.

## 14. Nyitott kérdések

- [ ] Átvegyük-e a meglévő M0/M1 kód részeit (13. fejezet), vagy teljesen tiszta lappal induljunk?
- [ ] Ki írja és ki ellenőrzi a magyar tartalmat (T sor)?
- [ ] Nyomtatás: elég a böngésző PDF-nyomtatása, vagy kell beépített PDF-export?
- [ ] Melyik tldr-pages kiadás kerüljön be, és van-e magyar fordítás, amire építhetünk?
- [ ] Windows 11 tesztgép: milyen kiadás (23H2 / 24H2 / 25H2), PowerShell 7 telepítve van-e?

## 15. Indító feladat a VS Code fejlesztői asszisztensének

~~~text
Olvasd végig a CMDDeck-plan-v2.0.md fájlt.
Az első munkamenetben az M0 és M1 feladatokat végezd el, nulláról,
a 8. fejezet szerinti technológiával.
Készíts offline induló, sötét alapú, neon kiemelésű (zöld, kék, sárga,
lila, piros) webes felületet kategóriafával, Linux és Windows sheettel,
8 fülű programadatlappal, kereséssel és az lsblk/Get-Disk összeállítóval.
A tartalom katalógusadatból jöjjön, a próbaadat legyen elkülönítve.
Verziózott adatbázis-migrációt használj az első naptól.
Írj magyar kommenteket a platformfüggő részekhez és a hibakezeléshez.
Adj automatikus teszteket a betöltéshez, kereséshez, megjelenítéshez
és az összeállított parancs karakterpontosságához (sc.exe/curl.exe is).
Futtasd a teszteket; a másik rendszerhez írj reprodukálható,
„nem futott” jelölésű lépéseket.
A végén sorold fel a fájlokat, az indítási lépéseket Windowson és
Linuxon, a teszteredményeket és az M2 nyitott feladatait.
~~~

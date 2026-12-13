# CMDDeck 2.0 – fejlesztési projektterv

**Tervezet 1.0 · 2026. december 12. · Windows 11 / Debian / Ubuntu · x86-64**

## 1. Mit kell tudnia a kiadásnak?

A felhasználó internet nélkül megkereshet egy parancsot, elolvashatja a saját gépén telepített verzió súgóját, összevetheti a magyar magyarázattal, majd kimásolhat egy ellenőrzött példát. Ugyanezt a felületet kapja mindhárom rendszeren. A parancsot maga futtatja a megfelelő terminálban.

**Első végigjárható példa.** A „lemezek” keresés Linuxon az lsblk, Windows alatt a Get-Disk adatlapját ajánlja. A felhasználó látja a forrást, a verziót, a gyűjtés idejét és az elérhető kapcsolókat. Egy másik gépről importált adatlapot is olvashat, de az ilyen lap nem kap „helyben ellenőrzött” jelzést.

A meglévő [CMDDeck](https://cmd-deck-hu-82b.ruddydate16.chatgpt.site) a tartalmi és vizuális alap. A fejlesztés külön projektben indul. Az eredeti webalkalmazás a migráció ellenőrzéséig változatlanul elérhető marad.

## 2. Kiadások és telepítés

Az alábbiak javasolt első tesztcélok. Támogatottnak csak a kiadási teszteken átment rendszert jelöljük.

| Célrendszer | Átadandó csomag | Indítás és ellenőrzés |
|---|---|---|
| Windows 11 x64 | CMDDeck-Setup-x64.exe és hordozható ZIP | Start menü vagy CMDDeck.exe, teszt normál felhasználóval |
| Debian 12 és 13 amd64 | Kiadásonként tesztelt .deb | Alkalmazásmenü vagy cmddeck, teszt GNOME és Xfce alatt |
| Ubuntu 22.04 és 24.04 LTS amd64 | Kiadásonként tesztelt .deb | Alkalmazásmenü vagy cmddeck, teszt alapértelmezett böngészővel |

- Minden csomag tartalmazza a lefordított felületet, a Python-futtatókörnyezetet, a helyi API-t, a gyűjtőt és egy jogtisztán terjeszthető kezdő adatbázist. A végfelhasználónál ne kelljen Node.js, Python, Docker vagy Ollama.
- Windows alatt Inno Setup készít felhasználónkénti telepítőt. Az alapértelmezett adatkönyvtár %LOCALAPPDATA%/CMDDeck. A hordozható kiadás külön, írható data mappát használjon. Írásvédett helyen kérjen másik könyvtárat.
- Linuxon a program az /opt/cmddeck alá kerüljön. A csomag tartalmazzon indítót, ikont és .desktop fájlt. Az adatbázis az XDG_DATA_HOME/cmddeck alatt legyen, alapértelmezésben ~/.local/share/cmddeck. Az első indítás ne igényeljen root jogot.
- A .deb rendszerfüggőségeit tiszta gépen kell felmérni. Az offline telepítési próba alapképe és a szükséges helyi csomagok listája kerüljön be a kiadási jegyzőkönyvbe.
- A Windows- és Linux-csomag külön natív buildből készüljön. Javasolt a PyInstaller könyvtáras módja. Linuxon minden támogatott alapképen külön ellenőrizni kell a bináris függőségeket.
- Újraindításkor a második példány a már futó helyi felületet nyissa meg. Legyen külön Kilépés gomb a háttérfolyamat lezárásához. Eltávolításkor a személyes adatok alapértelmezetten megmaradnak.

## 3. Közös műszaki felépítés

| Összetevő | Feladat | Javasolt technológia |
|---|---|---|
| Felület | Kártyák, keresés, útmutató, jegyzet, összeállító | React, TypeScript, Vite |
| Helyi alkalmazás | Indítás, böngésző megnyitása, API, leállítás | Python, FastAPI, Uvicorn |
| Tartalomtár | Verziók, dokumentumok, teljes szövegű keresés | SQLite, FTS5, sémamigrációk |
| Gyűjtők | Ellenőrzött források beolvasása és pillanatkép készítése | Python, külön Windows PowerShell-adapter |
| Fordítás | Opcionális magyar piszkozat | Helyi Ollama, alapállapotban kikapcsolva |
| Tesztelés | Parser, API, felület, telepített csomag | pytest, Vitest, Playwright, natív virtuális gépek |

A helyi szerver kizárólag a 127.0.0.1 címen, szabad porton figyeljen. A felület és az API azonos eredetről töltődjön be. Az indító egyszer használatos belépési azonosítóval hozzon létre helyi munkamenetet. Ellenőrizze a Host és Origin értéket, a módosító kéréseket védje CSRF ellen. Ne legyen tetszőleges parancsot, elérési utat vagy URL-t elfogadó végpont.

**Későbbi, külön kiadás.** A Proxmox alatti Debian LXC kiszolgáló közös, olvasható katalógust adhat. A kliensgépek dokumentációját helyben kell gyűjteni és exportálni. A szerver a saját környezetét látja. A többfelhasználós jogosultságkezelés és a hálózati elérés külön mérföldkő.

## 4. MAN és HELP feldolgozása

### Források

| Forrás | Első minták | Kezelendő eltérés |
|---|---|---|
| Linux man, info | lsblk, df, find | Kézikönyv-fejezet, lokalizáció, hiányzó csomag |
| Linux program saját súgója | lsblk --help, df --help | Verziófüggő kapcsolók és tördelés |
| Bash belső súgó | help cd | A beépített parancs a shell verziójához kötődik |
| Windows CMD | help dir, ipconfig /? | Belső parancs, külön program, kódlap |
| Windows PowerShell 5.1 és PowerShell 7 | Get-Command Get-Disk, Get-Help Get-Disk -Full | Modulverzió, hiányos súgó, eltérő parancskészlet |
| Importált dokumentáció | Kali, Proxmox, Git, Docker | Forrásgép, licenc, platform és verzió |

### Feldolgozási szabályok

1. A karbantartott katalógus rögzíti az eszköz azonosítóját, engedélyezett forrását, pontos argumentumait és a verziólekérdezést. A gyűjtő ne próbálja ki találomra a PATH összes programján a súgókapcsolókat.
2. Ellenőrizze a tényleges programhelyet és a forrás elérhetőségét. A normál felhasználóként induló gyűjtő fix argumentumokat használjon. A shell saját súgójához csak előre rögzített parancssablon tartozhat. Importált tartalom soha ne váljon futtatható sablonná.
3. Lapozó és interaktív kérdés nélkül gyűjtsön. Javasolt kezdőkorlát forrásonként 10 másodperc és 2 MiB. Időtúllépés, túlméret, hibakód és hiányzó súgó külön állapot. A korábbi érvényes változat maradjon meg.
4. A megszerzett eredeti bájtokat, kódolást, forrástípust, SHA-256 értéket és gyűjtési időt változatlanul tárolja. Ha csak a man formázott kimenete érhető el, ezt pontosan így jelölje. A nyers forrás és a megjelenítés külön adat legyen.
5. Csak a megjelenítési másolatból távolítsa el a terminálvezérlő kódokat. Ismerje fel a szintaxist, kapcsolókat, értéktípusokat, példákat és visszatérési kódokat. Bizonytalan értelmezésnél maradjon elérhető a teljes szöveg.
6. Azonos forrás és tartalom esetén ne duplikáljon. Változáskor új pillanatkép és soronkénti összehasonlítás készüljön. Az érintett magyar magyarázat kapjon „Újraellenőrzendő” jelzést.
7. Hiányzó kézikönyv esetén jelenjen meg a rendelkezésre álló alternatíva. A program ne telepítsen automatikusan csomagokat, és ne frissítsen súgót az internetről.
8. Az eredeti súgó helyi megőrzése és terjesztése külön döntés. Az export alapértelmezetten csak saját szöveget, metaadatot és forráshivatkozást adjon át. Teljes dokumentum csak ellenőrzött terjesztési engedéllyel kerüljön csomagba.

### Első fejlesztői próba

Linuxon a következő két forrást külön kell tárolni.

~~~bash
LC_ALL=C MANPAGER=cat man 8 lsblk
LC_ALL=C lsblk --help
~~~

Windows alatt mindkét elérhető PowerShell-változatban készüljön minta.

~~~powershell
$PSVersionTable.PSVersion
Get-Command Get-Disk | Select-Object Name, Source, Version
Get-Help Get-Disk -Full
~~~

A próbák elfogadási feltétele, hogy eltérő kimenet esetén a felület forrásonként megmutassa az eltérést. A hiányzó modul és a hiányos leírás két külön állapot legyen.

## 5. Felület és meglévő tartalom

Maradjon a sötét alapon neon színeket használó CMDDeck arculat. A kategóriát szöveg és ikon is azonosítsa. A rendszerlapok a böngészett tartalmat válasszák ki. A futtató rendszer külön jelzést kapjon. Az Ubuntu és Debian szűrhető legyen a Linux lapon belül.

- **Keresés.** Magyar és angol név, alias, leírás, kapcsoló és kategória. Az ékezet nélküli „halozat” találja meg a „hálózat” kifejezést. Az olyan rövid kapcsolóknál, mint a -h és -H, maradjon meg a kis- és nagybetű közötti különbség. Legyen pontos keresés az összetett kapcsolókra.
- **Programadatlap.** Áttekintés, Szintaxis, Kapcsolók, Példák, Kimenetek, Hibák, Eredeti súgó és Saját jegyzetek. A magyar magyarázatból lehessen a megfelelő eredeti szakaszra ugrani.
- **Hatásjelölés.** Külön jelvény mutassa az olvasást, fájlírást, állapotmódosítást, hálózati adatküldést és emelt jogosultságot. A beépített példák tartalmazzanak ellenőrzési státuszt. A saját bejegyzéseket a rendszer ne minősítse automatikusan teszteltnek.
- **Összeállító.** Elsőként az lsblk oszlopválasztó készüljön el. A NAME, SIZE, MODEL, SERIAL és FSTYPE kiválasztása pontosan az `lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE` szöveget adja. Az adott verzióhoz nem igazolt kapcsoló ne legyen választható. Másolás előtt látszódjon a teljes parancs.
- **Nyelv.** A magyar legyen az alapértelmezett. Az eredeti dokumentum maradjon a forrás nyelvén. A programnevek, kódok, útvonalak és kapcsolók fordításkor maradjanak változatlanok. AI-piszkozat csak kézi ellenőrzés után kaphat jóváhagyott jelzést.

### Átállás az első verzióról

- [ ] Leltár a meglévő Linux-, Windows- és Kali-kártyákról, útmutatókról, kategóriákról, hivatkozásokról és PCAP-mintáról. A tényleges darabszámokat a forrásból kell előállítani.
- [ ] A korábbi weboldalon külön JSON-export szükséges a saját parancsokhoz és kedvencekhez. Az eredeti oldal böngészőtárát az új helyi alkalmazás nem olvashatja közvetlenül. A régi offline HTML önmagában nem személyes mentés.
- [ ] Az import előnézetben mutassa az új, ütköző és hiányos rekordokat. Azonos parancsszöveg több platformon is szerepelhet. Kétes kedvenc-hozzárendelésnél választhasson a felhasználó.
- [ ] A meglévő Windows Wi-Fi-, USB- és jelszókezelési útmutatók, a Kali gyakorlófájl és a korábbi magyarázatok kapjanak saját eredetjelölést. A kézzel írt tartalmat a súgófrissítés ne írhassa felül.

## 6. Adatmodell és helyi API

| Tábla | Fontos mezők és szabályok |
|---|---|
| tools | stabil azonosító, név, aliasok, kategória |
| variants | tool_id, OS, disztribúció, shell, program- és modulverzió, architektúra |
| sources | variant_id, típus, nyelv, eredet, gyűjtési idő UTC, hash, nyers tartalom, licencállapot |
| sections és options | source_id, szakasz, sorrend, rövid és hosszú alak, értéktípus, eredeti szöveghely |
| explanations és examples | forrásverzió, nyelv, szerző, ellenőrzés, parancs, várható eredmény, hatás |
| user_items | UUID, típus, hivatkozás, saját szöveg, módosítás ideje |
| collection_runs | kezdés, befejezés, eredmény, megtisztított diagnosztika |

A keresőindex újraépíthető legyen. A személyes adatok ne függjenek az index állapotától. A felhasználói JSON-mentés tartalmazzon sémaverziót, UUID-ket és időbélyegeket. A teljes adatbázis-mentést SQLite backup művelettel kell elkészíteni, majd külön adatkönyvtárban visszaállítani és ellenőrizni.

| Helyi útvonal | Viselkedés |
|---|---|
| GET /api/v1/tools | Keresés, platform, kategória, lapozás |
| GET /api/v1/variants/{id} | Verzióhoz tartozó adatlap és elérhető források |
| GET /api/v1/sources/{id} | Eredeti szöveg és eredetadatok |
| POST /api/v1/collections | Kizárólag beépített gyűjtőazonosítók, visszaadott feladatazonosító |
| GET /api/v1/collections/{id} | Állapot, hibák, változások |
| /api/v1/user-items | Saját tételek létrehozása, listázása, módosítása és törlése |
| POST /api/v1/import/preview és /api/v1/import/commit | Előnézet, majd azonos tartalmú import egy tranzakcióban |
| GET /api/v1/export | Személyes JSON-mentés |

## 7. Fejlesztési sorrend és elfogadás

A becslések egy fejlesztőre vonatkozó tervezési tartományok. A hardver, a tesztgépek és a natív csomagolás befolyásolják az átfutást.

| Szakasz | Feladat | Akkor kész, ha… | Nap |
|---|---|---|---:|
| M0 | Leltár, adattípusok, mintakimenetek, tesztgépek | Mindhárom rendszerről van eredetjelölt próbaminta és dokumentált hiánylista | 2–3 |
| M1 | Helyi indító, API, SQLite, első felület | Az lsblk és Get-Disk adatlap offline megnyílik mindhárom rendszeren | 4–6 |
| M2 | Linux-, CMD- és PowerShell-gyűjtők | A megismételt gyűjtés nem duplikál, a hibás adat nem írja felül az érvényeset | 5–8 |
| M3 | Parser, kereső, magyar adatlap, összeállító | Az eredeti forrás és a magyarázat összevethető, a másolt minta karakterpontos | 5–7 |
| M4 | Korábbi tartalom, saját tételek, import és mentés | Export és visszaállítás után minden rekord egyezik, az ütközések láthatók | 3–5 |
| M5 | Windows és Linux telepítők, frissítés, visszaállás | A tesztmátrix összes kötelező sora teljesül, offline telepítéssel is | 5–8 |
| M6 | Opcionális helyi fordítás, verziókülönbségek kiemelése | Modell nélkül is működik a teljes alapalkalmazás, minden piszkozat jelölt | 3–5 |

**Első kiadható változat** az M0–M5, becslés szerint 24–37 fejlesztői nap. M6 további 3–5 nap. A teljes Kali-katalógus kézi feldolgozása és a közös hálózati szerver külön projektütem.

## 8. Kiadási tesztmátrix

Minden sor eredménye rendszerenként külön kerüljön a jegyzőkönyvbe. Lehetséges állapotok: sikeres, hibás, nem futott, nem alkalmazható indoklással.

| Próba | Windows 11 | Debian 12/13 | Ubuntu 22.04/24.04 |
|---|---|---|---|
| Tiszta offline telepítés és indítás | EXE és ZIP | Mindkét .deb | Mindkét .deb |
| Helyi súgógyűjtés | CMD, PS 5.1, PS 7 ha telepített | man, help, Bash | man, help, Bash |
| Hiányzó komponens | PowerShell 7 vagy modul hiányzik | Hiányzó man oldal | Hiányzó info oldal |
| Ékezet és szóköz az útvonalban | Kötelező | Kötelező | Kötelező |
| Frissítés, mentés, visszaállítás | Kötelező | Kötelező | Kötelező |
| Hálózat és AI nélkül keresés, másolás | Kötelező | Kötelező | Kötelező |
| Keresztplatformos JSON | Linuxról import | Windowsról import | Mindkét irány |

Közös kiadási feltételek:

- [ ] Sérült vagy túlméretes import után egyetlen korábbi rekord sem változik. HTML-t tartalmazó súgó szövegként jelenik meg.
- [ ] A felületből nem indítható beillesztett parancs. Ismeretlen gyűjtőazonosítót az API elutasít. A helyi folyamat külső hálózati interfészen nem figyel.
- [ ] A másolás működik billentyűzettel is. A párbeszédablakból bezáráskor visszatér a fókusz. A kártyák 360 és 1366 képpont szélességen olvashatók.
- [ ] Javasolt teljesítménycél 10 000 indexelt dokumentumon, bemelegítés után 100 keresés 95. percentilise legfeljebb 300 ms. A tesztgép adatait és a mért időket rögzíteni kell.
- [ ] A kiadási csomag tartalmaz verziójegyzéket, SHA-256 listát, függőségi és licencjegyzéket, magyar telepítési és visszaállítási útmutatót. Az aláírás tényleges állapotát külön fel kell tüntetni.

## 9. VS Code munkaterv

Javasolt projektkönyvtár Windowson `E:\Projectek\CMDDeck`, Linuxon `~/Projectek/CMDDeck`. A két munkapéldány ugyanazt a Git-tárolót használja. Felhasználói adatbázis, helyi konfiguráció és gépspecifikus súgómentés ne kerüljön a tárolóba.

| Könyvtár | Tartalom |
|---|---|
| frontend/ | Kártyák, keresés, adatlap, súgó-összehasonlítás |
| backend/cmddeck/ | Indító, API, adatbázis, migrációk |
| collectors/ | Közös szerződés, Linux- és Windows-adapterek |
| catalog/ | Eszközjegyzék, magyar tartalom, sémák |
| tests/fixtures/ | Megosztható, személyes adatoktól megtisztított tesztminták |
| packaging/windows/ és packaging/linux/ | Telepítők és natív buildleírások |
| docs/ | Döntések, felhasználói leírások, mérési jegyzőkönyvek |

### Indító feladat a VS Code fejlesztői asszisztensének

~~~text
Olvasd végig a CMDDeck-2.0-plan.md fájlt, majd vizsgáld meg a megnyitott projektet.
Az első munkamenetben az M0 és M1 feladatokat végezd el.
Őrizd meg a meglévő forrást és a felhasználói változtatásokat.
Ha nincs jelen a korábbi alkalmazás, készíts importálható próbakatalógust,
és a hiányzó migrációs forrást külön jelöld a leltárban.
Hozd létre a közös adatmodellt és a verziózott adatbázis-migrációt.
Készíts offline induló, sötét neon felületet az lsblk és Get-Disk adatlapjával.
A próbaadatokat különítsd el a tényleges gépi gyűjtésből származó adatoktól.
Írj magyar nyelvű magyarázó kommenteket a platformfüggő részekhez,
a forrásfeldolgozáshoz és a hibakezelési döntésekhez.
Adj automatikus teszteket az adatok betöltéséhez, kereséséhez és megjelenítéséhez.
Futtasd a rendelkezésre álló teszteket. A másik operációs rendszerhez
készíts reprodukálható tesztlépéseket, és jelöld nem futottként.
A végén sorold fel a módosított fájlokat, a Windows és Linux indítási
lépéseket, a tényleges teszteredményeket és az M2 nyitott feladatait.
~~~

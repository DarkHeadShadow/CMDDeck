# CMDDeck 2.0 – fejlesztési projektterv

**Tervezet 1.1 · 2026. december 12. · Windows 11 / Debian / Ubuntu (+ Kali forrásgép) · x86-64**

> **Változás az 1.0-hoz képest.** Új 10. fejezet (parancs-sheetek) és 11. fejezet (vezetett folyamatok). Bővült az 1., 4., 6., 7. és 8. fejezet; a bővítéseket „**[1.1]**” jelöli. Az 1.0 szöveg többi része változatlan. Az eredeti 1.0 a `forras/docs/CMDDeck-2.0-plan.md` fájlban érintetlenül megmaradt.

## 1. Mit kell tudnia a kiadásnak?

A felhasználó internet nélkül megkereshet egy parancsot, elolvashatja a saját gépén telepített verzió súgóját, összevetheti a magyar magyarázattal, majd kimásolhat egy ellenőrzött példát. Ugyanezt a felületet kapja mindhárom rendszeren. A parancsot maga futtatja a megfelelő terminálban.

**Első végigjárható példa.** A „lemezek” keresés Linuxon az lsblk, Windows alatt a Get-Disk adatlapját ajánlja. A felhasználó látja a forrást, a verziót, a gyűjtés idejét és az elérhető kapcsolókat. Egy másik gépről importált adatlapot is olvashat, de az ilyen lap nem kap „helyben ellenőrzött” jelzést.

**[1.1] A program lényege: parancs-sheetek és vezetett folyamatok.** A súgóböngészőre épülve a CMDDeck öt tematikus parancs-sheetet ad: Linux, Windows, OSINT, forenzikus és hálózatos programok. A sheetek tartalmát a program a gépen telepített programok man és help kimenetéből szerkeszti össze, a kézzel írt magyar magyarázattal együtt (10. fejezet). A sheeteken túl lépésről lépésre végigvezet egy-egy feladaton, például egy saját hálózat feltérképezésén nmap-pel vagy egy forgalomrögzítés elemzésén tshark-kal (11. fejezet). A parancsot ekkor is a felhasználó futtatja.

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

### [1.1] Kiegészítő szabályok a sheet-programokhoz

A sheetek sok olyan programot hoznak be, amelynek súgója nem a megszokott módon érhető el. Ezekre a fenti nyolc szabály változatlanul érvényes, a következő pontosításokkal.

9. **Súgóhívás programonként rögzítve.** A katalógus programonként rögzíti a pontos súgóargumentumot (`--help`, `-h`, `/?`, `-help`, `Get-Help -Full`), az elfogadott kilépési kódokat, és hogy a súgó a stdout vagy a stderr csatornán érkezik. Sok program a súgót 1-es kóddal vagy stderr-re adja, ez nem hiba.
10. **Interaktív programok.** Ha a program súgókapcsolóval is interaktív konzolt nyit (pl. `diskpart`, `recon-ng`), a gyűjtő nem futtatja. Ilyenkor csak a man oldal vagy a karbantartott katalógusleírás használható, a bejegyzés „súgó nem gyűjthető” állapotot kap.
11. **Nincs telepítve.** A „program nincs telepítve” (`not_installed`) külön állapot a „hiányzó man oldal” mellett. A sheet a bejegyzést ekkor is megtartja, katalógus- vagy importált adattal, „nincs ezen a gépen” jelzéssel. A program nem telepít és nem futtat telepítőt; a kézzel írt magyar szöveg megadhatja a csomag nevét.
12. **Kali forrásgép.** Az OSINT- és forenzikus programok jó része csak Kalin van alapból telepítve. Ezeket Kalin futó gyűjtő, vagy Kaliról exportált és máshol importált csomag adja. Az ilyen adatlap Windowson és Ubuntun „importált (Kali, verzió)” jelzést kap, sosem „helyben ellenőrzött”-et. Kali nem támogatott kiadási célrendszer, csak forrásgép.
13. **Man helyett más forrás.** Windowson a nyílt forrású programok (nmap, tshark, curl) nem adnak man oldalt; ott a saját súgókapcsoló a forrás. A Linuxon gyűjtött man oldal importálva megjeleníthető, de másik változatként.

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

**[1.1] Bővítés: `0003_sheetek_es_utmutatok` migráció.** Új táblák, a meglévők változatlanok maradnak. Részletek a 10.5 és 11.4 pontban.

| Tábla | Fontos mezők és szabályok |
|---|---|
| sheets | stabil azonosító (`linux`, `windows`, `osint`, `forensics`, `network`), magyar cím, leírás, sorrend, dataset_id |
| sheet_sections | sheet_id, magyar cím, sorrend |
| sheet_entries | section_id, tool_id, sorrend, elérhetőség, kiemelt kapcsolók, kiemelt példák, saját magyar megjegyzés |
| sheet_builds | sheet_id, gép/adathalmaz, építés ideje, bemeneti hash, bejegyzésenkénti állapot, eltérés az előzőtől |
| guides | stabil azonosító, magyar cím, kategória, platform, kockázati szint, engedélyköteles-e, ellenőrzési állapot |
| guide_params | guide_id, név, típus, felirat, alapérték, ellenőrzési szabály |
| guide_steps | guide_id, kulcs, sorrend, cél, parancssablon platformonként, használt kapcsolók, hatás, várható eredmény, értelmezés |
| guide_transitions | step_id, választás felirata, következő lépés kulcsa |

Meglévő mezők bővítése: `sources.status` kap `not_installed` és `help_not_collectable` értéket; `variants.distro` hivatalosan felveszi a `kali` értéket; `examples.effects` kap `data_loss_risk` értéket (pl. `dd` rossz `of=` paraméterrel); `user_items.kind` kap `guide_run` és `sheet_override` értéket.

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
| **[1.1]** GET /api/v1/sheets és /api/v1/sheets/{id} | Sheetlista; egy sheet a futtató gép adataival, platformszűrővel |
| **[1.1]** GET /api/v1/sheets/{id}/print | Nyomtatható HTML (A4), a böngésző nyomtatásával PDF |
| **[1.1]** POST /api/v1/sheets/{id}/build | Újraépítés a meglévő forrásokból, nem gyűjt és nem futtat semmit |
| **[1.1]** GET /api/v1/guides és /api/v1/guides/{id} | Útmutatólista és lépések, a helyi változathoz igazítva |
| **[1.1]** POST /api/v1/guides/{id}/render | Ellenőrzött paraméterekből parancsszöveget ad vissza; soha nem futtat |

## 7. Fejlesztési sorrend és elfogadás

A becslések egy fejlesztőre vonatkozó tervezési tartományok. A hardver, a tesztgépek és a natív csomagolás befolyásolják az átfutást.

| Szakasz | Feladat | Akkor kész, ha… | Nap |
|---|---|---|---:|
| M0 | Leltár, adattípusok, mintakimenetek, tesztgépek | Mindhárom rendszerről van eredetjelölt próbaminta és dokumentált hiánylista | 2–3 |
| M1 | Helyi indító, API, SQLite, első felület | Az lsblk és Get-Disk adatlap offline megnyílik mindhárom rendszeren | 4–6 |
| M2 | Linux-, CMD- és PowerShell-gyűjtők | A megismételt gyűjtés nem duplikál, a hibás adat nem írja felül az érvényeset | 5–8 |
| M3 | Parser, kereső, magyar adatlap, összeállító | Az eredeti forrás és a magyarázat összevethető, a másolt minta karakterpontos | 5–7 |
| **M3.1 [1.1]** | Parancs-sheetek: öt sheet definíciója, gyűjtőjegyzék bővítése, sheet-építő, nézet és nyomtatás | Mind az öt sheet offline megnyílik; a bejegyzések a helyi verzió kapcsolóit mutatják; a nem telepített és importált program jelölt; forrásváltozás után az újraépítés eltérést mutat | 6–8 |
| **M3.2 [1.1]** | Vezetett folyamatok: motor, paraméter-ellenőrzés, haladás mentése, első három útmutató | Az nmap-, tshark- és egy Windows-útmutató végigjárható; a hibás paramétert elutasítja; a kapott parancs karakterpontos; a helyi verzióból hiányzó kapcsolójú lépés jelölt; semmi nem fut le | 5–7 |
| M4 | Korábbi tartalom, saját tételek, import és mentés | Export és visszaállítás után minden rekord egyezik, az ütközések láthatók | 3–5 |
| M5 | Windows és Linux telepítők, frissítés, visszaállás | A tesztmátrix összes kötelező sora teljesül, offline telepítéssel is | 5–8 |
| M6 | Opcionális helyi fordítás, verziókülönbségek kiemelése | Modell nélkül is működik a teljes alapalkalmazás, minden piszkozat jelölt | 3–5 |

**[1.1] Első kiadható változat** az M0–M5, benne az M3.1 és M3.2, becslés szerint 35–52 fejlesztői nap (1.0-ban 24–37). A sorszámozás szándékosan nem tolódott el, mert a kész M0/M1 dokumentáció M2–M4 számokra hivatkozik. A számban nincs benne a mintegy 120 sheet-bejegyzés magyar szövegének megírása és ellenőrzése, ez tartalmi munka, bejegyzésenként kb. 15–30 perc. A további útmutatók (forenzikus lemezkép, OSINT domain-felderítés) szintén tartalmi ütemben készülnek, a motor után.

**[1.1] Hatás az M2-re.** Az M2 gyűjtőinek kezelniük kell a 4. fejezet 9–13. szabályát (programonkénti súgóhívás, interaktív programok, `not_installed`, Kali-import). A `catalog/collectors.json` bővítése a sheet-programokkal az M3.1 része, de a gyűjtő szerződését (`collectors/contract.py`) már az M2-ben erre kell méretezni.

M6 további 3–5 nap. A teljes Kali-katalógus kézi feldolgozása és a közös hálózati szerver külön projektütem.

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
| **[1.1]** Sheet-építés helyi forrásból | Windows sheet, hálózatos sheet | Linux, hálózatos, forenzikus sheet | Linux, hálózatos, forenzikus sheet |
| **[1.1]** Kaliról importált OSINT/forenzikus csomag | Kötelező | Kötelező | Kötelező |
| **[1.1]** Nem telepített program a sheeten | Kötelező | Kötelező | Kötelező |
| **[1.1]** Útmutató végigjárása, hibás paraméterrel is | nmap, Windows-hibaelhárítás | nmap, tshark | nmap, tshark |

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

## 10. [1.1] Parancs-sheetek

### 10.1 Mi a sheet?

A sheet egy témához tartozó, egy pillantással átlátható parancsgyűjtemény, szakaszokra bontva. Képernyőn kártyás táblázat, nyomtatva A4-es lap. Öt sheet készül: **Linux**, **Windows**, **OSINT**, **Forenzikus** és **Hálózatos**. Egy program több sheeten is szerepelhet (pl. a `dig` az OSINT és a hálózatos sheeten), de egyetlen `tools` rekord tartozik hozzá.

Egy sheet-bejegyzés tartalma:

| Elem | Honnan jön |
|---|---|
| Programnév, platformjelvények (Linux / Kali / Windows) | Katalógus |
| Egysoros magyar leírás | Kézzel írt magyar szöveg (`explanations`) |
| Szintaxis-sor | Helyi man/help, SYNOPSIS vagy Usage szakasz (M3 parser) |
| 3–8 kiemelt kapcsoló, rövid magyar és eredeti angol leírással | A kapcsolók listája a sheet-definícióból, a leírásuk a helyi forrásból |
| 1–3 kiemelt példa hatásjelvénnyel | `examples`, ellenőrzési státusszal |
| Forrás, verzió, gyűjtési idő, állapot | `sources`, `variants`, `datasets` |
| Ugrás a teljes adatlapra és az eredeti súgóra | Meglévő programadatlap |

Állapotjelzés bejegyzésenként: **helyben ellenőrzött**, **importált (gép, verzió)**, **katalógus (nem gyűjtött)**, **nincs ezen a gépen**, **súgó nem gyűjthető**, **újraellenőrzendő** (változott a forrás).

### 10.2 Kezdő programlisták

Jelölés: **L** = Debian/Ubuntu tárolóban elérhető (alapból vagy csomagból), **K** = jellemzően csak Kalin van telepítve, Debian/Ubuntu alatt nem vagy nem alapból, **W** = csak Windows, **LW** = mindkét rendszeren van natív változata. *Külső* = nem a rendszer része, külön telepítendő (a program nem telepíti).

**Linux sheet** (Debian/Ubuntu, alapprogramok; forrás: man, `--help`, Bash `help`)

| Szakasz | Programok |
|---|---|
| Fájlok, könyvtárak | `ls`, `cd`¹, `cp`, `mv`, `rm`, `mkdir`, `find`, `tar`, `chmod`, `chown`, `ln` |
| Szöveg | `cat`, `less`, `grep`, `sed`, `awk`, `sort`, `head`/`tail`, `wc` |
| Lemezek | `lsblk`, `df`, `du`, `mount`, `blkid` |
| Folyamatok, szolgáltatások | `ps`, `top`, `kill`, `systemctl`, `journalctl` |
| Felhasználók, jogok | `sudo`, `id`, `passwd`, `useradd` |
| Csomagok | `apt`, `dpkg` |
| Távoli munka | `ssh`, `scp`, `rsync`, `curl` |

¹ Bash beépített parancs, forrása a `help cd` (rögzített sablon).

**Windows sheet** (forrás: `help X`, `X /?`, PS 5.1 és PS 7 `Get-Help -Full`; mind W)

| Szakasz | CMD | PowerShell |
|---|---|---|
| Fájlok | `dir`, `cd`, `copy`, `robocopy`, `del`, `type`, `findstr`, `attrib` | `Get-ChildItem`, `Copy-Item`, `Remove-Item`, `Get-Content`, `Select-String` |
| Lemezek | `chkdsk`, `diskpart`², `fsutil` | `Get-Disk`, `Get-Volume`, `Get-Partition` |
| Rendszer | `systeminfo`, `tasklist`, `taskkill`, `sc`, `sfc`, `dism` | `Get-Process`, `Stop-Process`, `Get-Service`, `Get-ComputerInfo` |
| Napló | `wevtutil` | `Get-WinEvent` |
| Felhasználók | `net user`, `whoami` | `Get-LocalUser` |
| Hálózat (rövid) | `ipconfig`, `ping` | `Test-NetConnection` (részletesen a hálózatos sheeten) |

² Interaktív: csak katalógusleírás és `diskpart /?` szintű adat (4. fejezet 10. szabály). A `wmic` elavult, Windows 11 újabb kiadásaiból kikerült, nem kerül fel.

**OSINT sheet** (hálózati adatküldés minden bejegyzésnél; jogi figyelmeztetés a sheet tetején)

| Szakasz | Programok |
|---|---|
| Domain, DNS | `whois` (L; W: Sysinternals, *külső*), `dig` (L), `host` (L), `nslookup` (LW), `Resolve-DnsName` (W), `dnsrecon` (K), `dnsenum` (K) |
| Gyűjtő keretrendszerek | `theHarvester` (K), `recon-ng`² (K), `spiderfoot` (K), `amass` (K) |
| Személy, felhasználónév | `sherlock` (K) |
| Metaadat | `exiftool` (L; W: *külső*), `metagoofil` (K) |

Ezek többségénél nincs man oldal, a forrás a `--help`/`-h` (4. fejezet 9. szabály). A grafikus programok (pl. Maltego) nem kerülnek a sheetre, mert nincs gyűjthető súgójuk.

**Forenzikus sheet**

| Szakasz | Programok |
|---|---|
| Képalkotás, hash | `dd` (L), `dc3dd` (L/K), `dcfldd` (L/K), `ewfacquire`/`ewfinfo` (L, libewf), `sha256sum`/`md5sum` (L), `Get-FileHash` (W), `certutil -hashfile` (W) |
| Fájlrendszer-elemzés | Sleuth Kit: `mmls`, `fls`, `icat`, `istat` (L) |
| Fájlvisszaállítás, carving | `foremost` (L), `photorec`/`testdisk` (L; W: *külső*), `binwalk` (L), `bulk_extractor` (K) |
| Fájlvizsgálat | `file`, `strings`, `xxd`, `hexdump` (L), `exiftool`, `yara` (L; W: *külső*) |
| Memória | `vol` – Volatility 3 (K; W: *külső*, Python) |
| Idővonal, naplók | `log2timeline.py`/`psort.py` – Plaso (K), `wevtutil`, `Get-WinEvent` (W) |

A képalkotó parancsok `data_loss_risk` és `elevated` jelvényt kapnak; a sheet tetején figyelmeztetés: írásvédett csatolás, `if=`/`of=` ellenőrzése.

**Hálózatos sheet**

| Szakasz | Programok |
|---|---|
| Interfész, cím, útvonal | `ip`, `nmcli`, `iw`, `ethtool` (L); `ipconfig`, `route`, `netsh`, `Get-NetIPAddress` (W) |
| Kapcsolatok | `ss` (L); `netstat` (W, Linuxon elavult); `Get-NetTCPConnection` (W) |
| Elérhetőség, útvonal | `ping` (LW), `traceroute`/`tracepath`/`mtr` (L), `tracert`, `pathping`, `Test-NetConnection` (W) |
| Felderítés | `nmap` (LW, Windowson *külső* telepítő), `masscan` (L/K), `arp-scan` (L), `arp` (LW) |
| Forgalomrögzítés | `tshark` (LW, Windowson Wireshark-telepítővel), `tcpdump` (L), `pktmon` (W) |
| Kapcsolatpróba, átvitel | `nc`/`ncat` (L; W: `ncat` az nmap-pel), `curl` (LW, Windows 10+ beépített `curl.exe`), `wget` (L) |
| Wi-Fi | `aircrack-ng` csomag (L/K, monitor mód csak Linuxon); `netsh wlan` (W) |

Kezdő méret: ~120 bejegyzés, átfedéssel ~105 program. A pontos lista a `catalog/sheets/*.json` fájlokban él, ez a táblázat a kiinduló javaslat.

### 10.3 Hogyan épül a sheet man/help forrásból?

A sheet nem önálló szöveg, hanem a meglévő adatokból összeállított nézet. A 4. fejezet szabályai változatlanul érvényesek: a gyűjtő csak katalógusban rögzített parancsot futtat, a nyers forrás külön marad, semmi nem jön az internetről.

1. **Sheet-definíció** (`catalog/sheets/<id>.json`, kézzel karbantartott): szakaszok, bejegyzések sorrendje, programonként a kiemelt kapcsolók listája (pl. nmap: `-sn`, `-sV`, `-p`, `-T4`, `-oA`) és a kiemelt példák azonosítói.
2. **Gyűjtőjegyzék** (`catalog/collectors.json`): minden sheet-programhoz egy bejegyzés a pontos súgóhívással, verziólekérdezéssel, elfogadott kilépési kódokkal és csatornával (9. szabály).
3. **Gyűjtés** (M2 gyűjtő): nyers man és help, állapottal. Nem telepített programnál `not_installed`, a korábbi érvényes változat megmarad.
4. **Feldolgozás** (M3 parser): szakaszok, SYNOPSIS/Usage, kapcsolók (rövid és hosszú alak, értéktípus), EXAMPLES szakasz.
5. **Összeállítás** (sheet-építő): bejegyzésenként kiválasztja a futtató gépre legjobban illő változatot ebben a sorrendben: helyben gyűjtött → importált → katalógus. A kiemelt kapcsolókat a változat feldolgozott kapcsolóihoz illeszti, kis- és nagybetű pontossággal. Ha egy kiemelt kapcsoló a helyi verzióban nincs meg, „ebben a verzióban nincs” jelzést kap, és nem kerül másolható példába. Ha a feldolgozás bizonytalan, a bejegyzés a teljes eredeti súgóra mutat (5. szabály).
6. **Pillanatkép** (`sheet_builds`): az építés bemenetei a felhasznált források SHA-256 értékei. Ha egyik sem változott, nincs új építés. Ha valamelyik igen, új pillanatkép és bejegyzésszintű eltéréslista készül, az érintett magyar szöveg „Újraellenőrzendő” lesz (6. szabály).
7. **Megjelenítés és nyomtatás**: képernyőn szűrhető (platform, állapot, hatás), nyomtatva tömör A4-es elrendezés, a lap alján az építés idejével és a források listájával.

**Terjesztés (8. szabály).** A kezdő adatbázis és az export csak saját magyar szöveget, kapcsolóneveket, metaadatot és forráshivatkozást tartalmaz. Az eredeti angol kapcsolóleírás csak a helyi gépen, helyi forrásból jelenik meg. A nyomtatott sheet magánhasználatra készül; a nyomtatási nézet ezt a láblécben jelzi.

### 10.4 Saját módosítás

A felhasználó elrejthet vagy hozzáadhat bejegyzést, és saját megjegyzést írhat. Ez `user_items` (`sheet_override`) rekordként tárolódik, ezért a sheet újraépítése nem írja felül, és a személyes mentés tartalmazza.

### 10.5 Adatmodell

A 6. fejezet [1.1] táblázata szerint. Lényeges szabályok:

- `sheet_entries.availability`: `base`, `package`, `kali`, `windows_builtin`, `external_install`; több is lehet platformonként (JSON).
- `sheet_entries.featured_options`: JSON lista a pontos kapcsolóalakokkal; az illesztés a `options.short_form`/`long_form` mezőkre történik.
- `sheet_builds.entry_states`: JSON, bejegyzésenként a választott változat kulcsa, a forrás SHA-256 és az állapot. Ebből számolható az eltérés.
- A sheet-definíció a `catalog` adathalmazba tartozik; próbaadat továbbra is `sample` jelzéssel külön marad.

## 11. [1.1] Vezetett folyamatok

### 11.1 Mire való?

Egy útmutató egy valós feladatot visz végig lépésenként: mi a cél, melyik parancs kell, mit kell beírni, mit fogsz látni és mit jelent. A CMDDeck **nem futtat parancsot**: a lépés kész, ellenőrzött parancsszöveget ad, a felhasználó a saját terminálján futtatja, majd jelzi, hogy merre megy tovább.

### 11.2 Az útmutató szerkezete

| Elem | Tartalom |
|---|---|
| Fejléc | Cím, cél, kategória, platform, szükséges programok, kockázati szint, becsült idő |
| Előfeltételek | Programok és minimális verzió (a helyi `variants` adatból ellenőrizve), szükséges jogosultság, gyakorlófájl |
| Engedély-megerősítés | Hálózati felderítésnél és OSINT-nál kötelező jelölőnégyzet: „Csak saját vagy írásban engedélyezett célponton használom.” |
| Paraméterek | Típusos mezők, egyszer kitöltve az összes lépés használja őket |
| Lépések | Cél, magyarázat, parancssablon platformonként, hatásjelvények, várható eredmény, értelmezés |
| Elágazások | A lépés végén választás (pl. „Találtál élő gépet?” igen/nem), a következő lépés kulcsával |
| Zárás | Összefoglaló, a futtatott parancsok listája másolható formában, saját jegyzet |

**Paramétertípusok:** `ipv4`, `ipv6`, `cidr`, `hostname`, `domain`, `interface`, `port_list`, `path`, `filename`, `integer`, `duration`, `enum`. Minden típushoz szigorú ellenőrzés tartozik.

**Biztonság.** A parancsszöveget a szerver állítja össze a sablonból és az ellenőrzött paraméterekből (`POST /api/v1/guides/{id}/render`). A paraméter csak a saját típusának megfelelő értéket fogadhat el; a kapott értéket a célshellnek megfelelően idézőjelezi (Bash, CMD és PowerShell külön szabály). Shell-metakarakter (`;`, `|`, `&`, `` ` ``, `$(`) nem kerülhet a parancsba. Ez ugyanaz az elv, mint az összeállítónál: nincs tetszőleges parancsot elfogadó végpont, és nincs futtatás.

**Helyi verzióhoz igazítás.** A lépés `used_options` listáját a program a helyi változat kapcsolóival veti össze. Ha valamelyik hiányzik, a lépés figyelmeztetést kap, és a sheethez hasonlóan „ebben a verzióban nincs” jelzést mutat. Ha a program nincs telepítve, az útmutató elindítható, de az előfeltételnél ezt jelzi.

**Haladás mentése.** A paraméterek, az aktuális lépés, a választott ágak és a saját jegyzet `user_items` (`guide_run`) rekordba kerül. Ez a személyes mentés része, de megosztható csomagba nem kerül, mert IP-címeket és célpontneveket tartalmazhat.

**Kimenet értelmezése.** Az első változatban a felhasználó maga hasonlítja a kimenetet a lépés „várható eredmény” leírásához. Beillesztett kimenet automatikus elemzése (pl. nmap XML, tshark mezőexport) későbbi bővítés, M6 után.

### 11.3 Első útmutatók

**A) Saját hálózat feltérképezése nmap-pel** (Linux, Windows; hálózati adatküldés, engedély-megerősítés)

1. Saját cím és alháló kiderítése: `ip -br addr` / `ipconfig`. Paraméter: `cidr`.
2. Élő gépek keresése: `nmap -sn <cidr>`. Elágazás: van találat → 3., nincs → hibaelhárító lépés (tűzfal, rossz alháló).
3. Nyitott portok és szolgáltatások egy gépen: `nmap -sV -T4 <ipv4>`.
4. Teljes porttartomány, ha szükséges: `nmap -p- <ipv4>`.
5. Eredmény mentése: `nmap ... -oA <filename>`.
6. Értelmezés: open / closed / filtered, szolgáltatásverzió, mi a következő vizsgálat.

**B) Forgalom rögzítése és elemzése tshark-kal** (Linux, Windows; emelt jog vagy `wireshark` csoport a rögzítéshez)

1. Interfészek listája: `tshark -D`. Paraméter: `interface`.
2. Rögzítés időkorláttal: `tshark -i <interface> -a duration:<duration> -w <filename>.pcapng`.
3. Olvasás szűrővel: `tshark -r <filename>.pcapng -Y "dns"` (a szűrő `enum` listából: dns, http, tls, icmp, arp).
4. Beszélgetések statisztikája: `tshark -r <filename>.pcapng -q -z conv,ip`.
5. Mezők exportja: `tshark -r <filename>.pcapng -T fields -e ip.src -e ip.dst -e dns.qry.name`.
6. Értelmezés. Gyakorláshoz a régi CMDDeck PCAP-mintája használható, ha a leltár (M4) megtalálja és a licence engedi.

**C) Windows hálózati hibaelhárítás** (csak W, csak olvasás)

`ipconfig /all` → `ping <átjáró>` → `ping <külső cím>` → `Resolve-DnsName <domain>` → `Test-NetConnection <host> -Port <port>` → `tracert <host>`, elágazással a hiba helye szerint.

**Később, tartalmi ütemben:** forenzikus lemezkép készítése és ellenőrzése (`lsblk` → írásvédelem → `dc3dd` hash-sel → `sha256sum` → `mmls`/`fls`); OSINT domain-felderítés (`whois` → `dig` → `theHarvester` passzív forrásokkal); Linux szolgáltatás hibakeresése (`systemctl status` → `journalctl -u`).

Az útmutatók kézzel írt tartalmak (`catalog` adathalmaz, szerzővel és ellenőrzési állapottal). A man/help nem ír le munkafolyamatot, ezért abból útmutató nem generálható; a helyi forrás csak a kapcsolók meglétét igazolja és az „Eredeti súgó” hivatkozást adja. M6 után AI-piszkozat készülhet, de csak „piszkozat” jelzéssel, kézi jóváhagyásig.

### 11.4 Adatmodell

- `guides`: `id`, `title_hu`, `category`, `os_scope` (JSON), `risk_level` (`read_only`, `network`, `elevated`, `data_loss_risk`), `requires_authorization`, `review_status`, `author`, `dataset_id`.
- `guide_params`: `guide_id`, `name`, `type`, `label_hu`, `default`, `constraint` (JSON, pl. enum-értékek, tartomány).
- `guide_steps`: `guide_id`, `key`, `ord`, `title_hu`, `body_hu`, `templates` (JSON: `{"bash": ..., "cmd": ..., "powershell": ...}`), `tool_id`, `used_options` (JSON), `effects` (JSON), `expected_hu`, `interpret_hu`.
- `guide_transitions`: `step_id`, `label_hu`, `next_step_key` (NULL = vége).
- Ellenőrzés betöltéskor: minden `next_step_key` létező lépés, minden sablonban használt paraméter definiált, nincs elérhetetlen lépés.

### 11.5 M3.1 és M3.2 nyitott kérdései

- [ ] Nyomtatás: elég-e a böngésző nyomtatása PDF-re, vagy kell beépített PDF-export (függőség és csomagméret).
- [ ] Kali: a CMDDeck fusson-e Kalin teljes alkalmazásként, vagy csak egy hordozható gyűjtő-exportáló (egyszerűbb, nem kell rá kiadási teszt).
- [ ] Windows *külső* programok (nmap, Wireshark, Sysinternals): a gyűjtő a PATH-on vagy rögzített telepítési helyen keresse őket (1. és 2. szabály szerint csak rögzített helyen).
- [ ] Engedély-megerősítés: útmutatónként egyszer vagy minden indításkor.

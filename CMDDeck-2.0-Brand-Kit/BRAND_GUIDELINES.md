# CMDDeck 2.0 — Arculati útmutató

## Alapelvek
A kiválasztott második látványterv alapján újrarajzolt, szerkeszthető vektoros arculat. A terminálkártyák a többplatformos parancsgyűjteményt jelképezik. A sárga 2.0 jelölés és a négyszínű kártyapakli megmarad. A rikító vörös önálló szemantikus kiemelés, nem változtatja meg a főlogót.

| Szerep | HEX | Használat |
|---|---|---|
| Grafit | #0B0F14 | Háttér |
| Felület | #131B24 | Kártyák |
| Keret | #34414F | Elválasztók |
| Neonzöld | #39FF14 | Primer akcentus, siker, olvasás |
| Neonsárga | #FFE600 | Verzió, kiemelés, figyelmeztetés |
| Cián | #00D9FF | Információ, hálózat |
| Neonlila | #A855F7 | Dokumentáció, kategória |
| Rikító vörös | #FF1744 | Hiba, veszély, állapotmódosítás, emelt jog |
| Fehér | #FFFFFF | Szöveg, piktogram |
| Tompított | #A8B6C5 | Másodlagos szöveg |

- A veszélyt mindig ikon és szöveg is jelölje; ne csak szín. Példák: „Állapotmódosítás”, „Emelt jogosultság”, „Hiba”.
- Vörös kitöltésen grafit szöveg; ne használj fehér kisbetűs feliratot a vörös alapon. A lila akcentuson is sötét szöveget alkalmazz. A konkrét felület kontrasztját ellenőrizd.
- A piros jelzés nem jelenti automatikusan, hogy a parancs rosszindulatú. A kategória és a hatás külön mező. A felület ne futtasson parancsokat.
- A főlogó körül legalább az ikon magasságának 10%-a maradjon szabadon. Ne torzítsd, ne használj erős neonfényt vagy árnyékot.
- 16–32 px méretnél az egyszerűsített alkalmazásikont használd. A kategóriaikonok mellé szöveges megnevezés kerüljön.
- A logófelirat görbévé alakított, nincs szükség betűkészletfájlra. Az SVG-k saját vektoros rekonstrukciók, nem a raszteres látványterv kivágásai. A Windows-, Debian-, Ubuntu- és Kali-piktogram védjegy miatt nincs a nyilvános csomagban; ezeknél a rendszereknél semleges ikon (terminál, PowerShell) áll, a név mindig ki van írva. A Linux-pingvin a kit saját, stilizált rajza, nem az eredeti Tux-kép.

## Integráció a projektbe

- React/Vite: másold az `assets/web/` fájljait a `frontend/public/` alá, a logókat és kategóriaikonokat a `frontend/src/assets/` alá. Importáld a `theme/theme.css` fájlt a belépési ponton.
- HTML: `<link rel="icon" type="image/svg+xml" href="/favicon.svg">` és `<link rel="alternate icon" href="/favicon.ico">`. A publikált alapútvonalat igazítsd a Vite konfigurációhoz.
- Windows: a `cmddeck.ico` használható a PyInstaller `--icon` argumentumához és az Inno Setup `SetupIconFile` beállításához. Az installer és a futtatható fájl ikonja külön beállítás.
- Linux: telepítsd az `app-icon.svg` fájlt `/usr/share/icons/hicolor/scalable/apps/cmddeck.svg` néven; a PNG méreteket a megfelelő `hicolor/<méret>x<méret>/apps/cmddeck.png` útvonalra. A .desktop fájlban `Icon=cmddeck` legyen.
- GitHub README: `assets/graphics/github-banner.png` másolható a tároló dokumentációs könyvtárába.
- Az indítóképernyő statikus grafika; valódi állapotjelzést a futtatókörnyezet adjon, ne a kép.

## Ellenőrzés
A fájlok renderelése és ICO méretlistája ellenőrizve. Windows telepítő, GNOME/Xfce alkalmazásmenü és tényleges Vite build nem futott: ezeket a projekt M5 tesztmátrixában kell ellenőrizni.

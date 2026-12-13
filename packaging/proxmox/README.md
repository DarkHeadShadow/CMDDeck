# CMDDeck közös katalógus – Proxmox LXC

Egyetlen CMDDeck-példány fut egy nem privilegizált Debian 13 konténerben. A helyi hálózatról
böngészőből, HTTPS-en érhető el (saját aláírású tanúsítvánnyal), saját fiókokkal.

| Szerep | Mit tehet |
|---|---|
| `reader` (olvasó) | böngészés, keresés, adatlapok, dokumentáció, parancsösszeállító, másolás |
| `editor` (szerkesztő) | mint az olvasó, továbbá saját parancsok és kategóriák, példák, jegyzetek, kedvencek, gyűjtés, import, AI-szövegek, beállítások |

A szerver soha nem futtat felhasználói parancsot. A gyűjtés csak a rögzített, átnézett
súgóparancsokat futtatja, és a **konténeren belül** (Debian 13) teszi. Windows- vagy
Proxmox-gazdagép adatait továbbra is a hordozható gyűjtővel (`cmddeck-collector.pyz`) hozd
létre, és importáld (Import panel).

## Hol futtatod a parancsokat?

A leírás három helyet különböztet meg. A prompt mutatja, hol vagy:

| Hely | Prompt (példa) | Mire való |
|---|---|---|
| Windows PowerShell | `PS C:\Users\...>` | letöltött fájlok átmásolása (`scp`), belépés a gazdagépre (`ssh`) |
| Proxmox gazdagép | `root@pve:~#` | `pct` parancsok, a telepítő szkript futtatása |
| CMDDeck konténer | `root@cmddeck:~#` | `cmddeck-user`, `cmddeck version`, `systemctl` |

- A `pct` parancs **csak a gazdagépen** létezik. A konténerben „command not found” hibát ad.
- A gazdagépről a konténerbe a `pct enter 210` paranccsal, onnan vissza az `exit` paranccsal jutsz.
- A Proxmox webfelületén a gazdagép parancssora: **pve → Shell**.

## Előfeltételek

- Proxmox VE, amelynek sablontárában elérhető a `debian-13-standard` sablon (tesztelve:
  Proxmox VE 9, Debian 13 alapon), és root hozzáférés a gazdagéphez.
- Internetkapcsolat a gazdagépen és a konténerben: a Debian 13 sablont és a Debian csomagokat le kell tölteni.
- Egy szabad, **statikus** IPv4-cím a hálózaton, mert a tanúsítvány erre a címre szól.
- Egy szabad konténer-azonosító (CTID), például 210.

## Telepítés

### 1. Fájlok letöltése (Windows)

A [GitHub-kiadás](https://github.com/DarkHeadShadow/CMDDeck/releases) oldaláról töltsd le
ugyanabba a mappába:

- `cmddeck_<verzió>_amd64.deb`
- `create-cmddeck-lxc.sh`
- `SHA256SUMS.txt` (ellenőrzéshez)

Ellenőrzés PowerShellben (a kiírt értéknek egyeznie kell a `SHA256SUMS.txt` megfelelő sorával):
```
cd <a letöltés mappája>
Get-FileHash cmddeck_<verzió>_amd64.deb, create-cmddeck-lxc.sh -Algorithm SHA256
```

### 2. Átmásolás a gazdagépre (Windows)

Ugyanabból a mappából futtasd, ahol a fájlok vannak:
```
scp cmddeck_<verzió>_amd64.deb create-cmddeck-lxc.sh root@192.168.1.10:
ssh root@192.168.1.10
```
A „No such file or directory” hiba azt jelenti, hogy a PowerShell nem a letöltés mappájában áll.

### 3. Hálózati adatok ellenőrzése (gazdagép)

```
ls -l cmddeck_*.deb create-cmddeck-lxc.sh   # mindkét fájl itt legyen
ip -4 addr show vmbr0                       # a "/" utáni szám az előtag, pl. /24
ip route | grep default                     # a "via" utáni cím az átjáró
pct list; qm list                           # a választott CTID (pl. 210) ne szerepeljen
ping -c2 -W1 192.168.1.20                  # ne válaszoljon: a cím szabad
pvesm status                                # van-e local-lvm (ha nincs: --storage <név>)
```
Az `--ip` előtagja egyezzen a gazdagépével. Az `--gw` legyen a gazdagép átjárója. Az
alhálózaton kívüli átjárót is kezeli a Proxmox: ilyen hálózatban is teszteltük
(a gazdagép /24-es alhálózatán kívüli átjáróval, `onlink` útvonallal).

### 4. A szkript futtatása (gazdagép)

```
chmod +x create-cmddeck-lxc.sh
./create-cmddeck-lxc.sh --deb ./cmddeck_<verzió>_amd64.deb --ctid 210 \
    --ip 192.168.1.20/24 --gw <átjáró>
```

| Kapcsoló | Alapérték | Jelentés |
|---|---|---|
| `--ctid` | – (kötelező) | konténer-azonosító |
| `--deb` | – (kötelező) | a .deb csomag útvonala |
| `--ip` | – (kötelező) | statikus cím előtaggal, pl. `192.168.1.20/24` |
| `--gw` | – (kötelező) | átjáró |
| `--hostname` | `cmddeck` | a konténer neve (a tanúsítványban is) |
| `--port` | `8443` | HTTPS-port (1024–65535) |
| `--storage` | `local-lvm` | a konténer lemezének tárolója |
| `--template-storage` | `local` | a Debian 13 sablon tárolója |
| `--bridge` | `vmbr0` | hálózati híd |
| `--memory` / `--disk` / `--cores` | `1024` MB / `8` GB / `2` | erőforrások |

A szkript lépései:
1. letölti a Debian 13 sablont, ha még nincs meg;
2. létrehozza és elindítja a nem privilegizált konténert (automatikus indítás bekapcsolva);
3. a konténerben frissíti a csomagokat, telepíti a CMDDecket és az OpenSSL-t;
4. létrehozza a `cmddeck` szolgáltatásfiókot és a saját aláírású tanúsítványt (10 év);
5. beállítja és elindítja a `cmddeck` systemd-szolgáltatást.

Sikeres futás végén a kimenet `active` sort, a címet, a tanúsítvány **SHA-256 ujjlenyomatát**
és az első fiók létrehozásának parancsát mutatja. Az ujjlenyomatot jegyezd fel.

### 5. Első fiók (konténer)

Fiók nélkül senki nem tud belépni. A gazdagépen:
```
pct enter 210
cmddeck-user add anna --role editor
exit
```
- Az `anna` helyére a saját felhasználóneved kerül. A `<név>` mintát **kacsacsőrök nélkül**
  írd: a `<` jelet a bash fájlként értelmezi.
- A jelszót kétszer kéri, gépelés közben nem látszik.
- Siker esetén ezt írja ki: `Létrehozva: anna (editor)`.

### 6. Megnyitás böngészőben

1. Nyisd meg: `https://192.168.1.20:8443` (a `https://` és a port is kell).
2. A böngésző figyelmeztet, hogy a tanúsítvány nem megbízható. A lakat vagy a „Nem biztonságos”
   jelzésre kattintva nézd meg a tanúsítvány SHA-256 ujjlenyomatát. Csak akkor fogadd el,
   ha egyezik a szkript által kiírttal.
3. Lépj be az 5. lépésben létrehozott névvel és jelszóval.

**Fontos:** a CMDDeck-fiók csak a böngészős belépéshez való. A Proxmox felületén a konténer
**Console** fülén Linux-bejelentkezés jelenik meg; ott a CMDDeck-fiók nem működik, a konténer
`root` fiókjának pedig alapból nincs jelszava. A konténerhez a `pct enter 210` paranccsal férsz
hozzá. Ha mégis a Console fület szeretnéd használni, a konténerben állíts be root jelszót:
`passwd root`.

## Indítás, leállítás, állapot

A szolgáltatás a konténer indulásakor magától elindul, a konténer pedig a Proxmox indulásakor.
Kézi kezelés a konténerben:
```
systemctl status cmddeck        # állapot
systemctl restart cmddeck       # újraindítás (mindenki kijelentkezik)
systemctl stop cmddeck          # leállítás
systemctl start cmddeck         # indítás
journalctl -u cmddeck -n 50     # napló
cmddeck version                 # telepített verzió
```
A gazdagépről ugyanez `pct exec 210 -- ...` előtaggal, például `pct exec 210 -- systemctl status cmddeck`.
A konténer egészét a gazdagépen a `pct start 210`, `pct shutdown 210` és `pct status 210` parancs kezeli.

## Fiókkezelés (konténer)

```
cmddeck-user list
cmddeck-user add <név> --role reader|editor
cmddeck-user passwd <név>
cmddeck-user role <név> reader|editor
cmddeck-user disable <név>      # azonnal kijelentkezteti
cmddeck-user enable <név>
cmddeck-user delete <név>
```

- A felhasználónév 3–32 karakter: kisbetű, szám, `.`, `_`, `-`.
- A jelszó legalább 10 karakter. Scrypt-hash-ként tárolódik.
- 5 hibás próbálkozás után a belépés egyre hosszabb ideig (legfeljebb 5 percig) vár.
- A munkamenet 12 óra tétlenség után lejár.
- Elfelejtett jelszó: `cmddeck-user passwd <név>`.

## Adatok átvitele a helyi CMDDeckből (Windows, Kali, Proxmox súgók)

A konténerben futó gyűjtés csak a Debian 13 parancsait látja. Más gépek gyűjtött vagy importált
súgóját a helyi CMDDeckből csomagba írod, és a szerveren importálod.

1. A helyi gépen (Windows PowerShell; 2.0.0b9-től):
   ```
   & "$env:LOCALAPPDATA\Programs\CMDDeck\cmddeck.exe" export-bundle
   ```
   Ez kilistázza az adathalmazokat (pl. `collected-…` = ezen a gépen gyűjtött,
   `imported-…-kali` = Kali). Exportálás egy mappába:
   ```
   mkdir $HOME\cmddeck-atvitel
   & "$env:LOCALAPPDATA\Programs\CMDDeck\cmddeck.exe" export-bundle --all --out $HOME\cmddeck-atvitel
   ```
   Egy adathalmaz: `export-bundle <azonosító> --out <fájl>`. Meglévő fájlt nem ír felül.
2. A böngészőben lépj be a szerverre **szerkesztő** fiókkal → **Import** → válaszd ki a
   `.cmddeck.json` fájlt → nézd át az előnézetet → **Importálás**. Csomagonként ismételd.
3. Az adatok a szerveren „importált” adathalmazként jelennek meg (pl. „Windows”, „Kali 2026.2”).
   Újraimportáláskor nincs duplikáció; a változott súgót a Változások panel mutatja.

A csomag eredeti súgószöveget tartalmaz (man-oldalak, Microsoft-súgó): csak saját gépek között
használd, ne tedd közzé.

## Frissítés

1. Töltsd le az új `.deb` csomagot és `create-cmddeck-lxc.sh` szkriptet, és másold át őket
   a gazdagépre (lásd 1–2. lépés).
2. A gazdagépen:
   ```
   chmod +x create-cmddeck-lxc.sh
   ./create-cmddeck-lxc.sh --update --ctid 210 --deb ./cmddeck_<új verzió>_amd64.deb
   ```
3. Sikeres frissítés végén a kimenetben `active`, az új verziószám és `Kész.` olvasható.
   Ellenőrzés: `pct exec 210 -- cmddeck version`.

A fiókok, az adatok és a tanúsítvány megmaradnak; a frissítés után mindenkinek újra be kell
jelentkeznie. A frissítés a `cmddeck-user` segédparancsot is a `/usr/bin` alá teszi (a
2.0.0b6-tal létrehozott konténerben még a `/usr/local/sbin` alatt volt).

## Hibaelhárítás

| Jelenség | Ok és teendő |
|---|---|
| `scp: ... No such file or directory` | A PowerShell nem a letöltés mappájában áll: `cd` oda, majd újra. |
| `pct: command not found` | A konténerben vagy (`root@cmddeck`). `exit`, és a gazdagépen futtasd. |
| `cmddeck-user: command not found` | Régi (b6) konténer: futtasd a frissítést, vagy használd a `/usr/local/sbin/cmddeck-user` útvonalat. |
| `anna: No such file or directory` jellegű hiba | A parancsban kacsacsőr maradt (`<név>`). Írd a nevet kacsacsőrök nélkül. |
| A böngésző nem éri el a címet | `pct exec 210 -- systemctl status cmddeck`; a címben legyen `https://` és `:8443`. |
| „Login incorrect” a Proxmox Console-on | Ez Linux-belépés, nem CMDDeck. Lásd a 6. lépés megjegyzését. |
| A frissítés után régi a verzió | A régi .deb került át, vagy a frissítés hibával állt le. Ellenőrizd a fájlneveket, és futtasd újra a kimenet figyelésével. |

## Tudnivalók

- A munkamenetek a memóriában vannak: a szolgáltatás újraindítása után mindenkinek újra be
  kell jelentkeznie.
- A kedvencek és a jegyzetek közösek (a példányhoz tartoznak, nem a fiókhoz).
- Az Ollama-támogatás csak helyi (loopback) címet fogad el. Ha használni akarod, az Ollamának
  a konténeren belül kell futnia.
- Biztonsági mentés: a `/var/lib/cmddeck` könyvtár (a szolgáltatás leállítása után), vagy a
  Proxmox mentése a konténerről.
- Csak a helyi hálózatra szánt. Ne tedd ki az internetre (port-továbbítás, reverse proxy).

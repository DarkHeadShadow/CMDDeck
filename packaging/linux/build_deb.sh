#!/usr/bin/env bash
# CMDDeck – Debian/Ubuntu .deb csomag építése (PyInstaller onedir → /opt/cmddeck).
#
# Futtatás a projekt gyökeréből, Linuxon (pl. WSL Ubuntu):
#   PYTHON=~/cmddeck-build/bin/python packaging/linux/build_deb.sh
# Előfeltétel: a PYTHON környezetben fastapi, uvicorn, pyinstaller; dpkg-deb;
# kész frontend/dist (npm run build) – a frontend platformfüggetlen, Windowson is épülhet.
#
# FONTOS (glibc): a PyInstaller-csomag csak az építő gépnél nem régebbi glibc-n fut.
# A kiadást ezért a legrégebbi célrendszeren kell építeni (Ubuntu 22.04: glibc 2.35;
# Debian 12: 2.36). A Depends mezőbe az építő gép glibc-verziója kerül, így régebbi
# rendszeren a dpkg érthető hibával elutasítja a telepítést, nem a program omlik össze.
#
# Elhelyezés (terv 12. fejezet): program /opt/cmddeck, indító /usr/bin/cmddeck,
# adatok ~/.local/share/cmddeck (a program hozza létre, a csomag nem nyúl hozzá).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="${PYTHON:-python3}"
WORK="${WORK:-$HOME/.cache/cmddeck-build}"
OUT="$ROOT/dist/release"

step() { printf '==> %s\n' "$*"; }

VERSION="$("$PYTHON" -c "import sys; sys.path.insert(0, '$ROOT/backend'); import cmddeck; print(cmddeck.__version__)")"
# Debian-verziószám: az előzetes kiadás (b1, rc1) a ~ jellel a végleges elé rendeződik.
DEB_VERSION="$(printf '%s' "$VERSION" | sed -E 's/([0-9])((a|b|rc)[0-9]+)$/\1~\2/')"
ARCH="$(dpkg --print-architecture)"
GLIBC="$(ldd --version | sed -n 1p | grep -oE '[0-9]+\.[0-9]+$')"
step "CMDDeck $VERSION → $DEB_VERSION ($ARCH, glibc >= $GLIBC)"

[ -f "$ROOT/frontend/dist/index.html" ] || { echo "Hiányzik a frontend/dist (npm run build)" >&2; exit 1; }

step 'Hordozható gyűjtő (.pyz)'
mkdir -p "$ROOT/dist"
(cd "$ROOT" && PYTHONPATH="$ROOT/backend" "$PYTHON" -m cmddeck build-collector --out "$ROOT/dist/cmddeck-collector.pyz")
step 'PyInstaller'
rm -rf "$WORK"
"$PYTHON" -m PyInstaller --noconfirm --clean --log-level WARN \
    --distpath "$WORK/dist" --workpath "$WORK/work" "$ROOT/packaging/cmddeck.spec"
"$WORK/dist/cmddeck/cmddeck" version

step 'Csomagfa'
STAGE="$WORK/deb/cmddeck_${DEB_VERSION}_${ARCH}"
install -d "$STAGE/DEBIAN" "$STAGE/opt" "$STAGE/usr/bin" \
    "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/scalable/apps" "$STAGE/usr/share/doc/cmddeck"
cp -a "$WORK/dist/cmddeck" "$STAGE/opt/cmddeck"
ln -s /opt/cmddeck/cmddeck "$STAGE/usr/bin/cmddeck"
install -m 0644 "$ROOT/packaging/linux/cmddeck.desktop" "$STAGE/usr/share/applications/cmddeck.desktop"
# Alkalmazásikon a CMDDeck-2.0-Brand-Kit-ből: vektoros és 16–512 px-es PNG (hicolor téma).
install -m 0644 "$ROOT/packaging/linux/cmddeck.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/cmddeck.svg"
for size in 16 24 32 48 64 96 128 256 512; do
    install -d "$STAGE/usr/share/icons/hicolor/${size}x${size}/apps"
    install -m 0644 "$ROOT/packaging/linux/icons/cmddeck-$size.png" "$STAGE/usr/share/icons/hicolor/${size}x${size}/apps/cmddeck.png"
done
install -m 0644 "$ROOT/packaging/linux/copyright" "$STAGE/usr/share/doc/cmddeck/copyright"
install -m 0644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/cmddeck/LICENSE"
# Egységes jogosultságok: könyvtár és futtatható 0755, minden más 0644.
find "$STAGE/opt/cmddeck" -type d -exec chmod 0755 {} +
find "$STAGE/opt/cmddeck" -type f -exec chmod 0644 {} +
find "$STAGE/opt/cmddeck" -type f \( -name '*.so*' -o -path '*/opt/cmddeck/cmddeck' \) -exec chmod 0755 {} +

SIZE_KB="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"
sed -e "s/@VERSION@/$DEB_VERSION/" -e "s/@ARCH@/$ARCH/" -e "s/@GLIBC@/$GLIBC/" -e "s/@SIZE@/$SIZE_KB/" \
    "$ROOT/packaging/linux/control.in" > "$STAGE/DEBIAN/control"

step 'dpkg-deb'
mkdir -p "$OUT"
DEB="$OUT/cmddeck_${DEB_VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group -Zxz --build "$STAGE" "$DEB" >/dev/null
dpkg-deb --info "$DEB" | sed -n '/Package:/,$p'
(cd "$OUT" && sha256sum "$(basename "$DEB")" | tee SHA256SUMS-linux.txt)

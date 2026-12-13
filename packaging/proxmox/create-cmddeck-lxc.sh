#!/usr/bin/env bash
# CMDDeck közös katalógus – Proxmox LXC létrehozása vagy frissítése.
#
# A Proxmox gazdagépen, rootként futtatandó. Nem privilegizált Debian 13 konténert hoz létre,
# telepíti a CMDDeck .deb csomagot, saját aláírású HTTPS-tanúsítványt készít, és systemd
# szolgáltatásként elindítja a `cmddeck serve` szerver módot (csak a helyi hálózatra szánva).
#
# Használat:
#   ./create-cmddeck-lxc.sh --deb ./cmddeck_2.0.0.b6-1_amd64.deb --ctid 210 \
#       --ip 192.168.1.20/24 --gw 192.168.1.1 [--hostname cmddeck] [--storage local-lvm] \
#       [--bridge vmbr0] [--port 8443] [--memory 1024] [--disk 8] [--cores 2]
#   ./create-cmddeck-lxc.sh --update --ctid 210 --deb ./cmddeck_<új>.deb
#
# A szkript nem nyit meg semmit az internet felé; csomagot csak a Debian tükrökből és a
# Proxmox sablontárolóból tölt (pveam, apt). Fiókot nem hoz létre – azt a végén kiírt
# paranccsal te adod hozzá (a jelszót a szkript nem látja).
set -euo pipefail

CTID=""; DEB=""; HOSTNAME_CT="cmddeck"; STORAGE="local-lvm"; TEMPLATE_STORAGE="local"
BRIDGE="vmbr0"; IP=""; GW=""; PORT=8443; MEMORY=1024; DISK=8; CORES=2; UPDATE=0

die() { echo "HIBA: $*" >&2; exit 1; }
usage() { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --ctid) CTID="$2"; shift 2 ;;
    --deb) DEB="$2"; shift 2 ;;
    --hostname) HOSTNAME_CT="$2"; shift 2 ;;
    --storage) STORAGE="$2"; shift 2 ;;
    --template-storage) TEMPLATE_STORAGE="$2"; shift 2 ;;
    --bridge) BRIDGE="$2"; shift 2 ;;
    --ip) IP="$2"; shift 2 ;;
    --gw) GW="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --memory) MEMORY="$2"; shift 2 ;;
    --disk) DISK="$2"; shift 2 ;;
    --cores) CORES="$2"; shift 2 ;;
    --update) UPDATE=1; shift ;;
    -h|--help) usage 0 ;;
    *) echo "Ismeretlen kapcsoló: $1" >&2; usage 2 ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "rootként futtasd a Proxmox gazdagépen."
command -v pct >/dev/null || die "a pct nem található – ez nem Proxmox VE gazdagép?"
[[ "$CTID" =~ ^[0-9]+$ ]] || die "adj meg érvényes --ctid értéket (pl. 210)."
[ -f "$DEB" ] || die "a .deb csomag nem található: ${DEB:-(nincs megadva)}"
[[ "$PORT" =~ ^[0-9]+$ ]] && [ "$PORT" -ge 1024 ] && [ "$PORT" -le 65535 ] || die "a port 1024–65535 közötti legyen."

# Fiókkezelő segédparancs a konténerben: a szolgáltatásfiók nevében, a szerver adatbázisán fut.
# A /usr/bin-be kerül, mert a `pct enter` PATH-jában a /usr/local/sbin nem mindig szerepel.
install_helper() {
  pct exec "$1" -- bash -c 'set -e
    rm -f /usr/local/sbin/cmddeck-user
    cat > /usr/bin/cmddeck-user <<"HELPER"
#!/bin/sh
# Példa: cmddeck-user add anna --role editor | list | passwd anna | role anna reader | disable anna
exec runuser -u cmddeck -- env CMDDECK_DATA_DIR=/var/lib/cmddeck /usr/bin/cmddeck user "$@"
HELPER
    chmod 0755 /usr/bin/cmddeck-user'
}

# ------------------------------------------------------------------ frissítés
if [ "$UPDATE" -eq 1 ]; then
  pct status "$CTID" >/dev/null 2>&1 || die "a(z) $CTID konténer nem létezik."
  echo "== CMDDeck frissítése a(z) $CTID konténerben"
  pct push "$CTID" "$DEB" /root/cmddeck.deb
  pct exec "$CTID" -- bash -c 'set -e; export DEBIAN_FRONTEND=noninteractive
    apt-get install -y /root/cmddeck.deb; rm -f /root/cmddeck.deb
    systemctl restart cmddeck; sleep 2; systemctl is-active cmddeck; cmddeck version'
  install_helper "$CTID"
  echo "Kész. (A frissítés után mindenkinek újra be kell jelentkeznie.)"
  exit 0
fi

# ------------------------------------------------------------------ létrehozás
pct status "$CTID" >/dev/null 2>&1 && die "a(z) $CTID azonosító már foglalt."
[ -n "$IP" ] || die "adj meg statikus címet (--ip 192.168.1.20/24 --gw 192.168.1.1): a tanúsítvány erre a címre szól."
[[ "$IP" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}$ ]] || die "az --ip formátuma: 192.168.1.20/24"
[ -n "$GW" ] || die "add meg az átjárót (--gw)."
ADDR="${IP%/*}"

echo "== Debian 13 sablon keresése"
pveam update >/dev/null
TEMPLATE="$(pveam available --section system | awk '{print $2}' | grep -E '^debian-13-standard_.*_amd64\.tar\.(zst|gz|xz)$' | sort -V | tail -n1)"
[ -n "$TEMPLATE" ] || die "nem található debian-13-standard sablon (pveam available)."
if ! pveam list "$TEMPLATE_STORAGE" | grep -q "$TEMPLATE"; then
  pveam download "$TEMPLATE_STORAGE" "$TEMPLATE"
fi

echo "== Konténer létrehozása: $CTID ($HOSTNAME_CT, $IP)"
pct create "$CTID" "$TEMPLATE_STORAGE:vztmpl/$TEMPLATE" \
  --hostname "$HOSTNAME_CT" --unprivileged 1 --features nesting=1 \
  --cores "$CORES" --memory "$MEMORY" --swap 512 \
  --rootfs "$STORAGE:$DISK" \
  --net0 "name=eth0,bridge=$BRIDGE,ip=$IP,gw=$GW,firewall=1" \
  --onboot 1 --description "CMDDeck közös katalógus (https://$ADDR:$PORT)"
pct start "$CTID"

echo "== Várakozás a hálózatra"
for _ in $(seq 1 30); do
  pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null 2>&1 && break
  sleep 2
done

pct push "$CTID" "$DEB" /root/cmddeck.deb

echo "== Telepítés a konténerben"
pct exec "$CTID" -- env CT_HOST="$HOSTNAME_CT" CT_ADDR="$ADDR" CT_PORT="$PORT" bash -s <<'INNER'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get -y -q upgrade
apt-get install -y -q openssl /root/cmddeck.deb
rm -f /root/cmddeck.deb

# Szolgáltatásfiók: bejelentkezni nem tud, csak a szerver fut a nevében.
id cmddeck >/dev/null 2>&1 || useradd --system --home-dir /var/lib/cmddeck --shell /usr/sbin/nologin cmddeck
install -d -o cmddeck -g cmddeck -m 0750 /var/lib/cmddeck
install -d -o root -g cmddeck -m 0750 /etc/cmddeck /etc/cmddeck/tls

# Saját aláírású tanúsítvány (10 év), a címre és a gépnévre szól.
openssl req -x509 -newkey rsa:3072 -sha256 -days 3650 -nodes \
  -keyout /etc/cmddeck/tls/key.pem -out /etc/cmddeck/tls/cert.pem \
  -subj "/CN=$CT_HOST" \
  -addext "subjectAltName=IP:$CT_ADDR,DNS:$CT_HOST,DNS:$CT_HOST.lan" 2>/dev/null
chown root:cmddeck /etc/cmddeck/tls/key.pem /etc/cmddeck/tls/cert.pem
chmod 0640 /etc/cmddeck/tls/key.pem
chmod 0644 /etc/cmddeck/tls/cert.pem

cat > /etc/cmddeck/server.json <<JSON
{
  "hostnames": ["$CT_ADDR", "$CT_HOST", "$CT_HOST.lan"],
  "bind": "0.0.0.0",
  "port": $CT_PORT,
  "cert": "/etc/cmddeck/tls/cert.pem",
  "key": "/etc/cmddeck/tls/key.pem"
}
JSON
chown root:cmddeck /etc/cmddeck/server.json
chmod 0640 /etc/cmddeck/server.json

cat > /etc/systemd/system/cmddeck.service <<'UNIT'
[Unit]
Description=CMDDeck közös parancskatalógus (szerver mód)
After=network-online.target
Wants=network-online.target

[Service]
User=cmddeck
Group=cmddeck
Environment=CMDDECK_DATA_DIR=/var/lib/cmddeck
ExecStart=/usr/bin/cmddeck serve --config /etc/cmddeck/server.json
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=full
ReadWritePaths=/var/lib/cmddeck
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now cmddeck
sleep 3
systemctl is-active cmddeck
INNER
install_helper "$CTID"

FP="$(pct exec "$CTID" -- openssl x509 -in /etc/cmddeck/tls/cert.pem -noout -fingerprint -sha256 | cut -d= -f2)"
cat <<DONE

Kész. CMDDeck: https://$ADDR:$PORT   (vagy https://$HOSTNAME_CT:$PORT, ha a név feloldható)

A tanúsítvány saját aláírású. Az első megnyitáskor a böngésző figyelmeztet; ellenőrizd,
hogy az ujjlenyomat egyezik, és csak ezután fogadd el:
  SHA-256: $FP

Első fiók (szerkesztő) létrehozása – a konzolon a jelszót kétszer kéri:
  pct enter $CTID
  cmddeck-user add anna --role editor       # az "anna" helyére a saját neved
  cmddeck-user add bela --role reader       # olvasó fiók
  exit
Fiókok listája: pct exec $CTID -- cmddeck-user list
Napló:          pct exec $CTID -- journalctl -u cmddeck -n 50
DONE

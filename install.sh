#!/usr/bin/env bash
# LinPrint – Installer (Raspberry Pi OS, Debian, Ubuntu)            by adrithekid
#
#   sudo ./install.sh               geführte Installation
#   sudo ./install.sh --yes         ohne Fragen (zufälliges Admin-Passwort wird angezeigt)
#   sudo ./install.sh --with-cups   zusätzlich CUPS für Büro-/Dokumentdrucker
set -euo pipefail

VERSION="1.2.0"
TARGET="/opt/linprint"
YES=0; CUPS=ask
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    -y|--yes)    YES=1 ;;
    --with-cups) CUPS=yes ;;
    --no-cups)   CUPS=no ;;
    --dir)       TARGET="$2"; shift ;;
    -h|--help)   sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unbekannte Option: $1" >&2; exit 1 ;;
  esac; shift
done

if [[ -t 1 ]]; then O=$'\e[38;5;208m'; B=$'\e[1m'; D=$'\e[2m'; G=$'\e[32m'; R=$'\e[31m'; N=$'\e[0m'; else O= B= D= G= R= N=; fi
ok()   { echo "  ${G}✓${N} $*"; }
die()  { echo "  ${R}✗${N} $*" >&2; exit 1; }
step() { echo; echo "${B}$*${N}"; }

clear 2>/dev/null || true
cat <<EOF
${O} _    _      ___     _     _
| |  (_)_ _ | _ \\_ _(_)_ _| |_
| |__| | ' \\|  _/ '_| | ' \\  _|
|____|_|_||_|_| |_| |_|_||_\\__|${N}
${D}  Zebra- & CUPS-Druckdienst · v${VERSION} · by adrithekid${N}

EOF

[[ $EUID -eq 0 ]] || die "Bitte mit sudo starten:  sudo ./install.sh"
[[ -f "$SRC/linprint.py" ]] || die "linprint.py nicht gefunden – bitte im LinPrint-Ordner ausführen."

if [[ -f /etc/systemd/system/linprint.service && -f "$TARGET/linprint.py" ]]; then
  echo "  LinPrint ist bereits installiert → Update wird durchgeführt."
  exec "$SRC/update.sh" "$TARGET"
fi

MODEL=$(tr -d '\0' </proc/device-tree/model 2>/dev/null || true)
. /etc/os-release 2>/dev/null || true
echo "  System:  ${PRETTY_NAME:-Linux}${MODEL:+ · $MODEL}"
echo "  Ziel:    $TARGET"

# ---------------------------------------------------------------- Pakete
step "Pakete installieren"
command -v apt-get >/dev/null || die "Dieser Installer unterstützt Debian-basierte Systeme (Raspberry Pi OS, Debian, Ubuntu)."
if [[ $CUPS == ask ]]; then
  if [[ $YES -eq 1 ]]; then CUPS=no; else
    read -rp "  Auch Büro-/Dokumentdrucker über CUPS verwalten? (j/N) " a
    [[ "$a" =~ ^[jJyY] ]] && CUPS=yes || CUPS=no
  fi
fi
PKGS=(python3 openssl poppler-utils librsvg2-bin avahi-daemon avahi-utils)
[[ $CUPS == yes ]] && PKGS+=(cups cups-client)
echo "  ${D}${PKGS[*]}${N}"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null || die "apt-get update fehlgeschlagen – Internetverbindung prüfen."
apt-get install -y -qq "${PKGS[@]}" >/dev/null || die "Paketinstallation fehlgeschlagen."
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)' || die "Python 3.8 oder neuer erforderlich."
systemctl enable --now avahi-daemon >/dev/null 2>&1 || true
[[ $CUPS == yes ]] && systemctl enable --now cups >/dev/null 2>&1 || true
ok "Pakete installiert"

# ---------------------------------------------------------------- Dateien
step "Dateien kopieren"
install -d -m 750 "$TARGET" "$TARGET/config" "$TARGET/config/https" "$TARGET/config/i18n" "$TARGET/logs"
install -m 755 "$SRC/linprint.py" "$TARGET/linprint.py"
[[ -f "$SRC/README.md" ]] && install -m 644 "$SRC/README.md" "$TARGET/README.md"
cp -n "$SRC/config/i18n/"*.json "$TARGET/config/i18n/" 2>/dev/null || true
[[ -f "$TARGET/config/printer.conf" ]] || echo "[]" > "$TARGET/config/printer.conf"
cat > /usr/local/bin/linprint <<EOF
#!/bin/sh
LINPRINT_ROOT="$TARGET" exec python3 "$TARGET/linprint.py" "\$@"
EOF
chmod 755 /usr/local/bin/linprint
ok "Installiert nach $TARGET – Befehl: linprint"

# ---------------------------------------------------------------- Einrichtung
ARGS=(setup --no-banner); [[ $YES -eq 1 ]] && ARGS+=(--yes)
LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" "${ARGS[@]}"

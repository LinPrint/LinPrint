#!/usr/bin/env bash
# linprint – Installer für Linux (Debian/Ubuntu, RHEL/Fedora, Arch)
# Aufruf:  sudo ./install.sh [ZIELVERZEICHNIS]     (Standard: /opt/linprint)
set -euo pipefail

TARGET="${1:-/opt/linprint}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Bitte als root ausführen: sudo $0" >&2; exit 1
fi

if [[ -f /etc/systemd/system/linprint.service ]]; then
  echo "linprint ist bereits installiert. Zuerst deinstallieren (sudo ./uninstall.sh) oder updaten (sudo ./update.sh)." >&2
  exit 1
fi

command -v python3 >/dev/null || { echo "python3 fehlt." >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)' \
  || { echo "Python 3.8 oder neuer erforderlich." >&2; exit 1; }

# Optionale Abhängigkeiten
missing=()
command -v lp >/dev/null           || missing+=("cups-client")
command -v rsvg-convert >/dev/null || missing+=("librsvg2-bin")
command -v openssl >/dev/null      || missing+=("openssl")
if ((${#missing[@]})); then
  echo "Fehlende Pakete: ${missing[*]}"
  read -rp "Jetzt installieren? (J/n) " a
  if [[ ! "$a" =~ ^[nN] ]]; then
    if command -v apt-get >/dev/null; then
      apt-get update && apt-get install -y cups cups-client librsvg2-bin openssl
    elif command -v dnf >/dev/null; then
      dnf install -y cups cups-client librsvg2-tools openssl
    elif command -v pacman >/dev/null; then
      pacman -S --noconfirm cups librsvg openssl
    else
      echo "Unbekannter Paketmanager – bitte manuell installieren." >&2
    fi
  fi
fi

echo "Installiere nach $TARGET ..."
install -d "$TARGET" "$TARGET/config/https" "$TARGET/config/i18n" "$TARGET/logs"
install -m 755 "$SRC/linprint.py" "$TARGET/linprint.py"
cp -n "$SRC/config/i18n/"*.json "$TARGET/config/i18n/" 2>/dev/null || true
[[ -f "$TARGET/linprint.ini" ]]          || cp "$SRC/linprint.ini.example" "$TARGET/linprint.ini"
[[ -f "$TARGET/config/printer.conf" ]]   || echo "[]" > "$TARGET/config/printer.conf"
sed -i "s#^rootdir = .*#rootdir = $TARGET#" "$TARGET/linprint.ini"

cat > /usr/local/bin/linprint <<EOF
#!/bin/sh
LINPRINT_ROOT="$TARGET" exec python3 "$TARGET/linprint.py" "\$@"
EOF
chmod 755 /usr/local/bin/linprint

echo
echo "Dateien installiert. Starte die Einrichtung ..."
LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" setup

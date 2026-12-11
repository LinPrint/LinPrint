#!/usr/bin/env bash
# LinPrint – Update (Konfiguration, Drucker, Konto und Zertifikat bleiben erhalten)   by adrithekid
set -euo pipefail
TARGET="${1:-/opt/linprint}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -t 1 ]]; then O=$'\e[38;5;37m'; D=$'\e[2m'; N=$'\e[0m'; else O= D= N=; fi
echo "${O}LinPrint Update${N} ${D}· by adrithekid${N}"
[[ $EUID -eq 0 ]] || { echo "Bitte mit sudo starten: sudo $0" >&2; exit 1; }
[[ -f "$TARGET/linprint.py" ]] || { echo "Keine Installation in $TARGET gefunden – zuerst sudo bash install.sh" >&2; exit 1; }

OLD=$(python3 "$TARGET/linprint.py" version 2>/dev/null || echo "?")
NEW=$(python3 "$SRC/linprint.py" version)
echo "  $OLD  →  $NEW"
systemctl stop linprint 2>/dev/null || true
cp "$TARGET/linprint.py" "$TARGET/linprint.py.bak"
install -m 755 "$SRC/linprint.py" "$TARGET/linprint.py"
[[ -f "$SRC/README.md" ]] && install -m 644 "$SRC/README.md" "$TARGET/README.md"
cp -f "$SRC/config/i18n/"*.json "$TARGET/config/i18n/" 2>/dev/null || true
cat > /usr/local/bin/linprint <<EOF
#!/bin/sh
# Installation ist nur für root lesbar (Passwort-Hash, Schlüssel) → ohne Rechte automatisch per sudo
if [ "\$(id -u)" != 0 ] && [ ! -r "$TARGET/linprint.py" ]; then exec sudo "\$0" "\$@"; fi
LINPRINT_ROOT="$TARGET" exec python3 "$TARGET/linprint.py" "\$@"
EOF
chmod 755 /usr/local/bin/linprint
# Ältere Installationen: Update-Quelle eintragen, falls noch keine gesetzt ist
if [[ -z "$(LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" -q config get update.repo 2>/dev/null)" ]]; then
  LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" -q config set update.repo LinPrint/LinPrint >/dev/null && \
    echo "  Updates kommen jetzt aus github.com/LinPrint/LinPrint (ausschalten: sudo linprint config set update.repo '')"
fi
LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" service install
echo
LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" doctor || true
echo "  Zurück zur alten Version:  sudo cp $TARGET/linprint.py.bak $TARGET/linprint.py && sudo systemctl restart linprint"

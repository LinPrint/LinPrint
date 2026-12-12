#!/usr/bin/env bash
# LinPrint – Update (Konfiguration, Drucker, Konto und Zertifikat bleiben erhalten)   by Adrian Meier
set -euo pipefail
TARGET="${1:-/opt/linprint}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -t 1 ]]; then O=$'\e[38;5;37m'; D=$'\e[2m'; N=$'\e[0m'; else O= D= N=; fi
echo "${O}LinPrint Update${N} ${D}· by Adrian Meier${N}"
[[ $EUID -eq 0 ]] || { echo "Bitte mit sudo starten: sudo $0" >&2; exit 1; }
[[ -f "$TARGET/linprint.py" ]] || { echo "Keine Installation in $TARGET gefunden – zuerst sudo bash install.sh" >&2; exit 1; }

OLD=$(python3 "$TARGET/linprint.py" version 2>/dev/null || echo "?")
NEW=$(python3 "$SRC/linprint.py" version)
echo "  $OLD  →  $NEW"

# Ab 2.0: Update als Debian-Paket (apt löst Abhängigkeiten, postinst startet den Dienst neu)
if [[ "$TARGET" == /opt/linprint && -f "$SRC/packaging/build-deb.sh" ]] && command -v dpkg-deb >/dev/null && command -v apt-get >/dev/null; then
  VER=$(grep -m1 '^VERSION = ' "$SRC/linprint.py" | cut -d'"' -f2)
  DEB=$(ls -1 "$SRC"/linprint_"${VER}"_all.deb 2>/dev/null | head -1 || true)
  if [[ -z "$DEB" ]]; then
    TMP=$(mktemp -d); DEB=$(bash "$SRC/packaging/build-deb.sh" "$TMP" | tail -1); chmod 755 "$TMP"; chmod 644 "$DEB"
  fi
  [[ -f "$TARGET/linprint.py" ]] && cp "$TARGET/linprint.py" "$TARGET/linprint.py.bak"
  DEBIAN_FRONTEND=noninteractive apt-get install -y --allow-downgrades -o DPkg::Lock::Timeout=300 "$DEB"
  echo
  linprint doctor || true
  echo "  Zurück zur alten Version:  sudo linprint rollback"
  exit 0
fi
# Sicherung vor dem Update (wie das Debian-Paket): Einstellungen + Programm, die letzten 3 bleiben
mkdir -p "$TARGET/backups"
BK="$TARGET/backups/vor-update-${OLD##* }-nach-${NEW##* }-$(date +%Y%m%d-%H%M%S).tar.gz"
LIST=""; for f in linprint.ini stats.json audit.db config linprint.py; do [[ -e "$TARGET/$f" ]] && LIST="$LIST $f"; done
tar -C "$TARGET" --exclude=config/i18n -czf "$BK" $LIST || { echo "Sicherung fehlgeschlagen – Update abgebrochen, nichts verändert." >&2; rm -f "$BK"; exit 1; }
chmod 600 "$BK"; ls -1t "$TARGET"/backups/vor-update-*.tar.gz 2>/dev/null | tail -n +4 | xargs -r rm -f
echo "  ${D}gesichert: $BK${N}"
systemctl stop linprint 2>/dev/null || true
cp "$TARGET/linprint.py" "$TARGET/linprint.py.bak"
install -m 755 "$SRC/linprint.py" "$TARGET/linprint.py"
[[ -f "$SRC/README.md" ]] && install -m 644 "$SRC/README.md" "$TARGET/README.md"
install -d "$TARGET/docs"; for f in "$SRC"/docs/LinPrint_*_2*.pdf; do [[ -f "$f" ]] && install -m 644 "$f" "$TARGET/docs/"; done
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

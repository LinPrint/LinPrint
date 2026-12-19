#!/usr/bin/env bash
# LinPrint – Debian-Paket bauen (Raspberry Pi OS, Debian, Ubuntu)            by Adrian Meier
#
#   bash packaging/build-deb.sh [ZIELORDNER]      → linprint_VERSION_all.deb (+ .sha256)
#
# Läuft ohne root (dpkg-deb --root-owner-group). Gebraucht wird nur dpkg-deb (Paket dpkg).
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$SRC/dist}"
VERSION="$(grep -m1 '^VERSION = ' "$SRC/linprint.py" | cut -d'"' -f2)"
[[ -n "$VERSION" ]] || { echo "VERSION in linprint.py nicht gefunden" >&2; exit 1; }
command -v dpkg-deb >/dev/null || { echo "dpkg-deb fehlt (sudo apt install dpkg)" >&2; exit 1; }

STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT
R="$STAGE/linprint_${VERSION}_all"
install -d "$R/DEBIAN" "$R/opt/linprint/config/i18n" "$R/usr/bin" "$R/usr/share/doc/linprint"

chmod 750 "$R/opt/linprint"
install -m 755 "$SRC/linprint.py" "$R/opt/linprint/linprint.py"
install -m 644 "$SRC/README.md" "$R/opt/linprint/README.md"
install -d "$R/opt/linprint/docs"
for f in "$SRC"/docs/LinPrint_*_2*.pdf "$SRC"/docs/DATENSCHUTZ.md "$SRC"/docs/RECHTLICHES.md; do [[ -f "$f" ]] && install -m 644 "$f" "$R/opt/linprint/docs/"; done
install -m 644 "$SRC"/config/i18n/*.json "$R/opt/linprint/config/i18n/"
install -m 755 "$SRC/packaging/linprint.sh" "$R/usr/bin/linprint"
for f in preinst postinst prerm postrm; do install -m 755 "$SRC/packaging/debian/$f" "$R/DEBIAN/$f"; done
sed -i "s/@VERSION@/$VERSION/" "$R/DEBIAN/preinst"

cat > "$R/usr/share/doc/linprint/copyright" <<TXT
LinPrint – Etiketten-Druckdienst für Zebra & CUPS
Copyright (c) Adrian Meier
Quelle: https://github.com/LinPrint/LinPrint
TXT
NOTES="$SRC/docs/RELEASE_NOTES_${VERSION}.md"
{ echo "linprint ($VERSION) stable; urgency=medium"; echo
  if [[ -f "$NOTES" ]]; then sed 's/^/  /' "$NOTES"; else echo "  * LinPrint $VERSION"; fi
  echo; echo " -- Adrian Meier <linprint@users.noreply.github.com>  $(date -R)"
} | gzip -9n > "$R/usr/share/doc/linprint/changelog.gz"

SIZE=$(du -sk --exclude=DEBIAN "$R" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" "$SRC/packaging/debian/control" > "$R/DEBIAN/control"

mkdir -p "$OUT"
DEB="$OUT/linprint_${VERSION}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "$R" "$DEB" >/dev/null
( cd "$OUT" && sha256sum "$(basename "$DEB")" > "$(basename "$DEB").sha256" )
echo "$DEB"

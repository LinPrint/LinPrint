#!/usr/bin/env bash
# linprint – Update (Konfiguration bleibt erhalten)
set -euo pipefail
TARGET="${1:-/opt/linprint}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[[ $EUID -eq 0 ]] || { echo "Bitte als root ausführen: sudo $0" >&2; exit 1; }
systemctl stop linprint
install -m 755 "$SRC/linprint.py" "$TARGET/linprint.py"
cp -n "$SRC/config/i18n/"*.json "$TARGET/config/i18n/" 2>/dev/null || true
id linprint >/dev/null 2>&1 && chown -R linprint:linprint "$TARGET"
systemctl start linprint
systemctl --no-pager --lines=5 status linprint

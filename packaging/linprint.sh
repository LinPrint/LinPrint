#!/bin/sh
# LinPrint-Befehl (Debian-Paket). Installation ist nur für root lesbar (Passwort-Hash, Schlüssel)
# → ohne Rechte automatisch per sudo.
if [ "$(id -u)" != 0 ] && [ ! -r /opt/linprint/linprint.py ]; then exec sudo "$0" "$@"; fi
LINPRINT_ROOT=/opt/linprint exec python3 /opt/linprint/linprint.py "$@"

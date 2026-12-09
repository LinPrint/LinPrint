#!/usr/bin/env bash
# linprint – Deinstallation
set -euo pipefail
TARGET="${1:-/opt/linprint}"
[[ $EUID -eq 0 ]] || { echo "Bitte als root ausführen: sudo $0" >&2; exit 1; }

echo "Wichtig: Stellen Sie sicher, dass kein Druckjob aktiv ist."
read -rp "linprint wirklich deinstallieren? (j/N) " a
[[ "$a" =~ ^[jJyY] ]] || exit 0

systemctl disable --now linprint 2>/dev/null || true
rm -f /etc/systemd/system/linprint.service /usr/local/bin/linprint
systemctl daemon-reload || true
rm -f /usr/local/share/ca-certificates/linprint.crt /etc/pki/ca-trust/source/anchors/linprint.crt \
      /etc/ca-certificates/trust-source/anchors/linprint.crt
command -v update-ca-certificates >/dev/null && update-ca-certificates >/dev/null 2>&1 || true
command -v update-ca-trust >/dev/null && update-ca-trust extract >/dev/null 2>&1 || true

read -rp "Konfiguration und Logs in $TARGET ebenfalls löschen? (j/N) " b
if [[ "$b" =~ ^[jJyY] ]]; then rm -rf "$TARGET"; else rm -f "$TARGET/linprint.py"; fi
id linprint >/dev/null 2>&1 && userdel linprint || true
echo "linprint wurde entfernt. Firewall-Regeln ggf. manuell löschen (ufw status numbered)."

#!/usr/bin/env bash
# LinPrint – Deinstallation   by Adrian Meier
set -euo pipefail
TARGET=/opt/linprint
[[ "${1:-}" == /* ]] && { TARGET="$1"; shift; }
[[ $EUID -eq 0 ]] || { echo "Bitte als root ausführen: sudo $0" >&2; exit 1; }

# Ab 1.8: Deinstallation mit Warnung, Sicherung und Fortschrittsbalken über die LinPrint-Konsole
# (Optionen: --keep-data, --purge, --yes)
if [[ -f "$TARGET/linprint.py" ]] && grep -q '^def cmd_uninstall' "$TARGET/linprint.py"; then
  exec env LINPRINT_ROOT="$TARGET" python3 "$TARGET/linprint.py" -q uninstall "$@"
fi

echo "LinPrint Deinstallation · by Adrian Meier"
echo "Wichtig: Stellen Sie sicher, dass kein Druckjob aktiv ist."
read -rp "linprint wirklich deinstallieren? (j/N) " a
[[ "$a" =~ ^[jJyY] ]] || exit 0

systemctl disable --now linprint 2>/dev/null || true
rm -f /etc/systemd/system/linprint.service /usr/local/bin/linprint /etc/profile.d/linprint.sh
if [[ -f /etc/systemd/journald.conf.d/linprint-sd.conf ]]; then rm -f /etc/systemd/journald.conf.d/linprint-sd.conf; systemctl restart systemd-journald 2>/dev/null || true; fi
systemctl daemon-reload 2>/dev/null || true

rm -f /usr/local/share/ca-certificates/linprint.crt /etc/pki/ca-trust/source/anchors/linprint.crt \
      /etc/ca-certificates/trust-source/anchors/linprint.crt
command -v update-ca-certificates >/dev/null && update-ca-certificates >/dev/null 2>&1 || true
command -v update-ca-trust >/dev/null && update-ca-trust extract >/dev/null 2>&1 || true

if command -v ufw >/dev/null; then
  for p in 33598 33599 33600 33601; do ufw delete allow "$p/tcp" >/dev/null 2>&1 || true; done
elif command -v firewall-cmd >/dev/null; then
  for p in 33598 33599 33600 33601; do firewall-cmd --permanent --remove-port="$p/tcp" >/dev/null 2>&1 || true; done
  firewall-cmd --reload >/dev/null 2>&1 || true
fi

read -rp "Konfiguration, Zertifikat und Logs in $TARGET ebenfalls löschen? (j/N) " b
if [[ "$b" =~ ^[jJyY] ]]; then rm -rf "$TARGET"; else rm -f "$TARGET/linprint.py" "$TARGET/linprint.py.bak"; fi
id linprint >/dev/null 2>&1 && userdel linprint 2>/dev/null || true
echo "LinPrint wurde entfernt. CUPS-Drucker bleiben bestehen (lpstat -p)."

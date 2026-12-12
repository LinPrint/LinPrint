#!/usr/bin/env bash
# LinPrint – fertiges Raspberry-Pi-Image bauen (Pi 4 und Pi 5, 64 Bit)            by Adrian Meier
#
#   sudo bash packaging/pi-image/build-image.sh RASPIOS-LITE.img.xz [linprint_X_all.deb] [ZIELORDNER]
#
# Grundlage: offizielles „Raspberry Pi OS Lite (64-bit)“ (Bookworm oder neuer) von raspberrypi.com.
# Das Image enthält danach:
#   · das LinPrint-Paket – wird beim ersten Start installiert (Internet nötig für die Abhängigkeiten)
#   · den Boot-Helfer (root): linprint-netz.txt, linprint-web-an, Admin-Konto, RMM-Skripte
#   · auf der Boot-Partition den Ordner linprint-firstboot/ mit Anleitung und Vorlagen
# Keine Passwörter, keine Schlüssel, kein SSH: Benutzer/SSH/WLAN bei Bedarf mit dem Raspberry Pi Imager
# („Einstellungen bearbeiten“) setzen. Läuft auf Linux (x86 oder ARM) als root, ohne Chroot/QEMU.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[[ $EUID -eq 0 ]] || { echo "Bitte mit sudo ausführen." >&2; exit 1; }
BASE="${1:-}"; DEB="${2:-}"; OUT="${3:-$SRC/dist}"
[[ -f "$BASE" ]] || { echo "Aufruf: sudo bash $0 RASPIOS-LITE-arm64.img.xz [linprint.deb] [ZIELORDNER]" >&2; exit 1; }
for t in xz losetup mount python3 sha256sum; do command -v "$t" >/dev/null || { echo "$t fehlt" >&2; exit 1; }; done
VERSION="$(grep -m1 '^VERSION = ' "$SRC/linprint.py" | cut -d'"' -f2)"
if [[ -z "$DEB" ]]; then DEB="$(bash "$SRC/packaging/build-deb.sh" "$OUT")"; fi
[[ -f "$DEB" ]] || { echo "Paket nicht gefunden: $DEB" >&2; exit 1; }
mkdir -p "$OUT"
IMG="$OUT/linprint-${VERSION}-raspios-arm64.img"
echo "→ Entpacke $(basename "$BASE")"
case "$BASE" in *.xz) xz -dc "$BASE" > "$IMG" ;; *) cp "$BASE" "$IMG" ;; esac

LOOP="$(losetup -fP --show "$IMG")"
MNT="$(mktemp -d)"
cleanup() { sync; umount "$MNT/boot" 2>/dev/null || true; umount "$MNT/root" 2>/dev/null || true
            losetup -d "$LOOP" 2>/dev/null || true; rm -rf "$MNT"; }
trap cleanup EXIT
mkdir -p "$MNT/boot" "$MNT/root"
mount "${LOOP}p2" "$MNT/root"
mount "${LOOP}p1" "$MNT/boot"
grep -q 'bookworm\|trixie' "$MNT/root/etc/os-release" || echo "! Achtung: kein Bookworm/Trixie – IP-Einrichtung braucht NetworkManager"
[[ -f "$MNT/boot/config.txt" ]] || { echo "Keine Raspberry-Pi-Boot-Partition gefunden" >&2; exit 1; }

echo "→ LinPrint-Paket für den ersten Start"
install -d -m 755 "$MNT/root/opt/linprint-install"
install -m 644 "$DEB" "$MNT/root/opt/linprint-install/"
echo "→ Boot-Helfer und Einheiten"
python3 "$SRC/linprint.py" --root "$MNT/root/opt/linprint-install" pkg image-files "$MNT/root"
echo "→ Ordner linprint-firstboot/ auf der Boot-Partition"
python3 "$SRC/linprint.py" --root "$MNT/root/opt/linprint-install" pkg firstboot-files "$MNT/boot" >/dev/null
rm -f "$MNT/root/opt/linprint-install/linprint.ini" "$MNT/root/opt/linprint-install/"*.log 2>/dev/null || true
rm -rf "$MNT/root/opt/linprint-install/config" "$MNT/root/opt/linprint-install/logs" 2>/dev/null || true
sync
cleanup; trap - EXIT
echo "→ Komprimiere"
xz -T0 -6 -f "$IMG"
( cd "$OUT" && sha256sum "$(basename "$IMG").xz" > "$(basename "$IMG").xz.sha256" )
echo "Fertig: $IMG.xz"
echo "Mit dem Raspberry Pi Imager schreiben („Eigenes Image“), optional Benutzer/SSH/WLAN setzen."

# LinPrint 2.0.0 – Linux

Erste Version als Debian-Paket. Die Windows-Version folgt als 2.0.1.

## Neu
- **Debian-Paket** `linprint_2.0.0_all.deb` (Raspberry Pi OS, Debian 11+, Ubuntu 22.04+): Programm in `/opt/linprint`, Befehl `/usr/bin/linprint`, systemd-Dienst. Installation ohne Fragen mit `sudo apt install -y ./linprint_2.0.0_all.deb`; die Zugangsdaten stehen danach in `/root/linprint-zugang.txt`. `apt remove linprint` lässt die Einstellungen stehen, `apt purge linprint` löscht alles. `install.sh` und `update.sh` installieren intern dieses Paket; bestehende Installationen werden mit Konto, Druckern, Zertifikat und Einstellungen übernommen.
- **Weboberfläche abschaltbar (Headless):** `sudo linprint web off` schliesst die Ports 33600/33601, es gibt keinen Admin-Login im Netz mehr. Druck-API, Warteschlange, Arbeitsplätze, Statistik und alle Shell-Befehle laufen weiter. Mit `web off --keep-status` bleibt nur die Statusseite für das Tablet am Empfang; `web on` schaltet wieder ein. Installer: Frage im erweiterten Modus sowie `--no-web` / `--with-web`; beim Paket `LINPRINT_WEB=off`.
- **Praxis-Stammdaten:** neue Rubrik „Praxis“ in der Weboberfläche und `linprint praxis` in der Shell – Name, Adresse, Telefon, E-Mail, Ansprechperson, Kunden-/Vertragsnummer, GLPI-Entität/Standort sowie Ärztinnen und Ärzte mit Fachrichtung, ZSR, GLN und Einsender-Nummer. Grundlage für die Support-Tickets in 2.1; in der Sicherung enthalten.
- **NinjaOne:** `linprint status --check` gibt eine Zeile und den Exit-Code 0 (OK), 1 (Störung) oder 2 (Dienst aus) zurück. `linprint update --yes` installiert bei einer Paket-Installation das .deb aus dem Release. Alle Befehle laufen ohne Rückfragen und ohne Terminal.
- **Shell:** `linprint logo set|remove` (Praxis-Logo) und `linprint preview DATEI` (Etikett-Vorschau als PNG).
- **Neue Optik:** Kopfzeile nur noch mit „Ansicht“ und Benutzer-Menü (Konto & Passwort, Sprache, Darstellung, Abmelden); in der Druckerzeile sind „Verwalten“ und „Testetikett“ sichtbar, der Rest liegt im Menü „⋯“; eigene Symbole statt Emoji, hell und dunkel; Störungen erscheinen im Browser-Tab (roter/oranger Punkt, „⚠ 1 Störung“ im Titel).
- **Datenschutz-Dokument** [docs/DATENSCHUTZ.md](DATENSCHUTZ.md) für die Schweiz (DSG) und die EU (DSGVO): welche Daten wo liegen, wie lange, und was das Gerät verlässt.
- Release enthält zusätzlich `linprint_2.0.0_all.deb` und `linprint_2.0.0_all.deb.sha256`.

## Hinweise zum Update
- Von 1.9.x: wie gewohnt über die Weboberfläche oder `sudo linprint update` (ersetzt `linprint.py`), oder auf das Paket umsteigen mit `sudo apt install ./linprint_2.0.0_all.deb` bzw. `git pull && sudo bash update.sh`.
- Zurück: `sudo linprint rollback` bzw. `sudo linprint update --version 1.9.1 --yes`.

# LinPrint 2.0.2 – Testplan (Abnahme vor dem Release)

Nach 2.0.2 gilt ein Funktionsstopp – 2.0.3 enthält nur noch optische Anpassungen und Fehlerbehebungen (Funde aus diesem Testplan). Diese Liste wird auf **Pi 4 und Pi 5** abgearbeitet; erst wenn alles ✓ ist,
wird `release/2.0.2` nach `main` übernommen und `v2.0.2` getaggt.

Automatisch (bei jedem Commit): `python3 -m unittest tests.test_linprint` – u.a. Migration, Update-Sicherheit,
Wächter/Rollback, CA mit Name Constraints, Boot-Helfer, Shell-Gegenstück jeder Web-Änderung, einheitliches Design.

## 1. Installation und Update
- [ ] Neuinstallation aus dem Image (Pi 4) – Admin aus `linprint-admin.txt`, Datei danach gelöscht – **unter 15 Min.**
- [ ] Neuinstallation aus dem Image (Pi 5) – ohne Admin-Datei: `ZUGANG-bitte-loeschen.txt`, nach Passwortänderung + Neustart gelöscht
- [ ] Neuinstallation per `.deb` (Raspberry Pi OS Bookworm) und per `install.sh`
- [ ] Update von **1.9.x**, **2.0.0**, **2.0.1** (je Weboberfläche, `linprint update`, `apt install ./….deb`)
- [ ] Nach Update: Farbe/Statusseiten-Aktionen/CUPS/`/health` wie vorher, „Nachdrucken“ aus + Hinweis in der Glocke
- [ ] Sicherung in `/opt/linprint/backups` (max. 3), Verlauf „von → nach“ (`linprint update --history`)
- [ ] Rollback: absichtlich defekte Version → automatisch zurück, Glocke meldet es
- [ ] `linprint rollback`, `downgrade`, Kanal test/stabil
- [ ] Ohne Terminal und ohne `--yes` bricht `update` ab; mit `--yes` (RMM) läuft es

## 2. Drucken
- [ ] Zebra Netzwerk und USB: PDF, SVG, ZPL aus dem Befundportal (Chrome, Edge, Firefox)
- [ ] Druckerausfall: Fehlergrund in „Letzte Drucke“; mit „Nachdrucken“ an: max. 5 Min.
- [ ] CUPS aus dem Browser installieren (Fortschritt, Seite schliessen, läuft weiter), HP und Brother als Vorschlag, `add-cups IP`
- [ ] Etiketten und Seiten getrennt gezählt
- [ ] Shell: Drucker per IP / Namensanfang

## 3. Arbeitsplätze und PCs
- [ ] PC erscheint mit MAC/Rechnername, Arbeitsplatz zuordnen, PC bekommt neue IP (DHCP) → druckt weiter auf den richtigen Drucker
- [ ] PC hinter einem Router: keine falsche MAC
- [ ] URL-ID `?pc=…`

## 4. Sicherheit
- [ ] Gehärteter Modus: HTTP zu, Web-Konsole 403, Statusseiten-Aktionen aus
- [ ] Eigene CA: umstellen, auf Windows (Benutzer ohne Admin, `certutil`, GPO) importieren, keine Warnung; fremde Domain wird abgelehnt
- [ ] Zertifikat-Spalte in der PC-Liste + Glocke beim ersten Vertrauen
- [ ] Chrome/Edge ≥ 142: Abfrage „Lokales Netzwerk“, Richtlinie aus der .reg-Datei wirkt
- [ ] Headless: Eingabe „headless“, Notausgang `linprint-web-an`
- [ ] Jede Änderung in der Weboberfläche mit Bestätigungsfenster, Eintrag im Audit-Log

## 5. Netzwerk
- [ ] `linprint-netz.txt` mit richtigen Werten → übernommen, Ergebnisdatei
- [ ] `linprint-netz.txt` mit falschem Gateway → nach 2 Min. zurück
- [ ] Weboberfläche: IP ändern, auf neuer Adresse bestätigen; nicht bestätigen → zurück nach 2 Min.

## 6. Überwachung und Support
- [ ] NinjaOne-Feld, Action1-Skript (`linprint rmm status`), Checkmk Local Check, Uptime Kuma (HTTP + Push)
- [ ] Support-Ticket per SMTP und per E-Mail-Programm
- [ ] Neustart LinPrint/Gerät aus Web und Shell (Eingabe `restart`/`reboot`)

## 7. Dauerbetrieb
- [ ] **Eine Woche** Dauerbetrieb auf Pi 4 und Pi 5: keine Abstürze (`journalctl -u linprint`), Speicher stabil, Uhrzeit ok
- [ ] Sprachen DE/FR/IT/EN, Grau/Hell/Dunkel, Handy-Ansicht

## Freigabe
Release `v2.0.2` (Tag/Release im Browser) mit `linprint.py`, `linprint_2.0.2_all.deb`, Prüfsummen und
`linprint-2.0.2-raspios-arm64.img.xz`; Text aus `docs/RELEASE_NOTES_2.0.2.md`. Ältere Releases als „Pre-release“ markieren.

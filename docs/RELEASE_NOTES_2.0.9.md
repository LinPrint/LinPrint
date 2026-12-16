# LinPrint 2.0.9 – Linux (Test)

Vorabversion zum Testen.

## Festes Etikettenformat
- Neu pro Zebra-Drucker: **Drucker → Verwalten → Etikettengrösse → „Festes Format (empfohlen)“** mit Breite, Höhe, Rand links und Rand oben in mm – dieselben Werte wie im Portal unter „Etiketten Voreinstellungen“ (z. B. **55 / 31 / 3 / 3**).
- Jeder SVG-Auftrag wird danach genau so gedruckt – auch wenn im Portal Breite, Höhe oder Versatz verstellt wurden (z. B. 60/21/6/3). Der Rand des Portals wird entfernt, Schrift und Barcode bleiben in Originalgrösse (100 %) und werden nur verkleinert, wenn der Inhalt selbst nicht aufs Etikett passt. Barcodes bleiben scharf.
- Die Vorschau unter „Aufträge“ zeigt das angepasste Etikett.
- **Neu hinzugefügte Zebra-Drucker haben das feste Format sofort** (Standard 55 / 31 / 3 / 3, änderbar mit `sudo linprint config set label.default_fix 55,31,3,3`) – es ist ab dem ersten Auftrag führend.
- Solange das Format nicht bestätigt bzw. bei bestehenden Druckern nicht gesetzt ist: Fenster **„Etikettenformat festlegen“** (vorausgefüllt 55 / 31 / 3 / 3, „Später“ möglich), Erinnerung in der Glocke und Warnung in `linprint status` / `linprint doctor`.
- Das **Testetikett** druckt im festgelegten Format mit Rahmen und Angabe der Grösse – zur Kontrolle.
- Shell: `sudo linprint printer label ZD411 --fit fixed --fix 55,31,3,3` · anzeigen: `linprint printer label ZD411`

## Weitere Änderungen
- Update-Hinweis (gelber Punkt) steht wieder beim Menüpunkt **Update** – Hinweise hängen jetzt an der Seite, nicht an der Position im Menü.
- Übersicht: Karte „Praxis“ führt zu den Praxis-Stammdaten und zeigt die Website.
- Web-Konsole: bei 2FA stehen Passwort und Code gleich nebeneinander.
- Praxis: neues Feld **Website** (`praxis.ch` wird zu `https://praxis.ch`) · Shell: `sudo linprint praxis set --website praxis.ch`
- Neuinstallation: Zugangsdaten im Rahmen, gut lesbares Passwort (z. B. `Xk7m-Rt4p-Hn2w-Qa9z`), gespeichert in `/root/linprint-zugang.txt` (nur root). Passwort wie gewohnt ändern: Weboberfläche → Konto oder `sudo linprint passwd admin` (löscht die Datei).
- Überwachung (RMM): Schalter (NinjaOne, Action1, Checkmk, Uptime Kuma), Status und Felder stehen in einer Karte.
- Standarddrucker: beide Auswahlfelder gleich breit, „Speichern“ auf gleicher Höhe, Hinweis darunter.

## Installation dieser Vorabversion

**Bestehende Installation** (Kanal „Test“):
```bash
sudo linprint update --channel test
sudo linprint update
sudo linprint repair
```
oder in der Weboberfläche: **Update → Kanal „Test“ → Jetzt aktualisieren**.

**Neuinstallation (Debian-Paket):**
```bash
wget https://github.com/LinPrint/LinPrint/releases/download/v2.0.9/linprint_2.0.9_all.deb
sudo apt install -y ./linprint_2.0.9_all.deb
```

**Neuinstallation (Installer mit Fragen):**
```bash
sudo apt update && sudo apt install -y git
git clone -b release/2.0.9 https://github.com/LinPrint/LinPrint.git
cd LinPrint && sudo bash install.sh
```

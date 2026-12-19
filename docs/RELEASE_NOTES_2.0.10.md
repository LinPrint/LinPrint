# LinPrint 2.0.10 – Linux (stabil)

Erste stabile Version von LinPrint. 2.0.10 ist die stabile Fassung von 2.0.9: alle Neuerungen der Vorabversionen 2.0.2 bis 2.0.9 und die Korrekturen aus den Tests.

## Neu bis zur stabilen Version
- **Rollenwechsel ohne Eingriff (Plug & Play):** Klappe auf, neue Rolle, Klappe zu – LinPrint erkennt das, setzt einen dadurch pausierten Zebra selbst fort und liest das Etikettenformat neu. Kein „Fortsetzen“ mehr nötig. Ein von Hand pausierter Drucker bleibt pausiert. Schalter unter **Funktionen** · Shell: `sudo linprint config set printers.auto_resume true|false`
- **Kleinere Etiketten automatisch anpassen:** Ist die eingelegte Rolle kleiner als das feste Format, wird der Inhalt verkleinert und mittig gesetzt (Hinweis im Log). Schalter unter **Funktionen** · Shell: `printers.auto_media`
- **Weboberfläche schneller:** Der Druckerstatus wird im Hintergrund abgefragt – vorher wartete jede Seite bis zu 3 Sekunden auf den Zebra. Bei einer Störung fragt LinPrint alle 5 Sekunden nach, damit ein Rollenwechsel sofort erkannt wird.
- **Zebra-Werte zuverlässig:** Werte werden einzeln gelesen – bei älterer Firmware (z. B. ZD410) verrutschten fehlende Antworten in die falsche Zeile (Meter, Etiketten). Neu: „Gedruckte Etiketten (Drucker)“.
- **Statistik:** Kacheln „Heute“ (mit % zu gestern **zur gleichen Uhrzeit**), „Gesamt mit LinPrint“, „Gedruckt laut Zebra“ und Arbeitsplätze/PCs · **Zurücksetzen …** · Export mit Zebra-Metern · Tabelle übersichtlicher (Tausendertrennzeichen, rechtsbündig).
- **Übersicht:** „vs. gestern“ vergleicht jetzt mit gestern bis zur gleichen Uhrzeit (vorher morgens immer stark im Minus).
- **Statusseite:** „Total gedruckt“ · folgt ohne Login immer der eingestellten Darstellung (Grau, Dunkel, Hell, Automatisch) · Handy ohne Reload-Knopf (aktualisiert sich selbst) · Vorschau in der Weboberfläche blinkt nicht mehr alle 10 Sekunden.
- **Arbeitsplätze:** PC aus der Liste wählen – die Zuordnung folgt dem PC über MAC-Adresse bzw. Rechnername, auch wenn er per DHCP eine neue IP bekommt.
- **Sicherheit:** Schalter direkt im Sicherheitscheck (Web-Konsole, Aktionen auf der Statusseite, Update-Prüfung) statt „Ändern“.
- **Letzte Drucke:** Knöpfe neu – „Vorschau“, „Erneut drucken“ (mit Rückfrage) und „Anderer Drucker …“.
- **ZPL-/SGD-Konsole:** „ⓘ Befehle“ – nützliche Befehle zum Übernehmen oder Kopieren.
- **Ersteinrichtung:** gelbe Meldung in der Glocke mit der Druck-API-Adresse zum Kopieren, bis der erste Auftrag ankommt.
- **Drucker suchen:** Etikettendrucker, Büro-Drucker und andere Geräte getrennt; Zebras werden auch ohne SNMP/Bonjour erkannt (vorher teils in der CUPS-Liste).
- **Testetikett** etwas kleiner, Rahmen 1,5 mm vom Rand.
- **Korrekturen:** Mitschnitt beendete sich bei Doppelklick sofort wieder · Dateirechte der CUPS-Logs (`linprint doctor` meldete Fehler) · Druckdichte ohne falsche Bereichsangabe · Knopf „Aktualisieren“ bei PCs zu tief · Debugging-Notizen: Eingabefeld wurde bei vielen Notizen winzig · Menü-Hovertexte ergänzt · Info-Text überarbeitet.
- **Dokumente:** Datenschutz, neue [Rechtliche Hinweise](https://github.com/LinPrint/LinPrint/blob/main/docs/RECHTLICHES.md) (Eigenständigkeit, Urheberrecht, Lizenz), Handbücher 2.0.10 mit neuen Bildschirmfotos und Vorschau auf die Windows-Version.

## Festes Etikettenformat
- Neu pro Zebra-Drucker: **Drucker → Verwalten → Etikettengrösse → „Festes Format (empfohlen)“** mit Breite, Höhe, Rand links und Rand oben in mm – dieselben Werte wie im Portal unter „Etiketten Voreinstellungen“ (z. B. **55 / 31 / 3 / 3**).
- Jeder SVG-Auftrag wird danach genau so gedruckt – auch wenn im Portal Breite, Höhe oder Versatz verstellt wurden (z. B. 60/21/6/3). Der Rand des Portals wird entfernt, Schrift und Barcode bleiben in Originalgrösse (100 %) und werden nur verkleinert, wenn der Inhalt selbst nicht aufs Etikett passt. Barcodes bleiben scharf.
- Die Vorschau unter „Aufträge“ zeigt das angepasste Etikett.
- **Neu hinzugefügte Zebra-Drucker haben das feste Format sofort** (Standard 55 / 31 / 3 / 3, änderbar mit `sudo linprint config set label.default_fix 55,31,3,3`) – es ist ab dem ersten Auftrag führend.
- Solange das Format nicht bestätigt bzw. bei bestehenden Druckern nicht gesetzt ist: Fenster **„Etikettenformat festlegen“** (vorausgefüllt 55 / 31 / 3 / 3, „Später“ möglich), Erinnerung in der Glocke und Warnung in `linprint status` / `linprint doctor`.
- Das **Testetikett** druckt im festgelegten Format mit Rahmen und Angabe der Grösse – zur Kontrolle.
- Shell: `sudo linprint printer label ZD411 --fit fixed --fix 55,31,3,3` · anzeigen: `linprint printer label ZD411`

## Statusseite unter einfacher Adresse – z. B. http://drucker
- **Statusseite → Einfache Adresse:** Name im Netz (z. B. `drucker`) und Schalter „Ohne Port (Port 80)“. Danach öffnet `http://drucker` direkt die Statusseite – ohne IP, Port und Anmeldung. Auf Port 80 ist **nur** die Statusseite erreichbar.
- LinPrint meldet den Namen selbst im Netz an (Windows-PCs finden ihn ohne Einrichtung; mit Bonjour zusätzlich `drucker.local`). In Domänen-Netzen zeigt LinPrint den nötigen DNS-Eintrag für Router/Server an.
- Desktop-Verknüpfung „Drucker-Status“ zum Herunterladen für den Empfang.
- Shell: `sudo linprint statuspage address drucker --port80 on` · anzeigen: `linprint statuspage`
- **Nach dem Update einmal `sudo linprint repair`** (Berechtigung für Port 80).

## Firefox an den Arbeitsplätzen
- Neuere Firefox-Versionen blockieren standardmässig den Zugriff des Befundportals auf Geräte im lokalen Netz; unter Linux vertraut Firefox zudem dem LinPrint-Zertifikat nicht („URL ungültig“). Folge: es kommt nichts an, auch der Mitschnitt bleibt leer.
- **Zertifikate → „Firefox an den Arbeitsplätzen“:** Adressen des Befundportals eintragen → fertige Befehle für **Linux, Windows und macOS** mit „Kopieren“-Knopf (Zertifikat + Firefox-Richtlinie in einem Schritt), dazu `policies.json` und `linprint.crt` zum Herunterladen. Kontrolle in Firefox unter `about:policies`.
- Shell: `sudo linprint firefox --domains www.portal.example.ch,portal.example.ch`

## Weitere Änderungen
- Einfache Adresse: Namensanmeldung per LLMNR nur noch mit eigenem Schalter (Standard aus) – Sicherheitssoftware wie SentinelOne kann LLMNR-Antworten als Angriff melden. Empfohlen ist ein DNS-Eintrag.
- Übersicht → Aktivität: Grund des letzten Dienststarts (Update, Neustart, nach Fehler/Stromausfall); auch in `linprint status`.
- Mitschnitt: Hinweis, wenn nichts ankommt (meist Browser-Sperre).
- Update-Hinweis (gelber Punkt) steht wieder beim Menüpunkt **Update** – Hinweise hängen jetzt an der Seite, nicht an der Position im Menü.
- Übersicht: Karte „Praxis“ führt zu den Praxis-Stammdaten und zeigt die Website.
- Web-Konsole: bei 2FA stehen Passwort und Code gleich nebeneinander.
- Praxis: neues Feld **Website** (`praxis.ch` wird zu `https://praxis.ch`) · Shell: `sudo linprint praxis set --website praxis.ch`
- Neuinstallation: am Ende die Frage „LinPrint-Konsole jetzt öffnen?“ (Enter = direkt in der Konsole, `exit` = zurück); Adressen und Druck-API nur noch einmal im Rahmen.
- Neuinstallation: Zugangsdaten im Rahmen, gut lesbares Passwort (z. B. `Xk7m-Rt4p-Hn2w-Qa9z`), gespeichert in `/root/linprint-zugang.txt` (nur root). Passwort wie gewohnt ändern: Weboberfläche → Konto oder `sudo linprint passwd admin` (löscht die Datei).
- Debugging „Senden“ ohne SMTP: optionaler Empfangsdienst (z. B. Google Apps Script), einstellbar unter **E-Mail → Empfangsdienst** mit „Test senden“ · Shell: `sudo linprint mail relay https://…`, `linprint mail relay-test` – Anleitung in `docs/relay-google-apps-script.md`.
- **Befundportal: Druck-API immer mit `https://` eintragen** (z. B. `https://192.168.1.20:33598/`) – Browser blockieren `http://` auf https-Portalen. Weboberfläche, `linprint status` und Installation zeigen jetzt die https-Adresse.
- Testetikett: Rahmen endet an der Druckbreite des Zebra; ist Format + Rand links breiter als der Drucker, erscheint ein Hinweis mit „Format anpassen …“.
- Port 80: verständliche Meldung – fehlende Berechtigung (`sudo linprint repair`) oder belegt durch ein anderes Programm (z. B. nginx, mit Weiterleitungs-Hinweis).
- `/health` wird bei ausgeschaltetem Uptime Kuma nicht mehr als „Unbekannter Aufruf“ geloggt.
- Debugging-Seiten erscheinen bei ausgeschaltetem Debugging-Modus nicht mehr in der Suche.
- Tooltip „Über LinPrint“ zeigt den richtigen Hilfetext.
- Überwachung (RMM): Schalter (NinjaOne, Action1, Checkmk, Uptime Kuma), Status und Felder stehen in einer Karte.
- Standarddrucker: beide Auswahlfelder gleich breit, „Speichern“ auf gleicher Höhe, Hinweis darunter.

## Installation

**Bestehende Installation:**
```bash
sudo linprint update
sudo linprint repair
```
oder in der Weboberfläche: **Update → Jetzt aktualisieren**.

**Neuinstallation (Debian-Paket):**
```bash
wget https://github.com/LinPrint/LinPrint/releases/download/v2.0.10/linprint_2.0.10_all.deb
sudo apt install -y ./linprint_2.0.10_all.deb
```

**Neuinstallation (Installer mit Fragen):**
```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/LinPrint/LinPrint.git
cd LinPrint && sudo bash install.sh
```

# LinPrint 2.0.5 – Linux

Neue Navigation, Bedienung auf dem Handy und Feinschliff aus dem Test von 2.0.4.
2.0.4 bleibt als Pre-release bestehen und wird durch 2.0.5 abgelöst. Die Handbücher (PDF) gelten weiter. Sie werden mit dem nächsten grösseren Update angepasst.

## Befundportal
- **Neues Auftragsformat:** LinPrint nimmt jetzt auch Aufträge an, die das Befundportal als JSON direkt an die Grundadresse schickt (`POST /` mit `documents`). Ohne Druckername druckt LinPrint auf den Etikettendrucker des Arbeitsplatzes bzw. den Standard-Etikettendrucker. Die Anzahl Kopien wird übernommen.
- Schickt das Portal fertiges ZPL mit, wird es direkt gedruckt (schärfer, schneller). Neuer Schalter unter Funktionen → Drucken: **„Etiketten vom Befundportal als Bild drucken“**, falls die ZPL anders aussieht als die Vorschau. Shell: `sudo linprint config set printers.portal_image true`.
- **Druckerliste für das Portal:** `getPrinters` liefert die Drucker jetzt als Liste mit Namen (`printers[].name`) und den Standard-Etikettendrucker (`default.sticker`). Im Portal steht dadurch der richtige Drucker statt „undefined“. Die reinen Namen stehen weiter unter `printerNames`.
- Der Auftragsname des Portals (enthält oft Patientendaten) wird weder gespeichert noch protokolliert.
- **„Druck-API nur für das Praxisnetz“** mit Hinweis: Pro Login im Befundportal lässt sich nur eine Druckdienst-Adresse eintragen. Die Einschränkung ist vor allem sinnvoll, wenn die Praxis mehrere Logins hat.

## Navigation
- **Menü links als eine Liste** mit Trennlinien, ohne Überschriften: Übersicht · Drucker · Aufträge | Arbeitsplätze · Statistik | Praxis | Funktionen & RMM · Sicherheit · Benachrichtigungen · Netzwerk | Update · Sicherung · Zertifikate · Diagnose & Logs.
- **Zusammengehörige Seiten als Reiter oben**, zum Beispiel Drucker: Etikettendrucker · Büro-Drucker (CUPS) · Drucker suchen, oder Diagnose & Logs: Diagnose · Logs · Systemlog. Der zuletzt gewählte Reiter bleibt gespeichert. Der Reiter „Büro-Drucker (CUPS)“ erscheint erst, wenn CUPS unter Funktionen & RMM eingeschaltet ist.
- **Mit der Tastatur bedienbar:** ↑/↓ wechselt den Eintrag, Pos1/Ende springt zum ersten/letzten, Enter öffnet. Bei den Reitern oben ←/→. Fokusrahmen in Petrol.
- **Einklappbar** mit « unten links. Eingeklappt bleiben nur die Symbole, mit demselben Abstand zum Inhalt. Beim Darüberfahren erscheinen Name, Grund für einen Punkt, Inhalt und Tastenkürzel. Der Zustand bleibt im Browser gespeichert.
- **Version unten links** („Version 2.0.5“) öffnet „Über LinPrint“. „Info“ ist aus dem Menü links nach oben rechts ins Admin-Menü gewandert („Über LinPrint“).
- **Logo oben links** führt zur Übersicht.
- Ein **Verlauf am Rand** zeigt, dass es bei den Reitern oben weitergeht.
- **Neue Symbole:** Zertifikat (Dokument mit Siegel), Sicherung (Archivbox), Benachrichtigungen (Umschlag, nicht mehr mit der Glocke zu verwechseln).

## Suche und Tastenkürzel (erweiterte Ansicht)
- **Suche** mit `Strg+K` (Mac: `Cmd+K`), `/` oder dem Suchfeld oben im Menü: Menüpunkte, Reiter, Einstellungen, Drucker (Name, IP, Modell), Arbeitsplätze, PCs und Befehle. Pfeiltasten wählen, Enter öffnet, Esc schliesst. Druckinhalte sind nicht durchsuchbar.
- **Tastenkürzel:** `?` Übersicht, `Alt+1…6` Bereiche, `Alt+K` Konsole, `Alt+M` Glocke, `Alt+N` Debugging-Notizen (nur im Debugging-Modus), `[` Menü ein-/ausklappen. Tastenkürzel öffnen nur Bereiche und ändern nie etwas. Beim Schreiben in einem Feld sind sie aus.

## Handy
- **Leiste unten** mit sechs Symbolen (Übersicht, Drucker, Arbeitsplätze, Praxis, Einstellungen, System). Roter Punkt mit Zahl oder gelber Punkt wie im Menü. Langes Drücken zeigt den Namen.
- **Reiter oben wischbar**, die zuletzt gewählte Seite pro Bereich bleibt gespeichert. Die bisherige Klappliste entfällt.
- Konsole, Notizen, Hinweise und Änderungsleiste liegen über der Leiste. Auf dem iPhone wird der untere Rand berücksichtigt.
- **Kopfzeile bleibt oben** beim Scrollen.
- **⋯-Menüs** öffnen als Fenster von unten. Am Computer öffnen sie je nach Platz nach oben oder unten.
- **Desktop-Ansicht auf dem Handy:** keine Hover-Hinweise bei Touch, volle Bildschirmhöhe, Version unten links nicht mehr abgeschnitten.
- **Keine seitliche Verschiebung** mehr: Die Statistik zeigt bei wenig Platz Karten. Werte mit Einheit (z. B. „1.05 km“) werden nie getrennt.
- **Konsole:** Titel unter dem Logo bündig, auf dem Handy nicht mehr abgeschnitten.

## Drucker
- **Zebra verwalten:** „Im Drucker speichern“ steht jetzt unten neben „Schliessen“.
- **Umbenennen** (⋯ → „Umbenennen…“): Der Name erscheint im Befundportal und wird auch auf dem Zebra gesetzt (Gerätename). Standarddrucker, Arbeitsplätze, Statistik und Warteschlange übernehmen ihn. Ist der Zebra nicht erreichbar, wird der Name nachgetragen. Shell: `sudo linprint rename-printer ALT NEU`.
- **„Fortsetzen“** direkt in der Druckerliste, wenn der Drucker pausiert ist.
- Einen bereits entfernten Drucker nochmals entfernen meldet jetzt klar „nicht (mehr) vorhanden“.

## Updates
- **Update oben als Pille** („Update 2.0.5 verfügbar“, auf dem Handy kurz „2.0.5“), dazu ein gelber Punkt bei „Update“ (Handy: „System“) und eine Meldung in der Glocke.
- **Vereinfachte Ansicht:** Die Kachel „Updates“ zeigt jetzt „aktuell“ oder „Update verfügbar“ (mit Auszug der Änderungen und „Installieren …“ hinter einer Bestätigung) bzw. den Grund, warum nicht geprüft werden konnte. Mit Kanal und Zeit der Prüfung.

## Büro-Drucker (CUPS)
- **Deinstallieren im Browser:** Beim Ausschalten gibt es zwei Wege: „Nur ausschalten“ (wie bisher) oder „Deinstallieren …“. Rotes Fenster, Wort „deinstallieren“ eintippen, vorher „Sicherung herunterladen“. Fortschrittsbalken, am Ende eine Meldung. Alle Büro-Warteschlangen werden gelöscht, Etikettendrucker sind nicht betroffen.
- **Installieren direkt unter Funktionen:** Der Schalter „Büro-/Dokumentdrucker (CUPS)“ installiert CUPS mit Fortschrittsanzeige. Vorher verwies die Meldung auf den Reiter, der erst danach erscheint.
- Die Deinstallation läuft über einen festen Hilfsdienst (`linprint-cups-remove.service`), der nur eine fest eingebaute Paketliste entfernt. Er führt nie die Programmdatei von LinPrint aus. Der Hilfsdienst wird bei der Installation bzw. beim Update eingerichtet. Fehlt er, zeigt LinPrint den Shell-Befehl `sudo linprint cups off --purge`.

## Debugging
- **Eigener Bereich „Debugging“** (Käfer, Petrol, „Test“), nur im Debugging-Modus. Auf dem Handy als 7. Symbol unten. Reiter: Notizen · Logs · Mitschnitt · Werkzeuge.
- **Beim Einschalten** ein Fenster mit zwei Häkchen (beide leer): „Debugging-Infos an den Entwickler senden erlauben“ und „Browser-Fehler der Weboberfläche mitschreiben“. Beides lässt sich unter Werkzeuge wieder ausschalten und geht beim Beenden des Debugging-Modus automatisch aus.
- **Notizen / Log senden per E-Mail:** Auswahl (Diagnose, Systemlog, Notizen), Option „IP-Adressen und Rechnernamen unkenntlich machen“, Vorschau vor dem Senden. Es wird nie automatisch gesendet. Ohne SMTP nur „Herunterladen“.
- **Empfänger:** eigenes Feld unter Werkzeuge; leer = Support-E-Mail aus „Betreut von“. Mit Erlaubnis geht es an die Entwickler-Adresse (`sudo linprint config set debug.dev_email …`), die auch unter „Über LinPrint“ steht.
- **Browser-Fehler** (optional): JS-Fehler, fehlgeschlagene oder langsame Abfragen, Browser, Fenstergrösse und Seite im Systemlog – keine Feldinhalte. PCs mit abgelehntem Zertifikat stehen unter Logs.
- Shell: `sudo linprint debugging status|preview|send|browser on|off|send-dev on|off|to ADRESSE`, `sudo linprint feature debug_mode on --send-to-developer --browser-log`.
- **„Konfiguration zurücksetzen“** unter Debugging → Werkzeuge (vorher Funktionen & RMM). Auswahl mit Häkchen:
  - vorgewählt: Drucker, Einstellungen, Arbeitsplätze und PCs, Statistik/Letzte Drucke/Meldungen, Debugging-Notizen
  - nicht vorgewählt: Praxis-Stammdaten, Statusseite, Zertifikate (mit Warnung)
  - bleibt immer: IP-Adresse/Netzwerk, Ports, Admin-Konto mit Passwort
- Vorher wird automatisch eine Sicherung angelegt. Bestätigen mit dem Wort „reset“. Danach startet LinPrint neu.
- Shell: `sudo linprint reset --config` (fragt jeden Teil einzeln) oder z. B. `sudo linprint reset --config --printers --settings`, `--all`.

## Übersicht (erweiterte Ansicht)
- **Vier Karten** unter den Druckern: Gerät, Netzwerk, Aktivität, Praxis – mit „Mehr …“ und Kopierknöpfen für IP, MAC und Ports.
- **Erreichbarkeit – letzte 24 Stunden:** Drucker und Netz (Gateway) als Streifen (grün/gelb/rot) und Drucke pro Stunde. Nutzt die ohnehin laufende Druckerprüfung, keine zusätzliche Last.

## Etikettengrösse (Portal ↔ Drucker)
- LinPrint vergleicht das Format der Vorlage (z. B. 57 × 32 mm, Rand 2/3 mm) mit dem Etikett im Drucker. Passt es nicht, wird die Vorlage **mittig gesetzt und bei Bedarf verkleinert**; Barcode-Striche werden auf ganze Druckpunkte gerundet und bleiben lesbar. Auch eine ZPL für eine andere Auflösung (203/300 dpi) wird erkannt.
- **ZPL des Portals bleibt erhalten** (gestochen scharfe Zebra-Barcodes): Steht der Inhalt über das Etikett hinaus oder liegt er deutlich aus der Mitte, werden nur die Positionen verschoben – mittig, mindestens 1 mm Abstand zum Rand. Nur wenn der Inhalt grösser ist als das Etikett oder die ZPL für eine andere Auflösung erzeugt wurde, wird das Bild verkleinert gedruckt.
- Pro Drucker unter **Zebra verwalten → Etikettengrösse:** Etikettenbreite, „Automatisch anpassen / Nur warnen / Aus“ und Feinabgleich ±10 mm. Hinweis in der Druckerliste, wenn das Portal falsch eingestellt ist.
- „Etikett prüfen & drucken“ zeigt die Vorlage genau so, wie sie aufs Etikett käme (SVG/PNG; PDF geht nie an den Zebra).
- Shell: `sudo linprint printer label NAME [--width 55] [--fit auto|warn|off] [--shift-x 0.5] [--shift-y 0]`

## Portale
- Tolerantere Annahme für weitere Portale: Liste ohne `documents`, weitere Feldnamen (content, base64, copies …), PNG, `data:`-Adressen als Text, `text/plain` und Formular. Unbekannte Felder führen nie zu einem Fehler.
- PDF geht nie an den Zebra, sondern an den Büro-/Dokumentdrucker.
- „Etiketten vom Portal immer als Bild drucken“ ist nur noch ein Notfall-Schalter unter Debugging → Werkzeuge.

## Drucker
- **Adresse des Druckers ändern** (vereinfachte Ansicht): eigenes Fenster, nur IP (Port unter „Mehr …“), Verbindungstest vor dem Speichern. Shell: `sudo linprint printer set-ip NAME IP`.
- **Umbenennen** im Browser repariert (Bestätigung erschien nicht richtig).
- Kopierknopf neben jedem Port.

## Exporte (CSV für Excel)
- „Exportieren …“ bei Statistik, Aufträgen, PCs, Druckern, Aktivitätsprotokoll, Benachrichtigungen, Update-Verlauf und Sicherheitscheck – mit Zeitraum. Nie Druckinhalte, Auftragsnamen oder Passwörter.
- Shell: `sudo linprint export stats|jobs|pcs|printers|audit|alerts|updates|security [--from] [--to] [--file]`
- Debugging: alles einzeln herunterladbar (Notizen, Mitschnitt, Browser-Fehler, Aktivität) oder als ZIP, auf Wunsch anonymisiert. Shell: `sudo linprint debugging download [--anon]`.

## Debugging
- **Mitschnitt** neu gestaltet (auch unter „Dienst“): Status, 15/60 Min. starten, Beenden, Herunterladen, Liste der letzten Aufrufe.
- Entwickler-Adresse direkt im Fenster „Debugging-Modus einschalten“ und unter Werkzeuge eintragbar; gesperrte Felder zeigen den Grund. Shell: `sudo linprint debugging dev ADRESSE`.
- Behoben: `linprint debugging …` rief den falschen Befehl auf.

## CUPS und Updates
- Fehlende Helfer (nach einem Update über die Weboberfläche) trägt jeder `sudo linprint …`-Befehl still nach; sonst `sudo linprint repair`. Statt der roten Meldung ein Fenster mit dem Befehl zum Kopieren.
- **Fortschritt im eigenen Fenster** (Update, CUPS installieren/deinstallieren) – schliessbar, läuft weiter, oben eine Pille zum Wiederöffnen.

## Oberfläche
- Konto-Menü auf dem Handy (Sprache, Darstellung) wieder bedienbar.
- Reiter: richtige Markierung; in der vereinfachten Ansicht keine Reiter mehr.
- Desktop-Ansicht auf dem Handy: lange Befehle und Fingerabdrücke brechen um, die Seite verschiebt sich nicht mehr.
- ⋯-Knopf auf gleicher Höhe wie „Kalibrieren“, „Vorabversion“-Pille zentriert.
- Grüne Bestätigung mit Inhalt bei jeder Änderung (z. B. „Umbenannt: ZD411 → Empfang ZD411“).
- „Das ist neu“ nach dem Update zeigt die Neuerungen von 2.0.5.

## Installation
- **Frage bei jeder Neuinstallation** (Shell):
  1. Weboberfläche mit Statusseite (Standard)
  2. Nur Statusseite
  3. Headless
- Ohne Rückfrage mit `--web`, `--status-only` oder `--headless`. Ohne Terminal (z. B. RMM) gilt 1. Updates fragen nie. Die Zertifikate werden immer eingerichtet.
- **Schlanker:** Eine Neuinstallation bringt nur noch das Nötige mit: `python3`, `openssl`, `ca-certificates`, `poppler-utils` (PDF → ZPL).
  Bei Bedarf: `librsvg2-bin` (SVG-Druck), `avahi-daemon`/`avahi-utils` (Bonjour-Suche und Adresse `name.local`), `curl`, `iputils-ping` – mit `install.sh --with-extras`, im erweiterten Modus per Frage oder später mit `sudo apt install …`. Das Debian-Paket führt sie nur noch als Vorschlag.
  Bestehende Installationen behalten alle Pakete. Die Diagnose zeigt fehlende Zusatzpakete als Info statt als Warnung, mit dem Befehl zum Nachinstallieren.

## Fehlerbehebungen
- **Logs:** „Anmeldung“ konnte nicht ins Aktivitätslog geschrieben werden (Diagnose-Warnung). Bestehende Logs werden beim Start automatisch ergänzt, Einträge bleiben erhalten.
- **Nach einem Portwechsel** zeigen Links und Befehle (z. B. Zertifikat verteilen) den Port, auf dem LinPrint tatsächlich läuft.
- **Linux-Befehle für das Zertifikat** laden die Datei zuerst nach `/tmp` und kopieren sie dann mit `sudo`. Für Firefox/Chrome ist der Hinweis auf `libnss3-tools` (certutil) ergänzt.
- **Sicherheit:** „Nur HTTPS“ und „Druck-API nur für das Praxisnetz“ erscheinen nicht mehr doppelt, sondern einmal in der Prüfliste mit Schalter bzw. „Einstellen…“.
- **Passwort-Manager** bieten bei E-Mail- und SMTP-Feldern nicht mehr an, das Admin-Passwort zu speichern (die gängigen Manager werden ausgeschlossen, eine Garantie gibt es nicht).
- **Anmeldefenster** in Petrol statt Orange, auch bei automatisch ausgefüllten Feldern.
- **Drucker suchen:** Bereits hinzugefügte Drucker zeigen nicht mehr „Hinzufügen…“.
- **Web-Konsole:** mehrere Befehle auf einmal, getrennt mit `;` oder Zeilenumbruch (z. B. eingefügt). Sie laufen nacheinander. Bricht einer ab, werden die restlichen nicht ausgeführt.
- **Texte ohne Bezug auf den Pi**, wenn LinPrint nicht auf einem Raspberry Pi läuft („Gerät“).
- **Fehlende Übersetzungen** (Englisch, Französisch, Italienisch) ergänzt. Eine automatische Prüfung meldet künftig jeden fehlenden Text.
- **Abstände:** Kleine Beschreibungstexte stehen nicht mehr direkt an der Box darunter. Einheitliche Abstände um Knöpfe; eine automatische Prüfung kontrolliert Abstände, Menüs und Breite in allen Ansichten, Grössen und Sprachen.
- **Systemlog** in richtiger zeitlicher Reihenfolge (auch Export und Diagnose).

## Für Entwickler
- `tools/i18n_audit.py` listet Texte ohne Übersetzung (auch als Test).
- `tools/ui_check.py` prüft alle Seiten in allen Sprachen und Bildschirmgrössen auf abgeschnittene Knöpfe und deutsche Reste.

## Installation / Update
- Update in der Weboberfläche (Kanal „Test“) oder `sudo linprint update`.
- Neu: `sudo apt install ./linprint_2.0.5_all.deb` bzw. `sudo bash install.sh`.

# LinPrint 2.0.7 – Linux (Test)

Testversion mit den Punkten 53–79 aus dem Praxistest von 2.0.6: Wartung mit Systemupdate und Neustart, Hinweis mit Zeitraum, Drucker mit Problem klar rot, aufgeräumte Handy-Ansichten und mehrere Fehlerbehebungen.

## Wartung: Update & Neustart (neu)
- Unter **Funktionen → Wartung**: *Systemupdate und Neustart* (empfohlen), *Nur Neustart* oder *Aus*. Standard ist **aus**. Beim Einschalten wird **Sonntag 02:00** vorgeschlagen, wöchentlich. Täglich und monatlich sind ebenfalls möglich.
- Updates: **nur Sicherheitsupdates** (empfohlen) oder alle Updates. LinPrint selbst wird dabei nicht aktualisiert.
- Ablauf: Sicherung → Systemupdate → Neustart → Selbsttest. Ergebnis im Protokoll und unter „Zuletzt“. Bei Fehlern erscheint eine Meldung (Glocke, E-Mail/Webhook falls eingerichtet).
- Kein Neustart, solange gedruckt wird: Es wird bis zu 30 Minuten gewartet, sonst wird übersprungen. Ebenso kein Neustart, wenn das Gerät vor weniger als einer Stunde gestartet ist.
- Knöpfe **„Nur nach Updates suchen“**, **„Update und Neustart jetzt durchführen …“** (rotes Fenster, Wort „wartung“ eintippen, Fortschrittsfenster) und „Nur neu starten …“.
- **Systemerkennung:** Raspberry Pi OS, Debian und Ubuntu (apt) werden aktualisiert. Andere Systeme erlauben nur den Neustart. Das System steht auf der Übersicht, unter Info und bei `linprint info`.
- Einmalig auf dem Gerät nötig: `sudo linprint repair` (legt das feste Wartungsskript ab).
- Auf der Statusseite wird die Wartung nicht angezeigt.

## Statusseite
- **Hinweis mit Zeitraum von–bis**, jeweils Datum und optional Uhrzeit. Der Hinweis erscheint und verschwindet automatisch, ohne Neuladen. In den Einstellungen sieht man „geplant ab …“, „sichtbar bis …“ oder „abgelaufen“.
- **„Betreut von“** mit Telefon und Fernwartungs-Knopf (z. B. TeamViewer) steht wieder auf der Statusseite.
- Handy: Kopfzeile in einer Zeile (↻, Uhrzeit, Anmelden), Zahlen im roten Balken linksbündig.
- Pausierter Drucker: Der Hinweis passt jetzt zur Seite. Ohne Aktionen lautet er „Am Drucker die Taste Pause drücken – oder anmelden …“.
- Vorschau: „Bearbeiten“ und „Anmelden“ öffnen die Verwaltung im ganzen Fenster statt „Zugriff verweigert“.

## Drucker
- Ein **Drucker mit Problem** ist in der Liste rot wie auf Übersicht und Statusseite: „Druckt nicht – …“ mit Hinweis. Bei „Pausiert“ steht „Fortsetzen“ vorne.
- Beim Anspringen aus der Übersicht wird die ganze Zeile markiert, nicht jede Zelle einzeln. Der Sprung funktioniert wieder (JS-Fehler „Unexpected token '&'“ behoben).
- **Dokumentdrucker (PDF) kann kein Etikettendrucker mehr sein:** Die Auswahl zeigt keine Zebra-Drucker mehr, API und Shell lehnen das ab. Ein bereits eingetragener Zebra wird beim Update auf „keiner“ gesetzt, mit Vermerk im Protokoll.
- Desktopansicht auf dem Handy bzw. schmale Fenster: Die Aktionen stehen in einer Reihe unter dem Drucker.

## CUPS
- **Deinstallieren aus dem Browser repariert.** Ursache: Das Bestätigungsfenster wurde vom vorherigen Fenster sofort wieder geschlossen. Dasselbe betraf andere Fenster, die direkt nacheinander öffnen.
- „CUPS deinstallieren …“ und „Ausschalten …“ stehen direkt unter Büro-Drucker. Der Ablauf ist derselbe wie beim Installieren (Fortschrittsfenster).
- Ergebnis von Installation/Deinstallation wird nach dem Neustart des Dienstes protokolliert („abgeschlossen“ / „fehlgeschlagen“).
- Shell: `sudo linprint cups install` / `sudo linprint cups remove`.

## Praxis
- Adresse in **Strasse und Nr., PLZ, Ort** aufgeteilt. Bestehende Adressen werden automatisch übernommen.
- Ärztinnen und Ärzte mit **Titel** (Auswahl oder frei), **Vorname** und **Name**. Bestehende Einträge („Dr. med. Hans Muster“) werden aufgeteilt.
- Darstellung als Karten statt enger Tabelle. Prüfung direkt am Feld: GLN mit 13 Ziffern und Beginn 7601, ZSR-Nr. mit einem Buchstaben und 6 Ziffern, PLZ.

## Bild hochladen
- Logo mit **Vorschau vor dem Speichern**. Grosse Handyfotos werden automatisch verkleinert. Klare Meldungen bei falschem Format (z. B. HEIC) oder Fehlern. Nach dem Speichern erscheint „Bild gespeichert“.
- Shell: `sudo linprint logo set DATEI` · `sudo linprint logo reset`.

## Menü und Einstellungen
- **Funktionen** (vorher „Funktionen & RMM“): Drucken enthält jetzt auch „Zebra-Status prüfen“ und „Aufträge zurückhalten“. Die Minuten für „Nochmals drucken“ stehen direkt am Schalter. Dazu neu die Wartung.
- **Sicherheit:** gehärteter Modus, Sicherheitscheck und Web-Konsole. Die Druckeinstellungen sind nach Funktionen umgezogen.
- **E-Mail & Meldungen:** E-Mail-Versand und Benachrichtigungen in einem Menüpunkt.
- **Logo oben links** führt immer zur Übersicht.
- Bestätigungsfenster: Name als Titel, darunter „alt → neu“ (alt durchgestrichen). Leere Werte heissen „nicht gesetzt“. Die Leiste „1 Änderung“ zeigt auf dem Handy den Namen darunter.

## Handy und Darstellung
- **PCs** als kompakte Karten (Name, Drucke, IP · Browser · zuletzt, Zertifikat, Arbeitsplatz).
- **Debugging-Notizen:** kompakte Karten, neueste zuerst, Zähler, eigener Scrollbereich (Eingabefeld bleibt breit), Bearbeiten direkt in der Liste, Suche ab 10 Notizen.
- **Ticket-Empfänger:** normales Feld, Knöpfe in einer Reihe.
- **Letzte Druckaufträge** und **Update-Verlauf** scrollen bei vielen Einträgen.
- Debugging-Fenster: Die Kästchen sind einheitlich.
- Reiterleiste deckt den Inhalt beim Scrollen vollständig ab.

## Protokolle
- Browser-Fehler: Im Hintergrund oder im Schlaf wird nicht mehr abgefragt und nichts als „langsam“ gemeldet. Gleiche Meldungen werden zusammengefasst („6×“).
- `/favicon.ico` am Druck-Port wird still beantwortet, kein „Unbekannter Aufruf“ mehr.

## Shell (neu)
- `sudo linprint maintenance` – anzeigen · `set --mode update_reboot --weekday sun --time 02:00` · `run` · `check` · `log`
- `sudo linprint notice set --text "…" --from "2026-12-16 08:00" --until "2026-12-16 12:00"` · `notice off`
- `sudo linprint cups install|remove` · `sudo linprint logo reset` · `sudo linprint praxis arzt add "Dr. med. Hans Muster" --titel … --vorname …`

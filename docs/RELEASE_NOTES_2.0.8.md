# LinPrint 2.0.8 – Linux

Version mit den Punkten 53–85 aus dem Praxistest von 2.0.6 (enthält alles aus 2.0.7): Zwei-Faktor-Anmeldung, Wartung mit Systemupdate und Neustart, Hinweis mit Zeitraum, Drucker mit Problem klar rot, aufgeräumte Handy-Ansichten und mehrere Fehlerbehebungen.

## Wichtig: Raspberry Pi OS / Debian 12 „Bookworm“
- **Behoben:** LinPrint startete mit Python 3.9–3.11 nicht (Syntaxfehler in der Shell-Statusanzeige, seit 2.0.3). Läuft jetzt wieder auf Bookworm (Python 3.11) und neuer.

## Zwei-Faktor-Anmeldung (2FA)
- **Einrichten:** Konto-Menü → *Zwei-Faktor-Anmeldung* → QR-Code mit der Authenticator-App scannen (Microsoft/Google Authenticator, Bitwarden …) → Code bestätigen → 10 **Notfallcodes** (Kopieren, Herunterladen, Drucken; jeder gilt einmal).
- **Anmelden:** nach dem Passwort der 6-stellige Code (oder ein Notfallcode). Optional „Diesem Gerät … Tage vertrauen“.
- **Sicherheit → Zwei-Faktor-Anmeldung:** *2FA Pflicht für Admins* (im gehärteten Modus immer an), „Diesem Gerät vertrauen“ (aus / 7 / 30 Tage), Status des Admin-Kontos. Der Sicherheitscheck warnt, solange 2FA fehlt. Ist 2FA Pflicht und noch nicht eingerichtet, führt die Weboberfläche direkt durch die Einrichtung.
- **Verwalten:** neue Notfallcodes, vertraute Geräte abmelden, ausschalten (nur mit gültigem Code und nicht, wenn Pflicht).
- **Web-Konsole:** Öffnen mit Passwort **und** Code.
- **Schutz:** Codes gelten nur einmal, Sperre nach mehreren Fehlversuchen (pro Konto und IP), alles protokolliert – nie der Code selbst. Der Schlüssel bleibt nur auf dem Gerät (`config/2fa.json`, nur für LinPrint lesbar) und ist nicht in Sicherungen, Diagnosen oder Tickets. Offline, ohne SMS und ohne Zusatzpakete.
- **Shell:** `sudo linprint user 2fa status` · `setup` (QR-Code direkt im Terminal) · `codes` · `reset` (Notfall, Handy verloren) · `sudo linprint config set security.2fa_required true` · `security.2fa_trust_days 0|7|30`. Einrichten und Zurücksetzen nur direkt am Gerät oder per SSH, nicht in der Web-Konsole.

## Wartung: Speicherplatz-Check
- Vor dem Systemupdate wird der freie Platz auf `/` (mind. 500 MB) und `/boot` bzw. `/boot/firmware` (mind. 50 MB) geprüft. Zu wenig: automatisch aufräumen (Paket-Cache, alte Pakete, Journal); reicht es dann nicht → **kein Update, kein Neustart** und eine klare Meldung.
- Der freie Platz steht in der Wartungskarte (gelb unter 1 GB) und bei „Nur nach Updates suchen“ bzw. `linprint maintenance check`.

## Copyright
- Unten im Menü unter der Version, im Konto-Menü, auf Anmelde- und Statusseite: `© 2026 Adrian Meier` (Jahr automatisch). Die Statusseite zeigt den Gerätenamen nicht mehr.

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

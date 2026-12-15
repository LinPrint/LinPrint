# LinPrint 2.0.6 – Linux

Feinschliff nach dem Praxistest von 2.0.5: E-Mail, Support und Statusseite mit eigenen Menüeinträgen, klare Rückmeldungen beim Senden und ein besserer Mitschnitt.

## Neue Menüeinträge
- **E-Mail:** SMTP-Server, Port, STARTTLS, Benutzer, Passwort und Absender an einem Ort (vorher unter Benachrichtigungen). „Test-E-Mail senden …“ mit klarer Meldung. Übersicht „Wofür wird die E-Mail genutzt?“ mit dem tatsächlichen Empfänger für Benachrichtigungen, Support-Tickets und Debugging.
- **Support:** Reiter *Ticket* mit eigenem **Ticket-Empfänger** (unabhängig von allen anderen Adressen; leer = Support-E-Mail) und „Test-Ticket senden …“. Reiter *Betreut von* mit Firma, Telefon, E-Mail, Erreichbarkeit und Fernwartungs-Link.
- **Statusseite:** eigene Einstellungen (Anzeige, Logo, Hinweis) und **Vorschau** – so, wie die Praxis sie sieht.

## Senden und Rückmeldungen
- **Logs senden:** Vor dem Senden steht klar, ob es klappt („Bereit – geht an …“, „Kein SMTP-Server“, „Kein Empfänger“ mit Link). Der Knopf ist nie mehr stumm gesperrt. Danach „Logs gesendet an …“ oder „Senden fehlgeschlagen“ mit Grund (z. B. Anmeldung abgelehnt, Server nicht erreichbar) und „Stattdessen herunterladen“.
- SMTP-Fehler werden verständlich gemeldet und im Systemlog und Aktivitätsprotokoll festgehalten.

## Mitschnitt
- Kompakte, **scrollbare Liste** mit Filter (Alle / Drucke / Druckerliste / Andere). Ein Klick zeigt die Details.
- Bei jedem Aufruf steht das Ergebnis: Grund bei Fehlern (z. B. „Drucker meldet: Pausiert“) bzw. was LinPrint gemacht hat (z. B. „mittig verschoben“).
- Unter „Dienst“ und im Debugging-Bereich gleich aufgebaut.

## Fernwartung
- „https://“ wird automatisch ergänzt (z. B. `get.teamviewer.com/…`). Neben https sind die App-Links von TeamViewer, AnyDesk und RustDesk erlaubt. „Link testen“ und Erkennung des Anbieters.

## Etiketten
- Die ZPL des Portals wird nur noch verschoben, wenn der Inhalt **über das Etikett hinausragt** (mind. 1 mm Rand). ZPL aus der Praxissoftware, die passt, bleibt immer unverändert.

## Oberfläche
- **Download-Knöpfe** sehen aus wie alle anderen Knöpfe (mit Symbol).
- **Konsole:** Der Rahmen des Schriftzugs passt immer – auch nach `clear` und beim Vergrössern/Verkleinern; bei wenig Platz wird der Schriftzug kleiner.

## Shell
- `sudo linprint mail` – Einstellungen anzeigen · `sudo linprint mail set --host … --port … --user … --password --from … --starttls on|off` · `sudo linprint mail test ADRESSE`
- `sudo linprint config set ticket.email ADRESSE` – Ticket-Empfänger

## Update
- Über die Weboberfläche, `sudo linprint update` oder `sudo apt install ./linprint_2.0.6_all.deb`. Einstellungen bleiben erhalten; die SMTP-Daten erscheinen jetzt unter *E-Mail*.
- Zurück: `sudo linprint rollback` bzw. `sudo linprint update --version 2.0.5 --yes`.

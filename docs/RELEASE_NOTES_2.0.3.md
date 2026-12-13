# LinPrint 2.0.3 – Linux

Feinschliff und Fehlerbehebungen nach den ersten Tests von 2.0.2: übersichtlicher, stabiler, auch auf dem Handy gut bedienbar.
2.0.2 bleibt als Pre-release bestehen und wird durch 2.0.3 abgelöst.

## Bedienung
- **Neue Navigation links:** sechs klare Bereiche (Übersicht, Drucker, Arbeitsplätze, Praxis, Einstellungen, System) mit Symbolen, volle Höhe, etwas breiter. Kein Scrollbalken: Reicht die Fensterhöhe nicht, klappen andere Bereiche automatisch zu (der gespeicherte Zustand bleibt).
- **Übersicht mit Druckerkacheln:** pro Drucker IP, Zustand, heute, Vergleich zu gestern, letzter Druck, Fehler heute, Verlauf 14 Tage und Link **„Druckeroberfläche ↗“**. LinPrint erkennt selbst, ob `https://` oder ein Spezialport nötig ist; von Hand: `sudo linprint printer-web NAME URL`.
- **Drucker-Listen** mit IP und Link zur Druckeroberfläche, alle Knöpfe gleich hoch (auch „…“), mehr Innenabstand.
- **Zusammengelegt:** Sicherheit + Sicherheitscheck, Zertifikat + Zertifikat verteilen, Logs + Systemlog (Reiter). „Etikett prüfen & drucken“ entfällt.
- **Vereinfachte Ansicht:** Drucker zuoberst wie bisher, darunter sechs Kacheln (3 × 2, auf dem Handy untereinander), letzte 10 Drucke, weitere mit Scrollbalken.
- **Darstellung als Auswahlliste** (Grau, Dunkel, Hell, Automatisch) wie die Sprache.
- **Handy:** schlanke Kopfzeile, Info-Seite wird angezeigt, Speichern-Knöpfe einheitlich unten.
- **Meldungen nach dem Drucken:** grün „✓ Etikett/Dokument gedruckt“, gelb „wartet“, rot „fehlgeschlagen“ – auch beim Hinzufügen und Entfernen von Druckern.
- **Neustart-Knöpfe** sauber ausgerichtet: „LinPrint neu starten“ (Dienst, wenige Sekunden) und „Raspberry Pi neu starten“ (ganzes Gerät, ca. 1 Minute).
- **Login-Seite** am Desktop zentriert. Nach der Installation erscheint ein Fenster mit Infos und „Seite neu laden“.

## Web-Konsole
- **Freischwebend** (verschieben, Grösse ändern) – Standard; alternativ **neuer Tab** oder **angedockt** (`linprint config set general.console_mode floating|tab|docked`).
- Bleibt beim Seitenwechsel stabil; Ausgabe wird nur angehängt.
- **Passwort falsch** erscheint rot unten im Fenster. Nach `clear` steht der Kopf wieder oben, auf dem Handy mit kleinem Logo.
- **Gross-/Kleinschreibung egal** (Handys schreiben das erste Wort gross).
- **Einstellungen ohne `sudo`** (z. B. `feature pc_capture on`) mit Rückfrage [j/N]; im Log steht „admin (Web-Konsole)“.

## Neu
- **Diagnose exportieren** (Weboberfläche bzw. `linprint doctor --export DATEI`) – ohne Druckinhalte, Passwörter werden ausgeblendet.
- **Anmeldungen im Log:** Login, Fehlversuch, Abmelden, automatisches Abmelden – mit IP und Browser, Filter „Anmeldungen“.
- **Debugging-Modus** (Funktionen, Standard aus): Symbol neben „>_“ für Notizen beim Testen, ausführlicheres Systemlog; Notizen auch per `linprint notes`.
- **Zertifikat für macOS und Linux:** PEM-Datei `.crt`, Befehle für macOS, Debian/Ubuntu, Fedora/RHEL, openSUSE/SLES, Chrome/Firefox unter Linux und Fingerabdruck-Prüfung (Seite `/zertifikat` bleibt weiss).
- **Drucker hinzufügen** in der vereinfachten Ansicht nur, wenn er erreichbar ist – mit sichtbaren Prüfschritten.
- **Ports** in der Weboberfläche änderbar (Netzwerk → Ports, rotes Fenster, Dienst startet neu).
- **Versionen mit `-rc`** (z. B. 2.0.4-rc1) werden richtig als Vorabversion erkannt.

## Behoben
- Seite sprang beim Scrollen alle 8 Sekunden wieder nach oben.
- Info-Seite auf dem Handy leer.
- Konsole hing beim Seitenwechsel.
- PCs erschienen nach einem Testdruck aus der Weboberfläche nicht unter „PCs“; Fehler der PC-Erfassung werden jetzt im Log und in der Diagnose angezeigt.
- Büro-/CUPS-Drucke wurden als Etiketten gezählt; die Statistik trennt jetzt Etikettendrucker (mit Zebra-Zähler) und Büro-Drucker (Seiten).
- Gruppe „Daten & Updates“ erschien in `linprint feature` doppelt.
- Shell-Status: bei mehreren Druckern ein Punkt für die Gesamtlage, Drucker mit Pfeil, getrennt nach Etikett und Büro (CUPS).

## Geändert
- **Überwachung standardmässig aus:** NinjaOne, Action1, Checkmk und Uptime Kuma werden beim Update auf 2.0.3 einmalig ausgeschaltet und nie mehr automatisch eingeschaltet – bei Bedarf unter Funktionen bzw. `sudo linprint feature rmm_ninjaone on`.

## Update
Wie gewohnt über die Weboberfläche (Update), `sudo linprint update` oder das .deb-Paket. Vor dem Update wird automatisch gesichert; startet die neue Version nicht, rollt LinPrint selbst zurück.

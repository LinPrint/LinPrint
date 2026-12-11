# LinPrint 1.9.1

Korrekturen und Feinschliff zu 1.9.0.

## Neu
- **Bestimmte Version installieren** in der Weboberfläche (Einstellungen → Update): alle Versionen von GitHub mit Datum und Änderungen; zuerst auf eine Zwischenversion statt direkt auf die neueste, oder zurück auf eine ältere Version (mit Warnung). Gleicher Ladebalken wie beim Update.

## Korrekturen
- **Statusseite:** „Zuletzt“ zeigt die Uhrzeit des letzten Drucks auch nach einem Neustart des Dienstes.
- **Letzte Drucke / Letzte Druckaufträge:** nach einem Neustart aus dem Audit-Log ergänzt (nur Zeit, Arbeitsplatz, Drucker, Ergebnis). „Nochmals drucken“ bleibt wie bisher nur für Aufträge der letzten Minuten möglich.
- **Schild „Testmodus“** heisst jetzt „Dienst ohne Autostart“ (erscheint nur, wenn LinPrint nicht als systemd-Dienst läuft).
- **Update-Ansicht:** Nach dem Update verschwindet der Hinweis „Version verfügbar“ sofort; die Änderungen werden formatiert angezeigt (fett, Aufzählung).
- **Installer:** Kopf mit Strichcode passt sich wie in der Shell an schmalere Fenster an (ab ca. 90 Zeichen); der Kopf bleibt immer innerhalb der Fensterbreite.
- Hilfetext zu `update.check` korrigiert (alle 12 Stunden).

## Handbuch
[docs/LinPrint_Handbuch_1.9.pdf](LinPrint_Handbuch_1.9.pdf) – ergänzt um die Versionswahl, kleinere Datei (2,6 MB).

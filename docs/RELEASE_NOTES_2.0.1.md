# LinPrint 2.0.1 – Linux

Enthält alles aus 2.0.0 (Debian-Paket, Headless-Modus, Praxis-Stammdaten, NinjaOne, neue Optik, Datenschutz-Dokument – siehe [Release-Notizen 2.0.0](https://github.com/LinPrint/LinPrint/blob/main/docs/RELEASE_NOTES_2.0.0.md)) und dazu:

## Neu
- **Hauptseite in Kategorien:** In der erweiterten Ansicht sind die Bereiche in Übersicht, Drucker, Arbeitsplätze, Praxis, Einstellungen und Diagnose gegliedert und lassen sich auf- und zuklappen. Beim ersten Öffnen sind Übersicht und Drucker offen; der Browser merkt sich, welche Kategorien offen sind.
- Zugeklappte Kategorien zeigen rechts ihren Inhalt und im Kopf das Wichtigste: Störungen bei den Druckern (rot), wartende Aufträge, den Praxisnamen oder ein verfügbares Update.
- „Alle aufklappen“ / „Alle zuklappen“ oben rechts; ein Klick in der Navigation links öffnet die passende Kategorie.
- Die Warteschlange bleibt immer sichtbar, solange Aufträge warten. Die einfache Ansicht ist unverändert.

## Paket
- `linprint_2.0.1_all.deb` und `linprint_2.0.1_all.deb.sha256` im Release.

## Hinweise zum Update
- Von 1.9.x oder 2.0.0: über die Weboberfläche, `sudo linprint update` oder `sudo apt install ./linprint_2.0.1_all.deb`.
- Zurück: `sudo linprint rollback` bzw. `sudo linprint update --version 1.9.1 --yes`.
- Die Windows-Version folgt als 2.0.2.

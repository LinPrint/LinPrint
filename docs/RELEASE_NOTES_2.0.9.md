# LinPrint 2.0.9 – Linux (Test)

Vorabversion zum Testen.

## Festes Etikettenformat
- Neu pro Zebra-Drucker: **Drucker → Verwalten → Etikettengrösse → „Festes Format (empfohlen)“** mit Breite, Höhe, Rand links und Rand oben in mm – dieselben Werte wie im Portal unter „Etiketten Voreinstellungen“ (z. B. **55 / 31 / 3 / 3**).
- Jeder SVG-Auftrag wird danach so gesetzt – auch wenn in der Praxis jemand die Einstellungen im Portal verstellt hat. Der Rand des Portals wird entfernt, der Inhalt proportional auf das eingestellte Format gebracht, Barcodes bleiben scharf.
- Die Vorschau unter „Aufträge“ zeigt das angepasste Etikett.
- Shell: `sudo linprint printer label ZD411 --fit fixed --fix 55,31,3,3` · anzeigen: `linprint printer label ZD411`

## Weitere Änderungen
- Überwachung (RMM): Schalter (NinjaOne, Action1, Checkmk, Uptime Kuma), Status und Felder stehen in einer Karte.
- Standarddrucker: beide Auswahlfelder gleich breit, „Speichern“ auf gleicher Höhe, Hinweis darunter.

## Update
Wie gewohnt über **Update** in der Weboberfläche oder `sudo linprint update`, danach `sudo linprint repair`.

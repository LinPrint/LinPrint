# LinPrint 2.0.9 – Linux (Test)

Vorabversion zum Testen.

## Festes Etikettenformat
- Neu pro Zebra-Drucker: **Drucker → Verwalten → Etikettengrösse → „Festes Format (empfohlen)“** mit Breite, Höhe, Rand links und Rand oben in mm – dieselben Werte wie im Portal unter „Etiketten Voreinstellungen“ (z. B. **55 / 31 / 3 / 3**).
- Jeder SVG-Auftrag wird danach genau so gedruckt – auch wenn im Portal Breite, Höhe oder Versatz verstellt wurden (z. B. 60/21/6/3). Der Rand des Portals wird entfernt, Schrift und Barcode bleiben in Originalgrösse (100 %) und werden nur verkleinert, wenn der Inhalt selbst nicht aufs Etikett passt. Barcodes bleiben scharf.
- Die Vorschau unter „Aufträge“ zeigt das angepasste Etikett.
- Shell: `sudo linprint printer label ZD411 --fit fixed --fix 55,31,3,3` · anzeigen: `linprint printer label ZD411`

## Weitere Änderungen
- Überwachung (RMM): Schalter (NinjaOne, Action1, Checkmk, Uptime Kuma), Status und Felder stehen in einer Karte.
- Standarddrucker: beide Auswahlfelder gleich breit, „Speichern“ auf gleicher Höhe, Hinweis darunter.

## Update
Wie gewohnt über **Update** in der Weboberfläche oder `sudo linprint update`, danach `sudo linprint repair`.

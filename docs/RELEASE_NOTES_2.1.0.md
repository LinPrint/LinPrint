# LinPrint 2.1.0 – Linux (Vorabversion)

Vorabversion für den Test-Kanal. Sie wird nach dem Praxistest als stabile Version freigegeben.
Alle Punkte betreffen **Linux**. Die Windows-Version folgt ab 2.1.1.

## Neue Rolle – selbst erkannt
- **Rollenkatalog ZD410/ZD411:** Standard **57 × 32 mm (Zebra Z-Select 2000D, 800262-125)** mit dem Format 55 × 31 mm, Rand 3/3. Dazu 57 × 25, 57 × 19, 57 × 38, 57 × 51 sowie 51 × 25, 51 × 32, 50 × 25, 50 × 30, 38 × 25, 32 × 25 und 25 × 25 mm.
- **Ohne Klick:** Passt die gemessene Länge (±1,5 mm) zu genau einer Rolle, übernimmt LinPrint das Format sofort und meldet es in der Glocke. Bei mehreren Rollen mit gleicher Länge gewinnt die bisherige Breite.
- **Unklar oder unbekannt:** Wie bisher ein Klick in Glocke, Drucker und vereinfachter Ansicht. Bei mehreren möglichen Rollen gibt es je einen Knopf.
- **Lernt dazu:** Ein übernommenes Format, das nicht im Katalog steht, merkt sich LinPrint (nur die Masse, höchstens 20). Kommt die Rolle wieder, wird sie ohne Klick übernommen.
- **Mittig:** Das Portal-Etikett wird auf der eingelegten Rolle zentriert, links höchstens 3 mm Abstand, damit alles auf das Etikett passt.
- Schalter unter **Funktionen:** „Neue Rolle selbst erkennen“ (`printers.roll_catalog`) und „Etikett mittig setzen“ (`label.center`). Beide aus = Verhalten wie 2.0.11.

## Drucken
- **JPG und GIF** werden wie PNG gedruckt (auf die Rolle angepasst).
- **SVG-Renderer austauschbar:** `label.svg_renderer` = `auto`, `rsvg`, `resvg` oder `cairosvg`. Standard bleibt rsvg-convert – das Druckbild ist unverändert. Die Diagnose zeigt den aktiven Renderer.

## Update
- **„Bestimmte Version installieren“** (Weboberfläche und `linprint update --list/--version`, `linprint downgrade`): Im **stabilen Kanal** erscheinen nur stabile Versionen (auf GitHub ohne „Pre-release“) und die installierte. Im **Test-Kanal** alle, Vorabversionen gekennzeichnet. Wer eine Vorabversion im stabilen Kanal wählt, bekommt den Hinweis auf den Test-Kanal.

## Datenschutz und Robustheit
- Druckinhalte werden für die Umwandlung nur noch **im Arbeitsspeicher** (`/dev/shm`) abgelegt und sofort gelöscht – nichts landet auf SD-Karte oder SSD.
- **CUPS bewahrt keine Dokumente mehr auf:** CUPS hebt gedruckte Dokumente standardmässig einen Tag in `/var/spool/cups` auf. Die Diagnose warnt davor; `sudo linprint repair` setzt `PreserveJobFiles No`.
- Der **Auftragsname in CUPS** ist immer neutral (`linprint-pdf`) – der Name aus dem Portal kann Patientendaten enthalten.
- **„Nochmals drucken“** löscht die Inhalte pünktlich nach der eingestellten Zeit, auch wenn niemand druckt.
- **Befundportal beobachten:** Nach 3 fehlgeschlagenen Aufträgen in Folge rote Meldung in der Glocke (mit dem letzten Fehler), danach „druckt wieder“. Schickt das Portal neue Felder, gelbe Meldung „Aufträge in neuer Form“ – nur mit den Feldnamen, nie mit Inhalten.

## Für Entwickler
- Der Code liegt aufgeteilt in `src/` (Linux und Windows getrennt). `tools/build.py` setzt daraus wie bisher **eine** `linprint.py` zusammen – Update, Rollback, .deb und RMM bleiben gleich.
- `tools/build.py --compare` zeigt, ob sich die Linux-Datei seit dem letzten Release geändert hat (steht auch in der Release-Zusammenfassung).

## Installation (Test-Kanal)

**Bestehende Installation:** Weboberfläche → **Update** → Kanal **Test** → **Jetzt aktualisieren**, danach:
```bash
sudo linprint repair
```

**Neuinstallation (Debian-Paket):**
```bash
wget https://github.com/LinPrint/LinPrint/releases/download/v2.1.0/linprint_2.1.0_all.deb
sudo apt install -y ./linprint_2.1.0_all.deb
```

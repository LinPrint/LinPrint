# LinPrint 2.1.3 – Bessere Ansicht auf dem Handy (Vorabversion)

Vorabversion für den Test-Kanal. Sie wird nach dem Heimtest als stabile Version freigegeben. Am Drucken selbst ändert sich nichts.

## Letzte Druckaufträge
- **[beide]** **Kompakte Liste auf dem Handy:** eine Zeile pro Auftrag mit Zeit, Drucker und Status, nach Tagen gruppiert. Vorher brauchte ein Auftrag fast einen halben Bildschirm.
- **[beide]** Typ, Quelle, Info, „Vorschau“ und „Erneut drucken“ erscheinen beim Antippen. Leere Angaben werden ausgeblendet.

## Statistik „Arbeitsplätze / PCs“
- **[beide]** **Karten statt enger Spalten** auf dem Handy und in schmalen Fenstern: Name und IP oben, darunter Etiketten, Aufträge und letzter Druck in einer Zeile. IP-Adressen werden nicht mehr umgebrochen, lange Namen gekürzt statt überlagert.
- **[beide]** Bei mehreren Druckern steht die Anzahl pro Drucker rechts in einer eigenen Spalte.
- **[beide]** **„Statusseite“ statt „(status)“:** Testdrucke von der Statusseite sind klar beschriftet, auch am Desktop.

## Allgemein
- **[beide]** Auf dem Handy scheint beim Scrollen kein Text mehr zwischen Kopfzeile und Reitern durch.

## Installation (Test-Kanal)

**Bestehende Installation:** Weboberfläche → **Update** → Kanal **Test** → **Jetzt aktualisieren**.

**Neuinstallation (Debian-Paket):**
```bash
wget https://github.com/LinPrint/LinPrint/releases/download/v2.1.3/linprint_2.1.3_all.deb
sudo apt install -y ./linprint_2.1.3_all.deb
```

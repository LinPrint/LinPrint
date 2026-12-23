# LinPrint 2.1.2 – Rollenformat vorschlagen und übernehmen (Vorabversion)

Vorabversion für den Test-Kanal. Sie wird nach dem Heimtest als stabile Version freigegeben.

## Neue Rolle
- **[beide]** **Vorschlagen statt umstellen:** Nach dem Rollenwechsel misst LinPrint die Länge und schlägt alle passenden Rollen vor. Umgestellt wird erst mit einem Klick auf **„Übernehmen“**. Vorher übernahm LinPrint das Format teils selbst und riet dabei die Breite (57 × 25 statt 51 × 25 mm).
- **[beide]** **Keine Meldung mehr nach dem Testdruck:** Bei 57-mm-Rollen kam nach jedem Testetikett „Etikett zu breit für den Drucker“, auch nach dem Übernehmen. Der Testdruck richtet sich jetzt nach dem Druckkopf (56 mm, bei 300 dpi 54 mm).
- **[beide]** **Gemessene bzw. übernommene Rolle gilt bis zum nächsten Rollenwechsel:** Der Zebra meldet nach einem Druck teils die Länge des letzten Auftrags statt der Rolle. Dadurch kam derselbe Vorschlag nach dem Übernehmen wieder, oder er verschwand zu früh.
- **[beide]** **Rolle 880199-025D** (51 × 25 mm) ist im Katalog.
- **[beide]** Hat 2.1.0 oder 2.1.1 ein Format selbst umgestellt, fragt LinPrint beim nächsten Rollenwechsel einmal nach der Breite. Die Standardrolle 57 × 32 mm ist davon ausgenommen.
- **[beide]** Grenze: Die Breite kann der Zebra nicht messen. Beim Wechsel zwischen zwei Rollen gleicher Länge das Format von Hand wählen.

## Weboberfläche
- **[beide]** **Letzte Druckaufträge:** Die Liste beginnt beim Öffnen der Seite immer mit dem neuesten Auftrag. Vorher blieb sie dort stehen, wo zuletzt gescrollt wurde.
- **[Linux]** **Feste IP:** Die Übersicht erkennt wieder, ob der Pi eine feste IP-Adresse hat.

## Installation (Test-Kanal)

**Bestehende Installation:** Weboberfläche → **Update** → Kanal **Test** → **Jetzt aktualisieren**.

**Neuinstallation (Debian-Paket):**
```bash
wget https://github.com/LinPrint/LinPrint/releases/download/v2.1.2/linprint_2.1.2_all.deb
sudo apt install -y ./linprint_2.1.2_all.deb
```

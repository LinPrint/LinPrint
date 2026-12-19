# LinPrint 2.0.11 – Linux (stabil)

Kleines Update auf die erste stabile Version [2.0.10](RELEASE_NOTES_2.0.10.md): Etikettenrollen wechseln, ohne etwas einzustellen.

## Neue Rolle – LinPrint passt sich selbst an
- **Erkennen:** Nach dem Rollenwechsel (Klappe auf, Rolle rein, Klappe zu) liest LinPrint die Etikettenlänge vom Zebra. Misst der Drucker beim Schliessen der Klappe nicht selbst, kalibriert LinPrint einmal (1–3 Etiketten Vorschub). Schalter unter **Funktionen** · Shell: `sudo linprint config set printers.calibrate_on_roll true|false`
- **Vorschlag mit einem Klick:** Weicht die gemessene Länge vom festen Format ab, erscheint „Neue Rolle bei … – ca. 50 × 25 mm“ in der **Glocke**, bei **Drucker** und in der **vereinfachten Ansicht** mit **„Übernehmen: 47 × 22 mm“** (ein Klick) oder **„Anpassen …“** (Format vorausgefüllt, Rollenbreite zur Auswahl).
- **Bis dahin automatisch:** Jeder Auftrag wird an die eingelegte Rolle angepasst – verkleinert und mittig gesetzt, nie vergrössert. Gilt für SVG (festes Format) und neu auch für **PDF**. ZPL-Aufträge werden wie bisher mittig gesetzt; vergrössern oder verkleinern lässt sich fertige ZPL nicht.
- **Auch grössere Rollen** werden erkannt (Vorschlag mit mehr Höhe).
- **Breite:** Zebra-Drucker messen nur die Länge. Die Breite kennt der Drucker nur aus seiner Einstellung – deshalb löst nur die Länge einen Vorschlag aus; die Rollenbreite lässt sich unter „Anpassen …“ aus gängigen Grössen wählen.
- Shell: übernehmen wie bisher mit `sudo linprint printer label NAME --fit fixed --fix B,H,L,O`

## Installation

**Bestehende Installation:**
```bash
sudo linprint update
sudo linprint repair
```
oder in der Weboberfläche: **Update → Jetzt aktualisieren**.

**Neuinstallation (Debian-Paket):**
```bash
wget https://github.com/LinPrint/LinPrint/releases/download/v2.0.11/linprint_2.0.11_all.deb
sudo apt install -y ./linprint_2.0.11_all.deb
```

**Neuinstallation (Installer mit Fragen):**
```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/LinPrint/LinPrint.git
cd LinPrint && sudo bash install.sh
```

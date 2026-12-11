# LinPrint 1.9.0

Version 1.9 führt die beiden Entwicklungsstände „1.8“ zusammen und ergänzt Sicherheit und Farbe.

## Zusammengeführt
- **Statusseite ohne Login** (`/status`): farbiger Balken über die ganze Breite („Alle Drucker bereit“ / „1 von 2 Druckern druckt nicht“) und eine Zeile pro Drucker mit Bild-Hinweis – Störungen zuoberst; nur Druckername und Zustand; optional Testetikett/„Fortsetzen“. Die frühere Ampel und der Vollbild-Knopf entfallen.
- **Personalisieren**: Praxisname und eigenes Logo (Einstellungen → Personalisieren & Statusseite).
- **Ansicht automatisch**: ein Drucker → einfache Ansicht mit Karte „Einrichtung“; mehrere Drucker → erweiterte Ansicht mit einklappbarer Navigation.
- **Letzte Drucke** mit „Nochmals drucken“ (10 Minuten, ohne Inhalte zu speichern).
- Statistik pro Arbeitsplatz (IP, DNS-Name, Browser, Benutzer, Stosszeiten), Zertifikatsstatus pro Browser, Supporter-Shell (`net`, `port`, `ping`, `test`, `last`, `top`, `show printer`, `update`/`downgrade`/`rollback`/`uninstall`), Ladebalken im Installer.
- Kontrast nach WCAG AA.

## Neu in 1.9
- **Petrol als Hauptfarbe** in Weboberfläche, Statusseite, Shell und Installer. Orange nur noch für Hinweise.
- **Abmeldung nach 15 Minuten ohne Bedienung**: Nur Klicks und Eingaben zählen, die automatische Aktualisierung nicht. Eine Minute vorher erscheint „Angemeldet bleiben“. Die Prüfung erfolgt auf dem Server. Einstellbar mit `sudo linprint config set security.idle_minutes 15` (0 = aus). Die Höchstdauer von 12 Stunden bleibt. Die Statusseite ist nicht betroffen.
- **Update mit Fortschritt**: Ladebalken mit allen Schritten in der Weboberfläche; `sudo linprint update` zeigt eine Statusleiste über das ganze Update. (Sichtbar ab dem Update von 1.9 auf die nächste Version.)
- **Übersetzungen eingebaut**: Nach einem Update sind Französisch, Italienisch und Englisch vollständig, auch wenn nur `linprint.py` ersetzt wird.
- **Shell-Kopf**: Der Strichcode links vom Schriftzug erscheint jetzt ab etwa 90 Zeichen Fensterbreite.
- Kleinere Korrekturen: Statuspunkt bei Störung ohne Blinken, Titel in der Farbe des Zustands, Abstand zwischen Button-Gruppen, Link zur Statusseite über die aktuelle Adresse (https).
- Neutrale Bezeichnungen (keine fremden Produktnamen).

## Handbuch
Neues Handbuch: [docs/LinPrint_Handbuch_1.9.pdf](LinPrint_Handbuch_1.9.pdf) (ersetzt das Handbuch 1.8).

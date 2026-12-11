## LinPrint 1.8.0 – Support-Konsole

### Kommandozeile
- `show printer NAME` / `printer info NAME`: Zebra-Modell, Firmware, Seriennummer, Zustand, IP, DNS-Name, MAC, URL der Drucker-Weboberfläche, Nutzung, letzter Druck, wer darauf druckt
- `last`: letzte Drucke mit Zeit, Drucker, Arbeitsplatz/PC und Fehlern; „Letzter Druck“ pro Drucker
- `top` (auch `most`, `analyse`): meistgenutzte Drucker, PCs (IP, DNS-Name, Browser), Portale, Benutzer, Stosszeiten
- `ping NAME|IP|DNS`: Ping und Druckerports (9100, 80, 443, 631, 6101)
- `test print|api|net|portal|all`: Testdruck, Druck-API wie ein Arbeitsplatz (inkl. CORS/Private-Network), Netzwerk, Online-Portal (DNS, Verbindung, Zertifikat, HTTP)
- `cert`: Gültigkeit, Adressen, Fingerabdruck und welche Browser/PCs dem Zertifikat vertrauen; `cert renew|trust|clients|export`
- `ifconfig` / `ipconfig` / `net`: Netzwerk anzeigen; `net set ip|dhcp|dns|hostname` mit automatischer Rückkehr nach 120 s ohne `net confirm`
- `port`: Ports anzeigen; `port set NAME PORT` prüft die Belegung, öffnet die Firewall und startet den Dienst neu
- `update --list|--version`, `downgrade`, `rollback`, `uninstall` (Warnung, Sicherung, Bestätigung durch Eintippen)
- Fortschrittsbalken beim Update-Download und bei der Deinstallation; Hilfe in der Konsole nach Themen gegliedert

### Weboberfläche
- Ein-Drucker-Ansicht für Praxen mit nur einem Etikettendrucker: grosse Ampel, Hilfe in Schritten bei Störungen, Testetikett/Kalibrieren/Letztes Etikett nochmals, heute gedruckt, letzter Druck, Warteschlange, wer heute druckt
- Der erste Etikettendrucker wird automatisch Standard
- Ansicht automatisch: ein Drucker → einfach (mit Karte „Einrichtung“: Druckqualität, Drucker ersetzen, Adresse ändern, Passwort, Sicherung, Updates), mehrere → erweitert
- Statistik mit Ansicht „Arbeitsplätze / PCs“: Filter nach Drucker und Zeitraum, Suche, IP, DNS-Name, Browser, Portal, Benutzer, Zuordnen per Klick
- Stosszeiten pro Stunde
- Karte „HTTPS-Zertifikat & Browser“ und Download des Zertifikats unter `/linprint.crt`
- Navigation links mit aufklappbaren Gruppen (nur in der erweiterten Ansicht auf breiten Bildschirmen)

### Konsole bei nur einem Drucker
- Druckername darf fehlen: `show printer`, `printer info|test|ping`, `ping`

### Installer
- Fortschrittsbalken in Prozent in der untersten Zeile, beim Paketdownload mit Zwischenschritten
- `uninstall.sh` verwendet die neue Deinstallation

### Sonstiges
- Neutrale Bezeichnungen: keine Namen fremder Produkte mehr, stattdessen „Befundportal“
- Druck-API nimmt optional einen Benutzer an (`user` oder Header `X-User`)

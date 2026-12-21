# LinPrint 2.1.1 – Linux (Vorabversion) und Windows-Teil (Vorschau)

Vorabversion für den Test-Kanal. Sie wird nach dem Heimtest als stabile Version freigegeben.
Ab dieser Version steht bei jedem Punkt, für welche Plattform er gilt: **[Linux]**, **[Windows]** oder **[beide]**.

## Rollenwechsel – sicher erkannt
- **[beide]** **Klappe sicher bemerkt:** Ist ein Zebra mit Rollen-Erkennung eingerichtet, fragt LinPrint seinen Zustand alle **5 s** ab (vorher 30 s). Ein schneller Wechsel – Klappe auf, Rolle rein, Klappe zu – ging vorher unter.
- **[beide]** **Nach dem Schliessen der Klappe wird gemessen:** Misst der Zebra beim Schliessen nicht selbst, kalibriert LinPrint einmal (1–3 Etiketten Vorschub). Danach liest LinPrint die Länge zweimal und übernimmt das Format bzw. zeigt den Vorschlag.
- **[beide]** **Von klein auf gross:** Vorher meldete der Zebra ohne Messung die Länge aus dem letzten Auftrag – eine grössere Rolle nach einer kleinen fiel so nicht auf. Jetzt wird immer gemessen.
- **[beide]** **Aufträge warten kurz:** Kommt während des Messens ein Auftrag, wartet er (höchstens 25 s) und wird mit dem neuen Format gedruckt statt mit dem alten.
- **[beide]** Schalter wie bisher: `printers.calibrate_on_roll`, `printers.roll_catalog`. Beide aus = Abfrage wie bisher alle 30 s.

## Update
- **[beide]** **„Was ist neu“ für die installierte Version:** Weboberfläche → Update zeigt immer, was die installierte Version gebracht hat (Kurzliste und – sobald die Versionsliste geladen ist – die Release Notes von GitHub), nicht nur bei einem verfügbaren Update.
- **[beide]** **Kein Update, wenn nur die Nummer neu ist:** Jedes Release enthält neu `linprint.py.codesha256`, eine Prüfsumme ohne die Versionszeile. Ist sie gleich wie bei der installierten Datei (z. B. ein Release, das nur Windows betrifft), bietet LinPrint kein Update an – Raspberry Pis werden nicht unnötig neu gestartet. Ältere Releases ohne diese Datei werden wie bisher angeboten.
- **[beide]** `tools/build.py --compare` vergleicht ebenfalls ohne Versionszeile („Linux unverändert“ heisst jetzt wirklich: nur die Nummer ist neu).

## Windows-Teil (Vorschau, noch nicht als Download)
- **[Windows]** Pfade unter `C:\ProgramData\LinPrint` (Einstellungen, Logs, Zertifikate).
- **[Windows]** **Dienst** „LinPrint“ über einen Dienst-Wrapper (WinSW, `bin\linprint-service.exe`): Autostart, Neustart bei Absturz, `linprint service install|uninstall|start|stop|restart|status`, Neustart aus der Weboberfläche.
- **[Windows]** **Windows-Drucker statt CUPS:** Büro-/Dokumentdrucker sind die in Windows eingerichteten Drucker (Anzeige, Standard, Status). PDF-Druck über SumatraPDF (kommt mit dem Installer). „Gedruckte Aufträge behalten“ wird von `linprint repair` ausgeschaltet.
- **[Windows]** **USB-Zebra über den Windows-Spooler:** Zebra mit ZDesigner-Treiber einrichten, LinPrint schickt ZPL als RAW-Auftrag. Status und Format lesen geht nur per Netzwerk (TCP 9100).
- **[Windows]** **Firewall:** eine Regel „LinPrint“ für alle Ports, nur im privaten und Domänen-Netz.
- **[Windows]** Netzwerk wird nur angezeigt (IP-Einstellung in Windows), keine geplante Wartung (Windows Update bzw. RMM).
- Installer (.msi/Inno Setup), Tray-Symbol und Hilfsprogramme folgen in **2.1.2**.

## Für Entwickler
- **[beide]** Neue Bauzeile `#@plattform DATEI`: holt die Datei aus `src/plattform/linux/` bzw. `src/plattform/windows/` genau an diese Stelle. Linux-Stellen aus dem gemeinsamen Code (Pfade, Rechte/systemd, CUPS, USB, Druckersuche, Dienst/Firewall, Wartung, Netzwerk) liegen jetzt dort. Der Umbau selbst hat `linprint.py` Byte für Byte nicht verändert.
- **[Linux]** Gemeinsame Teile, die bisher in `plattform/linux/` steckten (Konfiguration, Zebra-Befehle, Meldungen …), liegen jetzt in `cli/wartung.py` und `core/alarme.py`.

## Installation (Test-Kanal)

**Bestehende Installation:** Weboberfläche → **Update** → Kanal **Test** → **Jetzt aktualisieren**.

**Neuinstallation (Debian-Paket):**
```bash
wget https://github.com/LinPrint/LinPrint/releases/download/v2.1.1/linprint_2.1.1_all.deb
sudo apt install -y ./linprint_2.1.1_all.deb
```

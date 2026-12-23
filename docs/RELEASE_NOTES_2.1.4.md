# LinPrint 2.1.4 – Windows (Vorschau)

Erste Windows-Version zum Testen. **Für den Raspberry Pi ändert sich nichts:** Die Linux-Datei ist gleich wie in 2.1.3, darum bietet LinPrint dort kein Update an.

## Installation unter Windows
- **[Windows]** **`LinPrint-2.1.4-x64.msi`** für Windows 10, Windows 11 und Windows Server ab 2016 (64 Bit). Doppelklick, dann „Einfach“ (empfohlen) oder „Erweitert“ (Ordner, Tray-Symbol, Startmenü, Handbücher).
- **[Windows]** **Alles dabei:** Python, PDF- und SVG-Umwandlung und OpenSSL sind enthalten, es muss nichts vorinstalliert sein.
- **[Windows]** **Benutzername und Passwort** stehen nach der Installation im Startmenü unter „LinPrint Zugangsdaten anzeigen“ (Administratorrechte nötig).
- **[Windows]** Still installieren (RMM/GPO): `msiexec /i LinPrint-2.1.4-x64.msi /qn`
- **[Windows]** **SmartScreen-Warnung:** Die Datei ist noch nicht signiert. Windows zeigt „Der Computer wurde durch Windows geschützt“ → „Weitere Informationen“ → „Trotzdem ausführen“.

## Was die Windows-Version kann
- **[Windows]** **Dienst „LinPrint Druckdienst“** mit Autostart, startet nach einem Absturz selbst neu. Die Firewall-Regel „LinPrint“ gilt nur für private und Domänen-Netze.
- **[Windows]** **Tray-Symbol** neben der Uhr: Zustand, Statusseite, Weboberfläche, Testdruck, Fernwartung, Infos kopieren, Zugangsdaten, Dienst neu starten. Ausschalten: Weboberfläche → Funktionen → Tray-Symbol.
- **[Windows]** **Zebra per Netzwerk** wie am Raspberry Pi: Status, Rollenerkennung, Vorschlag für das Format.
- **[Windows]** **Zebra per USB** über den ZDesigner-Treiber: nur drucken. Status, Rollenwechsel und Format kann LinPrint darüber nicht lesen.
- **[Windows]** **Büro-Drucker:** die in Windows für alle Benutzer eingerichteten Drucker. PDFs gehen direkt aus dem Arbeitsspeicher an den Drucker, LinPrint legt dafür keine Datei an.
- **[Windows]** **Update in der Weboberfläche** wie am Pi: Sicherung vorher, Selbsttest danach, automatisches Rollback. Neue Hilfsprogramme kommen mit einer neuen .msi, einfach darüber installieren.
- **[Windows]** **Rechte:** Einstellungen und Schlüssel in `C:\\ProgramData\\LinPrint` sind nur für SYSTEM und Administratoren lesbar.
- **[Windows]** Deinstallieren über Einstellungen → Apps. Einstellungen und Statistik bleiben in `C:\\ProgramData\\LinPrint`.

## Bekannte Grenzen der Vorschau
- **[Windows]** Netzwerkdrucker, die nur für einen einzelnen Benutzer verbunden sind, sieht der Dienst nicht. Den Drucker für alle Benutzer einrichten.
- **[Windows]** Einige Texte in der Weboberfläche nennen noch „CUPS“ oder „sudo“. Unter Windows heisst es in der Eingabeaufforderung (als Administrator) einfach `linprint …`.
- **[Windows]** IP-Adresse und Systemupdates stellt man in Windows ein, nicht in LinPrint.

## Für Entwickler
- **[beide]** Der Installer wird auf GitHub gebaut und auf einem echten Windows geprüft (`packaging/windows/`, Workflow „Windows“): installieren, drucken, Absturz, Rollback, aktualisieren, entfernen.

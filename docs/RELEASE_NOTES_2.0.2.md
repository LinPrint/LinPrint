# LinPrint 2.0.2 – Linux

Grösstes Update seit 2.0: einfacher für die Praxis, sicherer im Betrieb, vollständig per Shell und RMM bedienbar.
Danach gilt ein Funktionsstopp: 2.0.3 bringt nur noch optische Anpassungen und Fehlerbehebungen, 2.1 die Aufteilung in Module.

## Bedienung
- **Navigation links:** ein Klick zeigt genau diese Seite, Kategorien auf- und zuklappbar, Badges bei Störungen, unten links die Version (öffnet „Info“).
- **„Vereinfacht | Erweitert“** oben rechts, **Grau-Modus** (Standard bei Neuinstallationen), **Info-Seite** mit Gerät, Zertifikat, Support und „Infos kopieren“.
- **Glocke** mit allen Problemen, Hinweisen und Infos – einzeln löschbar.
- **Statusseite als Startseite** mit Knopf „Anmelden“, Support-Kontakt, Fernwartungs-Link und Hinweis (ein/aus, Enddatum, Mustertexte).
- **Seite „Funktionen“:** alle Schalter an einem Ort. **Jede Änderung mit Bestätigungsfenster**, riskante Aktionen rot, Neustart nur nach Eintippen von `restart`.
- **Web-Konsole „>_“** (nur LinPrint-Befehle, Passwort beim Öffnen, Zeitlimit, Audit-Log). **Neustart** von LinPrint oder des Geräts in Web und Shell.
- **Logs** aufklappbar, die letzten 25, Export als CSV bzw. Datei. **„Was ist neu“** nach jedem Update. Textfelder mit „×“.
- Übersetzungen Englisch, Französisch, Italienisch für alle neuen Texte.

## Drucken
- **Büro-/Dokumentdrucker per Schalter** (CUPS standardmässig aus bei Neuinstallationen; bleibt an, wo CUPS schon genutzt wird). **CUPS aus dem Browser installierbar** (feste Paketliste, Fortschritt, läuft im Hintergrund weiter) – `sudo linprint cups on|off [--purge]`.
- **HP und Brother** werden bei der Suche als Büro-Vorschlag mit kurzem Namen erkannt (`HP_OJ_8025`, `Brother_HL-L2350`); `linprint add-cups 192.168.1.40`.
- **Schonende Hintergrundsuche** (nur eigenes Netz, pausiert beim Drucken) meldet neue Drucker in der Glocke.
- **Etiketten und Seiten getrennt gezählt.** Drucker in der Shell per IP, Hostname oder Namensanfang ansprechbar.
- **Fehlergrund** in „Letzte Drucke“ in einfachen Worten. Drucker entfernen auch in der vereinfachten Ansicht (mit Warnfenster).
- „Nachdrucken bei Druckerausfall“ ist jetzt **standardmässig aus** (auch nach dem Update; Hinweis in der Glocke). Eingeschaltet wartet ein Auftrag höchstens 5 Minuten.

## Arbeitsplätze und PCs
- **PCs werden erkannt** an MAC-Adresse (Router-MAC wird ignoriert), DNS-, NetBIOS- oder mDNS-Name oder URL-ID (`?pc=EMPFANG1`). **Ein zugeordneter Arbeitsplatz folgt dem PC**, auch bei neuer IP.
- PC-Liste mit Name (direkt umbenennen), IP, MAC, Browser, Drucken, Zertifikat-Vertrauen; ignorieren, entfernen – `linprint pc`.
- **Support-Ticket per E-Mail**, vorausgefüllt aus den Praxis-Stammdaten, mit Vorschau – `linprint ticket`.

## Sicherheit und Betrieb
- **Updates abgesichert:** automatische Sicherung vor jedem Update/Downgrade/Rollback (die letzten 3 in `/opt/linprint/backups`), Verlauf „von → nach“, **Selbsttest der neuen Version und automatisches Zurückrollen** (auch wenn sie gar nicht startet), Rückfrage [j/N] in der Shell (`--yes` für RMM), Warnung vor verlorenen Aufträgen.
- **Update-Kanal** stabil/test. **Uhrzeit-Prüfung** (NTP, GitHub, Browser).
- **Gehärteter Modus** und **Sicherheitscheck** (inkl. DHCP-Hinweis).
- **Eigene Zertifizierungsstelle** mit Name Constraints – gilt nur für dieses Gerät; einmal verteilen (Seite `/zertifikat` ohne Login, PowerShell, RMM, GPO), Erneuerung automatisch. Umstellung nur per Knopf bzw. `sudo linprint cert ca`.
- **Browser-Prüfung „Lokaler Netzwerkzugriff“** (Chrome/Edge ab 142) mit Richtlinie als .reg.
- **Überwachung:** NinjaOne, Action1, Checkmk, Uptime Kuma – je ein Schalter, Standard aus (an, wenn der Agent gefunden wird); `linprint rmm status` (Exit 0/1/2). Stabile API unter `/api/v1/…`.
- **Alles auch per Shell** – für jede Änderung in der Weboberfläche gibt es einen Befehl (automatisch getestet).

## Raspberry Pi
- **Image für Pi 4 und Pi 5** (`packaging/pi-image/build-image.sh`) mit Ordner `linprint-firstboot/` auf der Boot-Partition: Anleitung, Admin-Konto, eigene RMM-Skripte.
- **IP-Einrichtung** per Datei `linprint-netz.txt` auf der SD-Karte, in der Weboberfläche oder in der Shell – jeweils mit **automatischer Rückkehr nach 2 Minuten**, wenn nicht bestätigt bzw. das Gateway nicht antwortet.
- Notausgang: leere Datei `linprint-web-an` auf der Boot-Partition schaltet die Weboberfläche wieder ein.

## Paket
- `linprint_2.0.2_all.deb` und `.sha256` im Release. Das Paket sichert vor dem Update (preinst) und prüft danach die neue Version.

## Hinweise zum Update
- Von 1.9.x, 2.0.0 oder 2.0.1: Weboberfläche → Update, `sudo linprint update` oder `sudo apt install ./linprint_2.0.2_all.deb`.
- Bestehende Installationen behalten ihr Verhalten (Farbe, Statusseiten-Aktionen, CUPS, `/health`) – ausser „Nachdrucken“, das bewusst ausgeschaltet wird.
- Für CUPS-Installation, IP-Änderung und Geräte-Neustart aus dem Browser einmalig `sudo linprint service install` (macht das .deb automatisch).
- Zurück: `sudo linprint rollback` oder Sicherung aus `/opt/linprint/backups` mit `sudo linprint backup restore …`.

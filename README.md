<div align="center">

```
 _    _      ___     _     _
| |  (_)_ _ | _ \_ _(_)_ _| |_
| |__| | ' \|  _/ '_| | ' \  _|
|____|_|_||_|_| |_| |_|_||_\__|
```

**Der Druckdienst für Zebra-Etikettendrucker in der Arztpraxis – auf dem Raspberry Pi, 24/7, ohne Cloud**

Zebra ZD410 · ZD411 · ZD421 · ZD621 · ZT · GK/GX · PDF · SVG · ZPL · HTTPS-API · Weboberfläche · Shell · 4 Sprachen

*by Adrian Meier*

📘 **[Handbuch für IT-Dienstleister (PDF)](docs/LinPrint_Handbuch_IT_2.1.5.pdf)** · **[Praxis-Handbuch (PDF)](docs/LinPrint_Praxis-Handbuch_2.1.5.pdf)** · **[Installation Pi (PDF)](docs/LinPrint_Installation_Pi_2.1.5.pdf)** · **[Release-Notizen 2.1.5](docs/RELEASE_NOTES_2.1.5.md)**

🔒 [Datenschutz](docs/DATENSCHUTZ.md) · ⚖️ [Rechtliche Hinweise](docs/RECHTLICHES.md)

<img src="docs/img/209-uebersicht.jpg" alt="LinPrint Weboberfläche – Übersicht" width="820">

</div>

---

## Auf einen Blick

Die Praxissoftware oder das Befundportal schickt Etiketten und Dokumente per HTTPS an LinPrint. LinPrint druckt sie auf dem richtigen Zebra – im Netzwerk oder per USB, PDF/SVG automatisch in ZPL umgewandelt. Ein Raspberry Pi, ein Programm, keine Cloud.

| | |
|---|---|
| 🖨️ **Drucken** | HTTPS-API für PDF, SVG und ZPL · Drucker pro Arbeitsplatz · Warteschlange bei Ausfällen · Statusprüfung vor jedem Druck · Erneut drucken · Vorschau |
| 🦓 **Drucker** | Suche im Netz und per USB · Live-Status (Papier, Deckel, Pause) · Kalibrieren, Dichte, Geschwindigkeit · Drucker mit Problem rot markiert · CUPS für Bürodrucker |
| 🔐 **Sicherheit** | Login mit **Zwei-Faktor-Anmeldung (2FA)** · HTTPS · IP-Freigabe für die Druck-API · Abmeldung bei Inaktivität · Audit-Log |
| 🛠️ **Wartung** | Systemupdate und Neustart nach Plan (z. B. So 02:00) · nie während gedruckt wird · Speicherplatz-Check · Update von LinPrint per Knopfdruck · Sicherung für Hardwaretausch |
| 🚦 **Statusseite** | Ohne Login für Empfang oder Tablet · Hinweis mit Zeitraum von–bis · „Betreut von“ mit Fernwartung · Total gedruckt |
| 🔄 **Plug & Play** | Rollenwechsel ohne „Fortsetzen“ · neue Rolle wird erkannt, Format mit einem Klick übernehmen · Etiketten passen sich selbst an |
| 🔔 **Überwachung** | E-Mail und Webhook (Teams, Slack, ntfy) · `/health` für Checkmk, Uptime Kuma, RMM · `linprint doctor` |
| 🏥 **Praxis** | Stammdaten mit Ärzten, GLN/ZSR-Prüfung und Logo · einfache Ansicht für das Praxisteam, erweiterte für die IT |
| 💻 **Shell** | Alles auch per `linprint …` – inkl. 2FA mit QR-Code im Terminal und Support-Konsole |

**Datenschutz-Grundsätze**

- Keine Daten verlassen das Gerät, ohne dass es eingeschaltet wurde – keine Cloud, kein Tracking.
- Keine Patientendaten oder Druckinhalte in Logs, Tickets oder Diagnosen; Inhalte nur kurz im Arbeitsspeicher.
- 2FA-Geheimnisse und Passwörter nie in Logs, Sicherungen oder Tickets.
- Ein Python-Programm, nur Standardbibliothek, läuft als unprivilegierter Benutzer.

---

## Download & Installation

Auf dem Raspberry Pi (Raspberry Pi OS, Debian oder Ubuntu) per SSH:

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/LinPrint/LinPrint.git
cd LinPrint
sudo bash install.sh
```

Der Installer fragt nach **Standard** (empfohlen, keine weiteren Fragen) oder **Erweitert** und zeigt am Ende
die Adresse der Weboberfläche und das Admin-Passwort.

**Als Debian-Paket** (ab 2.0, z.B. für NinjaOne – ohne Fragen, Zugangsdaten in `/root/linprint-zugang.txt`):

```bash
wget https://github.com/LinPrint/LinPrint/releases/latest/download/linprint_2.0.11_all.deb
sudo apt install -y ./linprint_2.0.11_all.deb
# ohne Weboberfläche (Headless):  sudo LINPRINT_WEB=off apt install -y ./linprint_2.0.11_all.deb
```

**Ohne git** (ZIP von GitHub):

```bash
wget -O linprint.zip https://github.com/LinPrint/LinPrint/archive/refs/heads/main.zip
sudo apt install -y unzip && unzip linprint.zip && cd LinPrint-main
sudo bash install.sh
```

**Update** einer bestehenden Installation:

```bash
sudo linprint update            # neueste Version von GitHub (Release)
# oder aus dem geklonten Ordner:
cd ~/LinPrint && git pull && sudo bash update.sh
```

**Danach:** `linprint` öffnet die Konsole (Status, Systemübersicht, Befehle; `exit` beendet),
die Weboberfläche läuft unter `https://<pi>.local:33601`.

---

<details>
<summary><b>Inhalt</b></summary>

- [Auf einen Blick](#auf-einen-blick)
- [Neu in 2.1.6](#neu-in-216)
- [Neu in 2.1.5](#neu-in-215)
- [Neu in 2.1.4 (Windows-Vorschau)](#neu-in-214-windows-vorschau)
- [Neu in 2.1.3](#neu-in-213)
- [Neu in 2.1.2](#neu-in-212)
- [Neu in 2.1.1](#neu-in-211)
- [Neu in 2.1.0](#neu-in-210)
- [Neu in 2.0.11](#neu-in-2011)
- [Neu in 2.0.10 – erste stabile Version](#neu-in-2010--erste-stabile-version)
- [LinPrint für Windows (Vorschau)](#linprint-für-windows-vorschau)
- [Neu in 2.0.8](#neu-in-208)
- [Was ist LinPrint?](#was-ist-linprint)
- [Funktionen](#funktionen)
- [Unterstützte Drucker](#unterstützte-drucker)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Erste Schritte](#erste-schritte)
- [Weboberfläche](#weboberfläche)
- [Login & Admin-Konto](#login--admin-konto)
- [Kommandozeile (`linprint --help`)](#kommandozeile)
- [Konfiguration](#konfiguration)
- [Druck-API](#druck-api)
- [Einbindung in die Praxissoftware](#einbindung-in-die-praxissoftware)
- [Betrieb auf dem Raspberry Pi](#betrieb-auf-dem-raspberry-pi)
- [Sicherheit & Datenschutz](#sicherheit--datenschutz)
- [Update & Deinstallation](#update--deinstallation)
- [Weboberfläche abschalten (Headless)](#weboberfläche-abschalten-headless)
- [Praxis-Stammdaten](#praxis-stammdaten)
- [Fehlerbehebung](#fehlerbehebung)
- [Projektaufbau](#projektaufbau)
- [Credits & Lizenz](#credits--lizenz)
- [Rechtliche Hinweise](docs/RECHTLICHES.md)

</details>

---

## Neu in 2.1.6

Details in den [Release-Notizen](docs/RELEASE_NOTES_2.1.6.md).

- **Mehrere Benutzer mit Rollen** (Administrator, Benutzer), auf Wunsch einschaltbar unter Funktionen
- **Werkseinstellung** unter Sicherung, mit Passwort und automatischer Sicherung vorher
- **Übersetzungen** Englisch, Französisch und Italienisch geprüft und ergänzt
- **Windows:** Ports im Setup wählen mit Prüfung, Installation über eine laufende Version ohne Rückfrage

## Neu in 2.1.5

Details in den [Release-Notizen](docs/RELEASE_NOTES_2.1.5.md).

- **Drucker suchen in eigenem Fenster:** Balken und Schritte wie im Installer, Treffer erscheinen sofort, mehrere Drucker auf einmal hinzufügen
- **Erste Zugangsdaten** werden nach dem Ändern des Passworts gelöscht
- **Windows:** Büro-Drucker selbst auswählen, Zugangsdaten mit Kopieren-Knöpfen, klare Update-Meldungen, Downgrade bleibt bestehen, Hinweis auf eine neue .msi

## Neu in 2.1.4 (Windows-Vorschau)

Erste Windows-Version zum Testen – Details in den [Release-Notizen](docs/RELEASE_NOTES_2.1.4.md). Am Raspberry Pi ändert sich nichts, dort wird kein Update angeboten.

- **Installer `.msi`** für Windows 10/11 (x64), alle Hilfsprogramme dabei, einfach oder erweitert
- **Windows-Dienst** mit Autostart und Neustart bei Absturz, **Tray-Symbol** mit Schnelloptionen
- **Update mit automatischem Rollback** in der Weboberfläche

## Neu in 2.1.3

Details – Details in den [Release-Notizen](docs/RELEASE_NOTES_2.1.3.md).

- **Letzte Druckaufträge auf dem Handy:** eine Zeile pro Auftrag, nach Tagen gruppiert, Einzelheiten beim Antippen
- **Statistik „Arbeitsplätze / PCs“ auf dem Handy:** übersichtliche Karten, nichts wird umgebrochen oder überlagert
- **Statusseite:** Testdrucke von dort sind in der Statistik klar beschriftet

## Neu in 2.1.2

Stabile Version – Details in den [Release-Notizen](docs/RELEASE_NOTES_2.1.2.md).

- **Neue Rolle: vorschlagen und übernehmen.** LinPrint schlägt das passende Format vor und stellt nichts mehr von selbst um. Nach einem Klick auf „Übernehmen“ kommt beim Testdruck keine Meldung mehr
- **Rolle 51 × 25 mm (880199-025D)** im Katalog
- **Letzte Druckaufträge** beginnen beim Öffnen immer mit dem neuesten

## Neu in 2.1.1

Details in den [Release-Notizen](docs/RELEASE_NOTES_2.1.1.md). Ab 2.1.1 steht bei jedem Punkt der Release-Notizen, ob er für Linux, Windows oder beide gilt.

- **Rollenwechsel sicher erkannt:** LinPrint bemerkt jedes Öffnen der Klappe (Abfrage alle 5 s), kalibriert nach dem Schliessen und misst die Rolle, bevor wieder gedruckt wird – auch beim Wechsel von einer kleinen auf eine grosse Rolle
- **Update:** „Was ist neu“ auch für die installierte Version · kein Update, wenn nur die Versionsnummer neu ist (Prüfsumme ohne Versionszeile)
- **Windows-Teil (Vorschau):** Dienst, Windows-Drucker statt CUPS, USB-Zebra über den Spooler, Firewall – Installer seit 2.1.4. Am Pi ändert sich dadurch nichts

## Neu in 2.1.0

Stabile Version – Details in den [Release-Notizen](docs/RELEASE_NOTES_2.1.0.md).

- **Neue Rolle selbst erkannt:** Rollenkatalog für ZD410/ZD411 (Standard 57 × 32 mm, 800262-125). Passt die gemessene Länge zu einer Rolle, schlägt LinPrint das Format vor (seit 2.1.2 immer mit Klick auf „Übernehmen“); unbekannte Rollen lernt es nach dem ersten „Übernehmen“
- **Etikett mittig** auf der Rolle, links höchstens 3 mm Abstand
- **JPG und GIF** drucken · SVG-Renderer austauschbar (Vorbereitung Windows)
- **Datenschutz:** Umwandlung nur im Arbeitsspeicher, CUPS bewahrt keine Dokumente mehr auf, neutraler Auftragsname
- **Warnung**, wenn Aufträge vom Befundportal mehrmals fehlschlagen oder in neuer Form ankommen
- **Versionen wählen:** im stabilen Kanal nur stabile Versionen, im Test-Kanal alle
- Code aufgeteilt in `src/` – Linux und Windows getrennt, ausgeliefert wird weiterhin eine Datei

## Neu in 2.0.11

Kurzfassung – Details in den [Release-Notizen](docs/RELEASE_NOTES_2.0.11.md).

- **Neue Rolle erkannt:** nach dem Rollenwechsel misst LinPrint die Etikettenlänge und schlägt das passende Format vor – **„Übernehmen“ mit einem Klick** (Glocke, Drucker, vereinfachte Ansicht)
- **Bis dahin passt LinPrint jeden Auftrag selbst an** die eingelegte Rolle an – verkleinert und mittig, nie vergrössert, neu auch für PDF
- Misst der Zebra beim Schliessen der Klappe nicht selbst, kalibriert LinPrint einmal

## Neu in 2.0.10 – erste stabile Version

Kurzfassung – alle Details in den [Release-Notizen](docs/RELEASE_NOTES_2.0.10.md).

- **Rollenwechsel ohne Eingriff:** Klappe auf, neue Rolle, Klappe zu – LinPrint druckt von selbst weiter, kein „Fortsetzen“ mehr
- **Kleinere Etiketten** werden automatisch verkleinert und mittig gesetzt
- **Schneller:** der Druckerstatus kommt aus dem Hintergrund, die Weboberfläche wartet nicht mehr auf den Zebra
- **Statistik:** heute im Vergleich zu gestern zur gleichen Uhrzeit, Gesamt mit LinPrint, Zurücksetzen, Export mit Zebra-Metern · Total auf der Statusseite
- **Arbeitsplätze per PC-Liste** – die Zuordnung folgt dem PC auch bei DHCP (MAC/Rechnername)
- **Sicherheit:** Schalter direkt im Sicherheitscheck · **Letzte Drucke:** Vorschau, Erneut drucken, Anderer Drucker
- **Ersteinrichtung:** Druck-API-Adresse zum Kopieren in der Glocke · **ZPL-Konsole** mit Befehlshilfe
- **Dokumente:** Handbücher 2.0.11, [Datenschutz](docs/DATENSCHUTZ.md) und [Rechtliche Hinweise](docs/RECHTLICHES.md)

### Screenshots 2.0.10 – Grau-Modus (Standard)

| Übersicht | Statistik |
|---|---|
| ![Übersicht](docs/img/209-uebersicht.jpg) | ![Statistik](docs/img/209-statistik.jpg) |
| **Etikettendrucker** | **Letzte Drucke** |
| ![Drucker](docs/img/209-drucker.jpg) | ![Letzte Drucke](docs/img/209-auftraege.jpg) |
| **Arbeitsplätze** | **PCs** |
| ![Arbeitsplätze](docs/img/209-arbeitsplaetze.jpg) | ![PCs](docs/img/209-pcs.jpg) |
| **Sicherheit mit Schaltern im Check** | **Funktionen** |
| ![Sicherheit](docs/img/209-sicherheit.jpg) | ![Funktionen](docs/img/209-funktionen.jpg) |
| **Konsole (freischwebend)** | **ZPL-/SGD-Befehle** |
| ![Konsole](docs/img/209-konsole.jpg) | ![ZPL-Befehle](docs/img/209-zpl-befehle.jpg) |
| **Statusseite** | **Statusseite: Einstellungen** |
| ![Statusseite](docs/img/209-statusseite.jpg) | ![Statusseite Einstellungen](docs/img/209-statusseite-einstellungen.jpg) |
| **Diagnose** | **Über LinPrint** |
| ![Diagnose](docs/img/209-diagnose.jpg) | ![Info](docs/img/209-info.jpg) |
| **Anmeldung** | **Meldungen (Glocke)** |
| ![Anmeldung](docs/img/209-login.jpg) | ![Meldungen](docs/img/209-meldungen.jpg) |

**Handy: Übersicht und Statusseite**

<img src="docs/img/209-mobile.jpg" alt="LinPrint auf dem Handy" width="620">

### Screenshots 2.0.10 – Hell

| Übersicht | Statistik |
|---|---|
| ![Übersicht hell](docs/img/209-uebersicht-hell.jpg) | ![Statistik hell](docs/img/209-statistik-hell.jpg) |
| **Letzte Drucke** | **Sicherheit** |
| ![Letzte Drucke hell](docs/img/209-auftraege-hell.jpg) | ![Sicherheit hell](docs/img/209-sicherheit-hell.jpg) |
| **Statusseite** | **Handy** |
| ![Statusseite hell](docs/img/209-statusseite-hell.jpg) | <img src="docs/img/209-mobile-hell.jpg" alt="Handy hell" width="400"> |

*Alle Bildschirmfotos stammen aus einer Testumgebung mit Beispieldaten – keine echten Praxis- oder Patientendaten.*

## LinPrint für Windows (Vorschau)

Für **Windows 10, Windows 11 und Windows Server ab 2016 (64 Bit)**. Zum Testen gedacht, noch nicht für den Einsatz in der Praxis.

1. `LinPrint-2.1.6-x64.msi` aus dem [Release](https://github.com/LinPrint/LinPrint/releases/tag/v2.1.6) laden und doppelklicken. Die Datei ist noch nicht signiert: bei der SmartScreen-Warnung „Weitere Informationen“ → „Trotzdem ausführen“.
2. „Einfach“ wählen und installieren. Mit „Erweitert“ lassen sich auch die Ports wählen.
3. Startmenü → **LinPrint Zugangsdaten anzeigen**, dann unter `http://localhost:33600` anmelden.
4. **Drucker suchen**, gefundene Zebra markieren und hinzufügen, oder mit der IP hinzufügen. Per USB: zuerst den ZDesigner-Treiber installieren.

| | Netzwerk | USB (ZDesigner-Treiber) |
|---|---|---|
| Drucken | ja | ja |
| Status, Störungen | ja | nein |
| Rollenwechsel erkennen, Format vorschlagen | ja | nein, Format von Hand wählen |

Befehle in der Eingabeaufforderung (als Administrator): `linprint doctor`, `linprint status`, `linprint service restart`.
Updates: in der Weboberfläche, Kanal **Test**. Meldet LinPrint „Neue .msi empfohlen“, die neue .msi einfach darüber installieren.
Einstellungen: `C:\ProgramData\LinPrint` · Entfernen: Einstellungen → Apps → LinPrint.

## Neu in 2.0.8

Kurzfassung – alle Details in den [Release-Notizen](docs/RELEASE_NOTES_2.0.8.md).

- **Zwei-Faktor-Anmeldung (2FA)** für das Admin-Konto: Authenticator-App, Notfallcodes, „Diesem Gerät vertrauen“, auf Wunsch Pflicht – auch für die Web-Konsole und in der Shell (`linprint user 2fa …`, QR-Code im Terminal)
- **Wartung:** Systemupdate und Neustart nach Plan (z. B. Sonntag 02:00), nie während gedruckt wird, mit Sicherung und Speicherplatz-Check (`linprint maintenance …`)
- **Statusseite:** Hinweis mit Zeitraum von–bis, „Betreut von“ mit Fernwartung, Handy-Ansicht aufgeräumt
- **Drucker mit Problem** überall rot · Dokumentdrucker (PDF) nie ein Etikettendrucker · CUPS deinstallieren repariert
- **Praxis:** Strasse/PLZ/Ort und Titel/Vorname/Name getrennt, Prüfung von GLN und ZSR · Logo-Upload mit Vorschau
- **Aufgeräumt:** Funktionen und Sicherheit neu sortiert, „E-Mail & Meldungen“, Notizen, PCs und Bestätigungen auf dem Handy

### Screenshots 2.0.8

| Übersicht | Drucker mit Problem |
|---|---|
| ![Übersicht](docs/img/207-uebersicht.jpg) | ![Drucker mit Problem](docs/img/207-drucker.jpg) |
| **Zwei-Faktor-Anmeldung einrichten** | **Sicherheit mit 2FA** |
| ![2FA einrichten](docs/img/207-2fa.jpg) | ![Sicherheit](docs/img/207-sicherheit.jpg) |
| **Wartung: Update & Neustart** | **Praxis** |
| ![Wartung](docs/img/207-wartung.jpg) | ![Praxis](docs/img/207-praxis.jpg) |
| **Debugging-Notizen** | **Statusseite (Handy)** |
| ![Notizen](docs/img/207-notizen.jpg) | <img src="docs/img/207-statusseite.jpg" alt="Statusseite auf dem Handy" width="300"> |
| **Druckaufträge** | **Benachrichtigungen** |
| ![Druckaufträge](docs/img/207-auftraege.jpg) | ![Benachrichtigungen](docs/img/207-meldungen.jpg) |
| **Arbeitsplätze** | **Übersicht (Handy)** |
| ![Arbeitsplätze](docs/img/207-arbeitsplaetze.jpg) | <img src="docs/img/207-mobile.jpg" alt="Übersicht auf dem Handy" width="300"> |

**Shell: `linprint status`**

<img src="docs/img/208-shell.jpg" alt="LinPrint in der Shell" width="820">

**Konsole in der Weboberfläche**

<img src="docs/img/208-konsole.jpg" alt="LinPrint-Konsole in der Weboberfläche" width="820">

**Frühere Versionen:** [Release-Notizen](docs/) · [alle Releases](https://github.com/LinPrint/LinPrint/releases)

## Was ist LinPrint?

LinPrint verwandelt einen Raspberry Pi in einen zentralen **Druckserver für Etikettendrucker**.
Gedacht ist es für Arztpraxen und ähnliche Umgebungen, in denen Etiketten (Probenröhrchen,
Patientenetiketten, Barcodes) und Dokumente aus einer Web-Applikation gedruckt werden.

Die Praxissoftware schickt den Druckauftrag (PDF, SVG oder ZPL) an die **HTTPS-API** von LinPrint.
LinPrint leitet ihn an den richtigen Zebra-Drucker weiter, im Netzwerk oder per USB. PDF und SVG
wandelt es vorher automatisch in ZPL um. Über eine **passwortgeschützte Weboberfläche**
sucht und richtet man Drucker ein, überwacht sie (Papier leer, Druckkopf offen …) und stellt sie ein.

```
 Praxissoftware (Browser)                Raspberry Pi                    Drucker
 ┌──────────────────────┐   HTTPS   ┌──────────────────────┐  TCP 9100  ┌────────────┐
 │ Etikett drucken …    │ ────────▶ │ LinPrint             │ ─────────▶ │ Zebra ZD411│
 └──────────────────────┘  :33599   │  · PDF/SVG → ZPL     │    USB     ├────────────┤
                                    │  · Weboberfläche     │ ─────────▶ │ Zebra ZD410│
 Admin (Browser)  ───── :33601 ───▶ │  · Status & Verwaltg.│   CUPS     ├────────────┤
                                    └──────────────────────┘ ─────────▶ │ Bürodrucker│
                                                                        └────────────┘
```

## Funktionen

| | |
|---|---|
| 🖨️ **Drucken** | PDF, SVG und ZPL über eine HTTP/HTTPS-API. PDF/SVG werden für Zebra-Drucker in passender Auflösung in ZPL umgewandelt |
| 🔎 **Druckersuche** | Netzwerk-Scan (Port 9100/631/515) mit SNMP-Modellerkennung, Bonjour/mDNS und USB (`/dev/usb/lp*`) – gefundene Drucker mit einem Klick hinzufügen |
| 🦓 **Zebra-Verwaltung** | Live-Status (Papier leer, Druckkopf offen, Pause, Farbband, Temperatur), Modell/Firmware/Seriennummer, automatische DPI-Erkennung, Kalibrieren, Konfigurationsetikett, Druckdichte, Geschwindigkeit, Medientyp, ZPL/SGD-Konsole |
| 🔐 **Login** | Passwortgeschützte Weboberfläche, Passwort per Befehl oder im Adminpanel änderbar, Sperre nach Fehlversuchen |
| ⚙️ **Dienst** | systemd-Dienst mit Autostart, Watchdog und automatischem Neustart, läuft als eigener, unprivilegierter Benutzer |
| 🔒 **HTTPS** | Selbstsigniertes Zertifikat wird automatisch erstellt (inkl. `hostname.local`), HTTP → HTTPS-Umleitung |
| 🧰 **Kommandozeile** | Alles auch per `linprint …` – mit ausführlicher Hilfe (`linprint --help`) |
| 🩺 **Diagnose** | `linprint doctor` prüft Dienst, Ports, Zertifikat, Rechte, Drucker und Pi-Temperatur |
| 🏢 **Optional CUPS** | Büro-/Dokumentdrucker (driverless IPP Everywhere oder mit Treiber) |
| 📥 **Warteschlange** | Ist ein Drucker kurz weg (Strom, Netzwerk, Kabel), wartet der Auftrag und wird automatisch erneut gesendet – in der richtigen Reihenfolge, nur im Arbeitsspeicher, mit Ablaufzeit |
| 🖥️ **Drucker pro Arbeitsplatz** | Jeder PC druckt auf „seinen“ Drucker, erkannt an der IP-Adresse – per Weboberfläche oder `linprint station` |
| 📊 **Statistik** | Gedruckte Etiketten pro Drucker und Tag, Druckkopf-Laufleistung direkt aus dem Zebra (seit Einbau/Reinigung); ab 1.8 auch **pro Arbeitsplatz/PC** (IP, DNS-Name, Browser, Portal, Benutzer) und Stosszeiten |
| 🧑‍🔧 **Support-Konsole** | `show printer`, `last`, `top`, `ping`, `ifconfig`, `test api/net/portal`, `cert` – alles für den Support ohne Weboberfläche; Netzwerk (IP/DHCP/DNS/Hostname) und Ports mit Sicherheitsnetz änderbar |
| 💾 **Sicherung** | Einstellungen, Drucker, Arbeitsplätze und Zertifikat als eine (optional verschlüsselte) Datei – für Hardwaretausch |
| ⬆️ **Update per Knopfdruck** | Hinweis, wenn auf GitHub eine neue Version liegt; Installation mit Prüfsummenkontrolle und Fortschrittsbalken; Downgrade, Rollback und Deinstallation mit Warnung |
| 🔁 **Erneut drucken** | Letzte Aufträge auf demselben oder einem anderen Drucker nochmals drucken – Inhalte nur kurz im Arbeitsspeicher (Standard 10 Min.) |
| 👁️ **Vorschau** | PDF/SVG so ansehen, wie sie beim Zebra ankommen (Auflösung, Grösse in mm) – ohne Papier |
| 🩹 **Statusprüfung** | Vor jedem Druck wird der Zebra gefragt; „Papier leer“, „Deckel offen“ usw. stehen im Auftrag, optional hält LinPrint den Auftrag zurück |
| 🛡️ **IP-Freigabe** | Druck-API nur für die Praxis-PCs/das Praxisnetz; „Nur HTTPS“ per Klick |
| 🔔 **Benachrichtigungen** | Webhook (Teams, Slack, Discord, ntfy) oder E-Mail bei Dauerstörung, verworfenen Aufträgen und Neustart |
| ❤️ **/health** | Monitoring für Checkmk, Uptime Kuma, Action1 – ohne Patientendaten |
| 🟢 **Einfache Ansicht** | Umschalter oben: „Einfach“ zeigt einen Gesamt-Balken, eine Zeile pro Drucker (Bereit / Achtung / Druckt nicht) mit Hilfe mit Bild, heute gedruckte Etiketten, Warteschlange, letzte Drucke und „Mein letztes Etikett nochmals drucken“; „Erweitert“ alles. Voreinstellung `general.default_view` |
| 🎯 **Ein-Drucker-Ansicht** | Hat die Praxis nur einen Etikettendrucker (die meisten), zeigt die einfache Ansicht nur ihn: grosser Statuspunkt mit Zustand, Schritt-für-Schritt-Hilfe bei Störungen, Knöpfe für Testetikett, Kalibrieren und „Letztes Etikett nochmals“, heute gedruckt, letzter Druck, Warteschlange und wer heute druckt. Der erste Drucker wird automatisch Standard; in der Konsole kann der Druckername weggelassen werden (`linprint show printer`, `ping`, `printer test`) |
| 🔀 **Ansicht automatisch** | Ein Drucker → einfache Ansicht mit Karte **Einrichtung** (Druckqualität, Drucker ersetzen, Adresse ändern, Passwort, Sicherung, Updates); mehrere Drucker → erweiterte Ansicht wie bisher. Umschalten von Hand bleibt möglich und gilt, bis sich die Anzahl Drucker ändert. Immer erweitert: `sudo linprint config set general.default_view advanced` |
| 🚦 **Statusseite ohne Login** | `http://<pi>:33600/status` – farbiger Balken über die ganze Breite und eine Zeile pro Drucker (Störungen zuoberst) für ein Tablet oder einen Bildschirm am Empfang, aktualisiert sich selbst. Nur Name und Zustand, keine Inhalte oder IPs. Optional Testetikett/Fortsetzen |
| ⏱️ **Abmeldung bei Inaktivität** | Nach 15 Minuten ohne Bedienung (nur Klicks/Eingaben zählen, nicht die automatische Aktualisierung); eine Minute vorher „Angemeldet bleiben“. `security.idle_minutes` |
| 🎨 **Personalisieren** | LinPrint-Logo oben links (Weboberfläche, Login, Statusseite); optional eigenes Praxis-Logo und Praxisname |
| 💻 **Konsole** | `linprint` startet eine Konsole: Kopf und Systemübersicht (CPU, RAM, Speicher, IP, Laufzeit) einmal, danach Befehle direkt eingeben (`status`, `queue`, `sudo …`), `exit` beendet |
| 🌍 **Sprachen** | Weboberfläche auf Deutsch, Französisch, Italienisch und Englisch – umschaltbar oben rechts, auch auf der Anmeldeseite |
| 📱 **Handy & Tablet** | Weboberfläche passt sich an: auf dem Handy als Karten, alle Knöpfe erreichbar |
| 💽 **SD-Karte schonen** | Optional: Logs im Arbeitsspeicher, Statistik seltener speichern – der Installer schaltet es bei SD-Karten automatisch ein |
| 📜 **Audit-Log** | Jeder Druckauftrag (Erfolg/Fehler) und jede Admin-Änderung (Weboberfläche und `sudo linprint …`) in `audit.db` (SQLite, 365 Tage) – Weboberfläche → Logs, Filter Alle/Drucker/Admin; nur Metadaten, Passwörter maskiert |
| 🌙 **Dark Mode** | Weboberfläche hell, dunkel oder automatisch nach Systemeinstellung |
| 🎨 **Shell** | Grosser Schriftzug und Statusübersicht bei jedem Befehl und auf Wunsch beim SSH-Login |
| 📦 **Schlank** | Ein einziges Python-Programm, nur Standardbibliothek – kein `pip install` |

## Unterstützte Drucker

LinPrint spricht **ZPL II**. Damit funktioniert es grundsätzlich mit allen Zebra-Druckern, die ZPL
verstehen. Status und Einstellungen nutzen die Zebra-Befehle `~HI`, `~HS` (alle ZPL-Modelle) und
SGD (`! U1 getvar`, Link-OS-Modelle).

| Modell | Drucken | Status (Papier, Kopf …) | Einstellungen lesen (SGD) | Verbindung |
|---|:-:|:-:|:-:|---|
| **ZD410** | ✅ | ✅ | ✅ | USB, LAN/WLAN (optional) |
| **ZD411** (d / t) | ✅ | ✅ | ✅ | USB, LAN/WLAN (optional) |
| ZD420 / ZD421 | ✅ | ✅ | ✅ | USB, LAN/WLAN |
| ZD620 / ZD621 | ✅ | ✅ | ✅ | USB, LAN/WLAN |
| ZD220 / ZD230 | ✅ | ✅ | teilweise | USB, LAN (ZD230) |
| GK420 / GX420 / GX430 | ✅ | ✅ | – | USB, LAN |
| ZT230 / ZT4xx / ZT5xx / ZT6xx | ✅ | ✅ | ✅ | USB, LAN |
| ZQ5xx / ZQ6xx (mobil) | ✅ | ✅ | ✅ | WLAN |
| andere Drucker (Büro, Brother, DYMO …) | über CUPS | CUPS-Status | – | USB, LAN |

> **Hinweis:** Die Zebra-Funktionen stützen sich auf die offizielle ZPL-/SGD-Dokumentation von Zebra
> und sind mit einem simulierten Drucker getestet. Rückmeldungen zu echten Geräten sind sehr
> willkommen: bitte als Issue mit Modell, Firmware (`linprint zebra status NAME`) und Ergebnis melden.

**Auflösung:** ZD410/ZD411 gibt es mit 203 oder 300 dpi. LinPrint liest die Auflösung beim
Hinzufügen automatisch aus dem Drucker. Darauf beruht die Umrechnung von PDF/SVG auf die
richtige Etikettengrösse.

## Voraussetzungen

| | Empfehlung |
|---|---|
| Hardware | Raspberry Pi 3B+, 4 oder 5 (2 GB RAM reichen), Pi Zero 2 W für 1–2 Drucker |
| System | **Raspberry Pi OS Lite (Bookworm, 64-bit)**, alternativ Debian 11+ / Ubuntu 22.04+ |
| Speicher | microSD ab 16 GB (Markenkarte, „Endurance“/A1) oder besser USB-SSD |
| Netzwerk | LAN-Kabel empfohlen, feste IP bzw. DHCP-Reservierung |
| Software | wird vom Installer installiert: `python3`, `openssl`, `poppler-utils`, `librsvg2-bin`, `avahi-utils`, optional `cups` |

## Installation

### 1. Raspberry Pi vorbereiten

1. Mit dem **Raspberry Pi Imager** *Raspberry Pi OS Lite (64-bit)* auf die SD-Karte schreiben.
   In den Imager-Einstellungen Hostname (z.B. `linprint`), Benutzer/Passwort und **SSH** aktivieren.
2. Pi starten und per SSH verbinden:
   ```bash
   ssh pi@linprint.local
   ```
3. System aktualisieren:
   ```bash
   sudo apt update && sudo apt full-upgrade -y && sudo apt install -y git
   ```

### 2. LinPrint installieren

```bash
git clone https://github.com/LinPrint/LinPrint.git
cd LinPrint
sudo bash install.sh
```

Der Installer zeigt den LinPrint-Schriftzug, ganz unten einen Fortschrittsbalken in Prozent
(`Installation [=========>      ]  58%  (7/12)`) und fragt nach der **Installationsart**:

| Art | Was passiert |
|---|---|
| **1) Standard** | empfohlene Einstellungen, keine weiteren Fragen (zufälliges Admin-Passwort wird am Ende angezeigt) |
| **2) Erweitert** | Ordner, CUPS, HTTPS, alle Ports, TLS-Erkennung, Admin-Konto, Firewall, Druckersuche, SSH-Status, GitHub-Updates, Sprache und Protokollstufe selbst festlegen |

Danach listet er alle Einstellungen auf und arbeitet die Schritte als Checkliste ab:

```
 Installationsart:            Standard
 Installationsordner:         /opt/linprint
 Druck-API (Befundportal):          33598 (HTTP + HTTPS)
 Weboberfläche:               https :33601 · http :33600
 …
 ✓ System geprüft: Debian GNU/Linux 12 (bookworm) (arm64)
 ✓ Netzwerk verbunden: 192.168.1.10
 ✓ DNS-Auflösung funktioniert
 ✓ Paketlisten aktualisiert
 ✓ Abhängigkeiten installiert (python3, poppler, librsvg, avahi)
 ✓ Python 3.11
 ✓ LinPrint 1.4.0 nach /opt/linprint kopiert, Befehl linprint eingerichtet
 ✓ Einstellungen gespeichert (/opt/linprint/linprint.ini)
 ✓ Admin-Konto admin angelegt
 ✓ HTTPS-Zertifikat erstellt (10 Jahre gültig, mit allen IP-Adressen)
 ✓ Dienst läuft, Autostart aktiviert (systemd, Watchdog, Neustart bei Fehlern)
 ✓ Weboberfläche antwortet auf Port 33601
 ✓ Druck-API antwortet auf Port 33598
 ✓ Schriftzug und Status beim SSH-Login aktiviert
 ✓ 2 Zebra-Drucker gefunden
```

Schlägt ein Schritt fehl, zeigt der Installer **den Schritt, den Befehl und die letzten Zeilen
der Ausgabe** direkt an (statt sie zu verschlucken), dazu einen Tipp. Das vollständige Protokoll
liegt in `/var/log/linprint-install.log`.

**Installer-Optionen**

| Option | Wirkung |
|---|---|
| `--yes` | Standard-Installation ohne jede Frage |
| `--advanced` | direkt in den erweiterten Modus |
| `--verbose` | alle Ausgaben live anzeigen (Fehlersuche) |
| `--with-cups` / `--no-cups` | CUPS für Büro-/Dokumentdrucker installieren bzw. nicht |
| `--no-web` / `--with-web` | ohne Weboberfläche (Headless) bzw. mit, ohne nachzufragen |

Ab 2.0 installiert `install.sh` LinPrint intern als **Debian-Paket** `linprint` (gebaut aus dem
Download-Ordner mit `packaging/build-deb.sh`, oder ein fertiges `linprint_VERSION_all.deb` daneben).
Damit kennt `apt` LinPrint: `apt show linprint`, `sudo apt remove linprint` (Einstellungen bleiben),
`sudo apt purge linprint` (alles weg). Bestehende Installationen werden beim Update übernommen –
Konto, Drucker, Zertifikat und Einstellungen bleiben.

| Datei/Ordner | Inhalt |
|---|---|
| `/opt/linprint/linprint.py`, `README.md`, `config/i18n/` | Programm (gehört dem Paket) |
| `/opt/linprint/linprint.ini`, `config/`, `logs/`, `stats.json`, `audit.db` | Einstellungen und Daten (bleiben bei `apt remove`) |
| `/usr/bin/linprint` | Befehl |
| `/etc/systemd/system/linprint.service` | Dienst (von `postinst` eingerichtet) |

Der Einrichtungsassistent lässt sich jederzeit erneut starten: `sudo linprint setup`
(mit `--advanced` zusätzlich Ports und Protokolle).

## Erste Schritte

1. **Weboberfläche öffnen:** `https://linprint.local:33601` (oder `https://<IP>:33601`).
   Beim ersten Aufruf warnt der Browser vor dem selbstsignierten Zertifikat. Siehe
   [Zertifikat verteilen](#zertifikat-auf-den-arbeitsplätzen-verteilen).
2. **Anmelden** mit dem bei der Installation gewählten Konto.
3. **Drucker suchen** → bei einem gefundenen Zebra auf **Hinzufügen…** klicken.
4. Beim Drucker auf **Verwalten** → **Kalibrieren**, danach **Testetikett**.
5. **Standard-Etikettendrucker** festlegen.
6. In der Praxissoftware die **Druck-API** eintragen (siehe [Einbindung](#einbindung-in-die-praxissoftware)).

## Weboberfläche

| Bereich | Inhalt |
|---|---|
| **Standarddrucker** | Etikettendrucker (ZPL/SVG) und Dokumentdrucker (PDF) für Aufträge ohne Druckerangabe |
| **Zebra- und Etikettendrucker** | Alle direkt verbundenen Drucker mit Live-Status · *Verwalten* · *Testetikett* · *Entfernen* |
| **Verwalten** (pro Zebra) | Modell, Firmware, Seriennummer, Auflösung, Druckdichte, Geschwindigkeit, gedruckte Länge · Aktionen: Kalibrieren, Vorschub, Konfig-Etikett, Pause/Fortsetzen, Aufträge löschen, Neustart · Einstellungen dauerhaft im Drucker speichern · ZPL/SGD-Konsole |
| **Drucker suchen** | Netzwerk + USB durchsuchen, einzelne IP prüfen, manuell hinzufügen |
| **Büro-/Dokumentdrucker** | CUPS-Warteschlangen (falls installiert) |
| **Warteschlange** | erscheint nur, wenn Aufträge warten · *Jetzt senden* · *Umleiten an…* (anderer Drucker) · *Löschen* |
| **Arbeitsplätze** | PC (IP/Netz/Hostname) → Etiketten- und Dokumentdrucker · zuletzt gesehene PCs mit *Zuordnen…* |
| **Statistik** | Etiketten heute / 7 / 30 Tage / gesamt, Verlauf 14 Tage, Druckkopf-Zähler · *Reinigung erfasst* · *Neuer Druckkopf* |
| **Letzte Druckaufträge** | Zeit, Typ, Drucker, PC, Ergebnis (ohne Druckinhalte) |
| **Sicherung** | Sicherung herunterladen (optional mit Passwort) · Wiederherstellen |
| **Update** | installierte/neueste Version, Änderungen, *Jetzt aktualisieren* mit Ladebalken und allen Schritten · *Bestimmte Version installieren* (Zwischenversion oder Downgrade) |
| **◐ Auto / ☀ Hell / ☾ Dunkel** | Darstellung (Knopf oben rechts, wird im Browser gemerkt) |
| **Diagnose** | gleiche Prüfungen wie `linprint doctor` |
| **Log** | die letzten 300 Logzeilen |
| **Konto** | Benutzername und Passwort ändern |
| **Personalisieren & Statusseite** | Praxisname, eigenes Logo (PNG/JPG/WebP/SVG, max. 512 KB), Statusseite und ihre Knöpfe ein/aus |

**Statusseite ohne Login:** `http://<pi>.local:33600/status` (auch über HTTP, damit Tablets keine Zertifikatswarnung zeigen).
Sie zeigt oben einen farbigen Balken („Alle Drucker bereit“ bzw. „1 von 2 Druckern druckt nicht“) und darunter eine Zeile
pro Drucker mit Zustand und Hilfe-Bild – Störungen zuoberst – und aktualisiert sich alle 10 Sekunden. Erlaubt sind höchstens *Testetikett* und *Fortsetzen* (eine Aktion pro Gerät alle 5 s, im Audit-Log als
`status:<IP>`). Ausschalten: `sudo linprint config set general.status_page false`.

## Login & Admin-Konto

Die Weboberfläche ist immer durch einen Login geschützt. Die Druck-API ist davon getrennt, damit
die Praxissoftware ohne Anmeldung drucken kann (optional mit [API-Token](#sicherheit--datenschutz)).

| Aktion | Wie |
|---|---|
| Konto bei der Installation festlegen | Schritt 1 des Installers |
| Passwort per Befehl setzen | `sudo linprint passwd` |
| Anderen Benutzernamen | `sudo linprint passwd --user praxis` |
| Ohne Eingabe (Skripte) | `echo 'NeuesPasswort' \| sudo linprint passwd --user admin --password-stdin` |
| Im Adminpanel ändern | Weboberfläche → **Konto** (aktuelles Passwort nötig) |
| Passwort vergessen | per SSH: `sudo linprint passwd` |
| Login-Dauer | `sudo linprint config set security.session_hours 8` |

- Passwörter werden mit PBKDF2-SHA256 (200 000 Runden) gespeichert, nie im Klartext.
- Nach einer Passwortänderung werden **alle** bestehenden Anmeldungen ungültig.
- Nach **5 Fehlversuchen** ist die IP-Adresse für 5 Minuten gesperrt. Fehlversuche stehen im Log.
- Die Weboberfläche leitet automatisch von HTTP auf HTTPS um.

## Kommandozeile

Alle Funktionen gibt es auch als Befehl. Hilfe:

```bash
linprint --help            # Übersicht mit Beispielen
linprint help zebra        # Hilfe zu einem Befehl
linprint zebra --help      # dasselbe
```

### Übersicht

| Befehl | Beschreibung |
|---|---|
| `sudo linprint setup [--advanced] [--yes]` | Einrichtungsassistent |
| `linprint doctor` | Installation und Drucker prüfen |
| `sudo linprint passwd [--user NAME] [--password-stdin] [--disable]` | Admin-Konto setzen |
| `linprint discover [-i] [--subnet NETZ] [--no-scan]` | Drucker suchen (`-i` = direkt hinzufügen) |
| `linprint probe IP[:PORT]` | Einzelne Adresse prüfen |
| `linprint printers` | Eingerichtete Drucker mit Status |
| `linprint add-printer NAME ADRESSE [--dpi auto\|203\|300] [--language zpl\|passthrough] [--default]` | Zebra hinzufügen; ADRESSE = `IP`, `IP:PORT` oder `/dev/usb/lp0` |
| `linprint remove-printer NAME` | Drucker entfernen |
| `linprint default [--label NAME] [--document NAME]` | Standarddrucker anzeigen/setzen |
| `linprint zebra AKTION NAME` | Zebra verwalten (siehe unten) |
| `linprint test print NAME` · `test --printer NAME [--type zpl\|pdf] [--file DATEI]` | Testdruck |
| `linprint test api\|net\|portal [URL]\|all` | Druck-API, Netzwerk, Online-Portal testen |
| `linprint show printer NAME\|last\|most\|clients\|cert\|net\|ports\|system` | Support-Übersicht |
| `linprint printer info\|ping\|test\|web NAME` | Alles zu einem Drucker (Zebra, IP, MAC, DNS, Web-URL, Nutzung) |
| `linprint ping NAME\|IP\|DNS-NAME [-c N]` | Ping inkl. Druckerports 9100/80/443/631/6101 |
| `linprint last [-n N] [--printer NAME] [--client IP] [--errors]` | Letzte Drucke (wann, wo, von wem) |
| `linprint top [--days N] [--printer NAME]` | Analyse: meistgenutzte Drucker, PCs, Browser, Stosszeiten |
| `linprint ifconfig` · `linprint net [test]` | Netzwerk anzeigen / testen |
| `sudo linprint net set ip\|dhcp\|dns\|hostname …` · `net confirm\|rollback` | Netzwerk ändern (mit automatischer Rückkehr) |
| `linprint port` · `sudo linprint port set NAME PORT` | Ports anzeigen/ändern |
| `linprint config [list \| get KEY \| set KEY WERT]` | Konfiguration |
| `linprint add-cups NAME URI [--model everywhere]` | CUPS-Drucker anlegen |
| `linprint drivers SUCHBEGRIFF` | CUPS-Treiber suchen |
| `sudo linprint service install\|uninstall\|start\|stop\|restart` | Dienst verwalten |
| `linprint service status\|logs` | Dienststatus / Live-Log |
| `linprint cert [clients\|export]` · `sudo linprint cert renew [--san NAME]` | Zertifikat: Status, Browser-Vertrauen, neu erstellen |
| `sudo linprint firewall` | Ports in ufw/firewalld freigeben |
| `sudo linprint fix-permissions` | Dateirechte reparieren |
| `sudo linprint capture on\|off` · `linprint capture show` | Mitschnitt-Modus (Anfragen analysieren, ohne Patientendaten) |
| `linprint` / `linprint status [--json]` | Schriftzug und Status (Dienst, Drucker, Warteschlange, Etiketten heute, Update) |
| `sudo linprint motd on\|off` | Status beim SSH-Login anzeigen |
| `linprint queue [retry\|delete\|clear\|redirect] [ID] [DRUCKER]` | Druckwarteschlange |
| `linprint station [list\|add\|remove\|clients]` | Drucker pro Arbeitsplatz |
| `linprint stats [--by client] [--printer NAME] [--days N]` | Statistik pro Drucker bzw. pro Arbeitsplatz/PC, Druckkopf-Laufleistung |
| `sudo linprint backup create [DATEI] [--encrypt]` · `restore DATEI` | Sicherung |
| `linprint update --check\|--list` · `sudo linprint update [--version X.Y.Z]` | Update von GitHub (mit Fortschrittsbalken) |
| `sudo linprint downgrade [VERSION]` · `sudo linprint rollback` | Ältere Version · zurück zur vorherigen |
| `sudo linprint uninstall [--keep-data\|--purge] [--yes]` | Deinstallieren (Warnung, Sicherung, Bestätigung) |
| `linprint reprint [ID] [--printer NAME]` | Liste der wiederholbaren Aufträge bzw. erneut drucken |
| `linprint alerts [test]` | Benachrichtigungen anzeigen / Testmeldung senden |
| `linprint sdcard` · `sudo linprint sdcard on\|off` | SD-Karten-Schutz anzeigen/schalten |
| `linprint feature [NAME on\|off] [--yes]` | Funktionen-Schalter anzeigen/ändern (wie Weboberfläche → Funktionen) |
| `linprint info` | Version, Gerät, Zertifikat, Support |
| `sudo linprint restart [--device] [--yes]` · `sudo linprint reboot` | LinPrint bzw. das Gerät neu starten (Bestätigung durch Eintippen von `restart`/`reboot`) |
| `linprint cups [on\|off] [--purge]` | Büro-/Dokumentdrucker (CUPS) ein/aus, installieren, entfernen |
| `linprint add-cups IP [--name NAME] [--default]` | Büro-Drucker per IP einrichten, kurzer Name wird vorgeschlagen |
| `linprint pc [rename\|assign\|ignore\|unignore\|remove] PC [WERT]` | PC-Liste (PC = Name, Rechnername, IP oder MAC) |
| `linprint ticket --subject … --text … [--urgency hoch] [--dry-run]` | Support-Ticket per E-Mail |
| `linprint security [check\|harden\|unharden\|dhcp-ok]` | Sicherheitscheck, gehärteter Modus |
| `linprint cert ca\|self\|share` | Eigene Zertifizierungsstelle ein/aus, Verteil-Befehle anzeigen |
| `linprint rmm [show\|status\|checkmk-install]` | Überwachung; `rmm status` mit Exit 0/1/2 |
| `linprint update --history` · `update --channel stable\|test` | Update-Verlauf und Sicherungen · Update-Kanal |
| `linprint net template` | Vorlage `linprint-netz.txt` auf die Boot-Partition legen |
| `linprint zebra counter-clean\|counter-head NAME` | Zebra-Zähler zurücksetzen |
| `linprint version` | Version |

Ab 2.0.2 lassen sich Drucker überall per **IP, Hostname oder Namensanfang** ansprechen (`linprint zebra status emp`).

`linprint` ohne Befehl öffnet die **Konsole**: Kopf, Systemübersicht und Status erscheinen einmal, danach
Befehle ohne „linprint“ eingeben (Tab ergänzt), `help` zeigt die Übersicht, `system` die Maschine,
`sudo BEFEHL` führt einen Befehl mit Admin-Rechten aus, `exit` beendet.

Bei einzelnen Befehlen (`linprint status` usw.) erscheinen oben Schriftzug und Status. Abschalten: `-q`,
Umgebungsvariable `LINPRINT_NO_BANNER=1` oder `sudo linprint config set general.cli_banner false`.

### Support-Konsole (ab 1.8)

Für Supporter ist die Konsole das wichtigste Werkzeug: alle Infos ohne Weboberfläche, per SSH oder NinjaOne.

```bash
linprint show printer Empfang     # Modell, Firmware, Seriennummer, Zustand, IP, DNS-Name, MAC,
                                  # Weboberfläche des Zebra (http://IP/), Nutzung, letzter Druck, wer druckt
linprint last                     # Letzter Druck: 11.12.2026 09:14:02 (vor 3 Min) → Empfang von Empfang-PC
linprint top --days 7             # meistgenutzte Drucker, PCs (IP, DNS-Name, Browser), Portale, Stosszeiten
linprint ping Empfang             # Ping + Druckerports; auch IP oder DNS-Name
linprint test api                 # Druck-API wie ein Arbeitsplatz: HTTP/HTTPS, getPrinters, CORS/Private-Network
linprint test net                 # Gateway, DNS, Internet, Uhrzeit, Bonjour
linprint test portal https://portal.example.ch   # DNS, Verbindung, Zertifikat (erkennt SSL-Inspektion), HTTP
linprint cert                     # Zertifikat + welche Browser/PCs ihm vertrauen (✓ / ! Warnung weggeklickt / ✗)
linprint ifconfig                 # Netzwerkkarten, IP (DHCP/fest), MAC, Gateway, DNS
```

Portale für `linprint test portal` einmal hinterlegen:
`sudo linprint config set diagnose.targets https://portal.example.ch,https://labor.example.ch`.
Welches Portal zuletzt gedruckt hat, zeigt `linprint test api` (aus dem `Origin` der Anfragen).

**Netzwerk ändern mit Sicherheitsnetz** – nötig ist NetworkManager (Raspberry Pi OS ab Bookworm) oder dhcpcd:

```bash
sudo linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1 --dns 192.168.1.1
sudo linprint net set dhcp
sudo linprint net set dns 192.168.1.1,1.1.1.1
sudo linprint net set hostname praxis-drucker
sudo linprint net confirm      # innerhalb von 120 s bestätigen – sonst kehren die alten Einstellungen zurück
```

Die Änderung läuft unabhängig von der SSH-Sitzung weiter; bricht die Verbindung ab, mit der neuen IP neu
verbinden und `net confirm` ausführen. Nach einem IP- oder Namenswechsel `linprint cert` prüfen.

**Ports ändern:** `sudo linprint port set web-https 8443` prüft, ob der Port frei ist, öffnet die
Firewall und startet den Dienst neu. Die Druck-API (33598/33599) nur ändern, wenn das Portal angepasst wird.

### Druckwarteschlange

Ist ein Drucker nicht erreichbar (ausgeschaltet, Netzwerk weg, USB getrennt), antwortet LinPrint der
Praxissoftware trotzdem mit Erfolg (`"status": "queued"`) und sendet den Auftrag automatisch erneut,
sobald der Drucker wieder da ist. Aufträge für denselben Drucker bleiben in der richtigen Reihenfolge.

- Inhalte liegen **nur im Arbeitsspeicher**, nie auf der SD-Karte (Patientendaten). Ein Neustart des Dienstes leert die Warteschlange.
- Nach `queue.max_age_minutes` (Standard 30) wird ein Auftrag verworfen, damit nicht Stunden später veraltete Etiketten herauskommen.
- „Papier leer“ oder „Druckkopf offen“ lösen keine Warteschlange aus – das puffert der Zebra selbst und druckt nach dem Beheben weiter.
- Ausschalten: `sudo linprint config set queue.enabled false` (dann wieder Fehlermeldung an die Praxissoftware).
- **Stromausfall / Neustart:** Wartende Aufträge gehen verloren und müssen am Arbeitsplatz erneut gedruckt werden (mit eingerichteten Benachrichtigungen meldet LinPrint den Neustart).

### Drucker pro Arbeitsplatz

```bash
linprint station clients                                      # welche PCs haben gedruckt?
sudo linprint station add Empfang 192.168.1.23 --label Empfang_ZD411
sudo linprint station add Labor 192.168.1.32/28 --label Labor_ZD410 --document Buero_HP
sudo linprint station add Arzt1 arzt1-pc --label Arzt1_ZD410 --always
```

Reihenfolge: angefragter Drucker → Arbeitsplatz → Standarddrucker. Mit `--always` gewinnt der
Arbeitsplatz auch dann, wenn die Praxissoftware einen anderen Drucker schickt. Schickt sie einen
**unbekannten** Druckernamen, nimmt LinPrint den Drucker des Arbeitsplatzes
(`printers.unknown_fallback`, abschaltbar). `getPrinters` liefert jedem PC seine eigenen Standarddrucker.

### Statusprüfung, „Erneut drucken“ und Vorschau

- **Vor jedem Druck** fragt LinPrint den Zebra nach seinem Zustand (`printers.status_check`). Meldet er
  „Papier leer“, „Druckkopf offen“ oder „Pausiert“, wird der Auftrag trotzdem gesendet – der Zebra
  druckt ihn nach dem Beheben – und in der Auftragsliste steht z.B. „gesendet (Papier leer)“.
  Wer den Auftrag stattdessen in LinPrint zurückhalten und bei Bedarf auf einen anderen Drucker
  umleiten möchte: `sudo linprint config set queue.hold_on_problem true`.
- **Erneut drucken:** Die Inhalte der letzten Aufträge bleiben `jobs.reprint_minutes` (Standard 10,
  max. 120, `0` = aus) **nur im Arbeitsspeicher**, nie auf der SD-Karte. In der Auftragsliste
  „Erneut drucken…“ wählen (gleicher oder anderer Drucker) oder `linprint reprint`.
- **Vorschau:** Weboberfläche → „Etikett prüfen & drucken“: PDF/SVG wählen, Drucker wählen →
  zeigt das Schwarz-Weiss-Bild in der Auflösung des Druckers mit Grösse in Punkten und mm.
  Bei Aufträgen aus PDF/SVG gibt es in der Liste zusätzlich „Vorschau“. Alles lokal, kein Onlinedienst.

### Überwachung und Benachrichtigungen

`http://<pi>:33598/health` liefert ohne Login – und ohne Patientendaten – den Zustand:

```json
{"status": "ok", "version": "1.9.1", "uptime": 86400, "printers": 3, "unreachable": 0, "problems": 0, "queue": 0}
```

`status` ist `degraded`, sobald ein Drucker nicht erreichbar oder gestört ist oder Aufträge warten.
Mit `/health?strict=1` antwortet LinPrint dann mit HTTP 503 – passend für Uptime Kuma, Checkmk oder
ein Action1-Skript (`curl -fs http://linprint.local:33598/health?strict=1`).

**Benachrichtigungen** (Weboberfläche → Benachrichtigungen, oder per Befehl):

```bash
sudo linprint config set alerts.webhook_url https://ntfy.sh/meine-praxis-drucker   # oder Teams/Slack/Discord
sudo linprint config set alerts.email_to support@example.ch
sudo linprint config set alerts.smtp_host mail.example.ch
sudo linprint config set alerts.smtp_user linprint@example.ch
sudo linprint config set alerts.smtp_password '…'
linprint alerts test
```

Gemeldet werden: Drucker länger als `alerts.after_minutes` (Standard 10) gestört und wieder bereit,
verworfene Aufträge aus der Warteschlange und der Start des Dienstes (z.B. nach Stromausfall).
Die Meldungen enthalten nur Druckernamen und Zustand.

### Zugriff auf die Druck-API einschränken

```bash
sudo linprint config set security.api_allow "192.168.1.0/24"           # Praxisnetz
sudo linprint config set security.api_allow "192.168.1.23, empfang-pc"  # einzelne PCs
```

Da das Befundportal im Browser des Praxis-PCs läuft, sind die **PCs der Arbeitsplätze** freizugeben (nicht ein
Portal-Server). Andere Geräte erhalten HTTP 403. Die Weboberfläche und `/health` sind davon nicht
betroffen. In der Weboberfläche gibt es dazu den Schalter **Nur HTTPS** – vorher im Befundportal die
Adresse auf `https://…:33599` umstellen, sonst wird nicht mehr gedruckt.

### SD-Karte schonen

Startet der Pi von einer SD-Karte, schaltet der Installer den Schutz automatisch ein (im erweiterten Modus
frei wählbar). Bei einer SSD ist er nicht nötig.

```bash
linprint sdcard              # Datenträger und Zustand anzeigen
sudo linprint sdcard on      # einschalten (bei SSD: --force)
sudo linprint sdcard off
```

Eingeschaltet liegen die LinPrint-Logs im Arbeitsspeicher (`/run/linprint`), das Systemprotokoll (journald)
ebenfalls (max. 48 MB), und die Statistik wird nur alle 15 Minuten gespeichert. **Nach einem Neustart
sind die Logs leer** – für die Fehlersuche bei Bedarf vorübergehend ausschalten.

### Sprache

Die Weboberfläche gibt es auf Deutsch, Französisch, Italienisch und Englisch. Umschalten oben rechts (wird
im Browser gemerkt) oder auf der Anmeldeseite; die Voreinstellung für alle: `general.UI_LANGUAGE`.
Die Texte stehen in `tools/i18n_source.py`; nach Änderungen `python3 tools/i18n_source.py` ausführen.

### Statistik pro Arbeitsplatz

Viele Praxen haben nur einen Etikettendrucker – interessant ist dann, **von welchem PC** wie viel gedruckt
wird. Die Statistik in der Weboberfläche hat dafür die Ansicht **Arbeitsplätze / PCs** (Filter nach
Drucker und Zeitraum, Suche): Arbeitsplatz, IP, DNS-Name, Browser bzw. Programm, Portal, Benutzer,
Drucker, Etiketten, Aufträge, letzter Druck. Nicht zugeordnete PCs lassen sich direkt einem Arbeitsplatz
zuordnen. In der Konsole: `linprint stats --by client [--printer NAME]` und `linprint top`.

Der **Benutzer** erscheint nur, wenn das druckende Programm ihn mitschickt (Parameter `user` oder Header
`X-User`) – den Windows-Benutzer eines Browsers kann der Pi nicht sehen. Gespeichert werden nur Zähler und
Metadaten, nie Druckinhalte. Die Endpunkt-Statistik beginnt mit Version 1.8.

### Statistik und Druckkopf

`linprint stats` bzw. die Weboberfläche zeigen gedruckte Etiketten pro Drucker und Tag
(`stats.json`, nur Zähler) sowie die Zähler des Zebra: gedruckte Länge **seit Einbau des
Druckkopfs**, **seit der letzten Reinigung** und gesamt. Nach einer Reinigung bzw. einem
Druckkopfwechsel den Zähler in der Weboberfläche zurücksetzen. Eine Warnschwelle lässt sich
mit dem Wert aus dem Datenblatt/Servicevertrag setzen: `sudo linprint config set stats.head_warn_km 50`.

### Sicherung und Hardwaretausch

```bash
sudo linprint backup create --encrypt          # → linprint-backup-<host>-<datum>.tar.gz.enc
# neuer Pi: LinPrint installieren, dann
sudo linprint backup restore linprint-backup-linprint-20261210.tar.gz.enc
```

Enthalten: `linprint.ini` (inkl. Passwort-Hash), Drucker, Arbeitsplätze, Statistik, HTTPS-Zertifikat
und Schlüssel – deshalb verschlüsseln oder sicher aufbewahren. Keine Druckinhalte.

### Zebra-Befehle

```bash
linprint zebra status Empfang           # Modell, Firmware, Status, Einstellungen
linprint zebra calibrate Empfang        # Etiketten einmessen (nach Rollenwechsel)
linprint zebra config-label Empfang     # Konfigurationsetikett drucken
linprint zebra feed Empfang             # ein Etikett vorschieben
linprint zebra pause|resume Empfang
linprint zebra cancel Empfang           # alle Aufträge im Drucker löschen
linprint zebra reset Empfang            # Drucker neu starten

# Einstellungen setzen und dauerhaft im Drucker speichern
linprint zebra settings Empfang --darkness 20 --speed 4 --media gap --method direct
#   --darkness 0–30   --speed (ZD41x: 2–6 ips)   --media gap|mark|continuous
#   --method direct|transfer   --width PUNKTE   --length PUNKTE

# Beliebige ZPL-/SGD-Befehle
linprint zebra send Empfang '! U1 getvar "ip.addr"'
linprint zebra send Empfang --file etikett.zpl
```

**Druckbreite in Punkten** (2"-Drucker wie ZD410/ZD411): 203 dpi → `448`, 300 dpi → `672`.
Etikettenlänge: Millimeter × 8 (203 dpi) bzw. × 11,8 (300 dpi).

## Konfiguration

Die Konfiguration liegt in `/opt/linprint/linprint.ini`. Am einfachsten ändert man sie per Befehl,
weil die Werte dabei geprüft werden:

```bash
linprint config list                               # alle Einstellungen mit Erklärung
sudo linprint config set logging.level DEBUG
sudo linprint config set security.cors_origins https://praxis.example.ch
```

Die meisten Änderungen übernimmt der Dienst **ohne Neustart**. Bei Ports und Protokollen ist
`sudo systemctl restart linprint` nötig.

| Schlüssel | Standard | Beschreibung |
|---|---|---|
| `general.UI_LANGUAGE` | `de` | Sprache der Weboberfläche (de, en, fr, it) |
| `logging.level` | `INFO` | DEBUG, INFO, WARNING, ERROR |
| `logging.retention_days` | `7` | Aufbewahrung der Logdateien in Tagen |
| `printers.label` | – | Standard-Etikettendrucker |
| `printers.document` | – | Standard-Dokumentdrucker |
| `network.bind` | `::` | Lausch-Adresse (`::` = alle, `127.0.0.1` = nur lokal) |
| `network.http_enabled` | `true` | HTTP-Ports aktiv |
| `network.https_enabled` | `true` | HTTPS-Ports aktiv |
| `network.api_port_http` / `_https` | `33598` / `33599` | Druck-API |
| `network.web_port_http` / `_https` | `33600` / `33601` | Weboberfläche |
| `network.network_timeout` | `5` | Timeout für Netzwerkdrucker (s) |
| `network.tls_autodetect` | `true` | HTTP und HTTPS auf jedem Port erkennen |
| `security.web_login` | `true` | Login für die Weboberfläche |
| `security.web_user` | – | Admin-Benutzername (Passwort: `linprint passwd`) |
| `security.session_hours` | `12` | Gültigkeit eines Logins in Stunden |
| `security.web_redirect_https` | `true` | Weboberfläche HTTP → HTTPS umleiten |
| `security.cors_origins` | `*` | Erlaubte Browser-Origins für die API |
| `security.api_key` | – | Optionales API-Token (Header `X-Api-Key`) |
| `security.api_allow` | – | Druck-API nur für diese PCs/Netze (leer = alle) |
| `printers.status_check` | `true` | Zebra-Status vor jedem Druck prüfen |
| `queue.hold_on_problem` | `false` | Bei Papier leer usw. in LinPrint zurückhalten |
| `jobs.reprint_minutes` | `10` | Inhalte für „Erneut drucken“ im Arbeitsspeicher (0 = aus) |
| `alerts.*` | – | Webhook, E-Mail/SMTP, `after_minutes`, `on_start` (siehe Benachrichtigungen) |
| `printers.unknown_fallback` | `true` | Unbekannter Druckername → Arbeitsplatz/Standard statt Fehler |
| `general.cli_banner` | `true` | Schriftzug und Status bei jedem Befehl |
| `general.site_name` | – | Name der Praxis neben dem Logo |
| `general.status_page` | `true` | Statusseite ohne Login unter `/status` |
| `general.status_actions` | `true` | Testetikett und „Fortsetzen“ auf der Statusseite erlauben |
| `queue.enabled` | `true` | Druckwarteschlange |
| `queue.max_age_minutes` | `30` | Wartende Aufträge danach verwerfen |
| `queue.retry_seconds` | `10` | Abstand der Sendeversuche |
| `update.repo` | `LinPrint/LinPrint` | GitHub-Repository für Updates (leer = aus) |
| `update.check` | `true` | Automatisch nach Updates suchen |
| `stats.head_warn_km` | `0` | Warnschwelle Druckkopf in km (0 = aus) |
| `system.sd_protect` | `false` | SD-Karte schonen (setzen mit `sudo linprint sdcard on`) |

Drucker stehen in `/opt/linprint/config/printer.conf`:

```json
[
  { "name": "Empfang", "conn": "network", "ip": "192.168.1.40", "port": "9100",
    "language": "zpl", "dpi": 203, "model": "ZD411-203dpi ZPL" },
  { "name": "Labor", "conn": "usb", "device": "/dev/usb/lp0", "usb_id": "ZD410-300dpi ZPL|",
    "language": "zpl", "dpi": 300 }
]
```

## Druck-API

Basis-URL: `https://<pi>:33599/` (oder `http://<pi>:33598/`)

| Methode | Pfad | Beschreibung |
|---|---|---|
| `GET` | `/getPrinters` | Alle Drucker und die Standarddrucker |
| `GET` | `/status` | Dienststatus und Version |
| `GET` | `/jobs` | Letzte Druckaufträge |
| `POST` | `/print` | Drucken, das Format wird automatisch erkannt |
| `POST` | `/printZPL` · `/printSVG` | Drucken auf den Etikettendrucker |
| `POST` | `/printPDF` | Drucken auf den Dokumentdrucker |
| `POST` | `/printRaw` | Daten unverändert senden |

Ohne Druckerangabe gehen Etiketten (ZPL/SVG) an den Standard-Etikettendrucker und PDFs an
den Standard-Dokumentdrucker. Ein PDF an `/printZPL` wird auf dem Etikettendrucker gedruckt
und dafür in ZPL umgewandelt.

**Parameter** (Query-String, Header, JSON oder Formularfeld):

| Parameter | Header | Beschreibung |
|---|---|---|
| `printer` | `X-Printer` | Druckername (sonst Standarddrucker) |
| `copies` | `X-Copies` | Anzahl Kopien (1–999) |
| `type` | `X-Type` | `pdf`, `svg`, `zpl`, `raw` (sonst automatisch) |
| `role` | – | `label` oder `document` (Wahl des Standarddruckers) |

**Beispiele**

```bash
# ZPL direkt
curl -k --data-binary '^XA^FO30,30^A0N,40,40^FDMuster Hans^FS^XZ' https://linprint.local:33599/printZPL

# PDF-Etikett auf einen bestimmten Zebra, 2 Kopien
curl -k --data-binary @etikett.pdf -H "Content-Type: application/pdf" \
     "https://linprint.local:33599/print?printer=Empfang&copies=2"

# SVG als Datei-Upload
curl -k -F file=@etikett.svg https://linprint.local:33599/printSVG

# JSON mit Base64
curl -k -H "Content-Type: application/json" \
     -d '{"printer":"Empfang","type":"pdf","data":"JVBERi0xLjQK..."}' https://linprint.local:33599/print
```

**Antwort**

```json
{ "success": true, "status": "ok",
  "job": { "id": "3f9c1a2b7d4e", "printer": "Empfang", "type": "pdf", "copies": 2,
           "status": "ok", "message": "An 192.168.1.40:9100 gesendet (12873 Bytes)" } }
```

Bei einem Fehler: HTTP `400` mit `{"success": false, "error": "…"}`.

Die API sendet CORS- und Private-Network-Access-Header. Eine Web-Applikation kann sie deshalb
direkt aus dem Browser aufrufen.

**SVG-/PDF-Etiketten in der richtigen Grösse:** Die Seite sollte die Etikettengrösse in physischen
Einheiten haben, z.B. `<svg width="50mm" height="25mm" …>` oder eine PDF-Seite mit 50 × 25 mm.
LinPrint rastert sie in der Auflösung des Druckers.

## Einbindung in die Praxissoftware

LinPrint stellt eine lokale Druck-API bereit, wie sie Befundportale für ihre Druckeranbindung
erwarten: die Standardports `33598`/`33599` und den Endpunkt `/getPrinters`.

Beispiel für eine Web-Applikation, in der ein Druckdienst per URL eingetragen wird:

1. In den Druckereinstellungen der Praxissoftware einen Drucker hinzufügen.
2. Als URL des Druckdienstes eintragen: `https://<IP-des-Pi>:33598/` oder `:33599/`
3. Das Zertifikat des Pi auf den Arbeitsplätzen als vertrauenswürdig installieren (siehe unten).

> ⚠️ **Wichtig:** Wie eine bestimmte Praxissoftware ihre Druckaufträge genau sendet, ist nicht
> öffentlich dokumentiert. LinPrint akzeptiert viele Formen (Rohdaten, JSON, Base64,
> Datei-Upload) unter `/print`, `/printPDF`, `/printZPL` und `/printSVG`. Vor dem produktiven
> Einsatz bitte mit einem Testetikett prüfen. Falls nichts ankommt: den **Mitschnitt-Modus**
> (siehe unten) einschalten, in der Praxissoftware drucken und das Ergebnis als Issue melden.

**HTTP und HTTPS auf jedem Port:** LinPrint erkennt bei jeder Verbindung selbst, ob verschlüsselt
wird. `https://…:33598/` funktioniert deshalb genauso wie
`https://…:33599/`. Abschalten: `linprint config set network.tls_autodetect false`.
Ist HTTP deaktiviert (`network.http_enabled false`), werden unverschlüsselte Anfragen abgewiesen.

### Mitschnitt-Modus (Anbindung prüfen)

Damit siehst du genau, was eine Praxissoftware an LinPrint schickt, ohne Patientendaten im Log:

```bash
sudo linprint capture on            # 60 Minuten aktiv (--minutes 15 für kürzer)
# jetzt in der Praxissoftware Drucker anzeigen lassen und ein Etikett drucken
linprint capture show               # Ergebnis anzeigen
sudo linprint capture off
```

Oder in der Weboberfläche unter **Dienst → Mitschnitt → 60 Min. starten**. Das Ergebnis steht dann im Log.

Beispiel:

```
MITSCHNITT POST /print [HTTPS Port 33598, von 192.168.1.23] Origin: https://app.example.ch | Content-Type: application/json
  → JSON {"printerName": "Empfang", "labelData": "<Base64 data:application/pdf;base64, 18324 Zeichen, Inhalt: PDF>",
          "patient": {"name": "<Text, 11 Zeichen>"}, "copies": 1} → Antwort 200
MITSCHNITT POST /printZPL → ZPL, 65 Bytes: ^XA^FO20,20^A0N,30,30^FD<11 Zeichen>^FS^XZ → Antwort 200
```

Inhalte werden maskiert: Texte und Etikettenfelder (`^FD…^FS`) erscheinen nur mit ihrer Länge,
Dokumente nur mit Format und Grösse. Sichtbar bleiben Pfad, Port, Herkunft und der Aufbau der
Daten. Das reicht, um LinPrint an eine neue Software anzupassen. Der Modus schaltet sich nach
Ablauf der Zeit selbst ab.

Unbekannte Aufrufe werden auch ohne Mitschnitt im Log gemeldet
(`Unbekannter Aufruf: POST /… – Details mit: linprint capture on`).

**Druckdaten in beliebigen Feldern:** Schickt eine Software ihr Etikett in einem JSON-Feld, das
LinPrint nicht kennt (z.B. `labelData`), durchsucht LinPrint das JSON automatisch nach einem PDF,
SVG oder ZPL (als Text, Base64 oder `data:`-URL).

### Zertifikat auf den Arbeitsplätzen verteilen

LinPrint erstellt ein selbstsigniertes Zertifikat für `localhost`, den Hostnamen,
`hostname.local` und alle IP-Adressen des Pi.

Download ohne Anmeldung (enthält keinen privaten Schlüssel): **`http://PI:33600/linprint.crt`**
– oder in der Weboberfläche unter *HTTPS-Zertifikat & Browser*. Welche PCs dem Zertifikat schon vertrauen,
zeigen `linprint cert` und dieselbe Karte in der Weboberfläche.

```bash
# alternativ per scp
scp pi@linprint.local:/opt/linprint/config/https/server.crt linprint.crt
```

| System | Vorgehen |
|---|---|
| Windows (einzeln) | `linprint.crt` doppelklicken → *Zertifikat installieren* → *Lokaler Computer* → *Vertrauenswürdige Stammzertifizierungsstellen* |
| Windows (Domäne) | per Gruppenrichtlinie (GPO) verteilen |
| macOS | Schlüsselbundverwaltung → *System* → Zertifikat importieren → *Immer vertrauen* |
| Linux | nach `/usr/local/share/ca-certificates/` kopieren, `sudo update-ca-certificates` |
| Firefox | eigener Zertifikatsspeicher: *Einstellungen → Zertifikate → Importieren* (oder `security.enterprise_roots.enabled`) |

Nach einer IP-Änderung des Pi: `linprint cert` zeigt fehlende Adressen; `sudo linprint cert renew` und das neue Zertifikat verteilen.

## Betrieb auf dem Raspberry Pi

LinPrint ist für den Dauerbetrieb ausgelegt:

- **Autostart:** startet beim Booten automatisch und wartet auf Netzwerk und CUPS.
- **Watchdog:** systemd prüft den Dienst laufend und startet ihn bei Bedarf automatisch neu.
- **Selbstheilend:** fehlt das Zertifikat, wird es neu erzeugt; ist ein Port belegt, wartet
  der Dienst und versucht es erneut.
- **Ohne Neustart:** Änderungen an Konfiguration und Druckern wirken sofort.
- **USB-Drucker** werden auch nach dem Umstecken wiedergefunden (`/dev/usb/lp0` ↔ `lp1`).

**Empfehlungen für die Praxis**

- **Feste IP:** im Router eine DHCP-Reservierung für den Pi und für alle Netzwerk-Zebras
  einrichten. Ändert sich die IP eines Druckers, findet LinPrint ihn sonst nicht mehr.
- **Stromversorgung:** Original-Netzteil verwenden. Unterspannung ist die häufigste Ursache
  für Abstürze und kaputte SD-Karten.
- **SD-Karte schonen:** Markenkarte („Endurance“) oder USB-SSD. Optional
  [log2ram](https://github.com/azlux/log2ram) installieren.
- **Backup:** nur zwei Dinge sind wichtig:
  ```bash
  sudo tar czf linprint-backup.tgz -C /opt/linprint linprint.ini config
  ```
- **Updates:** Raspberry Pi OS regelmässig aktualisieren (`sudo apt update && sudo apt upgrade`),
  optional mit `unattended-upgrades`.
- **Temperatur:** `linprint doctor` zeigt die CPU-Temperatur. Im Gehäuse ohne Lüftung sind über
  75 °C ein Warnzeichen.

## Sicherheit & Datenschutz

Ausführlich für Schweiz (DSG) und EU (DSGVO): **[docs/DATENSCHUTZ.md](docs/DATENSCHUTZ.md)** – welche Daten
wo liegen, wie lange, und was das Gerät verlässt.

LinPrint verarbeitet in einer Arztpraxis unter Umständen **Patientendaten** (Namen, Geburtsdaten
auf Etiketten). Deshalb gilt:

- **Druckinhalte werden nie auf die SD-Karte geschrieben.** Sie liegen nur im Arbeitsspeicher bzw.
  in einem privaten, sofort gelöschten Temp-Ordner: in der Warteschlange höchstens
  `queue.max_age_minutes` (30), für „Erneut drucken“ höchstens `jobs.reprint_minutes` (10, abschaltbar).
  Ein Neustart des Dienstes löscht alles. Die Jobliste enthält nur Zeit, Format, Drucker, PC und Ergebnis.
- **Logs** enthalten keine Druckinhalte, nur Metadaten, Logins und Fehler.
- Der Dienst läuft als eigener Benutzer `linprint` ohne Root-Rechte, mit systemd-Härtung
  (`ProtectSystem`, `ProtectHome`, `PrivateTmp`, `NoNewPrivileges`).
- Die Weboberfläche ist durch Login, HTTPS, Schutz gegen CSRF und Sperre nach Fehlversuchen
  abgesichert.

**Empfohlene Härtung für den Produktivbetrieb**

```bash
# Nur HTTPS verwenden
sudo linprint config set network.http_enabled false
# API nur für die Praxissoftware freigeben
sudo linprint config set security.cors_origins https://praxis.example.ch
# Optional: API-Token verlangen (die Praxissoftware muss dann X-Api-Key senden)
sudo linprint config set security.api_key "$(openssl rand -hex 24)"
sudo systemctl restart linprint
```

Den Pi zusätzlich nur im internen Praxisnetz betreiben und **nie** direkt ins Internet
freigeben. Für SSH ein starkes Passwort oder SSH-Schlüssel verwenden.

## Update & Deinstallation

```bash
cd linprint
git pull
sudo bash update.sh        # Konto, Drucker, Zertifikat und Einstellungen bleiben erhalten
```

`update.sh` legt eine Sicherung der alten Version an (`linprint.py.bak`), installiert ab 2.0 das
Debian-Paket und startet den Dienst neu.

**Ab 2.0.2 ist jedes Update abgesichert:** Vorher wird automatisch gesichert (Einstellungen + Programm,
die letzten 3 in `/opt/linprint/backups`); schlägt die Sicherung fehl, wird nichts verändert. Nach dem Start
prüft sich die neue Version selbst – läuft sie nicht, geht LinPrint automatisch auf die vorherige zurück
(auch wenn die neue Version gar nicht startet). `linprint update --history` zeigt den Verlauf „von → nach“.
In der Shell fragt `update`/`downgrade`/`rollback` mit [j/N] nach; für RMM-Skripte `--yes`.

**Update mit dem Debian-Paket** (z.B. als NinjaOne-Skript):

```bash
sudo apt install -y ./linprint_2.0.11_all.deb    # Update; Einstellungen bleiben, Dienst startet neu
sudo linprint update --yes                      # oder direkt von GitHub (nimmt das .deb, falls installiert als Paket)
```

**Update über GitHub-Releases (Weboberfläche oder `sudo linprint update`)**

LinPrint holt Updates aus dem Repository **LinPrint/LinPrint** (`update.repo`, im erweiterten
Installer änderbar). Es prüft alle 12 Stunden das neueste Release – dabei wird nur die Versionsnummer
von GitHub abgefragt, es werden keine Daten gesendet – und zeigt einen Hinweis in der Weboberfläche.

```bash
linprint update --check            # nach neuer Version suchen
linprint update --list             # alle veröffentlichten Versionen
sudo linprint update               # neueste installieren (mit Fortschrittsbalken)
sudo linprint update --version 1.9.0
sudo linprint downgrade            # ältere Version auswählen (mit Warnung)
sudo linprint rollback             # ohne Internet zurück zu linprint.py.bak (nochmals = wieder vorwärts)
sudo linprint config set update.repo ''    # Updates ausschalten
```

Eine neue Version veröffentlichen: `VERSION` in `linprint.py` erhöhen, committen, dann
`git tag v2.0.3 && git push origin main --tags`. Der Workflow `.github/workflows/release.yml` prüft,
testet und erstellt das Release mit `linprint.py`, `linprint_VERSION_all.deb` und den Prüfsummen. Vor dem Ersetzen werden
Prüfsumme, Syntax und Versionsnummer kontrolliert; die alte Version bleibt als `linprint.py.bak`.

> **Hinweis:** Die Update-Prüfung braucht ein **öffentliches** Repository (die GitHub-API liefert private
> Releases nur mit Anmeldung). Bei einem privaten Repository Updates per `git pull && sudo bash update.sh`.

```bash
sudo linprint uninstall              # Warnung, Sicherung anbieten, Bestätigung durch Eintippen von DEINSTALLIEREN
sudo linprint uninstall --keep-data  # Einstellungen und Statistik behalten
sudo linprint uninstall --yes --purge   # ohne Fragen, alles löschen (z.B. über NinjaOne)
sudo bash uninstall.sh               # dasselbe aus dem Download-Ordner
sudo apt remove linprint             # Debian-Paket: entfernen, Einstellungen bleiben in /opt/linprint
sudo apt purge linprint              # alles löschen
```

Ist LinPrint als Paket installiert, ruft `linprint uninstall` nach den Rückfragen selbst `apt remove`
bzw. `apt purge` auf.

### NinjaOne

Alle Befehle laufen ohne Rückfragen und ohne Terminal; der Exit-Code zeigt Erfolg (0) oder Fehler.

| Aufgabe | Skript (als root) |
|---|---|
| Installieren | `apt-get install -y ./linprint_2.0.11_all.deb` (Headless: `LINPRINT_WEB=off apt-get install -y …`) |
| Update | `linprint update --yes` oder `apt-get install -y ./linprint_X.Y.Z_all.deb` |
| Bestimmte Version | `linprint update --version 2.0.0 --yes` |
| Zustand für RMM (ab 2.0.2) | `linprint rmm status` → `OK/WARN/CRIT – Text`, Exit **0/1/2** |
| Zustand überwachen | `linprint status --check` → eine Zeile, Exit-Code **0** OK, **1** Störung (Papier, Deckel, Warteschlange), **2** Dienst aus |
| Details als JSON | `linprint status --json` |
| Weboberfläche aus/an | `linprint web off` / `linprint web on` |
| Funktion schalten | `linprint feature rmm_ninjaone on --yes` |
| Zertifikat verteilen (Windows) | Befehl aus `linprint cert share` bzw. Weboberfläche → Zertifikat verteilen |
| Neustart | `linprint restart --yes` · Gerät: `linprint reboot --yes` |
| Entfernen | `linprint uninstall --yes [--purge]` oder `apt-get purge -y linprint` |

Die Zugangsdaten einer Neuinstallation stehen in `/root/linprint-zugang.txt` (nur root lesbar) und in der
Ausgabe des Skripts; nach dem Notieren löschen.

### Docker?

LinPrint läuft bewusst **ohne Docker** direkt als systemd-Dienst (Raspberry Pi OS, Debian, Ubuntu): es ist
eine einzige Python-Datei ohne Abhängigkeiten, braucht USB-Drucker, Bonjour/SNMP-Suche im LAN, CUPS,
Firewall und – ab 1.8 – Netzwerk-Einstellungen des Pi (IP, DNS, Hostname). In einem Container müsste
all das mit `--network host`, `--privileged` und Gerätefreigaben wieder geöffnet werden; Netzwerk-
und Firewall-Änderungen wären trotzdem nicht möglich. Für den Einsatz als eigene Box bringt Docker
deshalb keinen Vorteil.

## Weboberfläche abschalten (Headless)

Für Praxen, in denen niemand die Weboberfläche braucht, oder wenn kein Admin-Login im Netz sein soll:

```bash
sudo linprint web off                 # Ports 33600/33601 zu, kein Login im Netz
sudo linprint web off --keep-status   # nur die Statusseite bleibt (Tablet am Empfang), ohne Login
sudo linprint web on                  # wieder einschalten
linprint web                          # Zustand anzeigen
```

Ohne Weboberfläche laufen **Druck-API, Warteschlange, Arbeitsplätze, Statistik und alle Shell-Befehle**
unverändert weiter; die Firewall-Freigaben werden automatisch angepasst. `linprint doctor` und
`linprint status` zeigen den Modus an. Was sonst nur in der Weboberfläche ging, gibt es auch in der Shell:

```bash
sudo linprint logo set /home/pi/logo.png    # Praxis-Logo (PNG/JPG/WebP/SVG, max. 512 KB); logo remove
linprint preview vorlage.pdf                # Etikett-Vorschau als PNG, so wie der Zebra es druckt
sudo linprint praxis set telefon "044 123 45 67"
```

## Praxis-Stammdaten

Admin-Bereich **Praxis** (links in der Navigation) bzw. `linprint praxis`: Name, Adresse, Telefon,
E-Mail, Ansprechperson, Kunden-/Vertragsnummer und GLPI-Entität/-Standort beim IT-Support sowie die
Ärztinnen und Ärzte mit Fachrichtung, ZSR-Nummer, GLN und Einsender-Nummer. Grundlage für die
Support-Tickets ab 2.1. Der Praxisname ist derselbe wie unter „Personalisieren“ und erscheint auf der
Statusseite. Die Daten liegen in `config/praxis.json` und sind in der Sicherung enthalten.

```bash
linprint praxis                                        # anzeigen
sudo linprint praxis set adresse "Seestrasse 1, 8000 Zürich"
sudo linprint praxis arzt add "Dr. med. Anna Muster" --fach Allgemeinmedizin --zsr A123456 --gln 7601000000000
sudo linprint praxis arzt remove 1
```

## Fehlerbehebung

Zuerst immer:

```bash
linprint doctor
linprint service logs        # Live-Log (Strg+C beendet)
```

| Problem | Lösung |
|---|---|
| Weboberfläche nicht erreichbar | `linprint service status` · Firewall: `sudo linprint firewall` · richtige Adresse `https://…:33601` |
| Browser warnt vor Zertifikat | Zertifikat verteilen (siehe oben) oder einmalig bestätigen |
| Login gesperrt | 5 Minuten warten (Sperre nach 5 Fehlversuchen) |
| Passwort vergessen | `sudo linprint passwd` |
| Zebra „Nicht erreichbar“ | IP prüfen: `linprint probe 192.168.1.40` · Drucker eingeschaltet? · anderes VLAN? |
| Zebra „Papier leer“ / „Druckkopf offen“ | Rolle einlegen, Deckel schliessen, danach `linprint zebra calibrate NAME` |
| Etiketten zu klein/gross oder verschoben | Auflösung prüfen (`linprint zebra status NAME`) · Etikettengrösse im PDF/SVG in mm · kalibrieren |
| Es wird ein leeres Etikett gedruckt | Medium kalibrieren · Druckdichte erhöhen (`--darkness 22`) |
| USB-Zebra wird nicht gefunden | `ls /dev/usb/` · anderes Kabel/Port · Drucker darf **nicht** zusätzlich als CUPS-Warteschlange eingerichtet sein |
| Suche findet nichts | Netz von Hand angeben: `linprint discover --subnet 192.168.20.0/24` |
| Dienst startet nicht | `journalctl -u linprint -b` · Port belegt? `ss -ltnp \| grep 3359` · `sudo linprint fix-permissions` |
| Fehlersuche im Detail | `sudo systemctl stop linprint && sudo -u linprint linprint debug` |

## Projektaufbau

```
linprint/
├─ linprint.py            Programm (Dienst, Weboberfläche, CLI) – nur Python-Standardbibliothek
├─ install.sh             Installer (Standard/Erweitert, Checkliste) – installiert das Debian-Paket
├─ packaging/             Debian-Paket: build-deb.sh, Befehl /usr/bin/linprint, postinst/prerm/postrm
├─ tests/                 Unit-Tests und simulierter Zebra-Drucker
├─ tools/i18n_source.py   Übersetzungen (erzeugt config/i18n/*.json)
├─ docs/                  Release-Notizen, Handbuch, Datenschutz (DATENSCHUTZ.md)
├─ .github/workflows/     Tests bei jedem Hochladen (tests.yml), Release-Workflow (release.yml)
├─ update.sh              Update
├─ uninstall.sh           Deinstallation
├─ linprint.ini.example   Beispielkonfiguration
├─ config/i18n/           Übersetzungen der Weboberfläche (en, fr, it)
└─ README.md

/opt/linprint/            (nach der Installation)
├─ linprint.py
├─ linprint.ini           Konfiguration inkl. Passwort-Hash – nicht weitergeben
├─ config/printer.conf    Drucker
├─ config/stations.json   Arbeitsplätze
├─ config/praxis.json     Praxis-Stammdaten (ab 2.0)
├─ stats.json             Statistik (nur Zähler)
├─ config/https/          Zertifikat und Schlüssel
└─ logs/                  Logdateien (täglich rotiert)
```

Systemdateien: `/etc/systemd/system/linprint.service`, `/usr/bin/linprint` (Paket; ältere Installationen
`/usr/local/bin/linprint`), `/etc/profile.d/linprint.sh` (SSH-Status).

## Credits & Lizenz

**LinPrint** wurde entwickelt von **Adrian Meier**.

© 2026 Adrian Meier · Alle Rechte vorbehalten. Quellcode einsehbar; kommerzielle Nutzung nur mit Erlaubnis.

LinPrint ist ein eigenständiges Produkt: kein Modul eines Befundportals, ohne fremden Code oder fremde Dokumentation.
Details zu Urheberrecht, Lizenz und Eigenständigkeit: [docs/RECHTLICHES.md](docs/RECHTLICHES.md).

LinPrint ist ein unabhängiges Projekt und steht in keiner Verbindung zu Zebra Technologies,
Anbietern von Befundportalen oder Herstellern von Praxissoftware. Zebra, ZPL, Link-OS und die Modellbezeichnungen
sind Marken der Zebra Technologies Corp. Raspberry Pi ist eine Marke der Raspberry Pi Ltd.

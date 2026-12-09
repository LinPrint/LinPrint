<div align="center">

```
 _    _      ___     _     _
| |  (_)_ _ | _ \_ _(_)_ _| |_
| |__| | ' \|  _/ '_| | ' \  _|
|____|_|_||_|_| |_| |_|_||_\__|
```

**Druckdienst für Zebra-Etikettendrucker – gebaut für den 24/7-Betrieb auf dem Raspberry Pi**

Zebra ZD410 · ZD411 · ZD421 · ZD621 · ZT · GK/GX · PDF · SVG · ZPL · HTTPS-API · Weboberfläche

*by adrithekid*

</div>

---

## Inhalt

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
- [Fehlerbehebung](#fehlerbehebung)
- [Projektaufbau](#projektaufbau)
- [Credits & Lizenz](#credits--lizenz)

---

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
git clone https://github.com/<DEIN-GITHUB-NAME>/linprint.git
cd linprint
sudo ./install.sh
```

Der Installer zeigt kurz den LinPrint-Header und führt dann durch **drei Schritte**:

```
[1/3] Admin-Konto für die Weboberfläche
  Benutzername [admin]: praxis
  Passwort (min. 8 Zeichen): ********
  ✓ Konto gespeichert

[2/3] Zebra-Drucker suchen (Netzwerk und USB)
  Jetzt suchen? (J/n):
   1) ZD411-203dpi ZPL                         192.168.1.40
   2) ZD410-300dpi ZPL                         /dev/usb/lp0
  Welche hinzufügen? (z.B. 1,2 · Enter = alle · n = keine):
  ✓ ZD411 hinzugefügt (203 dpi)
  ✓ ZD410 hinzugefügt (300 dpi)
  ✓ Standard-Etikettendrucker: ZD411

[3/3] Dienst einrichten
  ✓ HTTPS-Zertifikat erstellt
  ✓ Autostart aktiviert, Dienst läuft

  LinPrint ist bereit!
  Weboberfläche:  https://linprint.local:33601
  Druck-API:      https://192.168.1.10:33599/
```

**Installer-Optionen**

| Option | Wirkung |
|---|---|
| `--yes` | ohne Rückfragen; ein zufälliges Admin-Passwort wird am Ende angezeigt |
| `--with-cups` | zusätzlich CUPS für Büro-/Dokumentdrucker installieren |
| `--no-cups` | CUPS nicht installieren, ohne zu fragen |
| `--dir PFAD` | anderes Installationsverzeichnis (Standard `/opt/linprint`) |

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
| **Letzte Druckaufträge** | Zeit, Typ, Drucker, Ergebnis (ohne Druckinhalte) |
| **Diagnose** | gleiche Prüfungen wie `linprint doctor` |
| **Log** | die letzten 300 Logzeilen |
| **Konto** | Benutzername und Passwort ändern |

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
| `linprint test --printer NAME [--type zpl\|pdf] [--file DATEI]` | Testdruck |
| `linprint config [list \| get KEY \| set KEY WERT]` | Konfiguration |
| `linprint add-cups NAME URI [--model everywhere]` | CUPS-Drucker anlegen |
| `linprint drivers SUCHBEGRIFF` | CUPS-Treiber suchen |
| `sudo linprint service install\|uninstall\|start\|stop\|restart` | Dienst verwalten |
| `linprint service status\|logs` | Dienststatus / Live-Log |
| `sudo linprint cert --trust [--san NAME]` | HTTPS-Zertifikat neu erstellen |
| `sudo linprint firewall` | Ports in ufw/firewalld freigeben |
| `sudo linprint fix-permissions` | Dateirechte reparieren |
| `linprint version` | Version |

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
| `security.web_login` | `true` | Login für die Weboberfläche |
| `security.web_user` | – | Admin-Benutzername (Passwort: `linprint passwd`) |
| `security.session_hours` | `12` | Gültigkeit eines Logins in Stunden |
| `security.web_redirect_https` | `true` | Weboberfläche HTTP → HTTPS umleiten |
| `security.cors_origins` | `*` | Erlaubte Browser-Origins für die API |
| `security.api_key` | – | Optionales API-Token (Header `X-Api-Key`) |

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

LinPrint stellt eine lokale Druck-API in der Art von Windows-Druckdiensten für Befundportale
bereit: dieselben Standardports (`33598`/`33599`) und den Endpunkt `/getPrinters`.

Beispiel für eine Web-Applikation, in der ein Druckdienst per URL eingetragen wird:

1. In den Druckereinstellungen der Praxissoftware einen Drucker hinzufügen.
2. Als URL des Druckdienstes eintragen: `https://<IP-des-Pi>:33599/`
3. Das Zertifikat des Pi auf den Arbeitsplätzen als vertrauenswürdig installieren (siehe unten).

> ⚠️ **Wichtig:** Wie eine bestimmte Praxissoftware ihre Druckaufträge genau sendet, ist nicht
> öffentlich dokumentiert. LinPrint akzeptiert viele Formen (Rohdaten, JSON, Base64,
> Datei-Upload) unter `/print`, `/printPDF`, `/printZPL` und `/printSVG`. Vor dem produktiven
> Einsatz bitte mit einem Testetikett prüfen. Falls nichts ankommt: In den Browser-Entwicklertools
> (F12 → Netzwerk) den Druck-Request ansehen und als Issue melden.

### Zertifikat auf den Arbeitsplätzen verteilen

LinPrint erstellt ein selbstsigniertes Zertifikat für `localhost`, den Hostnamen,
`hostname.local` und alle IP-Adressen des Pi.

```bash
# Zertifikat vom Pi holen
scp pi@linprint.local:/opt/linprint/config/https/server.crt linprint.crt
```

| System | Vorgehen |
|---|---|
| Windows (einzeln) | `linprint.crt` doppelklicken → *Zertifikat installieren* → *Lokaler Computer* → *Vertrauenswürdige Stammzertifizierungsstellen* |
| Windows (Domäne) | per Gruppenrichtlinie (GPO) verteilen |
| macOS | Schlüsselbundverwaltung → *System* → Zertifikat importieren → *Immer vertrauen* |
| Linux | nach `/usr/local/share/ca-certificates/` kopieren, `sudo update-ca-certificates` |
| Firefox | eigener Zertifikatsspeicher: *Einstellungen → Zertifikate → Importieren* (oder `security.enterprise_roots.enabled`) |

Nach einer IP-Änderung des Pi: `sudo linprint cert --trust` und das neue Zertifikat verteilen.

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

LinPrint verarbeitet in einer Arztpraxis unter Umständen **Patientendaten** (Namen, Geburtsdaten
auf Etiketten). Deshalb gilt:

- **Druckinhalte werden nicht gespeichert.** Sie werden nur im Arbeitsspeicher bzw. in einem
  privaten, sofort gelöschten Temp-Ordner verarbeitet. Die Jobliste enthält nur Zeit, Format,
  Drucker, Grösse und Ergebnis und wird beim Neustart geleert.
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
sudo ./update.sh        # Konto, Drucker, Zertifikat und Einstellungen bleiben erhalten
```

`update.sh` legt eine Sicherung der alten Version an (`linprint.py.bak`) und startet den Dienst neu.

```bash
sudo ./uninstall.sh     # fragt nach, ob Konfiguration und Logs ebenfalls gelöscht werden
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
├─ install.sh             Installer
├─ update.sh              Update
├─ uninstall.sh           Deinstallation
├─ linprint.ini.example   Beispielkonfiguration
├─ config/i18n/           Übersetzungen der Weboberfläche (en, fr, it)
└─ README.md

/opt/linprint/            (nach der Installation)
├─ linprint.py
├─ linprint.ini           Konfiguration inkl. Passwort-Hash – nicht weitergeben
├─ config/printer.conf    Drucker
├─ config/https/          Zertifikat und Schlüssel
└─ logs/                  Logdateien (täglich rotiert)
```

Systemdateien: `/etc/systemd/system/linprint.service`, `/usr/local/bin/linprint`.

## Credits & Lizenz

**LinPrint** wurde entwickelt von **adrithekid**.

Lizenz: *noch festzulegen* (z.B. MIT). Bitte eine `LICENSE`-Datei ergänzen.

LinPrint ist ein unabhängiges Projekt und steht in keiner Verbindung zu Zebra Technologies,
anderen Druckdiensten oder Herstellern von Praxissoftware. Zebra, ZPL, Link-OS und die Modellbezeichnungen
sind Marken der Zebra Technologies Corp. Raspberry Pi ist eine Marke der Raspberry Pi Ltd.

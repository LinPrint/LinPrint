# linprint – Druckdienst für Linux

Linux-Gegenstück zu Windows-Druckdiensten für Befundportale: lokale **HTTP/HTTPS-API** zum Drucken von
**PDF, SVG und ZPL** plus **Weboberfläche** zur Druckerkonfiguration.

* System-Drucker über **CUPS** (`lp`) – Dokumentdrucker, Brother/DYMO-Etikettendrucker usw.
* Netzwerk-/Zebra-Drucker **direkt RAW über TCP 9100**
* SVG wird automatisch nach PDF konvertiert (`rsvg-convert`)
* Selbstsignierte HTTPS-Zertifikate, Firewall-Regeln (ufw/firewalld), systemd-Dienst
* Nur Python-Standardbibliothek – kein `pip install` nötig

## Voraussetzungen

* Linux mit systemd (Debian/Ubuntu, RHEL/Fedora, Arch …), Python ≥ 3.8
* `cups` + `cups-client` (für System-Drucker), `librsvg2-bin` (SVG), `openssl` (HTTPS)

## Installation

```bash
sudo ./install.sh            # installiert nach /opt/linprint und startet den Einrichtungs-Assistenten
```

Der Assistent (`sudo linprint setup`) führt Schritt für Schritt durch die Einrichtung:
ROOTDIR, Logging, Ports, HTTPS-Zertifikat, Firewall, Standarddrucker und Dienst-Installation.

Erst testen, dann als Dienst laufen lassen:

```bash
linprint debug                     # Vordergrund mit Debug-Ausgabe, Strg+C beendet
sudo linprint service install      # systemd-Dienst, startet automatisch beim Booten
```

## Ports (Standard)

| Dienst | HTTP | HTTPS |
|---|---|---|
| API | 33598 | 33599 |
| Weboberfläche | 33600 | 33601 |

Weboberfläche: `https://localhost:33601` bzw. `https://<Server-IP>:33601`

## Befehle

```
linprint setup                         Interaktive Einrichtung
linprint debug | run                   Starten (Vordergrund / für systemd)
linprint service install|uninstall|start|stop|restart|status
linprint cert [--trust] [--san HOST]   HTTPS-Zertifikat erzeugen (+ System-Trust-Store)
linprint firewall                      Ports in ufw/firewalld freigeben
linprint printers                      Alle Drucker inkl. Status
linprint add-printer NAME IP [PORT]    Netzwerkdrucker (RAW) hinzufügen
linprint remove-printer NAME
linprint default --document X --label Y
linprint config [abschnitt.key [wert]] Konfiguration lesen/ändern
linprint passwd                        Login für die Weboberfläche
linprint test --printer X --type pdf|zpl [--file datei]
```

## API

| Methode | Pfad | Beschreibung |
|---|---|---|
| GET | `/getPrinters` | Drucker + Standarddrucker (document/label) |
| GET | `/status` | Dienststatus |
| GET | `/jobs` | Letzte Druckjobs |
| POST | `/print` | Format wird automatisch erkannt |
| POST | `/printPDF`, `/printSVG`, `/printZPL`, `/printRaw` | Format fest vorgegeben |

Ohne Drucker-Angabe gehen PDFs an den **Dokumentdrucker**, ZPL/SVG an den **Etikettendrucker**.

Der Body kann auf drei Arten kommen:

```bash
# 1) Roh – Parameter per Query oder Header (X-Printer, X-Copies, X-Type, X-Title)
curl -k --data-binary @rechnung.pdf -H "Content-Type: application/pdf" \
     "https://localhost:33599/print?printer=ECOSYS%20M5521cdn&copies=2"
curl -k --data-binary '^XA^FO50,50^A0N,40,40^FDHallo^FS^XZ' https://localhost:33599/printZPL

# 2) JSON – data als Base64 (oder ZPL/SVG als Klartext)
curl -k -H "Content-Type: application/json" \
     -d '{"printer":"Zebra Lab Direct","type":"zpl","data":"^XA^FDTest^FS^XZ"}' \
     https://localhost:33599/print

# 3) multipart/form-data
curl -k -F file=@etikett.svg -F printer="Zebra Lab Direct" https://localhost:33599/print
```

Antwort: `{"success": true, "status": "ok", "job": {...}}` bzw. HTTP 400 mit `"error"`.

CORS und Private-Network-Access-Header sind gesetzt, damit eine Web-Applikation im Browser
direkt `https://localhost:33599/` aufrufen kann. Produktiv `security.cors_origins` auf die
Adresse der Web-Applikation einschränken.

## Konfigurationsdateien

```
/opt/linprint/
├─ linprint.py
├─ linprint.ini            Ports, Logging, Standarddrucker, Sicherheit
├─ logs/linprint.log       täglich rotiert, retention_days
└─ config/
   ├─ printer.conf         manuelle Netzwerkdrucker (JSON)
   ├─ https/server.crt|key
   └─ i18n/en|fr|it.json   Sprachen der Weboberfläche (de ist eingebaut)
```

## Zertifikat auf anderen Rechnern

`config/https/server.crt` auf die Arbeitsstationen kopieren und als vertrauenswürdige
Stammzertifizierungsstelle importieren (Windows: per GPO; Linux: `/usr/local/share/ca-certificates/`
+ `update-ca-certificates`). Chrome und Firefox unter Linux nutzen eigene NSS-Speicher:
`certutil -d sql:$HOME/.pki/nssdb -A -t C,, -n linprint -i server.crt`.

## Update / Deinstallation

```bash
sudo ./update.sh       # Dienst stoppen, Programm ersetzen, starten – Konfiguration bleibt
sudo ./uninstall.sh
```

## Troubleshooting

* `systemctl status linprint` / `journalctl -u linprint` / `logs/linprint.log`
* Dienst startet nicht → HTTPS aktiv, aber kein Zertifikat: `sudo linprint cert --trust`
* Netzwerkdrucker „Unreachable“ → `nc -vz <IP> 9100`
* CUPS-Drucker fehlt → `lpstat -p`, Drucker in CUPS (`http://localhost:631`) einrichten
* ZPL an einen CUPS-Drucker wird mit `-o raw` gesendet – die CUPS-Queue muss ein ZPL-fähiger Drucker sein

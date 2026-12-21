# LinPrint – Quellcode (ab 2.1.0)

Der Code von LinPrint liegt hier aufgeteilt nach Themen. Ausgeliefert wird weiterhin **eine Datei**
(`linprint.py`), damit Update, Rollback, Debian-Paket und die Verteilung per RMM für alle Installationen
gleich bleiben.

```bash
python3 tools/build.py                     # linprint.py (Linux) aus src/ neu bauen
python3 tools/build.py --check             # prüfen, ob linprint.py zu src/ passt (läuft auch in den Tests)
python3 tools/build.py --compare           # Linux-Datei mit dem letzten Release vergleichen (SHA-256)
python3 tools/build.py --platform windows  # Windows-Datei nach dist/ (Vorschau, ab 2.1.1)
```

**Wichtig:** Änderungen immer hier in `src/` machen und danach `tools/build.py` ausführen – nie direkt in
`linprint.py`. Die Tests und der Release-Workflow schlagen fehl, wenn beides nicht übereinstimmt.

## Aufbau

| Ordner | Inhalt |
|---|---|
| `kopf.py` | Version, Importe, Grundeinstellungen |
| `core/` | Konfiguration, Anmeldung, Drucker, Aufträge, Warteschlange, Statistik, PCs, Arbeitsplätze, Update, Sicherung, Diagnose, Zertifikate … |
| `zebra/` | Verbindung zu Zebra-Druckern (Netzwerk/USB), Status, Rollen-Erkennung |
| `render/` | Umwandlung PDF/SVG → ZPL, Etikettenformat |
| `web/` | HTTP-Server, Druck-API, Weboberfläche, Statusseite |
| `web/ui/` | Weboberfläche als echte Dateien: `app.html`, `app.css`, `app.js` |
| `cli/` | Shell-Befehle (`linprint …`) und Support-Konsole |
| `plattform/linux/` | alles Linux-Spezifische: Boot-Helfer, CUPS, Wartung, Netzwerk, Debian-Paket |
| `plattform/windows/` | Windows-Teil (ab 2.1.1: Dienst, Windows-Drucker, Installer) – jetzt noch Platzhalter |
| `integrationen/` | NinjaOne, Action1, Checkmk, Uptime Kuma |

Die Reihenfolge steht in `MANIFEST.linux` bzw. `MANIFEST.windows`. Die Teile sind keine eigenständigen
Python-Module: sie werden der Reihe nach aneinandergehängt und teilen sich einen Namensraum – genau wie vorher
in einer Datei. Eine Zeile `#@include PFAD` wird beim Bauen durch den Inhalt der Datei ersetzt (so stecken HTML,
CSS und JavaScript der Weboberfläche weiterhin in `linprint.py`).

Ab 2.1.1 holt eine Zeile `#@plattform DATEI` die passende Datei aus `plattform/linux/` bzw. `plattform/windows/`
genau an diese Stelle (z. B. CUPS unter Linux, Windows-Spooler unter Windows). Jede Plattform muss die Datei haben.
`#@plattform? DATEI` ist optional: fehlt die Datei für eine Plattform, entfällt die Zeile. So stehen die
Linux-Stellen weiterhin an ihrem alten Ort, und `linprint.py` bleibt Byte für Byte gleich.

## Linux und Windows getrennt halten

| Fehler liegt in … | Korrektur in … | Wirkung |
|---|---|---|
| nur Windows (Dienst, Windows-Drucker, Installer) | `plattform/windows/` | Linux-Datei bleibt Byte für Byte gleich |
| nur Linux (systemd, CUPS, .deb) | `plattform/linux/` | Windows-Datei bleibt gleich |
| gemeinsamer Kern (Drucken, Rollen, Weboberfläche …) | `core/`, `render/`, `zebra/`, `web/` | gilt für beide – gewollt, der Fehler steckt in beiden |

- `tools/build.py` baut nie Teile der anderen Plattform hinein (Schutz im Code, Test prüft es).
- `tools/build.py --compare` zeigt mit der Prüfsumme, ob sich die Linux-Datei seit dem letzten Release geändert hat.
  Der Release-Workflow schreibt das in die Zusammenfassung. „Linux unverändert“ = Raspberry Pis brauchen kein Update.
- Im Zweifel gilt ein Windows-Fehler zuerst als Windows-Fehler; den Kern nur ändern, wenn er auch unter Linux
  nachweisbar ist.
- Release Notes: bei jedem Punkt Linux, Windows oder beide angeben.

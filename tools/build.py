#!/usr/bin/env python3
"""LinPrint aus den Quelldateien in src/ zu einer einzigen Datei zusammensetzen (ab 2.1.0).

Warum eine Datei? Update über GitHub, Rollback, .deb und die Verteilung per RMM holen genau eine Datei
(linprint.py + SHA256). So bleibt das für alle bestehenden Installationen gleich – entwickelt wird aber
in übersichtlichen Teilen.

    python3 tools/build.py                       linprint.py (Linux) neu schreiben
    python3 tools/build.py --check               nur prüfen, ob linprint.py zu src/ passt (Tests, Release)
    python3 tools/build.py --compare             Linux-Datei mit dem letzten Release vergleichen (SHA-256)
    python3 tools/build.py --platform windows    Windows-Datei nach dist/ bauen (Vorschau, ab 2.1.1)
    python3 tools/build.py --code-sha            Prüfsumme ohne Versionszeile (2.1.1, für den Updater)
    python3 tools/build.py --out X               an einen anderen Ort schreiben

Aufbau:
    src/MANIFEST.linux    Reihenfolge der Teile für Linux (eine Datei pro Zeile, # = Kommentar)
    src/MANIFEST.windows  dieselben gemeinsamen Teile, statt plattform/linux/ aber plattform/windows/
    src/**.py             Python-Teile. Sie sind keine eigenständigen Module: sie werden der Reihe nach
                          aneinandergehängt und teilen sich einen Namensraum (wie bisher in einer Datei).
    #@include PFAD        eine Zeile genau so wird durch den Inhalt von src/PFAD ersetzt – z. B. die
                          Weboberfläche (web/ui/app.html, .css, .js) oder der Boot-Helfer.
    #@plattform DATEI     (2.1.1) wie #@include, aber aus src/plattform/<plattform>/DATEI – so steht z. B. der
                          CUPS-Teil für Linux genau an der bisherigen Stelle, unter Windows der Spooler-Teil.
                          Die Datei muss für jede Plattform vorhanden sein.
    #@plattform? DATEI    (2.1.1) dasselbe, aber optional: fehlt die Datei für eine Plattform, entfällt die Zeile
                          (Zusätze, die nur eine Plattform braucht – die andere Datei bleibt Byte für Byte gleich).

Trennung Linux / Windows: Was nur in plattform/windows/ geändert wird, kann die Linux-Datei nicht verändern.
--compare zeigt das mit der Prüfsumme: „Linux unverändert“ = Raspberry Pis brauchen kein Update.
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
INCLUDE = "#@include "
PLATTFORM = "#@plattform "
PLATTFORM_OPT = "#@plattform? "
PLATFORMS = ("linux", "windows")
DEFAULT_OUT = {"linux": os.path.join(ROOT, "linprint.py"),
               "windows": os.path.join(ROOT, "dist", "linprint-windows.py")}


def read(rel):
    with open(os.path.join(SRC, rel), encoding="utf-8", newline="") as f:
        return f.read()


def parts(platform="linux"):
    out = []
    for line in read(f"MANIFEST.{platform}").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    other = [p for p in PLATFORMS if p != platform]
    wrong = [p for p in out if any(p.startswith(f"plattform/{o}/") for o in other)]
    if wrong:   # Schutz: nie Code der anderen Plattform hineinbauen
        raise SystemExit(f"MANIFEST.{platform} enthält Teile einer anderen Plattform: {', '.join(wrong)}")
    return out


def expand(text, seen=(), platform="linux"):
    res = []
    for line in text.splitlines(keepends=True):
        rel = None
        if line.startswith(INCLUDE):
            rel = line[len(INCLUDE):].strip()
        elif line.startswith(PLATTFORM) or line.startswith(PLATTFORM_OPT):
            opt = line.startswith(PLATTFORM_OPT)
            rel = f"plattform/{platform}/" + line[len(PLATTFORM_OPT if opt else PLATTFORM):].strip()
            if not os.path.exists(os.path.join(SRC, rel)):
                if opt:
                    continue
                raise SystemExit(f"#@plattform: {rel} fehlt – jede Plattform braucht diese Datei")
        if rel is None:
            res.append(line)
            continue
        if rel in seen:
            raise SystemExit(f"Zirkuläres #@include: {rel}")
        res.append(expand(read(rel), seen + (rel,), platform))
    return "".join(res)


def build(platform="linux"):
    return "".join(expand(read(p), (p,), platform) for p in parts(platform))


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def code_sha(data):
    """2.1.1: Prüfsumme ohne die Zeile VERSION = "…" (gleich wie code_sha() in LinPrint). Gleich = nur die Nummer
    ist neu – der Updater bietet dann kein Update an (Asset linprint.py.codesha256 im Release)."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(re.sub(rb'(?m)^VERSION = "[^"\n]*"\r?\n', b"", data)).hexdigest()


def last_release(skip=None):
    """Letzter Release-Tag (vX.Y.Z) im Repository ohne `skip` (die gerade gebaute Version) – None, wenn keiner da ist."""
    try:
        tags = subprocess.run(["git", "-C", ROOT, "tag", "--list", "v*", "--sort=-v:refname"],
                              capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return None
    tags = [t for t in tags if t != skip]
    return tags[0] if tags else None


def compare(text, ref=None):
    """Linux-Datei mit linprint.py aus einem Release vergleichen. Gibt (unverändert?, Text) zurück."""
    m = re.search(r'^VERSION = "([^"]+)"', text, re.M)
    ref = ref or last_release(skip=f"v{m.group(1)}" if m else None)
    if not ref:
        return None, "Kein Release-Tag gefunden – Vergleich nicht möglich"
    try:
        old = subprocess.run(["git", "-C", ROOT, "show", f"{ref}:linprint.py"], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None, f"linprint.py aus {ref} nicht lesbar"
    new_sha, old_sha = code_sha(text), code_sha(old)
    if new_sha == old_sha:
        return True, (f"Linux unverändert seit {ref} (Code-SHA-256 {new_sha[:16]}…, nur die Versionsnummer zählt nicht)"
                      " – Raspberry Pis bekommen kein Update angeboten")
    return False, f"Linux geändert seit {ref}: {old_sha[:16]}… → {new_sha[:16]}… (Code-SHA-256 ohne Versionszeile)"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--platform", choices=PLATFORMS, default="linux")
    ap.add_argument("--check", action="store_true", help="nur prüfen, nichts schreiben")
    ap.add_argument("--compare", nargs="?", const="", metavar="TAG",
                    help="Linux-Datei mit einem Release vergleichen (ohne TAG: letztes Release)")
    ap.add_argument("--code-sha", action="store_true",
                    help="Code-Prüfsumme (ohne Versionszeile) der gebauten Datei ausgeben – für linprint.py.codesha256")
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or DEFAULT_OUT[a.platform]
    text = build(a.platform)
    n = len(parts(a.platform))
    if a.compare is not None:
        if a.platform != "linux":
            print("--compare gilt nur für die Linux-Datei", file=sys.stderr)
            return 2
        same, msg = compare(text, a.compare or None)
        print(msg)
        return 0
    if a.code_sha:
        print(f"{code_sha(text)}  {os.path.basename(out)}")
        return 0
    if a.check:
        try:
            with open(out, encoding="utf-8", newline="") as f:
                cur = f.read()
        except OSError:
            cur = None
        if cur != text:
            print(f"{os.path.basename(out)} passt nicht zu src/ – bitte 'python3 tools/build.py"
                  f"{' --platform ' + a.platform if a.platform != 'linux' else ''}' ausführen", file=sys.stderr)
            return 1
        print(f"{os.path.basename(out)} ist aktuell ({n} Teile, {text.count(chr(10))} Zeilen)")
        return 0
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    note = " (für die .msi: packaging/windows/build.ps1)" if a.platform == "windows" else ""
    print(f"{out} geschrieben ({n} Teile, {text.count(chr(10))} Zeilen){note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

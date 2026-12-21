#!/usr/bin/env python3
"""LinPrint aus den Quelldateien in src/ zu einer einzigen linprint.py zusammensetzen (ab 2.1.0).

Warum eine Datei? Update über GitHub, Rollback, .deb und die Verteilung per RMM holen genau eine Datei
(linprint.py + SHA256). So bleibt das für alle bestehenden Installationen gleich – entwickelt wird aber
in übersichtlichen Teilen.

    python3 tools/build.py            linprint.py neu schreiben
    python3 tools/build.py --check    nur prüfen, ob linprint.py zu src/ passt (Tests, Release)
    python3 tools/build.py --out X    an einen anderen Ort schreiben

Aufbau:
    src/MANIFEST      Reihenfolge der Teile (eine Datei pro Zeile, # = Kommentar)
    src/**.py         Python-Teile. Sie sind keine eigenständigen Module: sie werden der Reihe nach
                      aneinandergehängt und teilen sich einen Namensraum (wie bisher in einer Datei).
    #@include PFAD    eine Zeile genau so wird durch den Inhalt von src/PFAD ersetzt – z. B. die
                      Weboberfläche (web/ui/app.html, .css, .js) oder der Boot-Helfer.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
INCLUDE = "#@include "


def read(rel):
    with open(os.path.join(SRC, rel), encoding="utf-8", newline="") as f:
        return f.read()


def parts():
    out = []
    for line in read("MANIFEST").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def expand(text, seen=()):
    res = []
    for line in text.splitlines(keepends=True):
        if line.startswith(INCLUDE):
            rel = line[len(INCLUDE):].strip()
            if rel in seen:
                raise SystemExit(f"Zirkuläres #@include: {rel}")
            res.append(expand(read(rel), seen + (rel,)))
        else:
            res.append(line)
    return "".join(res)


def build():
    return "".join(expand(read(p), (p,)) for p in parts())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="nur prüfen, nichts schreiben")
    ap.add_argument("--out", default=os.path.join(ROOT, "linprint.py"))
    a = ap.parse_args()
    text = build()
    if a.check:
        try:
            with open(a.out, encoding="utf-8", newline="") as f:
                cur = f.read()
        except OSError:
            cur = None
        if cur != text:
            print(f"linprint.py passt nicht zu src/ – bitte 'python3 tools/build.py' ausführen", file=sys.stderr)
            return 1
        print(f"linprint.py ist aktuell ({len(parts())} Teile, {text.count(chr(10))} Zeilen)")
        return 0
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    print(f"{a.out} geschrieben ({len(parts())} Teile, {text.count(chr(10))} Zeilen)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

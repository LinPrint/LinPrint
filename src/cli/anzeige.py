# ==========================================================================
# Schriftzug und Statusanzeige in der Shell
# ==========================================================================

_GLYPHS = {
    "L": ["██╗     ", "██║     ", "██║     ", "██║     ", "███████╗", "╚══════╝"],
    "I": ["██╗", "██║", "██║", "██║", "██║", "╚═╝"],
    "N": ["███╗   ██╗", "████╗  ██║", "██╔██╗ ██║", "██║╚██╗██║", "██║ ╚████║", "╚═╝  ╚═══╝"],
    "P": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔═══╝ ", "██║     ", "╚═╝     "],
    "R": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██║  ██║", "╚═╝  ╚═╝"],
    "T": ["████████╗", "╚══██╔══╝", "   ██║   ", "   ██║   ", "   ██║   ", "   ╚═╝   "],
}
_PRINT_GRADIENT = [80, 43, 37, 36, 30, 30]  # Petrol, oben hell → unten dunkel


def _fancy_terminal():
    enc = (getattr(sys.stdout, "encoding", "") or "").lower()
    return sys.stdout.isatty() and "utf" in enc and os.environ.get("TERM", "") not in ("dumb", "")


HEADER_BARCODE = "██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█"
HEADER_BAR_SHADES = (44, 43, 37, 36, 30, 29)  # Petrol, oben hell → unten dunkel
HEADER_DIGITS = "4 711202 617019 2"
HEADER_SUB = "Etiketten-Druckdienst für Zebra & CUPS"


def _logo_rows():
    rows = []
    for row in range(6):
        out = ""
        for idx, ch in enumerate("LINPRINT"):
            main, shade = (255, 244) if idx < 3 else (_PRINT_GRADIENT[row], 23)
            for c in _GLYPHS[ch][row] + " ":
                if c == "█":
                    out += f"\033[38;5;{main}m{c}"
                elif c.strip():
                    out += f"\033[38;5;{shade}m{c}"
                else:
                    out += c
        rows.append(out + "\033[0m")
    return rows


def header_lines(cols=None, right=None, force=False):
    """Kopf als Liste von Zeilen (ANSI). Breite ≥ 100: Rahmen mit Barcode und Logo,
    ≥ 76: Rahmen mit Logo, ≥ 70: Logo ohne Rahmen, sonst kleiner Schriftzug."""
    cols = cols or shutil.get_terminal_size((100, 24)).columns
    right = right or f"v{VERSION} · by {AUTHOR}"
    logo, lw = _logo_rows(), 67
    if cols < 70:
        if force:
            return [f"\033[38;5;36m{ln}\033[0m" for ln in BANNER.strip("\n").splitlines()] + \
                   [f"\033[2m{HEADER_SUB}\033[0m", f"\033[2m{right}\033[0m"]   # 2.0.5: bündig mit dem Schriftzug
        return [color("38;5;36", ln) for ln in BANNER.strip("\n").splitlines()] + \
               [color("2", HEADER_SUB), color("2", right)]
    if cols < 76:
        return ["  " + r for r in logo] + [f"  \033[1m{HEADER_SUB}\033[0m", f"  \033[38;5;244m{right}\033[0m"]
    room = cols - (2 + 4 + lw + 1 + 2)          # Platz für den Strichcode links vom Logo
    # die Fusszeile (Untertitel + rechter Text) braucht auch Platz neben dem Strichcode
    room = min(room, cols - (2 + 4 + len(HEADER_SUB) + len(right) + 2 + 1 + 2 + 1))
    bar = HEADER_BARCODE[:room] if room >= 12 else ""
    left = len(bar) + 4 if bar else 0
    inner = 2 + left + lw + 1
    o = lambda t: f"\033[38;5;30m{t}\033[0m"
    lines = [o("╭" + "─" * inner + "╮"), o("│") + " " * inner + o("│")]
    for i, r in enumerate(logo):
        b = f"\033[38;5;{HEADER_BAR_SHADES[i]}m{bar}\033[0m    " if bar else ""
        lines.append(o("│") + "  " + b + r + " " + o("│"))
    lines.append(o("│") + " " * inner + o("│"))
    gap = inner - 2 - left - len(HEADER_SUB) - len(right) - 2
    digits = f"\033[38;5;30m{(HEADER_DIGITS if len(bar) > len(HEADER_DIGITS) else HEADER_DIGITS.replace(' ', '')[:len(bar)]).center(len(bar))}\033[0m    " if bar else ""
    lines.append(o("│") + "  " + digits + f"\033[1m{HEADER_SUB}\033[0m" + " " * max(1, gap)
                 + f"\033[38;5;244m{right}\033[0m  " + o("│"))
    lines.append(o("╰" + "─" * inner + "╯"))
    return lines


def big_banner():
    """Grosser Kopf: eingerahmt, Barcode links, Schriftzug „LinPrint“ rechts."""
    if not _fancy_terminal():
        return color("38;5;37", BANNER.rstrip("\n"))
    return "\n".join(header_lines())


def _dot(level):
    return color({"ok": "32", "warn": "33", "error": "31"}.get(level, "2"), "●")


def _uptime(sec):
    d, rest = divmod(int(sec), 86400)
    h, m = rest // 3600, (rest % 3600) // 60
    return f"{d} T {h} Std" if d else (f"{h} Std {m} Min" if h else f"{m} Min")


def fetch_summary(cfg):
    """Status vom laufenden Dienst holen (nur lokal, schnell – nutzt dessen Zwischenspeicher)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    targets = []
    if cfg.getbool("network", "http_enabled"):
        targets.append(f"http://127.0.0.1:{cfg.get('network', 'api_port_http')}")
    if cfg.getbool("network", "https_enabled"):
        targets.append(f"https://127.0.0.1:{cfg.get('network', 'api_port_https')}")
    for base in targets:
        try:
            with opener.open(base + "/internal/summary", timeout=2) as r:
                return json.load(r)
        except Exception:
            continue
    return None


INTERNAL_TOKEN = secrets.token_hex(16)   # nur für Befehle aus der Web-Konsole (z.B. Neustart)


def internal_call(cfg, path, data=None):
    """Lokaler Aufruf an den laufenden Dienst (Warteschlange, Arbeitsplätze)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    bases = []
    if cfg.getbool("network", "http_enabled"):
        bases.append(f"http://127.0.0.1:{cfg.get('network', 'api_port_http')}")
    if cfg.getbool("network", "https_enabled"):
        bases.append(f"https://127.0.0.1:{cfg.get('network', 'api_port_https')}")
    last = None
    for base in bases:
        try:
            req = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                                         headers={"Content-Type": "application/json",
                                                  "X-LinPrint-Token": os.environ.get("LINPRINT_INTERNAL_TOKEN", "")})
            with opener.open(req, timeout=10) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                raise PrintError(json.load(e).get("error", str(e)))
            except ValueError:
                raise PrintError(str(e))
        except Exception as e:
            last = e
    raise PrintError(f"Der LinPrint-Dienst ist nicht erreichbar ({last}) – läuft er? sudo systemctl start linprint")


def _stc(p):
    """Zustand eines Druckers in Farbe: grün bereit, gelb Warnung, rot Störung (ohne Farbe als Text)."""
    c = {"Available": "32", "Printing": "32", "Warning": "33"}.get(p.get("status"), "31")
    return color(c, p.get("status_text") or p.get("status") or "")


def status_lines(cfg, summary):
    L = []

    def row(level, label, text):
        L.append(f"  {_dot(level)} {color('1', f'{label:<14}')}{text}")

    if summary:
        row("ok", "Dienst", f"läuft seit {_uptime(summary['uptime'])}" + color("2", f"  ·  {summary['web']}"))
        ps = summary.get("printers", [])
        if not ps:
            row("warn", "Drucker", "noch keiner eingerichtet – linprint discover -i")
        lv = lambda p: {"Available": "ok", "Warning": "warn", "Printing": "ok"}.get(p["status"], "error")
        if len(ps) == 1:      # ein Drucker: wie bisher eine Zeile mit Punkt
            p = ps[0]
            row(lv(p), "Drucker", f"{p['name']:<20} {_stc(p)}")
        elif ps:              # mehrere: ein Punkt für die Gesamtlage, Drucker mit Pfeil, getrennt nach Art
            bad = sum(1 for p in ps if lv(p) == "error")
            row("error" if bad == len(ps) else "warn" if bad else "ok", "Drucker",
                f"{len(ps) - bad} bereit" + (f" · {bad} gestört" if bad else ""))
            w = min(30, max(len(p["name"]) for p in ps))
            for kind, lab in (("raw", "Etikett"), ("system", "Büro (CUPS)")):
                grp = [p for p in ps if (p.get("type") == "system") == (kind == "system")]
                for i, p in enumerate(grp[:8]):
                    tag = format(lab if i == 0 else "", "<13")
                    L.append(f"    {color('2', tag)} → {p['name'][:30]:<{w}}  {_stc(p)}")
                if len(grp) > 8:
                    L.append(color("2", f"                    … und {len(grp) - 8} weitere (linprint printers)"))
        q = summary.get("queue", 0)
        row("warn" if q else "ok", "Warteschlange",
            (f"{q} Auftrag/Aufträge warten – linprint queue" if q else "leer") +
            color("2", f"  ·  heute {summary.get('today', 0)} Etiketten"))
        if summary.get("stations"):
            row("ok", "Arbeitsplätze", f"{summary['stations']} zugeordnet")
        up = summary.get("update") or {}
        if up.get("available"):
            row("warn", "Update", f"Version {up.get('latest')} verfügbar – sudo linprint update")
        elif up.get("latest"):
            row("ok", "Update", f"aktuell ({VERSION})")
        if summary.get("capture"):
            row("warn", "Mitschnitt", "aktiv – linprint capture show")
    else:
        en, ac = service_state()
        if ac == "active":
            row("warn", "Dienst", "läuft, antwortet aber nicht – linprint service logs")
        elif ac in ("inactive", "failed"):
            row("error", "Dienst", f"{'gestoppt' if ac == 'inactive' else 'fehlgeschlagen'} – sudo systemctl start linprint")
        else:
            row("warn", "Dienst", "nicht installiert – sudo linprint service install")
    return "\n".join(L)


def print_header(cfg, summary="fetch"):
    print(big_banner())
    print()
    print(status_lines(cfg, fetch_summary(cfg) if summary == "fetch" else summary))
    print()


def status_check(summary):
    """Für Überwachung (NinjaOne, Nagios …): (Exit-Code, Text). 0 = alles bereit, 1 = Störung, 2 = Dienst aus."""
    if not summary:
        return 2, "CRITICAL: LinPrint-Dienst antwortet nicht"
    ps = summary.get("printers", [])
    bad = [f"{p['name']}: {p.get('status_text') or p.get('status')}" for p in ps
           if p.get("status") not in ("Available", "Printing")]
    q = summary.get("queue", 0)
    if not ps:
        return 1, "WARNING: kein Drucker eingerichtet"
    if bad or q:
        return 1, "WARNING: " + "; ".join(bad + ([f"{q} Auftrag/Aufträge in der Warteschlange"] if q else []))
    return 0, f"OK: {len(ps)} Drucker bereit, heute {summary.get('today', 0)} Etiketten (LinPrint {summary.get('version')})"


def cmd_status(cfg, args):
    summary = fetch_summary(cfg)
    if getattr(args, "check", False):
        code, text = status_check(summary)
        print(text)
        raise SystemExit(code)
    if args.json:
        print(json.dumps(summary or {"running": False, "service": service_state()}, ensure_ascii=False, indent=2))
        return
    if args.motd and not sys.stdout.isatty():
        return
    if os.environ.get("LINPRINT_NO_BANNER") and not args.motd:
        print(status_lines(cfg, summary) + "\n")
        return
    print_header(cfg, summary)
    r = _run(["systemctl", "show", "-p", "ActiveEnterTimestamp", "--value", "linprint"])   # 2.0.9 (Punkt 115)
    since = (r.stdout or "").strip() if r.returncode == 0 else ""
    if since and since != "n/a":
        act = service_activity(cfg)
        print(color("2", f"  Dienst läuft seit {since}" + (f" · {act['start_reason']}" if act.get("start_reason") else "")))
    for name in label_unset(cfg):   # 2.0.9 (Punkt 102)
        print(color("33", f"  ● Etikettenformat für {name} nicht festgelegt") +
              color("2", f" → sudo linprint printer label {name} --fit fixed --fix 55,31,3,3"))
    if not args.motd:
        print(color("2", "  Befehle: linprint --help  ·  Diagnose: linprint doctor  ·  Drucker: linprint printers\n"))


MOTD_PATH = "/etc/profile.d/linprint.sh"
MOTD_SCRIPT = """# LinPrint: Schriftzug und Status beim Anmelden – abschalten mit: sudo linprint motd off
case $- in *i*) ;; *) return 0 2>/dev/null || exit 0 ;; esac
if [ -t 1 ] && command -v linprint >/dev/null 2>&1; then
  linprint status --motd 2>/dev/null
fi
"""


def set_motd(on):
    if on:
        with open(MOTD_PATH, "w") as f:
            f.write(MOTD_SCRIPT)
        os.chmod(MOTD_PATH, 0o644)
    elif os.path.exists(MOTD_PATH):
        os.remove(MOTD_PATH)


def cmd_motd(cfg, args):
    if args.action == "status":
        print("Status beim Anmelden: " + ("an" if os.path.exists(MOTD_PATH) else "aus"))
        return
    need_root(f"motd {args.action}")
    set_motd(args.action == "on")
    print("Beim nächsten Anmelden (SSH/Konsole) werden Schriftzug und Status angezeigt." if args.action == "on"
          else "Anzeige beim Anmelden abgeschaltet.")



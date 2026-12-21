# ==========================================================================
# Drucker auflisten
# ==========================================================================

def cups_available():
    return shutil.which("lpstat") is not None and shutil.which("lp") is not None


def cups_device_uris():
    if not shutil.which("lpstat"):
        return {}
    out = {}
    try:
        for line in _run(["lpstat", "-v"]).stdout.decode("utf-8", "replace").splitlines():
            m = re.match(r"^device for (\S+):\s*(\S+)", line)
            if m:
                out[m.group(1)] = m.group(2)
    except Exception:
        pass
    return out


def cups_printers():
    if not cups_available():
        return []
    result, uris = {}, cups_device_uris()
    try:
        for line in _run(["lpstat", "-p"]).stdout.decode("utf-8", "replace").splitlines():
            m = re.match(r"^printer\s+(\S+)\s+(.*)$", line)
            if m:
                rest = m.group(2).lower()
                result[m.group(1)] = "Disabled" if "disabled" in rest else ("Printing" if "printing" in rest else "Available")
        for name in _run(["lpstat", "-e"]).stdout.decode("utf-8", "replace").split():
            result.setdefault(name, "Available")
    except Exception as e:
        log.warning("CUPS-Abfrage fehlgeschlagen: %s", e)
    text = {"Available": "Bereit", "Disabled": "Deaktiviert", "Printing": "Druckt"}
    return [{"name": n, "type": "system", "status": s, "status_text": text[s], "uri": uris.get(n, "")}
            for n, s in sorted(result.items())]


def cups_default():
    if not cups_available():
        return ""
    try:
        m = re.search(r"destination:\s*(\S+)", _run(["lpstat", "-d"]).stdout.decode("utf-8", "replace"))
        return m.group(1) if m else ""
    except Exception:
        return ""


def raw_printers(cfg, check=True, zebra=False):
    out, plist = [], cfg.manual_printers()
    for p in plist:
        e = {"name": p["name"], "type": "usb" if p["conn"] == "usb" else "network", "conn": p["conn"],
             "ip": p.get("ip", ""), "port": str(p.get("port", "9100")), "device": p.get("device", ""),
             "language": p.get("language", "zpl"), "dpi": int(p.get("dpi") or 203), "model": p.get("model", "")}
        out.append(e)
    if check and out:
        def chk(pair):
            p, e = pair
            if zebra:
                e["status"], e["status_text"] = quick_status(p)
            elif p["conn"] == "usb":
                up = os.path.exists(resolve_usb(p))
                e["status"], e["status_text"] = ("Available", "Verbunden") if up else ("Unreachable", "Nicht verbunden")
            else:
                up = tcp_reachable(p["ip"], p["port"])
                e["status"], e["status_text"] = ("Available", "Erreichbar") if up else ("Unreachable", "Nicht erreichbar")
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            list(ex.map(chk, zip(plist, out)))
    return out


def zpl_printer_names(cfg):
    """2.0.7: Namen aller Etikettendrucker (ZPL) – nie als Dokumentdrucker (PDF) zulässig."""
    return {p["name"] for p in cfg.manual_printers() if (p.get("language") or "zpl") == "zpl"}


def check_document_printer(cfg, name):
    if name and name in zpl_printer_names(cfg):
        raise PrintError(f"„{name}“ ist ein Etikettendrucker (ZPL) – PDF-Dokumente werden nie an Zebra-Drucker geschickt. "
                         "Als Dokumentdrucker nur einen normalen Drucker (CUPS) wählen.")


def fix_document_printer(cfg):
    """Ist ein Etikettendrucker als Dokumentdrucker eingetragen (vor 2.0.7 möglich), auf „keiner“ zurücksetzen."""
    d = cfg.get("printers", "document")
    if d and d in zpl_printer_names(cfg):
        cfg.set("printers", "document", "")
        cfg.save()
        log.warning("Dokumentdrucker „%s“ zurückgesetzt: Etikettendrucker (ZPL) drucken keine PDF-Dokumente", d)
        return d
    return ""


def all_printers(cfg, check=True, zebra=False):
    printers = raw_printers(cfg, check, zebra)
    names = {p["name"] for p in printers}
    if not cups_on(cfg):
        return printers
    return printers + [p for p in cups_printers() if p["name"] not in names]


def _printer_index(cfg):
    """[(name, ip, typ)] aller eingerichteten Drucker (eigene + CUPS)."""
    out = [(p["name"], p.get("ip") or "", "raw") for p in cfg.manual_printers()]
    for name, uri in cups_device_uris().items():
        host = urlparse(uri).hostname or ""
        out.append((name, host, "system"))
    return out


def find_printer(cfg, token, strict=True):
    """Drucker per Name, IP, Hostname oder eindeutigem Namensanfang finden (für die Shell – Namen sind oft lang).
    strict=False: unbekannt → token unverändert zurück."""
    if not token:
        return token
    idx = _printer_index(cfg)
    t = token.strip()
    tl = t.lower()
    for name, _, _ in idx:
        if name == t:
            return name
    hits = [n for n, _, _ in idx if n.lower() == tl]
    if len(hits) == 1:
        return hits[0]
    hits = [n for n, ip, _ in idx if ip and ip.lower() == tl]          # IP oder Hostname wie in der URI
    if len(set(hits)) == 1:
        return hits[0]
    pre = [n for n, _, _ in idx if n.lower().startswith(tl)] or [n for n, _, _ in idx if tl in n.lower()]
    if len(set(pre)) == 1:
        return pre[0]
    if not hits and not pre and not re.fullmatch(r"[\d.]+", t):      # Hostname auflösen (erst zuletzt – DNS kann dauern)
        try:
            ip = socket.gethostbyname(t)
            hits = [n for n, x, _ in idx if x == ip]
            if len(set(hits)) == 1:
                return hits[0]
        except OSError:
            pass
    cands = sorted(set(hits or pre))
    if cands and strict:
        raise SystemExit(f"„{token}“ ist nicht eindeutig: {', '.join(cands)}")
    if strict:
        raise SystemExit(f"Kein Drucker „{token}“ gefunden (Name, IP, Hostname oder Namensanfang). Liste: linprint printers")
    return token


PRINTER_ARGS = {"remove-printer": ["name"], "rename-printer": ["old"], "zebra": ["name"], "printer": ["name"], "reprint": ["printer"],
                "stats": ["printer"], "last": ["printer"], "queue": ["printer"], "default": ["label", "document"],
                "test": ["printer"]}


def resolve_printer_args(cfg, args):
    for attr in PRINTER_ARGS.get(args.cmd, []):
        v = getattr(args, attr, None)
        if v:
            setattr(args, attr, find_printer(cfg, v, strict=args.cmd not in ("last", "stats")))
    if args.cmd == "test" and (getattr(args, "what", "") or "print") == "print" and getattr(args, "target", None):
        args.target = find_printer(cfg, args.target)


OFFICE_RE = re.compile(r"\b(HP|Hewlett|OfficeJet|LaserJet|DeskJet|ENVY|Brother|HL-\w+|MFC-\w+|DCP-\w+)", re.I)


def office_brand(text):
    t = text or ""
    if re.search(r"\bBrother\b|\b(HL|MFC|DCP)-[A-Z]?\d", t, re.I):
        return "Brother"
    if re.search(r"\bHP\b|Hewlett|OfficeJet|LaserJet|DeskJet|\bENVY\b", t, re.I):
        return "HP"
    return ""


def office_short_name(text):
    """Kurzer, eindeutiger CUPS-Name: 'HP OfficeJet Pro 8025e' → HP_OJ8025, 'Brother HL-L2350DW' → Brother_HL-L2350."""
    t = text or ""
    b = office_brand(t)
    if b == "Brother":
        m = re.search(r"\b((?:HL|MFC|DCP)-[A-Z]?\d{3,4})", t, re.I)
        return f"Brother_{m.group(1).upper()}" if m else "Brother"
    if b == "HP":
        fam = next((k for w, k in (("officejet", "OJ"), ("laserjet", "LJ"), ("deskjet", "DJ"), ("envy", "ENVY"))
                    if w in t.lower()), "")
        m = re.search(r"\b([A-Z]?\d{3,5})[a-z]{0,3}\b", re.sub(r"(?i)officejet|laserjet|deskjet|pro|mfp|series", " ", t))
        mod = m.group(1).upper() if m else ""
        return "HP_" + "_".join(x for x in (fam, mod) if x) if (fam or mod) else "HP"
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", t)[:24].strip("_")
    return base or "Buerodrucker"


def get_raw(cfg, name):
    for p in cfg.manual_printers():
        if p["name"] == name:
            return p
    raise ValueError(f"Drucker '{name}' ist kein direkt verbundener (RAW/USB) Drucker")




CUPSD_CONF = "/etc/cups/cupsd.conf"


def cups_keeps_files(path=None):
    """2.1.0: Bewahrt CUPS gedruckte Dokumente auf? (Standard: 1 Tag in /var/spool/cups) True/False, None = unbekannt."""
    try:
        with open(path or CUPSD_CONF, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    m = None
    for m in re.finditer(r"(?im)^\s*PreserveJobFiles\s+(\S+)", text):
        pass
    return not (m and m.group(1).lower() in ("no", "off", "false", "0"))


def cups_stop_keeping_files(path=None):
    """PreserveJobFiles No setzen (Verlauf ohne Inhalte bleibt). True = geändert."""
    path = path or CUPSD_CONF
    if cups_keeps_files(path) is not True:
        return False
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    text = re.sub(r"(?im)^\s*PreserveJobFiles\s+\S+.*$\n?", "", text)
    text = text.rstrip("\n") + "\n# LinPrint 2.1.0: gedruckte Dokumente nicht aufbewahren (Patientendaten)\nPreserveJobFiles No\n"
    tmp = path + ".linprint"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        st = os.stat(path)
        os.chmod(tmp, st.st_mode & 0o777)
        os.chown(tmp, st.st_uid, st.st_gid)
    except OSError:
        pass
    os.replace(tmp, path)
    return True

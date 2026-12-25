# --- Windows (2.1.1): Windows-Drucker statt CUPS ---------------------------------------------------------
# Die Funktionsnamen bleiben (cups_…), damit der gemeinsame Code unverändert bleibt. Abfrage direkt über den
# Spooler; nur für seltene Einstellungen und Netzwerkangaben wird PowerShell gestartet.

def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def _ps(script, timeout=30):
    exe = shutil.which("powershell.exe") or "powershell.exe"
    return _run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script], timeout=timeout)


def _ps_json(script, timeout=30):
    r = _ps(script + " | ConvertTo-Json -Compress -Depth 3", timeout=timeout)
    text = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode != 0 or not text:
        return []
    data = json.loads(text)
    return data if isinstance(data, list) else [data]


_WIN_PRINTERS = {"time": 0, "list": []}


def _port_host(port):
    """IP bzw. Name hinter einem „Standard TCP/IP Port“ (aus der Registrierung)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SYSTEM\CurrentControlSet\Control\Print\Monitors\Standard TCP/IP Port\Ports" + "\\" + port) as k:
            for name in ("HostName", "IPAddress"):
                try:
                    v = str(winreg.QueryValueEx(k, name)[0]).strip()
                    if v:
                        return v
                except OSError:
                    pass
    except (ImportError, OSError):
        pass
    return ""


def _enum_printers():
    """Für alle Benutzer eingerichtete Windows-Drucker (EnumPrinters, Stufe 2) – direkt, ohne PowerShell."""
    import ctypes
    from ctypes import wintypes as wt
    P = ctypes.c_void_p

    class INFO2(ctypes.Structure):
        _fields_ = [("server", wt.LPWSTR), ("name", wt.LPWSTR), ("share", wt.LPWSTR), ("port", wt.LPWSTR),
                    ("driver", wt.LPWSTR), ("comment", wt.LPWSTR), ("location", wt.LPWSTR), ("devmode", P),
                    ("sep", wt.LPWSTR), ("proc", wt.LPWSTR), ("dtype", wt.LPWSTR), ("params", wt.LPWSTR), ("sec", P),
                    ("attributes", wt.DWORD), ("priority", wt.DWORD), ("defprio", wt.DWORD), ("start", wt.DWORD),
                    ("until", wt.DWORD), ("status", wt.DWORD), ("jobs", wt.DWORD), ("ppm", wt.DWORD)]
    ws = ctypes.WinDLL("winspool.drv", use_last_error=True)
    ws.EnumPrintersW.argtypes = [wt.DWORD, wt.LPWSTR, wt.DWORD, P, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(wt.DWORD)]
    need, n = wt.DWORD(0), wt.DWORD(0)
    ws.EnumPrintersW(2 | 4, None, 2, None, 0, ctypes.byref(need), ctypes.byref(n))   # LOCAL | CONNECTIONS
    if not need.value:
        return []
    buf = ctypes.create_string_buffer(need.value)
    if not ws.EnumPrintersW(2 | 4, None, 2, buf, need.value, ctypes.byref(need), ctypes.byref(n)):
        raise ctypes.WinError(ctypes.get_last_error())
    size = wt.DWORD(256)
    dbuf = ctypes.create_unicode_buffer(256)
    dflt = dbuf.value if ws.GetDefaultPrinterW(dbuf, ctypes.byref(size)) else ""
    out = []
    for p in ctypes.cast(buf, ctypes.POINTER(INFO2))[:n.value]:
        st = p.status
        text = ("Paused" if st & 0x1 else "Offline" if (st & 0x80 or p.attributes & 0x400) else
                "Error" if st & (0x2 | 0x8 | 0x10 | 0x400000) else "Printing" if st & (0x400 | 0x4000) else "Normal")
        port = p.port or ""
        out.append({"name": p.name or "", "status": text, "port": port, "host": _port_host(port), "driver": p.driver or "",
                    "keep": bool(p.attributes & 0x100), "default": (p.name or "") == dflt})
    return out


def _win_printers(max_age=5):
    """Windows-Drucker: [{name, status, port, host, driver, keep, default}] – 5 s zwischengespeichert."""
    if time.time() - _WIN_PRINTERS["time"] < max_age:
        return _WIN_PRINTERS["list"]
    out = []
    try:
        out = _enum_printers()
    except Exception as e:
        log.warning("Windows-Drucker nicht abfragbar: %s", e)
    _WIN_PRINTERS.update(time=time.time(), list=out)
    return out


# virtuelle Drucker, die nie ein Ziel für Praxis-Dokumente sind (ein Dienst kann kein „Speichern unter“ zeigen)
_WIN_VIRTUAL = re.compile(r"(PDF|\bXPS\b|OneNote|\bFax\b|Send To|Snagit|ImagePrinter|Journal|Remote ?desktop|umgeleitet|redirected)", re.I)
_WIN_VIRTUAL_PORT = re.compile(r"^(PORTPROMPT:|FILE:|NUL:?|SHRFAX:|PXCL|TS\d+|\\\\\.\\pipe\\)", re.I)
_WIN_ZEBRA = re.compile(r"(ZDesigner|Zebra|ZPL)", re.I)


def _win_is_virtual(p):
    return not p["name"] or bool(_WIN_VIRTUAL.search(p["name"]) or _WIN_VIRTUAL_PORT.search(p["port"]))


def _win_is_zebra(p):
    return bool(_WIN_ZEBRA.search(p["driver"] + " " + p["name"]))


# 2.1.5 (Punkt 34): LinPrint benutzt nur Windows-Drucker, die jemand ausgewählt hat – nie einfach alle, die in Windows
# noch eingetragen sind (auch alte aus einem anderen Netz)
def win_choice_path():
    return os.path.join(SERVE_CFG[0].root if SERVE_CFG[0] else find_root(), "config", "windows-drucker.json")


def win_chosen():
    data = _jread(win_choice_path())
    return [str(n) for n in data] if isinstance(data, list) else []


def win_choose(name, on=True):
    names = [n for n in win_chosen() if n != name] + ([name] if on else [])
    os.makedirs(os.path.dirname(win_choice_path()), exist_ok=True)
    _jwrite(win_choice_path(), names)
    _WIN_PRINTERS["time"] = 0


def win_choice_init(cfg):
    """Erster Start mit 2.1.5: nur übernehmen, was ausdrücklich als Dokumentdrucker eingestellt war."""
    if os.path.exists(win_choice_path()):
        return
    own_ = {p["name"] for p in cfg.manual_printers()}
    want = [cfg.get("printers", "document")] + [s.get("document") for s in load_stations(cfg)]
    os.makedirs(os.path.dirname(win_choice_path()), exist_ok=True)
    _jwrite(win_choice_path(), [n for n in dict.fromkeys(want) if n and n not in own_ and not _WIN_VIRTUAL.search(n)])


def win_offer():
    """Windows-Drucker, die im Suchfenster zur Auswahl stehen: ohne virtuelle und ohne Zebra (die gehören zu den Etiketten)."""
    return [p for p in _win_printers() if not _win_is_virtual(p) and not _win_is_zebra(p)]


def cups_available():
    return os.name == "nt"


def cups_device_uris():
    if not cups_available():
        return {}
    out, chosen = {}, set(win_chosen())
    for p in _win_printers():
        if p["name"] not in chosen:
            continue
        if p["host"]:
            out[p["name"]] = f"socket://{p['host']}:9100"
        elif p["port"].upper().startswith("USB"):
            out[p["name"]] = f"usb://{p['port']}"
        else:
            out[p["name"]] = f"winspool://{p['port']}"
    return out


def cups_printers():
    if not cups_available():
        return []
    text = {"Available": "Bereit", "Disabled": "Deaktiviert", "Printing": "Druckt"}
    uris, res, there = cups_device_uris(), [], {p["name"]: p for p in _win_printers()}
    for name in sorted(win_chosen(), key=str.lower):
        p = there.get(name)
        st = p["status"].lower() if p else "weg"
        s = "Printing" if "print" in st else ("Disabled" if st in ("paused", "offline", "error", "weg") else "Available")
        res.append({"name": name, "type": "system", "status": s, "uri": uris.get(name, ""),
                    "status_text": {"offline": "Nicht verbunden", "weg": "In Windows nicht mehr vorhanden"}.get(st, text[s])})
    return res


def cups_default():
    if not cups_available():
        return ""
    chosen = set(win_chosen())
    return next((p["name"] for p in _win_printers() if p["default"] and p["name"] in chosen), "")

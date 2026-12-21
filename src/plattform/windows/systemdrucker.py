# --- Windows (2.1.1): Windows-Drucker statt CUPS ---------------------------------------------------------
# Die Funktionsnamen bleiben (cups_…), damit der gemeinsame Code unverändert bleibt. Abfrage über PowerShell
# (Get-Printer, PrintManagement – ab Windows 8 / Server 2012 vorhanden).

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


def _win_printers(max_age=5):
    """Windows-Drucker: [{name, status, port, host, driver, keep, default}] – 5 s zwischengespeichert."""
    if time.time() - _WIN_PRINTERS["time"] < max_age:
        return _WIN_PRINTERS["list"]
    out = []
    try:
        ports = {p.get("Name"): p.get("PrinterHostAddress") or "" for p in
                 _ps_json("Get-PrinterPort | Select-Object Name,PrinterHostAddress")}
        dflt = _ps("(Get-CimInstance Win32_Printer -Filter 'Default=TRUE').Name").stdout.decode("utf-8", "replace").strip()
        for p in _ps_json("Get-Printer | Select-Object Name,PortName,DriverName,KeepPrintedJobs,"
                          "@{n='Status';e={[string]$_.PrinterStatus}}"):
            port = p.get("PortName") or ""
            out.append({"name": p.get("Name") or "", "status": p.get("Status") or "Normal", "port": port,
                        "host": ports.get(port, ""), "driver": p.get("DriverName") or "",
                        "keep": bool(p.get("KeepPrintedJobs")), "default": p.get("Name") == dflt})
    except Exception as e:
        log.warning("Windows-Drucker nicht abfragbar: %s", e)
    _WIN_PRINTERS.update(time=time.time(), list=out)
    return out


# virtuelle Drucker, die nie ein Ziel für Praxis-Dokumente sind
_WIN_VIRTUAL = re.compile(r"(Microsoft (Print to PDF|XPS)|OneNote|Fax|Send To|An OneNote)", re.I)


def cups_available():
    return os.name == "nt" and shutil.which("powershell.exe") is not None


def cups_device_uris():
    if not cups_available():
        return {}
    out = {}
    for p in _win_printers():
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
    uris, res = cups_device_uris(), []
    for p in sorted(_win_printers(), key=lambda x: x["name"].lower()):
        if not p["name"] or _WIN_VIRTUAL.search(p["name"]):
            continue
        st = p["status"].lower()
        s = "Printing" if "print" in st else ("Disabled" if st in ("paused", "offline", "error") else "Available")
        res.append({"name": p["name"], "type": "system", "status": s, "status_text": text[s], "uri": uris.get(p["name"], "")})
    return res


def cups_default():
    if not cups_available():
        return ""
    return next((p["name"] for p in _win_printers() if p["default"] and not _WIN_VIRTUAL.search(p["name"])), "")

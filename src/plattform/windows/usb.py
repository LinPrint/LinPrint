# --- Windows (2.1.1): USB-Zebra über den Windows-Spooler -------------------------------------------------
# Unter Windows gibt es kein /dev/usb/lp*. Ein per USB angeschlossener Zebra wird mit dem ZDesigner-Treiber
# als Windows-Drucker eingerichtet; LinPrint schickt die ZPL-Daten als RAW-Auftrag an diesen Drucker
# (Spooler → USB). „device“ ist der Name des Windows-Druckers. Antworten (Status, SGD) gibt es über den
# Spooler nicht – Status/Format lesen geht nur per Netzwerk (TCP 9100).

_ZEBRA_DRIVER = re.compile(r"(ZDesigner|Zebra|ZPL)", re.I)


def usb_device_id(dev):
    """Angaben zu einem Windows-Drucker (Hersteller, Modell, Sprache) – wie die IEEE-1284-ID unter Linux."""
    p = next((x for x in _win_printers() if x["name"] == dev), None)
    if p is None:
        raise OSError(errno.ENOENT, "Windows-Drucker nicht gefunden")
    zebra = bool(_ZEBRA_DRIVER.search(p["driver"] + " " + p["name"]))
    return {"mfg": "Zebra" if zebra else "", "model": p["driver"] or p["name"], "cmd": "ZPL" if zebra else "",
            "serial": p["port"]}


def usb_lp_devices():
    out = []
    for p in _win_printers():
        zebra = _win_is_zebra(p)
        # 2.1.5 (Punkt 35): Zebra mit ZDesigner-Treiber an jedem lokalen Anschluss (auch LPT1:), übrige nur an USB.
        # Zebra an einem Netzwerk-Anschluss findet die Netzwerksuche – dort kann LinPrint auch den Status lesen.
        if _win_is_virtual(p) or not (p["port"].upper().startswith("USB") or (zebra and not p["host"] and not p["port"].upper().startswith("WSD"))):
            continue
        out.append({"mfg": "Zebra" if zebra else "", "model": p["driver"] or p["name"], "cmd": "ZPL" if zebra else "",
                    "serial": p["port"], "device": p["name"]})
    return out


def _usb_key(info):
    return f"{info.get('model', '')}|{info.get('serial', '')}"


def resolve_usb(p):
    """Windows-Drucker per Name; wurde er umbenannt, über Treiber + USB-Port wiederfinden."""
    dev, key = p.get("device", ""), p.get("usb_id", "")
    names = {x["name"] for x in _win_printers()}
    if dev in names or not key:
        return dev
    for d in usb_lp_devices():
        if _usb_key(d) == key:
            return d["device"]
    return dev


def _spool_raw(printer, data, title="LinPrint"):
    """Daten unverändert (RAW) an einen Windows-Drucker – Zebra per USB oder Büro-Drucker mit ZPL/PCL."""
    import ctypes
    from ctypes import wintypes
    ws = ctypes.WinDLL("winspool.drv", use_last_error=True)

    class DOC_INFO_1(ctypes.Structure):
        _fields_ = [("pDocName", wintypes.LPWSTR), ("pOutputFile", wintypes.LPWSTR), ("pDatatype", wintypes.LPWSTR)]

    ws.OpenPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p]
    ws.StartDocPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(DOC_INFO_1)]
    ws.WritePrinter.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    for fn in (ws.StartPagePrinter, ws.EndPagePrinter, ws.EndDocPrinter, ws.ClosePrinter):
        fn.argtypes = [wintypes.HANDLE]
    h = wintypes.HANDLE()
    if not ws.OpenPrinterW(printer, ctypes.byref(h), None):
        raise PrintError(f"Windows-Drucker '{printer}' nicht gefunden (Fehler {ctypes.get_last_error()})")
    try:
        di = DOC_INFO_1(title, None, "RAW")   # neutraler Auftragsname (keine Patientendaten im Spooler-Verlauf)
        if not ws.StartDocPrinterW(h, 1, ctypes.byref(di)):
            raise PrintError(f"Windows-Drucker '{printer}': Auftrag nicht angenommen (Fehler {ctypes.get_last_error()})")
        try:
            ws.StartPagePrinter(h)
            buf = ctypes.create_string_buffer(bytes(data), len(data))
            done = wintypes.DWORD(0)
            if not ws.WritePrinter(h, buf, len(data), ctypes.byref(done)) or done.value != len(data):
                raise PrintError(f"Windows-Drucker '{printer}': nur {done.value} von {len(data)} Bytes gesendet")
            ws.EndPagePrinter(h)
        finally:
            ws.EndDocPrinter(h)
    finally:
        ws.ClosePrinter(h)


class Link:
    """Verbindung zu einem RAW-Drucker: TCP 9100 (bidirektional) oder USB über den Windows-Spooler (nur senden)."""

    def __init__(self, p, timeout=5.0):
        self.p, self.timeout, self.sock, self.fd = p, timeout, None, None
        self.spool, self.buf = None, bytearray()

    def __enter__(self):
        if self.p.get("conn") == "usb":
            dev = resolve_usb(self.p)
            if not dev or dev not in {x["name"] for x in _win_printers()}:
                raise PrintError(f"USB-Drucker nicht verbunden bzw. nicht als Windows-Drucker eingerichtet ({self.p.get('device')})")
            self.spool = dev
        else:
            try:
                self.sock = socket.create_connection((self.p["ip"], int(self.p.get("port") or 9100)),
                                                     timeout=self.timeout)
            except OSError as e:
                raise PrintError(f"{self.p.get('ip')}:{self.p.get('port', 9100)} nicht erreichbar ({e})")
        return self

    def send(self, data):
        if self.sock:
            self.sock.sendall(data)
        else:
            self.buf += data      # Spooler: alles in einem Auftrag beim Schliessen

    def read(self, timeout=2.0, until=None, idle=None):
        if not self.sock:
            return b""            # über den Spooler gibt es keine Antwort vom Drucker
        buf, end = b"", time.time() + timeout
        while time.time() < end:
            wait = max(0.0, end - time.time())
            if idle and buf:
                wait = min(wait, idle)
            r, _, _ = select.select([self.sock], [], [], wait)
            if not r:
                break
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            buf += chunk
            if until and until(buf):
                break
        return buf

    def __exit__(self, exc_type, *a):
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            self.sock.close()
        if self.spool and self.buf and exc_type is None:
            _spool_raw(self.spool, bytes(self.buf), "linprint-zpl")

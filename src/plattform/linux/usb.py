def usb_device_id(dev):
    """IEEE-1284-Geräte-ID eines /dev/usb/lpX (Hersteller, Modell, Sprache)."""
    import fcntl
    buf = bytearray(1024)
    req = (2 << 30) | (1024 << 16) | (ord("P") << 8) | 1  # LPIOC_GET_DEVICE_ID
    fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, req, buf)
    finally:
        os.close(fd)
    ln = int.from_bytes(buf[:2], "big")
    return parse_ieee1284(bytes(buf[2:ln]).decode("utf-8", "replace"))


def usb_lp_devices():
    out = []
    for dev in sorted(glob.glob("/dev/usb/lp*")):
        try:
            info = usb_device_id(dev)
        except OSError as e:
            info = {"mfg": "", "model": "", "cmd": "", "serial": "", "error": e.strerror}
        info["device"] = dev
        out.append(info)
    return out


def _usb_key(info):
    return f"{info.get('model', '')}|{info.get('serial', '')}"


def resolve_usb(p):
    """Gerätepfad finden – auch wenn sich lp0/lp1 nach dem Umstecken ändert."""
    dev, key = p.get("device", ""), p.get("usb_id", "")
    if not key:
        return dev
    try:
        if os.path.exists(dev) and _usb_key(usb_device_id(dev)) == key:
            return dev
    except OSError:
        if os.path.exists(dev):
            return dev
    for d in usb_lp_devices():
        if _usb_key(d) == key:
            return d["device"]
    return dev


class Link:
    """Bidirektionale Verbindung zu einem RAW-Drucker (TCP 9100 oder USB)."""

    def __init__(self, p, timeout=5.0):
        self.p, self.timeout, self.sock, self.fd = p, timeout, None, None

    def __enter__(self):
        if self.p.get("conn") == "usb":
            dev = resolve_usb(self.p)
            if not dev or not os.path.exists(dev):
                raise PrintError(f"USB-Drucker nicht verbunden ({self.p.get('device')})")
            try:
                self.fd = os.open(dev, os.O_RDWR)
            except OSError as e:
                raise PrintError(f"{dev}: {e.strerror}")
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
            view = memoryview(data)
            while view:
                view = view[os.write(self.fd, view):]

    def read(self, timeout=2.0, until=None, idle=None):
        """Antwort lesen bis `until` erfüllt ist oder `timeout` abläuft. idle: nach den ersten Daten aufhören,
        wenn so lange nichts mehr kommt (2.0.9: manche Zebras antworten knapper → sonst immer volles Timeout)."""
        buf, end = b"", time.time() + timeout
        fd = self.sock.fileno() if self.sock else self.fd
        while time.time() < end:
            wait = max(0.0, end - time.time())
            if idle and buf:
                wait = min(wait, idle)
            r, _, _ = select.select([fd], [], [], wait)
            if not r:
                break
            chunk = self.sock.recv(4096) if self.sock else os.read(self.fd, 4096)
            if not chunk:
                if self.sock:
                    break
                time.sleep(0.05)
                continue
            buf += chunk
            if until and until(buf):
                break
        return buf

    def __exit__(self, *a):
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            self.sock.close()
        if self.fd is not None:
            os.close(self.fd)

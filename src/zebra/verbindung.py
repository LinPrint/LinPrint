# ==========================================================================
# Druckerverbindungen (Netzwerk / USB) und Zebra
# ==========================================================================

class PrintError(Exception):
    pass


def tcp_reachable(ip, port, timeout=1.5):
    try:
        with socket.create_connection((ip, int(port)), timeout=timeout):
            return True
    except Exception:
        return False


def parse_ieee1284(s):
    d = {}
    for part in s.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip().upper()] = v.strip()
    return {"mfg": d.get("MFG") or d.get("MANUFACTURER", ""), "model": d.get("MDL") or d.get("MODEL", ""),
            "cmd": d.get("CMD") or d.get("COMMAND SET", ""), "serial": d.get("SN") or d.get("SERN", "")}


#@plattform usb.py


PRINTER_LOCKS = collections.defaultdict(threading.Lock)


def _stx_blocks(b):
    return [m.decode("latin-1").strip() for m in re.findall(rb"\x02([^\x03]*)\x03", b)]


DPMM_TO_DPI = {6: 152, 8: 203, 12: 300, 24: 600}


def zebra_info(link):
    """~HI: Modell, Firmware, Auflösung."""
    link.send(b"~HI\r\n")
    blocks = _stx_blocks(link.read(2.5, until=lambda b: b"\x03" in b, idle=0.4))
    if not blocks:
        return None
    f = [x.strip() for x in blocks[0].split(",")]
    dpmm = int(f[2]) if len(f) > 2 and f[2].isdigit() else None
    return {"model": f[0], "firmware": f[1] if len(f) > 1 else "",
            "dpi": DPMM_TO_DPI.get(dpmm), "memory": f[3] if len(f) > 3 else ""}


def zebra_status(link):
    """~HS: Papier, Druckkopf, Pause, Farbband, Temperatur."""
    link.send(b"~HS\r\n")
    blocks = _stx_blocks(link.read(2.5, until=lambda b: b.count(b"\x03") >= 3, idle=0.4))
    if len(blocks) < 2:
        return None
    s1, s2 = blocks[0].split(","), blocks[1].split(",")

    def flag(lst, i):
        return len(lst) > i and lst[i].strip() == "1"

    st = {"paper_out": flag(s1, 1), "paused": flag(s1, 2), "buffer_full": flag(s1, 5),
          "under_temp": flag(s1, 10), "over_temp": flag(s1, 11),
          "head_open": flag(s2, 2), "ribbon_out": flag(s2, 3),
          "formats_waiting": int(s1[4]) if len(s1) > 4 and s1[4].strip().isdigit() else 0}
    texts = {"head_open": "Druckkopf offen", "paper_out": "Papier leer", "ribbon_out": "Farbband leer",
             "paused": "Pausiert", "buffer_full": "Puffer voll", "over_temp": "Druckkopf zu heiss",
             "under_temp": "Druckkopf zu kalt"}
    st["problems"] = [t for k, t in texts.items() if st[k]]
    return st


ZEBRA_VARS = [
    ("device.friendly_name", "Gerätename"),
    ("device.unique_id", "Seriennummer"),
    ("appl.name", "Firmware"),
    ("print.tone", "Druckdichte"),
    ("media.speed", "Geschwindigkeit (ips)"),
    ("ezpl.print_method", "Druckverfahren"),
    ("ezpl.media_type", "Medienerkennung"),
    ("ezpl.print_width", "Druckbreite (Punkte)"),
    ("zpl.label_length", "Etikettenlänge (Punkte)"),
    ("odometer.total_print_length", "Gedruckte Länge"),
    ("odometer.total_label_count", "Gedruckte Etiketten (Drucker)"),
]


def zebra_getvars(link, names):
    """SGD-Variablen lesen (Link-OS-Drucker wie ZD410/ZD411). 2.0.9: einzeln nacheinander – fehlt eine Antwort
    (ältere Firmware), verrutschen die übrigen Werte nicht mehr in die falsche Zeile."""
    out = {}
    for n in names:
        link.send(f'! U1 getvar "{n}"\r\n'.encode())
        raw = link.read(1.2, until=lambda b: b.count(b'"') >= 2, idle=0.5)
        m = re.search(rb'"([^"]*)"', raw)
        v = m.group(1).decode("utf-8", "replace").strip() if m else ""
        out[n] = "" if v == "?" else v
    return out


def zebra_details(p):
    """Vollständige Abfrage für die Zebra-Ansicht."""
    with PRINTER_LOCKS[p["name"]]:
        with Link(p, timeout=4) as link:
            info = zebra_info(link) or {}
            status = zebra_status(link)
            sgd = zebra_getvars(link, [n for n, _ in ZEBRA_VARS])
    return {"info": info, "status": status, "vars": [{"key": k, "label": l, "value": sgd.get(k, "")} for k, l in ZEBRA_VARS],
            "reachable": True}


def quick_status(p):
    """Kurzstatus für Listen: (status, text)."""
    try:
        if p.get("language") == "zpl":
            with PRINTER_LOCKS[p["name"]]:
                with Link(p, timeout=1.5) as link:
                    st = zebra_status(link)
            if st is None:
                return "Available", "Bereit"
            if st["problems"]:
                return "Warning", ", ".join(st["problems"])
            return "Available", "Bereit"
        if p.get("conn") == "usb":
            return ("Available", "Verbunden") if os.path.exists(resolve_usb(p)) else ("Unreachable", "Nicht verbunden")
        return ("Available", "Erreichbar") if tcp_reachable(p["ip"], p["port"]) else ("Unreachable", "Nicht erreichbar")
    except PrintError:
        return "Unreachable", "Nicht erreichbar" if p.get("conn") != "usb" else "Nicht verbunden"
    except OSError as e:
        return "Unreachable", str(e)


ZEBRA_ACTIONS = {
    "calibrate": (b"~JC", "Medien kalibrieren"),
    "config": (b"~WC", "Konfigurationsetikett drucken"),
    "feed": (b"~PH", "Etikettenvorschub"),
    "pause": (b"~PP", "Pausieren"),
    "resume": (b"~PS", "Fortsetzen"),
    "cancel": (b"~JA", "Alle Aufträge im Drucker löschen"),
    "reset": (b"~JR", "Drucker neu starten"),
}


def zebra_action(p, action):
    if action not in ZEBRA_ACTIONS:
        raise ValueError("Unbekannte Aktion")
    with PRINTER_LOCKS[p["name"]]:
        with Link(p) as link:
            link.send(ZEBRA_ACTIONS[action][0] + b"\r\n")
    if action in ("calibrate", "reset"):   # 2.1.2: Länge wird neu gemessen
        ROLL_LEN.pop(p["name"], None)
        _LABEL_GEOM.pop(p["name"], None)
    log.info("Zebra %s: %s", p["name"], ZEBRA_ACTIONS[action][1])


def zebra_settings(p, darkness=None, speed=None, method=None, media=None, width=None, length=None):
    """Einstellungen setzen und dauerhaft im Drucker speichern (^JUS)."""
    pre, cmd = b"", []
    if darkness not in (None, ""):
        d = int(float(darkness))
        if not 0 <= d <= 30:
            raise ValueError("Druckdichte 0–30")
        pre = f"~SD{d:02d}".encode()
    if speed not in (None, ""):
        s = int(float(speed))
        if not 1 <= s <= 14:
            raise ValueError("Geschwindigkeit 1–14 ips")
        cmd.append(f"^PR{s}")
    if method:
        cmd.append({"direct": "^MTD", "transfer": "^MTT"}[method])
    if media:
        cmd.append({"gap": "^MNY", "mark": "^MNM", "continuous": "^MNN"}[media])
    if width not in (None, ""):
        cmd.append(f"^PW{int(width)}")
    if length not in (None, ""):
        cmd.append(f"^LL{int(length)}")
    if not pre and not cmd:
        raise ValueError("Keine Einstellung angegeben")
    data = pre + ("^XA" + "".join(cmd) + "^JUS^XZ\r\n").encode()
    with PRINTER_LOCKS[p["name"]]:
        with Link(p) as link:
            link.send(data)
    log.info("Zebra %s: Einstellungen gespeichert (%s)", p["name"], data.decode().strip())


def zebra_send(p, zpl, read_reply=True):
    """Beliebige ZPL/SGD-Befehle senden, Antwort zurückgeben."""
    with PRINTER_LOCKS[p["name"]]:
        with Link(p) as link:
            link.send(zpl.encode("utf-8") + (b"" if zpl.endswith("\n") else b"\r\n"))
            return link.read(2.0).decode("latin-1") if read_reply else ""


def detect_dpi(p):
    try:
        with Link(p, timeout=3) as link:
            info = zebra_info(link)
        return (info or {}).get("dpi"), (info or {}).get("model", "")
    except Exception:
        return None, ""



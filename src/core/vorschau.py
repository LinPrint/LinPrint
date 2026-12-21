# --------------------------------------------------------------------------
# Vorschau: das Bild, das nach der Umwandlung an den Zebra geht
# --------------------------------------------------------------------------

def bitmap_to_png(w, h, bits):
    """1-Bit-Bitmap (1 = schwarz) als PNG."""
    bpr = (w + 7) // 8
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += bytes(b ^ 0xFF for b in bits[y * bpr:(y + 1) * bpr])
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 1, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def preview_pages(data, kind, dpi=203, max_pages=4, printer=None):
    """PDF/SVG wie bei der Umwandlung rastern. Gibt [(breite, höhe, png)] zurück."""
    kind = (kind or detect_kind(data) or "").lower()
    if kind == "png":
        data, kind = png_to_svg(data), "svg"
    if kind not in ("pdf", "svg"):
        raise PrintError("Vorschau gibt es für SVG und PNG (ZPL wird unverändert gesendet)")
    zpl = None
    if printer and kind == "svg" and printer.get("language", "zpl") == "zpl" and printer.get("label_fit") == "fixed":
        zpl = svg_fixed_zpl(printer, data)
    if not zpl and printer and kind == "svg" and printer.get("language", "zpl") == "zpl" and printer.get("label_fit", "auto") == "auto":
        chk = label_fit_check(printer, svg_label_info(data))   # so wie es gedruckt würde: angepasst
        if chk and chk["mismatch"]:
            zpl = svg_fit_zpl(printer, data)
    zpl = zpl or (pdf_to_zpl(data, dpi) if kind == "pdf" else svg_to_zpl(data, dpi))
    pages = []
    for m in re.finditer(rb"\^GFA,(\d+),\d+,(\d+),([0-9A-F]+)\^FS", zpl):
        total, bpr = int(m.group(1)), int(m.group(2))
        bits = bytes.fromhex(m.group(3).decode())
        h = total // bpr
        pw = re.search(rb"\^PW(\d+)", zpl[:m.start()][-200:])
        w = int(pw.group(1)) if pw else bpr * 8
        pages.append((w, h, bitmap_to_png(w, h, bits)))
        if len(pages) >= max_pages:
            break
    return pages


# --------------------------------------------------------------------------
# Erneut drucken: Inhalte kurz im Arbeitsspeicher (nie auf der Speicherkarte)
# --------------------------------------------------------------------------

class ReprintStore:
    MAX_ITEMS, MAX_BYTES = 100, 30 * 1024 * 1024

    def __init__(self):
        self.lock = threading.Lock()
        self.items = collections.OrderedDict()

    def minutes(self, cfg):
        try:
            return max(0, min(int(cfg.get("jobs", "reprint_minutes", "10") or 0), 120))
        except ValueError:
            return 0

    def put(self, cfg, job, data, kind, copies, title):
        mins = self.minutes(cfg)
        if not mins or len(data) > self.MAX_BYTES // 4:
            return
        with self.lock:
            self.items[job["id"]] = {"until": time.time() + mins * 60, "data": data, "kind": kind,
                                     "copies": copies, "title": title, "printer": job["printer"]}
            self._trim()

    def _trim(self):
        now = time.time()
        for k in [k for k, v in self.items.items() if v["until"] < now]:
            self.items.pop(k).clear()
        while len(self.items) > self.MAX_ITEMS or sum(len(v["data"]) for v in self.items.values()) > self.MAX_BYTES:
            self.items.popitem(last=False)[1].clear()

    def get(self, jid):
        with self.lock:
            self._trim()
            it = self.items.get(jid)
            return dict(it) if it else None

    def expire(self):
        """2.1.0: abgelaufene Inhalte sofort aus dem Arbeitsspeicher – auch wenn niemand druckt oder die Seite offen hat."""
        with self.lock:
            self._trim()

    def ids(self):
        with self.lock:
            self._trim()
            return {k: int(v["until"] - time.time()) for k, v in self.items.items()}

    def clear(self):
        with self.lock:
            for v in self.items.values():
                v.clear()
            self.items.clear()


REPRINT = ReprintStore()


def reprint_job(cfg, jid, printer=None, source="reprint", client_ip=None, user=None):
    it = REPRINT.get(jid)
    if not it:
        raise PrintError("Auftrag nicht mehr verfügbar (Inhalte werden nur kurz im Arbeitsspeicher gehalten)")
    job = print_document(cfg, it["data"], kind=it["kind"], printer=printer or it["printer"], copies=it["copies"],
                         title=it["title"], source=source, client_ip=client_ip, user=user)
    log.info("Druckjob %s erneut gedruckt als %s (%s)", jid, job["id"], job["printer"])
    return job



# ==========================================================================
# Druckauftrag
# ==========================================================================

JOBS = collections.deque(maxlen=200)
JOBS_LOCK = threading.Lock()
START_TIME = time.time()


class RetryableError(PrintError):
    """Drucker vorübergehend nicht erreichbar – der Auftrag kann später erneut gesendet werden."""


def _pdf_pages(data):
    return max(1, len(re.findall(rb"/Type\s*/Page[^s]", data)))


def count_unit(cfg, printer, kind):
    """Etiketten oder Seiten? Eigene Etikettendrucker, ZPL/RAW und der Standard-Etikettendrucker zählen Etiketten,
    alles andere (Büro-/Dokumentdrucker über CUPS) Seiten."""
    mp = next((p for p in cfg.manual_printers() if p["name"] == printer), None)
    if mp is None:                                   # CUPS-/Büro-Drucker → immer Seiten
        return "labels" if kind == "zpl" else "pages"
    if (mp.get("language") or "zpl") != "zpl" and kind == "pdf":   # direkter Drucker ohne ZPL (z.B. Büro-Drucker an 9100)
        return "pages"
    return "labels"


def _deliver(cfg, printer, data, kind, copies, title):
    """Auftrag an den Drucker senden. Gibt (Meldung, Anzahl Etiketten/Seiten) zurück."""
    manual = {p["name"]: p for p in cfg.manual_printers()}
    if printer in manual:
        p = manual[printer]
        lang, dpi = p.get("language", "zpl"), int(p.get("dpi") or 203)
        sends = copies
        mode, fitnote = p.get("label_fit", "auto"), ""
        fixed = svg_fixed_zpl(p, data, copies) if lang == "zpl" and kind == "svg" and mode == "fixed" else None
        chk = label_fit_check(p, svg_label_info(data)) if lang == "zpl" and kind == "svg" and mode in ("auto", "warn") else None
        if fixed:
            payload, fitnote = fixed, " · festes Format " + p.get("fix_mm", "")
            sends, labels = 1, payload.count(b"^XZ") * copies
        elif chk and chk["mismatch"] and mode == "auto":
            payload = svg_fit_zpl(p, data, copies)
            note_label_warn(p, chk, "automatisch angepasst" if payload else "nicht anpassbar")
            fitnote = " · Bild angepasst (mittig/verkleinert)" if payload else ""
            payload = payload or svg_to_zpl(data, dpi, copies)
            sends, labels = 1, payload.count(b"^XZ") * copies
        elif lang == "zpl" and kind in ("pdf", "svg"):
            if chk is not None:
                note_label_warn(p, chk, "nur gewarnt")
            fitted = (pdf_fit_zpl(p, data, copies) if kind == "pdf" and mode != "off"
                      and cfg.getbool("printers", "auto_media") else None)   # 2.0.11: kleinere Rolle
            payload = fitted or (pdf_to_zpl if kind == "pdf" else svg_to_zpl)(data, dpi, copies)
            if fitted:
                fitnote = " · an die eingelegte Rolle angepasst"
            if kind == "svg":
                payload = zpl_shift(payload, p)
            sends, labels = 1, payload.count(b"^XZ") * copies
        elif kind == "svg":
            payload, labels = svg_to_pdf(data), copies
        else:
            payload = data
            if lang == "zpl" and kind == "zpl":
                if mode == "auto":
                    payload, inf = zpl_fit(p, payload)
                    if inf:
                        note_label_warn(p, inf, "mittig verschoben" if inf.get("moved") else "Inhalt grösser als das Etikett")
                        fitnote = f" · mittig verschoben ({inf['moved']:+d} Punkte)" if inf.get("moved") else ""
                elif mode == "warn":
                    inf = zpl_fit(p, payload)[1]
                    if inf:
                        note_label_warn(p, inf, "nur gewarnt")
                payload = zpl_shift(payload, p)
            per = max(1, data.upper().count(b"^XZ")) if kind in ("zpl", "raw") else _pdf_pages(data)
            labels = per * copies
        warning = ""
        try:
            with PRINTER_LOCKS[printer]:
                with Link(p, timeout=float(cfg.get("network", "network_timeout", "5"))) as link:
                    if lang == "zpl" and cfg.getbool("printers", "status_check"):
                        try:
                            st = zebra_status(link)
                        except Exception:
                            st = None
                        if st and st["problems"]:
                            warning = ", ".join(st["problems"])
                            if cfg.getbool("queue", "hold_on_problem"):
                                raise RetryableError(f"Drucker meldet: {warning}")
                    for _ in range(sends):
                        link.send(payload)
        except PrintError as e:
            raise RetryableError(str(e))
        except OSError as e:
            raise RetryableError(f"Verbindung zu '{printer}' unterbrochen ({e})")
        where = resolve_usb(p) if p["conn"] == "usb" else f"{p['ip']}:{p.get('port', 9100)}"
        msg = f"An {where} gesendet ({len(payload)} Bytes){fitnote}"
        if warning:
            msg += f" – Drucker meldet: {warning}, druckt nach dem Beheben"
        return msg, labels, warning
    if not cups_available():
        raise PrintError(f"Drucker '{printer}' ist nicht eingerichtet")
    if not cfg.getbool("cups", "enabled"):
        raise PrintError(f"'{printer}' ist ein Büro-/Dokumentdrucker, diese sind ausgeschaltet (Funktionen → Büro-/Dokumentdrucker)")
    payload = svg_to_pdf(data) if kind == "svg" else data
    # 2.1.0: neutraler Auftragsname – der Name aus dem Portal kann Patientendaten enthalten, CUPS führt einen Verlauf
    cmd = ["lp", "-d", printer, "-n", str(copies), "-t", f"linprint-{kind}"]
    if kind in ("zpl", "raw"):
        cmd += ["-o", "raw"]
    r = _run(cmd + ["-"], timeout=60, input_bytes=payload)
    if r.returncode != 0:
        raise PrintError(f"lp-Fehler: {_out(r)}")
    return _out(r), (_pdf_pages(payload) if kind in ("pdf", "svg") else 1) * copies, ""



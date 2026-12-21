# --------------------------------------------------------------------------
# Endpunkte: DNS-Name und Browser der druckenden PCs
# --------------------------------------------------------------------------

_PTR = {}  # IP -> (Name, Zeitpunkt)
_PTR_LOCK = threading.Lock()


def _ptr_lookup(ip):
    try:
        name = socket.gethostbyaddr(ip)[0]
    except (OSError, UnicodeError):
        name = ""
    with _PTR_LOCK:
        _PTR[ip] = (name, time.time())


def ptr_name(ip, wait=0.0):
    """DNS-Name einer IP (Reverse-Lookup im Hintergrund, 1 Std. zwischengespeichert). wait > 0: so lange warten."""
    if not ip or not re.match(r"^[0-9a-fA-F:.]+$", ip):
        return ""
    with _PTR_LOCK:
        hit = _PTR.get(ip)
        if hit and time.time() - hit[1] < 3600:
            return hit[0]
        if hit is None or time.time() - hit[1] >= 3600:
            _PTR[ip] = (hit[0] if hit else "", time.time() - 3600 + 30)  # Doppelabfragen 30 s unterdrücken
    t = threading.Thread(target=_ptr_lookup, args=(ip,), daemon=True)
    t.start()
    if wait:
        t.join(wait)
    with _PTR_LOCK:
        return _PTR.get(ip, ("", 0))[0]


def ua_info(agent):
    """Browser bzw. Programm und Betriebssystem aus dem User-Agent, z.B. „Edge 131 · Windows“."""
    a = agent or ""
    if not a:
        return ""
    m = None
    for rx, name in ((r"Edg[A-Z]*/(\d+)", "Edge"), (r"OPR/(\d+)", "Opera"), (r"Firefox/(\d+)", "Firefox"),
                     (r"SamsungBrowser/(\d+)", "Samsung Internet"), (r"Chrome/(\d+)", "Chrome"),
                     (r"Version/(\d+)[.\d]* .*Safari/", "Safari"), (r"Trident/.*rv:(\d+)", "Internet Explorer")):
        m = re.search(rx, a)
        if m:
            browser = f"{name} {m.group(1)}"
            break
    else:
        browser = re.split(r"[ ;(]", a, maxsplit=1)[0][:40]  # Programme: curl/8.5, Java/17, python-requests/2.31 …
    os_name = next((n for k, n in (("Windows", "Windows"), ("iPhone", "iOS"), ("iPad", "iPadOS"), ("Android", "Android"),
                                   ("Mac OS X", "macOS"), ("Macintosh", "macOS"), ("CrOS", "ChromeOS"), ("Linux", "Linux"))
                    if k in a), "")
    if "Citrix" in a or "ICA" in a:
        os_name = (os_name + " (Citrix)").strip()
    return f"{browser} · {os_name}" if os_name else browser


# --------------------------------------------------------------------------
# HTTPS: welche PCs/Browser vertrauen dem Zertifikat?
# --------------------------------------------------------------------------

TLS_SEEN = {}  # IP -> {"ok", "ok_agent", "ok_count", "fail", "fail_reason", "fail_count"}
TLS_LOCK = threading.Lock()
_TLS_REJECT = {"CERTIFICATE_UNKNOWN": "Zertifikat unbekannt", "UNKNOWN_CA": "Aussteller unbekannt",
               "BAD_CERTIFICATE": "Zertifikat abgelehnt", "CERTIFICATE_EXPIRED": "Zertifikat abgelaufen",
               "UNSUPPORTED_CERTIFICATE": "Zertifikat nicht unterstützt"}


SERVE_CFG = [None]       # Konfiguration des laufenden Dienstes (für Hintergrund-Hooks ohne cfg)


def _cfg_bool(section, key):
    """Schalter des laufenden Dienstes; ohne Dienst (Tests, Shell) gilt der Standardwert."""
    cfg = SERVE_CFG[0]
    if cfg is not None:
        return cfg.getbool(section, key)
    return str(DEFAULTS.get(section, {}).get(key, "false")).lower() == "true"
_PC_CERT = {}            # IP → zuletzt gemeldeter Zertifikat-Zustand


def pc_cert_note(ip, state):
    """Zertifikat-Spalte der PC-Liste + Glocke, wenn ein PC dem Zertifikat neu vertraut."""
    cfg = SERVE_CFG[0]
    if not cfg or _PC_CERT.get(ip) == state or not cfg.getbool("features", "pc_capture"):
        return
    _PC_CERT[ip] = state
    label = {"trusted": "vertraut", "accepted_after_warning": "Warnung weggeklickt", "rejected": "abgelehnt"}[state]

    def work():
        with PCS_LOCK:
            pcs = load_pcs(cfg)
            p = find_pc(pcs, ip=ip)
            if not p or p.get("cert") == label:
                return
            first = state == "trusted" and p.get("cert") != "vertraut"
            p["cert"] = label
            save_pcs(cfg, pcs)
        if first:
            NOTICES.add(f"{p.get('name') or short_host(p.get('host')) or ip} vertraut dem Zertifikat",
                        "Der PC druckt jetzt ohne Zertifikatswarnung.", "#pc-card", "info")
    try:
        _PC_POOL.submit(work)
    except RuntimeError:
        pass


def note_tls(ip, ok, agent="", error=None):
    """Merkt sich erfolgreiche HTTPS-Anfragen und vom Browser abgelehnte Zertifikate (nur im Arbeitsspeicher)."""
    if not ip:
        return
    ip = ip[7:] if ip.startswith("::ffff:") else ip
    if ip in ("127.0.0.1", "::1"):
        return  # eigene Tests (linprint test api, cert) nicht mitzählen
    if not ok:
        txt = str(error or "").upper()
        reason = next((v for k, v in _TLS_REJECT.items() if k in txt), None)
        if not reason:
            return  # Port-Scan, HTTP auf HTTPS-Port … – kein Zertifikatsproblem
    with TLS_LOCK:
        e = TLS_SEEN.setdefault(ip, {"ok": 0, "ok_count": 0, "fail": 0, "fail_count": 0})
        if ok:
            e.update(ok=time.time(), ok_agent=(agent or "")[:160])
            e["ok_count"] += 1
        else:
            e.update(fail=time.time(), fail_reason=reason)
            e["fail_count"] += 1
        state = ("rejected" if e["fail"] > e["ok"] else "accepted_after_warning") if e["fail"] else "trusted"
        if len(TLS_SEEN) > 500:
            for old in sorted(TLS_SEEN, key=lambda k: max(TLS_SEEN[k]["ok"], TLS_SEEN[k]["fail"]))[:100]:
                TLS_SEEN.pop(old, None)
    pc_cert_note(ip, state)


def tls_clients(cfg=None):
    with TLS_LOCK:
        items = sorted(TLS_SEEN.items(), key=lambda kv: -max(kv[1]["ok"], kv[1]["fail"]))[:50]
    fmt = lambda t: datetime.datetime.fromtimestamp(t).isoformat(timespec="seconds") if t else ""
    out = []
    for ip, e in items:
        if e["fail"] and e["fail"] > e["ok"]:
            state = "rejected"
        elif e["fail"]:
            state = "accepted_after_warning"
        else:
            state = "trusted"
        st = match_station(cfg, ip) if cfg else None
        out.append({"ip": ip, "host": ptr_name(ip), "station": st["name"] if st else "", "state": state,
                    "browser": ua_info(e.get("ok_agent", "")), "ok": fmt(e["ok"]), "ok_count": e["ok_count"],
                    "fail": fmt(e["fail"]), "fail_count": e["fail_count"], "reason": e.get("fail_reason", "")})
    return out


def resolve_printer(cfg, requested, kind, role, client_ip):
    """Reihenfolge: angefragter Drucker → Arbeitsplatz → Standarddrucker. Gibt (Drucker, Arbeitsplatz, Hinweis)."""
    station = match_station(cfg, client_ip) if client_ip else None
    section = role if role in ("document", "label") else ("document" if kind == "pdf" else "label")
    note = ""
    if requested:
        known = requested in {p["name"] for p in all_printers(cfg, check=False)}
        forced = station and station.get("override") and station.get(section)
        if known and not forced:
            return requested, station, ""
        if not known:
            if not cfg.getbool("printers", "unknown_fallback"):
                raise PrintError(f"Drucker '{requested}' ist nicht eingerichtet")
            note = f"'{requested}' unbekannt → "
    if station and station.get(section):
        return station[section], station, note + f"Arbeitsplatz {station['name']}"
    printer = cfg.get("printers", section) or (cups_default() if section == "document" else "")
    if not printer:
        raise PrintError(f"Kein Drucker angegeben und kein Standarddrucker für '{section}' konfiguriert")
    return printer, station, (note + "Standarddrucker") if note else ""



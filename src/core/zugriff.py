# --------------------------------------------------------------------------
# Freigabe der Druck-API nach IP-Adresse
# --------------------------------------------------------------------------

def api_allowed(cfg, ip):
    rules = [r.strip() for r in re.split(r"[,\s]+", cfg.get("security", "api_allow", "")) if r.strip()]
    if not rules or ip in ("127.0.0.1", "::1"):
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    for r in rules:
        net = _station_net(r)
        if net and net.version == addr.version and addr in net:
            return True
    return False


def validate_allowlist(value):
    rules = [r.strip() for r in re.split(r"[,\s]+", value or "") if r.strip()]
    for r in rules:
        if not re.match(r"^[A-Za-z0-9.:/_-]{1,100}$", r) or (not _station_net(r) and not re.match(r"^[A-Za-z][A-Za-z0-9.-]*$", r)):
            raise ValueError(f"Ungültiger Eintrag: {r} (z.B. 192.168.1.0/24, 192.168.1.23 oder empfang-pc)")
    return ", ".join(rules)


# --------------------------------------------------------------------------
# Gesundheitsstatus (für Checkmk, Uptime Kuma, Action1 …) – ohne Patientendaten
# --------------------------------------------------------------------------

def health(cfg):
    printers = cached_printers(cfg, max_age=60)
    down = [p for p in printers if p.get("status") in ("Unreachable", "Disabled")]
    warn = [p for p in printers if p.get("status") == "Warning"]
    ok = not down and not warn and not len(QUEUE)
    return {"status": "ok" if ok else "degraded", "version": VERSION, "uptime": int(time.time() - START_TIME),
            "printers": len(printers), "unreachable": len(down), "problems": len(warn), "queue": len(QUEUE)}


# --------------------------------------------------------------------------
# Benachrichtigungen (Webhook / E-Mail) bei Dauerstörungen
# --------------------------------------------------------------------------



def do_restart(cfg, target, user="-", via="web"):
    """Windows: target 'service' (Dienst LinPrint) oder 'device' (Windows-PC/Server). True = ausgelöst."""
    risk = queue_risk(cfg)
    if target == "device":
        log_audit(cfg, user, "ADMIN", "DEVICE_REBOOT", {"via": via, **risk})
        log.warning("Windows wird neu gestartet (%s, %s)", user, via)
        STATS.flush()
        r = _run(["shutdown.exe", "/r", "/t", "10", "/c", "LinPrint: Neustart aus der Weboberfläche"], timeout=30)
        if r.returncode != 0:
            NOTICES.add("Gerät konnte nicht neu gestartet werden", _out(r)[:200], "", "warn")
            return False
        return True
    log_audit(cfg, user, "ADMIN", "SERVICE_RESTART", {"via": via, **risk})
    log.warning("LinPrint wird neu gestartet (%s, %s)", user, via)
    STATS.flush()
    return systemctl("restart", "linprint") is not None


def cmd_restart(cfg, args):
    dev = getattr(args, "device", False)
    what = "Windows neu starten" if dev else "LinPrint neu starten"
    print(f"\n  {color('1', what)}")
    word = "reboot" if dev else "restart"
    if not getattr(args, "yes", False):
        try:
            typed = input(f"  Zum Bestätigen „{word}“ eintippen: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            typed = ""
        if typed != word:
            raise SystemExit("Abgebrochen – nichts verändert.")
    need_root("restart")
    log_audit(cfg, actor(), "ADMIN", "DEVICE_REBOOT" if dev else "SERVICE_RESTART", {"via": "shell"})
    if dev:
        _run(["shutdown.exe", "/r", "/t", "10"])
        ok("Windows startet in 10 Sekunden neu …")
        return
    _sc("stop", SERVICE_NAME)
    time.sleep(2)
    _sc("start", SERVICE_NAME)
    for _ in range(20):
        time.sleep(0.5)
        if fetch_summary(cfg):
            break
    ok("LinPrint neu gestartet" if fetch_summary(cfg) else "Neustart ausgelöst – Dienst antwortet noch nicht (linprint service status)")



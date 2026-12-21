def do_restart(cfg, target, user="-", via="web"):
    """target 'service' (LinPrint, ~5 s) oder 'device' (Pi, ~1 Min.). Gibt True zurück, wenn ausgelöst."""
    risk = queue_risk(cfg)
    if target == "device":
        log_audit(cfg, user, "ADMIN", "DEVICE_REBOOT", {"via": via, **risk})
        log.warning("Gerät wird neu gestartet (%s, %s)", user, via)

        def go():
            STATS.flush()
            r = subprocess.run(["systemctl", "reboot"], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                log.error("Neustart des Geräts nicht erlaubt: %s", (r.stderr or r.stdout).strip()[:200])
                NOTICES.add("Gerät konnte nicht neu gestartet werden",
                            "Keine Berechtigung – einmalig auf dem Gerät: sudo linprint service install", "", "warn")
        t = threading.Timer(2.0, go)
        t.daemon = True
        t.start()
        return True
    log_audit(cfg, user, "ADMIN", "SERVICE_RESTART", {"via": via, **risk})
    log.warning("LinPrint wird neu gestartet (%s, %s)", user, via)
    return restart_self_later(2.0)


def cmd_restart(cfg, args):
    dev = getattr(args, "device", False)
    what = ("Raspberry Pi" if is_raspberry_pi() else "Gerät") + " neu starten" if dev else "LinPrint neu starten"
    s = fetch_summary(cfg) or {}
    q = s.get("queue") if isinstance(s.get("queue"), int) else 0
    print(f"\n  {color('1', what)}")
    print("     · " + ("Das Gerät ist etwa 1 Minute nicht erreichbar – Drucken geht in dieser Zeit nicht."
                       if dev else "Der Druckdienst ist einige Sekunden nicht erreichbar."))
    if q:
        print(color("33", f"     · {q} wartende Aufträge in der Warteschlange gehen verloren."))
    print(color("2", "     · „Nochmals drucken“ ist danach leer."))
    word = "reboot" if dev else "restart"
    if not getattr(args, "yes", False):
        if not sys.stdin.isatty() and os.environ.get("LINPRINT_CONSOLE") != "1":
            raise SystemExit("Ohne Terminal nur mit --yes")
        try:
            typed = input(f"  Zum Bestätigen „{word}“ eintippen: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            typed = ""
        if typed != word:
            raise SystemExit("Abgebrochen – nichts verändert.")
    if not is_root():   # z.B. Web-Konsole (Dienst-Benutzer): über den laufenden Dienst auslösen
        r = internal_call(cfg, "/internal/restart", {"target": "device" if dev else "service"})
        if not r or not r.get("ok"):
            raise SystemExit((r or {}).get("error") or "Neustart nicht möglich – sudo linprint restart" + (" --device" if dev else ""))
        ok("Neustart ausgelöst" + (" – das Gerät startet neu." if dev else " – LinPrint ist in wenigen Sekunden wieder da."))
        return
    log_audit(cfg, actor(), "ADMIN", "DEVICE_REBOOT" if dev else "SERVICE_RESTART", {"via": "shell"})
    if dev:
        ok("Gerät startet neu …")
        subprocess.run(["systemctl", "reboot"])
        return
    if service_state()[1] != "active" and service_state()[0] != "enabled":
        raise SystemExit("Der Dienst ist nicht eingerichtet – sudo linprint service install")
    systemctl("restart", "linprint")
    for _ in range(20):
        time.sleep(0.5)
        if fetch_summary(cfg):
            break
    ok("LinPrint neu gestartet" if fetch_summary(cfg) else "Neustart ausgelöst – Dienst antwortet noch nicht (linprint service logs)")



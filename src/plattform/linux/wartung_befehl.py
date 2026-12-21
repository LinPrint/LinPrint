def cmd_maintenance(cfg, args):
    """2.0.7: Wartung (Systemupdate + Neustart) per Shell."""
    a = args.action
    if a == "check":
        r = maint_check_updates(cfg)
        if not r["supported"]:
            print("Systemupdate wird auf diesem System nicht unterstützt – nur Neustart möglich.")
        else:
            print(f"{r['total']} Updates verfügbar, davon {r['security']} Sicherheitsupdates"
                  + color("2", f"  (Paketlisten vom {r['lists'].replace('T', ' ')})" if r["lists"] else ""))
        dk = r["disk"]
        line = f"Speicherplatz: / {dk['root']} MB, {dk['boot_path']} {dk['boot']} MB frei"
        print(color("31", line + " – zu wenig (mind. 500 MB auf /, 50 MB auf /boot)") if dk["low"] else line)
        return
    if a == "log":
        print(_read(maint_log_path(cfg)) or "Noch keine Wartung gelaufen.")
        return
    if a == "set":
        need_root("maintenance set")
        try:
            maint_set(cfg, {k: getattr(args, k) for k in ("mode", "updates", "interval", "weekday", "monthday", "time")}, actor())
        except (ValueError, PrintError) as e:
            raise SystemExit(str(e))
        ok("Wartung: " + maint_summary(cfg))
    if a == "run":
        need_root("maintenance run")
        ensure_root_helpers(cfg)
        m = maint_cfg(cfg)
        mode = args.mode if args.mode in ("reboot", "update_reboot") else ("update_reboot" if m["mode"] == "off" else m["mode"])
        what = "Systemupdate (" + ("Sicherheitsupdates" if m["updates"] == "security" else "alle Updates") + ") und Neustart" \
            if mode == "update_reboot" else "Neustart"
        print(color("1;31", f"\n  ⚠  Wartung jetzt: {what}. Das Gerät ist einige Minuten nicht erreichbar."))
        if not args.yes and not ask_confirm("  Jetzt ausführen?"):
            raise SystemExit("Abgebrochen – nichts verändert.")
        try:
            maint_run(cfg, actor(), "Shell", mode)
        except PrintError as e:
            raise SystemExit(str(e))
        ok("Wartung gestartet – Fortschritt: linprint maintenance log")
        return
    i = maint_info(cfg)
    o = i["os"]
    print(color("1", "Wartung") + f": {i['summary']}")
    if i["next"]:
        print(f"  Nächste:   {i['next'].replace('T', ' ')}")
    print(f"  System:    {o['name']} {o['version']} ({o['pretty']}) · {o['hardware']}")
    print(f"  Update:    {'unterstützt (apt)' if o['apt'] else 'nicht unterstützt – nur Neustart'}")
    if i["last"]:
        L = i["last"]
        print(f"  Zuletzt:   {L.get('time', '').replace('T', ' ')} · {L.get('result', '')}" + (f" – {L['error']}" if L.get("error") else ""))
    if not i["helper"]:
        print(color("33", "  Helfer fehlt – einmalig: sudo linprint repair"))
    print(color("2", "  Ändern: sudo linprint maintenance set --mode update_reboot --weekday sun --time 02:00"))



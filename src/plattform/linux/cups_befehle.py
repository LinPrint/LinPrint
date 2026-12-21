def cmd_cups(cfg, args):
    a = args.action
    if a == "install":   # 2.0.7: gleiche Wörter wie in der Weboberfläche
        a = args.action = "on"
    elif a == "remove":
        a, args.action, args.purge = "off", "off", True
    if a == "status":
        st = "installiert" if cups_available() else "nicht installiert"
        print(f"Büro-/Dokumentdrucker (CUPS): {color('32', 'Ein') if cfg.getbool('cups', 'enabled') else color('2', 'Aus')} · {st}")
        if cups_available():
            for p in cups_printers():
                print(f"  {p['name']:<24} {p['status_text']:<12} {color('2', p['uri'])}")
        return
    need_root(f"cups {a}")
    if a == "on":
        if not cups_available():
            print(f"  CUPS wird installiert: {', '.join(CUPS_PACKAGES)}")
            env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
            for cmd in (["apt-get", "-o", "DPkg::Lock::Timeout=300", "update"],
                        ["apt-get", "-o", "DPkg::Lock::Timeout=300", "install", "-y", "--no-install-recommends"] + CUPS_PACKAGES):
                if subprocess.run(cmd, env=env).returncode != 0:
                    raise SystemExit("Installation fehlgeschlagen – Internet/Paketquellen prüfen.")
            subprocess.run(["systemctl", "enable", "--now", "cups"])
        grp = cups_admin_group()
        if grp and service_ids():
            subprocess.run(["usermod", "-aG", grp, SERVICE_USER])
        install_cups_helper(cfg)
        cfg.set("cups", "enabled", "true")
        cfg.save()
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"cups": "on", "via": "shell"})
        ok("Büro-/Dokumentdrucker (CUPS): Ein")
    else:
        if args.purge:
            print(color("1;31", "\n  ⚠  CUPS wird deinstalliert – alle Büro-/Dokumentdrucker (Warteschlangen) werden gelöscht."))
            if not args.yes and not ask_confirm("  Wirklich deinstallieren?"):
                raise SystemExit("Abgebrochen – nichts verändert.")
        cfg.set("cups", "enabled", "false")
        for k in ("document",):
            if cfg.get("printers", k) and cfg.get("printers", k) not in {p["name"] for p in cfg.manual_printers()}:
                cfg.set("printers", k, "")
        cfg.save()
        if args.purge:
            env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
            subprocess.run(["apt-get", "purge", "-y"] + CUPS_PACKAGES, env=env)
            subprocess.run(["apt-get", "autoremove", "-y"], env=env)
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"cups": "off", "purge": bool(args.purge), "via": "shell"})
        ok("Büro-/Dokumentdrucker (CUPS): Aus" + (" – CUPS deinstalliert" if args.purge else " (CUPS bleibt installiert)"))
    if service_state()[1] == "active":
        systemctl("restart", "linprint")


def cmd_add_cups(cfg, args):
    if not cups_available():
        raise SystemExit("CUPS ist nicht installiert – zuerst: sudo linprint cups on")
    name, uri, model = args.name, args.uri, args.model
    if not uri:   # linprint add-cups 192.168.1.40 → prüfen, URI und kurzen Namen vorschlagen
        try:
            e = probe_host(cfg, name)
        except OSError as ex:
            raise SystemExit(f"{name}: nicht auflösbar ({ex})")
        if not e.get("reachable"):
            raise SystemExit(f"{name}: keine Druckerports erreichbar (631/9100/515) – Drucker eingeschaltet, IP richtig?")
        if e.get("configured"):
            raise SystemExit(f"{name} ist schon eingerichtet als „{e['configured']}“.")
        u = e.get("uris", {})
        uri = u.get("ipps") or u.get("ipp") or u.get("socket") or u.get("lpd")
        if model == "everywhere" and not (u.get("ipp") or u.get("ipps")):
            model = "raw" if e.get("label") else "everywhere"
        sug = args.newname or e.get("suggested_name") or "Buerodrucker"
        print(f"  Gefunden: {color('1', e.get('title') or name)}  ({uri})")
        if not args.newname and not args.yes and sys.stdin.isatty():
            sug = ask("Name", sug) or sug
        name = sug
    name = cups_add(cups_name(name), uri, model, args.description or "", args.location or "")
    print(f"  {color('32', '✓')} Büro-/Dokumentdrucker „{name}“ angelegt ({uri}, Treiber: {model}).")
    if getattr(args, "default", False):
        cfg.set("printers", "document", name)
        cfg.save()
        print(f"  {color('32', '✓')} Standard für Dokumente: {name}")
    log_audit(cfg, actor(), "ADMIN", "PRINTER_CREATED", {"name": name, "uri": uri, "via": "shell"})


def cmd_drivers(cfg, args):
    for d in cups_drivers(" ".join(args.query)):
        print(f"{d['model']:<60} {d['desc']}")



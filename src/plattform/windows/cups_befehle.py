def cmd_cups(cfg, args):
    """Windows: Büro-/Dokumentdrucker = Windows-Drucker. Nur ein-/ausschalten und anzeigen."""
    a = {"install": "on", "remove": "off"}.get(args.action, args.action)
    if a in ("on", "off"):
        need_root(f"cups {a}", console=True)
        cfg.set("cups", "enabled", "true" if a == "on" else "false")
        cfg.save()
        ok("Büro-/Dokumentdrucker " + ("eingeschaltet" if a == "on" else "ausgeschaltet"))
        return
    print(f"Büro-/Dokumentdrucker (Windows): {color('32', 'Ein') if cfg.getbool('cups', 'enabled') else color('2', 'Aus')}")
    for p in cups_printers():
        print(f"  {p['name']:<32} {p['status_text']:<12} {color('2', p['uri'])}")


def cmd_add_cups(cfg, args):
    raise SystemExit("Unter Windows den Büro-Drucker in den Windows-Einstellungen einrichten (Treiber des Herstellers) – "
                     "danach erscheint er in LinPrint:  linprint cups status")


def cmd_drivers(cfg, args):
    raise SystemExit("Unter Windows kommen die Treiber vom Hersteller bzw. von Windows Update")



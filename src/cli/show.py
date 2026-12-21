# --------------------------------------------------------------------------
# show … – alles Wichtige für den Support unter einem Befehl
# --------------------------------------------------------------------------

SHOW_MAP = {
    "printer": ["printer", "info"], "printers": ["printers"], "last": ["last"], "most": ["top"], "top": ["top"],
    "cert": ["cert", "status"], "certificate": ["cert", "status"], "net": ["net", "show"], "network": ["net", "show"],
    "ip": ["net", "show"], "ifconfig": ["net", "show"], "ports": ["port", "show"], "port": ["port", "show"],
    "clients": ["stats", "--by", "client"], "endpoints": ["stats", "--by", "client"], "queue": ["queue"],
    "stats": ["stats"], "config": ["config", "list"], "stations": ["station", "list"], "update": ["update", "--list"],
    "version": ["version"], "portal": ["test", "api"],
}


def cmd_show(cfg, args):
    what = (args.what or "").lower()
    if what in ("system", "sys", "info"):
        print(system_info_lines(cfg) + "\n")
        return
    if what not in SHOW_MAP:
        print(color("1", "show – Übersicht für den Support"))
        for k, d in (("printer NAME", "alles zu einem Drucker (Zebra, Netzwerk, Web-URL, Nutzung)"),
                     ("last", "letzte Drucke – wann, wo, von wem"), ("most", "Analyse: meistgenutzte Drucker/PCs/Browser"),
                     ("clients", "Etiketten pro Arbeitsplatz/PC"), ("cert", "Zertifikat und Browser-Vertrauen"),
                     ("net", "Netzwerk (wie ifconfig)"), ("ports", "Ports und ob sie lauschen"), ("system", "CPU, RAM, Speicher"),
                     ("queue", "Warteschlange"), ("config", "alle Einstellungen"), ("portal", "Druck-API wie ein Arbeitsplatz testen"),
                     ("update", "verfügbare Versionen")):
            print(f"   {color('38;5;37', ('show ' + k).ljust(20))} {d}")
        return
    argv = SHOW_MAP[what] + list(args.rest or [])
    if what == "printer" and not args.rest and not sole_printer(cfg):
        argv = ["printers"]  # mehrere Drucker: Liste; ein Drucker: direkt dessen Infos
    os.environ["LINPRINT_NO_BANNER"] = "1"
    main((["--root", args.root] if getattr(args, "root", None) else []) + ["-q"] + argv)



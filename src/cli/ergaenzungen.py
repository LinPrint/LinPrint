# --------------------------------------------------------------------------
# Shell-Ergänzungen: Praxis-Logo, Etikett-Vorschau als PNG
# --------------------------------------------------------------------------

def cmd_logo(cfg, args):
    info = logo_info(cfg)
    if args.action == "status":
        print("Praxis-Logo: " + (f"gesetzt ({info['type']}, {_bytes(os.path.getsize(logo_path(cfg)))})" if info else "keins (LinPrint-Logo)"))
        print(color("2", "Ändern: sudo linprint logo set DATEI (PNG/JPG/WebP/SVG, max. 512 KB) · sudo linprint logo remove"))
        return
    need_root(f"logo {args.action}", console=True)
    if args.action == "set":
        if not args.file:
            raise SystemExit("Datei angeben: sudo linprint logo set /pfad/logo.png")
        with open(args.file, "rb") as f:
            save_logo(cfg, f.read(LOGO_MAX + 1))
        cfg.save()
        ok("Praxis-Logo gesetzt – erscheint oben links in Weboberfläche, Anmeldung und Statusseite")
    else:
        remove_logo(cfg)
        cfg.save()
        ok("Praxis-Logo entfernt")


def cmd_preview(cfg, args):
    with open(args.file, "rb") as f:
        data = f.read(MAX_BODY)
    dpi = args.dpi or 203
    pages = preview_pages(data, args.type, dpi=dpi, max_pages=args.pages)
    if not pages:
        raise SystemExit("Keine Seite erkannt")
    base = args.out or os.path.splitext(os.path.basename(args.file))[0] + "-vorschau.png"
    for i, (w, h, png) in enumerate(pages, 1):
        out = base if len(pages) == 1 else re.sub(r"(\.png)?$", f"-{i}.png", base, count=1)
        with open(out, "wb") as f:
            f.write(png)
        mm = lambda px: px * 25.4 / dpi
        ok(f"{out}  ({w}×{h} Punkte ≈ {mm(w):.0f}×{mm(h):.0f} mm bei {dpi} dpi)")
    print(color("2", "  So sieht der Zebra das Etikett (schwarz/weiss, wie bei der Umwandlung)."))


WEB_MODE_TEXT = {"on": "an", "status": "aus – nur Statusseite (ohne Login)", "off": "aus (Headless)"}


def cmd_feature(cfg, args):
    """Funktionen-Schalter in der Shell – dieselben wie in der Weboberfläche unter „Funktionen“."""
    if not args.name:
        group, fs = None, features_state(cfg)
        order = list(dict.fromkeys(f["group"] for f in fs))      # jede Gruppe nur einmal, in der Reihenfolge des ersten Auftretens
        for f in sorted(fs, key=lambda f: order.index(f["group"])):
            if f["group"] != group:
                group = f["group"]
                print(color("1", f"\n  {group}"))
            print(f"  {_dot('ok' if f['on'] else '')} {f['key']:<22} {'Ein' if f['on'] else 'Aus':<4} {f['label']}")
        print(color("2", f"\n  Ändern: {sudo_hint()}linprint feature NAME on|off"))
        return
    key = args.name.replace("-", "_")
    if key not in FEATURE_KEYS:
        raise SystemExit(f"Unbekannte Funktion „{args.name}“ – Liste: linprint feature")
    if key == "web_ui":
        raise SystemExit("Weboberfläche: sudo linprint web on | off | off --keep-status")
    if not args.state:
        print(f"{key}: {'Ein' if feature_on(cfg, key) else 'Aus'}")
        return
    need_root(f"feature {key} {args.state}", console=True)
    on = args.state == "on"
    if feature_on(cfg, key) == on:
        print(f"{FEATURE_KEYS[key][4]} ist bereits {'ein' if on else 'aus'}.")
        return
    if not args.yes and not ask_confirm(f"{FEATURE_KEYS[key][4]}: {'Aus → Ein' if on else 'Ein → Aus'} – übernehmen?"):
        print("Abgebrochen – nichts verändert.")
        return
    val = on
    if key == "debug_mode" and on:   # 2.0.5: wie das Fenster in der Weboberfläche – beide Erlaubnisse standardmässig aus
        sd, bl = getattr(args, "send_to_developer", False), getattr(args, "browser_log", False)
        if not args.yes and sys.stdin.isatty():
            if dev_email(cfg) and not sd:
                sd = ask_yes(f"Debugging-Infos an den Entwickler senden erlauben ({dev_email(cfg)})? Gesendet wird nur auf Befehl", False)
            if not bl:
                bl = ask_yes("Browser-Fehler der Weboberfläche mitschreiben (keine Feldinhalte, keine Patientendaten)?", False)
        val = {"on": True, "send_dev": bool(sd and dev_email(cfg)), "browser_log": bool(bl)}
    apply_features(cfg, {key: val}, actor())
    log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"feature": key, "on": on, "via": "shell"})
    ok(f"{FEATURE_KEYS[key][4]}: {'Ein' if on else 'Aus'}")


def cmd_debugging(cfg, args):
    """2.0.5: Debugging-Werkzeuge in der Shell (wie der Bereich „Debugging“)."""
    if not cfg.getbool("features", "debug_mode"):
        raise SystemExit(f"Debugging-Modus ist aus – einschalten: {sudo_hint()}linprint feature debug_mode on")
    a, v = args.action, (args.value or "").strip()
    if a == "status":
        print(f"  Empfänger:            {debug_recipient(cfg) or '– (nur Download)'}")
        print(f"  Senden an Entwickler: {'erlaubt' if cfg.getbool('debug', 'send_dev') else 'aus'}"
              + (f" ({dev_email(cfg)})" if dev_email(cfg) else " (keine Entwickler-Adresse eingetragen)"))
        print(f"  Browser-Fehler:       {'werden mitgeschrieben' if cfg.getbool('debug', 'browser_log') else 'aus'}")
        return
    parts = [p.strip() for p in args.parts.split(",") if p.strip()]
    if a == "download":
        name, data = debug_zip(cfg, args.anon)
        path = args.value or name
        with open(path, "wb") as f:
            f.write(data)
        return ok(f"Debugging-Paket gespeichert: {os.path.abspath(path)}" + (" (anonymisiert)" if args.anon else ""))
    if a == "preview":
        return print(debug_report(cfg, parts, args.anon))
    if a == "send":
        r = debug_send(cfg, parts, args.anon, actor())
        return ok(f"Gesendet an {r['to']} ({r['bytes']} Bytes)")
    need_root(f"debugging {a}", console=True)
    if a in ("browser", "send-dev"):
        if v not in ("on", "off"):
            raise SystemExit(f"Aufruf: linprint debugging {a} on|off")
        if a == "send-dev" and v == "on" and not dev_email(cfg):
            raise SystemExit("Keine Entwickler-Adresse – zuerst: sudo linprint config set debug.dev_email ADRESSE")
        cfg.set("debug", "browser_log" if a == "browser" else "send_dev", "true" if v == "on" else "false")
    elif a in ("to", "dev"):
        if v and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
            raise SystemExit("Ungültige E-Mail-Adresse")
        cfg.set("debug", "report_email" if a == "to" else "dev_email", v)
        if a == "dev" and not v:
            cfg.set("debug", "send_dev", "false")
    cfg.save()
    ok("Übernommen")


def ask_confirm(prompt):
    """Rückfrage [j/N]. Ohne Terminal (und ohne Web-Konsole) nie stillschweigend ja."""
    if not sys.stdin.isatty() and os.environ.get("LINPRINT_CONSOLE") != "1":
        raise SystemExit("Ohne Terminal nur mit --yes")
    try:
        return input(f"{prompt} [j/N]: ").strip().lower() in ("j", "ja", "y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def cmd_web(cfg, args):
    """Weboberfläche ein-/ausschalten, ohne Neuinstallation (Headless-Modus)."""
    cur = web_mode(cfg)
    if args.action == "status":
        print(f"Weboberfläche:  {WEB_MODE_TEXT[cur]}")
        if cur != "off":
            print(f"Ports:          {', '.join(map(str, web_ports(cfg)))}" + ("  (nur /status)" if cur == "status" else ""))
        print("Druck-API:      " + ", ".join(map(str, [p for p in configured_ports(cfg) if p not in web_ports(cfg)])) + " (immer an)")
        print(color("2", "Ändern: sudo linprint web on | off | off --keep-status"))
        return
    need_root(f"web {args.action}")
    new = "on" if args.action == "on" else ("status" if args.keep_status else "off")
    if new == cur:
        print(f"Weboberfläche ist bereits {WEB_MODE_TEXT[cur]}.")
        return
    cfg.set("network", "web_mode", new)
    cfg.save()
    if new == "off":
        _firewall_close(web_ports(cfg))
    elif shutil.which("ufw") or shutil.which("firewall-cmd"):
        firewall_open(cfg)
    if service_state()[1] == "active":
        systemctl("restart", "linprint")
    ok(f"Weboberfläche {WEB_MODE_TEXT[new]}")
    if new == "off":
        print("    · Ports " + ", ".join(map(str, web_ports(cfg))) + " geschlossen, kein Admin-Login im Netz")
        print("    · Druck-API, Warteschlange, Arbeitsplätze, Statistik und alle Shell-Befehle laufen weiter")
    elif new == "status":
        print("    · nur die Statusseite (ohne Login) ist erreichbar, z.B. für das Tablet am Empfang")


def firewall_open(cfg):
    ports = configured_ports(cfg)
    if shutil.which("ufw"):
        active = "Status: active" in _run(["ufw", "status"]).stdout.decode()
        for p in ports:
            _run(["ufw", "allow", f"{p}/tcp", "comment", "LinPrint"])
        return f"ufw ({'aktiv' if active else 'inaktiv'}): Ports {', '.join(map(str, ports))} freigegeben"
    if shutil.which("firewall-cmd"):
        for p in ports:
            _run(["firewall-cmd", "--permanent", f"--add-port={p}/tcp"])
        _run(["firewall-cmd", "--reload"])
        return f"firewalld: Ports {', '.join(map(str, ports))} freigegeben"
    return None


def cmd_firewall(cfg, args):
    need_root("firewall")
    r = firewall_open(cfg)
    print(r or "Keine Firewall (ufw/firewalld) installiert – nichts zu tun.")


def unit_text(cfg):
    home_like = any(cfg.root == p or cfg.root.startswith(p + "/") for p in ("/home", "/root", "/run/user"))
    return f"""[Unit]
Description=LinPrint Druckdienst (Zebra/ZPL, PDF, SVG)
Documentation=file://{cfg.root}/README.md
After=network-online.target cups.service avahi-daemon.service
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=notify
NotifyAccess=main
User={SERVICE_USER}
Group={SERVICE_USER}
SupplementaryGroups=lp
Environment=LINPRINT_ROOT={cfg.root}
Environment=PYTHONUNBUFFERED=1
WorkingDirectory={cfg.root}
ExecStartPre=-{sys.executable} {os.path.join(cfg.root, "linprint-guard.py")}
ExecStart={sys.executable} {os.path.join(cfg.root, "linprint.py")} run
ExecReload=/bin/kill -HUP $MAINPID
Restart=always
RestartSec=5
WatchdogSec=60
TimeoutStartSec=90
TimeoutStopSec=20
UMask=0027
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ProtectSystem=full
{"ProtectHome=read-only" if home_like else "ProtectHome=true"}
PrivateTmp=true
ReadWritePaths={cfg.root}
RuntimeDirectory=linprint
RuntimeDirectoryMode=0750
RuntimeDirectoryPreserve=restart

[Install]
WantedBy=multi-user.target
"""


def systemd_running():
    return os.path.isdir("/run/systemd/system")


def service_install(cfg, quiet=False):
    if not systemd_running():
        fail("systemd läuft nicht – Autostart nicht möglich. Manuell starten:  linprint run")
        return False
    ensure_layout(cfg)
    target = os.path.join(cfg.root, "linprint.py")
    if os.path.abspath(SCRIPT_PATH) != target:
        shutil.copy2(SCRIPT_PATH, target)
        os.chmod(target, 0o755)
    install_guard(cfg)
    if not service_ids():
        subprocess.run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin",
                        "--home-dir", cfg.root, "--user-group", SERVICE_USER], check=True)
    for grp in filter(None, ("lp", cups_admin_group())):
        _run(["usermod", "-aG", grp, SERVICE_USER])
    own_tree(cfg.root)
    if not is_packaged():  # beim Debian-Paket kommt der Befehl als /usr/bin/linprint
        with open(WRAPPER_PATH, "w") as f:
            f.write(f'#!/bin/sh\nLINPRINT_ROOT="{cfg.root}" exec {sys.executable} "{target}" "$@"\n')
        os.chmod(WRAPPER_PATH, 0o755)
    with open(UNIT_PATH, "w") as f:
        f.write(unit_text(cfg))
    try:
        install_cups_helper(cfg)
        install_boot_helper(cfg)
    except OSError as e:
        warn(f"Hilfsdienste (CUPS-Installation, IP-Einrichtung, Boot-Partition) nicht eingerichtet: {e}")
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    _run(["systemctl", "enable", "linprint"])
    _run(["systemctl", "restart", "linprint"])
    for _ in range(10):
        time.sleep(1)
        en, ac = service_state()
        if ac == "active":
            break
    if not quiet or ac != "active":
        if ac == "active":
            ok(f"Dienst läuft, Autostart: {en}")
        else:
            fail(f"Dienst ist '{ac}'. Letzte Meldungen:")
            subprocess.run(["journalctl", "-u", "linprint", "-n", "25", "--no-pager"], check=False)
    return ac == "active"


def cmd_service(cfg, args):
    act = args.action
    if not shutil.which("systemctl") or not systemd_running():
        raise SystemExit("systemd läuft auf diesem System nicht – Dienst manuell starten:  linprint run")
    if act == "status":
        os.execvp("systemctl", ["systemctl", "status", "linprint", "--no-pager"])
    if act == "logs":
        os.execvp("journalctl", ["journalctl", "-u", "linprint", "-n", "100", "-f"])
    need_root(f"service {act}")
    if act == "install":
        service_install(cfg)
    elif act == "uninstall":
        systemctl("disable", "--now", "linprint")
        if os.path.exists(UNIT_PATH):
            os.remove(UNIT_PATH)
        systemctl("daemon-reload")
        print("Dienst entfernt (Dateien bleiben erhalten).")
    else:
        subprocess.run(["systemctl", act, "linprint"], check=False)
        subprocess.run(["systemctl", "--no-pager", "--lines=0", "status", "linprint"], check=False)


def ask(prompt, default=""):
    v = input(f"  {prompt}" + (f" [{default}]" if default != "" else "") + ": ").strip()
    return v or default


def cmd_reset(cfg, args):
    """2.0.5: wie „Konfiguration zurücksetzen“ in der Weboberfläche – IP/Netz, Ports und Admin-Konto bleiben immer."""
    need_root("Zurücksetzen")
    if not args.config:
        raise SystemExit("Bitte ausdrücklich angeben: sudo linprint reset --config [--printers --settings … | --all]")
    if not cfg.getbool("features", "debug_mode"):
        raise SystemExit("Nur im Debugging-Modus möglich: sudo linprint feature debug_mode on")
    parts = list(RESET_PARTS) if args.all else [k for k in RESET_PARTS if getattr(args, k, False)]
    if not parts:
        if not sys.stdin.isatty():
            raise SystemExit("Keine Auswahl – z. B. --printers --settings oder --all")
        print("  Was soll zurückgesetzt werden?  (IP/Netzwerk, Ports und Admin-Konto bleiben immer)")
        parts = [k for k, v in RESET_PARTS.items() if ask_yes(v, k in RESET_DEFAULT)]
        if not parts:
            return ok("Nichts ausgewählt – nichts geändert.")
    print("  Wird zurückgesetzt: " + ", ".join(RESET_PARTS[k].split(" (")[0] for k in parts))
    if not args.yes:
        if not sys.stdin.isatty():
            raise SystemExit("Ohne Terminal bitte mit --yes bestätigen.")
        if input("  Zum Bestätigen „reset“ eintippen: ").strip().lower() != "reset":
            return warn("Abgebrochen – nichts geändert.")
    r = config_reset(cfg, parts, os.environ.get("SUDO_USER") or "root")
    ok(f"Zurückgesetzt – Sicherung vorher: backups/{r['backup']}")
    if service_ids():
        subprocess.run(["systemctl", "restart", "linprint"])
        ok("LinPrint neu gestartet.")


def ask_yes(prompt, default=True):
    v = input(f"  {prompt} ({'J/n' if default else 'j/N'}): ").strip().lower()
    return default if not v else v in ("j", "ja", "y", "yes")


def ask_password(prompt="Passwort"):
    while True:
        pw = getpass.getpass(f"  {prompt} (min. 8 Zeichen): ")
        if len(pw) < 8:
            warn("Zu kurz.")
            continue
        if pw != getpass.getpass("  Wiederholen: "):
            warn("Stimmt nicht überein.")
            continue
        return pw


def step(n, total, title):
    print(color("1", f"\n[{n}/{total}] {title}"))


def primary_ip():
    nets = local_networks()
    return nets[0][2] if nets else "127.0.0.1"


def setup_printers(cfg):
    """Zebra-Drucker suchen, auswählen und hinzufügen (auch vom Installer aufgerufen)."""
    nets = ", ".join(str(n[1]) for n in local_networks()) or "–"
    print(f" {color('33', '/')} {color('33', f'Zebra-Drucker werden gesucht ({nets} und USB, ca. 15 s)')}", end="", flush=True)
    devs = [d for d in discover(cfg) if not d["configured"]]
    zebras = [d for d in devs if d["label"] or d.get("conn") == "usb-direct"]
    print("\r\033[K" if sys.stdout.isatty() else "", end="")
    if not zebras:
        print(f" {color('33', '!')} {color('33', 'Keine neuen Zebra-Drucker gefunden')}")
        print(color("2", "     Später: linprint discover -i  ·  linprint add-printer NAME IP  ·  Weboberfläche"))
        return []
    print(f" {color('1;92', '✓')} {color('1;92', f'{len(zebras)} Zebra-Drucker gefunden')}")
    for i, d in enumerate(zebras, 1):
        where = d.get("device") or d.get("ip")
        print(f"     {color('38;5;37', str(i))}) {d['title'][:40]:<40} {color('36', where)}")
    if not sys.stdin.isatty():
        return []
    sel = ask("Welche hinzufügen? (z.B. 1,2 · Enter = alle · n = keine)", "")
    idx = range(len(zebras)) if sel == "" else ([] if sel.lower().startswith("n") else
                                               [int(x) - 1 for x in re.findall(r"\d+", sel) if 0 < int(x) <= len(zebras)])
    added = []
    for i in idx:
        d = zebras[i]
        name = ask(f"Name für {d['title'][:30]}", f"{d['suggested_name']}_{len(added) + 1}" if len(idx) > 1 else d["suggested_name"])
        try:
            if d.get("device"):
                e = add_raw_printer(cfg, name, "usb", device=d["device"], usb_id=d.get("usb_id", ""), model=d.get("model", ""))
            else:
                e = add_raw_printer(cfg, name, "network", ip=d["ip"], port=str(d.get("raw_port", 9100)), model=d.get("model", ""))
            ok(f"{name} hinzugefügt ({e['dpi']} dpi)")
            added.append(name)
        except (ValueError, PrintError, OSError) as ex:
            fail(f"{name}: {ex}")
    if added and not cfg.get("printers", "label"):
        cfg.set("printers", "label", added[0])
        cfg.save()
        ok(f"Standard-Etikettendrucker: {added[0]}")
    if added and is_root():
        own_tree(cfg.root)
    return added


def cmd_setup(cfg, args):
    auto = args.yes
    if args.printers_only:
        ensure_layout(cfg)
        setup_printers(cfg)
        return
    if not args.no_banner:
        print(big_banner())
        print(color("1", "\n  Einrichtung\n"))
    if not is_root():
        warn("Ohne sudo können Zertifikat, Firewall und Autostart nicht eingerichtet werden.")
        print("    Empfohlen:  sudo linprint setup\n")
    ensure_layout(cfg)
    cfg.set("general", "rootdir", cfg.root)

    if args.advanced and not auto:
        step(0, 3, "Erweiterte Einstellungen")
        for key in ("network.http_enabled", "network.https_enabled", "network.api_port_http", "network.api_port_https",
                    "network.web_port_http", "network.web_port_https", "security.cors_origins", "general.UI_LANGUAGE",
                    "logging.level"):
            sec, k = key.split(".")
            val = ask(f"{CONFIG_DOCS[key][0]}", cfg.get(sec, k))
            cfg.set(sec, k, validate_config_value(key, val))
        cfg.save()

    # 1 – Admin-Konto
    step(1, 3, "Admin-Konto für die Weboberfläche")
    have = bool(cfg.get("security", "web_password_hash"))
    generated = None
    if auto:
        if not have:
            generated = readable_password()
            set_account(cfg, "admin", generated)
            ok("Konto 'admin' mit zufälligem Passwort angelegt")
        else:
            ok(f"Konto '{cfg.get('security', 'web_user')}' bleibt bestehen")
    elif have and not ask_yes(f"Konto '{cfg.get('security', 'web_user')}' existiert. Passwort neu setzen?", False):
        ok("Konto bleibt bestehen")
    else:
        while True:
            try:
                set_account(cfg, ask("Benutzername", cfg.get("security", "web_user") or "admin"), ask_password())
                ok("Konto gespeichert")
                break
            except ValueError as e:
                warn(str(e))

    # 2 – Drucker
    step(2, 3, "Zebra-Drucker suchen (Netzwerk und USB)")
    if auto:
        print("  übersprungen – Drucker später in der Weboberfläche hinzufügen")
    elif ask_yes("Jetzt suchen?", True):
        setup_printers(cfg)
    else:
        print("  übersprungen")

    # 3 – Dienst
    step(3, 3, "Dienst einrichten")
    if is_root():
        if cfg.getbool("network", "https_enabled"):
            if not os.path.exists(cfg.cert_file):
                cmd_cert(cfg, argparse.Namespace(days=3650, san=[], trust=True), quiet=True)
                ok("HTTPS-Zertifikat erstellt")
            else:
                ok("HTTPS-Zertifikat vorhanden")
        fw = firewall_open(cfg)
        if fw:
            ok(fw)
        if shutil.which("systemctl") and systemd_running():
            if service_install(cfg, quiet=True):
                ok("Autostart aktiviert, Dienst läuft")
        else:
            warn("systemd fehlt – Dienst manuell starten:  linprint run")
        own_tree(cfg.root)
    else:
        warn("übersprungen (sudo nötig)")

    https = cfg.getbool("network", "https_enabled")
    proto, port = ("https", cfg.get("network", "web_port_https")) if https else ("http", cfg.get("network", "web_port_http"))
    host = socket.gethostname()
    user = cfg.get("security", "web_user")
    print(color("38;5;37", "\n  ──────────────────────────────────────────────"))
    print(color("1", "  LinPrint ist bereit!"))
    print(f"  Weboberfläche:  {proto}://{host}.local:{port}")
    print(f"                  {proto}://{primary_ip()}:{port}")
    print(f"  Benutzer:       {user}")
    if generated:
        print(f"  Passwort:       {color('1', generated)}   (ändern: sudo linprint passwd)")
    if cfg.getbool("network", "http_enabled"):
        auto_tls = https and cfg.getbool("network", "tls_autodetect")
        # 2.0.9 (Punkt 116): auf https-Portalen blockiert der Browser http → https empfehlen
        print(f"  Druck-API:      {'https' if auto_tls else 'http'}://{primary_ip()}:{cfg.get('network', 'api_port_http')}/"
              + ("   (im Befundportal immer mit https://)" if auto_tls else ""))
    else:
        print(f"  Druck-API:      https://{primary_ip()}:{cfg.get('network', 'api_port_https')}/")
    print(color("38;5;37", "  ──────────────────────────────────────────────"))
    print("  Hilfe: linprint --help   ·   Prüfen: linprint doctor\n")


def cmd_passwd(cfg, args):
    if args.disable:
        cfg.set("security", "web_login", "false")
        cfg.save()
        print("Login für die Weboberfläche deaktiviert (nicht empfohlen).")
        return
    user = args.user or (cfg.get("security", "web_user") or "admin")
    if args.password_stdin:
        pw = sys.stdin.readline().rstrip("\n")
    else:
        if not args.user:
            user = ask("Benutzername", user)
        pw = ask_password("Neues Passwort")
    set_account(cfg, user, pw)
    print(f"Konto '{user}' gespeichert – alle bestehenden Anmeldungen wurden beendet.")
    zf = ACCESS_FILE   # 2.0.9: Zugangsdaten der Installation nach dem Wechsel entfernen
    try:
        if os.path.isfile(zf):
            os.remove(zf)
            print(f"Alte Zugangsdaten gelöscht ({zf}).")
    except OSError:
        pass


def cmd_printer_web(cfg, args):
    """Link zur Weboberfläche eines Druckers: erkannt (https/http/Spezialport) oder von Hand eingetragen."""
    ps = printers_overview(cfg)
    if not args.name:
        for p in ps:
            man = cfg.get("printer_web", p["name"], "")
            print(f"  {p['name']:<24} {man or printer_web_url(cfg, p) or '–'}" + (color("2", "  (von Hand)") if man else ""))
        print(color("2", "\n  Ändern: sudo linprint printer-web NAME URL   ·   automatisch: sudo linprint printer-web NAME auto"))
        return
    p = next((p for p in ps if p["name"] == args.name), None)
    if not p:
        raise SystemExit(f"Drucker „{args.name}“ nicht gefunden")
    if not args.url:
        return print(cfg.get("printer_web", p["name"], "") or printer_web_url(cfg, p) or "–")
    need_root("printer-web", console=True)
    url = "" if args.url.lower() == "auto" else args.url.strip()
    if url and not re.match(r"^https?://[^\s]+$", url):
        raise SystemExit("Adresse muss mit http:// oder https:// beginnen")
    if not cfg.cp.has_section("printer_web"):
        cfg.cp.add_section("printer_web")
    cfg.set("printer_web", p["name"], url)
    cfg.save()
    ok(f"{p['name']}: {url or 'automatisch erkennen'}")


def cmd_debug(cfg, args):
    """Debugging-Notizen wie in der Weboberfläche (Symbol neben „>_“)."""
    if args.action == "list":
        ns = debug_notes(cfg)
        if not feature_on(cfg, "debug_mode"):
            print(color("33", f"Debugging-Modus ist aus – einschalten: {sudo_hint()}linprint feature debug_mode on"))
        for n in ns:
            print(f"  {color('2', n['id'])}  {n['time'].replace('T', ' ')[:16]}  {n.get('user', '')}: {n['text']}")
        if not ns:
            print("Noch keine Notizen.")
        return
    need_root(f"notes {args.action}", console=True)
    if not feature_on(cfg, "debug_mode"):
        raise SystemExit(f"Debugging-Modus ist aus – zuerst: {sudo_hint()}linprint feature debug_mode on")
    if args.action == "clear" and not ask_confirm("Alle Debugging-Notizen löschen?"):
        return print("Abgebrochen – nichts verändert.")
    t = " ".join(args.text)
    debug_note_action(cfg, args.action, actor(), t if args.action == "delete" else "", t if args.action == "add" else "")
    ok({"add": "Notiz gespeichert", "delete": "Notiz gelöscht", "clear": "Alle Notizen gelöscht"}[args.action])


def cmd_doctor(cfg, args):
    if getattr(args, "export", None):
        with open(args.export, "w", encoding="utf-8") as f:
            f.write(diagnose_report(cfg))
        return ok(f"Diagnose gespeichert: {args.export}")
    sym = {"ok": color("32", "✓"), "warn": color("33", "!"), "error": color("31", "✗")}
    worst = "ok"
    print(color("1", f"LinPrint {VERSION} – Diagnose\n"))
    for c in doctor(cfg):
        print(f" {sym[c['level']]} {c['check']:<26} {c['detail']}")
        if c["level"] == "error" or (c["level"] == "warn" and worst == "ok"):
            worst = c["level"]
    sys.exit(1 if worst == "error" else 0)


def cmd_fix_permissions(cfg, args):
    need_root("fix-permissions")
    if not service_ids():
        raise SystemExit(f"Benutzer '{SERVICE_USER}' existiert nicht – zuerst: sudo linprint service install")
    own_tree(cfg.root)
    if os.path.exists(cfg.key_file):
        os.chmod(cfg.key_file, 0o600)
    print("Dateirechte korrigiert.")


def _print_devices(devs):
    if not devs:
        print("Keine Drucker gefunden.")
        return
    for i, d in enumerate(devs, 1):
        where = d.get("device") or d.get("ip") or ("USB (CUPS)" if d.get("conn") == "usb" else "")
        conf = f"  [eingerichtet: {d['configured']}]" if d.get("configured") else ""
        zeb = " [Zebra]" if d.get("label") else ""
        print(f"{i:>2}. {d['title'][:40]:<40}{zeb:<8} {where:<16} {','.join(map(str, d.get('ports', []))):<10}{conf}")


def cmd_discover(cfg, args):
    setup_logging(cfg)
    nets = args.subnet or ", ".join(str(n[1]) for n in local_networks()) or "–"
    print(f"Suche Drucker ({'nur USB/Bonjour/CUPS' if args.no_scan else nets + ' + USB'}) …")
    devs = discover(cfg, args.subnet, scan=not args.no_scan)
    _print_devices(devs)
    if devs and args.interactive and sys.stdin.isatty():
        sel = input("\nNummer zum Hinzufügen (leer = beenden): ").strip()
        if sel.isdigit() and 1 <= int(sel) <= len(devs):
            d = devs[int(sel) - 1]
            if d["suggest"] == "raw" or not shutil.which("lpadmin"):
                name = ask("Name", d["suggested_name"])
                e = (add_raw_printer(cfg, name, "usb", device=d["device"], usb_id=d.get("usb_id", ""), model=d.get("model", ""))
                     if d.get("device") else add_raw_printer(cfg, name, "network", ip=d["ip"], port=str(d.get("raw_port", 9100)),
                                                             model=d.get("model", "")))
                print(f"'{name}' hinzugefügt ({e['dpi']} dpi).")
            else:
                u = d.get("uris", {})
                name = cups_add(ask("Name", d["suggested_name"]), ask("Geräte-URI", u.get("ipps") or u.get("ipp") or u.get("usb") or u.get("socket", "")),
                                ask("Treiber", "everywhere"), d.get("title", ""))
                print(f"CUPS-Drucker '{name}' angelegt.")
            if ask_yes("Als Standard-Etikettendrucker setzen?", d.get("label", False)):
                cfg.set("printers", "label", name)
                cfg.save()


def cmd_probe(cfg, args):
    d = probe_host(cfg, args.target)
    if not d["reachable"]:
        raise SystemExit(f"{args.target}: keine Druckerports (9100/631/515) erreichbar.")
    _print_devices([d])


def cmd_printers(cfg, args):
    doc, lab = cfg.get("printers", "document"), cfg.get("printers", "label")
    printers = all_printers(cfg, check=True, zebra=True)
    if not printers:
        print("Keine Drucker eingerichtet – suchen mit:  linprint discover -i")
    for p in printers:
        flags = " ".join(f for f, on in (("[ETIKETT]", p["name"] == lab), ("[DOKUMENT]", p["name"] == doc)) if on)
        if p["type"] == "system":
            where = f"CUPS {p.get('uri', '')}"
        else:
            where = (f"USB {p['device']}" if p["conn"] == "usb" else f"{p['ip']}:{p['port']}") + f" {p['dpi']}dpi"
        print(f"{p['name']:<26} {where[:40]:<40} {p.get('status_text', ''):<20} {flags}")


def _parse_address(addr, port):
    if addr.startswith("/dev/"):
        return "usb", "", "9100", addr
    if addr.startswith("usb:"):
        return "usb", "", "9100", addr[4:]
    host, _, p = addr.partition(":")
    return "network", host, p or port, ""


def cmd_add_printer(cfg, args):
    conn, ip, port, dev = _parse_address(args.address, args.port)
    e = add_raw_printer(cfg, args.name, conn, ip, port, dev, args.language, args.dpi)
    where = e.get("device") or f"{e['ip']}:{e['port']}"
    st, txt = quick_status(e)
    print(f"Drucker '{e['name']}' gespeichert: {where}, {e['language']}, {e['dpi']} dpi – {txt}")
    if args.default:
        cfg.set("printers", "label", e["name"])
        cfg.save()
        print("Als Standard-Etikettendrucker gesetzt.")


PRINTER_NAME_RX = re.compile(r"^[A-Za-z0-9ÄÖÜäöüÀ-ÿ][A-Za-z0-9ÄÖÜäöüÀ-ÿ _-]{0,19}$")


def zebra_set_name(p, name):
    """Gerätenamen im Zebra setzen (device.friendly_name) – erscheint in der Druckeroberfläche und auf dem Konfig-Etikett."""
    safe = name.replace('"', "")
    zebra_send(p, f'! U1 setvar "device.friendly_name" "{safe}"\r\n', read_reply=False)


def rename_printer(cfg, old, new, user="-"):
    """2.0.5: Drucker umbenennen – derselbe Name in LinPrint, im Befundportal (getPrinters) und auf dem Zebra.
    Standards, Arbeitsplätze, Statistik, Zähler und Warteschlange ziehen mit. Zebra nicht erreichbar → später nachgetragen."""
    old, new = str(old or "").strip(), str(new or "").strip()
    if not PRINTER_NAME_RX.match(new):
        raise PrintError("Name: 1–20 Zeichen, Buchstaben, Zahlen, Leerzeichen, - und _")
    printers = cfg.manual_printers()
    p = next((x for x in printers if x["name"] == old), None)
    if not p:
        raise PrintError(f"Drucker „{old}“ ist nicht (mehr) vorhanden")
    if new == old:
        return {"name": new, "zebra": "unchanged"}
    if any(x["name"].lower() == new.lower() for x in all_printers(cfg, check=False) if x["name"] != old):
        raise PrintError(f"Es gibt bereits einen Drucker „{new}“")
    p["name"] = new
    cfg.save_manual_printers(printers)
    for k in ("document", "label"):
        if cfg.get("printers", k) == old:
            cfg.set("printers", k, new)
    cfg.save()
    st = load_stations(cfg)
    if any(s.get("label") == old or s.get("document") == old for s in st):
        for s in st:
            for k in ("label", "document"):
                if s.get(k) == old:
                    s[k] = new
        save_stations(cfg, st)
    with STATS.lock:
        d = STATS.data
        for m in [d.get("units", {})] + list(d.get("days", {}).values()) + [c for day in d.get("cdays", {}).values() for c in day.values()]:
            if isinstance(m, dict) and old in m and new not in m:
                m[new] = m.pop(old)
        STATS.dirty = True
    if old in ODOMETER:
        ODOMETER[new] = ODOMETER.pop(old)
    with QUEUE.lock:
        for it in QUEUE.items:
            if isinstance(it, dict) and it.get("printer") == old:
                it["printer"] = new
            elif getattr(it, "printer", None) == old:
                it.printer = new
    with JOBS_LOCK:
        for j in JOBS:
            if j.get("printer") == old:
                j["printer"] = new
    zebra = "skipped"
    if p.get("language", "zpl") == "zpl":
        try:
            zebra_set_name(p, new)
            zebra = "ok"
        except Exception as e:   # nicht erreichbar → beim nächsten Statusabgleich nachtragen
            p2 = cfg.manual_printers()
            for x in p2:
                if x["name"] == new:
                    x["zebra_name_pending"] = True
            cfg.save_manual_printers(p2)
            zebra = "pending"
            log.info("Zebra %s: Name wird nachgetragen, sobald erreichbar (%s)", new, e)
    log.info("Drucker umbenannt: %s → %s (Zebra: %s)", old, new, zebra)
    log_audit(cfg, user, "ADMIN", "PRINTER_UPDATED", {"rename": f"{old} → {new}", "zebra": zebra})
    return {"name": new, "zebra": zebra}


def zebra_names_pending(cfg):
    """Ausstehende Gerätenamen nachtragen (nach Umbenennen, als der Zebra aus war)."""
    printers = cfg.manual_printers()
    changed = False
    for p in printers:
        if p.get("zebra_name_pending"):
            try:
                zebra_set_name(p, p["name"])
                p.pop("zebra_name_pending", None)
                changed = True
                log.info("Zebra %s: Gerätename nachgetragen", p["name"])
            except Exception:
                pass
    if changed:
        cfg.save_manual_printers(printers)


def cmd_rename_printer(cfg, args):
    need_root("printer rename", console=True)
    r = rename_printer(cfg, args.old, args.new, actor())
    ok(f"Drucker umbenannt: {args.old} → {r['name']}  (erscheint so auch im Befundportal)")
    if r["zebra"] == "ok":
        ok("Name auch im Zebra gesetzt (Gerätename)")
    elif r["zebra"] == "pending":
        warn("Zebra gerade nicht erreichbar – der Name wird nachgetragen, sobald er erreichbar ist")


def cmd_remove_printer(cfg, args):
    if not any(p["name"] == args.name for p in all_printers(cfg, check=False)):
        raise SystemExit(f"Drucker „{args.name}“ ist nicht (mehr) vorhanden.")
    if any(p["name"] == args.name for p in cfg.manual_printers()):
        cfg.save_manual_printers([p for p in cfg.manual_printers() if p["name"] != args.name])
        print(f"Drucker '{args.name}' entfernt.")
    else:
        cups_remove(args.name)
        print(f"CUPS-Drucker '{args.name}' entfernt.")
    for k in ("document", "label"):
        if cfg.get("printers", k) == args.name:
            cfg.set("printers", k, "")
            cfg.save()



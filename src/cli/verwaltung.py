# ==========================================================================
# Warteschlange, Arbeitsplätze, Statistik, Sicherung, Update (CLI)
# ==========================================================================

def _ago(sec):
    return f"{sec // 60} Min" if sec >= 60 else f"{sec} s"


def cmd_queue(cfg, args):
    a = args.action
    if a == "list":
        items = internal_call(cfg, "/internal/queue")["queue"]
        if not items:
            print("Die Warteschlange ist leer.")
        for i in items:
            print(f"{i['id']}  {i['printer']:<18} {i['type']:<4} {i['copies']}x  wartet {_ago(i['age']):<7} "
                  f"{i['attempts']} Versuche  {color('2', i['error'][:60])}")
        return
    payload = {"action": a, "id": args.id, "printer": args.printer}
    if a in ("delete", "redirect") and not args.id:
        raise SystemExit(f"Aufruf: linprint queue {a} ID" + (" DRUCKER" if a == "redirect" else ""))
    r = internal_call(cfg, "/internal/queue", payload)
    print(r.get("message", "OK"))


def cmd_station(cfg, args):
    a = args.action
    if a == "list":
        st = load_stations(cfg)
        if not st:
            print("Keine Arbeitsplätze zugeordnet – Beispiel: linprint station add Empfang 192.168.1.23 --label ZD411")
        for s in st:
            print(f"{s['name']:<20} {s['match']:<20} Etikett: {s['label'] or '–':<16} Dokument: {s['document'] or '–':<16}"
                  + (" [immer]" if s.get("override") else ""))
    elif a == "add":
        if not args.address:
            raise SystemExit("Aufruf: linprint station add NAME ADRESSE --label DRUCKER [--document DRUCKER] [--always]")
        save_station(cfg, args.name, args.address, args.label or "", args.document or "", args.always)
        print(f"Arbeitsplatz '{args.name}' gespeichert.")
    elif a == "remove":
        remove_station(cfg, args.name)
        print(f"Arbeitsplatz '{args.name}' entfernt.")
    else:  # clients
        items = internal_call(cfg, "/internal/clients")["clients"]
        if not items:
            print("Noch keine Anfragen von Arbeitsplätzen seit dem Start des Dienstes.")
        for c in items:
            print(f"{c['ip']:<18} zuletzt {c['last'].replace('T', ' ')}  {c['count']:>4} Anfragen  "
                  f"{('→ ' + c['station']) if c['station'] else color('33', 'nicht zugeordnet')}")


def cmd_mail(cfg, args):
    """E-Mail-Versand (SMTP) anzeigen, einstellen und testen – wie Weboberfläche → E-Mail."""
    a = args.action
    if a == "test":
        if not args.value:
            raise SystemExit("Aufruf: linprint mail test ADRESSE")
        try:
            r = mail_test(cfg, args.value, actor())
        except PrintError as e:
            raise SystemExit(f"Senden fehlgeschlagen: {e}")
        return ok(f"Test-E-Mail gesendet an {r['to']}")
    if a == "relay":      # 2.0.9 (Punkt 112): Empfangsdienst ohne SMTP
        need_root("mail relay", console=True)
        if not args.value:
            raise SystemExit("Aufruf: linprint mail relay https://…  (Token wird abgefragt)  ·  linprint mail relay off")
        if args.value == "off":
            relay_save(cfg, "", "")
            return ok("Empfangsdienst ausgeschaltet")
        tok = getpass.getpass("Token (leer = bisherigen behalten): ") if sys.stdin.isatty() else sys.stdin.readline().strip()
        try:
            relay_save(cfg, args.value, tok)
        except ValueError as e:
            raise SystemExit(str(e))
        return ok("Empfangsdienst gespeichert – testen: linprint mail relay-test")
    if a == "relay-test":
        try:
            relay_test(cfg, actor())
        except PrintError as e:
            raise SystemExit(f"Senden fehlgeschlagen: {e}")
        return ok("Testnachricht an den Empfangsdienst gesendet")
    if a == "set":
        need_root("mail set", console=True)
        ch = {"smtp_host": args.host, "smtp_port": args.port, "smtp_user": args.user, "email_from": args.sender,
              "smtp_starttls": {"on": "true", "off": "false"}.get(args.starttls or "")}
        for k, v in ch.items():
            if v:
                cfg.set("alerts", k, validate_config_value(f"alerts.{k}", str(v)))
        if args.password:
            cfg.set("alerts", "smtp_password", getpass.getpass("SMTP-Passwort: ") if sys.stdin.isatty() else sys.stdin.readline().strip())
        cfg.save()
        ok("Gespeichert")
    g = lambda k: cfg.get("alerts", k) or "–"
    print(f"  SMTP-Server:  {g('smtp_host')}:{g('smtp_port')} · STARTTLS {'an' if cfg.getbool('alerts', 'smtp_starttls') else 'aus'}")
    print(f"  Benutzer:     {g('smtp_user')} · Passwort {'gespeichert' if cfg.get('alerts', 'smtp_password') else '–'}")
    print(f"  Absender:     {g('email_from')}")
    print(f"  Empfangsdienst: {'eingerichtet (' + urlparse(cfg.get('debug', 'relay_url')).hostname + ')' if cfg.get('debug', 'relay_url', '') else '–'}"
          + "  (Debugging-Infos ohne SMTP)")
    print(f"  Genutzt für:  Benachrichtigungen → {g('email_to')} · Tickets → {ticket_to(cfg) or '–'} · Debugging → {debug_recipient(cfg) or '–'}")


def cmd_export(cfg, args):
    """CSV-Export (wie „Exportieren …“ in der Weboberfläche) – ohne Druckinhalte, Auftragsnamen und Passwörter."""
    if args.what not in EXPORTS:
        raise SystemExit("Was exportieren? " + ", ".join(f"{k} ({v})" for k, v in EXPORTS.items()))
    STATS.load(cfg)
    try:
        name, text = export_csv(cfg, args.what, args.date_from or "", args.date_to or "")
    except PrintError as e:
        raise SystemExit(str(e))
    path = args.file or name
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    ok(f"{EXPORTS[args.what]} exportiert: {os.path.abspath(path)} ({len(text.splitlines()) - 1} Zeilen)")


def cmd_stats(cfg, args):
    if getattr(args, "by", "printer") == "client" or getattr(args, "printer", None):
        return print_clients(cfg, getattr(args, "printer", None), max(1, getattr(args, "days", 30) or 30))
    st = load_stats_live(cfg).summary([p["name"] for p in all_printers(cfg, check=False)])
    print(color("1", f"Gedruckte Etiketten{' seit ' + st['since'] if st.get('since') else ''}\n"))
    print(f"  {'Drucker':<22}{'Heute':>7}{'7 Tage':>9}{'30 Tage':>9}{'Gesamt':>10}   letzte 14 Tage")
    bars = " ▁▂▃▄▅▆▇█"
    for p in st["printers"]:
        mx = max(p["series"]) or 1
        spark = "".join(bars[round(v / mx * 8)] if v else "·" for v in p["series"])
        print(f"  {p['name'][:21]:<22}{p['today']:>7}{p['week']:>9}{p['month']:>9}{p['total']:>10}   {color('38;5;37', spark)}")
    zebras = [p for p in cfg.manual_printers() if p.get("language") == "zpl"]
    if zebras and not args.no_odometer:
        print(color("1", "\nZähler der Zebra-Drucker\n"))
        warn_km = int(cfg.get("stats", "head_warn_km", "0") or 0)
        for p in zebras:
            try:
                o = read_odometer(p)
            except Exception:
                o = None
            if not o:
                print(f"  {p['name']:<22}{color('2', 'nicht abfragbar')}")
                continue
            km = (o["head_new_cm"] or 0) / 100000
            flag = color("33", f"  ! Druckkopf über {warn_km} km") if warn_km and km >= warn_km else ""
            print(f"  {p['name']:<22}Druckkopf {_fmt_len(o['head_new_cm']):>10} · seit Reinigung {_fmt_len(o['head_clean_cm']):>10}"
                  f" · gesamt {_fmt_len(o['total_cm']):>10}" + (f" · {o['labels']} Etiketten" if o['labels'] is not None else "") + flag)


def _fmt_len(cm):
    if cm is None:
        return "–"
    return f"{cm / 100000:.2f} km" if cm >= 100000 else f"{cm / 100:.1f} m"


def cmd_backup(cfg, args):
    if args.action == "create":
        need_root("backup create")
        pw = ""
        if args.encrypt:
            pw = ask_password("Passwort für die Sicherung")
        data, name = make_backup(cfg, pw)
        path = args.file or os.path.join(os.getcwd(), name)
        with open(path, "wb") as f:
            f.write(data)
        os.chmod(path, 0o600)
        print(f"Sicherung gespeichert: {path} ({len(data) // 1024} KB" + (", verschlüsselt)" if pw else ")"))
        if not pw:
            print(color("33", "  Hinweis: enthält Passwort-Hash und HTTPS-Schlüssel – sicher aufbewahren (oder --encrypt)."))
    else:
        need_root("backup restore")
        if not args.file:
            raise SystemExit("Aufruf: sudo linprint backup restore DATEI")
        with open(args.file, "rb") as f:
            data = f.read()
        pw = getpass.getpass("  Passwort der Sicherung: ") if data[:8] == b"Salted__" else ""
        manifest, restored = restore_backup(cfg, data, pw)
        print(f"Wiederhergestellt: Sicherung vom {manifest.get('created', '?').replace('T', ' ')} "
              f"({manifest.get('host', '?')}, Version {manifest.get('version', '?')})")
        for r in restored:
            print(f"  {color('32', '✓')} {r}")
        own_tree(cfg.root)
        if service_state()[1] == "active":
            systemctl("restart", "linprint")
            print("Dienst neu gestartet.")


def cmd_sdcard(cfg, args):
    kind = root_storage()
    label = {"sd": "SD-Karte", "ssd": "SSD/Festplatte"}.get(kind, "unbekannt")
    if args.action == "status":
        on = cfg.getbool("system", "sd_protect")
        if not is_raspberry_pi() and kind != "sd":   # 2.0.5: VM/Server – Schutz ergibt dort keinen Sinn
            print(f"Datenträger:        {label}")
            print("SD-Karten-Schutz:   nicht nötig (kein Raspberry Pi mit SD-Karte)")
            return
        print(f"Datenträger:        {label}")
        print(f"SD-Karten-Schutz:   {'an' if on else 'aus'}")
        print(f"Logs:               {cfg.log_dir}" + ("  (Arbeitsspeicher, nach Neustart leer)" if on else ""))
        print(f"Systemprotokoll:    {'im Arbeitsspeicher' if os.path.exists(JOURNALD_DROPIN) else 'auf dem Datenträger'}")
        if kind == "sd" and not on:
            print(color("33", "\nEmpfehlung: sudo linprint sdcard on"))
        return
    need_root(f"sdcard {args.action}")
    on = args.action == "on"
    if on and kind == "ssd" and not args.force:
        print(("Der Pi" if is_raspberry_pi() else "Dieses Gerät") + " startet von einer SSD/Festplatte – der Schutz ist dort nicht nötig.")
        print("Trotzdem einschalten:  sudo linprint sdcard on --force")
        return
    cfg.set("system", "sd_protect", "true" if on else "false")
    cfg.save()
    if on:
        os.makedirs(os.path.dirname(JOURNALD_DROPIN), exist_ok=True)
        with open(JOURNALD_DROPIN, "w") as f:
            f.write("# LinPrint: Systemprotokoll im Arbeitsspeicher halten (SD-Karte schonen)\n"
                    "[Journal]\nStorage=volatile\nRuntimeMaxUse=48M\n")
    elif os.path.exists(JOURNALD_DROPIN):
        os.remove(JOURNALD_DROPIN)
    systemctl("restart", "systemd-journald")
    if service_state()[1] == "active":
        if os.path.exists(UNIT_PATH):  # RuntimeDirectory in älteren Unit-Dateien nachrüsten
            with open(UNIT_PATH, "w") as f:
                f.write(unit_text(cfg))
            systemctl("daemon-reload")
        systemctl("restart", "linprint")
    if on:
        ok("SD-Karten-Schutz an")
        print("    · LinPrint-Logs liegen im Arbeitsspeicher (/run/linprint), nach einem Neustart sind sie leer")
        print("    · Statistik wird alle 15 Minuten statt jede Minute gespeichert")
        print("    · Systemprotokoll (journald) im Arbeitsspeicher, max. 48 MB")
    else:
        ok("SD-Karten-Schutz aus – Logs wieder unter " + os.path.join(cfg.root, "logs"))


def cmd_reprint(cfg, args):
    if not args.id:
        r = internal_call(cfg, "/internal/jobs")
        avail = r.get("reprint", {})
        jobs = [j for j in r["jobs"] if j["id"] in avail]
        if not jobs:
            mins = cfg.get("jobs", "reprint_minutes", "10")
            print(f"Keine Aufträge zum erneuten Drucken (Inhalte bleiben {mins} Min. im Arbeitsspeicher)."
                  if mins != "0" else "„Erneut drucken“ ist ausgeschaltet (jobs.reprint_minutes = 0).")
        for j in jobs:
            print(f"{j['id']}  {j['time'].replace('T', ' ')}  {j['type']:<4} {j['printer']:<20} noch {avail[j['id']] // 60} Min")
        if jobs:
            print("\nErneut drucken:  linprint reprint ID [--printer NAME]")
        return
    r = internal_call(cfg, "/internal/reprint", {"id": args.id, "printer": args.printer})
    j = r["job"]
    print(f"Erneut gesendet an {j['printer']}: {j['message']}")


def cmd_alerts(cfg, args):
    if args.action == "test":
        if not Alerts.configured(cfg):
            raise SystemExit("Keine Benachrichtigung eingerichtet. Beispiel:\n"
                             "  sudo linprint config set alerts.webhook_url https://ntfy.sh/meine-praxis-drucker")
        Alerts().send(cfg, "Testmeldung", "Testmeldung von der Kommandozeile. Benachrichtigungen funktionieren.")
        print("Testmeldung gesendet.")
    else:
        for k in DEFAULTS["alerts"]:
            v = cfg.get("alerts", k)
            print(f"  alerts.{k:<16} {'********' if k == 'smtp_password' and v else v}")



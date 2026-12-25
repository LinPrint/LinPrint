#@plattform wartung_system.py
def restart_risk_lines(risk):
    li = []
    if risk.get("queue"):
        li.append(f"{risk['queue']} wartende Aufträge in der Warteschlange gehen verloren.")
    if risk.get("reprint"):
        li.append(f"„Nochmals drucken“ ist danach leer ({risk['reprint']} Aufträge).")
    return li


RESET_PARTS = {   # 2.0.5: „Konfiguration zurücksetzen“ (nur im Debugging-Modus) – Standardauswahl in Klammern
    "printers": "Drucker (Etiketten- und Büro-Drucker)",            # an
    "settings": "Einstellungen (Funktionen, RMM, Benachrichtigungen, Sicherheit, Ansicht)",   # an
    "pcs": "Arbeitsplätze und PCs",                                   # an
    "stats": "Statistik, Letzte Drucke und Meldungen",               # an
    "notes": "Debugging-Notizen",                                     # an
    "praxis": "Praxis-Stammdaten",                                    # aus
    "statuspage": "Statusseite (Logo, Name, Hinweis, Support)",      # aus
    "certs": "Zertifikate (neu erzeugen – alle PCs müssen neu importieren)",   # aus
}
RESET_DEFAULT = ("printers", "settings", "pcs", "stats", "notes")
# bleibt immer: IP/Netzwerk, Ports, Admin-Konto mit Passwort; dazu Update-Kanal und Debugging-Modus (sonst wäre der Test-Pi „weg“)
RESET_KEEP = {("security", "web_user"), ("security", "web_password_hash"), ("security", "session_secret"),
              ("general", "config_version"), ("update", "repo"), ("update", "channel"), ("features", "debug_mode")}


def factory_reset(cfg, user="-", certs=False):
    """2.1.6 (Punkt 38): Werkseinstellung – alles ausser IP/Netzwerk, Ports und Hauptkonto (sonst wäre das Gerät nicht mehr erreichbar).
    Zertifikate nur auf Wunsch: danach müssen alle PCs neu importieren. Protokoll und Sicherungen bleiben."""
    return config_reset(cfg, [p for p in RESET_PARTS if p != "certs" or certs], user, factory=True)


def config_reset(cfg, parts, user="-", factory=False):
    """Ausgewählte Teile auf den Zustand einer Neuinstallation zurücksetzen. Vorher automatische Sicherung."""
    if not factory and not cfg.getbool("features", "debug_mode"):
        raise PrintError("Zurücksetzen ist nur im Debugging-Modus möglich (sudo linprint feature debug_mode on)")
    parts = [p for p in parts if p in RESET_PARTS]
    if not parts:
        raise PrintError("Nichts ausgewählt")
    backup = update_backup(cfg, VERSION, "reset")
    rm = lambda p: os.path.exists(p) and os.remove(p)
    if "printers" in parts:
        cfg.save_manual_printers([])
        cfg.set("printers", "label", "")
        cfg.set("printers", "document", "")
    if "settings" in parts:
        for sec, opts in DEFAULTS.items():
            if sec in ("network", "status") or not isinstance(opts, dict):
                continue
            for k, v in opts.items():
                if ((sec, k) not in RESET_KEEP and not (sec == "printers" and k in ("label", "document"))
                        and not (sec == "general" and k in ("site_name", "logo_type"))):   # gehören zur Statusseite
                    cfg.set(sec, k, str(v))
        cfg.set("features", "debug_mode", "false" if factory else "true")
    if "statuspage" in parts:
        for k, v in (DEFAULTS.get("status") or {}).items():
            cfg.set("status", k, str(v))
        for k in ("site_name", "logo_type"):
            cfg.set("general", k, str(DEFAULTS["general"].get(k, "")))
        lp = logo_path(cfg)
        if os.path.isdir(lp):
            shutil.rmtree(lp, ignore_errors=True)
        elif os.path.exists(lp):
            os.remove(lp)
    if "pcs" in parts:
        rm(stations_path(cfg))
        rm(pcs_path(cfg))
    if "praxis" in parts:
        rm(praxis_path(cfg))
    if "notes" in parts:
        rm(debug_notes_path(cfg))
    if "stats" in parts:
        with STATS.lock:
            STATS.data = {"days": {}}
            STATS.dirty = True
        STATS.flush()
        JOBS.clear()
        NOTICES.dismiss("", everything=True)
    if "certs" in parts:
        cfg.set("security", "cert_mode", "self")
        for p in (cfg.cert_file, os.path.join(os.path.dirname(cfg.cert_file), "server.key")) + tuple(ca_paths(cfg)):
            rm(p)
    if factory:
        users_clear(cfg)
        for f in BACKUP_FILES:   # z. B. Auswahl der Windows-Drucker
            if f.startswith("config/windows-"):
                rm(os.path.join(cfg.root, f))
    cfg.save()
    log_audit(cfg, user, "ADMIN", "CONFIG_RESET", {"factory": factory, "parts": parts, "backup": os.path.basename(backup or "")})
    log.warning("Konfiguration zurückgesetzt (%s) von %s – Sicherung: %s", ", ".join(parts), user, backup)
    return {"parts": parts, "backup": os.path.basename(backup or "")}


#@plattform neustart.py
#@plattform cups_befehle.py
def cmd_user_account(cfg, args):
    """2.1.6 (Punkt 36): weitere Benutzer in der Shell – gleiche Regeln wie in der Weboberfläche."""
    what, name = args.what, "" if args.action == "status" else args.action
    if what == "list":
        for u in users_list(cfg):
            print(f"  {u['user']:<24} {ROLES.get(u['role'], u['role']):<14} {'2FA' if u['tfa'] else '–':<4} {(u['last_login'] or '')[:16].replace('T', ' '):<17}"
                  + (u["name"] or "") + (color("33", " gesperrt") if u["locked"] else "") + (color("2", " Hauptkonto") if u["main"] else ""))
        if not users_on(cfg):
            print(color("2", "  „Mehrere Benutzer“ ist aus – nur das Hauptkonto kann sich anmelden (sudo linprint feature multi_user on)"))
        return
    if os.environ.get("LINPRINT_CONSOLE"):
        raise SystemExit("Benutzer bitte unter Sicherheit → Benutzerkonten oder direkt am Gerät verwalten – nicht in der Web-Konsole.")
    need_root(f"user {what}")
    if not name:
        raise SystemExit(f"Benutzername fehlt: sudo linprint user {what} NAME")
    try:
        if what == "add":
            pw = user_add(cfg, name, args.label or "", args.role or "user")
        elif what == "role":
            cur = next((u for u in users_load(cfg) if u["user"] == name), {})
            user_update(cfg, name, cur.get("name", "") if args.label is None else args.label, args.role or cur.get("role", "user"))
        elif what == "password":
            pw = user_reset_password(cfg, name)
        elif what in ("lock", "unlock"):
            user_lock(cfg, name, what == "lock")
        elif what == "delete":
            if not args.yes and input(f"  Zum Bestätigen den Benutzernamen „{name}“ eintippen: ").strip() != name:
                raise SystemExit("Abgebrochen – nichts verändert.")
            user_delete(cfg, name)
    except PrintError as e:
        raise SystemExit(str(e))
    log_audit(cfg, actor(), "ADMIN", {"add": "USER_CREATED", "delete": "USER_DELETED"}.get(what, "USER_UPDATED"), {"user": name, "action": what})
    ok(f"Benutzer „{name}“: " + {"add": "angelegt", "role": "gespeichert", "password": "neues Passwort", "lock": "gesperrt", "unlock": "entsperrt", "delete": "gelöscht"}[what])
    if what in ("add", "password"):
        print(f"  Passwort: {color('1', pw)}   (gilt einmal – muss bei der Anmeldung geändert werden)")
    if what == "add" and not users_on(cfg):
        warn("„Mehrere Benutzer“ ist noch aus: sudo linprint feature multi_user on")


def cmd_user(cfg, args):
    """2.0.8 (Punkt 82): 2FA in der Shell. Einrichten und Zurücksetzen nur direkt am Gerät bzw. per SSH."""
    admin = cfg.get("security", "web_user", "")
    if args.what != "2fa":
        return cmd_user_account(cfg, args)
    if args.action not in ("status", "setup", "codes", "reset"):
        raise SystemExit("linprint user 2fa status|setup|codes|reset [Benutzername]")
    name = args.name or admin
    if name != admin and name not in {u["user"] for u in users_load(cfg)}:
        raise SystemExit(f"Unbekanntes Konto „{name}“ – alle Konten: linprint user 2fa status")
    st = tfa_status(cfg, name)
    if args.action == "status" and not args.name and users_load(cfg):   # 2.1.6: alle Konten
        print(color("1", "Benutzer") + ("" if users_on(cfg) else color("33", "  („Mehrere Benutzer“ ist aus – nur das Hauptkonto kann sich anmelden)")))
        for u in users_list(cfg):
            print(f"  {u['user']:<24} {ROLES.get(u['role'], u['role']):<14} {'2FA' if u['tfa'] else '–':<4}"
                  + (" gesperrt" if u["locked"] else "") + (" · Hauptkonto" if u["main"] else ""))
        print()
    if args.action == "status":
        print(color("1", "Zwei-Faktor-Anmeldung"))
        print(f"  {name or '–':<16} {color('32', 'aktiv') if st['enabled'] else color('33', 'nicht eingerichtet')}"
              + (f" · seit {st['since'][:10]} · {st['codes_left']} Notfallcodes übrig" if st["enabled"] else ""))
        print(f"  Pflicht: {'ja' + (' (gehärteter Modus)' if st['hardened'] else '') if st['required'] else 'nein'}"
              f" · Gerät vertrauen: {str(st['trust_days']) + ' Tage' if st['trust_days'] else 'aus'}")
        print(color("2", "  Einrichten: sudo linprint user 2fa setup · Notfall: sudo linprint user 2fa reset"))
        return
    if os.environ.get("LINPRINT_CONSOLE"):
        raise SystemExit("Aus Sicherheitsgründen nur direkt am Gerät oder per SSH – nicht in der Web-Konsole.")
    need_root(f"user 2fa {args.action}")
    if not admin:
        raise SystemExit("Noch kein Admin-Konto – zuerst: sudo linprint passwd")
    if args.action == "setup":
        if st["enabled"]:
            raise SystemExit("2FA ist bereits eingerichtet. Neu einrichten: zuerst sudo linprint user 2fa reset")
        s = tfa_setup_start(cfg, name)
        print(color("1", f"\n  2FA einrichten für „{name}“") + "\n  Mit der Authenticator-App scannen:\n")
        print(qr_terminal(s["uri"]))
        print(f"\n  Oder Schlüssel eingeben: {color('1', s['secret'])}\n")
        for _ in range(3):
            code = input("  Code aus der App (6 Ziffern): ").strip()
            try:
                codes = tfa_setup_finish(cfg, code, actor(), name)
                break
            except PrintError as e:
                print(color("31", "  " + str(e)))
        else:
            raise SystemExit("Abgebrochen – 2FA nicht eingerichtet.")
        ok("2FA eingerichtet")
        print(color("1", "\n  Notfallcodes (je einmal gültig) – jetzt sicher aufbewahren:"))
        for i in range(0, 10, 2):
            print(f"    {codes[i]}    {codes[i + 1]}")
        print()
        return
    if args.action == "codes":
        if not st["enabled"]:
            raise SystemExit("2FA ist nicht eingerichtet")
        codes = tfa_new_recovery(cfg, actor(), name)
        ok("Neue Notfallcodes – die alten sind ungültig:")
        for i in range(0, 10, 2):
            print(f"    {codes[i]}    {codes[i + 1]}")
        return
    if args.action == "reset":
        print(color("1;31", f"\n  ⚠  2FA für „{name}“ zurücksetzen – danach Anmeldung nur mit Passwort,"
                             "\n     bis 2FA neu eingerichtet ist." + (" 2FA ist Pflicht: Einrichtung bei der nächsten Anmeldung." if st["required"] else "")))
        if not args.yes and input(f"  Zum Bestätigen den Benutzernamen „{name}“ eintippen: ").strip() != name:
            raise SystemExit("Abgebrochen – nichts verändert.")
        tfa_reset(cfg, actor(), "zurückgesetzt (Shell)", name)
        ok("2FA zurückgesetzt")


#@plattform wartung_befehl.py
def cmd_firefox(cfg, args):
    """2.0.9 (Punkt 113): policies.json für Firefox an den Arbeitsplätzen."""
    if args.domains is not None:
        need_root("firefox --domains", console=True)
        cfg.set("status", "portal_domains", ",".join(d.strip().lower() for d in args.domains.split(",") if d.strip()))
        cfg.save()
    sys.stdout.write(firefox_policies(cfg).decode())
    print(color("2", "  → Linux: /etc/firefox/policies/policies.json (+ linprint.crt nach /usr/lib/mozilla/certificates/)  ·  "
                     "Windows: C:\\Program Files\\Mozilla Firefox\\distribution\\policies.json"), file=sys.stderr)


def cmd_statuspage(cfg, args):
    """2.0.9 (Punkt 104): einfache Adresse der Statusseite, z. B. http://drucker"""
    if args.action == "address":
        need_root("statuspage address", console=True)
        try:
            name = None if args.name is None else ("" if args.name in ("off", "-") else args.name)
            cfg.set("status", "easy_name", easy_name_check(name)) if name is not None else None
            if args.port80:
                cfg.set("status", "easy_port80", "true" if args.port80 == "on" else "false")
            if args.llmnr:
                cfg.set("status", "easy_llmnr", "true" if args.llmnr == "on" else "false")
            cfg.save()
        except PrintError as e:
            raise SystemExit(str(e))
        _run(["systemctl", "reload", "linprint"])
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"easy_name": cfg.get("status", "easy_name", ""),
                                                             "easy_port80": cfg.get("status", "easy_port80", "false"), "via": "shell"})
    i = easy_info(cfg)
    print(f"  Name im Netz:  {i['name'] or '–'}")
    print(f"  Port 80:       {'ein' if i['port80'] else 'aus'}")
    for u in i["urls"]:
        print(f"  Adresse:       {u}")
    if i["dns"]:
        print(color("2", f"  Falls der Name nicht gefunden wird – DNS-Eintrag im Router/Server: {i['dns']}"))
    print(color("2", "  Ändern: sudo linprint statuspage address drucker --port80 on   ·   aus: sudo linprint statuspage address off"))


def cmd_notice(cfg, args):
    """2.0.7: Hinweis der Statusseite per Shell (auch für RMM)."""
    if args.action in ("set", "off"):
        need_root(f"notice {args.action}")
        d = {"notice_enabled": args.action == "set"}
        if args.action == "set":
            if args.text is not None:
                d["notice_text"] = args.text
            if args.nfrom is not None:
                d["notice_from"] = args.nfrom
            if args.nuntil is not None:
                d["notice_until"] = args.nuntil
            if not (d.get("notice_text") or cfg.get("status", "notice_text", "")).strip():
                raise SystemExit("Hinweistext fehlt: --text \"…\"")
        try:
            save_status_cfg(cfg, d)
        except ValueError as e:
            raise SystemExit(str(e))
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"notice": args.action, "via": "shell"})
    ph = {"off": "aus", "empty": "ohne Text", "planned": "geplant", "active": "sichtbar", "expired": "abgelaufen"}[notice_phase(cfg)]
    print(f"Hinweis:  {ph}\nText:     {cfg.get('status', 'notice_text', '') or '–'}\n"
          f"Ab:       {cfg.get('status', 'notice_from', '') or 'sofort'}\nBis:      {cfg.get('status', 'notice_until', '') or 'ohne Ende'}")


def cmd_default(cfg, args):
    if args.document is None and args.label is None:
        print(f"label    = {cfg.get('printers', 'label') or '–'}\ndocument = {cfg.get('printers', 'document') or '–'}")
        return
    names = {p["name"] for p in all_printers(cfg, check=False)}
    if args.document:
        check_document_printer(cfg, args.document)
    for k in ("document", "label"):
        v = getattr(args, k)
        if v is not None:
            if v and v not in names:
                warn(f"'{v}' ist nicht eingerichtet (trotzdem gespeichert)")
            cfg.set("printers", k, v)
    cfg.save()
    print(f"label    = {cfg.get('printers', 'label') or '–'}\ndocument = {cfg.get('printers', 'document') or '–'}")


def cmd_zebra(cfg, args):
    p = get_raw(cfg, args.name)
    a = args.action
    if a in ("status", "info"):
        d = zebra_details(p)
        i, st = d["info"], d["status"]
        print(color("1", f"{p['name']}") + f"  ({p.get('device') or p.get('ip') + ':' + str(p.get('port'))})")
        print(f"  Modell:      {i.get('model', '–')}\n  Firmware:    {i.get('firmware', '–')}\n  Auflösung:   {i.get('dpi', '–')} dpi")
        if st:
            print("  Status:      " + (color("33", ", ".join(st["problems"])) if st["problems"] else color("32", "Bereit")))
        for v in d["vars"]:
            if v["value"] and v["key"] != "appl.name":  # Firmware steht schon oben
                print(f"  {v['label'] + ':':<26}{v['value']}")
    elif a == "settings":
        zebra_settings(p, args.darkness, args.speed, args.method, args.media, args.width, args.length)
        print("Einstellungen gesendet und im Drucker gespeichert.")
    elif a in ("counter-clean", "counter-head"):
        if not getattr(args, "yes", False) and not ask_confirm(f"  Zähler „{'seit Reinigung' if a == 'counter-clean' else 'Druckkopf'}“ von {p['name']} auf 0 setzen?"):
            raise SystemExit("Abgebrochen – nichts verändert.")
        zebra_send(p, f'! U1 setvar "{"odometer.headclean" if a == "counter-clean" else "odometer.headnew"}" "0"\r\n')
        ok("Zähler zurückgesetzt")
    elif a == "send":
        data = open(args.file, encoding="utf-8").read() if args.file else " ".join(args.command)
        if not data:
            raise SystemExit("Nichts zu senden – ZPL als Text oder --file angeben.")
        reply = zebra_send(p, data)
        print(reply or "(keine Antwort)")
    else:
        key = {"config-label": "config"}.get(a, a)
        zebra_action(p, key)
        print(f"{ZEBRA_ACTIONS[key][1]}: gesendet.")


def validate_config_value(key, value):
    desc, typ, _ = CONFIG_DOCS[key]
    v = str(value).strip()
    if key == "security.api_allow":
        return validate_allowlist(v)
    if typ == "bool":
        if v.lower() not in ("true", "false", "1", "0", "yes", "no", "ja", "nein", "on", "off"):
            raise ValueError(f"{key}: true oder false erwartet")
        return "true" if v.lower() in ("true", "1", "yes", "ja", "on") else "false"
    if typ in ("int", "port"):
        if not v.isdigit():
            raise ValueError(f"{key}: Zahl erwartet")
        if typ == "port" and not 1 <= int(v) <= 65535:
            raise ValueError(f"{key}: Port 1–65535")
        return v
    if typ.startswith("choice:"):
        choices = typ[7:].split(",")
        match = [c for c in choices if c.lower() == v.lower()]
        if not match:
            raise ValueError(f"{key}: erlaubt sind {', '.join(choices)}")
        return match[0]
    return v


def cmd_config(cfg, args):
    a = list(args.args)
    if not a or a[0] == "list":
        print(color("1", f"Konfiguration ({cfg.ini_path})\n"))
        last = None
        for key, (desc, typ, restart) in CONFIG_DOCS.items():
            sec, k = key.split(".")
            if sec != last:
                print(color("38;5;37", f"[{sec}]"))
                last = sec
            val = cfg.get(sec, k, "")
            if val and ("password" in k or k == "api_key"):
                val = "********"
            print(f"  {key:<30} = {val or '–'}")
            print(color("2", f"      {desc}" + ("  (Neustart nötig)" if restart else "")))
        print("\nÄndern:  linprint config set SCHLÜSSEL WERT    z.B.  linprint config set logging.level DEBUG")
        return
    if a[0] == "get" and len(a) == 2:
        a = a[1:]
    if a[0] == "set":
        a = a[1:]
    if len(a) == 1:
        key = a[0]
        if "." not in key:
            raise SystemExit("Schlüssel im Format abschnitt.name – Liste: linprint config list")
        key = next((d for d in CONFIG_DOCS if d.lower() == key.lower()), key)
        sec, k = key.split(".", 1)
        print(cfg.get(sec, k, ""))
        return
    if len(a) != 2:
        raise SystemExit("Aufruf: linprint config [list | get SCHLÜSSEL | set SCHLÜSSEL WERT]")
    key, value = a
    key = next((k for k in CONFIG_DOCS if k.lower() == key.lower()), key)  # Gross-/Kleinschreibung egal
    if key not in CONFIG_DOCS:
        if key in ("security.web_password_hash", "security.session_secret"):
            raise SystemExit("Passwort bitte mit 'linprint passwd' setzen.")
        raise SystemExit(f"Unbekannter Schlüssel '{key}' – Liste: linprint config list")
    value = validate_config_value(key, value)
    sec, k = key.split(".", 1)
    cfg.set(sec, k, value)
    cfg.save()
    restart = CONFIG_DOCS[key][2]
    shown = "********" if value and ("password" in k or k == "api_key") else value
    print(f"{key} = {shown}" + ("   → wirksam nach: sudo systemctl restart linprint" if restart
                                 else "   → wird vom Dienst automatisch übernommen"))


def set_capture(cfg, minutes):
    until = time.time() + minutes * 60 if minutes > 0 else 0
    cfg.set("logging", "capture_until", str(int(until)))
    cfg.save()
    log.info("Mitschnitt-Modus %s", f"aktiv für {minutes} Minuten" if minutes > 0 else "beendet")
    return until


def cmd_capture(cfg, args):
    if args.action == "on":
        until = set_capture(cfg, args.minutes)
        print(f"Mitschnitt aktiv bis {datetime.datetime.fromtimestamp(until):%H:%M} Uhr.")
        print("Jetzt im Befundportal: Drucker anzeigen lassen und ein Etikett drucken. Danach:  linprint capture show")
    elif args.action == "off":
        set_capture(cfg, 0)
        print("Mitschnitt beendet.")
    elif args.action == "status":
        print(f"Mitschnitt aktiv bis {datetime.datetime.fromtimestamp(float(cfg.get('logging', 'capture_until'))):%H:%M} Uhr"
              if capture_active(cfg) else "Mitschnitt ist aus.")
    else:
        lines = []
        for f in sorted(glob.glob(cfg.log_file + "*")):
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    lines += [ln.rstrip() for ln in fh if "MITSCHNITT" in ln or "Unbekannter Aufruf" in ln]
            except OSError:
                pass
        lines.sort()
        print("\n".join(lines[-args.lines:]) if lines else "Noch keine Einträge – zuerst:  linprint capture on")



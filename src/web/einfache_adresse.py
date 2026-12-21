# --------------------------------------------------------------------------
# 2.0.9 (Punkt 104): Statusseite unter einem einfachen Namen – http://drucker
#   Port 80 zeigt nur die Statusseite; LLMNR meldet den Namen im Netz an (Windows),
#   avahi zusätzlich als name.local (macOS/iPhone/Android). Sonst DNS-Eintrag im Router/Server.
# --------------------------------------------------------------------------
EASY = {"srv": None, "handler": None, "bind": "::", "avahi": None, "err": ""}


def service_activity(cfg):
    """2.0.9 (Punkt 115): seit wann Dienst und Gerät laufen, letzter Druck, Grund des letzten Dienststarts.
    Nur Zeiten und Zahlen – keine Auftragsnamen."""
    out = {"service_since": datetime.datetime.fromtimestamp(START_TIME).isoformat(timespec="seconds")}
    try:
        with open("/proc/uptime") as f:
            out["device_since"] = datetime.datetime.fromtimestamp(time.time() - float(f.read().split()[0])).isoformat(timespec="seconds")
    except (OSError, ValueError):
        pass
    with JOBS_LOCK:
        last = next((j for j in JOBS if j.get("status") == "ok"), None)
    if last:
        out["last_print"], out["last_printer"] = last.get("time", ""), last.get("printer", "")
    reason = ""
    try:
        lines = log_lines(cfg, 4000)
        idx = max((i for i, ln in enumerate(lines) if "gestartet (ROOTDIR=" in ln), default=-1)
        before = "\n".join(lines[max(0, idx - 40):idx]) if idx > 0 else ""
        if idx > 0:
            if "Version " in before and "installiert" in before:
                m = re.findall(r"Version (\S+) installiert", before)
                reason = f"Update auf {m[-1]}" if m else "Update"
            elif "Konfiguration zurückgesetzt" in before:
                reason = "Zurücksetzen"
            elif "wird neu gestartet" in before:
                reason = "Neustart über die Weboberfläche"
            elif "wird beendet" in before:
                reason = "Neustart (Dienst/Gerät)"
            else:
                reason = "nach Fehler oder Stromausfall (ohne geordnetes Beenden)"
    except Exception:
        pass
    out["start_reason"] = reason
    return out


def easy_name_check(name):
    name = str(name or "").strip().lower()
    if name and not re.fullmatch(r"[a-z][a-z0-9-]{0,14}", name):
        raise PrintError("Name: 1–15 Zeichen, Buchstaben, Zahlen und - (mit Buchstaben beginnen), z. B. drucker")
    return name


def easy_info(cfg):
    name, ip = cfg.get("status", "easy_name", ""), primary_ip() or ""
    on80 = cfg.getbool("status", "easy_port80")
    base = (lambda h: f"http://{h}" if on80 else f"{'https' if cfg.getbool('network', 'https_enabled') else 'http'}://{h}:"
            f"{cfg.get('network', 'web_port_https' if cfg.getbool('network', 'https_enabled') else 'web_port_http')}/status")
    return {"name": name, "port80": on80, "ip": ip, "llmnr": cfg.getbool("status", "easy_llmnr"), "running": bool(EASY["srv"]), "error": EASY["err"],
            "urls": ([base(name), base(name + ".local")] if name else []) + ([base(ip)] if ip else []),
            "dns": f"{name}  A  {ip}" if name and ip else ""}


def easy_set(cfg, name=None, port80=None, llmnr=None):
    if llmnr is not None:
        cfg.set("status", "easy_llmnr", "true" if llmnr in (True, "true", "on", "1", 1) else "false")
    if name is not None:
        cfg.set("status", "easy_name", easy_name_check(name))
    if port80 is not None:
        cfg.set("status", "easy_port80", "true" if port80 in (True, "true", "on", "1", 1) else "false")
    cfg.save()
    easy_apply(cfg)
    return easy_info(cfg)


def port80_user():
    """2.0.9 (Punkt 105): Welches Programm belegt Port 80? (ss, sonst bekannte Webserver-Dienste)"""
    try:
        out = subprocess.run(["ss", "-Hltnp", "sport = :80"], capture_output=True, text=True, timeout=3).stdout
        m = re.search(r'users:\(\("([^"]+)"', out)
        if m:
            return m.group(1)
    except Exception:
        pass
    for svc in ("nginx", "apache2", "httpd", "lighttpd", "caddy", "haproxy"):
        try:
            if subprocess.run(["systemctl", "is-active", "--quiet", svc], timeout=3).returncode == 0:
                return svc
        except Exception:
            pass
    return ""


def port80_error(e):
    """Verständliche Meldung, warum Port 80 nicht geht – mit dem passenden nächsten Schritt."""
    if getattr(e, "errno", None) == errno.EACCES:
        return "Port 80: Berechtigung fehlt – einmalig auf dem Gerät ausführen: sudo linprint repair"
    if getattr(e, "errno", None) == errno.EADDRINUSE:
        who = port80_user()
        web = web_ports_hint()
        if who:
            return (f"Port 80 ist belegt von „{who}“. Entweder dort eine Weiterleitung einrichten "
                    f"(z.B. nginx: proxy_pass {web}) oder die einfache Adresse mit Port verwenden.")
        return f"Port 80 ist von einem anderen Programm belegt – dort weiterleiten auf {web} oder die Adresse mit Port verwenden."
    return f"Port 80 kann nicht geöffnet werden ({e.strerror})"


def web_ports_hint():
    return f"http://127.0.0.1:{EASY.get('webport') or 33600}"


def easy_apply(cfg):
    """Port 80 und die Namensanmeldung (avahi) passend zur Einstellung starten/stoppen – ohne Neustart."""
    want = cfg.getbool("status", "easy_port80") and web_mode(cfg) != "off" and cfg.getbool("general", "status_page")
    if want and not EASY["srv"] and EASY["handler"]:
        try:
            srv = make_server(EASY["bind"], 80, EASY["handler"])
            srv.ssl_ctx, srv.allow_plain = None, True
            EASY["srv"], EASY["err"] = srv, ""
            threading.Thread(target=srv.serve_forever, name="Status:80", daemon=True).start()
            log.info("Statusseite läuft auf Port 80 (http://%s)", cfg.get("status", "easy_name", "") or primary_ip())
        except OSError as e:
            EASY["err"] = port80_error(e)
            log.warning(EASY["err"])
    elif not want and EASY["srv"]:
        srv, EASY["srv"] = EASY["srv"], None
        threading.Thread(target=lambda: (srv.shutdown(), srv.server_close()), daemon=True).start()
    name = cfg.get("status", "easy_name", "")
    if EASY["avahi"] and (not name or EASY["avahi"][0] != name):
        try:
            EASY["avahi"][1].terminate()
        except Exception:
            pass
        EASY["avahi"] = None
    ip = primary_ip()
    if name and ip and not EASY["avahi"] and shutil.which("avahi-publish"):
        try:
            EASY["avahi"] = (name, subprocess.Popen(["avahi-publish", "-a", "-R", f"{name}.local", ip],
                                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        except OSError:
            pass


def llmnr_serve(cfg, stop):
    """Kleiner LLMNR-Antworter (RFC 4795, UDP 5355): beantwortet nur den eingestellten Namen mit der eigenen IPv4."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        s.bind(("", 5355))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton("224.0.0.252") + socket.inet_aton("0.0.0.0"))
        s.settimeout(2)
    except OSError as e:
        log.debug("LLMNR nicht verfügbar: %s", e)
        return
    while not stop.is_set():
        try:
            data, addr = s.recvfrom(512)
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            reply = (llmnr_reply(data, cfg.get("status", "easy_name", ""), primary_ip())
                     if cfg.getbool("status", "easy_llmnr") else None)   # nur mit eigenem Schalter (Sicherheitssoftware)
            if reply:
                s.sendto(reply, addr)
        except Exception as e:   # nie den Dienst stören
            log.debug("LLMNR: %s", e)


def llmnr_reply(data, name, ip):
    """Antwort auf eine LLMNR-Anfrage nach „name“ (Typ A/ANY) oder None."""
    if not name or not ip or len(data) < 12:
        return None
    qid, flags, qd = struct.unpack(">HHH", data[:6])
    if flags & 0x8000 or qd != 1:
        return None
    i, labels = 12, []
    while i < len(data) and data[i]:
        n = data[i]
        labels.append(data[i + 1:i + 1 + n].decode("ascii", "replace"))
        i += 1 + n
    qend = i + 5
    if qend > len(data):
        return None
    qtype, qclass = struct.unpack(">HH", data[i + 1:qend])
    if ".".join(labels).lower() != name.lower() or qtype not in (1, 255) or (qclass & 0x7FFF) != 1:
        return None
    return (struct.pack(">HHHHHH", qid, 0x8000, 1, 1, 0, 0) + data[12:qend]
            + struct.pack(">HHHIH", 0xC00C, 1, 1, 30, 4) + socket.inet_aton(ip))


def firefox_policies(cfg, domains=None):
    """2.0.9 (Punkt 113): Firefox-Richtlinie für Arbeitsplätze – Portal darf LinPrint im lokalen Netz erreichen
    (Local Network Access, ab Firefox 149/151) und das LinPrint-Zertifikat wird vertraut."""
    doms = [d.strip().lower() for d in str(domains if domains is not None else cfg.get("status", "portal_domains", "")).replace(";", ",").split(",") if d.strip()]
    pol = {"Certificates": {"ImportEnterpriseRoots": True, "Install": ["linprint.crt"]}}
    if doms:
        pol["Preferences"] = {"network.lna.skip-domains": {"Value": ",".join(doms), "Status": "default"}}
    return json.dumps({"policies": pol}, indent=2, ensure_ascii=False).encode() + b"\n"


def easy_shortcut(cfg):
    """Desktop-Verknüpfung „Drucker-Status“ (Windows .url) für den Empfang."""
    info = easy_info(cfg)
    url = info["urls"][0] if info["urls"] else "http://" + (info["ip"] or "localhost")
    return f"[InternetShortcut]\r\nURL={url}\r\nIconIndex=0\r\n".encode()


def serve(cfg, debug=False):
    try:
        ensure_layout(cfg)
    except PermissionError as e:
        print(f"Warnung: {e} – bitte mit sudo oder als Benutzer '{SERVICE_USER}' starten.", file=sys.stderr)
    setup_logging(cfg, console=debug, level="DEBUG" if debug else None)
    try:   # eigene CA: neue IP/Hostname (z.B. nach IP-Änderung) sofort ins Serverzertifikat
        ca_renew_if_due(cfg)
    except Exception as e:
        log.warning("Zertifikat prüfen: %s", e)
    try:
        cups_job_report(cfg)
    except Exception as e:
        log.debug("CUPS-Ergebnis: %s", e)
    try:   # 2.0.7: Zebra als Dokumentdrucker → zurücksetzen
        if fix_document_printer(cfg):
            NOTICES.add("Dokumentdrucker zurückgesetzt",
                        "Ein Etikettendrucker war als Dokumentdrucker (PDF) eingetragen. PDF wird nie an Zebra-Drucker geschickt – "
                        "bei Bedarf einen Büro-Drucker (CUPS) wählen.", "top-grid")
    except Exception as e:
        log.debug("Dokumentdrucker prüfen: %s", e)
    if getattr(cfg, "migrated", None):  # Einstellungen von vor 2.0.2 übernommen
        try:
            cfg.save()
            for m in cfg.migrated:
                log.info("Einstellungen übernommen: %s", m)
            if any(m.startswith("queue.enabled") for m in cfg.migrated):
                NOTICES.add("Nachdrucken bei Druckerausfall ist jetzt aus",
                            "Aufträge schlagen sofort fehl, statt später unbemerkt gedruckt zu werden. Ändern unter Funktionen.",
                            "fx-card")
        except OSError as e:
            log.warning("Einstellungen konnten nicht gespeichert werden: %s", e)
    bind = cfg.get("network", "bind", "::")
    plan = []
    http_on, https_on = cfg.getbool("network", "http_enabled"), cfg.getbool("network", "https_enabled")
    auto = cfg.getbool("network", "tls_autodetect")
    ctx = None
    if https_on:
        if not (os.path.exists(cfg.cert_file) and os.path.exists(cfg.key_file)):
            log.warning("Kein HTTPS-Zertifikat vorhanden – erzeuge selbstsigniertes Zertifikat")
            try:
                generate_cert(cfg)
            except Exception as e:
                log.error("Zertifikat konnte nicht erzeugt werden: %s", e)
        try:
            ctx = ssl_context(cfg)
            ci = cert_info(cfg.cert_file)
            if ci and ci["days_left"] < 30:
                log.warning("HTTPS-Zertifikat läuft in %d Tagen ab – erneuern: sudo linprint cert --trust", ci["days_left"])
        except (OSError, ssl.SSLError) as e:
            log.error("HTTPS kann nicht gestartet werden: %s", e)
    # (Name, Handler, Port, TLS-Kontext, unverschlüsselt erlaubt)
    mode = web_mode(cfg)
    web = WebHandler if mode == "on" else type("StatusHandler", (WebHandler,), {"status_only": True})
    if http_on:
        plan += [("API", ApiHandler, cfg.getint("network", "api_port_http"), ctx if auto else None, True)]
        if mode != "off":
            plan += [("Web", web, cfg.getint("network", "web_port_http"), ctx if auto else None, True)]
    if ctx:
        plan += [("API", ApiHandler, cfg.getint("network", "api_port_https"), ctx, http_on and auto)]
        if mode != "off":
            plan += [("Web", web, cfg.getint("network", "web_port_https"), ctx, http_on and auto)]
    if mode != "on":
        log.info("Weboberfläche %s (sudo linprint web on)", "aus – nur Statusseite" if mode == "status" else "aus (Headless)")
    if not plan:
        log.error("Kein Listener aktiv – Abbruch")
        sys.exit(1)
    if cfg.getbool("security", "web_login") and not cfg.get("security", "web_password_hash"):
        log.warning("Kein Admin-Passwort gesetzt – Weboberfläche gesperrt. Setzen mit: sudo linprint passwd")
    cfg.session_secret()

    servers = []
    for name, handler, port, ctx, plain in plan:
        h = type(handler.__name__, (handler,), {"cfg": cfg})
        srv = None
        for attempt in range(10):
            try:
                srv = make_server(bind, port, h)
                break
            except OSError as e:
                if e.errno != 98 or attempt == 9:
                    hint = ""
                    if e.errno == 98:
                        _, ac = service_state()
                        hint = (" – der LinPrint-Dienst läuft bereits (sudo systemctl stop linprint)" if ac == "active"
                                else " – Port wird von einem anderen Programm benutzt (ss -ltnp)")
                    log.error("%s: Port %d kann nicht geöffnet werden: %s%s", name, port, e.strerror, hint)
                    for s in servers:
                        s.server_close()
                    sys.exit(1)
                time.sleep(1)
        srv.ssl_ctx, srv.allow_plain = ctx, plain
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, name=f"{name}:{port}", daemon=True).start()
        RUNNING_PORTS.setdefault(name, []).append(port)
        log.info("%s läuft auf Port %d (%s)", name, port,
                 "HTTP + HTTPS" if ctx and plain else ("HTTPS" if ctx else "HTTP"))

    EASY["handler"] = type("EasyStatus", (WebHandler,), {"status_only": True, "cfg": cfg})   # 2.0.9 (Punkt 104)
    EASY["bind"] = bind
    EASY["webport"] = cfg.get("network", "web_port_http", "33600")
    easy_apply(cfg)
    stop = threading.Event()
    threading.Thread(target=llmnr_serve, args=(cfg, stop), name="llmnr", daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
#@plattform signale.py

    check_host = bind if bind not in ("::", "0.0.0.0", "") else "127.0.0.1"
    check_port = plan[0][2]
    wd_usec = int(os.environ.get("WATCHDOG_USEC", "0") or 0)

    STATS.load(cfg, writable=True)
    threading.Thread(target=QUEUE.run, args=(cfg, stop), name="queue", daemon=True).start()

    def background():
        """Druckerstatus (30 s, mit Zebra-Rollenerkennung 5 s), Statistik speichern (60 s), Zebra-Zähler (30 Min.), Updates (12 Std.)."""
        last = {"status": 0, "flush": 0, "odo": 0, "update": time.time() - 12 * 3600 + 120}
        SERVICE_START[0] = time.time()
        REACH.load(cfg)
        while not stop.wait(5):
            now = time.time()
            try:
                if now - last["status"] >= (5 if status_problem() or roll_watch(cfg) else 30):   # 2.1.1: Klappe sicher bemerken
                    _refresh_status(cfg)
                    last["status"] = now
                    REACH.printers(STATUS_CACHE["printers"])
                if now - last.setdefault("maint", 0) >= 60:   # 2.0.7: geplante Wartung
                    last["maint"] = now
                    if last.get("maint_boot") is None:
                        last["maint_boot"] = 1
                        maint_report_after_boot(cfg)
                    maint_tick(cfg)
                if now - last.setdefault("gw", 0) >= 300:
                    last["gw"] = now
                    threading.Thread(target=reach_gateway, daemon=True).start()
                    ALERTS.check(cfg, STATUS_CACHE["printers"])
                    REPRINT.ids()  # abgelaufene Inhalte aus dem Speicher entfernen
                if now - last["flush"] >= (900 if cfg.getbool("system", "sd_protect") else 60):
                    STATS.flush()
                    REACH.flush()
                    last["flush"] = now
                if now - last["odo"] >= 1800:
                    refresh_odometers(cfg)
                    zebra_names_pending(cfg)
                    last["odo"] = now
                if now - last["update"] >= 12 * 3600 and cfg.getbool("update", "check") and cfg.get("update", "repo"):
                    check_update(cfg)
                    last["update"] = now
                if now - last.setdefault("rmm", 0) >= 60:
                    last["rmm"] = now
                    if any(cfg.getbool("rmm", k) for k in ("ninjaone", "action1", "checkmk")):
                        threading.Thread(target=rmm_write_files, args=(cfg,), daemon=True).start()
                    if cfg.getbool("rmm", "kuma") and cfg.get("rmm", "kuma_push_url"):
                        threading.Thread(target=kuma_push, args=(cfg,), daemon=True).start()
                if now - last.setdefault("ca", now - 86400 + 300) >= 86400:
                    last["ca"] = now
                    try:
                        if ca_renew_if_due(cfg):
                            restart_self_later(3)   # neues Zertifikat laden
                    except Exception as e:
                        log.warning("Zertifikat-Erneuerung: %s", e)
                if now - last.setdefault("disc", now - 6 * 3600 + 180) >= 6 * 3600:   # 3 Min. nach Start, dann alle 6 h
                    last["disc"] = now
                    threading.Thread(target=background_discovery, args=(cfg,), name="discovery-bg", daemon=True).start()
            except Exception as e:
                log.debug("Hintergrundaufgabe fehlgeschlagen: %s", e)
    threading.Thread(target=background, name="background", daemon=True).start()

    def start_notice():
        if not cfg.getbool("alerts", "on_start"):
            return
        try:
            with open("/proc/uptime") as f:
                up = float(f.read().split()[0])
        except (OSError, ValueError):
            up = 9e9
        why = "nach einem Neustart des Geräts (z.B. Stromausfall)" if up < 600 else "der Dienst wurde neu gestartet"
        ALERTS.safe_send(cfg, "Dienst gestartet", f"LinPrint {VERSION} läuft wieder – {why}.")
    t = threading.Timer(45, start_notice)
    t.daemon = True
    t.start()

    def housekeeping():
        fails = 0
        while not stop.wait(min(10, wd_usec / 3e6) if wd_usec else 5):
            try:
                cfg.reload_if_changed()
            except Exception as e:
                log.debug("Reload fehlgeschlagen: %s", e)
            if wd_usec:
                if tcp_reachable(check_host, check_port, 3):
                    fails = 0
                    sd_notify("WATCHDOG=1")
                else:
                    fails += 1
                    log.warning("Selbsttest fehlgeschlagen (%d)", fails)
                    if fails < 3:
                        sd_notify("WATCHDOG=1")
    threading.Thread(target=housekeeping, name="housekeeping", daemon=True).start()

    SERVE_CFG[0] = cfg
    log.info("LinPrint %s gestartet (ROOTDIR=%s)", VERSION, cfg.root)
    sd_notify(f"READY=1\nSTATUS=LinPrint {VERSION} läuft")
    try:
        install_guard(cfg)
    except OSError as e:
        log.debug("Wächter nicht schreibbar: %s", e)
    try:
        update_startup(cfg, ports=[(check_host, check_port)])
    except Exception as e:
        log.warning("Update-Prüfung beim Start: %s", e)
    if debug:
        print("\nDebug-Modus aktiv – beenden mit Strg+C\n")
    stop.wait()
    sd_notify("STOPPING=1")
    STATS.flush()
    REPRINT.clear()
    if len(QUEUE):
        log.warning("%d wartende Druckaufträge gehen beim Beenden verloren", len(QUEUE))
    log.info("LinPrint wird beendet")
    for s in servers:
        s.shutdown()
        s.server_close()



# ==========================================================================
# Diagnose
# ==========================================================================

def debug_notes_path(cfg):
    return os.path.join(cfg.config_dir, "debug-notes.json")


def debug_notes(cfg):
    d = _jread(debug_notes_path(cfg), [])
    return d if isinstance(d, list) else []


def debug_note_action(cfg, action, user, nid="", text=""):
    """Debugging-Modus: Notizen erfassen, bearbeiten, löschen (max. 200, je 2000 Zeichen)."""
    text = str(text or "").strip()[:2000]
    with PCS_LOCK:
        notes = debug_notes(cfg)
        if action == "add":
            if not text:
                raise ValueError("Notiz ist leer")
            last = notes[0] if notes else {}
            if last.get("user") == str(user)[:40] and last.get("text") == text:   # 2.0.4: Doppelklick → kein zweiter Eintrag
                try:
                    if (datetime.datetime.now() - datetime.datetime.fromisoformat(last.get("time", ""))).total_seconds() < 10:
                        return notes
                except ValueError:
                    pass
            notes.insert(0, {"id": uuid.uuid4().hex[:10], "time": datetime.datetime.now().isoformat(timespec="seconds"),
                             "user": str(user)[:40], "text": text})
            del notes[200:]
        elif action == "edit":
            n = next((n for n in notes if n.get("id") == nid), None)
            if not n:
                raise ValueError("Notiz nicht gefunden")
            n.update(text=text, edited=datetime.datetime.now().isoformat(timespec="seconds"))
        elif action == "delete":
            notes = [n for n in notes if n.get("id") != nid]
        elif action == "clear":
            notes = []
        else:
            raise ValueError("Unbekannte Aktion")
        _jwrite(debug_notes_path(cfg), notes)
    return notes


def diagnose_report(cfg):
    """Diagnose als Text (Weboberfläche „Exportieren“, Shell: linprint doctor --export DATEI).
    Enthält Prüfungen, Geräte-/Versionsangaben, Funktionen, Debug-Notizen und das Ende des Systemlogs –
    keine Druckinhalte, keine Passwörter, keine Schlüssel."""
    L = [f"LinPrint-Diagnose · {datetime.datetime.now():%d.%m.%Y %H:%M} · {socket.gethostname()} · LinPrint {VERSION}", ""]
    L.append("== Prüfungen ==")
    for c in doctor(cfg):
        L.append(f"[{c['level']:<5}] {c['check']}: {c['detail']}")
    L += ["", "== Gerät =="]
    try:
        info = device_info(cfg)
        for k in ("version", "channel", "model", "os", "kernel", "python", "storage", "mem_mb", "mem_free_mb", "disk",
                  "hostname", "ips", "iface", "uptime", "hardened", "web_mode"):
            L.append(f"{k}: {info.get(k, '')}")
    except Exception as e:
        L.append(f"(nicht verfügbar: {e})")
    L += ["", "== Funktionen =="]
    for f in features_state(cfg):
        L.append(f"{f['key']:<22} {'Ein' if f['on'] else 'Aus'}")
    notes = debug_notes(cfg)
    if notes:
        L += ["", "== Debug-Notizen =="]
        for n in notes:
            L.append(f"{n.get('time', '')} {n.get('user', '')}: {n.get('text', '')}")
    L += ["", "== Systemlog (letzte 300 Zeilen) =="]
    L += log_lines(cfg, 300) or ["(kein Systemlog)"]
    text = "\n".join(L) + "\n"
    return re.sub(r"(?i)(password|passwort|token|secret|api_key)(\s*[=:]\s*)\S+", r"\1\2***", text)


def doctor(cfg):
    res = []

    def add(level, check, detail=""):
        res.append({"level": level, "check": check, "detail": detail})

    add("ok" if sys.version_info >= (3, 8) else "error", "Python", sys.version.split()[0])
    add("ok" if os.path.exists(cfg.ini_path) else "error", "Konfiguration", cfg.ini_path)
    real = os.path.realpath(cfg.root)
    if any(real == d or real.startswith(d + "/") for d in ("/tmp", "/var/tmp", "/dev/shm", "/run")):
        add("warn", "Installationsordner", f"{cfg.root} ist flüchtig – Einstellungen gehen beim Neustart verloren "
            "(Standard: /opt/linprint)")
    txt, lvl = storage_text(cfg)
    add(lvl, "Datenträger", txt + (" → sudo linprint sdcard on" if lvl == "warn" else ""))
    allow = cfg.get("security", "api_allow")
    add("ok" if allow or cfg.get("security", "api_key") else "warn", "Zugriff Druck-API",
        f"nur {allow}" if allow else ("mit API-Token" if cfg.get("security", "api_key") else
                                      "alle Geräte im Netz → sudo linprint config set security.api_allow 192.168.1.0/24"))
    if Alerts.configured(cfg):
        add("ok", "Benachrichtigungen", ", ".join(x for x in (cfg.get("alerts", "webhook_url") and "Webhook",
                                                              cfg.get("alerts", "email_to") and "E-Mail") if x))
    if is_raspberry_pi():
        try:
            with open("/proc/device-tree/model", encoding="utf-8", errors="ignore") as f:
                add("ok", "Hardware", f.read().strip("\x00 \n"))
        except OSError:
            pass
        try:
            with open("/sys/class/thermal/thermal_zone0/temp") as f:
                t = int(f.read()) / 1000
            add("ok" if t < 75 else "warn", "CPU-Temperatur", f"{t:.0f} °C")
        except (OSError, ValueError):
            pass
    if shutil.which("systemctl"):
        en, ac = service_state()
        en_de = {"enabled": "aktiv", "disabled": "deaktiviert", "not-found": "nicht eingerichtet", "masked": "gesperrt"}.get(en, en)
        ac_de = {"active": "läuft", "inactive": "gestoppt", "failed": "fehlgeschlagen", "activating": "startet",
                 "deactivating": "wird beendet"}.get(ac, ac)
        add("ok" if en == "enabled" else "warn", "Autostart", en_de + ("" if en == "enabled" else " → sudo linprint service install"))
        add("ok" if ac == "active" else "warn", "Dienst", ac_de)
    else:
        add("warn", "systemd", "nicht vorhanden – Autostart manuell einrichten")

    wm = web_mode(cfg)
    add("ok", "Weboberfläche", WEB_MODE_TEXT[wm] + ("" if wm == "on" else " → einschalten: sudo linprint web on"))
    if is_packaged():
        add("ok", "Installation", "Debian-Paket (apt/dpkg)")
    if cfg.getbool("security", "web_login") and wm == "on":
        has = bool(cfg.get("security", "web_user") and cfg.get("security", "web_password_hash"))
        add("ok" if has else "error", "Login Weboberfläche",
            f"Benutzer '{cfg.get('security', 'web_user')}'" if has else "kein Passwort gesetzt → sudo linprint passwd")
    elif wm == "on":
        add("warn", "Login Weboberfläche", "deaktiviert (security.web_login = false)")

    ids = service_ids()
    if ids:
        wrong = []
        root_logs = {cups_log_path(cfg), cups_remove_log_path(cfg)}   # 2.0.9: schreibt systemd als root – kein Fehler
        for d, _, files in os.walk(cfg.root):
            for n in [d] + [os.path.join(d, f) for f in files]:
                if n in root_logs:
                    continue
                try:
                    if os.stat(n).st_uid != ids[0]:
                        wrong.append(os.path.relpath(n, cfg.root))
                except OSError:
                    pass
        add("ok" if not wrong else "error", "Dateirechte",
            "in Ordnung" if not wrong else f"{len(wrong)} Datei(en) falsch (z.B. {wrong[0]}) → sudo linprint fix-permissions")
        try:
            import grp as grpmod
            groups = [g.gr_name for g in grpmod.getgrall() if SERVICE_USER in g.gr_mem]
            add("ok" if "lp" in groups else "warn", "USB-Zugriff (Gruppe lp)",
                "ja" if "lp" in groups else "fehlt → sudo linprint service install")
        except Exception:
            pass
    else:
        add("warn", "Dienst-Benutzer", "'linprint' existiert noch nicht (sudo linprint service install)")

    for name, key, sect in (("API HTTP", "api_port_http", "http_enabled"), ("Web HTTP", "web_port_http", "http_enabled"),
                            ("API HTTPS", "api_port_https", "https_enabled"), ("Web HTTPS", "web_port_https", "https_enabled")):
        if cfg.getbool("network", sect) and not (name.startswith("Web") and wm == "off"):
            port = cfg.getint("network", key)
            up = tcp_reachable("127.0.0.1", port, 1)
            add("ok" if up else "warn", f"Port {port} ({name})", "erreichbar" if up else "nicht erreichbar")
    if cfg.getbool("network", "https_enabled"):
        ci = cert_info(cfg.cert_file) if os.path.exists(cfg.cert_file) else None
        if not ci:
            add("warn", "HTTPS-Zertifikat", "fehlt – wird beim Start erzeugt")
        else:
            add("ok" if ci["days_left"] > 30 else "warn", "HTTPS-Zertifikat",
                f"gültig bis {ci['expires']:%d.%m.%Y} ({ci['days_left']} Tage)")
            missing = [ip for ip in local_ips() if ip not in ci["san"]]
            if missing:
                add("warn", "Zertifikat-Adressen", f"IP {', '.join(missing)} fehlt → sudo linprint cert --trust")
    ntp = ntp_synced()
    drift = CLOCK.get("drift")
    if drift is not None and abs(drift) > 300:
        add("warn", "Uhrzeit", f"weicht um {abs(drift) // 60} Min. ab ({CLOCK['source']}) → Internet/NTP prüfen")
    elif ntp is False:
        add("warn", "Uhrzeit", "nicht mit einem Zeitserver abgeglichen (NTP) → sudo timedatectl set-ntp true")
    else:
        add("ok", "Uhrzeit", datetime.datetime.now().strftime("%d.%m.%Y %H:%M") + (" · NTP abgeglichen" if ntp else ""))
    if not cfg.getbool("cups", "enabled"):
        add("ok", "CUPS", "aus – nur Etikettendrucker" + (" (installiert, ungenutzt)" if cups_available() else ""))
    elif not cups_available():
        add("error", "CUPS", "eingeschaltet, aber nicht installiert → sudo linprint cups on")
    else:
        try:
            running = "is running" in _run(["lpstat", "-r"]).stdout.decode()
        except Exception:
            running = False
        add("ok" if running else "error", "CUPS", "läuft" if running else "läuft nicht → sudo systemctl enable --now cups")
        if running:
            for p in cups_printers():
                if p["status"] == "Disabled":
                    add("warn", f"Büro-Drucker {p['name']}", "angehalten → sudo cupsenable " + p["name"])
            keep = cups_keeps_files()   # 2.1.0: Dokumente (Befunde) nicht 1 Tag im CUPS-Spool liegen lassen
            if keep is not None:
                add("warn" if keep else "ok", "CUPS bewahrt Dokumente auf",
                    "ja, bis 1 Tag → sudo linprint repair" if keep else "nein (PreserveJobFiles No)")
            grp = cups_admin_group()
            if grp and service_ids():
                try:
                    import grp as _g
                    members = _g.getgrnam(grp).gr_mem
                    add("ok" if SERVICE_USER in members else "warn", "CUPS-Rechte",
                        f"{SERVICE_USER} in Gruppe {grp}" if SERVICE_USER in members else f"fehlt → sudo usermod -aG {grp} {SERVICE_USER}")
                except KeyError:
                    pass
    for prog, pkg, what in (("pdftoppm", "poppler-utils", "PDF → ZPL"), ("rsvg-convert", "librsvg2-bin", "SVG"),
                            ("avahi-browse", "avahi-utils", "Bonjour-Suche"), ("openssl", "openssl", "Zertifikate")):
        opt = pkg in ("librsvg2-bin", "avahi-utils")   # 2.0.5: bei Bedarf, bei Neuinstallation nicht dabei
        if what == "SVG" and svg_available():         # 2.1.0: Renderer austauschbar
            add("ok", what, {"rsvg": "rsvg-convert", "resvg": "resvg", "cairosvg": "CairoSVG (Notlösung)"}[svg_renderer()])
            continue
        add("ok" if shutil.which(prog) else ("info" if opt else "warn"), what,
            prog if shutil.which(prog) else (f"nicht installiert (bei Bedarf: sudo apt install {pkg})" if opt else f"fehlt (Paket {pkg})"))
    for p in raw_printers(cfg, check=True, zebra=True):
        add({"Available": "ok", "Warning": "warn"}.get(p["status"], "error"), f"Drucker {p['name']}",
            f"{p['device'] if p['conn'] == 'usb' else p['ip'] + ':' + p['port']} – {p['status_text']}")
    for name in label_unset(cfg):
        add("warn", f"Etikettenformat {name}", f"nicht festgelegt → sudo linprint printer label {name} --fit fixed --fix 55,31,3,3")
    for k in ("document", "label"):
        v = cfg.get("printers", k)
        add("ok" if v else ("warn" if k == "label" else "ok"), {"label": "Standard Etikett", "document": "Standard Dokument"}[k], v or "nicht gesetzt")
    if cfg.getbool("features", "pc_capture"):
        if PC_ERR and time.time() - PC_ERR.get("when", 0) < 86400:
            add("warn", "PC-Erfassung", f"Fehler: {PC_ERR.get('error')} → sudo linprint fix-permissions")
        elif os.path.exists(cfg.config_dir) and not os.access(cfg.config_dir, os.W_OK):
            add("warn", "PC-Erfassung", f"{cfg.config_dir} nicht beschreibbar → sudo linprint fix-permissions")
        else:
            add("ok", "PC-Erfassung", f"{len(load_pcs(cfg))} PC(s) erfasst")
    return res



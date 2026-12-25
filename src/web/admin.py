ADMIN_AUDIT = {  # Pfad der Weboberfläche → Aktion im Audit-Log
    "/ui/api/account": "USER_UPDATED", "/ui/api/users/add": "USER_CREATED", "/ui/api/users/save": "USER_UPDATED",
    "/ui/api/users/password": "USER_UPDATED", "/ui/api/users/2fa_reset": "USER_UPDATED", "/ui/api/users/lock": "USER_UPDATED",
    "/ui/api/users/delete": "USER_DELETED", "/ui/api/factory_reset": "CONFIG_RESET",
    "/ui/api/printers/add": "PRINTER_CREATED", "/ui/api/cups/add": "PRINTER_CREATED", "/ui/api/ports": "SETTINGS_CHANGED",
    "/ui/api/printers/address": "PRINTER_UPDATED", "/ui/api/mail/test": "SETTINGS_CHANGED", "/ui/api/ticket/settings": "SETTINGS_CHANGED", "/ui/api/printers/label": "PRINTER_UPDATED",
    "/ui/api/printers/delete": "PRINTER_DELETED", "/ui/api/cups/delete": "PRINTER_DELETED", "/ui/api/printers/rename": "PRINTER_UPDATED",
    "/ui/api/debug/settings": "SETTINGS_CHANGED",
    "/ui/api/defaults": "PRINTER_UPDATED", "/ui/api/zebra/settings": "PRINTER_UPDATED",
    "/ui/api/zebra/action": "PRINTER_UPDATED", "/ui/api/zebra/send": "PRINTER_UPDATED",
    "/ui/api/odometer": "PRINTER_UPDATED", "/ui/api/stats/reset": "SETTINGS_CHANGED",
    "/ui/api/stations/save": "STATION_SAVED", "/ui/api/stations/delete": "STATION_DELETED",
    "/ui/api/stations/fallback": "SETTINGS_CHANGED", "/ui/api/security": "SETTINGS_CHANGED",
    "/ui/api/alerts": "SETTINGS_CHANGED", "/ui/api/relay": "SETTINGS_CHANGED", "/ui/api/capture": "SETTINGS_CHANGED",
    "/ui/api/queue": "QUEUE_ACTION", "/ui/api/backup": "BACKUP_CREATED",
    "/ui/api/restore": "BACKUP_RESTORED", "/ui/api/update": "UPDATE_STARTED",
    "/ui/api/branding": "SETTINGS_CHANGED", "/ui/api/praxis": "SETTINGS_CHANGED",
    "/ui/api/features": "SETTINGS_CHANGED", "/ui/api/statuspage": "SETTINGS_CHANGED",
    "/ui/api/cups/install": "SETTINGS_CHANGED", "/ui/api/cups/remove": "CUPS_REMOVED", "/ui/api/reset": "CONFIG_RESET", "/ui/api/security/harden": "SETTINGS_CHANGED",
    "/ui/api/security/dhcp_ack": "SETTINGS_CHANGED", "/ui/api/update/channel": "SETTINGS_CHANGED", "/ui/api/cert/ca": "SETTINGS_CHANGED", "/ui/api/rmm": "SETTINGS_CHANGED",
}


class WebHandler(BaseHandler):

    def cors_headers(self):
        pass

    # --- Sprache --------------------------------------------------------
    def ui_lang(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "linprint_lang" and v in UI_LANGS:
                return v
        lang = self.cfg.get("general", "UI_LANGUAGE", "de").lower()
        return lang if lang in UI_LANGS else "de"

    # --- Login ------------------------------------------------------------
    def login_enabled(self):
        return self.cfg.getbool("security", "web_login")

    def note_web_pc(self):
        """Testdruck/Nochmals drucken aus der Weboberfläche: auch dieser PC erscheint unter „PCs“."""
        note_pc(self.cfg, self.client_ip, self.headers.get("User-Agent", ""))

    def session_token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "linprint_session":
                return v
        return ""

    def current_user(self, touch=None):
        """touch: zählt dieser Aufruf als Bedienung? Standard: POST, Seitenaufruf oder Header X-LP-Active."""
        if not self.login_enabled():
            return "-"
        v = self.session_token()
        if not v:
            return None
        if touch is None:
            touch = self.command == "POST" or self.headers.get("X-LP-Active") == "1" or not self.path.startswith("/ui/api/")
        return check_session(self.cfg, v, touch)

    def cookie(self, value, max_age):
        return (f"linprint_session={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
                + ("; Secure" if self.tls else ""))

    def same_origin(self):
        origin = self.headers.get("Origin")
        return not origin or urlparse(origin).netloc == self.headers.get("Host", "")

    def login_page(self, error="", code=200, lang=None, set_lang=False, idle=False, tfa_token=None):
        lang = lang or self.ui_lang()
        t = lambda x: html.escape(tr(self.cfg, lang, x))
        if tfa_token:   # 2.0.8: zweiter Schritt – Code aus der Authenticator-App
            days = tfa_trust_days(self.cfg)
            fields = (f'<input type="hidden" name="tfa" value="{html.escape(tfa_token)}">'
                      f'<p class="note">{t("Code aus der Authenticator-App eingeben (6 Ziffern) – oder einen Notfallcode.")}</p>'
                      f'<label for="c">{t("Bestätigungscode")}</label><input id="c" name="code" inputmode="numeric" '
                      f'autocomplete="one-time-code" autofocus required maxlength="11" style="font-size:22px;letter-spacing:.2em;text-align:center">'
                      + (f'<label class="trust" style="display:flex;gap:8px;align-items:center;font-size:13px;margin:-4px 0 14px">'
                         f'<input type="checkbox" name="trust" value="1" style="width:auto;margin:0"> '
                         f'{t("Diesem Gerät {0} Tage vertrauen").replace("{0}", str(days))}</label>' if days else "")
                      + f'<button class="pri">{t("Bestätigen")}</button>'
                      f'<p style="text-align:center;margin:10px 0 0"><a href="/login">{t("Abbrechen")}</a></p>')
        else:
            fields = ('<label for="u">{{t_user}}</label><input id="u" name="user" autocomplete="username" autofocus required {{disabled}}>'
                      '<label for="p">{{t_pw}}</label><input id="p" name="password" type="password" autocomplete="current-password" required {{disabled}}>'
                      '<button class="pri" {{disabled}}>{{t_login}}</button>')
        configured = bool(self.cfg.get("security", "web_user") and self.cfg.get("security", "web_password_hash"))
        notice = "" if configured else (
            f'<p class="note">{t("Es ist noch kein Admin-Konto eingerichtet.")}<br>{t("Auf dem Gerät ausführen:")}'
            '<br><code>sudo linprint passwd</code></p>')
        if not self.tls and self.cfg.getbool("network", "https_enabled"):
            notice += f'<p class="note warn">{t("Unverschlüsselte Verbindung – bitte HTTPS verwenden.")}</p>'
        if idle:
            notice += f'<p class="note">{t("Sie wurden nach längerer Inaktivität automatisch abgemeldet.")}</p>'
        langs = " · ".join(f'<a href="/login?lang={k}"{" class=on" if k == lang else ""}>{k.upper()}</a>' for k in UI_LANGS)
        page = (LOGIN_HTML.replace("{{fields}}", fields).replace("{{copyright}}", html.escape(copyright_line()))
                .replace("{{error}}", f'<p class="err">{t(error)}</p>' if error else "")
                .replace("{{notice}}", notice).replace("{{version}}", VERSION).replace("{{langs}}", langs)
                .replace("{{lang}}", lang).replace("{{t_title}}", t("LinPrint – Anmelden"))
                .replace("{{t_sub}}", t("{0} · Druckerverwaltung").replace("{0}", html.escape(socket.gethostname())))
                .replace("{{t_user}}", t("Benutzername")).replace("{{t_pw}}", t("Passwort")).replace("{{t_login}}", t("Anmelden"))
                .replace("{{disabled}}", "" if configured else "disabled").replace("{{brand}}", brand_html(self.cfg))
                .replace("{{theme}}", ui_theme(self.cfg)).replace("{{support}}", support_html(self.cfg, t)))
        extra = {"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"}
        if set_lang:
            extra["Set-Cookie"] = (f"linprint_lang={lang}; Path=/; Max-Age=31536000; SameSite=Strict"
                                   + ("; Secure" if self.tls else ""))
        self.send_body(code, page.encode("utf-8"), "text/html; charset=utf-8", extra)

    def maybe_redirect_https(self):
        if (self.tls or not self.cfg.getbool("network", "https_enabled")
                or not self.cfg.getbool("security", "web_redirect_https")
                or self.cfg.getint("network", "web_port_https") not in RUNNING_PORTS.get("Web", ())):   # 2.1.5: nie auf einen geschlossenen Port leiten
            return False
        host = self.headers.get("Host") or "localhost"
        if host.startswith("["):
            host = host.split("]")[0] + "]"
        elif ":" in host:
            host = host.rsplit(":", 1)[0]
        self.redirect(f"https://{host}:{self.cfg.get('network', 'web_port_https')}{self.path}")
        return True

    PUBLIC = ("/favicon.svg", "/favicon.ico", "/logo", "/status", "/status/", "/status/api", "/handbuch")
    status_only = False  # Headless mit Statusseite (sudo linprint web off --keep-status)

    def do_GET(self):
        path, q = self.route()
        if path in self.PUBLIC:  # ohne Login, auch über HTTP (Tablet am Empfang)
            return self.public_get(path)
        if path in ("/zertifikat", "/certificate"):   # Seite zum Verteilen (ohne Login, nur öffentliche Daten)
            d = cert_distribution(self.cfg)
            page = (CERT_PAGE.replace("{{host}}", html.escape(socket.gethostname())).replace("{{name}}", d["name"])
                    .replace("{{fp}}", d["fingerprint"] or "–")
                    .replace("{{name_pem}}", d["name_pem"])
                    .replace("{{mac}}", html.escape(d["mac"])).replace("{{linux_deb}}", html.escape(d["linux_deb"]))
                    .replace("{{linux_rpm}}", html.escape(d["linux_rpm"])).replace("{{linux_suse}}", html.escape(d["linux_suse"]))
                    .replace("{{nss}}", html.escape(d["nss"])).replace("{{verify}}", html.escape(d["verify"]))
                    .replace("{{what}}", "Stammzertifikat (gilt nur für dieses Gerät)" if d["mode"] == "ca" else "Zertifikat")
                    .replace("{{note}}", "Das Stammzertifikat ist auf die Adressen dieses Geräts beschränkt (Name Constraints) – "
                                         "es kann keine anderen Webseiten beglaubigen." if d["mode"] == "ca" else ""))
            return self.send_body(200, page.encode(), "text/html; charset=utf-8", {"X-Content-Type-Options": "nosniff"})
        if path.startswith("/zertifikat/") and path.endswith(".crt"):   # PEM für macOS/Linux
            fp, der = cert_fingerprint(trust_anchor(self.cfg))
            if not der:
                return self.send_body(404, b"Kein Zertifikat vorhanden", "text/plain; charset=utf-8")
            pem_txt = ("-----BEGIN CERTIFICATE-----\n" + "\n".join(textwrap.wrap(base64.b64encode(der).decode(), 64))
                       + "\n-----END CERTIFICATE-----\n").encode()
            return self.send_body(200, pem_txt, "application/x-pem-file",
                                  {"Content-Disposition": f'attachment; filename="{cert_distribution(self.cfg)["name_pem"]}"'})
        if path.startswith("/zertifikat/") and path.endswith(".cer"):
            fp, der = cert_fingerprint(trust_anchor(self.cfg))
            if not der:
                return self.send_body(404, b"Kein Zertifikat vorhanden", "text/plain; charset=utf-8")
            return self.send_body(200, der, "application/pkix-cert",
                                  {"Content-Disposition": f'attachment; filename="{cert_distribution(self.cfg)["name"]}"'})
        if path in ("/linprint.crt", "/cert"):  # öffentliches Zertifikat (ohne Schlüssel) zum Importieren
            try:
                with open(trust_anchor(self.cfg), "rb") as f:
                    pem = f.read()
            except OSError:
                return self.send_body(404, b"Kein Zertifikat vorhanden", "text/plain; charset=utf-8")
            return self.send_body(200, pem, "application/x-x509-ca-cert",
                                  {"Content-Disposition": f'attachment; filename="linprint-{socket.gethostname()}.crt"'})
        if self.status_only:  # nur Statusseite: keine Anmeldung, keine Verwaltung über das Netz
            return self.redirect("/status") if path == "/" else self.send_body(
                404, b"Weboberflaeche ausgeschaltet (Headless) - nur /status ist erreichbar", "text/plain; charset=utf-8")
        if self.maybe_redirect_https():
            return
        if path == "/login":
            if q.get("lang") in UI_LANGS:
                return self.login_page(lang=q["lang"], set_lang=True)
            if not self.current_user() or not self.login_enabled():
                if q.get("idle") == "1":
                    self.audit_auth("LOGOUT", "–", {"reason": "automatisch nach Inaktivität"})
                return self.login_page(idle=q.get("idle") == "1")
            return self.redirect("/")
        if path == "/logout":
            self.audit_auth("LOGOUT", self.current_user() or "–", {"reason": "Abmelden"})
            return self.redirect("/login", self.cookie("", 0))
        user = self.current_user()
        if (not user and path == "/" and self.cfg.getbool("general", "status_page")
                and "linprint_session=" not in self.headers.get("Cookie", "")):
            return self.public_get("/status")  # Startseite ohne Login: Statusseite mit Knopf „Anmelden“
        if not user:
            if path.startswith("/ui/api/"):
                return self.send_json({"ok": False, "error": "login required"}, 401)
            stale = "linprint_session=" in self.headers.get("Cookie", "")
            return self.redirect("/login", self.cookie("", 0) if stale else None)
        if user_role(self.cfg, user) != "admin" and not user_may(self.cfg, "GET", path):   # 2.1.6: alles andere nur für Administratoren
            return self.send_json({"ok": False, "error": "Dafür braucht es Administratorrechte", "forbidden": True}, 403)
        if path == "/":
            return self.send_body(200, WEB_UI.replace("{{brand}}", brand_html(self.cfg)).replace("{{theme}}", ui_theme(self.cfg)).encode("utf-8"), "text/html; charset=utf-8",
                                  {"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"})
        if path == "/ui/api/state":
            st = self.state(user)
            return self.send_json(st if st["role"] == "admin" else user_state(st))
        if path == "/ui/api/info":
            return self.send_json(device_info(self.cfg))
        if path == "/ui/api/console/poll":
            return self.send_json(CONSOLE.poll(self.session_token(), q.get("job", ""), int(q.get("pos") or 0)))
        if path == "/ui/api/console/banner":
            if not web_console_on(self.cfg):
                return self.send_json({"ok": False, "error": "Web-Konsole ist ausgeschaltet"}, 403)
            return self.send_json({"wide": header_lines(cols=100, force=True), "narrow": header_lines(cols=60, force=True),
                                   "summary": status_lines_safe(self.cfg)})
        if path == "/ui/api/ping":
            return self.send_json({"ok": True, "idle_left": session_idle_left(self.cfg, self.session_token()),
                                   "idle_minutes": idle_limit(self.cfg) // 60})
        if path == "/ui/api/discover":
            return self.send_json(DISCOVERY.snapshot(self.cfg))
        if path == "/ui/api/drivers":
            return self.send_json({"drivers": cups_drivers(q.get("q", ""))})
        if path == "/ui/api/doctor":
            return self.send_json({"checks": doctor(self.cfg)})
        if path == "/ui/api/stats":
            names = [p["name"] for p in all_printers(self.cfg, check=False)]
            warn_km = int(self.cfg.get("stats", "head_warn_km", "0") or 0)
            try:
                days = int(q.get("days") or 30)
            except ValueError:
                days = 30
            return self.send_json({**STATS.summary(names), "odometer": ODOMETER, "head_warn_km": warn_km,
                                   "compare": STATS.compare_yesterday(), "total": STATS.all_time_total(),
                                   "clients": STATS.clients_summary(q.get("printer") or None, None if days <= 0 else days, self.cfg),
                                   "activity": STATS.hours_summary(30), "tls": tls_clients(self.cfg),
                                   "origins": recent_origins()})
        if path == "/ui/api/audit":
            cat = {"print": "PRINT", "admin": "ADMIN", "auth": "AUTH"}.get(q.get("category", "").lower())
            return self.send_json({"entries": read_audit(self.cfg, cat, 100)})
        if path == "/ui/api/usb":
            return self.send_json({"devices": usb_lp_devices()})
        if path == "/ui/api/update/releases":
            try:
                rels = releases_for_channel(self.cfg, releases_cached(self.cfg, 0 if q.get("refresh") else 600))
            except PrintError as e:
                return self.send_json({"ok": False, "error": str(e)}, 502)
            return self.send_json({"current": VERSION, "channel": update_channel(self.cfg), "releases": [
                {k: r[k] for k in ("tag", "date", "prerelease", "notes")} for r in rels]})
        if path == "/ui/api/update/progress":
            return self.send_json({**UPDATE_PROG, "current": VERSION})
        if path == "/ui/api/netz":
            return self.send_json(net_overview(self.cfg))
        if path == "/ui/api/security/check":
            ci = cert_info(self.cfg.cert_file) if os.path.exists(self.cfg.cert_file) else None
            lvl, text, _ = rmm_status(self.cfg)
            return self.send_json({"checks": security_checks(self.cfg), "hardened": is_hardened(self.cfg),
                                   "plan": [x[3] for x in hardened_plan(self.cfg)], "cert": {
                                       "mode": cert_mode(self.cfg), "expires": f"{ci['expires']:%d.%m.%Y}" if ci else "",
                                       **cert_distribution(self.cfg)}, "lna": lna_check(self.cfg),
                                   "rmm": {"level": lvl, "text": text, **{k: self.cfg.get("rmm", k) for k in DEFAULTS["rmm"]},
                                           "agents": {k: rmm_agent_present(k) for k in RMM_AGENTS},
                                           "health": f"http://{primary_ip()}:{self.cfg.get('network', 'api_port_http')}/health"
                                           if self.cfg.getbool("network", "http_enabled") else
                                           f"https://{primary_ip()}:{self.cfg.get('network', 'api_port_https')}/health"}})
        if path == "/ui/api/users":
            return self.send_json({"on": users_on(self.cfg), "users": users_list(self.cfg, user), "roles": ROLES})
        if path == "/ui/api/pcs":
            return self.send_json({"pcs": pcs_list(self.cfg), "capture": self.cfg.getbool("features", "pc_capture"),
                                   "stations": [s["name"] for s in load_stations(self.cfg)]})
        if path == "/ui/api/cups/remove":
            return self.send_json(cups_remove_state(self.cfg))
        if path == "/ui/api/maintenance":
            return self.send_json(maint_info(self.cfg))
        if path == "/ui/api/2fa":
            return self.send_json(tfa_status(self.cfg, user))
        if path == "/ui/api/maintenance/check":
            return self.send_json(maint_check_updates(self.cfg))
        if path == "/ui/api/cups/install":
            return self.send_json({**cups_install_state(self.cfg), "enabled": self.cfg.getbool("cups", "enabled")})
        if path == "/ui/api/update":
            if q.get("check"):
                check_update(self.cfg)
            return self.send_json({**UPDATE, "current": VERSION, "repo": self.cfg.get("update", "repo"),
                                   "history": update_history(self.cfg)[-30:][::-1], "backups": list_update_backups(self.cfg),
                                   "risk": queue_risk(self.cfg), **installed_notes(self.cfg, q.get("check")),
                                   **update_platform_info(self.cfg)})
        if path == "/ui/api/zebra":
            try:
                return self.send_json(zebra_details(get_raw(self.cfg, q.get("name", ""))))
            except (PrintError, ValueError, OSError) as e:
                return self.send_json({"reachable": False, "error": str(e)})
        if path == "/ui/api/audit/export":
            cat = {"print": "PRINT", "admin": "ADMIN", "auth": "AUTH"}.get(q.get("category", "").lower())
            buf = io.StringIO()
            w = csv.writer(buf, delimiter=";")
            w.writerow(["Zeit", "Benutzer", "Bereich", "Aktion", "Details", "Status"])
            for e in read_audit(self.cfg, cat, 5000):
                w.writerow([e.get("created_at"), e.get("username"), e.get("category"), e.get("action"),
                            json.dumps(e.get("details"), ensure_ascii=False) if not isinstance(e.get("details"), str) else e.get("details"),
                            e.get("status")])
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "audit", "category": cat or "alle"})
            name = f"linprint-audit-{socket.gethostname()}-{datetime.date.today().isoformat()}.csv"
            return self.send_body(200, ("\ufeff" + buf.getvalue()).encode("utf-8"), "text/csv; charset=utf-8",
                                  {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/debug/notes":
            return self.send_json({"notes": debug_notes(self.cfg), "on": self.cfg.getbool("features", "debug_mode")})
        if path == "/ui/api/doctor/export":   # Punkt 4: Diagnose als Datei für den Support (keine Druckinhalte, keine Passwörter)
            data = diagnose_report(self.cfg).encode("utf-8")
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "diagnose"})
            name = f"linprint-diagnose-{socket.gethostname()}-{datetime.datetime.now():%Y%m%d-%H%M}.txt"
            return self.send_body(200, data, "text/plain; charset=utf-8", {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/firefox/policies":   # 2.0.9 (Punkt 113)
            return self.send_body(200, firefox_policies(self.cfg), "application/json",
                                  {"Content-Disposition": 'attachment; filename="policies.json"'})
        if path == "/ui/api/statuspage/shortcut":   # 2.0.9 (Punkt 104): Desktop-Verknüpfung für den Empfang
            return self.send_body(200, easy_shortcut(self.cfg), "application/internet-shortcut",
                                  {"Content-Disposition": 'attachment; filename="Drucker-Status.url"'})
        if path == "/ui/api/export":
            what = q.get("what", "")
            try:
                name, text = export_csv(self.cfg, what, q.get("from", ""), q.get("to", ""))
            except PrintError as e:
                return self.send_json({"error": str(e)}, 400)
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": what})
            return self.send_body(200, text.encode("utf-8"), "text/csv; charset=utf-8", {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/debug/part":
            if not self.cfg.getbool("features", "debug_mode"):
                return self.send_json({"error": "Nur im Debugging-Modus möglich"}, 403)
            which = q.get("which", "")
            if which == "notes":
                text = debug_report(self.cfg, ["notes"])
            elif which in ("capture", "browser"):
                tag = "MITSCHNITT" if which == "capture" else "[Browser]"
                text = "\n".join(ln for ln in log_lines(self.cfg) if tag in ln) or ("Kein Mitschnitt im Systemlog." if which == "capture"
                                                                                     else "Keine Browser-Fehler mitgeschrieben.")
            else:
                return self.send_json({"error": "notes, capture oder browser"}, 400)
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": which})
            name = f"linprint-{which}-{datetime.date.today().isoformat()}.txt"
            return self.send_body(200, (text + "\n").encode("utf-8"), "text/plain; charset=utf-8", {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/overview":
            return self.send_json(overview_info(self.cfg))
        if path == "/ui/api/capture/list":   # letzte Aufrufe für die Mitschnitt-Ansicht (Aufbau/Felder, nie Inhalte)
            items = []
            for ln in log_lines(self.cfg)[-3000:]:
                if "MITSCHNITT" in ln:
                    m = re.match(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\S*\s+\S+\s+\S+\s+MITSCHNITT (.*)$", ln)
                    if m:
                        rest = m.group(2)
                        mm = re.match(r"^(\S+) (\S+) \[(\S+) (?:über )?Port (\d+), von ([^\]]+)\](.*?)(?: → Antwort (\d+)(?:: (.*))?)?$", rest)
                        it = {"t": m.group(1), "text": rest[:1500]}
                        if mm:
                            it.update(method=mm.group(1), path=mm.group(2)[:80], proto=mm.group(3), port=mm.group(4), ip=mm.group(5),
                                      status=mm.group(7) or "", result=(mm.group(8) or "")[:200])
                        items.append(it)
            return self.send_json({"items": items[-100:][::-1], "until": float(self.cfg.get("logging", "capture_until", "0") or 0)})
        if path == "/ui/api/debug/zip":
            if not self.cfg.getbool("features", "debug_mode"):
                return self.send_json({"error": "Nur im Debugging-Modus möglich"}, 403)
            name, data = debug_zip(self.cfg, q.get("anon") == "1")
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "debugging-zip", "anon": q.get("anon") == "1"})
            return self.send_body(200, data, "application/zip", {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/logs/export":
            data = ("\n".join(log_lines(self.cfg)) + "\n").encode("utf-8")
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "systemlog"})
            name = f"linprint-systemlog-{socket.gethostname()}-{datetime.date.today().isoformat()}.log"
            return self.send_body(200, data, "text/plain; charset=utf-8", {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/logs":
            return self.send_body(200, ("\n".join(log_lines(self.cfg, 300)) + "\n").encode("utf-8"), "text/plain; charset=utf-8")
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        if not self.same_origin():
            return self.send_json({"ok": False, "error": "forbidden"}, 403)
        path, _ = self.route()
        if path == "/status/api/action":
            return self.status_action()
        if self.status_only:
            return self.send_json({"ok": False, "error": "web interface disabled"}, 404)
        if path == "/login":
            return self.handle_login()
        if path == "/logout":
            self.audit_auth("LOGOUT", self.current_user() or "–", {"reason": "Abmelden"})
            return self.redirect("/login", self.cookie("", 0))
        user = self.current_user()
        if not user:
            return self.send_json({"ok": False, "error": "login required"}, 401)
        if "application/json" not in self.headers.get("Content-Type", ""):
            return self.send_json({"ok": False, "error": "forbidden"}, 403)
        try:
            data = json.loads(self.read_body().decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return self.send_json({"ok": False, "error": "invalid json"}, 400)
        if not isinstance(data, dict):
            return self.send_json({"ok": False, "error": "invalid json"}, 400)
        if user_role(self.cfg, user) != "admin" and not user_may(self.cfg, "POST", path, data):   # 2.1.6
            log.warning("Abgelehnt: %s darf %s nicht (Rolle Benutzer)", user, path)
            log_audit(self.cfg, user, "ADMIN", "FORBIDDEN", {"path": path, "ip": self.client_ip}, "ERROR")
            return self.send_json({"ok": False, "error": "Dafür braucht es Administratorrechte", "forbidden": True}, 403)
        if (user_get(self.cfg, user) or {}).get("must_change") and path not in ("/ui/api/account", "/ui/api/debug/browser"):
            return self.send_json({"ok": False, "error": "Bitte zuerst ein eigenes Passwort setzen", "must_change": True}, 403)
        if (user != "-" and tfa_required(self.cfg) and not tfa_enabled(self.cfg, user)
                and not path.startswith("/ui/api/2fa") and path not in ("/ui/api/debug/browser", "/ui/api/lang", "/ui/api/theme", "/ui/api/account")):
            # 2.0.8: 2FA ist Pflicht – erst einrichten, dann bedienen
            return self.send_json({"ok": False, "error": "Zwei-Faktor-Anmeldung ist Pflicht – bitte zuerst einrichten", "tfa_setup": True}, 403)
        action = ADMIN_AUDIT.get(path)
        if path == "/ui/api/odometer" and not data.get("reset"):
            action = None
        try:
            r = self.handle_api(path, data, user)
            if action:
                log_audit(self.cfg, user, "ADMIN", action, {"path": path, **data})
            return r
        except (ValueError, OSError, PrintError, subprocess.SubprocessError, KeyError) as e:
            if action:
                log_audit(self.cfg, user, "ADMIN", action, {"path": path, **data, "error": str(e)}, "ERROR")
            self.send_json({"ok": False, "error": str(e)}, 400)

    def audit_auth(self, action, user, details=None, status="SUCCESS"):
        """Anmeldungen im Log (Punkt 16): Benutzer, Zeit, IP und Browser – nie ein Passwort."""
        try:
            log_audit(self.cfg, user, "AUTH", action, {"ip": self.client_ip, "browser": ua_info(self.headers.get("User-Agent", "")),
                                                      **(details or {})}, status)
        except Exception as e:
            log.debug("Audit Anmeldung: %s", e)

    def handle_login(self):
        if self.maybe_redirect_https():
            return
        wait = GUARD.blocked(self.client_ip)
        if wait:
            return self.login_page(f"Zu viele Fehlversuche – bitte {wait} Sekunden warten.", 429)  # wird übersetzt
        fields = {k: v[-1] for k, v in parse_qs(self.read_body().decode("utf-8", "replace")).items()}
        if fields.get("tfa"):
            return self.handle_login_code(fields)
        user, pw = fields.get("user", "").strip(), fields.get("password", "")
        if user_login(self.cfg, user, pw):
            GUARD.success(self.client_ip)
            if tfa_enabled(self.cfg, user) and not tfa_trusted(self.cfg, user, self.cookie_value("linprint_trust")):
                tok = secrets.token_urlsafe(24)
                now = time.time()
                for k in [k for k, v in TFA_PENDING.items() if v[1] < now]:
                    TFA_PENDING.pop(k, None)
                TFA_PENDING[tok] = (user, now + 300, self.client_ip)
                return self.login_page("", 200, tfa_token=tok)
            return self.login_done(user)
        GUARD.failed(self.client_ip)
        log.warning("Fehlgeschlagener Login für '%s' von %s", user[:40], self.client_ip)
        self.audit_auth("LOGIN_FAILED", user[:40] or "–", status="ERROR")
        time.sleep(1)
        self.login_page("Benutzername oder Passwort falsch.", 401)

    def cookie_value(self, name):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
        return ""

    def handle_login_code(self, fields):
        """2.0.8: zweiter Schritt der Anmeldung (Authenticator-Code oder Notfallcode)."""
        tok = fields.get("tfa", "")
        p = TFA_PENDING.get(tok)
        if not p or p[1] < time.time() or p[2] != self.client_ip:
            TFA_PENDING.pop(tok, None)
            return self.login_page("Anmeldung abgelaufen – bitte erneut anmelden.", 401)
        user = p[0]
        wait = TFA_GUARD.blocked(user) or TFA_GUARD.blocked(self.client_ip)
        if wait:
            return self.login_page(f"Zu viele Fehlversuche – bitte {wait} Sekunden warten.", 429, tfa_token=tok)
        how = tfa_verify(self.cfg, fields.get("code", ""), user) if user_get(self.cfg, user) else None
        if not how:
            TFA_GUARD.failed(user)
            TFA_GUARD.failed(self.client_ip)
            log.warning("2FA: falscher Code für '%s' von %s", user[:40], self.client_ip)
            self.audit_auth("LOGIN_FAILED", user[:40], {"reason": "2FA-Code falsch"}, status="ERROR")
            time.sleep(1)
            return self.login_page("Code falsch oder bereits verwendet.", 401, tfa_token=tok)
        TFA_PENDING.pop(tok, None)
        TFA_GUARD.success(user)
        TFA_GUARD.success(self.client_ip)
        extra = []
        if fields.get("trust") == "1":
            tc = tfa_trust_cookie(self.cfg, user)
            if tc:
                extra.append(f"linprint_trust={tc[0]}; Path=/; HttpOnly; SameSite=Strict; Max-Age={tc[1]}" + ("; Secure" if self.tls else ""))
        return self.login_done(user, extra, "Notfallcode" if how == "recovery" else "2FA")

    def login_done(self, user, extra_cookies=(), how=""):
        log.info("Login: %s von %s%s", user, self.client_ip, f" ({how})" if how else "")
        self.audit_auth("LOGIN", user, {"2fa": how} if how else None)
        user_seen(self.cfg, user)
        hours = int(self.cfg.get("security", "session_hours", "12"))
        return self.redirect("/", [self.cookie(make_session(self.cfg, user), hours * 3600), *extra_cookies])

    def public_get(self, path):
        sec = {"X-Content-Type-Options": "nosniff"}
        if path == "/handbuch":   # Praxis-Handbuch (PDF) ohne Login – auch von der Statusseite verlinkt
            hp = handbook_path(self.cfg)
            if not hp:
                return self.send_body(404, b"Handbuch nicht vorhanden", "text/plain; charset=utf-8", sec)
            with open(hp, "rb") as f:
                return self.send_body(200, f.read(), "application/pdf",
                                      {**sec, "Content-Disposition": 'inline; filename="LinPrint-Praxis-Handbuch.pdf"'})
        if path in ("/favicon.svg", "/favicon.ico"):
            return self.send_body(200, LOGO_SVG.encode(), "image/svg+xml", sec)
        if path == "/logo":
            li = logo_info(self.cfg)
            data, ctype = LOGO_SVG.encode(), "image/svg+xml"
            if li:
                try:
                    with open(logo_path(self.cfg), "rb") as f:
                        data, ctype = f.read(), li["type"]
                except OSError:
                    pass
            return self.send_body(200, data, ctype, {**sec, "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
        lang = self.ui_lang()
        t = lambda x: tr(self.cfg, lang, x)
        if not self.cfg.getbool("general", "status_page"):
            if path == "/status/api":
                return self.send_json({"ok": False, "error": "Statusseite ist ausgeschaltet"}, 404)
            msg = html.escape(t("Die Statusseite ist ausgeschaltet."))
            return self.send_body(404, f"<!DOCTYPE html><meta charset=utf-8><title>LinPrint</title><p>{msg}</p>".encode(),
                                  "text/html; charset=utf-8", sec)
        if path == "/status/api":
            return self.send_json(self.status_data(lang))
        login_btn = ""
        if not self.status_only and self.login_enabled():   # 2.0.7: target=_top – in der Vorschau (iframe) sonst „Zugriff verweigert“
            login_btn = (f'<a class="btn-login" target="_top" href="/{"" if self.current_user(touch=False) else "login"}">'
                         f'{html.escape(t("Zur Verwaltung") if self.current_user(touch=False) else t("Anmelden"))}</a>')
        page = (STATUS_HTML.replace("{{lang}}", lang).replace("{{brand}}", brand_html(self.cfg))
                .replace("{{theme}}", ui_theme(self.cfg)).replace("{{login}}", login_btn)
                .replace("{{support}}", support_html(self.cfg, t))
                .replace("{{notice}}", notice_html(self.cfg, edit=bool(not self.status_only and self.current_user(touch=False)
                                                                    and user_role(self.cfg, self.current_user(touch=False)) == "admin"), t=t))
                .replace("{{footer}}", html.escape(f"LinPrint {VERSION}"   # 2.0.8 (Punkt 81): ohne Gerätenamen, mit ©
                                                   + (f" · {copyright_line()}" if self.cfg.getbool("status", "show_author") else ""))
                         + (f' · <a href="/handbuch" style="color:inherit">{html.escape(t("Anleitung (PDF)"))}</a>' if handbook_path(self.cfg) else ""))
                .replace("{{title}}", html.escape(self.cfg.get("general", "site_name", "").strip() or "LinPrint")
                         + " – " + html.escape(t("Statusseite"))))
        return self.send_body(200, page.encode("utf-8"), "text/html; charset=utf-8", {**sec, "X-Frame-Options": "SAMEORIGIN"})   # SAMEORIGIN: Vorschau in der Weboberfläche

    def status_data(self, lang):
        """Statusseite: nur Name, Art und Zustand – keine IPs, Inhalte oder Einstellungen."""
        def t(x):
            return ", ".join(tr(self.cfg, lang, part) for part in str(x).split(", ")) if x else x
        acts = self.cfg.getbool("general", "status_actions")

        def hint(p):   # 2.0.7 (Punkt 69): „Fortsetzen“ gibt es auf der Statusseite nur mit Aktionen
            if p["hint"] == "„Fortsetzen“ drücken.":
                return t("Unten auf „Fortsetzen“ drücken – oder die Taste Pause am Drucker." if acts else
                         "Am Drucker die Taste Pause drücken – oder anmelden und „Fortsetzen“ wählen.")
            return t(p["hint"])
        printers = [{"name": p["name"], "kind": {"usb": "USB", "network": "Netzwerk"}.get(p["type"], "Büro (CUPS)"),
                     "raw": p["type"] in ("usb", "network"), "light": p["light"], "illu": p["illu"],
                     "hint": hint(p), "status_text": t(p.get("status_text", "")), "paused": "Pausiert" in p.get("status_text", ""),
                     "today": p["today"], "waiting": p["waiting"], "last_print": p["last_print"]}
                    for p in printers_overview(self.cfg)]
        return {"name": self.cfg.get("general", "site_name", ""), "version": VERSION,
                "time": datetime.datetime.now().isoformat(timespec="seconds"),
                "actions": self.cfg.getbool("general", "status_actions"), "printers": printers,
                "queue": len(QUEUE.snapshot()), "today": STATS.today_total(), "notice": notice_active_text(self.cfg),
                "theme": ui_theme(self.cfg), "total": STATS.all_time_total(),
                "t": {k: tr(self.cfg, lang, k) for k in STATUS_STRINGS}}

    def status_action(self):
        if not (self.cfg.getbool("general", "status_page") and self.cfg.getbool("general", "status_actions")):
            return self.send_json({"ok": False, "error": "nicht erlaubt"}, 403)
        if "application/json" not in self.headers.get("Content-Type", ""):
            return self.send_json({"ok": False, "error": "forbidden"}, 403)
        if not STATUS_GUARD.allow(self.client_ip):
            return self.send_json({"ok": False, "error": tr(self.cfg, self.ui_lang(), "Bitte kurz warten und erneut versuchen.")}, 429)
        try:
            data = json.loads(self.read_body().decode("utf-8") or "{}")
            name, action, who = str(data.get("name", "")), data.get("action"), f"status:{self.client_ip}"
            p = get_raw(self.cfg, name)
            if action == "test":
                job = print_document(self.cfg, make_test_zpl(name, self.cfg), kind="zpl", printer=name, source="status", user=who)
                return self.send_json({"ok": True, "job": {"status": job["status"]}})
            if action == "resume":
                zebra_action(p, "resume")
                STATUS_CACHE["time"] = 0
                log_audit(self.cfg, who, "ADMIN", "PRINTER_UPDATED", {"printer": name, "action": "resume", "via": "status"})
                return self.send_json({"ok": True})
            return self.send_json({"ok": False, "error": "unbekannte Aktion"}, 400)
        except (ValueError, OSError, PrintError, json.JSONDecodeError) as e:
            return self.send_json({"ok": False, "error": str(e)}, 400)

    def state(self, user):
        printers = printers_overview(self.cfg)
        raw = [p for p in printers if p["type"] in ("network", "usb")]
        lang = self.ui_lang()
        i18n = load_i18n(self.cfg, lang)
        jobs = history_jobs(self.cfg, 30)
        en, ac = service_state()
        return {"version": VERSION, "author": AUTHOR, "hostname": socket.gethostname(), "rootdir": self.cfg.root,
                "user": user, "login": self.login_enabled(), "role": user_role(self.cfg, user), "users_on": users_on(self.cfg),
                "must_change": bool((user_get(self.cfg, user) or {}).get("must_change")), "main_account": bool((user_get(self.cfg, user) or {"main": True}).get("main")), "display_name": (user_get(self.cfg, user) or {}).get("name", ""), "pi": is_raspberry_pi(),
                "cups": cups_available(), "lpadmin": bool(shutil.which("lpadmin")),
                "cups_enabled": self.cfg.getbool("cups", "enabled"), "cups_packages": CUPS_PACKAGES,
                "ticket_to": ticket_to(self.cfg), "smtp": bool(self.cfg.get("alerts", "smtp_host")),
                "netz": netz_state(self.cfg), "server_time": int(time.time() * 1000),
                "update_channel": update_channel(self.cfg),
                "svg": bool(svg_available() or shutil.which("inkscape")),
                "zplconv": bool(shutil.which("pdftoppm")),
                "system": [p for p in printers if p["type"] == "system"],
                "overview": overview_cards(self.cfg, printers),
                "raw": [p for p in printers if p["type"] in ("network", "usb")],
                "defaults": {"document": self.cfg.get("printers", "document"), "label": self.cfg.get("printers", "label")},
                "net": {k: self.cfg.get("network", k) for k in DEFAULTS["network"]},
                "subnets": [str(n[1]) for n in local_networks()],
                "service": {"enabled": en, "active": ac},
                "capture_until": float(self.cfg.get("logging", "capture_until", "0") or 0),
                "queue": QUEUE.snapshot(), "queue_on": self.cfg.getbool("queue", "enabled"),
                "queue_max": self.cfg.get("queue", "max_age_minutes"), "worker": QUEUE.active,
                "stations": load_stations(self.cfg), "clients": recent_clients(self.cfg), "my_ip": self.client_ip,
                "unknown_fallback": self.cfg.getbool("printers", "unknown_fallback"),
                "update": {"available": UPDATE.get("available"), "latest": UPDATE.get("latest"),
                           "repo": self.cfg.get("update", "repo")},
                "today": STATS.today_total(), "today_pages": STATS.today_total("pages"), "reprint": REPRINT.ids(),
                "today_cmp": STATS.compare_yesterday(), "media_suggest": MEDIA_SUGGEST, "roll_widths": ROLL_WIDTHS,
                "reprint_minutes": REPRINT.minutes(self.cfg),
                "api_allow": self.cfg.get("security", "api_allow"), "api_key": bool(self.cfg.get("security", "api_key")),
                "alerts": {**{k: self.cfg.get("alerts", k) for k in DEFAULTS["alerts"] if k != "smtp_password"},
                           "smtp_password_set": bool(self.cfg.get("alerts", "smtp_password")), "last": ALERTS.last[:5]},
                "status_check": self.cfg.getbool("printers", "status_check"),
                "storage": storage_text(self.cfg)[0],
                "hold_on_problem": self.cfg.getbool("queue", "hold_on_problem"),
                "default_view": self.cfg.get("general", "default_view", "auto"),
                "praxis": load_praxis(self.cfg), "web_mode": web_mode(self.cfg), "packaged": is_packaged(),
                "label_warn": LABEL_WARN, "mail_support": self.cfg.get("status", "support_email", ""),
                "ticket_email": self.cfg.get("ticket", "email", ""),
                "label_cfg": {x["name"]: {k: x.get(k, "") for k in ("label_w_mm", "label_fit", "shift_x_mm", "shift_y_mm", "fix_mm", "roll_mm")}
                              for x in self.cfg.manual_printers() if x.get("language", "zpl") == "zpl"},
                "label_unset": label_unset(self.cfg),
                "easy": easy_info(self.cfg), "portal_domains": self.cfg.get("status", "portal_domains", ""),
                "debug_set": {"send_dev": self.cfg.getbool("debug", "send_dev"), "browser_log": self.cfg.getbool("debug", "browser_log"),
                              "report_email": self.cfg.get("debug", "report_email", ""), "to": debug_recipient(self.cfg),
                              "dev": dev_email(self.cfg), "support": self.cfg.get("status", "support_email", ""),
                              "smtp": bool(self.cfg.get("alerts", "smtp_host")),
                              "relay": bool(self.cfg.get("debug", "relay_url", "") and self.cfg.get("debug", "relay_token", "")),
                              "relay_url": self.cfg.get("debug", "relay_url", ""),
                              "tls": [c for c in tls_clients(self.cfg) if c["state"] != "trusted"][:10]},
                "branding": {"site_name": self.cfg.get("general", "site_name", ""), "logo": bool(logo_info(self.cfg)),
                             "status_page": self.cfg.getbool("general", "status_page"),
                             "status_actions": self.cfg.getbool("general", "status_actions")},
                "lang": lang, "langs": UI_LANGS, "i18n": i18n, "jobs": jobs,
                "idle_left": session_idle_left(self.cfg, self.session_token()) if self.login_enabled() else None,
                "idle_minutes": idle_limit(self.cfg) // 60,
                "single": single_printer_info(self.cfg, raw[0]) if len(raw) == 1 else None,
                "features": features_state(self.cfg), "notices": NOTICES.current(self.cfg, printers),
                "whats_new": WHATS_NEW.get(VERSION, []), "sizes": update_sizes(),
                "web_console": web_console_on(self.cfg), "theme_default": ui_theme(self.cfg), "tfa": tfa_status(self.cfg, user),
                "copyright": copyright_line(),
                "console_mode": self.cfg.get("general", "console_mode", "floating"),
                "debug": self.cfg.getbool("features", "debug_mode"),
                "cert_days": ((cert_info(self.cfg.cert_file) or {}).get("days_left")
                              if self.cfg.getbool("network", "https_enabled") and os.path.exists(self.cfg.cert_file) else None),
                "status_cfg": {k: self.cfg.get("status", k) for k in DEFAULTS["status"]},
                "notice_templates": NOTICE_TEMPLATES}

    def _set_default(self, name, which):
        if which == "document":
            check_document_printer(self.cfg, name)
        if which in ("document", "label"):
            self.cfg.set("printers", which, name)
            self.cfg.save()

    def handle_api(self, path, data, user):
        result = {}
        if path == "/ui/api/capture":
            minutes = max(0, min(int(data.get("minutes") or 0), 24 * 60))
            set_capture(self.cfg, minutes)
            return self.send_json({"ok": True})
        if path == "/ui/api/account":
            me = user_get(self.cfg, user) or user_get(self.cfg, self.cfg.get("security", "web_user")) or {}
            wait = CON_GUARD.blocked(self.client_ip)
            if wait:
                raise ValueError(f"Zu viele Fehlversuche – bitte {wait} Sekunden warten.")
            if not check_password(str(data.get("current", "")), me.get("hash", "")):
                CON_GUARD.failed(self.client_ip)
                raise ValueError("Aktuelles Passwort ist falsch")
            new_user = str(data.get("user") or me["user"]) if me.get("main") else me["user"]   # nur das Hauptkonto lässt sich umbenennen
            new_pw = str(data.get("password", ""))
            if new_pw != str(data.get("password2", "")):
                raise ValueError("Die neuen Passwörter stimmen nicht überein")
            if not me.get("main"):
                user_set_password(self.cfg, new_user, new_pw)
                hours = int(self.cfg.get("security", "session_hours", "12"))
                return self.send_json({"ok": True}, extra={"Set-Cookie": self.cookie(make_session(self.cfg, new_user), hours * 3600)})
            if new_user.lower() in {u["user"].lower() for u in users_load(self.cfg)}:
                raise ValueError(f"Benutzer „{new_user}“ gibt es bereits")
            set_account(self.cfg, new_user, new_pw)
            log.info("Admin-Konto geändert (%s) über die Weboberfläche", new_user)
            access_file_cleanup(self.cfg)
            hours = int(self.cfg.get("security", "session_hours", "12"))
            return self.send_json({"ok": True}, extra={"Set-Cookie": self.cookie(make_session(self.cfg, new_user), hours * 3600)})
        if path == "/ui/api/printers/add":
            entry = add_raw_printer(self.cfg, str(data.get("name", "")), data.get("conn", "network"),
                                    str(data.get("ip", "")).strip(), str(data.get("port") or "9100").strip(),
                                    str(data.get("device", "")), data.get("language", "zpl"), data.get("dpi", "auto"),
                                    data.get("usb_id", ""), data.get("model", ""))
            self._set_default(entry["name"], data.get("set_default"))
            printers_changed(self.cfg)
            result["printer"] = entry
        elif path == "/ui/api/debug/preview":
            result.update(text=debug_report(self.cfg, data.get("parts") or ["diag", "log", "notes"], bool(data.get("anon"))),
                          to=debug_recipient(self.cfg))
        elif path == "/ui/api/debug/send":
            result.update(debug_send(self.cfg, data.get("parts") or [], bool(data.get("anon")), user))
        elif path == "/ui/api/debug/settings":
            if not self.cfg.getbool("features", "debug_mode"):
                raise PrintError("Nur im Debugging-Modus möglich")
            if "dev_email" in data:
                v = _clean_text(data["dev_email"], 120)
                if v and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
                    raise PrintError("Ungültige E-Mail-Adresse")
                self.cfg.set("debug", "dev_email", v)
                if not v:
                    self.cfg.set("debug", "send_dev", "false")
            if data.get("send_dev") and not dev_email(self.cfg):
                raise PrintError("Keine Entwickler-Adresse eingetragen – zuerst eine Adresse eintragen")
            for k in ("send_dev", "browser_log"):
                if k in data:
                    self.cfg.set("debug", k, "true" if data[k] else "false")
            if "report_email" in data:
                v = _clean_text(data["report_email"], 120)
                if v and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
                    raise PrintError("Ungültige E-Mail-Adresse")
                self.cfg.set("debug", "report_email", v)
            self.cfg.save()
        elif path == "/ui/api/ticket/settings":
            v = _clean_text(data.get("email", ""), 120)
            if v and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
                raise PrintError("Ungültige E-Mail-Adresse")
            self.cfg.set("ticket", "email", v)
            self.cfg.save()
        elif path == "/ui/api/mail/test":
            result.update(mail_test(self.cfg, data.get("to"), user, "Test-Ticket" if data.get("ticket") else "Test-E-Mail"))
        elif path == "/ui/api/debug/browser":
            result["logged"] = browser_log(self.cfg, data.get("events"), self.client_ip)
        elif path == "/ui/api/printers/address":
            result.update(set_printer_address(self.cfg, data.get("name"), data.get("ip"), data.get("port")))
        elif path == "/ui/api/printers/label":
            result["label"] = set_printer_label(self.cfg, data.get("name"), data.get("width"), data.get("fit"),
                                                data.get("shift_x"), data.get("shift_y"), data.get("fix"),
                                                roll=data.get("roll"))
        elif path == "/ui/api/printers/rename":
            result.update(rename_printer(self.cfg, data.get("name"), data.get("new"), user))
        elif path == "/ui/api/printers/delete":
            name = data.get("name")
            if not any(p["name"] == name for p in self.cfg.manual_printers()):
                raise PrintError(f"Drucker „{name}“ ist nicht (mehr) vorhanden – die Liste wurde bereits aktualisiert")
            self.cfg.save_manual_printers([p for p in self.cfg.manual_printers() if p["name"] != name])
            for k in ("document", "label"):
                if self.cfg.get("printers", k) == name:
                    self._set_default("", k)
            log.info("Drucker entfernt: %s", name)
            printers_changed(self.cfg)
        elif path == "/ui/api/cups/add":
            name = cups_add(str(data.get("name", "")), str(data.get("uri", "")).strip(),
                            data.get("model") or "everywhere", data.get("description", ""), data.get("location", ""))
            self._set_default(name, data.get("set_default"))
            printers_changed(self.cfg)
            result["name"] = name
        elif path == "/ui/api/cups/install":
            result.update(cups_install_start(self.cfg))
        elif path == "/ui/api/cups/remove":
            result.update(cups_remove_start(self.cfg))
        elif path == "/ui/api/2fa/setup":
            if tfa_enabled(self.cfg, user):
                raise PrintError("2FA ist bereits eingerichtet – zuerst ausschalten oder neue Notfallcodes erzeugen")
            result.update(tfa_setup_start(self.cfg, user))
        elif path == "/ui/api/2fa/enable":
            result["codes"] = tfa_setup_finish(self.cfg, data.get("code", ""), user, user)
        elif path in ("/ui/api/2fa/codes", "/ui/api/2fa/disable"):
            wait = TFA_GUARD.blocked(user)
            if wait:
                raise PrintError(f"Zu viele Fehlversuche – bitte {wait} Sekunden warten.")
            if path == "/ui/api/2fa/disable" and tfa_required(self.cfg):
                raise PrintError("2FA ist Pflicht (Sicherheit) und kann nicht ausgeschaltet werden")
            if not tfa_verify(self.cfg, data.get("code", ""), user):
                TFA_GUARD.failed(user)
                log_audit(self.cfg, user, "ADMIN", "SETTINGS_CHANGED", {"2fa": "Code falsch", "ip": self.client_ip}, "ERROR")
                raise PrintError("Code falsch oder bereits verwendet")
            TFA_GUARD.success(user)
            if path == "/ui/api/2fa/codes":
                result["codes"] = tfa_new_recovery(self.cfg, user, user)
            else:
                tfa_reset(self.cfg, user, "ausgeschaltet", user)
        elif path == "/ui/api/2fa/forget":
            tfa_forget_devices(self.cfg, user, user)
        elif path == "/ui/api/2fa/settings":
            ch = {}
            if "required" in data:
                v = bool(data["required"])
                if v and not tfa_enabled(self.cfg, user):
                    raise PrintError("Zuerst 2FA für das eigene Konto einrichten – sonst sperren Sie sich aus")
                self.cfg.set("security", "2fa_required", "true" if v else "false")
                ch["required"] = v
            if "trust_days" in data:
                if str(data["trust_days"]) not in ("0", "7", "30"):
                    raise ValueError("Vertrauen: 0, 7 oder 30 Tage")
                self.cfg.set("security", "2fa_trust_days", str(data["trust_days"]))
                ch["trust_days"] = int(data["trust_days"])
            self.cfg.save()
            log_audit(self.cfg, user, "ADMIN", "SETTINGS_CHANGED", {"2fa": ch})
            result["tfa"] = tfa_status(self.cfg, user)
        elif path == "/ui/api/maintenance":
            result["maintenance"] = maint_set(self.cfg, data, user)
        elif path == "/ui/api/maintenance/run":
            if str(data.get("confirm", "")).strip().lower() != "wartung":
                raise PrintError("Bestätigung fehlt – „wartung“ eintippen")
            mode = data.get("mode") if data.get("mode") in ("reboot", "update_reboot") else None
            result.update(maint_run(self.cfg, user, "Weboberfläche", mode))
        elif path == "/ui/api/reset":   # 2.0.5: nur im Debugging-Modus, Bestätigungswort wird zusätzlich serverseitig geprüft
            if str(data.get("confirm", "")).strip().lower() != "reset":
                raise PrintError("Bestätigung fehlt – „reset“ eintippen")
            result.update(config_reset(self.cfg, [str(p) for p in (data.get("parts") or [])], user))
            result["restart"] = do_restart(self.cfg, "service", user, "reset")
        elif path.startswith("/ui/api/users/"):   # 2.1.6 (Punkt 36), nur Administratoren
            if not users_on(self.cfg):
                raise PrintError("„Mehrere Benutzer“ ist ausgeschaltet (Funktionen)")
            act, name = path.rsplit("/", 1)[1], str(data.get("user", "")).strip()
            if act != "add" and name == user:
                raise PrintError("Das eigene Konto lässt sich hier nicht ändern – dafür „Konto & Passwort“ verwenden")
            if act == "add":
                given = str(data.get("password") or "")
                result.update(user=name, password=user_add(self.cfg, name, data.get("name"), data.get("role") or "user", given), given=bool(given))
            elif act == "save":
                user_update(self.cfg, name, data.get("name"), data.get("role"))
            elif act == "password":
                result.update(user=name, password=user_reset_password(self.cfg, name))
            elif act == "2fa_reset":
                _user_edit(self.cfg, name, lambda u: None)
                tfa_reset(self.cfg, user, "zurückgesetzt", name)
            elif act == "lock":
                user_lock(self.cfg, name, data.get("on"))
            elif act == "delete":
                user_delete(self.cfg, name)
            else:
                return self.send_json({"ok": False, "error": "not found"}, 404)
            log.warning("Benutzer %s: %s (%s)", name, act, user)
        elif path == "/ui/api/factory_reset":   # 2.1.6 (Punkt 38)
            wait = CON_GUARD.blocked(self.client_ip)
            if wait:
                raise PrintError(f"Zu viele Fehlversuche – bitte {wait} Sekunden warten.")
            if self.login_enabled():
                if not check_password(str(data.get("password") or ""), (user_get(self.cfg, user) or {}).get("hash", "")):
                    CON_GUARD.failed(self.client_ip)
                    raise PrintError("Passwort falsch")
                if tfa_enabled(self.cfg, user) and not tfa_verify(self.cfg, data.get("code", ""), user):
                    CON_GUARD.failed(self.client_ip)
                    raise PrintError("Code falsch oder bereits verwendet")
                CON_GUARD.success(self.client_ip)
            result.update(factory_reset(self.cfg, user, bool(data.get("certs"))))
            result["restart"] = do_restart(self.cfg, "service", user, "Werkseinstellung")
        elif path == "/ui/api/pcs":
            a = str(data.get("action", ""))
            p = pc_action(self.cfg, a, str(data.get("id", "")), str(data.get("value", "") or ""))
            log_audit(self.cfg, user, "ADMIN", "PC_" + a.upper(), {"pc": p["id"], "value": data.get("value", "")})
        elif path == "/ui/api/netz":
            result["request"] = netz_request(self.cfg, data, user)
        elif path == "/ui/api/clock":   # Browser meldet Abweichung zur eigenen Uhr
            d = float(data.get("drift", 0))
            if abs(d) > 300:
                note_clock(d, "Browser")
        elif path == "/ui/api/update/channel":
            ch = "test" if data.get("channel") == "test" else "stable"
            self.cfg.set("update", "channel", ch)
            self.cfg.save()
            RELEASES_CACHE["t"] = 0
            check_update(self.cfg)
            result["channel"] = ch
        elif path == "/ui/api/netz/confirm":
            netz_confirm(self.cfg, user)
        elif path == "/ui/api/security/harden":
            result["changes"] = set_hardened(self.cfg, bool(data.get("on")))
            result["restart"] = restart_self_later(2.5)
        elif path == "/ui/api/security/dhcp_ack":
            self.cfg.set("security", "dhcp_ack", "true")
            self.cfg.save()
        elif path == "/ui/api/cert/ca":
            if data.get("on"):
                result["san"] = ca_enable(self.cfg, user)
            else:
                ca_disable(self.cfg, user)
            result["restart"] = restart_self_later(2.5)
        elif path == "/ui/api/rmm":
            url = str(data.get("kuma_push_url", self.cfg.get("rmm", "kuma_push_url")) or "").strip()
            if url and not url.startswith("https://"):
                raise ValueError("Die Push-URL muss mit https:// beginnen")
            self.cfg.set("rmm", "kuma_push_url", url[:300])
            fld = re.sub(r"[^A-Za-z0-9_]", "", str(data.get("ninja_field", self.cfg.get("rmm", "ninja_field")) or ""))[:60]
            self.cfg.set("rmm", "ninja_field", fld or "linprintStatus")
            self.cfg.save()
        elif path == "/ui/api/ticket":
            if data.get("preview"):
                result.update(build_ticket(self.cfg, data))
            else:
                result.update(send_ticket(self.cfg, data, user))
        elif path == "/ui/api/restart":
            tgt = "device" if data.get("target") == "device" else "service"
            if not do_restart(self.cfg, tgt, user, "Weboberfläche"):
                raise PrintError("LinPrint läuft nicht als Dienst – Neustart nur auf dem Gerät möglich")
            result["target"] = tgt
        elif path == "/ui/api/cups/delete":
            cups_remove(str(data.get("name", "")))
            printers_changed(self.cfg)
        elif path == "/ui/api/defaults":
            if "document" in data:
                check_document_printer(self.cfg, data["document"] or "")
            for k in ("document", "label"):
                if k in data:
                    self.cfg.set("printers", k, data[k] or "")
            self.cfg.save()
        elif path == "/ui/api/discover":
            subnets = str(data.get("subnets", "")).strip() or None
            if subnets:
                parse_subnets(subnets)
            if not DISCOVERY.start(self.cfg, subnets, scan=data.get("scan", True)):
                raise ValueError("Es läuft bereits eine Suche")
        elif path == "/ui/api/discover/cancel":
            DISCOVERY.cancel()
        elif path == "/ui/api/probe":
            result["device"] = probe_host(self.cfg, str(data.get("ip", "")))
        elif path == "/ui/api/queue":
            result["message"] = queue_action(self.cfg, data)
        elif path == "/ui/api/reprint":
            self.note_web_pc()
            result["job"] = reprint_job(self.cfg, str(data.get("id", "")), data.get("printer") or None, source="webui",
                                        client_ip=self.client_ip, user=user)
        elif path == "/ui/api/preview":
            if data.get("job"):
                it = REPRINT.get(str(data["job"]))
                if not it:
                    raise PrintError("Auftrag nicht mehr im Speicher")
                blob, kind, printer = it["data"], it["kind"], it["printer"]
            else:
                blob = base64.b64decode(str(data.get("data", "")), validate=True)
                kind, printer = data.get("kind") or None, data.get("printer") or ""
            p = next((x for x in self.cfg.manual_printers() if x["name"] == printer), None)
            dpi = int((p or {}).get("dpi") or data.get("dpi") or 203)
            pages = preview_pages(blob, kind, dpi, printer=p)
            info = svg_label_info(blob) if (kind or detect_kind(blob)) == "svg" else None
            result["fit"] = label_fit_check(p, info) if p and info else None
            result.update(dpi=dpi, printer=printer, pages=[{"w": w, "h": h, "mm": [round(w / dpi * 25.4, 1), round(h / dpi * 25.4, 1)],
                                                             "png": base64.b64encode(png).decode()} for w, h, png in pages])
        elif path == "/ui/api/print_file":
            blob = base64.b64decode(str(data.get("data", "")), validate=True)
            result["job"] = print_document(self.cfg, blob, kind=data.get("kind") or None, printer=data.get("printer") or None,
                                           copies=data.get("copies", 1), title=str(data.get("title") or "")[:80], source="webui",
                                           client_ip=self.client_ip, user=user)
        elif path == "/ui/api/security":
            if "api_allow" in data:
                self.cfg.set("security", "api_allow", validate_allowlist(str(data.get("api_allow", ""))))
            restart = False
            if "https_only" in data:
                on = bool(data.get("https_only"))
                if on and not self.cfg.getbool("network", "https_enabled"):
                    raise ValueError("HTTPS ist ausgeschaltet – zuerst HTTPS aktivieren")
                if self.cfg.getbool("network", "http_enabled") == on:
                    self.cfg.set("network", "http_enabled", "false" if on else "true")
                    restart = True
            for k in ("status_check",):
                if k in data:
                    self.cfg.set("printers", k, "true" if data[k] else "false")
            if "hold_on_problem" in data:
                self.cfg.set("queue", "hold_on_problem", "true" if data["hold_on_problem"] else "false")
            if "reprint_minutes" in data:
                self.cfg.set("jobs", "reprint_minutes", str(max(0, min(int(data["reprint_minutes"] or 0), 120))))
                if not REPRINT.minutes(self.cfg):
                    REPRINT.clear()
            self.cfg.save()
            log.info("Sicherheits-/Druckeinstellungen geändert (%s)", user)
            if restart:
                log.warning("HTTP %s – Dienst startet neu (%s)", "ausgeschaltet" if data.get("https_only") else "eingeschaltet", user)
                result["restart"] = restart_self_later()
        elif path == "/ui/api/alerts":
            for k in DEFAULTS["alerts"]:
                if k not in data:
                    continue
                v = str(data[k]).strip()
                if k == "smtp_password" and not v:
                    continue  # leer = unverändert
                key = f"alerts.{k}"
                self.cfg.set("alerts", k, validate_config_value(key, v) if (v or CONFIG_DOCS[key][1] == "str") else DEFAULTS["alerts"][k])
            self.cfg.save()
        elif path == "/ui/api/relay":   # 2.0.9 (Punkt 112)
            relay_save(self.cfg, str(data.get("url", "")), str(data.get("token", "")))
        elif path == "/ui/api/relay/test":
            relay_test(self.cfg, user)
        elif path == "/ui/api/alerts/test":
            ALERTS.send(self.cfg, "Testmeldung", f"Testmeldung aus der Weboberfläche ({user}). Benachrichtigungen funktionieren.")
        elif path == "/ui/api/stations/save":
            save_station(self.cfg, str(data.get("name", "")), str(data.get("match", "")), data.get("label") or "",
                         data.get("document") or "", bool(data.get("override")), data.get("old_name") or None)
        elif path == "/ui/api/stations/delete":
            remove_station(self.cfg, str(data.get("name", "")))
        elif path == "/ui/api/stations/fallback":
            self.cfg.set("printers", "unknown_fallback", "true" if data.get("on") else "false")
            self.cfg.save()
        elif path == "/ui/api/notice/api_done":
            self.cfg.set("general", "api_hint_done", "true")
            self.cfg.save()
        elif path == "/ui/api/stats/reset":
            if data.get("confirm") != "reset":
                raise ValueError("Bestätigung fehlt")
            STATS.reset()
            log.warning("Statistik zurückgesetzt (%s)", user)
        elif path == "/ui/api/odometer":
            p = get_raw(self.cfg, data.get("name", ""))
            which = {"clean": "odometer.headclean", "head": "odometer.headnew"}.get(data.get("reset"))
            if which:
                zebra_send(p, f'! U1 setvar "{which}" "0"\r\n')
                log.info("Zähler %s von %s zurückgesetzt (%s)", which, p["name"], user)
            o = read_odometer(p)
            if o:
                ODOMETER[p["name"]] = o
            result["odometer"] = o
        elif path == "/ui/api/backup":
            blob, name = make_backup(self.cfg, str(data.get("password") or ""))
            log.info("Sicherung über die Weboberfläche heruntergeladen (%s)", user)
            result.update(name=name, data=base64.b64encode(blob).decode("ascii"))
        elif path == "/ui/api/restore":
            blob = base64.b64decode(str(data.get("data", "")), validate=True)
            manifest, restored = restore_backup(self.cfg, blob, str(data.get("password") or ""))
            result.update(manifest=manifest, restored=restored, restart=restart_self_later())
        elif path == "/ui/api/update":
            want = str(data.get("version") or "").strip().lstrip("vV")
            if want:
                every = releases_cached(self.cfg)
                rel = next((r for r in releases_for_channel(self.cfg, every) if r["tag"] == want), None)
                if not rel:
                    raise PrintError(hidden_prerelease_error(self.cfg, every, want) or f"Version {want} ist auf GitHub nicht verfügbar")
                if want == VERSION and not data.get("force"):
                    raise PrintError(f"Version {want} ist bereits installiert (neu installieren: update --version {want} --force)")
                result["started"] = start_update_job(self.cfg, user, rel)
                result["target"] = want
                result["downgrade"] = _vtuple(want) < _vtuple(VERSION)
            else:
                if not UPDATE.get("available"):
                    check_update(self.cfg)
                if not UPDATE.get("available"):
                    raise PrintError(UPDATE.get("error") or f"LinPrint {VERSION} ist aktuell")
                result["started"] = start_update_job(self.cfg, user)
                result["target"] = UPDATE.get("latest", "")
            if not result["started"]:
                raise PrintError("Es läuft bereits ein Update")
        elif path == "/ui/api/zebra/action":
            zebra_action(get_raw(self.cfg, data.get("name", "")), data.get("action", ""))
        elif path == "/ui/api/zebra/settings":
            zebra_settings(get_raw(self.cfg, data.get("name", "")), data.get("darkness"), data.get("speed"),
                           data.get("method") or None, data.get("media") or None, data.get("width"), data.get("length"))
        elif path == "/ui/api/zebra/send":
            result["reply"] = zebra_send(get_raw(self.cfg, data.get("name", "")), str(data.get("zpl", "")))
            log.info("ZPL-Konsole: %d Zeichen an %s (%s)", len(str(data.get("zpl", ""))), data.get("name"), user)
        elif path == "/ui/api/branding":
            if "site_name" in data:
                name = re.sub(r"[\x00-\x1f\x7f]", "", str(data.get("site_name") or "")).strip()[:60]
                self.cfg.set("general", "site_name", name)
            if data.get("remove_logo"):
                remove_logo(self.cfg)
            if data.get("logo_data"):
                save_logo(self.cfg, base64.b64decode(str(data["logo_data"]), validate=True))
            for k in ("status_page", "status_actions"):
                if k in data:
                    self.cfg.set("general", k, "true" if data[k] else "false")
            self.cfg.save()
        elif path == "/ui/api/praxis":
            return self.send_json({"ok": True, "praxis": save_praxis(self.cfg, data)})
        elif path == "/ui/api/features":
            mu = (data.get("changes") or {}).get("multi_user")
            if mu is not None and not mu and not (user_get(self.cfg, user) or {"main": True}).get("main"):
                raise ValueError("Ausschalten kann das nur das Hauptkonto – sonst sperren Sie sich selbst aus")
            result["applied"] = apply_features(self.cfg, data.get("changes") or {}, user)
            result["features"] = features_state(self.cfg)
        elif path == "/ui/api/statuspage":
            save_status_cfg(self.cfg, data)
        elif path == "/ui/api/firefox":   # 2.0.9 (Punkt 113): Adressen des Befundportals für die Firefox-Richtlinie
            doms = ",".join(d.strip().lower() for d in str(data.get("domains", "")).replace(";", ",").split(",") if d.strip())
            if doms and not re.fullmatch(r"[a-z0-9.,-]+", doms):
                raise ValueError("Nur Domains, z.B. portal.example.ch,www.portal.example.ch")
            self.cfg.set("status", "portal_domains", doms)
            self.cfg.save()
        elif path == "/ui/api/statuspage/address":   # 2.0.9 (Punkt 104)
            result["easy"] = easy_set(self.cfg, data.get("name"), data.get("port80"), data.get("llmnr"))
        elif path == "/ui/api/notices/dismiss":
            NOTICES.dismiss(str(data.get("id") or ""), bool(data.get("all")), [n["id"] for n in NOTICES.current(self.cfg)])
        elif path == "/ui/api/console/open":
            if not web_console_on(self.cfg):
                return self.send_json({"ok": False, "error": "Web-Konsole ist ausgeschaltet"}, 403)
            wait = CON_GUARD.blocked(self.client_ip)
            if wait:   # 2.0.4: Sperre nach 5 Fehlversuchen wie beim Login (5 Minuten, pro IP)
                return self.send_json({"ok": False, "error": f"Zu viele Fehlversuche – bitte {wait} Sekunden warten."}, 429)
            if self.login_enabled() and not check_password(str(data.get("password") or ""),
                                                           (user_get(self.cfg, user) or {}).get("hash", "")):
                CON_GUARD.failed(self.client_ip)
                log_audit(self.cfg, user, "ADMIN", "CONSOLE_AUTH_FAILED", {"ip": self.client_ip}, "ERROR")
                return self.send_json({"ok": False, "error": "Passwort falsch"}, 403)
            if self.login_enabled() and tfa_enabled(self.cfg, user):   # 2.0.8: Web-Konsole auch mit Code
                if not data.get("code"):
                    return self.send_json({"ok": False, "error": "Code aus der Authenticator-App fehlt", "need_code": True}, 403)
                if not tfa_verify(self.cfg, data.get("code"), user):
                    CON_GUARD.failed(self.client_ip)
                    log_audit(self.cfg, user, "ADMIN", "CONSOLE_AUTH_FAILED", {"ip": self.client_ip, "reason": "2FA-Code falsch"}, "ERROR")
                    return self.send_json({"ok": False, "error": "Code falsch oder bereits verwendet", "need_code": True}, 403)
            CON_GUARD.success(self.client_ip)
            CONSOLE.open(self.session_token(), user, self.client_ip)
            log_audit(self.cfg, user, "ADMIN", "CONSOLE_OPEN", {"ip": self.client_ip})
        elif path == "/ui/api/console/run":
            if not web_console_on(self.cfg):
                return self.send_json({"ok": False, "error": "Web-Konsole ist ausgeschaltet"}, 403)
            result.update(CONSOLE.run(self.cfg, self.session_token(), user, self.client_ip, str(data.get("cmd") or "")))
        elif path == "/ui/api/console/input":
            CONSOLE.send_input(self.session_token(), str(data.get("job") or ""), str(data.get("text") or ""))
        elif path == "/ui/api/console/cancel":
            CONSOLE.cancel(self.session_token(), str(data.get("job") or ""))
        elif path == "/ui/api/console/exit":
            CONSOLE.close(self.session_token())
            log_audit(self.cfg, user, "ADMIN", "CONSOLE_EXIT", {"ip": self.client_ip})
        elif path == "/ui/api/ports":
            name, port = str(data.get("name", "")), data.get("port")
            old = port_check(self.cfg, name, port)
            key = PORT_NAMES[name][0]
            self.cfg.set("network", key, str(int(port)))
            self.cfg.save()
            result.update(restart=True, change=f"{key}: {old} -> {port}")
            restart_self_later(2.5)
        elif path == "/ui/api/debug/notes":
            if not self.cfg.getbool("features", "debug_mode"):
                raise ValueError("Debugging-Modus ist aus – unter Funktionen einschalten")
            result["notes"] = debug_note_action(self.cfg, str(data.get("action", "")), user, str(data.get("id", "")),
                                                data.get("text", ""))
        elif path == "/ui/api/test":
            printer, kind = data.get("printer"), data.get("type", "pdf")
            if kind == "zpl":
                doc = make_test_zpl(printer, self.cfg)
            else:
                doc = make_test_pdf(["LinPrint Testdruck", f"Drucker: {printer}", f"Host: {socket.gethostname()}",
                                     f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}"],
                                    size=(158, 90) if data.get("label") else (595, 842))
            self.note_web_pc()
            result["job"] = print_document(self.cfg, doc, kind=kind, printer=printer, source="webui",
                                           client_ip=self.client_ip, user=user)
            tw = TEST_WIDTH_WARN.get(printer) if kind == "zpl" else None
            if tw:
                dpi = next((_int(x.get("dpi"), 203) for x in self.cfg.manual_printers() if x["name"] == printer), 203) or 203
                result["width_warn"] = {"need": round(tw[0] * 25.4 / dpi, 1), "max": round(tw[1] * 25.4 / dpi, 1)}
        else:
            return self.send_json({"ok": False, "error": "not found"}, 404)
        self.send_json({"ok": True, **result})



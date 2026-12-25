# ==========================================================================
# Konfiguration
# ==========================================================================

DEFAULTS = {
    "logging": {"level": "INFO", "retention_days": "7", "capture_until": "0"},
    "printers": {"document": "", "label": "", "unknown_fallback": "true", "status_check": "false", "portal_image": "false",
                 "auto_resume": "true", "auto_media": "true", "roll_catalog": "true",    # 2.0.9: Rollenwechsel ohne Eingriff (Plug & Play)
                 "calibrate_on_roll": "true"},                    # 2.0.11: Etikettenlänge nach dem Rollenwechsel messen
    "jobs": {"reprint_minutes": "10"},
    "alerts": {"webhook_url": "", "email_to": "", "email_from": "", "smtp_host": "", "smtp_port": "587",
               "smtp_user": "", "smtp_password": "", "smtp_starttls": "true", "after_minutes": "10", "on_start": "true"},
    "general": {"rootdir": "", "UI_LANGUAGE": "de", "cli_banner": "true", "default_view": "auto",
                "site_name": "", "logo_type": "", "status_page": "true", "status_actions": "false",
                "ui_theme": "gray", "console_mode": "floating", "config_version": "3", "api_hint_done": "false"},
    "status": {"support_name": "", "support_phone": "", "support_email": "", "support_hours": "",
               "remote_label": "Fernwartung starten", "remote_url": "", "notice_text": "", "notice_from": "", "notice_until": "", "notice_enabled": "false",
               "show_author": "true", "easy_name": "", "easy_port80": "false", "easy_llmnr": "false",
               "portal_domains": ""},   # 2.0.9 (Punkt 104): http://drucker
    "queue": {"enabled": "false", "max_age_minutes": "5", "retry_seconds": "10", "hold_on_problem": "false"},
    # 2.0.7: Wartungsfenster – Systemupdate und Neustart (standardmässig aus)
    "maintenance": {"mode": "off", "updates": "security", "interval": "weekly", "weekday": "sun", "monthday": "1", "time": "02:00"},
    "label": {"default_fix": "55,31,3,3", "svg_renderer": "auto", "center": "true", "learned_rolls": ""},   # 2.0.9 (Punkt 103): festes Format für neu hinzugefügte Zebra
    "update": {"repo": "LinPrint/LinPrint", "check": "true", "channel": "stable"},
    "stats": {"head_warn_km": "0"},
    "diagnose": {"targets": ""},
    "system": {"sd_protect": "false"},
    "network": {
        "bind": "::",
        "http_enabled": "true",
        "https_enabled": "true",
        "api_port_http": "33598",
        "web_port_http": "33600",
        "api_port_https": "33599",
        "web_port_https": "33601",
        "network_timeout": "5",
        "tls_autodetect": "true",
        "web_mode": "on",
    },
    "security": {
        "web_login": "true",
        "web_user": "",
        "web_password_hash": "",
        "session_hours": "12",
        "idle_minutes": "15",
        "session_secret": "",
        "web_redirect_https": "true",
        "cors_origins": "*",
        "api_key": "",
        "api_allow": "",
        "web_console": "true",
        "hardened": "false",
        "cert_mode": "self",
        "dhcp_ack": "false",
    },
#@plattform vorgaben.py
    "debug": {"report_email": "", "dev_email": "", "send_dev": "false", "browser_log": "false",
              "relay_url": "", "relay_token": ""},   # 2.0.9 (Punkt 111): Empfangsdienst statt SMTP
    "cups": {"enabled": "false"},
    "ticket": {"email": ""},
    "rmm": {"ninjaone": "false", "action1": "false", "checkmk": "false", "kuma": "false", "kuma_push_url": "",
            "ninja_field": "linprintStatus"},
}

# Werte, die sich mit 2.0.2 als Standard geändert haben: alte Installationen behalten ihr bisheriges Verhalten
LEGACY_DEFAULTS = {("general", "ui_theme"): "auto", ("general", "status_actions"): "true"}
# … ausser diese, die bewusst auch bei bestehenden Installationen umgestellt werden (Info in der Glocke)
CHANGED_ON_UPDATE = {("queue", "enabled"): ("false", "Nachdrucken bei Druckerausfall ist jetzt standardmässig aus – Aufträge schlagen sofort fehl, statt später unbemerkt gedruckt zu werden.")}

# Schlüssel -> (Beschreibung, Typ, Neustart nötig)
CONFIG_DOCS = {
    "general.ui_theme": ("Standard-Farbe der Weboberfläche: gray, dark, light, auto", "choice:gray,dark,light,auto", False),
    "general.console_mode": ("Web-Konsole: floating (freischwebend), tab (neuer Tab) oder docked (angedockt)", "choice:floating,tab,docked", False),
    "status.support_name": ("Support (betreut von, unter Info): Name Ihres IT-Büros", "str", False),
    "status.support_phone": ("Support (betreut von): Telefonnummer", "str", False),
    "status.support_email": ("Support (betreut von): E-Mail", "str", False),
    "status.support_hours": ("Support (betreut von): Erreichbarkeit, z.B. Mo–Fr 8–17 Uhr", "str", False),
    "status.remote_label": ("Support (betreut von): Text des Fernwartungs-Links", "str", False),
    "status.remote_url": ("Support (betreut von): Link für die Fernwartung (nur https://)", "str", False),
    "status.notice_text": ("Statusseite: Hinweistext (leer = keiner)", "str", False),
    "status.notice_enabled": ("Statusseite: Hinweis anzeigen (true/false)", "bool", False),
    "status.notice_from": ("Statusseite: Hinweis anzeigen ab (JJJJ-MM-TT HH:MM, leer = sofort)", "str", False),
    "status.notice_until": ("Statusseite: Hinweis anzeigen bis (JJJJ-MM-TT HH:MM, leer = ohne Ende)", "str", False),
    "status.show_author": ("Statusseite: Entwickler unten anzeigen (true/false)", "bool", False),
    "status.easy_name": ("Statusseite: einfache Adresse, Name im Netz (z.B. drucker → http://drucker, leer = aus)", "str", False),
    "status.easy_port80": ("Statusseite zusätzlich auf Port 80 (http://name ohne Port) (true/false)", "bool", False),
    "status.easy_llmnr": ("Statusseite: Name selbst per LLMNR im Netz melden (Sicherheitssoftware kann das melden) (true/false)", "bool", False),
    "status.portal_domains": ("Adressen des Befundportals für die Firefox-Richtlinie, mit Komma", "str", False),
    "label.svg_renderer": ("SVG-Renderer: auto, rsvg (rsvg-convert), resvg oder cairosvg (Notlösung)", "choice:auto,rsvg,resvg,cairosvg", False),
    "label.default_fix": ("Festes Etikettenformat für neu hinzugefügte Zebra: Breite,Höhe,Rand links,Rand oben in mm", "str", False),
    "security.2fa_required": ("Zwei-Faktor-Anmeldung für Admins Pflicht (true/false)", "bool", False),
    "security.2fa_trust_days": ("2FA: „Diesem Gerät vertrauen“ – 0, 7 oder 30 Tage", "choice:0,7,30", False),
    "maintenance.mode": ("Wartung: off (aus), reboot (nur Neustart) oder update_reboot (Systemupdate + Neustart)", "choice:off,reboot,update_reboot", False),
    "maintenance.updates": ("Wartung: security (nur Sicherheitsupdates, empfohlen) oder all (alle Updates)", "choice:security,all", False),
    "maintenance.interval": ("Wartung: daily, weekly oder monthly", "choice:daily,weekly,monthly", False),
    "maintenance.weekday": ("Wartung: Wochentag bei weekly (mon…sun)", "choice:mon,tue,wed,thu,fri,sat,sun", False),
    "maintenance.monthday": ("Wartung: Tag im Monat bei monthly (1–28)", "str", False),
    "maintenance.time": ("Wartung: Uhrzeit HH:MM (Standard 02:00)", "str", False),
    "security.web_console": ("Web-Konsole (nur LinPrint-Befehle) in der Weboberfläche erlauben (true/false)", "bool", False),
    "features.discovery_background": ("Druckersuche im Hintergrund (nur eigenes Netz) (true/false)", "bool", False),
    "rmm.ninjaone": ("NinjaOne: Status in ein benutzerdefiniertes Feld schreiben (true/false)", "bool", False),
    "rmm.ninja_field": ("NinjaOne: Name des benutzerdefinierten Felds", "str", False),
    "rmm.action1": ("Action1: Statusdatei für Skripte (true/false)", "bool", False),
    "rmm.checkmk": ("Checkmk: Local Check (true/false)", "bool", False),
    "rmm.kuma": ("Uptime Kuma: /health von aussen erreichbar + Push (true/false)", "bool", False),
    "rmm.kuma_push_url": ("Uptime Kuma: Push-URL (https://…/api/push/…, leer = nur /health)", "str", False),
    "security.hardened": ("Gehärteter Modus (true/false) – umstellen mit: sudo linprint security harden", "bool", False),
    "security.cert_mode": ("Zertifikat: self (selbst signiert) oder ca (eigene Zertifizierungsstelle)", "str", False),
    "security.dhcp_ack": ("DHCP-Hinweis ausblenden (IP ist im Router reserviert)", "bool", False),
    "update.channel": ("Update-Kanal: stable (nur freigegebene Versionen) oder test (auch Vorabversionen)", "str", False),
    "ticket.email": ("Support-Ticket: Empfänger-Adresse (leer = E-Mail des Supports auf der Statusseite)", "str", False),
    "cups.enabled": ("Büro-/Dokumentdrucker über CUPS (true/false) – einschalten mit: sudo linprint cups on", "bool", False),
#@plattform? tray_option.py
    "features.multi_user": ("Mehrere Benutzer mit Rollen in der Weboberfläche (true/false) – aus: nur das Hauptkonto", "bool", False),
    "features.debug_mode": ("Debugging-Modus: Notizen-Symbol in der Weboberfläche, ausführlicheres Log (true/false)", "bool", False),
    "features.pc_capture": ("PC-Erfassung: MAC und Rechnername für die PC-Liste (true/false)", "bool", False),
    "general.UI_LANGUAGE": ("Sprache der Weboberfläche: de, en, fr, it", "choice:de,en,fr,it", False),
    "logging.level": ("Detailgrad des Logs: DEBUG, INFO, WARNING, ERROR", "choice:DEBUG,INFO,WARNING,ERROR", False),
    "logging.retention_days": ("Wie viele Tage Logdateien aufbewahrt werden", "int", True),
    "printers.document": ("Standard-Dokumentdrucker (PDF ohne Druckerangabe)", "str", False),
    "printers.label": ("Standard-Etikettendrucker (ZPL/SVG ohne Druckerangabe)", "str", False),
    "printers.unknown_fallback": ("Unbekannter Druckername in der Anfrage → Arbeitsplatz/Standard verwenden statt Fehler", "bool", False),
    "general.default_view": ("Ansicht der Weboberfläche: auto (ein Drucker → einfach, mehrere → erweitert) oder advanced (immer erweitert)", "choice:auto,simple,advanced", False),
    "general.site_name": ("Name der Praxis neben dem Logo (Weboberfläche, Statusseite)", "str", False),
    "general.status_page": ("Statusseite ohne Login unter /status (nur Druckername und Zustand) (true/false)", "bool", False),
    "general.status_actions": ("Auf der Statusseite Testetikett und „Fortsetzen“ erlauben (true/false)", "bool", False),
    "general.cli_banner": ("Schriftzug und Status bei jedem linprint-Befehl anzeigen (true/false)", "bool", False),
    "system.sd_protect": ("SD-Karte schonen: Logs im Arbeitsspeicher, Statistik seltener speichern (sudo linprint sdcard on|off)", "bool", True),
    "debug.report_email": ("Debugging: Empfänger für „Senden …“ (leer = Support-E-Mail aus „Betreut von“)", "str", False),
    "debug.dev_email": ("Debugging: Adresse des Entwicklers (erscheint unter „Über LinPrint“ und als Option beim Einschalten)", "str", False),
    "debug.send_dev": ("Debugging: Senden an den Entwickler erlauben (true/false, aus beim Beenden des Debugging-Modus)", "bool", False),
    "debug.browser_log": ("Debugging: Browser-Fehler der Weboberfläche mitschreiben (true/false)", "bool", False),
    "debug.relay_url": ("Debugging: Empfangsdienst-URL (https://…, z.B. Google Apps Script) – Senden ohne SMTP", "str", False),
    "debug.relay_token": ("Debugging: geheimer Token für den Empfangsdienst", "str", False),
    "printers.portal_image": ("Etiketten vom Befundportal als Bild drucken statt der mitgeschickten ZPL (true/false)", "bool", False),
    "printers.auto_resume": ("Nach dem Rollenwechsel einen dadurch pausierten Zebra automatisch fortsetzen (true/false)", "bool", False),
    "printers.calibrate_on_roll": ("Nach dem Rollenwechsel einmal kalibrieren, wenn der Zebra beim Schliessen der Klappe nicht selbst misst (true/false)", "bool", False),
    "printers.roll_catalog": ("Andere Rolle eingelegt → passende Formate aus dem Katalog (ZD410/ZD411) vorschlagen (true/false)", "bool", False),
    "label.center": ("Portal-Etikett auf der eingelegten Rolle mittig setzen (true/false)", "bool", False),
    "label.learned_rolls": ("Selbst gelernte Rollenformate (BreitexLänge=Format;…) – nur Masse", "str", False),
    "printers.auto_media": ("Festes Format bei kleinerer eingelegter Rolle automatisch verkleinern und mittig setzen (true/false)", "bool", False),
    "general.api_hint_done": ("Hinweis „Druck-API im Befundportal eintragen“ in der Glocke ausblenden (true/false)", "bool", False),
    "printers.status_check": ("Zebra-Status vor jedem Druck prüfen und im Auftrag vermerken (Papier leer, Deckel offen …)", "bool", False),
    "queue.hold_on_problem": ("Bei Papier leer/Deckel offen/Pause den Auftrag in LinPrint zurückhalten statt an den Drucker senden", "bool", False),
    "jobs.reprint_minutes": ("Druckinhalte so viele Minuten im Arbeitsspeicher halten für „Erneut drucken“ (0 = aus, max. 120)", "int", False),
    "security.api_allow": ("Druck-API nur für diese PCs/Netze, z.B. 192.168.1.0/24, empfang-pc (leer = alle). Pro Login im "
                           "Befundportal lässt sich nur eine Druckdienst-Adresse eintragen – sinnvoll vor allem, wenn die Praxis "
                           "mehrere Logins (Zugangsdaten) im Befundportal hat", "str", False),
    "alerts.webhook_url": ("Benachrichtigung per Webhook (Teams, Slack, Discord, ntfy …)", "str", False),
    "alerts.email_to": ("Benachrichtigung per E-Mail an (mehrere mit Komma)", "str", False),
    "alerts.email_from": ("Absender der E-Mails", "str", False),
    "alerts.smtp_host": ("SMTP-Server", "str", False),
    "alerts.smtp_port": ("SMTP-Port (587 STARTTLS, 465 SSL)", "port", False),
    "alerts.smtp_user": ("SMTP-Benutzer", "str", False),
    "alerts.smtp_password": ("SMTP-Passwort", "str", False),
    "alerts.smtp_starttls": ("STARTTLS verwenden", "bool", False),
    "alerts.after_minutes": ("Störung erst melden, wenn sie so viele Minuten dauert", "int", False),
    "alerts.on_start": ("Meldung, wenn der Dienst startet (z.B. nach Stromausfall)", "bool", False),
    "queue.enabled": ("Druckwarteschlange: Aufträge bei nicht erreichbarem Drucker zurückhalten (true/false)", "bool", False),
    "queue.max_age_minutes": ("Wartende Aufträge nach so vielen Minuten verwerfen (veraltete Etiketten vermeiden)", "int", False),
    "queue.retry_seconds": ("Abstand zwischen zwei Sendeversuchen in Sekunden", "int", False),
    "update.repo": ("GitHub-Repository für Updates (Standard LinPrint/LinPrint, leer = keine Updates)", "str", False),
    "update.check": ("Alle 12 Stunden nach Updates suchen (true/false)", "bool", False),
    "stats.head_warn_km": ("Warnung, wenn der Druckkopf so viele km gedruckt hat (0 = aus; Wert aus dem Datenblatt)", "int", False),
    "diagnose.targets": ("Online-Befundportal(e) und weitere Dienste für „linprint test portal“, kommagetrennt (z.B. https://portal.example.ch)", "str", False),
    "network.bind": ("Lausch-Adresse: '::' = alle (IPv4+IPv6), '127.0.0.1' = nur lokal", "str", True),
    "network.http_enabled": ("HTTP-Ports aktivieren (true/false)", "bool", True),
    "network.https_enabled": ("HTTPS-Ports aktivieren (true/false)", "bool", True),
    "network.api_port_http": ("API-Port HTTP", "port", True),
    "network.api_port_https": ("API-Port HTTPS", "port", True),
    "network.web_port_http": ("Weboberfläche HTTP", "port", True),
    "network.web_port_https": ("Weboberfläche HTTPS", "port", True),
    "network.network_timeout": ("Timeout für Netzwerkdrucker in Sekunden", "int", False),
    "network.web_mode": ("Weboberfläche: on = an, status = nur Statusseite (ohne Login), off = aus/Headless (sudo linprint web on|off)",
                         "choice:on,status,off", True),
    "network.tls_autodetect": ("HTTP und HTTPS auf jedem Port automatisch erkennen (z.B. https://…:33598/)", "bool", True),
    "security.web_login": ("Login für die Weboberfläche verlangen (true/false)", "bool", False),
    "security.web_user": ("Admin-Benutzername (Passwort: linprint passwd)", "str", False),
    "security.session_hours": ("Wie lange ein Login gültig bleibt (Stunden)", "int", False),
    "security.idle_minutes": ("Abmeldung nach so vielen Minuten ohne Bedienung (0 = aus)", "int", False),
    "security.web_redirect_https": ("Weboberfläche von HTTP auf HTTPS umleiten (true/false)", "bool", False),
    "security.cors_origins": ("Erlaubte Browser-Origins für die API, kommagetrennt ('*' = alle)", "str", False),
    "security.api_key": ("Optionales API-Token (Header X-Api-Key); leer = aus", "str", False),
}


def find_root():
    env = os.environ.get("LINPRINT_ROOT")
    if env:
        return env
    here = os.path.dirname(SCRIPT_PATH)
    if os.path.exists(os.path.join(here, "linprint.ini")):
        return here
    return DEFAULT_ROOT if os.path.isdir(DEFAULT_ROOT) else here


def _int(v, d=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


class Config:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.ini_path = os.path.join(self.root, "linprint.ini")
        self.lock = threading.RLock()
        self._mtime = 0
        self.load()

    config_dir = property(lambda s: os.path.join(s.root, "config"))
    @property
    def log_dir(self):
        # SD-Karten-Schutz: Logs im Arbeitsspeicher (/run ist ein tmpfs, nach Neustart leer)
        return RAM_LOG_DIR if self.getbool("system", "sd_protect") else os.path.join(self.root, "logs")

    log_file = property(lambda s: os.path.join(s.log_dir, "linprint.log"))
    printer_conf = property(lambda s: os.path.join(s.root, "config", "printer.conf"))
    cert_file = property(lambda s: os.path.join(s.root, "config", "https", "server.crt"))
    key_file = property(lambda s: os.path.join(s.root, "config", "https", "server.key"))

    def load(self):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        cp.read_dict(DEFAULTS)
        self.migrated = []
        if os.path.exists(self.ini_path):
            cp.read(self.ini_path, encoding="utf-8")
            self._mtime = os.path.getmtime(self.ini_path)
            raw = configparser.ConfigParser(interpolation=None)
            raw.optionxform = str
            try:
                raw.read(self.ini_path, encoding="utf-8")
            except configparser.Error:
                raw = None
            if raw is not None and not raw.has_option("general", "config_version"):
                # Installation von vor 2.0.2: geänderte Standardwerte nicht stillschweigend übernehmen
                for (sec, key), val in LEGACY_DEFAULTS.items():
                    if not raw.has_option(sec, key):
                        cp.set(sec, key, val)
                        self.migrated.append(f"{sec}.{key}={val} (bisheriges Verhalten)")
                for (sec, key), (val, why) in CHANGED_ON_UPDATE.items():
                    cp.set(sec, key, val)
                    self.migrated.append(f"{sec}.{key}={val}: {why}")
                if not raw.has_option("cups", "enabled"):   # wer CUPS schon nutzt, behält es
                    use = shutil.which("lpstat") is not None
                    cp.set("cups", "enabled", "true" if use else "false")
                    if use:
                        self.migrated.append("cups.enabled=true (CUPS war schon installiert)")
                cp.set("general", "config_version", "2")
            if raw is not None and _int(raw.get("general", "config_version", fallback="0")) < 3:
                # 2.0.3: alle Überwachungs-Schalter standardmässig aus – nichts geht ohne bewusstes Einschalten nach aussen
                for k in ("ninjaone", "action1", "checkmk", "kuma"):
                    if cp.get("rmm", k, fallback="false") == "true":
                        cp.set("rmm", k, "false")
                        self.migrated.append(f"rmm.{k}=false (2.0.3: Überwachung standardmässig aus – bei Bedarf wieder einschalten)")
                cp.set("general", "config_version", "3")
        if not cp.get("general", "rootdir"):
            cp.set("general", "rootdir", self.root)
        with self.lock:
            self.cp = cp

    def reload_if_changed(self):
        try:
            m = os.path.getmtime(self.ini_path)
        except OSError:
            return
        if m == self._mtime:
            return
        old_net = dict(self.cp.items("network"))
        self.load()
        log.info("Konfiguration neu geladen")
        logging.getLogger().setLevel(logging.DEBUG if self.getbool("features", "debug_mode")      # Debugging-Modus: ausführlicheres Log
                                     else getattr(logging, self.get("logging", "level", "INFO").upper(), logging.INFO))
        if dict(self.cp.items("network")) != old_net:
            log.warning("Netzwerk-/Port-Einstellungen geändert – wirksam nach: sudo systemctl restart linprint")

    def save(self):
        with self.lock:
            os.makedirs(self.root, exist_ok=True)
            tmp = self.ini_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                self.cp.write(f)
            os.chmod(tmp, 0o640)
            os.replace(tmp, self.ini_path)
            own(self.ini_path)
            self._mtime = os.path.getmtime(self.ini_path)

    def get(self, section, key, fallback=None):
        with self.lock:
            return self.cp.get(section, key, fallback=fallback)

    def getint(self, section, key):
        return int(self.get(section, key))

    def getbool(self, section, key):
        return str(self.get(section, key, "false")).strip().lower() in ("1", "true", "yes", "on", "ja")

    def set(self, section, key, value):
        with self.lock:
            if not self.cp.has_section(section):
                self.cp.add_section(section)
            self.cp.set(section, key, str(value))

    def session_secret(self):
        s = self.get("security", "session_secret", "")
        if not s:
            s = secrets.token_hex(32)
            self.set("security", "session_secret", s)
            try:
                self.save()
            except OSError:
                pass
        return s

    def manual_printers(self):
        try:
            with open(self.printer_conf, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return []
        except Exception as e:
            log.error("printer.conf konnte nicht gelesen werden: %s", e)
            return []
        out = []
        for p in data if isinstance(data, list) else []:
            if isinstance(p, dict) and p.get("name"):
                p.setdefault("conn", "usb" if p.get("device") else "network")
                p.setdefault("port", "9100")
                p.setdefault("language", "zpl")
                p.setdefault("dpi", 203)
                out.append(p)
        return out

    def save_manual_printers(self, printers):
        with self.lock:
            os.makedirs(self.config_dir, exist_ok=True)
            tmp = self.printer_conf + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(printers, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.printer_conf)
            own(self.printer_conf)


def log_lines(cfg, limit=None):
    """2.0.5: Systemlog über alle Tage in zeitlicher Reihenfolge (älteste oben, neueste unten).
    Rotierte Dateien heissen linprint.log.JJJJ-MM-TT; Folgezeilen ohne Zeitstempel bleiben bei ihrer Meldung."""
    files = sorted(glob.glob(cfg.log_file + ".*")) + [cfg.log_file]
    entries, seq = [], 0
    for f in files:
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    ln = ln.rstrip("\n")
                    if re.match(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", ln) or not entries:
                        entries.append([ln[:23], seq, [ln]])
                        seq += 1
                    else:
                        entries[-1][2].append(ln)
        except OSError:
            pass
    entries.sort(key=lambda e: (e[0], e[1]))
    out = [ln for e in entries for ln in e[2]]
    return out[-limit:] if limit else out


def ensure_layout(cfg):
    for d in (cfg.root, cfg.config_dir, cfg.log_dir,
              os.path.join(cfg.config_dir, "https"), os.path.join(cfg.config_dir, "i18n")):
        os.makedirs(d, exist_ok=True)
    if not os.path.exists(cfg.ini_path):
        cfg.set("general", "rootdir", cfg.root)
        cfg.save()
    if not os.path.exists(cfg.printer_conf):
        cfg.save_manual_printers([])


def setup_logging(cfg, console=False, level=None):
    level_name = (level or cfg.get("logging", "level", "INFO")).upper()
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(getattr(logging, level_name, logging.INFO))
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    try:
        os.makedirs(cfg.log_dir, exist_ok=True)
        fh = logging.handlers.TimedRotatingFileHandler(
            cfg.log_file, when="midnight",
            backupCount=max(1, cfg.getint("logging", "retention_days")), encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
        own(cfg.log_file)
    except Exception as e:
        if console or os.environ.get("INVOCATION_ID"):
            print(f"Warnung: Logdatei nicht beschreibbar ({e})", file=sys.stderr)
        console = console or bool(os.environ.get("INVOCATION_ID"))
    if console or os.environ.get("INVOCATION_ID"):
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(logging.Formatter("%(levelname)s %(message)s") if os.environ.get("INVOCATION_ID") else fmt)
        root.addHandler(sh)



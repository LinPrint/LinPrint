#@plattform boot_system.py
SHELL_EQUIV = {
    "/ui/api/users/add": "user add", "/ui/api/users/save": "user role", "/ui/api/users/password": "user password", "/ui/api/users/2fa_reset": "user 2fa reset",
    "/ui/api/users/lock": "user lock|unlock", "/ui/api/users/delete": "user delete", "/ui/api/factory_reset": "reset --factory",
    "/ui/api/account": "passwd", "/ui/api/alerts": "config set alerts.…", "/ui/api/backup": "backup create",
    "/ui/api/restore": "backup restore", "/ui/api/branding": "logo · config set general.site_name",
    "/ui/api/capture": "capture", "/ui/api/cert/ca": "cert ca · cert self", "/ui/api/cups/add": "add-cups",
    "/ui/api/cups/delete": "remove-printer", "/ui/api/cups/install": "cups on", "/ui/api/cups/remove": "cups off --purge", "/ui/api/reset": "reset", "/ui/api/defaults": "default",
    "/ui/api/features": "feature", "/ui/api/odometer": "zebra counter-clean|counter-head", "/ui/api/stats/reset": "reset --config --stats", "/ui/api/praxis": "praxis",
    "/ui/api/printers/add": "add-printer", "/ui/api/printers/delete": "remove-printer", "/ui/api/printers/rename": "rename-printer", "/ui/api/printers/address": "printer set-ip", "/ui/api/mail/test": "mail test", "/ui/api/ticket/settings": "config set ticket.email", "/ui/api/printers/label": "printer label", "/ui/api/queue": "queue",
    "/ui/api/debug/send": "debugging send", "/ui/api/debug/preview": "debugging preview", "/ui/api/debug/settings": "debugging browser|send-dev|to",
    "/ui/api/debug/browser": "debugging browser",
    "/ui/api/maintenance": "maintenance set", "/ui/api/maintenance/run": "maintenance run",
    "/ui/api/ports": "port set",
    "/ui/api/rmm": "config set rmm.…", "/ui/api/security": "config set security.… · net", "/ui/api/security/dhcp_ack": "security dhcp-ok",
    "/ui/api/security/harden": "security harden|unharden", "/ui/api/stations/delete": "station remove",
    "/ui/api/stations/fallback": "config set printers.unknown_fallback", "/ui/api/stations/save": "station add",
    "/ui/api/statuspage": "notice · config set status.…", "/ui/api/update": "update · downgrade", "/ui/api/update/channel": "update --channel",
    "/ui/api/zebra/action": "zebra", "/ui/api/zebra/send": "zebra send", "/ui/api/zebra/settings": "zebra settings",
    "/ui/api/pcs": "pc", "/ui/api/netz": "net set", "/ui/api/netz/confirm": "net confirm", "/ui/api/ticket": "ticket",
    "/ui/api/restart": "restart · reboot",
    "/ui/api/relay": "mail relay URL|off", "/ui/api/relay/test": "mail relay-test",
}



def handbook_path(cfg):
    """Praxis-Handbuch (PDF): im Installationsordner (docs/) oder neben dem Programm."""
    for d in (os.path.join(cfg.root, "docs"), os.path.join(os.path.dirname(SCRIPT_PATH), "docs")):
        try:
            for n in sorted(os.listdir(d), reverse=True):
                if n.startswith("LinPrint_Praxis-Handbuch") and n.endswith(".pdf"):
                    return os.path.join(d, n)
        except OSError:
            continue
    return ""


#@plattform netz_uebersicht.py
class Alerts:
    def __init__(self):
        self.since = {}      # Drucker -> (Zeit, Problemtext)
        self.alerted = set()
        self.last = []       # zuletzt gesendete Meldungen (für die Weboberfläche)

    @staticmethod
    def configured(cfg):
        return bool(cfg.get("alerts", "webhook_url") or (cfg.get("alerts", "email_to") and cfg.get("alerts", "smtp_host")))

    def send(self, cfg, title, text):
        host = socket.gethostname()
        errors = []
        url = cfg.get("alerts", "webhook_url", "").strip()
        if url:
            try:
                if "ntfy" in url:
                    req = urllib.request.Request(url, data=text.encode(), headers={"Title": f"LinPrint {host}: {title}"})
                else:
                    body = json.dumps({"title": f"LinPrint {host}: {title}", "text": f"**LinPrint {host}** – {title}\n\n{text}",
                                       "content": f"**LinPrint {host}** – {title}\n{text}", "host": host,
                                       "event": title}).encode()
                    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    r.read(1000)
            except Exception as e:
                errors.append(f"Webhook: {e}")
        to = cfg.get("alerts", "email_to", "").strip()
        if to and cfg.get("alerts", "smtp_host"):
            try:
                send_mail(cfg, to, f"[LinPrint {host}] {title}", f"{text}\n\n-- \nLinPrint {VERSION} auf {host}")
            except Exception as e:
                errors.append(f"E-Mail: {e}")
        self.last.insert(0, {"time": datetime.datetime.now().isoformat(timespec="seconds"), "title": title,
                             "error": "; ".join(errors)})
        del self.last[20:]
        if errors:
            log.warning("Benachrichtigung '%s' fehlgeschlagen: %s", title, "; ".join(errors))
            raise PrintError("; ".join(errors))
        log.info("Benachrichtigung gesendet: %s", title)

    def safe_send(self, cfg, title, text):
        if not self.configured(cfg):
            return
        threading.Thread(target=lambda: self._try(cfg, title, text), daemon=True).start()

    def _try(self, cfg, title, text):
        try:
            self.send(cfg, title, text)
        except PrintError:
            pass

    def check(self, cfg, printers):
        """Wird alle 30 s aufgerufen. Meldet Störungen, die länger als alerts.after_minutes dauern."""
        if not self.configured(cfg):
            return
        limit = int(cfg.get("alerts", "after_minutes", "10") or 10) * 60
        now = time.time()
        current = {}
        for p in printers:
            if p.get("status") in ("Unreachable", "Warning", "Disabled"):
                current[p["name"]] = p.get("status_text") or p.get("status")
        for name, text in current.items():
            start, _ = self.since.get(name, (now, text))
            self.since[name] = (start, text)
            if now - start >= limit and name not in self.alerted:
                self.alerted.add(name)
                self.safe_send(cfg, f"Störung: {name}", f"Drucker {name}: {text} – seit {int((now - start) // 60)} Minuten.")
        for name in list(self.since):
            if name not in current:
                start, text = self.since.pop(name)
                if name in self.alerted:
                    self.alerted.discard(name)
                    self.safe_send(cfg, f"Wieder bereit: {name}",
                                   f"Drucker {name} ist wieder bereit (Störung „{text}“ dauerte {int((now - start) // 60)} Minuten).")


ALERTS = Alerts()



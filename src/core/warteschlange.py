# --------------------------------------------------------------------------
# Druckwarteschlange
# --------------------------------------------------------------------------

class PrintQueue:
    """Hält Aufträge zurück, wenn ein Drucker nicht erreichbar ist, und sendet sie automatisch erneut.
    Druckinhalte liegen nur im Arbeitsspeicher (nie auf der Speicherkarte)."""

    MAX_ITEMS = 500

    def __init__(self):
        self.lock = threading.Lock()
        self.items = []
        self.wake = threading.Event()
        self.active = False
        self.cfg = None

    @staticmethod
    def retry_seconds(cfg):
        return max(3, int(cfg.get("queue", "retry_seconds", "10") or 10))

    def enabled(self, cfg):
        return self.active and cfg.getbool("queue", "enabled")

    def pending_for(self, printer):
        with self.lock:
            return any(i["printer"] == printer for i in self.items)

    def __len__(self):
        with self.lock:
            return len(self.items)

    def add(self, cfg, job, data, kind, copies, title, error=""):
        with self.lock:
            if len(self.items) >= self.MAX_ITEMS:
                raise PrintError("Warteschlange ist voll")
            self.items.append({"job": job, "printer": job["printer"], "data": data, "kind": kind, "copies": copies,
                               "title": title, "created": time.time(), "attempts": 1 if error else 0,
                               "next": time.time() + (self.retry_seconds(cfg) if error else 0), "error": error})
        self.wake.set()

    def snapshot(self):
        now = time.time()
        with self.lock:
            return [{"id": i["job"]["id"], "printer": i["printer"], "type": i["kind"], "copies": i["copies"],
                     "created": datetime.datetime.fromtimestamp(i["created"]).isoformat(timespec="seconds"),
                     "age": int(now - i["created"]), "attempts": i["attempts"], "error": i["error"],
                     "source": i["job"].get("source", ""), "station": i["job"].get("station", "")} for i in self.items]

    def _find(self, jid):
        for i in self.items:
            if i["job"]["id"] == jid:
                return i
        raise ValueError("Auftrag nicht (mehr) in der Warteschlange")

    def delete(self, jid):
        with self.lock:
            it = self._find(jid)
            self.items.remove(it)
        it["job"].update(status="deleted", message="aus der Warteschlange gelöscht")
        log.info("Druckjob %s aus der Warteschlange gelöscht", jid)

    def clear(self):
        with self.lock:
            items, self.items = self.items, []
        for it in items:
            it["job"].update(status="deleted", message="Warteschlange geleert")
        log.info("Warteschlange geleert (%d Aufträge)", len(items))
        return len(items)

    def retry(self, jid=None):
        with self.lock:
            for i in self.items:
                if jid is None or i["job"]["id"] == jid:
                    i["next"] = 0
        self.wake.set()

    def redirect(self, cfg, jid, printer):
        if printer not in {p["name"] for p in all_printers(cfg, check=False)}:
            raise ValueError(f"Drucker '{printer}' ist nicht eingerichtet")
        with self.lock:
            it = self._find(jid)
            it["printer"] = it["job"]["printer"] = printer
            it["next"] = 0
        log.info("Druckjob %s umgeleitet an %s", jid, printer)
        self.wake.set()

    def _finish(self, it, status, message):
        with self.lock:
            if it in self.items:
                self.items.remove(it)
        it["data"] = None
        it["job"].update(status=status, message=message)
        if status != "deleted" and self.cfg:
            _print_audit(self.cfg, it["job"], None, "SUCCESS" if status == "ok" else "ERROR",
                         "" if status == "ok" else message)

    def run(self, cfg, stop):
        self.cfg = cfg
        self.active = True
        while not stop.is_set():
            self.wake.wait(2)
            self.wake.clear()
            now, max_age = time.time(), int(cfg.get("queue", "max_age_minutes", "30") or 30) * 60
            with self.lock:
                items = list(self.items)
            blocked = set()  # Reihenfolge je Drucker einhalten
            for it in items:
                if stop.is_set():
                    break
                pr = it["printer"]
                if now - it["created"] > max_age:
                    self._finish(it, "expired", f"verworfen: Drucker war {max_age // 60} Min. nicht erreichbar")
                    log.warning("Druckjob %s für %s abgelaufen und verworfen", it["job"]["id"], pr)
                    ALERTS.safe_send(cfg, f"Auftrag verworfen: {pr}",
                                     f"Ein Druckauftrag für {pr} wurde verworfen, weil der Drucker {max_age // 60} Minuten "
                                     f"nicht bereit war. Bitte am Arbeitsplatz erneut drucken.")
                    continue
                if pr in blocked or it["next"] > now:
                    blocked.add(pr)
                    continue
                try:
                    msg, labels, warning = _deliver(cfg, pr, it["data"], it["kind"], it["copies"], it["title"])
                except RetryableError as e:
                    it["attempts"] += 1
                    it["error"] = str(e)
                    it["next"] = time.time() + self.retry_seconds(cfg)
                    blocked.add(pr)
                    continue
                except Exception as e:
                    self._finish(it, "error", f"Fehler beim erneuten Senden: {e}")
                    log.error("Druckjob %s: %s", it["job"]["id"], e)
                    continue
                n = it["attempts"]
                REPRINT.put(cfg, it["job"], it["data"], it["kind"], it["copies"], it["title"])
                it["job"]["warning"] = warning
                self._finish(it, "ok", (f"nachgedruckt nach {n} Fehlversuch(en) – " if n else "aus der Warteschlange gedruckt – ") + msg)
                STATS.add(pr, labels, unit=count_unit(cfg, pr, it["kind"]))
                log.info("Druckjob %s aus der Warteschlange gedruckt (%s)", it["job"]["id"], pr)
        self.active = False


QUEUE = PrintQueue()



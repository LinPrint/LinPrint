# --------------------------------------------------------------------------
# Statistik
# --------------------------------------------------------------------------

class Stats:
    """Gedruckte Etiketten pro Drucker und Tag (stats.json, max. 800 Tage)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.data = {"days": {}}
        self.path = None
        self.dirty = False

    def load(self, cfg, writable=False):
        p = os.path.join(cfg.root, "stats.json")
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("days"), dict):
                self.data = d
        except (OSError, ValueError):
            pass
        self.path = p if writable else None
        return self

    def unit(self, printer):
        """'labels' (Etiketten) oder 'pages' (Seiten auf Büro-/Dokumentdruckern) – getrennt gezählt."""
        return self.data.get("units", {}).get(printer, "labels")

    def add(self, printer, labels, jobs=1, client=None, unit="labels"):
        """client: {"ip", "station", "agent", "origin", "user", "source"} – Endpunkt, der gedruckt hat.
        unit: 'labels' oder 'pages' – die Anzahl steht immer in 'labels', die Einheit pro Drucker in data['units']."""
        now = datetime.datetime.now()
        day = now.date().isoformat()
        with self.lock:
            units = self.data.setdefault("units", {})
            if unit == "pages":
                units[printer] = "pages"
            else:
                units.pop(printer, None)
            e = self.data["days"].setdefault(day, {}).setdefault(printer, {"jobs": 0, "labels": 0})
            e["jobs"] += jobs
            e["labels"] += labels
            self.data.setdefault("since", day)
            if unit != "pages":  # Stosszeiten nur für Etiketten
                hours = self.data.setdefault("hours", {}).setdefault(day, [0] * 24)
                hours[now.hour] += labels
            if client is not None:
                key = client.get("ip") or f"({client.get('source') or 'lokal'})"
                c = self.data.setdefault("cdays", {}).setdefault(day, {}).setdefault(key, {}).setdefault(printer, [0, 0])
                c[0] += jobs
                c[1] += labels
                meta = self.data.setdefault("clients", {}).setdefault(key, {"first": now.isoformat(timespec="seconds")})
                meta.update({k: str(v)[:160] for k, v in client.items() if v and k != "ip"})
                fam = re.sub(r" \d+", "", ua_info(client.get("agent", ""))) if client.get("agent") else ""
                if fam:  # Etiketten pro Browser/Programm (ein PC kann mehrere nutzen)
                    b = meta.setdefault("browsers", {})
                    b[fam] = b.get(fam, 0) + labels
                meta.update(last=now.isoformat(timespec="seconds"), last_printer=printer)
            self.dirty = True

    def set_host(self, key, host):
        with self.lock:
            m = self.data.get("clients", {}).get(key)
            if m is not None and host and m.get("host") != host:
                m["host"] = host
                self.dirty = True

    def flush(self):
        if not (self.path and self.dirty):
            return
        with self.lock:
            days = self.data["days"]
            for d in sorted(days)[:-800]:
                days.pop(d, None)
            for key, keep in (("cdays", 400), ("hours", 90)):
                part = self.data.get(key, {})
                for d in sorted(part)[:-keep]:
                    part.pop(d, None)
            clients = self.data.get("clients", {})
            if len(clients) > 1000:  # selten gesehene Endpunkte zuerst entfernen
                for k in sorted(clients, key=lambda k: clients[k].get("last", ""))[:-1000]:
                    clients.pop(k, None)
            blob = json.dumps(self.data, ensure_ascii=False)
            self.dirty = False
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(blob)
            os.replace(tmp, self.path)
            own(self.path)
        except OSError as e:
            log.warning("Statistik konnte nicht gespeichert werden: %s", e)

    def summary(self, names=None):
        today = datetime.date.today()
        with self.lock:
            days = json.loads(json.dumps(self.data["days"]))
        printers = set(names or [])
        for d in days.values():
            printers |= set(d)
        out = []
        for name in sorted(printers, key=str.lower):
            def total(n):
                return sum(days.get((today - datetime.timedelta(days=i)).isoformat(), {}).get(name, {}).get("labels", 0)
                           for i in range(n))
            series = [days.get((today - datetime.timedelta(days=i)).isoformat(), {}).get(name, {}).get("labels", 0)
                      for i in range(13, -1, -1)]
            out.append({"name": name, "today": total(1), "week": total(7), "month": total(30), "unit": self.unit(name),
                        "total": sum(v.get(name, {}).get("labels", 0) for v in days.values()), "series": series})
        return {"since": self.data.get("since"), "printers": out}

    def clients_summary(self, printer=None, days=None, cfg=None):
        """Etiketten pro Endpunkt (PC/IP): heute, 7/30 Tage, gesamt, je Drucker. printer: nur dieser Drucker."""
        today = datetime.date.today()
        with self.lock:
            cdays = json.loads(json.dumps(self.data.get("cdays", {})))
            meta = json.loads(json.dumps(self.data.get("clients", {})))
        def window(n):
            return {(today - datetime.timedelta(days=i)).isoformat() for i in range(n)}
        win = {1: window(1), 7: window(7), 30: window(30)}
        out = {}
        for d, per in cdays.items():
            for key, prn in per.items():
                for name, (jobs, labels) in prn.items():
                    if printer and name != printer:
                        continue
                    e = out.setdefault(key, {"key": key, "today": 0, "week": 0, "month": 0, "total": 0, "jobs": 0,
                                             "jobs_period": 0, "labels_period": 0, "pages_period": 0, "printers": {}})
                    if self.unit(name) == "pages":  # Seiten getrennt von Etiketten
                        if days is None or d in win.get(days, window(days)):
                            e["pages_period"] += labels
                            e["jobs_period"] += jobs
                        continue
                    e["total"] += labels
                    e["jobs"] += jobs
                    for n, k in ((1, "today"), (7, "week"), (30, "month")):
                        if d in win[n]:
                            e[k] += labels
                    if days is None or d in win.get(days, window(days)):
                        e["labels_period"] += labels
                        e["jobs_period"] += jobs
                        e["printers"][name] = e["printers"].get(name, 0) + labels
        rows = []
        for key, e in out.items():
            m = meta.get(key, {})
            ip = key if not key.startswith("(") else ""
            st = match_station(cfg, ip) if (cfg and ip) else None
            e.update(ip=ip, host=m.get("host", "") or (ptr_name(ip) if ip else ""), browser=ua_info(m.get("agent", "")),
                     agent=m.get("agent", ""), origin=m.get("origin", ""), user=m.get("user", ""),
                     station=(st["name"] if st else m.get("station", "")), source=m.get("source", ""),
                     first=m.get("first", ""), last=m.get("last", ""), last_printer=m.get("last_printer", ""),
                     browsers=m.get("browsers", {}))
            if days is None or e["labels_period"] or e["jobs_period"]:
                rows.append(e)
        rows.sort(key=lambda r: (-(r["labels_period"] if days else r["total"]), r["key"]))
        return rows

    def hours_summary(self, days=30):
        """Etiketten pro Stunde (0–23) und pro Wochentag (Mo–So) der letzten n Tage."""
        today = datetime.date.today()
        keep = {(today - datetime.timedelta(days=i)).isoformat() for i in range(days)}
        hours, weekdays = [0] * 24, [0] * 7
        with self.lock:
            for d, h in self.data.get("hours", {}).items():
                if d in keep and isinstance(h, list):
                    for i, v in enumerate(h[:24]):
                        hours[i] += v
            for d, per in self.data.get("days", {}).items():
                if d in keep:
                    try:
                        weekdays[datetime.date.fromisoformat(d).weekday()] += sum(
                            v.get("labels", 0) for k, v in per.items() if self.unit(k) != "pages")
                    except ValueError:
                        pass
        return {"hours": hours, "weekdays": weekdays, "days": days}

    def today_total(self, unit="labels"):
        day = datetime.date.today().isoformat()
        with self.lock:
            return sum(v.get("labels", 0) for k, v in self.data["days"].get(day, {}).items() if self.unit(k) == unit)

    def today_by_printer(self):
        day = datetime.date.today().isoformat()
        with self.lock:
            return {k: v.get("labels", 0) for k, v in self.data["days"].get(day, {}).items()}

    # 2.0.9: Gesamtzahl, Vergleich mit gestern, Zurücksetzen und Export (Statistik unter Diagnose)
    def day_total(self, day, unit="labels"):
        with self.lock:
            return sum(v.get("labels", 0) for k, v in self.data["days"].get(day, {}).items() if self.unit(k) == unit)

    def all_time_total(self, unit="labels"):
        with self.lock:
            return sum(v.get("labels", 0) for per in self.data["days"].values() for k, v in per.items()
                       if self.unit(k) == unit)

    def yesterday_share(self, now=None):
        """Anteil von gestern, der bis zur gleichen Uhrzeit gedruckt war (0–1) – aus den Stosszeiten von gestern.
        2.0.9: sonst zeigte die Übersicht morgens immer „-90 % vs. gestern“ (heute bis jetzt gegen gestern ganz)."""
        now = now or datetime.datetime.now()
        y = (now.date() - datetime.timedelta(days=1)).isoformat()
        with self.lock:
            h = list(self.data.get("hours", {}).get(y) or [])
        if len(h) >= 24 and sum(h):
            return min(1.0, (sum(h[:now.hour]) + h[now.hour] * now.minute / 60) / sum(h))
        return min(1.0, max(0.0, (now.hour + now.minute / 60 - 7) / 11))   # ohne Stunden: Praxistag 7–18 Uhr

    def compare_yesterday(self):
        """Heute bis jetzt gegen gestern bis zur gleichen Uhrzeit: {today, yesterday, yesterday_full, pct}."""
        t = datetime.date.today()
        today, full = self.day_total(t.isoformat()), self.day_total((t - datetime.timedelta(days=1)).isoformat())
        yday = round(full * self.yesterday_share())
        return {"today": today, "yesterday": yday, "yesterday_full": full,
                "pct": round((today - yday) * 100 / yday) if yday else None}

    def reset(self):
        """Alle Zählerstände von LinPrint löschen (die Zähler im Zebra bleiben)."""
        with self.lock:
            self.data = {"days": {}, "since": datetime.date.today().isoformat(), "reset": time.strftime("%Y-%m-%d %H:%M")}
            self.dirty = True
        self.flush()


STATS = Stats()

ODOMETER = {}  # Druckername -> Zählerstände des Zebra
ODO_VARS = ["odometer.headnew", "odometer.headclean", "odometer.total_print_length", "odometer.total_label_count"]


def _cm(v):
    m = re.search(r"(\d+)\s*CENTIMETERS", v or "", re.I)
    return int(m.group(1)) if m else None


def read_odometer(p):
    with PRINTER_LOCKS[p["name"]]:
        with Link(p, timeout=3) as link:
            v = zebra_getvars(link, ODO_VARS)
    if not any(v.values()):
        return None
    labels = v.get("odometer.total_label_count", "").strip()
    return {"head_new_cm": _cm(v.get("odometer.headnew")), "head_clean_cm": _cm(v.get("odometer.headclean")),
            "total_cm": _cm(v.get("odometer.total_print_length")),
            "labels": int(labels) if labels.isdigit() else None,
            "time": datetime.datetime.now().isoformat(timespec="seconds")}


def refresh_odometers(cfg, names=None):
    for p in cfg.manual_printers():
        if p.get("language") != "zpl" or (names and p["name"] not in names):
            continue
        try:
            o = read_odometer(p)
            if o:
                ODOMETER[p["name"]] = o
        except Exception as e:
            log.debug("Zähler von %s nicht lesbar: %s", p["name"], e)



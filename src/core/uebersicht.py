# --------------------------------------------------------------------------
# 2.0.5: Übersicht – Gerät, Netzwerk, Aktivität, Praxis und Erreichbarkeit der letzten 24 Stunden
# --------------------------------------------------------------------------
class Reach:
    """Erreichbarkeit in 15-Minuten-Feldern (96 = 24 h): 0 erreichbar, 1 langsam/Problem, 2 nicht erreichbar.
    Nutzt die ohnehin laufende Druckerprüfung (alle 30 s) – keine zusätzliche Last."""
    SLOT = 900

    def __init__(self):
        self.data, self.lock, self.path = {}, threading.Lock(), None

    def load(self, cfg):
        self.path = os.path.join(cfg.root, "reach.json")
        d = _jread(self.path, {})
        if isinstance(d, dict):
            self.data = {k: {int(s): v for s, v in b.items()} for k, b in d.items() if isinstance(b, dict)}

    def note(self, key, level):
        slot = int(time.time() // self.SLOT)
        with self.lock:
            b = self.data.setdefault(key, {})
            b[slot] = max(b.get(slot, 0), level)
            for s in [s for s in b if s <= slot - 96]:
                del b[s]

    def printers(self, printers):
        for p in printers or []:
            st, txt = str(p.get("status", "")), str(p.get("status_text", "")).lower()
            self.note(p["name"], 2 if "nicht erreichbar" in txt or st == "down" else 1 if st in ("warn", "error", "bad") else 0)

    def flush(self):
        if not self.path:
            return
        with self.lock:
            data = {k: {str(s): v for s, v in b.items()} for k, b in self.data.items()}
        try:
            _jwrite(self.path, data)
        except OSError:
            pass

    def series(self):
        now = int(time.time() // self.SLOT)
        with self.lock:
            return {k: [b.get(s, -1) for s in range(now - 95, now + 1)] for k, b in self.data.items()}


REACH = Reach()
SERVICE_START = [0.0]


def reach_gateway():
    gw = gateway_ip()
    if not gw:
        return
    try:
        t0 = time.time()
        ok_ = subprocess.run(["ping", "-c", "1", "-W", "2", gw], capture_output=True, timeout=5).returncode == 0
        REACH.note("__gateway", 0 if ok_ and time.time() - t0 < 1.0 else 1 if ok_ else 2)
    except (OSError, subprocess.SubprocessError):
        pass


def overview_info(cfg):
    """Kurzinfos für die vier Karten der Übersicht (keine Patientendaten)."""
    rd = lambda p: _read(p).strip()
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?', _read("/etc/os-release"), re.M))
    model = rd("/proc/device-tree/model").strip("\x00") or platform.machine()
    ip = primary_ip() or ""
    iface, mac = "", ""
    for line in _read("/proc/net/route").splitlines()[1:]:
        f = line.split()
        if len(f) > 2 and f[1] == "00000000":
            iface = f[0]
            break
    if iface:
        mac = rd(f"/sys/class/net/{iface}/address")
    temp = None
    try:
        temp = round(int(rd("/sys/class/thermal/thermal_zone0/temp")) / 1000)
    except ValueError:
        pass
    mem = dict(re.findall(r"^(\w+):\s+(\d+)", _read("/proc/meminfo"), re.M))
    free = round(int(mem["MemAvailable"]) * 100 / int(mem["MemTotal"])) if mem.get("MemTotal") and mem.get("MemAvailable") else None
    dns = re.findall(r"^nameserver\s+(\S+)", _read("/etc/resolv.conf"), re.M)
    try:
        boot = time.time() - float(_read("/proc/uptime").split()[0])
    except (ValueError, IndexError):
        boot = None
    with JOBS_LOCK:
        lastjob = next(iter(JOBS), None)
    last_login = next((e for e in read_audit(cfg, "AUTH", 20) if e.get("action") == "LOGIN" and e.get("status") == "SUCCESS"), None)
    hist = update_history(cfg)
    installed = None
    for path in (os.path.join(cfg.config_dir, "https", "server.crt"), cfg.ini_path):
        if os.path.exists(path):
            installed = min(installed or 9e18, os.path.getmtime(path))
    static = None
    try:
        con = nm_connection(default_route()[0]) if shutil.which("nmcli") else None
        static = (nm_get(con) or {}).get("ipv4.method") == "manual" if con else None
    except Exception:
        pass
    hours = []
    d = STATS.data.get("hours", {})
    now = datetime.datetime.now()
    for i in range(23, -1, -1):
        t = now - datetime.timedelta(hours=i)
        hours.append((d.get(t.date().isoformat()) or [0] * 24)[t.hour])
    return {
        "device": {"host": socket.gethostname(), "model": model, "os": osr.get("PRETTY_NAME", platform.system()),
                   "system": (lambda o: f"{o['name']} {o['version']}".strip() + (f" · {o['hardware']}" if o["hardware"] else ""))(os_info()),
                   "version": VERSION, "mac": mac, "iface": iface, "temp": temp, "mem_free": free,
                   "activity": service_activity(cfg),   # 2.0.9 (Punkt 115)
                   "ports": {k: cfg.get("network", k) for k in ("api_port_http", "api_port_https", "web_port_http", "web_port_https")}},
        "network": {"ip": ip, "static": static, "gateway": gateway_ip(), "dns": dns[:3],
                    "http": cfg.getbool("network", "http_enabled"), "https": cfg.getbool("network", "https_enabled")},
        "activity": {"service_since": SERVICE_START[0] or None, "boot": boot,
                     "last_print": {"time": lastjob["time"], "who": lastjob.get("station") or lastjob.get("client") or ""} if lastjob else None,
                     "last_login": {"time": last_login.get("created_at"), "user": last_login.get("username")} if last_login else None,
                     "installed": installed, "last_update": hist[-1] if hist else None,
                     "maint_next": (lambda n: n.isoformat(timespec="minutes") if n else "")(maint_next(cfg)),
                     "maint_last": (lambda: json.load(open(os.path.join(cfg.root, "maintenance.json"), encoding="utf-8"))
                                    if os.path.exists(os.path.join(cfg.root, "maintenance.json")) else None)()},
        "praxis": {"name": cfg.get("general", "site_name"), "support": cfg.get("status", "support_name"),
                   "email": cfg.get("status", "support_email"), "phone": cfg.get("status", "support_phone"),
                   "website": load_praxis(cfg).get("website", "")},   # 2.0.9 (Punkt 99)
        "reach": REACH.series(), "hours": hours,
    }


def record_update(cfg, frm, to, via, result="ok", note="", user=""):
    """Protokoll „von → nach“: Update-Verlauf (letzte 30) + Audit-Log + Systemlog."""
    entry = {"t": datetime.datetime.now().isoformat(timespec="seconds"), "from": frm, "to": to, "via": via,
             "result": result, "note": note, "user": user}
    try:
        _jwrite(os.path.join(cfg.root, UPDATE_HISTORY), (update_history(cfg) + [entry])[-30:])
    except OSError as e:
        log.debug("Update-Verlauf nicht schreibbar: %s", e)
    label = UPDATE_VIA.get(via, via)
    status = "SUCCESS" if result == "ok" else "ERROR"
    action = "UPDATE_ROLLEDBACK" if result == "rollback" else "UPDATE_INSTALLED"
    log_audit(cfg, user or ("system" if via in ("deb", "auto-rollback") else "cli"), "ADMIN", action,
              {"von": frm, "nach": to, "über": label, **({"hinweis": note} if note else {})}, status)
    (log.warning if result != "ok" else log.info)("Update %s → %s %s%s", frm, to, label,
                                                  "" if result == "ok" else f" – {result}: {note}")
    return entry


def mark_update_pending(cfg, frm, to, via, user=""):
    """Nach dem Austausch der Programmdatei: neue Version muss sich innert UPDATE_MAX_STARTS Starts gesund melden."""
    _jwrite(os.path.join(cfg.root, UPDATE_PENDING), {"from": frm, "to": to, "via": via, "user": user,
                                                       "t": datetime.datetime.now().isoformat(timespec="seconds"),
                                                       "max_starts": UPDATE_MAX_STARTS, "self_starts": 0})


def install_guard(cfg):
    """Wächter-Skript ablegen (wird vom Dienst als ExecStartPre aufgerufen)."""
    path = os.path.join(cfg.root, "linprint-guard.py")
    if _read(path) != GUARD_SRC:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(GUARD_SRC)
        os.chmod(path + ".tmp", 0o755)
        os.replace(path + ".tmp", path)
        own(path)
    return path


def swap_to_backup(cfg):
    """linprint.py.bak wieder aktiv machen (neue Version → linprint.py.failed). True wenn erfolgreich."""
    target = os.path.join(cfg.root, "linprint.py")
    bak = target + ".bak"
    if not os.path.exists(bak):
        return False
    try:
        compile(_read(bak), bak, "exec")
        shutil.copy2(target, target + ".failed")
        shutil.copy2(bak, target + ".tmp")
        os.replace(target + ".tmp", target)
        own(target)
        return True
    except (OSError, SyntaxError, ValueError):
        return False


def post_update_selftest(cfg, ports=()):
    """Kurzer Selbsttest der neuen Version. Liefert eine Liste von Problemen (leer = gesund)."""
    problems = []
    try:
        Config(cfg.root)
    except Exception as e:
        problems.append(f"Einstellungen nicht lesbar: {e}")
    try:
        import sqlite3
        db = os.path.join(cfg.root, "audit.db")
        if os.path.exists(db):
            con = sqlite3.connect(db, timeout=5)
            con.execute("select 1")
            con.close()
    except Exception as e:
        problems.append(f"Audit-Log nicht lesbar: {e}")
    try:
        cfg.manual_printers()
    except Exception as e:
        problems.append(f"Druckerliste nicht lesbar: {e}")
    for host, port in ports:
        if not tcp_reachable(host, port, 3):
            problems.append(f"Port {port} antwortet nicht")
    return problems


def update_startup(cfg, ports=(), wait=8, exit_fn=None):
    """Beim Dienststart: Rollback-Meldung des Wächters übernehmen, Startversuche zählen und nach `wait` Sekunden
    Selbsttest – gesund → Verlauf „ok“, sonst zurück auf die vorherige Version."""
    rolled = _jread(os.path.join(cfg.root, UPDATE_ROLLED))
    if rolled:
        try:
            os.remove(os.path.join(cfg.root, UPDATE_ROLLED))
        except OSError:
            pass
        if not rolled.get("recorded"):
            record_update(cfg, rolled.get("to"), rolled.get("from"), "auto-rollback", "rollback", rolled.get("reason", ""))
        NOTICES.add(f"Update auf {rolled.get('to')} zurückgerollt",
                    f"{rolled.get('reason', '')}. LinPrint läuft wieder mit Version {VERSION}.", "#upd", "warn")
    path = os.path.join(cfg.root, UPDATE_PENDING)
    p = _jread(path)
    if not p:
        return None
    if p.get("to") != VERSION:   # Marker passt nicht zu dieser Version (z.B. Update manuell rückgängig gemacht)
        os.remove(path)
        return None
    p["self_starts"] = int(p.get("self_starts", 0)) + 1
    _jwrite(path, p)
    exit_fn = exit_fn or (lambda: os._exit(1))

    def fail(why):
        if swap_to_backup(cfg):
            try:
                os.remove(path)
            except OSError:
                pass
            record_update(cfg, p.get("to"), p.get("from"), "auto-rollback", "rollback", why)
            _jwrite(os.path.join(cfg.root, UPDATE_ROLLED), {"from": p.get("from"), "to": p.get("to"), "reason": why,
                                                            "recorded": True})
            log.error("Update %s → %s: %s – zurück auf %s", p.get("from"), p.get("to"), why, p.get("from"))
            exit_fn()
            return "rollback"
        log.error("Update %s → %s: %s – kein Zurückrollen möglich (linprint.py.bak fehlt)", p.get("from"), p.get("to"), why)
        return "failed"

    if p["self_starts"] > int(p.get("max_starts", UPDATE_MAX_STARTS)):
        return fail(f"Die neue Version ist nach {p['self_starts'] - 1} Startversuchen nicht gelaufen")

    def check():
        problems = post_update_selftest(cfg, ports)
        if problems:
            return fail("Selbsttest fehlgeschlagen: " + "; ".join(problems))
        try:
            os.remove(path)
        except OSError:
            pass
        record_update(cfg, p.get("from"), VERSION, p.get("via", "shell"), "ok", user=p.get("user", ""))
        return "ok"
    if wait <= 0:
        return check()
    t = threading.Timer(wait, check)
    t.daemon = True
    t.start()
    return "pending"


def queue_risk(cfg):
    """Was bei einem Neustart verloren geht (für Warnungen vor Update/Neustart)."""
    with REPRINT.lock:
        rp = len(REPRINT.items)
    return {"queue": len(QUEUE), "reprint": rp}


def restart_self_later(delay=1.5):
    """Unter systemd: Prozess beenden, systemd startet ihn mit dem neuen Stand neu (Restart=always)."""
    if not os.environ.get("INVOCATION_ID"):
        return False

    def bye():
        STATS.flush()
        os._exit(0)
    threading.Timer(delay, bye).start()
    return True



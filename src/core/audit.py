# --------------------------------------------------------------------------
# Audit-Log (SQLite): Druckaufträge und Admin-Änderungen – nur Metadaten, nie Druckinhalte
# --------------------------------------------------------------------------

AUDIT_LOCK = threading.Lock()
AUDIT_KEEP_DAYS = 365
_SECRET_KEYS = ("password", "passwd", "current", "secret", "token", "api_key", "data", "zpl", "hash", "command")


def audit_path(cfg):
    return os.path.join(cfg.root, "audit.db")


AUDIT_CATEGORIES = ("PRINT", "ADMIN", "AUTH")
_AUDIT_TABLE = """CREATE TABLE IF NOT EXISTS {name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        username TEXT NOT NULL,
        category TEXT NOT NULL CHECK (category IN ('PRINT','ADMIN','AUTH')),
        action TEXT NOT NULL,
        details TEXT NOT NULL DEFAULT '{{}}',
        status TEXT NOT NULL CHECK (status IN ('SUCCESS','ERROR')))"""


def _audit_db(cfg):
    db = sqlite3.connect(audit_path(cfg), timeout=5)
    db.execute(_AUDIT_TABLE.format(name="audit_logs"))
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='audit_logs'").fetchone()
    if row and "'AUTH'" not in (row[0] or ""):
        # 2.0.5: ältere Datenbanken kannten nur PRINT/ADMIN → Anmeldungen wurden abgelehnt.
        # Tabelle mit erweiterter Prüfung neu anlegen, alle bisherigen Einträge bleiben erhalten.
        with db:
            db.execute("DROP INDEX IF EXISTS audit_logs_cat")
            db.execute("ALTER TABLE audit_logs RENAME TO audit_logs_old")
            db.execute(_AUDIT_TABLE.format(name="audit_logs"))
            db.execute("INSERT INTO audit_logs (id, created_at, username, category, action, details, status) "
                       "SELECT id, created_at, username, category, action, details, status FROM audit_logs_old")
            db.execute("DROP TABLE audit_logs_old")
        log.info("Audit-Log: Kategorie Anmeldung ergänzt (bestehende Einträge übernommen)")
    db.execute("CREATE INDEX IF NOT EXISTS audit_logs_cat ON audit_logs(category, id)")
    return db


def audit_clean(details):
    """Geheimnisse und Druckdaten entfernen, lange Werte kürzen."""
    if isinstance(details, dict):
        return {k: ("***" if any(x in k.lower() for x in _SECRET_KEYS) else audit_clean(v))
                for k, v in details.items() if v not in (None, "")}
    if isinstance(details, (list, tuple)):
        return [audit_clean(v) for v in details][:20]
    if isinstance(details, str):
        return details[:300]
    return details


def log_audit(cfg, username, category, action, details=None, status="SUCCESS"):
    """Eintrag ins Audit-Log schreiben. Fehler beim Schreiben stören den Betrieb nie."""
    try:
        blob = json.dumps(audit_clean(details or {}), ensure_ascii=False)
        with AUDIT_LOCK:
            db = _audit_db(cfg)
            try:
                with db:
                    db.execute("INSERT INTO audit_logs (created_at, username, category, action, details, status) "
                               "VALUES (?,?,?,?,?,?)",
                               (datetime.datetime.now().isoformat(timespec="seconds"), (username or "-")[:80],
                                category, action, blob, "ERROR" if status == "ERROR" else "SUCCESS"))
                    if random.random() < 0.02:  # gelegentlich aufräumen
                        cutoff = (datetime.datetime.now() - datetime.timedelta(days=AUDIT_KEEP_DAYS)).isoformat()
                        db.execute("DELETE FROM audit_logs WHERE created_at < ?", (cutoff,))
            finally:
                db.close()
            own(audit_path(cfg))
    except Exception as e:
        log.warning("Audit-Log nicht schreibbar: %s", e)


def read_audit(cfg, category=None, limit=100):
    if not os.path.exists(audit_path(cfg)):
        return []
    with AUDIT_LOCK:
        db = _audit_db(cfg)
        try:
            db.row_factory = sqlite3.Row
            sql, args = "SELECT * FROM audit_logs", []
            if category in ("PRINT", "ADMIN", "AUTH"):
                sql, args = sql + " WHERE category = ?", [category]
            rows = db.execute(sql + " ORDER BY id DESC LIMIT ?", args + [max(1, min(int(limit), 1000))]).fetchall()
        finally:
            db.close()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["details"] = json.loads(d["details"])
        except ValueError:
            pass
        out.append(d)
    return out


def _print_audit(cfg, job, user, status, error=""):
    log_audit(cfg, user or f"{job.get('source', 'api')}@{job.get('client') or 'lokal'}", "PRINT", "PRINT_JOB",
              {"job": job.get("id"), "printer": job.get("printer"), "format": job.get("type"),
               "copies": job.get("copies"), "labels": job.get("labels"), "station": job.get("station"),
               "client": job.get("client"), "user": job.get("user"), "state": job.get("status"),
               "warning": job.get("warning"), "error": error, "unit": job.get("unit")}, status)


def endpoint_info(ip, station=None, source="api", user=None):
    """Angaben zum druckenden Endpunkt für die Statistik (keine Druckinhalte)."""
    with CLIENTS_LOCK:
        c = dict(CLIENTS.get(ip or "", {}))
    host = ptr_name(ip) if ip else ""
    if ip and not host:  # Name kommt im Hintergrund – später nachtragen
        def later():
            time.sleep(3)
            STATS.set_host(ip, ptr_name(ip))
        threading.Thread(target=later, daemon=True).start()
    return {"ip": ip or "", "station": station["name"] if station else "", "agent": c.get("agent", ""),
            "origin": c.get("origin", ""), "user": user or "", "source": source, "host": host}


def print_document(cfg, data, kind=None, printer=None, copies=1, title=None, source="api", role=None,
                   client_ip=None, user=None, client_user=None):
    """Druckauftrag mit Eintrag im Audit-Log (Erfolg, Warteschlange und Fehler).
    client_user: vom druckenden Programm mitgeschickter Benutzer (optional, z.B. Parameter user)."""
    try:
        job = _print_document(cfg, data, kind, printer, copies, title, source, role, client_ip, client_user or user)
    except PrintError as e:
        with JOBS_LOCK:
            last = JOBS[0] if JOBS and JOBS[0].get("status") == "error" and JOBS[0].get("message") == str(e) else None
        _print_audit(cfg, last or {"source": source, "client": client_ip, "printer": printer, "type": kind,
                                   "copies": copies, "status": "error"}, user, "ERROR", str(e))
        raise
    _print_audit(cfg, job, user, "SUCCESS")
    return job


def _print_document(cfg, data, kind=None, printer=None, copies=1, title=None, source="api", role=None,
                    client_ip=None, client_user=None):
    if not data:
        raise PrintError("Leeres Dokument")
    kind = (kind or detect_kind(data) or "").lower()
    kind = {"label": "zpl", "zebra": "zpl", "image/png": "png", "image/jpeg": "jpg", "jpeg": "jpg",
            "image/jpg": "jpg", "image/gif": "gif"}.get(kind, kind)
    if kind in ("png", "jpg", "gif") or (kind == "svg" and detect_kind(data) in ("png", "jpg", "gif")):
        data, kind = image_to_svg(data), "svg"   # 2.1.0: auch JPG und GIF
    if kind not in ("pdf", "svg", "zpl", "raw"):
        raise PrintError("Unbekanntes Format – erlaubt sind pdf, svg, png, jpg, gif, zpl, raw")
    try:
        copies = max(1, min(int(copies or 1), 999))
    except ValueError:
        copies = 1
    printer, station, route = resolve_printer(cfg, printer, kind, role, client_ip)
    LAST_PRINT[0] = time.time()

    # Druckinhalte werden nie gespeichert – nur Metadaten für die Jobliste
    job = {"id": uuid.uuid4().hex[:12], "time": datetime.datetime.now().isoformat(timespec="seconds"),
           "printer": printer, "type": kind, "copies": copies, "bytes": len(data), "source": source,
           "client": client_ip or "", "station": station["name"] if station else "", "route": route,
           "user": (client_user or "")[:60], "status": "pending", "message": ""}
    with JOBS_LOCK:
        JOBS.appendleft(job)
    if QUEUE.enabled(cfg) and QUEUE.pending_for(printer):
        QUEUE.add(cfg, job, data, kind, copies, title)
        job.update(status="queued", message="wartet hinter älteren Aufträgen für diesen Drucker")
        return job
    try:
        msg, labels, warning = _deliver(cfg, printer, data, kind, copies, title)
    except RetryableError as e:
        if QUEUE.enabled(cfg):
            QUEUE.add(cfg, job, data, kind, copies, title, error=str(e))
            mins = cfg.get("queue", "max_age_minutes", "30")
            job.update(status="queued", message=f"{e} – wartet in der Warteschlange (max. {mins} Min.)")
            log.warning("Druckjob %s für %s in die Warteschlange: %s", job["id"], printer, e)
            return job
        job.update(status="error", message=str(e))
        log.error("Druckjob %s fehlgeschlagen: %s", job["id"], e)
        raise PrintError(str(e))
    except (PrintError, OSError, subprocess.SubprocessError, ValueError) as e:
        job.update(status="error", message=str(e) if isinstance(e, PrintError) else f"{type(e).__name__}: {e}")
        log.error("Druckjob %s fehlgeschlagen: %s", job["id"], job["message"])
        raise PrintError(job["message"])
    job.update(status="ok", message=msg, warning=warning)
    unit = count_unit(cfg, printer, kind)
    job["labels"], job["unit"] = labels, unit
    STATS.add(printer, labels, client=endpoint_info(client_ip, station, source, client_user), unit=unit)
    REPRINT.put(cfg, job, data, kind, copies, title)
    log.info("Druckjob %s: %s -> %s (%d Bytes, %dx%s)", job["id"], kind, printer, len(data), copies,
             f", {route}" if route else "")
    return job




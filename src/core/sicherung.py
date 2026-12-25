# --------------------------------------------------------------------------
# Sicherung und Wiederherstellung
# --------------------------------------------------------------------------

BACKUP_FILES = ["linprint.ini", "config/benutzer.json", "stats.json", "audit.db", "config/printer.conf", "config/stations.json", "config/praxis.json",
                "config/https/server.crt", "config/https/server.key", "config/logo"]


def _openssl_crypt(data, password, decrypt):
    if not shutil.which("openssl"):
        raise PrintError("openssl fehlt – Verschlüsselung nicht möglich")
    cmd = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-pass", "env:LP_BACKUP_PW"]
    if decrypt:
        cmd.append("-d")
    r = subprocess.run(cmd, input=data, capture_output=True, timeout=60, env=dict(os.environ, LP_BACKUP_PW=password))
    if r.returncode != 0:
        raise PrintError("Falsches Passwort oder beschädigte Datei" if decrypt else "Verschlüsselung fehlgeschlagen")
    return r.stdout


def make_backup(cfg, password=""):
    STATS.flush()
    buf = io.BytesIO()
    present = [f for f in BACKUP_FILES if os.path.exists(os.path.join(cfg.root, f))]
    manifest = {"app": NAME, "version": VERSION, "created": datetime.datetime.now().isoformat(timespec="seconds"),
                "host": socket.gethostname(), "files": present, "encrypted": bool(password)}
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        blob = json.dumps(manifest, indent=2).encode()
        ti = tarfile.TarInfo("manifest.json")
        ti.size, ti.mtime = len(blob), int(time.time())
        tar.addfile(ti, io.BytesIO(blob))
        for f in present:
            tar.add(os.path.join(cfg.root, f), arcname=f, recursive=False)
    data = buf.getvalue()
    if password:
        data = _openssl_crypt(data, password, decrypt=False)
    name = f"linprint-backup-{socket.gethostname()}-{datetime.date.today():%Y%m%d}.tar.gz" + (".enc" if password else "")
    log.info("Sicherung erstellt (%d Dateien%s)", len(present), ", verschlüsselt" if password else "")
    return data, name


def restore_backup(cfg, data, password=""):
    if data[:8] == b"Salted__":
        if not password:
            raise PrintError("Die Sicherung ist verschlüsselt – bitte Passwort angeben")
        data = _openssl_crypt(data, password, decrypt=True)
    try:
        tar = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    except tarfile.TarError:
        raise PrintError("Keine gültige LinPrint-Sicherung")
    with tar:
        members = {m.name: m for m in tar.getmembers()}
        if "manifest.json" not in members:
            raise PrintError("Keine gültige LinPrint-Sicherung (manifest.json fehlt)")
        manifest = json.load(tar.extractfile(members["manifest.json"]))
        for name, m in members.items():
            if name != "manifest.json" and (name not in BACKUP_FILES or not m.isfile()):
                raise PrintError(f"Unerwarteter Inhalt in der Sicherung: {name}")
        restored = []
        for name in BACKUP_FILES:
            if name not in members:
                continue
            content = tar.extractfile(members[name]).read()
            path = os.path.join(cfg.root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".restore"
            with open(tmp, "wb") as f:
                f.write(content)
            os.chmod(tmp, 0o600 if name.endswith((".key", "benutzer.json")) else 0o640)
            os.replace(tmp, path)
            own(path)
            restored.append(name)
    cfg.load()
    if STATS.path:
        STATS.load(cfg, writable=True)
    log.warning("Sicherung vom %s (%s, Version %s) wiederhergestellt: %s", manifest.get("created"),
                manifest.get("host"), manifest.get("version"), ", ".join(restored))
    return manifest, restored


# --------------------------------------------------------------------------
# Zusammenfassung für die Shell-Statusanzeige
# --------------------------------------------------------------------------

def build_summary(cfg):
    printers = cached_printers(cfg, max_age=60)
    https = cfg.getbool("network", "https_enabled")
    return {"status": health(cfg)["status"], "version": VERSION, "uptime": int(time.time() - START_TIME), "running": True,
            "printers": [{"name": p["name"], "status": p.get("status", ""), "status_text": p.get("status_text", ""),
                          "type": p["type"]} for p in printers],
            "label": cfg.get("printers", "label"), "document": cfg.get("printers", "document"),
            "queue": len(QUEUE), "today": STATS.today_total(), "stations": len(load_stations(cfg)),
            "capture": capture_active(cfg),
            "update": {"available": UPDATE.get("available"), "latest": UPDATE.get("latest")},
            "web_mode": web_mode(cfg), "packaged": is_packaged(),
            "web": (f"{'https' if https else 'http'}://{socket.gethostname()}.local:"
                    f"{cfg.get('network', 'web_port_https' if https else 'web_port_http')}"
                    + ("/status" if web_mode(cfg) == "status" else "")) if web_mode(cfg) != "off" else "Weboberfläche aus (Headless)"}



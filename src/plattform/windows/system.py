# --- Windows (2.1.1): Rechte und Dienst ------------------------------------------------------------------
def is_root():
    """Windows: als Administrator gestartet (bzw. als Dienst unter LocalSystem)."""
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def service_ids():
    return None          # kein eigener Dienst-Benutzer unter Windows


def own(path):
    return None          # Rechte erbt ProgramData\LinPrint (Installer setzt sie)


def own_tree(root):
    return None


def sd_notify(msg):
    return None          # kein systemd – Neustart bei Absturz übernimmt der Dienst-Wrapper


def _done(args, rc=0, out=""):
    return subprocess.CompletedProcess(args, rc, stdout=out.encode("utf-8"), stderr=b"")


def _sc(*args, timeout=30):
    try:
        return _run(["sc.exe", *args], timeout=timeout)
    except Exception:
        return None


def _sc_text(*args):
    r = _sc(*args)
    return (r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")) if r else ""


def _service_restart():
    """Dienst neu starten. Läuft er, startet der Dienst-Starter nur LinPrint neu (Steuercode 128) – das geht auch
    aus dem Dienst selbst und aus der Web-Konsole. Sonst normal starten."""
    if "RUNNING" in _sc_text("query", SERVICE_NAME):
        r = _sc("control", SERVICE_NAME, "128")
        if r is not None and r.returncode == 0:
            return r
        _sc("stop", SERVICE_NAME)
        for _ in range(40):
            if "STOPPED" in _sc_text("query", SERVICE_NAME):
                break
            time.sleep(0.5)
    return _sc("start", SERVICE_NAME)


def systemctl(*args):
    """Wie unter Linux aufrufbar (systemctl("restart", "linprint") usw.), wirkt auf den Windows-Dienst LinPrint.
    Andere Dienste (CUPS, journald …) gibt es unter Windows nicht → None."""
    args = [a for a in args if not str(a).startswith("--")]
    if not args:
        return None
    act, units = args[0], [u for u in args[1:] if u]
    if act == "daemon-reload":
        return _done(args)
    if not units or any(u.lower() not in ("linprint", "linprint.service") for u in units):
        return None
    if act == "is-active":
        t = _sc_text("query", SERVICE_NAME)
        state = "active" if "RUNNING" in t else ("activating" if "START_PENDING" in t else "inactive")
        return _done(args, 0 if state == "active" else 3, state + "\n")
    if act == "is-enabled":
        t = _sc_text("qc", SERVICE_NAME)
        if "AUTO_START" in t:
            return _done(args, 0, "enabled\n")
        return _done(args, 1, ("disabled" if "START_TYPE" in t else "not-found") + "\n")
    if act in ("enable", "disable"):
        return _sc("config", SERVICE_NAME, "start=", "auto" if act == "enable" else "demand")
    if act in ("start", "stop"):
        return _sc(act, SERVICE_NAME)
    if act in ("restart", "reload", "try-restart"):
        return _service_restart()
    return None


def service_state():
    r1, r2 = systemctl("is-enabled", "linprint"), systemctl("is-active", "linprint")
    en = (r1.stdout.decode().strip() if r1 else "") or "unbekannt"
    ac = (r2.stdout.decode().strip() if r2 else "") or "unbekannt"
    return en, ac


def root_storage():
    return "ssd"         # Windows-PC/Server: kein SD-Karten-Schutz nötig

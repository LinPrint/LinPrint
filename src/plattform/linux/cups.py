# ==========================================================================
# CUPS-Verwaltung
# ==========================================================================

_DRIVER_CACHE = {"time": 0, "list": []}


def cups_name(name):
    n = re.sub(r"[^A-Za-z0-9_.-]+", "_", name.strip()).strip("_")[:127]
    if not n:
        raise ValueError("Ungültiger Druckername")
    return n


def cups_add(name, uri, model="everywhere", description="", location=""):
    if not shutil.which("lpadmin"):
        raise PrintError("CUPS ist nicht installiert (sudo apt install cups)")
    name = cups_name(name)
    if not re.match(r"^[a-z][a-z0-9+.-]*:", uri or ""):
        raise ValueError("Ungültige Geräte-URI (z.B. ipp://192.168.1.20/ipp/print, socket://IP:9100, usb://...)")
    cmd = ["lpadmin", "-p", name, "-E", "-v", uri, "-o", "printer-is-shared=false"]
    if model and model != "raw":
        cmd += ["-m", model]
    if description:
        cmd += ["-D", description[:127]]
    if location:
        cmd += ["-L", location[:127]]
    r = _run(cmd, timeout=120)
    if r.returncode != 0:
        msg = _out(r)
        if any(w in msg.lower() for w in ("forbidden", "not authorized")):
            msg += f" – Dienst-Benutzer '{SERVICE_USER}' braucht CUPS-Adminrechte (sudo linprint service install)."
        raise PrintError(f"Drucker konnte nicht angelegt werden: {msg}")
    for c in (["cupsenable", name], ["cupsaccept", name]):
        if shutil.which(c[0]):
            _run(c, timeout=20)
    log.info("CUPS-Drucker angelegt: %s (%s, Treiber %s)", name, uri, model or "raw")
    return name


def cups_remove(name):
    if not shutil.which("lpadmin"):
        raise PrintError("CUPS ist nicht installiert")
    r = _run(["lpadmin", "-x", name], timeout=30)
    if r.returncode != 0:
        raise PrintError(f"Drucker konnte nicht entfernt werden: {_out(r)}")
    log.info("CUPS-Drucker entfernt: %s", name)


def cups_drivers(query=""):
    if not shutil.which("lpinfo"):
        return []
    if time.time() - _DRIVER_CACHE["time"] > 3600 or not _DRIVER_CACHE["list"]:
        try:
            lst = []
            for line in _run(["lpinfo", "-m"], timeout=90).stdout.decode("utf-8", "replace").splitlines():
                model, _, desc = line.partition(" ")
                if model:
                    lst.append({"model": model, "desc": desc.strip()})
            _DRIVER_CACHE.update(time=time.time(), list=lst)
        except subprocess.TimeoutExpired:
            pass
    words = [w for w in query.lower().split() if w]
    return [d for d in _DRIVER_CACHE["list"] if all(w in (d["model"] + " " + d["desc"]).lower() for w in words)][:100]


def cups_admin_group():
    groups = []
    try:
        with open("/etc/cups/cups-files.conf", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("SystemGroup"):
                    groups += line.split()[1:]
    except OSError:
        pass
    for g in groups or ["lpadmin"]:
        if g not in ("root", "wheel", "sudo", "admin"):
            return g
    return None



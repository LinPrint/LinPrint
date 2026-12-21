# ==========================================================================
# Hilfsfunktionen
# ==========================================================================

def _run(cmd, timeout=20, input_bytes=None):
    env = dict(os.environ, LANG="C", LC_ALL="C")
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env, input=input_bytes)


def _out(r):
    return (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def is_root():
    return hasattr(os, "geteuid") and os.geteuid() == 0


def service_ids():
    try:
        import pwd
        pw = pwd.getpwnam(SERVICE_USER)
        return pw.pw_uid, pw.pw_gid
    except (KeyError, ImportError):
        return None


def own(path):
    ids = service_ids()
    if ids and is_root() and os.path.exists(path):
        try:
            os.chown(path, *ids)
        except OSError:
            pass


def own_tree(root):
    ids = service_ids()
    if not (ids and is_root() and os.path.isdir(root)):
        return
    for d, _, files in os.walk(root):
        for n in [d] + [os.path.join(d, f) for f in files]:
            try:
                os.chown(n, *ids)
            except OSError:
                pass


def sd_notify(msg):
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(msg.encode(), addr)
    except OSError:
        pass


def systemctl(*args):
    if not shutil.which("systemctl"):
        return None
    try:
        return _run(["systemctl", *args], timeout=30)
    except Exception:
        return None


def service_state():
    r1, r2 = systemctl("is-enabled", "linprint"), systemctl("is-active", "linprint")
    en = (r1.stdout.decode().strip() if r1 else "") or "unbekannt"
    ac = (r2.stdout.decode().strip() if r2 else "") or "unbekannt"
    return en, ac


def root_storage():
    """Art des Datenträgers mit dem Wurzeldateisystem: 'sd', 'ssd' (inkl. USB-SSD/NVMe/HDD) oder ''."""
    dev = ""
    try:
        r = subprocess.run(["findmnt", "-n", "-o", "SOURCE", "/"], capture_output=True, text=True, timeout=5)
        dev = r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    if not dev:
        try:
            with open("/proc/mounts") as f:
                dev = next((ln.split()[0] for ln in f if ln.split()[1:2] == ["/"]), "")
        except OSError:
            return ""
    real = os.path.realpath(dev) if dev.startswith("/dev/") else dev
    if "mmcblk" in real:
        return "sd"
    if re.search(r"/dev/(sd[a-z]|nvme|vd[a-z]|hd[a-z])", real):
        return "ssd"
    return ""


def storage_text(cfg):
    kind = root_storage()
    on = cfg.getbool("system", "sd_protect")
    if kind == "sd":
        return ("SD-Karte, Schutz aktiv" if on else "SD-Karte, Schutz aus"), ("ok" if on else "warn")
    if kind == "ssd":
        return ("SSD/Festplatte" + (", Schutz aktiv" if on else "")), "ok"
    return ("unbekannt" + (", Schutz aktiv" if on else "")), "ok"


def is_raspberry_pi():
    try:
        with open("/proc/device-tree/model", encoding="utf-8", errors="ignore") as f:
            return "raspberry" in f.read().lower()
    except OSError:
        return False



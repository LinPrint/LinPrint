# --------------------------------------------------------------------------
# Windows (2.1.1): keine Wartung (Systemupdate + Neustart) durch LinPrint – das macht Windows Update bzw.
# das RMM. CUPS-Installation entfällt (Windows-Drucker sind immer da).
# --------------------------------------------------------------------------
MAINT_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MAINT_STATE = {"next": None, "waiting_since": None, "last_slot": "", "running": False}
_WIN_NOTE = "unter Windows über Windows Update bzw. das RMM"


def os_info():
    rel, ver = platform.release(), platform.version()
    name = "Windows Server" if "server" in platform.platform().lower() else "Windows"
    return {"id": "windows", "name": name, "family": "windows", "version": rel, "pretty": f"{name} {rel} ({ver})",
            "codename": "", "hardware": platform.machine(), "pi": False, "apt": False}


def maint_cfg(cfg):
    return {"mode": "off", "updates": "security", "interval": "weekly", "weekday": "sun", "monthday": 1, "time": "02:00"}


def maint_next(cfg, now=None):
    return None


def maint_set(cfg, data, user="-"):
    raise PrintError("Geplante Wartung gibt es " + _WIN_NOTE.replace("unter Windows über", "unter Windows nicht – Updates laufen über"))


def maint_summary(cfg):
    return "aus (" + _WIN_NOTE + ")"


def disk_free():
    try:
        free = shutil.disk_usage(DEFAULT_ROOT if os.path.isdir(DEFAULT_ROOT) else os.getcwd()).free // 1048576
    except OSError:
        free = None
    return {"root": free, "boot": None, "boot_path": "", "low": free is not None and free < 500,
            "warn": free is not None and free < 1024}


def maint_check_updates(cfg):
    return {"supported": False, "total": 0, "security": 0, "lists": "", "disk": disk_free()}


def maint_info(cfg):
    return {**maint_cfg(cfg), "summary": maint_summary(cfg), "next": "", "os": os_info(), "last": {},
            "disk": disk_free(), "helper": False, "progress": {}, "windows": True}


def maint_run(cfg, user="system", via="plan", mode=None):
    raise PrintError("Wartung " + _WIN_NOTE)


def maint_report_after_boot(cfg):
    return None


def maint_tick(cfg):
    return None


def ensure_root_helpers(cfg, quiet=True):
    return False


def cmd_repair(cfg, args):
    """Windows: Firewall-Regel und Dienst-Einstellungen neu schreiben."""
    need_root("repair")
    r = firewall_open(cfg)
    if r:
        ok(r)
    ok("Druckaufträge behalten: aus" if not cups_stop_keeping_files() else "„Gedruckte Aufträge behalten“ bei Windows-Druckern ausgeschaltet")


def install_cups_helper(cfg):
    return False


def _no_cups(cfg):
    return {"running": False, "pct": 100, "step": "Unter Windows nicht nötig – Windows-Drucker sind immer verfügbar",
            "installed": cups_available(), "error": "", "helper": False, "packages": []}


def cups_install_state(cfg):
    return _no_cups(cfg)


def cups_install_start(cfg):
    return _no_cups(cfg)


def cups_remove_state(cfg):
    return _no_cups(cfg)


def cups_job_report(cfg):
    return None


def cups_remove_start(cfg):
    raise PrintError("Unter Windows gibt es kein CUPS zu entfernen – den Schalter „Büro-/Dokumentdrucker“ ausschalten")



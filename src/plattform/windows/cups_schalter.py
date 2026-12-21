# --------------------------------------------------------------------------
# Windows (2.1.1): Büro-/Dokumentdrucker = Windows-Drucker. Nichts zu installieren, nur der Schalter.
# --------------------------------------------------------------------------

CUPS_PACKAGES = []
CUPS_UNIT = ""
CUPS_REMOVE_UNIT = ""
CUPS_POLKIT = ""


def cups_on(cfg):
    """Büro-/Dokumentdrucker aktiv: Schalter an (Windows-Drucker sind immer vorhanden)."""
    return cfg.getbool("cups", "enabled") and cups_available()


def cups_log_path(cfg):
    return os.path.join(cfg.root, "logs", "cups-install.log")


def cups_remove_log_path(cfg):
    return os.path.join(cfg.root, "logs", "cups-remove.log")



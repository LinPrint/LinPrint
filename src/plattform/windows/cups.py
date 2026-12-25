# --------------------------------------------------------------------------
# Windows (2.1.1): Büro-Drucker richtet die IT in Windows ein (Treiber des Herstellers) – LinPrint nutzt sie
# --------------------------------------------------------------------------

def cups_name(name):
    return name


def cups_add(name, uri, model="everywhere", description="", location=""):
    """Einen in Windows eingerichteten Drucker für LinPrint auswählen (nichts wird in Windows geändert)."""
    if name not in {p["name"] for p in win_offer()}:
        raise PrintError(f"„{name}“ gibt es in Windows nicht – zuerst in den Windows-Einstellungen für alle Benutzer einrichten")
    win_choose(name)
    cfg = SERVE_CFG[0]
    if cfg and not cfg.getbool("cups", "enabled"):
        cfg.set("cups", "enabled", "true")
        cfg.save()
    return name


def cups_remove(name):
    """Nur aus LinPrint entfernen, der Drucker bleibt in Windows."""
    win_choose(name, False)
    cfg = SERVE_CFG[0]
    if cfg and cfg.get("printers", "document") == name:
        cfg.set("printers", "document", "")
        cfg.save()


def cups_drivers(query=""):
    return []


def cups_admin_group():
    return None



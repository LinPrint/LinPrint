# --------------------------------------------------------------------------
# Windows (2.1.1): Büro-Drucker richtet die IT in Windows ein (Treiber des Herstellers) – LinPrint nutzt sie
# --------------------------------------------------------------------------

def cups_name(name):
    return name


def cups_add(name, uri, model="everywhere", description="", location=""):
    raise PrintError("Unter Windows den Büro-Drucker in den Windows-Einstellungen einrichten – LinPrint zeigt ihn dann an")


def cups_remove(name):
    raise PrintError("Unter Windows den Drucker in den Windows-Einstellungen entfernen")


def cups_drivers(query=""):
    return []


def cups_admin_group():
    return None



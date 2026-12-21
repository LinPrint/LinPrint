# --- Windows (2.1.1): kein Boot-Helfer, keine IP-Einrichtung über LinPrint -------------------------------
# Unter Windows stellt die IT die Netzwerkkarte selbst ein (feste IP, DNS). LinPrint zeigt sie nur an.
BOOT_HELPER = ""
BOOT_UNIT = ""
NETZ_UNIT = ""
NETZ_FALLBACK = 120


def install_boot_helper(cfg):
    return False


def netz_state(cfg):
    return {}


def netz_request(cfg, data, user="-"):
    raise PrintError("Unter Windows wird die IP-Adresse in den Windows-Einstellungen geändert, nicht in LinPrint")


def netz_confirm(cfg, user="-"):
    raise PrintError("Unter Windows wird die IP-Adresse in den Windows-Einstellungen geändert, nicht in LinPrint")


def image_files(dest):
    raise SystemExit("Pi-Abbild gibt es nur unter Linux")


def firstboot_files(dest):
    raise SystemExit("Erststart-Dateien gibt es nur unter Linux")



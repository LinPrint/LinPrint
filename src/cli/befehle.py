# ==========================================================================
# CLI-Befehle
# ==========================================================================

def in_web_console():
    return os.environ.get("LINPRINT_CONSOLE") == "1"


def need_root(action, console=False):
    """Root nötig. console=True: in der Web-Konsole (angemeldeter Admin, läuft als Dienst-Benutzer) erlaubt –
    gilt nur für reine Einstellungen, die der Dienst selbst schreiben darf."""
    if is_root() or (console and in_web_console()):
        return
    if in_web_console():
        raise SystemExit(f"„{action}“ braucht Root-Rechte und geht in der Web-Konsole nicht – "
                         f"bitte in der Weboberfläche ändern oder per SSH:  sudo linprint {action}")
    raise SystemExit(f"'{action}' benötigt root-Rechte – bitte mit sudo ausführen:  sudo linprint {action}")


def actor():
    """Wer handelt: in der Web-Konsole der angemeldete Admin, sonst der Shell-Benutzer."""
    u = os.environ.get("LINPRINT_CONSOLE_USER") if in_web_console() else ""
    return f"{u} (Web-Konsole)" if u else getpass.getuser()


def sudo_hint():
    """In der Web-Konsole ohne „sudo“ (gibt es dort nicht)."""
    return "" if in_web_console() else "sudo "


WEB_MODES = ("on", "status", "off")


def web_mode(cfg):
    m = (cfg.get("network", "web_mode", "on") or "on").strip().lower()
    return m if m in WEB_MODES else "on"


def web_ports(cfg):
    ports = []
    if cfg.getbool("network", "http_enabled"):
        ports.append(cfg.getint("network", "web_port_http"))
    if cfg.getbool("network", "https_enabled"):
        ports.append(cfg.getint("network", "web_port_https"))
    return ports


def configured_ports(cfg):
    """Ports, die LinPrint öffnet (Firewall): Druck-API immer, Weboberfläche nur wenn nicht Headless."""
    ports = []
    if cfg.getbool("network", "http_enabled"):
        ports.append(cfg.getint("network", "api_port_http"))
    if cfg.getbool("network", "https_enabled"):
        ports.append(cfg.getint("network", "api_port_https"))
    return ports + (web_ports(cfg) if web_mode(cfg) != "off" else [])



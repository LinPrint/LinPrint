# --------------------------------------------------------------------------
# CUPS-Schalter (2.0.2): Büro-/Dokumentdrucker nur, wenn gebraucht. Installation aus dem Browser über eine
# feste systemd-Einheit (root) – LinPrint darf nur genau diese Einheit starten (polkit), nur feste Pakete.
# --------------------------------------------------------------------------

CUPS_PACKAGES = ["cups", "cups-client", "hplip", "printer-driver-brlaser"]
CUPS_UNIT = "linprint-cups-install.service"
CUPS_REMOVE_UNIT = "linprint-cups-remove.service"   # 2.0.5: Deinstallation aus dem Browser (feste Paketliste)
CUPS_POLKIT = "/etc/polkit-1/rules.d/50-linprint.rules"


def cups_on(cfg):
    """Büro-/Dokumentdrucker aktiv: Schalter an UND CUPS installiert."""
    return cfg.getbool("cups", "enabled") and cups_available()


def cups_log_path(cfg):
    return os.path.join(cfg.root, "cups-install.log")


def cups_unit_text(cfg):
    pk = " ".join(CUPS_PACKAGES)
    return f"""[Unit]
Description=LinPrint: CUPS für Büro-/Dokumentdrucker installieren (feste Paketliste)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
Environment=DEBIAN_FRONTEND=noninteractive
StandardOutput=truncate:{cups_log_path(cfg)}
StandardError=inherit
ExecStart=/usr/bin/apt-get -o DPkg::Lock::Timeout=300 update
ExecStart=/usr/bin/apt-get -o DPkg::Lock::Timeout=300 install -y --no-install-recommends {pk}
ExecStart=/bin/systemctl enable --now cups
ExecStart=-/usr/sbin/usermod -aG lpadmin {SERVICE_USER}
ExecStartPost=/bin/systemctl --no-block try-restart linprint.service
ExecStopPost=-/bin/chown {SERVICE_USER}: {cups_log_path(cfg)}
TimeoutStartSec=1800
"""


def cups_remove_log_path(cfg):
    return os.path.join(cfg.root, "cups-remove.log")


def cups_remove_unit_text(cfg):
    pk = " ".join(CUPS_PACKAGES)
    return f"""[Unit]
Description=LinPrint: CUPS deinstallieren (feste Paketliste, löscht alle Büro-Warteschlangen)

[Service]
Type=oneshot
Environment=DEBIAN_FRONTEND=noninteractive
StandardOutput=truncate:{cups_remove_log_path(cfg)}
StandardError=inherit
ExecStart=-/bin/systemctl disable --now cups cups.socket cups.path
ExecStart=/usr/bin/apt-get -o DPkg::Lock::Timeout=300 purge -y {pk}
ExecStartPost=/bin/systemctl --no-block try-restart linprint.service
ExecStopPost=-/bin/chown {SERVICE_USER}: {cups_remove_log_path(cfg)}
TimeoutStartSec=900
"""


def cups_polkit_text():
    return f"""// LinPrint: der Dienst darf nur die feste CUPS-Installation starten – sonst nichts.
polkit.addRule(function(action, subject) {{
    if (action.id == "org.freedesktop.systemd1.manage-units" && subject.user == "{SERVICE_USER}" &&
        (action.lookup("unit") == "{CUPS_UNIT}" || action.lookup("unit") == "{CUPS_REMOVE_UNIT}" ||
         action.lookup("unit") == "linprint-maintenance@security.service" ||
         action.lookup("unit") == "linprint-maintenance@all.service" ||
         action.lookup("unit") == "linprint-netz-apply.service") &&
        action.lookup("verb") == "start") {{
        return polkit.Result.YES;
    }}
    // „Gerät neu starten“ aus der Weboberfläche (nur Neustart, kein Herunterfahren)
    if ((action.id == "org.freedesktop.login1.reboot" || action.id == "org.freedesktop.login1.reboot-multiple-sessions")
        && subject.user == "{SERVICE_USER}") {{
        return polkit.Result.YES;
    }}
}});
"""


def root_helpers_missing():
    """Feste Helfer (root), die ein Update über die Weboberfläche nicht ablegen kann."""
    return ([u for u in (CUPS_UNIT, CUPS_REMOVE_UNIT, MAINT_UNIT) if not os.path.exists(f"/etc/systemd/system/{u}")]
            + ([MAINT_SCRIPT] if not os.path.exists(MAINT_SCRIPT) else []))



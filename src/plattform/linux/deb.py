# --------------------------------------------------------------------------
# .deb-Paket: Einrichtung nach dem Installieren, Aufräumen vor dem Entfernen
# (aufgerufen von postinst/prerm, siehe packaging/; gleicher Code wie install.sh)
# --------------------------------------------------------------------------

def is_packaged():
    return os.path.exists(DPKG_LIST)


def readable_password():
    """2.0.9: gut lesbar, z. B. Xk7m-Rt4p-Hn2w-Qa9z (ohne 0/O, 1/l/I)."""
    up, lo, dg = "ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnpqrstuvwxyz", "23456789"
    return "-".join(secrets.choice(up) + secrets.choice(lo) + secrets.choice(dg) + secrets.choice(lo) for _ in range(4))


def access_box(lines, width=60):
    """Rahmen für die Erstanmeldung – Breite passt sich an lange Namen/Adressen an."""
    w = max([width] + [len(x) + 2 for x in lines])
    return "\n".join(["┌" + "─" * w + "┐"] + [f"│ {x:<{w - 1}}│" for x in lines] + ["└" + "─" * w + "┘"])


def _pkg_write_access(cfg, user, pw):
    ip = primary_ip() or "<IP>"
    https = cfg.getbool("network", "https_enabled")
    port = cfg.get("network", "web_port_https" if https else "web_port_http")
    proto = "https" if https else "http"
    box = access_box(["Weboberfläche:", f"  {proto}://{socket.gethostname()}.local:{port}", f"  {proto}://{ip}:{port}", "",
                      "Druck-API für das Befundportal (mit https://):",
                      f"  {'https' if https and cfg.getbool('network', 'tls_autodetect') else 'http'}://{ip}:{cfg.get('network', 'api_port_http')}/", "",
                      f"Benutzer:  {user}", f"Passwort:  {pw}"])
    text = f"LinPrint {VERSION} ist installiert.\n\n{box}\n"
    saved = False
    try:
        fd = os.open(ACCESS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text + f"\nNach dem Ändern des Passworts wird diese Datei gelöscht (sudo linprint passwd).\n")
        saved = True
    except OSError:
        pass
    return (text + (f"\nZugangsdaten gespeichert in {ACCESS_FILE} (nur root)\n" if saved else "")
            + f"Passwort ändern:  Weboberfläche → Konto  oder  sudo linprint passwd {user}\n")


def pkg_configure(cfg, old_version=""):
    """postinst configure: Benutzer, Einstellungen, Konto, Zertifikat, Firewall, Dienst.
    LINPRINT_PKG_DEFER=1 (install.sh): nur Dateien/Rechte – der Installer übernimmt den Rest.
    LINPRINT_WEB=off|status beim ersten Installieren: ohne Weboberfläche (Headless)."""
    fresh = not os.path.exists(cfg.ini_path)
    ensure_layout(cfg)
    os.chmod(cfg.root, 0o750)  # Passwort-Hash und Schlüssel nur für root und den Dienst
    if not service_ids():
        _run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin",
              "--home-dir", cfg.root, "--user-group", SERVICE_USER])
    for grp in filter(None, ("lp", cups_admin_group())):
        _run(["usermod", "-aG", grp, SERVICE_USER])
    if os.path.exists(WRAPPER_PATH) and "LINPRINT_ROOT" in _read(WRAPPER_PATH):
        os.remove(WRAPPER_PATH)  # alter Befehl aus install.sh – das Paket bringt /usr/bin/linprint
    if os.environ.get("LINPRINT_PKG_DEFER"):
        own_tree(cfg.root)
        return
    if old_version and old_version != VERSION and os.path.exists(os.path.join(cfg.root, "linprint.py.bak")):
        try:   # neue Version muss sich gesund melden, sonst zurück (Wächter + Selbsttest)
            mark_update_pending(cfg, old_version, VERSION, "deb")
        except OSError:
            pass
    print(f"LinPrint {VERSION}: " + (f"Update von {old_version}" if old_version else
                                     "Einrichtung" if fresh else "bestehende Installation übernommen (Einstellungen bleiben)"))
    if fresh:
        mode = (os.environ.get("LINPRINT_WEB") or "").strip().lower()
        if mode in WEB_MODES:
            cfg.set("network", "web_mode", mode)
            cfg.save()
    if not cfg.get("security", "web_password_hash"):
        pw = readable_password()
        user = cfg.get("security", "web_user") or "admin"
        set_account(cfg, user, pw)
        print(textwrap.indent(_pkg_write_access(cfg, user, pw), "  "))
    if cfg.getbool("network", "https_enabled") and not os.path.exists(cfg.cert_file):
        try:
            generate_cert(cfg)
            trust_cert(cfg.cert_file)
            print("  HTTPS-Zertifikat erstellt (10 Jahre gültig)")
        except Exception as e:
            print(f"  Hinweis: Zertifikat konnte nicht erstellt werden ({e}) – später: sudo linprint cert --trust")
    if fresh:
        fw = firewall_open(cfg)
        if fw:
            print("  Firewall: " + fw.split(": ", 1)[-1])
        try:
            set_motd(True)
        except OSError:
            pass
    own_tree(cfg.root)
    if systemd_running():
        if service_install(cfg, quiet=True):
            print("  Dienst läuft (systemd, Autostart)")
    else:
        print("  systemd läuft nicht (Container?) – Dienst manuell starten: linprint run")


def pkg_remove(cfg, purge=False):
    """prerm remove: Dienst stoppen und alles ausserhalb von /opt/linprint entfernen."""
    systemctl("disable", "--now", "linprint")
    for path in (UNIT_PATH, MOTD_PATH, WRAPPER_PATH, f"/etc/systemd/system/{CUPS_UNIT}", f"/etc/systemd/system/{CUPS_REMOVE_UNIT}", CUPS_POLKIT, BOOT_HELPER,
                 f"/etc/systemd/system/{BOOT_UNIT}", f"/etc/systemd/system/{NETZ_UNIT}"):
        if os.path.exists(path):
            os.remove(path)
    if os.path.exists(JOURNALD_DROPIN):
        os.remove(JOURNALD_DROPIN)
        systemctl("restart", "systemd-journald")
    _untrust_cert()
    _firewall_close(sorted(set(configured_ports(cfg)) | set(web_ports(cfg))))
    systemctl("daemon-reload")


def cmd_pkg(cfg, args):
    need_root("pkg")
    if args.action == "configure":
        pkg_configure(cfg, args.old or "")
    elif args.action == "remove":
        pkg_remove(cfg)
    elif args.action == "image-files":
        image_files(args.old)
    elif args.action == "firstboot-files":
        print(firstboot_files(args.old or "."))



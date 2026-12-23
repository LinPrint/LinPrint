# --- Windows (2.1.1): Firewall und Windows-Dienst --------------------------------------------------------
# Den Dienst richtet die .msi ein: bin\linprint-service.exe startet app\linprint-start.py und damit LinPrint,
# startet bei Absturz neu und schreibt Startfehler nach logs\dienst.log.

FIREWALL_RULE = "LinPrint"


def firewall_open(cfg):
    """Windows-Firewall: eine Regel „LinPrint“ (eingehend, TCP) für alle LinPrint-Ports, nur im privaten und
    Domänen-Netz (nicht in öffentlichen WLANs). Bestehende Regel wird ersetzt."""
    ports = configured_ports(cfg)
    netsh = shutil.which("netsh.exe") or shutil.which("netsh")
    if not netsh:
        return None
    _run([netsh, "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE}"])
    r = _run([netsh, "advfirewall", "firewall", "add", "rule", f"name={FIREWALL_RULE}", "dir=in", "action=allow",
              "protocol=TCP", "localport=" + ",".join(map(str, ports)), "profile=private,domain"])
    if r.returncode != 0:
        return f"Windows-Firewall: Regel nicht angelegt ({_out(r)})"
    return f"Windows-Firewall: Ports {', '.join(map(str, ports))} freigegeben (Profil privat/Domäne)"


def cmd_firewall(cfg, args):
    need_root("firewall")
    r = firewall_open(cfg)
    print(r or "Windows-Firewall nicht gefunden – nichts zu tun.")


def unit_text(cfg):
    return ""             # kein systemd unter Windows


def systemd_running():
    return False


def service_install(cfg, quiet=False):
    """Der Dienst gehört zur .msi – hier nur Firewall prüfen und starten."""
    if "STATE" not in _sc_text("query", SERVICE_NAME):
        fail("Der Dienst ist nicht eingerichtet – bitte LinPrint mit der .msi installieren bzw. reparieren.")
        return False
    r = firewall_open(cfg)
    if r and not quiet:
        ok(r)
    systemctl("enable", "linprint")
    _service_restart()
    ac = ""
    for _ in range(20):
        time.sleep(1)
        en, ac = service_state()
        if ac == "active":
            break
    if ac == "active":
        if not quiet:
            ok(f"Dienst läuft, Autostart: {en}")
    else:
        fail(f"Dienst ist '{ac}'. Meldungen stehen in {os.path.join(cfg.root, 'logs')}")
    return ac == "active"


def cmd_service(cfg, args):
    act = args.action
    if act == "status":
        en, ac = service_state()
        print(f"Dienst {SERVICE_NAME}: {ac}, Autostart: {en}")
        return
    if act == "logs":
        for ln in log_lines(cfg, 100):
            print(ln)
        return
    if act == "uninstall":
        raise SystemExit("LinPrint unter Windows entfernen: Einstellungen → Apps → LinPrint → Deinstallieren.")
    need_root(f"service {act}")
    if act == "install":
        service_install(cfg)
        return
    if act == "restart":
        _service_restart()
    else:
        _sc(act, SERVICE_NAME)
    time.sleep(2)
    en, ac = service_state()
    print(f"Dienst {SERVICE_NAME}: {ac}, Autostart: {en}")

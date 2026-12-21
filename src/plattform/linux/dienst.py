def firewall_open(cfg):
    ports = configured_ports(cfg)
    if shutil.which("ufw"):
        active = "Status: active" in _run(["ufw", "status"]).stdout.decode()
        for p in ports:
            _run(["ufw", "allow", f"{p}/tcp", "comment", "LinPrint"])
        return f"ufw ({'aktiv' if active else 'inaktiv'}): Ports {', '.join(map(str, ports))} freigegeben"
    if shutil.which("firewall-cmd"):
        for p in ports:
            _run(["firewall-cmd", "--permanent", f"--add-port={p}/tcp"])
        _run(["firewall-cmd", "--reload"])
        return f"firewalld: Ports {', '.join(map(str, ports))} freigegeben"
    return None


def cmd_firewall(cfg, args):
    need_root("firewall")
    r = firewall_open(cfg)
    print(r or "Keine Firewall (ufw/firewalld) installiert – nichts zu tun.")


def unit_text(cfg):
    home_like = any(cfg.root == p or cfg.root.startswith(p + "/") for p in ("/home", "/root", "/run/user"))
    return f"""[Unit]
Description=LinPrint Druckdienst (Zebra/ZPL, PDF, SVG)
Documentation=file://{cfg.root}/README.md
After=network-online.target cups.service avahi-daemon.service
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=notify
NotifyAccess=main
User={SERVICE_USER}
Group={SERVICE_USER}
SupplementaryGroups=lp
Environment=LINPRINT_ROOT={cfg.root}
Environment=PYTHONUNBUFFERED=1
WorkingDirectory={cfg.root}
ExecStartPre=-{sys.executable} {os.path.join(cfg.root, "linprint-guard.py")}
ExecStart={sys.executable} {os.path.join(cfg.root, "linprint.py")} run
ExecReload=/bin/kill -HUP $MAINPID
Restart=always
RestartSec=5
WatchdogSec=60
TimeoutStartSec=90
TimeoutStopSec=20
UMask=0027
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ProtectSystem=full
{"ProtectHome=read-only" if home_like else "ProtectHome=true"}
PrivateTmp=true
ReadWritePaths={cfg.root}
RuntimeDirectory=linprint
RuntimeDirectoryMode=0750
RuntimeDirectoryPreserve=restart

[Install]
WantedBy=multi-user.target
"""


def systemd_running():
    return os.path.isdir("/run/systemd/system")


def service_install(cfg, quiet=False):
    if not systemd_running():
        fail("systemd läuft nicht – Autostart nicht möglich. Manuell starten:  linprint run")
        return False
    ensure_layout(cfg)
    target = os.path.join(cfg.root, "linprint.py")
    if os.path.abspath(SCRIPT_PATH) != target:
        shutil.copy2(SCRIPT_PATH, target)
        os.chmod(target, 0o755)
    install_guard(cfg)
    if not service_ids():
        subprocess.run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin",
                        "--home-dir", cfg.root, "--user-group", SERVICE_USER], check=True)
    for grp in filter(None, ("lp", cups_admin_group())):
        _run(["usermod", "-aG", grp, SERVICE_USER])
    own_tree(cfg.root)
    if not is_packaged():  # beim Debian-Paket kommt der Befehl als /usr/bin/linprint
        with open(WRAPPER_PATH, "w") as f:
            f.write(f'#!/bin/sh\nLINPRINT_ROOT="{cfg.root}" exec {sys.executable} "{target}" "$@"\n')
        os.chmod(WRAPPER_PATH, 0o755)
    with open(UNIT_PATH, "w") as f:
        f.write(unit_text(cfg))
    try:
        install_cups_helper(cfg)
        install_boot_helper(cfg)
    except OSError as e:
        warn(f"Hilfsdienste (CUPS-Installation, IP-Einrichtung, Boot-Partition) nicht eingerichtet: {e}")
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    _run(["systemctl", "enable", "linprint"])
    _run(["systemctl", "restart", "linprint"])
    for _ in range(10):
        time.sleep(1)
        en, ac = service_state()
        if ac == "active":
            break
    if not quiet or ac != "active":
        if ac == "active":
            ok(f"Dienst läuft, Autostart: {en}")
        else:
            fail(f"Dienst ist '{ac}'. Letzte Meldungen:")
            subprocess.run(["journalctl", "-u", "linprint", "-n", "25", "--no-pager"], check=False)
    return ac == "active"


def cmd_service(cfg, args):
    act = args.action
    if not shutil.which("systemctl") or not systemd_running():
        raise SystemExit("systemd läuft auf diesem System nicht – Dienst manuell starten:  linprint run")
    if act == "status":
        os.execvp("systemctl", ["systemctl", "status", "linprint", "--no-pager"])
    if act == "logs":
        os.execvp("journalctl", ["journalctl", "-u", "linprint", "-n", "100", "-f"])
    need_root(f"service {act}")
    if act == "install":
        service_install(cfg)
    elif act == "uninstall":
        systemctl("disable", "--now", "linprint")
        if os.path.exists(UNIT_PATH):
            os.remove(UNIT_PATH)
        systemctl("daemon-reload")
        print("Dienst entfernt (Dateien bleiben erhalten).")
    else:
        subprocess.run(["systemctl", act, "linprint"], check=False)
        subprocess.run(["systemctl", "--no-pager", "--lines=0", "status", "linprint"], check=False)

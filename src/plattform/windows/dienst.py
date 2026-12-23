# --- Windows (2.1.1): Firewall und Windows-Dienst --------------------------------------------------------
# Der Dienst läuft über einen kleinen Dienst-Wrapper (WinSW, bin\linprint-service.exe – ab 2.1.4 im Installer):
# startet „python linprint.py run“, startet bei Absturz neu, schreibt seine Meldungen nach logs\.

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


def _xml(s):
    return html.escape(str(s), quote=True)


def service_xml(cfg, target):
    """Einstellungen für den Dienst-Wrapper (gleicher Name wie die .exe, nur .xml)."""
    return f"""<service>
  <id>{SERVICE_NAME}</id>
  <name>LinPrint</name>
  <description>LinPrint Druckdienst (Zebra/ZPL, PDF, SVG)</description>
  <executable>{_xml(sys.executable)}</executable>
  <arguments>"{_xml(target)}" run</arguments>
  <workingdirectory>{_xml(cfg.root)}</workingdirectory>
  <env name="LINPRINT_ROOT" value="{_xml(cfg.root)}"/>
  <env name="PYTHONUNBUFFERED" value="1"/>
  <startmode>Automatic</startmode>
  <delayedAutoStart>false</delayedAutoStart>
  <onfailure action="restart" delay="5 sec"/>
  <resetfailure>1 hour</resetfailure>
  <stoptimeout>15 sec</stoptimeout>
  <logpath>{_xml(os.path.join(cfg.root, "logs"))}</logpath>
  <log mode="roll-by-size"><sizeThreshold>2048</sizeThreshold><keepFiles>3</keepFiles></log>
</service>
"""


def _wrapper(*args):
    return _run([SERVICE_EXE, *args], timeout=60)


def service_install(cfg, quiet=False):
    if not os.path.exists(SERVICE_EXE):
        fail(f"Dienst-Wrapper fehlt ({SERVICE_EXE}) – kommt mit dem Installer. Manuell starten:  linprint run")
        return False
    ensure_layout(cfg)
    target = os.path.join(cfg.root, "linprint.py")
    if os.path.abspath(SCRIPT_PATH) != os.path.abspath(target):
        shutil.copy2(SCRIPT_PATH, target)
    with open(os.path.splitext(SERVICE_EXE)[0] + ".xml", "w", encoding="utf-8") as f:
        f.write(service_xml(cfg, target))
    with open(WRAPPER_PATH, "w", encoding="utf-8") as f:   # „linprint …“ in der Eingabeaufforderung
        f.write(f'@echo off\r\nset "LINPRINT_ROOT={cfg.root}"\r\n"{sys.executable}" "{target}" %*\r\n')
    if "STATE" not in _sc_text("query", SERVICE_NAME):
        r = _wrapper("install")
        if r.returncode != 0:
            fail(f"Dienst nicht eingerichtet: {_out(r)}")
            return False
    r = firewall_open(cfg)
    if r and not quiet:
        ok(r)
    systemctl("enable", "linprint")
    _sc("stop", SERVICE_NAME)
    time.sleep(2)
    _sc("start", SERVICE_NAME)
    for _ in range(10):
        time.sleep(1)
        en, ac = service_state()
        if ac == "active":
            break
    if not quiet or ac != "active":
        if ac == "active":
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
        log_file = getattr(cfg, "log_file", "")
        for ln in (log_lines(cfg, 100) if log_file else []):
            print(ln)
        return
    need_root(f"service {act}")
    if act == "install":
        service_install(cfg)
    elif act == "uninstall":
        _sc("stop", SERVICE_NAME)
        r = _wrapper("uninstall") if os.path.exists(SERVICE_EXE) else _sc("delete", SERVICE_NAME)
        _run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE}"])
        print("Dienst entfernt (Dateien bleiben erhalten)." if r is not None and r.returncode == 0
              else "Dienst war nicht eingerichtet.")
    else:
        if act == "restart":
            _sc("stop", SERVICE_NAME)
            time.sleep(2)
            act = "start"
        _sc(act, SERVICE_NAME)
        time.sleep(1)
        en, ac = service_state()
        print(f"Dienst {SERVICE_NAME}: {ac}, Autostart: {en}")

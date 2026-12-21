# --------------------------------------------------------------------------
# Ports
# --------------------------------------------------------------------------

PORT_NAMES = {"api-http": ("api_port_http", "Druck-API (HTTP)"), "api-https": ("api_port_https", "Druck-API (HTTPS)"),
              "web-http": ("web_port_http", "Weboberfläche (HTTP)"), "web-https": ("web_port_https", "Weboberfläche (HTTPS)")}
PORT_ALIASES = {"api": "api-http", "web": "web-https", "http": "web-http", "https": "web-https"}


def port_listening(port, host="127.0.0.1"):
    return tcp_reachable(host, port, timeout=0.6)


def port_check(cfg, name, port):
    """Neuen Port prüfen (Weboberfläche): 1024–65535, nicht doppelt, nicht von einem anderen Programm belegt. Gibt den alten Port zurück."""
    if name not in PORT_NAMES:
        raise ValueError("Unbekannter Port")
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise ValueError("Port muss eine Zahl sein")
    if not 1024 <= port <= 65535:
        raise ValueError("Port 1024–65535 wählen")
    key, label = PORT_NAMES[name]
    old = cfg.getint("network", key)
    if port == old:
        raise ValueError(f"{label} verwendet bereits Port {port}")
    others = {cfg.getint("network", k): l for n, (k, l) in PORT_NAMES.items() if n != name}
    if port in others:
        raise ValueError(f"Port {port} wird schon von „{others[port]}“ verwendet")
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", port))
        s.close()
    except OSError:
        raise ValueError(f"Port {port} ist bereits von einem anderen Programm belegt")
    return old


def cmd_port(cfg, args):
    if args.action in ("show", None):
        fw = ""
        if shutil.which("ufw") and is_root():
            fw = _run(["ufw", "status"], timeout=5).stdout.decode()
        print(color("1", "Ports\n"))
        print(f"  {'Name':<11}{'Port':>7}   {'Zweck':<22}{'aktiv':<8}{'lauscht':<9}" + ("Firewall" if fw else ""))
        for n, (key, label) in PORT_NAMES.items():
            p = cfg.getint("network", key)
            enabled = cfg.getbool("network", "https_enabled" if "https" in n else "http_enabled")
            listen = port_listening(p)
            fwtxt = ""
            if fw:
                fwtxt = color("32", "offen") if re.search(rf"^{p}/tcp\s+ALLOW", fw, re.M) else (
                    color("33", "zu") if "Status: active" in fw else color("2", "inaktiv"))
            print(f"  {n:<11}{p:>7}   {label:<22}{(color('32', 'ja') if enabled else color('2', 'nein')):<17}"
                  f"{(color('32', 'ja') if listen else (color('31', 'nein') if enabled else color('2', '–'))):<18}{fwtxt}")
        print(color("2", "\n  Ändern: sudo linprint port set api-http 33598   ·   Namen: " + ", ".join(PORT_NAMES)))
        return
    name = PORT_ALIASES.get((args.name or "").lower(), (args.name or "").lower())
    if name not in PORT_NAMES or not args.port:
        raise SystemExit("Aufruf: sudo linprint port set NAME PORT   (NAME: " + ", ".join(PORT_NAMES) + ")")
    need_root("port set")
    key, label = PORT_NAMES[name]
    try:
        port = int(args.port)
    except ValueError:
        raise SystemExit("Port muss eine Zahl sein.")
    if not 1024 <= port <= 65535:
        raise SystemExit("Port 1024–65535 wählen (Ports unter 1024 darf der Dienst-Benutzer nicht öffnen).")
    old = cfg.getint("network", key)
    if port == old:
        print(f"{label} verwendet bereits Port {port}.")
        return
    others = {cfg.getint("network", k): l for n, (k, l) in PORT_NAMES.items() if n != name}
    if port in others:
        raise SystemExit(f"Port {port} wird schon von „{others[port]}“ verwendet.")
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", port))
        s.close()
    except OSError:
        raise SystemExit(f"Port {port} ist bereits von einem anderen Programm belegt (prüfen: ss -ltnp | grep {port}).")
    print(f"{label}: Port {old} → {color('1', str(port))}")
    if name.startswith("api"):
        warn("Das Befundportal bzw. die Arbeitsplätze erwarten die Druck-API meist auf 33598/33599 – "
             "nur ändern, wenn dort der neue Port eingetragen wird!")
    if not args.yes and not ask_yes("Ändern und Dienst neu starten?", False):
        raise SystemExit("Abgebrochen – nichts verändert.")
    cfg.set("network", key, str(port))
    cfg.save()
    fw = firewall_open(cfg)
    if fw:
        ok(fw)
    log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {key: f"{old} -> {port}"})
    if service_state()[1] == "active":
        systemctl("restart", "linprint")
        for _ in range(20):
            time.sleep(0.5)
            if port_listening(port):
                break
        (ok if port_listening(port) else fail)(f"Dienst lauscht {'jetzt' if port_listening(port) else 'NICHT'} auf Port {port}")
    print(color("2", "  Alten Port in der Firewall schliessen (falls gewünscht): sudo ufw delete allow " + f"{old}/tcp"))


# --------------------------------------------------------------------------
# Ping und Erreichbarkeit
# --------------------------------------------------------------------------

def _tcp_ms(host, port, timeout=1.5):
    t = time.time()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.time() - t) * 1000
    except OSError:
        return None


def resolve_target(cfg, target):
    """Drucker-Name, IP oder DNS-Name → (Adresse, Beschreibung, Druckereintrag)."""
    p = next((x for x in cfg.manual_printers() if x["name"].lower() == target.lower()), None)
    if p:
        if p.get("conn") == "usb":
            return "", f"Drucker {p['name']} (USB {p.get('device')})", p
        return p.get("ip", ""), f"Drucker {p['name']}", p
    try:
        ipaddress.ip_address(target)
        return target, "", None
    except ValueError:
        pass
    return target, "", None


def cmd_ping(cfg, args):
    target = args.target or sole_printer(cfg)
    if not target:
        raise SystemExit("Ziel angeben: linprint ping DRUCKER|IP|DNS-NAME")
    addr, desc, p = resolve_target(cfg, target)
    if p and not addr:
        print(f"{desc}: USB-Drucker – kein Netzwerk-Ping möglich. Zustand: linprint printer info {p['name']}")
        st, txt = quick_status(p)
        print(f"  Status: {txt}")
        return
    print(color("1", f"Ping {target}") + (color("2", f"  ({desc})") if desc else ""))
    t = time.time()
    try:
        infos = socket.getaddrinfo(addr, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        fail(f"Name nicht auflösbar: {addr} ({e.strerror}) – DNS prüfen: linprint test net")
        raise SystemExit(1)
    ips = list(dict.fromkeys(i[4][0] for i in infos))
    ip = next((i for i in ips if ":" not in i), ips[0])
    dns_ms = (time.time() - t) * 1000
    if ip != addr:
        ok(f"DNS: {addr} → {', '.join(ips[:4])}  ({dns_ms:.0f} ms)")
    ptr = ptr_name(ip, wait=2)
    print(f"  {color('2', 'Name (Reverse-DNS):')} {ptr or '–'}")
    print()
    if shutil.which("ping"):
        rc = subprocess.call(["ping", "-c", str(max(1, min(args.count, 100))), "-W", "2", ip])
        print()
        (ok if rc == 0 else fail)("antwortet auf Ping" if rc == 0 else "keine Antwort auf Ping (evtl. blockiert die Firewall ICMP)")
    else:
        warn("ping ist nicht installiert – nur TCP-Prüfung")
    ports = [(9100, "RAW/Zebra"), (80, "Web"), (443, "HTTPS"), (631, "IPP/CUPS"), (6101, "Zebra-Status")]
    if p:
        ports = [(int(p.get("port") or 9100), "Druckport")] + [x for x in ports if x[0] not in (int(p.get("port") or 9100), 443)]
    with concurrent.futures.ThreadPoolExecutor(len(ports)) as ex:
        res = list(ex.map(lambda pp: (pp, _tcp_ms(ip, pp[0])), ports))
    print("  " + "   ".join((color("32", f"✓ {port} {name} {ms:.0f} ms") if ms is not None else color("2", f"– {port} {name}"))
                           for (port, name), ms in res))
    if p and res[0][1] is None:
        fail(f"Druckport {res[0][0][0]} nicht erreichbar – Drucker an? Kabel/WLAN? IP geändert? → linprint discover")



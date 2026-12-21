# --------------------------------------------------------------------------
# Netzwerk: anzeigen (ifconfig), ändern (IP, DHCP, DNS, Hostname), testen
# --------------------------------------------------------------------------

NET_ROLLBACK_UNIT = "linprint-net-rollback"
NET_STATE = "/run/linprint-net-rollback.json"
DHCPCD_CONF = "/etc/dhcpcd.conf"
DHCPCD_BEGIN, DHCPCD_END = "# >>> LinPrint (linprint net set)", "# <<< LinPrint"


def default_route():
    """(Schnittstelle, Gateway) der Standardroute."""
    for ln in _read("/proc/net/route").splitlines()[1:]:
        f = ln.split()
        if len(f) > 2 and f[1] == "00000000":
            try:
                return f[0], socket.inet_ntoa(struct.pack("<L", int(f[2], 16)))
            except (ValueError, struct.error):
                return f[0], ""
    return "", ""


def dns_servers():
    return re.findall(r"^nameserver\s+(\S+)", _read("/etc/resolv.conf"), re.M)


def net_interfaces():
    """Schnittstellen mit Zustand, MAC, Adressen (DHCP/fest), Geschwindigkeit und Datenmenge."""
    out = []
    data = []
    if shutil.which("ip"):
        try:
            data = json.loads(_run(["ip", "-j", "addr", "show"], timeout=5).stdout.decode() or "[]")
        except (ValueError, OSError, subprocess.SubprocessError):
            data = []
    if not data:
        for name in sorted(os.listdir("/sys/class/net")) if os.path.isdir("/sys/class/net") else []:
            data.append({"ifname": name, "operstate": _read(f"/sys/class/net/{name}/operstate").strip().upper(),
                         "address": _read(f"/sys/class/net/{name}/address").strip(), "addr_info": []})
    for d in data:
        name = d.get("ifname", "")
        if name == "lo":
            continue
        sysd = f"/sys/class/net/{name}"
        speed = _read(f"{sysd}/speed").strip()
        wifi = os.path.isdir(f"{sysd}/wireless")
        addrs = []
        for a in d.get("addr_info", []):
            addrs.append({"family": a.get("family"), "ip": a.get("local"), "prefix": a.get("prefixlen"),
                          "dhcp": bool(a.get("dynamic")), "scope": a.get("scope", "")})
        if not d.get("addr_info"):  # ohne iproute2: IPv4 per ioctl lesen (DHCP unbekannt)
            try:
                import fcntl
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    req = struct.pack("256s", name[:15].encode())
                    addr = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, req)[20:24])
                    mask = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x891B, req)[20:24])
                addrs.append({"family": "inet", "ip": addr, "prefix": ipaddress.ip_network(f"0.0.0.0/{mask}").prefixlen,
                              "dhcp": None, "scope": "global"})
            except (OSError, ValueError, ImportError):
                pass
        e = {"name": name, "state": (d.get("operstate") or "").upper(), "mac": d.get("address", ""),
             "addrs": addrs, "speed": int(speed) if speed.lstrip("-").isdigit() and int(speed) > 0 else None,
             "wifi": wifi, "rx": int(_read(f"{sysd}/statistics/rx_bytes").strip() or 0),
             "tx": int(_read(f"{sysd}/statistics/tx_bytes").strip() or 0),
             "virtual": not os.path.exists(f"{sysd}/device")}
        if wifi and shutil.which("iwgetid"):
            try:
                e["ssid"] = _run(["iwgetid", "-r", name], timeout=3).stdout.decode().strip()
            except (OSError, subprocess.SubprocessError):
                pass
        out.append(e)
    return out


def net_backend():
    """Wer verwaltet das Netzwerk? networkmanager, dhcpcd, networkd, ifupdown oder ''."""
    def active(unit):
        return shutil.which("systemctl") and _run(["systemctl", "is-active", unit], timeout=5).stdout.decode().strip() == "active"
    if shutil.which("nmcli") and active("NetworkManager"):
        return "networkmanager"
    if active("dhcpcd"):
        return "dhcpcd"
    if active("systemd-networkd"):
        return "networkd"
    if os.path.exists("/etc/network/interfaces"):
        return "ifupdown"
    return ""


def nm_connection(iface):
    r = _run(["nmcli", "-t", "-f", "NAME,DEVICE", "connection", "show", "--active"], timeout=10)
    for ln in _out(r).splitlines():
        name, _, dev = ln.rpartition(":")
        if dev == iface:
            return name.replace("\\:", ":")
    return ""


def nm_get(con):
    fields = ["ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns", "ipv4.ignore-auto-dns"]
    r = _run(["nmcli", "-g", ",".join(fields), "connection", "show", con], timeout=10)
    vals = _out(r).splitlines() if r.returncode == 0 else []
    vals += [""] * (len(fields) - len(vals))
    return dict(zip(fields, (v.replace("\\:", ":").replace(" | ", ",") for v in vals)))


def _nm_args(values):
    args = []
    for k, v in values.items():
        args += [k, v]
    return args


def rollback_pending():
    try:
        with open(NET_STATE, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    if _run(["systemctl", "is-active", NET_ROLLBACK_UNIT + ".timer"], timeout=5).stdout.decode().strip() != "active":
        return None
    st["left"] = max(0, int(st.get("deadline", 0) - time.time()))
    return st


def _schedule_rollback(revert_sh, seconds, state):
    for u in (".timer", ".service"):
        _run(["systemctl", "stop", NET_ROLLBACK_UNIT + u], timeout=10)
    _run(["systemctl", "reset-failed", NET_ROLLBACK_UNIT + ".service"], timeout=10)
    r = _run(["systemd-run", f"--unit={NET_ROLLBACK_UNIT}", f"--on-active={seconds}s",
              "--timer-property=AccuracySec=1s", "/bin/sh", "-c", revert_sh + f"; rm -f {NET_STATE}"], timeout=15)
    if r.returncode != 0:
        raise PrintError("Sicherheits-Rückkehr konnte nicht geplant werden: " + _out(r))
    state["deadline"] = time.time() + seconds
    with open(NET_STATE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def _detached(cmd):
    """Befehl ausserhalb dieser Sitzung ausführen – läuft weiter, auch wenn die SSH-Verbindung abbricht."""
    if shutil.which("systemd-run"):
        return _run(["systemd-run", f"--unit=linprint-net-apply-{int(time.time())}", "--collect"] + cmd, timeout=20)
    return _run(cmd, timeout=60)


def _dhcpcd_block(conf_text):
    m = re.search(re.escape(DHCPCD_BEGIN) + r"\n(.*?)" + re.escape(DHCPCD_END) + r"\n?", conf_text, re.S)
    vals = {}
    if m:
        for ln in m.group(1).splitlines():
            ln = ln.strip()
            if ln.startswith("interface "):
                vals["interface"] = ln.split(None, 1)[1]
            elif ln.startswith("static ") and "=" in ln:
                k, _, v = ln[7:].partition("=")
                vals[k.strip()] = v.strip()
    return (conf_text[:m.start()] + conf_text[m.end():]) if m else conf_text, vals


def _dhcpcd_write(iface, vals):
    text = _read(DHCPCD_CONF)
    rest, _ = _dhcpcd_block(text)
    block = ""
    keep = {k: v for k, v in vals.items() if v and k != "interface"}
    if keep:
        block = f"{DHCPCD_BEGIN}\ninterface {iface}\n" + "".join(f"static {k}={v}\n" for k, v in keep.items()) + DHCPCD_END + "\n"
    with open(DHCPCD_CONF, "w", encoding="utf-8") as f:
        f.write(rest.rstrip("\n") + "\n\n" + block if block else rest)


def parse_ip_arg(value, netmask=None):
    if "/" not in value and netmask:
        value = f"{value}/{netmask}"
    elif "/" not in value:
        value += "/24"
    try:
        iface = ipaddress.ip_interface(value)
    except ValueError:
        raise SystemExit(f"Ungültige Adresse: {value}  (Beispiel: 192.168.1.50/24)")
    if iface.version != 4:
        raise SystemExit("Nur IPv4 kann hier fest eingestellt werden.")
    if iface.ip in (iface.network.network_address, iface.network.broadcast_address) and iface.network.prefixlen < 31:
        raise SystemExit(f"{iface.ip} ist Netz- oder Broadcast-Adresse von {iface.network}.")
    return iface


def _split_dns(v):
    out = []
    for x in re.split(r"[,\s]+", v or ""):
        if not x:
            continue
        try:
            out.append(str(ipaddress.ip_address(x)))
        except ValueError:
            raise SystemExit(f"Ungültiger DNS-Server: {x}")
    return out


def print_net(cfg):
    gw_if, gw = default_route()
    backend = net_backend()
    print(color("1", "Netzwerk\n"))
    for e in net_interfaces():
        up = e["state"] in ("UP", "UNKNOWN") and any(a["family"] == "inet" for a in e["addrs"])
        state = color("32", "● verbunden") if up else (color("33", "● ohne IP") if e["state"] == "UP" else color("2", "○ getrennt"))
        kind = "WLAN" + (f" „{e['ssid']}“" if e.get("ssid") else "") if e["wifi"] else ("virtuell" if e["virtual"] else "LAN")
        speed = f"{e['speed']} Mbit/s" if e["speed"] else ""
        star = color("38;5;37", " ★ Standardroute") if e["name"] == gw_if else ""
        print(f"  {color('1', e['name']):<18} {state}  {color('2', ' · '.join(x for x in (kind, speed) if x))}{star}")
        if e["mac"]:
            print(f"      MAC        {e['mac']}")
        for a in e["addrs"]:
            if a["family"] == "inet":
                print(f"      IPv4       {a['ip']}/{a['prefix']}  " + color("2", "" if a["dhcp"] is None else "(DHCP)" if a["dhcp"] else "(fest)"))
        v6 = [a for a in e["addrs"] if a["family"] == "inet6"]
        for a in v6[:2]:
            print(f"      IPv6       {a['ip']}/{a['prefix']}" + color("2", f"  ({a['scope']})" if a["scope"] else ""))
        print(color("2", f"      Daten      empfangen {_bytes(e['rx'])} · gesendet {_bytes(e['tx'])}"))
    host = socket.gethostname()
    print()
    kv = lambda k, v: print(f"  {color('38;5;110', (k + ':').ljust(14))} {v}")
    kv("Gateway", f"{gw or '–'}" + (f" über {gw_if}" if gw_if else ""))
    kv("DNS", ", ".join(dns_servers()) or "–")
    kv("Hostname", f"{host}  ·  {host}.local" + (f"  ·  {socket.getfqdn()}" if "." in socket.getfqdn() else ""))
    names = {"networkmanager": "NetworkManager", "dhcpcd": "dhcpcd", "networkd": "systemd-networkd", "ifupdown": "ifupdown"}
    nm_txt = names.get(backend, "unbekannt")
    if backend == "networkmanager" and gw_if:
        con = nm_connection(gw_if)
        if con:
            nm_txt += f" (Verbindung „{con}“, {'DHCP' if nm_get(con)['ipv4.method'] == 'auto' else 'feste IP'})"
    kv("Verwaltung", nm_txt)
    ip = primary_ip()
    proto = "https" if cfg.getbool("network", "https_enabled") else "http"
    wport = cfg.get("network", "web_port_https" if proto == "https" else "web_port_http")
    kv("LinPrint", f"{proto}://{ip}:{wport}  ·  Druck-API http://{ip}:{cfg.get('network', 'api_port_http')}/")
    rb = rollback_pending()
    if rb:
        print(color("33", f"\n  ! Netzwerkänderung nicht bestätigt – automatische Rückkehr in {rb['left']} s."
                          f"  Bestätigen: sudo linprint net confirm"))
    print()


def cmd_net(cfg, args):
    a = args.action
    if a in ("show", None):
        return print_net(cfg)
    if a == "test":
        return run_checks("Netzwerk & Internet", net_checks(cfg))
    if a == "template":
        bd = next((d for d in ("/boot/firmware", "/boot") if os.path.isdir(d)), "")
        if bd and is_root() and not os.path.exists(os.path.join(bd, "linprint-netz.txt")):
            with open(os.path.join(bd, "linprint-netz.txt"), "w", encoding="utf-8", newline="\r\n") as f:
                f.write(NETZ_TEMPLATE)
            ok(f"Vorlage abgelegt: {bd}/linprint-netz.txt" + (" (am PC als Laufwerk „bootfs“ sichtbar)" if is_raspberry_pi() else ""))
        else:
            print(NETZ_TEMPLATE)
        return
    if a == "confirm":
        need_root("net confirm")
        if not rollback_pending():
            print("Keine Netzwerkänderung wartet auf Bestätigung.")
            return
        for u in (".timer", ".service"):
            _run(["systemctl", "stop", NET_ROLLBACK_UNIT + u], timeout=10)
        try:
            os.remove(NET_STATE)
        except OSError:
            pass
        ok("Neue Netzwerkeinstellungen bestätigt – sie bleiben dauerhaft.")
        log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {"network": "bestätigt"})
        _cert_hint(cfg)
        return
    if a == "rollback":
        need_root("net rollback")
        if not rollback_pending():
            raise SystemExit("Keine Netzwerkänderung, die zurückgesetzt werden kann.")
        _run(["systemctl", "stop", NET_ROLLBACK_UNIT + ".timer"], timeout=10)
        _run(["systemctl", "start", NET_ROLLBACK_UNIT + ".service"], timeout=60)
        ok("Vorherige Netzwerkeinstellungen wiederhergestellt.")
        return
    # --- set
    what = (args.values[:1] or [""])[0].lower()
    vals = args.values[1:]
    if what not in ("ip", "dhcp", "dns", "hostname"):
        raise SystemExit("Aufruf: linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1 [--dns 192.168.1.1]\n"
                         "        linprint net set dhcp  ·  linprint net set dns 192.168.1.1,1.1.1.1  ·  linprint net set hostname NAME")
    need_root(f"net set {what}")
    if what == "hostname":
        return _set_hostname(cfg, vals[0] if vals else "", args.yes)
    iface = args.iface or default_route()[0] or next((e["name"] for e in net_interfaces() if not e["virtual"]), "")
    if not iface:
        raise SystemExit("Keine Netzwerkschnittstelle gefunden – mit --iface eth0 angeben.")
    backend = net_backend()
    if backend not in ("networkmanager", "dhcpcd"):
        raise SystemExit(f"Netzwerkverwaltung „{backend or 'unbekannt'}“ wird für Änderungen nicht unterstützt "
                         "(nur NetworkManager und dhcpcd).\n"
                         "Bitte manuell ändern, z.B. /etc/network/interfaces oder /etc/systemd/network/.")
    cur_ip = next((f"{x['ip']}/{x['prefix']}" for e in net_interfaces() if e["name"] == iface
                   for x in e["addrs"] if x["family"] == "inet"), "–")
    new = {}
    if what == "ip":
        if not vals:
            raise SystemExit("IP-Adresse fehlt, z.B.: sudo linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1")
        ipi = parse_ip_arg(vals[0], args.netmask)
        gw = args.gateway or default_route()[1]
        if not gw:
            raise SystemExit("Gateway fehlt: --gateway 192.168.1.1")
        try:
            if ipaddress.ip_address(gw) not in ipi.network:
                warn(f"Gateway {gw} liegt nicht im Netz {ipi.network} – bitte prüfen.")
        except ValueError:
            raise SystemExit(f"Ungültiges Gateway: {gw}")
        dns = _split_dns(args.dns) if args.dns else dns_servers()[:2] or [gw]
        new = {"ip": str(ipi), "gateway": gw, "dns": dns}
        desc = f"feste IP {ipi}  ·  Gateway {gw}  ·  DNS {', '.join(dns)}"
    elif what == "dhcp":
        new = {"dhcp": True}
        desc = "IP-Adresse automatisch (DHCP)"
    else:
        dns = _split_dns(" ".join(vals) or args.dns)
        if not dns:
            raise SystemExit("DNS-Server angeben, z.B.: sudo linprint net set dns 192.168.1.1,1.1.1.1")
        new = {"dns": dns}
        desc = f"DNS {', '.join(dns)}"
    print(color("1", f"\nNetzwerk ändern ({iface}, {backend})"))
    print(f"  bisher:  {cur_ip} · Gateway {default_route()[1] or '–'} · DNS {', '.join(dns_servers()) or '–'}")
    print(f"  neu:     {desc}\n")
    if what in ("ip", "dhcp"):
        warn("Ändert sich die IP, müssen Portal-/Browser-Einstellungen, die LinPrint per IP ansprechen, angepasst werden.")
        warn("Das HTTPS-Zertifikat enthält die alte IP – danach: sudo linprint cert status")
    if os.environ.get("SSH_CONNECTION"):
        warn("Du bist per SSH verbunden: die Verbindung bricht ab, wenn sich die IP ändert. Danach neu verbinden und "
             "innerhalb der Frist „sudo linprint net confirm“ ausführen.")
    secs = max(30, min(args.timeout, 900))
    if not args.no_rollback:
        print(color("2", f"  Sicherheitsnetz: ohne Bestätigung werden nach {secs} s die alten Einstellungen wiederhergestellt."))
    if not args.yes and not ask_yes("Jetzt übernehmen?", False):
        raise SystemExit("Abgebrochen – nichts verändert.")
    if backend == "networkmanager":
        con = nm_connection(iface)
        if not con:
            raise SystemExit(f"Keine aktive NetworkManager-Verbindung für {iface}.")
        old = nm_get(con)
        if what == "ip":
            change = {"ipv4.method": "manual", "ipv4.addresses": new["ip"], "ipv4.gateway": new["gateway"],
                      "ipv4.dns": ",".join(new["dns"]), "ipv4.ignore-auto-dns": "yes"}
        elif what == "dhcp":
            change = {"ipv4.method": "auto", "ipv4.addresses": "", "ipv4.gateway": "", "ipv4.dns": "",
                      "ipv4.ignore-auto-dns": "no"}
        else:
            change = {"ipv4.dns": ",".join(new["dns"]), "ipv4.ignore-auto-dns": "yes"}
        # Reihenfolge: bei „auto“ zuerst die Methode, bei „manual“ zuerst die Adresse
        revert_vals = {k: old.get(k, "") for k in change}
        if revert_vals.get("ipv4.method") == "auto":
            revert_vals = {"ipv4.method": "auto", **{k: v for k, v in revert_vals.items() if k != "ipv4.method"}}
        revert = ("nmcli connection modify " + shlex_join([con] + _nm_args(revert_vals))
                  + " && nmcli connection up " + shlex_join([con]))
        if not args.no_rollback:
            _schedule_rollback(revert, secs, {"backend": backend, "iface": iface, "old": old, "new": new})
        r = _run(["nmcli", "connection", "modify", con] + _nm_args(change), timeout=20)
        if r.returncode != 0:
            _run(["systemctl", "stop", NET_ROLLBACK_UNIT + ".timer"], timeout=10)
            raise SystemExit("NetworkManager hat die Änderung abgelehnt: " + _out(r))
        _detached(["nmcli", "connection", "up", con])
    else:  # dhcpcd
        text = _read(DHCPCD_CONF)
        _, cur = _dhcpcd_block(text)
        bak = DHCPCD_CONF + ".linprint-bak"
        shutil.copy2(DHCPCD_CONF, bak)
        if what == "ip":
            cur.update(ip_address=new["ip"], routers=new["gateway"], domain_name_servers=" ".join(new["dns"]))
        elif what == "dhcp":
            cur = {}
        else:
            cur["domain_name_servers"] = " ".join(new["dns"])
        revert = f"cp {bak} {DHCPCD_CONF} && systemctl restart dhcpcd"
        if not args.no_rollback:
            _schedule_rollback(revert, secs, {"backend": backend, "iface": iface, "new": new})
        _dhcpcd_write(iface, cur)
        _detached(["systemctl", "restart", "dhcpcd"])
    log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {"network": desc, "iface": iface})
    print()
    ok(f"Übernommen: {desc}")
    if args.no_rollback:
        return
    print(f"  Prüfen: Ist LinPrint unter der neuen Adresse erreichbar? Dann bestätigen (Frist {secs} s):")
    print(f"     {color('1', 'sudo linprint net confirm')}   ·   sofort zurück: sudo linprint net rollback")
    if sys.stdin.isatty():
        print("  Oder hier mit j + Enter bestätigen: ", end="", flush=True)
        ready, _, _ = select.select([sys.stdin], [], [], secs - 5)
        if ready and sys.stdin.readline().strip().lower().startswith(("j", "y")):
            args.action = "confirm"
            cmd_net(cfg, args)
        elif not ready:
            print("\n  Keine Bestätigung – die alten Einstellungen werden wiederhergestellt.")


def shlex_join(parts):
    import shlex
    return " ".join(shlex.quote(p) for p in parts)


def _set_hostname(cfg, name, yes=False):
    if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?", name or ""):
        raise SystemExit("Ungültiger Hostname (Buchstaben, Ziffern, Bindestrich; max. 63 Zeichen), z.B. praxis-drucker")
    old = socket.gethostname()
    print(f"Hostname: {old} → {color('1', name)}   (im Netz: {name}.local)")
    if not yes and not ask_yes("Übernehmen?", True):
        raise SystemExit("Abgebrochen.")
    r = _run(["hostnamectl", "set-hostname", name], timeout=15) if shutil.which("hostnamectl") else None
    if not r or r.returncode != 0:
        with open("/etc/hostname", "w") as f:
            f.write(name + "\n")
        _run(["hostname", name])
    hosts = _read("/etc/hosts")
    if re.search(r"^127\.0\.1\.1\s", hosts, re.M):
        hosts = re.sub(r"^127\.0\.1\.1\s.*$", f"127.0.1.1\t{name}", hosts, flags=re.M)
    else:
        hosts += f"\n127.0.1.1\t{name}\n"
    with open("/etc/hosts", "w") as f:
        f.write(hosts)
    if shutil.which("systemctl"):
        _run(["systemctl", "restart", "avahi-daemon"], timeout=20)
    log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {"hostname": f"{old} -> {name}"})
    ok(f"Hostname geändert: {name} (Bonjour: {name}.local)")
    _cert_hint(cfg)


def _cert_hint(cfg):
    missing = cert_missing_names(cfg)
    if missing:
        warn("Das HTTPS-Zertifikat passt nicht mehr (fehlt: " + ", ".join(missing) + ").")
        print("    Neu erstellen: sudo linprint cert renew   (Browser müssen dem neuen Zertifikat danach wieder vertrauen)")



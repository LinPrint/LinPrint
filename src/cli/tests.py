# --------------------------------------------------------------------------
# Tests: Druck-API, Netzwerk, Portale
# --------------------------------------------------------------------------

def run_checks(title, checks):
    print(color("1", title))
    icons = {"ok": color("32", "✓"), "warn": color("33", "!"), "error": color("31", "✗"), "info": color("2", "·")}
    for level, label, detail in checks:
        print(f"  {icons.get(level, '·')} {label:<34} {color('2', detail)}")
    bad = sum(1 for c in checks if c[0] == "error")
    print()
    return bad


def _local_get(url, headers=None, method="GET"):
    ctx = ssl._create_unverified_context()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, headers=headers or {}, method=method)
    t = time.time()
    try:
        with opener.open(req, timeout=5) as r:
            return r.status, r.read(200000), dict(r.headers), (time.time() - t) * 1000
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000), dict(e.headers), (time.time() - t) * 1000


def api_checks(cfg):
    out = []
    key = cfg.get("security", "api_key", "")
    hdr = {"X-Api-Key": key} if key else {}
    bases = []
    if cfg.getbool("network", "http_enabled"):
        bases.append(("HTTP", f"http://127.0.0.1:{cfg.get('network', 'api_port_http')}"))
        if cfg.getbool("network", "https_enabled") and cfg.getbool("network", "tls_autodetect"):
            bases.append(("HTTPS auf HTTP-Port", f"https://127.0.0.1:{cfg.get('network', 'api_port_http')}"))
    if cfg.getbool("network", "https_enabled"):
        bases.append(("HTTPS", f"https://127.0.0.1:{cfg.get('network', 'api_port_https')}"))
    for label, base in bases:
        try:
            code, body, _, ms = _local_get(base + "/health")
            h = json.loads(body or b"{}")
            out.append(("ok" if code == 200 else "warn", f"Druck-API {label}", f"{base}/health → {code} in {ms:.0f} ms, Status {h.get('status', '?')}"))
        except Exception as e:
            out.append(("error", f"Druck-API {label}", f"{base} antwortet nicht ({e})"))
            continue
        try:
            code, body, _, ms = _local_get(base + "/getPrinters", hdr)
            if code == 200:
                d = json.loads(body)
                out.append(("ok", f"  getPrinters ({label})", f"{len(d.get('printers', []))} Drucker, Etikett: {d.get('label') or '–'}, "
                                                              f"Dokument: {d.get('document') or '–'} ({ms:.0f} ms)"))
            else:
                out.append(("warn" if code in (401, 403) else "error", f"  getPrinters ({label})", f"HTTP {code}: {body[:80]!r}"))
        except Exception as e:
            out.append(("error", f"  getPrinters ({label})", str(e)))
    ip = primary_ip()
    if ip != "127.0.0.1":
        ms = _tcp_ms(ip, cfg.getint("network", "api_port_http"))
        out.append(("ok" if ms is not None else "error", "Erreichbar über LAN-IP", f"{ip}:{cfg.get('network', 'api_port_http')}"
                    + (f" ({ms:.0f} ms)" if ms is not None else " – Bind-Adresse/Firewall prüfen")))
    if bases:
        try:
            code, _, h, _ = _local_get(bases[0][1] + "/getPrinters", {"Origin": "https://portal.example", "Access-Control-Request-Method": "GET",
                                                                     "Access-Control-Request-Private-Network": "true"}, method="OPTIONS")
            pna = h.get("Access-Control-Allow-Private-Network") == "true"
            acao = h.get("Access-Control-Allow-Origin", "")
            out.append(("ok" if pna and acao else "warn", "Browser-Freigabe (CORS/PNA)",
                        "Chrome/Edge dürfen aus dem Portal drucken" if pna and acao else
                        f"Origin erlaubt: {acao or 'nein'}, Private-Network: {'ja' if pna else 'nein'} – security.cors_origins prüfen"))
        except Exception as e:
            out.append(("warn", "Browser-Freigabe (CORS/PNA)", str(e)))
    if cfg.get("security", "api_allow"):
        out.append(("info", "Freigegebene PCs/Netze", cfg.get("security", "api_allow")))
    if key:
        out.append(("info", "API-Token", "aktiv – Portal muss X-Api-Key mitsenden"))
    try:
        org = internal_call(cfg, "/internal/origins")
        for o in org.get("origins", [])[:5]:
            out.append(("info", "Portal zuletzt gesehen", f"{o['origin']} von {o['ip']}, {_when(o['last'])}"))
        if not org.get("origins") and org.get("clients"):
            c = org["clients"][0]
            out.append(("info", "Letzte Anfrage", f"{c['ip']} ({c['browser'] or c['agent'][:30]}), {_when(c['last'])}"))
    except PrintError as e:
        out.append(("error", "LinPrint-Dienst", str(e)))
    return out


def check_url(url, timeout=6):
    """DNS, TCP, TLS (Zertifikat) und HTTP eines Dienstes prüfen. Gibt [(Stufe, Bezeichnung, Detail)]."""
    import http.client
    u = urlparse(url if "://" in url else "https://" + url)
    host, https = u.hostname or "", u.scheme == "https"
    port = u.port or (443 if https else 80)
    out = []
    t = time.time()
    try:
        ips = list(dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)))
        out.append(("ok", "DNS", f"{host} → {', '.join(ips[:3])} ({(time.time() - t) * 1000:.0f} ms)"))
    except socket.gaierror as e:
        return out + [("error", "DNS", f"{host} nicht auflösbar ({e.strerror}) – DNS-Server prüfen")]
    ms = _tcp_ms(host, port, timeout)
    if ms is None:
        return out + [("error", "Verbindung", f"Port {port} nicht erreichbar – Firewall/Proxy?")]
    out.append(("ok", "Verbindung", f"Port {port} in {ms:.0f} ms"))
    ctx = ssl.create_default_context()
    if https:
        try:
            with socket.create_connection((host, port), timeout=timeout) as s:
                with ctx.wrap_socket(s, server_hostname=host) as tl:
                    cert = tl.getpeercert()
                    ver = tl.version()
            exp = datetime.datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
            days = (exp - datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)).days
            issuer = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "?")
            out.append(("ok" if days > 14 else "warn", "Zertifikat", f"gültig, {ver}, Aussteller {issuer}, noch {days} Tage"))
        except ssl.SSLCertVerificationError as e:
            hint = " – evtl. SSL-Inspektion der Firewall (deren Zertifikat fehlt auf diesem Gerät)" if "self" in str(e) or "issuer" in str(e) else ""
            out.append(("error", "Zertifikat", f"{e.verify_message}{hint}"))
            ctx = ssl._create_unverified_context()
        except (ssl.SSLError, OSError) as e:
            out.append(("error", "TLS", str(e)))
            return out
    try:
        cls = http.client.HTTPSConnection if https else http.client.HTTPConnection
        conn = cls(host, port, timeout=timeout, **({"context": ctx} if https else {}))
        t = time.time()
        conn.request("GET", u.path or "/", headers={"User-Agent": f"LinPrint/{VERSION} (Verbindungstest)"})
        r = conn.getresponse()
        ms = (time.time() - t) * 1000
        conn.close()
        lvl = "ok" if r.status < 400 else ("warn" if r.status < 500 else "error")
        loc = r.getheader("Location")
        out.append((lvl, "HTTP", f"{r.status} {r.reason} in {ms:.0f} ms" + (f" → {loc[:60]}" if loc else "")))
    except Exception as e:
        out.append(("error", "HTTP", str(e)))
    return out


def net_checks(cfg):
    out = []
    gw_if, gw = default_route()
    ifs = {e["name"]: e for e in net_interfaces()}
    e = ifs.get(gw_if)
    v4 = [a for a in (e or {}).get("addrs", []) if a["family"] == "inet"]
    out.append(("ok" if v4 else "error", "Netzwerkkarte", f"{gw_if or '–'}: " + (", ".join(f"{a['ip']}/{a['prefix']}" for a in v4) or "keine IPv4-Adresse")))
    if gw:
        has_ping = bool(shutil.which("ping"))
        rc = subprocess.call(["ping", "-c", "1", "-W", "2", gw], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) \
            if has_ping else (0 if _tcp_ms(gw, 80) is not None or _tcp_ms(gw, 443) is not None else 1)
        out.append(("ok" if rc == 0 else "warn", "Gateway / Router", f"{gw} " + (
            "antwortet" if rc == 0 else "antwortet nicht auf Ping" if has_ping else "nicht per TCP 80/443 erreichbar (ping fehlt)")))
    else:
        out.append(("error", "Gateway / Router", "keine Standardroute"))
    t = time.time()
    try:
        socket.getaddrinfo("github.com", 443)
        out.append(("ok", "DNS-Auflösung", f"{', '.join(dns_servers()) or 'System'} ({(time.time() - t) * 1000:.0f} ms)"))
    except socket.gaierror as e:
        out.append(("error", "DNS-Auflösung", f"fehlgeschlagen ({e.strerror}) – DNS: {', '.join(dns_servers()) or '–'}"))
    ms = _tcp_ms("github.com", 443, 4)
    out.append(("ok" if ms is not None else "warn", "Internet (Updates)", f"github.com:443 in {ms:.0f} ms" if ms is not None else "nicht erreichbar"))
    try:
        r = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True, timeout=3)
        out.append(("ok" if r.stdout.strip() == "yes" else "warn", "Uhrzeit synchronisiert",
                    "ja" if r.stdout.strip() == "yes" else "nein – Zertifikatsprüfungen können fehlschlagen"))
    except (OSError, subprocess.SubprocessError):
        pass
    if shutil.which("systemctl"):
        av = _run(["systemctl", "is-active", "avahi-daemon"], timeout=5).stdout.decode().strip()
        out.append(("ok" if av == "active" else "warn", "Bonjour (mDNS)", f"{socket.gethostname()}.local " + ("aktiv" if av == "active" else "aus")))
    return out


def cmd_test(cfg, args):
    what = getattr(args, "what", None) or "print"
    target = getattr(args, "target", None)
    if what in ("api", "all"):
        bad = run_checks("Druck-API (wie ein Arbeitsplatz)", api_checks(cfg))
        if what == "api":
            raise SystemExit(1 if bad else 0)
    if what in ("net", "network", "connection", "all"):
        bad = run_checks("Netzwerk & Internet", net_checks(cfg))
        if what != "all":
            raise SystemExit(1 if bad else 0)
    if what in ("portal", "url", "all"):
        targets = [target] if target and what != "all" else [t.strip() for t in cfg.get("diagnose", "targets", "").split(",") if t.strip()]
        if not targets:
            print(color("1", "Portale / Dienste"))
            print("  Keine Adressen eingetragen. Einmal hinterlegen (mehrere mit Komma):")
            print("    sudo linprint config set diagnose.targets https://portal.example.ch,https://labor.example.ch")
            print("  Oder direkt testen: linprint test portal https://portal.example.ch\n")
        bad = 0
        for t in targets:
            bad += run_checks(f"Dienst {t}", check_url(t))
        if what != "all":
            raise SystemExit(1 if bad else 0)
        return
    # --- Testdruck
    printer = getattr(args, "printer", None) or target
    if args.file:
        with open(args.file, "rb") as f:
            data = f.read()
        kind = None if args.type == "auto" else args.type
    elif args.type == "zpl":
        data, kind = make_test_zpl(printer or "label", cfg), "zpl"
    else:
        data, kind = make_test_pdf(["LinPrint Testdruck", f"Host: {socket.gethostname()}",
                                    f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}"]), "pdf"
    if printer and args.type == "pdf" and not args.file:
        raw = next((p for p in cfg.manual_printers() if p["name"] == printer), None)
        if raw and raw.get("language") == "zpl":
            data, kind = make_test_zpl(printer, cfg), "zpl"  # Zebra: Testetikett statt A4-Seite
    setup_logging(cfg, console=True)
    t = time.time()
    job = print_document(cfg, data, kind=kind, printer=printer, copies=args.copies, source="cli")
    print(f"{color('32', '✓')} Testdruck an {job['printer']} gesendet ({(time.time() - t) * 1000:.0f} ms) – {job['message']}"
          + (f"  [{job['route']}]" if job.get("route") else ""))
    if job.get("warning"):
        warn(job["warning"])
    tw = TEST_WIDTH_WARN.get(printer or "") if kind == "zpl" else None
    if tw:
        warn(f"Format + Rand links ({tw[0]} Punkte) ist breiter als die Druckbreite des Druckers ({tw[1]} Punkte) – "
             f"rechts wird abgeschnitten. Rand links verkleinern: linprint printer label {printer} --fit fixed --fix B,H,L,O")



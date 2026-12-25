# ==========================================================================
# Druckersuche
# ==========================================================================

def _ber_len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, val):
    return bytes([tag]) + _ber_len(len(val)) + val


def _ber_int(i):
    return _tlv(0x02, i.to_bytes(max(1, (i.bit_length() + 8) // 8), "big", signed=True))


def _ber_oid(oid):
    p = [int(x) for x in oid.split(".")]
    out = bytearray([40 * p[0] + p[1]])
    for n in p[2:]:
        chunk = [n & 0x7F]
        n >>= 7
        while n:
            chunk.append(0x80 | (n & 0x7F))
            n >>= 7
        out += bytes(reversed(chunk))
    return _tlv(0x06, bytes(out))


def snmp_message(oids, community="public", reqid=1, pdu_tag=0xA0, values=None):
    vbs = b"".join(_tlv(0x30, _ber_oid(o) + (_tlv(0x04, values[i].encode()) if values else b"\x05\x00"))
                   for i, o in enumerate(oids))
    pdu = _tlv(pdu_tag, _ber_int(reqid) + _ber_int(0) + _ber_int(0) + _tlv(0x30, vbs))
    return _tlv(0x30, _ber_int(1) + _tlv(0x04, community.encode()) + pdu)


def _ber_read(data, i=0):
    tag, ln = data[i], data[i + 1]
    i += 2
    if ln & 0x80:
        n = ln & 0x7F
        ln = int.from_bytes(data[i:i + n], "big")
        i += n
    return tag, data[i:i + ln], i + ln


def _ber_children(data):
    out, i = [], 0
    while i < len(data):
        t, v, i = _ber_read(data, i)
        out.append((t, v))
    return out


def snmp_parse(resp):
    _, msg, _ = _ber_read(resp)
    parts = _ber_children(msg)
    pdu = _ber_children(parts[2][1])
    vals = []
    for _, vb in _ber_children(pdu[3][1]):
        t, v = _ber_children(vb)[1]
        vals.append(v.replace(b"\x00", b"").decode("utf-8", "replace").strip() if t == 0x04 else None)
    return vals


SNMP_OIDS = ["1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.5.0", "1.3.6.1.2.1.25.3.2.1.3.1"]


def snmp_get(ip, oids=SNMP_OIDS, timeout=0.8, retries=1, port=161):
    reqid = random.randint(1, 2 ** 30)
    msg = snmp_message(oids, reqid=reqid)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        for _ in range(retries + 1):
            try:
                s.sendto(msg, (ip, port))
                data, _ = s.recvfrom(65535)
                return snmp_parse(data)
            except (socket.timeout, OSError):
                continue
            except Exception:
                return None
    return None


SKIP_IFACES = ("lo", "docker", "veth", "br-", "virbr", "vnet", "cni", "flannel", "tailscale", "zt", "wg")


#@plattform netze.py


def local_ips():
    ips = {"127.0.0.1"} | {n[2] for n in local_networks()}
    try:
        ips.add(socket.gethostbyname(socket.gethostname()))
    except Exception:
        pass
    return sorted(ips)


LABEL_RE = re.compile(r"zebra|zpl|\b(zd|zt|gk|gx|zq|zm|zc|zxp|zr|zp)\d", re.I)


def _unescape_avahi(s):
    return re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1))), s)


def avahi_discover(timeout=8):
    if not shutil.which("avahi-browse"):
        return []

    def browse(svc):
        try:
            r = _run(["avahi-browse", "-rpt", svc], timeout=timeout)
        except subprocess.TimeoutExpired:
            return []
        res = []
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            f = line.split(";")
            if len(f) < 10 or f[0] != "=" or f[2] != "IPv4":
                continue
            txt = dict(re.findall(r'"([^"=]+)=([^"]*)"', f[9]))
            ip, port, rp = f[7], f[8], txt.get("rp", "")
            uri = {"_ipp._tcp": f"ipp://{ip}:{port}/{rp or 'ipp/print'}",
                   "_ipps._tcp": f"ipps://{ip}:{port}/{rp or 'ipp/print'}",
                   "_pdl-datastream._tcp": f"socket://{ip}:{port}",
                   "_printer._tcp": f"lpd://{ip}/{rp or 'queue'}"}[svc]
            res.append({"ip": ip, "host": f[6].rstrip("."), "name": _unescape_avahi(f[3]),
                        "model": txt.get("ty", ""), "service": svc, "uri": uri, "port": int(port)})
        return res

    found = []
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for r in ex.map(browse, ["_ipp._tcp", "_ipps._tcp", "_pdl-datastream._tcp", "_printer._tcp"]):
            found += r
    return found


def lpinfo_devices(timeout=15):
    if not shutil.which("lpinfo"):
        return []
    try:
        r = _run(["lpinfo", "-l", "-v", "--timeout", "8"], timeout=timeout)
    except subprocess.TimeoutExpired:
        return []
    devs, cur = [], None
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        m = re.match(r"^Device:\s*uri\s*=\s*(\S+)", line)
        if m:
            cur = {"uri": m.group(1)}
            devs.append(cur)
            continue
        m = re.match(r"^\s+(\w[\w-]*)\s*=\s*(.*)$", line)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2).strip()
    return [d for d in devs if "://" in d["uri"]]


class Discovery:
    PORTS = (9100, 631, 515)

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "progress": 0, "total": 0, "results": [], "error": "",
                      "started": None, "finished": None, "networks": [], "step": ""}
        self.run_id = 0   # 2.1.5: abgebrochene Suchen laufen still aus, ihre Ergebnisse zählen nicht mehr

    def snapshot(self, cfg=None):
        with self.lock:
            snap = json.loads(json.dumps(self.state))
        if cfg is not None and snap.get("results"):
            # 2.0.5: Ergebnisse stammen evtl. von vor dem Hinzufügen → „eingerichtet“ bei jeder Abfrage neu bestimmen
            conf_ips, conf_uris = _configured_index(cfg)
            for e in snap["results"]:
                conf = conf_ips.get(e.get("ip")) if e.get("ip") else ""
                if not conf and e.get("device"):
                    conf = conf_uris.get("usbdev:" + e.get("usb_id", "")) or conf_uris.get("usbdev:" + e["device"])
                e["configured"] = conf or next((n for u, n in conf_uris.items() if u in (e.get("uris") or {}).values()), "")
        return snap

    def start(self, cfg, subnets=None, scan=True):
        with self.lock:
            if self.state["running"]:
                return False
            self.run_id += 1
            self.state.update(running=True, progress=0, total=0, results=[], error="", step="usb", background=False,
                              started=datetime.datetime.now().isoformat(timespec="seconds"), finished=None)
        threading.Thread(target=self._run, args=(cfg, subnets, scan, self.run_id), name="discovery", daemon=True).start()
        return True

    def cancel(self):
        """Suche abbrechen – bisher gefundene Drucker bleiben in der Liste."""
        with self.lock:
            if self.state["running"]:
                self.run_id += 1
                self.state.update(running=False, step="", finished=datetime.datetime.now().isoformat(timespec="seconds"))

    def _run(self, cfg, subnets, scan, rid):
        def put(**kw):
            with self.lock:
                if rid == self.run_id:
                    self.state.update(kw)

        def tick(n=1):
            with self.lock:
                if rid == self.run_id:
                    self.state["progress"] += n

        def found(e):   # sofort anzeigen, nicht erst am Schluss
            with self.lock:
                if rid == self.run_id:
                    self.state["results"] = [x for x in self.state["results"] if x["key"] != e["key"]] + [e]
        try:
            put(results=discover(cfg, subnets, scan, progress=tick, total=lambda t: put(total=t), networks=lambda n: put(networks=n),
                                 found=found, cancelled=lambda: rid != self.run_id, step=lambda s: put(step=s)))
        except Exception as e:
            log.exception("Druckersuche fehlgeschlagen")
            put(error=str(e))
        finally:
            put(running=False, step="", finished=datetime.datetime.now().isoformat(timespec="seconds"))


DISCOVERY = Discovery()


def background_discovery(cfg):
    """Schonende Suche im eigenen Netz: neue, nicht eingerichtete Drucker als Info in der Glocke.
    Büro-Drucker (HP/Brother) nur, wenn Büro-/Dokumentdrucker (CUPS) eingeschaltet sind."""
    if not cfg.getbool("features", "discovery_background") or DISCOVERY.state["running"]:
        return []
    nets = [n[1] for n in local_networks() if n[1].num_addresses <= 1024]   # nur eigenes Netz, max. /22
    if not nets:
        return []
    try:
        res = discover(cfg, ",".join(map(str, nets)), gentle=True)
    except Exception as e:
        log.debug("Hintergrundsuche: %s", e)
        return []
    path = os.path.join(cfg.root, "discovery-seen.json")
    seen = set(_jread(path, []) or [])
    new = []
    for e in res:
        if e.get("configured") or (not e.get("label") and not (e.get("office") and cups_on(cfg))):
            continue
        key = e.get("mac") or e.get("ip") or e.get("key")
        if key in seen:
            continue
        seen.add(key)
        new.append(e)
        NOTICES.add(f"Neuer Drucker gefunden: {e.get('title')}",
                    f"{e.get('ip') or e.get('device', '')} – noch nicht eingerichtet. Unter Drucker → Drucker suchen hinzufügen.",
                    "#search-card")
    if new:
        try:
            _jwrite(path, sorted(seen)[-500:])
        except OSError:
            pass
        log.info("Hintergrundsuche: %d neue(r) Drucker", len(new))
    with DISCOVERY.lock:   # Ergebnis auch in „Drucker suchen“ anzeigen, wenn dort gerade nichts läuft
        if not DISCOVERY.state["running"]:
            DISCOVERY.state.update(results=res, finished=datetime.datetime.now().isoformat(timespec="seconds"),
                                   networks=[str(n) for n in nets], background=True)
    return new


def parse_subnets(text):
    nets = []
    for part in re.split(r"[\s,;]+", text or ""):
        if not part:
            continue
        net = ipaddress.ip_network(part if "/" in part else part + "/32", strict=False)
        if net.version != 4:
            raise ValueError(f"Nur IPv4-Netze: {part}")
        if net.num_addresses > 4096:
            raise ValueError(f"Netz zu gross (max. /20): {part}")
        nets.append(net)
    return nets


def _configured_index(cfg):
    ips, uris = {}, {}
    for p in cfg.manual_printers():
        if p.get("ip"):
            ips[p["ip"]] = p["name"]
        if p.get("device"):
            uris["usbdev:" + p.get("usb_id", p["device"])] = p["name"]
            uris["usbdev:" + p["device"]] = p["name"]
    for name, uri in cups_device_uris().items():
        uris[uri] = name
        host = urlparse(uri).hostname
        if host:
            ips.setdefault(host, name)
    return ips, uris


def _zebra_hello(ip, port=9100):
    """2.0.9: Zebra ohne SNMP/Bonjour-Modell erkennen – ~HI an Port 9100 (andere Drucker antworten nicht)."""
    try:
        with Link({"ip": ip, "port": port, "name": f"probe:{ip}"}, timeout=0.8) as link:
            link.send(b"~HI\r\n")
            blocks = _stx_blocks(link.read(1.0, until=lambda b: b"\x03" in b, idle=0.3))
        return blocks[0].split(",")[0].strip() if blocks else ""
    except (PrintError, OSError):
        return ""


def _enrich(entry):
    ip = entry.get("ip")
    if not ip:
        return entry
    if 9100 in entry.get("ports", []) and not LABEL_RE.search(" ".join(str(entry.get(k, "")) for k in ("model", "name"))):
        zm = _zebra_hello(ip)
        if zm:
            entry["model"] = zm if LABEL_RE.search(zm) else f"Zebra {zm}"
    snmp = snmp_get(ip)
    if snmp:
        descr, sysname, hrdev = (snmp + [None, None, None])[:3]
        entry["snmp"] = True
        entry["model"] = entry.get("model") or hrdev or descr or ""
        entry["name"] = entry.get("name") or sysname or ""
        entry["description"] = descr or ""
    if not entry.get("host"):
        try:
            socket.setdefaulttimeout(1.5)
            entry["host"] = socket.gethostbyaddr(ip)[0]
        except Exception:
            entry["host"] = ""
        finally:
            socket.setdefaulttimeout(None)
    return entry


def _finish(entry, conf_ips, conf_uris):
    ip, ports = entry.get("ip"), entry.get("ports", [])
    uris = entry.setdefault("uris", {})
    if ip:
        if 9100 in ports:
            uris.setdefault("socket", f"socket://{ip}:9100")
        if 631 in ports:
            uris.setdefault("ipp", f"ipp://{ip}/ipp/print")
        if 515 in ports:
            uris.setdefault("lpd", f"lpd://{ip}/queue")
    text = " ".join(str(entry.get(k, "")) for k in ("model", "name", "description", "cmd"))
    entry["label"] = bool(LABEL_RE.search(text))
    if entry.get("conn") == "usb-direct":
        entry["suggest"] = "raw"
    elif entry["label"] and (9100 in ports or "socket" in uris):
        entry["suggest"] = "raw"
    elif "ipp" in uris or "ipps" in uris:
        entry["suggest"] = "everywhere"
    else:
        entry["suggest"] = "cups"
    conf = conf_ips.get(ip) if ip else ""
    if not conf and entry.get("device"):
        conf = conf_uris.get("usbdev:" + entry.get("usb_id", "")) or conf_uris.get("usbdev:" + entry["device"])
    entry["configured"] = conf or next((n for u, n in conf_uris.items() if u in uris.values()), "")
    entry["title"] = entry.get("model") or entry.get("name") or entry.get("host") or ip or entry.get("uri", "")
    m = re.search(r"\b(Z[A-Z]{1,2}\d{3,4}[a-z]?)", entry["title"])
    base = m.group(1) if m else re.sub(r"[^A-Za-z0-9_-]+", "_", entry["title"])[:30].strip("_")
    entry["suggested_name"] = base or "Drucker"
    brand = office_brand(text + " " + entry["title"])
    if brand and not entry["label"]:
        entry["office"] = brand
        entry["suggested_name"] = office_short_name(text + " " + entry["title"])
        entry["suggest"] = "everywhere" if ("ipp" in uris or "ipps" in uris) else "cups"
    entry["sources"] = sorted(set(entry.get("sources", [])))
    return entry


def probe_host(cfg, target):
    host, _, port = target.strip().partition(":")
    ip = socket.gethostbyname(host)
    ports = list(Discovery.PORTS) + ([int(port)] if port.isdigit() else [])
    open_ports = [p for p in ports if tcp_reachable(ip, p, 1.5)]
    entry = _enrich({"key": ip, "ip": ip, "ports": open_ports, "sources": ["manuell"], "conn": "network"})
    if port.isdigit() and int(port) in open_ports:
        entry.setdefault("uris", {})["socket"] = f"socket://{ip}:{port}"
        entry["raw_port"] = int(port)
    conf_ips, conf_uris = _configured_index(cfg)
    entry = _finish(entry, conf_ips, conf_uris)
    entry["reachable"] = bool(open_ports)
    return entry


LAST_PRINT = [0.0]   # Zeitpunkt des letzten Druckauftrags – Hintergrundsuche pausiert währenddessen


def _wait_idle(gentle):
    if gentle:
        while time.time() - LAST_PRINT[0] < 5:
            time.sleep(1)


def discover(cfg, subnets=None, scan=True, progress=lambda n=1: None, total=lambda t: None, networks=lambda n: None,
             gentle=False, found=None, cancelled=lambda: False, step=lambda s: None):
    """gentle=True (Hintergrundsuche): max. 32 parallel, kurze Timeouts, pausiert beim Drucken.
    found(e): jeder Treffer sofort (2.1.5); cancelled(): True = abbrechen; step(s): usb, net oder info."""
    results, early, early_jobs = {}, {}, []
    own_ips = set(local_ips())

    def merge(key, **kw):
        e = results.setdefault(key, {"key": key, "ports": [], "sources": [], "uris": {}})
        for k, v in kw.items():
            if k == "ports":
                e["ports"] = sorted(set(e["ports"]) | set(v))
            elif k == "sources":
                e["sources"] += v
            elif k == "uris":
                for uk, uv in v.items():
                    e["uris"].setdefault(uk, uv)
            elif v and not e.get(k):
                e[k] = v
        return e

    nets = parse_subnets(subnets) if subnets else [n[1] for n in local_networks()]
    networks([str(n) for n in nets])
    hosts = [str(h) for n in nets for h in (n.hosts() if n.num_addresses > 1 else [n.network_address])
             if str(h) not in own_ips] if scan else []
    tasks = [(h, p) for h in hosts for p in Discovery.PORTS]
    total(len(tasks) + 2)

    # USB direkt (/dev/usb/lp*)
    for d in usb_lp_devices():
        key = d["device"]
        merge(key, device=d["device"], usb_id=_usb_key(d), model=d.get("model") or "USB-Drucker",
              cmd=d.get("cmd", ""), mfg=d.get("mfg", ""), sources=["USB direkt"], conn="usb-direct",
              uris={"usbdev": d["device"]})
        if found:
            found(_finish(json.loads(json.dumps(results[key])), *_configured_index(cfg)))

    def preview(ip, ports):
        """Treffer gleich abfragen und zeigen; die Angaben werden am Schluss wiederverwendet (keine zweite Abfrage)."""
        try:
            e = _enrich({"key": ip, "ip": ip, "ports": ports, "sources": ["Netzwerk-Scan"], "uris": {}, "conn": "network"})
            early[ip] = json.loads(json.dumps(e))
            if ports != [631] or e.get("snmp"):
                found(_finish(e, *_configured_index(cfg)))
        except Exception as x:
            log.debug("Suche %s: %s", ip, x)

    step("net" if tasks else "info")
    with concurrent.futures.ThreadPoolExecutor(8) as side, concurrent.futures.ThreadPoolExecutor(16) as look:
        f_avahi = side.submit(avahi_discover)
        f_lpinfo = side.submit(lpinfo_devices if cups_on(cfg) else list)
        open_ports = collections.defaultdict(list)
        if tasks:
            def check(t):
                if cancelled():
                    return t, False
                _wait_idle(gentle)
                okp = tcp_reachable(t[0], t[1], 0.3 if gentle else 0.6)
                progress()
                return t, okp
            with concurrent.futures.ThreadPoolExecutor(32 if gentle else 128) as ex:
                for (h, p), okp in ex.map(check, tasks):
                    if okp:
                        open_ports[h].append(p)
                    if found and p == Discovery.PORTS[-1] and h in open_ports and not cancelled():
                        early_jobs.append(look.submit(preview, h, list(open_ports[h])))
        if cancelled():
            return []
        step("info")
        for h, ports in open_ports.items():
            merge(h, ip=h, ports=ports, sources=["Netzwerk-Scan"], conn="network", only631=ports == [631])
        for d in f_avahi.result():
            uk = {"_ipp._tcp": "ipp", "_ipps._tcp": "ipps", "_pdl-datastream._tcp": "socket",
                  "_printer._tcp": "lpd"}[d["service"]]
            merge(d["ip"], ip=d["ip"], host=d["host"], name=d["name"], model=d["model"], ports=[d["port"]],
                  sources=["Bonjour/mDNS"], uris={uk: d["uri"]}, conn="network")
            results[d["ip"]]["only631"] = False
        progress()
        have_avahi = bool(shutil.which("avahi-browse"))
        for d in f_lpinfo.result():
            uri, scheme = d["uri"], d["uri"].split(":", 1)[0]
            model = d.get("make-and-model", "") if d.get("make-and-model", "").lower() != "unknown" else ""
            if scheme == "usb" or d.get("class") == "direct":
                merge(uri, uri=uri, model=model or unquote(urlparse(uri).netloc + urlparse(uri).path).strip("/"),
                      name=d.get("info", ""), sources=["CUPS/USB"], uris={"usb": uri}, conn="usb")
            elif scheme.startswith("dnssd"):
                if not have_avahi:
                    merge(uri, uri=uri, model=model, name=d.get("info", ""), sources=["CUPS/DNS-SD"],
                          uris={"dnssd": uri}, conn="network")
            else:
                host = urlparse(uri).hostname
                if host:
                    try:
                        ip = socket.gethostbyname(host)
                    except OSError:
                        ip = host
                    merge(ip, ip=ip, model=model, name=d.get("info", ""), sources=["CUPS/SNMP"],
                          uris={"socket" if scheme == "socket" else scheme: uri}, conn="network")
                    results[ip]["only631"] = False
        progress()

    for ip, pre in early.items():   # schon abgefragt: Angaben übernehmen
        e = results.get(ip)
        if e is None:
            continue
        if LABEL_RE.search(str(pre.get("model", ""))) and not LABEL_RE.search(f"{e.get('model', '')} {e.get('name', '')}"):
            e["model"] = pre["model"]
        for k in ("model", "name", "host", "description", "snmp"):
            if pre.get(k) and not e.get(k):
                e[k] = pre[k]
    with concurrent.futures.ThreadPoolExecutor(8 if gentle else 32) as ex:
        list(ex.map(_enrich, [e for e in results.values() if e.get("ip") and e["ip"] not in early]))

    conf_ips, conf_uris = _configured_index(cfg)
    out = []
    for e in results.values():
        if e.pop("only631", False) and not e.get("snmp"):
            continue
        if e.get("ip") in own_ips:
            continue
        out.append(_finish(e, conf_ips, conf_uris))

    def sort_key(e):
        ipk = tuple(int(x) for x in e["ip"].split(".")) if e.get("ip") and re.match(r"^[\d.]+$", e["ip"]) else (999,)
        return (bool(e["configured"]), not e["label"], ipk)
    out.sort(key=sort_key)
    log.info("Druckersuche: %d Gerät(e) gefunden (%s)", len(out), ", ".join(map(str, nets)) or "ohne Scan")
    return out


def add_raw_printer(cfg, name, conn="network", ip="", port="9100", device="", language="zpl", dpi="auto",
                    usb_id="", model=""):
    """RAW-Drucker (Netzwerk oder USB) in printer.conf speichern – mit Auto-DPI."""
    name = name.strip()
    if not name or len(name) > 60:
        raise ValueError("Name fehlt oder ist zu lang")
    if language not in ("zpl", "passthrough"):
        raise ValueError("Sprache muss zpl oder passthrough sein")
    if conn == "usb":
#@plattform usb_geraet.py
        if not usb_id:
            try:
                info = usb_device_id(device)
                usb_id, model = _usb_key(info), model or info.get("model", "")
            except OSError:
                pass
        entry = {"name": name, "conn": "usb", "device": device, "usb_id": usb_id}
    else:
        if not ip:
            raise ValueError("IP-Adresse fehlt")
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            socket.gethostbyname(ip)
        if not str(port).isdigit() or not 0 < int(port) < 65536:
            raise ValueError("Ungültiger Port")
        entry = {"name": name, "conn": "network", "ip": ip, "port": str(port)}
    entry["language"] = language
    if str(dpi) in ("", "0", "auto"):
        found, m = detect_dpi(dict(entry, port=entry.get("port", "9100"))) if language == "zpl" else (None, "")
        dpi, model = found or 203, model or m
    dpi = int(dpi)
    if dpi not in (152, 203, 300, 600):
        raise ValueError("DPI muss 152, 203, 300 oder 600 sein")
    entry["dpi"] = dpi
    if model:
        entry["model"] = model
    old = next((p for p in cfg.manual_printers() if p["name"] == name), None)
    keep = ("label_w_mm", "label_fit", "shift_x_mm", "shift_y_mm", "fix_mm", "fix_confirm", "roll_mm")
    if old and any(old.get(k) for k in keep):   # gleicher Drucker neu eingerichtet: Etiketteneinstellungen behalten
        entry.update({k: old[k] for k in keep if old.get(k)})
    elif language == "zpl":   # 2.0.9 (Punkt 103): festes Format von Anfang an führend, bis zur Bestätigung erinnern
        try:
            entry["fix_mm"] = parse_label_fix(cfg.get("label", "default_fix", "55,31,3,3") or "55,31,3,3")
        except PrintError:
            entry["fix_mm"] = "55,31,3,3"
        entry["label_fit"], entry["fix_confirm"] = "fixed", "0"
    printers = [p for p in cfg.manual_printers() if p["name"] != name]
    printers.append(entry)
    cfg.save_manual_printers(printers)
    log.info("Drucker gespeichert: %s (%s)", name, entry)
    label = cfg.get("printers", "label")
    if entry.get("language", "zpl") == "zpl" and (not label or label not in {p["name"] for p in printers}):
        cfg.set("printers", "label", name)  # nur ein Drucker (90 % der Praxen): automatisch Standard
        cfg.save()
        log.info("%s ist jetzt Standard-Etikettendrucker", name)
    return entry


def sole_printer(cfg):
    """Name des einzigen Etiketten-/RAW-Druckers – oder None, wenn es keinen oder mehrere gibt."""
    raw = cfg.manual_printers()
    return raw[0]["name"] if len(raw) == 1 else None


WEB_URLS = {}            # ip → (url, zeitpunkt): erkannte Adresse der Druckeroberfläche
WEB_URL_LOCK = threading.Lock()


def _probe_web(ip):
    """Weboberfläche eines Druckers finden: https (443) vor http (80), sonst übliche Spezialports.
    Folgt einer Weiterleitung (viele Drucker leiten http → https oder auf einen anderen Port um)."""
    for scheme, port in (("https", 443), ("http", 80), ("https", 8443), ("http", 8080), ("http", 631)):
        try:
            with socket.create_connection((ip, port), timeout=0.8):
                pass
        except OSError:
            continue
        url = f"{scheme}://{ip}/" if port in (80, 443) else f"{scheme}://{ip}:{port}/"
        if scheme == "http":
            try:
                conn = http.client.HTTPConnection(ip, port, timeout=1.5)
                conn.request("HEAD", "/")
                r = conn.getresponse()
                loc = r.getheader("Location") or ""
                conn.close()
                if r.status in (301, 302, 303, 307, 308) and loc.startswith(("https://", "http://")):
                    url = loc if loc.endswith("/") or "?" in loc else loc
            except (OSError, http.client.HTTPException):
                pass
        return url
    return ""


def printer_host(p):
    """IP/Hostname eines Druckers – direkt oder aus der CUPS-Geräte-URI (ipp://10.0.0.5/…, socket://…:9100)."""
    if p.get("ip"):
        return p["ip"]
    m = re.match(r"^[a-z]+://(?:[^@/]*@)?\[?([0-9A-Za-z.:-]+?)\]?(?::\d+)?(?:/|$)", p.get("device") or p.get("uri") or "")
    return m.group(1) if m else ""


def printer_web_url(cfg, p):
    """Adresse der Druckeroberfläche: von Hand eingetragen, sonst erkannt (im Hintergrund, 1 Std. gemerkt)."""
    manual = (p.get("web_url") or cfg.get("printer_web", p["name"], "") or "").strip()
    if manual:
        return manual
    ip = printer_host(p)
    if not ip or p.get("conn") == "usb":
        return ""
    with WEB_URL_LOCK:
        hit = WEB_URLS.get(ip)
        if hit and time.time() - hit[1] < 3600:
            return hit[0]
        WEB_URLS[ip] = (hit[0] if hit else "", time.time())   # sofort antworten, im Hintergrund prüfen

    def work():
        url = _probe_web(ip)
        with WEB_URL_LOCK:
            WEB_URLS[ip] = (url, time.time())
    threading.Thread(target=work, daemon=True).start()
    return hit[0] if hit else ""


def overview_cards(cfg, printers):
    """Kacheln der Übersicht: IP, Weboberfläche, heute/gestern, letzter Druck, Fehler heute (nur Metadaten)."""
    names = [p["name"] for p in printers]
    try:
        summ = {x["name"]: x for x in STATS.summary(names)["printers"]}
    except Exception:
        summ = {}
    today = datetime.date.today().isoformat()
    share = STATS.yesterday_share()
    with JOBS_LOCK:
        jobs = [dict(j) for j in JOBS]
    out = []
    for p in printers:
        st = summ.get(p["name"], {})
        ser = st.get("series") or []
        errs = sum(1 for j in jobs if j.get("printer") == p["name"] and j.get("status") == "error"
                   and str(j.get("time", "")).startswith(today))
        out.append({"name": p["name"], "type": p["type"], "host": printer_host(p), "web": printer_web_url(cfg, p),
                    "unit": st.get("unit") or ("pages" if p["type"] == "system" else "labels"),
                    "today": st.get("today", p.get("today", 0)),
                    "yesterday": round((ser[-2] if len(ser) > 1 else 0) * share),   # 2.0.9: gestern bis zur gleichen Uhrzeit
                    "series": ser[-14:], "errors": errs, "waiting": p.get("waiting", 0), "last": p.get("last_print"),
                    "status": p["status"], "status_text": p.get("status_text", ""), "model": p.get("model", ""),
                    "conn": p.get("conn", "")})
    return out


def single_printer_info(cfg, p):
    """Daten für die Einzeldrucker-Ansicht: heute, letzter Druck, wer druckt heute, Web-URL des Druckers."""
    name = p["name"]
    row = next((x for x in STATS.summary([name])["printers"] if x["name"] == name), {})
    with JOBS_LOCK:
        last = next((dict(j) for j in JOBS if j.get("printer") == name and j.get("status") == "ok"), None)
    if not last:
        try:
            e = next((e for e in read_audit(cfg, "PRINT", 300)
                      if e["status"] == "SUCCESS" and (e.get("details") or {}).get("printer") == name), None)
        except Exception:
            e = None
        if e:
            d = e.get("details") or {}
            last = {"time": e["created_at"], "client": d.get("client", ""), "station": d.get("station", "")}
    if last and last.get("client"):
        last["host"] = ptr_name(last["client"])
    clients = [{k: c[k] for k in ("station", "host", "ip", "key", "browser", "labels_period")}
               for c in STATS.clients_summary(printer=name, days=1, cfg=cfg)[:8]]
    return {"name": name, "today": row.get("today", 0), "week": row.get("week", 0), "series": row.get("series", []),
            "last": last, "clients": clients, "odometer": ODOMETER.get(name),
            "web": printer_web_url(cfg, p)}



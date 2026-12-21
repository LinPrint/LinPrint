# --------------------------------------------------------------------------
# Arbeitsplätze: Drucker anhand der IP des druckenden PCs wählen
# --------------------------------------------------------------------------

_HOST_CACHE = {}
CLIENTS = {}  # IP -> {"last", "count", "agent", "origin"} – zuletzt gesehene Arbeitsplätze
ORIGINS = {}  # Origin (Portal-Adresse) -> {"last", "ip"}
CLIENTS_LOCK = threading.Lock()


def stations_path(cfg):
    return os.path.join(cfg.config_dir, "stations.json")


def load_stations(cfg):
    try:
        with open(stations_path(cfg), encoding="utf-8") as f:
            data = json.load(f)
        return [s for s in data if isinstance(s, dict) and s.get("name") and s.get("match")]
    except FileNotFoundError:
        return []
    except Exception as e:
        log.error("stations.json konnte nicht gelesen werden: %s", e)
        return []


def save_stations(cfg, stations):
    os.makedirs(cfg.config_dir, exist_ok=True)
    tmp = stations_path(cfg) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(stations, f, indent=2, ensure_ascii=False)
    os.replace(tmp, stations_path(cfg))
    own(stations_path(cfg))


def _station_net(match):
    m = match.strip()
    try:
        return ipaddress.ip_network(m if "/" in m else m + ("/128" if ":" in m else "/32"), strict=False)
    except ValueError:  # Hostname (z.B. empfang-pc.praxis.local)
        ip, t = _HOST_CACHE.get(m, (None, 0))
        if time.time() - t > 300:
            try:
                ip = socket.gethostbyname(m)
            except OSError:
                ip = None
            _HOST_CACHE[m] = (ip, time.time())
        return ipaddress.ip_network(ip + "/32") if ip else None


def match_station(cfg, ip):
    """Arbeitsplatz mit der genauesten Übereinstimmung (einzelne IP vor Netz)."""
    try:
        addr = ipaddress.ip_address(ip)
    except (ValueError, TypeError):
        return None
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    best = None
    for s in load_stations(cfg):
        net = _station_net(s.get("match", ""))
        if net and net.version == addr.version and addr in net and (best is None or net.prefixlen > best[0]):
            best = (net.prefixlen, s)
    if best is None or best[0] < addr.max_prefixlen:   # einzelne IP gewinnt, sonst zugeordneter PC (MAC/Name) vor Netz
        try:
            ps = pc_station(cfg, str(addr))
        except Exception:
            ps = None
        if ps:
            return ps
    return best[1] if best else None


def save_station(cfg, name, match, label="", document="", override=False, old_name=None):
    name, match = (name or "").strip(), (match or "").strip()
    if not name or len(name) > 60:
        raise ValueError("Name des Arbeitsplatzes fehlt oder ist zu lang")
    if not match:
        raise ValueError("IP-Adresse, Netz oder Hostname fehlt")
    if not re.match(r"^[A-Za-z0-9.:/_-]{1,100}$", match):
        raise ValueError("Ungültige Adresse (z.B. 192.168.1.23, 192.168.1.0/28 oder empfang-pc)")
    names = {p["name"] for p in all_printers(cfg, check=False)}
    for v in (label, document):
        if v and v not in names:
            raise ValueError(f"Drucker '{v}' ist nicht eingerichtet")
    check_document_printer(cfg, document)
    if not label and not document:
        raise ValueError("Mindestens einen Drucker wählen")
    stations = [s for s in load_stations(cfg) if s["name"] not in (name, old_name)]
    stations.append({"name": name, "match": match, "label": label or "", "document": document or "", "override": bool(override)})
    stations.sort(key=lambda s: s["name"].lower())
    save_stations(cfg, stations)
    log.info("Arbeitsplatz gespeichert: %s (%s) → Etikett %s, Dokument %s%s", name, match, label or "–",
             document or "–", ", immer" if override else "")


def remove_station(cfg, name):
    stations = load_stations(cfg)
    if not any(s["name"] == name for s in stations):
        raise ValueError(f"Arbeitsplatz '{name}' nicht gefunden")
    save_stations(cfg, [s for s in stations if s["name"] != name])
    log.info("Arbeitsplatz entfernt: %s", name)


def note_client(ip, agent="", origin=""):
    if not ip:
        return
    with CLIENTS_LOCK:
        c = CLIENTS.setdefault(ip, {"count": 0})
        c.update(last=time.time(), agent=(agent or "")[:160])
        if origin and origin != "null":
            c["origin"] = origin[:120]
            ORIGINS[origin[:120]] = {"last": time.time(), "ip": ip}
        c["count"] += 1
        if len(CLIENTS) > 500:
            for old in sorted(CLIENTS, key=lambda k: CLIENTS[k]["last"])[:100]:
                CLIENTS.pop(old, None)


def recent_clients(cfg):
    with CLIENTS_LOCK:
        items = sorted(CLIENTS.items(), key=lambda kv: -kv[1]["last"])[:50]
    out = []
    for ip, c in items:
        st = match_station(cfg, ip)
        out.append({"ip": ip, "last": datetime.datetime.fromtimestamp(c["last"]).isoformat(timespec="seconds"),
                    "count": c["count"], "agent": c.get("agent", ""), "browser": ua_info(c.get("agent", "")),
                    "origin": c.get("origin", ""), "host": ptr_name(ip), "station": st["name"] if st else ""})
    return out


def recent_origins():
    """Herkunft (Origin) der Druckanfragen – zeigt, welches Portal zuletzt gedruckt hat."""
    with CLIENTS_LOCK:
        items = sorted(ORIGINS.items(), key=lambda kv: -kv[1]["last"])[:20]
    return [{"origin": o, "ip": v["ip"], "last": datetime.datetime.fromtimestamp(v["last"]).isoformat(timespec="seconds")}
            for o, v in items]



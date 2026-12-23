# --------------------------------------------------------------------------
# Windows (2.1.1): Netzwerk nur anzeigen – Einstellen über die Windows-Einstellungen
# --------------------------------------------------------------------------

def default_route():
    """(Schnittstelle, Gateway) der Standardroute."""
    try:
        r = _ps_json("Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | "
                     "Select-Object -First 1 InterfaceAlias,NextHop", timeout=15)
        if r:
            return r[0].get("InterfaceAlias") or "", r[0].get("NextHop") or ""
    except Exception:
        pass
    return "", ""


def dns_servers():
    try:
        out = []
        for r in _ps_json("Get-DnsClientServerAddress -AddressFamily IPv4 | Select-Object ServerAddresses", timeout=15):
            for a in (r.get("ServerAddresses") or []):
                if a not in out:
                    out.append(a)
        return out
    except Exception:
        return []


def _mbit(text):
    m = re.match(r"([\d.]+)\s*([GMK])bps", str(text or ""))
    if not m:
        return None
    return int(float(m.group(1)) * {"G": 1000, "M": 1, "K": 0.001}[m.group(2)]) or None


def net_interfaces():
    """Schnittstellen mit Zustand, MAC und Adressen (DHCP/fest)."""
    out = []
    try:
        ads = _ps_json("Get-NetAdapter | Select-Object Name,MacAddress,Status,LinkSpeed,Virtual", timeout=15)
        ips = _ps_json("Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceAlias,IPAddress,PrefixLength,"
                       "@{n='Origin';e={[string]$_.PrefixOrigin}}", timeout=15)
        for a in ads:
            name = a.get("Name") or ""
            addrs = [{"family": "inet", "ip": i.get("IPAddress", ""), "prefix": i.get("PrefixLength", ""),
                      "dhcp": (i.get("Origin") or "").lower() == "dhcp"} for i in ips if i.get("InterfaceAlias") == name]
            out.append({"name": name, "mac": (a.get("MacAddress") or "").replace("-", ":").lower(),
                        "state": "UP" if (a.get("Status") or "").lower() == "up" else "DOWN",
                        "speed": _mbit(a.get("LinkSpeed")), "wifi": bool(re.search(r"(WLAN|Wi-?Fi|Wireless)", name, re.I)),
                        "virtual": bool(a.get("Virtual")), "addrs": addrs, "rx": 0, "tx": 0})
    except Exception as e:
        log.debug("Netzwerkkarten nicht lesbar: %s", e)
    return out


def net_backend():
    return "windows"


def nm_connection(iface):
    return ""


def nm_get(con):
    return {}


def print_net(cfg):
    gw_if, gw = default_route()
    for e in net_interfaces():
        if e["virtual"]:
            continue
        ip = ", ".join(f"{x['ip']}/{x['prefix']}" + (" (DHCP)" if x["dhcp"] else " (fest)") for x in e["addrs"]) or "–"
        print(f"  {e['name']:<20} {e['state'].lower():<5} {ip}  {color('2', e['mac'])}")
    print(f"  Gateway: {gw or '–'}  ·  DNS: {', '.join(dns_servers()[:3]) or '–'}  ·  Name: {socket.gethostname()}")


def cmd_net(cfg, args):
    if getattr(args, "action", "show") not in (None, "show"):
        raise SystemExit("Unter Windows die Netzwerkkarte in den Windows-Einstellungen ändern (feste IP, DNS) – "
                         "LinPrint zeigt sie nur an:  linprint net")
    print_net(cfg)

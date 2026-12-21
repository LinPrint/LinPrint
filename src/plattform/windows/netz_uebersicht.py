def net_overview(cfg):
    """Aktuelle Netzwerkeinstellungen für die Weboberfläche (Windows: nur anzeigen)."""
    gw_if, gw = default_route()
    iface = gw_if or next((e["name"] for e in net_interfaces() if not e["virtual"]), "")
    a = next((x for e in net_interfaces() if e["name"] == iface for x in e["addrs"] if x["family"] == "inet"), {})
    return {"iface": iface, "ip": a.get("ip", ""), "prefix": a.get("prefix", ""), "dhcp": a.get("dhcp"),
            "gateway": gw, "dns": dns_servers()[:3], "hostname": socket.gethostname(), "backend": "windows",
            "helper": False, "state": {}}



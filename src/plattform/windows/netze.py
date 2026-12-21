def local_networks():
    """Windows (2.1.1): eigene IPv4-Netze über Get-NetIPAddress (ohne Loopback, APIPA und virtuelle Adapter)."""
    nets = []
    try:
        rows = _ps_json("Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -ne 'WellKnown' } | "
                        "Select-Object InterfaceAlias,IPAddress,PrefixLength", timeout=20)
        for r in rows:
            name, addr, plen = r.get("InterfaceAlias") or "?", r.get("IPAddress") or "", int(r.get("PrefixLength") or 24)
            if re.search(r"(Loopback|vEthernet|VirtualBox|VMware|Hyper-V|WSL|Tailscale|ZeroTier|WireGuard)", name, re.I):
                continue
            iface = ipaddress.ip_interface(f"{addr}/{plen}")
            if iface.ip.is_loopback or iface.ip.is_link_local:
                continue
            net = iface.network
            if net.prefixlen < 22:
                net = ipaddress.ip_network(f"{addr}/24", strict=False)
            nets.append((name, net, addr))
    except Exception as e:
        log.debug("Netzwerkerkennung fehlgeschlagen: %s", e)
    return nets

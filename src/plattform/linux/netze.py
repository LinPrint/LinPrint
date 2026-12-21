def local_networks():
    nets = []
    try:
        import fcntl
        for _, name in socket.if_nameindex():
            if name.startswith(SKIP_IFACES):
                continue
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                req = struct.pack("256s", name[:15].encode())
                try:
                    addr = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, req)[20:24])
                    mask = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x891B, req)[20:24])
                except OSError:
                    continue
            iface = ipaddress.ip_interface(f"{addr}/{mask}")
            if iface.ip.is_loopback or iface.ip.is_link_local:
                continue
            net = iface.network
            if net.prefixlen < 22:
                net = ipaddress.ip_network(f"{addr}/24", strict=False)
            nets.append((name, net, addr))
    except Exception as e:
        log.debug("Netzwerkerkennung fehlgeschlagen: %s", e)
    if not nets:
        try:
            for ip in subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split():
                if ":" not in ip:
                    nets.append(("?", ipaddress.ip_network(f"{ip}/24", strict=False), ip))
        except Exception:
            pass
    return nets

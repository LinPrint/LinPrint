# --------------------------------------------------------------------------
# Windows (2.1.1): kein .deb – Installation über den Windows-Installer (ab 2.1.2)
# --------------------------------------------------------------------------

def is_packaged():
    return False


def readable_password():
    """2.0.9: gut lesbar, z. B. Xk7m-Rt4p-Hn2w-Qa9z (ohne 0/O, 1/l/I)."""
    up, lo, dg = "ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnpqrstuvwxyz", "23456789"
    return "-".join(secrets.choice(up) + secrets.choice(lo) + secrets.choice(dg) + secrets.choice(lo) for _ in range(4))


def cmd_pkg(cfg, args):
    raise SystemExit("„linprint pkg“ gibt es nur für das Debian-Paket (Linux)")



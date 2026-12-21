def is_raspberry_pi():
    try:
        with open("/proc/device-tree/model", encoding="utf-8", errors="ignore") as f:
            return "raspberry" in f.read().lower()
    except OSError:
        return False

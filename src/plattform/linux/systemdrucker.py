def cups_available():
    return shutil.which("lpstat") is not None and shutil.which("lp") is not None


def cups_device_uris():
    if not shutil.which("lpstat"):
        return {}
    out = {}
    try:
        for line in _run(["lpstat", "-v"]).stdout.decode("utf-8", "replace").splitlines():
            m = re.match(r"^device for (\S+):\s*(\S+)", line)
            if m:
                out[m.group(1)] = m.group(2)
    except Exception:
        pass
    return out


def cups_printers():
    if not cups_available():
        return []
    result, uris = {}, cups_device_uris()
    try:
        for line in _run(["lpstat", "-p"]).stdout.decode("utf-8", "replace").splitlines():
            m = re.match(r"^printer\s+(\S+)\s+(.*)$", line)
            if m:
                rest = m.group(2).lower()
                result[m.group(1)] = "Disabled" if "disabled" in rest else ("Printing" if "printing" in rest else "Available")
        for name in _run(["lpstat", "-e"]).stdout.decode("utf-8", "replace").split():
            result.setdefault(name, "Available")
    except Exception as e:
        log.warning("CUPS-Abfrage fehlgeschlagen: %s", e)
    text = {"Available": "Bereit", "Disabled": "Deaktiviert", "Printing": "Druckt"}
    return [{"name": n, "type": "system", "status": s, "status_text": text[s], "uri": uris.get(n, "")}
            for n, s in sorted(result.items())]


def cups_default():
    if not cups_available():
        return ""
    try:
        m = re.search(r"destination:\s*(\S+)", _run(["lpstat", "-d"]).stdout.decode("utf-8", "replace"))
        return m.group(1) if m else ""
    except Exception:
        return ""

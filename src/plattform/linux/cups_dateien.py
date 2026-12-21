CUPSD_CONF = "/etc/cups/cupsd.conf"


def cups_keeps_files(path=None):
    """2.1.0: Bewahrt CUPS gedruckte Dokumente auf? (Standard: 1 Tag in /var/spool/cups) True/False, None = unbekannt."""
    try:
        with open(path or CUPSD_CONF, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    m = None
    for m in re.finditer(r"(?im)^\s*PreserveJobFiles\s+(\S+)", text):
        pass
    return not (m and m.group(1).lower() in ("no", "off", "false", "0"))


def cups_stop_keeping_files(path=None):
    """PreserveJobFiles No setzen (Verlauf ohne Inhalte bleibt). True = geändert."""
    path = path or CUPSD_CONF
    if cups_keeps_files(path) is not True:
        return False
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    text = re.sub(r"(?im)^\s*PreserveJobFiles\s+\S+.*$\n?", "", text)
    text = text.rstrip("\n") + "\n# LinPrint 2.1.0: gedruckte Dokumente nicht aufbewahren (Patientendaten)\nPreserveJobFiles No\n"
    tmp = path + ".linprint"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        st = os.stat(path)
        os.chmod(tmp, st.st_mode & 0o777)
        os.chown(tmp, st.st_uid, st.st_gid)
    except OSError:
        pass
    os.replace(tmp, path)
    return True

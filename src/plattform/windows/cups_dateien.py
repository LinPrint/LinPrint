CUPSD_CONF = ""      # Windows: kein CUPS


def cups_keeps_files(path=None):
    """Windows-Spooler: LinPrint druckt mit eigenem Auftrag, „Gedruckte Aufträge behalten“ ist standardmässig aus.
    Pro Drucker prüfen: Get-Printer KeepPrintedJobs (siehe systemdrucker)."""
    try:
        return any(p.get("keep") for p in _win_printers())
    except Exception:
        return None


def cups_stop_keeping_files(path=None):
    """„Gedruckte Aufträge behalten“ bei allen Windows-Druckern ausschalten. True = geändert."""
    changed = False
    for p in _win_printers():
        if p.get("keep"):
            _ps(f"Set-Printer -Name {_ps_quote(p['name'])} -KeepPrintedJobs $false")
            changed = True
    return changed

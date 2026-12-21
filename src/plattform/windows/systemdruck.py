    # Windows (2.1.1): Büro-/Dokumentdrucker über den Windows-Spooler
    if not cups_available():
        raise PrintError(f"Drucker '{printer}' ist nicht eingerichtet")
    if not cfg.getbool("cups", "enabled"):
        raise PrintError(f"'{printer}' ist ein Büro-/Dokumentdrucker, diese sind ausgeschaltet (Funktionen → Büro-/Dokumentdrucker)")
    if printer not in {x["name"] for x in _win_printers(max_age=0)}:
        raise PrintError(f"Windows-Drucker '{printer}' nicht gefunden")
    if kind in ("zpl", "raw"):
        for _ in range(copies):
            _spool_raw(printer, data, f"linprint-{kind}")
        return f"An Windows-Drucker {printer} gesendet ({len(data)} Bytes)", copies, ""
    payload = svg_to_pdf(data) if kind == "svg" else data
    if not os.path.exists(SUMATRA_EXE):
        raise PrintError("PDF-Druck auf Windows-Drucker braucht SumatraPDF.exe in " + BIN_DIR + " (kommt mit dem Installer)")
    # PDF muss für SumatraPDF als Datei vorliegen: kurz in einem nur für LinPrint lesbaren Ordner, danach sofort gelöscht
    tmpdir = os.path.join(DEFAULT_ROOT, "tmp")
    os.makedirs(tmpdir, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="linprint-", suffix=".pdf", dir=tmpdir)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
        r = _run([SUMATRA_EXE, "-print-to", printer, "-print-settings", f"{copies}x,fit", "-silent", "-exit-when-done", path],
                 timeout=120)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if r.returncode != 0:
        raise PrintError(f"Windows-Druck fehlgeschlagen: {_out(r) or r.returncode}")
    return f"An Windows-Drucker {printer} gesendet", _pdf_pages(payload) * copies, ""

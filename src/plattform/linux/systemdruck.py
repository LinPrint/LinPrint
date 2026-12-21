    if not cups_available():
        raise PrintError(f"Drucker '{printer}' ist nicht eingerichtet")
    if not cfg.getbool("cups", "enabled"):
        raise PrintError(f"'{printer}' ist ein Büro-/Dokumentdrucker, diese sind ausgeschaltet (Funktionen → Büro-/Dokumentdrucker)")
    payload = svg_to_pdf(data) if kind == "svg" else data
    # 2.1.0: neutraler Auftragsname – der Name aus dem Portal kann Patientendaten enthalten, CUPS führt einen Verlauf
    cmd = ["lp", "-d", printer, "-n", str(copies), "-t", f"linprint-{kind}"]
    if kind in ("zpl", "raw"):
        cmd += ["-o", "raw"]
    r = _run(cmd + ["-"], timeout=60, input_bytes=payload)
    if r.returncode != 0:
        raise PrintError(f"lp-Fehler: {_out(r)}")
    return _out(r), (_pdf_pages(payload) if kind in ("pdf", "svg") else 1) * copies, ""


    # Windows (2.1.1): Büro-/Dokumentdrucker über den Windows-Spooler
    if not cups_available():
        raise PrintError(f"Drucker '{printer}' ist nicht eingerichtet")
    if not cfg.getbool("cups", "enabled"):
        raise PrintError(f"'{printer}' ist ein Büro-/Dokumentdrucker, diese sind ausgeschaltet (Funktionen → Büro-/Dokumentdrucker)")
    if printer not in win_chosen():
        raise PrintError(f"Windows-Drucker '{printer}' ist in LinPrint nicht ausgewählt (Drucker → Drucker suchen)")
    if printer not in {x["name"] for x in _win_printers(max_age=0)}:
        raise PrintError(f"Windows-Drucker '{printer}' nicht gefunden")
    if kind in ("zpl", "raw"):
        for _ in range(copies):
            _spool_raw(printer, data, f"linprint-{kind}")
        return f"An Windows-Drucker {printer} gesendet ({len(data)} Bytes)", copies, ""
    payload = svg_to_pdf(data) if kind == "svg" else data
    if not os.path.exists(PDFPRINT_EXE):
        raise PrintError("Hilfsprogramm für den PDF-Druck fehlt – LinPrint mit der .msi reparieren")
    # 2.1.4: PDF geht über die Standardeingabe an das Druckprogramm – das Dokument liegt nie als Datei auf der Platte
    r = _run([PDFPRINT_EXE, "--printer", printer, "--copies", str(copies)], timeout=180, input_bytes=payload)
    if r.returncode != 0:
        raise PrintError(f"Windows-Druck fehlgeschlagen: {_out(r) or r.returncode}")
    return f"An Windows-Drucker {printer} gesendet", _pdf_pages(payload) * copies, ""

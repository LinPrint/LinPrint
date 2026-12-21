# ==========================================================================
# 2.1.0: SVG-Renderer austauschbar – rsvg-convert (Linux, Standard), resvg (Windows: eine .exe ohne
# Abhängigkeiten), CairoSVG (Python, nur Notlösung). Einstellung label.svg_renderer = auto|rsvg|resvg|cairosvg
# ==========================================================================

SVG_RENDERERS = ("rsvg", "resvg", "cairosvg")
SVG_RENDER_ORDER = ("rsvg", "resvg", "cairosvg")   # „auto“: erster vorhandener (Windows-Build: resvg zuerst)


def _cairosvg():
    try:
        import cairosvg   # optional – nicht Teil der Standardinstallation
        return cairosvg
    except Exception:     # nicht installiert oder Cairo fehlt
        return None


def _renderer_ok(name):
    if name == "rsvg":
        return bool(shutil.which("rsvg-convert"))
    if name == "resvg":
        return bool(shutil.which("resvg"))
    if name == "cairosvg":
        return _cairosvg() is not None
    return False


def svg_renderer():
    """Welcher Renderer wird benutzt? Eingestellter, wenn vorhanden – sonst der erste vorhandene. None = keiner."""
    cfg = SERVE_CFG[0]
    want = (cfg.get("label", "svg_renderer", "auto") if cfg is not None else "auto").strip().lower()
    if want in SVG_RENDERERS and _renderer_ok(want):
        return want
    return next((r for r in SVG_RENDER_ORDER if _renderer_ok(r)), None)


def svg_available():
    return svg_renderer() is not None


def content_tmpdir():
    """2.1.0: Ordner für die kurze Umwandlung von Druckinhalten – im Arbeitsspeicher (/dev/shm), damit nichts auf
    SD-Karte/SSD landet. Fehlt er (Windows, Container), gilt der normale Temp-Ordner; gelöscht wird so oder so sofort."""
    d = "/dev/shm"
    return d if os.path.isdir(d) and os.access(d, os.W_OK | os.X_OK) else None


def svg_png(svg, dpi=96, zoom=1.0):
    """SVG (Bytes oder Text) als PNG bei `dpi`, vergrössert um `zoom` (px-Angaben: 96 px = 1 Zoll → für 203 dpi
    zoom = 203/96). None, wenn kein Renderer da ist oder es scheitert."""
    data = svg.encode("utf-8") if isinstance(svg, str) else svg
    name = svg_renderer()
    if name == "cairosvg":
        try:
            return _cairosvg().svg2png(bytestring=data, dpi=dpi, scale=zoom)
        except Exception as e:
            log.debug("CairoSVG: %s", e)
            return None
    if name not in ("rsvg", "resvg"):
        return None
    with tempfile.TemporaryDirectory(prefix="linprint-", dir=content_tmpdir()) as tmp:
        src, dst = os.path.join(tmp, "in.svg"), os.path.join(tmp, "out.png")
        with open(src, "wb") as f:
            f.write(data)
        if name == "rsvg":
            r = _run(["rsvg-convert", "-f", "png", "-d", str(dpi), "-p", str(dpi)]
                     + (["-z", f"{zoom:.6f}"] if zoom != 1.0 else []) + [src], timeout=60)
            return r.stdout if r.returncode == 0 and r.stdout else None
        r = _run(["resvg", "--dpi", str(dpi)] + (["--zoom", f"{zoom:.6f}"] if zoom != 1.0 else []) + [src, dst], timeout=60)
        if r.returncode != 0 or not os.path.exists(dst):
            return None
        with open(dst, "rb") as f:
            return f.read()


def svg_pdf(svg_path, dst):
    """SVG-Datei als PDF schreiben (für Büro-Drucker und PDF → ZPL). resvg kann kein PDF → None
    (dann geht SVG über PNG weiter). Rückgabe: CompletedProcess-ähnlich oder None."""
    name = svg_renderer()
    if name == "rsvg":
        return _run(["rsvg-convert", "-f", "pdf", "-o", dst, svg_path], timeout=60)
    if name == "cairosvg":
        try:
            _cairosvg().svg2pdf(url=svg_path, write_to=dst)
            return subprocess.CompletedProcess([], 0, b"", b"")
        except Exception as e:
            return subprocess.CompletedProcess([], 1, b"", str(e).encode())
    return None

# ==========================================================================
# Dokumente / Konvertierung
# ==========================================================================

def detect_kind(data):
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):   # 2.1.0: JPG
        return "jpg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    low = head.lower()
    if b"<svg" in low:
        return "svg"
    if b"^xa" in low[:512] or head.startswith(b"~"):
        return "zpl"
    return None


def image_size(img):
    """Breite/Höhe in Pixeln von PNG, JPG oder GIF – ohne Zusatzpakete."""
    if img[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", img[16:24])
    if img[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", img[6:10])
    if img[:3] == b"\xff\xd8\xff":
        i = 2
        while i + 9 < len(img):
            if img[i] != 0xFF:
                i += 1
                continue
            m = img[i + 1]
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            ln = struct.unpack(">H", img[i + 2:i + 4])[0]
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", img[i + 5:i + 9])
                return w, h
            i += 2 + ln
    raise PrintError("Bild nicht lesbar (erlaubt: PNG, JPG, GIF)")


def image_to_svg(img):
    """2.1.0: PNG, JPG oder GIF als SVG einbetten (96 px = 1 Zoll) – dann wie jedes Etikett weiter
    (aufs Etikett gesetzt, bei Bedarf verkleinert, nie vergrössert)."""
    w, h = image_size(img)
    mime = "image/png" if img[:4] == b"\x89PNG" else "image/gif" if img[:3] == b"GIF" else "image/jpeg"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}px" height="{h}px">'
            f'<image width="{w}" height="{h}" xlink:href="data:{mime};base64,{base64.b64encode(img).decode()}"/></svg>').encode()


def png_to_svg(png):
    """2.0.5: PNG-Etikett eines Portals als SVG einbetten (96 px = 1 Zoll) – dann wie jedes Bild weiter."""
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise PrintError("Kein PNG")
    w, h = struct.unpack(">II", png[16:24])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}px" height="{h}px">'
            f'<image width="{w}" height="{h}" xlink:href="data:image/png;base64,{base64.b64encode(png).decode()}"/></svg>').encode()


def svg_to_pdf(svg_bytes):
    with tempfile.TemporaryDirectory(prefix="linprint-", dir=content_tmpdir()) as tmp:
        src, dst = os.path.join(tmp, "in.svg"), os.path.join(tmp, "out.pdf")
        with open(src, "wb") as f:
            f.write(svg_bytes)
        r = svg_pdf(src, dst)   # 2.1.0: eingestellter Renderer (rsvg-convert / CairoSVG)
        if r is not None:
            pass
        elif shutil.which("inkscape"):
            r = _run(["inkscape", src, "--export-type=pdf", f"--export-filename={dst}"], timeout=120)
        else:
            raise PrintError("SVG-Konvertierung nicht möglich: Paket 'librsvg2-bin' installieren")
        if r.returncode != 0 or not os.path.exists(dst):
            raise PrintError("SVG-Konvertierung fehlgeschlagen: " + _out(r))
        with open(dst, "rb") as f:
            return f.read()


def _read_pbm(path):
    with open(path, "rb") as f:
        data = f.read()
    tokens, i = [], 0
    while len(tokens) < 3:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b"#":
            while data[i:i + 1] not in (b"\n", b""):
                i += 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        tokens.append(data[i:j])
        i = j
    if tokens[0] != b"P4":
        raise PrintError("Unerwartetes Bildformat von pdftoppm")
    w, h = int(tokens[1]), int(tokens[2])
    return w, h, data[i + 1:i + 1 + ((w + 7) // 8) * h]


def _png_to_mono(png):
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise PrintError("Kein PNG")
    pos, idat, ihdr = 8, bytearray(), None
    while pos < len(png):
        ln, typ = struct.unpack(">I4s", png[pos:pos + 8])
        chunk = png[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", chunk)
        elif typ == b"IDAT":
            idat += chunk
        pos += 12 + ln
    w, h, depth, ctype, _, _, interlace = ihdr
    ch = {0: 1, 2: 3, 4: 2, 6: 4}.get(ctype)
    if depth != 8 or interlace or not ch:
        raise PrintError("PNG-Format nicht unterstützt")
    raw, stride = zlib.decompress(bytes(idat)), w * ch
    prev, out, p, bpr = bytearray(stride), bytearray(), 0, (w + 7) // 8
    for _ in range(h):
        ft, line = raw[p], bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        if ft == 1:
            for i in range(ch, stride):
                line[i] = (line[i] + line[i - ch]) & 255
        elif ft == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif ft == 3:
            for i in range(stride):
                left = line[i - ch] if i >= ch else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                b, c = prev[i], prev[i - ch] if i >= ch else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else (b if pb <= pc else c))) & 255
        prev = line
        row = bytearray(bpr)
        for x in range(w):
            px = line[x * ch:(x + 1) * ch]
            alpha = px[-1] if ch in (2, 4) else 255
            lum = px[0] if ch <= 2 else (px[0] * 299 + px[1] * 587 + px[2] * 114) // 1000
            if alpha > 127 and lum < 128:
                row[x >> 3] |= 0x80 >> (x & 7)
        out += row
    return w, h, bytes(out)


def bitmap_to_zpl(w, h, bits, copies=1):
    bpr = (w + 7) // 8
    total = bpr * h
    return (f"^XA^PW{w}^LL{h}^LH0,0^FO0,0^GFA,{total},{total},{bpr},"
            f"{bits[:total].hex().upper()}^FS^PQ{copies}^XZ\n").encode("ascii")


def pdf_to_zpl(pdf, dpi=203, copies=1):
    if not shutil.which("pdftoppm"):
        raise PrintError("PDF an ZPL-Drucker benötigt 'poppler-utils' (pdftoppm)")
    with tempfile.TemporaryDirectory(prefix="linprint-", dir=content_tmpdir()) as tmp:
        src = os.path.join(tmp, "in.pdf")
        with open(src, "wb") as f:
            f.write(pdf)
        r = _run(["pdftoppm", "-mono", "-r", str(dpi), src, os.path.join(tmp, "p")], timeout=120)
        pages = sorted(glob.glob(os.path.join(tmp, "p*.pbm")))
        if r.returncode != 0 or not pages:
            raise PrintError("PDF-Rasterung fehlgeschlagen: " + _out(r))
        return b"".join(bitmap_to_zpl(*_read_pbm(pg), copies=copies) for pg in pages)


def bitmap_to_zpl_at(w, h, bits, W, L, copies=1):
    """2.0.11: Bild mittig auf ein Etikett W × L (Punkte) setzen."""
    bpr = (w + 7) // 8
    total = bpr * h
    x, y = max(0, (W - w) // 2), max(0, (L - h) // 2)
    return (f"^XA^PW{W}^LL{L}^LH0,0^FO{x},{y}^GFA,{total},{total},{bpr},"
            f"{bits[:total].hex().upper()}^FS^PQ{copies}^XZ\n").encode("ascii")


def pdf_fit_zpl(p, pdf, copies=1):
    """2.0.11: PDF-Etikett grösser als das gemessene Etikett (kleinere Rolle)? → verkleinert und mittig.
    Nie vergrössern. None = passt bzw. keine Messung (dann normale Umwandlung)."""
    lab = printer_label_dots(p)
    if not lab or not lab[1] or not shutil.which("pdftoppm"):
        return None
    W, L, dpi = lab
    with tempfile.TemporaryDirectory(prefix="linprint-", dir=content_tmpdir()) as tmp:
        src = os.path.join(tmp, "in.pdf")
        with open(src, "wb") as f:
            f.write(pdf)
        r = _run(["pdftoppm", "-mono", "-r", str(dpi), "-f", "1", "-l", "1", src, os.path.join(tmp, "a")], timeout=120)
        first = sorted(glob.glob(os.path.join(tmp, "a*.pbm")))
        if r.returncode != 0 or not first:
            return None
        w, h, _ = _read_pbm(first[0])
        if w <= W + 4 and h <= L + 4:
            return None                                   # passt – nichts ändern
        f = min(W / w, L / h)
        r = _run(["pdftoppm", "-mono", "-r", f"{dpi * f:.2f}", src, os.path.join(tmp, "b")], timeout=120)
        pages = sorted(glob.glob(os.path.join(tmp, "b*.pbm")))
        if r.returncode != 0 or not pages:
            return None
        note_label_warn(p, {"mismatch": True, "portal": f"PDF {w * 25.4 / dpi:.0f} × {h * 25.4 / dpi:.0f} mm", "rand": "–",
                            "label": f"{W * 25.4 / dpi:.0f} × {L * 25.4 / dpi:.0f} mm", "zpl_dpi": None, "dpi": dpi},
                        "an die eingelegte Rolle angepasst")
        return b"".join(bitmap_to_zpl_at(*_read_pbm(pg), W, L, copies=copies) for pg in pages)


def svg_to_zpl(svg, dpi=203, copies=1):
    name = svg_renderer()
    if shutil.which("pdftoppm") and name in ("rsvg", "cairosvg"):
        return pdf_to_zpl(svg_to_pdf(svg), dpi, copies)
    if not name:
        raise PrintError("SVG an ZPL-Drucker benötigt 'librsvg2-bin' (rsvg-convert) oder resvg")
    png = svg_png(svg, dpi, zoom=dpi / 96.0)   # 2.1.0: resvg (Windows) direkt als Bild – px in Druckpunkte
    if not png:
        raise PrintError("SVG-Konvertierung fehlgeschlagen")
    return bitmap_to_zpl(*_png_to_mono(png), copies=copies)


def make_test_pdf(lines, size=(595, 842)):
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    w, h = size
    fs = 22 if w > 400 else 11
    text = ["BT", f"/F1 {fs} Tf", f"{int(w * 0.08)} {h - fs * 2} Td", f"({esc(lines[0])}) Tj", f"/F1 {fs * 6 // 11} Tf"]
    for ln in lines[1:]:
        text += [f"0 -{fs} Td", f"({esc(ln)}) Tj"]
    text.append("ET")
    stream = "\n".join(text).encode("latin-1", "replace")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>" % (w, h),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


_LABEL_GEOM = {}
ROLL_LEN = {}   # 2.1.2: Drucker → nach dem Rollenwechsel gemessene Länge (Punkte). Danach meldet der Zebra je nach
                # Firmware nur noch die Länge des letzten Auftrags (^LL) – die Messung gilt bis zum nächsten Wechsel.


def label_geometry(p, max_age=600):
    """2.0.4: Etikettenbreite und -länge (Punkte) aus dem Zebra lesen (SGD), 10 Min. zwischengespeichert. None = unbekannt."""
    key = p.get("name", "")
    hit = _LABEL_GEOM.get(key)
    if hit and time.time() - hit[0] < max_age:
        return hit[1]
    geom = None
    try:
        with PRINTER_LOCKS[key]:
            with Link(p, timeout=3) as link:
                v = zebra_getvars(link, ["ezpl.print_width", "zpl.label_length"])
        w, h = _int(v.get("ezpl.print_width")), _int(v.get("zpl.label_length"))
        if 100 <= w <= 2400 and 80 <= h <= 6000:
            geom = {"width": w, "length": ROLL_LEN.get(key, h)}
    except Exception as e:  # Drucker ohne SGD, nicht erreichbar … → Testetikett wie bisher
        log.debug("Etikettengrösse von %s nicht lesbar: %s", key, e)
    _LABEL_GEOM[key] = (time.time(), geom)
    if geom:
        try:
            media_check(p, geom)
        except Exception as e:   # Vorschlag ist Zusatz – Druck nie deswegen stören
            log.debug("Formatvorschlag %s: %s", key, e)
    return geom



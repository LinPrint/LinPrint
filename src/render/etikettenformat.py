# --------------------------------------------------------------------------
# 2.0.5: Etikettengrösse – Vorlage des Portals mit dem Etikett im Drucker vergleichen,
# bei Abweichung mittig setzen und nötigenfalls verkleinern (Barcode-Striche auf ganze Punkte)
# --------------------------------------------------------------------------
LABEL_FIT_MODES = ("auto", "warn", "off", "fixed")
LABEL_WARN = {}   # Drucker → letzte Abweichung (nur Formate, keine Inhalte)
TEST_WIDTH_WARN = {}   # 2.0.9 (Punkt 107): Drucker → (benötigte Breite, Druckbreite) in Punkten


def _svg_len(v, default=0.0):
    """SVG-Länge in px (96 px = 1 Zoll): 223px, 57mm, 2.2in, 223."""
    m = re.match(r"^\s*([0-9.]+)\s*(px|mm|cm|in|pt)?\s*$", str(v or ""))
    if not m:
        return default
    n, u = float(m.group(1)), (m.group(2) or "px")
    return n * {"px": 1, "mm": 96 / 25.4, "cm": 960 / 25.4, "in": 96, "pt": 96 / 72}[u]


def _translate(tf):
    m = re.search(r"translate\(\s*([-0-9.]+)[\s,]*([-0-9.]*)\s*\)", tf or "")
    return (float(m.group(1)), float(m.group(2) or 0)) if m else (0.0, 0.0)


def svg_label_info(svg):
    """Format einer Etiketten-Vorlage: Fläche, Rand (Versatz) und Modulbreite eines Barcodes, alles in px.
    None, wenn kein lesbares SVG."""
    try:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(svg.decode("utf-8", "replace") if isinstance(svg, bytes) else svg)
    except Exception:
        return None
    if not root.tag.endswith("svg"):
        return None
    w, h = _svg_len(root.get("width")), _svg_len(root.get("height"))
    vb = [float(x) for x in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if x] if root.get("viewBox") else []
    if (not w or not h) and len(vb) == 4:
        w, h = w or vb[2], h or vb[3]
    if not w or not h:
        return None
    ox = oy = 0.0
    kids = [k for k in root if not k.tag.endswith(("rect", "defs", "style", "title"))]
    if kids and kids[0].tag.endswith("g"):
        ox, oy = _translate(kids[0].get("transform"))
    rot = re.search(r"rotate\(\s*(-?[0-9.]+)", (kids[0].get("transform") or "") if kids else "")
    module, mx, my = None, 0.0, 0.0

    def walk(el, ax, ay):   # Barcode suchen: viele Rechtecke gleicher Höhe
        nonlocal module, mx, my
        rects = [r for r in el if r.tag.endswith("rect")]
        if len(rects) >= 10:
            ws = [float(r.get("width") or 0) for r in rects if r.get("height") == rects[-1].get("height")]
            ws = [x for x in ws if x > 0]
            if len(ws) >= 10 and module is None:
                module, mx, my = min(ws), ax, ay
        for k in el:
            dx, dy = (_svg_len(k.get("x")), _svg_len(k.get("y"))) if k.tag.endswith("svg") else _translate(k.get("transform")) if k.tag.endswith("g") else (0, 0)
            if not k.tag.endswith("rect"):
                walk(k, ax + dx, ay + dy)
    walk(root, 0.0, 0.0)
    return {"w": w, "h": h, "ox": ox, "oy": oy, "rot": float(rot.group(1)) if rot else 0.0,
            "module": module, "mx": mx, "my": my}


def px_mm(v):
    return round(v * 25.4 / 96 * 2) / 2   # auf 0,5 mm – so wie im Portal eingestellt


def printer_label_dots(p):
    """Etikett im Drucker in Punkten (Breite, Länge) – Breite aus der Einstellung, sonst Druckbreite; Länge vom Zebra."""
    dpi = int(p.get("dpi") or 203)
    geom = label_geometry(p)
    width = None
    try:
        if float(p.get("label_w_mm") or 0) > 5:
            width = round(float(p["label_w_mm"]) * dpi / 25.4)
    except ValueError:
        pass
    if not geom and not width:
        return None
    return (width or geom["width"], (geom or {}).get("length") or 0, dpi)


def label_fit_check(p, info, zpl=None):
    """Vergleicht Vorlage (SVG) und Etikett. Gibt dict mit mismatch/mm-Angaben oder None."""
    lab = printer_label_dots(p) if info else None
    if not lab or not info:
        return None
    W, L, dpi = lab
    cw, ch = info["w"] - info["ox"], info["h"] - info["oy"]
    tw, th = px_mm(cw), px_mm(ch)
    lw, ll = round(W * 25.4 / dpi * 2) / 2, (round(L * 25.4 / dpi * 2) / 2 if L else None)
    bad = abs(tw - lw) > 1.5 or (ll is not None and abs(th - ll) > 1.5)
    zdpi = None
    if zpl:   # ZPL für andere Auflösung erzeugt? (Breite der ZPL ≠ Breite der Vorlage)
        m = re.search(rb"\^PW(\d+)", zpl if isinstance(zpl, bytes) else zpl.encode())
        if m and info["w"]:
            ratio = int(m.group(1)) / (px_mm(info["w"]) * dpi / 25.4)
            if ratio < 0.8 or ratio > 1.25:
                zdpi, bad = round(dpi * ratio), True
    return {"mismatch": bad, "portal": f"{tw:g} × {th:g} mm", "rand": f"{px_mm(info['ox']):g}/{px_mm(info['oy']):g} mm",
            "label": f"{lw:g} × {ll:g} mm" if ll else f"{lw:g} mm breit", "zpl_dpi": zdpi, "dpi": dpi}


def note_label_warn(p, chk, action):
    if chk and chk.get("mismatch"):
        LABEL_WARN[p["name"]] = dict(chk, action=action, time=time.strftime("%Y-%m-%d %H:%M"))
        log.info("Etikettenformat passt nicht (%s): Portal %s, Rand %s – Drucker %s → %s", p["name"], chk["portal"],
                 chk["rand"], chk["label"], action)
    elif chk is not None:
        LABEL_WARN.pop(p["name"], None)


def svg_fit_zpl(p, svg, copies=1):
    """Vorlage auf das Etikett setzen: mittig, bei Bedarf verkleinert. Barcode-Module auf ganze Druckpunkte.
    None = keine Anpassung möglich (dann normale Umwandlung)."""
    info, lab = svg_label_info(svg), printer_label_dots(p)
    if not info or not lab or not svg_available():
        return None
    W, L, dpi = lab
    cw, ch = info["w"] - info["ox"], info["h"] - info["oy"]
    L = L or round(ch * dpi / 96)
    f = dpi / 96.0
    fit = min(1.0, W / (cw * f), L / (ch * f))
    s = f * fit
    if info["module"]:   # ganze Punkte pro Barcode-Modul (mind. 2), nie grösser als passend
        k = max(2, int(info["module"] * s + 1e-6))
        s = min(s, k / info["module"]) if k / info["module"] <= s + 1e-9 else s
    try:
        sx, sy = float(p.get("shift_x_mm") or 0) * dpi / 25.4, float(p.get("shift_y_mm") or 0) * dpi / 25.4
    except ValueError:
        sx = sy = 0.0
    tx = (W - cw * s) / 2 - info["ox"] * s + sx
    ty = (L - ch * s) / 2 - info["oy"] * s + sy
    if info["module"]:   # Barcode-Ursprung auf ganzen Punkt legen
        tx += round(info["mx"] * s + tx) - (info["mx"] * s + tx)
        ty += round(info["my"] * s + ty) - (info["my"] * s + ty)
    body = svg.decode("utf-8", "replace") if isinstance(svg, bytes) else svg
    inner = re.sub(r"^\s*<\?xml[^>]*>\s*", "", body)
    doc = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}px" height="{L}px" viewBox="0 0 {W} {L}" '
           f'shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/>'
           f'<g transform="translate({tx:.3f} {ty:.3f}) scale({s:.6f})">{inner}</g></svg>')
    png = svg_png(doc, 96)   # 2.1.0: eingestellter Renderer
    if not png:
        return None
    return bitmap_to_zpl(*_png_to_mono(png), copies=copies)


def label_unset(cfg):
    """2.0.9 (Punkt 102): Zebra-Drucker ohne festes Etikettenformat – Erinnerung in Glocke, Menü und Shell."""
    return [p["name"] for p in cfg.manual_printers()
            if (p.get("language") or "zpl") == "zpl"
            and not (p.get("label_fit") == "fixed" and label_fix(p) and p.get("fix_confirm") != "0")]


def label_fix(p):
    """2.0.9: festes Etikettenformat wie im Portal – (Breite, Höhe, Rand links, Rand oben) in mm oder None."""
    try:
        v = [float(x) for x in str(p.get("fix_mm") or "").replace(";", ",").split(",")]
    except ValueError:
        return None
    return tuple(v) if len(v) == 4 and v[0] > 5 and v[1] > 5 else None


def parse_label_fix(s):
    """„55,31,3,3“ → „55,31,3,3“ (geprüft). Leer = kein festes Format."""
    s = str(s or "").strip().replace(";", ",").replace(" ", "")
    if not s:
        return ""
    try:
        v = [float(x) for x in s.split(",")]
    except ValueError:
        v = []
    if len(v) != 4 or not (10 <= v[0] <= 120 and 10 <= v[1] <= 300 and 0 <= v[2] <= 20 and 0 <= v[3] <= 20):
        raise PrintError("Festes Format: Breite,Höhe,Rand links,Rand oben in mm – z. B. 55,31,3,3")
    return ",".join(f"{round(x * 2) / 2:g}" for x in v)


def svg_fixed_zpl(p, svg, copies=1):
    """2.0.9: Vorlage immer gleich setzen, egal was im Portal eingestellt ist: Rand des Portals weg, Inhalt in
    Originalgrösse (100 %) mit Rand links/oben auf Breite × Höhe – nur verkleinert, wenn der Inhalt selbst nicht
    passt. Das Portal zeichnet Schrift und Barcode immer gleich gross; Breite/Höhe dort sind nur die Fläche.
    None = nicht möglich."""
    fx, info = label_fix(p), svg_label_info(svg)
    if not fx or not info or not svg_available():
        return None
    dpi = int(p.get("dpi") or 203)
    d = lambda mm: mm * dpi / 25.4
    W, H, L0, T0 = (d(x) for x in fx)
    cw, ch = info["w"] - info["ox"], info["h"] - info["oy"]
    if cw <= 0 or ch <= 0:
        return None
    # 2.0.9: kleinere Rolle eingelegt als das feste Format? → auf das gemessene Etikett verkleinern und mittig setzen
    adapt, m = False, d(1)
    g = label_geometry(p) if (p.get("ip") or p.get("device")) and _cfg_bool("printers", "auto_media") else None
    if g:   # 2.1.2: Rolle bekannt → deren Breite zählt, nicht die Breite aus dem letzten Auftrag (^PW)
        r = printer_roll(p)
        if r and abs(g["length"] * 25.4 / dpi - r["h"]) <= ROLL_TOL:
            g = dict(g, width=max(g["width"], round(d(min(r["w"], head_mm(p))))))
    body = svg.decode("utf-8", "replace") if isinstance(svg, bytes) else svg
    inner = re.sub(r"^\s*<\?xml[^>]*>\s*", "", body)
    # Fläche des Portals nicht abschneiden: ist sie dort zu klein eingestellt, bleibt der Inhalt trotzdem ganz
    inner = re.sub(r"<svg\b", '<svg overflow="visible"', re.sub(r'(<svg\b[^>]*?)\s+overflow="[^"]*"', r"\1", inner, count=1), count=1)

    def render(cwd, chd, tx, ty, s):
        doc = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{cwd}px" height="{chd}px" viewBox="0 0 {cwd} {chd}" '
               f'shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/>'
               f'<g transform="translate({tx:.3f} {ty:.3f}) scale({s:.6f})">{inner}</g></svg>')
        png = svg_png(doc, 96)   # 2.1.0: eingestellter Renderer
        return _png_to_mono(png) if png else None

    s0 = dpi / 96.0
    first = render(round(max(W, cw * s0) * 2), round(max(H, ch * s0) * 2), -info["ox"] * s0, -info["oy"] * s0, s0)
    if not first:
        return None
    bw, bh, bits = first          # tatsächlicher Inhalt (schwarze Punkte) ohne den Rand des Portals
    bpr, ex, ey, sx = (bw + 7) // 8, 0, 0, bw
    for y in range(bh):
        row = bits[y * bpr:(y + 1) * bpr]
        if any(row):
            ey = y + 1
            last = max(i for i, v in enumerate(row) if v)
            ex = max(ex, last * 8 + 8 - (row[last] & -row[last]).bit_length() + 1)
            first = next(i for i, v in enumerate(row) if v)
            sx = min(sx, first * 8 + 8 - row[first].bit_length())   # 2.1.0: erster schwarzer Punkt links
    ex, ey, sx = max(ex, 1), max(ey, 1), min(sx, max(ex, 1) - 1)
    # Ragt der tatsächliche Inhalt über das im Zebra gemessene Etikett hinaus (kleinere Rolle eingelegt)?
    if g and (L0 + min(W, ex) > g["width"] + d(0.5) or T0 + min(H, ey) > g["length"] + d(0.5)):
        adapt = True
        note_label_warn(p, {"mismatch": True, "portal": f"{fx[0]:g} × {fx[1]:g} mm", "rand": f"{fx[2]:g}/{fx[3]:g} mm",
                            "label": f"{g['width'] * 25.4 / dpi:.0f} × {g['length'] * 25.4 / dpi:.0f} mm",
                            "zpl_dpi": None, "dpi": dpi}, "an die eingelegte Rolle angepasst")
        W, H, L0, T0 = g["width"] - 2 * m, g["length"] - 2 * m, m, m
    s = s0 * min(1.0, W / ex, H / ey)
    if info["module"]:   # Barcode-Modul auf den nächsten ganzen Punkt (mind. 1) – passt es dann nicht, abrunden
        k = max(1, round(info["module"] * s))
        if ex * (k / info["module"]) / s0 > W + 1 or ey * (k / info["module"]) / s0 > H + 1:
            k = max(1, int(info["module"] * s + 1e-6))
        s = k / info["module"]
    if adapt:   # Inhalt auf dem kleineren Etikett mittig
        k = s / s0   # 2.1.0: sichtbarer Inhalt links höchstens 3 mm vom Rand – alles bleibt drauf
        L0 = min(d(3), L0 + max(0.0, (W - (ex - sx) * k) / 2)) - sx * k
        T0 += max(0.0, (H - ey * s / s0) / 2)
        W, H = W + 2 * m - L0, H + 2 * m - T0
    elif _cfg_bool("label", "center"):   # 2.1.0: Portal-Etikett auf der eingelegten Rolle mittig
        roll = printer_roll(p)
        if roll:
            RW, RH = d(roll["w"]), d(roll["h"])
            k = s / s0
            cw2, ch2 = ex * k, ey * k
            # mittig nach dem sichtbaren Inhalt, links aber höchstens 3 mm Abstand
            L0, T0 = min(d(3), max(m, (RW - (ex - sx) * k) / 2)) - sx * k, max(m, (RH - ch2) / 2)
            W, H = max(RW - L0, cw2), max(RH - T0, ch2)
    tx, ty = L0 - info["ox"] * s, T0 - info["oy"] * s
    if info["module"]:
        tx += round(info["mx"] * s + tx) - (info["mx"] * s + tx)
        ty += round(info["my"] * s + ty) - (info["my"] * s + ty)
    out = render(round(L0 + W), round(T0 + H), tx, ty, s)
    return bitmap_to_zpl(*out, copies=copies) if out else None


def zpl_content_box(zpl):
    """Wo liegt der Inhalt einer ZPL? (x0, y0, y1) in Punkten aus ^FO/^FT, Schrift- und Barcodehöhen. None = unklar."""
    s = zpl.decode("utf-8", "replace") if isinstance(zpl, bytes) else zpl
    if "^GF" in s.upper() or "^XG" in s.upper():
        return None   # Bild in der ZPL – Lage nicht sicher bestimmbar
    font_h, bar_h, xs, y0, y1 = 9, 10, [], None, None
    for m in re.finditer(r"\^(FO|FT)(\d+),(\d+)(.*?)\^FS", s, re.S | re.I):
        kind, x, y, body = m.group(1).upper(), int(m.group(2)), int(m.group(3)), m.group(4)
        h = None
        b = re.search(r"\^B[0-9A-Z]([NRIB])?,?(\d*)", body, re.I)
        if b:
            h = int(b.group(2)) if b.group(2) else bar_h
        else:
            a = re.search(r"\^A[0-9A-Z@]([NRIB])?,?(\d*)", body, re.I)
            h = int(a.group(2)) if a and a.group(2) else font_h
        top = y - h if kind == "FT" else y
        xs.append(x)
        y0 = top if y0 is None else min(y0, top)
        y1 = top + h if y1 is None else max(y1, top + h)
    for m in re.finditer(r"\^CF[0-9A-Z],(\d+)", s, re.I):
        font_h = int(m.group(1))
    if y0 is None:
        return None
    return min(xs), y0, y1


def zpl_move(zpl, dx, dy):
    """Alle ^FO/^FT-Positionen verschieben (nie unter 0) – Schrift und Barcodes bleiben unverändert."""
    def mv(m):
        return b"^%s%d,%d" % (m.group(1), max(0, int(m.group(2)) + dx), max(0, int(m.group(3)) + dy))
    return re.sub(rb"\^(FO|FT|fo|ft)(\d+),(\d+)", mv, zpl)


def zpl_fit(p, zpl):
    """ZPL des Portals mittig aufs Etikett legen, wenn der Inhalt übersteht oder deutlich aus der Mitte liegt.
    Gibt (zpl, info) zurück; info None = nichts geändert."""
    lab = printer_label_dots(p)
    box = zpl_content_box(zpl)
    if not lab or not lab[1] or not box:
        return zpl, None
    W, L, dpi = lab
    x0, y0, y1 = box
    h = y1 - y0
    mm = lambda d: round(d * 25.4 / dpi * 2) / 2
    info = {"portal": f"Inhalt {mm(h):g} mm hoch, {mm(y0):g}–{mm(y1):g} mm", "rand": f"{mm(x0):g}/{mm(y0):g} mm",
            "label": f"{mm(W):g} × {mm(L):g} mm", "zpl_dpi": None, "dpi": dpi}
    if h > L:
        return zpl, dict(info, mismatch=True, toobig=True)
    dy = round((L - h) / 2) - y0
    if y1 + dy > L:
        dy = L - y1
    edge = round(dpi / 25.4)   # mind. 1 mm Abstand zum Etikettenende (Einzug ist nie ganz genau)
    over = y1 > L - edge or y0 < 0
    if not over or abs(dy) < round(0.5 * dpi / 25.4):
        return zpl, None   # passt aufs Etikett – Layout der Praxissoftware nie ungefragt verschieben
    return zpl_move(zpl if isinstance(zpl, bytes) else zpl.encode("utf-8"), 0, dy), dict(info, mismatch=True, moved=dy)


def _svg_too_big(p, svg):
    """Ist der Inhalt der Vorlage (ohne Rand) grösser als das Etikett? Dann muss verkleinert werden (Bild)."""
    info, lab = svg_label_info(svg), printer_label_dots(p)
    if not info or not lab:
        return False
    W, L, dpi = lab
    f = dpi / 96.0
    return (info["w"] - info["ox"]) * f > W + 4 or (L and (info["h"] - info["oy"]) * f > L + 4)


def zpl_shift(zpl, p):
    """Feinabgleich pro Drucker: ganze ZPL um x/y mm verschieben (^LH)."""
    try:
        dpi = int(p.get("dpi") or 203)
        dx, dy = round(float(p.get("shift_x_mm") or 0) * dpi / 25.4), round(float(p.get("shift_y_mm") or 0) * dpi / 25.4)
    except ValueError:
        return zpl
    if not dx and not dy:
        return zpl

    def lh(m):
        return b"^LH%d,%d" % (max(0, int(m.group(1)) + dx), max(0, int(m.group(2) or 0) + dy))
    out, n = re.subn(rb"\^LH(\d+),?(\d*)", lh, zpl)
    if n:
        return out
    return re.sub(rb"\^XA", b"^XA^LH%d,%d" % (max(0, dx), max(0, dy)), zpl)


def set_printer_label(cfg, name, width=None, fit=None, shift_x=None, shift_y=None, fix=None, roll=None):
    """Etikettenbreite (mm), Anpassung (auto|warn|off|fixed), Feinabgleich (mm) und festes Format eines Zebra speichern."""
    printers = cfg.manual_printers()
    p = next((x for x in printers if x["name"] == name), None)
    if not p:
        raise PrintError(f"Drucker „{name}“ nicht gefunden")
    if width is not None:
        w = float(str(width).replace(",", ".") or 0)
        if w and not 10 <= w <= 120:
            raise PrintError("Etikettenbreite: 10–120 mm (0 = Druckbreite des Zebra)")
        p["label_w_mm"] = f"{w:g}" if w else ""
    if fit is not None:
        if fit not in LABEL_FIT_MODES:
            raise PrintError("Anpassung: auto, warn, off oder fixed")
        p["label_fit"] = fit
    if fix is not None:
        p["fix_mm"] = parse_label_fix(fix)
        p.pop("fix_confirm", None)   # Werte bestätigt → Erinnerung weg
        sug = MEDIA_SUGGEST.get(name)
        if roll is None and not sug:
            p.pop("roll_mm", None)   # Format von Hand geändert – eingelegte Rolle unbekannt
    if roll is not None:
        try:
            rw, rh = (_half(float(str(x).replace(",", "."))) for x in str(roll).lower().split("x"))
        except ValueError:
            rw = rh = 0
        if roll and not (10 <= rw <= 120 and 10 <= rh <= 300):
            raise PrintError("Rolle: Breite x Länge in mm – z. B. 57x32")
        p["roll_mm"] = f"{rw:g}x{rh:g}" if roll else ""
        p["roll_ok"] = "1" if roll else ""       # 2.1.2: Breite von einem Menschen bestätigt
        sug = MEDIA_SUGGEST.get(name)
        if roll and fix and sug and not any(c["roll"] == p["roll_mm"] and c["fix"] == p["fix_mm"] and not c["learned"]
                                            for c in sug.get("choices", [])):
            learn_roll(cfg, rw, rh, p["fix_mm"])   # 2.1.0: übernommenes Format für die nächste Rolle merken
    if p.get("label_fit") == "fixed" and not label_fix(p):
        raise PrintError("Festes Format: Breite, Höhe und Rand eintragen – z. B. 55,31,3,3")
    for key, v in (("shift_x_mm", shift_x), ("shift_y_mm", shift_y)):
        if v is not None:
            x = float(str(v).replace(",", ".") or 0)
            if abs(x) > 10:
                raise PrintError("Feinabgleich: höchstens ±10 mm")
            p[key] = f"{round(x * 2) / 2:g}"
    for k in [k for k, v in p.items() if v == ""]:
        p.pop(k)
    cfg.save_manual_printers(printers)
    if roll:   # 2.1.2: übernommene Rolle gilt bis zum nächsten Rollenwechsel – der Zebra meldet hier oft noch die
               # Länge des letzten Testetiketts im alten Format, und derselbe Vorschlag käme sofort wieder
        ROLL_LEN[name] = round(rh * int(p.get("dpi") or 203) / 25.4)
    _LABEL_GEOM.pop(name, None)
    LABEL_WARN.pop(name, None)
    MEDIA_SUGGEST.pop(name, None)   # 2.0.11: Format übernommen bzw. geändert
    return {k: p.get(k, "") for k in ("label_w_mm", "label_fit", "shift_x_mm", "shift_y_mm", "fix_mm", "roll_mm")}


def set_printer_address(cfg, name, ip, port=None):
    """Nur die Adresse eines Zebra ändern – Name, Standard, Arbeitsplätze, Statistik bleiben. Vorher Verbindung prüfen."""
    printers = cfg.manual_printers()
    p = next((x for x in printers if x["name"] == name), None)
    if not p:
        raise PrintError(f"Drucker „{name}“ nicht gefunden")
    if p.get("conn") == "usb":
        raise PrintError("USB-Drucker haben keine IP-Adresse")
    ip = str(ip or "").strip()
    port = str(port or p.get("port") or "9100").strip()
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        if not re.match(r"^[A-Za-z0-9.-]{1,253}$", ip):
            raise PrintError("Ungültige IP-Adresse")
    if not port.isdigit() or not 0 < int(port) < 65536:
        raise PrintError("Ungültiger Port")
    try:
        socket.create_connection((ip, int(port)), timeout=3).close()
    except OSError:
        raise PrintError(f"Unter {ip}:{port} antwortet kein Drucker – Adresse prüfen oder „Drucker suchen“")
    old = f"{p.get('ip')}:{p.get('port', '9100')}"
    p["ip"], p["port"] = ip, port
    cfg.save_manual_printers(printers)
    _LABEL_GEOM.pop(name, None)
    log.info("Adresse von %s geändert: %s → %s:%s", name, old, ip, port)
    return {"name": name, "ip": ip, "port": port, "old": old}


def make_test_zpl(printer, cfg=None):
    """Testetikett. Mit cfg: Grösse des eingelegten Etiketts beim Zebra abfragen und das Layout daran anpassen."""
    now = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    geom, dpi, fx, info = None, 203, None, ""
    if cfg is not None:
        p = next((x for x in cfg.manual_printers() if x["name"] == printer and x.get("language") == "zpl"), None)
        if p:
            dpi = _int(p.get("dpi"), 203) or 203
            fx = label_fix(p)   # 2.0.9 (Punkt 101): festes Format zuerst, dann eingetragene Breite + Länge vom Zebra
            if fx:
                d = lambda v: round(v * dpi / 25.4)
                geom = {"width": d(fx[0]), "length": d(fx[1])}
                info = f"{fx[0]:g} × {fx[1]:g} mm, Rand {fx[2]:g}/{fx[3]:g}"
                pg = label_geometry(p) or {}
                TEST_WIDTH_WARN.pop(printer, None)
                # 2.1.2: Grenze ist der Druckkopf, nicht die letzte Einstellung des Zebra
                head = int(head_mm(p) * dpi / 25.4 + 0.5)
                if pg.get("width") and geom["width"] + d(fx[2]) > head + 2:
                    if printer_roll(p, cfg) and _cfg_bool("label", "center"):
                        # Bekannte Rolle: Portal-Etiketten werden mittig gesetzt und passen auf den Druckkopf –
                        # Testrahmen ebenso begrenzen statt nach jedem Testdruck zu warnen
                        geom["width"] = head - d(fx[2])
                    else:
                        TEST_WIDTH_WARN[printer] = (geom["width"] + d(fx[2]), head)
            else:
                lab = printer_label_dots(p)
                geom = {"width": lab[0], "length": lab[1]} if lab and lab[1] else label_geometry(p)
    if not geom:
        return ("^XA^CI28\n^FO20,20^A0N,34,34^FDLinPrint Testdruck^FS\n"
                f"^FO20,65^A0N,24,24^FD{printer[:28]}^FS\n^FO20,95^A0N,24,24^FD{now}^FS\n"
                "^FO20,130^BY2^BCN,50,Y,N,N^FD123456789^FS\n^XZ\n").encode("utf-8")
    w, h = geom["width"], geom["length"]
    ox, oy = (round(fx[2] * dpi / 25.4), round(fx[3] * dpi / 25.4)) if fx else (0, 0)
    s = max(0.45, min(2.5, w / 400, h / 230)) * 0.9    # Layout für ca. 400 × 230 Punkte; 2.0.9: 10 % kleiner
    f = lambda v: max(1, int(round(v * s)))
    mm = lambda d: round(d * 25.4 / dpi)
    ins = round(1.5 * dpi / 25.4)                        # 2.0.9: Rahmen 1,5 mm vom Rand – Toleranz beim Einlegen
    m = f(16) + ins
    y1, y2, y3, y4 = m, m + f(42), m + f(70), m + f(100)
    bc = f(48) if h - y4 > f(48) + f(26) else max(16, h - y4 - f(26))
    size = info or f"{mm(w)}×{mm(h)} mm"
    tw = TEST_WIDTH_WARN.get(printer) if fx else None
    fw = max(f(40), tw[1] - ox) if tw else w            # Rahmen nicht über die Druckbreite hinaus
    return ("^XA^CI28\n" + f"^PW{w + ox}^LL{h + oy}^LH{ox},{oy}\n"
            f"^FO{m},{y1}^A0N,{f(34)},{f(34)}^FDLinPrint Testdruck^FS\n"
            f"^FO{m},{y2}^A0N,{f(24)},{f(24)}^FD{printer[:16]} · {now}^FS\n"
            f"^FO{m},{y3}^A0N,{f(22)},{f(22)}^FD{size} · {dpi} dpi^FS\n"
            f"^FO{m},{y4}^BY{max(1, f(2))}^BCN,{bc},Y,N,N^FD123456789^FS\n"
            f"^FO{ins},{ins}^GB{max(f(40), fw - 2 * ins)},{max(f(40), h - 2 * ins)},{max(2, f(3))}^FS\n^XZ\n").encode("utf-8")



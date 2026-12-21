# --------------------------------------------------------------------------
# 2.0.11: Neue Rolle erkannt → Vorschlag „Format übernehmen“ (ein Klick); bis dahin passt LinPrint selbst an
# --------------------------------------------------------------------------
MEDIA_SUGGEST = {}   # Drucker → {w, h, fix, current, time} (nur Formate, keine Inhalte)
ROLL_WIDTHS = (25, 32, 38, 40, 50, 51, 54, 57, 60, 76, 102)   # gängige Rollenbreiten (mm) als Auswahl


def _half(v):
    return round(v * 2) / 2


def media_suggestion(fx, w_mm, h_mm):
    """Vorschlag für das feste Format (Breite, Höhe, Rand links, Rand oben) zum gemessenen Etikett.
    Höhe aus der gemessenen Länge; Breite wie bisher, nur begrenzt auf die Druckbreite des Zebra.
    Ränder wie bisher, aber höchstens so gross, dass mind. 10 mm Fläche bleiben."""
    left, top = fx[2], fx[3]
    if w_mm - left < 10:
        left = 0.0
    if h_mm - top < 10:
        top = 0.0
    return (_half(min(fx[0], w_mm - left)), _half(h_mm - top), left, top)


def media_check(p, geom):
    """Gemessenes Etikett mit dem festen Format vergleichen. Abweichung > 1,5 mm → Vorschlag (Glocke, Drucker,
    vereinfachte Ansicht). Die Länge misst der Zebra selbst; die Breite kennt er nur aus seiner Einstellung."""
    name, fx = p.get("name", ""), label_fix(p)
    if not fx or (p.get("language") or "zpl") != "zpl":
        MEDIA_SUGGEST.pop(name, None)
        return None
    dpi = int(p.get("dpi") or 203)
    w_mm, h_mm = _half(geom["width"] * 25.4 / dpi), _half(geom["length"] * 25.4 / dpi)
    need_w, need_h = fx[0] + fx[2], fx[1] + fx[3]
    if abs(h_mm - need_h) <= 1.5:
        # Auslöser ist nur die Länge: die misst der Zebra zuverlässig. Die „Breite“ ist bloss seine Einstellung
        # (ezpl.print_width) – sonst gäbe es bei vielen Druckern dauernd Vorschläge, obwohl alles passt.
        MEDIA_SUGGEST.pop(name, None)       # passt (wieder) – Vorschlag weg
        return None
    sug = media_suggestion(fx, w_mm, h_mm)
    old = MEDIA_SUGGEST.get(name)
    MEDIA_SUGGEST[name] = {"w": w_mm, "h": h_mm, "fix": ",".join(f"{v:g}" for v in sug),
                           "current": ",".join(f"{v:g}" for v in fx), "time": time.strftime("%Y-%m-%d %H:%M"),
                           "smaller": h_mm < need_h - 1.5}
    if not old or old.get("fix") != MEDIA_SUGGEST[name]["fix"]:
        log.info("%s: Etikett gemessen %g × %g mm, eingestellt %g × %g mm (Rand %g/%g) → Vorschlag %s",
                 name, w_mm, h_mm, fx[0], fx[1], fx[2], fx[3], MEDIA_SUGGEST[name]["fix"])
    return MEDIA_SUGGEST[name]



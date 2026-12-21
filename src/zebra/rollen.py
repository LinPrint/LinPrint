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


# 2.1.0: Rollenkatalog ZD410/ZD411 (Druckbreite 56 mm bzw. 54 mm bei 300 dpi). Standard: Zebra Z-Select 2000D
# 57 × 32 mm, Art.-Nr. 800262-125. Dazu je zwei Formate kürzer und länger sowie gängige schmalere Rollen.
ROLL_CATALOG = (
    {"w": 57, "h": 32, "part": "800262-125", "std": True, "fix": "55,31,3,3"},
    {"w": 57, "h": 25}, {"w": 57, "h": 19},
    {"w": 57, "h": 38}, {"w": 57, "h": 51},
    {"w": 51, "h": 25}, {"w": 51, "h": 32}, {"w": 50, "h": 25}, {"w": 50, "h": 30},
    {"w": 38, "h": 25}, {"w": 32, "h": 25}, {"w": 25, "h": 25},
)
ROLL_TOL = 1.5   # mm – so genau misst der Zebra die Länge


def roll_fix(w, h):
    """Festes Format (Breite, Höhe, Rand links, Rand oben) zu einer Rolle – wie beim Standard 57 × 32 → 55,31,3,3."""
    m = 3 if h >= 30 else (2.5 if h >= 24 else 2)
    return ",".join(f"{v:g}" for v in (max(10, w - 2), max(10, h - 1), m, m))


def _roll_key(w, h):
    return f"{w:g}x{h:g}"


def learned_rolls(cfg=None):
    """Selbst gelernte Formate (bei „Übernehmen“ gespeichert): [{w, h, fix, learned}] – nur Masse, keine Inhalte."""
    cfg = cfg or SERVE_CFG[0]
    out = []
    for part in str((cfg.get("label", "learned_rolls", "") if cfg else "") or "").split(";"):
        try:
            k, fix = part.split("=", 1)
            w, h = (float(x) for x in k.lower().split("x"))
            out.append({"w": w, "h": h, "fix": parse_label_fix(fix), "learned": True})
        except (ValueError, PrintError):
            continue
    return out


def roll_catalog(cfg=None):
    """Katalog + gelernte Formate; gelernte ersetzen gleiche Masse aus dem Katalog."""
    learned = learned_rolls(cfg)
    have = {(r["w"], r["h"]) for r in learned}
    base = [dict(r, fix=r.get("fix") or roll_fix(r["w"], r["h"])) for r in ROLL_CATALOG if (r["w"], r["h"]) not in have]
    return base + learned


def learn_roll(cfg, w, h, fix):
    """Übernommenes Format merken (höchstens 20). Gleiche Masse werden überschrieben."""
    if not cfg or not w or not h or not fix:
        return
    key = _roll_key(_half(float(w)), _half(float(h)))
    items = [x for x in str(cfg.get("label", "learned_rolls", "") or "").split(";") if x and not x.lower().startswith(key + "=")]
    items = (items + [f"{key}={fix}"])[-20:]
    cfg.set("label", "learned_rolls", ";".join(items))
    cfg.save()


def printer_roll(p, cfg=None):
    """Welche Rolle ist laut LinPrint eingelegt? Aus „roll_mm“ oder – wenn das feste Format einem Katalogformat
    entspricht – aus dem Katalog. None = unbekannt."""
    try:
        w, h = (float(x) for x in str(p.get("roll_mm") or "").lower().split("x"))
        return {"w": w, "h": h}
    except ValueError:
        pass
    fix = str(p.get("fix_mm") or "")
    return next(({"w": r["w"], "h": r["h"]} for r in roll_catalog(cfg) if fix and r["fix"] == fix), None)


def _apply_roll(p, roll, measured):
    """Eindeutig erkannte Rolle ohne Klick übernehmen (Info in der Glocke). True = übernommen."""
    cfg = SERVE_CFG[0]
    if not cfg or not cfg.getbool("printers", "roll_catalog"):
        return False
    name = p.get("name", "")
    try:
        set_printer_label(cfg, name, fit="fixed", fix=roll["fix"], roll=_roll_key(roll["w"], roll["h"]))
    except Exception as e:
        log.warning("%s: Rolle %s nicht übernommen: %s", name, _roll_key(roll["w"], roll["h"]), e)
        return False
    p.update(fix_mm=roll["fix"], label_fit="fixed", roll_mm=_roll_key(roll["w"], roll["h"]))   # gilt schon für diesen Auftrag
    what = f"{roll['w']:g} × {roll['h']:g} mm" + (f" ({roll['part']})" if roll.get("part") else "")
    log.info("%s: neue Rolle erkannt (gemessen %g mm lang) → %s, Format %s", name, measured, what, roll["fix"])
    try:
        NOTICES.add(f"Neue Rolle bei {name}: {what}", f"Format {roll['fix']} automatisch übernommen", link="raw-card")
    except Exception:
        pass
    return True


def media_check(p, geom):
    """Gemessenes Etikett mit dem festen Format vergleichen. Abweichung > 1,5 mm → Rolle im Katalog suchen (2.1.0):
    eindeutig → ohne Klick übernehmen; mehrere oder unbekannt → Vorschlag (Glocke, Drucker, vereinfachte Ansicht).
    Die Länge misst der Zebra selbst; die Breite kennt er nur aus seiner Einstellung."""
    name, fx = p.get("name", ""), label_fix(p)
    if not fx or (p.get("language") or "zpl") != "zpl":
        MEDIA_SUGGEST.pop(name, None)
        return None
    dpi = int(p.get("dpi") or 203)
    w_mm, h_mm = _half(geom["width"] * 25.4 / dpi), _half(geom["length"] * 25.4 / dpi)
    need_w, need_h = fx[0] + fx[2], fx[1] + fx[3]
    cur = printer_roll(p)
    if abs(h_mm - need_h) <= ROLL_TOL or (cur and abs(h_mm - cur["h"]) <= ROLL_TOL):
        # Auslöser ist nur die Länge: die misst der Zebra zuverlässig. Die „Breite“ ist bloss seine Einstellung
        # (ezpl.print_width) – sonst gäbe es bei vielen Druckern dauernd Vorschläge, obwohl alles passt.
        MEDIA_SUGGEST.pop(name, None)       # passt (wieder) – Vorschlag weg
        return None
    hits = sorted((r for r in roll_catalog() if abs(r["h"] - h_mm) <= ROLL_TOL), key=lambda r: abs(r["h"] - h_mm))
    prev_w = cur["w"] if cur else min(ROLL_WIDTHS, key=lambda x: abs(x - (fx[0] + 2)))
    same_w = [r for r in hits if abs(r["w"] - prev_w) <= 1]
    pick = hits[0] if len(hits) == 1 else (same_w[0] if len(same_w) == 1 else None)   # bisherige Breite gewinnt
    if pick and _apply_roll(p, pick, h_mm):
        MEDIA_SUGGEST.pop(name, None)
        return None
    sug = pick["fix"] if pick else (same_w or hits)[0]["fix"] if hits else ",".join(f"{v:g}" for v in media_suggestion(fx, w_mm, h_mm))
    old = MEDIA_SUGGEST.get(name)
    MEDIA_SUGGEST[name] = {"w": w_mm, "h": h_mm, "fix": sug,
                           "current": ",".join(f"{v:g}" for v in fx), "time": time.strftime("%Y-%m-%d %H:%M"),
                           "smaller": h_mm < need_h - ROLL_TOL,
                           "choices": [{"roll": _roll_key(r["w"], r["h"]), "fix": r["fix"], "part": r.get("part", ""),
                                        "learned": bool(r.get("learned"))} for r in hits]}
    if not old or old.get("fix") != MEDIA_SUGGEST[name]["fix"]:
        log.info("%s: Etikett gemessen %g × %g mm, eingestellt %g × %g mm (Rand %g/%g) → Vorschlag %s (%d im Katalog)",
                 name, w_mm, h_mm, fx[0], fx[1], fx[2], fx[3], MEDIA_SUGGEST[name]["fix"], len(hits))
    return MEDIA_SUGGEST[name]

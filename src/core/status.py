# --------------------------------------------------------------------------
# Status-Zwischenspeicher (für Weboberfläche und Shell-Status)
# --------------------------------------------------------------------------

STATUS_CACHE = {"time": 0, "printers": []}


_STATUS_REFRESH = threading.Lock()


_ROLL_PROBLEMS = ("Druckkopf offen", "Papier leer")
_LAST_PROBLEM = {}   # Drucker → letzter Störungstext (für den Rollenwechsel)
ROLL_BUSY = {}       # 2.1.1: Drucker → Event; nicht gesetzt = Rolle wird gerade gemessen, Aufträge warten
ROLL_WAIT = 25       # Sekunden, die ein Auftrag höchstens auf das Messen wartet


def roll_watch(cfg):
    """2.1.1: Zebra mit Rollen-Erkennung eingerichtet? Dann fragt der Hintergrund alle 5 s nach, damit das Öffnen
    der Klappe (Rollenwechsel) sicher bemerkt wird – vorher alle 30 s, ein schneller Wechsel ging unter."""
    if not (cfg.getbool("printers", "roll_catalog") or cfg.getbool("printers", "calibrate_on_roll")):
        return False
    return any((p.get("language") or "zpl") == "zpl" for p in cfg.manual_printers())


def roll_wait(name):
    """2.1.1: Läuft nach einem Rollenwechsel gerade Kalibrieren/Messen? Dann kurz warten – sonst ginge der
    Auftrag noch mit dem alten (z. B. kleinen) Format an den Drucker."""
    ev = ROLL_BUSY.get(name)
    if ev is not None and not ev.is_set():
        log.info("%s: Auftrag wartet, bis die neue Rolle gemessen ist", name)
        ev.wait(ROLL_WAIT)


def roll_change_check(cfg, printers):
    """2.0.9 (Plug & Play): Klappe war offen oder Papier leer und ist wieder zu → Etikettengrösse neu lesen und
    einen dadurch pausierten Zebra automatisch fortsetzen. Ein von Hand pausierter Drucker bleibt pausiert."""
    raw = {p["name"]: p for p in cfg.manual_printers()}
    for e in printers:
        name, text = e.get("name"), e.get("status_text", "") if e.get("status") != "Available" else ""
        if name not in raw or (raw[name].get("language") or "zpl") != "zpl":
            continue
        before, _LAST_PROBLEM[name] = _LAST_PROBLEM.get(name, ""), text
        if e.get("status") == "Unreachable":
            ROLL_LEN.pop(name, None)         # 2.1.2: Drucker war aus – Rolle könnte gewechselt sein
        was_roll = any(x in before for x in _ROLL_PROBLEMS)
        if not was_roll or any(x in text for x in _ROLL_PROBLEMS):
            continue
        ROLL_LEN.pop(name, None)
        _LABEL_GEOM.pop(name, None)          # neue Rolle → Format beim nächsten Druck frisch vom Zebra
        log.info("%s: Rolle gewechselt bzw. Klappe geschlossen", name)
        if text == "Pausiert" and cfg.getbool("printers", "auto_resume"):
            try:
                zebra_action(raw[name], "resume")
                e["status"], e["status_text"] = "Available", "Bereit"
                _LAST_PROBLEM[name] = ""
                log.info("%s: nach dem Rollenwechsel automatisch fortgesetzt", name)
            except (PrintError, OSError) as ex:
                log.warning("%s: automatisches Fortsetzen fehlgeschlagen: %s", name, ex)
        ROLL_BUSY[name] = threading.Event()   # 2.1.1: Aufträge warten, bis gemessen ist
        threading.Thread(target=after_roll, args=(cfg, raw[name]), daemon=True).start()


_HEAD_CLOSE = {}   # Drucker → ezpl.head_close_action (einmal gelesen)


def after_roll(cfg, p):
    """Nach dem Rollenwechsel (Klappe war offen) die Etikettenlänge messen und das Format prüfen.
    2.1.1: immer messen, bevor wieder gedruckt wird – misst der Zebra beim Schliessen der Klappe nicht selbst
    (ezpl.head_close_action = feed/no motion), kalibriert LinPrint (~JC, 1–3 Etiketten Vorschub). Ohne das meldet der
    Zebra die Länge aus dem letzten Auftrag (^LL) – eine grössere Rolle nach einer kleinen fiel so nicht auf.
    Danach Format lesen → Vorschlag mit „Übernehmen“ (2.1.2). Aufträge warten so lange (roll_wait)."""
    name = p["name"]
    now = lambda: next((x for x in cfg.manual_printers() if x["name"] == name), p)   # Format kann inzwischen übernommen sein
    try:
        ROLL_LEN.pop(name, None)
        if cfg.getbool("printers", "calibrate_on_roll"):
            if name not in _HEAD_CLOSE:
                with PRINTER_LOCKS[name]:
                    with Link(p, timeout=3) as link:
                        _HEAD_CLOSE[name] = zebra_getvars(link, ["ezpl.head_close_action"]).get("ezpl.head_close_action", "").lower()
            if _HEAD_CLOSE[name] not in ("calibrate", "length", "short cal", "short_cal"):
                zebra_action(p, "calibrate")
                log.info("%s: nach dem Rollenwechsel kalibriert (Klappe zu misst bei diesem Drucker nicht selbst)", name)
            else:
                log.info("%s: Zebra misst die Rolle beim Schliessen der Klappe selbst (%s)", name, _HEAD_CLOSE[name])
            time.sleep(6)
        _LABEL_GEOM.pop(name, None)
        geom = label_geometry(now(), max_age=0)
        if geom and cfg.getbool("printers", "calibrate_on_roll"):
            time.sleep(2)              # grosse Etiketten: Kalibrieren kann länger dauern → zweite Messung zählt
            _LABEL_GEOM.pop(name, None)
            geom2 = label_geometry(now(), max_age=0)
            geom = geom2 or geom
            ROLL_LEN[name] = geom["length"]   # 2.1.2: gilt bis zum nächsten Rollenwechsel
        if geom:
            log.info("%s: Rolle gemessen – %g mm lang", name, _half(geom["length"] * 25.4 / int(p.get("dpi") or 203)))
    except (PrintError, OSError) as e:
        log.warning("%s: Format nach dem Rollenwechsel nicht lesbar: %s", name, e)
    finally:
        ev = ROLL_BUSY.get(name)
        if ev is not None:
            ev.set()


def _refresh_status(cfg):
    """Druckerstatus neu abfragen – nie zwei Abfragen gleichzeitig (2.0.9: Weboberfläche war ~3 s langsam)."""
    if not _STATUS_REFRESH.acquire(blocking=False):
        return
    try:
        gen = STATUS_CACHE.get("gen", 0)
        printers = all_printers(cfg, check=True, zebra=True)
        try:
            roll_change_check(cfg, printers)
        except Exception as ex:   # Statusanzeige nie wegen des Rollenwechsels verlieren
            log.debug("Rollenwechsel-Prüfung: %s", ex)
        if gen == STATUS_CACHE.get("gen", 0):
            STATUS_CACHE.update(printers=printers, time=time.time())
        else:   # 2.1.5: Drucker während der Abfrage hinzugefügt/entfernt → Ergebnis gilt nicht, bald nochmals abfragen
            STATUS_CACHE["time"] = 1
    finally:
        _STATUS_REFRESH.release()
        try:
            REPRINT.expire()   # 2.1.0: „Nochmals drucken“ nur so lange wie eingestellt
        except Exception:
            pass


def status_problem():
    """Hat ein Drucker gerade eine Störung? Dann fragt der Hintergrund öfter nach (Rollenwechsel schnell erkennen)."""
    return any(p.get("status") not in ("Available", "Idle", "Printing", None) for p in STATUS_CACHE["printers"])


def printers_changed(cfg):
    """2.1.5: Drucker hinzugefügt oder entfernt – die Liste stimmt sofort, der Zustand kommt mit der nächsten Abfrage."""
    old = {p["name"]: p for p in STATUS_CACHE["printers"]}
    new = [{"status": "Available", "status_text": "Wird geprüft …", **{k: v for k, v in old.get(p["name"], {}).items() if k.startswith("status")}, **p}
           for p in all_printers(cfg, check=False)]
    STATUS_CACHE.update(printers=new, gen=STATUS_CACHE.get("gen", 0) + 1, time=1)


def cached_printers(cfg, max_age=40):
    """Status aus dem Zwischenspeicher. Veraltet → im Hintergrund neu abfragen und sofort den letzten Stand liefern;
    nur ohne jeden Stand (Start, nach „Fortsetzen“) wird gewartet."""
    age = time.time() - STATUS_CACHE["time"]
    if age > max_age:
        if STATUS_CACHE["time"] == 0 or not STATUS_CACHE["printers"]:
            _refresh_status(cfg)
            if STATUS_CACHE["time"] == 0:   # lief schon eine Abfrage → auf deren Ergebnis warten
                with _STATUS_REFRESH:
                    pass
        else:
            threading.Thread(target=_refresh_status, args=(cfg,), name="status-refresh", daemon=True).start()
    return STATUS_CACHE["printers"]



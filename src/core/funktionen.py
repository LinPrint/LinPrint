# ==========================================================================
# 2.0.2: Funktionen-Schalter, Meldungen (Glocke), Info, Statusseite, Web-Konsole
# ==========================================================================

# Kurz und verständlich – erscheint nach einem Update einmal im Fenster „Was ist neu“
WHATS_NEW = {
#@plattform? neu.py
    "2.1.6": [
        "Mehrere Benutzer: weitere Konten mit den Rollen Administrator und Benutzer – einschalten unter Funktionen, verwalten unter Sicherheit → Benutzerkonten",
        "Werkseinstellung unter Sicherung: LinPrint zurücksetzen, vorher automatische Sicherung",
        "Übersetzungen Englisch, Französisch und Italienisch geprüft und ergänzt",
    ],
    "2.1.5": [
        "Drucker suchen in eigenem Fenster: Treffer erscheinen sofort, mehrere markieren und auf einmal hinzufügen",
        "Nach dem Ändern des Passworts werden die ersten Zugangsdaten gelöscht",
        "Diagnose (linprint doctor) stürzt ohne avahi-utils nicht mehr ab",
    ],
    "2.1.3": [
        "Handy: letzte Druckaufträge kompakt – eine Zeile pro Auftrag, nach Tagen gruppiert, Einzelheiten beim Antippen",
        "Handy: Statistik „Arbeitsplätze / PCs“ als übersichtliche Karten, nichts wird mehr umgebrochen oder überlagert",
        "Statistik: Testdrucke von der Statusseite stehen klar als „Statusseite“ statt „(status)“",
    ],
    "2.1.2": [
        "Neue Rolle: LinPrint schlägt das passende Format vor und stellt nichts mehr von selbst um – ein Klick auf „Übernehmen“, danach kommt nach dem Testdruck keine Meldung mehr",
        "Rolle 51 × 25 mm (880199-025D) im Katalog",
        "Letzte Druckaufträge beginnen beim Öffnen wieder mit dem neuesten",
    ],
    "2.1.1": [
        "Rollenwechsel sicher erkannt: auch ein schneller Wechsel (Klappe auf – zu) fällt auf; nach dem Schliessen misst LinPrint die Rolle, bevor wieder gedruckt wird – auch von klein auf gross",
        "Update: „Was ist neu“ auch für die installierte Version · kein Update, wenn nur die Nummer neu ist",
        "Vorbereitung Windows-Version (Dienst, Windows-Drucker, USB-Zebra) – am Pi ändert sich dadurch nichts",
    ],
    "2.1.0": [
        "Neue Rolle selbst erkannt: Rollen für ZD410/ZD411 (Standard 57 × 32 mm) werden ohne Klick übernommen, unbekannte gelernt",
        "Etikett mittig auf der Rolle, links höchstens 3 mm Abstand · Bilder auch als JPG und GIF drucken",
        "Datenschutz: Druckinhalte werden nur im Arbeitsspeicher umgewandelt, CUPS bewahrt keine Dokumente mehr auf · Warnung, wenn das Befundportal Fehler oder eine neue Form schickt",
    ],
    "2.0.11": [
        "Neue Rolle erkannt: Vorschlag „Format übernehmen“ mit einem Klick (Glocke, Drucker, vereinfachte Ansicht)",
        "Bis dahin passt LinPrint jeden Auftrag selbst an die eingelegte Rolle an – auch PDF",
        "Nach dem Rollenwechsel misst LinPrint die Etikettenlänge (kalibriert bei Bedarf einmal)",
    ],
    "2.0.10": [
        "Erste stabile Version (entspricht 2.0.9 mit allen Korrekturen aus den Tests)",
        "Rollenwechsel ohne „Fortsetzen“ · kleinere Etiketten automatisch angepasst",
        "Weboberfläche schneller · Statistik mit Vergleich zu gestern · Arbeitsplätze per PC-Liste",
    ],
    "2.0.9": [
        "Festes Etikettenformat pro Drucker (z. B. 55 × 31 mm, Rand 3/3): jedes Etikett kommt gleich heraus, auch wenn im Portal etwas verstellt wurde",
        "Überwachung (RMM): Schalter und Einstellungen in einer Karte",
        "Standarddrucker: Auswahl und „Speichern“ sauber ausgerichtet",
    ],
    "2.0.8": [
        "Zwei-Faktor-Anmeldung (2FA) für das Admin-Konto: Code aus der Authenticator-App, Notfallcodes, „Diesem Gerät vertrauen“, auf Wunsch Pflicht – auch für die Web-Konsole und in der Shell",
        "Wartung: vor dem Systemupdate wird der Speicherplatz geprüft – bei zu wenig Platz wird aufgeräumt oder gar nicht aktualisiert",
        "© Adrian Meier unten im Menü, auf der Anmelde- und der Statusseite",
    ],
    "2.0.7": [
        "Wartung: Systemupdate (nur Sicherheitsupdates oder alle) und Neustart nach Plan, z.B. Sonntag 02:00 – nie während gedruckt wird, vorher Sicherung · „Jetzt durchführen“",
        "Statusseite: Hinweis mit Zeitraum von–bis (Datum und Uhrzeit) · „Betreut von“ mit Fernwartungs-Knopf · Handy-Ansicht aufgeräumt",
        "Drucker mit Problem überall rot, passende Aktion zuerst · Dokumentdrucker (PDF) kann kein Etikettendrucker mehr sein",
        "Praxis: Strasse, PLZ und Ort getrennt · Ärztinnen/Ärzte mit Titel, Vorname und Name, Prüfung von GLN und ZSR",
        "CUPS deinstallieren aus dem Browser repariert · Logo-Upload mit Vorschau und automatischem Verkleinern",
        "Aufgeräumt: Funktionen und Sicherheit neu sortiert, E-Mail & Meldungen in einem Menüpunkt, Notizen, PCs und Bestätigungen auf dem Handy",
    ],
    "2.0.6": [
        "Neue Menüeinträge: Statusseite (mit Vorschau), Support (Ticket mit eigenem Empfänger, Betreut von) und E-Mail (SMTP an einem Ort, Test-E-Mail)",
        "Logs senden: klarer Zustand vorher, Meldung „gesendet“ oder „fehlgeschlagen“ mit Grund und „Stattdessen herunterladen“",
        "Mitschnitt: kompakte, scrollbare Liste mit Filter, Details per Klick und Grund bei Fehlern",
        "Fernwartungs-Link: „https://“ wird ergänzt, TeamViewer/AnyDesk/RustDesk erkannt, „Link testen“",
        "Download-Knöpfe sehen aus wie alle anderen Knöpfe · Konsole: Rahmen des Schriftzugs passt immer",
    ],
    "2.0.5": [
        "Übersicht: Karten Gerät, Netzwerk, Aktivität und Praxis · Erreichbarkeit der letzten 24 Stunden",
        "Etikettengrösse: passt die Vorlage des Portals nicht zum Etikett, wird sie automatisch mittig gesetzt und bei Bedarf verkleinert – Barcodes bleiben scharf",
        "Drucker umbenennen (Name im Portal und auf dem Zebra) · „Fortsetzen“ direkt in der Liste · Adresse des Druckers ändern mit Verbindungstest",
        "Andere Portale: tolerantere Annahme (weitere Feldnamen, PNG, Formular) · PDF geht nie an den Zebra",
        "Exportieren als CSV für Excel: Statistik, Aufträge, PCs, Drucker, Aktivität, Benachrichtigungen, Updates, Sicherheitscheck",
        "Debugging-Bereich (nur im Debugging-Modus): Notizen, Logs, Mitschnitt, Werkzeuge, Senden per E-Mail mit Vorschau, alles als ZIP",
        "CUPS im Browser installieren und deinstallieren · fehlende Helfer: sudo linprint repair · Fortschritt im eigenen Fenster",
        "Handy und Desktop-Ansicht auf dem Handy: Kopfzeile fixiert, Menüs von unten, nichts mehr abgeschnitten · grüne Bestätigung bei jeder Änderung",
    ],
    "2.0.4": [
        "Menü links: roter Punkt mit Zahl = Störung, gelber Punkt = etwas zu tun · Klick auf Glocke, Menü oder Kachel springt direkt zum gestörten Drucker",
        "Meldungen: „Infos löschen“ – Störungen bleiben stehen, bis sie behoben sind · Autostart-Warnung mit Erklärung und Befehl",
        "Konsole: Banner und eine Zeile statt ganzem Status, scrollt bei langen Ausgaben mit, Sperre nach 5 falschen Passwörtern",
        "Debugging-Notizen: einklappbar, vergrösserbar, grosses Bearbeitungsfenster, „Alle löschen“, keine Doppeleinträge",
        "Vereinfachte Ansicht: Vorschub und Konfigurationsetikett im ⋯-Menü, Entfernen nur noch in der erweiterten Ansicht · Testetikett passt sich der Etikettengrösse an",
        "Support verweist überall auf Ihr IT-Büro (Info → „Betreut von“), externer IT-Dienstleister neu unter Praxis · Statusseite ohne Support-Balken",
    ],
    "2.0.3": [
        "Neue Navigation: sechs klare Bereiche mit Symbolen, ohne Scrollbalken · Übersicht mit Kachel pro Drucker (IP, heute, Fehler, Link zur Druckeroberfläche)",
        "Web-Konsole freischwebend (verschieben, Grösse ändern), als eigener Tab oder angedockt · Gross-/Kleinschreibung egal · Einstellungen ohne sudo",
        "Sicherheit und Sicherheitscheck auf einer Seite · Logs mit Reitern Aktivität/Systemlog · Anmeldungen und Abmeldungen im Log",
        "Diagnose als Datei exportieren · Debugging-Modus mit Notizen · Zertifikat auch für macOS und Linux",
        "Behoben: Seite springt beim Scrollen nicht mehr nach oben · Info auf dem Handy · PCs erscheinen auch nach Testdruck · Etiketten und Seiten getrennt gezählt",
        "Überwachung (NinjaOne, Action1, Checkmk, Uptime Kuma) standardmässig aus – bei Bedarf unter Funktionen einschalten",
    ],
    "2.0.2": [
        "Navigation links: ein Klick zeigt genau diese Seite · Glocke mit allen Meldungen · Statusseite als Startseite",
        "Neue Seite „Funktionen“: alle Schalter an einem Ort – jede Änderung mit Bestätigungsfenster",
        "Sicherer: Sicherung und Selbsttest bei jedem Update, automatisches Zurückrollen, gehärteter Modus, Sicherheitscheck",
        "Eigene Zertifizierungsstelle (gilt nur für dieses Gerät) – Zertifikat einmal verteilen, Erneuerung automatisch",
        "Büro-/Dokumentdrucker (HP, Brother) per Schalter, CUPS aus dem Browser installierbar",
        "PCs werden an MAC/Rechnername erkannt – Arbeitsplatz folgt dem PC auch bei neuer IP",
        "Überwachung: NinjaOne, Action1, Checkmk, Uptime Kuma · Support-Ticket per E-Mail",
        "IP-Adresse im Browser oder per Datei auf der SD-Karte ändern – mit automatischer Rückkehr",
        "Grau-Modus, „Vereinfacht | Erweitert“, Info-Seite, Web-Konsole „>_“, Neustart-Funktion",
        "Nachdrucken bei Druckerausfall ist jetzt standardmässig aus",
    ],
}


def update_sizes():
    try:
        prog = os.path.getsize(SCRIPT_PATH)
    except OSError:
        prog = 0
    return {"program_kb": round(prog / 1024)}


def ui_theme(cfg):
    t = (cfg.get("general", "ui_theme", "gray") or "gray").strip().lower()
    return t if t in ("gray", "dark", "light", "auto") else "gray"


# Schlüssel → (Abschnitt, Option, Gruppe, Bezeichnung, Beschreibung, Art)
# Art: bool = "true"/"false", minutes = Minuten > 0 an / 0 aus, web = network.web_mode
FEATURES = [
    ("web_ui", "network", "web_mode", "Oberfläche", "Weboberfläche", "Aus = nur noch per Shell bedienbar (Headless)", "web"),
    ("debug_mode", "features", "debug_mode", "Oberfläche", "Debugging-Modus",
     "Symbol neben „>_“ für Notizen beim Testen, ausführlicheres Systemlog – keine Patientendaten notieren", "bool"),
#@plattform? tray_schalter.py
    # 2.0.7 (Punkt 55): Statusseite-Schalter stehen unter „Statusseite“, die Web-Konsole unter „Sicherheit“
    ("status_page", "general", "status_page", "Statusseite", "Statusseite ohne Login", "Startseite mit Ampel – nur Druckername und Zustand", "bool"),
    ("status_actions", "general", "status_actions", "Statusseite", "Aktionen auf der Statusseite", "Testetikett und „Fortsetzen“ ohne Anmeldung", "bool"),
    ("multi_user", "features", "multi_user", "Sicherheit", "Mehrere Benutzer",
     "Weitere Konten mit Rollen (Administrator, Benutzer) unter Sicherheit → Benutzerkonten. Aus = nur das Hauptkonto kann sich anmelden", "bool"),
    ("web_console", "security", "web_console", "Sicherheit", "Web-Konsole", "„>_“ oben rechts – nur LinPrint-Befehle, Passwort beim Öffnen", "bool"),
    ("reprint", "jobs", "reprint_minutes", "Drucken", "„Nochmals drucken“", "Letzte Aufträge 10 Min. im Arbeitsspeicher", "minutes"),
    ("portal_image", "printers", "portal_image", "Drucken", "Etiketten vom Befundportal als Bild drucken",
     "Aus = mitgeschickte ZPL direkt (schärfer, schneller). Ein = Bild umwandeln, falls die ZPL anders aussieht als die Vorschau", "bool"),
    ("status_check", "printers", "status_check", "Drucken", "Zebra-Status vor jedem Druck prüfen",
     "Papier leer, Deckel offen … im Auftrag vermerken", "bool"),
    ("auto_resume", "printers", "auto_resume", "Drucken", "Rollenwechsel ohne Eingriff",
     "Nach dem Schliessen der Klappe automatisch weiterdrucken – kein „Fortsetzen“ nötig", "bool"),
    ("auto_media", "printers", "auto_media", "Drucken", "Kleinere Etiketten automatisch anpassen",
     "Ist die eingelegte Rolle kleiner als das feste Format: verkleinern und mittig setzen", "bool"),
    ("roll_catalog", "printers", "roll_catalog", "Drucken", "Neue Rolle selbst erkennen",
     "Andere Rolle eingelegt: passende Formate aus dem Katalog vorschlagen, ein Klick übernimmt", "bool"),
    ("label_center", "label", "center", "Drucken", "Etikett mittig setzen",
     "Portal-Etikett auf der eingelegten Rolle zentrieren", "bool"),
    ("calibrate_on_roll", "printers", "calibrate_on_roll", "Drucken", "Etikettenlänge nach dem Rollenwechsel messen",
     "Misst der Zebra beim Schliessen der Klappe nicht selbst, kalibriert LinPrint einmal (1–3 Etiketten Vorschub)", "bool"),
    ("hold", "queue", "hold_on_problem", "Drucken", "Aufträge bei Papier leer / Deckel offen zurückhalten",
     "In LinPrint (umleitbar) statt im Drucker warten lassen", "bool"),
    ("retry", "queue", "enabled", "Drucken", "Nachdrucken, wenn der Drucker wieder erreichbar ist",
     "Aus = Auftrag schlägt sofort fehl (empfohlen). Ein = wartet höchstens 5 Min.", "bool"),
    ("cups", "cups", "enabled", "Drucken", "Büro-/Dokumentdrucker (CUPS)",
     "HP, Brother und andere A4-Drucker. Aus = schlanker, nur Etikettendrucker", "cups"),
    ("discovery_background", "features", "discovery_background", "Drucken", "Druckersuche im Hintergrund",
     "Nur eigenes Netz, schonend, pausiert beim Drucken", "bool"),
    ("pc_capture", "features", "pc_capture", "Daten & Updates", "PC-Erfassung", "MAC und Rechnername für PC-Liste und Statistik", "bool"),
    ("update_check", "update", "check", "Daten & Updates", "Automatisch nach Updates suchen", "Einzige Verbindung zu GitHub", "bool"),
    ("rmm_ninjaone", "rmm", "ninjaone", "Überwachung", "NinjaOne", "Status als benutzerdefiniertes Feld (linprintStatus)", "bool"),
    ("rmm_action1", "rmm", "action1", "Überwachung", "Action1", "Statusdatei für Action1-Skripte (rmm/status.json)", "bool"),
    ("rmm_checkmk", "rmm", "checkmk", "Überwachung", "Checkmk", "Local Check „LinPrint“ mit Messwerten", "bool"),
    ("kuma", "rmm", "kuma", "Überwachung", "Uptime Kuma", "/health von aussen erreichbar, optional Push-URL", "bool"),
]
FEATURE_KEYS = {f[0]: f for f in FEATURES}


def feature_on(cfg, key):
    _, sec, opt, _, _, _, kind = FEATURE_KEYS[key]
    if kind == "cups":
        return cups_on(cfg)
    if kind == "web":
        return web_mode(cfg) == "on"
    if kind == "minutes":
        try:
            return int(cfg.get(sec, opt, "0") or 0) > 0
        except ValueError:
            return False
    return cfg.getbool(sec, opt)


def features_state(cfg):
    return [{"key": k, "group": g, "label": lab, "desc": d, "on": feature_on(cfg, k), "kind": kind}
            for k, _, _, g, lab, d, kind in FEATURES]


def apply_features(cfg, changes, user="-"):
    """Gesammelte Schalter-Änderungen übernehmen. Weboberfläche aus → Neustart (Headless)."""
    applied, restart = [], False
    for key, val in changes.items():
        if key not in FEATURE_KEYS:
            raise ValueError(f"Unbekannte Funktion: {key}")
        _, sec, opt, _, label, _, kind = FEATURE_KEYS[key]
        on = bool(val.get("on") if isinstance(val, dict) else val)
        if feature_on(cfg, key) == on:
            continue
        if kind == "web":
            keep = isinstance(val, dict) and val.get("keep_status")
            cfg.set("network", "web_mode", "on" if on else ("status" if keep else "off"))
            restart = True
        elif kind == "minutes":
            cfg.set(sec, opt, "10" if on else "0")
        elif kind == "cups" and on and not cups_available():
            raise ValueError("CUPS ist nicht installiert – unter Funktionen den Schalter „Büro-/Dokumentdrucker (CUPS)“ einschalten, "
                             "dann wird es installiert (Shell: sudo linprint cups on)")
        elif kind == "cups" and not on:   # 2.0.4: wie „linprint cups off“ – Standard-Dokumentdrucker leeren, wenn er ein CUPS-Drucker war
            cfg.set(sec, opt, "false")
            doc = cfg.get("printers", "document")
            if doc and doc not in {p["name"] for p in cfg.manual_printers()}:
                cfg.set("printers", "document", "")
        else:
            cfg.set(sec, opt, "true" if on else "false")
        if key == "debug_mode":   # 2.0.5: Erlaubnisse aus dem Einschalt-Fenster; beim Beenden alles zurück
            opts = val if isinstance(val, dict) else {}
            cfg.set("debug", "send_dev", "true" if on and opts.get("send_dev") else "false")
            cfg.set("debug", "browser_log", "true" if on and opts.get("browser_log") else "false")
        applied.append({"key": key, "label": label, "on": on})
    if applied:
        cfg.save()
    if restart:
        restart_self_later(2.5)
    return applied


def dev_email(cfg):
    """Entwickler-Adresse für Debugging (debug.dev_email, vom Betreiber gesetzt) – nur mit ausdrücklicher Erlaubnis verwendet."""
    return (cfg.get("debug", "dev_email", "") or os.environ.get("LINPRINT_DEV_EMAIL", "")).strip()


def debug_recipient(cfg):
    """Empfänger für Debugging-Infos: Entwickler (nur mit Erlaubnis), sonst eigenes Feld, sonst Support aus „Betreut von“."""
    if cfg.getbool("debug", "send_dev") and dev_email(cfg):
        return dev_email(cfg)
    return (cfg.get("debug", "report_email", "") or cfg.get("status", "support_email", "") or "").strip()


def debug_report(cfg, parts=("diag", "log", "notes"), anon=False):
    """Text zum Senden: Diagnose, Systemlog und/oder Notizen. Keine Druckinhalte, keine Passwörter.
    anon: IP-Adressen und Rechnernamen unkenntlich (gleiche Adresse → gleiches Kürzel)."""
    full = diagnose_report(cfg)
    sec, cur = {"diag": []}, "diag"
    for ln in full.splitlines():
        if ln.startswith("== Debug-Notizen"):
            cur = "notes"
        elif ln.startswith("== Systemlog"):
            cur = "log"
        elif ln.startswith("== ") and cur != "diag":
            cur = "diag"
        sec.setdefault(cur, []).append(ln)
    text = "\n".join(ln for p in ("diag", "notes", "log") if p in parts for ln in sec.get(p, [])) + "\n"
    return anon_text(cfg, text) if anon else text


def anon_text(cfg, text):
    """IP-Adressen und Rechnernamen unkenntlich (gleiche Adresse → gleiches Kürzel)."""
    ips = {}
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
                  lambda m: m.group(0) if m.group(0).startswith(("127.", "0.")) else ips.setdefault(m.group(0), f"IP{len(ips) + 1}"), text)
    pcs = load_pcs(cfg)
    names = {socket.gethostname()} | ({str(p.get("host") or "") for p in pcs.values() if isinstance(p, dict)} if isinstance(pcs, dict) else set())
    for i, n in enumerate(sorted(x for x in names if len(x) > 2), 1):
        text = text.replace(n, f"Rechner{i}")
    return text



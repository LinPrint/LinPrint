# --------------------------------------------------------------------------
# 2.0.5: Exporte als CSV (Excel, Schweiz: Semikolon, UTF-8 mit BOM) – nie Druckinhalte, Auftragsnamen, Passwörter
# --------------------------------------------------------------------------
EXPORTS = {"stats": "Statistik", "jobs": "Aufträge", "pcs": "Arbeitsplätze/PCs", "printers": "Drucker",
           "audit": "Aktivitätsprotokoll", "alerts": "Benachrichtigungen", "updates": "Update-Verlauf", "security": "Sicherheitscheck"}


def _csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    for r in rows:
        w.writerow(["" if v is None else str(v) for v in r])
    return "﻿" + buf.getvalue()


def _in_range(day, frm, to):
    return (not frm or day >= frm) and (not to or day <= to)


def export_rows(cfg, what, frm="", to=""):
    """Zeilen für einen Export (erste Zeile = Spaltennamen)."""
    if what == "stats":
        d, rows = STATS.data, [["Datum", "Drucker", "Einheit", "Anzahl", "Aufträge"]]
        for day in sorted(d.get("days", {})):
            if _in_range(day, frm, to):
                for pr, e in sorted(d["days"][day].items()):
                    unit = d.get("units", {}).get(pr, "labels")
                    rows.append([day, pr, "Seiten" if unit == "pages" else "Etiketten", e.get("labels", 0), e.get("jobs", 0)])
        rows.append([])
        rows.append(["Datum", "Arbeitsplatz/PC", "Drucker", "Aufträge", "Anzahl"])
        names = {p.get("ip"): p.get("display") for p in pcs_list(cfg)}
        for day in sorted(d.get("cdays", {})):
            if _in_range(day, frm, to):
                for ip, per in sorted(d["cdays"][day].items()):
                    for pr, v in sorted(per.items()):
                        rows.append([day, names.get(ip) or ip, pr, v[0] if isinstance(v, list) else "", v[1] if isinstance(v, list) else v])
        if ODOMETER:   # 2.0.9: Meter und Etiketten laut Zebra (Zähler im Drucker, unabhängig von LinPrint)
            rows.append([])
            rows.append(["Zebra", "Gedruckt gesamt (m)", "Etiketten gesamt (Drucker)", "Druckkopf seit Einbau (m)", "Stand"])
            m = lambda cm: f"{cm / 100:.1f}" if cm is not None else ""
            for name, o in sorted(ODOMETER.items()):
                rows.append([name, m(o.get("total_cm")), o.get("labels"), m(o.get("head_new_cm")), o.get("time", "")])
        return rows
    if what == "jobs":
        rows = [["Zeit", "Drucker", "Art", "Format", "Anzahl", "Arbeitsplatz/PC", "Status", "Meldung"]]
        with JOBS_LOCK:
            jobs = list(JOBS)
        for j in reversed(jobs):
            if _in_range(j["time"][:10], frm, to):
                rows.append([j["time"].replace("T", " "), j["printer"], "Dokument" if j.get("type") == "pdf" else "Etikett",
                             j.get("type", "").upper(), j.get("copies", 1), j.get("station") or j.get("client", ""),
                             j.get("status", ""), j.get("message", "")])
        return rows
    if what == "pcs":
        rows = [["Name", "IP-Adresse", "MAC-Adresse", "Rechnername", "Arbeitsplatz", "Drucke", "Zuerst gesehen", "Zuletzt gesehen", "Zertifikat"]]
        for p in pcs_list(cfg):
            rows.append([p.get("display"), p.get("ip"), p.get("mac"), p.get("host"), p.get("station_effective"), p.get("prints", 0),
                         str(p.get("first", "")).replace("T", " "), str(p.get("last", "")).replace("T", " "), p.get("cert", "")])
        return rows
    if what == "printers":
        rows = [["Name", "Art", "Verbindung", "Adresse", "Modell", "Auflösung (dpi)", "Etikettenbreite (mm)", "Standard"]]
        lab, doc = cfg.get("printers", "label"), cfg.get("printers", "document")
        for p in cfg.manual_printers():
            rows.append([p["name"], "Etikett" if p.get("language", "zpl") == "zpl" else "unverändert", p.get("conn"),
                         p.get("device") if p.get("conn") == "usb" else f"{p.get('ip')}:{p.get('port', '9100')}", p.get("model", ""),
                         p.get("dpi"), p.get("label_w_mm", ""), "Etikett" if p["name"] == lab else ""])
        for p in cups_printers():
            rows.append([p.get("name"), "Dokument (CUPS)", "CUPS", p.get("uri", ""), p.get("model", ""), "", "", "Dokument" if p.get("name") == doc else ""])
        return rows
    if what == "audit":
        rows = [["Zeit", "Benutzer", "Kategorie", "Aktion", "Status", "IP", "Details"]]
        for e in read_audit(cfg, limit=5000):
            t = str(e.get("created_at") or "")
            det = e.get("details") if isinstance(e.get("details"), dict) else {}
            if _in_range(t[:10], frm, to):
                rows.append([t.replace("T", " ")[:19], e.get("username"), e.get("category"), e.get("action"), e.get("status"),
                             det.get("ip", ""), ", ".join(f"{k}: {v}" for k, v in det.items() if k != "ip")])
        return rows
    if what == "alerts":
        rows = [["Zeit", "Titel", "Meldung"]]
        for a in list(ALERTS.last):
            if _in_range(str(a.get("time", ""))[:10], frm, to):
                rows.append([str(a.get("time", "")).replace("T", " "), a.get("title", ""), a.get("text", "")])
        return rows
    if what == "updates":
        rows = [["Zeit", "Von", "Nach", "Weg", "Ergebnis", "Benutzer", "Hinweis"]]
        for h in update_history(cfg):
            if _in_range(str(h.get("t", ""))[:10], frm, to):
                rows.append([str(h.get("t", "")).replace("T", " "), h.get("from"), h.get("to"), h.get("via"), h.get("result"),
                             h.get("user"), h.get("note")])
        return rows
    if what == "security":
        rows = [["Prüfung", "Ergebnis", "Details", "Beheben"]]
        for c in security_checks(cfg):
            rows.append([c.get("title"), {"ok": "OK", "warn": "Hinweis", "bad": "Problem"}.get(c.get("level"), c.get("level")),
                         c.get("detail", ""), c.get("fix", "")])
        return rows
    raise PrintError("Unbekannter Export – möglich: " + ", ".join(EXPORTS))


def export_csv(cfg, what, frm="", to=""):
    for v in (frm, to):
        if v and not re.match(r"^\d{4}-\d\d-\d\d$", v):
            raise PrintError("Datum als JJJJ-MM-TT angeben")
    stamp = datetime.date.today().isoformat()
    return f"linprint-{what}-{stamp}.csv", _csv(export_rows(cfg, what, frm, to))


def debug_zip(cfg, anon=False):
    """Alles aus dem Debugging-Bereich in einer ZIP-Datei (Diagnose, Systemlog, Aktivität, Notizen, Mitschnitt, Browser-Fehler)."""
    import zipfile
    report = debug_report(cfg, ["diag", "log", "notes"], anon)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("diagnose-und-log.txt", report)
        lines = log_lines(cfg)
        cap = [ln for ln in lines if "MITSCHNITT" in ln or "Unbekannter Aufruf" in ln]
        brw = [ln for ln in lines if "[Browser]" in ln]
        txt = lambda ls: (anon_text(cfg, "\n".join(ls)) if anon else "\n".join(ls)) + "\n"
        z.writestr("mitschnitt.txt", txt(cap) if cap else "Kein Mitschnitt im Systemlog.\n")
        z.writestr("browser-fehler.txt", txt(brw) if brw else "Keine Browser-Fehler mitgeschrieben.\n")
        for what in ("audit", "jobs", "pcs", "printers", "updates"):
            data = export_csv(cfg, what)[1]
            z.writestr(f"{what}.csv", anon_text(cfg, data) if anon else data)
    return f"linprint-debugging-{datetime.date.today().isoformat()}.zip", buf.getvalue()


def relay_send(cfg, subject, body):
    """2.0.9 (Punkt 111): Debug-Infos per HTTPS an den Empfangsdienst (z. B. Google Apps Script) – ohne SMTP."""
    url, tok = cfg.get("debug", "relay_url", ""), cfg.get("debug", "relay_token", "")
    if not url.startswith("https://") or not tok:
        raise PrintError("Empfangsdienst nicht eingerichtet (debug.relay_url / debug.relay_token)")
    data = json.dumps({"token": tok, "subject": subject, "body": body}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=ssl.create_default_context()) as r:
            res = r.read(2000).decode("utf-8", "replace")
    except Exception as e:
        raise PrintError(f"Empfangsdienst nicht erreichbar: {e}")
    if '"ok":true' not in res.replace(" ", ""):
        raise PrintError("Empfangsdienst hat abgelehnt (Token?)")


def relay_save(cfg, url, token):
    """2.0.9 (Punkt 112): Empfangsdienst einstellen. Leere URL = ausschalten; leerer Token = bisherigen behalten."""
    url, token = (url or "").strip(), (token or "").strip()
    if not url:
        cfg.set("debug", "relay_url", "")
        cfg.set("debug", "relay_token", "")
    else:
        if not re.match(r"^https://[^\s/]+/\S*$", url) or len(url) > 500:
            raise ValueError("Empfangsdienst: bitte eine https://-Adresse eintragen")
        if not token and not cfg.get("debug", "relay_token", ""):
            raise ValueError("Empfangsdienst: Token fehlt")
        cfg.set("debug", "relay_url", url)
        if token:
            cfg.set("debug", "relay_token", token[:200])
    cfg.save()


def relay_test(cfg, user="-"):
    relay_send(cfg, f"LinPrint {VERSION} – Test Empfangsdienst",
               f"Testnachricht von LinPrint auf {socket.gethostname()} ({user}). Der Empfangsdienst funktioniert.")
    log_audit(cfg, user, "ADMIN", "SETTINGS_CHANGED", {"what": "relay-test"})
    return {"ok": True}


def debug_send(cfg, parts, anon=False, user="-"):
    if not cfg.getbool("features", "debug_mode"):
        raise PrintError("Senden ist nur im Debugging-Modus möglich")
    if cfg.get("debug", "relay_url", "") and cfg.get("debug", "relay_token", ""):   # 2.0.9: ohne SMTP
        parts = [p for p in parts if p in ("diag", "log", "notes")] or ["diag", "log", "notes"]
        body = debug_report(cfg, parts, anon)
        relay_send(cfg, f"LinPrint {VERSION} – Debugging-Infos von {'Rechner' if anon else socket.gethostname()}",
                   "Gesendet aus dem Debugging-Bereich von LinPrint (ohne Druckinhalte und Passwörter).\n\n" + body)
        log.info("Debugging-Infos an den Empfangsdienst gesendet (%s)", ", ".join(parts))
        log_audit(cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "debug-relay", "parts": parts, "anon": bool(anon)})
        return {"to": "Empfangsdienst", "bytes": len(body)}
    to = debug_recipient(cfg)
    if not to:
        raise PrintError("Kein Empfänger: unter Debugging → Senden eine Adresse eintragen oder unter Praxis → Statusseite die Support-E-Mail")
    parts = [p for p in parts if p in ("diag", "log", "notes")] or ["diag", "log", "notes"]
    body = debug_report(cfg, parts, anon)
    try:
        send_mail(cfg, to, f"LinPrint {VERSION} – Debugging-Infos von {'Rechner' if anon else socket.gethostname()}",
                  "Gesendet aus dem Debugging-Bereich von LinPrint (ohne Druckinhalte und Passwörter).\n\n" + body)
    except PrintError as e:
        log.warning("Debugging-Infos an %s nicht gesendet: %s", to, e)
        log_audit(cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "debug-mail", "to": to, "error": str(e)}, status="FAILURE")
        raise
    log.info("Debugging-Infos gesendet an %s (%s%s)", to, ", ".join(parts), ", anonymisiert" if anon else "")
    log_audit(cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "debug-mail", "to": to, "parts": parts, "anon": bool(anon)})
    return {"to": to, "bytes": len(body)}


BROWSER_LOG = {"t": 0.0, "n": 0}


def browser_log(cfg, events, ip=""):
    """Browser-Fehler der Weboberfläche ins Systemlog (nur Debugging + Schalter). Keine Feldinhalte, begrenzt."""
    if not (cfg.getbool("features", "debug_mode") and cfg.getbool("debug", "browser_log")):
        return 0
    now = time.time()
    if now - BROWSER_LOG["t"] > 60:
        BROWSER_LOG.update(t=now, n=0)
    n = 0
    for e in (events or [])[:20]:
        if BROWSER_LOG["n"] >= 60 or not isinstance(e, dict):
            break
        BROWSER_LOG["n"] += 1
        n += 1
        try:
            cnt = max(1, min(999, int(e.get("n") or 1)))
        except (TypeError, ValueError):
            cnt = 1
        log.warning("[Browser] %s%s · %s · %s · %s · %s",
                    _clean_text(e.get("kind"), 20), f" ({cnt}×)" if cnt > 1 else "", _clean_text(e.get("msg"), 300),
                    _clean_text(e.get("where"), 120), _clean_text(e.get("ctx"), 160), ip)
    return n


def _clean_text(v, n=200):
    return re.sub(r"[\x00-\x1f\x7f]", "", str(v or "")).strip()[:n]


def save_status_cfg(cfg, data):
    for k in DEFAULTS["status"]:
        if k not in data:
            continue
        v = data[k]
        if k in ("show_author", "notice_enabled"):
            cfg.set("status", k, "true" if v else "false")
            continue
        v = _clean_text(v, 300 if k == "notice_text" else 120)
        if k == "remote_url" and v:
            v = remote_url_norm(v)
        if k in ("notice_from", "notice_until") and v:
            v = notice_time_norm(v)
        cfg.set("status", k, v)
    f, u = notice_bounds(cfg)
    if f and u and u <= f:
        raise ValueError("„Anzeigen bis“ muss nach „Anzeigen ab“ liegen")
    cfg.save()


def notice_time_norm(v):
    """2.0.7: „2026-12-16“, „2026-12-16 08:00“ oder „2026-12-16T08:00“ → einheitlich „JJJJ-MM-TT[ HH:MM]“."""
    v = str(v).strip().replace("T", " ")
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?: (\d{1,2}):(\d{2}))?(?::\d{2})?", v)
    if not m:
        raise ValueError("Datum bitte als JJJJ-MM-TT oder JJJJ-MM-TT HH:MM")
    try:
        datetime.date.fromisoformat(m.group(1))
        if m.group(2) is not None and not (0 <= int(m.group(2)) <= 23 and 0 <= int(m.group(3)) <= 59):
            raise ValueError
    except ValueError:
        raise ValueError("Ungültiges Datum oder ungültige Uhrzeit")
    return m.group(1) + (f" {int(m.group(2)):02d}:{m.group(3)}" if m.group(2) is not None else "")


def notice_bounds(cfg):
    """(ab, bis) als datetime oder None. „bis“ ohne Uhrzeit = Tagesende, „ab“ ohne Uhrzeit = Tagesbeginn."""
    def p(v, end):
        v = (v or "").strip()
        if not v:
            return None
        try:
            if len(v) == 10:
                d = datetime.date.fromisoformat(v)
                return datetime.datetime.combine(d, datetime.time(23, 59, 59) if end else datetime.time(0, 0))
            return datetime.datetime.strptime(v, "%Y-%m-%d %H:%M") + (datetime.timedelta(seconds=59) if end else datetime.timedelta())
        except ValueError:
            return None
    return p(cfg.get("status", "notice_from", ""), False), p(cfg.get("status", "notice_until", ""), True)


def notice_phase(cfg, now=None):
    """„off“ | „empty“ | „planned“ | „active“ | „expired“."""
    if not cfg.getbool("status", "notice_enabled"):
        return "off"
    if not cfg.get("status", "notice_text", "").strip():
        return "empty"
    now = now or datetime.datetime.now()
    f, u = notice_bounds(cfg)
    if f and now < f:
        return "planned"
    if u and now > u:
        return "expired"
    return "active"


def notice_active_text(cfg):
    return cfg.get("status", "notice_text", "") if notice_phase(cfg) == "active" else ""


REMOTE_SCHEMES = ("https://", "teamviewer", "tvqs", "anydesk:", "rustdesk:")


def remote_url_norm(v):
    """Fernwartungs-Link: „get.teamviewer.com/…“ → https://…; erlaubt sind https und die App-Links von
    TeamViewer, AnyDesk und RustDesk. http://, javascript: usw. werden abgelehnt."""
    v = v.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*:", v, re.I):
        v = "https://" + v.lstrip("/")
    if not v.lower().startswith(REMOTE_SCHEMES) or re.search(r"[\s<>\"']", v):
        raise ValueError("Fernwartungs-Link: nur https:// oder ein TeamViewer-, AnyDesk- bzw. RustDesk-Link")
    return v


def support_html(cfg, t=lambda x: x):
    g = lambda k: cfg.get("status", k, "") or ""
    name, phone, mail, hours, url = g("support_name"), g("support_phone"), g("support_email"), g("support_hours"), g("remote_url")
    if not (name or phone or mail or url):
        return ""
    e = html.escape
    tel = re.sub(r"[^\d+]", "", phone)
    sub = " · ".join(x for x in [e(hours), f'<a href="mailto:{e(mail)}">{e(mail)}</a>' if mail else ""] if x)
    btn = (f'<a class="sup-btn" href="{e(url)}" target="_blank" rel="noopener">{e(g("remote_label") or t("Fernwartung starten"))}</a>'
           if url.lower().startswith(REMOTE_SCHEMES) else "")
    return (f'<div class="sup"><div class="sup-tx"><div class="sup-h">{e(t("Betreut von"))}</div><b>{e(name or t("IT-Support"))}</b><div>{sub}</div></div>'
            + (f'<a class="sup-tel" href="tel:{e(tel)}">{e(phone)}</a>' if phone else "") + btn + "</div>")


COPYRIGHT_YEAR = "2026"
ABOUT_TEXT = ("LinPrint ist ein eigenständiger Druckdienst für Arztpraxen von Adrian Meier. Er bringt Etiketten und "
              "Dokumente aus Praxissoftware, Labor und Befundportal zuverlässig auf Zebra- und Bürodrucker – schlank "
              "auf einem Raspberry Pi, ohne Windows-Druckserver.")
NOTICE_TEMPLATES = [
    ("Wartung", "Wartungsarbeiten am TT.MM. von 12:00 bis 13:00 Uhr – Drucken ist in dieser Zeit nicht möglich."),
    ("Update", "Heute ab 18:00 Uhr wird LinPrint aktualisiert. Der Druckdienst ist dabei etwa 1 Minute nicht erreichbar."),
    ("Druckerstörung", "Der Etikettendrucker am Empfang ist gestört. Bitte vorübergehend den Drucker im Labor verwenden."),
    ("Netzwerkstörung", "Störung im Praxisnetz – der IT-Support ist informiert. Aufträge bitte später nochmals drucken."),
    ("Neuer Drucker", "Neuer Etikettendrucker im Labor in Betrieb. Bei Problemen bitte den IT-Support anrufen."),
    ("Support abwesend", "Der IT-Support ist vom TT.MM. bis TT.MM. abwesend. In dringenden Fällen: Telefon 0XX XXX XX XX."),
    ("Etiketten nachbestellen", "Etikettenrollen gehen zur Neige – bitte rechtzeitig nachbestellen (Lager: Schrank Labor)."),
]


def notice_html(cfg, edit=False, t=lambda x: x):
    txt = cfg.get("status", "notice_text", "")
    # 2.0.7: target=_top – in der Vorschau (iframe) sonst „Zugriff verweigert“ (Punkt 58)
    a = lambda s: f'<a class="nedit" href="/#spg-card" target="_top">{s}</a>'
    link = " " + a("✎ " + html.escape(t("Bearbeiten"))) if edit else ""
    ph = notice_phase(cfg)
    if ph == "off":
        return f'<div class="notice empty">{a("✎ " + html.escape(t("Hinweis ist ausgeschaltet – einschalten")))}</div>' if edit else ""
    if ph in ("empty", "expired", "planned"):
        if not edit:
            return ""
        lab = {"empty": "+ " + t("Hinweis hinzufügen"), "expired": "✎ " + t("Hinweis ist abgelaufen – bearbeiten"),
               "planned": "✎ " + t("Hinweis ist geplant – erscheint ab {0}").replace("{0}", cfg.get("status", "notice_from", ""))}[ph]
        return f'<div class="notice empty">{a(html.escape(lab))}</div>'
    return f'<div class="notice"><b>{html.escape(t("Hinweis"))}:</b> {html.escape(txt)}{link}</div>'


class Notices:
    """Meldungen für die Glocke: aktuelle Probleme (verschwinden von selbst) und Infos (bis gelesen, max. 7 Tage)."""
    def __init__(self):
        self.lock = threading.Lock()
        self.infos = []          # {id, level, title, text, link, time}
        self.dismissed = {}      # id → Zeitpunkt
        self.n = 0

    def add(self, title, text="", link="", level="info"):
        with self.lock:
            self.n += 1
            self.infos.append({"id": f"i{int(time.time())}-{self.n}", "level": level, "title": title, "text": text,
                               "link": link, "time": datetime.datetime.now().isoformat(timespec="seconds")})
            self.infos = self.infos[-30:]

    def dismiss(self, nid, everything=False, current=()):
        with self.lock:
            now = time.time()
            if everything:   # 2.0.4: „Infos löschen“ – aktive Probleme bleiben, bis sie behoben sind
                self.infos = []
                self.dismissed["*"] = now
            elif nid.startswith(("printer:", "queue")):
                return       # Störungen lassen sich nicht wegklicken – sie verschwinden, sobald behoben
            elif nid.startswith("i"):
                self.infos = [i for i in self.infos if i["id"] != nid]
            else:
                self.dismissed[nid] = now

    def current(self, cfg, printers=None):
        out = []
        printers = printers if printers is not None else printers_overview(cfg)
        for p in printers:
            if p.get("light") in ("bad", "warn"):
                out.append({"id": "printer:" + p["name"], "level": "bad" if p["light"] == "bad" else "warn",
                            "title": f"Drucker „{p['name']}“: {p.get('status_text') or p.get('status') or 'Störung'}",
                            "text": p.get("hint", ""), "link": "raw-card" if p.get("type") in ("network", "usb") else "sys-card",
                            "printer": p["name"], "sticky": True})
        q = QUEUE.snapshot()
        if q:
            out.append({"id": "queue", "level": "warn", "title": f"{len(q)} Auftrag/Aufträge warten",
                        "text": "Drucker nicht erreichbar – Warteschlange prüfen", "link": "q-card", "sticky": True})
        for name, m in list(MEDIA_SUGGEST.items()):   # 2.0.11: neue Rolle erkannt
            out.append({"id": "media:" + name, "level": "warn", "title": f"Neue Rolle bei {name}: ca. {m['w']:g} × {m['h']:g} mm",
                        "text": "LinPrint passt die Etiketten bis dahin selbst an. Format übernehmen?",
                        "media": {"printer": name, **m}, "sticky": True})
        for name in label_unset(cfg):
            out.append({"id": "labfmt:" + name, "level": "warn", "title": f"Etikettenformat für {name} festlegen",
                        "text": "Werte wie im Portal unter „Etiketten Voreinstellungen“", "link": "labfmt:" + name, "sticky": True})
        if not cfg.getbool("general", "api_hint_done") and not STATS.all_time_total():
            # 2.0.9: Ersteinrichtung – Adresse der Druck-API zum Kopieren (nur bis zum ersten Druck bzw. „Erledigt“)
            out.append({"id": "setup:api", "level": "warn", "title": "Druck-API im Befundportal eintragen",
                        "text": "Adresse kopieren und im Portal als Druckdienst eintragen – danach einen Testdruck aus dem Portal.",
                        "copy_api": True, "sticky": True})
        if UPDATE.get("available"):
            out.append({"id": "update:" + str(UPDATE.get("latest")), "level": "warn",
                        "title": f"Update verfügbar: {VERSION} → {UPDATE.get('latest')}", "text": "", "link": "upd-card"})
        now = time.time()
        with self.lock:
            active = {n["id"] for n in out}
            # behobene Probleme vergessen, damit sie beim nächsten Auftreten wieder erscheinen
            for k in [k for k in self.dismissed if k != "*" and not k.startswith("i") and k not in active]:
                del self.dismissed[k]
            shown = [n for n in out if not (n["id"] in self.dismissed and now - self.dismissed[n["id"]] < 86400)]
            cutoff = (datetime.datetime.now() - datetime.timedelta(days=7)).isoformat()
            self.infos = [i for i in self.infos if i["time"] >= cutoff]
            return shown + list(reversed(self.infos))


NOTICES = Notices()


def _read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip("\x00\n ")
    except OSError:
        return default


def default_iface():
    for line in _read("/proc/net/route").splitlines()[1:]:
        parts = line.split()
        if len(parts) > 2 and parts[1] == "00000000":
            return parts[0]
    return ""


def device_info(cfg):
    """Angaben für den Reiter „Info“ und `linprint info` – ohne Geheimnisse."""
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?', _read("/etc/os-release"), re.M))
    mem = dict(re.findall(r"^(\w+):\s+(\d+)", _read("/proc/meminfo"), re.M))
    try:
        du = shutil.disk_usage(cfg.root)
        disk = {"total_gb": round(du.total / 1e9, 1), "free_gb": round(du.free / 1e9, 1)}
    except OSError:
        disk = {}
    try:
        up = int(float(_read("/proc/uptime", "0").split()[0]))
    except (ValueError, IndexError):
        up = 0
    iface = default_iface()
    ci = cert_info(cfg.cert_file) or {}
    fp = ""
    try:
        with open(cfg.cert_file, encoding="ascii") as f:
            fp = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest().upper()
            fp = ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))
    except (OSError, ValueError):
        pass
    hardened = is_hardened(cfg)
    return {"version": VERSION, "channel": update_channel(cfg),
            "update": {"available": bool(UPDATE.get("available")), "latest": UPDATE.get("latest")},
            "model": _read("/proc/device-tree/model") or platform.machine(), "osinfo": os_info(),
            "os": osr.get("PRETTY_NAME", platform.platform()), "kernel": platform.release(),
            "python": platform.python_version(), "storage": storage_text(cfg)[0],
            "mem_mb": round(int(mem.get("MemTotal", 0)) / 1024), "mem_free_mb": round(int(mem.get("MemAvailable", 0)) / 1024),
            "disk": disk, "hostname": socket.gethostname(), "ips": local_ips(), "iface": iface,
            "mac": _read(f"/sys/class/net/{iface}/address") if iface else "", "uptime": up,
            "cert": {"expires": ci["expires"].date().isoformat() if ci.get("expires") else "", "days_left": ci.get("days_left"),
                     "fingerprint": fp},
            "hardened": hardened, "web_mode": web_mode(cfg), "author": AUTHOR,
            "repo": cfg.get("update", "repo"), "support": {k: cfg.get("status", k) for k in DEFAULTS["status"]},
            "about": ABOUT_TEXT, "copyright": f"{copyright_line()} · Alle Rechte vorbehalten"}


def info_text(cfg):
    d = device_info(cfg)
    up = d["uptime"]
    lines = [f"LinPrint {d['version']} (Kanal {d['channel']})" + (f" · Update {d['update']['latest']} verfügbar" if d["update"]["available"] else " · aktuell"),
             f"Gerät:        {d['model']}",
             f"System:       {d['os']} ({d['osinfo']['name']}) · Kernel {d['kernel']} · Python {d['python']}",
             f"Wartung:      {maint_summary(cfg)}" + (" · Systemupdate nicht unterstützt" if not d['osinfo']['apt'] else ""),
             f"Speicher:     {d['storage']} · RAM {d['mem_mb']} MB ({d['mem_free_mb']} MB frei)"
             + (f" · Disk {d['disk'].get('free_gb')} von {d['disk'].get('total_gb')} GB frei" if d["disk"] else ""),
             f"Netzwerk:     {d['hostname']} · {', '.join(d['ips']) or '–'} · MAC {d['mac'] or '–'}",
             f"Laufzeit:     {up // 86400} Tage {up % 86400 // 3600} Std.",
             f"Zertifikat:   gültig bis {d['cert']['expires'] or '–'} · SHA-256 {d['cert']['fingerprint'] or '–'}",
             f"Gehärtet:     {'ja' if d['hardened'] else 'nein'} · Weboberfläche: {WEB_MODE_TEXT.get(d['web_mode'], d['web_mode'])}",
             ABOUT_TEXT, f"{copyright_line()} · Alle Rechte vorbehalten · https://github.com/{d['repo']}"]
    sup = d["support"]
    if sup.get("support_name") or sup.get("support_phone"):
        lines.append(f"Support:      {sup.get('support_name')} {sup.get('support_phone')} {sup.get('support_email')}".rstrip())
    return "\n".join(lines)


def status_lines_safe(cfg):
    """Kurzübersicht für die Web-Konsole (ANSI-Farben, ohne Netzwerkaufruf an sich selbst)."""
    dot = lambda lvl: {"ok": "\033[32m●\033[0m", "warn": "\033[33m●\033[0m", "bad": "\033[31m●\033[0m"}.get(lvl, "●")
    ps = printers_overview(cfg)
    lines = [f"  {dot('ok')} Dienst        läuft · LinPrint {VERSION}"]
    if not ps:
        lines.append(f"  {dot('warn')} Drucker       noch keiner eingerichtet")
    col = {"ok": "32", "warn": "33", "bad": "31"}
    if len(ps) == 1:
        p = ps[0]
        lines.append(f"  {dot(p['light'])} Drucker       {p['name']:<18} {p.get('status_text') or p.get('status') or ''}")
    elif ps:      # mehrere Drucker: ein Punkt für die Gesamtlage, Drucker mit Pfeil, getrennt nach Etikett / Büro (CUPS)
        bad = sum(1 for p in ps if p.get("light") == "bad")
        lines.append(f"  {dot('bad' if bad == len(ps) else 'warn' if bad else 'ok')} Drucker       {len(ps) - bad} bereit"
                     + (f" · {bad} gestört" if bad else ""))
        w = min(30, max(len(p["name"]) for p in ps))
        for kind, lab in (("raw", "Etikett"), ("system", "Büro (CUPS)")):
            grp = [p for p in ps if (p["type"] == "system") == (kind == "system")]
            for i, p in enumerate(grp):
                st = p.get("status_text") or p.get("status") or ""
                lines.append(f"    \033[2m{lab if i == 0 else '':<13}\033[0m → {p['name'][:30]:<{w}}  "
                             f"\033[{col.get(p.get('light'), '0')}m{st}\033[0m")
    q = QUEUE.snapshot()
    lines.append(f"  {dot('warn' if q else 'ok')} Warteschlange {len(q) if q else 'leer'}  ·  heute {STATS.today_total()} Etiketten")
    lines.append(f"  {dot('warn' if UPDATE.get('available') else 'ok')} Update        "
                 + (f"{UPDATE.get('latest')} verfügbar" if UPDATE.get("available") else f"aktuell ({VERSION})"))
    return lines


# Befehle, die die Web-Konsole ausführen darf (alles andere → SSH)
CONSOLE_SUBWORDS = {   # Unterbefehle, die in der Web-Konsole klein geschrieben werden (Gross-/Kleinschreibung egal)
    "on", "off", "list", "show", "set", "get", "status", "add", "remove", "rename", "ignore", "unignore", "merge", "create",
    "restore", "clean", "head", "test", "renew", "ca", "self", "trust", "confirm", "rollback", "template", "channel", "send",
    "calibrate", "feed", "pause", "resume", "cancel", "config", "info", "summary", "enable", "disable", "check", "install",
    "counter-clean", "counter-head", "clear", "flush", "redirect", "station", "cert", "assign",
}
CONSOLE_ALLOWED = {
    "status", "queue", "station", "stats", "top", "analyse", "most", "last", "printer", "ping", "net", "ifconfig",
    "ipconfig", "port", "show", "backup", "sdcard", "reprint", "alerts", "update", "downgrade", "rollback", "doctor",
    "discover", "probe", "printers", "add-printer", "rename-printer", "debugging", "add-cups", "drivers", "remove-printer", "default", "zebra",
    "config", "capture", "test", "cert", "firewall", "web", "praxis", "preview", "version", "help", "info", "feature",
    "cups", "restart", "reboot", "pc", "ticket", "rmm", "security", "notes", "printer-web",
    "maintenance", "notice", "user", "statuspage", "firefox",   # 2.0.8 – „user 2fa setup/reset“ ist in der Web-Konsole gesperrt
}


class Console:
    """Web-Konsole: pro Sitzung höchstens ein laufender Befehl, eigene Prozessgruppe, sauberer Abbruch."""
    IDLE = 600          # Sekunden ohne Eingabe → Konsole zu
    MAX_RUNTIME = 600   # Sekunden pro Befehl

    def __init__(self):
        self.lock = threading.Lock()
        self.sessions = {}   # token → {"user", "ip", "last", "job"}
        self.jobs = {}       # job_id → {"proc", "buf", "done", "code", "token", "started"}

    def _session(self, token):
        s = self.sessions.get(token)
        if not s or time.time() - s["last"] > self.IDLE:
            if s:
                self.close(token)
            raise PermissionError("Konsole nicht geöffnet oder abgelaufen – bitte neu öffnen")
        s["last"] = time.time()
        return s

    def open(self, token, user, ip):
        with self.lock:
            self.sessions[token] = {"user": user, "ip": ip, "last": time.time(), "job": None}

    def close(self, token):
        s = self.sessions.pop(token, None)
        if s and s.get("job"):
            self._kill(s["job"])

    def run(self, cfg, token, user, ip, line):
        with self.lock:
            s = self._session(token)
        try:
            args = shlex.split(line)
        except ValueError as e:
            raise ValueError(f"Eingabe nicht lesbar: {e}")
        if args and args[0].lower() in ("sudo", "linprint"):
            args[0] = args[0].lower()
            if args[0] == "sudo" and len(args) > 1:
                args[1] = args[1].lower()
        if args[:2] == ["sudo", "linprint"]:
            args = args[2:]
        elif args[:1] == ["linprint"]:
            args = args[1:]
        if args:   # Befehl und Unterbefehl klein (Handys schreiben das erste Wort gross); Werte bleiben exakt
            args[0] = args[0].lower()
            if len(args) > 1 and args[1].lower() in CONSOLE_SUBWORDS:
                args[1] = args[1].lower()
            args = [a.lower() if i and a.lower() in ("on", "off") else a for i, a in enumerate(args)]
        if not args:
            return {"job": None}
        if args[0] not in CONSOLE_ALLOWED:
            raise ValueError(f"Unbekannter Befehl „{args[0]}“ – nur LinPrint-Befehle. Für alles andere SSH verwenden.")
        if s.get("job") and not self.jobs.get(s["job"], {}).get("done", True):
            self._kill(s["job"])
        env = {**os.environ, "LINPRINT_COLOR": "1", "LINPRINT_NO_BANNER": "1", "COLUMNS": "110", "PYTHONUNBUFFERED": "1",
               "TERM": "xterm-256color", "LINPRINT_CONSOLE": "1", "LINPRINT_INTERNAL_TOKEN": INTERNAL_TOKEN,
               "LINPRINT_CONSOLE_USER": str(user)[:40]}
        proc = subprocess.Popen([sys.executable, SCRIPT_PATH, "--root", cfg.root] + args, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        jid = uuid.uuid4().hex[:12]
        job = {"proc": proc, "buf": "", "done": False, "code": None, "token": token, "started": time.time()}
        self.jobs[jid] = job
        s["job"] = jid
        threading.Thread(target=self._reader, args=(jid,), daemon=True).start()
        t = threading.Timer(self.MAX_RUNTIME, self._kill, args=(jid,))
        t.daemon = True
        t.start()
        log_audit(cfg, user, "ADMIN", "CONSOLE_COMMAND", {"cmd": " ".join(args)[:200], "ip": ip})
        return {"job": jid}

    def _reader(self, jid):
        job = self.jobs[jid]
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        fd = job["proc"].stdout.fileno()
        while True:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            job["buf"] += dec.decode(chunk)
            if len(job["buf"]) > 400_000:
                job["buf"] = job["buf"][-300_000:]
        job["buf"] += dec.decode(b"", final=True)
        job["code"] = job["proc"].wait()
        job["done"] = True
        # alte Jobs aufräumen
        for k in [k for k, j in self.jobs.items() if j["done"] and time.time() - j["started"] > 3600]:
            self.jobs.pop(k, None)

    def _kill(self, jid):
        job = self.jobs.get(jid)
        if not job or job["done"]:
            return
        pgid = job["proc"].pid
        for sig, wait in ((signal.SIGINT, 2), (signal.SIGTERM, 2), (signal.SIGKILL, 1)):
            try:
                os.killpg(pgid, sig)
            except (ProcessLookupError, PermissionError):
                return
            try:
                job["proc"].wait(wait)
                return
            except subprocess.TimeoutExpired:
                continue

    def _job(self, token, jid):
        job = self.jobs.get(jid)
        if not job or job["token"] != token:
            raise PermissionError("Unbekannter Konsolen-Auftrag")
        return job

    def poll(self, token, jid, pos):
        with self.lock:
            self._session(token)
        job = self._job(token, jid)
        buf = job["buf"]
        return {"ok": True, "out": buf[pos:], "pos": len(buf), "done": job["done"], "code": job["code"]}

    def send_input(self, token, jid, text):
        with self.lock:
            self._session(token)
        job = self._job(token, jid)
        if job["done"]:
            return
        try:
            job["proc"].stdin.write((text + "\n").encode("utf-8"))
            job["proc"].stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def cancel(self, token, jid):
        self._job(token, jid)
        threading.Thread(target=self._kill, args=(jid,), daemon=True).start()


CONSOLE = Console()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    ssl_ctx = None
    allow_plain = True

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            try:
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except OSError:
                pass
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = APP, self.server_address[1]

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, ssl.SSLError, socket.timeout, TimeoutError)):
            log.debug("Verbindung von %s abgebrochen: %s", client_address[0], exc)
        else:
            log.exception("Fehler bei Anfrage von %s", client_address[0])

    def finish_request(self, request, client_address):
        """HTTP oder HTTPS am ersten Byte erkennen (0x16 = TLS-Handshake)."""
        if self.ssl_ctx:
            request.settimeout(30)
            try:
                first = request.recv(1, socket.MSG_PEEK)
            except OSError:
                return
            if not first:
                return
            if first[0] == 0x16:
                try:
                    request = self.ssl_ctx.wrap_socket(request, server_side=True)
                except (ssl.SSLError, OSError) as e:
                    log.debug("TLS-Handshake mit %s fehlgeschlagen: %s", client_address[0], e)
                    note_tls(client_address[0], False, error=e)
                    return
            elif not self.allow_plain:
                msg = b"Bitte HTTPS verwenden (https://)"
                request.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Type: text/plain; charset=utf-8\r\n"
                                b"Connection: close\r\nContent-Length: %d\r\n\r\n%s" % (len(msg), msg))
                return
        super().finish_request(request, client_address)


def make_server(bind, port, handler):
    v6 = ":" in bind
    if v6 and not socket.has_ipv6:
        bind, v6 = "0.0.0.0", False
    cls = type("Server6" if v6 else "Server4", (Server,), {"address_family": socket.AF_INET6 if v6 else socket.AF_INET})
    try:
        return cls((bind, port), handler)
    except OSError as e:
        if v6 and e.errno in (97, 99):
            return make_server("0.0.0.0", port, handler)
        raise


def ssl_context(cfg):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cfg.cert_file, cfg.key_file)
    return ctx



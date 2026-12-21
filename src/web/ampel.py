# --------------------------------------------------------------------------
# Ampel (einfache Ansicht, Statusseite) und Logo
# --------------------------------------------------------------------------

def printer_light(p):
    """Ampel eines Druckers: (Stufe ok/warn/bad, Bild, Hinweis für das Praxispersonal)."""
    st = p.get("status", "")
    t = f"{p.get('status_text', '')} {st}"
    if st in ("Available", "Idle"):
        return "ok", "ok", "Alles in Ordnung."
    if st == "Printing":
        return "ok", "ok", "Druckt gerade."
    if "Papier leer" in t:
        return "bad", "paper", "Neue Rolle einlegen, Klappe schliessen."
    if "Druckkopf offen" in t:
        return "bad", "head", "Klappe schliessen."
    if "Farbband leer" in t:
        return "bad", "ribbon", "Neues Farbband einlegen."
    if "Pausiert" in t:
        return "bad", "pause", "„Fortsetzen“ drücken."
    if st in ("Unreachable", "Disabled"):
        return "bad", "offline", "Eingeschaltet? Kabel prüfen."
    return "warn", "error", "Klappe, Rolle und Farbband prüfen."


def history_jobs(cfg, limit=30):
    """Letzte Aufträge: aus dem Arbeitsspeicher, nach einem Neustart ergänzt aus dem Audit-Log
    (nur Metadaten – „Nochmals drucken“ geht weiterhin nur für Aufträge im Arbeitsspeicher)."""
    with JOBS_LOCK:
        jobs = list(JOBS)[:limit]
    if len(jobs) >= limit:
        return jobs
    seen = {j.get("id") for j in jobs}
    try:
        rows = read_audit(cfg, "PRINT", limit * 3)
    except Exception:
        rows = []
    for e in rows:
        d = e.get("details") if isinstance(e.get("details"), dict) else {}
        jid, state = d.get("job"), d.get("state")
        if not jid or jid in seen or state not in ("ok", "error"):
            continue
        seen.add(jid)
        jobs.append({"id": jid, "time": e.get("created_at", ""), "printer": d.get("printer", ""),
                     "client": d.get("client", ""), "station": d.get("station", ""), "type": d.get("format", ""),
                     "copies": d.get("copies", 1), "status": state, "from_log": True,
                     "message": d.get("error", "") or e.get("error", ""), "unit": d.get("unit", "")})
        if len(jobs) >= limit:
            break
    return jobs


def printers_overview(cfg, max_age=15):
    """Drucker mit Ampel, heutigen Etiketten, wartenden Aufträgen und letztem Druck."""
    today = STATS.today_by_printer()
    waiting = collections.Counter(i["printer"] for i in QUEUE.snapshot())
    jobs = history_jobs(cfg, 60)
    last = {}
    for j in jobs:
        if j.get("status") == "ok":
            last.setdefault(j.get("printer"), j.get("time", ""))
    out = []
    for p in cached_printers(cfg, max_age=max_age):
        light, illu, hint = printer_light(p)
        out.append({**p, "light": light, "illu": illu, "hint": hint, "today": today.get(p["name"], 0),
                    "waiting": waiting.get(p["name"], 0), "last_print": last.get(p["name"], "")})
    return out


LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" aria-hidden="true">'
            '<rect width="64" height="64" rx="15" fill="#0f9488"/>'
            '<path d="M14 13h36a3 3 0 0 1 3 3v34H14a3 3 0 0 1-3-3V16a3 3 0 0 1 3-3z" fill="#fff"/>'
            '<path d="M44 50l9-9v9z" fill="#c7ece8"/>'
            '<path d="M23 19h7v7h7v7h-7v7h-7v-7h-7v-7h7z" fill="#0f9488"/>'
            '<g fill="#ff8c42"><rect x="40" y="20" width="2" height="14"/><rect x="43.5" y="20" width="1" height="14"/>'
            '<rect x="46" y="20" width="2.4" height="14"/></g></svg>')
LOGO_MAX = 512 * 1024


def logo_path(cfg):
    return os.path.join(cfg.config_dir, "logo")


def logo_info(cfg):
    t = cfg.get("general", "logo_type", "")
    try:
        return {"type": t, "v": int(os.path.getmtime(logo_path(cfg)))} if t else None
    except OSError:
        return None


def sniff_image(b):
    if b.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    head = b[:4096].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return "image/svg+xml"
    return None


def save_logo(cfg, blob):
    if len(blob) > LOGO_MAX:
        raise ValueError("Logo zu gross (max. 512 KB)")
    t = sniff_image(blob)
    if not t:
        raise ValueError("Das Logo muss ein PNG-, JPG-, WebP- oder SVG-Bild sein")
    if t == "image/svg+xml" and re.search(rb"<script|<foreignobject|\son\w+\s*=|javascript:", blob, re.I):
        raise ValueError("Das SVG enthält Skripte – bitte als PNG speichern")
    p = logo_path(cfg)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "wb") as f:
        f.write(blob)
    os.replace(p + ".tmp", p)
    own(p)
    cfg.set("general", "logo_type", t)


def remove_logo(cfg):
    try:
        os.remove(logo_path(cfg))
    except FileNotFoundError:
        pass
    cfg.set("general", "logo_type", "")


def brand_html(cfg):
    """Logo oben links: eigenes Logo der Praxis oder das LinPrint-Logo."""
    name = html.escape(cfg.get("general", "site_name", "").strip())
    li = logo_info(cfg)
    if li:
        return (f'<span class="brand"><img src="/logo?v={li["v"]}" alt="{name or "Logo"}">'
                + (f'<b class="bn">{name}</b>' if name else "") + "</span>")
    return (f'<span class="brand">{LOGO_SVG}<b>Lin<span>Print</span></b>'
            + (f"<small>{name}</small>" if name else "") + "</span>")


ILLU = {  # Bilder für Hinweise (einfache Ansicht, Statusseite)
    "ok": '<rect x="10" y="22" width="62" height="36" rx="7"/><path d="M10 34h62M28 58v9h26v-9"/>'
          '<circle cx="80" cy="18" r="12" fill="#1a7f37" stroke="none"/><path d="M74.5 18l4 4 7-8" stroke="#fff"/>',
    "paper": '<path d="M8 40h64v12a7 7 0 0 1-7 7H15a7 7 0 0 1-7-7z"/><path d="M8 40 18 12h46l8 28" stroke-dasharray="5 5"/>'
             '<circle cx="40" cy="24" r="9"/><circle cx="40" cy="24" r="3"/><path d="M84 12v24m-6-6 6 6 6-6" stroke="#d9480f"/>',
    "head": '<path d="M8 40h64v12a7 7 0 0 1-7 7H15a7 7 0 0 1-7-7z"/><path d="M8 40 20 10h44l8 30"/>'
            '<path d="M80 8a26 26 0 0 1 6 30" stroke="#d9480f"/><path d="M79 33l7 6 4-8" stroke="#d9480f"/>',
    "ribbon": '<circle cx="24" cy="34" r="13"/><circle cx="24" cy="34" r="4"/><circle cx="68" cy="34" r="13"/>'
              '<circle cx="68" cy="34" r="4"/><path d="M24 21h44M24 47h44"/>',
    "pause": '<rect x="10" y="22" width="62" height="36" rx="7"/><path d="M10 34h62M28 58v9h26v-9"/>'
             '<circle cx="80" cy="18" r="12" fill="#cf222e" stroke="none"/><path d="M76 12v12M84 12v12" stroke="#fff"/>',
    "offline": '<path d="M4 36h16"/><rect x="20" y="25" width="16" height="22" rx="3"/><path d="M36 30h9M36 42h9"/>'
               '<path d="M60 25h10a7 7 0 0 1 7 7v8a7 7 0 0 1-7 7H60z"/><path d="M77 36h15"/>'
               '<path d="M54 22l-5 9h7l-5 10" stroke="#cf222e"/>',
    "error": '<rect x="10" y="22" width="62" height="36" rx="7"/><path d="M10 34h62M28 58v9h26v-9"/>'
             '<path d="M80 4l13 23H67z" fill="#cf222e" stroke="none"/><path d="M80 11v8M80 23v.5" stroke="#fff"/>',
}
ILLU = {k: '<svg viewBox="0 0 96 72" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" '
           'stroke-linejoin="round" aria-hidden="true">' + v + "</svg>" for k, v in ILLU.items()}

STATUS_STRINGS = ["Total gedruckt", "Erneut prüfen", "Bereit", "Achtung", "Druckt nicht", "Alles bereit", "Kein Drucker eingerichtet",
                  "1 Drucker druckt nicht", "{0} Drucker drucken nicht", "Drucker brauchen Aufmerksamkeit",
                  "Aufträge warten", "Drucker bereit", "Wartend", "Heute gedruckt", "Heute", "Zuletzt",
                  "Testetikett", "Fortsetzen", "Gesendet", "Netzwerk", "USB", "Büro (CUPS)",
                  "Aktualisiert {0}", "LinPrint ist nicht erreichbar – Anzeige vom {0}", "Vollbild",
                  "Statusseite", "Bitte kurz warten und erneut versuchen.", "Alles in Ordnung.", "Druckt gerade."]


class _ActionGuard:
    """Statusseite: höchstens eine Aktion pro IP alle 5 Sekunden."""

    def __init__(self):
        self.lock, self.last = threading.Lock(), {}

    def allow(self, ip):
        now = time.time()
        with self.lock:
            if now - self.last.get(ip, 0) < 5:
                return False
            self.last[ip] = now
            if len(self.last) > 500:
                self.last = {k: v for k, v in self.last.items() if now - v < 60}
            return True


STATUS_GUARD = _ActionGuard()



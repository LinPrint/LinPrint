# --------------------------------------------------------------------------
# Überwachung (2.0.2): NinjaOne, Action1, Checkmk, Uptime Kuma – je ein Schalter, Standard aus.
# Gemeinsame Grundlage: rmm_status() → Stufe 0/1/2 + Text. Nur Zähler und Zustände, keine Druckdaten.
# --------------------------------------------------------------------------

RMM_AGENTS = {   # Schalter → Pfade, an denen der Agent zu erkennen ist
    "ninjaone": ["/opt/NinjaRMMAgent"],
    "action1": ["/opt/action1", "/var/lib/action1", "/etc/systemd/system/action1_agent.service"],
    "checkmk": ["/usr/bin/check_mk_agent", "/usr/lib/check_mk_agent"],
}
NINJA_CLI = "/opt/NinjaRMMAgent/programdata/ninjarmm-cli"
CHECKMK_LOCAL = "/usr/lib/check_mk_agent/local/linprint"


def rmm_agent_present(name):
    return any(os.path.exists(p) for p in RMM_AGENTS.get(name, []))


def rmm_status(cfg):
    """(Stufe 0=OK 1=Warnung 2=Kritisch, Kurztext, Details) – für alle Überwachungen gleich."""
    h = health(cfg)
    lvl, parts = 0, []
    if h["unreachable"]:
        lvl, parts = 2, parts + [f"{h['unreachable']} Drucker nicht erreichbar"]
    if h["problems"]:
        lvl = max(lvl, 1)
        parts.append(f"{h['problems']} Drucker mit Störung")
    if h["queue"]:
        lvl = max(lvl, 1)
        parts.append(f"{h['queue']} Aufträge warten")
    ci = cert_info(cfg.cert_file) if os.path.exists(cfg.cert_file) else None
    if ci and ci["days_left"] < 14:
        lvl = max(lvl, 1)
        parts.append(f"Zertifikat läuft in {ci['days_left']} Tagen ab")
    if UPDATE.get("available"):
        parts.append(f"Update {UPDATE.get('latest')} verfügbar")
    text = "; ".join(parts) or f"{h['printers']} Drucker bereit"
    return lvl, text, {**h, "today": STATS.today_total(), "today_pages": STATS.today_total("pages")}


def rmm_write_files(cfg):
    """Statusdateien für Skripte der RMM-Agenten (Action1, NinjaOne-Skripte, Checkmk) – jede Minute."""
    d = os.path.join(cfg.root, "rmm")
    try:
        os.makedirs(d, mode=0o755, exist_ok=True)
        lvl, text, data = rmm_status(cfg)
        _jwrite(os.path.join(d, "status.json"), {"level": lvl, "text": text, "time": datetime.datetime.now().isoformat(timespec="seconds"), **data})
        os.chmod(os.path.join(d, "status.json"), 0o644)
        if cfg.getbool("rmm", "checkmk"):
            perf = f"printers={data['printers']}|unreachable={data['unreachable']}|queue={data['queue']}|labels_today={data['today']}"
            with open(os.path.join(d, "checkmk.txt.tmp"), "w") as f:
                f.write(f"{lvl} LinPrint {perf} {text} (LinPrint {VERSION})\n")
            os.replace(os.path.join(d, "checkmk.txt.tmp"), os.path.join(d, "checkmk.txt"))
            os.chmod(os.path.join(d, "checkmk.txt"), 0o644)
        if cfg.getbool("rmm", "ninjaone") and os.access(NINJA_CLI, os.X_OK):
            field = cfg.get("rmm", "ninja_field") or "linprintStatus"
            subprocess.run([NINJA_CLI, "set", field, f"{['OK', 'WARN', 'CRIT'][lvl]} {text}"[:200]],
                           capture_output=True, timeout=15)
    except Exception as e:
        log.debug("RMM-Statusdateien: %s", e)


def kuma_push(cfg):
    url = (cfg.get("rmm", "kuma_push_url") or "").strip()
    if not (cfg.getbool("rmm", "kuma") and url.startswith("https://")):
        return
    lvl, text, _ = rmm_status(cfg)
    sep = "&" if "?" in url else "?"
    q = urllib.parse.urlencode({"status": "down" if lvl == 2 else "up", "msg": text[:120], "ping": ""})
    try:
        with urllib.request.urlopen(url.split("?")[0] + "?" + q if "status=" in url else url + sep + q, timeout=10) as r:
            r.read(200)
    except Exception as e:
        log.debug("Uptime-Kuma-Push: %s", e)


def checkmk_install(cfg):
    """Local Check für den Checkmk-Agenten ablegen (root)."""
    os.makedirs(os.path.dirname(CHECKMK_LOCAL), exist_ok=True)
    with open(CHECKMK_LOCAL, "w") as f:
        f.write(f"#!/bin/sh\n# LinPrint – Status für Checkmk (wird jede Minute vom Dienst aktualisiert)\n"
                f"f={cfg.root}/rmm/checkmk.txt\n"
                f"if [ -f \"$f\" ] && [ $(( $(date +%s) - $(stat -c %Y \"$f\") )) -lt 300 ]; then cat \"$f\"; "
                f"else echo '2 LinPrint - LinPrint-Dienst liefert keinen Status'; fi\n")
    os.chmod(CHECKMK_LOCAL, 0o755)
    return CHECKMK_LOCAL


def cmd_rmm(cfg, args):
    a = args.action
    if a == "status":
        s = internal_call(cfg, "/internal/rmm") if fetch_summary(cfg) else None   # aktuelle Werte vom Dienst
        if s:
            lvl, text = int(s.get("level", 2)), s.get("text", "?")
        else:
            lvl, text = 2, "LinPrint-Dienst läuft nicht"
        print(f"{['OK', 'WARN', 'CRIT'][lvl]} - {text}")
        raise SystemExit(lvl)
    if a == "show":
        print(color("1", "Überwachung (RMM)\n"))
        for k, lab in (("ninjaone", "NinjaOne"), ("action1", "Action1"), ("checkmk", "Checkmk"), ("kuma", "Uptime Kuma")):
            on = cfg.getbool("rmm", k)
            agent = "" if k == "kuma" else (color("2", "  Agent gefunden") if rmm_agent_present(k) else color("2", "  kein Agent"))
            print(f"  {lab:<13} {color('32', 'Ein') if on else color('2', 'Aus')}{agent}")
        print(color("2", "\n  Ein/aus: sudo linprint feature rmm_ninjaone on|off  ·  Status für Skripte: linprint rmm status (Exit 0/1/2)"))
        return
    if a == "checkmk-install":
        need_root("rmm checkmk-install")
        ok(f"Checkmk Local Check abgelegt: {checkmk_install(cfg)}")
        cfg.set("rmm", "checkmk", "true")
        cfg.save()



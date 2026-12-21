# --------------------------------------------------------------------------
# PCs (2.0.2): Arbeitsplätze an MAC / Rechnername / URL-ID wiedererkennen – auch wenn die IP wechselt.
# Nur Metadaten (Name, IP, MAC, Browser, Anzahl Drucke) – nie Inhalte. Schalter: features.pc_capture
# --------------------------------------------------------------------------

PCS_LOCK = threading.Lock()
_PC_SEEN = {}          # IP → letzte Erkennung (Zeit), damit Auflösungen nicht bei jedem Druck laufen
_PC_POOL = concurrent.futures.ThreadPoolExecutor(2, thread_name_prefix="pc")
PC_ERR = {}   # letzter Fehler der PC-Erfassung (für Diagnose)


def pcs_path(cfg):
    return os.path.join(cfg.config_dir, "pcs.json")


def load_pcs(cfg):
    d = _jread(pcs_path(cfg), {})
    return d if isinstance(d, dict) else {}


def save_pcs(cfg, pcs):
    if len(pcs) > 500:   # selten gesehene zuerst entfernen (benannte und zugeordnete bleiben)
        keep = sorted(pcs.values(), key=lambda p: (bool(p.get("name") or p.get("station")), p.get("last", "")))
        for p in keep[:len(pcs) - 500]:
            pcs.pop(p["id"], None)
    _jwrite(pcs_path(cfg), pcs)


def _proc_arp():
    out = {}
    for line in _read("/proc/net/arp").splitlines()[1:]:
        f = line.split()
        if len(f) >= 4 and f[3] != "00:00:00:00:00:00" and f[2] != "0x0":
            out[f[0]] = f[3].lower()
    return out


def gateway_ip():
    for line in _read("/proc/net/route").splitlines()[1:]:
        f = line.split()
        if len(f) > 2 and f[1] == "00000000":
            try:
                return socket.inet_ntoa(struct.pack("<L", int(f[2], 16)))
            except (ValueError, struct.error):
                pass
    return ""


def mac_for_ip(ip):
    """MAC aus dem ARP-Cache – nur im eigenen Netz sinnvoll. Die MAC des Routers wird ignoriert
    (sonst hätten alle PCs hinter einem Router dieselbe „MAC“)."""
    arp = _proc_arp()
    mac = arp.get(ip, "")
    gw = gateway_ip()
    if mac and gw and arp.get(gw) == mac and ip != gw:
        return ""
    return mac


def netbios_name(ip, timeout=0.8):
    """NetBIOS-Name eines Windows-PCs (NBSTAT, UDP 137) – ohne Zusatzpakete."""
    q = struct.pack(">HHHHHH", random.randint(0, 65535), 0, 1, 0, 0, 0) + b"\x20" + b"CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" + b"\x00" + struct.pack(">HH", 0x21, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(q, (ip, 137))
        data, _ = s.recvfrom(1024)
    except OSError:
        return ""
    finally:
        s.close()
    try:
        n = data[56]
        for i in range(n):
            e = data[57 + i * 18: 57 + (i + 1) * 18]
            name, suffix, flags = e[:15].decode("ascii", "replace").strip(), e[15], e[16]
            if suffix == 0x00 and not flags & 0x80:   # Rechnername (nicht Gruppe)
                return name
    except (IndexError, UnicodeError):
        pass
    return ""


def mdns_name(ip):
    if not shutil.which("avahi-resolve"):
        return ""
    try:
        r = subprocess.run(["avahi-resolve", "-a", ip], capture_output=True, text=True, timeout=2)
        p = r.stdout.split()
        return p[1] if len(p) >= 2 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def short_host(h):
    return (h or "").split(".")[0].upper() if h and not re.fullmatch(r"[\d.]+", h) else (h or "")


def identify_pc(ip, url_id=""):
    """Wer ist dieser PC? → {mac, host, via:[...]}. Kann ~1 s dauern (läuft im Hintergrund)."""
    via, host = [], ""
    if url_id:
        via.append("URL-ID")
    mac = mac_for_ip(ip)
    if mac:
        via.append("MAC")
    h = ptr_name(ip, wait=1.0)
    if h:
        host = h
        via.append("DNS")
    nb = netbios_name(ip)
    if nb:
        host = host or nb
        via.append("NetBIOS")
    if not host:
        md = mdns_name(ip)
        if md:
            host = md
            via.append("mDNS")
    return {"mac": mac, "host": host, "via": via}


def _pc_key(info, ip, url_id):
    if url_id:
        return "id:" + re.sub(r"[^A-Za-z0-9_.-]", "", url_id)[:40].lower()
    if info.get("mac"):
        return "mac:" + info["mac"]
    if info.get("host"):
        return "host:" + short_host(info["host"]).lower()
    return "ip:" + ip


def find_pc(pcs, ip="", mac="", host="", url_id=""):
    if url_id:
        p = pcs.get("id:" + re.sub(r"[^A-Za-z0-9_.-]", "", url_id)[:40].lower())
        if p:
            return p
    if mac and "mac:" + mac in pcs:
        return pcs["mac:" + mac]
    if host:
        hs = short_host(host).lower()
        for p in pcs.values():
            if p.get("host") and short_host(p["host"]).lower() == hs:
                return p
    if ip:
        cands = [p for p in pcs.values() if p.get("ip") == ip]
        if cands:
            return max(cands, key=lambda p: p.get("last", ""))
    return None


def note_pc(cfg, ip, agent="", url_id="", printed=True):
    """Bei jedem Druck (im Hintergrund): PC erkennen und Liste aktualisieren. Höchstens alle 10 Min. pro IP neu auflösen."""
    if not ip or not cfg.getbool("features", "pc_capture") or ip in ("127.0.0.1", "::1"):
        return
    ip = ip[7:] if ip.startswith("::ffff:") else ip
    now = time.time()
    fresh = now - _PC_SEEN.get((ip, url_id), 0) < 600

    def work():
        info = {"mac": "", "host": "", "via": ["URL-ID"] if url_id else []} if fresh else identify_pc(ip, url_id)
        with PCS_LOCK:
            pcs = load_pcs(cfg)
            p = find_pc(pcs, ip, info["mac"], info["host"], url_id) if not fresh else find_pc(pcs, ip, url_id=url_id)
            if p is None:
                if fresh:   # schon kürzlich erfasst, aber nicht gefunden (z.B. gelöscht) → neu auflösen
                    info.update(identify_pc(ip, url_id))
                key = _pc_key(info, ip, url_id)
                p = pcs.setdefault(key, {"id": key, "first": datetime.datetime.now().isoformat(timespec="seconds"),
                                         "prints": 0, "name": "", "station": "", "ignored": False})
            if p.get("ignored"):
                return
            if p.get("ip") and p["ip"] != ip:
                p["ip_prev"] = p["ip"]
            p["ip"] = ip
            for k in ("mac", "host"):
                if info.get(k):
                    p[k] = info[k]
            if info.get("via"):
                p["via"] = sorted(set(p.get("via", [])) | set(info["via"]))
            if agent:
                p["browser"] = ua_info(agent)
            p["last"] = datetime.datetime.now().isoformat(timespec="seconds")
            if printed:
                p["prints"] = int(p.get("prints", 0)) + 1
            save_pcs(cfg, pcs)
        _PC_SEEN[(ip, url_id)] = now

    def safe():
        try:
            work()
        except Exception as e:      # z.B. pcs.json nicht schreibbar – sichtbar im Log statt still verloren
            log.warning("PC-Erfassung fehlgeschlagen (%s): %s", ip, e)
            PC_ERR.update(when=time.time(), error=str(e)[:200])
    try:
        _PC_POOL.submit(safe)
    except RuntimeError:
        pass


def pc_station(cfg, ip):
    """Arbeitsplatz über die PC-Liste (MAC/Rechnername) – greift, wenn die IP gewechselt hat."""
    if not cfg.getbool("features", "pc_capture"):
        return None
    with PCS_LOCK:
        p = find_pc(load_pcs(cfg), ip=ip, mac=mac_for_ip(ip))   # MAC sofort aus dem ARP-Cache: neue IP? trotzdem erkannt
    if not p or not p.get("station") or p.get("ignored"):
        return None
    return next((s for s in load_stations(cfg) if s["name"] == p["station"]), None)


def pcs_list(cfg):
    with PCS_LOCK:
        pcs = load_pcs(cfg)
    out = []
    for p in pcs.values():
        st = p.get("station") or ((match_station(cfg, p.get("ip")) or {}).get("name", "") if p.get("ip") else "")
        out.append({**p, "display": p.get("name") or short_host(p.get("host")) or p.get("ip", ""),
                    "station_effective": st, "cert": p.get("cert", "")})
    out.sort(key=lambda p: (p.get("ignored", False), -(int(p.get("prints", 0))), p["display"].lower()))
    return out


def pc_action(cfg, action, pid, value=""):
    with PCS_LOCK:
        pcs = load_pcs(cfg)
        p = pcs.get(pid)
        if not p:
            # auch per Name, Rechnername, IP oder MAC (für die Shell)
            v = pid.lower()
            p = next((x for x in pcs.values() if v in (x.get("name", "").lower(), short_host(x.get("host")).lower(),
                                                        x.get("ip", ""), x.get("mac", ""))), None)
            if not p:
                raise ValueError(f"PC „{pid}“ nicht gefunden")
        if action == "rename":
            p["name"] = _clean_text(value, 40)
        elif action == "assign":
            if value and value not in {s["name"] for s in load_stations(cfg)}:
                raise ValueError(f"Arbeitsplatz „{value}“ gibt es nicht")
            p["station"] = value
        elif action == "ignore":
            p["ignored"] = True
        elif action == "unignore":
            p["ignored"] = False
        elif action == "remove":
            pcs.pop(p["id"], None)
        else:
            raise ValueError(f"Unbekannte Aktion: {action}")
        save_pcs(cfg, pcs)
        return p



TICKET_URGENCY = {"normal": "Normal", "hoch": "Hoch – stört den Praxisbetrieb", "dringend": "Dringend – Drucken geht nicht"}


def ticket_to(cfg):
    return (cfg.get("ticket", "email") or cfg.get("status", "support_email") or "").strip()


def build_ticket(cfg, data):
    """Support-Ticket als E-Mail: vorausgefüllt aus Praxis-Stammdaten, optional Diagnose/Geräteinfos.
    Nie Druckinhalte oder Patientendaten – nur das, was der Supporter einträgt plus Technik."""
    subj = _clean_text(data.get("subject"), 120)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(data.get("text") or "")).strip()[:4000]
    if not subj or not text:
        raise ValueError("Bitte Betreff und Beschreibung ausfüllen")
    urg = TICKET_URGENCY.get(str(data.get("urgency") or "normal"), "Normal")
    px = load_praxis(cfg)
    host = socket.gethostname()
    lines = [text, "", "─" * 40, f"Dringlichkeit: {urg}", ""]
    lines.append("Praxis")
    for k, lab, _ in PRAXIS_FIELDS:
        if px.get(k):
            lines.append(f"  {lab}: {px[k]}")
    callback = _clean_text(data.get("callback"), 160)
    if callback:
        lines.append(f"  Rückruf an: {callback}")
    lines.append(f"  Gerät: {host} · LinPrint {VERSION}")
    who = _clean_text(data.get("author"), 80)
    if who:
        lines.append(f"  Erfasst von: {who}")
    if data.get("with_info"):
        lines += ["", "Geräte-Infos", textwrap.indent(info_text(cfg), "  ")]
    if data.get("with_doctor"):
        lines += ["", "Diagnose"]
        for c in doctor(cfg):
            mark = {"ok": "✓", "warn": "!", "error": "✗"}.get(c.get("level"), "·")
            lines.append(f"  {mark} {c.get('check')}: {c.get('detail')}")
    if data.get("with_errors"):
        errs = [j for j in history_jobs(cfg, 50) if j.get("status") == "error"][:10]
        lines += ["", "Letzte Druckfehler (nur Zeit, Drucker, Fehler – keine Inhalte)"]
        lines += [f"  {j.get('time', '').replace('T', ' ')}  {j.get('printer')}: {j.get('message', '')[:140]}" for j in errs] or ["  keine"]
    site = px.get("name") or cfg.get("general", "site_name") or host
    prefix = f"[{px['customer_no']}] " if px.get("customer_no") else ""
    return {"to": ticket_to(cfg), "subject": f"{prefix}LinPrint {site}: {subj}", "body": "\n".join(lines),
            "reply_to": px.get("email", "")}


def send_ticket(cfg, data, user="-"):
    t = build_ticket(cfg, data)
    if not t["to"]:
        raise PrintError("Keine Ticket-Adresse – unter Statusseite die E-Mail des Supports eintragen")
    send_mail(cfg, t["to"], t["subject"], t["body"] + f"\n\n-- \nGesendet von LinPrint {VERSION} ({socket.gethostname()})",
              reply_to=t["reply_to"])
    log_audit(cfg, user, "ADMIN", "TICKET_SENT", {"to": t["to"], "subject": t["subject"]})
    return t


def cmd_ticket(cfg, args):
    data = {"subject": args.subject, "text": args.text or (sys.stdin.read() if not sys.stdin.isatty() else ""),
            "urgency": args.urgency, "with_info": True, "with_doctor": args.diagnose, "with_errors": True,
            "author": actor()}
    try:
        t = build_ticket(cfg, data)
    except ValueError as e:
        raise SystemExit(f"{e} – Aufruf: linprint ticket --subject \"…\" --text \"…\"")
    print(color("1", f"An: {t['to'] or '– keine Adresse –'}\nBetreff: {t['subject']}\n"))
    print(t["body"])
    if args.dry_run:
        return
    if not args.yes and not ask_confirm("\n  Ticket senden?"):
        raise SystemExit("Nicht gesendet.")
    try:
        send_ticket(cfg, data, actor())
    except (PrintError, OSError) as e:
        raise SystemExit(f"Senden fehlgeschlagen: {e}")
    ok(f"Ticket gesendet an {t['to']}")


def cmd_pc(cfg, args):
    a = args.action
    if a == "list":
        rows = pcs_list(cfg)
        if not cfg.getbool("features", "pc_capture"):
            print(color("33", "PC-Erfassung ist aus – einschalten: sudo linprint feature pc_capture on"))
        if not rows:
            print("Noch keine PCs erfasst (erscheinen nach dem ersten Druck).")
            return
        print(color("1", f"{'Name':<18}{'Rechnername':<18}{'IP':<16}{'MAC':<19}{'Erkannt über':<20}{'Drucke':>7}  Arbeitsplatz"))
        for p in rows:
            line = (f"{p['display'][:17]:<18}{short_host(p.get('host'))[:17]:<18}{p.get('ip', ''):<16}{p.get('mac', '') or '–':<19}"
                    f"{', '.join(p.get('via', [])) or '–':<20}{p.get('prints', 0):>7}  {p['station_effective'] or '–'}")
            print(color("2", line + "  (ignoriert)") if p.get("ignored") else line)
        return
    need_root(f"pc {a}", console=True)
    if not args.pc:
        raise SystemExit(f"Aufruf: linprint pc {a} PC   (PC = Name, Rechnername, IP oder MAC – Liste: linprint pc)")
    if a == "rename" and args.value is None:
        raise SystemExit(f"Aufruf: linprint pc {a} PC " + ("NAME" if a == "rename" else "ARBEITSPLATZ"))
    p = pc_action(cfg, a, args.pc, args.value or "")
    log_audit(cfg, actor(), "ADMIN", "PC_" + a.upper(), {"pc": p["id"], "value": args.value or "", "via": "shell"})
    ok({"rename": f"Name vergeben: {p.get('name')}", "assign": f"Arbeitsplatz: {p.get('station') or '–'}",
        "ignore": "wird ignoriert", "unignore": "wird wieder erfasst", "remove": "entfernt"}[a])



def mail_test(cfg, to, user="-", what="Test-E-Mail"):
    """Test-E-Mail (oder Test-Ticket) – prüft SMTP-Einstellungen, ohne Praxisdaten."""
    to = str(to or "").strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", to):
        raise PrintError("Ungültige E-Mail-Adresse")
    try:
        send_mail(cfg, to, f"LinPrint {VERSION} – {what}",
                  f"Dies ist eine {what} von LinPrint auf {socket.gethostname()}.\nWenn sie ankommt, funktioniert der E-Mail-Versand.\n"
                  f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M}\n")
    except PrintError as e:
        log.warning("%s an %s fehlgeschlagen: %s", what, to, e)
        log_audit(cfg, user, "ADMIN", "SETTINGS_CHANGED", {"mail_test": to, "error": str(e)}, status="FAILURE")
        raise
    log.info("%s gesendet an %s", what, to)
    log_audit(cfg, user, "ADMIN", "SETTINGS_CHANGED", {"mail_test": to})
    return {"to": to}


def send_mail(cfg, to, subject, body, reply_to=""):
    """E-Mail über den SMTP-Server aus den Benachrichtigungen (alerts.smtp_*)."""
    import smtplib
    from email.message import EmailMessage
    if not cfg.get("alerts", "smtp_host"):
        raise PrintError("Kein SMTP-Server eingetragen (Einstellungen → Benachrichtigungen)")
    host = socket.gethostname()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.get("alerts", "email_from") or cfg.get("alerts", "smtp_user") or f"linprint@{host}"
    msg["To"] = to
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    port = int(cfg.get("alerts", "smtp_port", "587") or 587)
    cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    server = cfg.get("alerts", "smtp_host")
    try:
        with cls(server, port, timeout=15) as s:
            if port != 465 and cfg.getbool("alerts", "smtp_starttls"):
                s.starttls(context=ssl.create_default_context())
            if cfg.get("alerts", "smtp_user"):
                s.login(cfg.get("alerts", "smtp_user"), cfg.get("alerts", "smtp_password"))
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise PrintError("Anmeldung am SMTP-Server abgelehnt – Benutzer und Passwort prüfen")
    except smtplib.SMTPRecipientsRefused:
        raise PrintError(f"Empfänger abgelehnt: {to}")
    except smtplib.SMTPSenderRefused:
        raise PrintError("Absender abgelehnt – Absender-Adresse prüfen (muss oft zum SMTP-Konto passen)")
    except ssl.SSLError as e:
        raise PrintError(f"Verschlüsselung fehlgeschlagen – Port und STARTTLS/SSL prüfen ({e.__class__.__name__})")
    except (socket.timeout, TimeoutError):
        raise PrintError(f"SMTP-Server antwortet nicht ({server}:{port}) – Server und Port prüfen")
    except smtplib.SMTPException as e:
        raise PrintError(f"SMTP-Fehler: {str(e)[:200]}")
    except OSError as e:
        raise PrintError(f"SMTP-Server nicht erreichbar ({server}:{port}) – {e.strerror or e}")




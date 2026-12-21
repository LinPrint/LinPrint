# --------------------------------------------------------------------------
# Drucker-Info (alles zu einem Drucker auf einen Blick)
# --------------------------------------------------------------------------

ZEBRA_NET_VARS = [("interface.network.active.mac_addr", "MAC-Adresse"), ("ip.dhcp.enable", "DHCP"),
                  ("ip.netmask", "Subnetzmaske"), ("ip.gateway", "Gateway"), ("ip.addr", "IP laut Drucker"),
                  ("device.languages", "Druckersprache")]


def arp_mac(ip):
    for ln in _read("/proc/net/arp").splitlines()[1:]:
        f = ln.split()
        if len(f) > 3 and f[0] == ip and f[3] != "00:00:00:00:00:00":
            return f[3]
    return ""


def last_prints(cfg, limit=1000):
    try:
        return [e for e in read_audit(cfg, "PRINT", limit) if e.get("action") == "PRINT_JOB"]
    except sqlite3.Error as e:
        raise SystemExit(f"Druckprotokoll nicht lesbar ({e}) – mit sudo ausführen.")


def _endpoint_of(e):
    d = e.get("details") or {}
    ip = d.get("client") or (e.get("username", "").split("@", 1)[1] if "@" in e.get("username", "") else "")
    src = e.get("username", "").split("@", 1)[0] if "@" in e.get("username", "") else e.get("username", "")
    src = {"cli": "Konsole", "webui": "Weboberfläche", "api": "API", "reprint": "Erneut drucken",
           "queue": "Warteschlange"}.get(src, src)
    return d.get("station") or "", ip if ip != "lokal" else "", src


def _when(iso):
    try:
        t = datetime.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso or "–"
    sec = int((datetime.datetime.now() - t).total_seconds())
    ago = f"vor {sec} s" if sec < 60 else f"vor {sec // 60} Min" if sec < 3600 else \
        f"vor {sec // 3600} Std" if sec < 86400 else f"vor {sec // 86400} T"
    return f"{t:%d.%m.%Y %H:%M:%S} ({ago})"


def cmd_printer(cfg, args):
    name = args.name or sole_printer(cfg)
    if not name:
        raise SystemExit("Druckername angeben, z.B.: linprint printer info Empfang  (Liste: linprint printers)")
    if args.action == "set-ip":
        need_root("printer set-ip", console=True)
        if not args.value:
            raise SystemExit("Aufruf: linprint printer set-ip NAME IP [--port 9100]")
        try:
            r = set_printer_address(cfg, name, args.value, args.port)
        except PrintError as e:
            raise SystemExit(str(e))
        log_audit(cfg, actor(), "ADMIN", "PRINTER_UPDATED", {"printer": name, "address": f"{r['old']} → {r['ip']}:{r['port']}", "via": "cli"})
        return ok(f"Adresse von {name}: {r['old']} → {r['ip']}:{r['port']}")
    if args.action == "label":
        p = next((x for x in cfg.manual_printers() if x["name"].lower() == name.lower()), None)
        if not p:
            raise SystemExit(f"Drucker „{name}“ nicht gefunden")
        if any(v is not None for v in (args.width, args.fit, args.shift_x, args.shift_y, args.fix)):
            need_root("printer label", console=True)
            try:
                set_printer_label(cfg, p["name"], args.width, args.fit, args.shift_x, args.shift_y, args.fix)
            except (PrintError, ValueError) as e:
                raise SystemExit(str(e))
            p = next(x for x in cfg.manual_printers() if x["name"] == p["name"])
        lab = printer_label_dots(p)
        print(f"  Etikett im Drucker: " + (f"{lab[0] * 25.4 / lab[2]:.1f} × {lab[1] * 25.4 / lab[2]:.1f} mm ({lab[2]} dpi)"
                                            if lab and lab[1] else "unbekannt (Drucker nicht erreichbar oder nicht kalibriert)"))
        print(f"  Breite eingestellt: {p.get('label_w_mm') or '– (Druckbreite des Zebra)'} mm")
        print(f"  Anpassung:          {p.get('label_fit', 'auto')}")
        print(f"  Festes Format:      {p.get('fix_mm') or '–'}  (Breite,Höhe,Rand links,Rand oben in mm)")
        print(f"  Feinabgleich:       x {p.get('shift_x_mm', '0')} mm · y {p.get('shift_y_mm', '0')} mm")
        w = LABEL_WARN.get(p["name"])
        if w:
            print(f"  Letzte Abweichung:  Portal {w['portal']} (Rand {w['rand']}) – Drucker {w['label']} → {w['action']}")
        return
    if args.action == "ping":
        args.target, args.count = name, 4
        return cmd_ping(cfg, args)
    if args.action == "test":
        args.what, args.target, args.printer, args.type, args.file, args.copies = "print", name, name, args.type, None, 1
        return cmd_test(cfg, args)
    allp = all_printers(cfg, check=True, zebra=True)
    p = next((x for x in allp if x["name"].lower() == (name or "").lower()), None)
    if not p:
        raise SystemExit(f"Drucker „{name}“ nicht gefunden. Eingerichtet: {', '.join(x['name'] for x in allp) or '–'}")
    name = p["name"]
    if args.action == "web":
        if p.get("type") == "system" or p.get("conn") == "usb":
            raise SystemExit("Nur Netzwerkdrucker haben eine eigene Weboberfläche.")
        print(f"http://{p['ip']}/")
        return
    sec = lambda t: print("\n" + color("1;38;5;37", t))
    kv = lambda k, v: print(f"  {color('38;5;110', (k + ':').ljust(22))} {v}")
    roles = [r for r, k in (("Standard-Etikettendrucker", "label"), ("Standard-Dokumentdrucker", "document"))
             if cfg.get("printers", k) == name]
    stations = [s["name"] for s in load_stations(cfg) if name in (s.get("label"), s.get("document"))]
    print(color("1", f"\n{name}") + color("2", f"   {p.get('status_text', '')}"))
    sec("Drucker")
    if p.get("type") == "system":
        kv("Art", "CUPS-Warteschlange (Büro/Dokument)")
        kv("Adresse", p.get("uri", "–"))
    else:
        kv("Verbindung", f"USB {p.get('device')}" if p.get("conn") == "usb" else f"Netzwerk {p['ip']}:{p['port']}")
        kv("Sprache · Auflösung", f"{p.get('language', 'zpl').upper()} · {p.get('dpi', '?')} dpi")
    kv("Rolle", ", ".join(roles) or "–")
    kv("Arbeitsplätze", ", ".join(stations) or "–")
    raw = next((x for x in cfg.manual_printers() if x["name"] == name), None)
    zvars = {}
    if raw and raw.get("language") == "zpl":
        try:
            d = zebra_details(raw)
            sec("Zebra")
            i, st = d["info"], d["status"]
            kv("Modell", i.get("model", "–"))
            kv("Firmware", i.get("firmware", "–"))
            if st:
                kv("Zustand", color("33", ", ".join(st["problems"])) if st["problems"] else color("32", "Bereit"))
            for v in d["vars"]:
                if v["value"] and v["key"] not in ("appl.name",):
                    kv(v["label"], v["value"])
        except Exception as e:
            sec("Zebra")
            kv("Abfrage", color("31", f"nicht möglich: {e}"))
        try:
            with PRINTER_LOCKS[name]:
                with Link(raw, timeout=3) as link:
                    zvars = zebra_getvars(link, [k for k, _ in ZEBRA_NET_VARS])
        except Exception:
            zvars = {}
    if p.get("type") != "system" and p.get("conn") != "usb":
        ip = p["ip"]
        sec("Netzwerk")
        ms = _tcp_ms(ip, int(p.get("port") or 9100))
        kv("Erreichbar", color("32", f"ja – Port {p.get('port')} in {ms:.0f} ms") if ms is not None
           else color("31", f"nein – Port {p.get('port')} antwortet nicht"))
        kv("DNS-Name", ptr_name(ip, wait=2) or "–")
        mac = (zvars.get("interface.network.active.mac_addr") or "").strip() or arp_mac(ip)
        kv("MAC-Adresse", mac or "–")
        for k, label in ZEBRA_NET_VARS[1:5]:
            if zvars.get(k):
                kv(label, zvars[k].strip())
        web = _tcp_ms(ip, 80)
        webs = _tcp_ms(ip, 443)
        kv("Weboberfläche Drucker", (color("1", f"http://{ip}/") + (color("2", "  (erreichbar)") if web is not None
                                                                     else color("33", "  (antwortet nicht)")))
           + (f"  ·  https://{ip}/" if webs is not None else ""))
    sec("Nutzung")
    st = Stats().load(cfg).summary([name])
    row = next((x for x in st["printers"] if x["name"] == name), None)
    if row:
        kv("Etiketten", f"heute {row['today']} · 7 Tage {row['week']} · 30 Tage {row['month']} · gesamt {row['total']}")
    try:
        last = [e for e in last_prints(cfg, 1000) if (e.get("details") or {}).get("printer") == name]
    except SystemExit:
        last = []
    ok_last = next((e for e in last if e["status"] == "SUCCESS"), None)
    if ok_last:
        station, ip, src = _endpoint_of(ok_last)
        kv("Letzter Druck", f"{_when(ok_last['created_at'])} von {station or ip or src}")
    else:
        kv("Letzter Druck", "– (im Protokoll keiner gefunden)")
    err = next((e for e in last if e["status"] == "ERROR"), None)
    if err:
        kv("Letzter Fehler", f"{_when(err['created_at'])}: {(err.get('details') or {}).get('error', '')[:70]}")
    top = Stats().load(cfg).clients_summary(printer=name, days=30, cfg=cfg)[:5]
    if top:
        kv("Wer druckt (30 Tage)", "")
        for c in top:
            who = c["station"] or c["host"] or c["ip"] or c["key"]
            print(f"    {who[:28]:<28} {c['ip']:<16} {c['labels_period']:>6} Etiketten  {color('2', c['browser'])}")
    o = ODOMETER.get(name) or (read_odometer(raw) if raw and raw.get("language") == "zpl" and zvars else None)
    if o:
        sec("Zähler")
        kv("Druckkopf", f"{_fmt_len(o['head_new_cm'])} · seit Reinigung {_fmt_len(o['head_clean_cm'])} · gesamt {_fmt_len(o['total_cm'])}")
    print(color("2", f"\n  Weitere Befehle: printer ping {name} · printer test {name} · zebra calibrate {name} · last --printer {name}\n"))


# --------------------------------------------------------------------------
# Letzte Drucke
# --------------------------------------------------------------------------

def cmd_last(cfg, args):
    entries = last_prints(cfg, 1000)
    if args.printer:
        entries = [e for e in entries if (e.get("details") or {}).get("printer", "").lower() == args.printer.lower()]
    if args.client:
        entries = [e for e in entries if args.client in " ".join(_endpoint_of(e))]
    if args.errors:
        entries = [e for e in entries if e["status"] == "ERROR"]
    if not entries:
        print("Keine Druckaufträge im Protokoll" + (" für diesen Filter." if (args.printer or args.client or args.errors) else "."))
        return
    hosts = {k: (v.get("host") or "").split(".")[0] for k, v in Stats().load(cfg).data.get("clients", {}).items()}
    okk = next((e for e in entries if e["status"] == "SUCCESS"), None)
    if okk:
        d = okk.get("details") or {}
        station, ip, src = _endpoint_of(okk)
        print(color("1", "Letzter Druck: ") + f"{_when(okk['created_at'])}  →  {d.get('printer', '?')}"
              + color("2", f"  von {station or ip or src}" + (f" ({ip})" if station and ip else "")))
    if not (args.printer or args.client or args.errors):
        names = [p["name"] for p in all_printers(cfg, check=False)]
        if names:
            print(color("2", "\n  Pro Drucker zuletzt erfolgreich:"))
            for n in names:
                e = next((x for x in entries if x["status"] == "SUCCESS" and (x.get("details") or {}).get("printer") == n), None)
                print(f"    {n[:24]:<24} {(_when(e['created_at']) if e else color('2', 'noch nie / nicht im Protokoll'))}")
    print()
    print(f"  {'Zeit':<20}{'':3}{'Drucker':<20}{'Endpunkt':<26}{'Art':<9}Info")
    for e in entries[:args.n]:
        d = e.get("details") or {}
        station, ip, src = _endpoint_of(e)
        who = (station + (f" ({ip})" if ip else "")) if station else \
            ((f"{hosts[ip]} ({ip})" if hosts.get(ip) else ip) if ip else src)
        icon = color("31", "✗") if e["status"] == "ERROR" else (color("33", "⏳") if d.get("state") == "queued" else color("32", "✓"))
        info = d.get("error") or d.get("warning") or (
            (f"{d['labels']} Seite(n)" if d.get("unit") == "pages" else f"{d['labels']} Etikett(en)") if d.get("labels") else "")
        if d.get("user"):
            info = f"[{d['user']}] " + info
        print(f"  {e['created_at'].replace('T', ' '):<20} {icon} {str(d.get('printer') or '–')[:19]:<20}{who[:25]:<26}"
              f"{(str(d.get('format') or '') + '×' + str(d.get('copies') or 1)):<9}{color('2', str(info)[:60])}")
    if len(entries) > args.n:
        print(color("2", f"\n  … {len(entries) - args.n} ältere – mehr mit: linprint last -n 100"))


# --------------------------------------------------------------------------
# Analyse: meistgenutzte Drucker, Endpunkte, Browser, Stosszeiten
# --------------------------------------------------------------------------

def load_stats_live(cfg):
    try:
        internal_call(cfg, "/internal/stats")  # laufender Dienst schreibt den aktuellen Stand
    except PrintError:
        pass
    return Stats().load(cfg)


def _hbar(v, mx, width=22):
    n = round(v / mx * width) if mx else 0
    return color("38;5;37", "█" * n) + color("2", "░" * (width - n))


def cmd_top(cfg, args):
    st = load_stats_live(cfg)
    days = max(1, args.days)
    today = datetime.date.today()
    keep = {(today - datetime.timedelta(days=i)).isoformat() for i in range(days)}
    per_printer = collections.Counter()
    for d, per in st.data["days"].items():
        if d in keep:
            for n, v in per.items():
                if not args.printer or n == args.printer:
                    per_printer[n] += v.get("labels", 0)
    total = sum(per_printer.values())
    print(color("1", f"Analyse – letzte {days} Tage") + color("2", f"   {total} Etiketten") +
          (color("2", f"  ·  nur {args.printer}") if args.printer else ""))
    if not total:
        print("\n  In diesem Zeitraum wurde nichts gedruckt.")
        return
    print(color("1;38;5;37", "\n  Meistgenutzte Drucker"))
    mx = max(per_printer.values())
    for n, v in per_printer.most_common(args.limit):
        print(f"    {n[:22]:<22} {_hbar(v, mx)} {v:>6}  {v * 100 / total:4.0f}%")
    rows = st.clients_summary(printer=args.printer, days=days, cfg=cfg)
    if rows:
        print(color("1;38;5;37", "\n  Endpunkte (wer druckt am meisten)"))
        print(color("2", f"    {'#':<3}{'Arbeitsplatz / PC':<24}{'IP':<16}{'Browser / Programm':<24}{'Etiketten':>9}  Drucker"))
        for i, r in enumerate(rows[:args.limit], 1):
            who = r["station"] or (r["host"].split(".")[0] if r["host"] else "") or r["key"]
            prn = ", ".join(f"{n} {v}" for n, v in sorted(r["printers"].items(), key=lambda kv: -kv[1])[:2])
            user = color("2", f" [{r['user']}]") if r["user"] else ""
            print(f"    {i:<3}{who[:23]:<24}{r['ip'][:15]:<16}{(r['browser'] or '–')[:23]:<24}{r['labels_period']:>9}  "
                  f"{color('2', prn)}{user}")
        groups = {}
        bc = collections.Counter()
        for r in rows:  # Browser: Anteil je PC nach den gezählten Etiketten pro Browser verteilen
            b = r.get("browsers") or {}
            tot = sum(b.values())
            if tot:
                for fam, v in b.items():
                    bc[fam] += round(r["labels_period"] * v / tot)
            else:
                bc[re.sub(r" \d+", "", r["browser"] or "unbekannt")] += r["labels_period"]
        groups["Browser & Programme"] = bc
        for title, keyf in (("Portale (Herkunft der Anfragen)", lambda r: r["origin"] or ""),
                            ("Benutzer (falls mitgeschickt)", lambda r: r["user"] or "")):
            c = collections.Counter()
            for r in rows:
                k = keyf(r)
                if k:
                    c[k] += r["labels_period"]
            groups[title] = c
        for title, c in groups.items():
            if not c:
                continue
            print(color("1;38;5;37", f"\n  {title}"))
            mx = max(c.values())
            for k, v in c.most_common(args.limit):
                print(f"    {k[:34]:<34} {_hbar(v, mx, 16)} {v:>6}")
    act = st.hours_summary(min(days, 90))
    if sum(act["hours"]):
        h = act["hours"]
        mx = max(h)
        blocks = " ▁▂▃▄▅▆▇█"
        print(color("1;38;5;37", "\n  Stosszeiten (Etiketten pro Stunde)"))
        print("    " + "".join(color("38;5;37", blocks[round(v / mx * 8)] * 2) if v else color("2", "··") for v in h))
        print(color("2", "    " + "".join(f"{i:<2}" if i % 3 == 0 else "  " for i in range(24))))
        peak = max(range(24), key=lambda i: h[i])
        print(f"    Spitze: {peak:02d}–{peak + 1:02d} Uhr ({h[peak]} Etiketten)")
        wd = act["weekdays"]
        if sum(wd):
            mxw = max(wd)
            print("    " + "  ".join(f"{n} {_hbar(v, mxw, 6)}" for n, v in zip(("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"), wd)))
    print()


def print_clients(cfg, printer=None, days=30):
    st = load_stats_live(cfg)
    rows = st.clients_summary(printer=printer, days=days, cfg=cfg)
    title = "Etiketten pro Endpunkt" + (f" auf {printer}" if printer else "") + f" (letzte {days} Tage)"
    print(color("1", title + "\n"))
    if not rows:
        print("  Keine Daten – die Auswertung pro Endpunkt gibt es ab LinPrint 1.8.")
        return
    print(color("2", f"  {'Arbeitsplatz':<16}{'IP':<16}{'DNS-Name':<22}{'Browser':<24}{'Heute':>6}{'7 T':>6}{'30 T':>6}{'Ges.':>7}  zuletzt"))
    for r in rows:
        print(f"  {(r['station'] or '–')[:15]:<16}{(r['ip'] or r['key'])[:15]:<16}{(r['host'] or '–')[:21]:<22}"
              f"{(r['browser'] or '–')[:23]:<24}{r['today']:>6}{r['week']:>6}{r['month']:>6}{r['total']:>7}  "
              f"{color('2', r['last'].replace('T', ' ')[5:16])}")
        if not printer and len(r["printers"]) > 1:
            print(color("2", "      " + " · ".join(f"{n}: {v}" for n, v in sorted(r["printers"].items(), key=lambda kv: -kv[1]))))



# --------------------------------------------------------------------------
# Zertifikat
# --------------------------------------------------------------------------

def cert_details(path):
    try:
        d = ssl._ssl._test_decode_cert(path)  # noqa
        der = ssl.PEM_cert_to_DER_cert(_read(path))
    except Exception:
        return None
    exp = datetime.datetime.strptime(d["notAfter"], "%b %d %H:%M:%S %Y %Z")
    start = datetime.datetime.strptime(d["notBefore"], "%b %d %H:%M:%S %Y %Z")
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    flat = lambda seq: ", ".join(f"{k}={v}" for rdn in seq for k, v in rdn)
    fp = hashlib.sha256(der).hexdigest().upper()
    return {"subject": flat(d.get("subject", ())), "issuer": flat(d.get("issuer", ())), "start": start, "expires": exp,
            "days_left": (exp - now).days, "san": [v for _, v in d.get("subjectAltName", ())],
            "fingerprint": ":".join(fp[i:i + 2] for i in range(0, len(fp), 2)), "self_signed": d.get("subject") == d.get("issuer")}


def cert_missing_names(cfg):
    info = cert_details(cfg.cert_file)
    if not info:
        return []
    have = {s.lower() for s in info["san"]}
    host = socket.gethostname().lower()
    want = [host, f"{host}.local"] + [ip for ip in local_ips() if not ip.startswith(("127.", "fe80")) and ip != "::1"]
    return [w for w in want if w.lower() not in have]


def _served_fingerprint(cfg):
    if not cfg.getbool("network", "https_enabled"):
        return None
    try:
        ctx = ssl._create_unverified_context()
        with socket.create_connection(("127.0.0.1", cfg.getint("network", "web_port_https")), timeout=2) as s:
            with ctx.wrap_socket(s) as t:
                der = t.getpeercert(binary_form=True)
        fp = hashlib.sha256(der).hexdigest().upper()
        return ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))
    except OSError:
        return None


TRUST_HINTS = [
    ("Windows · Edge/Chrome", "Zertifikat doppelklicken → Installieren → Lokaler Computer → „Vertrauenswürdige "
                              "Stammzertifizierungsstellen“ (viele PCs: per Gruppenrichtlinie verteilen)"),
    ("Firefox", "nutzt die Windows-/macOS-Zertifikate, wenn security.enterprise_roots.enabled = true; "
                "sonst Einstellungen → Zertifikate → Zertifizierungsstellen → Importieren"),
    ("macOS · Safari", "Doppelklick → Schlüsselbund „System“ → Zertifikat öffnen → Vertrauen: „Immer vertrauen“"),
    ("iPhone/iPad", "Profil installieren, dann Einstellungen → Allgemein → Info → Zertifikatsvertrauen einschalten"),
]


def cmd_cert(cfg, args, quiet=False):
    action = getattr(args, "action", None)
    if action is None:
        legacy = quiet or getattr(args, "trust", False) or getattr(args, "san", None) or getattr(args, "days", 3650) != 3650
        action = "renew" if legacy else "status"
    explicit = getattr(args, "action", None) == "renew"
    if explicit:
        need_root("cert renew")
        if cert_details(cfg.cert_file) and not getattr(args, "yes", False) and sys.stdin.isatty():
            warn("Ein neues Zertifikat bedeutet: alle Browser/PCs müssen ihm erneut vertrauen (Import wiederholen).")
            if not ask_yes("Neues Zertifikat erstellen?", True):
                raise SystemExit("Abgebrochen.")
    if action == "renew":
        ensure_layout(cfg)
        sans = generate_cert(cfg, getattr(args, "days", 3650), getattr(args, "san", None) or [])
        if not quiet:
            print(f"Zertifikat erzeugt: {cfg.cert_file}\n  Adressen: {', '.join(sans)}")
        if getattr(args, "trust", False) or explicit:
            d = trust_cert(cfg.cert_file) if is_root() else None
            if not quiet:
                print(f"Im System-Trust-Store eingetragen ({d})." if d else "System-Trust-Store: nicht eingetragen (sudo nötig).")
        _, ac = service_state()
        if ac == "active" and is_root():
            systemctl("restart", "linprint")
        return
    if action == "ca":
        need_root("cert ca")
        print(color("1", "\n  Eigene Zertifizierungsstelle"))
        print("     · Ein Stammzertifikat, das nur für dieses Gerät gilt (Name Constraints), wird erstellt bzw. verwendet.")
        print("     · Die PCs müssen das Stammzertifikat EINMAL eintragen – danach erneuert LinPrint selbst, ohne neuen Import.")
        print(color("33", "     · Bis dahin melden die Browser eine Zertifikatswarnung (auch wenn das alte Zertifikat schon eingetragen war)."))
        if not getattr(args, "yes", False) and not ask_confirm("  Umstellen?"):
            raise SystemExit("Abgebrochen – nichts verändert.")
        sans = ca_enable(cfg, actor())
        ok("Umgestellt – Serverzertifikat für " + ", ".join(sans))
        action = "share"
        if service_state()[1] == "active":
            systemctl("restart", "linprint")
    if action == "self":
        need_root("cert self")
        if not getattr(args, "yes", False) and not ask_confirm("  Zurück auf das bisherige (selbst signierte) Zertifikat?"):
            raise SystemExit("Abgebrochen – nichts verändert.")
        ca_disable(cfg, actor())
        ok("Bisheriges Zertifikat wieder aktiv")
        if service_state()[1] == "active":
            systemctl("restart", "linprint")
        return
    if action == "share":
        d = cert_distribution(cfg)
        print(color("1", f"\n  Zertifikat verteilen ({'eigene Zertifizierungsstelle' if d['mode'] == 'ca' else 'selbst signiert'})\n"))
        for k, v in (("Seite für PCs", d["page"]), ("Datei", d["file"]), ("SHA-256", d["fingerprint"]),
                     ("Ohne Admin", d["ps_user"]), ("Alle Benutzer", d["certutil"] + "   (als Administrator)"),
                     ("RMM (PowerShell)", d["rmm"]), ("GPO", d["gpo"]), ("macOS", d["mac"]),
                     ("Debian/Ubuntu", d["linux_deb"]), ("Fedora/RHEL", d["linux_rpm"]), ("openSUSE/SLES", d["linux_suse"]),
                     ("Chrome/Firefox Linux", d["nss"]), ("Fingerabdruck", d["verify"])):
            print(f"  {color('38;5;110', (k + ':').ljust(18))} {v}")
        print()
        return
    if action == "trust":
        need_root("cert trust")
        d = trust_cert(cfg.cert_file)
        print(f"Im System-Trust-Store eingetragen ({d})." if d else "Kein unterstützter Trust-Store gefunden.")
        return
    if action == "export":
        out = getattr(args, "out", None)
        if out:
            shutil.copy(cfg.cert_file, out)
            ok(f"Zertifikat kopiert nach {out} (ohne privaten Schlüssel)")
        else:
            sys.stdout.write(_read(cfg.cert_file))
        return
    tls = []
    try:
        tls = internal_call(cfg, "/internal/tls")["clients"]
    except PrintError:
        pass
    if action == "clients":
        return _print_tls_clients(tls, True)
    info = cert_details(cfg.cert_file)
    print(color("1", "HTTPS-Zertifikat\n"))
    if not info:
        fail(f"Kein gültiges Zertifikat in {cfg.cert_file} – erstellen: sudo linprint cert renew")
        return
    kv = lambda k, v: print(f"  {color('38;5;110', (k + ':').ljust(15))} {v}")
    dl = info["days_left"]
    kv("Datei", cfg.cert_file)
    kv("Ausgestellt für", info["subject"])
    kv("Aussteller", info["issuer"] + (color("2", "  (selbst signiert)") if info["self_signed"] else ""))
    kv("Gültig", f"{info['start']:%d.%m.%Y} – {info['expires']:%d.%m.%Y}  " +
       (color("32", f"noch {dl} Tage") if dl > 60 else color("33", f"noch {dl} Tage") if dl > 0 else color("31", "ABGELAUFEN")))
    kv("Adressen (SAN)", ", ".join(info["san"]))
    kv("SHA-256", info["fingerprint"])
    missing = cert_missing_names(cfg)
    print()
    if missing:
        warn("Nicht im Zertifikat: " + ", ".join(missing) + " – Browser melden einen Fehler bei diesen Adressen. "
             "Neu erstellen: sudo linprint cert renew")
    else:
        ok("Hostname und alle IP-Adressen sind enthalten")
    sys_copy = "/usr/local/share/ca-certificates/linprint.crt"
    if os.path.exists(sys_copy):
        (ok if _read(sys_copy).strip() == _read(cfg.cert_file).strip() else warn)(
            "Im System-Trust-Store des Geräts eingetragen" if _read(sys_copy).strip() == _read(cfg.cert_file).strip()
            else "System-Trust-Store enthält ein ALTES LinPrint-Zertifikat – sudo linprint cert trust")
    served = _served_fingerprint(cfg)
    if served:
        (ok if served == info["fingerprint"] else warn)("Der Dienst verwendet dieses Zertifikat" if served == info["fingerprint"]
                                                       else "Der Dienst verwendet noch ein anderes Zertifikat – sudo systemctl restart linprint")
    _print_tls_clients(tls, False)
    ip = primary_ip()
    print(color("1;38;5;37", "\n  Zertifikat auf PCs importieren"))
    print(f"    Download: {color('1', f'http://{ip}:' + cfg.get('network', 'web_port_http') + '/linprint.crt')}"
          + (color("2", "  (oder https://…:" + cfg.get("network", "web_port_https") + "/linprint.crt)") if cfg.getbool("network", "https_enabled") else ""))
    for k, v in TRUST_HINTS:
        print(f"    {color('1', k + ':')} {color('2', v)}")
    print()


def _print_tls_clients(tls, full):
    print(color("1;38;5;37", "\n  Browser/PCs (seit Dienststart)"))
    if not tls:
        print(color("2", "    Noch keine HTTPS-Verbindungen gesehen (oder der Dienst läuft nicht)."))
        return
    labels = {"trusted": color("32", "✓ vertraut"), "accepted_after_warning": color("33", "! Warnung weggeklickt"),
              "rejected": color("31", "✗ abgelehnt")}
    for c in tls if full else tls[:12]:
        who = c["station"] or (c["host"].split(".")[0] if c["host"] else "")
        extra = f"  {c['reason']}, zuletzt {c['fail'][11:16]}" if c["state"] != "trusted" and c["reason"] else ""
        print(f"    {c['ip']:<16}{who[:18]:<19}{(c['browser'] or '–')[:22]:<23}{labels[c['state']]}{color('2', extra)}")
    if any(c["state"] != "trusted" for c in tls):
        print(color("2", "    „Warnung weggeklickt“: der Browser druckt, vertraut dem Zertifikat aber nicht dauerhaft – "
                         "Zertifikat importieren."))



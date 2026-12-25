# --------------------------------------------------------------------------
# Gehärteter Modus und Sicherheitscheck
# --------------------------------------------------------------------------

def is_hardened(cfg):
    return cfg.getbool("security", "hardened")


def web_console_on(cfg):
    return cfg.getbool("security", "web_console") and not is_hardened(cfg)


def hardened_plan(cfg):
    """Was der gehärtete Modus umstellt (für das Bestätigungsfenster)."""
    plan = []
    if cfg.getbool("network", "http_enabled") and cfg.getbool("network", "https_enabled"):
        plan.append(("network", "http_enabled", "false", "Nur HTTPS (HTTP-Ports schliessen)"))
    if cfg.getbool("security", "web_console"):
        plan.append(("security", "web_console", "false", "Web-Konsole aus"))
    if cfg.getbool("general", "status_actions"):
        plan.append(("general", "status_actions", "false", "Keine Aktionen auf der Statusseite ohne Login"))
    if not cfg.get("security", "api_allow"):
        nets = ", ".join(str(n[1]) for n in local_networks()) or ""
        if nets:
            plan.append(("security", "api_allow", nets, f"Druck-API nur aus dem Praxisnetz ({nets})"))
    return plan


def set_hardened(cfg, on):
    changes = []
    if on:
        for sec, key, val, label in hardened_plan(cfg):
            cfg.set(sec, key, val)
            changes.append(label)
    cfg.set("security", "hardened", "true" if on else "false")
    cfg.save()
    return changes


def security_checks(cfg):
    """Sicherheitscheck: [{key, level ok/warn/info, title, detail, fix}] – fix = Aktion in der Weboberfläche/Shell."""
    out = []

    def add(key, level, title, detail="", fix=""):
        out.append({"key": key, "level": level, "title": title, "detail": detail, "fix": fix})
    add("login", "ok" if cfg.get("security", "web_password_hash") else "warn", "Admin-Konto mit Passwort",
        "" if cfg.get("security", "web_password_hash") else "Kein Passwort gesetzt", "sudo linprint passwd")
    t_on = tfa_enabled(cfg)   # 2.0.8 (Punkt 82)
    add("2fa", "ok" if t_on else "warn", "Zwei-Faktor-Anmeldung (2FA)",
        ("aktiv" + (" · Pflicht" if tfa_required(cfg) else "")) if t_on else "Admin-Konto ohne 2FA – einrichten unter Konto → Zwei-Faktor-Anmeldung",
        "" if t_on else "tfa")
    if users_on(cfg):   # 2.1.6
        no = [u["user"] for u in users_list(cfg) if u["role"] == "admin" and not u["main"] and not u["locked"] and not u["tfa"]]
        if no:
            add("users_2fa", "warn", "Weitere Administratoren ohne 2FA", ", ".join(no))
    https_only = cfg.getbool("network", "https_enabled") and not cfg.getbool("network", "http_enabled")
    add("https", "ok" if https_only else "warn", "Nur HTTPS", "" if https_only else "HTTP-Ports sind offen", "security:https_only")
    allow = cfg.get("security", "api_allow")
    add("api_allow", "ok" if allow else "warn", "Druck-API nur für das Praxisnetz", allow or "jedes Gerät im Netz darf drucken", "security:api_allow")
    add("console", "ok" if not web_console_on(cfg) else "info", "Web-Konsole",
        "aus" if not web_console_on(cfg) else "ein – nur LinPrint-Befehle, Passwort beim Öffnen", "feature:web_console")
    add("status_actions", "ok" if not cfg.getbool("general", "status_actions") else "info", "Aktionen auf der Statusseite ohne Login",
        "aus" if not cfg.getbool("general", "status_actions") else "Testetikett/Fortsetzen ohne Anmeldung möglich", "feature:status_actions")
    ci = cert_info(cfg.cert_file) if os.path.exists(cfg.cert_file) else None
    add("cert", "ok" if ci and ci["days_left"] > 30 else "warn", "HTTPS-Zertifikat",
        f"gültig bis {ci['expires']:%d.%m.%Y}" if ci else "fehlt", "cert")
    add("ca", "ok" if cert_mode(cfg) == "ca" else "info", "Eigene Zertifizierungsstelle",
        "aktiv – nur für dieses Gerät gültig" if cert_mode(cfg) == "ca" else "noch selbst signiertes Zertifikat", "cert:ca")
    add("update", "ok" if cfg.getbool("update", "check") else "info", "Automatische Update-Prüfung",
        "ein" if cfg.getbool("update", "check") else "aus", "feature:update_check")
    add("hardened", "ok" if is_hardened(cfg) else "info", "Gehärteter Modus", "ein" if is_hardened(cfg) else "aus", "hardened")
    lna = lna_check(cfg)
    if lna["origins"] and lna["affected_pcs"]:
        add("lna", "info", "Browser: Zugriff aufs lokale Netzwerk",
            f"{lna['affected_pcs']} PC(s) mit Chrome/Edge ≥ {LNA_CHROME} – Portal {lna['origins'][0]} braucht die Erlaubnis "
            f"(einmal „Zulassen“ oder Richtlinie {lna['policy']})", "lna")
    if not cfg.getbool("security", "dhcp_ack"):
        dh = ip_is_dhcp()
        if dh:
            add("dhcp", "info", "IP-Adresse kommt per DHCP",
                f"{primary_ip()} im Router fest reservieren, sonst ändert sich die Adresse und die PCs finden LinPrint nicht mehr", "dhcp_ack")
    return out


def ip_is_dhcp():
    """True, wenn die Haupt-IP per DHCP bezogen ist (NetworkManager/dhcpcd/networkd)."""
    try:
        r = subprocess.run(["ip", "-4", "addr", "show"], capture_output=True, text=True, timeout=5)
        ip = primary_ip()
        for line in r.stdout.splitlines():
            if f"inet {ip}/" in line:
                return "dynamic" in line
    except (OSError, subprocess.SubprocessError):
        pass
    return False


LNA_CHROME = 142   # ab dieser Version fragen Chrome/Edge „Geräte im lokalen Netzwerk suchen“


def lna_check(cfg):
    """Browser-Prüfung „Lokaler Netzwerkzugriff“: Portale im Internet, die LinPrint im Praxisnetz aufrufen, brauchen ab
    Chrome/Edge 142 eine Erlaubnis – einmal pro Browser oder per Richtlinie für alle PCs."""
    origins = []
    for o in recent_origins():
        host = urlparse(o["origin"]).hostname or ""
        try:
            private = ipaddress.ip_address(socket.gethostbyname(host)).is_private if host else True
        except (OSError, ValueError):
            private = False
        if host and not private and o["origin"] not in origins:
            origins.append(o["origin"])
    browsers, affected = {}, 0
    with PCS_LOCK:
        pcs = list(load_pcs(cfg).values())
    for p in pcs:
        m = re.match(r"(Chrome|Edge) (\d+)", p.get("browser", ""))
        if m:
            browsers[p["browser"]] = browsers.get(p["browser"], 0) + 1
            if int(m.group(2)) >= LNA_CHROME:
                affected += 1
    lines = [f"{i}={o}" for i, o in enumerate(origins or ["https://portal.example.ch"], 1)]
    reg = ("Windows Registry Editor Version 5.00\r\n\r\n"
           "[HKEY_LOCAL_MACHINE\\SOFTWARE\\Policies\\Google\\Chrome\\LocalNetworkAccessAllowedForUrls]\r\n"
           + "".join(f'"{l.split("=", 1)[0]}"="{l.split("=", 1)[1]}"\r\n' for l in lines) +
           "\r\n[HKEY_LOCAL_MACHINE\\SOFTWARE\\Policies\\Microsoft\\Edge\\LocalNetworkAccessAllowedForUrls]\r\n"
           + "".join(f'"{l.split("=", 1)[0]}"="{l.split("=", 1)[1]}"\r\n' for l in lines))
    return {"origins": origins, "affected_pcs": affected, "browsers": browsers, "min_version": LNA_CHROME,
            "policy": "LocalNetworkAccessAllowedForUrls", "reg": reg}


def cmd_security(cfg, args):
    a = args.action
    if a in ("check", "status"):
        sym = {"ok": color("32", "✓"), "warn": color("33", "!"), "info": color("38;5;110", "i")}
        print(color("1", "Sicherheitscheck\n"))
        for c in security_checks(cfg):
            print(f"  {sym[c['level']]} {c['title']:<42} {color('2', c['detail'])}")
        return
    need_root(f"security {a}")
    if a == "harden":
        plan = hardened_plan(cfg)
        print(color("1", "\n  Gehärteter Modus – folgende Einstellungen werden umgestellt:"))
        for _, _, _, lab in plan or [("", "", "", "nichts – alles schon sicher eingestellt")]:
            print(f"     · {lab}")
        if not args.yes and not ask_confirm("  Übernehmen?"):
            raise SystemExit("Abgebrochen – nichts verändert.")
        set_hardened(cfg, True)
        ok("Gehärteter Modus: Ein")
    elif a == "unharden":
        set_hardened(cfg, False)
        ok("Gehärteter Modus: Aus (einzelne Einstellungen bleiben, wie sie sind)")
    elif a == "dhcp-ok":
        cfg.set("security", "dhcp_ack", "true")
        cfg.save()
        ok("DHCP-Hinweis wird nicht mehr angezeigt")
    log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"security": a, "via": "shell"})
    if service_state()[1] == "active":
        systemctl("restart", "linprint")



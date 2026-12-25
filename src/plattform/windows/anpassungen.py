# --------------------------------------------------------------------------
# Windows (2.1.4): Anpassungen. Diese Datei kommt ganz am Schluss (cli/main.py) und ersetzt einzelne Funktionen des
# gemeinsamen Codes – so bleibt die Linux-Datei (Raspberry Pi) unverändert.
# --------------------------------------------------------------------------
IN_SERVICE = os.name == "nt" and bool(os.environ.get("INVOCATION_ID")) and not os.environ.get("LINPRINT_CONSOLE")


def _cached(fn, seconds):
    """Ergebnis einige Sekunden merken – PowerShell-Aufrufe dauern unter Windows ca. 1 s."""
    box, lock = {"t": 0.0, "v": None}, threading.Lock()

    def wrap():
        with lock:
            if not box["t"] or time.time() - box["t"] > seconds:
                box["v"], box["t"] = fn(), time.time()
            return box["v"]
    wrap.__doc__, wrap.fresh = fn.__doc__, lambda: box.update(t=0.0)
    return wrap


local_networks = _cached(local_networks, 60)
net_interfaces = _cached(net_interfaces, 60)
default_route = _cached(default_route, 60)
dns_servers = _cached(dns_servers, 60)


# --- Programme starten: kein schwarzes Fenster, „ping“ mit den Windows-Optionen ---------------------------
class _WinPopen(subprocess.Popen):
    def __init__(self, args, *a, **kw):
        if isinstance(args, (list, tuple)) and args:
            args = list(args)
            if os.path.basename(str(args[0])).lower() in ("ping", "ping.exe"):
                out, i = [args[0]], 1
                while i < len(args):
                    if args[i] == "-c":
                        out += ["-n", args[i + 1]]
                        i += 2
                    elif args[i] == "-W":
                        out += ["-w", str(int(float(args[i + 1]) * 1000))]
                        i += 2
                    else:
                        out.append(args[i])
                        i += 1
                args = out
        if IN_SERVICE or kw.get("stdout") is not None:
            kw["creationflags"] = kw.get("creationflags", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        super().__init__(args, *a, **kw)


if os.name == "nt":
    subprocess.Popen = _WinPopen


# --- Systemangaben: der gemeinsame Code liest /proc und /etc – hier die gleichen Angaben aus Windows ------
def _win_mem():
    import ctypes

    class MEM(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                   [(n, ctypes.c_ulonglong) for n in ("total", "avail", "tp", "ap", "tv", "av", "ax")]
    m = MEM()
    m.len = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.total // 1024, m.avail // 1024


def _win_uptime():
    import ctypes
    f = ctypes.windll.kernel32.GetTickCount64
    f.restype = ctypes.c_ulonglong
    return f() / 1000.0


def _win_arp():
    r = _run(["arp", "-a"], timeout=10)
    pairs = re.findall(rb"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})", r.stdout)
    return {ip.decode(): mac.decode().replace("-", ":").lower() for ip, mac in pairs}


_win_arp = _cached(_win_arp, 5)
_linux_read = _read


def _read(path, default=""):
    p = str(path)
    if not p.startswith(("/proc/", "/sys/", "/etc/")):
        return _linux_read(path, default)
    try:
        if p == "/proc/net/arp":
            return "IP\n" + "\n".join(f"{ip} 0x1 0x2 {mac} * eth" for ip, mac in _win_arp().items())
        if p == "/proc/net/route":
            iface, gw = default_route()
            if not gw:
                return default
            return "Iface\n" + f"{iface.replace(' ', '_') or 'LAN'} 00000000 {struct.unpack('<L', socket.inet_aton(gw))[0]:08X}"
        if p == "/proc/meminfo":
            total, avail = _win_mem()
            return f"MemTotal: {total} kB\nMemAvailable: {avail} kB"
        if p == "/proc/uptime":
            return f"{_win_uptime():.0f} 0"
        if p == "/etc/os-release":
            return f'PRETTY_NAME="{os_info()["pretty"]}"'
        if p == "/etc/resolv.conf":
            return "\n".join(f"nameserver {d}" for d in dns_servers())
        if p.startswith("/sys/class/net/") and p.endswith("/address"):
            name = p.split("/")[4]
            return next((e["mac"] for e in net_interfaces() if e["name"].replace(" ", "_") == name), default)
    except Exception as e:
        log.debug("Systemangabe %s: %s", p, e)
    return default


def os_info():
    """Windows 10/11/Server richtig benennen (Windows 11 meldet sich intern als Version 10)."""
    name, disp, build = "Windows", "", 0
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
            get = lambda n: str(winreg.QueryValueEx(k, n)[0])
            build = int(get("CurrentBuildNumber"))
            name = get("ProductName")
            try:
                disp = get("DisplayVersion")
            except OSError:
                pass
        if build >= 22000 and "Server" not in name:
            name = name.replace("Windows 10", "Windows 11")
    except (ImportError, OSError, ValueError):
        pass
    return {"id": "windows", "name": name, "family": "windows", "version": disp, "pretty": f"{name} {disp} (Build {build})".replace("  ", " "),
            "codename": "", "hardware": platform.machine(), "pi": False, "apt": False}


def ip_is_dhcp():
    ip = primary_ip()
    return any(a["ip"] == ip and a["dhcp"] for e in net_interfaces() for a in e["addrs"])


def content_tmpdir():
    """Umwandlung von Druckinhalten: eigener Ordner, den nur SYSTEM und Administratoren lesen dürfen."""
    d = os.path.join(SERVE_CFG[0].root if SERVE_CFG[0] else DEFAULT_ROOT, "tmp")
    try:
        os.makedirs(d, exist_ok=True)
        return d
    except OSError:
        return None


def trust_cert(path):
    """Zertifikat auf diesem PC als vertrauenswürdig eintragen."""
    r = _run(["certutil.exe", "-f", "-addstore", "Root", path], timeout=60)
    return "Windows-Zertifikatspeicher" if r.returncode == 0 else None


# --- Ports: unter Windows würde SO_REUSEADDR zwei Programme auf demselben Port erlauben --------------------
Server.allow_reuse_address = False
_linux_make_server = make_server


def make_server(bind, port, handler):
    try:
        return _linux_make_server(bind, port, handler)
    except OSError as e:
        if getattr(e, "winerror", None) in (10048, 10013):   # belegt bzw. von einem anderen Programm exklusiv benutzt
            raise OSError(98, f"Port {port} ist belegt") from None
        if getattr(e, "winerror", None) in (10047, 10049) and ":" in bind:
            return _linux_make_server("0.0.0.0", port, handler)   # IPv6 ausgeschaltet
        raise


# --- Web-Konsole: Befehl samt Unterprogrammen beenden ------------------------------------------------------
def _console_kill(self, jid):
    job = self.jobs.get(jid)
    if job and not job["done"]:
        _run(["taskkill", "/PID", str(job["proc"].pid), "/T", "/F"], timeout=15)


Console._kill = _console_kill


# --- Update: Windows holt linprint-windows.py aus dem Release, nie die Datei für den Raspberry Pi ----------
_linux_http_get = _http_get


NO_WINDOWS_RELEASE = "Für Windows gibt es im Kanal „Stabil“ noch keine Version. Vorabversionen für Windows kommen über den Kanal „Test“."


def _http_get(url, limit=10 * 1024 * 1024, accept="*/*"):
    """GitHub-Antworten auf die Windows-Dateien reduzieren. Releases ohne Windows-Datei (nur Raspberry Pi) zählen
    nicht: „latest“ ist deshalb das neueste stabile Release mit Windows-Datei, sonst 404 wie „kein Release“."""
    if "api.github.com" not in url or "/releases" not in url:
        return _linux_http_get(url, limit, accept)
    latest = url.endswith("/releases/latest")
    js = json.loads(_linux_http_get(url[:-len("/latest")] + "?per_page=40" if latest else url, limit, accept))
    rels = []
    for rel in js if isinstance(js, list) else [js]:
        a = [dict(a, name=a["name"].replace("linprint-windows.py", "linprint.py")) for a in rel.get("assets", [])
             if str(a.get("name", "")).startswith("linprint-windows.py")]
        if a:
            rels.append(dict(rel, assets=a))
    if latest:
        rels = [r for r in rels if not r.get("draft") and not r.get("prerelease")]
        if not rels:
            raise urllib.error.HTTPError(url, 404, "kein Release für Windows", None, None)
        return json.dumps(max(rels, key=lambda r: _vtuple((r.get("tag_name") or "").lstrip("vV")))).encode("utf-8")
    return json.dumps(rels).encode("utf-8")


_linux_check_update = check_update


def check_update(cfg):
    """2.1.5 (Punkt 29): verständlich sagen, wenn es im stabilen Kanal noch nichts für Windows gibt."""
    u = _linux_check_update(cfg)
    u["switch_test"] = bool(update_channel(cfg) != "test" and not u.get("latest") and not u.get("error")
                            and cfg.get("update", "repo", "").strip())
    if u["switch_test"]:
        u["info"] = NO_WINDOWS_RELEASE
    return u


# 2.1.5 (Punkt 31): Das Update in der Weboberfläche ersetzt nur linprint.py. Dienst-Starter, Tray, Hilfsprogramme und
# Python kommen mit der .msi – hier steht, welche .msi diese Version mindestens braucht.
MSI_MIN = "2.1.5"
BACKUP_FILES.append("config/windows-drucker.json")


def msi_outdated():
    """Version der installierten .msi, wenn sie für dieses LinPrint zu alt ist, sonst leer."""
    v = file_version(os.path.join(INSTALL_DIR, "app", "linprint.py"))
    return v if v != "?" and _vtuple(v) < _vtuple(MSI_MIN) else ""


def update_platform_info(cfg):
    old, repo = msi_outdated(), cfg.get("update", "repo", "").strip().strip("/")
    return {"msi": {"installed": old, "url": f"https://github.com/{repo}/releases/tag/v{VERSION}"}} if old and repo else {}


def _msi_notice():
    old = msi_outdated()
    if old:
        NOTICES.add("Neue .msi empfohlen", f"LinPrint {VERSION} läuft, die Hilfsprogramme stammen aber noch aus Version {old}. "
                    "Die neue .msi einfach darüber installieren – Einstellungen bleiben erhalten.", "#upd-card")


# --- Suche (2.1.5, Punkte 34 und 35): Drucker aus Windows zur Auswahl anbieten, nie von selbst übernehmen ------
_linux_discover = discover


def discover(cfg, subnets=None, scan=True, found=None, **kw):
    chosen, office, hosts = set(win_chosen()), [], set()
    for p in win_offer():
        off = p["status"] == "Offline"
        hosts.add(p["host"])
        office.append({"key": "win:" + p["name"], "title": p["name"], "name": p["name"], "model": p["driver"], "host": p["host"], "ip": "",
                       "conn": "windows", "ports": [], "sources": ["Windows"], "uris": {"windows": "winspool://" + p["port"]}, "label": False,
                       "office": office_brand(p["driver"] + " " + p["name"]) or "Windows", "suggest": "windows", "win": p["name"],
                       "note": "nicht verbunden" if off else "", "suggested_name": p["name"],
                       "configured": p["name"] if p["name"] in chosen else ""})

    def fix(e):
        """Zebra über den Windows-Treiber: Anschluss nennen, wenn es nicht USB ist (LPT1: ist oft nur die Vorgabe des Treibers)."""
        port = str(e.get("usb_id", "")).rpartition("|")[2]
        if e.get("conn") == "usb-direct" and e.get("label") and not port.upper().startswith("USB"):
            e["note"] = f"Windows-Anschluss {port} – bei USB in den Druckereigenschaften auf USB001 umstellen"
        return e
    show = lambda e: not (e.get("conn") == "usb-direct" and not e.get("label")) and not (e.get("ip") and e["ip"] in hosts and not e.get("label"))
    if found:
        for e in office:
            found(e)
    res = _linux_discover(cfg, subnets, scan, found=(lambda e: found(fix(e)) if show(e) else None) if found else None, **kw)
    res = [fix(e) for e in res if show(e)]
    return res if kw.get("gentle") else res + office   # Hintergrundsuche: keine Meldung für jeden alten Windows-Drucker


# --- Texte (2.1.5, Punkt 28): Windows kennt kein CUPS und kein sudo ----------------------------------------
_WIN_TEXT = [
    ("LinPrint druckt danach nicht mehr auf Büro-/Dokumentdrucker. CUPS bleibt installiert – die Warteschlangen bleiben erhalten und lassen sich jederzeit wieder einschalten.",
     "LinPrint druckt danach nicht mehr auf Büro-/Dokumentdrucker. Die Drucker bleiben in Windows eingerichtet."),
    ("LinPrint druckt nur auf Etikettendrucker. CUPS ist installiert.", "LinPrint druckt nur auf Etikettendrucker."),
    ("Noch kein Büro-/Dokumentdrucker. HP und Brother werden bei der Suche als Vorschlag angezeigt.",
     "Noch kein Büro-/Dokumentdrucker ausgewählt. Über „Drucker auswählen“ die gewünschten Windows-Drucker markieren."),
    ("Im Netz suchen", "Drucker auswählen"),
    ("{0} ist ein Büro-/Dokumentdrucker. Dafür braucht LinPrint CUPS – unter Drucker → Büro-/Dokumentdrucker einschalten bzw. installieren.",
     "{0} ist ein Büro-/Dokumentdrucker. Zuerst in den Windows-Einstellungen für alle Benutzer einrichten, dann hier nochmals suchen und markieren."),
    ("PDF-Druck braucht einen normalen Drucker (CUPS) – Etikettendrucker drucken keine PDF.",
     "PDF-Druck braucht einen normalen Drucker – Etikettendrucker drucken keine PDF."),
    ("Kein Gerät unter /dev/usb/lp*. Drucker eingeschaltet und per USB verbunden?",
     "Kein USB-Drucker gefunden. Drucker eingeschaltet, per USB verbunden und ZDesigner-Treiber installiert?"),
    ("sudo linprint backup restore /opt/linprint/backups/…", r"linprint backup restore C:\\ProgramData\\LinPrint\\backups\\…"),
    ("Die CUPS-Warteschlange wird gelöscht.", "Der Drucker wird nur aus LinPrint entfernt, in Windows bleibt er eingerichtet."),
    ("CUPS-Drucker '", "Windows-Drucker '"),
    ("CUPS bewahrt Dokumente auf", "Windows bewahrt Dokumente auf"),
    ("Büro-Drucker (CUPS) meldet einen Fehler", "Büro-Drucker meldet einen Fehler"),
    ("Büro-Drucker (CUPS)", "Büro-Drucker (Windows)"), ("Büro-/Dokumentdrucker (CUPS)", "Büro-/Dokumentdrucker (Windows)"),
    ("Büro (CUPS)", "Büro (Windows)"), ("Büro · CUPS", "Büro · Windows"), ("USB (CUPS)", "USB"),
    ("benötigt root-Rechte", "braucht Administratorrechte"), ("braucht Root-Rechte", "braucht Administratorrechte"),
    ("mit sudo ausführen", "als Administrator ausführen"), ("sudo linprint", "linprint"),
]


def win_text(t):
    for a, b in _WIN_TEXT:
        t = t.replace(a, b)
    return t


# Eigene Übersetzungen für die Sätze, die unter Windows anders lauten
_WIN_I18N = {
    "LinPrint druckt danach nicht mehr auf Büro-/Dokumentdrucker. Die Drucker bleiben in Windows eingerichtet.": (
        "LinPrint will no longer print to office/document printers. The printers stay set up in Windows.",
        "LinPrint n’imprimera plus sur les imprimantes de bureau/documents. Les imprimantes restent configurées dans Windows.",
        "LinPrint non stamperà più su stampanti da ufficio/documenti. Le stampanti restano configurate in Windows."),
    "Büro-/Dokumentdrucker sind ausgeschaltet – LinPrint druckt nur auf Etikettendrucker.": (
        "Office/document printers are off – LinPrint only prints to label printers.",
        "Les imprimantes de bureau/documents sont désactivées – LinPrint n’imprime que sur les imprimantes d’étiquettes.",
        "Le stampanti da ufficio/documenti sono disattivate – LinPrint stampa solo su stampanti per etichette."),
    "Noch kein Büro-/Dokumentdrucker ausgewählt. Über „Drucker auswählen“ die gewünschten Windows-Drucker markieren.": (
        "No office/document printer selected yet. Tick the Windows printers you want via “Select printers”.",
        "Aucune imprimante de bureau/documents sélectionnée. Cochez les imprimantes Windows voulues via « Choisir des imprimantes ».",
        "Nessuna stampante da ufficio/documenti selezionata. Selezionare le stampanti Windows desiderate con «Scegli stampanti»."),
    "Drucker auswählen": ("Select printers", "Choisir des imprimantes", "Scegli stampanti"),
    "Der Drucker wird nur aus LinPrint entfernt, in Windows bleibt er eingerichtet.": (
        "The printer is only removed from LinPrint, it stays set up in Windows.",
        "L’imprimante est retirée de LinPrint uniquement, elle reste configurée dans Windows.",
        "La stampante viene rimossa solo da LinPrint, in Windows resta configurata."),
    "Windows-Anschluss {0} – bei USB in den Druckereigenschaften auf USB001 umstellen": (
        "Windows port {0} – for USB, change it to USB001 in the printer properties",
        "Port Windows {0} – pour l’USB, passez à USB001 dans les propriétés de l’imprimante",
        "Porta Windows {0} – per USB passare a USB001 nelle proprietà della stampante"),
    "In Windows nicht mehr vorhanden": ("No longer present in Windows", "N’existe plus dans Windows", "Non più presente in Windows"),
    "{0} ist ein Büro-/Dokumentdrucker. Zuerst in den Windows-Einstellungen für alle Benutzer einrichten, dann hier nochmals suchen und markieren.": (
        "{0} is an office/document printer. First set it up for all users in the Windows settings, then search again here and tick it.",
        "{0} est une imprimante de bureau/documents. Configurez-la d’abord pour tous les utilisateurs dans les paramètres Windows, puis relancez la recherche ici et cochez-la.",
        "{0} è una stampante da ufficio/documenti. Configurarla prima per tutti gli utenti nelle impostazioni di Windows, poi cercare di nuovo qui e selezionarla."),
    "PDF-Druck braucht einen normalen Drucker – Etikettendrucker drucken keine PDF.": (
        "PDF printing needs a normal printer – label printers do not print PDFs.",
        "L’impression PDF nécessite une imprimante normale – les imprimantes d’étiquettes n’impriment pas les PDF.",
        "La stampa PDF richiede una stampante normale – le stampanti per etichette non stampano PDF."),
    "Kein USB-Drucker gefunden. Drucker eingeschaltet, per USB verbunden und ZDesigner-Treiber installiert?": (
        "No USB printer found. Is it switched on, connected via USB and the ZDesigner driver installed?",
        "Aucune imprimante USB trouvée. Est-elle allumée, connectée en USB et le pilote ZDesigner installé ?",
        "Nessuna stampante USB trovata. È accesa, collegata via USB e con il driver ZDesigner installato?"),
    "Büro-Drucker meldet einen Fehler": ("Office printer reports an error", "L’imprimante de bureau signale une erreur", "La stampante da ufficio segnala un errore"),
    NO_WINDOWS_RELEASE: (
        "There is no Windows version in the “Stable” channel yet. Windows pre-releases come through the “Test” channel.",
        "Il n’y a pas encore de version Windows dans le canal « Stable ». Les préversions Windows arrivent par le canal « Test ».",
        "Nel canale «Stabile» non c’è ancora una versione per Windows. Le versioni preliminari arrivano dal canale «Test»."),
}
for _i, _l in enumerate(("en", "fr", "it")):
    I18N_BUILTIN[_l] = {win_text(k): win_text(v).replace("CUPS", "Windows") for k, v in I18N_BUILTIN.get(_l, {}).items()}
    I18N_BUILTIN[_l].update({k: v[_i] for k, v in _WIN_I18N.items()})


_ABOUT_WIN = "auf einem Windows-PC oder Server."
_WIN_TEXT.append(("auf einem Raspberry Pi, ohne Windows-Druckserver.", _ABOUT_WIN))
_WIN_UI = [   # Knöpfe, die es unter Windows nicht gibt (CUPS installieren/entfernen, Warteschlangen anlegen)
    (r"""<button class="del" onclick="(?:\$\('cf-dlg'\)\.close\(\);)?cupsRemove\(\)">.*?</button>""", ""),
    (r"""<button class="pri" onclick='openAdd\(\{suggest:"cups"\}\)'>.*?</button>""", ""),
    (r"""pgShow\('search-card',true\)">\$\{esc\(T\("Im Netz suchen"\)\)\}""", """startSearch()">${esc(T("Im Netz suchen"))}"""),
    (r"""<div class="hint">\$\{esc\(T\("Wird CUPS gar nicht mehr gebraucht.*?</div>""", ""),
    (r"""<label>(<input type="radio" name="kind" value="cups")""", r"""<label style="display:none">\1"""),
]
for _a, _b in _WIN_UI:
    WEB_UI, _n = re.subn(_a, _b, WEB_UI)
    if not _n:
        log.debug("Windows-Anpassung ohne Treffer: %s", _a)
for _k, _v in list(globals().items()):   # alle festen Seiten und Texte (Anmeldung, Zertifikat, Info …)
    if isinstance(_v, str) and _k.isupper() and _k not in ("GUARD_SRC", "NO_WINDOWS_RELEASE"):
        globals()[_k] = win_text(_v)
FEATURES[:] = [tuple(win_text(x) if isinstance(x, str) else x for x in f) for f in FEATURES]
FEATURE_KEYS.update({f[0]: f for f in FEATURES})
for _k, _v in list(CONFIG_DOCS.items()):
    CONFIG_DOCS[_k] = tuple(win_text(x).replace("über CUPS", "von Windows") if isinstance(x, str) else x for x in _v)
PrintError.__str__ = lambda self: win_text(Exception.__str__(self))
_linux_security_checks = security_checks


def security_checks(cfg):
    return [{k: win_text(v) if isinstance(v, str) else v for k, v in c.items()} for c in _linux_security_checks(cfg)]


def sudo_hint():
    return ""


def print(*args, **kw):   # noqa: A001 – Ausgaben in der Eingabeaufforderung ohne „sudo“ und „CUPS“
    import builtins
    builtins.print(*(win_text(a) if isinstance(a, str) else a for a in args), **kw)


_argparse_help = argparse.ArgumentParser.format_help
argparse.ArgumentParser.format_help = lambda self: win_text(_argparse_help(self))
_linux_main = main


def main(*args, **kw):
    try:
        return _linux_main(*args, **kw)
    except SystemExit as e:
        if isinstance(e.code, str):
            raise SystemExit(win_text(e.code)) from None
        raise


# Solange Windows eine Vorschau ist, gibt es neue Versionen nur im Kanal „Test“ (nur Vorgabe für neue Installationen)
DEFAULTS["update"]["channel"] = "test"


# --- Erster Start und jeder Dienststart -------------------------------------------------------------------
def _registry_publish(cfg):
    """Adresse und Schalter für das Tray-Symbol; angezeigte Version unter „Apps“ nach einem Update nachführen."""
    import winreg
    https = not cfg.getbool("network", "http_enabled")
    base = f"https://127.0.0.1:{cfg.get('network', 'web_port_https')}" if https else f"http://127.0.0.1:{cfg.get('network', 'web_port_http')}"
    vals = {"WebUrl": base if web_mode(cfg) != "off" else "", "Tray": "1" if cfg.getbool("features", "tray") else "0",
            "Fernwartung": cfg.get("status", "remote_url") or "", "Version": VERSION, "Root": cfg.root}
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, REG_KEY, 0, winreg.KEY_SET_VALUE) as k:
        for n, v in vals.items():
            winreg.SetValueEx(k, n, 0, winreg.REG_SZ, v)
    un = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, un) as k:
        for i in range(winreg.QueryInfoKey(k)[0]):
            sub = winreg.EnumKey(k, i)
            try:
                with winreg.OpenKey(k, sub, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as a:
                    if winreg.QueryValueEx(a, "DisplayName")[0] == "LinPrint":
                        winreg.SetValueEx(a, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
            except OSError:
                continue


def installer_ports(cfg, value):
    """Im Setup gewählte Ports übernehmen (2.1.6). Unveränderte Vorgaben ändern nie eine frühere Einstellung."""
    keys = ("api_port_http", "api_port_https", "web_port_http", "web_port_https")
    std = [DEFAULTS["network"][k] for k in keys]
    want = [x.strip() for x in str(value or "").split(",")]
    if len(want) != 4 or want == std or len(set(want)) != 4 or not all(re.fullmatch(r"\d{4,5}", x) and 1024 <= int(x) <= 65535 for x in want):
        return False
    for k, v in zip(keys, want):
        cfg.set("network", k, v)
    cfg.save()
    log.info("Ports aus dem Setup übernommen: %s", ", ".join(want))
    return True


def _installer_ports_once(cfg):
    """Wert aus der .msi genau einmal verwenden – danach gelten Änderungen in der Weboberfläche."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REG_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
        try:
            v = winreg.QueryValueEx(k, "InstallPorts")[0]
        except FileNotFoundError:
            return
        installer_ports(cfg, v)
        winreg.DeleteValue(k, "InstallPorts")


def _first_start(cfg):
    """Zugang und Zertifikat beim ersten Start (unter Linux macht das der Installer)."""
    if cfg.getbool("security", "web_login") and not cfg.get("security", "web_password_hash"):
        user, pw = cfg.get("security", "web_user") or "admin", readable_password()
        set_account(cfg, user, pw)
        with open(ACCESS_FILE, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(f"LinPrint – Zugangsdaten für die Weboberfläche\n\nAdresse:   https://{socket.gethostname()}:"
                    f"{cfg.get('network', 'web_port_https')}\nBenutzer:  {user}\nPasswort:  {pw}\n\n"
                    "Bitte nach der ersten Anmeldung das Passwort ändern und diese Datei löschen.\n")
        log.warning("Zugangsdaten angelegt: %s", ACCESS_FILE)
    if cfg.getbool("network", "https_enabled") and not os.path.exists(cfg.cert_file):
        generate_cert(cfg)
        trust_cert(cfg.cert_file)


def _wait_for_stop():
    """Der Dienst-Starter schliesst die Standardeingabe, wenn Windows den Dienst beendet."""
    try:
        while sys.stdin.buffer.read(1):
            pass
    except (OSError, ValueError, AttributeError):
        pass
    log.info("LinPrint wird beendet")
    STATS.flush()
    REPRINT.clear()
    logging.shutdown()
    os._exit(0)


def _service_loop(cfg):
    """Firewall, Tray und Registrierung nachführen, wenn Einstellungen geändert wurden."""
    seen, ports = None, None
    while True:
        try:
            now = (cfg.get("network", "web_port_http"), cfg.get("network", "web_port_https"), web_mode(cfg),
                   cfg.get("network", "http_enabled"), cfg.get("features", "tray"), cfg.get("status", "remote_url"))
            if now != seen:
                _registry_publish(cfg)
                seen = now
            p = tuple(configured_ports(cfg))
            if p != ports:
                log.info("%s", firewall_open(cfg))
                ports = p
        except Exception as e:
            log.warning("Windows-Einstellungen: %s", e)
        time.sleep(10)


_linux_serve = serve


def serve(cfg, debug=False):
    if IN_SERVICE:
        ensure_layout(cfg)
        setup_logging(cfg)
        shutil.rmtree(os.path.join(cfg.root, "tmp"), ignore_errors=True)   # Reste nach einem Absturz
        try:
            _installer_ports_once(cfg)
        except Exception as e:
            log.error("Ports aus dem Setup: %s", e)
        try:
            _first_start(cfg)
        except Exception as e:
            log.error("Ersteinrichtung: %s", e)
        try:
            win_choice_init(cfg)
        except Exception as e:
            log.warning("Auswahl der Windows-Drucker: %s", e)
        access_file_cleanup(cfg)   # Passwort schon vor 2.1.5 geändert: erste Zugangsdaten nicht mehr anzeigen
        _msi_notice()
        threading.Thread(target=_wait_for_stop, name="stop", daemon=True).start()
        threading.Thread(target=_service_loop, args=(cfg,), name="windows", daemon=True).start()
    return _linux_serve(cfg, debug=debug)


_linux_doctor = doctor


def doctor(cfg):
    """Diagnose: Linux-Prüfungen weglassen, dafür Dienst, Hilfsprogramme und Rechte unter Windows prüfen."""
    out = [dict(c, level="ok" if c["level"] == "info" else c["level"], detail=win_text(str(c["detail"])))
           for c in _linux_doctor(cfg)
           if c["check"] not in ("systemd", "Dienst-Benutzer", "Bonjour-Suche", "CUPS", "Dienst")]
    en, ac = service_state()
    out.append({"level": "ok" if ac == "active" and en == "enabled" else "error", "check": "Windows-Dienst",
                "detail": f"{'läuft' if ac == 'active' else ac}, Autostart {'an' if en == 'enabled' else 'aus'}"})
    miss = [n for n in ("pdftoppm.exe", "linprint-pdfprint.exe", "resvg.exe", "openssl.exe") if not os.path.exists(os.path.join(BIN_DIR, n))]
    out.append({"level": "error" if miss else "ok", "check": "Hilfsprogramme",
                "detail": ("fehlen: " + ", ".join(miss) + " – LinPrint mit der .msi neu installieren") if miss else "vollständig"})
    n = len([p for p in cups_printers()])
    out.append({"level": "ok", "check": "Windows-Drucker", "detail": f"{n} ausgewählt · Büro-/Dokumentdruck "
                + ("an" if cfg.getbool("cups", "enabled") else "aus")})
    return out


def cmd_uninstall(cfg, args):
    raise SystemExit("LinPrint unter Windows entfernen: Einstellungen → Apps → LinPrint → Deinstallieren. "
                     f"Einstellungen und Statistik bleiben in {cfg.root}.")


WHATS_NEW["2.1.6"] = WHATS_NEW["2.1.6"] + [
    "Windows: Ports im Setup wählen, mit Prüfung, ob sie frei sind",
    "Windows: Setup beendet Dienst und Tray-Symbol selbst, ohne Rückfrage",
]
WHATS_NEW["2.1.5"] = WHATS_NEW["2.1.5"][:2] + [
    "Windows: Zugangsdaten mit Kopieren-Knöpfen, Texte ohne „CUPS“ und „sudo“",
    "Windows: Büro-Drucker selbst auswählen – LinPrint übernimmt nicht mehr alle Drucker aus Windows, PDF24 und andere virtuelle erscheinen nicht",
    "Windows: Zebra mit ZDesigner-Treiber stehen bei den Etikettendruckern, auch wenn sie nicht an USB eingetragen sind",
    "Windows: klare Meldung, wenn es im Kanal keine Version gibt · Downgrade bleibt bestehen · Hinweis auf eine neue .msi",
]

# Übersetzungen, die nur Windows braucht (die gemeinsame Liste gehört zur Linux-Datei)
for _l, _t in {"en": ("Tray icon", "LinPrint icon next to the clock with quick actions (Windows)"),
               "fr": ("Icône de la zone de notification", "Icône LinPrint à côté de l’horloge avec actions rapides (Windows)"),
               "it": ("Icona nell’area di notifica", "Icona LinPrint accanto all’orologio con azioni rapide (Windows)")}.items():
    I18N_BUILTIN.setdefault(_l, {}).update({"Tray-Symbol": _t[0], "LinPrint-Symbol neben der Uhr mit Schnelloptionen (Windows)": _t[1]})



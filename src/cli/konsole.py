# ==========================================================================
# Support-Konsole: Fortschrittsbalken, Update/Downgrade/Deinstallation,
# Netzwerk, Ports, Ping, Drucker-Info, letzte Drucke, Analyse, Zertifikat, Tests
# ==========================================================================

class Progress:
    """ASCII-Fortschrittsbalken in einer Zeile, ähnlich wie bei docker pull:  [=========>          ]  45%  Text"""

    def __init__(self, total, width=30, label=""):
        self.total, self.width, self.label = max(1, total), width, label
        self.tty = sys.stdout.isatty()
        self.last_pct = -1

    def update(self, done, text=""):
        pct = max(0.0, min(1.0, done / self.total))
        filled = int(self.width * pct)
        bar = "=" * filled + (">" + " " * (self.width - filled - 1) if filled < self.width else "")
        if self.tty:
            room = shutil.get_terminal_size((100, 24)).columns - len(self.label) - self.width - 15
            text = text if len(text) <= room else text[: max(0, room - 1)] + "…"
        line = f"  {self.label}[{color('38;5;37', bar)}] {pct * 100:5.1f}%  {text}"
        if self.tty:
            print("\r" + line + "\033[K", end="", flush=True)
        elif int(pct * 4) != self.last_pct or pct >= 1:  # ohne Terminal: nur bei 0/25/50/75/100 %
            self.last_pct = int(pct * 4)
            print(re.sub(r"\033\[[0-9;]*m", "", line).rstrip(), flush=True)

    def done(self, text=""):
        self.update(self.total, text)
        if self.tty:
            print()


def _bytes(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def _http_get_progress(url, limit=10 * 1024 * 1024, label="Download"):
    req = urllib.request.Request(url, headers={"User-Agent": f"LinPrint/{VERSION}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        total = int(r.headers.get("Content-Length") or 0)
        bar = Progress(total or 1, label=f"{label} ")
        chunks, got = [], 0
        while True:
            b = r.read(65536)
            if not b:
                break
            chunks.append(b)
            got += len(b)
            if got > limit:
                raise PrintError("Download zu gross")
            bar.update(got if total else 0, f"{_bytes(got)}" + (f" / {_bytes(total)}" if total else ""))
        bar.done(_bytes(got))
    return b"".join(chunks)


def file_version(path):
    m = re.search(r'^VERSION = "([^"]+)"', _read(path), re.M)
    return m.group(1) if m else "?"


def fetch_releases(cfg):
    """Alle veröffentlichten Versionen (GitHub-Releases mit linprint.py), neueste zuerst."""
    repo = cfg.get("update", "repo", "").strip().strip("/")
    if not repo:
        raise PrintError("Kein GitHub-Repository eingetragen (sudo linprint config set update.repo LinPrint/LinPrint)")
    try:
        data = json.loads(_http_get(f"https://api.github.com/repos/{repo}/releases?per_page=40",
                                    accept="application/vnd.github+json"))
    except urllib.error.HTTPError as e:
        raise PrintError(f"GitHub antwortet mit {e.code} – " + (
            "Abfragelimit erreicht oder Zugriff gesperrt, später erneut versuchen" if e.code in (403, 429)
            else f"Repository öffentlich und Name richtig ({repo})?"))
    except Exception as e:
        raise PrintError(f"GitHub nicht erreichbar: {e}")
    out = []
    for rel in data if isinstance(data, list) else []:
        assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets", [])}
        if rel.get("draft") or not assets.get("linprint.py"):
            continue
        out.append({**_deb_assets(assets), "tag": (rel.get("tag_name") or "").lstrip("vV"), "url": assets["linprint.py"],
                    "sha_url": assets.get("linprint.py.sha256", ""), "notes": (rel.get("body") or "")[:4000],
                    "date": (rel.get("published_at") or "")[:10], "prerelease": bool(rel.get("prerelease"))})
    out.sort(key=lambda r: _vtuple(r["tag"]), reverse=True)
    return out


def _download(url, report=None, limit=10 * 1024 * 1024, lo=0, hi=60):
    """Datei laden; report(pct, text) erhält den Fortschritt im Bereich lo…hi."""
    req = urllib.request.Request(url, headers={"User-Agent": f"LinPrint/{VERSION}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        total = int(r.headers.get("Content-Length") or 0)
        chunks, got = [], 0
        while True:
            b = r.read(32768)
            if not b:
                break
            chunks.append(b)
            got += len(b)
            if got > limit:
                raise PrintError("Download zu gross")
            if report:
                frac = got / total if total else 0.5
                report(lo + (hi - lo) * min(1.0, frac), "Herunterladen " + _bytes(got) + (f" / {_bytes(total)}" if total else ""))
    return b"".join(chunks)


def install_release(cfg, rel, progress=False, report=None, via="shell", user=""):
    """Version aus einem Release installieren (Prüfsumme, Syntax, Versionsnummer); alte Datei → linprint.py.bak.
    progress=True: Statusleiste im Terminal. report(pct, text): Fortschritt für die Weboberfläche."""
    bar = Progress(100, width=34, label="Update ") if progress else None

    def step(pct, text):
        if bar:
            bar.update(pct, text)
        if report:
            report(pct, text)
    if is_packaged() and is_root() and rel.get("deb_url"):
        return install_deb(cfg, rel, step, bar, via=via, user=user)
    step(1, f"Verbinde mit GitHub – Version {rel['tag']}")
    data = _download(rel["url"], step, lo=2, hi=60) if (bar or report) else _http_get(rel["url"])
    if rel.get("sha_url"):
        step(64, "Prüfsumme prüfen (SHA-256)")
        expected = _http_get(rel["sha_url"], limit=4096).decode("ascii", "replace").split()[0].lower()
        if hashlib.sha256(data).hexdigest() != expected:
            if bar:
                print()
            raise PrintError("Prüfsumme stimmt nicht – Installation abgebrochen")
    step(70, "Programm prüfen (Syntax, Versionsnummer)")
    src = data.decode("utf-8")
    compile(src, "linprint.py", "exec")  # Syntaxprüfung
    m = re.search(r'^VERSION = "([^"]+)"', src, re.M)
    if not m or m.group(1) != rel["tag"]:
        if bar:
            print()
        raise PrintError("Die heruntergeladene Datei passt nicht zur Release-Version")
    target = os.path.join(cfg.root, "linprint.py")
    if not os.path.exists(target):
        target = SCRIPT_PATH
    old = file_version(target) or VERSION
    step(76, "Sicherung vor dem Update (Einstellungen + Programm)")
    update_backup(cfg, old, m.group(1))
    step(78, "Sicherung der bisherigen Version (linprint.py.bak)")
    shutil.copy2(target, target + ".bak")
    step(85, "Neue Version installieren")
    tmp = target + ".new"
    with open(tmp, "wb") as f:
        f.write(data)
    os.chmod(tmp, 0o755)
    os.replace(tmp, target)
    own(target)
    mark_update_pending(cfg, old, m.group(1), via, user)
    step(90, f"Version {m.group(1)} installiert")
    if bar:  # Logzeile erst nach der Statusleiste, sonst zerreisst sie die Zeile
        INSTALL_BAR[0] = (bar, f"Version {m.group(1)} installiert (vorherige Version: {target}.bak)")
    else:
        log.warning("Version %s installiert (vorherige Version: %s.bak)", m.group(1), target)
    return m.group(1)


INSTALL_BAR = [None]
CFG_FOR_LOG = [None]


def _file_log(msg):
    """Nur in die Logdatei schreiben (nicht auf den Bildschirm)."""
    if not any(isinstance(h, logging.FileHandler) for h in logging.getLogger().handlers):
        try:
            setup_logging(CFG_FOR_LOG[0]) if CFG_FOR_LOG[0] else None
        except Exception:
            return
    rec = log.makeRecord(log.name, logging.WARNING, __file__, 0, msg, (), None)
    for h in logging.getLogger().handlers:
        if isinstance(h, logging.FileHandler):
            h.handle(rec)


def _restart_after_install(cfg, new):
    CFG_FOR_LOG[0] = cfg
    bar, msg = INSTALL_BAR[0] or (None, "")
    INSTALL_BAR[0] = None
    own_tree(cfg.root)
    ok = None
    if service_state()[1] == "active":
        if bar:
            bar.update(92, "Dienst neu starten")
        systemctl("restart", "linprint")
        for i in range(20):
            time.sleep(0.5)
            if bar:
                bar.update(92 + min(7, i // 2), "Warte auf den Dienst …")
            if fetch_summary(cfg):
                break
        ok = bool(fetch_summary(cfg))
        pend = os.path.join(cfg.root, UPDATE_PENDING)
        for i in range(30):   # Selbsttest der neuen Version abwarten (läuft ~8 s nach dem Start)
            if not os.path.exists(pend):
                break
            if bar:
                bar.update(99, "Selbsttest der neuen Version …")
            time.sleep(0.5)
        rolled = _jread(os.path.join(cfg.root, UPDATE_ROLLED)) or {}
        last = (update_history(cfg) or [{}])[-1]
        if last.get("result") == "rollback" and last.get("from") == new or rolled.get("to") == new:
            if bar:
                bar.done(f"Zurückgerollt – {new} lief nicht")
                _file_log(msg)
            print(color("31", f"  ✗ Version {new} hat den Selbsttest nicht bestanden – automatisch zurück auf die vorherige Version."))
            print(color("2", f"    Grund: {last.get('note') or rolled.get('reason', '?')}  ·  Verlauf: linprint update --history"))
            return
    else:
        pend = os.path.join(cfg.root, UPDATE_PENDING)
        p = _jread(pend)
        if p and p.get("to") == new:   # Dienst läuft nicht – keine Prüfung möglich, Verlauf direkt schreiben
            os.remove(pend)
            record_update(cfg, p.get("from"), new, p.get("via", "shell"), "ok", "Dienst lief nicht", p.get("user", ""))
    if bar:
        bar.done(f"Fertig – LinPrint {new}" if ok is not False else f"Installiert – LinPrint {new}")
        _file_log(msg)
    print(f"  {color('32', '✓')} Version {new} installiert")
    print(color("2", "    Vorherige Version gesichert – zurück mit: sudo linprint rollback"))
    if ok is True:
        print(f"  {color('32', '✓')} Dienst neu gestartet")
    elif ok is False:
        print(f"  {color('33', '!')} Dienst antwortet noch nicht – linprint service logs")


def _update_confirm(cfg, args, cur, tag, what="Update"):
    """[j/N] vor Update/Downgrade/Rollback. Warnt vor verlorenen Aufträgen. --yes für RMM; ohne Terminal Abbruch."""
    q = (fetch_summary(cfg) or {}).get("queue") or 0
    q = q if isinstance(q, int) else 0
    print(f"\n  {what}: {cur} → {color('1', tag)}")
    print("     · Vorher wird automatisch gesichert (Einstellungen + Programm, die letzten 3 in backups/).")
    print("     · Der Druckdienst ist einige Sekunden nicht erreichbar.")
    print("     · Läuft die neue Version nicht, geht LinPrint automatisch auf " + cur + " zurück.")
    if q:
        print(color("33", f"     · {q} wartende Aufträge in der Warteschlange gehen beim Neustart verloren."))
    print(color("2", "     · „Nochmals drucken“ ist nach dem Neustart leer."))
    if getattr(args, "yes", False):
        return
    if not ask_confirm(f"  {what} jetzt ausführen?"):
        raise SystemExit("Abgebrochen – nichts verändert.")


def _downgrade_warning(cur, tag):
    print(color("33", f"\n  ⚠  Downgrade: {cur} → {tag}"))
    print("     · Funktionen der neueren Version fallen weg; Einstellungen, Drucker und Statistik bleiben erhalten.")
    print("     · Einstellungen, die nur die neuere Version kennt, werden ignoriert (nicht gelöscht).")
    print("     · Die automatische Update-Prüfung meldet danach wieder die neueste Version.\n")


def install_deb(cfg, rel, step, bar=None, via="shell", user=""):
    """Debian-Paket aus dem Release installieren (apt löst Abhängigkeiten, postinst startet den Dienst neu)."""
    step(1, f"Verbinde mit GitHub – Paket {rel['tag']}")
    data = _download(rel["deb_url"], step, lo=2, hi=55, limit=50 * 1024 * 1024)
    if rel.get("deb_sha_url"):
        step(58, "Prüfsumme prüfen (SHA-256)")
        expected = _http_get(rel["deb_sha_url"], limit=4096).decode("ascii", "replace").split()[0].lower()
        if hashlib.sha256(data).hexdigest() != expected:
            if bar:
                print()
            raise PrintError("Prüfsumme stimmt nicht – Installation abgebrochen")
    target = os.path.join(cfg.root, "linprint.py")
    old = file_version(target) or VERSION
    step(60, "Sicherung vor dem Update (Einstellungen + Programm)")
    update_backup(cfg, old, rel["tag"])
    if os.path.exists(target):
        shutil.copy2(target, target + ".bak")
    mark_update_pending(cfg, old, rel["tag"], via, user)
    tmpdir = tempfile.mkdtemp(prefix="linprint-")
    path = os.path.join(tmpdir, f"linprint_{rel['tag']}_all.deb")
    try:
        with open(path, "wb") as f:
            f.write(data)
        os.chmod(tmpdir, 0o755)
        os.chmod(path, 0o644)  # apt liest lokale Pakete als Benutzer _apt
        step(65, "Paket installieren (apt)")
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", LINPRINT_NO_BANNER="1", LINPRINT_FROM_LINPRINT="1")
        r = subprocess.run(["apt-get", "install", "-y", "--allow-downgrades", "-o", "DPkg::Lock::Timeout=300", path],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=900)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if r.returncode != 0:
        try:
            os.remove(os.path.join(cfg.root, UPDATE_PENDING))
        except OSError:
            pass
        if bar:
            print()
        tail = "\n".join(r.stdout.decode("utf-8", "replace").strip().splitlines()[-8:])
        raise PrintError(f"apt-get meldet einen Fehler:\n{tail}")
    new = file_version(target)
    step(90, f"Version {new} installiert (Debian-Paket)")
    if bar:
        INSTALL_BAR[0] = (bar, f"Version {new} installiert (Debian-Paket, vorherige Version: {target}.bak)")
    return new


def print_update_history(cfg):
    h = update_history(cfg)
    print(color("1", "Update-Verlauf\n"))
    if not h:
        print("  Noch keine Updates protokolliert.")
    sym = {"ok": color("32", "✓"), "rollback": color("33", "↺"), "failed": color("31", "✗")}
    for e in reversed(h[-15:]):
        print(f"  {sym.get(e.get('result'), '·')} {e.get('t', '').replace('T', ' ')}  {e.get('from')} → {e.get('to'):<8} "
              f"{UPDATE_VIA.get(e.get('via'), e.get('via'))}" + (color("2", f"  {e['note']}") if e.get("note") else ""))
    b = list_update_backups(cfg)
    print(color("1", f"\nSicherungen vor Updates ({backups_dir(cfg)}, die letzten {UPDATE_BACKUPS_KEEP})\n"))
    for x in b:
        print(f"  {x['date'].replace('T', ' ')}  {x['name']}  {color('2', str(x['size'] // 1024) + ' KB')}")
    if not b:
        print("  Noch keine.")
    print(color("2", "\n  Zurückspielen: sudo linprint backup restore DATEI  ·  Programm zurück: sudo linprint rollback"))


def cmd_update(cfg, args):
    if getattr(args, "history", False):
        return print_update_history(cfg)
    if getattr(args, "channel", None):
        need_root("update --channel")
        cfg.set("update", "channel", args.channel)
        cfg.save()
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"update.channel": args.channel, "via": "shell"})
        ok(f"Update-Kanal: {'Test (auch Vorabversionen)' if args.channel == 'test' else 'Stabil'}")
        if not getattr(args, "check", False):
            return
    if not cfg.get("update", "repo"):
        raise SystemExit("Kein Repository eingetragen. Einmalig: sudo linprint config set update.repo LinPrint/LinPrint")
    want = (getattr(args, "version", None) or "").lstrip("vV")
    if getattr(args, "list", False) or want:
        try:
            every = fetch_releases(cfg)
        except PrintError as e:
            raise SystemExit(str(e))
        rels = releases_for_channel(cfg, every)   # 2.1.0: stabiler Kanal nur stabile Versionen
        if getattr(args, "list", False):
            if not rels:
                print("Auf GitHub ist noch keine Version veröffentlicht.")
            print(color("1", f"Verfügbare Versionen ({cfg.get('update', 'repo')})\n"))
            for r in rels:
                tag = r["tag"]
                mark = (color("32", "← installiert") if tag == VERSION else
                        color("38;5;37", "neuer") if _vtuple(tag) > _vtuple(VERSION) else color("2", "älter"))
                print(f"  {tag:<10} {r['date']:<11} {mark}" + (color("33", "  (Vorabversion)") if r["prerelease"] else ""))
            print(color("2", "\n  Installieren: sudo linprint update --version X.Y.Z  ·  ältere Version: sudo linprint downgrade"))
            return
        rel = next((r for r in rels if r["tag"] == want), None)
        if not rel:
            raise SystemExit(hidden_prerelease_error(cfg, every, want)
                             or f"Version {want} nicht gefunden. Verfügbar: {', '.join(r['tag'] for r in rels) or '–'}")
        if want == VERSION and not getattr(args, "force", False):
            print(f"Version {want} ist bereits installiert (neu installieren mit --force).")
            return
        need_root(f"update --version {want}")
        down = _vtuple(want) < _vtuple(VERSION)
        if down:
            _downgrade_warning(VERSION, want)
        _update_confirm(cfg, args, VERSION, want, "Downgrade" if down else "Update")
        try:
            new = install_release(cfg, rel, progress=True)
        except (PrintError, OSError, ValueError, SyntaxError) as e:
            record_update(cfg, VERSION, want, "shell", "failed", str(e), actor())
            raise SystemExit(f"Installation fehlgeschlagen: {e}")
        _restart_after_install(cfg, new)
        return
    info = check_update(cfg)
    if info.get("error") and not info.get("latest"):
        raise SystemExit(info["error"])
    if not info.get("available"):
        print(f"LinPrint {VERSION} ist aktuell" + (f" (neueste Version: {info['latest']})" if info.get("latest") else "") + ".")
        return
    print(f"Neue Version verfügbar: {VERSION} → {color('1', info['latest'])}")
    if info.get("notes"):
        print(color("2", textwrap.indent(info["notes"][:1200], "    ")))
    if args.check:
        print("Installieren mit: sudo linprint update")
        return
    need_root("update")
    _update_confirm(cfg, args, VERSION, info["latest"])
    try:
        new = install_release(cfg, {"tag": info["latest"], "url": info["url"], "sha_url": info.get("sha_url", "")}, progress=True)
    except (PrintError, OSError, ValueError, SyntaxError) as e:
        record_update(cfg, VERSION, info["latest"], "shell", "failed", str(e), actor())
        raise SystemExit(f"Update fehlgeschlagen: {e}")
    _restart_after_install(cfg, new)


def cmd_downgrade(cfg, args):
    try:
        rels = [r for r in releases_for_channel(cfg, fetch_releases(cfg)) if _vtuple(r["tag"]) < _vtuple(VERSION)]
    except PrintError as e:
        raise SystemExit(str(e))
    if not rels:
        raise SystemExit(f"Keine ältere Version als {VERSION} veröffentlicht. Vorherige lokale Version: sudo linprint rollback")
    if args.version:
        args.list, args.force = False, False
        return cmd_update(cfg, args)
    print(color("1", f"Ältere Versionen (installiert: {VERSION})\n"))
    for i, r in enumerate(rels[:10], 1):
        print(f"   {color('38;5;37', str(i))}) {r['tag']:<10} {color('2', r['date'])}")
    if not sys.stdin.isatty():
        raise SystemExit("\nVersion angeben: sudo linprint downgrade 1.7.0")
    a = ask("Welche Version? (Nummer, Enter = 1)", "1")
    try:
        rel = rels[int(a) - 1]
    except (ValueError, IndexError):
        raise SystemExit("Ungültige Auswahl – abgebrochen.")
    args.version, args.list, args.force = rel["tag"], False, False
    cmd_update(cfg, args)


def cmd_rollback(cfg, args):
    need_root("rollback")
    target = os.path.join(cfg.root, "linprint.py")
    bak = target + ".bak"
    if not os.path.exists(bak):
        raise SystemExit("Keine vorherige Version vorhanden (linprint.py.bak fehlt).")
    old, cur = file_version(bak), file_version(target)
    try:
        compile(_read(bak), "linprint.py.bak", "exec")
    except SyntaxError as e:
        raise SystemExit(f"linprint.py.bak ist beschädigt: {e}")
    if _vtuple(old) < _vtuple(cur):
        _downgrade_warning(cur, old)
    _update_confirm(cfg, args, cur, old, "Rollback")
    try:
        update_backup(cfg, cur, old)
    except PrintError as e:
        raise SystemExit(str(e))
    tmp = target + ".swap"
    shutil.copy2(target, tmp)
    shutil.copy2(bak, target)
    os.replace(tmp, bak)  # erneutes rollback stellt die jetzige Version wieder her
    own(target)
    own(bak)
    try:
        os.remove(os.path.join(cfg.root, UPDATE_PENDING))
    except OSError:
        pass
    record_update(cfg, cur, old, "rollback", "ok", user=actor())
    _restart_after_install(cfg, old)


def cmd_uninstall(cfg, args):
    need_root("uninstall")
    printers = cfg.manual_printers()
    stations = load_stations(cfg)
    st = Stats().load(cfg)
    total = sum(v.get("labels", 0) for d in st.data["days"].values() for v in d.values())
    summary = fetch_summary(cfg) or {}
    red = lambda t: color("1;31", t)
    w = 74
    print()
    print(red("╭" + "─" * w + "╮"))
    for ln in [f"  ⚠  ACHTUNG: LinPrint wird von {socket.gethostname()} entfernt", "",
               "  · Der Druckdienst wird gestoppt – Etiketten aus dem Befundportal und",
               "    allen Arbeitsplätzen können danach NICHT mehr gedruckt werden.",
               f"  · {len(printers)} Drucker, {len(stations)} Arbeitsplätze, Statistik ({total} Etiketten)",
               "    und das HTTPS-Zertifikat gehen verloren (ausser mit Sicherung).",
               "  · Browser verlieren das Vertrauen ins Zertifikat; Firewall-Freigaben werden",
               "    entfernt. CUPS-Drucker und installierte Pakete bleiben bestehen."]:
        print(red("│") + ln.ljust(w) + red("│"))
    print(red("╰" + "─" * w + "╯"))
    if summary.get("queue"):
        warn(f"{summary['queue']} Druckaufträge warten noch in der Warteschlange und gehen verloren!")
    print()
    purge = args.purge
    if not args.yes:
        if not sys.stdin.isatty():
            raise SystemExit("Ohne Terminal nur mit --yes (z.B. für NinjaOne):  sudo linprint uninstall --yes [--purge]")
        if ask_yes("Vorher eine Sicherung erstellen (empfohlen)?", True):
            data, name = make_backup(cfg)
            path = os.path.join(os.path.expanduser("~"), name)
            with open(path, "wb") as f:
                f.write(data)
            os.chmod(path, 0o600)
            ok(f"Sicherung gespeichert: {path}  (enthält Passwort-Hash und HTTPS-Schlüssel)")
        if purge is None:
            purge = ask_yes(f"Auch Einstellungen, Statistik, Zertifikat und Logs in {cfg.root} löschen?", False)
        a = input(f"  Zum Bestätigen {color('1', 'DEINSTALLIEREN')} eintippen: ").strip()
        if a != "DEINSTALLIEREN":
            raise SystemExit("Abgebrochen – nichts verändert.")
    if is_packaged():  # Debian-Paket: apt entfernt Dateien, prerm/postrm räumen auf
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
        r = subprocess.run(["apt-get", "purge" if purge else "remove", "-y", "linprint"], env=env)
        if r.returncode != 0:
            raise SystemExit("apt-get konnte LinPrint nicht entfernen (siehe oben).")
        ok("LinPrint wurde entfernt." + ("" if purge else f" Einstellungen und Statistik liegen noch in {cfg.root} "
                                         "(alles löschen: sudo apt purge linprint)."))
        return
    ports = configured_ports(cfg)
    steps = [
        ("Dienst wird gestoppt", lambda: systemctl("disable", "--now", "linprint")),
        ("systemd-Dienst wird entfernt", lambda: [os.remove(p) for p in (UNIT_PATH, f"/etc/systemd/system/{CUPS_UNIT}", CUPS_POLKIT,
                                                                           BOOT_HELPER, f"/etc/systemd/system/{BOOT_UNIT}",
                                                                           f"/etc/systemd/system/{NETZ_UNIT}")
                                                  if os.path.exists(p)] and None),
        ("Befehl und Anmeldeanzeige werden entfernt",
         lambda: [os.remove(p) for p in (WRAPPER_PATH, MOTD_PATH) if os.path.exists(p)] and None),
        ("Protokoll-Einstellungen werden zurückgesetzt",
         lambda: os.path.exists(JOURNALD_DROPIN) and (os.remove(JOURNALD_DROPIN), systemctl("restart", "systemd-journald"))),
        ("Zertifikat wird aus dem System entfernt", _untrust_cert),
        ("Firewall-Freigaben werden entfernt", lambda: _firewall_close(ports)),
        ("Dateien werden entfernt", lambda: shutil.rmtree(cfg.root, ignore_errors=True) if purge else
         [os.remove(os.path.join(cfg.root, f)) for f in ("linprint.py", "linprint.py.bak")
          if os.path.exists(os.path.join(cfg.root, f))] and None),
        ("Dienst-Benutzer wird entfernt", lambda: _run(["userdel", SERVICE_USER])),
        ("systemd wird neu geladen", lambda: systemctl("daemon-reload")),
    ]
    bar = Progress(len(steps), label="Deinstallation ")
    problems = []
    for i, (text, fn) in enumerate(steps):
        bar.update(i, text)
        try:
            fn()
        except Exception as e:
            problems.append(f"{text}: {e}")
    bar.done("fertig")
    for p in problems:
        warn(p)
    print()
    ok("LinPrint wurde entfernt." + ("" if purge else f" Einstellungen und Statistik liegen noch in {cfg.root}."))
    print(color("2", "  CUPS-Drucker bleiben bestehen (lpstat -p). Neu installieren: sudo bash install.sh"))


def _untrust_cert():
    for d in ("/usr/local/share/ca-certificates", "/etc/pki/ca-trust/source/anchors", "/etc/ca-certificates/trust-source/anchors"):
        p = os.path.join(d, "linprint.crt")
        if os.path.exists(p):
            os.remove(p)
    for cmd in (["update-ca-certificates"], ["update-ca-trust", "extract"]):
        if shutil.which(cmd[0]):
            _run(cmd, timeout=60)


def _firewall_close(ports):
    if shutil.which("ufw"):
        for p in ports:
            _run(["ufw", "delete", "allow", f"{p}/tcp"])
    elif shutil.which("firewall-cmd"):
        for p in ports:
            _run(["firewall-cmd", "--permanent", f"--remove-port={p}/tcp"])
        _run(["firewall-cmd", "--reload"])



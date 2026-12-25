# --------------------------------------------------------------------------
# Update über GitHub-Releases
# --------------------------------------------------------------------------

UPDATE = {"available": False, "latest": "", "checked": "", "notes": "", "url": "", "sha_url": "", "html": "", "error": ""}


def _vtuple(v):
    """Versionsvergleich: 2.0.3-rc1 < 2.0.3-rc2 < 2.0.3 < 2.0.4 (Vorabversionen mit -rc/-beta/-test)."""
    v = (v or "").strip().lstrip("vV")
    m = re.match(r"^(\d+(?:\.\d+){0,2})(?:[-.~]?(rc|beta|b|test|pre)\.?(\d*))?", v, re.I)
    if not m:
        return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)
    nums = [int(x) for x in m.group(1).split(".")] + [0, 0]
    pre = (0, int(m.group(3) or 0)) if m.group(2) else (1, 0)
    return tuple(nums[:3]) + pre


def _http_get(url, limit=10 * 1024 * 1024, accept="*/*"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": f"LinPrint/{VERSION}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read(limit + 1)
        clock_from_http(r.headers.get("Date"))
    if len(data) > limit:
        raise PrintError("Download zu gross")
    return data


CODE_SHA_ASSET = "linprint.py.codesha256"   # 2.1.1: Prüfsumme ohne Versionszeile (vom Release-Workflow)


def code_sha(data):
    """2.1.1: Prüfsumme des Programms ohne die Zeile VERSION = "…" – gleich = gleiche Datei, nur neue Nummer."""
    return hashlib.sha256(re.sub(rb'(?m)^VERSION = "[^"\n]*"\r?\n', b"", data)).hexdigest()


def own_code_sha():
    try:
        with open(SCRIPT_PATH, "rb") as f:
            return code_sha(f.read())
    except OSError:
        return ""


def same_code(url):
    """Ist die Datei eines Releases bis auf die Versionsnummer gleich wie die installierte? None = unbekannt."""
    if not url:
        return None
    try:
        remote = _http_get(url, limit=4096).decode("ascii", "replace").split()[0].lower()
    except Exception as e:
        log.debug("Code-Prüfsumme nicht lesbar: %s", e)
        return None
    mine = own_code_sha()
    return (remote == mine) if (re.fullmatch(r"[0-9a-f]{64}", remote) and mine) else None


def _deb_assets(assets):
    deb = next((n for n in assets if re.fullmatch(r"linprint_[0-9][\w.~+-]*_all\.deb", n or "")), "")
    return {"deb_url": assets.get(deb, "") if deb else "", "deb_sha_url": assets.get(deb + ".sha256", "") if deb else ""}


CLOCK = {"drift": None, "source": "", "warned": False}


def clock_from_http(date_hdr):
    """Uhrzeit-Prüfung nebenbei: Datum der GitHub-Antwort mit der Uhr des Geräts vergleichen."""
    if not date_hdr:
        return
    try:
        import email.utils
        remote = email.utils.parsedate_to_datetime(date_hdr).timestamp()
    except (TypeError, ValueError):
        return
    note_clock(time.time() - remote, "GitHub")


def note_clock(drift, source):
    CLOCK.update(drift=round(drift), source=source)
    if abs(drift) > 300 and not CLOCK["warned"]:
        CLOCK["warned"] = True
        NOTICES.add("Uhrzeit des Geräts stimmt nicht",
                    f"Abweichung {abs(int(drift)) // 60} Min. ({source}). Zertifikate, Logs und Statistik können falsche Zeiten zeigen – "
                    "Internet/NTP prüfen: linprint doctor", "#doc-card", "warn")


def ntp_synced():
    """True/False aus timedatectl, None wenn unbekannt."""
    try:
        r = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True, timeout=5)
        v = r.stdout.strip()
        return {"yes": True, "no": False}.get(v)
    except (OSError, subprocess.SubprocessError):
        return None


def update_channel(cfg):
    return "test" if cfg.get("update", "channel", "stable").strip().lower() == "test" else "stable"


def check_update(cfg):
    repo = cfg.get("update", "repo", "").strip().strip("/")
    if not repo:
        UPDATE.update(error="Kein GitHub-Repository eingetragen (sudo linprint config set update.repo LinPrint/LinPrint)",
                      available=False)
        return UPDATE
    try:
        if update_channel(cfg) == "test":   # Testkanal: neueste Version inkl. Vorabversionen
            rels = [r for r in json.loads(_http_get(f"https://api.github.com/repos/{repo}/releases?per_page=30",
                                                    accept="application/vnd.github+json")) if not r.get("draft")]
            if not rels:
                raise urllib.error.HTTPError(repo, 404, "keine Releases", None, None)
            rel = max(rels, key=lambda r: _vtuple((r.get("tag_name") or "").lstrip("vV")))
        else:
            rel = json.loads(_http_get(f"https://api.github.com/repos/{repo}/releases/latest",
                                       accept="application/vnd.github+json"))
    except urllib.error.HTTPError as e:
        now = datetime.datetime.now().isoformat(timespec="seconds")
        if e.code == 404:  # Repository öffentlich, aber noch ohne Release (oder privat)
            UPDATE.update(error="", info="Auf GitHub ist noch kein Release veröffentlicht – die installierte Version ist aktuell.",
                          latest="", available=False, checked=now)
        else:
            UPDATE.update(error=f"Update-Prüfung fehlgeschlagen: {e}", info="", checked=now)
        return UPDATE
    except Exception as e:
        UPDATE.update(error=f"Update-Prüfung fehlgeschlagen: {e}", info="", checked=datetime.datetime.now().isoformat(timespec="seconds"))
        return UPDATE
    tag = (rel.get("tag_name") or "").lstrip("vV")
    assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets", [])}
    UPDATE.update(**_deb_assets(assets))
    UPDATE.update(info="", latest=tag, checked=datetime.datetime.now().isoformat(timespec="seconds"),
                  prerelease=bool(rel.get("prerelease")), channel=update_channel(cfg),
                  notes=(rel.get("body") or "")[:4000], url=assets.get("linprint.py", ""),
                  sha_url=assets.get("linprint.py.sha256", ""), html=rel.get("html_url", ""),
                  available=_vtuple(tag) > _vtuple(VERSION) and bool(assets.get("linprint.py")),
                  error="" if assets.get("linprint.py") else "Das Release enthält keine linprint.py", same_code=False)
    # 2.1.1 (Punkt 5): nur die Nummer neu, die Datei gleich (z. B. ein Release nur für Windows) → kein Update anbieten
    if UPDATE["available"] and same_code(assets.get(CODE_SHA_ASSET, "")):
        UPDATE.update(available=False, same_code=True,
                      info=f"Version {tag} enthält für dieses Gerät nichts Neues (gleiche Datei wie {VERSION}, nur neue Nummer) – kein Update nötig.")
        log.info("Version %s ist bis auf die Nummer gleich wie %s – kein Update angeboten", tag, VERSION)
    if UPDATE["available"]:
        log.info("Update verfügbar: %s → %s", VERSION, tag)
    return UPDATE


UPDATE_PROG = {"running": False, "pct": 0, "step": "", "steps": [], "error": "", "version": "", "target": "", "restart": False}
UPDATE_LOCK = threading.Lock()


def apply_update(cfg, report=None, user=""):
    if not UPDATE.get("available"):
        check_update(cfg)
    if not UPDATE.get("available"):
        raise PrintError(UPDATE.get("error") or f"LinPrint {VERSION} ist aktuell")
    return install_release(cfg, {"tag": UPDATE["latest"], "url": UPDATE["url"], "sha_url": UPDATE.get("sha_url", "")},
                           report=report, via="web", user=user)


def update_platform_info(cfg):
    """Zusätzliche Angaben für die Update-Seite je nach System (Windows: neue .msi nötig?)."""
    return {}


RELEASES_CACHE = {"t": 0, "list": []}


def installed_notes(cfg, refresh=False):
    """2.1.1 (Punkt 7): „Was ist neu“ der installierten Version – auch wenn kein Update ansteht.
    Kurzliste aus dem Programm (WHATS_NEW), dazu die Release Notes von GitHub, sobald die Versionsliste
    geladen ist (10 Min. zwischengespeichert, „Jetzt prüfen“ lädt neu)."""
    notes, url = "", ""
    if cfg.get("update", "repo", "").strip() and (refresh or RELEASES_CACHE["list"]):
        try:
            rel = next((r for r in releases_cached(cfg, max_age=0 if refresh else 600) if r["tag"] == VERSION), None)
            if rel:
                notes = rel.get("notes", "")
        except Exception as e:
            log.debug("Release Notes %s nicht lesbar: %s", VERSION, e)
    repo = cfg.get("update", "repo", "").strip().strip("/")
    if repo:
        url = f"https://github.com/{repo}/releases/tag/v{VERSION}"
    return {"current_whats_new": WHATS_NEW.get(VERSION, []), "current_notes": notes, "current_url": url}


def releases_for_channel(cfg, rels):
    """2.1.0: Stabiler Kanal zeigt nur stabile Versionen (auf GitHub ohne „Pre-release“) – plus die installierte.
    Test-Kanal zeigt alle, Vorabversionen gekennzeichnet."""
    if update_channel(cfg) == "test":
        return list(rels)
    return [r for r in rels if not r.get("prerelease") or r.get("tag") == VERSION]


def hidden_prerelease_error(cfg, rels, want):
    """Fehlertext, wenn eine gewünschte Version nur im Test-Kanal sichtbar ist – sonst None."""
    if update_channel(cfg) != "test" and any(r["tag"] == want and r.get("prerelease") for r in rels):
        return (f"Version {want} ist eine Vorabversion – nur im Test-Kanal verfügbar "
                f"(Weboberfläche → Update → Kanal „Test“ oder sudo linprint update --channel test)")
    return None


def releases_cached(cfg, max_age=600):
    """Veröffentlichte Versionen, 10 Minuten zwischengespeichert (GitHub begrenzt Abfragen ohne Anmeldung)."""
    if time.time() - RELEASES_CACHE["t"] > max_age or not RELEASES_CACHE["list"]:
        RELEASES_CACHE.update(t=time.time(), list=fetch_releases(cfg))
    return RELEASES_CACHE["list"]


def start_update_job(cfg, user, rel=None):
    """Update im Hintergrund – die Weboberfläche fragt den Fortschritt über /ui/api/update/progress ab.
    rel: bestimmte Version (aus fetch_releases); ohne Angabe die neueste."""
    with UPDATE_LOCK:
        if UPDATE_PROG["running"]:
            return False
        UPDATE_PROG.update(running=True, pct=0, step="Update wird vorbereitet", steps=[], error="", version="",
                           target=(rel or {}).get("tag") or UPDATE.get("latest", ""), restart=False)

    def rep(pct, step):
        stage = "Herunterladen" if step.startswith("Herunterladen") else step
        st = UPDATE_PROG["steps"]
        if st and st[-1].split(" ")[0] == stage.split(" ")[0] and stage == "Herunterladen":
            st[-1] = step
        elif not st or st[-1] != step:
            st.append(step)
        UPDATE_PROG.update(pct=int(pct), step=step)

    def run():
        try:
            new = install_release(cfg, rel, report=rep, via="web", user=user) if rel else apply_update(cfg, report=rep, user=user)
            restart = restart_self_later(2.5)
            rep(92 if restart else 100, "Dienst startet neu" if restart else "Installiert – bitte Dienst neu starten")
            UPDATE_PROG.update(version=new, target=new, restart=restart)
            log.warning("Version %s über die Weboberfläche installiert (%s)", new, user)
        except Exception as e:
            UPDATE_PROG.update(error=str(e), step="Update fehlgeschlagen")
            record_update(cfg, VERSION, UPDATE_PROG.get("target") or "?", "web", "failed", str(e), user)
        finally:
            UPDATE_PROG["running"] = False
    threading.Thread(target=run, daemon=True, name="update").start()
    return True


# --------------------------------------------------------------------------
# Update-Sicherheit (2.0.2): Sicherung vorher, Protokoll "von → nach", Selbsttest, automatisches Zurückrollen
# --------------------------------------------------------------------------

UPDATE_BACKUPS_KEEP = 3
UPDATE_PENDING = "update-pending.json"      # neue Version muss sich als gesund melden
UPDATE_ROLLED = "update-rolledback.json"    # vom Wächter geschrieben, wenn zurückgerollt wurde
UPDATE_HISTORY = "update-history.json"
UPDATE_MAX_STARTS = 3                       # so viele Startversuche bekommt eine neue Version
UPDATE_VIA = {"web": "über Weboberfläche", "shell": "über Shell", "deb": "über Debian-Paket",
              "rollback": "Rollback", "auto-rollback": "automatisches Rollback"}

GUARD_SRC = r'''#!/usr/bin/env python3
"""LinPrint-Wächter (ExecStartPre): rollt ein Update zurück, das nach mehreren Startversuchen nicht läuft.
Bewusst klein, nur Standardbibliothek, wird von Updates nicht verändert."""
import json, os, shutil, sys, time
root = os.environ.get("LINPRINT_ROOT") or os.path.dirname(os.path.abspath(__file__))
mark = os.path.join(root, "update-pending.json")
try:
    with open(mark) as f:
        p = json.load(f)
except (OSError, ValueError):
    sys.exit(0)
p["guard_starts"] = int(p.get("guard_starts", 0)) + 1
if p["guard_starts"] <= int(p.get("max_starts", 3)):
    with open(mark + ".tmp", "w") as f:
        json.dump(p, f)
    os.replace(mark + ".tmp", mark)
    sys.exit(0)
target, bak = os.path.join(root, "linprint.py"), os.path.join(root, "linprint.py.bak")
try:
    compile(open(bak, encoding="utf-8").read(), bak, "exec")
    shutil.copy2(target, target + ".failed")
    shutil.copy2(bak, target + ".tmp")
    os.replace(target + ".tmp", target)
    res = {"from": p.get("from"), "to": p.get("to"), "via": p.get("via"), "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "reason": "Die neue Version ist nach %d Startversuchen nicht gelaufen" % (p["guard_starts"] - 1)}
    with open(os.path.join(root, "update-rolledback.json"), "w") as f:
        json.dump(res, f)
    os.remove(mark)
    print("LinPrint-Wächter: Update %s → %s zurückgerollt" % (p.get("from"), p.get("to")))
except Exception as e:
    print("LinPrint-Wächter: Zurückrollen nicht möglich: %s" % e)
sys.exit(0)
'''


def _jread(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _jwrite(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)
    own(path)


def backups_dir(cfg):
    return os.path.join(cfg.root, "backups")


def list_update_backups(cfg):
    d = backups_dir(cfg)
    try:
        names = sorted((n for n in os.listdir(d) if n.startswith("vor-update-") and n.endswith(".tar.gz")),
                       key=lambda n: (os.path.getmtime(os.path.join(d, n)), n), reverse=True)
    except OSError:
        return []
    return [{"name": n, "size": os.path.getsize(os.path.join(d, n)),
             "date": datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(d, n))).isoformat(timespec="seconds")}
            for n in names]


def update_backup(cfg, frm, to):
    """Sicherung vor jedem Update/Downgrade/Rollback: Einstellungen + Programmdatei, die letzten 3 bleiben.
    Schlägt sie fehl, wird das Update abgebrochen (PrintError)."""
    d = backups_dir(cfg)
    try:
        os.makedirs(d, mode=0o750, exist_ok=True)
        own(d)
        data, _ = make_backup(cfg)
        buf = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as src, tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for m in src.getmembers():
                tar.addfile(m, src.extractfile(m) if m.isfile() else None)
            prog = os.path.join(cfg.root, "linprint.py")
            if not os.path.exists(prog):
                prog = SCRIPT_PATH
            tar.add(prog, arcname="programm/linprint.py", recursive=False)
        safe = lambda v: re.sub(r"[^0-9A-Za-z.]", "", str(v or "?"))[:20] or "x"
        name = f"vor-update-{safe(frm)}-nach-{safe(to)}-{datetime.datetime.now():%Y%m%d-%H%M%S}.tar.gz"
        path = os.path.join(d, name)
        with open(path + ".tmp", "wb") as f:
            f.write(buf.getvalue())
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".tmp", path)
        os.chmod(path, 0o600)
        own(path)
    except Exception as e:
        raise PrintError(f"Sicherung vor dem Update fehlgeschlagen ({e}) – Update abgebrochen, nichts verändert")
    for old in list_update_backups(cfg)[UPDATE_BACKUPS_KEEP:]:
        try:
            os.remove(os.path.join(d, old["name"]))
        except OSError:
            pass
    log.info("Sicherung vor dem Update: %s", path)
    return path


def update_history(cfg):
    h = _jread(os.path.join(cfg.root, UPDATE_HISTORY), [])
    return h if isinstance(h, list) else []



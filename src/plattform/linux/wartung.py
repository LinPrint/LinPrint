# --------------------------------------------------------------------------
# 2.0.7: Wartung – Systemupdate (Debian, Ubuntu, Raspberry Pi OS) und Neustart nach Plan
# Der Dienst (ohne root) prüft Zeitplan und Druckaufträge und startet dann die feste root-Einheit.
# Die Einheit führt nur ein festes Skript aus (nie die beschreibbare linprint.py).
# --------------------------------------------------------------------------
MAINT_UNIT = "linprint-maintenance@.service"
MAINT_SCRIPT = "/usr/local/lib/linprint/maintenance.sh"
MAINT_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MAINT_STATE = {"next": None, "waiting_since": None, "last_slot": "", "running": False}


def maint_log_path(cfg):
    return os.path.join(cfg.root, "maintenance.log")


def maint_script_text():
    return r"""#!/bin/sh
# LinPrint: Wartung – Systemupdate, danach Neustart. Fest abgelegt von „sudo linprint repair“.
# Aufruf nur über linprint-maintenance@security.service bzw. @all.service.
set -u
MODE="${1:-}"
case "$MODE" in security|all) ;; *) echo "LINPRINT-MAINT-FAIL ungültiger Modus"; exit 2 ;; esac
echo "LinPrint-Wartung $(date '+%Y-%m-%d %H:%M:%S') · Modus $MODE"
. /etc/os-release 2>/dev/null || true
echo "System: ${PRETTY_NAME:-unbekannt}"
if ! command -v apt-get >/dev/null 2>&1; then
  echo "LINPRINT-MAINT-FAIL Systemupdate wird auf diesem System nicht unterstützt (kein apt)"; exit 3
fi
export DEBIAN_FRONTEND=noninteractive
APT="apt-get -q -o DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"
# 2.0.8 (Punkt 80): genug Platz? Sonst aufräumen; reicht es dann nicht → kein Update, kein Neustart
BOOT=/boot; [ -d /boot/firmware ] && mountpoint -q /boot/firmware && BOOT=/boot/firmware
free_mb() { df -Pm "$1" 2>/dev/null | awk 'NR==2 {print $4}'; }
check_space() { R=$(free_mb /); B=$(free_mb "$BOOT"); [ -z "$B" ] && B=999999; [ "${R:-0}" -ge 500 ] && [ "$B" -ge 50 ]; }
echo "STEP Speicherplatz wird geprüft"
if ! check_space; then
  echo "Wenig Platz (/ ${R:-?} MB, $BOOT ${B:-?} MB frei) – wird aufgeräumt"
  apt-get clean >/dev/null 2>&1 || true
  $APT autoremove -y --purge >/dev/null 2>&1 || true
  journalctl --vacuum-size=100M >/dev/null 2>&1 || true
  if ! check_space; then
    if [ "${R:-0}" -lt 500 ]; then echo "LINPRINT-MAINT-FAIL Nur ${R:-0} MB frei auf / – mindestens 500 MB nötig. Kein Update, kein Neustart."
    else echo "LINPRINT-MAINT-FAIL Nur ${B:-0} MB frei auf $BOOT – mindestens 50 MB nötig. Kein Update, kein Neustart."; fi
    exit 13
  fi
fi
echo "Speicherplatz: / $(free_mb /) MB, $BOOT $(free_mb "$BOOT") MB frei"
echo "STEP Paketlisten werden geladen"
$APT update || { echo "LINPRINT-MAINT-FAIL Paketlisten konnten nicht geladen werden (Internet?)"; exit 10; }
if [ "$MODE" = "security" ]; then
  PK=$(apt-get -s upgrade 2>/dev/null | awk '/^Inst / && tolower($0) ~ /security/ {print $2}' | sort -u | tr '\n' ' ')
  N=$(echo "$PK" | wc -w)
  echo "STEP Sicherheitsupdates werden installiert ($N)"
  if [ "$N" -gt 0 ]; then
    $APT install -y --only-upgrade $PK || { echo "LINPRINT-MAINT-FAIL Sicherheitsupdates fehlgeschlagen"; exit 11; }
  fi
else
  N=$(apt-get -s upgrade 2>/dev/null | grep -c '^Inst ')
  echo "STEP Updates werden installiert ($N)"
  $APT upgrade -y --with-new-pkgs || { echo "LINPRINT-MAINT-FAIL Updates fehlgeschlagen"; exit 12; }
fi
$APT autoremove -y >/dev/null 2>&1 || true
echo "LINPRINT-MAINT-OK $N"
sync
echo "STEP Neustart"
/bin/systemctl reboot
"""


def maint_unit_text(cfg):
    return f"""[Unit]
Description=LinPrint: Wartung (Systemupdate %i, danach Neustart)

[Service]
Type=oneshot
Environment=DEBIAN_FRONTEND=noninteractive
StandardOutput=truncate:{maint_log_path(cfg)}
StandardError=inherit
ExecStart=/bin/sh {MAINT_SCRIPT} %i
TimeoutStartSec=3600
"""


def install_maint_helper(cfg):
    if not is_root() or not systemd_running():
        return False
    os.makedirs(os.path.dirname(MAINT_SCRIPT), exist_ok=True)
    with open(MAINT_SCRIPT, "w") as f:
        f.write(maint_script_text())
    os.chmod(MAINT_SCRIPT, 0o755)
    with open(f"/etc/systemd/system/{MAINT_UNIT}", "w") as f:
        f.write(maint_unit_text(cfg))
    return True


def os_info():
    """2.0.7: System erkennen – Raspberry Pi OS, Debian, Ubuntu, andere."""
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', _read("/etc/os-release"), re.M))
    model = _read("/proc/device-tree/model").strip("\x00 \n")
    oid, like = osr.get("ID", "").lower(), osr.get("ID_LIKE", "").lower()
    pi = "raspberry" in model.lower()
    if oid == "raspbian" or (pi and oid == "debian" and os.path.exists("/etc/rpi-issue")):
        fam, name = "debian", "Raspberry Pi OS"
    elif oid == "ubuntu" or "ubuntu" in like:
        fam, name = "debian", "Ubuntu"
    elif oid == "debian" or "debian" in like:
        fam, name = "debian", "Debian"
    else:
        fam, name = "other", osr.get("NAME", "") or platform.system()
    mem = dict(re.findall(r"^(\w+):\s+(\d+)", _read("/proc/meminfo"), re.M))
    gb = round(int(mem.get("MemTotal", 0)) / 1048576) if mem.get("MemTotal") else 0
    hw = model or platform.machine()
    return {"id": oid, "name": name, "family": fam, "version": osr.get("VERSION_ID", ""),
            "pretty": osr.get("PRETTY_NAME", name), "codename": osr.get("VERSION_CODENAME", ""),
            "hardware": hw + (f", {gb} GB" if gb else ""), "pi": pi,
            "apt": fam == "debian" and shutil.which("apt-get") is not None}


def maint_cfg(cfg):
    g = lambda k: cfg.get("maintenance", k, DEFAULTS["maintenance"][k])
    t = g("time") if re.fullmatch(r"\d{1,2}:\d{2}", g("time")) else "02:00"
    try:
        md = min(28, max(1, int(g("monthday"))))
    except ValueError:
        md = 1
    mode = g("mode") if g("mode") in ("off", "reboot", "update_reboot") else "off"
    return {"mode": mode, "updates": "all" if g("updates") == "all" else "security",
            "interval": g("interval") if g("interval") in ("daily", "weekly", "monthly") else "weekly",
            "weekday": g("weekday") if g("weekday") in MAINT_DAYS else "sun", "monthday": md, "time": t}


def maint_next(cfg, now=None):
    """Nächster geplanter Zeitpunkt (datetime) oder None."""
    m = maint_cfg(cfg)
    if m["mode"] == "off":
        return None
    now = now or datetime.datetime.now()
    hh, mm = (int(x) for x in m["time"].split(":"))
    for add in range(0, 63):
        d = (now + datetime.timedelta(days=add)).date()
        if m["interval"] == "weekly" and MAINT_DAYS[d.weekday()] != m["weekday"]:
            continue
        if m["interval"] == "monthly" and d.day != m["monthday"]:
            continue
        t = datetime.datetime.combine(d, datetime.time(hh % 24, mm % 60))
        if t > now - datetime.timedelta(minutes=30):
            return t
    return None


def maint_set(cfg, data, user="-"):
    m = maint_cfg(cfg)
    for k in ("mode", "updates", "interval", "weekday", "monthday", "time"):
        if k in data and data[k] is not None:
            v = str(data[k]).strip()
            if k == "time":
                mt = re.fullmatch(r"(\d{1,2}):(\d{2})", v)
                if not mt or int(mt.group(1)) > 23 or int(mt.group(2)) > 59:
                    raise ValueError("Uhrzeit bitte als HH:MM, z.B. 02:00")
                v = f"{int(mt.group(1)):02d}:{mt.group(2)}"
            elif k == "monthday":
                if not v.isdigit() or not 1 <= int(v) <= 28:
                    raise ValueError("Tag im Monat: 1–28")
            elif k == "mode" and v not in ("off", "reboot", "update_reboot"):
                raise ValueError("Modus: off, reboot oder update_reboot")
            elif k == "updates" and v not in ("security", "all"):
                raise ValueError("Updates: security oder all")
            elif k == "interval" and v not in ("daily", "weekly", "monthly"):
                raise ValueError("Rhythmus: daily, weekly oder monthly")
            elif k == "weekday" and v not in MAINT_DAYS:
                raise ValueError("Wochentag: " + ", ".join(MAINT_DAYS))
            cfg.set("maintenance", k, v)
    new = maint_cfg(cfg)
    if new["mode"] == "update_reboot" and not os_info()["apt"]:
        raise PrintError("Systemupdate wird auf diesem System nicht unterstützt – nur „Neustart“ möglich")
    cfg.save()
    log_audit(cfg, user, "ADMIN", "SETTINGS_CHANGED", {"maintenance": {k: new[k] for k in new if new[k] != m[k]}})
    log.info("Wartung: %s", maint_summary(cfg))
    return maint_info(cfg)


def maint_summary(cfg):
    m = maint_cfg(cfg)
    if m["mode"] == "off":
        return "aus"
    what = "Systemupdate (" + ("nur Sicherheitsupdates" if m["updates"] == "security" else "alle Updates") + ") und Neustart" \
        if m["mode"] == "update_reboot" else "nur Neustart"
    days = dict(zip(MAINT_DAYS, ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]))
    when = {"daily": f"täglich {m['time']}", "weekly": f"jeden {days[m['weekday']]} {m['time']}",
            "monthly": f"monatlich am {m['monthday']}. um {m['time']}"}[m["interval"]]
    return f"{what}, {when}"


def maint_unit_state(cfg):
    st = {"active": "inactive", "result": ""}
    for inst in ("security", "all"):
        try:
            out = subprocess.run(["systemctl", "show", "-p", "ActiveState,Result", f"linprint-maintenance@{inst}.service"],
                                 capture_output=True, text=True, timeout=5).stdout
            kv = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
            if kv.get("ActiveState") in ("activating", "active", "failed"):
                return {"active": kv.get("ActiveState"), "result": kv.get("Result", "")}
        except (OSError, subprocess.SubprocessError):
            pass
    return st


def maint_progress(cfg):
    lines = _read(maint_log_path(cfg)).splitlines()
    us = maint_unit_state(cfg)
    steps = [l[5:] for l in lines if l.startswith("STEP ")]
    fail = next((l.split(" ", 1)[1] if " " in l else "Fehlgeschlagen" for l in lines if l.startswith("LINPRINT-MAINT-FAIL")), "")
    okl = any(l.startswith("LINPRINT-MAINT-OK") for l in lines)
    running = us["active"] == "activating" or MAINT_STATE["running"]
    pct = 5 if running else 0
    if steps:
        pct = {"Speicherplatz wird geprüft": 8, "Paketlisten werden geladen": 15, "Neustart": 98}.get(steps[-1], 50)
    if okl:
        pct = 96
    return {"running": running, "pct": pct, "step": steps[-1] if steps else ("Wird vorbereitet" if running else ""),
            "error": fail or ("Wartung fehlgeschlagen" if us["active"] == "failed" else ""), "ok": okl,
            "log": [l for l in lines if not l.startswith(("STEP ", "LINPRINT-MAINT-"))][-40:]}


def disk_free():
    """2.0.8 (Punkt 80): freier Platz auf / und /boot (bzw. /boot/firmware) in MB."""
    out = {}
    boot = "/boot/firmware" if os.path.ismount("/boot/firmware") else "/boot"
    for k, p in (("root", "/"), ("boot", boot)):
        try:
            st = os.statvfs(p)
            out[k] = int(st.f_bavail * st.f_frsize / 1048576)
        except OSError:
            out[k] = None
    out["boot_path"] = boot
    out["low"] = (out["root"] is not None and out["root"] < 500) or (out["boot"] is not None and out["boot"] < 50
                                                                      and os.path.ismount(boot))
    out["warn"] = out["root"] is not None and out["root"] < 1024
    return out


def maint_check_updates(cfg):
    """Verfügbare Updates zählen – ohne root, aus den vorhandenen Paketlisten (Stand siehe „lists“)."""
    oi = os_info()
    if not oi["apt"]:
        return {"supported": False, "total": 0, "security": 0, "lists": "", "disk": disk_free()}
    try:
        out = subprocess.run(["apt-get", "-s", "-o", "Debug::NoLocking=1", "upgrade"], capture_output=True, text=True,
                             timeout=120, env=dict(os.environ, LC_ALL="C")).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise PrintError(f"Updates konnten nicht geprüft werden: {e}")
    inst = [l for l in out.splitlines() if l.startswith("Inst ")]
    try:
        lists = datetime.datetime.fromtimestamp(os.path.getmtime("/var/lib/apt/lists")).isoformat(timespec="minutes")
    except OSError:
        lists = ""
    return {"supported": True, "total": len(inst), "security": sum(1 for l in inst if "security" in l.lower()), "lists": lists,
            "disk": disk_free()}


def maint_info(cfg):
    n = maint_next(cfg)
    last = {}
    try:
        with open(os.path.join(cfg.root, "maintenance.json"), encoding="utf-8") as f:
            last = json.load(f)
    except (OSError, ValueError):
        pass
    return {**maint_cfg(cfg), "summary": maint_summary(cfg), "next": n.isoformat(timespec="minutes") if n else "",
            "os": os_info(), "last": last, "disk": disk_free(), "helper": os.path.exists(f"/etc/systemd/system/{MAINT_UNIT}") and os.path.exists(MAINT_SCRIPT),
            "progress": maint_progress(cfg)}


def _maint_save_last(cfg, d):
    try:
        p = os.path.join(cfg.root, "maintenance.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        if is_root():
            own(p)
    except OSError as e:
        log.warning("Wartung: Ergebnis nicht gespeichert: %s", e)


def maint_run(cfg, user="system", via="plan", mode=None):
    """Wartung jetzt ausführen: Sicherung → (Systemupdate →) Neustart. Gibt {started, what} zurück."""
    m = maint_cfg(cfg)
    mode = mode or m["mode"]
    if mode == "off":
        raise PrintError("Wartung ist ausgeschaltet")
    if MAINT_STATE["running"] or maint_unit_state(cfg)["active"] == "activating":
        raise PrintError("Die Wartung läuft bereits")
    MAINT_STATE["running"] = True
    try:
        try:
            bk = update_backup(cfg, VERSION, "wartung")
        except Exception as e:
            bk = ""
            log.warning("Wartung: Sicherung fehlgeschlagen: %s", e)
        _maint_save_last(cfg, {"time": datetime.datetime.now().isoformat(timespec="seconds"), "mode": mode, "via": via,
                               "user": user, "updates": m["updates"], "result": "running", "backup": os.path.basename(bk or "")})
        log_audit(cfg, user, "ADMIN", "DEVICE_REBOOT", {"maintenance": mode, "via": via})
        if mode == "reboot":
            log.warning("Wartung (%s): Gerät wird neu gestartet", via)
            do_restart(cfg, "device", user, "Wartung")
            return {"started": True, "what": "reboot"}
        if not os.path.exists(f"/etc/systemd/system/{MAINT_UNIT}") or not os.path.exists(MAINT_SCRIPT):
            raise PrintError("Systemupdate aus LinPrint ist noch nicht eingerichtet. Einmalig auf dem Gerät: sudo linprint repair")
        STATS.flush()
        unit = f"linprint-maintenance@{m['updates']}.service"
        r = subprocess.run(["systemctl", "start", "--no-block", unit], capture_output=True, text=True, timeout=20)
        if r.returncode != 0:
            raise PrintError("Wartung konnte nicht gestartet werden: " + (r.stderr.strip() or r.stdout.strip())[:200]
                             + " – auf dem Gerät: sudo linprint repair")
        log.warning("Wartung (%s): Systemupdate (%s) gestartet, danach Neustart", via, m["updates"])
        return {"started": True, "what": "update_reboot"}
    except Exception as e:
        MAINT_STATE["running"] = False
        _maint_save_last(cfg, {"time": datetime.datetime.now().isoformat(timespec="seconds"), "mode": mode, "via": via,
                               "result": "error", "error": str(e)[:300]})
        raise


def maint_report_after_boot(cfg):
    """Nach dem Start: Ergebnis der letzten Wartung protokollieren, Selbsttest, Meldung bei Fehler."""
    path = os.path.join(cfg.root, "maintenance.json")
    try:
        with open(path, encoding="utf-8") as f:
            last = json.load(f)
    except (OSError, ValueError):
        return
    if last.get("result") != "running":
        return
    pr = maint_progress(cfg)
    if pr["running"]:
        return
    try:
        up = float(_read("/proc/uptime", "0").split()[0])
    except (ValueError, IndexError):
        up = 9e9
    rebooted = up < 1800
    err = pr["error"] if last.get("mode") == "update_reboot" else ""
    if not err and not rebooted:
        err = "Das Gerät wurde nicht neu gestartet"
    zebras = [p for p in cfg.manual_printers() if p.get("language") == "zpl"]
    down = []
    for p in zebras:
        try:
            if p.get("conn") != "usb" and not tcp_reachable(p.get("ip", ""), p.get("port", "9100")):
                down.append(p["name"])
        except Exception:
            pass
    last.update(result="error" if err else "ok", error=err, finished=datetime.datetime.now().isoformat(timespec="seconds"),
                printers_down=down)
    _maint_save_last(cfg, last)
    if err:
        log.error("Wartung fehlgeschlagen: %s", err)
        NOTICES.add("Wartung fehlgeschlagen", err, "maint-card", "warn")
        ALERTS.safe_send(cfg, "Wartung fehlgeschlagen", f"{err}\nProtokoll: Einstellungen → Wartung.")
    else:
        log.info("Wartung OK (%s)%s", "Systemupdate und Neustart" if last.get("mode") == "update_reboot" else "Neustart",
                 f" – nicht erreichbar: {', '.join(down)}" if down else "")
        if down:
            NOTICES.add("Nach der Wartung nicht erreichbar", ", ".join(down), "raw-card", "warn")


def maint_tick(cfg):
    """Jede Minute: geplante Wartung auslösen – nur wenn nichts gedruckt wird (max. 30 Min. warten)."""
    m = maint_cfg(cfg)
    if m["mode"] == "off" or MAINT_STATE["running"]:
        MAINT_STATE["waiting_since"] = None
        return
    now = datetime.datetime.now()
    n = maint_next(cfg, now)
    if not n or now < n:
        return
    slot = n.isoformat(timespec="minutes")
    if MAINT_STATE["last_slot"] == slot:
        return
    try:
        up = float(_read("/proc/uptime", "0").split()[0])
    except (ValueError, IndexError):
        up = 9e9
    if up < 3600:
        MAINT_STATE["last_slot"] = slot
        log.info("Wartung %s übersprungen: Gerät wurde vor weniger als einer Stunde neu gestartet", slot)
        return
    recent = now - datetime.timedelta(minutes=2)
    busy = len(QUEUE.snapshot()) > 0 or any(j.get("status") == "pending" or str(j.get("time", "")) >= recent.isoformat(timespec="seconds")
                                            for j in list(JOBS)[:10])
    if busy:
        MAINT_STATE["waiting_since"] = MAINT_STATE["waiting_since"] or now
        if now - MAINT_STATE["waiting_since"] > datetime.timedelta(minutes=30):
            MAINT_STATE.update(last_slot=slot, waiting_since=None)
            log.warning("Wartung %s übersprungen: es wurde noch gedruckt", slot)
            _maint_save_last(cfg, {"time": now.isoformat(timespec="seconds"), "mode": m["mode"], "via": "plan",
                                   "result": "skipped", "error": "Druckaufträge liefen – übersprungen"})
        return
    MAINT_STATE.update(last_slot=slot, waiting_since=None)
    try:
        maint_run(cfg, "system", "plan")
    except Exception as e:
        log.error("Wartung %s: %s", slot, e)
        NOTICES.add("Wartung fehlgeschlagen", str(e)[:300], "maint-card", "warn")
        ALERTS.safe_send(cfg, "Wartung fehlgeschlagen", str(e))


def ensure_root_helpers(cfg, quiet=True):
    """2.0.5: Jeder Befehl als root trägt fehlende Helfer still nach (z.B. nach einem Web-Update)."""
    if not is_root() or not systemd_running() or not os.path.isdir(cfg.root):
        return False
    try:
        if root_helpers_missing() and install_cups_helper(cfg):
            if not quiet:
                ok("Helfer für Installation/Deinstallation aus dem Browser eingerichtet")
            return True
    except OSError:
        pass
    return False


def cmd_repair(cfg, args):
    """Legt die festen Helfer neu ab (CUPS installieren/deinstallieren aus dem Browser, Start-Helfer)."""
    need_root("repair")
    if not systemd_running():
        raise SystemExit("systemd läuft nicht – Helfer werden nicht gebraucht")
    install_cups_helper(cfg)
    try:
        install_boot_helper(cfg)
    except Exception:
        pass
    try:   # 2.1.0: CUPS soll gedruckte Dokumente nicht aufbewahren
        if cups_stop_keeping_files():
            _run(["systemctl", "try-restart", "cups"], timeout=30)
            ok("CUPS bewahrt gedruckte Dokumente nicht mehr auf (PreserveJobFiles No)")
    except Exception as e:
        log.warning("CUPS-Einstellung PreserveJobFiles nicht geändert: %s", e)
    ok("Helfer eingerichtet – CUPS lässt sich jetzt im Browser installieren und deinstallieren")


def install_cups_helper(cfg):
    """Einheit + polkit-Regel ablegen (nur als root, z.B. bei install/pkg configure)."""
    if not is_root() or not systemd_running():
        return False
    with open(f"/etc/systemd/system/{CUPS_UNIT}", "w") as f:
        f.write(cups_unit_text(cfg))
    with open(f"/etc/systemd/system/{CUPS_REMOVE_UNIT}", "w") as f:
        f.write(cups_remove_unit_text(cfg))
    install_maint_helper(cfg)   # 2.0.7: Wartung (Systemupdate + Neustart)
    if os.path.isdir("/etc/polkit-1/rules.d"):   # CUPS-Installation + Gerät neu starten
        with open(CUPS_POLKIT, "w") as f:
            f.write(cups_polkit_text())
    subprocess.run(["systemctl", "daemon-reload"], capture_output=True)
    return True


CUPS_STEPS = [("Paketlisten werden geladen", r"^(Hit|Get|Ign|Holen|OK):"), ("Pakete werden heruntergeladen", r"^(Get|Holen):\d+"),
              ("Pakete werden entpackt", r"^(Unpacking|Entpacken)"), ("Pakete werden eingerichtet", r"^(Setting up|Einrichten)"),
              ("CUPS wird gestartet", r"Created symlink|Synchronizing state")]


def cups_install_state(cfg):
    """Fortschritt der Installation aus Log + Zustand der Einheit (läuft auch weiter, wenn der Browser zu ist)."""
    active, result = "inactive", ""
    try:
        out = subprocess.run(["systemctl", "show", "-p", "ActiveState,Result", CUPS_UNIT], capture_output=True,
                             text=True, timeout=5).stdout
        kv = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
        active, result = kv.get("ActiveState", "inactive"), kv.get("Result", "")
    except (OSError, subprocess.SubprocessError):
        pass
    lines = _read(cups_log_path(cfg)).splitlines()
    pct, step = 2, "Wird vorbereitet"
    total_pk = max(len(CUPS_PACKAGES), sum(1 for l in lines if re.match(r"^(Get|Holen):\d+", l)) or 1)
    unpack = sum(1 for l in lines if re.match(r"^(Unpacking|Entpacken)", l))
    setup = sum(1 for l in lines if re.match(r"^(Setting up|Einrichten)", l))
    if lines:
        pct, step = 8, CUPS_STEPS[0][0]
    if any(re.match(r"^(Get|Holen):\d+", l) for l in lines):
        pct, step = 15, CUPS_STEPS[1][0]
    if unpack:
        pct, step = 30 + int(30 * min(1, unpack / total_pk)), CUPS_STEPS[2][0]
    if setup:
        pct, step = 60 + int(35 * min(1, setup / total_pk)), CUPS_STEPS[3][0]
    installed = cups_available()
    running = active == "activating"
    failed = active == "failed" or result not in ("", "success")
    if installed and not running and not failed:
        pct, step = 100, "Fertig – CUPS ist installiert"
    err = ""
    if failed:
        err = "\n".join(l for l in lines[-6:] if l.strip()) or "Installation fehlgeschlagen"
    return {"running": running, "pct": pct, "step": step, "installed": installed, "error": err,
            "helper": os.path.exists(f"/etc/systemd/system/{CUPS_UNIT}"), "packages": CUPS_PACKAGES}


def cups_install_start(cfg):
    """Startet die feste Installations-Einheit (der Dienst selbst hat keine root-Rechte)."""
    if cups_available():
        return {"started": False, "installed": True}
    if not os.path.exists(f"/etc/systemd/system/{CUPS_UNIT}"):
        raise PrintError("Installation aus dem Browser ist noch nicht eingerichtet. Einmalig auf dem Gerät: sudo linprint repair")
    r = subprocess.run(["systemctl", "start", "--no-block", CUPS_UNIT], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise PrintError("CUPS-Installation konnte nicht gestartet werden: " + (r.stderr.strip() or r.stdout.strip())[:200]
                         + " – auf dem Gerät: sudo linprint cups on")
    cfg.set("cups", "enabled", "true")
    cfg.save()
    log.warning("CUPS-Installation gestartet (Pakete: %s)", ", ".join(CUPS_PACKAGES))
    return {"started": True}


def cups_remove_state(cfg):
    """Fortschritt der Deinstallation (läuft als feste Einheit weiter, auch wenn der Browser zu ist)."""
    active, result = "inactive", ""
    try:
        out = subprocess.run(["systemctl", "show", "-p", "ActiveState,Result", CUPS_REMOVE_UNIT], capture_output=True,
                             text=True, timeout=5).stdout
        kv = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
        active, result = kv.get("ActiveState", "inactive"), kv.get("Result", "")
    except (OSError, subprocess.SubprocessError):
        pass
    lines = _read(cups_remove_log_path(cfg)).splitlines()
    removing = sum(1 for l in lines if re.match(r"^(Removing|Purging|Entfernen|Vollständiges Entfernen)", l))
    running, failed, installed = active == "activating", active == "failed" or result not in ("", "success"), cups_available()
    pct, step = (5, "Wird vorbereitet") if running else (0, "")
    if removing:
        pct, step = 20 + int(70 * min(1, removing / (2 * len(CUPS_PACKAGES)))), "Pakete werden entfernt"
    if not installed and not running and not failed:
        pct, step = 100, "Fertig – CUPS ist deinstalliert"
    return {"running": running, "pct": pct, "step": step, "installed": installed,
            "error": ("\n".join(l for l in lines[-6:] if l.strip()) or "Deinstallation fehlgeschlagen") if failed else "",
            "helper": os.path.exists(f"/etc/systemd/system/{CUPS_REMOVE_UNIT}")}


def cups_job_report(cfg):
    """2.0.7: Ergebnis von CUPS-Installation/-Deinstallation nach dem Neustart einmal protokollieren
    (der Dienst wird am Ende neu gestartet – vorher ging die Abschlussmeldung verloren)."""
    mark = os.path.join(cfg.root, "cups-job.done")
    done = _read(mark).strip()
    for unit, path, what in ((CUPS_UNIT, cups_log_path(cfg), "Installation"),
                             (CUPS_REMOVE_UNIT, cups_remove_log_path(cfg), "Deinstallation")):
        try:
            mt = str(int(os.path.getmtime(path)))
        except OSError:
            continue
        key = f"{unit}:{mt}"
        if key in done:
            continue
        st = cups_install_state(cfg) if unit == CUPS_UNIT else cups_remove_state(cfg)
        if st.get("running"):
            continue
        if st.get("error"):
            log.error("CUPS-%s fehlgeschlagen: %s", what, st["error"].replace("\n", " | ")[:300])
            NOTICES.add(f"CUPS-{what} fehlgeschlagen", st["error"][:300], "sys-card")
        else:
            log.info("CUPS-%s abgeschlossen", what)
        log_audit(cfg, "system", "ADMIN", "SETTINGS_CHANGED", {"cups": what.lower(), "ok": not st.get("error")})
        done += key + "\n"
    try:
        with open(mark, "w", encoding="utf-8") as f:
            f.write("\n".join(done.splitlines()[-10:]) + "\n")
    except OSError:
        pass


def cups_remove_start(cfg):
    if not cups_available():
        return {"started": False, "installed": False}
    if not os.path.exists(f"/etc/systemd/system/{CUPS_REMOVE_UNIT}"):
        raise PrintError("Deinstallation aus dem Browser ist noch nicht eingerichtet. Einmalig auf dem Gerät: sudo linprint repair")
    cfg.set("cups", "enabled", "false")
    doc = cfg.get("printers", "document")
    if doc and doc not in {p["name"] for p in cfg.manual_printers()}:
        cfg.set("printers", "document", "")
    cfg.save()
    r = subprocess.run(["systemctl", "start", "--no-block", CUPS_REMOVE_UNIT], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise PrintError("CUPS-Deinstallation konnte nicht gestartet werden: " + (r.stderr.strip() or r.stdout.strip())[:200]
                         + " – auf dem Gerät: sudo linprint cups off --purge")
    log.warning("CUPS-Deinstallation gestartet (Pakete: %s)", ", ".join(CUPS_PACKAGES))
    return {"started": True}


def restart_risk_lines(risk):
    li = []
    if risk.get("queue"):
        li.append(f"{risk['queue']} wartende Aufträge in der Warteschlange gehen verloren.")
    if risk.get("reprint"):
        li.append(f"„Nochmals drucken“ ist danach leer ({risk['reprint']} Aufträge).")
    return li


RESET_PARTS = {   # 2.0.5: „Konfiguration zurücksetzen“ (nur im Debugging-Modus) – Standardauswahl in Klammern
    "printers": "Drucker (Etiketten- und Büro-Drucker)",            # an
    "settings": "Einstellungen (Funktionen, RMM, Benachrichtigungen, Sicherheit, Ansicht)",   # an
    "pcs": "Arbeitsplätze und PCs",                                   # an
    "stats": "Statistik, Letzte Drucke und Meldungen",               # an
    "notes": "Debugging-Notizen",                                     # an
    "praxis": "Praxis-Stammdaten",                                    # aus
    "statuspage": "Statusseite (Logo, Name, Hinweis, Support)",      # aus
    "certs": "Zertifikate (neu erzeugen – alle PCs müssen neu importieren)",   # aus
}
RESET_DEFAULT = ("printers", "settings", "pcs", "stats", "notes")
# bleibt immer: IP/Netzwerk, Ports, Admin-Konto mit Passwort; dazu Update-Kanal und Debugging-Modus (sonst wäre der Test-Pi „weg“)
RESET_KEEP = {("security", "web_user"), ("security", "web_password_hash"), ("security", "session_secret"),
              ("general", "config_version"), ("update", "repo"), ("update", "channel"), ("features", "debug_mode")}


def config_reset(cfg, parts, user="-"):
    """Ausgewählte Teile auf den Zustand einer Neuinstallation zurücksetzen. Vorher automatische Sicherung."""
    if not cfg.getbool("features", "debug_mode"):
        raise PrintError("Zurücksetzen ist nur im Debugging-Modus möglich (sudo linprint feature debug_mode on)")
    parts = [p for p in parts if p in RESET_PARTS]
    if not parts:
        raise PrintError("Nichts ausgewählt")
    backup = update_backup(cfg, VERSION, "reset")
    rm = lambda p: os.path.exists(p) and os.remove(p)
    if "printers" in parts:
        cfg.save_manual_printers([])
        cfg.set("printers", "label", "")
        cfg.set("printers", "document", "")
    if "settings" in parts:
        for sec, opts in DEFAULTS.items():
            if sec in ("network", "status") or not isinstance(opts, dict):
                continue
            for k, v in opts.items():
                if ((sec, k) not in RESET_KEEP and not (sec == "printers" and k in ("label", "document"))
                        and not (sec == "general" and k in ("site_name", "logo_type"))):   # gehören zur Statusseite
                    cfg.set(sec, k, str(v))
        cfg.set("features", "debug_mode", "true")
    if "statuspage" in parts:
        for k, v in (DEFAULTS.get("status") or {}).items():
            cfg.set("status", k, str(v))
        for k in ("site_name", "logo_type"):
            cfg.set("general", k, str(DEFAULTS["general"].get(k, "")))
        lp = logo_path(cfg)
        if os.path.isdir(lp):
            shutil.rmtree(lp, ignore_errors=True)
        elif os.path.exists(lp):
            os.remove(lp)
    if "pcs" in parts:
        rm(stations_path(cfg))
        rm(pcs_path(cfg))
    if "praxis" in parts:
        rm(praxis_path(cfg))
    if "notes" in parts:
        rm(debug_notes_path(cfg))
    if "stats" in parts:
        with STATS.lock:
            STATS.data = {"days": {}}
            STATS.dirty = True
        STATS.flush()
        JOBS.clear()
        NOTICES.dismiss("", everything=True)
    if "certs" in parts:
        cfg.set("security", "cert_mode", "self")
        for p in (cfg.cert_file, os.path.join(os.path.dirname(cfg.cert_file), "server.key")) + tuple(ca_paths(cfg)):
            rm(p)
    cfg.save()
    log_audit(cfg, user, "ADMIN", "CONFIG_RESET", {"parts": parts, "backup": os.path.basename(backup or "")})
    log.warning("Konfiguration zurückgesetzt (%s) von %s – Sicherung: %s", ", ".join(parts), user, backup)
    return {"parts": parts, "backup": os.path.basename(backup or "")}


def do_restart(cfg, target, user="-", via="web"):
    """target 'service' (LinPrint, ~5 s) oder 'device' (Pi, ~1 Min.). Gibt True zurück, wenn ausgelöst."""
    risk = queue_risk(cfg)
    if target == "device":
        log_audit(cfg, user, "ADMIN", "DEVICE_REBOOT", {"via": via, **risk})
        log.warning("Gerät wird neu gestartet (%s, %s)", user, via)

        def go():
            STATS.flush()
            r = subprocess.run(["systemctl", "reboot"], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                log.error("Neustart des Geräts nicht erlaubt: %s", (r.stderr or r.stdout).strip()[:200])
                NOTICES.add("Gerät konnte nicht neu gestartet werden",
                            "Keine Berechtigung – einmalig auf dem Gerät: sudo linprint service install", "", "warn")
        t = threading.Timer(2.0, go)
        t.daemon = True
        t.start()
        return True
    log_audit(cfg, user, "ADMIN", "SERVICE_RESTART", {"via": via, **risk})
    log.warning("LinPrint wird neu gestartet (%s, %s)", user, via)
    return restart_self_later(2.0)


def cmd_restart(cfg, args):
    dev = getattr(args, "device", False)
    what = ("Raspberry Pi" if is_raspberry_pi() else "Gerät") + " neu starten" if dev else "LinPrint neu starten"
    s = fetch_summary(cfg) or {}
    q = s.get("queue") if isinstance(s.get("queue"), int) else 0
    print(f"\n  {color('1', what)}")
    print("     · " + ("Das Gerät ist etwa 1 Minute nicht erreichbar – Drucken geht in dieser Zeit nicht."
                       if dev else "Der Druckdienst ist einige Sekunden nicht erreichbar."))
    if q:
        print(color("33", f"     · {q} wartende Aufträge in der Warteschlange gehen verloren."))
    print(color("2", "     · „Nochmals drucken“ ist danach leer."))
    word = "reboot" if dev else "restart"
    if not getattr(args, "yes", False):
        if not sys.stdin.isatty() and os.environ.get("LINPRINT_CONSOLE") != "1":
            raise SystemExit("Ohne Terminal nur mit --yes")
        try:
            typed = input(f"  Zum Bestätigen „{word}“ eintippen: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            typed = ""
        if typed != word:
            raise SystemExit("Abgebrochen – nichts verändert.")
    if not is_root():   # z.B. Web-Konsole (Dienst-Benutzer): über den laufenden Dienst auslösen
        r = internal_call(cfg, "/internal/restart", {"target": "device" if dev else "service"})
        if not r or not r.get("ok"):
            raise SystemExit((r or {}).get("error") or "Neustart nicht möglich – sudo linprint restart" + (" --device" if dev else ""))
        ok("Neustart ausgelöst" + (" – das Gerät startet neu." if dev else " – LinPrint ist in wenigen Sekunden wieder da."))
        return
    log_audit(cfg, actor(), "ADMIN", "DEVICE_REBOOT" if dev else "SERVICE_RESTART", {"via": "shell"})
    if dev:
        ok("Gerät startet neu …")
        subprocess.run(["systemctl", "reboot"])
        return
    if service_state()[1] != "active" and service_state()[0] != "enabled":
        raise SystemExit("Der Dienst ist nicht eingerichtet – sudo linprint service install")
    systemctl("restart", "linprint")
    for _ in range(20):
        time.sleep(0.5)
        if fetch_summary(cfg):
            break
    ok("LinPrint neu gestartet" if fetch_summary(cfg) else "Neustart ausgelöst – Dienst antwortet noch nicht (linprint service logs)")


def cmd_cups(cfg, args):
    a = args.action
    if a == "install":   # 2.0.7: gleiche Wörter wie in der Weboberfläche
        a = args.action = "on"
    elif a == "remove":
        a, args.action, args.purge = "off", "off", True
    if a == "status":
        st = "installiert" if cups_available() else "nicht installiert"
        print(f"Büro-/Dokumentdrucker (CUPS): {color('32', 'Ein') if cfg.getbool('cups', 'enabled') else color('2', 'Aus')} · {st}")
        if cups_available():
            for p in cups_printers():
                print(f"  {p['name']:<24} {p['status_text']:<12} {color('2', p['uri'])}")
        return
    need_root(f"cups {a}")
    if a == "on":
        if not cups_available():
            print(f"  CUPS wird installiert: {', '.join(CUPS_PACKAGES)}")
            env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
            for cmd in (["apt-get", "-o", "DPkg::Lock::Timeout=300", "update"],
                        ["apt-get", "-o", "DPkg::Lock::Timeout=300", "install", "-y", "--no-install-recommends"] + CUPS_PACKAGES):
                if subprocess.run(cmd, env=env).returncode != 0:
                    raise SystemExit("Installation fehlgeschlagen – Internet/Paketquellen prüfen.")
            subprocess.run(["systemctl", "enable", "--now", "cups"])
        grp = cups_admin_group()
        if grp and service_ids():
            subprocess.run(["usermod", "-aG", grp, SERVICE_USER])
        install_cups_helper(cfg)
        cfg.set("cups", "enabled", "true")
        cfg.save()
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"cups": "on", "via": "shell"})
        ok("Büro-/Dokumentdrucker (CUPS): Ein")
    else:
        if args.purge:
            print(color("1;31", "\n  ⚠  CUPS wird deinstalliert – alle Büro-/Dokumentdrucker (Warteschlangen) werden gelöscht."))
            if not args.yes and not ask_confirm("  Wirklich deinstallieren?"):
                raise SystemExit("Abgebrochen – nichts verändert.")
        cfg.set("cups", "enabled", "false")
        for k in ("document",):
            if cfg.get("printers", k) and cfg.get("printers", k) not in {p["name"] for p in cfg.manual_printers()}:
                cfg.set("printers", k, "")
        cfg.save()
        if args.purge:
            env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
            subprocess.run(["apt-get", "purge", "-y"] + CUPS_PACKAGES, env=env)
            subprocess.run(["apt-get", "autoremove", "-y"], env=env)
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"cups": "off", "purge": bool(args.purge), "via": "shell"})
        ok("Büro-/Dokumentdrucker (CUPS): Aus" + (" – CUPS deinstalliert" if args.purge else " (CUPS bleibt installiert)"))
    if service_state()[1] == "active":
        systemctl("restart", "linprint")


def cmd_add_cups(cfg, args):
    if not cups_available():
        raise SystemExit("CUPS ist nicht installiert – zuerst: sudo linprint cups on")
    name, uri, model = args.name, args.uri, args.model
    if not uri:   # linprint add-cups 192.168.1.40 → prüfen, URI und kurzen Namen vorschlagen
        try:
            e = probe_host(cfg, name)
        except OSError as ex:
            raise SystemExit(f"{name}: nicht auflösbar ({ex})")
        if not e.get("reachable"):
            raise SystemExit(f"{name}: keine Druckerports erreichbar (631/9100/515) – Drucker eingeschaltet, IP richtig?")
        if e.get("configured"):
            raise SystemExit(f"{name} ist schon eingerichtet als „{e['configured']}“.")
        u = e.get("uris", {})
        uri = u.get("ipps") or u.get("ipp") or u.get("socket") or u.get("lpd")
        if model == "everywhere" and not (u.get("ipp") or u.get("ipps")):
            model = "raw" if e.get("label") else "everywhere"
        sug = args.newname or e.get("suggested_name") or "Buerodrucker"
        print(f"  Gefunden: {color('1', e.get('title') or name)}  ({uri})")
        if not args.newname and not args.yes and sys.stdin.isatty():
            sug = ask("Name", sug) or sug
        name = sug
    name = cups_add(cups_name(name), uri, model, args.description or "", args.location or "")
    print(f"  {color('32', '✓')} Büro-/Dokumentdrucker „{name}“ angelegt ({uri}, Treiber: {model}).")
    if getattr(args, "default", False):
        cfg.set("printers", "document", name)
        cfg.save()
        print(f"  {color('32', '✓')} Standard für Dokumente: {name}")
    log_audit(cfg, actor(), "ADMIN", "PRINTER_CREATED", {"name": name, "uri": uri, "via": "shell"})


def cmd_drivers(cfg, args):
    for d in cups_drivers(" ".join(args.query)):
        print(f"{d['model']:<60} {d['desc']}")


def cmd_user(cfg, args):
    """2.0.8 (Punkt 82): 2FA in der Shell. Einrichten und Zurücksetzen nur direkt am Gerät bzw. per SSH."""
    admin = cfg.get("security", "web_user", "")
    name = args.name or admin
    if args.action != "status" and name != admin:
        raise SystemExit(f"Unbekanntes Konto „{name}“ – Admin-Konto ist „{admin or '–'}“")
    st = tfa_status(cfg)
    if args.action == "status":
        print(color("1", "Zwei-Faktor-Anmeldung"))
        print(f"  {admin or '–':<16} {color('32', 'aktiv') if st['enabled'] else color('33', 'nicht eingerichtet')}"
              + (f" · seit {st['since'][:10]} · {st['codes_left']} Notfallcodes übrig" if st["enabled"] else ""))
        print(f"  Pflicht: {'ja' + (' (gehärteter Modus)' if st['hardened'] else '') if st['required'] else 'nein'}"
              f" · Gerät vertrauen: {str(st['trust_days']) + ' Tage' if st['trust_days'] else 'aus'}")
        print(color("2", "  Einrichten: sudo linprint user 2fa setup · Notfall: sudo linprint user 2fa reset"))
        return
    if os.environ.get("LINPRINT_CONSOLE"):
        raise SystemExit("Aus Sicherheitsgründen nur direkt am Gerät oder per SSH – nicht in der Web-Konsole.")
    need_root(f"user 2fa {args.action}")
    if not admin:
        raise SystemExit("Noch kein Admin-Konto – zuerst: sudo linprint passwd")
    if args.action == "setup":
        if st["enabled"]:
            raise SystemExit("2FA ist bereits eingerichtet. Neu einrichten: zuerst sudo linprint user 2fa reset")
        s = tfa_setup_start(cfg)
        print(color("1", f"\n  2FA einrichten für „{admin}“") + "\n  Mit der Authenticator-App scannen:\n")
        print(qr_terminal(s["uri"]))
        print(f"\n  Oder Schlüssel eingeben: {color('1', s['secret'])}\n")
        for _ in range(3):
            code = input("  Code aus der App (6 Ziffern): ").strip()
            try:
                codes = tfa_setup_finish(cfg, code, actor())
                break
            except PrintError as e:
                print(color("31", "  " + str(e)))
        else:
            raise SystemExit("Abgebrochen – 2FA nicht eingerichtet.")
        ok("2FA eingerichtet")
        print(color("1", "\n  Notfallcodes (je einmal gültig) – jetzt sicher aufbewahren:"))
        for i in range(0, 10, 2):
            print(f"    {codes[i]}    {codes[i + 1]}")
        print()
        return
    if args.action == "codes":
        if not st["enabled"]:
            raise SystemExit("2FA ist nicht eingerichtet")
        codes = tfa_new_recovery(cfg, actor())
        ok("Neue Notfallcodes – die alten sind ungültig:")
        for i in range(0, 10, 2):
            print(f"    {codes[i]}    {codes[i + 1]}")
        return
    if args.action == "reset":
        print(color("1;31", f"\n  ⚠  2FA für „{admin}“ zurücksetzen – danach Anmeldung nur mit Passwort,"
                             "\n     bis 2FA neu eingerichtet ist." + (" 2FA ist Pflicht: Einrichtung bei der nächsten Anmeldung." if st["required"] else "")))
        if not args.yes and input(f"  Zum Bestätigen den Benutzernamen „{admin}“ eintippen: ").strip() != admin:
            raise SystemExit("Abgebrochen – nichts verändert.")
        tfa_reset(cfg, actor(), "zurückgesetzt (Shell)")
        ok("2FA zurückgesetzt")


def cmd_maintenance(cfg, args):
    """2.0.7: Wartung (Systemupdate + Neustart) per Shell."""
    a = args.action
    if a == "check":
        r = maint_check_updates(cfg)
        if not r["supported"]:
            print("Systemupdate wird auf diesem System nicht unterstützt – nur Neustart möglich.")
        else:
            print(f"{r['total']} Updates verfügbar, davon {r['security']} Sicherheitsupdates"
                  + color("2", f"  (Paketlisten vom {r['lists'].replace('T', ' ')})" if r["lists"] else ""))
        dk = r["disk"]
        line = f"Speicherplatz: / {dk['root']} MB, {dk['boot_path']} {dk['boot']} MB frei"
        print(color("31", line + " – zu wenig (mind. 500 MB auf /, 50 MB auf /boot)") if dk["low"] else line)
        return
    if a == "log":
        print(_read(maint_log_path(cfg)) or "Noch keine Wartung gelaufen.")
        return
    if a == "set":
        need_root("maintenance set")
        try:
            maint_set(cfg, {k: getattr(args, k) for k in ("mode", "updates", "interval", "weekday", "monthday", "time")}, actor())
        except (ValueError, PrintError) as e:
            raise SystemExit(str(e))
        ok("Wartung: " + maint_summary(cfg))
    if a == "run":
        need_root("maintenance run")
        ensure_root_helpers(cfg)
        m = maint_cfg(cfg)
        mode = args.mode if args.mode in ("reboot", "update_reboot") else ("update_reboot" if m["mode"] == "off" else m["mode"])
        what = "Systemupdate (" + ("Sicherheitsupdates" if m["updates"] == "security" else "alle Updates") + ") und Neustart" \
            if mode == "update_reboot" else "Neustart"
        print(color("1;31", f"\n  ⚠  Wartung jetzt: {what}. Das Gerät ist einige Minuten nicht erreichbar."))
        if not args.yes and not ask_confirm("  Jetzt ausführen?"):
            raise SystemExit("Abgebrochen – nichts verändert.")
        try:
            maint_run(cfg, actor(), "Shell", mode)
        except PrintError as e:
            raise SystemExit(str(e))
        ok("Wartung gestartet – Fortschritt: linprint maintenance log")
        return
    i = maint_info(cfg)
    o = i["os"]
    print(color("1", "Wartung") + f": {i['summary']}")
    if i["next"]:
        print(f"  Nächste:   {i['next'].replace('T', ' ')}")
    print(f"  System:    {o['name']} {o['version']} ({o['pretty']}) · {o['hardware']}")
    print(f"  Update:    {'unterstützt (apt)' if o['apt'] else 'nicht unterstützt – nur Neustart'}")
    if i["last"]:
        L = i["last"]
        print(f"  Zuletzt:   {L.get('time', '').replace('T', ' ')} · {L.get('result', '')}" + (f" – {L['error']}" if L.get("error") else ""))
    if not i["helper"]:
        print(color("33", "  Helfer fehlt – einmalig: sudo linprint repair"))
    print(color("2", "  Ändern: sudo linprint maintenance set --mode update_reboot --weekday sun --time 02:00"))


def cmd_firefox(cfg, args):
    """2.0.9 (Punkt 113): policies.json für Firefox an den Arbeitsplätzen."""
    if args.domains is not None:
        need_root("firefox --domains", console=True)
        cfg.set("status", "portal_domains", ",".join(d.strip().lower() for d in args.domains.split(",") if d.strip()))
        cfg.save()
    sys.stdout.write(firefox_policies(cfg).decode())
    print(color("2", "  → Linux: /etc/firefox/policies/policies.json (+ linprint.crt nach /usr/lib/mozilla/certificates/)  ·  "
                     "Windows: C:\\Program Files\\Mozilla Firefox\\distribution\\policies.json"), file=sys.stderr)


def cmd_statuspage(cfg, args):
    """2.0.9 (Punkt 104): einfache Adresse der Statusseite, z. B. http://drucker"""
    if args.action == "address":
        need_root("statuspage address", console=True)
        try:
            name = None if args.name is None else ("" if args.name in ("off", "-") else args.name)
            cfg.set("status", "easy_name", easy_name_check(name)) if name is not None else None
            if args.port80:
                cfg.set("status", "easy_port80", "true" if args.port80 == "on" else "false")
            if args.llmnr:
                cfg.set("status", "easy_llmnr", "true" if args.llmnr == "on" else "false")
            cfg.save()
        except PrintError as e:
            raise SystemExit(str(e))
        _run(["systemctl", "reload", "linprint"])
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"easy_name": cfg.get("status", "easy_name", ""),
                                                             "easy_port80": cfg.get("status", "easy_port80", "false"), "via": "shell"})
    i = easy_info(cfg)
    print(f"  Name im Netz:  {i['name'] or '–'}")
    print(f"  Port 80:       {'ein' if i['port80'] else 'aus'}")
    for u in i["urls"]:
        print(f"  Adresse:       {u}")
    if i["dns"]:
        print(color("2", f"  Falls der Name nicht gefunden wird – DNS-Eintrag im Router/Server: {i['dns']}"))
    print(color("2", "  Ändern: sudo linprint statuspage address drucker --port80 on   ·   aus: sudo linprint statuspage address off"))


def cmd_notice(cfg, args):
    """2.0.7: Hinweis der Statusseite per Shell (auch für RMM)."""
    if args.action in ("set", "off"):
        need_root(f"notice {args.action}")
        d = {"notice_enabled": args.action == "set"}
        if args.action == "set":
            if args.text is not None:
                d["notice_text"] = args.text
            if args.nfrom is not None:
                d["notice_from"] = args.nfrom
            if args.nuntil is not None:
                d["notice_until"] = args.nuntil
            if not (d.get("notice_text") or cfg.get("status", "notice_text", "")).strip():
                raise SystemExit("Hinweistext fehlt: --text \"…\"")
        try:
            save_status_cfg(cfg, d)
        except ValueError as e:
            raise SystemExit(str(e))
        log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"notice": args.action, "via": "shell"})
    ph = {"off": "aus", "empty": "ohne Text", "planned": "geplant", "active": "sichtbar", "expired": "abgelaufen"}[notice_phase(cfg)]
    print(f"Hinweis:  {ph}\nText:     {cfg.get('status', 'notice_text', '') or '–'}\n"
          f"Ab:       {cfg.get('status', 'notice_from', '') or 'sofort'}\nBis:      {cfg.get('status', 'notice_until', '') or 'ohne Ende'}")


def cmd_default(cfg, args):
    if args.document is None and args.label is None:
        print(f"label    = {cfg.get('printers', 'label') or '–'}\ndocument = {cfg.get('printers', 'document') or '–'}")
        return
    names = {p["name"] for p in all_printers(cfg, check=False)}
    if args.document:
        check_document_printer(cfg, args.document)
    for k in ("document", "label"):
        v = getattr(args, k)
        if v is not None:
            if v and v not in names:
                warn(f"'{v}' ist nicht eingerichtet (trotzdem gespeichert)")
            cfg.set("printers", k, v)
    cfg.save()
    print(f"label    = {cfg.get('printers', 'label') or '–'}\ndocument = {cfg.get('printers', 'document') or '–'}")


def cmd_zebra(cfg, args):
    p = get_raw(cfg, args.name)
    a = args.action
    if a in ("status", "info"):
        d = zebra_details(p)
        i, st = d["info"], d["status"]
        print(color("1", f"{p['name']}") + f"  ({p.get('device') or p.get('ip') + ':' + str(p.get('port'))})")
        print(f"  Modell:      {i.get('model', '–')}\n  Firmware:    {i.get('firmware', '–')}\n  Auflösung:   {i.get('dpi', '–')} dpi")
        if st:
            print("  Status:      " + (color("33", ", ".join(st["problems"])) if st["problems"] else color("32", "Bereit")))
        for v in d["vars"]:
            if v["value"] and v["key"] != "appl.name":  # Firmware steht schon oben
                print(f"  {v['label'] + ':':<26}{v['value']}")
    elif a == "settings":
        zebra_settings(p, args.darkness, args.speed, args.method, args.media, args.width, args.length)
        print("Einstellungen gesendet und im Drucker gespeichert.")
    elif a in ("counter-clean", "counter-head"):
        if not getattr(args, "yes", False) and not ask_confirm(f"  Zähler „{'seit Reinigung' if a == 'counter-clean' else 'Druckkopf'}“ von {p['name']} auf 0 setzen?"):
            raise SystemExit("Abgebrochen – nichts verändert.")
        zebra_send(p, f'! U1 setvar "{"odometer.headclean" if a == "counter-clean" else "odometer.headnew"}" "0"\r\n')
        ok("Zähler zurückgesetzt")
    elif a == "send":
        data = open(args.file, encoding="utf-8").read() if args.file else " ".join(args.command)
        if not data:
            raise SystemExit("Nichts zu senden – ZPL als Text oder --file angeben.")
        reply = zebra_send(p, data)
        print(reply or "(keine Antwort)")
    else:
        key = {"config-label": "config"}.get(a, a)
        zebra_action(p, key)
        print(f"{ZEBRA_ACTIONS[key][1]}: gesendet.")


def validate_config_value(key, value):
    desc, typ, _ = CONFIG_DOCS[key]
    v = str(value).strip()
    if key == "security.api_allow":
        return validate_allowlist(v)
    if typ == "bool":
        if v.lower() not in ("true", "false", "1", "0", "yes", "no", "ja", "nein", "on", "off"):
            raise ValueError(f"{key}: true oder false erwartet")
        return "true" if v.lower() in ("true", "1", "yes", "ja", "on") else "false"
    if typ in ("int", "port"):
        if not v.isdigit():
            raise ValueError(f"{key}: Zahl erwartet")
        if typ == "port" and not 1 <= int(v) <= 65535:
            raise ValueError(f"{key}: Port 1–65535")
        return v
    if typ.startswith("choice:"):
        choices = typ[7:].split(",")
        match = [c for c in choices if c.lower() == v.lower()]
        if not match:
            raise ValueError(f"{key}: erlaubt sind {', '.join(choices)}")
        return match[0]
    return v


def cmd_config(cfg, args):
    a = list(args.args)
    if not a or a[0] == "list":
        print(color("1", f"Konfiguration ({cfg.ini_path})\n"))
        last = None
        for key, (desc, typ, restart) in CONFIG_DOCS.items():
            sec, k = key.split(".")
            if sec != last:
                print(color("38;5;37", f"[{sec}]"))
                last = sec
            val = cfg.get(sec, k, "")
            if val and ("password" in k or k == "api_key"):
                val = "********"
            print(f"  {key:<30} = {val or '–'}")
            print(color("2", f"      {desc}" + ("  (Neustart nötig)" if restart else "")))
        print("\nÄndern:  linprint config set SCHLÜSSEL WERT    z.B.  linprint config set logging.level DEBUG")
        return
    if a[0] == "get" and len(a) == 2:
        a = a[1:]
    if a[0] == "set":
        a = a[1:]
    if len(a) == 1:
        key = a[0]
        if "." not in key:
            raise SystemExit("Schlüssel im Format abschnitt.name – Liste: linprint config list")
        key = next((d for d in CONFIG_DOCS if d.lower() == key.lower()), key)
        sec, k = key.split(".", 1)
        print(cfg.get(sec, k, ""))
        return
    if len(a) != 2:
        raise SystemExit("Aufruf: linprint config [list | get SCHLÜSSEL | set SCHLÜSSEL WERT]")
    key, value = a
    key = next((k for k in CONFIG_DOCS if k.lower() == key.lower()), key)  # Gross-/Kleinschreibung egal
    if key not in CONFIG_DOCS:
        if key in ("security.web_password_hash", "security.session_secret"):
            raise SystemExit("Passwort bitte mit 'linprint passwd' setzen.")
        raise SystemExit(f"Unbekannter Schlüssel '{key}' – Liste: linprint config list")
    value = validate_config_value(key, value)
    sec, k = key.split(".", 1)
    cfg.set(sec, k, value)
    cfg.save()
    restart = CONFIG_DOCS[key][2]
    shown = "********" if value and ("password" in k or k == "api_key") else value
    print(f"{key} = {shown}" + ("   → wirksam nach: sudo systemctl restart linprint" if restart
                                 else "   → wird vom Dienst automatisch übernommen"))


def set_capture(cfg, minutes):
    until = time.time() + minutes * 60 if minutes > 0 else 0
    cfg.set("logging", "capture_until", str(int(until)))
    cfg.save()
    log.info("Mitschnitt-Modus %s", f"aktiv für {minutes} Minuten" if minutes > 0 else "beendet")
    return until


def cmd_capture(cfg, args):
    if args.action == "on":
        until = set_capture(cfg, args.minutes)
        print(f"Mitschnitt aktiv bis {datetime.datetime.fromtimestamp(until):%H:%M} Uhr.")
        print("Jetzt im Befundportal: Drucker anzeigen lassen und ein Etikett drucken. Danach:  linprint capture show")
    elif args.action == "off":
        set_capture(cfg, 0)
        print("Mitschnitt beendet.")
    elif args.action == "status":
        print(f"Mitschnitt aktiv bis {datetime.datetime.fromtimestamp(float(cfg.get('logging', 'capture_until'))):%H:%M} Uhr"
              if capture_active(cfg) else "Mitschnitt ist aus.")
    else:
        lines = []
        for f in sorted(glob.glob(cfg.log_file + "*")):
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    lines += [ln.rstrip() for ln in fh if "MITSCHNITT" in ln or "Unbekannter Aufruf" in ln]
            except OSError:
                pass
        lines.sort()
        print("\n".join(lines[-args.lines:]) if lines else "Noch keine Einträge – zuerst:  linprint capture on")



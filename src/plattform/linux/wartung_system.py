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



# --------------------------------------------------------------------------
# Boot-Helfer (2.0.2, root): Dateien auf der Boot-Partition + IP-Einrichtung aus der Weboberfläche.
# Liegt root-eigen unter /usr/lib/linprint (der Dienst-Benutzer kann ihn nicht ändern) und führt bei
# Anfragen aus der Weboberfläche NIE linprint.py aus – nur nmcli/hostnamectl mit geprüften Werten.
# --------------------------------------------------------------------------

BOOT_HELPER = "/usr/lib/linprint/linprint-boot.py"
BOOT_UNIT = "linprint-boot.service"
NETZ_UNIT = "linprint-netz-apply.service"
NETZ_FALLBACK = 120   # Sekunden bis zur automatischen Rückkehr

BOOT_SRC = r'''#!/usr/bin/python3
#@include plattform/linux/boot-helfer.py.in
''' % NETZ_FALLBACK


def boot_units_text():
    return {BOOT_UNIT: f"""[Unit]
Description=LinPrint: Boot-Partition auswerten (Erststart, linprint-netz.txt, linprint-web-an)
After=NetworkManager.service network.target
Wants=NetworkManager.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 {BOOT_HELPER}
TimeoutStartSec=2400
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
""", NETZ_UNIT: f"""[Unit]
Description=LinPrint: IP-Änderung aus der Weboberfläche (mit Rückkehr nach {NETZ_FALLBACK} s)

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 {BOOT_HELPER} --apply-request
TimeoutStartSec=300
"""}


def install_boot_helper(cfg):
    """Root-eigenen Helfer + Einheiten ablegen (install / pkg configure)."""
    if not is_root():
        return False
    os.makedirs(os.path.dirname(BOOT_HELPER), exist_ok=True)
    with open(BOOT_HELPER, "w", encoding="utf-8") as f:
        f.write(BOOT_SRC)
    os.chmod(BOOT_HELPER, 0o755)
    os.chown(BOOT_HELPER, 0, 0)
    if systemd_running():
        for name, text in boot_units_text().items():
            with open(f"/etc/systemd/system/{name}", "w") as f:
                f.write(text)
        subprocess.run(["systemctl", "daemon-reload"], capture_output=True)
        subprocess.run(["systemctl", "enable", BOOT_UNIT], capture_output=True)
    return True


def netz_state(cfg):
    d = _jread(os.path.join(cfg.root, "netz-state.json"), {}) or {}
    if d.get("state") == "pending":
        d["left"] = max(0, int(d.get("deadline", 0) - time.time()))
    return d


def netz_request(cfg, data, user="-"):
    """IP-Änderung aus der Weboberfläche: geprüft hier UND im root-Helfer; Rückkehr nach 120 s ohne Bestätigung."""
    mode = str(data.get("mode", ""))
    req = {"mode": mode, "hostname": _clean_text(data.get("hostname"), 63)}
    if mode == "static":
        ipi = ipaddress.ip_interface(str(data.get("ip", "")).strip() if "/" in str(data.get("ip", "")) else str(data.get("ip", "")).strip() + "/24")
        gw = ipaddress.ip_address(str(data.get("gateway", "")).strip())
        if ipi.version != 4 or gw not in ipi.network:
            raise ValueError("Das Gateway liegt nicht im Netz der IP-Adresse")
        dns = [str(ipaddress.ip_address(x)) for x in re.split(r"[,\s]+", str(data.get("dns") or gw)) if x][:3]
        req.update(ip=str(ipi), gateway=str(gw), dns=",".join(dns))
    elif mode != "dhcp":
        raise ValueError("Modus fehlt (statisch oder DHCP)")
    if req["hostname"] and not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?", req["hostname"]):
        raise ValueError("Ungültiger Hostname (Buchstaben, Ziffern, Bindestrich)")
    if not os.path.exists(f"/etc/systemd/system/{NETZ_UNIT}"):
        raise PrintError("IP-Änderung aus dem Browser ist noch nicht eingerichtet. Einmalig auf dem Gerät: "
                         "sudo linprint service install – oder in der Shell: sudo linprint net set ip …")
    _jwrite(os.path.join(cfg.root, "netz-request.json"), req)
    try:
        os.remove(os.path.join(cfg.root, "netz-confirm"))
    except OSError:
        pass
    r = subprocess.run(["systemctl", "start", "--no-block", NETZ_UNIT], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise PrintError("IP-Änderung konnte nicht gestartet werden: " + (r.stderr or r.stdout).strip()[:200])
    log_audit(cfg, user, "ADMIN", "NETWORK_CHANGE", {k: v for k, v in req.items() if v})
    return req


def netz_confirm(cfg, user="-"):
    st = netz_state(cfg)
    if st.get("state") != "pending":
        raise PrintError("Keine IP-Änderung wartet auf Bestätigung")
    with open(os.path.join(cfg.root, "netz-confirm"), "w") as f:
        f.write(user)
    log_audit(cfg, user, "ADMIN", "NETWORK_CONFIRMED", {"new": st.get("new")})
    return True


NETZ_TEMPLATE = """# LinPrint – Netzwerk einstellen (ohne Bildschirm und Tastatur)
# 1. Werte unten ausfüllen und das # vor den Zeilen entfernen.
# 2. Datei speichern, SD-Karte/SSD zurück in den Pi, Pi einschalten.
# 3. LinPrint übernimmt die Einstellungen beim Start. Ist das Gateway danach
#    nicht erreichbar, kehrt der Pi nach 2 Minuten zur alten Einstellung zurück.
#    Ergebnis: Datei linprint-netz-ergebnis.txt auf dieser Partition.
#
# MODUS=statisch
# IP=192.168.1.50/24
# GATEWAY=192.168.1.1
# DNS=192.168.1.1, 1.1.1.1
# HOSTNAME=linprint-empfang
#
# Zurück auf automatisch (DHCP):
# MODUS=dhcp
"""



FIRSTBOOT_README = """LinPrint – Erststart                                         by Adrian Meier
==========================================================================

Diese Dateien liest LinPrint beim Start des Raspberry Pi (Pi 4 und Pi 5).
Am Windows-PC ist diese Partition als Laufwerk „bootfs“ sichtbar.

1. Netzwerk (optional, sonst DHCP):
   linprint-netz.txt öffnen, Werte eintragen, # entfernen, speichern.
   Ist das Gateway danach nicht erreichbar, kehrt der Pi nach 2 Minuten
   automatisch zur alten Einstellung zurück. Ergebnis: linprint-netz-ergebnis.txt

2. Admin-Konto (empfohlen):
   linprint-admin.txt.vorlage in linprint-admin.txt umbenennen,
   BENUTZER und PASSWORT (mind. 8 Zeichen) eintragen.
   Die Datei wird nach dem Übernehmen sofort gelöscht.
   Ohne diese Datei: erste Zugangsdaten stehen nach dem Start in
   ZUGANG-bitte-loeschen.txt – nach dem ersten Login Passwort ändern,
   dann wird die Datei beim nächsten Start automatisch gelöscht.

3. Fernwartung/RMM (optional, nur für IT-Dienstleister):
   eigenes Installationsskript (z.B. NinjaOne/Action1) als *.sh in den
   Ordner rmm/ legen. Es läuft einmal beim Start als root und wird danach
   in *.erledigt umbenannt. Keine Schlüssel in öffentliche Images legen!

4. Danach im Browser:  https://<IP-des-Pi>:33601
   (die IP zeigt der Router; mit Bonjour auch https://linprint.local:33601)

Notausgang, wenn die Weboberfläche ausgeschaltet wurde:
   leere Datei  linprint-web-an  auf diese Partition legen und neu starten.

Protokoll des Erststarts: protokoll.txt
"""

ADMIN_TEMPLATE = """# LinPrint – Admin-Konto beim ersten Start setzen
# Datei in linprint-admin.txt umbenennen, Werte eintragen. Wird danach gelöscht.
BENUTZER=admin
PASSWORT=
"""


def image_files(dest):
    """Für build-image.sh: Boot-Helfer + Einheiten in ein Root-Dateisystem schreiben (Image-Bau, ohne Chroot)."""
    if not dest or not os.path.isdir(dest):
        raise SystemExit("Aufruf: linprint pkg image-files /mnt/rootfs")
    helper = os.path.join(dest, BOOT_HELPER.lstrip("/"))
    os.makedirs(os.path.dirname(helper), exist_ok=True)
    with open(helper, "w", encoding="utf-8") as f:
        f.write(BOOT_SRC)
    os.chmod(helper, 0o755)
    unitdir = os.path.join(dest, "etc/systemd/system")
    os.makedirs(os.path.join(unitdir, "multi-user.target.wants"), exist_ok=True)
    for name, text in boot_units_text().items():
        with open(os.path.join(unitdir, name), "w") as f:
            f.write(text)
    link = os.path.join(unitdir, "multi-user.target.wants", BOOT_UNIT)
    if not os.path.lexists(link):
        os.symlink(f"/etc/systemd/system/{BOOT_UNIT}", link)
    print(f"Boot-Helfer und Einheiten in {dest} abgelegt")


def firstboot_files(dest):
    """Inhalt des Ordners linprint-firstboot/ auf der Boot-Partition (CRLF, am Windows-PC lesbar)."""
    fb = os.path.join(dest, "linprint-firstboot")
    os.makedirs(os.path.join(fb, "rmm"), exist_ok=True)
    for name, text in (("LIESMICH.txt", FIRSTBOOT_README), ("linprint-netz.txt", NETZ_TEMPLATE),
                       ("linprint-admin.txt.vorlage", ADMIN_TEMPLATE),
                       ("rmm/LIESMICH.txt", "Eigene RMM-Installationsskripte (*.sh) hier ablegen – laufen einmal beim Start als root.\n")):
        with open(os.path.join(fb, name), "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)
    return fb



# Alles, was die Weboberfläche ändern kann, geht auch in der Shell (Test: V202ParityTests; Handbuch IT-Dienstleister)

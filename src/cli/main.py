# ==========================================================================
# Hilfe / Argumente
# ==========================================================================

HELP_EPILOG = """
Erste Schritte
  sudo linprint setup                  Einrichtungsassistent (Konto, Drucker, Autostart)
  linprint doctor                      Alles prüfen
  linprint help BEFEHL                 Hilfe zu einem Befehl, z.B. linprint help zebra

Drucker
  linprint discover -i                 Zebra-Drucker im Netzwerk/USB suchen und hinzufügen
  linprint add-printer Empfang 192.168.1.40           Zebra im Netzwerk (DPI automatisch)
  linprint add-printer Labor /dev/usb/lp0             Zebra per USB
  linprint printers                    Eingerichtete Drucker mit Status
  linprint default --label Empfang     Standard-Etikettendrucker
  linprint test --printer Empfang --type zpl          Testetikett

Zebra-Verwaltung
  linprint zebra status Empfang        Modell, Firmware, Papier/Kopf, Einstellungen
  linprint zebra calibrate Empfang     Medien kalibrieren
  linprint zebra settings Empfang --darkness 20 --speed 4

Analyse (z.B. Anbindung an ein Befundportal)
  sudo linprint capture on             Anfragen 60 Min. mitschneiden (ohne Patientendaten)
  linprint capture show                Mitschnitt anzeigen

Support
  linprint show printer Empfang        Alles zu einem Drucker (Zebra, IP, MAC, Web-URL, Nutzung)
  linprint last                        Letzte Drucke – wann, welcher Drucker, welcher PC
  linprint top                         Analyse: meistgenutzte Drucker, PCs, Browser, Stosszeiten
  linprint ping Empfang                Drucker/IP/DNS-Namen anpingen inkl. Druckerports
  linprint test api|net|portal|all     Druck-API, Netzwerk, Online-Portal testen
  linprint cert                        Zertifikat und welche Browser ihm vertrauen
  linprint net  ·  sudo linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1
  linprint port ·  sudo linprint port set web-https 8443

Konto & Konfiguration
  sudo linprint passwd                 Admin-Benutzer/Passwort setzen
  linprint config list                 Alle Einstellungen mit Erklärung
  sudo linprint config set network.http_enabled false

Dienst & Version
  sudo linprint service install|restart|stop    ·   linprint service status|logs
  sudo linprint update  ·  update --list  ·  downgrade  ·  rollback  ·  uninstall

Dokumentation: README.md  ·  LinPrint by Adrian Meier
"""

CMD_HELP = {
    "user": ("Konten der Weboberfläche: weitere Benutzer mit Rollen (erst nach „linprint feature multi_user on“) und Zwei-Faktor-Anmeldung.",
             "  linprint user list\n  sudo linprint user add anna --role user --label \"Anna Muster\"\n"
             "  sudo linprint user role anna --role admin\n  sudo linprint user password anna      (neues Einmal-Passwort)\n"
             "  sudo linprint user lock anna · unlock anna · delete anna\n  sudo linprint user 2fa reset anna"),
    "reset": ("Setzt ausgewählte Teile der Konfiguration auf den Zustand einer Neuinstallation zurück – nur im "
              "Debugging-Modus, zum Testen. IP-Adresse/Netzwerk, Ports und das Admin-Konto mit Passwort bleiben immer. "
              "Vorher wird automatisch eine Sicherung unter backups/ angelegt.",
              "  sudo linprint reset --config                       (fragt jeden Teil einzeln)\n"
              "  sudo linprint reset --config --printers --settings\n"
              "  sudo linprint reset --config --all --yes"),
    "sdcard": ("Weniger Schreibzugriffe für Pis, die von einer SD-Karte starten: LinPrint-Logs und Systemprotokoll im "
               "Arbeitsspeicher, Statistik nur alle 15 Minuten speichern. Bei SSD nicht nötig. Logs sind nach einem "
               "Neustart leer.", "  linprint sdcard\n  sudo linprint sdcard on\n  sudo linprint sdcard off"),
    "reprint": ("Druckt einen der letzten Aufträge erneut. Die Inhalte bleiben nur jobs.reprint_minutes (Standard 10) "
                "im Arbeitsspeicher – nie auf der Speicherkarte.",
                "  linprint reprint\n  linprint reprint 3f2a9c01b7d4\n  linprint reprint 3f2a9c01b7d4 --printer Labor_ZD410"),
    "alerts": ("Benachrichtigungen bei Dauerstörungen (Webhook/E-Mail). Einrichten über die Weboberfläche oder config set.",
               "  sudo linprint config set alerts.webhook_url https://ntfy.sh/meine-praxis-drucker\n"
               "  sudo linprint config set alerts.email_to support@example.ch\n  sudo linprint config set alerts.smtp_host mail.example.ch\n"
               "  linprint alerts test"),
    "status": ("Zeigt Schriftzug, Dienst, Drucker, Warteschlange, Etiketten heute und Updates. Mit --json für Überwachung (z.B. Action1).",
               "  linprint status\n  linprint status --json"),
    "motd": ("Schriftzug und Status beim Anmelden per SSH/Konsole anzeigen (/etc/profile.d/linprint.sh).",
             "  sudo linprint motd on\n  sudo linprint motd off"),
    "queue": ("Aufträge, die wegen eines nicht erreichbaren Druckers warten. LinPrint sendet sie automatisch erneut "
              "(queue.retry_seconds) und verwirft sie nach queue.max_age_minutes. Inhalte liegen nur im Arbeitsspeicher.",
              "  linprint queue\n  linprint queue retry\n  linprint queue redirect 3f2a9c01b7d4 Labor_ZD411\n  linprint queue clear"),
    "station": ("Drucker pro Arbeitsplatz: anhand der IP des druckenden PCs wird dessen Etiketten-/Dokumentdrucker gewählt, "
                "wenn das Befundportal keinen oder einen unbekannten Drucker schickt (mit --always immer).",
                "  linprint station clients\n  linprint station add Empfang 192.168.1.23 --label Empfang_ZD411\n"
                "  linprint station add Labor 192.168.1.32/28 --label Labor_ZD410 --always\n  linprint station remove Empfang"),
    "stats": ("Gedruckte Etiketten pro Drucker (heute, 7/30 Tage, gesamt, Verlauf) und Zähler der Zebra-Drucker "
              "(Druckkopf seit Einbau/Reinigung). Mit --by client pro Arbeitsplatz/PC (IP, DNS-Name, Browser). "
              "Warnschwelle: stats.head_warn_km.",
              "  linprint stats\n  linprint stats --by client\n  linprint stats --by client --printer Empfang --days 7"),
    "backup": ("Einstellungen, Drucker, Arbeitsplätze, Statistik und HTTPS-Zertifikat in einer Datei – für Hardwaretausch.",
               "  sudo linprint backup create\n  sudo linprint backup create /media/usb/praxis.tar.gz.enc --encrypt\n"
               "  sudo linprint backup restore linprint-backup-pi-20261210.tar.gz"),
    "update": ("Prüft das GitHub-Release (update.repo) und installiert linprint.py inkl. Prüfsummenkontrolle (mit "
               "Fortschrittsbalken); die alte Version bleibt als linprint.py.bak.",
               "  linprint update --check\n  linprint update --list\n  sudo linprint update\n  sudo linprint update --version 1.7.0\n"
               "  sudo linprint rollback\n  sudo linprint config set update.repo ''      # Updates ausschalten"),
    "setup": ("Einrichtungsassistent: Admin-Konto, Druckersuche, Zertifikat, Firewall, Autostart.",
              "  sudo linprint setup\n  sudo linprint setup --advanced     # zusätzlich Ports/HTTP/HTTPS\n"
              "  sudo linprint setup --yes          # ohne Fragen, zufälliges Passwort"),
    "doctor": ("Prüft Dienst, Autostart, Login, Ports, Zertifikat, Rechte, Hilfsprogramme und alle Drucker.",
               "  linprint doctor"),
    "passwd": ("Admin-Konto der Weboberfläche setzen oder ändern (beendet alle Anmeldungen).",
               "  sudo linprint passwd\n  sudo linprint passwd --user praxis\n"
               "  echo 'GeheimesPasswort' | sudo linprint passwd --user admin --password-stdin\n"
               "  sudo linprint passwd --disable      # Login ausschalten (nicht empfohlen)"),
    "service": ("systemd-Dienst verwalten. 'install' richtet Benutzer, Rechte, Autostart und Watchdog ein.",
                "  sudo linprint service install\n  sudo linprint service restart\n  linprint service status\n  linprint service logs"),
    "discover": ("Sucht Drucker per Netzwerk-Scan (9100/631/515 + SNMP), Bonjour, CUPS und USB (/dev/usb/lp*).",
                 "  linprint discover\n  linprint discover -i                        # interaktiv hinzufügen\n"
                 "  linprint discover --subnet 192.168.20.0/24  # anderes Netz/VLAN"),
    "probe": ("Prüft eine einzelne Adresse auf Druckerports und liest das Modell per SNMP.",
              "  linprint probe 192.168.1.40\n  linprint probe 192.168.1.40:6101"),
    "printers": ("Listet alle eingerichteten Drucker mit Live-Status (Zebra: Papier, Druckkopf, Pause).", "  linprint printers"),
    "add-printer": ("Fügt einen Zebra-/RAW-Drucker hinzu (Netzwerk oder USB). Die DPI werden automatisch erkannt.",
                    "  linprint add-printer Empfang 192.168.1.40\n  linprint add-printer Empfang 192.168.1.40:9100 --default\n"
                    "  linprint add-printer Labor /dev/usb/lp0 --dpi 300\n"
                    "  linprint add-printer PDFDrucker 192.168.1.60 --language passthrough"),
    "add-cups": ("Legt eine CUPS-Warteschlange für Büro-/Dokumentdrucker an.",
                 "  linprint add-cups Buero ipp://192.168.1.20/ipp/print\n  linprint add-cups Buero socket://192.168.1.21:9100 --model <Treiber>"),
    "drivers": ("Sucht CUPS-Treiber.", "  linprint drivers brother hl"),
    "remove-printer": ("Entfernt einen Drucker (Zebra/RAW oder CUPS).", "  linprint remove-printer Empfang"),
    "rename-printer": ("Benennt einen Drucker um. Der neue Name erscheint so in LinPrint, im Befundportal (Druckerauswahl) und als "
                       "Gerätename auf dem Zebra. Standarddrucker, Arbeitsplätze, Statistik und Warteschlange übernehmen ihn.",
                       "  linprint rename-printer ZD411 Labor"),
    "default": ("Zeigt oder setzt die Standarddrucker.", "  linprint default\n  linprint default --label Empfang --document Buero"),
    "zebra": ("Zebra-Drucker verwalten (ZD410, ZD411, ZD420/421, ZD620/621, ZT, GK/GX …).",
              "  linprint zebra status Empfang\n  linprint zebra calibrate Empfang\n  linprint zebra config-label Empfang\n"
              "  linprint zebra feed|pause|resume|cancel|reset Empfang\n"
              "  linprint zebra settings Empfang --darkness 18 --speed 4 --media gap --method direct\n"
              "  linprint zebra send Empfang '! U1 getvar \"ip.addr\"'\n  linprint zebra send Empfang --file etikett.zpl"),
    "config": ("Einstellungen anzeigen und ändern (mit Prüfung der Werte).",
               "  linprint config list\n  linprint config get network.api_port_https\n"
               "  sudo linprint config set logging.level DEBUG\n  sudo linprint config set security.session_hours 8"),
    "test": ("Testdruck senden oder Verbindungen testen: api = Druck-API wie ein Arbeitsplatz (HTTP/HTTPS, getPrinters, "
             "CORS/Private-Network für Chrome/Edge, zuletzt gesehenes Portal); net = Gateway, DNS, Internet, Uhrzeit; "
             "portal = DNS, Verbindung, Zertifikat und HTTP eines Online-Portals (diagnose.targets); all = alles.",
             "  linprint test print Empfang\n  linprint test --printer Empfang --type zpl\n  linprint test --printer Empfang --file etikett.pdf\n"
             "  linprint test api\n  linprint test net\n  linprint test portal https://portal.example.ch\n  linprint test all"),
    "cert": ("HTTPS-Zertifikat: Gültigkeit, enthaltene Adressen, Fingerabdruck, ob Gerät und Dienst es verwenden und welche "
             "Browser/PCs ihm vertrauen (✓ vertraut, ! Warnung weggeklickt, ✗ abgelehnt – seit Dienststart). "
             "Download für die PCs: http://PI:33600/linprint.crt",
             "  linprint cert\n  linprint cert clients\n  sudo linprint cert renew\n"
             "  sudo linprint cert renew --san drucker.praxis.local\n  linprint cert export --out /tmp/linprint.crt"),
    "show": ("Alles Wichtige für den Support unter einem Befehl.",
             "  linprint show printer Empfang\n  linprint show last\n  linprint show most\n  linprint show clients\n"
             "  linprint show cert\n  linprint show net\n  linprint show ports"),
    "printer": ("Alles zu einem Drucker auf einen Blick: Zebra-Modell, Firmware, Seriennummer, Zustand, Einstellungen, "
                "IP, DNS-Name, MAC, Weboberfläche des Druckers (URL), Nutzung, letzter Druck, wer darauf druckt.",
                "  linprint printer info Empfang\n  linprint printer ping Empfang\n  linprint printer test Empfang\n"
                "  linprint printer web Empfang      # nur die URL der Drucker-Weboberfläche"),
    "ping": ("Pingt einen Drucker (Name), eine IP oder einen DNS-Namen und prüft die Druckerports 9100, 80, 443, 631, 6101.",
             "  linprint ping Empfang\n  linprint ping 192.168.1.40\n  linprint ping zd411-empfang.praxis.local -c 10"),
    "last": ("Letzte Drucke aus dem Protokoll: wann, welcher Drucker, welcher Arbeitsplatz/PC, Erfolg oder Fehler.",
             "  linprint last\n  linprint last -n 50\n  linprint last --printer Empfang\n  linprint last --client 192.168.1.23\n"
             "  linprint last --errors"),
    "top": ("Analyse: meistgenutzte Drucker, Arbeitsplätze/PCs (IP, DNS-Name, Browser), Portale, Benutzer und Stosszeiten.",
            "  linprint top\n  linprint top --days 7\n  linprint top --printer Empfang"),
    "net": ("Netzwerk anzeigen und ändern. Änderungen an IP/DHCP/DNS werden mit Sicherheitsnetz übernommen: ohne "
            "Bestätigung kehren nach 120 s die alten Einstellungen zurück (NetworkManager oder dhcpcd).",
            "  linprint net\n  linprint net test\n  sudo linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1 --dns 192.168.1.1\n"
            "  sudo linprint net set dhcp\n  sudo linprint net set dns 192.168.1.1,1.1.1.1\n"
            "  sudo linprint net set hostname praxis-drucker\n  sudo linprint net confirm\n  sudo linprint net rollback"),
    "ifconfig": ("Netzwerkkarten mit Zustand, MAC, IPv4/IPv6 (DHCP/fest), Geschwindigkeit, Datenmenge; Gateway, DNS, Hostname.",
                 "  linprint ifconfig"),
    "ipconfig": ("Wie ifconfig.", "  linprint ipconfig"),
    "port": ("Ports der Druck-API und Weboberfläche anzeigen (lauscht? Firewall offen?) und ändern "
             "(prüft Belegung, öffnet die Firewall, startet den Dienst neu).",
             "  linprint port\n  sudo linprint port set web-https 8443\n  sudo linprint port set api-http 33598"),
    "downgrade": ("Ältere Version von GitHub installieren (mit Warnung). Einstellungen, Drucker und Statistik bleiben erhalten.",
                  "  sudo linprint downgrade\n  sudo linprint downgrade 1.7.0"),
    "rollback": ("Zur zuletzt installierten Version zurück (linprint.py.bak) – ohne Internet. Nochmals ausführen = wieder vorwärts.",
                 "  sudo linprint rollback"),
    "uninstall": ("Entfernt LinPrint vollständig – mit deutlicher Warnung, Angebot einer Sicherung und Bestätigung durch "
                  "Eintippen von DEINSTALLIEREN. CUPS-Drucker und Pakete bleiben.",
                  "  sudo linprint uninstall\n  sudo linprint uninstall --keep-data\n  sudo linprint uninstall --yes --purge   # ohne Fragen (NinjaOne)"),
    "firewall": ("Ports in ufw/firewalld freigeben.", "  sudo linprint firewall"),
    "fix-permissions": ("Dateirechte für den Dienst-Benutzer reparieren.", "  sudo linprint fix-permissions"),
    "run": ("Dienst im Vordergrund starten (wird von systemd verwendet).", "  linprint run"),
    "debug": ("Im Vordergrund mit ausführlicher Ausgabe starten (Dienst vorher stoppen).",
              "  sudo systemctl stop linprint && sudo -u linprint linprint debug"),
    "version": ("Version anzeigen.", "  linprint version"),
    "capture": ("Mitschnitt-Modus: protokolliert jede Anfrage an die Druck-API (Pfad, Format, Aufbau der Daten) – "
                "Etiketteninhalte werden dabei maskiert. Schaltet sich automatisch ab.",
                "  sudo linprint capture on              # 60 Minuten\n  sudo linprint capture on --minutes 15\n"
                "  linprint capture show\n  sudo linprint capture off"),
    "help": ("Hilfe anzeigen.", "  linprint help\n  linprint help zebra"),
}


class HelpFormatter(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, "Aufruf: " if prefix is None else prefix)


def _german(p, what="diesem Befehl"):
    p._positionals.title = "Argumente"
    p._optionals.title = "Optionen"
    p.add_argument("-h", "--help", action="help", help=f"Hilfe zu {what} anzeigen")
    return p


def build_parser():
    fmt = HelpFormatter
    ap = argparse.ArgumentParser(
        prog=APP, formatter_class=fmt, add_help=False,
        description=f"{NAME} {VERSION} – Druckdienst für Zebra-Etikettendrucker und CUPS (by {AUTHOR})",
        epilog=HELP_EPILOG)
    _german(ap, "LinPrint")
    ap.add_argument("--root", help="Installationsverzeichnis (Standard: /opt/linprint)")
    ap.add_argument("-q", "--quiet", action="store_true", help="Schriftzug und Status nicht anzeigen")
    ap.add_argument("--version", action="version", version=f"{NAME} {VERSION} by {AUTHOR}", help="Version anzeigen")
    sub = ap.add_subparsers(dest="cmd", metavar="BEFEHL", title="Befehle")

    def add(name, short, aliases=()):
        desc, ex = CMD_HELP.get(name, (short, ""))
        return _german(sub.add_parser(name, help=short, description=desc, formatter_class=fmt, add_help=False,
                                      aliases=list(aliases), epilog=("Beispiele:\n" + ex) if ex else None))

    p = add("setup", "Einrichtungsassistent")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfragen (zufälliges Passwort)")
    p.add_argument("--advanced", action="store_true", help="zusätzlich Ports und Protokolle abfragen")
    p.add_argument("--no-banner", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--printers-only", action="store_true", help="nur Zebra-Drucker suchen und hinzufügen")
    p = add("status", "Schriftzug und Status anzeigen")
    p.add_argument("--json", action="store_true", help="als JSON (z.B. für Überwachung)")
    p.add_argument("--check", action="store_true", help="eine Zeile + Exit-Code 0 OK / 1 Störung / 2 Dienst aus (NinjaOne)")
    p.add_argument("--motd", action="store_true", help=argparse.SUPPRESS)
    p = add("user", "Konten: Zwei-Faktor-Anmeldung (2FA) anzeigen, einrichten, Notfallcodes, zurücksetzen")
    p.add_argument("what", nargs="?", default="2fa", choices=["2fa", "list", "add", "role", "password", "lock", "unlock", "delete"])
    p.add_argument("action", nargs="?", default="status", help="bei 2fa: status, setup, codes, reset – sonst der Benutzername")
    p.add_argument("--role", choices=["admin", "user"], help="Rolle bei add/role")
    p.add_argument("--label", default=None, help="Anzeigename bei add/role")
    p.add_argument("name", nargs="?", help="Benutzername (Standard: das Hauptkonto)")
    p.add_argument("-y", "--yes", action="store_true", help="bei reset: ohne Rückfrage")
    p = add("maintenance", "Wartung: Systemupdate und Neustart nach Plan (Standard aus; Vorschlag Sonntag 02:00)")
    p.add_argument("action", nargs="?", default="show", choices=["show", "set", "run", "check", "log"])
    p.add_argument("--mode", choices=["off", "reboot", "update_reboot"], help="aus, nur Neustart oder Systemupdate + Neustart")
    p.add_argument("--updates", choices=["security", "all"], help="nur Sicherheitsupdates (empfohlen) oder alle")
    p.add_argument("--interval", choices=["daily", "weekly", "monthly"])
    p.add_argument("--weekday", choices=["mon", "tue", "wed", "thu", "fri", "sat", "sun"])
    p.add_argument("--monthday", help="1–28 (bei monthly)")
    p.add_argument("--time", help="HH:MM, z.B. 02:00")
    p.add_argument("-y", "--yes", action="store_true", help="bei run: ohne Rückfrage")
    p = add("notice", "Hinweis auf der Statusseite: anzeigen, setzen (mit Zeitraum von–bis), ausschalten")
    p.add_argument("action", nargs="?", default="show", choices=["show", "set", "off"])
    p.add_argument("--text", help="Hinweistext (max. 300 Zeichen)")
    p.add_argument("--from", dest="nfrom", help="anzeigen ab: JJJJ-MM-TT oder \"JJJJ-MM-TT HH:MM\" (leer = sofort)")
    p.add_argument("--until", dest="nuntil", help="anzeigen bis: JJJJ-MM-TT oder \"JJJJ-MM-TT HH:MM\" (leer = ohne Ende)")
    p = add("statuspage", "Statusseite unter einfacher Adresse, z. B. http://drucker")
    p.add_argument("action", nargs="?", default="show", choices=["show", "address"])
    p.add_argument("name", nargs="?", help="address: Name im Netz (z. B. drucker) oder off")
    p.add_argument("--port80", choices=["on", "off"], help="address: Statusseite ohne Port (Port 80)")
    p.add_argument("--llmnr", choices=["on", "off"], help="address: Name selbst im Netz melden (LLMNR) – Sicherheitssoftware kann das melden")
    p = add("firefox", "Firefox-Richtlinie (policies.json) für Arbeitsplätze ausgeben")
    p.add_argument("--domains", help="Adressen des Befundportals mit Komma (werden gespeichert)")
    p = add("motd", "Status beim SSH-Login anzeigen (an/aus)")
    p.add_argument("action", choices=["on", "off", "status"])
    p = add("queue", "Druckwarteschlange anzeigen/verwalten")
    p.add_argument("action", nargs="?", default="list", choices=["list", "retry", "delete", "clear", "redirect"])
    p.add_argument("id", nargs="?", help="Auftrags-ID (bei retry optional)")
    p.add_argument("printer", nargs="?", help="Zieldrucker bei redirect")
    p = add("station", "Arbeitsplätze (Drucker pro PC)")
    p.add_argument("action", nargs="?", default="list", choices=["list", "add", "remove", "clients"])
    p.add_argument("name", nargs="?", help="Name des Arbeitsplatzes, z.B. Empfang")
    p.add_argument("address", nargs="?", help="IP, Netz (192.168.1.0/28) oder Hostname")
    p.add_argument("--label", help="Etikettendrucker")
    p.add_argument("--document", help="Dokumentdrucker")
    p.add_argument("--always", action="store_true", help="auch verwenden, wenn ein anderer Drucker angefragt wird")
    p = add("mail", "E-Mail-Versand (SMTP): anzeigen, einstellen, testen")
    p.add_argument("action", nargs="?", default="show", choices=["show", "set", "test", "relay", "relay-test"])
    p.add_argument("value", nargs="?", help="test: Empfänger-Adresse · relay: https://… oder off")
    p.add_argument("--host", help="SMTP-Server")
    p.add_argument("--port", help="Port (587 STARTTLS, 465 SSL)")
    p.add_argument("--user", help="SMTP-Benutzer")
    p.add_argument("--password", action="store_true", help="Passwort abfragen (nie auf der Befehlszeile)")
    p.add_argument("--from", dest="sender", help="Absender-Adresse")
    p.add_argument("--starttls", choices=["on", "off"], help="STARTTLS ein/aus")
    p = add("export", "CSV-Export für Excel: stats, jobs, pcs, printers, audit, alerts, updates, security")
    p.add_argument("what", nargs="?", default="", help="stats, jobs, pcs, printers, audit, alerts, updates, security")
    p.add_argument("--from", dest="date_from", help="ab Datum JJJJ-MM-TT")
    p.add_argument("--to", dest="date_to", help="bis Datum JJJJ-MM-TT")
    p.add_argument("--file", help="Zieldatei (Standard: linprint-WAS-DATUM.csv im aktuellen Ordner)")
    p = add("stats", "Statistik pro Drucker/Arbeitsplatz und Druckkopf-Laufleistung")
    p.add_argument("--no-odometer", action="store_true", help="Zebra-Zähler nicht abfragen")
    p.add_argument("--by", choices=["printer", "client"], default="printer", help="printer (Standard) oder client = pro Arbeitsplatz/PC")
    p.add_argument("--printer", help="nur dieser Drucker (bei --by client)")
    p.add_argument("--days", type=int, default=30, help="Zeitraum in Tagen (bei --by client, Standard 30)")
    p = add("top", "Analyse: meistgenutzte Drucker, PCs, Browser, Stosszeiten", aliases=["analyse", "most"])
    p.add_argument("--days", type=int, default=30, help="Zeitraum in Tagen (Standard 30)")
    p.add_argument("--printer", help="nur dieser Drucker")
    p.add_argument("--limit", type=int, default=10, help="Anzahl Einträge pro Liste")
    p = add("last", "Letzte Drucke: wann, welcher Drucker, von welchem PC")
    p.add_argument("-n", type=int, default=15, help="Anzahl Einträge (Standard 15)")
    p.add_argument("--printer", help="nur dieser Drucker")
    p.add_argument("--client", help="nur dieser PC (IP oder Arbeitsplatz)")
    p.add_argument("--errors", action="store_true", help="nur Fehler")
    p = add("printer", "Alles zu einem Drucker: Zebra-Infos, Netzwerk, Web-URL, Nutzung")
    p.add_argument("action", nargs="?", default="info", choices=["info", "ping", "test", "web", "set-ip", "label"])
    p.add_argument("name", nargs="?", help="Name des Druckers (bei nur einem Drucker optional)")
    p.add_argument("value", nargs="?", help="set-ip: neue IP-Adresse")
    p.add_argument("--port", help="set-ip: Port (Standard: bisheriger)")
    p.add_argument("--width", help="label: Etikettenbreite in mm (0 = Druckbreite des Zebra)")
    p.add_argument("--fit", choices=list(LABEL_FIT_MODES), help="label: auto = anpassen, warn = nur warnen, off = aus, fixed = festes Format (--fix)")
    p.add_argument("--fix", help="label: festes Format Breite,Höhe,Rand links,Rand oben in mm – z. B. 55,31,3,3 (mit --fit fixed)")
    p.add_argument("--shift-x", dest="shift_x", help="label: Feinabgleich links/rechts in mm (±10, 0,5er-Schritte)")
    p.add_argument("--shift-y", dest="shift_y", help="label: Feinabgleich oben/unten in mm")
    p.add_argument("--type", default="pdf", choices=["pdf", "zpl"], help=argparse.SUPPRESS)
    p = add("ping", "Drucker, IP oder DNS-Namen anpingen (inkl. Druckerports)")
    p.add_argument("target", nargs="?", help="Druckername, IP oder DNS-Name (bei nur einem Drucker optional)")
    p.add_argument("-c", "--count", type=int, default=4, help="Anzahl Pings (Standard 4)")
    p = add("net", "Netzwerk anzeigen/ändern (IP, DHCP, DNS, Hostname) und testen")
    p.add_argument("action", nargs="?", default="show", choices=["show", "set", "confirm", "rollback", "test", "template"])
    p.add_argument("values", nargs="*", metavar="ip|dhcp|dns|hostname WERT")
    p.add_argument("--gateway", help="Gateway/Router bei 'set ip'")
    p.add_argument("--dns", help="DNS-Server, kommagetrennt")
    p.add_argument("--netmask", help="Subnetzmaske, falls nicht als /24 angegeben")
    p.add_argument("--iface", help="Schnittstelle (Standard: die mit der Standardroute)")
    p.add_argument("--timeout", type=int, default=120, help="Sekunden bis zur automatischen Rückkehr (Standard 120)")
    p.add_argument("--no-rollback", action="store_true", help="ohne automatische Rückkehr (nicht empfohlen)")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    for alias in ("ifconfig", "ipconfig"):
        add(alias, "Netzwerkkarten, IP, Gateway, DNS anzeigen (= net show)")
    p = add("port", "Ports anzeigen/ändern")
    p.add_argument("action", nargs="?", default="show", choices=["show", "set"])
    p.add_argument("name", nargs="?", help="api-http, api-https, web-http, web-https")
    p.add_argument("port", nargs="?", help="neuer Port")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p = add("show", "Übersicht für den Support (show printer NAME, show last, show most …)")
    p.add_argument("what", nargs="?", help="printer, last, most, clients, cert, net, ports, system, queue, config, portal, update")
    p.add_argument("rest", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
    p = add("backup", "Sicherung erstellen/wiederherstellen")
    p.add_argument("action", choices=["create", "restore"])
    p.add_argument("file", nargs="?", help="Datei (create: Zielpfad, restore: Sicherungsdatei)")
    p.add_argument("--encrypt", action="store_true", help="mit Passwort verschlüsseln")
    p = add("sdcard", "SD-Karte schonen (Logs im Arbeitsspeicher)")
    p.add_argument("action", nargs="?", default="status", choices=["status", "on", "off"])
    p.add_argument("--force", action="store_true", help="auch auf SSD einschalten")
    p = add("reset", "Zurücksetzen: Werkseinstellung (--factory) oder einzelne Teile (--config, nur im Debugging-Modus)")
    p.add_argument("--factory", action="store_true", help="Werkseinstellung (auch ohne Debugging-Modus): alles ausser Netzwerk, Ports und Hauptkonto")
    p.add_argument("--config", action="store_true", help="Konfiguration zurücksetzen (Pflicht, Schutz vor Vertippen)")
    for k, v in RESET_PARTS.items():
        p.add_argument("--" + k, action="store_true", help=v)
    p.add_argument("--all", action="store_true", help="alles inkl. Praxis, Statusseite und Zertifikate")
    p.add_argument("--yes", action="store_true", help="ohne Rückfrage (nur mit Auswahl)")
    p = add("reprint", "Auftrag erneut drucken")
    p.add_argument("id", nargs="?", help="Auftrags-ID (ohne: Liste der verfügbaren Aufträge)")
    p.add_argument("--printer", help="auf einem anderen Drucker")
    p = add("alerts", "Benachrichtigungen anzeigen/testen")
    p.add_argument("action", nargs="?", default="show", choices=["show", "test"])
    p = add("update", "Neue Version von GitHub installieren")
    p.add_argument("--check", action="store_true", help="nur prüfen, nicht installieren")
    p.add_argument("--list", action="store_true", help="alle veröffentlichten Versionen anzeigen")
    p.add_argument("--version", help="bestimmte Version installieren (auch ältere = Downgrade)")
    p.add_argument("--force", action="store_true", help="auch dieselbe Version neu installieren")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p.add_argument("--history", action="store_true", help="Update-Verlauf (von → nach) und Sicherungen anzeigen")
    p.add_argument("--channel", choices=["stable", "test"], help="Update-Kanal setzen: stable oder test (Vorabversionen)")
    p = add("downgrade", "Ältere Version von GitHub installieren")
    p.add_argument("version", nargs="?", help="z.B. 1.7.0 (ohne: Auswahl anzeigen)")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p = add("rollback", "Zur vorherigen Version zurück (linprint.py.bak)")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p = add("uninstall", "LinPrint entfernen (mit Warnung und Sicherung)")
    p.add_argument("--purge", action="store_true", default=None, help="auch Einstellungen, Statistik, Zertifikat und Logs löschen")
    p.add_argument("--keep-data", dest="purge", action="store_false", help="Einstellungen und Statistik behalten")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfragen (z.B. NinjaOne)")
    dp = add("doctor", "Installation prüfen")
    dp.add_argument("--export", metavar="DATEI", help="Diagnose als Textdatei speichern (für den Support, ohne Druckinhalte)")
    add("info", "Version, Gerät, Zertifikat und Support anzeigen")
    wp = add("printer-web", "Adresse der Druckeroberfläche anzeigen oder von Hand festlegen (leer = automatisch erkennen)")
    wp.add_argument("name", nargs="?", help="Druckername")
    wp.add_argument("url", nargs="?", help="z.B. https://10.0.0.5:8443/ – „auto“ = wieder automatisch")
    gp = add("notes", "Debugging-Notizen (Debugging-Modus): anzeigen, hinzufügen, löschen")
    gp.add_argument("action", nargs="?", choices=["list", "add", "delete", "clear"], default="list")
    gp.add_argument("text", nargs="*", help="Text der Notiz bzw. ID zum Löschen")
    fp = add("feature", "Funktionen ein-/ausschalten (wie Weboberfläche → Funktionen)")
    fp.add_argument("name", nargs="?", help="Funktion, z.B. retry, web_console, status_page")
    fp.add_argument("state", nargs="?", choices=["on", "off"], help="on oder off")
    fp.add_argument("--yes", action="store_true", help="ohne Rückfrage (für RMM-Skripte)")
    fp.add_argument("--send-to-developer", action="store_true", help="debug_mode: Senden an den Entwickler erlauben")
    fp.add_argument("--browser-log", action="store_true", help="debug_mode: Browser-Fehler mitschreiben")
    add("repair", "Helfer neu einrichten (CUPS im Browser installieren/deinstallieren)")
    p = add("debugging", "Debugging: senden, Browser-Fehler, Empfänger (nur im Debugging-Modus)")
    p.add_argument("action", nargs="?", default="status", choices=["status", "preview", "send", "browser", "send-dev", "to", "dev", "download"])
    p.add_argument("value", nargs="?", help="on|off bzw. E-Mail-Adresse")
    p.add_argument("--anon", action="store_true", help="IP-Adressen und Rechnernamen unkenntlich")
    p.add_argument("--parts", default="diag,log,notes", help="diag,log,notes")
    p = add("passwd", "Admin-Konto setzen/ändern")
    p.add_argument("--user", help="Benutzername")
    p.add_argument("--password-stdin", action="store_true", help="Passwort von der Standardeingabe lesen")
    p.add_argument("--disable", action="store_true", help="Login deaktivieren")
    p = add("service", "Dienst verwalten")
    p.add_argument("action", choices=["install", "uninstall", "start", "stop", "restart", "status", "logs"])
    p = add("discover", "Drucker suchen")
    p.add_argument("--subnet", help="z.B. 192.168.1.0/24 (Standard: automatisch)")
    p.add_argument("--no-scan", action="store_true", help="kein Port-Scan, nur USB/Bonjour/CUPS")
    p.add_argument("-i", "--interactive", action="store_true", help="gefundenen Drucker direkt hinzufügen")
    p = add("probe", "Einzelne IP prüfen")
    p.add_argument("target", help="IP oder IP:PORT")
    add("printers", "Drucker auflisten")
    p = add("add-printer", "Zebra-/RAW-Drucker hinzufügen")
    p.add_argument("name", help="frei wählbarer Name, z.B. Empfang")
    p.add_argument("address", help="IP, IP:PORT oder /dev/usb/lpN")
    p.add_argument("port", nargs="?", default="9100", help=argparse.SUPPRESS)
    p.add_argument("--language", default="zpl", choices=["zpl", "passthrough"], help="zpl (Standard) oder passthrough")
    p.add_argument("--dpi", default="auto", help="auto (Standard), 203, 300, 600")
    p.add_argument("--default", action="store_true", help="als Standard-Etikettendrucker setzen")
    p = add("add-cups", "Büro-/Dokumentdrucker anlegen (CUPS) – einfach: linprint add-cups IP")
    p.add_argument("name", help="Name – oder nur die IP/den Hostnamen des Druckers (Name wird vorgeschlagen)")
    p.add_argument("uri", nargs="?", help="Geräte-URI (ohne: wird aus der IP ermittelt)")
    p.add_argument("--name", dest="newname", help="Name statt des Vorschlags (bei add-cups IP)")
    p.add_argument("--default", action="store_true", help="als Standard-Dokumentdrucker setzen")
    p.add_argument("-y", "--yes", action="store_true", help="Vorschlag ohne Rückfrage übernehmen")
    p.add_argument("--model", default="everywhere", help="everywhere (driverless), raw oder Treiber")
    p.add_argument("--description"); p.add_argument("--location")
    p = add("ticket", "Support-Ticket per E-Mail senden (Praxisdaten werden automatisch ergänzt)")
    p.add_argument("--subject", required=True, help="Betreff")
    p.add_argument("--text", help="Beschreibung (ohne: von der Standardeingabe)")
    p.add_argument("--urgency", default="normal", choices=list(TICKET_URGENCY))
    p.add_argument("--diagnose", action="store_true", help="Diagnose anhängen")
    p.add_argument("--dry-run", action="store_true", help="nur anzeigen, nicht senden")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p = add("rmm", "Überwachung: Status für RMM-Skripte (Exit 0/1/2), Schalter anzeigen, Checkmk einrichten")
    p.add_argument("action", nargs="?", default="show", choices=["show", "status", "checkmk-install"])
    p = add("security", "Sicherheitscheck, gehärteter Modus")
    p.add_argument("action", nargs="?", default="check", choices=["check", "harden", "unharden", "dhcp-ok"])
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p = add("pc", "PCs anzeigen, benennen, Arbeitsplatz zuordnen (erkannt über MAC/Rechnername)")
    p.add_argument("action", nargs="?", default="list", choices=["list", "rename", "assign", "ignore", "unignore", "remove"])
    p.add_argument("pc", nargs="?", help="PC: Name, Rechnername, IP oder MAC")
    p.add_argument("value", nargs="?", help="neuer Name (rename) bzw. Arbeitsplatz (assign, leer = automatisch)")
    p = add("restart", "LinPrint neu starten (mit Warnung) – mit --device das ganze Gerät")
    p.add_argument("--device", action="store_true", help="das ganze Gerät (z. B. Raspberry Pi) neu starten")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage (für RMM-Skripte)")
    p = add("reboot", "ganzes Gerät (z. B. Raspberry Pi) neu starten – wie restart --device")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage (für RMM-Skripte)")
    p = add("cups", "Büro-/Dokumentdrucker (CUPS) ein/aus – aus = schlanker")
    p.add_argument("action", nargs="?", default="status", choices=["status", "on", "off", "install", "remove"],
                   help="install = wie on, remove = wie off --purge (deinstallieren)")
    p.add_argument("--purge", action="store_true", help="bei off: CUPS-Pakete deinstallieren")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p = add("drivers", "CUPS-Treiber suchen")
    p.add_argument("query", nargs="*")
    p = add("rename-printer", "Drucker umbenennen (auch im Befundportal und auf dem Zebra)")
    p.add_argument("old", help="bisheriger Name")
    p.add_argument("new", help="neuer Name (1–20 Zeichen)")
    p = add("remove-printer", "Drucker entfernen")
    p.add_argument("name")
    p = add("default", "Standarddrucker anzeigen/setzen")
    p.add_argument("--label"); p.add_argument("--document")
    p = add("zebra", "Zebra-Drucker verwalten")
    p.add_argument("action", choices=["status", "info", "calibrate", "config-label", "feed", "pause", "resume",
                                      "cancel", "reset", "settings", "send", "counter-clean", "counter-head"])
    p.add_argument("name", help="Name des Druckers")
    p.add_argument("command", nargs="*", help="bei 'send': ZPL/SGD-Befehl")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage (counter-*)")
    p.add_argument("--file", help="bei 'send': Datei senden")
    p.add_argument("--darkness", type=int, help="Druckdichte 0–30")
    p.add_argument("--speed", type=int, help="Geschwindigkeit in Zoll/s (ZD41x: 2–6)")
    p.add_argument("--method", choices=["direct", "transfer"], help="Thermodirekt oder Thermotransfer")
    p.add_argument("--media", choices=["gap", "mark", "continuous"], help="Medienerkennung")
    p.add_argument("--width", type=int, help="Druckbreite in Punkten (z.B. 448 bei 2\" / 203 dpi)")
    p.add_argument("--length", type=int, help="Etikettenlänge in Punkten")
    p = add("config", "Einstellungen anzeigen/ändern")
    p.add_argument("args", nargs="*", metavar="list|get|set ...")
    p = add("capture", "Mitschnitt-Modus (Anfragen analysieren)")
    p.add_argument("action", choices=["on", "off", "status", "show"])
    p.add_argument("--minutes", type=int, default=60, help="Dauer bei 'on' (Standard 60)")
    p.add_argument("--lines", type=int, default=50, help="Anzahl Einträge bei 'show'")
    p = add("test", "Testdruck, Druck-API, Netzwerk und Portale testen")
    p.add_argument("what", nargs="?", default="print", metavar="print|api|net|portal|all",
                   help="print (Standard), api, net, portal, all")
    p.add_argument("target", nargs="?", help="Drucker (print) oder Adresse (portal)")
    p.add_argument("--printer"); p.add_argument("--type", default="pdf", choices=["pdf", "zpl", "svg", "raw", "auto"])
    p.add_argument("--file"); p.add_argument("--copies", type=int, default=1)
    p = add("cert", "HTTPS-Zertifikat: Status, Browser-Vertrauen, neu erstellen")
    p.add_argument("action", nargs="?", choices=["status", "renew", "trust", "clients", "export", "ca", "self", "share"],
                   help="status (Standard), renew, trust, clients, export, ca (eigene Zertifizierungsstelle), self (zurück), share (Verteilen)")
    p.add_argument("--out", help="bei 'export': Zieldatei")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p.add_argument("--trust", action="store_true", help="im System-Trust-Store eintragen")
    p.add_argument("--days", type=int, default=3650)
    p.add_argument("--san", action="append", help="zusätzlicher Hostname/IP")
    add("firewall", "Ports in der Firewall freigeben")
    p = add("web", "Weboberfläche ein-/ausschalten (Headless-Modus)")
    p.add_argument("action", nargs="?", default="status", choices=["on", "off", "status"])
    p.add_argument("--keep-status", action="store_true", help="bei 'off': Statusseite (ohne Login) weiter anbieten")
    p = add("praxis", "Praxis-Stammdaten anzeigen/ändern (Name, Adresse, Ärzte …)")
    p.add_argument("action", nargs="?", default="show", choices=["show", "set", "arzt"])
    p.add_argument("values", nargs="*", metavar="FELD WERT | add NAME | remove NR")
    p.add_argument("--fach", help="Fachrichtung (bei 'arzt add')")
    p.add_argument("--titel", help="Titel, z.B. \"Dr. med.\" (sonst aus dem Namen erkannt)")
    p.add_argument("--vorname", help="Vorname (sonst aus dem Namen erkannt)")
    p.add_argument("--zsr", help="ZSR-Nummer, z.B. A123456")
    p.add_argument("--gln", help="GLN (13 Ziffern)")
    p.add_argument("--einsender", help="Einsender-Nummer (Labor)")
    p = add("logo", "Praxis-Logo setzen/entfernen")
    p.add_argument("action", nargs="?", default="status", choices=["status", "set", "remove", "reset"], help="reset = remove (Standardlogo)")
    p.add_argument("file", nargs="?", help="bei 'set': PNG/JPG/WebP/SVG, max. 512 KB")
    p = add("preview", "Etikett-Vorschau als PNG (PDF/SVG wie der Zebra es druckt)")
    p.add_argument("file", help="PDF- oder SVG-Datei")
    p.add_argument("--out", help="Zieldatei (Standard: NAME-vorschau.png)")
    p.add_argument("--dpi", type=int, help="203 (Standard), 300 oder 600")
    p.add_argument("--type", choices=["pdf", "svg"], help="Format (Standard: automatisch)")
    p.add_argument("--pages", type=int, default=4, help="höchstens so viele Seiten (Standard 4)")
    p = sub.add_parser("pkg")  # intern: von den .deb-Skripten aufgerufen (ohne Hilfeeintrag)
    p.add_argument("action", choices=["configure", "remove", "image-files", "firstboot-files"])
    p.add_argument("old", nargs="?", default="", help="configure: alte Version · image-files: Zielordner (Root-Dateisystem)")
    add("fix-permissions", "Dateirechte reparieren")
    add("run", "Dienst starten (systemd)")
    add("debug", "Im Vordergrund mit Debug-Ausgabe")
    add("version", "Version anzeigen")
    p = add("help", "Hilfe anzeigen")
    p.add_argument("topic", nargs="?")
    return ap, sub


SHELL_HELP = [
    ("Drucker", None),
    ("status", "Status anzeigen"), ("printers", "Drucker und ihr Zustand"), ("show printer NAME", "alles zu einem Drucker inkl. Web-URL"),
    ("ping NAME|IP", "Drucker/IP anpingen inkl. Druckerports"), ("test print NAME", "Testdruck"),
    ("queue", "Druckwarteschlange"), ("reprint", "Aufträge erneut drucken"), ("zebra calibrate NAME", "Zebra kalibrieren"),
    ("discover -i", "Drucker suchen und hinzufügen"), ("station list", "Drucker pro Arbeitsplatz"),
    ("Auswertung", None),
    ("last", "letzte Drucke (wann, welcher Drucker, welcher PC)"), ("top", "meistgenutzte Drucker, PCs, Browser"),
    ("stats --by client", "Etiketten pro Arbeitsplatz/PC"), ("stats", "Statistik und Druckkopf"),
    ("Diagnose", None),
    ("test api", "Druck-API wie ein Arbeitsplatz testen"), ("test net", "Gateway, DNS, Internet"),
    ("test portal URL", "Online-Portal: DNS, Zertifikat, HTTP"), ("cert", "Zertifikat und Browser-Vertrauen"),
    ("doctor", "Installation prüfen"), ("service logs", "Live-Protokoll (Strg+C beendet)"),
    ("System & Netzwerk", None),
    ("ifconfig", "Netzwerkkarten, IP, Gateway, DNS"), ("sudo net set ip|dhcp|dns|hostname", "Netzwerk ändern (mit Rückkehr)"),
    ("port", "Ports anzeigen · sudo port set …"), ("system", "CPU, RAM, Speicher"),
    ("sudo update · rollback · uninstall", "Version verwalten"),
    ("Konsole", None),
    ("help BEFEHL", "Hilfe zu einem Befehl"), ("sudo BEFEHL", "Befehl mit Admin-Rechten"),
    ("clear", "Bildschirm leeren"), ("exit", "Konsole verlassen"),
]


def _read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return default


def _bar(pct, width=12):
    pct = max(0, min(100, pct))
    full = round(pct / 100 * width)
    col = "32" if pct < 75 else ("33" if pct < 90 else "31")
    return color(col, "█" * full) + color("2", "░" * (width - full)) + f" {pct:3.0f}%"


def _gib(b):
    return f"{b / 1024 ** 3:.1f} GB" if b >= 1024 ** 3 else f"{b / 1024 ** 2:.0f} MB"


def system_info(cfg):
    """Kennzahlen der Maschine für die Konsole (nur lokal gelesen)."""
    info = {}
    model = _read("/proc/device-tree/model").strip("\x00 \n")
    if not model:
        cpu = _read("/proc/cpuinfo")
        m = re.search(r"model name\s*:\s*(.+)", cpu)
        model = m.group(1).strip() if m else platform.machine()
    info["Gerät"] = f"{socket.gethostname()} · {model}"
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', _read("/etc/os-release"), re.M))
    info["System"] = f"{osr.get('PRETTY_NAME', 'Linux')} · Kernel {platform.release()} · {platform.machine()}"
    load = _read("/proc/loadavg").split()
    cores = os.cpu_count() or 1
    temp = _read("/sys/class/thermal/thermal_zone0/temp").strip()
    cpu_txt = f"{cores} Kerne · Last {load[0] if load else '?'} / {load[1] if len(load) > 1 else '?'} / {load[2] if len(load) > 2 else '?'}"
    if temp.isdigit():
        t = int(temp) / 1000
        cpu_txt += " · " + color("32" if t < 70 else ("33" if t < 80 else "31"), f"{t:.0f} °C")
    info["CPU"] = cpu_txt
    mem = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", _read("/proc/meminfo"), re.M)}
    if mem.get("MemTotal"):
        used = mem["MemTotal"] - mem.get("MemAvailable", mem.get("MemFree", 0))
        info["RAM"] = f"{_bar(100 * used / mem['MemTotal'])}  {_gib(used)} von {_gib(mem['MemTotal'])}"
    try:
        du = shutil.disk_usage("/")
        kind = {"sd": "SD-Karte", "ssd": "SSD/Festplatte"}.get(root_storage(), "")
        info["Speicher"] = (f"{_bar(100 * du.used / du.total)}  {_gib(du.used)} von {_gib(du.total)}"
                            + (f" · {kind}" if kind else "") + (" · geschont" if cfg.getbool("system", "sd_protect") else ""))
    except OSError:
        pass
    ips = [ip for ip in local_ips() if not ip.startswith("127.") and ip != "::1"]
    info["Netzwerk"] = ", ".join(ips[:3]) or "keine IP-Adresse"
    gw = ""
    for ln in _read("/proc/net/route").splitlines()[1:]:
        f = ln.split()
        if len(f) > 2 and f[1] == "00000000":
            gw = socket.inet_ntoa(struct.pack("<L", int(f[2], 16)))
            break
    dns = re.findall(r"^nameserver\s+(\S+)", _read("/etc/resolv.conf"), re.M)
    info["Gateway/DNS"] = f"{gw or '–'} · DNS {', '.join(dns[:2]) or '–'}"
    up = _read("/proc/uptime").split()
    if up:
        sec = int(float(up[0]))
        d, h, m = sec // 86400, sec % 86400 // 3600, sec % 3600 // 60
        info["Laufzeit"] = (f"{d} T " if d else "") + f"{h} Std {m} Min"
    sync = ""
    try:
        r = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True, timeout=3)
        sync = {"yes": " · Zeit synchronisiert", "no": " · " + color("33", "Zeit nicht synchronisiert")}.get(r.stdout.strip(), "")
    except (OSError, subprocess.SubprocessError):
        pass
    info["Uhrzeit"] = datetime.datetime.now().strftime("%d.%m.%Y %H:%M") + sync
    return info


def system_info_lines(cfg):
    return "\n".join(f"  {color('38;5;110', (k + ':').ljust(13))} {v}" for k, v in system_info(cfg).items())


def _shell_help():
    print(color("1", "  Befehle") + color("2", "  (ohne „linprint“ davor)"))
    for c, d in SHELL_HELP:
        if d is None:
            print(color("1;38;5;110", f"\n   {c}"))
        else:
            print(f"   {color('38;5;37', c.ljust(36))} {d}")
    print()


def interactive_shell(cfg, sub, root_args):
    """linprint ohne Befehl: Konsole mit Kopf (einmal), Befehle direkt eingeben, „exit“ beendet."""
    import shlex
    try:
        import readline
    except ImportError:
        readline = None
    hist = os.path.expanduser("~/.linprint_history")
    if readline:
        words = sorted(set(sub.choices) | {"exit", "quit", "help", "clear", "sudo"})
        readline.set_completer(lambda text, i: ([w + " " for w in words if w.startswith(text)] + [None])[i]
                               if readline.get_begidx() == 0 else None)
        readline.parse_and_bind("tab: complete")
        try:
            readline.read_history_file(hist)
        except OSError:
            pass
    os.system("clear")
    print(big_banner() + "\n")
    try:
        print(system_info_lines(cfg) + "\n")
    except Exception as e:
        log.debug("Systeminfo: %s", e)
    print(status_lines(cfg, fetch_summary(cfg)) + "\n")
    print(color("2", "  Befehle direkt eingeben, z.B. status, printers, queue  ·  help = Übersicht  ·  exit = beenden\n"))
    os.environ["LINPRINT_NO_BANNER"] = "1"
    tag = " (root)" if is_root() else ""
    prompt = f"\001\033[38;5;37m\002linprint{tag} ❯\001\033[0m\002 "
    blocking = {"run", "debug", "setup"}
    while True:
        try:
            line = input(prompt).strip()
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            continue
        if not line:
            continue
        try:
            parts = shlex.split(line)
        except ValueError as e:
            print(f"Eingabe nicht lesbar: {e}")
            continue
        if parts[0] == "linprint":
            parts = parts[1:] or ["help"]
        cmd = parts[0].lower()
        if cmd in ("exit", "quit", "q", "logout"):
            break
        if cmd == "clear":
            os.system("clear")
            print_header(cfg)
            continue
        if cmd in ("help", "?", "hilfe") and len(parts) == 1:
            _shell_help()
            continue
        if cmd == "status" and len(parts) == 1:
            print(status_lines(cfg, fetch_summary(cfg)) + "\n")
            continue
        if cmd in ("system", "info", "sysinfo"):
            print(system_info_lines(cfg) + "\n")
            continue
        if cmd not in sub.choices and cmd != "sudo":
            print(f"Unbekannter Befehl „{parts[0]}“ – {color('38;5;37', 'help')} zeigt alle Befehle.")
            continue
        try:
            if cmd == "sudo" or parts[0] in blocking or (cmd == "service" and parts[1:2] in (["status"], ["logs"])):
                pre = ["sudo"] if cmd == "sudo" else []
                rest = parts[1:] if cmd == "sudo" else parts
                if rest[:1] == ["linprint"]:
                    rest = rest[1:]
                subprocess.call(pre + [sys.executable, SCRIPT_PATH] + root_args + ["-q"] + rest,
                                env=dict(os.environ, LINPRINT_ROOT=cfg.root))
            else:
                main(root_args + ["-q"] + parts)
        except SystemExit as e:
            if e.code not in (None, 0) and not isinstance(e.code, int):
                print(e.code)
        except KeyboardInterrupt:
            print()
        except Exception as e:
            print(color("31", f"Fehler: {e}"))
        cfg.load()
    if readline:
        try:
            readline.set_history_length(500)
            readline.write_history_file(hist)
        except OSError:
            pass
    print(color("2", "LinPrint-Konsole beendet."))


CLI_AUDIT = {  # Befehl → Aktion im Audit-Log (nur ändernde Befehle, nur mit sudo)
    "passwd": "USER_UPDATED", "add-printer": "PRINTER_CREATED", "add-cups": "PRINTER_CREATED",
    "remove-printer": "PRINTER_DELETED", "rename-printer": "PRINTER_UPDATED", "default": "PRINTER_UPDATED", "zebra": "PRINTER_UPDATED",
    "config": "SETTINGS_CHANGED", "station": "STATION_SAVED", "sdcard": "SETTINGS_CHANGED", "reset": "CONFIG_RESET",
    "capture": "SETTINGS_CHANGED", "motd": "SETTINGS_CHANGED", "firewall": "SETTINGS_CHANGED",
    "cert": "SETTINGS_CHANGED", "setup": "SETTINGS_CHANGED", "service": "SETTINGS_CHANGED",
    "queue": "QUEUE_ACTION", "backup": "BACKUP_RESTORED", "update": "UPDATE_INSTALLED",
    "downgrade": "UPDATE_INSTALLED", "net": "SETTINGS_CHANGED", "port": "SETTINGS_CHANGED", "web": "SETTINGS_CHANGED",
    "praxis": "SETTINGS_CHANGED", "logo": "SETTINGS_CHANGED",
}


def main(argv=None):
    ap, sub = build_parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        cfg = Config(args.root or find_root())
        if sys.stdin.isatty() and sys.stdout.isatty() and not os.environ.get("LINPRINT_NO_BANNER"):
            return interactive_shell(cfg, sub, ["--root", args.root] if args.root else [])
        print_header(cfg)
        print(color("1", "  Wichtige Befehle"))
        for c, d in (("status", "Status anzeigen"), ("printers", "Drucker und ihr Zustand"),
                     ("discover -i", "Drucker suchen und hinzufügen"), ("queue", "Druckwarteschlange"),
                     ("station list", "Drucker pro Arbeitsplatz"), ("stats", "Statistik und Druckkopf"),
                     ("doctor", "Installation prüfen"), ("--help", "alle Befehle")):
            print(f"   {color('38;5;37', ('linprint ' + c).ljust(24))} {d}")
        print()
        return
    if args.cmd == "help":
        if args.topic and args.topic in sub.choices:
            sub.choices[args.topic].print_help()
        else:
            if not os.environ.get("LINPRINT_NO_BANNER"):
                print(big_banner() + "\n")
            ap.print_help()
        return
    if args.cmd == "version":
        print(f"{NAME} {VERSION} by {AUTHOR}")
        return
    cfg = Config(args.root or find_root())
    resolve_printer_args(cfg, args)
    if args.cmd not in ("pkg", "uninstall", "run", "debug", "repair"):
        ensure_root_helpers(cfg)
        if is_root():
            access_file_cleanup(cfg)
    if (args.cmd not in ("run", "debug", "setup", "status", "service", "capture", "pkg") and not args.quiet
            and sys.stdout.isatty() and not os.environ.get("LINPRINT_NO_BANNER") and cfg.getbool("general", "cli_banner")):
        try:
            print_header(cfg)
        except Exception:
            pass
    handlers = {
        "run": lambda: serve(cfg), "debug": lambda: serve(cfg, debug=True),
        "setup": lambda: cmd_setup(cfg, args), "doctor": lambda: cmd_doctor(cfg, args), "notes": lambda: cmd_debug(cfg, args),
        "printer-web": lambda: cmd_printer_web(cfg, args),
        "info": lambda: print(info_text(cfg)), "feature": lambda: cmd_feature(cfg, args),
        "passwd": lambda: cmd_passwd(cfg, args), "service": lambda: cmd_service(cfg, args),
        "discover": lambda: cmd_discover(cfg, args), "probe": lambda: cmd_probe(cfg, args),
        "printers": lambda: cmd_printers(cfg, args), "add-printer": lambda: cmd_add_printer(cfg, args),
        "add-cups": lambda: cmd_add_cups(cfg, args), "drivers": lambda: cmd_drivers(cfg, args),
        "pc": lambda: cmd_pc(cfg, args), "ticket": lambda: cmd_ticket(cfg, args),
        "rmm": lambda: cmd_rmm(cfg, args), "security": lambda: cmd_security(cfg, args), "cups": lambda: cmd_cups(cfg, args), "restart": lambda: cmd_restart(cfg, args),
        "reboot": lambda: (setattr(args, "device", True), cmd_restart(cfg, args)),
        "debugging": lambda: cmd_debugging(cfg, args), "repair": lambda: cmd_repair(cfg, args), "export": lambda: cmd_export(cfg, args), "mail": lambda: cmd_mail(cfg, args), "remove-printer": lambda: cmd_remove_printer(cfg, args), "rename-printer": lambda: cmd_rename_printer(cfg, args), "default": lambda: cmd_default(cfg, args),
        "zebra": lambda: cmd_zebra(cfg, args), "config": lambda: cmd_config(cfg, args),
        "test": lambda: cmd_test(cfg, args), "cert": lambda: cmd_cert(cfg, args),
        "capture": lambda: cmd_capture(cfg, args),
        "status": lambda: cmd_status(cfg, args), "motd": lambda: cmd_motd(cfg, args), "notice": lambda: cmd_notice(cfg, args),
        "statuspage": lambda: cmd_statuspage(cfg, args),
        "firefox": lambda: cmd_firefox(cfg, args),
        "maintenance": lambda: cmd_maintenance(cfg, args), "user": lambda: cmd_user(cfg, args),
        "queue": lambda: cmd_queue(cfg, args), "station": lambda: cmd_station(cfg, args),
        "stats": lambda: cmd_stats(cfg, args), "backup": lambda: cmd_backup(cfg, args),
        "update": lambda: cmd_update(cfg, args), "downgrade": lambda: cmd_downgrade(cfg, args),
        "rollback": lambda: cmd_rollback(cfg, args), "uninstall": lambda: cmd_uninstall(cfg, args),
        "net": lambda: cmd_net(cfg, args), "ifconfig": lambda: print_net(cfg), "ipconfig": lambda: print_net(cfg),
        "port": lambda: cmd_port(cfg, args), "ping": lambda: cmd_ping(cfg, args), "printer": lambda: cmd_printer(cfg, args),
        "last": lambda: cmd_last(cfg, args), "top": lambda: cmd_top(cfg, args), "analyse": lambda: cmd_top(cfg, args),
        "most": lambda: cmd_top(cfg, args), "show": lambda: cmd_show(cfg, args),
        "reprint": lambda: cmd_reprint(cfg, args), "sdcard": lambda: cmd_sdcard(cfg, args), "reset": lambda: cmd_reset(cfg, args), "alerts": lambda: cmd_alerts(cfg, args),
        "firewall": lambda: cmd_firewall(cfg, args), "web": lambda: cmd_web(cfg, args),
        "praxis": lambda: cmd_praxis(cfg, args), "logo": lambda: cmd_logo(cfg, args), "preview": lambda: cmd_preview(cfg, args), "pkg": lambda: cmd_pkg(cfg, args),
        "fix-permissions": lambda: cmd_fix_permissions(cfg, args),
    }
    cli_action = CLI_AUDIT.get(args.cmd)
    if args.cmd == "config" and not (len(args.args) >= 2 and args.args[0] != "get"):
        cli_action = None  # nur Änderungen protokollieren
    if args.cmd in ("service", "capture", "sdcard", "motd", "web", "praxis", "logo", "queue", "station", "backup", "zebra", "net", "port") and \
            getattr(args, "action", "") in ("status", "list", "show", "clients", "create", "info", "logs", "test"):
        cli_action = None
    cli_user = "cli:" + (os.environ.get("SUDO_USER") or actor())
    if (args.cmd == "default" and not (args.label or args.document)) or \
            (args.cmd == "update" and (args.check or args.list)) or (args.cmd == "cert" and args.action in (None, "status", "clients", "export")
                                                                      and not (args.trust or args.san)):
        cli_action = None
    cli_details = {k: v for k, v in vars(args).items() if k not in ("root", "quiet", "cmd", "args") and v not in (None, False, [])}
    if args.cmd == "config" and cli_action:
        key = args.args[-2] if args.args[0] != "set" or len(args.args) == 3 else args.args[-2]
        cli_details = {"key": key, "value": "***" if any(x in key.lower() for x in _SECRET_KEYS) else args.args[-1]}
    try:
        handlers[args.cmd]()
        if cli_action and is_root():
            log_audit(cfg, cli_user, "ADMIN", cli_action, {"cli": args.cmd, **cli_details})
    except PermissionError as e:
        raise SystemExit(f"Keine Berechtigung ({e.filename}) – bitte mit sudo ausführen.")
    except (PrintError, ValueError) as e:
        if cli_action and is_root():
            log_audit(cfg, cli_user, "ADMIN", cli_action, {"cli": args.cmd, **cli_details, "error": str(e)}, "ERROR")
        raise SystemExit(f"Fehler: {e}")
    except (KeyboardInterrupt, EOFError):
        print()
        raise SystemExit(130)
    finally:
        if is_root() and args.cmd != "run" and os.path.isdir(cfg.root) and service_ids():
            own_tree(cfg.root)


#@plattform? anpassungen.py
if __name__ == "__main__":
    main()

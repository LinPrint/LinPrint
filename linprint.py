#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LinPrint – Druckdienst für Zebra-Etikettendrucker und CUPS unter Linux
(entwickelt für den 24/7-Betrieb auf dem Raspberry Pi)

  * HTTP/HTTPS-API zum Drucken von PDF, SVG und ZPL
  * Weboberfläche mit Login, Druckersuche und Zebra-Verwaltung
  * Zebra direkt über Netzwerk (TCP 9100) oder USB (/dev/usb/lp*),
    PDF/SVG werden automatisch in ZPL umgewandelt
  * CUPS für Dokument-/Büro-Drucker
  * systemd-Dienst mit Autostart und Watchdog

Nur Python-Standardbibliothek.  Hilfe:  linprint --help

Credits: Adrian Meier
"""

import argparse
import base64
import codecs
import collections
import concurrent.futures
import configparser
import csv
import datetime
import getpass
import glob
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import logging
import logging.handlers
import os
import platform
import random
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import sqlite3
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import threading
import time
import urllib.request
import uuid
import zlib
from email.parser import BytesParser
from email.policy import HTTP as HTTP_POLICY
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

VERSION = "2.0.3"
APP = "linprint"
NAME = "LinPrint"
AUTHOR = "Adrian Meier"
SCRIPT_PATH = os.path.abspath(__file__)
DEFAULT_ROOT = "/opt/linprint"
SERVICE_USER = "linprint"
RAM_LOG_DIR = "/run/linprint"
JOURNALD_DROPIN = "/etc/systemd/journald.conf.d/linprint-sd.conf"
UNIT_PATH = "/etc/systemd/system/linprint.service"
WRAPPER_PATH = "/usr/local/bin/linprint"
DPKG_LIST = "/var/lib/dpkg/info/linprint.list"   # vorhanden = als .deb-Paket installiert
ACCESS_FILE = "/root/linprint-zugang.txt"        # Zugangsdaten nach der Paket-Installation

log = logging.getLogger(APP)

BANNER = r"""
 _    _      ___     _     _
| |  (_)_ _ | _ \_ _(_)_ _| |_
| |__| | ' \|  _/ '_| | ' \  _|
|____|_|_||_|_| |_| |_|_||_\__|
"""


def color(code, text):
    return f"\033[{code}m{text}\033[0m" if (sys.stdout.isatty() or os.environ.get("LINPRINT_COLOR") == "1") else text


def print_banner(subtitle=""):
    print(color("38;5;36", BANNER.rstrip("\n")))
    print(color("2", f"  Zebra- & CUPS-Druckdienst · v{VERSION} · by {AUTHOR}"))
    if subtitle:
        print(color("1", f"\n  {subtitle}"))
    print()


def ok(msg):
    print(f"  {color('32', '✓')} {msg}")


def warn(msg):
    print(f"  {color('33', '!')} {msg}")


def fail(msg):
    print(f"  {color('31', '✗')} {msg}")


# ==========================================================================
# Hilfsfunktionen
# ==========================================================================

def _run(cmd, timeout=20, input_bytes=None):
    env = dict(os.environ, LANG="C", LC_ALL="C")
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env, input=input_bytes)


def _out(r):
    return (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def is_root():
    return hasattr(os, "geteuid") and os.geteuid() == 0


def service_ids():
    try:
        import pwd
        pw = pwd.getpwnam(SERVICE_USER)
        return pw.pw_uid, pw.pw_gid
    except (KeyError, ImportError):
        return None


def own(path):
    ids = service_ids()
    if ids and is_root() and os.path.exists(path):
        try:
            os.chown(path, *ids)
        except OSError:
            pass


def own_tree(root):
    ids = service_ids()
    if not (ids and is_root() and os.path.isdir(root)):
        return
    for d, _, files in os.walk(root):
        for n in [d] + [os.path.join(d, f) for f in files]:
            try:
                os.chown(n, *ids)
            except OSError:
                pass


def sd_notify(msg):
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(msg.encode(), addr)
    except OSError:
        pass


def systemctl(*args):
    if not shutil.which("systemctl"):
        return None
    try:
        return _run(["systemctl", *args], timeout=30)
    except Exception:
        return None


def service_state():
    r1, r2 = systemctl("is-enabled", "linprint"), systemctl("is-active", "linprint")
    en = (r1.stdout.decode().strip() if r1 else "") or "unbekannt"
    ac = (r2.stdout.decode().strip() if r2 else "") or "unbekannt"
    return en, ac


def root_storage():
    """Art des Datenträgers mit dem Wurzeldateisystem: 'sd', 'ssd' (inkl. USB-SSD/NVMe/HDD) oder ''."""
    dev = ""
    try:
        r = subprocess.run(["findmnt", "-n", "-o", "SOURCE", "/"], capture_output=True, text=True, timeout=5)
        dev = r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    if not dev:
        try:
            with open("/proc/mounts") as f:
                dev = next((ln.split()[0] for ln in f if ln.split()[1:2] == ["/"]), "")
        except OSError:
            return ""
    real = os.path.realpath(dev) if dev.startswith("/dev/") else dev
    if "mmcblk" in real:
        return "sd"
    if re.search(r"/dev/(sd[a-z]|nvme|vd[a-z]|hd[a-z])", real):
        return "ssd"
    return ""


def storage_text(cfg):
    kind = root_storage()
    on = cfg.getbool("system", "sd_protect")
    if kind == "sd":
        return ("SD-Karte, Schutz aktiv" if on else "SD-Karte, Schutz aus"), ("ok" if on else "warn")
    if kind == "ssd":
        return ("SSD/Festplatte" + (", Schutz aktiv" if on else "")), "ok"
    return ("unbekannt" + (", Schutz aktiv" if on else "")), "ok"


def is_raspberry_pi():
    try:
        with open("/proc/device-tree/model", encoding="utf-8", errors="ignore") as f:
            return "raspberry" in f.read().lower()
    except OSError:
        return False


# ==========================================================================
# Konfiguration
# ==========================================================================

DEFAULTS = {
    "logging": {"level": "INFO", "retention_days": "7", "capture_until": "0"},
    "printers": {"document": "", "label": "", "unknown_fallback": "true", "status_check": "true"},
    "jobs": {"reprint_minutes": "10"},
    "alerts": {"webhook_url": "", "email_to": "", "email_from": "", "smtp_host": "", "smtp_port": "587",
               "smtp_user": "", "smtp_password": "", "smtp_starttls": "true", "after_minutes": "10", "on_start": "true"},
    "general": {"rootdir": "", "UI_LANGUAGE": "de", "cli_banner": "true", "default_view": "auto",
                "site_name": "", "logo_type": "", "status_page": "true", "status_actions": "false",
                "ui_theme": "gray", "console_mode": "floating", "config_version": "3"},
    "status": {"support_name": "", "support_phone": "", "support_email": "", "support_hours": "",
               "remote_label": "Fernwartung starten", "remote_url": "", "notice_text": "", "notice_until": "", "notice_enabled": "false",
               "show_author": "true"},
    "queue": {"enabled": "false", "max_age_minutes": "5", "retry_seconds": "10", "hold_on_problem": "false"},
    "update": {"repo": "LinPrint/LinPrint", "check": "true", "channel": "stable"},
    "stats": {"head_warn_km": "0"},
    "diagnose": {"targets": ""},
    "system": {"sd_protect": "false"},
    "network": {
        "bind": "::",
        "http_enabled": "true",
        "https_enabled": "true",
        "api_port_http": "33598",
        "web_port_http": "33600",
        "api_port_https": "33599",
        "web_port_https": "33601",
        "network_timeout": "5",
        "tls_autodetect": "true",
        "web_mode": "on",
    },
    "security": {
        "web_login": "true",
        "web_user": "",
        "web_password_hash": "",
        "session_hours": "12",
        "idle_minutes": "15",
        "session_secret": "",
        "web_redirect_https": "true",
        "cors_origins": "*",
        "api_key": "",
        "api_allow": "",
        "web_console": "true",
        "hardened": "false",
        "cert_mode": "self",
        "dhcp_ack": "false",
    },
    "features": {"discovery_background": "true", "pc_capture": "true"},
    "cups": {"enabled": "false"},
    "ticket": {"email": ""},
    "rmm": {"ninjaone": "false", "action1": "false", "checkmk": "false", "kuma": "false", "kuma_push_url": "",
            "ninja_field": "linprintStatus"},
}

# Werte, die sich mit 2.0.2 als Standard geändert haben: alte Installationen behalten ihr bisheriges Verhalten
LEGACY_DEFAULTS = {("general", "ui_theme"): "auto", ("general", "status_actions"): "true"}
# … ausser diese, die bewusst auch bei bestehenden Installationen umgestellt werden (Info in der Glocke)
CHANGED_ON_UPDATE = {("queue", "enabled"): ("false", "Nachdrucken bei Druckerausfall ist jetzt standardmässig aus – Aufträge schlagen sofort fehl, statt später unbemerkt gedruckt zu werden.")}

# Schlüssel -> (Beschreibung, Typ, Neustart nötig)
CONFIG_DOCS = {
    "general.ui_theme": ("Standard-Farbe der Weboberfläche: gray, dark, light, auto", "choice:gray,dark,light,auto", False),
    "general.console_mode": ("Web-Konsole: floating (freischwebend), tab (neuer Tab) oder docked (angedockt)", "choice:floating,tab,docked", False),
    "status.support_name": ("Statusseite: Name des IT-Supports", "str", False),
    "status.support_phone": ("Statusseite: Telefonnummer des Supports", "str", False),
    "status.support_email": ("Statusseite: E-Mail des Supports", "str", False),
    "status.support_hours": ("Statusseite: Erreichbarkeit, z.B. Mo–Fr 8–17 Uhr", "str", False),
    "status.remote_label": ("Statusseite: Text des Fernwartungs-Knopfs", "str", False),
    "status.remote_url": ("Statusseite: Link für die Fernwartung (nur https://)", "str", False),
    "status.notice_text": ("Statusseite: Hinweistext (leer = keiner)", "str", False),
    "status.notice_enabled": ("Statusseite: Hinweis anzeigen (true/false)", "bool", False),
    "status.notice_until": ("Statusseite: Hinweis anzeigen bis (JJJJ-MM-TT, leer = immer)", "str", False),
    "status.show_author": ("Statusseite: Entwickler unten anzeigen (true/false)", "bool", False),
    "security.web_console": ("Web-Konsole (nur LinPrint-Befehle) in der Weboberfläche erlauben (true/false)", "bool", False),
    "features.discovery_background": ("Druckersuche im Hintergrund (nur eigenes Netz) (true/false)", "bool", False),
    "rmm.ninjaone": ("NinjaOne: Status in ein benutzerdefiniertes Feld schreiben (true/false)", "bool", False),
    "rmm.ninja_field": ("NinjaOne: Name des benutzerdefinierten Felds", "str", False),
    "rmm.action1": ("Action1: Statusdatei für Skripte (true/false)", "bool", False),
    "rmm.checkmk": ("Checkmk: Local Check (true/false)", "bool", False),
    "rmm.kuma": ("Uptime Kuma: /health von aussen erreichbar + Push (true/false)", "bool", False),
    "rmm.kuma_push_url": ("Uptime Kuma: Push-URL (https://…/api/push/…, leer = nur /health)", "str", False),
    "security.hardened": ("Gehärteter Modus (true/false) – umstellen mit: sudo linprint security harden", "bool", False),
    "security.cert_mode": ("Zertifikat: self (selbst signiert) oder ca (eigene Zertifizierungsstelle)", "str", False),
    "security.dhcp_ack": ("DHCP-Hinweis ausblenden (IP ist im Router reserviert)", "bool", False),
    "update.channel": ("Update-Kanal: stable (nur freigegebene Versionen) oder test (auch Vorabversionen)", "str", False),
    "ticket.email": ("Support-Ticket: Empfänger-Adresse (leer = E-Mail des Supports auf der Statusseite)", "str", False),
    "cups.enabled": ("Büro-/Dokumentdrucker über CUPS (true/false) – einschalten mit: sudo linprint cups on", "bool", False),
    "features.pc_capture": ("PC-Erfassung: MAC und Rechnername für die PC-Liste (true/false)", "bool", False),
    "general.UI_LANGUAGE": ("Sprache der Weboberfläche: de, en, fr, it", "choice:de,en,fr,it", False),
    "logging.level": ("Detailgrad des Logs: DEBUG, INFO, WARNING, ERROR", "choice:DEBUG,INFO,WARNING,ERROR", False),
    "logging.retention_days": ("Wie viele Tage Logdateien aufbewahrt werden", "int", True),
    "printers.document": ("Standard-Dokumentdrucker (PDF ohne Druckerangabe)", "str", False),
    "printers.label": ("Standard-Etikettendrucker (ZPL/SVG ohne Druckerangabe)", "str", False),
    "printers.unknown_fallback": ("Unbekannter Druckername in der Anfrage → Arbeitsplatz/Standard verwenden statt Fehler", "bool", False),
    "general.default_view": ("Ansicht der Weboberfläche: auto (ein Drucker → einfach, mehrere → erweitert) oder advanced (immer erweitert)", "choice:auto,simple,advanced", False),
    "general.site_name": ("Name der Praxis neben dem Logo (Weboberfläche, Statusseite)", "str", False),
    "general.status_page": ("Statusseite ohne Login unter /status (nur Druckername und Zustand) (true/false)", "bool", False),
    "general.status_actions": ("Auf der Statusseite Testetikett und „Fortsetzen“ erlauben (true/false)", "bool", False),
    "general.cli_banner": ("Schriftzug und Status bei jedem linprint-Befehl anzeigen (true/false)", "bool", False),
    "system.sd_protect": ("SD-Karte schonen: Logs im Arbeitsspeicher, Statistik seltener speichern (sudo linprint sdcard on|off)", "bool", True),
    "printers.status_check": ("Zebra-Status vor jedem Druck prüfen und im Auftrag vermerken (Papier leer, Deckel offen …)", "bool", False),
    "queue.hold_on_problem": ("Bei Papier leer/Deckel offen/Pause den Auftrag in LinPrint zurückhalten statt an den Drucker senden", "bool", False),
    "jobs.reprint_minutes": ("Druckinhalte so viele Minuten im Arbeitsspeicher halten für „Erneut drucken“ (0 = aus, max. 120)", "int", False),
    "security.api_allow": ("Druck-API nur für diese PCs/Netze, z.B. 192.168.1.0/24, empfang-pc (leer = alle)", "str", False),
    "alerts.webhook_url": ("Benachrichtigung per Webhook (Teams, Slack, Discord, ntfy …)", "str", False),
    "alerts.email_to": ("Benachrichtigung per E-Mail an (mehrere mit Komma)", "str", False),
    "alerts.email_from": ("Absender der E-Mails", "str", False),
    "alerts.smtp_host": ("SMTP-Server", "str", False),
    "alerts.smtp_port": ("SMTP-Port (587 STARTTLS, 465 SSL)", "port", False),
    "alerts.smtp_user": ("SMTP-Benutzer", "str", False),
    "alerts.smtp_password": ("SMTP-Passwort", "str", False),
    "alerts.smtp_starttls": ("STARTTLS verwenden", "bool", False),
    "alerts.after_minutes": ("Störung erst melden, wenn sie so viele Minuten dauert", "int", False),
    "alerts.on_start": ("Meldung, wenn der Dienst startet (z.B. nach Stromausfall)", "bool", False),
    "queue.enabled": ("Druckwarteschlange: Aufträge bei nicht erreichbarem Drucker zurückhalten (true/false)", "bool", False),
    "queue.max_age_minutes": ("Wartende Aufträge nach so vielen Minuten verwerfen (veraltete Etiketten vermeiden)", "int", False),
    "queue.retry_seconds": ("Abstand zwischen zwei Sendeversuchen in Sekunden", "int", False),
    "update.repo": ("GitHub-Repository für Updates (Standard LinPrint/LinPrint, leer = keine Updates)", "str", False),
    "update.check": ("Alle 12 Stunden nach Updates suchen (true/false)", "bool", False),
    "stats.head_warn_km": ("Warnung, wenn der Druckkopf so viele km gedruckt hat (0 = aus; Wert aus dem Datenblatt)", "int", False),
    "diagnose.targets": ("Online-Befundportal(e) und weitere Dienste für „linprint test portal“, kommagetrennt (z.B. https://portal.example.ch)", "str", False),
    "network.bind": ("Lausch-Adresse: '::' = alle (IPv4+IPv6), '127.0.0.1' = nur lokal", "str", True),
    "network.http_enabled": ("HTTP-Ports aktivieren (true/false)", "bool", True),
    "network.https_enabled": ("HTTPS-Ports aktivieren (true/false)", "bool", True),
    "network.api_port_http": ("API-Port HTTP", "port", True),
    "network.api_port_https": ("API-Port HTTPS", "port", True),
    "network.web_port_http": ("Weboberfläche HTTP", "port", True),
    "network.web_port_https": ("Weboberfläche HTTPS", "port", True),
    "network.network_timeout": ("Timeout für Netzwerkdrucker in Sekunden", "int", False),
    "network.web_mode": ("Weboberfläche: on = an, status = nur Statusseite (ohne Login), off = aus/Headless (sudo linprint web on|off)",
                         "choice:on,status,off", True),
    "network.tls_autodetect": ("HTTP und HTTPS auf jedem Port automatisch erkennen (z.B. https://…:33598/)", "bool", True),
    "security.web_login": ("Login für die Weboberfläche verlangen (true/false)", "bool", False),
    "security.web_user": ("Admin-Benutzername (Passwort: linprint passwd)", "str", False),
    "security.session_hours": ("Wie lange ein Login gültig bleibt (Stunden)", "int", False),
    "security.idle_minutes": ("Abmeldung nach so vielen Minuten ohne Bedienung (0 = aus)", "int", False),
    "security.web_redirect_https": ("Weboberfläche von HTTP auf HTTPS umleiten (true/false)", "bool", False),
    "security.cors_origins": ("Erlaubte Browser-Origins für die API, kommagetrennt ('*' = alle)", "str", False),
    "security.api_key": ("Optionales API-Token (Header X-Api-Key); leer = aus", "str", False),
}


def find_root():
    env = os.environ.get("LINPRINT_ROOT")
    if env:
        return env
    here = os.path.dirname(SCRIPT_PATH)
    if os.path.exists(os.path.join(here, "linprint.ini")):
        return here
    return DEFAULT_ROOT if os.path.isdir(DEFAULT_ROOT) else here


def _int(v, d=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


class Config:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.ini_path = os.path.join(self.root, "linprint.ini")
        self.lock = threading.RLock()
        self._mtime = 0
        self.load()

    config_dir = property(lambda s: os.path.join(s.root, "config"))
    @property
    def log_dir(self):
        # SD-Karten-Schutz: Logs im Arbeitsspeicher (/run ist ein tmpfs, nach Neustart leer)
        return RAM_LOG_DIR if self.getbool("system", "sd_protect") else os.path.join(self.root, "logs")

    log_file = property(lambda s: os.path.join(s.log_dir, "linprint.log"))
    printer_conf = property(lambda s: os.path.join(s.root, "config", "printer.conf"))
    cert_file = property(lambda s: os.path.join(s.root, "config", "https", "server.crt"))
    key_file = property(lambda s: os.path.join(s.root, "config", "https", "server.key"))

    def load(self):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        cp.read_dict(DEFAULTS)
        self.migrated = []
        if os.path.exists(self.ini_path):
            cp.read(self.ini_path, encoding="utf-8")
            self._mtime = os.path.getmtime(self.ini_path)
            raw = configparser.ConfigParser(interpolation=None)
            raw.optionxform = str
            try:
                raw.read(self.ini_path, encoding="utf-8")
            except configparser.Error:
                raw = None
            if raw is not None and not raw.has_option("general", "config_version"):
                # Installation von vor 2.0.2: geänderte Standardwerte nicht stillschweigend übernehmen
                for (sec, key), val in LEGACY_DEFAULTS.items():
                    if not raw.has_option(sec, key):
                        cp.set(sec, key, val)
                        self.migrated.append(f"{sec}.{key}={val} (bisheriges Verhalten)")
                for (sec, key), (val, why) in CHANGED_ON_UPDATE.items():
                    cp.set(sec, key, val)
                    self.migrated.append(f"{sec}.{key}={val}: {why}")
                if not raw.has_option("cups", "enabled"):   # wer CUPS schon nutzt, behält es
                    use = shutil.which("lpstat") is not None
                    cp.set("cups", "enabled", "true" if use else "false")
                    if use:
                        self.migrated.append("cups.enabled=true (CUPS war schon installiert)")
                cp.set("general", "config_version", "2")
            if raw is not None and _int(raw.get("general", "config_version", fallback="0")) < 3:
                # 2.0.3: alle Überwachungs-Schalter standardmässig aus – nichts geht ohne bewusstes Einschalten nach aussen
                for k in ("ninjaone", "action1", "checkmk", "kuma"):
                    if cp.get("rmm", k, fallback="false") == "true":
                        cp.set("rmm", k, "false")
                        self.migrated.append(f"rmm.{k}=false (2.0.3: Überwachung standardmässig aus – bei Bedarf wieder einschalten)")
                cp.set("general", "config_version", "3")
        if not cp.get("general", "rootdir"):
            cp.set("general", "rootdir", self.root)
        with self.lock:
            self.cp = cp

    def reload_if_changed(self):
        try:
            m = os.path.getmtime(self.ini_path)
        except OSError:
            return
        if m == self._mtime:
            return
        old_net = dict(self.cp.items("network"))
        self.load()
        log.info("Konfiguration neu geladen")
        logging.getLogger().setLevel(getattr(logging, self.get("logging", "level", "INFO").upper(), logging.INFO))
        if dict(self.cp.items("network")) != old_net:
            log.warning("Netzwerk-/Port-Einstellungen geändert – wirksam nach: sudo systemctl restart linprint")

    def save(self):
        with self.lock:
            os.makedirs(self.root, exist_ok=True)
            tmp = self.ini_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                self.cp.write(f)
            os.chmod(tmp, 0o640)
            os.replace(tmp, self.ini_path)
            own(self.ini_path)
            self._mtime = os.path.getmtime(self.ini_path)

    def get(self, section, key, fallback=None):
        with self.lock:
            return self.cp.get(section, key, fallback=fallback)

    def getint(self, section, key):
        return int(self.get(section, key))

    def getbool(self, section, key):
        return str(self.get(section, key, "false")).strip().lower() in ("1", "true", "yes", "on", "ja")

    def set(self, section, key, value):
        with self.lock:
            if not self.cp.has_section(section):
                self.cp.add_section(section)
            self.cp.set(section, key, str(value))

    def session_secret(self):
        s = self.get("security", "session_secret", "")
        if not s:
            s = secrets.token_hex(32)
            self.set("security", "session_secret", s)
            try:
                self.save()
            except OSError:
                pass
        return s

    def manual_printers(self):
        try:
            with open(self.printer_conf, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return []
        except Exception as e:
            log.error("printer.conf konnte nicht gelesen werden: %s", e)
            return []
        out = []
        for p in data if isinstance(data, list) else []:
            if isinstance(p, dict) and p.get("name"):
                p.setdefault("conn", "usb" if p.get("device") else "network")
                p.setdefault("port", "9100")
                p.setdefault("language", "zpl")
                p.setdefault("dpi", 203)
                out.append(p)
        return out

    def save_manual_printers(self, printers):
        with self.lock:
            os.makedirs(self.config_dir, exist_ok=True)
            tmp = self.printer_conf + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(printers, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.printer_conf)
            own(self.printer_conf)


def ensure_layout(cfg):
    for d in (cfg.root, cfg.config_dir, cfg.log_dir,
              os.path.join(cfg.config_dir, "https"), os.path.join(cfg.config_dir, "i18n")):
        os.makedirs(d, exist_ok=True)
    if not os.path.exists(cfg.ini_path):
        cfg.set("general", "rootdir", cfg.root)
        cfg.save()
    if not os.path.exists(cfg.printer_conf):
        cfg.save_manual_printers([])


def setup_logging(cfg, console=False, level=None):
    level_name = (level or cfg.get("logging", "level", "INFO")).upper()
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(getattr(logging, level_name, logging.INFO))
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    try:
        os.makedirs(cfg.log_dir, exist_ok=True)
        fh = logging.handlers.TimedRotatingFileHandler(
            cfg.log_file, when="midnight",
            backupCount=max(1, cfg.getint("logging", "retention_days")), encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
        own(cfg.log_file)
    except Exception as e:
        if console or os.environ.get("INVOCATION_ID"):
            print(f"Warnung: Logdatei nicht beschreibbar ({e})", file=sys.stderr)
        console = console or bool(os.environ.get("INVOCATION_ID"))
    if console or os.environ.get("INVOCATION_ID"):
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(logging.Formatter("%(levelname)s %(message)s") if os.environ.get("INVOCATION_ID") else fmt)
        root.addHandler(sh)


# ==========================================================================
# Login / Passwörter / Sessions
# ==========================================================================

def hash_password(pw, salt=None):
    salt = salt or os.urandom(16).hex()
    return f"pbkdf2${salt}${hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 200_000).hex()}"


UI_LANGS = {"de": "Deutsch", "fr": "Français", "it": "Italiano", "en": "English"}
# I18N-BEGIN (erzeugt von tools/i18n_source.py – nicht von Hand ändern)
I18N_BUILTIN = json.loads(r"""{"en":{"Als Standard für Etiketten":"Default for labels","Als Standard für Dokumente":"Default for documents","Weitere Aktionen":"More actions","Alle aufklappen":"Expand all","Alle zuklappen":"Collapse all","Konto & Passwort":"Account & password","Menü":"Menu","Darstellung: Automatisch":"Appearance: automatic","Darstellung: Hell":"Appearance: light","Darstellung: Dunkel":"Appearance: dark","Störung":"problem","Störungen":"problems","wartend":"waiting","Praxis":"Practice","Praxis-Stammdaten":"Practice details","Stammdaten der Praxis für den IT-Support (ab 2.1 auch für Support-Tickets). Der Praxisname erscheint auch neben dem Logo und auf der Statusseite. Keine Patientendaten.":"Practice details for IT support (from 2.1 also for support tickets). The practice name also appears next to the logo and on the status page. No patient data.","Praxisname":"Practice name","Ansprechperson":"Contact person","Telefon":"Phone","E-Mail":"E-mail","Kunden-/Vertragsnummer beim IT-Support":"Customer/contract number at IT support","GLPI-Entität / Standort":"GLPI entity / location","Ärztinnen und Ärzte":"Doctors","+ Hinzufügen":"+ Add","Fachrichtung":"Specialty","ZSR-Nr.":"ZSR no.","Einsender-Nr.":"Sender no.","Noch keine Ärztinnen/Ärzte erfasst.":"No doctors entered yet.","Praxis-Stammdaten gespeichert":"Practice details saved","Dienst ohne Autostart":"Service without autostart","Bestimmte Version installieren":"Install a specific version","Zum Beispiel zuerst auf eine Zwischenversion statt direkt auf die neueste – oder zurück auf eine ältere Version.":"For example, first to an intermediate version instead of straight to the latest – or back to an older version.","Verfügbare Versionen anzeigen":"Show available versions","Diese Version installieren":"Install this version","Version":"Version","Alle Drucker bereit":"All printers ready","Drucker ist bereit":"Printer is ready","Drucker druckt nicht":"Printer is not printing","{0} von {1} Druckern druckt nicht":"{0} of {1} printers is not printing","{0} von {1} Druckern drucken nicht":"{0} of {1} printers are not printing","Noch angemeldet?":"Still there?","Aus Sicherheitsgründen werden Sie abgemeldet in":"For security reasons you will be signed out in","Angemeldet bleiben":"Stay signed in","Sie wurden nach längerer Inaktivität automatisch abgemeldet.":"You were signed out automatically after a period of inactivity.","Achtung":"Attention","Druckt nicht":"Not printing","Alles bereit":"All ready","Kein Drucker eingerichtet":"No printer set up","1 Drucker druckt nicht":"1 printer is not printing","{0} Drucker drucken nicht":"{0} printers are not printing","Drucker brauchen Aufmerksamkeit":"Printers need attention","Aufträge warten":"Jobs are waiting","Drucker bereit":"Printers ready","Wartend":"Waiting","Gesendet":"Sent","Büro (CUPS)":"Office (CUPS)","Aktualisiert {0}":"Updated {0}","LinPrint ist nicht erreichbar – Anzeige vom {0}":"LinPrint is not reachable – showing data from {0}","Vollbild":"Full screen","Statusseite":"Status page","Bitte kurz warten und erneut versuchen.":"Please wait a moment and try again.","Druckt gerade.":"Printing right now.","Die Statusseite ist ausgeschaltet.":"The status page is turned off.","Logo zu gross (max. 512 KB)":"Logo too large (max. 512 KB)","Das Logo muss ein PNG-, JPG-, WebP- oder SVG-Bild sein":"The logo must be a PNG, JPG, WebP or SVG image","Das SVG enthält Skripte – bitte als PNG speichern":"The SVG contains scripts – please save it as PNG","Übersicht":"Overview","Statusseite ↗":"Status page ↗","Letzte Drucke":"Recent prints","↻ Mein letztes Etikett nochmals drucken":"↻ Reprint my last label","Gedruckt":"Printed","Wartet":"Waiting","Wird gesendet":"Sending","Nochmals drucken":"Print again","Noch keine Druckaufträge.":"No print jobs yet.","Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte. „Nochmals drucken“ ist {0} Minuten lang möglich.":"Only time, workstation and printer – no content. “Print again” is available for {0} minutes.","Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte.":"Only time, workstation and printer – no content.","Personalisieren & Statusseite":"Personalise & status page","Name der Praxis (optional, erscheint neben dem Logo)":"Practice name (optional, shown next to the logo)","Eigenes Logo (optional: PNG, JPG, WebP oder SVG, max. 512 KB)":"Own logo (optional: PNG, JPG, WebP or SVG, max. 512 KB)","Eigenes Logo entfernen":"Remove own logo","Statusseite ohne Login einschalten":"Enable status page without login","Auf der Statusseite Testetikett und „Fortsetzen“ erlauben":"Allow test label and “Resume” on the status page","Die Statusseite zeigt nur Druckername und Zustand – keine Druckinhalte, IP-Adressen oder Einstellungen. Ideal für ein Tablet oder einen Bildschirm am Empfang.":"The status page only shows printer name and state – no print content, IP addresses or settings. Ideal for a tablet or screen at reception.","Dienst aktiv":"Service running","Testmodus":"Test mode","{0} wartend":"{0} waiting","Update {0} verfügbar":"Update {0} available","Konto":"Account","Abmelden":"Log out","◐ Auto":"◐ Auto","☀ Hell":"☀ Light","☾ Dunkel":"☾ Dark","Darstellung: automatisch / hell / dunkel":"Appearance: auto / light / dark","Sprache":"Language","z.B. {0}":"e.g. {0}","LinPrint – Druckerverwaltung":"LinPrint – Printer management","Speichern":"Save","Abbrechen":"Cancel","Schliessen":"Close","Entfernen":"Remove","Löschen":"Delete","Bearbeiten":"Edit","Hinzufügen":"Add","Prüfen":"Check","Senden":"Send","Suchen":"Search","Drucken":"Print","Vorschau":"Preview","Neu laden":"Reload","Gespeichert":"Saved","Entfernt":"Removed","ja":"yes","nein":"no","ja / ja":"yes / yes","aus":"off","aktiv":"active","immer":"always","Info":"Info","Name":"Name","Status":"Status","Zeit":"Time","Typ":"Type","Quelle":"Source","Fehler":"Error","Drucker":"Printer","Etikett":"Label","Dokument":"Document","Verbindung":"Connection","Adresse":"Address","Gerät":"Device","Port":"Port","Netzwerk":"Network","USB":"USB","Passwort":"Password","Benutzername":"Username","– keiner –":"– none –","– Standard –":"– default –","dieser PC":"this PC","vor {0}":"{0} ago","{0} s":"{0} s","{0} Min":"{0} min","seit {0}":"since {0}","Prüfe…":"Checking…","prüfe…":"checking…","Wirklich ausführen?":"Really execute?","Anmelden":"Log in","Druckerverwaltung":"Printer management","LinPrint – Anmelden":"LinPrint – Log in","{0} · Druckerverwaltung":"{0} · Printer management","Benutzername oder Passwort falsch.":"Wrong username or password.","Zu viele Fehlversuche – bitte {0} Sekunden warten.":"Too many failed attempts – please wait {0} seconds.","Es ist noch kein Admin-Konto eingerichtet.":"No admin account has been set up yet.","Auf dem Gerät ausführen:":"Run on the device:","Unverschlüsselte Verbindung – bitte HTTPS verwenden.":"Unencrypted connection – please use HTTPS.","Standarddrucker":"Default printers","Etikettendrucker (ZPL/SVG)":"Label printer (ZPL/SVG)","Dokumentdrucker (PDF)":"Document printer (PDF)","Etikettendrucker":"Label printer","Dokumentdrucker":"Document printer","Dienst":"Service","Autostart":"Autostart","nicht eingerichtet":"not set up","API-Adresse":"API address","(für das Befundportal; nimmt auch https an)":"(for the portal; also accepts https)","Heute gedruckt":"Printed today","{0} Etiketten/Seiten":"{0} labels/pages","PDF→ZPL / SVG":"PDF→ZPL / SVG","Mitschnitt":"Capture","60 Min. starten":"Start for 60 min","Stoppen":"Stop","bis {0}":"until {0}","Protokolliert alle Anfragen an die Druck-API (ohne Patientendaten)":"Logs all requests to the print API (without patient data)","Mitschnitt läuft – jetzt im Befundportal drucken, Ergebnis unten im Log":"Capture running – print from the portal now, result in the log below","Mitschnitt beendet":"Capture stopped","Speicher":"Storage","Warteschlange":"Queue","Alle jetzt senden":"Send all now","Alle löschen":"Delete all","Alle wartenden Aufträge löschen?":"Delete all waiting jobs?","Drucker nicht erreichbar – LinPrint sendet automatisch erneut. Aufträge älter als {0} Min. werden verworfen. Inhalte liegen nur im Arbeitsspeicher.":"Printer not reachable – LinPrint resends automatically. Jobs older than {0} min are discarded. Contents are kept in memory only.","Seit":"Since","Jetzt senden":"Send now","Umleiten an…":"Redirect to…","{0} Versuch(e)":"{0} attempt(s)","Wird sofort erneut gesendet":"Will be resent immediately","Auftrag gelöscht":"Job deleted","{0} Auftrag/Aufträge gelöscht":"{0} job(s) deleted","Umgeleitet an {0}":"Redirected to {0}","Zebra- und Etikettendrucker":"Zebra and label printers","Standard Etikett":"Default label","Standard Dokument":"Default document","Verwalten":"Manage","Testetikett":"Test label","Testseite":"Test page","als Etikett":"as label","als Dokument":"as document","Bereit":"Ready","✓ Bereit":"✓ Ready","Erreichbar":"Reachable","erreichbar":"reachable","Nicht erreichbar":"Not reachable","Verbunden":"Connected","Nicht verbunden":"Not connected","Papier leer":"Paper out","Druckkopf offen":"Head open","Farbband leer":"Ribbon out","Pausiert":"Paused","Puffer voll":"Buffer full","Druckkopf zu heiss":"Head too hot","Druckkopf zu kalt":"Head too cold","Druckt":"Printing","Deaktiviert":"Disabled","unverändert":"unchanged","Noch kein Drucker eingerichtet – unten „Suchen“ klicken.":"No printer set up yet – click “Search” below.","Drucker entfernen? {0}":"Remove printer? {0}","Gesendet: {0}":"Sent: {0}","In der Warteschlange: {0}":"Queued: {0}","Zebra verwalten: {0}":"Manage Zebra: {0}","Verbinde mit dem Drucker…":"Connecting to the printer…","Verbinde…":"Connecting…","Drucker nicht erreichbar: {0}":"Printer not reachable: {0}","Status nicht verfügbar":"Status not available","Modell":"Model","Firmware":"Firmware","Auflösung":"Resolution","Gerätename":"Device name","Seriennummer":"Serial number","Druckdichte (0–30)":"Darkness (0–30)","Geschwindigkeit (ips)":"Speed (ips)","Druckverfahren":"Print method","Medienerkennung":"Media sensing","Druckbreite (Punkte)":"Print width (dots)","Etikettenlänge (Punkte)":"Label length (dots)","Gedruckte Länge":"Printed length","Aktionen":"Actions","Kalibrieren":"Calibrate","Vorschub":"Feed","Konfig-Etikett":"Config label","Pause":"Pause","Fortsetzen":"Resume","Aufträge löschen":"Cancel jobs","Neustart":"Restart","Einstellungen":"Settings","Thermodirekt":"Direct thermal","Thermotransfer":"Thermal transfer","Medium":"Media","Etiketten mit Lücke":"Gap labels","Schwarze Markierung":"Black mark","Endlos":"Continuous","Im Drucker speichern":"Save in printer","ZPL-/SGD-Konsole":"ZPL/SGD console","Befehl gesendet":"Command sent","Einstellungen gespeichert":"Settings saved","(keine Antwort)":"(no answer)","Drucker suchen":"Find printers","Netzwerk(e)":"Network(s)","automatisch: {0}":"automatic: {0}","Suchen (Netzwerk + USB)":"Search (network + USB)","Einzelne IP prüfen":"Check single IP","Manuell hinzufügen…":"Add manually…","Suche läuft in {0} und an USB …":"Searching in {0} and on USB …","{0} Gerät(e) gefunden.":"{0} device(s) found.","Gefunden über":"Found via","Netzwerk-Scan":"Network scan","eingerichtet: {0}":"set up: {0}","Zebra/Etikett":"Zebra/label","Hinzufügen…":"Add…","Ergebnis für {0}:":"Result for {0}:","{0}: keine Druckerports erreichbar":"{0}: no printer ports reachable","Drucker hinzufügen":"Add printer","Drucker manuell hinzufügen":"Add printer manually","Hinzufügen: {0}":"Add: {0}","Zebra / direkt (empfohlen)":"Zebra / direct (recommended)","CUPS-Warteschlange":"CUPS queue","IP-Adresse":"IP address","Verbindung testen":"Test connection","USB-Gerät":"USB device","Druckersprache":"Printer language","ZPL (Zebra) – PDF/SVG werden umgewandelt":"ZPL (Zebra) – PDF/SVG are converted","Unverändert senden":"Send unchanged","automatisch erkennen":"detect automatically","Geräte-URI":"Device URI","Treiber":"Driver","Treiber suchen, z.B. Brother":"Search driver, e.g. Brother","Beschreibung":"Description","Standort":"Location","Als Standard verwenden":"Use as default","Driverless (IPP Everywhere / AirPrint) – empfohlen":"Driverless (IPP Everywhere / AirPrint) – recommended","Raw – Daten unverändert":"Raw – data unchanged","Für Zebra-Drucker (ZD410, ZD411, ZD421, …). Die Auflösung wird automatisch vom Drucker gelesen.":"For Zebra printers (ZD410, ZD411, ZD421, …). The resolution is read from the printer automatically.","Für Büro-/Dokumentdrucker. „Driverless“ passt für die meisten neueren Geräte.":"For office/document printers. “Driverless” suits most newer devices.","Bitte IP-Adresse eingeben":"Please enter an IP address","✓ erreichbar":"✓ reachable","Ports {0}":"Ports {0}","✗ Port {0} auf {1} nicht erreichbar":"✗ Port {0} on {1} not reachable","– IP, Kabel, Drucker eingeschaltet?":"– IP, cable, printer switched on?","kein USB-Drucker gefunden":"no USB printer found","Kein Gerät unter /dev/usb/lp*. Drucker eingeschaltet und per USB verbunden?":"No device under /dev/usb/lp*. Printer switched on and connected via USB?","unbekannt":"unknown","Wird eingerichtet…":"Setting up…","Hinzugefügt ({0} dpi)":"Added ({0} dpi)","Angelegt als {0}":"Created as {0}","{0} Treiber gefunden":"{0} driver(s) found","Etikett prüfen & drucken":"Check & print label","PDF oder SVG (z.B. eine Vorlage aus dem Befundportal) wählen: Die Vorschau zeigt genau das Bild, das nach der Umwandlung an den Zebra geht – in dessen Auflösung, ohne Papier zu verbrauchen.":"Choose a PDF or SVG (e.g. a template from the portal): the preview shows exactly the image sent to the Zebra after conversion – at its resolution, without using paper.","Datei (PDF/SVG)":"File (PDF/SVG)","Bitte eine PDF- oder SVG-Datei wählen":"Please choose a PDF or SVG file","Bitte eine Datei wählen":"Please choose a file","Seite {0}: {1} Punkte · {2} mm · {3} dpi":"Page {0}: {1} dots · {2} mm · {3} dpi","Seite {0}: {1} Punkte · {2} mm":"Page {0}: {1} dots · {2} mm","So geht es an {0} ({1} dpi). Weiss = nicht gedruckt.":"This is what goes to {0} ({1} dpi). White = not printed.","Vorschau des Auftrags":"Job preview","Büro-/Dokumentdrucker (CUPS)":"Office/document printers (CUPS)","CUPS ist nicht installiert (nur für Büro-/Dokumentdrucker nötig:":"CUPS is not installed (only needed for office/document printers:","Keine CUPS-Drucker.":"No CUPS printers.","Arbeitsplätze":"Workstations","Arbeitsplatz":"Workstation","Arbeitsplatz hinzufügen…":"Add workstation…","Arbeitsplatz hinzufügen":"Add workstation","Arbeitsplatz bearbeiten":"Edit workstation","Jeder PC druckt auf „seinen“ Drucker – erkannt an der IP-Adresse. Gilt, wenn das Befundportal keinen oder einen unbekannten Drucker schickt; mit „immer“ auch dann, wenn ein anderer Drucker angefragt wird. Dein PC:":"Each PC prints to “its” printer – recognised by its IP address. Applies when the portal sends no or an unknown printer; with “always” also when another printer is requested. Your PC:","Regel":"Rule","wenn nichts angegeben":"if none specified","Noch keine Arbeitsplätze – alle PCs drucken auf die Standarddrucker.":"No workstations yet – all PCs print to the default printers.","Zuletzt gesehene PCs":"Recently seen PCs","PC (IP)":"PC (IP)","Zuletzt":"Last seen","{0} · {1} Anfragen":"{0} · {1} requests","nicht zugeordnet":"not assigned","Zuordnen…":"Assign…","Seit dem Start hat noch kein PC gedruckt.":"No PC has printed since startup.","Unbekannter Druckername → Drucker des Arbeitsplatzes bzw. Standarddrucker verwenden (statt Fehlermeldung)":"Unknown printer name → use the workstation's printer or the default printer (instead of an error)","IP-Adresse, Netz oder Hostname":"IP address, network or hostname","immer diese Drucker verwenden (auch wenn das Befundportal einen anderen Drucker schickt)":"always use these printers (even if the portal sends another printer)","Netz-Schreibweise für mehrere PCs:":"Network notation for several PCs:",". Die genauere Angabe gewinnt (einzelne IP vor Netz).":". The more specific entry wins (single IP before network).","z.B. Empfang":"e.g. Reception","Arbeitsplatz gespeichert":"Workstation saved","Arbeitsplatz entfernen?":"Remove workstation?","Arbeitsplatz {0}":"Workstation {0}","'{0}' unbekannt → {1}":"'{0}' unknown → {1}","Statistik":"Statistics","Heute":"Today","7 Tage":"7 days","30 Tage":"30 days","Gesamt":"Total","Verlauf":"History","letzte 14 Tage":"last 14 days","Zähler (Zebra)":"Counters (Zebra)","Druckkopf:":"Print head:","seit Reinigung {0} · gesamt {1} · {2} Etiketten":"since cleaning {0} · total {1} · {2} labels","seit Reinigung {0} · gesamt {1}":"since cleaning {0} · total {1}","Reinigung erfasst":"Cleaning done","Neuer Druckkopf":"New print head","Noch keine Etiketten gedruckt.":"No labels printed yet.","Zähler zurückgesetzt":"Counter reset","Druckkopf-Zähler auf 0 setzen? (nur nach dem Einbau eines neuen Druckkopfs)":"Reset the print-head counter to 0? (only after installing a new print head)","Zähler „seit Reinigung“ auf 0 setzen?":"Reset the “since cleaning” counter to 0?","Letzte Druckaufträge":"Recent print jobs","Noch keine Aufträge.":"No jobs yet.","gedruckt":"printed","wartet":"waiting","verworfen":"discarded","gelöscht":"deleted","läuft":"running","gesendet ({0})":"sent ({0})","Erneut drucken…":"Print again…","auf {0}":"on {0}","Erneut gesendet an {0}":"Sent again to {0}","An {0} gesendet ({1} Bytes)":"Sent to {0} ({1} bytes)","An {0} gesendet ({1} Bytes) – Drucker meldet: {2}, druckt nach dem Beheben":"Sent to {0} ({1} bytes) – printer reports: {2}, prints once fixed","{0} nicht erreichbar ({1})":"{0} not reachable ({1})","{0} – wartet in der Warteschlange (max. {1} Min.)":"{0} – waiting in queue (max. {1} min)","wartet hinter älteren Aufträgen für diesen Drucker":"waiting behind older jobs for this printer","aus der Warteschlange gedruckt – {0}":"printed from queue – {0}","nachgedruckt nach {0} Fehlversuch(en) – {1}":"printed after {0} failed attempt(s) – {1}","verworfen: Drucker war {0} Min. nicht erreichbar":"discarded: printer was unreachable for {0} min","aus der Warteschlange gelöscht":"deleted from queue","Warteschlange geleert":"queue cleared","Drucker meldet: {0}":"printer reports: {0}","Drucker meldet: {0} – wartet in der Warteschlange (max. {1} Min.)":"printer reports: {0} – waiting in queue (max. {1} min)","Sicherheit & Druckverhalten":"Security & printing behaviour","Druck-API nur für diese PCs/Netze (leer = alle)":"Print API only for these PCs/networks (empty = all)","z.B. 192.168.1.0/24, empfang-pc":"e.g. 192.168.1.0/24, reception-pc","Andere Geräte erhalten „403“. Die Weboberfläche ist davon nicht betroffen.":"Other devices receive “403”. The web interface is not affected.","Derzeit darf jedes Gerät im Netz drucken.":"Currently every device on the network may print.","(API-Token aktiv)":"(API token active)","Empfohlen: Praxisnetz eintragen, z.B.":"Recommended: enter the practice network, e.g.","Nur HTTPS (HTTP-Ports schliessen)":"HTTPS only (close HTTP ports)","Zebra-Status vor jedem Druck prüfen (Papier leer, Deckel offen … im Auftrag vermerken)":"Check Zebra status before each print (record paper out, head open … in the job)","Bei Papier leer / Deckel offen Aufträge in LinPrint zurückhalten (umleitbar) statt im Drucker warten lassen":"On paper out / head open, hold jobs in LinPrint (redirectable) instead of letting them wait in the printer","„Erneut drucken“: Inhalte so lange im Arbeitsspeicher halten (Minuten, 0 = aus)":"“Print again”: keep contents in memory this long (minutes, 0 = off)","Dienst startet neu…":"Service is restarting…","HTTP-Ports wieder öffnen? Der Dienst startet kurz neu.":"Reopen HTTP ports? The service restarts briefly.","Benachrichtigungen":"Notifications","Test senden":"Send test","Meldung an den IT-Support, wenn ein Drucker länger gestört ist, Aufträge verworfen wurden oder der Pi neu gestartet hat. Ohne Patientendaten.":"Notifies IT support when a printer has a lasting fault, jobs were discarded or the Pi restarted. No patient data.","Webhook (Teams, Slack, Discord, ntfy …)":"Webhook (Teams, Slack, Discord, ntfy …)","E-Mail an":"E-mail to","Absender":"Sender","SMTP-Server":"SMTP server","SMTP-Benutzer":"SMTP user","SMTP-Passwort":"SMTP password","(gespeichert – leer lassen)":"(saved – leave empty)","Melden nach (Minuten)":"Notify after (minutes)","Meldung bei Neustart":"Notify on restart","Zuletzt gesendet":"Last sent","Testmeldung gesendet":"Test message sent","Testmeldung":"Test message","Störung: {0}":"Fault: {0}","Wieder bereit: {0}":"Ready again: {0}","Auftrag verworfen: {0}":"Job discarded: {0}","Dienst gestartet":"Service started","Sicherung":"Backup","Einstellungen, Drucker, Arbeitsplätze, Statistik und HTTPS-Zertifikat als eine Datei – für Hardwaretausch oder einen neuen Pi. Druckinhalte sind nie enthalten.":"Settings, printers, workstations, statistics and HTTPS certificate as one file – for hardware replacement or a new Pi. Print contents are never included.","Passwort (optional, verschlüsselt die Datei)":"Password (optional, encrypts the file)","Sicherung herunterladen":"Download backup","Wiederherstellen":"Restore","Sicherungsdatei":"Backup file","Bitte eine Sicherungsdatei wählen":"Please choose a backup file","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt. Fortfahren?":"All current settings, printers and workstations will be replaced by the backup. Continue?","Sicherung heruntergeladen":"Backup downloaded","Sicherung heruntergeladen (verschlüsselt)":"Backup downloaded (encrypted)","Sicherung heruntergeladen – enthält Passwort-Hash und HTTPS-Schlüssel, sicher aufbewahren":"Backup downloaded – contains password hash and HTTPS key, keep it safe","Update":"Update","Jetzt prüfen":"Check now","prüfe GitHub…":"checking GitHub…","Updates sind aus. Auf dem Gerät einmalig das GitHub-Repository eintragen:":"Updates are off. Enter the GitHub repository once on the device:","Installiert":"Installed","Neueste":"Latest","Repository":"Repository","Geprüft":"Checked","noch nie":"never","Version {0} ist verfügbar.":"Version {0} is available.","Änderungen":"Changes","Jetzt aktualisieren":"Update now","LinPrint ist aktuell.":"LinPrint is up to date.","Auf GitHub ist noch kein Release veröffentlicht – die installierte Version ist aktuell.":"No release has been published on GitHub yet – the installed version is up to date.","Wird installiert…":"Installing…","Update installieren? Der Druckdienst ist dabei einige Sekunden nicht erreichbar.":"Install update? The print service will be unavailable for a few seconds.","Ansicht: Einfach":"View: Simple","Ansicht: Erweitert":"View: Advanced","Einfache oder erweiterte Ansicht":"Simple or advanced view","Alles in Ordnung.":"Everything is fine.","Neue Etikettenrolle einlegen und die Klappe schliessen. Wartende Etiketten druckt der Drucker danach selbst.":"Insert a new label roll and close the cover. The printer then prints waiting labels by itself.","Klappe des Druckers schliessen.":"Close the printer cover.","Neues Farbband einlegen.":"Insert a new ribbon.","Der Drucker ist pausiert – „Fortsetzen“ drücken.":"The printer is paused – press “Resume”.","Drucker eingeschaltet? Netzwerk- bzw. USB-Kabel prüfen. Aufträge warten so lange in der Warteschlange.":"Is the printer switched on? Check the network or USB cable. Jobs wait in the queue meanwhile.","Der Drucker meldet eine Störung – Klappe, Etikettenrolle und Farbband prüfen.":"The printer reports a fault – check cover, label roll and ribbon.","Noch kein Drucker eingerichtet – oben auf „Ansicht“ klicken (erweiterte Ansicht) und unter „Drucker suchen“ hinzufügen.":"No printer set up yet – click “View” at the top (advanced view) and add one under “Find printers”.","Kalibrierung gestartet – der Drucker schiebt kurz Etiketten vor":"Calibration started – the printer briefly feeds labels","Fortgesetzt":"Resumed","Logs":"Logs","Systemlog":"System log","Alle":"All","Admin":"Admin","Druckaufträge und Admin-Änderungen (letzte 100) – nur Metadaten, nie Druckinhalte oder Passwörter.":"Print jobs and admin changes (last 100) – metadata only, never print contents or passwords.","Benutzer":"User","Bereich":"Area","Aktion":"Action","Details":"Details","OK":"OK","Noch keine Einträge.":"No entries yet.","Druckauftrag":"Print job","Konto geändert":"Account changed","Drucker angelegt":"Printer created","Drucker entfernt":"Printer removed","Drucker geändert":"Printer changed","Arbeitsplatz entfernt":"Workstation removed","Einstellung geändert":"Setting changed","Sicherung erstellt":"Backup created","Sicherung wiederhergestellt":"Backup restored","Update installiert":"Update installed","Diagnose":"Diagnostics","Log":"Log","Python":"Python","Konfiguration":"Configuration","Hardware":"Hardware","CPU-Temperatur":"CPU temperature","Installationsordner":"Installation folder","Zugriff Druck-API":"Print API access","nur {0}":"only {0}","mit API-Token":"with API token","Login Weboberfläche":"Web interface login","Benutzer '{0}'":"User '{0}'","Dateirechte":"File permissions","in Ordnung":"OK","USB-Zugriff (Gruppe lp)":"USB access (group lp)","Dienst-Benutzer":"Service user","HTTPS-Zertifikat":"HTTPS certificate","gültig bis {0} ({1} Tage)":"valid until {0} ({1} days)","Zertifikat-Adressen":"Certificate addresses","Zertifikate":"Certificates","nicht installiert (nur nötig für Büro-/Dokumentdrucker)":"not installed (only needed for office/document printers)","Bonjour-Suche":"Bonjour search","fehlt (Paket avahi-utils)":"missing (package avahi-utils)","Drucker {0}":"Printer {0}","nicht gesetzt":"not set","gestoppt":"stopped","fehlgeschlagen":"failed","Port {0} (API HTTP)":"Port {0} (API HTTP)","Port {0} (API HTTPS)":"Port {0} (API HTTPS)","Port {0} (Web HTTP)":"Port {0} (Web HTTP)","Port {0} (Web HTTPS)":"Port {0} (Web HTTPS)","nicht erreichbar":"not reachable","Datenträger":"Storage device","SD-Karte, Schutz aktiv":"SD card, protection active","SSD/Festplatte":"SSD/hard disk","Admin-Konto":"Admin account","Aktuelles Passwort":"Current password","Neues Passwort":"New password","Wiederholen":"Repeat","Passwort anzeigen":"Show password","Mindestens 8 Zeichen. Nach dem Ändern werden alle anderen Anmeldungen beendet.":"At least 8 characters. After changing, all other sessions are ended.","Passwort vergessen? Auf dem Gerät:":"Forgot your password? On the device:","Konto gespeichert":"Account saved","Stärke: {0}":"Strength: {0}","zu kurz":"too short","schwach":"weak","mittel":"medium","gut":"good","stark":"strong","sehr stark":"very strong","Wiederholung stimmt nicht überein":"repetition does not match","Aktuelles Passwort ist falsch":"Current password is wrong","Die neuen Passwörter stimmen nicht überein":"The new passwords do not match","Es läuft bereits eine Suche":"A search is already running","Mindestens einen Drucker wählen":"Choose at least one printer","Name des Arbeitsplatzes fehlt oder ist zu lang":"Workstation name missing or too long","IP-Adresse, Netz oder Hostname fehlt":"IP address, network or hostname missing","Auftrag nicht mehr verfügbar (Inhalte werden nur kurz im Arbeitsspeicher gehalten)":"Job no longer available (contents are kept in memory only briefly)","Vorschau gibt es für PDF und SVG (ZPL wird unverändert gesendet)":"Preview is available for PDF and SVG (ZPL is sent unchanged)","Auftrag nicht (mehr) in der Warteschlange":"Job no longer in the queue","Warteschlange ist voll":"Queue is full","HTTPS ist ausgeschaltet – zuerst HTTPS aktivieren":"HTTPS is off – enable HTTPS first","Falsches Passwort oder beschädigte Datei":"Wrong password or damaged file","Leeres Dokument":"Empty document","Unbekanntes Format – erlaubt sind pdf, svg, zpl, raw":"Unknown format – allowed are pdf, svg, zpl, raw","Keine gültige LinPrint-Sicherung":"Not a valid LinPrint backup","Vereinfacht":"Simplified","Erweitert":"Advanced","Navigation":"Navigation","Konto, Sprache, Darstellung":"Account, language, appearance","Darstellung: grau / dunkel / hell / automatisch":"Appearance: grey / dark / light / automatic","Auf-/zuklappen":"Expand/collapse","Meldungen":"Notifications","Meldungen gesamt":"notifications in total","Problem":"problem","Probleme":"problems","Keine Meldungen – alles in Ordnung.":"No notifications – everything is fine.","Gelöschte Probleme erscheinen wieder, wenn sie erneut auftreten.":"Deleted problems reappear if they occur again.","Öffnen":"Open","Infos":"Info","Ein":"On","Aus":"Off","An":"On","automatisch":"automatic","– automatisch –":"– automatic –","fest":"static","frei":"free","von":"of","vorher":"previously","geändert":"changed","ignoriert":"ignored","aktuell":"up to date","verfügbar":"available","Tage":"days","Std.":"h","Kopieren":"Copy","Kopiert":"Copied","Feld leeren":"Clear field","Aktualisieren":"Refresh","Exportieren":"Export","Ändern":"Change","Anleitung":"Instructions","Einrichten…":"Set up…","Einschalten…":"Turn on…","Ausschalten":"Turn off","Speichern …":"Save …","Übernehmen …":"Apply …","Verwerfen":"Discard","Bestätigen":"Confirm","Übernommen":"Applied","ausstehend":"pending","Keine Änderung":"No change","Änderung bestätigen":"Confirm change","Änderungen bestätigen":"Confirm changes","1 Änderung":"1 change","{0} Änderungen":"{0} changes","{0} Änderung(en) übernommen":"{0} change(s) applied","Zum Bestätigen „{0}“ eintippen":"Type “{0}” to confirm","Kein Treffer.":"No match.","Seite öffnen":"Open page","Seite neu laden":"Reload page","LinPrint wurde aktualisiert":"LinPrint has been updated","Das ist neu":"What’s new","Grösse":"Size","Programm":"Program","Diese Seite zeigt noch die alte Version. Bitte neu laden.":"This page still shows the old version. Please reload.","Navigation links: ein Klick zeigt genau diese Seite · Glocke mit allen Meldungen · Statusseite als Startseite":"Navigation on the left: one click shows exactly that page · bell with all notifications · status page as start page","Neue Seite „Funktionen“: alle Schalter an einem Ort – jede Änderung mit Bestätigungsfenster":"New “Features” page: all switches in one place – every change with a confirmation window","Sicherer: Sicherung und Selbsttest bei jedem Update, automatisches Zurückrollen, gehärteter Modus, Sicherheitscheck":"Safer: backup and self-test on every update, automatic rollback, hardened mode, security check","Eigene Zertifizierungsstelle (gilt nur für dieses Gerät) – Zertifikat einmal verteilen, Erneuerung automatisch":"Own certificate authority (valid only for this device) – distribute the certificate once, renewal is automatic","Büro-/Dokumentdrucker (HP, Brother) per Schalter, CUPS aus dem Browser installierbar":"Office/document printers (HP, Brother) via switch, CUPS installable from the browser","PCs werden an MAC/Rechnername erkannt – Arbeitsplatz folgt dem PC auch bei neuer IP":"PCs are recognised by MAC/computer name – the workstation follows the PC even with a new IP","Überwachung: NinjaOne, Action1, Checkmk, Uptime Kuma · Support-Ticket per E-Mail":"Monitoring: NinjaOne, Action1, Checkmk, Uptime Kuma · support ticket by e-mail","IP-Adresse im Browser oder per Datei auf der SD-Karte ändern – mit automatischer Rückkehr":"Change the IP address in the browser or via a file on the SD card – with automatic fallback","Grau-Modus, „Vereinfacht | Erweitert“, Info-Seite, Web-Konsole „>_“, Neustart-Funktion":"Grey mode, “Simplified | Advanced”, info page, web console “>_”, restart function","Nachdrucken bei Druckerausfall ist jetzt standardmässig aus":"Reprinting after a printer outage is now off by default","Funktionen":"Features","Was auf diesem Gerät aktiv ist. Änderungen werden gesammelt und gemeinsam bestätigt.":"What is active on this device. Changes are collected and confirmed together.","Oberfläche":"Interface","Daten & Updates":"Data & updates","Überwachung":"Monitoring","Weboberfläche":"Web interface","Aus = nur noch per Shell bedienbar (Headless)":"Off = operable via shell only (headless)","Statusseite ohne Login":"Status page without login","Startseite mit Ampel und Support-Kontakt":"Start page with traffic light and support contact","Aktionen auf der Statusseite":"Actions on the status page","Testetikett und „Fortsetzen“ ohne Anmeldung":"Test label and “Resume” without login","Web-Konsole":"Web console","„>_“ oben rechts – nur LinPrint-Befehle, Passwort beim Öffnen":"“>_” top right – LinPrint commands only, password when opening","„Nochmals drucken“":"“Print again”","Letzte Aufträge 10 Min. im Arbeitsspeicher":"Recent jobs kept in memory for 10 min","Nachdrucken, wenn der Drucker wieder erreichbar ist":"Reprint when the printer is reachable again","Aus = Auftrag schlägt sofort fehl (empfohlen). Ein = wartet höchstens 5 Min.":"Off = job fails immediately (recommended). On = waits up to 5 min.","HP, Brother und andere A4-Drucker. Aus = schlanker, nur Etikettendrucker":"HP, Brother and other A4 printers. Off = leaner, label printers only","Druckersuche im Hintergrund":"Background printer search","Nur eigenes Netz, schonend, pausiert beim Drucken":"Own network only, gentle, pauses while printing","PC-Erfassung":"PC capture","MAC und Rechnername für PC-Liste und Statistik":"MAC and computer name for PC list and statistics","Automatisch nach Updates suchen":"Check for updates automatically","Einzige Verbindung zu GitHub":"Only connection to GitHub","Status als benutzerdefiniertes Feld (linprintStatus)":"Status as custom field (linprintStatus)","Statusdatei für Action1-Skripte (rmm/status.json)":"Status file for Action1 scripts (rmm/status.json)","Local Check „LinPrint“ mit Messwerten":"Local check “LinPrint” with metrics","/health von aussen erreichbar, optional Push-URL":"/health reachable from outside, optional push URL","Nachdrucken: Aufträge warten höchstens 5 Minuten, ältere werden verworfen.":"Reprint: jobs wait at most 5 minutes, older ones are discarded.","Testetikett und „Fortsetzen“ sind dann ohne Anmeldung möglich.":"Test label and “Resume” are then possible without login.","Die Weboberfläche wird eingeschaltet, der Dienst startet kurz neu.":"The web interface is turned on, the service restarts briefly.","Weboberfläche ausschalten (Headless)":"Turn off web interface (headless)","Danach ist LinPrint nur noch über die Shell bedienbar (SSH oder RMM).":"LinPrint can then only be operated via the shell (SSH or RMM).","Auch ausschalten (strikt headless) – empfohlen":"Turn off as well (strictly headless) – recommended","Weiter anzeigen (nur Status)":"Keep showing (status only)","Ports {0} geschlossen · offen bleibt nur die Druck-API {1}":"Ports {0} closed · only the print API {1} stays open","{0} bleibt offen, aber nur für /status · Login und Verwaltung sind weg":"{0} stays open, but only for /status · login and management are gone","Einstellungen, Drucker und Daten bleiben erhalten.":"Settings, printers and data are kept.","LinPrint druckt weiter. Wieder einschalten per SSH oder RMM:":"LinPrint keeps printing. Turn on again via SSH or RMM:","So schalten Sie sie wieder ein":"How to turn it on again","Weboberfläche ist aus":"Web interface is off","Zum Bestätigen headless eintippen:":"Type headless to confirm:","Läuft weiter":"Keeps running","Notausgang ohne Shell: leere Datei linprint-web-an auf die Boot-Partition legen (SD-Karte oder SSD; am Windows-PC als Laufwerk „bootfs“ sichtbar) und neu starten. Die Datei wird danach automatisch gelöscht.":"Emergency exit without shell: put an empty file linprint-web-an on the boot partition (SD card or SSD; visible as drive “bootfs” on a Windows PC) and restart. The file is then deleted automatically.","Anzeige":"Display","Logo & Name":"Logo & name","Support & Hinweis":"Support & notice","Startseite für Tablet oder Bildschirm am Empfang – zeigt nur Druckername und Zustand.":"Start page for a tablet or screen at reception – shows only printer name and state.","Testetikett und „Fortsetzen“ erlauben":"Allow test label and “Resume”","Diese zwei Knöpfe funktionieren dann auf der Statusseite ohne Anmeldung.":"These two buttons then work on the status page without login.","Erscheint auf der Statusseite (ohne Login) und unter dem Login. Für alle Pis gleich: per RMM mit":"Appears on the status page (without login) and below the login. Same for all Pis: via RMM with","verteilen.":"distribute.","Name des Supports":"Support name","Erreichbarkeit":"Availability","Mo–Fr 8–17 Uhr":"Mon–Fri 8am–5pm","Text Fernwartungs-Knopf":"Remote support button text","Fernwartungs-Link (https://)":"Remote support link (https://)","Fernwartung starten":"Start remote support","Hinweis auf der Statusseite anzeigen":"Show notice on the status page","Ein = der Hinweis erscheint oben auf der Statusseite (bis zum Enddatum). Ändern nur mit Admin-Anmeldung.":"On = the notice appears at the top of the status page (until the end date). Changes only with admin login.","Mustertext":"Sample text","– Mustertext einfügen –":"– Insert sample text –","Mustertext einfügen":"Insert sample text","Der bisherige Hinweistext wird ersetzt.":"The current notice text will be replaced.","Hinweistext":"Notice text","Hinweis anzeigen bis (leer = ohne Ende)":"Show notice until (empty = no end)","Bitte zuerst einen Hinweistext eingeben":"Please enter a notice text first","Entwickler unten auf der Statusseite anzeigen":"Show developer at the bottom of the status page","Name der Praxis":"Practice name","Support-Angaben bearbeiten":"Edit support details","Infos kopieren":"Copy info","Über":"About","Entwickelt von":"Developed by","Zertifikat gültig bis":"Certificate valid until","Sicherheit":"Security","LinPrint ist ein Open-Source-Projekt von Adrian Meier und wurde entwickelt für Arztpraxen: Etiketten und Dokumente aus Praxissoftware, Labor und Befundportal kommen zuverlässig auf Zebra- und Bürodruckern an – schlank auf einem Raspberry Pi, ohne Windows-Druckserver.":"LinPrint is an open-source project by Adrian Meier, developed for medical practices: labels and documents from practice software, lab and results portal reliably reach Zebra and office printers – lean on a Raspberry Pi, without a Windows print server.","© 2026 Adrian Meier · Alle Rechte vorbehalten":"© 2026 Adrian Meier · All rights reserved","Update-Kanal":"Update channel","Stabil":"Stable","Update-Verlauf":"Update history","Sicherungen vor Updates":"Backups before updates","Zurückspielen in der Shell:":"Restore in the shell:","Vorher wird automatisch gesichert (Einstellungen + Programm, die letzten 3 bleiben).":"A backup is made automatically first (settings + program, the last 3 are kept).","Der Druckdienst ist einige Sekunden nicht erreichbar.":"The print service is unavailable for a few seconds.","Läuft die neue Version nicht, geht LinPrint automatisch auf {0} zurück.":"If the new version does not run, LinPrint automatically returns to {0}.","{0} wartende Aufträge gehen beim Neustart verloren.":"{0} waiting jobs will be lost on restart.","„Nochmals drucken“ ist nach dem Neustart leer ({0} Aufträge).":"“Print again” is empty after the restart ({0} jobs).","„Nochmals drucken“ ist danach leer":"“Print again” is empty afterwards","LinPrint neu starten…":"Restart LinPrint…","Gerät neu starten…":"Restart device…","Das Gerät ist etwa 1 Minute nicht erreichbar – Drucken geht in dieser Zeit nicht.":"The device is unavailable for about 1 minute – printing is not possible during this time.","Gerät startet neu – Seite lädt automatisch neu":"Device is restarting – the page reloads automatically","Der Dienst startet kurz neu.":"The service restarts briefly.","Drucker entfernen":"Remove printer","Ist der Standard-Etikettendrucker – Aufträge ohne Druckerangabe schlagen danach fehl, bis ein neuer Standard gewählt ist.":"Is the default label printer – jobs without a printer will fail until a new default is chosen.","Ist der Standard-Dokumentdrucker.":"Is the default document printer.","Wird von Arbeitsplätzen genutzt: {0} – diese drucken danach auf den Standarddrucker.":"Used by workstations: {0} – they will then print to the default printer.","{0} wartende Aufträge gehen verloren.":"{0} waiting jobs will be lost.","Die CUPS-Warteschlange wird gelöscht.":"The CUPS queue will be deleted.","Der Drucker selbst wird nicht verändert – er kann jederzeit wieder hinzugefügt werden.":"The printer itself is not changed – it can be added again at any time.","Etiketten":"Labels","Seiten":"Pages","Büro":"Office","Büro-/Dokumentdrucker":"Office/document printers","Büro-/Dokumentdrucker hinzufügen…":"Add office/document printer…","Im Netz suchen":"Search network","Noch kein Büro-/Dokumentdrucker. HP und Brother werden bei der Suche als Vorschlag angezeigt.":"No office/document printer yet. HP and Brother are suggested in the search.","Büro-/Dokumentdrucker sind ausgeschaltet – LinPrint druckt nur auf Etikettendrucker. CUPS ist installiert.":"Office/document printers are turned off – LinPrint prints to label printers only. CUPS is installed.","Für HP-, Brother- und andere A4-Drucker braucht LinPrint CUPS. Ohne CUPS bleibt LinPrint schlanker – für reine Etikettendrucker ist es nicht nötig.":"For HP, Brother and other A4 printers LinPrint needs CUPS. Without CUPS LinPrint stays leaner – it is not needed for label printers only.","CUPS installieren…":"Install CUPS…","CUPS installieren":"Install CUPS","Folgende Pakete werden aus den offiziellen Paketquellen installiert:":"The following packages are installed from the official repositories:","Etwa 100–200 MB, je nach Internet 3–15 Minuten. Die Installation läuft im Hintergrund weiter – auch wenn Sie diese Seite schliessen. Drucken auf Etikettendrucker geht währenddessen weiter. Am Ende startet LinPrint kurz neu.":"About 100–200 MB, 3–15 minutes depending on the internet. The installation keeps running in the background – even if you close this page. Printing to label printers continues meanwhile. At the end LinPrint restarts briefly.","Wird vorbereitet":"Preparing","Paketlisten werden geladen":"Loading package lists","Pakete werden heruntergeladen":"Downloading packages","Pakete werden entpackt":"Unpacking packages","Pakete werden eingerichtet":"Setting up packages","Fertig – CUPS ist installiert":"Done – CUPS is installed","Läuft im Hintergrund weiter – Sie können diese Seite schliessen.":"Keeps running in the background – you can close this page.","Installation fehlgeschlagen":"Installation failed","Auf dem Gerät erneut versuchen:":"Try again on the device:","Fertig – LinPrint startet kurz neu":"Done – LinPrint restarts briefly","CUPS ist bereits installiert":"CUPS is already installed","{0} ist ein Büro-/Dokumentdrucker. Dafür braucht LinPrint CUPS – unter Drucker → Büro-/Dokumentdrucker einschalten bzw. installieren.":"{0} is an office/document printer. LinPrint needs CUPS for it – turn on or install it under Printers → Office/document printers.","Büro-/Dokumentdrucker sind ausgeschaltet":"Office/document printers are turned off","Büro-Drucker (CUPS) meldet einen Fehler":"Office printer (CUPS) reports an error","Papier/Etiketten leer":"Paper/labels empty","Klappe offen":"Cover open","Drucker pausiert":"Printer paused","Drucker nicht erreichbar – eingeschaltet? Kabel?":"Printer not reachable – switched on? Cable?","Drucker ist nicht eingerichtet":"Printer is not set up","Datei konnte nicht gelesen werden":"File could not be read","wartet, bis der Drucker wieder erreichbar ist":"waiting until the printer is reachable again","Eingeschaltet? Kabel prüfen.":"Switched on? Check the cable.","Neue Rolle einlegen, Klappe schliessen.":"Insert a new roll, close the cover.","Klappe schliessen.":"Close the cover.","„Fortsetzen“ drücken.":"Press “Resume”.","Klappe, Rolle und Farbband prüfen.":"Check cover, roll and ribbon.","Danach den Auftrag im Befundportal nochmals drucken.":"Then print the job again from the results portal.","Befehl an den Drucker":"Command to the printer","Druckereinstellungen speichern":"Save printer settings","Die Einstellungen werden an {0} gesendet und im Drucker dauerhaft gespeichert.":"The settings are sent to {0} and stored permanently in the printer.","Zähler zurücksetzen":"Reset counter","Warteschlange leeren":"Clear queue","Alle wartenden Aufträge werden gelöscht und nicht gedruckt.":"All waiting jobs are deleted and not printed.","Sicherung wiederherstellen":"Restore backup","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt.":"All current settings, printers and workstations will be replaced by the backup.","Arbeitsplatz entfernen":"Remove workstation","Zebra-Status vor jedem Druck prüfen":"Check Zebra status before each print","Papier leer, Deckel offen … im Auftrag vermerken":"Note paper out, cover open … in the job","Aufträge bei Papier leer / Deckel offen zurückhalten":"Hold jobs on paper out / cover open","in LinPrint (umleitbar) statt im Drucker warten lassen":"in LinPrint (redirectable) instead of waiting in the printer","Aufträge zurückhalten":"Hold jobs","Unbekannter Druckername → Arbeitsplatz-/Standarddrucker":"Unknown printer name → workstation/default printer","Unbekannter Druckername → Standarddrucker":"Unknown printer name → default printer","Statt einer Fehlermeldung wird auf den Drucker des Arbeitsplatzes bzw. den Standarddrucker gedruckt.":"Instead of an error message, the job is printed on the workstation’s or the default printer.","Nur HTTPS":"HTTPS only","HTTP-Ports schliessen – Portale müssen https:// verwenden":"Close HTTP ports – portals must use https://","Druck-API":"Print API","Druck-API nur für":"Print API only for","Minuten im Arbeitsspeicher":"Minutes in memory","„Erneut drucken“":"“Print again”","Benachrichtigungen speichern":"Save notifications","Praxis-Stammdaten speichern":"Save practice details","Strasse Nr., PLZ Ort":"Street no., postcode town","Entität":"Entity","PCs":"PCs","Suchen: Name, IP, MAC":"Search: name, IP, MAC","Jeder PC, der druckt, erscheint hier – erkannt an MAC-Adresse, Rechnername oder URL-ID, auch wenn sich die IP ändert. Ein zugeordneter Arbeitsplatz folgt dem PC. Nur Metadaten, keine Inhalte.":"Every PC that prints appears here – recognised by MAC address, computer name or URL ID, even if the IP changes. An assigned workstation follows the PC. Metadata only, no content.","PC-Erfassung ist ausgeschaltet – neue PCs erscheinen nicht. Einschalten unter Einstellungen → Funktionen.":"PC capture is off – new PCs do not appear. Turn it on under Settings → Features.","Noch keine PCs – sie erscheinen nach dem ersten Druck.":"No PCs yet – they appear after the first print.","Klicken zum Umbenennen":"Click to rename","Name vergeben":"Assign name","Ignorieren":"Ignore","Wieder erfassen":"Capture again","Arbeitsplatz zuordnen":"Assign workstation","Der PC druckt dann auf die Drucker dieses Arbeitsplatzes – auch wenn sich seine IP ändert.":"The PC then prints to this workstation’s printers – even if its IP changes.","per IP:":"by IP:","Zertifikat verteilen…":"Distribute certificate…","Arbeitsplätze / PCs":"Workstations / PCs","IP, Name, Browser, Benutzer":"IP, name, browser, user","Zeitraum":"Period","1 Jahr":"1 year","Support-Ticket":"Support ticket","Für den IT-Support: Ticket per E-Mail an":"For IT support: ticket by e-mail to",". Praxis-Stammdaten und Gerät werden automatisch ergänzt.":". Practice details and device are added automatically.","Keine Patientendaten eintragen.":"Do not enter patient data.","Betreff":"Subject","Dringlichkeit":"Urgency","Normal":"Normal","Hoch – stört den Praxisbetrieb":"High – disrupts practice operations","Dringend – Drucken geht nicht":"Urgent – printing does not work","Was ist passiert?":"What happened?","Seit wann, welcher Drucker/PC, was wurde schon versucht?":"Since when, which printer/PC, what has already been tried?","Rückruf an":"Call back","Erfasst von":"Recorded by","Name des Supporters":"Supporter’s name","Geräte-Infos anhängen (Version, Netzwerk, Zertifikat)":"Attach device info (version, network, certificate)","Diagnose anhängen":"Attach diagnostics","Letzte Druckfehler anhängen (nur Zeit, Drucker, Fehler)":"Attach recent print errors (time, printer, error only)","Vorschau & senden …":"Preview & send …","Im E-Mail-Programm öffnen":"Open in e-mail program","Ticket senden":"Send ticket","Ticket gesendet":"Ticket sent","Kein E-Mail-Server":"No e-mail server","Für das direkte Senden fehlt der SMTP-Server (Einstellungen → Benachrichtigungen). Ticket stattdessen im E-Mail-Programm öffnen?":"The SMTP server for sending directly is missing (Settings → Notifications). Open the ticket in the e-mail program instead?","– keine Adresse (Statusseite → E-Mail des Supports) –":"– no address (status page → support e-mail) –","Sicherheitscheck":"Security check","Gehärteter Modus":"Hardened mode","Nur HTTPS, Web-Konsole aus, keine Aktionen ohne Login, Druck-API nur aus dem Praxisnetz.":"HTTPS only, web console off, no actions without login, print API only from the practice network.","{0} von {1} Punkten sicher eingestellt":"{0} of {1} points set securely","Admin-Konto mit Passwort":"Admin account with password","Druck-API nur für das Praxisnetz":"Print API only for the practice network","Aktionen auf der Statusseite ohne Login":"Actions on the status page without login","Eigene Zertifizierungsstelle":"Own certificate authority","Automatische Update-Prüfung":"Automatic update check","IP-Adresse kommt per DHCP":"IP address comes via DHCP","Ist reserviert – nicht mehr anzeigen":"Is reserved – do not show again","DHCP-Hinweis":"DHCP notice","Die IP-Adresse dieses Geräts ist im Router fest reserviert. Hinweis nicht mehr anzeigen?":"This device’s IP address is reserved in the router. Stop showing the notice?","Alles ist schon sicher eingestellt.":"Everything is already set securely.","Die einzelnen Einstellungen bleiben, wie sie sind – nur die Web-Konsole ist wieder möglich.":"The individual settings stay as they are – only the web console becomes possible again.","Web-Konsole ist ausgeschaltet":"Web console is turned off","Überwachung (RMM)":"Monitoring (RMM)","Ein/aus unter":"On/off under","(Standard aus). Es werden nur Zähler und Zustände gemeldet – nie Druckinhalte.":"(off by default). Only counters and states are reported – never print contents.","Aktueller Status":"Current status","Agent gefunden":"Agent found","Skript:":"Script:","einmalig:":"once:","Warnung":"Warning","Kritisch":"Critical","Uptime Kuma: Push-URL (optional)":"Uptime Kuma: push URL (optional)","NinjaOne: benutzerdefiniertes Feld":"NinjaOne: custom field","Zertifikat verteilen":"Distribute certificate","Zertifikat herunterladen":"Download certificate","HTTPS-Zertifikat & Browser":"HTTPS certificate & browser","Seite für die PCs":"Page for the PCs","Datei":"File","Fingerabdruck":"Fingerprint","Ohne Admin (PowerShell)":"Without admin (PowerShell)","Alle Benutzer (Admin)":"All users (admin)","Per RMM (PowerShell)":"Via RMM (PowerShell)","Eigene Zertifizierungsstelle aktiv – das Stammzertifikat gilt nur für dieses Gerät. Erneuerungen laufen automatisch, die PCs müssen nichts mehr tun.":"Own certificate authority active – the root certificate is valid only for this device. Renewals are automatic, the PCs need to do nothing more.","Zurzeit selbst signiertes Zertifikat: nach jeder Erneuerung müssen alle PCs neu importieren. Mit der eigenen Zertifizierungsstelle nur noch einmal.":"Currently a self-signed certificate: after every renewal all PCs must import again. With the own certificate authority only once.","Auf eigene Zertifizierungsstelle umstellen…":"Switch to own certificate authority…","Zurück auf bisheriges Zertifikat…":"Back to previous certificate…","Ein Stammzertifikat wird erstellt, das nur für dieses Gerät gilt (Name Constraints) – es kann keine anderen Webseiten beglaubigen.":"A root certificate is created that is valid only for this device (name constraints) – it cannot vouch for any other websites.","Die PCs tragen das Stammzertifikat EINMAL ein (Seite /zertifikat, RMM oder GPO). Danach erneuert LinPrint selbst.":"The PCs install the root certificate ONCE (page /zertifikat, RMM or GPO). After that LinPrint renews by itself.","Bis dahin zeigen die Browser eine Zertifikatswarnung – am besten zuerst per RMM/GPO verteilen.":"Until then browsers show a certificate warning – best distribute via RMM/GPO first.","Das bisherige selbst signierte Zertifikat wird wieder verwendet. Der Dienst startet kurz neu.":"The previous self-signed certificate is used again. The service restarts briefly.","Browser: Zugriff aufs lokale Netzwerk":"Browser: local network access","Ab Chrome/Edge {0} fragt der Browser beim ersten Druck aus einem Portal im Internet: „Geräte in Ihrem lokalen Netzwerk suchen und eine Verbindung herstellen“. Einmal „Zulassen“ – oder für alle PCs per Richtlinie {1}.":"From Chrome/Edge {0} the browser asks on the first print from an internet portal to “look for and connect to devices on your local network”. Click “Allow” once – or for all PCs via the policy {1}.","Portale":"Portals","noch keines erkannt":"none detected yet","Betroffene PCs":"Affected PCs","Richtlinie als .reg kopieren":"Copy policy as .reg","Welche PCs/Browser dem LinPrint-Zertifikat vertrauen (seit Dienststart). „Warnung weggeklickt“ oder „abgelehnt“: Zertifikat auf dem PC importieren – Anleitung in der Konsole:":"Which PCs/browsers trust the LinPrint certificate (since service start). “Warning dismissed” or “rejected”: import the certificate on the PC – instructions in the console:","Schnittstelle":"Interface","Gateway":"Gateway","IP-Adresse ändern":"Change IP address","Nach dem Übernehmen ist LinPrint unter der neuen Adresse erreichbar. Dort innerhalb von 2 Minuten „Bestätigen“ klicken – sonst kehrt der Pi automatisch zur alten Einstellung zurück. Am besten die IP zusätzlich im Router reservieren.":"After applying, LinPrint is reachable at the new address. Click “Confirm” there within 2 minutes – otherwise the Pi automatically returns to the old setting. Ideally also reserve the IP in the router.","Feste IP":"Static IP","Automatisch (DHCP)":"Automatic (DHCP)","IP-Adresse / Präfix":"IP address / prefix","DNS (durch Komma getrennt)":"DNS (comma-separated)","Hostname (optional)":"Host name (optional)","Ohne Bildschirm: Datei":"Without a screen: put the file","auf die Boot-Partition legen (Vorlage:":"on the boot partition (template:","). Shell:":"). Shell:","Bitte IP-Adresse und Gateway eintragen":"Please enter IP address and gateway","Die Verbindung zu dieser Seite bricht ab.":"The connection to this page will drop.","Neu öffnen:":"Open again:","Die neue Adresse vergibt der Router – im Router nachsehen.":"The router assigns the new address – check in the router.","Dort innerhalb von 2 Minuten „Bestätigen“ klicken":"Click “Confirm” there within 2 minutes"," – sonst kehrt der Pi zur alten Einstellung zurück.":" – otherwise the Pi returns to the old setting.","Befundportale und PCs, die LinPrint per IP ansprechen, müssen angepasst werden. Das Zertifikat wird beim Bestätigen neu geladen.":"Results portals and PCs that address LinPrint by IP must be adjusted. The certificate is reloaded on confirmation.","Wird übernommen – bitte die neue Adresse öffnen":"Applying – please open the new address","Neue Netzwerkeinstellung":"New network setting","Rückkehr zur alten Einstellung in {0} s":"Returning to the old setting in {0} s","Bestätigt – die neue Einstellung bleibt":"Confirmed – the new setting stays","Die letzte IP-Änderung wurde nicht bestätigt und automatisch zurückgesetzt.":"The last IP change was not confirmed and was reverted automatically.","IP-Änderung aus dem Browser geht nur mit NetworkManager (Raspberry Pi OS Bookworm). Bitte in der Shell ändern.":"Changing the IP from the browser requires NetworkManager (Raspberry Pi OS Bookworm). Please change it in the shell.","Druckaufträge und Admin-Änderungen – nur Metadaten, nie Druckinhalte oder Passwörter. Zeile anklicken für alle Details.":"Print jobs and admin changes – metadata only, never print contents or passwords. Click a row for all details.","Als CSV-Datei exportieren (Excel)":"Export as CSV file (Excel)","Ganzes Systemlog als Datei herunterladen":"Download the whole system log as a file","Weitere 25 anzeigen":"Show 25 more","Alle anzeigen":"Show all","Nur die letzten 25":"Only the last 25","Mehr anzeigen":"Show more","{0} von {1} Einträgen":"{0} of {1} entries","Letzte {0} von {1} Zeilen":"Last {0} of {1} lines","LinPrint-Konsole":"LinPrint console","Passwort zum Öffnen der Konsole:":"Password to open the console:","schliesst nach 10 Min. ohne Eingabe":"closes after 10 min without input","● verbunden":"● connected","Minimieren":"Minimise","Maximieren":"Maximise","Ausblenden (mit exit beenden)":"Hide (end with exit)","„help“ zeigt alle Befehle · „exit“ beendet die Konsole":"“help” shows all commands · “exit” ends the console","↑/↓ Verlauf · Tab ergänzt · clear leert · help zeigt alle Befehle · exit beendet":"↑/↓ history · Tab completes · clear empties · help shows all commands · exit ends","Befehl":"Command","Einrichtung":"Setup","Das Wichtigste für eine Praxis mit einem Etikettendrucker. Alles Weitere unter „Erweitert“ (oben rechts).":"The essentials for a practice with one label printer. Everything else under “Advanced” (top right).","Erneut prüfen":"Check again","IT-Support Muster AG":"IT Support Example Ltd","z.B. Etikettendrucker Empfang druckt nicht":"e.g. Reception label printer does not print","z.B. Frau Muster (MPA)":"e.g. Ms Example (MPA)","z.B. Praxis Dr. Muster":"e.g. Dr Example’s Practice","z.B. Praxis am See":"e.g. Lakeside Practice","z.B. Wartung am 20.12. von 12–13 Uhr":"e.g. Maintenance on 20 Dec from 12–1 pm","Wartungsarbeiten am TT.MM. von 12:00 bis 13:00 Uhr – Drucken ist in dieser Zeit nicht möglich.":"Maintenance on DD.MM. from 12:00 to 13:00 – printing is not possible during this time.","Heute ab 18:00 Uhr wird LinPrint aktualisiert. Der Druckdienst ist dabei etwa 1 Minute nicht erreichbar.":"LinPrint will be updated today from 18:00. The print service will be unavailable for about 1 minute.","Der Etikettendrucker am Empfang ist gestört. Bitte vorübergehend den Drucker im Labor verwenden.":"The label printer at reception is faulty. Please use the printer in the lab for now.","Störung im Praxisnetz – der IT-Support ist informiert. Aufträge bitte später nochmals drucken.":"Problem in the practice network – IT support has been informed. Please print jobs again later.","Neuer Etikettendrucker im Labor in Betrieb. Bei Problemen bitte den IT-Support anrufen.":"New label printer in operation in the lab. If there are problems, please call IT support.","Der IT-Support ist vom TT.MM. bis TT.MM. abwesend. In dringenden Fällen: Telefon 0XX XXX XX XX.":"IT support is absent from DD.MM. to DD.MM. In urgent cases: phone 0XX XXX XX XX.","Etikettenrollen gehen zur Neige – bitte rechtzeitig nachbestellen (Lager: Schrank Labor).":"Label rolls are running low – please reorder in time (stock: lab cupboard).","Wartung":"Maintenance","Druckerstörung":"Printer fault","Netzwerkstörung":"Network fault","Neuer Drucker":"New printer","Support abwesend":"Support absent","Etiketten nachbestellen":"Reorder labels","Hinweis ist ausgeschaltet – einschalten":"Notice is off – turn on","Zertifikat & Browser":"Certificate & browser","Standarddrucker & Dienst":"Default printers & service","Etikett prüfen":"Check label","Anleitung (PDF)":"Instructions (PDF)"},"fr":{"Als Standard für Etiketten":"Par défaut pour les étiquettes","Als Standard für Dokumente":"Par défaut pour les documents","Weitere Aktionen":"Autres actions","Alle aufklappen":"Tout déplier","Alle zuklappen":"Tout replier","Konto & Passwort":"Compte et mot de passe","Menü":"Menu","Darstellung: Automatisch":"Apparence : automatique","Darstellung: Hell":"Apparence : clair","Darstellung: Dunkel":"Apparence : sombre","Störung":"incident","Störungen":"incidents","wartend":"en attente","Praxis":"Cabinet","Praxis-Stammdaten":"Données du cabinet","Stammdaten der Praxis für den IT-Support (ab 2.1 auch für Support-Tickets). Der Praxisname erscheint auch neben dem Logo und auf der Statusseite. Keine Patientendaten.":"Données du cabinet pour le support informatique (dès la 2.1 aussi pour les tickets). Le nom du cabinet apparaît aussi à côté du logo et sur la page d’état. Aucune donnée de patient.","Praxisname":"Nom du cabinet","Ansprechperson":"Personne de contact","Telefon":"Téléphone","E-Mail":"E-mail","Kunden-/Vertragsnummer beim IT-Support":"N° de client/contrat auprès du support informatique","GLPI-Entität / Standort":"Entité / lieu GLPI","Ärztinnen und Ärzte":"Médecins","+ Hinzufügen":"+ Ajouter","Fachrichtung":"Spécialité","ZSR-Nr.":"N° RCC","Einsender-Nr.":"N° d’expéditeur","Noch keine Ärztinnen/Ärzte erfasst.":"Aucun médecin saisi.","Praxis-Stammdaten gespeichert":"Données du cabinet enregistrées","Dienst ohne Autostart":"Service sans démarrage automatique","Bestimmte Version installieren":"Installer une version précise","Zum Beispiel zuerst auf eine Zwischenversion statt direkt auf die neueste – oder zurück auf eine ältere Version.":"Par exemple d’abord vers une version intermédiaire plutôt que directement vers la plus récente – ou revenir à une version plus ancienne.","Verfügbare Versionen anzeigen":"Afficher les versions disponibles","Diese Version installieren":"Installer cette version","Version":"Version","Alle Drucker bereit":"Toutes les imprimantes sont prêtes","Drucker ist bereit":"L’imprimante est prête","Drucker druckt nicht":"L’imprimante n’imprime pas","{0} von {1} Druckern druckt nicht":"{0} imprimante sur {1} n’imprime pas","{0} von {1} Druckern drucken nicht":"{0} imprimantes sur {1} n’impriment pas","Noch angemeldet?":"Toujours là ?","Aus Sicherheitsgründen werden Sie abgemeldet in":"Pour des raisons de sécurité, vous serez déconnecté dans","Angemeldet bleiben":"Rester connecté","Sie wurden nach längerer Inaktivität automatisch abgemeldet.":"Vous avez été déconnecté automatiquement après une période d’inactivité.","Achtung":"Attention","Druckt nicht":"N’imprime pas","Alles bereit":"Tout est prêt","Kein Drucker eingerichtet":"Aucune imprimante configurée","1 Drucker druckt nicht":"1 imprimante n’imprime pas","{0} Drucker drucken nicht":"{0} imprimantes n’impriment pas","Drucker brauchen Aufmerksamkeit":"Les imprimantes demandent votre attention","Aufträge warten":"Des travaux sont en attente","Drucker bereit":"Imprimantes prêtes","Wartend":"En attente","Gesendet":"Envoyé","Büro (CUPS)":"Bureau (CUPS)","Aktualisiert {0}":"Mis à jour {0}","LinPrint ist nicht erreichbar – Anzeige vom {0}":"LinPrint n’est pas joignable – affichage de {0}","Vollbild":"Plein écran","Statusseite":"Page d’état","Bitte kurz warten und erneut versuchen.":"Veuillez patienter un instant et réessayer.","Druckt gerade.":"Impression en cours.","Die Statusseite ist ausgeschaltet.":"La page d’état est désactivée.","Logo zu gross (max. 512 KB)":"Logo trop volumineux (max. 512 Ko)","Das Logo muss ein PNG-, JPG-, WebP- oder SVG-Bild sein":"Le logo doit être une image PNG, JPG, WebP ou SVG","Das SVG enthält Skripte – bitte als PNG speichern":"Le SVG contient des scripts – veuillez l’enregistrer en PNG","Übersicht":"Vue d’ensemble","Statusseite ↗":"Page d’état ↗","Letzte Drucke":"Dernières impressions","↻ Mein letztes Etikett nochmals drucken":"↻ Réimprimer ma dernière étiquette","Gedruckt":"Imprimé","Wartet":"En attente","Wird gesendet":"Envoi en cours","Nochmals drucken":"Réimprimer","Noch keine Druckaufträge.":"Aucun travail d’impression pour l’instant.","Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte. „Nochmals drucken“ ist {0} Minuten lang möglich.":"Uniquement l’heure, le poste et l’imprimante – aucun contenu. « Réimprimer » est possible pendant {0} minutes.","Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte.":"Uniquement l’heure, le poste et l’imprimante – aucun contenu.","Personalisieren & Statusseite":"Personnaliser & page d’état","Name der Praxis (optional, erscheint neben dem Logo)":"Nom du cabinet (facultatif, affiché à côté du logo)","Eigenes Logo (optional: PNG, JPG, WebP oder SVG, max. 512 KB)":"Logo personnalisé (facoltatif : PNG, JPG, WebP ou SVG, max. 512 Ko)","Eigenes Logo entfernen":"Supprimer le logo personnalisé","Statusseite ohne Login einschalten":"Activer la page d’état sans connexion","Auf der Statusseite Testetikett und „Fortsetzen“ erlauben":"Autoriser l’étiquette de test et « Reprendre » sur la page d’état","Die Statusseite zeigt nur Druckername und Zustand – keine Druckinhalte, IP-Adressen oder Einstellungen. Ideal für ein Tablet oder einen Bildschirm am Empfang.":"La page d’état n’affiche que le nom et l’état des imprimantes – aucun contenu, adresse IP ou réglage. Idéal pour une tablette ou un écran à l’accueil.","Dienst aktiv":"Service actif","Testmodus":"Mode test","{0} wartend":"{0} en attente","Update {0} verfügbar":"Mise à jour {0} disponible","Konto":"Compte","Abmelden":"Se déconnecter","◐ Auto":"◐ Auto","☀ Hell":"☀ Clair","☾ Dunkel":"☾ Sombre","Darstellung: automatisch / hell / dunkel":"Affichage : auto / clair / sombre","Sprache":"Langue","z.B. {0}":"p. ex. {0}","LinPrint – Druckerverwaltung":"LinPrint – Gestion des imprimantes","Speichern":"Enregistrer","Abbrechen":"Annuler","Schliessen":"Fermer","Entfernen":"Supprimer","Löschen":"Supprimer","Bearbeiten":"Modifier","Hinzufügen":"Ajouter","Prüfen":"Vérifier","Senden":"Envoyer","Suchen":"Rechercher","Drucken":"Imprimer","Vorschau":"Aperçu","Neu laden":"Recharger","Gespeichert":"Enregistré","Entfernt":"Supprimé","ja":"oui","nein":"non","ja / ja":"oui / oui","aus":"désactivé","aktiv":"actif","immer":"toujours","Info":"Info","Name":"Nom","Status":"État","Zeit":"Heure","Typ":"Type","Quelle":"Source","Fehler":"Erreur","Drucker":"Imprimante","Etikett":"Étiquette","Dokument":"Document","Verbindung":"Connexion","Adresse":"Adresse","Gerät":"Appareil","Port":"Port","Netzwerk":"Réseau","USB":"USB","Passwort":"Mot de passe","Benutzername":"Nom d'utilisateur","– keiner –":"– aucune –","– Standard –":"– par défaut –","dieser PC":"ce PC","vor {0}":"il y a {0}","{0} s":"{0} s","{0} Min":"{0} min","seit {0}":"depuis le {0}","Prüfe…":"Vérification…","prüfe…":"vérification…","Wirklich ausführen?":"Vraiment exécuter ?","Anmelden":"Se connecter","Druckerverwaltung":"Gestion des imprimantes","LinPrint – Anmelden":"LinPrint – Connexion","{0} · Druckerverwaltung":"{0} · Gestion des imprimantes","Benutzername oder Passwort falsch.":"Nom d'utilisateur ou mot de passe incorrect.","Zu viele Fehlversuche – bitte {0} Sekunden warten.":"Trop de tentatives – veuillez patienter {0} secondes.","Es ist noch kein Admin-Konto eingerichtet.":"Aucun compte administrateur n'est encore configuré.","Auf dem Gerät ausführen:":"Exécuter sur l'appareil :","Unverschlüsselte Verbindung – bitte HTTPS verwenden.":"Connexion non chiffrée – veuillez utiliser HTTPS.","Standarddrucker":"Imprimantes par défaut","Etikettendrucker (ZPL/SVG)":"Imprimante d'étiquettes (ZPL/SVG)","Dokumentdrucker (PDF)":"Imprimante de documents (PDF)","Etikettendrucker":"Imprimante d'étiquettes","Dokumentdrucker":"Imprimante de documents","Dienst":"Service","Autostart":"Démarrage automatique","nicht eingerichtet":"non configuré","API-Adresse":"Adresse de l'API","(für das Befundportal; nimmt auch https an)":"(pour le portail ; accepte aussi https)","Heute gedruckt":"Imprimé aujourd'hui","{0} Etiketten/Seiten":"{0} étiquettes/pages","PDF→ZPL / SVG":"PDF→ZPL / SVG","Mitschnitt":"Enregistrement","60 Min. starten":"Démarrer 60 min","Stoppen":"Arrêter","bis {0}":"jusqu'à {0}","Protokolliert alle Anfragen an die Druck-API (ohne Patientendaten)":"Journalise toutes les requêtes à l'API d'impression (sans données patients)","Mitschnitt läuft – jetzt im Befundportal drucken, Ergebnis unten im Log":"Enregistrement en cours – imprimez maintenant depuis le portail, résultat dans le journal ci-dessous","Mitschnitt beendet":"Enregistrement terminé","Speicher":"Stockage","Warteschlange":"File d'attente","Alle jetzt senden":"Tout envoyer maintenant","Alle löschen":"Tout supprimer","Alle wartenden Aufträge löschen?":"Supprimer tous les travaux en attente ?","Drucker nicht erreichbar – LinPrint sendet automatisch erneut. Aufträge älter als {0} Min. werden verworfen. Inhalte liegen nur im Arbeitsspeicher.":"Imprimante injoignable – LinPrint renvoie automatiquement. Les travaux de plus de {0} min sont abandonnés. Le contenu reste uniquement en mémoire vive.","Seit":"Depuis","Jetzt senden":"Envoyer maintenant","Umleiten an…":"Rediriger vers…","{0} Versuch(e)":"{0} tentative(s)","Wird sofort erneut gesendet":"Sera renvoyé immédiatement","Auftrag gelöscht":"Travail supprimé","{0} Auftrag/Aufträge gelöscht":"{0} travail/travaux supprimé(s)","Umgeleitet an {0}":"Redirigé vers {0}","Zebra- und Etikettendrucker":"Imprimantes Zebra et d'étiquettes","Standard Etikett":"Étiquette par défaut","Standard Dokument":"Document par défaut","Verwalten":"Gérer","Testetikett":"Étiquette de test","Testseite":"Page de test","als Etikett":"pour étiquettes","als Dokument":"pour documents","Bereit":"Prête","✓ Bereit":"✓ Prête","Erreichbar":"Joignable","erreichbar":"joignable","Nicht erreichbar":"Injoignable","Verbunden":"Connectée","Nicht verbunden":"Non connectée","Papier leer":"Plus de papier","Druckkopf offen":"Tête ouverte","Farbband leer":"Ruban vide","Pausiert":"En pause","Puffer voll":"Mémoire tampon pleine","Druckkopf zu heiss":"Tête trop chaude","Druckkopf zu kalt":"Tête trop froide","Druckt":"Impression","Deaktiviert":"Désactivée","unverändert":"inchangé","Noch kein Drucker eingerichtet – unten „Suchen“ klicken.":"Aucune imprimante configurée – cliquez sur « Rechercher » ci-dessous.","Drucker entfernen? {0}":"Supprimer l'imprimante ? {0}","Gesendet: {0}":"Envoyé : {0}","In der Warteschlange: {0}":"En file d'attente : {0}","Zebra verwalten: {0}":"Gérer la Zebra : {0}","Verbinde mit dem Drucker…":"Connexion à l'imprimante…","Verbinde…":"Connexion…","Drucker nicht erreichbar: {0}":"Imprimante injoignable : {0}","Status nicht verfügbar":"État non disponible","Modell":"Modèle","Firmware":"Firmware","Auflösung":"Résolution","Gerätename":"Nom de l'appareil","Seriennummer":"Numéro de série","Druckdichte (0–30)":"Densité d'impression (0–30)","Geschwindigkeit (ips)":"Vitesse (ips)","Druckverfahren":"Méthode d'impression","Medienerkennung":"Détection du support","Druckbreite (Punkte)":"Largeur d'impression (points)","Etikettenlänge (Punkte)":"Longueur d'étiquette (points)","Gedruckte Länge":"Longueur imprimée","Aktionen":"Actions","Kalibrieren":"Calibrer","Vorschub":"Avance","Konfig-Etikett":"Étiquette de config.","Pause":"Pause","Fortsetzen":"Reprendre","Aufträge löschen":"Annuler les travaux","Neustart":"Redémarrer","Einstellungen":"Paramètres","Thermodirekt":"Thermique directe","Thermotransfer":"Transfert thermique","Medium":"Support","Etiketten mit Lücke":"Étiquettes avec espace","Schwarze Markierung":"Marque noire","Endlos":"Continu","Im Drucker speichern":"Enregistrer dans l'imprimante","ZPL-/SGD-Konsole":"Console ZPL/SGD","Befehl gesendet":"Commande envoyée","Einstellungen gespeichert":"Paramètres enregistrés","(keine Antwort)":"(pas de réponse)","Drucker suchen":"Rechercher des imprimantes","Netzwerk(e)":"Réseau(x)","automatisch: {0}":"automatique : {0}","Suchen (Netzwerk + USB)":"Rechercher (réseau + USB)","Einzelne IP prüfen":"Vérifier une IP","Manuell hinzufügen…":"Ajouter manuellement…","Suche läuft in {0} und an USB …":"Recherche dans {0} et sur USB …","{0} Gerät(e) gefunden.":"{0} appareil(s) trouvé(s).","Gefunden über":"Trouvé via","Netzwerk-Scan":"Scan réseau","eingerichtet: {0}":"configurée : {0}","Zebra/Etikett":"Zebra/étiquette","Hinzufügen…":"Ajouter…","Ergebnis für {0}:":"Résultat pour {0} :","{0}: keine Druckerports erreichbar":"{0} : aucun port d'imprimante joignable","Drucker hinzufügen":"Ajouter une imprimante","Drucker manuell hinzufügen":"Ajouter une imprimante manuellement","Hinzufügen: {0}":"Ajouter : {0}","Zebra / direkt (empfohlen)":"Zebra / directe (recommandé)","CUPS-Warteschlange":"File CUPS","IP-Adresse":"Adresse IP","Verbindung testen":"Tester la connexion","USB-Gerät":"Appareil USB","Druckersprache":"Langage de l'imprimante","ZPL (Zebra) – PDF/SVG werden umgewandelt":"ZPL (Zebra) – PDF/SVG sont convertis","Unverändert senden":"Envoyer tel quel","automatisch erkennen":"détecter automatiquement","Geräte-URI":"URI de l'appareil","Treiber":"Pilote","Treiber suchen, z.B. Brother":"Rechercher un pilote, p. ex. Brother","Beschreibung":"Description","Standort":"Emplacement","Als Standard verwenden":"Utiliser par défaut","Driverless (IPP Everywhere / AirPrint) – empfohlen":"Sans pilote (IPP Everywhere / AirPrint) – recommandé","Raw – Daten unverändert":"Raw – données inchangées","Für Zebra-Drucker (ZD410, ZD411, ZD421, …). Die Auflösung wird automatisch vom Drucker gelesen.":"Pour les imprimantes Zebra (ZD410, ZD411, ZD421, …). La résolution est lue automatiquement dans l'imprimante.","Für Büro-/Dokumentdrucker. „Driverless“ passt für die meisten neueren Geräte.":"Pour les imprimantes de bureau/documents. « Sans pilote » convient à la plupart des appareils récents.","Bitte IP-Adresse eingeben":"Veuillez saisir une adresse IP","✓ erreichbar":"✓ joignable","Ports {0}":"Ports {0}","✗ Port {0} auf {1} nicht erreichbar":"✗ Port {0} sur {1} injoignable","– IP, Kabel, Drucker eingeschaltet?":"– IP, câble, imprimante allumée ?","kein USB-Drucker gefunden":"aucune imprimante USB trouvée","Kein Gerät unter /dev/usb/lp*. Drucker eingeschaltet und per USB verbunden?":"Aucun appareil sous /dev/usb/lp*. Imprimante allumée et connectée en USB ?","unbekannt":"inconnu","Wird eingerichtet…":"Configuration…","Hinzugefügt ({0} dpi)":"Ajoutée ({0} dpi)","Angelegt als {0}":"Créée sous {0}","{0} Treiber gefunden":"{0} pilote(s) trouvé(s)","Etikett prüfen & drucken":"Vérifier et imprimer une étiquette","PDF oder SVG (z.B. eine Vorlage aus dem Befundportal) wählen: Die Vorschau zeigt genau das Bild, das nach der Umwandlung an den Zebra geht – in dessen Auflösung, ohne Papier zu verbrauchen.":"Choisissez un PDF ou SVG (p. ex. un modèle du portail) : l'aperçu montre exactement l'image envoyée à la Zebra après conversion – dans sa résolution, sans consommer de papier.","Datei (PDF/SVG)":"Fichier (PDF/SVG)","Bitte eine PDF- oder SVG-Datei wählen":"Veuillez choisir un fichier PDF ou SVG","Bitte eine Datei wählen":"Veuillez choisir un fichier","Seite {0}: {1} Punkte · {2} mm · {3} dpi":"Page {0} : {1} points · {2} mm · {3} dpi","Seite {0}: {1} Punkte · {2} mm":"Page {0} : {1} points · {2} mm","So geht es an {0} ({1} dpi). Weiss = nicht gedruckt.":"Voici ce qui est envoyé à {0} ({1} dpi). Blanc = non imprimé.","Vorschau des Auftrags":"Aperçu du travail","Büro-/Dokumentdrucker (CUPS)":"Imprimantes de bureau/documents (CUPS)","CUPS ist nicht installiert (nur für Büro-/Dokumentdrucker nötig:":"CUPS n'est pas installé (nécessaire uniquement pour les imprimantes de bureau/documents :","Keine CUPS-Drucker.":"Aucune imprimante CUPS.","Arbeitsplätze":"Postes de travail","Arbeitsplatz":"Poste de travail","Arbeitsplatz hinzufügen…":"Ajouter un poste…","Arbeitsplatz hinzufügen":"Ajouter un poste","Arbeitsplatz bearbeiten":"Modifier le poste","Jeder PC druckt auf „seinen“ Drucker – erkannt an der IP-Adresse. Gilt, wenn das Befundportal keinen oder einen unbekannten Drucker schickt; mit „immer“ auch dann, wenn ein anderer Drucker angefragt wird. Dein PC:":"Chaque PC imprime sur « son » imprimante – reconnu par son adresse IP. S'applique lorsque le portail n'indique aucune imprimante ou une imprimante inconnue ; avec « toujours », aussi lorsqu'une autre imprimante est demandée. Votre PC :","Regel":"Règle","wenn nichts angegeben":"si rien n'est indiqué","Noch keine Arbeitsplätze – alle PCs drucken auf die Standarddrucker.":"Aucun poste pour l'instant – tous les PC impriment sur les imprimantes par défaut.","Zuletzt gesehene PCs":"PC vus récemment","PC (IP)":"PC (IP)","Zuletzt":"Dernière fois","{0} · {1} Anfragen":"{0} · {1} requêtes","nicht zugeordnet":"non attribué","Zuordnen…":"Attribuer…","Seit dem Start hat noch kein PC gedruckt.":"Aucun PC n'a imprimé depuis le démarrage.","Unbekannter Druckername → Drucker des Arbeitsplatzes bzw. Standarddrucker verwenden (statt Fehlermeldung)":"Nom d'imprimante inconnu → utiliser l'imprimante du poste ou l'imprimante par défaut (au lieu d'une erreur)","IP-Adresse, Netz oder Hostname":"Adresse IP, réseau ou nom d'hôte","immer diese Drucker verwenden (auch wenn das Befundportal einen anderen Drucker schickt)":"toujours utiliser ces imprimantes (même si le portail en indique une autre)","Netz-Schreibweise für mehrere PCs:":"Notation réseau pour plusieurs PC :",". Die genauere Angabe gewinnt (einzelne IP vor Netz).":". L'indication la plus précise l'emporte (IP unique avant réseau).","z.B. Empfang":"p. ex. Réception","Arbeitsplatz gespeichert":"Poste enregistré","Arbeitsplatz entfernen?":"Supprimer le poste ?","Arbeitsplatz {0}":"Poste {0}","'{0}' unbekannt → {1}":"« {0} » inconnue → {1}","Statistik":"Statistiques","Heute":"Aujourd'hui","7 Tage":"7 jours","30 Tage":"30 jours","Gesamt":"Total","Verlauf":"Historique","letzte 14 Tage":"14 derniers jours","Zähler (Zebra)":"Compteurs (Zebra)","Druckkopf:":"Tête d'impression :","seit Reinigung {0} · gesamt {1} · {2} Etiketten":"depuis nettoyage {0} · total {1} · {2} étiquettes","seit Reinigung {0} · gesamt {1}":"depuis nettoyage {0} · total {1}","Reinigung erfasst":"Nettoyage effectué","Neuer Druckkopf":"Nouvelle tête","Noch keine Etiketten gedruckt.":"Aucune étiquette imprimée pour l'instant.","Zähler zurückgesetzt":"Compteur remis à zéro","Druckkopf-Zähler auf 0 setzen? (nur nach dem Einbau eines neuen Druckkopfs)":"Remettre le compteur de tête à 0 ? (uniquement après montage d'une nouvelle tête)","Zähler „seit Reinigung“ auf 0 setzen?":"Remettre le compteur « depuis nettoyage » à 0 ?","Letzte Druckaufträge":"Derniers travaux d'impression","Noch keine Aufträge.":"Aucun travail pour l'instant.","gedruckt":"imprimé","wartet":"en attente","verworfen":"abandonné","gelöscht":"supprimé","läuft":"en cours","gesendet ({0})":"envoyé ({0})","Erneut drucken…":"Réimprimer…","auf {0}":"sur {0}","Erneut gesendet an {0}":"Renvoyé à {0}","An {0} gesendet ({1} Bytes)":"Envoyé à {0} ({1} octets)","An {0} gesendet ({1} Bytes) – Drucker meldet: {2}, druckt nach dem Beheben":"Envoyé à {0} ({1} octets) – l'imprimante signale : {2}, imprime après correction","{0} nicht erreichbar ({1})":"{0} injoignable ({1})","{0} – wartet in der Warteschlange (max. {1} Min.)":"{0} – en file d'attente (max. {1} min)","wartet hinter älteren Aufträgen für diesen Drucker":"en attente derrière des travaux plus anciens pour cette imprimante","aus der Warteschlange gedruckt – {0}":"imprimé depuis la file – {0}","nachgedruckt nach {0} Fehlversuch(en) – {1}":"imprimé après {0} échec(s) – {1}","verworfen: Drucker war {0} Min. nicht erreichbar":"abandonné : imprimante injoignable pendant {0} min","aus der Warteschlange gelöscht":"supprimé de la file","Warteschlange geleert":"file vidée","Drucker meldet: {0}":"l'imprimante signale : {0}","Drucker meldet: {0} – wartet in der Warteschlange (max. {1} Min.)":"l'imprimante signale : {0} – en file d'attente (max. {1} min)","Sicherheit & Druckverhalten":"Sécurité et comportement d'impression","Druck-API nur für diese PCs/Netze (leer = alle)":"API d'impression uniquement pour ces PC/réseaux (vide = tous)","z.B. 192.168.1.0/24, empfang-pc":"p. ex. 192.168.1.0/24, pc-reception","Andere Geräte erhalten „403“. Die Weboberfläche ist davon nicht betroffen.":"Les autres appareils reçoivent « 403 ». L'interface web n'est pas concernée.","Derzeit darf jedes Gerät im Netz drucken.":"Actuellement, tout appareil du réseau peut imprimer.","(API-Token aktiv)":"(jeton API actif)","Empfohlen: Praxisnetz eintragen, z.B.":"Recommandé : indiquer le réseau du cabinet, p. ex.","Nur HTTPS (HTTP-Ports schliessen)":"HTTPS uniquement (fermer les ports HTTP)","Zebra-Status vor jedem Druck prüfen (Papier leer, Deckel offen … im Auftrag vermerken)":"Vérifier l'état de la Zebra avant chaque impression (noter plus de papier, tête ouverte … dans le travail)","Bei Papier leer / Deckel offen Aufträge in LinPrint zurückhalten (umleitbar) statt im Drucker warten lassen":"En cas de papier vide / tête ouverte, retenir les travaux dans LinPrint (redirigeables) au lieu de les laisser attendre dans l'imprimante","„Erneut drucken“: Inhalte so lange im Arbeitsspeicher halten (Minuten, 0 = aus)":"« Réimprimer » : conserver le contenu en mémoire vive pendant (minutes, 0 = désactivé)","Dienst startet neu…":"Le service redémarre…","HTTP-Ports wieder öffnen? Der Dienst startet kurz neu.":"Rouvrir les ports HTTP ? Le service redémarre brièvement.","Benachrichtigungen":"Notifications","Test senden":"Envoyer un test","Meldung an den IT-Support, wenn ein Drucker länger gestört ist, Aufträge verworfen wurden oder der Pi neu gestartet hat. Ohne Patientendaten.":"Avertit le support informatique lorsqu'une imprimante est en panne durablement, que des travaux ont été abandonnés ou que le Pi a redémarré. Sans données patients.","Webhook (Teams, Slack, Discord, ntfy …)":"Webhook (Teams, Slack, Discord, ntfy …)","E-Mail an":"E-mail à","Absender":"Expéditeur","SMTP-Server":"Serveur SMTP","SMTP-Benutzer":"Utilisateur SMTP","SMTP-Passwort":"Mot de passe SMTP","(gespeichert – leer lassen)":"(enregistré – laisser vide)","Melden nach (Minuten)":"Signaler après (minutes)","Meldung bei Neustart":"Avertir au redémarrage","Zuletzt gesendet":"Derniers envois","Testmeldung gesendet":"Message de test envoyé","Testmeldung":"Message de test","Störung: {0}":"Panne : {0}","Wieder bereit: {0}":"De nouveau prête : {0}","Auftrag verworfen: {0}":"Travail abandonné : {0}","Dienst gestartet":"Service démarré","Sicherung":"Sauvegarde","Einstellungen, Drucker, Arbeitsplätze, Statistik und HTTPS-Zertifikat als eine Datei – für Hardwaretausch oder einen neuen Pi. Druckinhalte sind nie enthalten.":"Paramètres, imprimantes, postes, statistiques et certificat HTTPS dans un seul fichier – pour un remplacement de matériel ou un nouveau Pi. Le contenu des impressions n'est jamais inclus.","Passwort (optional, verschlüsselt die Datei)":"Mot de passe (facultatif, chiffre le fichier)","Sicherung herunterladen":"Télécharger la sauvegarde","Wiederherstellen":"Restaurer","Sicherungsdatei":"Fichier de sauvegarde","Bitte eine Sicherungsdatei wählen":"Veuillez choisir un fichier de sauvegarde","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt. Fortfahren?":"Tous les paramètres, imprimantes et postes actuels seront remplacés par la sauvegarde. Continuer ?","Sicherung heruntergeladen":"Sauvegarde téléchargée","Sicherung heruntergeladen (verschlüsselt)":"Sauvegarde téléchargée (chiffrée)","Sicherung heruntergeladen – enthält Passwort-Hash und HTTPS-Schlüssel, sicher aufbewahren":"Sauvegarde téléchargée – contient le hachage du mot de passe et la clé HTTPS, à conserver en lieu sûr","Update":"Mise à jour","Jetzt prüfen":"Vérifier maintenant","prüfe GitHub…":"vérification de GitHub…","Updates sind aus. Auf dem Gerät einmalig das GitHub-Repository eintragen:":"Les mises à jour sont désactivées. Indiquer une fois le dépôt GitHub sur l'appareil :","Installiert":"Installée","Neueste":"Dernière","Repository":"Dépôt","Geprüft":"Vérifié","noch nie":"jamais","Version {0} ist verfügbar.":"La version {0} est disponible.","Änderungen":"Modifications","Jetzt aktualisieren":"Mettre à jour maintenant","LinPrint ist aktuell.":"LinPrint est à jour.","Auf GitHub ist noch kein Release veröffentlicht – die installierte Version ist aktuell.":"Aucune version n’a encore été publiée sur GitHub – la version installée est à jour.","Wird installiert…":"Installation…","Update installieren? Der Druckdienst ist dabei einige Sekunden nicht erreichbar.":"Installer la mise à jour ? Le service d'impression sera indisponible quelques secondes.","Ansicht: Einfach":"Vue : simple","Ansicht: Erweitert":"Vue : avancée","Einfache oder erweiterte Ansicht":"Vue simple ou avancée","Alles in Ordnung.":"Tout est en ordre.","Neue Etikettenrolle einlegen und die Klappe schliessen. Wartende Etiketten druckt der Drucker danach selbst.":"Insérez un nouveau rouleau d'étiquettes et fermez le capot. L'imprimante imprime ensuite elle-même les étiquettes en attente.","Klappe des Druckers schliessen.":"Fermez le capot de l'imprimante.","Neues Farbband einlegen.":"Insérez un nouveau ruban.","Der Drucker ist pausiert – „Fortsetzen“ drücken.":"L'imprimante est en pause – appuyez sur « Reprendre ».","Drucker eingeschaltet? Netzwerk- bzw. USB-Kabel prüfen. Aufträge warten so lange in der Warteschlange.":"L'imprimante est-elle allumée ? Vérifiez le câble réseau ou USB. Les travaux attendent entre-temps dans la file.","Der Drucker meldet eine Störung – Klappe, Etikettenrolle und Farbband prüfen.":"L'imprimante signale une panne – vérifiez le capot, le rouleau d'étiquettes et le ruban.","Noch kein Drucker eingerichtet – oben auf „Ansicht“ klicken (erweiterte Ansicht) und unter „Drucker suchen“ hinzufügen.":"Aucune imprimante configurée – cliquez sur « Vue » en haut (vue avancée) et ajoutez-en une sous « Rechercher des imprimantes ».","Kalibrierung gestartet – der Drucker schiebt kurz Etiketten vor":"Calibrage démarré – l'imprimante fait brièvement avancer des étiquettes","Fortgesetzt":"Repris","Logs":"Journaux","Systemlog":"Journal système","Alle":"Tous","Admin":"Admin","Druckaufträge und Admin-Änderungen (letzte 100) – nur Metadaten, nie Druckinhalte oder Passwörter.":"Travaux d'impression et modifications admin (100 derniers) – métadonnées uniquement, jamais de contenu ni de mots de passe.","Benutzer":"Utilisateur","Bereich":"Domaine","Aktion":"Action","Details":"Détails","OK":"OK","Noch keine Einträge.":"Aucune entrée pour l'instant.","Druckauftrag":"Travail d'impression","Konto geändert":"Compte modifié","Drucker angelegt":"Imprimante créée","Drucker entfernt":"Imprimante supprimée","Drucker geändert":"Imprimante modifiée","Arbeitsplatz entfernt":"Poste supprimé","Einstellung geändert":"Paramètre modifié","Sicherung erstellt":"Sauvegarde créée","Sicherung wiederhergestellt":"Sauvegarde restaurée","Update installiert":"Mise à jour installée","Diagnose":"Diagnostic","Log":"Journal","Python":"Python","Konfiguration":"Configuration","Hardware":"Matériel","CPU-Temperatur":"Température CPU","Installationsordner":"Dossier d'installation","Zugriff Druck-API":"Accès à l'API d'impression","nur {0}":"uniquement {0}","mit API-Token":"avec jeton API","Login Weboberfläche":"Connexion interface web","Benutzer '{0}'":"Utilisateur « {0} »","Dateirechte":"Droits des fichiers","in Ordnung":"en ordre","USB-Zugriff (Gruppe lp)":"Accès USB (groupe lp)","Dienst-Benutzer":"Utilisateur du service","HTTPS-Zertifikat":"Certificat HTTPS","gültig bis {0} ({1} Tage)":"valable jusqu'au {0} ({1} jours)","Zertifikat-Adressen":"Adresses du certificat","Zertifikate":"Certificats","nicht installiert (nur nötig für Büro-/Dokumentdrucker)":"non installé (nécessaire uniquement pour les imprimantes de bureau/documents)","Bonjour-Suche":"Recherche Bonjour","fehlt (Paket avahi-utils)":"manquant (paquet avahi-utils)","Drucker {0}":"Imprimante {0}","nicht gesetzt":"non défini","gestoppt":"arrêté","fehlgeschlagen":"en échec","Port {0} (API HTTP)":"Port {0} (API HTTP)","Port {0} (API HTTPS)":"Port {0} (API HTTPS)","Port {0} (Web HTTP)":"Port {0} (Web HTTP)","Port {0} (Web HTTPS)":"Port {0} (Web HTTPS)","nicht erreichbar":"injoignable","Datenträger":"Support de stockage","SD-Karte, Schutz aktiv":"Carte SD, protection active","SSD/Festplatte":"SSD/disque dur","Admin-Konto":"Compte administrateur","Aktuelles Passwort":"Mot de passe actuel","Neues Passwort":"Nouveau mot de passe","Wiederholen":"Répéter","Passwort anzeigen":"Afficher le mot de passe","Mindestens 8 Zeichen. Nach dem Ändern werden alle anderen Anmeldungen beendet.":"Au moins 8 caractères. Après la modification, toutes les autres sessions sont fermées.","Passwort vergessen? Auf dem Gerät:":"Mot de passe oublié ? Sur l'appareil :","Konto gespeichert":"Compte enregistré","Stärke: {0}":"Robustesse : {0}","zu kurz":"trop court","schwach":"faible","mittel":"moyen","gut":"bon","stark":"fort","sehr stark":"très fort","Wiederholung stimmt nicht überein":"la répétition ne correspond pas","Aktuelles Passwort ist falsch":"Le mot de passe actuel est incorrect","Die neuen Passwörter stimmen nicht überein":"Les nouveaux mots de passe ne correspondent pas","Es läuft bereits eine Suche":"Une recherche est déjà en cours","Mindestens einen Drucker wählen":"Choisir au moins une imprimante","Name des Arbeitsplatzes fehlt oder ist zu lang":"Nom du poste manquant ou trop long","IP-Adresse, Netz oder Hostname fehlt":"Adresse IP, réseau ou nom d'hôte manquant","Auftrag nicht mehr verfügbar (Inhalte werden nur kurz im Arbeitsspeicher gehalten)":"Travail plus disponible (le contenu n'est conservé que brièvement en mémoire vive)","Vorschau gibt es für PDF und SVG (ZPL wird unverändert gesendet)":"L'aperçu est disponible pour PDF et SVG (le ZPL est envoyé tel quel)","Auftrag nicht (mehr) in der Warteschlange":"Travail plus dans la file","Warteschlange ist voll":"La file est pleine","HTTPS ist ausgeschaltet – zuerst HTTPS aktivieren":"HTTPS est désactivé – activer d'abord HTTPS","Falsches Passwort oder beschädigte Datei":"Mot de passe incorrect ou fichier endommagé","Leeres Dokument":"Document vide","Unbekanntes Format – erlaubt sind pdf, svg, zpl, raw":"Format inconnu – autorisés : pdf, svg, zpl, raw","Keine gültige LinPrint-Sicherung":"Sauvegarde LinPrint non valide","Vereinfacht":"Simplifiée","Erweitert":"Avancée","Navigation":"Navigation","Konto, Sprache, Darstellung":"Compte, langue, apparence","Darstellung: grau / dunkel / hell / automatisch":"Apparence : gris / sombre / clair / automatique","Auf-/zuklappen":"Déplier/replier","Meldungen":"Messages","Meldungen gesamt":"messages au total","Problem":"problème","Probleme":"problèmes","Keine Meldungen – alles in Ordnung.":"Aucun message – tout est en ordre.","Gelöschte Probleme erscheinen wieder, wenn sie erneut auftreten.":"Les problèmes supprimés réapparaissent s’ils se reproduisent.","Öffnen":"Ouvrir","Infos":"Infos","Ein":"Activé","Aus":"Désactivé","An":"Activé","automatisch":"automatique","– automatisch –":"– automatique –","fest":"fixe","frei":"libre","von":"sur","vorher":"avant","geändert":"modifié","ignoriert":"ignoré","aktuell":"à jour","verfügbar":"disponible","Tage":"jours","Std.":"h","Kopieren":"Copier","Kopiert":"Copié","Feld leeren":"Vider le champ","Aktualisieren":"Actualiser","Exportieren":"Exporter","Ändern":"Modifier","Anleitung":"Instructions","Einrichten…":"Configurer…","Einschalten…":"Activer…","Ausschalten":"Désactiver","Speichern …":"Enregistrer …","Übernehmen …":"Appliquer …","Verwerfen":"Annuler","Bestätigen":"Confirmer","Übernommen":"Appliqué","ausstehend":"en attente","Keine Änderung":"Aucune modification","Änderung bestätigen":"Confirmer la modification","Änderungen bestätigen":"Confirmer les modifications","1 Änderung":"1 modification","{0} Änderungen":"{0} modifications","{0} Änderung(en) übernommen":"{0} modification(s) appliquée(s)","Zum Bestätigen „{0}“ eintippen":"Tapez « {0} » pour confirmer","Kein Treffer.":"Aucun résultat.","Seite öffnen":"Ouvrir la page","Seite neu laden":"Recharger la page","LinPrint wurde aktualisiert":"LinPrint a été mis à jour","Das ist neu":"Nouveautés","Grösse":"Taille","Programm":"Programme","Diese Seite zeigt noch die alte Version. Bitte neu laden.":"Cette page affiche encore l’ancienne version. Veuillez recharger.","Navigation links: ein Klick zeigt genau diese Seite · Glocke mit allen Meldungen · Statusseite als Startseite":"Navigation à gauche : un clic affiche exactement cette page · cloche avec tous les messages · page d’état comme page d’accueil","Neue Seite „Funktionen“: alle Schalter an einem Ort – jede Änderung mit Bestätigungsfenster":"Nouvelle page « Fonctions » : tous les interrupteurs au même endroit – chaque modification avec confirmation","Sicherer: Sicherung und Selbsttest bei jedem Update, automatisches Zurückrollen, gehärteter Modus, Sicherheitscheck":"Plus sûr : sauvegarde et autotest à chaque mise à jour, retour automatique, mode renforcé, contrôle de sécurité","Eigene Zertifizierungsstelle (gilt nur für dieses Gerät) – Zertifikat einmal verteilen, Erneuerung automatisch":"Propre autorité de certification (valable uniquement pour cet appareil) – distribuer le certificat une fois, renouvellement automatique","Büro-/Dokumentdrucker (HP, Brother) per Schalter, CUPS aus dem Browser installierbar":"Imprimantes de bureau/documents (HP, Brother) par interrupteur, CUPS installable depuis le navigateur","PCs werden an MAC/Rechnername erkannt – Arbeitsplatz folgt dem PC auch bei neuer IP":"Les PC sont reconnus par MAC/nom d’ordinateur – le poste suit le PC même avec une nouvelle IP","Überwachung: NinjaOne, Action1, Checkmk, Uptime Kuma · Support-Ticket per E-Mail":"Surveillance : NinjaOne, Action1, Checkmk, Uptime Kuma · ticket de support par e-mail","IP-Adresse im Browser oder per Datei auf der SD-Karte ändern – mit automatischer Rückkehr":"Modifier l’adresse IP dans le navigateur ou via un fichier sur la carte SD – avec retour automatique","Grau-Modus, „Vereinfacht | Erweitert“, Info-Seite, Web-Konsole „>_“, Neustart-Funktion":"Mode gris, « Simplifiée | Avancée », page d’infos, console web « >_ », fonction de redémarrage","Nachdrucken bei Druckerausfall ist jetzt standardmässig aus":"La réimpression après une panne d’imprimante est désormais désactivée par défaut","Funktionen":"Fonctions","Was auf diesem Gerät aktiv ist. Änderungen werden gesammelt und gemeinsam bestätigt.":"Ce qui est actif sur cet appareil. Les modifications sont regroupées et confirmées ensemble.","Oberfläche":"Interface","Daten & Updates":"Données et mises à jour","Überwachung":"Surveillance","Weboberfläche":"Interface web","Aus = nur noch per Shell bedienbar (Headless)":"Désactivé = utilisable uniquement via le shell (headless)","Statusseite ohne Login":"Page d’état sans connexion","Startseite mit Ampel und Support-Kontakt":"Page d’accueil avec feu et contact du support","Aktionen auf der Statusseite":"Actions sur la page d’état","Testetikett und „Fortsetzen“ ohne Anmeldung":"Étiquette de test et « Reprendre » sans connexion","Web-Konsole":"Console web","„>_“ oben rechts – nur LinPrint-Befehle, Passwort beim Öffnen":"« >_ » en haut à droite – commandes LinPrint uniquement, mot de passe à l’ouverture","„Nochmals drucken“":"« Réimprimer »","Letzte Aufträge 10 Min. im Arbeitsspeicher":"Derniers travaux gardés 10 min en mémoire","Nachdrucken, wenn der Drucker wieder erreichbar ist":"Réimprimer quand l’imprimante est à nouveau joignable","Aus = Auftrag schlägt sofort fehl (empfohlen). Ein = wartet höchstens 5 Min.":"Désactivé = le travail échoue immédiatement (recommandé). Activé = attend au plus 5 min.","HP, Brother und andere A4-Drucker. Aus = schlanker, nur Etikettendrucker":"HP, Brother et autres imprimantes A4. Désactivé = plus léger, imprimantes d’étiquettes uniquement","Druckersuche im Hintergrund":"Recherche d’imprimantes en arrière-plan","Nur eigenes Netz, schonend, pausiert beim Drucken":"Réseau propre uniquement, en douceur, pause pendant l’impression","PC-Erfassung":"Recensement des PC","MAC und Rechnername für PC-Liste und Statistik":"MAC et nom d’ordinateur pour la liste des PC et les statistiques","Automatisch nach Updates suchen":"Rechercher automatiquement les mises à jour","Einzige Verbindung zu GitHub":"Seule connexion à GitHub","Status als benutzerdefiniertes Feld (linprintStatus)":"État comme champ personnalisé (linprintStatus)","Statusdatei für Action1-Skripte (rmm/status.json)":"Fichier d’état pour les scripts Action1 (rmm/status.json)","Local Check „LinPrint“ mit Messwerten":"Local check « LinPrint » avec mesures","/health von aussen erreichbar, optional Push-URL":"/health accessible de l’extérieur, URL push facultative","Nachdrucken: Aufträge warten höchstens 5 Minuten, ältere werden verworfen.":"Réimpression : les travaux attendent au plus 5 minutes, les plus anciens sont supprimés.","Testetikett und „Fortsetzen“ sind dann ohne Anmeldung möglich.":"Étiquette de test et « Reprendre » sont alors possibles sans connexion.","Die Weboberfläche wird eingeschaltet, der Dienst startet kurz neu.":"L’interface web est activée, le service redémarre brièvement.","Weboberfläche ausschalten (Headless)":"Désactiver l’interface web (headless)","Danach ist LinPrint nur noch über die Shell bedienbar (SSH oder RMM).":"LinPrint n’est ensuite utilisable que via le shell (SSH ou RMM).","Auch ausschalten (strikt headless) – empfohlen":"Désactiver aussi (strictement headless) – recommandé","Weiter anzeigen (nur Status)":"Continuer à afficher (état uniquement)","Ports {0} geschlossen · offen bleibt nur die Druck-API {1}":"Ports {0} fermés · seule l’API d’impression {1} reste ouverte","{0} bleibt offen, aber nur für /status · Login und Verwaltung sind weg":"{0} reste ouvert, mais uniquement pour /status · connexion et gestion disparaissent","Einstellungen, Drucker und Daten bleiben erhalten.":"Paramètres, imprimantes et données sont conservés.","LinPrint druckt weiter. Wieder einschalten per SSH oder RMM:":"LinPrint continue d’imprimer. Réactiver via SSH ou RMM :","So schalten Sie sie wieder ein":"Comment la réactiver","Weboberfläche ist aus":"L’interface web est désactivée","Zum Bestätigen headless eintippen:":"Tapez headless pour confirmer :","Läuft weiter":"Continue de fonctionner","Notausgang ohne Shell: leere Datei linprint-web-an auf die Boot-Partition legen (SD-Karte oder SSD; am Windows-PC als Laufwerk „bootfs“ sichtbar) und neu starten. Die Datei wird danach automatisch gelöscht.":"Issue de secours sans shell : placer un fichier vide linprint-web-an sur la partition de démarrage (carte SD ou SSD ; visible comme lecteur « bootfs » sur un PC Windows) et redémarrer. Le fichier est ensuite supprimé automatiquement.","Anzeige":"Affichage","Logo & Name":"Logo et nom","Support & Hinweis":"Support et avis","Startseite für Tablet oder Bildschirm am Empfang – zeigt nur Druckername und Zustand.":"Page d’accueil pour tablette ou écran à la réception – n’affiche que le nom et l’état de l’imprimante.","Testetikett und „Fortsetzen“ erlauben":"Autoriser l’étiquette de test et « Reprendre »","Diese zwei Knöpfe funktionieren dann auf der Statusseite ohne Anmeldung.":"Ces deux boutons fonctionnent alors sur la page d’état sans connexion.","Erscheint auf der Statusseite (ohne Login) und unter dem Login. Für alle Pis gleich: per RMM mit":"Apparaît sur la page d’état (sans connexion) et sous la connexion. Identique pour tous les Pi : via RMM avec","verteilen.":"distribuer.","Name des Supports":"Nom du support","Erreichbarkeit":"Disponibilité","Mo–Fr 8–17 Uhr":"Lu–ve 8h–17h","Text Fernwartungs-Knopf":"Texte du bouton de télémaintenance","Fernwartungs-Link (https://)":"Lien de télémaintenance (https://)","Fernwartung starten":"Lancer la télémaintenance","Hinweis auf der Statusseite anzeigen":"Afficher l’avis sur la page d’état","Ein = der Hinweis erscheint oben auf der Statusseite (bis zum Enddatum). Ändern nur mit Admin-Anmeldung.":"Activé = l’avis apparaît en haut de la page d’état (jusqu’à la date de fin). Modification uniquement avec connexion admin.","Mustertext":"Texte type","– Mustertext einfügen –":"– Insérer un texte type –","Mustertext einfügen":"Insérer un texte type","Der bisherige Hinweistext wird ersetzt.":"Le texte d’avis actuel sera remplacé.","Hinweistext":"Texte de l’avis","Hinweis anzeigen bis (leer = ohne Ende)":"Afficher l’avis jusqu’au (vide = sans fin)","Bitte zuerst einen Hinweistext eingeben":"Veuillez d’abord saisir un texte d’avis","Entwickler unten auf der Statusseite anzeigen":"Afficher le développeur en bas de la page d’état","Name der Praxis":"Nom du cabinet","Support-Angaben bearbeiten":"Modifier les coordonnées du support","Infos kopieren":"Copier les infos","Über":"À propos","Entwickelt von":"Développé par","Zertifikat gültig bis":"Certificat valable jusqu’au","Sicherheit":"Sécurité","LinPrint ist ein Open-Source-Projekt von Adrian Meier und wurde entwickelt für Arztpraxen: Etiketten und Dokumente aus Praxissoftware, Labor und Befundportal kommen zuverlässig auf Zebra- und Bürodruckern an – schlank auf einem Raspberry Pi, ohne Windows-Druckserver.":"LinPrint est un projet open source d’Adrian Meier, développé pour les cabinets médicaux : étiquettes et documents du logiciel du cabinet, du laboratoire et du portail de résultats arrivent de façon fiable sur les imprimantes Zebra et de bureau – léger sur un Raspberry Pi, sans serveur d’impression Windows.","© 2026 Adrian Meier · Alle Rechte vorbehalten":"© 2026 Adrian Meier · Tous droits réservés","Update-Kanal":"Canal de mise à jour","Stabil":"Stable","Update-Verlauf":"Historique des mises à jour","Sicherungen vor Updates":"Sauvegardes avant les mises à jour","Zurückspielen in der Shell:":"Restaurer dans le shell :","Vorher wird automatisch gesichert (Einstellungen + Programm, die letzten 3 bleiben).":"Une sauvegarde est faite automatiquement avant (paramètres + programme, les 3 dernières sont conservées).","Der Druckdienst ist einige Sekunden nicht erreichbar.":"Le service d’impression est indisponible quelques secondes.","Läuft die neue Version nicht, geht LinPrint automatisch auf {0} zurück.":"Si la nouvelle version ne fonctionne pas, LinPrint revient automatiquement à {0}.","{0} wartende Aufträge gehen beim Neustart verloren.":"{0} travaux en attente seront perdus au redémarrage.","„Nochmals drucken“ ist nach dem Neustart leer ({0} Aufträge).":"« Réimprimer » est vide après le redémarrage ({0} travaux).","„Nochmals drucken“ ist danach leer":"« Réimprimer » est ensuite vide","LinPrint neu starten…":"Redémarrer LinPrint…","Gerät neu starten…":"Redémarrer l’appareil…","Das Gerät ist etwa 1 Minute nicht erreichbar – Drucken geht in dieser Zeit nicht.":"L’appareil est indisponible environ 1 minute – impossible d’imprimer pendant ce temps.","Gerät startet neu – Seite lädt automatisch neu":"L’appareil redémarre – la page se recharge automatiquement","Der Dienst startet kurz neu.":"Le service redémarre brièvement.","Drucker entfernen":"Supprimer l’imprimante","Ist der Standard-Etikettendrucker – Aufträge ohne Druckerangabe schlagen danach fehl, bis ein neuer Standard gewählt ist.":"Est l’imprimante d’étiquettes par défaut – les travaux sans imprimante échoueront jusqu’au choix d’un nouveau défaut.","Ist der Standard-Dokumentdrucker.":"Est l’imprimante de documents par défaut.","Wird von Arbeitsplätzen genutzt: {0} – diese drucken danach auf den Standarddrucker.":"Utilisée par des postes : {0} – ils imprimeront ensuite sur l’imprimante par défaut.","{0} wartende Aufträge gehen verloren.":"{0} travaux en attente seront perdus.","Die CUPS-Warteschlange wird gelöscht.":"La file CUPS sera supprimée.","Der Drucker selbst wird nicht verändert – er kann jederzeit wieder hinzugefügt werden.":"L’imprimante elle-même n’est pas modifiée – elle peut être rajoutée à tout moment.","Etiketten":"Étiquettes","Seiten":"Pages","Büro":"Bureau","Büro-/Dokumentdrucker":"Imprimantes de bureau/documents","Büro-/Dokumentdrucker hinzufügen…":"Ajouter une imprimante de bureau/documents…","Im Netz suchen":"Rechercher sur le réseau","Noch kein Büro-/Dokumentdrucker. HP und Brother werden bei der Suche als Vorschlag angezeigt.":"Pas encore d’imprimante de bureau/documents. HP et Brother sont proposées lors de la recherche.","Büro-/Dokumentdrucker sind ausgeschaltet – LinPrint druckt nur auf Etikettendrucker. CUPS ist installiert.":"Les imprimantes de bureau/documents sont désactivées – LinPrint n’imprime que sur les imprimantes d’étiquettes. CUPS est installé.","Für HP-, Brother- und andere A4-Drucker braucht LinPrint CUPS. Ohne CUPS bleibt LinPrint schlanker – für reine Etikettendrucker ist es nicht nötig.":"Pour les imprimantes HP, Brother et autres A4, LinPrint a besoin de CUPS. Sans CUPS, LinPrint reste plus léger – inutile pour les seules imprimantes d’étiquettes.","CUPS installieren…":"Installer CUPS…","CUPS installieren":"Installer CUPS","Folgende Pakete werden aus den offiziellen Paketquellen installiert:":"Les paquets suivants sont installés depuis les dépôts officiels :","Etwa 100–200 MB, je nach Internet 3–15 Minuten. Die Installation läuft im Hintergrund weiter – auch wenn Sie diese Seite schliessen. Drucken auf Etikettendrucker geht währenddessen weiter. Am Ende startet LinPrint kurz neu.":"Environ 100–200 Mo, 3–15 minutes selon Internet. L’installation continue en arrière-plan – même si vous fermez cette page. L’impression sur les imprimantes d’étiquettes continue pendant ce temps. À la fin, LinPrint redémarre brièvement.","Wird vorbereitet":"Préparation","Paketlisten werden geladen":"Chargement des listes de paquets","Pakete werden heruntergeladen":"Téléchargement des paquets","Pakete werden entpackt":"Décompression des paquets","Pakete werden eingerichtet":"Configuration des paquets","Fertig – CUPS ist installiert":"Terminé – CUPS est installé","Läuft im Hintergrund weiter – Sie können diese Seite schliessen.":"Continue en arrière-plan – vous pouvez fermer cette page.","Installation fehlgeschlagen":"Échec de l’installation","Auf dem Gerät erneut versuchen:":"Réessayer sur l’appareil :","Fertig – LinPrint startet kurz neu":"Terminé – LinPrint redémarre brièvement","CUPS ist bereits installiert":"CUPS est déjà installé","{0} ist ein Büro-/Dokumentdrucker. Dafür braucht LinPrint CUPS – unter Drucker → Büro-/Dokumentdrucker einschalten bzw. installieren.":"{0} est une imprimante de bureau/documents. LinPrint a besoin de CUPS – à activer ou installer sous Imprimantes → Imprimantes de bureau/documents.","Büro-/Dokumentdrucker sind ausgeschaltet":"Les imprimantes de bureau/documents sont désactivées","Büro-Drucker (CUPS) meldet einen Fehler":"L’imprimante de bureau (CUPS) signale une erreur","Papier/Etiketten leer":"Papier/étiquettes vides","Klappe offen":"Capot ouvert","Drucker pausiert":"Imprimante en pause","Drucker nicht erreichbar – eingeschaltet? Kabel?":"Imprimante injoignable – allumée ? Câble ?","Drucker ist nicht eingerichtet":"L’imprimante n’est pas configurée","Datei konnte nicht gelesen werden":"Le fichier n’a pas pu être lu","wartet, bis der Drucker wieder erreichbar ist":"attend que l’imprimante soit à nouveau joignable","Eingeschaltet? Kabel prüfen.":"Allumée ? Vérifier le câble.","Neue Rolle einlegen, Klappe schliessen.":"Insérer un nouveau rouleau, fermer le capot.","Klappe schliessen.":"Fermer le capot.","„Fortsetzen“ drücken.":"Appuyer sur « Reprendre ».","Klappe, Rolle und Farbband prüfen.":"Vérifier capot, rouleau et ruban.","Danach den Auftrag im Befundportal nochmals drucken.":"Ensuite réimprimer le travail depuis le portail de résultats.","Befehl an den Drucker":"Commande à l’imprimante","Druckereinstellungen speichern":"Enregistrer les paramètres de l’imprimante","Die Einstellungen werden an {0} gesendet und im Drucker dauerhaft gespeichert.":"Les paramètres sont envoyés à {0} et enregistrés durablement dans l’imprimante.","Zähler zurücksetzen":"Réinitialiser le compteur","Warteschlange leeren":"Vider la file","Alle wartenden Aufträge werden gelöscht und nicht gedruckt.":"Tous les travaux en attente sont supprimés et non imprimés.","Sicherung wiederherstellen":"Restaurer la sauvegarde","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt.":"Tous les paramètres, imprimantes et postes actuels seront remplacés par la sauvegarde.","Arbeitsplatz entfernen":"Supprimer le poste","Zebra-Status vor jedem Druck prüfen":"Vérifier l’état Zebra avant chaque impression","Papier leer, Deckel offen … im Auftrag vermerken":"Noter papier vide, capot ouvert … dans le travail","Aufträge bei Papier leer / Deckel offen zurückhalten":"Retenir les travaux si papier vide / capot ouvert","in LinPrint (umleitbar) statt im Drucker warten lassen":"dans LinPrint (redirigeables) au lieu d’attendre dans l’imprimante","Aufträge zurückhalten":"Retenir les travaux","Unbekannter Druckername → Arbeitsplatz-/Standarddrucker":"Nom d’imprimante inconnu → imprimante du poste/par défaut","Unbekannter Druckername → Standarddrucker":"Nom d’imprimante inconnu → imprimante par défaut","Statt einer Fehlermeldung wird auf den Drucker des Arbeitsplatzes bzw. den Standarddrucker gedruckt.":"Au lieu d’un message d’erreur, l’impression se fait sur l’imprimante du poste ou celle par défaut.","Nur HTTPS":"HTTPS uniquement","HTTP-Ports schliessen – Portale müssen https:// verwenden":"Fermer les ports HTTP – les portails doivent utiliser https://","Druck-API":"API d’impression","Druck-API nur für":"API d’impression uniquement pour","Minuten im Arbeitsspeicher":"Minutes en mémoire","„Erneut drucken“":"« Réimprimer »","Benachrichtigungen speichern":"Enregistrer les notifications","Praxis-Stammdaten speichern":"Enregistrer les données du cabinet","Strasse Nr., PLZ Ort":"Rue n°, NPA localité","Entität":"Entité","PCs":"PC","Suchen: Name, IP, MAC":"Rechercher : nom, IP, MAC","Jeder PC, der druckt, erscheint hier – erkannt an MAC-Adresse, Rechnername oder URL-ID, auch wenn sich die IP ändert. Ein zugeordneter Arbeitsplatz folgt dem PC. Nur Metadaten, keine Inhalte.":"Chaque PC qui imprime apparaît ici – reconnu par adresse MAC, nom d’ordinateur ou ID d’URL, même si l’IP change. Un poste attribué suit le PC. Métadonnées uniquement, aucun contenu.","PC-Erfassung ist ausgeschaltet – neue PCs erscheinen nicht. Einschalten unter Einstellungen → Funktionen.":"Le recensement des PC est désactivé – les nouveaux PC n’apparaissent pas. À activer sous Paramètres → Fonctions.","Noch keine PCs – sie erscheinen nach dem ersten Druck.":"Pas encore de PC – ils apparaissent après la première impression.","Klicken zum Umbenennen":"Cliquer pour renommer","Name vergeben":"Attribuer un nom","Ignorieren":"Ignorer","Wieder erfassen":"Recenser à nouveau","Arbeitsplatz zuordnen":"Attribuer un poste","Der PC druckt dann auf die Drucker dieses Arbeitsplatzes – auch wenn sich seine IP ändert.":"Le PC imprime alors sur les imprimantes de ce poste – même si son IP change.","per IP:":"par IP :","Zertifikat verteilen…":"Distribuer le certificat…","Arbeitsplätze / PCs":"Postes / PC","IP, Name, Browser, Benutzer":"IP, nom, navigateur, utilisateur","Zeitraum":"Période","1 Jahr":"1 an","Support-Ticket":"Ticket de support","Für den IT-Support: Ticket per E-Mail an":"Pour le support informatique : ticket par e-mail à",". Praxis-Stammdaten und Gerät werden automatisch ergänzt.":". Les données du cabinet et l’appareil sont ajoutés automatiquement.","Keine Patientendaten eintragen.":"Ne pas saisir de données de patients.","Betreff":"Objet","Dringlichkeit":"Urgence","Normal":"Normale","Hoch – stört den Praxisbetrieb":"Haute – perturbe le fonctionnement du cabinet","Dringend – Drucken geht nicht":"Urgent – l’impression ne fonctionne pas","Was ist passiert?":"Que s’est-il passé ?","Seit wann, welcher Drucker/PC, was wurde schon versucht?":"Depuis quand, quelle imprimante/quel PC, qu’a-t-on déjà essayé ?","Rückruf an":"Rappeler","Erfasst von":"Saisi par","Name des Supporters":"Nom du technicien","Geräte-Infos anhängen (Version, Netzwerk, Zertifikat)":"Joindre les infos de l’appareil (version, réseau, certificat)","Diagnose anhängen":"Joindre le diagnostic","Letzte Druckfehler anhängen (nur Zeit, Drucker, Fehler)":"Joindre les dernières erreurs d’impression (heure, imprimante, erreur uniquement)","Vorschau & senden …":"Aperçu et envoi …","Im E-Mail-Programm öffnen":"Ouvrir dans le programme de messagerie","Ticket senden":"Envoyer le ticket","Ticket gesendet":"Ticket envoyé","Kein E-Mail-Server":"Aucun serveur de messagerie","Für das direkte Senden fehlt der SMTP-Server (Einstellungen → Benachrichtigungen). Ticket stattdessen im E-Mail-Programm öffnen?":"Le serveur SMTP pour l’envoi direct manque (Paramètres → Notifications). Ouvrir plutôt le ticket dans le programme de messagerie ?","– keine Adresse (Statusseite → E-Mail des Supports) –":"– aucune adresse (page d’état → e-mail du support) –","Sicherheitscheck":"Contrôle de sécurité","Gehärteter Modus":"Mode renforcé","Nur HTTPS, Web-Konsole aus, keine Aktionen ohne Login, Druck-API nur aus dem Praxisnetz.":"HTTPS uniquement, console web désactivée, aucune action sans connexion, API d’impression uniquement depuis le réseau du cabinet.","{0} von {1} Punkten sicher eingestellt":"{0} points sur {1} réglés de façon sûre","Admin-Konto mit Passwort":"Compte admin avec mot de passe","Druck-API nur für das Praxisnetz":"API d’impression uniquement pour le réseau du cabinet","Aktionen auf der Statusseite ohne Login":"Actions sur la page d’état sans connexion","Eigene Zertifizierungsstelle":"Propre autorité de certification","Automatische Update-Prüfung":"Recherche automatique de mises à jour","IP-Adresse kommt per DHCP":"L’adresse IP vient du DHCP","Ist reserviert – nicht mehr anzeigen":"Est réservée – ne plus afficher","DHCP-Hinweis":"Avis DHCP","Die IP-Adresse dieses Geräts ist im Router fest reserviert. Hinweis nicht mehr anzeigen?":"L’adresse IP de cet appareil est réservée dans le routeur. Ne plus afficher l’avis ?","Alles ist schon sicher eingestellt.":"Tout est déjà réglé de façon sûre.","Die einzelnen Einstellungen bleiben, wie sie sind – nur die Web-Konsole ist wieder möglich.":"Les réglages individuels restent tels quels – seule la console web redevient possible.","Web-Konsole ist ausgeschaltet":"La console web est désactivée","Überwachung (RMM)":"Surveillance (RMM)","Ein/aus unter":"Activer/désactiver sous","(Standard aus). Es werden nur Zähler und Zustände gemeldet – nie Druckinhalte.":"(désactivé par défaut). Seuls des compteurs et des états sont transmis – jamais de contenus d’impression.","Aktueller Status":"État actuel","Agent gefunden":"Agent trouvé","Skript:":"Script :","einmalig:":"une fois :","Warnung":"Avertissement","Kritisch":"Critique","Uptime Kuma: Push-URL (optional)":"Uptime Kuma : URL push (facultative)","NinjaOne: benutzerdefiniertes Feld":"NinjaOne : champ personnalisé","Zertifikat verteilen":"Distribuer le certificat","Zertifikat herunterladen":"Télécharger le certificat","HTTPS-Zertifikat & Browser":"Certificat HTTPS et navigateur","Seite für die PCs":"Page pour les PC","Datei":"Fichier","Fingerabdruck":"Empreinte","Ohne Admin (PowerShell)":"Sans admin (PowerShell)","Alle Benutzer (Admin)":"Tous les utilisateurs (admin)","Per RMM (PowerShell)":"Par RMM (PowerShell)","Eigene Zertifizierungsstelle aktiv – das Stammzertifikat gilt nur für dieses Gerät. Erneuerungen laufen automatisch, die PCs müssen nichts mehr tun.":"Propre autorité de certification active – le certificat racine n’est valable que pour cet appareil. Les renouvellements sont automatiques, les PC n’ont plus rien à faire.","Zurzeit selbst signiertes Zertifikat: nach jeder Erneuerung müssen alle PCs neu importieren. Mit der eigenen Zertifizierungsstelle nur noch einmal.":"Actuellement certificat auto-signé : après chaque renouvellement, tous les PC doivent réimporter. Avec la propre autorité de certification, une seule fois.","Auf eigene Zertifizierungsstelle umstellen…":"Passer à la propre autorité de certification…","Zurück auf bisheriges Zertifikat…":"Revenir au certificat précédent…","Ein Stammzertifikat wird erstellt, das nur für dieses Gerät gilt (Name Constraints) – es kann keine anderen Webseiten beglaubigen.":"Un certificat racine valable uniquement pour cet appareil est créé (name constraints) – il ne peut certifier aucun autre site web.","Die PCs tragen das Stammzertifikat EINMAL ein (Seite /zertifikat, RMM oder GPO). Danach erneuert LinPrint selbst.":"Les PC installent le certificat racine UNE SEULE FOIS (page /zertifikat, RMM ou GPO). Ensuite LinPrint renouvelle lui-même.","Bis dahin zeigen die Browser eine Zertifikatswarnung – am besten zuerst per RMM/GPO verteilen.":"D’ici là, les navigateurs affichent un avertissement – idéalement distribuer d’abord via RMM/GPO.","Das bisherige selbst signierte Zertifikat wird wieder verwendet. Der Dienst startet kurz neu.":"L’ancien certificat auto-signé est réutilisé. Le service redémarre brièvement.","Browser: Zugriff aufs lokale Netzwerk":"Navigateur : accès au réseau local","Ab Chrome/Edge {0} fragt der Browser beim ersten Druck aus einem Portal im Internet: „Geräte in Ihrem lokalen Netzwerk suchen und eine Verbindung herstellen“. Einmal „Zulassen“ – oder für alle PCs per Richtlinie {1}.":"À partir de Chrome/Edge {0}, le navigateur demande lors de la première impression depuis un portail Internet de « rechercher des appareils sur votre réseau local et s’y connecter ». Cliquer une fois sur « Autoriser » – ou pour tous les PC via la stratégie {1}.","Portale":"Portails","noch keines erkannt":"aucun détecté","Betroffene PCs":"PC concernés","Richtlinie als .reg kopieren":"Copier la stratégie en .reg","Welche PCs/Browser dem LinPrint-Zertifikat vertrauen (seit Dienststart). „Warnung weggeklickt“ oder „abgelehnt“: Zertifikat auf dem PC importieren – Anleitung in der Konsole:":"Quels PC/navigateurs font confiance au certificat LinPrint (depuis le démarrage du service). « Avertissement ignoré » ou « refusé » : importer le certificat sur le PC – instructions dans la console :","Schnittstelle":"Interface","Gateway":"Passerelle","IP-Adresse ändern":"Modifier l’adresse IP","Nach dem Übernehmen ist LinPrint unter der neuen Adresse erreichbar. Dort innerhalb von 2 Minuten „Bestätigen“ klicken – sonst kehrt der Pi automatisch zur alten Einstellung zurück. Am besten die IP zusätzlich im Router reservieren.":"Après application, LinPrint est joignable à la nouvelle adresse. Y cliquer sur « Confirmer » dans les 2 minutes – sinon le Pi revient automatiquement à l’ancien réglage. Idéalement, réserver aussi l’IP dans le routeur.","Feste IP":"IP fixe","Automatisch (DHCP)":"Automatique (DHCP)","IP-Adresse / Präfix":"Adresse IP / préfixe","DNS (durch Komma getrennt)":"DNS (séparés par des virgules)","Hostname (optional)":"Nom d’hôte (facultatif)","Ohne Bildschirm: Datei":"Sans écran : déposer le fichier","auf die Boot-Partition legen (Vorlage:":"sur la partition de démarrage (modèle :","). Shell:":"). Shell :","Bitte IP-Adresse und Gateway eintragen":"Veuillez saisir l’adresse IP et la passerelle","Die Verbindung zu dieser Seite bricht ab.":"La connexion à cette page sera interrompue.","Neu öffnen:":"Rouvrir :","Die neue Adresse vergibt der Router – im Router nachsehen.":"Le routeur attribue la nouvelle adresse – vérifier dans le routeur.","Dort innerhalb von 2 Minuten „Bestätigen“ klicken":"Y cliquer sur « Confirmer » dans les 2 minutes"," – sonst kehrt der Pi zur alten Einstellung zurück.":" – sinon le Pi revient à l’ancien réglage.","Befundportale und PCs, die LinPrint per IP ansprechen, müssen angepasst werden. Das Zertifikat wird beim Bestätigen neu geladen.":"Les portails de résultats et les PC qui joignent LinPrint par IP doivent être adaptés. Le certificat est rechargé à la confirmation.","Wird übernommen – bitte die neue Adresse öffnen":"Application en cours – veuillez ouvrir la nouvelle adresse","Neue Netzwerkeinstellung":"Nouveau réglage réseau","Rückkehr zur alten Einstellung in {0} s":"Retour à l’ancien réglage dans {0} s","Bestätigt – die neue Einstellung bleibt":"Confirmé – le nouveau réglage est conservé","Die letzte IP-Änderung wurde nicht bestätigt und automatisch zurückgesetzt.":"La dernière modification d’IP n’a pas été confirmée et a été annulée automatiquement.","IP-Änderung aus dem Browser geht nur mit NetworkManager (Raspberry Pi OS Bookworm). Bitte in der Shell ändern.":"La modification de l’IP depuis le navigateur nécessite NetworkManager (Raspberry Pi OS Bookworm). Veuillez la modifier dans le shell.","Druckaufträge und Admin-Änderungen – nur Metadaten, nie Druckinhalte oder Passwörter. Zeile anklicken für alle Details.":"Travaux d’impression et modifications admin – métadonnées uniquement, jamais de contenus ni de mots de passe. Cliquer sur une ligne pour tous les détails.","Als CSV-Datei exportieren (Excel)":"Exporter en fichier CSV (Excel)","Ganzes Systemlog als Datei herunterladen":"Télécharger tout le journal système en fichier","Weitere 25 anzeigen":"Afficher 25 de plus","Alle anzeigen":"Tout afficher","Nur die letzten 25":"Seulement les 25 derniers","Mehr anzeigen":"Afficher plus","{0} von {1} Einträgen":"{0} entrées sur {1}","Letzte {0} von {1} Zeilen":"{0} dernières lignes sur {1}","LinPrint-Konsole":"Console LinPrint","Passwort zum Öffnen der Konsole:":"Mot de passe pour ouvrir la console :","schliesst nach 10 Min. ohne Eingabe":"se ferme après 10 min sans saisie","● verbunden":"● connecté","Minimieren":"Réduire","Maximieren":"Agrandir","Ausblenden (mit exit beenden)":"Masquer (terminer avec exit)","„help“ zeigt alle Befehle · „exit“ beendet die Konsole":"« help » affiche toutes les commandes · « exit » ferme la console","↑/↓ Verlauf · Tab ergänzt · clear leert · help zeigt alle Befehle · exit beendet":"↑/↓ historique · Tab complète · clear vide · help affiche les commandes · exit ferme","Befehl":"Commande","Einrichtung":"Configuration","Das Wichtigste für eine Praxis mit einem Etikettendrucker. Alles Weitere unter „Erweitert“ (oben rechts).":"L’essentiel pour un cabinet avec une imprimante d’étiquettes. Tout le reste sous « Avancée » (en haut à droite).","Erneut prüfen":"Vérifier à nouveau","IT-Support Muster AG":"Support informatique Exemple SA","z.B. Etikettendrucker Empfang druckt nicht":"p. ex. L’imprimante d’étiquettes de la réception n’imprime pas","z.B. Frau Muster (MPA)":"p. ex. Mme Exemple (AM)","z.B. Praxis Dr. Muster":"p. ex. Cabinet Dr Exemple","z.B. Praxis am See":"p. ex. Cabinet du Lac","z.B. Wartung am 20.12. von 12–13 Uhr":"p. ex. Maintenance le 20.12 de 12 h à 13 h","Wartungsarbeiten am TT.MM. von 12:00 bis 13:00 Uhr – Drucken ist in dieser Zeit nicht möglich.":"Maintenance le JJ.MM. de 12h00 à 13h00 – impossible d’imprimer pendant ce temps.","Heute ab 18:00 Uhr wird LinPrint aktualisiert. Der Druckdienst ist dabei etwa 1 Minute nicht erreichbar.":"LinPrint sera mis à jour aujourd’hui dès 18h00. Le service d’impression sera indisponible environ 1 minute.","Der Etikettendrucker am Empfang ist gestört. Bitte vorübergehend den Drucker im Labor verwenden.":"L’imprimante d’étiquettes de la réception est en panne. Veuillez utiliser provisoirement l’imprimante du laboratoire.","Störung im Praxisnetz – der IT-Support ist informiert. Aufträge bitte später nochmals drucken.":"Panne du réseau du cabinet – le support informatique est informé. Veuillez réimprimer plus tard.","Neuer Etikettendrucker im Labor in Betrieb. Bei Problemen bitte den IT-Support anrufen.":"Nouvelle imprimante d’étiquettes en service au laboratoire. En cas de problème, appeler le support informatique.","Der IT-Support ist vom TT.MM. bis TT.MM. abwesend. In dringenden Fällen: Telefon 0XX XXX XX XX.":"Le support informatique est absent du JJ.MM. au JJ.MM. En cas d’urgence : téléphone 0XX XXX XX XX.","Etikettenrollen gehen zur Neige – bitte rechtzeitig nachbestellen (Lager: Schrank Labor).":"Les rouleaux d’étiquettes s’épuisent – veuillez commander à temps (stock : armoire du laboratoire).","Wartung":"Maintenance","Druckerstörung":"Panne d’imprimante","Netzwerkstörung":"Panne réseau","Neuer Drucker":"Nouvelle imprimante","Support abwesend":"Support absent","Etiketten nachbestellen":"Commander des étiquettes","Hinweis ist ausgeschaltet – einschalten":"L’avis est désactivé – activer","Zertifikat & Browser":"Certificat et navigateur","Standarddrucker & Dienst":"Imprimantes par défaut et service","Etikett prüfen":"Vérifier l’étiquette","Anleitung (PDF)":"Mode d’emploi (PDF)"},"it":{"Als Standard für Etiketten":"Predefinita per le etichette","Als Standard für Dokumente":"Predefinita per i documenti","Weitere Aktionen":"Altre azioni","Alle aufklappen":"Espandi tutto","Alle zuklappen":"Comprimi tutto","Konto & Passwort":"Account e password","Menü":"Menu","Darstellung: Automatisch":"Aspetto: automatico","Darstellung: Hell":"Aspetto: chiaro","Darstellung: Dunkel":"Aspetto: scuro","Störung":"guasto","Störungen":"guasti","wartend":"in attesa","Praxis":"Studio","Praxis-Stammdaten":"Dati dello studio","Stammdaten der Praxis für den IT-Support (ab 2.1 auch für Support-Tickets). Der Praxisname erscheint auch neben dem Logo und auf der Statusseite. Keine Patientendaten.":"Dati dello studio per l’assistenza IT (dalla 2.1 anche per i ticket). Il nome dello studio appare anche accanto al logo e nella pagina di stato. Nessun dato dei pazienti.","Praxisname":"Nome dello studio","Ansprechperson":"Persona di contatto","Telefon":"Telefono","E-Mail":"E-mail","Kunden-/Vertragsnummer beim IT-Support":"N. cliente/contratto presso l’assistenza IT","GLPI-Entität / Standort":"Entità / sede GLPI","Ärztinnen und Ärzte":"Medici","+ Hinzufügen":"+ Aggiungi","Fachrichtung":"Specializzazione","ZSR-Nr.":"N. RCC","Einsender-Nr.":"N. mittente","Noch keine Ärztinnen/Ärzte erfasst.":"Nessun medico inserito.","Praxis-Stammdaten gespeichert":"Dati dello studio salvati","Dienst ohne Autostart":"Servizio senza avvio automatico","Bestimmte Version installieren":"Installare una versione specifica","Zum Beispiel zuerst auf eine Zwischenversion statt direkt auf die neueste – oder zurück auf eine ältere Version.":"Ad esempio prima a una versione intermedia invece che direttamente all’ultima – oppure tornare a una versione precedente.","Verfügbare Versionen anzeigen":"Mostra le versioni disponibili","Diese Version installieren":"Installa questa versione","Version":"Versione","Alle Drucker bereit":"Tutte le stampanti sono pronte","Drucker ist bereit":"La stampante è pronta","Drucker druckt nicht":"La stampante non stampa","{0} von {1} Druckern druckt nicht":"{0} stampante su {1} non stampa","{0} von {1} Druckern drucken nicht":"{0} stampanti su {1} non stampano","Noch angemeldet?":"Ancora connesso?","Aus Sicherheitsgründen werden Sie abgemeldet in":"Per motivi di sicurezza verrà disconnesso tra","Angemeldet bleiben":"Resta connesso","Sie wurden nach längerer Inaktivität automatisch abgemeldet.":"È stato disconnesso automaticamente dopo un periodo di inattività.","Achtung":"Attenzione","Druckt nicht":"Non stampa","Alles bereit":"Tutto pronto","Kein Drucker eingerichtet":"Nessuna stampante configurata","1 Drucker druckt nicht":"1 stampante non stampa","{0} Drucker drucken nicht":"{0} stampanti non stampano","Drucker brauchen Aufmerksamkeit":"Le stampanti richiedono attenzione","Aufträge warten":"Lavori in attesa","Drucker bereit":"Stampanti pronte","Wartend":"In attesa","Gesendet":"Inviato","Büro (CUPS)":"Ufficio (CUPS)","Aktualisiert {0}":"Aggiornato {0}","LinPrint ist nicht erreichbar – Anzeige vom {0}":"LinPrint non è raggiungibile – dati delle {0}","Vollbild":"Schermo intero","Statusseite":"Pagina di stato","Bitte kurz warten und erneut versuchen.":"Attendere un momento e riprovare.","Druckt gerade.":"Sta stampando.","Die Statusseite ist ausgeschaltet.":"La pagina di stato è disattivata.","Logo zu gross (max. 512 KB)":"Logo troppo grande (max. 512 KB)","Das Logo muss ein PNG-, JPG-, WebP- oder SVG-Bild sein":"Il logo deve essere un’immagine PNG, JPG, WebP o SVG","Das SVG enthält Skripte – bitte als PNG speichern":"L’SVG contiene script – salvarlo come PNG","Übersicht":"Panoramica","Statusseite ↗":"Pagina di stato ↗","Letzte Drucke":"Ultime stampe","↻ Mein letztes Etikett nochmals drucken":"↻ Ristampa la mia ultima etichetta","Gedruckt":"Stampato","Wartet":"In attesa","Wird gesendet":"Invio in corso","Nochmals drucken":"Ristampa","Noch keine Druckaufträge.":"Ancora nessun lavoro di stampa.","Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte. „Nochmals drucken“ ist {0} Minuten lang möglich.":"Solo ora, postazione e stampante – nessun contenuto. «Ristampa» è possibile per {0} minuti.","Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte.":"Solo ora, postazione e stampante – nessun contenuto.","Personalisieren & Statusseite":"Personalizza & pagina di stato","Name der Praxis (optional, erscheint neben dem Logo)":"Nome dello studio (facoltativo, accanto al logo)","Eigenes Logo (optional: PNG, JPG, WebP oder SVG, max. 512 KB)":"Logo personalizzato (facoltativo: PNG, JPG, WebP o SVG, max. 512 KB)","Eigenes Logo entfernen":"Rimuovi il logo personalizzato","Statusseite ohne Login einschalten":"Attiva la pagina di stato senza login","Auf der Statusseite Testetikett und „Fortsetzen“ erlauben":"Consenti etichetta di prova e «Riprendi» nella pagina di stato","Die Statusseite zeigt nur Druckername und Zustand – keine Druckinhalte, IP-Adressen oder Einstellungen. Ideal für ein Tablet oder einen Bildschirm am Empfang.":"La pagina di stato mostra solo nome e stato delle stampanti – nessun contenuto, indirizzo IP o impostazione. Ideale per un tablet o uno schermo alla reception.","Dienst aktiv":"Servizio attivo","Testmodus":"Modalità test","{0} wartend":"{0} in attesa","Update {0} verfügbar":"Aggiornamento {0} disponibile","Konto":"Account","Abmelden":"Esci","◐ Auto":"◐ Auto","☀ Hell":"☀ Chiaro","☾ Dunkel":"☾ Scuro","Darstellung: automatisch / hell / dunkel":"Aspetto: auto / chiaro / scuro","Sprache":"Lingua","z.B. {0}":"ad es. {0}","LinPrint – Druckerverwaltung":"LinPrint – Gestione stampanti","Speichern":"Salva","Abbrechen":"Annulla","Schliessen":"Chiudi","Entfernen":"Rimuovi","Löschen":"Elimina","Bearbeiten":"Modifica","Hinzufügen":"Aggiungi","Prüfen":"Verifica","Senden":"Invia","Suchen":"Cerca","Drucken":"Stampa","Vorschau":"Anteprima","Neu laden":"Ricarica","Gespeichert":"Salvato","Entfernt":"Rimosso","ja":"sì","nein":"no","ja / ja":"sì / sì","aus":"disattivato","aktiv":"attivo","immer":"sempre","Info":"Info","Name":"Nome","Status":"Stato","Zeit":"Ora","Typ":"Tipo","Quelle":"Origine","Fehler":"Errore","Drucker":"Stampante","Etikett":"Etichetta","Dokument":"Documento","Verbindung":"Connessione","Adresse":"Indirizzo","Gerät":"Dispositivo","Port":"Porta","Netzwerk":"Rete","USB":"USB","Passwort":"Password","Benutzername":"Nome utente","– keiner –":"– nessuna –","– Standard –":"– predefinita –","dieser PC":"questo PC","vor {0}":"{0} fa","{0} s":"{0} s","{0} Min":"{0} min","seit {0}":"dal {0}","Prüfe…":"Verifica…","prüfe…":"verifica…","Wirklich ausführen?":"Eseguire davvero?","Anmelden":"Accedi","Druckerverwaltung":"Gestione stampanti","LinPrint – Anmelden":"LinPrint – Accesso","{0} · Druckerverwaltung":"{0} · Gestione stampanti","Benutzername oder Passwort falsch.":"Nome utente o password errati.","Zu viele Fehlversuche – bitte {0} Sekunden warten.":"Troppi tentativi falliti – attendere {0} secondi.","Es ist noch kein Admin-Konto eingerichtet.":"Non è ancora stato configurato un account amministratore.","Auf dem Gerät ausführen:":"Eseguire sul dispositivo:","Unverschlüsselte Verbindung – bitte HTTPS verwenden.":"Connessione non cifrata – usare HTTPS.","Standarddrucker":"Stampanti predefinite","Etikettendrucker (ZPL/SVG)":"Stampante etichette (ZPL/SVG)","Dokumentdrucker (PDF)":"Stampante documenti (PDF)","Etikettendrucker":"Stampante etichette","Dokumentdrucker":"Stampante documenti","Dienst":"Servizio","Autostart":"Avvio automatico","nicht eingerichtet":"non configurato","API-Adresse":"Indirizzo API","(für das Befundportal; nimmt auch https an)":"(per il portale; accetta anche https)","Heute gedruckt":"Stampato oggi","{0} Etiketten/Seiten":"{0} etichette/pagine","PDF→ZPL / SVG":"PDF→ZPL / SVG","Mitschnitt":"Registrazione","60 Min. starten":"Avvia per 60 min","Stoppen":"Ferma","bis {0}":"fino alle {0}","Protokolliert alle Anfragen an die Druck-API (ohne Patientendaten)":"Registra tutte le richieste all'API di stampa (senza dati dei pazienti)","Mitschnitt läuft – jetzt im Befundportal drucken, Ergebnis unten im Log":"Registrazione in corso – stampare ora dal portale, risultato nel log sotto","Mitschnitt beendet":"Registrazione terminata","Speicher":"Memoria","Warteschlange":"Coda","Alle jetzt senden":"Invia tutti ora","Alle löschen":"Elimina tutti","Alle wartenden Aufträge löschen?":"Eliminare tutti i lavori in attesa?","Drucker nicht erreichbar – LinPrint sendet automatisch erneut. Aufträge älter als {0} Min. werden verworfen. Inhalte liegen nur im Arbeitsspeicher.":"Stampante non raggiungibile – LinPrint reinvia automaticamente. I lavori più vecchi di {0} min vengono scartati. I contenuti restano solo in memoria.","Seit":"Da","Jetzt senden":"Invia ora","Umleiten an…":"Reindirizza a…","{0} Versuch(e)":"{0} tentativo/i","Wird sofort erneut gesendet":"Verrà reinviato subito","Auftrag gelöscht":"Lavoro eliminato","{0} Auftrag/Aufträge gelöscht":"{0} lavoro/i eliminato/i","Umgeleitet an {0}":"Reindirizzato a {0}","Zebra- und Etikettendrucker":"Stampanti Zebra ed etichette","Standard Etikett":"Etichetta predefinita","Standard Dokument":"Documento predefinito","Verwalten":"Gestisci","Testetikett":"Etichetta di prova","Testseite":"Pagina di prova","als Etikett":"per etichette","als Dokument":"per documenti","Bereit":"Pronta","✓ Bereit":"✓ Pronta","Erreichbar":"Raggiungibile","erreichbar":"raggiungibile","Nicht erreichbar":"Non raggiungibile","Verbunden":"Collegata","Nicht verbunden":"Non collegata","Papier leer":"Carta esaurita","Druckkopf offen":"Testina aperta","Farbband leer":"Nastro esaurito","Pausiert":"In pausa","Puffer voll":"Buffer pieno","Druckkopf zu heiss":"Testina troppo calda","Druckkopf zu kalt":"Testina troppo fredda","Druckt":"In stampa","Deaktiviert":"Disattivata","unverändert":"invariato","Noch kein Drucker eingerichtet – unten „Suchen“ klicken.":"Nessuna stampante configurata – fare clic su «Cerca» qui sotto.","Drucker entfernen? {0}":"Rimuovere la stampante? {0}","Gesendet: {0}":"Inviato: {0}","In der Warteschlange: {0}":"In coda: {0}","Zebra verwalten: {0}":"Gestisci Zebra: {0}","Verbinde mit dem Drucker…":"Connessione alla stampante…","Verbinde…":"Connessione…","Drucker nicht erreichbar: {0}":"Stampante non raggiungibile: {0}","Status nicht verfügbar":"Stato non disponibile","Modell":"Modello","Firmware":"Firmware","Auflösung":"Risoluzione","Gerätename":"Nome dispositivo","Seriennummer":"Numero di serie","Druckdichte (0–30)":"Densità di stampa (0–30)","Geschwindigkeit (ips)":"Velocità (ips)","Druckverfahren":"Metodo di stampa","Medienerkennung":"Rilevamento supporto","Druckbreite (Punkte)":"Larghezza di stampa (punti)","Etikettenlänge (Punkte)":"Lunghezza etichetta (punti)","Gedruckte Länge":"Lunghezza stampata","Aktionen":"Azioni","Kalibrieren":"Calibra","Vorschub":"Avanzamento","Konfig-Etikett":"Etichetta config.","Pause":"Pausa","Fortsetzen":"Riprendi","Aufträge löschen":"Annulla lavori","Neustart":"Riavvia","Einstellungen":"Impostazioni","Thermodirekt":"Termico diretto","Thermotransfer":"Trasferimento termico","Medium":"Supporto","Etiketten mit Lücke":"Etichette con spazio","Schwarze Markierung":"Tacca nera","Endlos":"Continuo","Im Drucker speichern":"Salva nella stampante","ZPL-/SGD-Konsole":"Console ZPL/SGD","Befehl gesendet":"Comando inviato","Einstellungen gespeichert":"Impostazioni salvate","(keine Antwort)":"(nessuna risposta)","Drucker suchen":"Cerca stampanti","Netzwerk(e)":"Rete/i","automatisch: {0}":"automatico: {0}","Suchen (Netzwerk + USB)":"Cerca (rete + USB)","Einzelne IP prüfen":"Verifica singolo IP","Manuell hinzufügen…":"Aggiungi manualmente…","Suche läuft in {0} und an USB …":"Ricerca in {0} e su USB …","{0} Gerät(e) gefunden.":"{0} dispositivo/i trovato/i.","Gefunden über":"Trovato tramite","Netzwerk-Scan":"Scansione rete","eingerichtet: {0}":"configurata: {0}","Zebra/Etikett":"Zebra/etichetta","Hinzufügen…":"Aggiungi…","Ergebnis für {0}:":"Risultato per {0}:","{0}: keine Druckerports erreichbar":"{0}: nessuna porta stampante raggiungibile","Drucker hinzufügen":"Aggiungi stampante","Drucker manuell hinzufügen":"Aggiungi stampante manualmente","Hinzufügen: {0}":"Aggiungi: {0}","Zebra / direkt (empfohlen)":"Zebra / diretta (consigliato)","CUPS-Warteschlange":"Coda CUPS","IP-Adresse":"Indirizzo IP","Verbindung testen":"Verifica connessione","USB-Gerät":"Dispositivo USB","Druckersprache":"Linguaggio stampante","ZPL (Zebra) – PDF/SVG werden umgewandelt":"ZPL (Zebra) – PDF/SVG vengono convertiti","Unverändert senden":"Invia invariato","automatisch erkennen":"rileva automaticamente","Geräte-URI":"URI dispositivo","Treiber":"Driver","Treiber suchen, z.B. Brother":"Cerca driver, ad es. Brother","Beschreibung":"Descrizione","Standort":"Posizione","Als Standard verwenden":"Usa come predefinita","Driverless (IPP Everywhere / AirPrint) – empfohlen":"Senza driver (IPP Everywhere / AirPrint) – consigliato","Raw – Daten unverändert":"Raw – dati invariati","Für Zebra-Drucker (ZD410, ZD411, ZD421, …). Die Auflösung wird automatisch vom Drucker gelesen.":"Per stampanti Zebra (ZD410, ZD411, ZD421, …). La risoluzione viene letta automaticamente dalla stampante.","Für Büro-/Dokumentdrucker. „Driverless“ passt für die meisten neueren Geräte.":"Per stampanti da ufficio/documenti. «Senza driver» va bene per la maggior parte dei dispositivi recenti.","Bitte IP-Adresse eingeben":"Inserire un indirizzo IP","✓ erreichbar":"✓ raggiungibile","Ports {0}":"Porte {0}","✗ Port {0} auf {1} nicht erreichbar":"✗ Porta {0} su {1} non raggiungibile","– IP, Kabel, Drucker eingeschaltet?":"– IP, cavo, stampante accesa?","kein USB-Drucker gefunden":"nessuna stampante USB trovata","Kein Gerät unter /dev/usb/lp*. Drucker eingeschaltet und per USB verbunden?":"Nessun dispositivo in /dev/usb/lp*. Stampante accesa e collegata via USB?","unbekannt":"sconosciuto","Wird eingerichtet…":"Configurazione…","Hinzugefügt ({0} dpi)":"Aggiunta ({0} dpi)","Angelegt als {0}":"Creata come {0}","{0} Treiber gefunden":"{0} driver trovati","Etikett prüfen & drucken":"Verifica e stampa etichetta","PDF oder SVG (z.B. eine Vorlage aus dem Befundportal) wählen: Die Vorschau zeigt genau das Bild, das nach der Umwandlung an den Zebra geht – in dessen Auflösung, ohne Papier zu verbrauchen.":"Scegliere un PDF o SVG (ad es. un modello del portale): l'anteprima mostra esattamente l'immagine inviata alla Zebra dopo la conversione – nella sua risoluzione, senza consumare carta.","Datei (PDF/SVG)":"File (PDF/SVG)","Bitte eine PDF- oder SVG-Datei wählen":"Scegliere un file PDF o SVG","Bitte eine Datei wählen":"Scegliere un file","Seite {0}: {1} Punkte · {2} mm · {3} dpi":"Pagina {0}: {1} punti · {2} mm · {3} dpi","Seite {0}: {1} Punkte · {2} mm":"Pagina {0}: {1} punti · {2} mm","So geht es an {0} ({1} dpi). Weiss = nicht gedruckt.":"Ecco cosa viene inviato a {0} ({1} dpi). Bianco = non stampato.","Vorschau des Auftrags":"Anteprima del lavoro","Büro-/Dokumentdrucker (CUPS)":"Stampanti da ufficio/documenti (CUPS)","CUPS ist nicht installiert (nur für Büro-/Dokumentdrucker nötig:":"CUPS non è installato (necessario solo per stampanti da ufficio/documenti:","Keine CUPS-Drucker.":"Nessuna stampante CUPS.","Arbeitsplätze":"Postazioni","Arbeitsplatz":"Postazione","Arbeitsplatz hinzufügen…":"Aggiungi postazione…","Arbeitsplatz hinzufügen":"Aggiungi postazione","Arbeitsplatz bearbeiten":"Modifica postazione","Jeder PC druckt auf „seinen“ Drucker – erkannt an der IP-Adresse. Gilt, wenn das Befundportal keinen oder einen unbekannten Drucker schickt; mit „immer“ auch dann, wenn ein anderer Drucker angefragt wird. Dein PC:":"Ogni PC stampa sulla «sua» stampante – riconosciuto dall'indirizzo IP. Vale quando il portale non indica nessuna stampante o una sconosciuta; con «sempre» anche quando viene richiesta un'altra stampante. Il tuo PC:","Regel":"Regola","wenn nichts angegeben":"se non specificato","Noch keine Arbeitsplätze – alle PCs drucken auf die Standarddrucker.":"Nessuna postazione – tutti i PC stampano sulle stampanti predefinite.","Zuletzt gesehene PCs":"PC visti di recente","PC (IP)":"PC (IP)","Zuletzt":"Ultimo accesso","{0} · {1} Anfragen":"{0} · {1} richieste","nicht zugeordnet":"non assegnato","Zuordnen…":"Assegna…","Seit dem Start hat noch kein PC gedruckt.":"Nessun PC ha stampato dall'avvio.","Unbekannter Druckername → Drucker des Arbeitsplatzes bzw. Standarddrucker verwenden (statt Fehlermeldung)":"Nome stampante sconosciuto → usa la stampante della postazione o quella predefinita (invece di un errore)","IP-Adresse, Netz oder Hostname":"Indirizzo IP, rete o nome host","immer diese Drucker verwenden (auch wenn das Befundportal einen anderen Drucker schickt)":"usa sempre queste stampanti (anche se il portale ne indica un'altra)","Netz-Schreibweise für mehrere PCs:":"Notazione di rete per più PC:",". Die genauere Angabe gewinnt (einzelne IP vor Netz).":". Vince l'indicazione più precisa (IP singolo prima della rete).","z.B. Empfang":"ad es. Ricezione","Arbeitsplatz gespeichert":"Postazione salvata","Arbeitsplatz entfernen?":"Rimuovere la postazione?","Arbeitsplatz {0}":"Postazione {0}","'{0}' unbekannt → {1}":"'{0}' sconosciuta → {1}","Statistik":"Statistiche","Heute":"Oggi","7 Tage":"7 giorni","30 Tage":"30 giorni","Gesamt":"Totale","Verlauf":"Andamento","letzte 14 Tage":"ultimi 14 giorni","Zähler (Zebra)":"Contatori (Zebra)","Druckkopf:":"Testina:","seit Reinigung {0} · gesamt {1} · {2} Etiketten":"dalla pulizia {0} · totale {1} · {2} etichette","seit Reinigung {0} · gesamt {1}":"dalla pulizia {0} · totale {1}","Reinigung erfasst":"Pulizia eseguita","Neuer Druckkopf":"Nuova testina","Noch keine Etiketten gedruckt.":"Nessuna etichetta stampata finora.","Zähler zurückgesetzt":"Contatore azzerato","Druckkopf-Zähler auf 0 setzen? (nur nach dem Einbau eines neuen Druckkopfs)":"Azzerare il contatore della testina? (solo dopo il montaggio di una nuova testina)","Zähler „seit Reinigung“ auf 0 setzen?":"Azzerare il contatore «dalla pulizia»?","Letzte Druckaufträge":"Ultimi lavori di stampa","Noch keine Aufträge.":"Nessun lavoro finora.","gedruckt":"stampato","wartet":"in attesa","verworfen":"scartato","gelöscht":"eliminato","läuft":"in corso","gesendet ({0})":"inviato ({0})","Erneut drucken…":"Ristampa…","auf {0}":"su {0}","Erneut gesendet an {0}":"Reinviato a {0}","An {0} gesendet ({1} Bytes)":"Inviato a {0} ({1} byte)","An {0} gesendet ({1} Bytes) – Drucker meldet: {2}, druckt nach dem Beheben":"Inviato a {0} ({1} byte) – la stampante segnala: {2}, stampa dopo la risoluzione","{0} nicht erreichbar ({1})":"{0} non raggiungibile ({1})","{0} – wartet in der Warteschlange (max. {1} Min.)":"{0} – in coda (max. {1} min)","wartet hinter älteren Aufträgen für diesen Drucker":"in attesa dietro lavori più vecchi per questa stampante","aus der Warteschlange gedruckt – {0}":"stampato dalla coda – {0}","nachgedruckt nach {0} Fehlversuch(en) – {1}":"stampato dopo {0} tentativo/i fallito/i – {1}","verworfen: Drucker war {0} Min. nicht erreichbar":"scartato: stampante non raggiungibile per {0} min","aus der Warteschlange gelöscht":"eliminato dalla coda","Warteschlange geleert":"coda svuotata","Drucker meldet: {0}":"la stampante segnala: {0}","Drucker meldet: {0} – wartet in der Warteschlange (max. {1} Min.)":"la stampante segnala: {0} – in coda (max. {1} min)","Sicherheit & Druckverhalten":"Sicurezza e comportamento di stampa","Druck-API nur für diese PCs/Netze (leer = alle)":"API di stampa solo per questi PC/reti (vuoto = tutti)","z.B. 192.168.1.0/24, empfang-pc":"ad es. 192.168.1.0/24, pc-ricezione","Andere Geräte erhalten „403“. Die Weboberfläche ist davon nicht betroffen.":"Gli altri dispositivi ricevono «403». L'interfaccia web non è interessata.","Derzeit darf jedes Gerät im Netz drucken.":"Attualmente ogni dispositivo in rete può stampare.","(API-Token aktiv)":"(token API attivo)","Empfohlen: Praxisnetz eintragen, z.B.":"Consigliato: inserire la rete dello studio, ad es.","Nur HTTPS (HTTP-Ports schliessen)":"Solo HTTPS (chiudi porte HTTP)","Zebra-Status vor jedem Druck prüfen (Papier leer, Deckel offen … im Auftrag vermerken)":"Verifica lo stato della Zebra prima di ogni stampa (annota carta esaurita, testina aperta … nel lavoro)","Bei Papier leer / Deckel offen Aufträge in LinPrint zurückhalten (umleitbar) statt im Drucker warten lassen":"Con carta esaurita / testina aperta, trattieni i lavori in LinPrint (reindirizzabili) invece di farli attendere nella stampante","„Erneut drucken“: Inhalte so lange im Arbeitsspeicher halten (Minuten, 0 = aus)":"«Ristampa»: conserva i contenuti in memoria per (minuti, 0 = disattivato)","Dienst startet neu…":"Il servizio si riavvia…","HTTP-Ports wieder öffnen? Der Dienst startet kurz neu.":"Riaprire le porte HTTP? Il servizio si riavvia brevemente.","Benachrichtigungen":"Notifiche","Test senden":"Invia test","Meldung an den IT-Support, wenn ein Drucker länger gestört ist, Aufträge verworfen wurden oder der Pi neu gestartet hat. Ohne Patientendaten.":"Avvisa il supporto IT quando una stampante ha un guasto prolungato, dei lavori sono stati scartati o il Pi si è riavviato. Senza dati dei pazienti.","Webhook (Teams, Slack, Discord, ntfy …)":"Webhook (Teams, Slack, Discord, ntfy …)","E-Mail an":"E-mail a","Absender":"Mittente","SMTP-Server":"Server SMTP","SMTP-Benutzer":"Utente SMTP","SMTP-Passwort":"Password SMTP","(gespeichert – leer lassen)":"(salvata – lasciare vuoto)","Melden nach (Minuten)":"Notifica dopo (minuti)","Meldung bei Neustart":"Notifica al riavvio","Zuletzt gesendet":"Ultimi invii","Testmeldung gesendet":"Messaggio di prova inviato","Testmeldung":"Messaggio di prova","Störung: {0}":"Guasto: {0}","Wieder bereit: {0}":"Di nuovo pronta: {0}","Auftrag verworfen: {0}":"Lavoro scartato: {0}","Dienst gestartet":"Servizio avviato","Sicherung":"Backup","Einstellungen, Drucker, Arbeitsplätze, Statistik und HTTPS-Zertifikat als eine Datei – für Hardwaretausch oder einen neuen Pi. Druckinhalte sind nie enthalten.":"Impostazioni, stampanti, postazioni, statistiche e certificato HTTPS in un unico file – per la sostituzione dell'hardware o un nuovo Pi. I contenuti di stampa non sono mai inclusi.","Passwort (optional, verschlüsselt die Datei)":"Password (facoltativa, cifra il file)","Sicherung herunterladen":"Scarica backup","Wiederherstellen":"Ripristina","Sicherungsdatei":"File di backup","Bitte eine Sicherungsdatei wählen":"Scegliere un file di backup","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt. Fortfahren?":"Tutte le impostazioni, stampanti e postazioni attuali saranno sostituite dal backup. Continuare?","Sicherung heruntergeladen":"Backup scaricato","Sicherung heruntergeladen (verschlüsselt)":"Backup scaricato (cifrato)","Sicherung heruntergeladen – enthält Passwort-Hash und HTTPS-Schlüssel, sicher aufbewahren":"Backup scaricato – contiene l'hash della password e la chiave HTTPS, conservarlo al sicuro","Update":"Aggiornamento","Jetzt prüfen":"Verifica ora","prüfe GitHub…":"verifica di GitHub…","Updates sind aus. Auf dem Gerät einmalig das GitHub-Repository eintragen:":"Gli aggiornamenti sono disattivati. Inserire una volta il repository GitHub sul dispositivo:","Installiert":"Installata","Neueste":"Più recente","Repository":"Repository","Geprüft":"Verificato","noch nie":"mai","Version {0} ist verfügbar.":"La versione {0} è disponibile.","Änderungen":"Modifiche","Jetzt aktualisieren":"Aggiorna ora","LinPrint ist aktuell.":"LinPrint è aggiornato.","Auf GitHub ist noch kein Release veröffentlicht – die installierte Version ist aktuell.":"Su GitHub non è ancora stata pubblicata alcuna release – la versione installata è aggiornata.","Wird installiert…":"Installazione…","Update installieren? Der Druckdienst ist dabei einige Sekunden nicht erreichbar.":"Installare l'aggiornamento? Il servizio di stampa non sarà disponibile per alcuni secondi.","Ansicht: Einfach":"Vista: semplice","Ansicht: Erweitert":"Vista: avanzata","Einfache oder erweiterte Ansicht":"Vista semplice o avanzata","Alles in Ordnung.":"Tutto in ordine.","Neue Etikettenrolle einlegen und die Klappe schliessen. Wartende Etiketten druckt der Drucker danach selbst.":"Inserire un nuovo rotolo di etichette e chiudere il coperchio. La stampante stamperà poi da sola le etichette in attesa.","Klappe des Druckers schliessen.":"Chiudere il coperchio della stampante.","Neues Farbband einlegen.":"Inserire un nuovo nastro.","Der Drucker ist pausiert – „Fortsetzen“ drücken.":"La stampante è in pausa – premere «Riprendi».","Drucker eingeschaltet? Netzwerk- bzw. USB-Kabel prüfen. Aufträge warten so lange in der Warteschlange.":"La stampante è accesa? Controllare il cavo di rete o USB. Nel frattempo i lavori attendono in coda.","Der Drucker meldet eine Störung – Klappe, Etikettenrolle und Farbband prüfen.":"La stampante segnala un guasto – controllare coperchio, rotolo di etichette e nastro.","Noch kein Drucker eingerichtet – oben auf „Ansicht“ klicken (erweiterte Ansicht) und unter „Drucker suchen“ hinzufügen.":"Nessuna stampante configurata – fare clic su «Vista» in alto (vista avanzata) e aggiungerla in «Cerca stampanti».","Kalibrierung gestartet – der Drucker schiebt kurz Etiketten vor":"Calibrazione avviata – la stampante fa avanzare brevemente alcune etichette","Fortgesetzt":"Ripreso","Logs":"Log","Systemlog":"Log di sistema","Alle":"Tutti","Admin":"Admin","Druckaufträge und Admin-Änderungen (letzte 100) – nur Metadaten, nie Druckinhalte oder Passwörter.":"Lavori di stampa e modifiche admin (ultimi 100) – solo metadati, mai contenuti di stampa o password.","Benutzer":"Utente","Bereich":"Ambito","Aktion":"Azione","Details":"Dettagli","OK":"OK","Noch keine Einträge.":"Nessuna voce finora.","Druckauftrag":"Lavoro di stampa","Konto geändert":"Account modificato","Drucker angelegt":"Stampante creata","Drucker entfernt":"Stampante rimossa","Drucker geändert":"Stampante modificata","Arbeitsplatz entfernt":"Postazione rimossa","Einstellung geändert":"Impostazione modificata","Sicherung erstellt":"Backup creato","Sicherung wiederhergestellt":"Backup ripristinato","Update installiert":"Aggiornamento installato","Diagnose":"Diagnostica","Log":"Log","Python":"Python","Konfiguration":"Configurazione","Hardware":"Hardware","CPU-Temperatur":"Temperatura CPU","Installationsordner":"Cartella di installazione","Zugriff Druck-API":"Accesso API di stampa","nur {0}":"solo {0}","mit API-Token":"con token API","Login Weboberfläche":"Accesso interfaccia web","Benutzer '{0}'":"Utente '{0}'","Dateirechte":"Permessi dei file","in Ordnung":"in ordine","USB-Zugriff (Gruppe lp)":"Accesso USB (gruppo lp)","Dienst-Benutzer":"Utente del servizio","HTTPS-Zertifikat":"Certificato HTTPS","gültig bis {0} ({1} Tage)":"valido fino al {0} ({1} giorni)","Zertifikat-Adressen":"Indirizzi del certificato","Zertifikate":"Certificati","nicht installiert (nur nötig für Büro-/Dokumentdrucker)":"non installato (necessario solo per stampanti da ufficio/documenti)","Bonjour-Suche":"Ricerca Bonjour","fehlt (Paket avahi-utils)":"mancante (pacchetto avahi-utils)","Drucker {0}":"Stampante {0}","nicht gesetzt":"non impostato","gestoppt":"fermato","fehlgeschlagen":"non riuscito","Port {0} (API HTTP)":"Porta {0} (API HTTP)","Port {0} (API HTTPS)":"Porta {0} (API HTTPS)","Port {0} (Web HTTP)":"Porta {0} (Web HTTP)","Port {0} (Web HTTPS)":"Porta {0} (Web HTTPS)","nicht erreichbar":"non raggiungibile","Datenträger":"Supporto di memoria","SD-Karte, Schutz aktiv":"Scheda SD, protezione attiva","SSD/Festplatte":"SSD/disco rigido","Admin-Konto":"Account amministratore","Aktuelles Passwort":"Password attuale","Neues Passwort":"Nuova password","Wiederholen":"Ripeti","Passwort anzeigen":"Mostra password","Mindestens 8 Zeichen. Nach dem Ändern werden alle anderen Anmeldungen beendet.":"Almeno 8 caratteri. Dopo la modifica tutte le altre sessioni vengono chiuse.","Passwort vergessen? Auf dem Gerät:":"Password dimenticata? Sul dispositivo:","Konto gespeichert":"Account salvato","Stärke: {0}":"Robustezza: {0}","zu kurz":"troppo corta","schwach":"debole","mittel":"media","gut":"buona","stark":"forte","sehr stark":"molto forte","Wiederholung stimmt nicht überein":"la ripetizione non corrisponde","Aktuelles Passwort ist falsch":"La password attuale è errata","Die neuen Passwörter stimmen nicht überein":"Le nuove password non corrispondono","Es läuft bereits eine Suche":"È già in corso una ricerca","Mindestens einen Drucker wählen":"Scegliere almeno una stampante","Name des Arbeitsplatzes fehlt oder ist zu lang":"Nome postazione mancante o troppo lungo","IP-Adresse, Netz oder Hostname fehlt":"Indirizzo IP, rete o nome host mancante","Auftrag nicht mehr verfügbar (Inhalte werden nur kurz im Arbeitsspeicher gehalten)":"Lavoro non più disponibile (i contenuti restano in memoria solo per poco)","Vorschau gibt es für PDF und SVG (ZPL wird unverändert gesendet)":"L'anteprima è disponibile per PDF e SVG (lo ZPL viene inviato invariato)","Auftrag nicht (mehr) in der Warteschlange":"Lavoro non più in coda","Warteschlange ist voll":"La coda è piena","HTTPS ist ausgeschaltet – zuerst HTTPS aktivieren":"HTTPS è disattivato – attivare prima HTTPS","Falsches Passwort oder beschädigte Datei":"Password errata o file danneggiato","Leeres Dokument":"Documento vuoto","Unbekanntes Format – erlaubt sind pdf, svg, zpl, raw":"Formato sconosciuto – consentiti: pdf, svg, zpl, raw","Keine gültige LinPrint-Sicherung":"Backup LinPrint non valido","Vereinfacht":"Semplificata","Erweitert":"Avanzata","Navigation":"Navigazione","Konto, Sprache, Darstellung":"Account, lingua, aspetto","Darstellung: grau / dunkel / hell / automatisch":"Aspetto: grigio / scuro / chiaro / automatico","Auf-/zuklappen":"Espandi/comprimi","Meldungen":"Messaggi","Meldungen gesamt":"messaggi in totale","Problem":"problema","Probleme":"problemi","Keine Meldungen – alles in Ordnung.":"Nessun messaggio – tutto in ordine.","Gelöschte Probleme erscheinen wieder, wenn sie erneut auftreten.":"I problemi eliminati ricompaiono se si ripresentano.","Öffnen":"Apri","Infos":"Info","Ein":"Attivo","Aus":"Disattivo","An":"Attivo","automatisch":"automatico","– automatisch –":"– automatico –","fest":"fisso","frei":"libero","von":"di","vorher":"prima","geändert":"modificato","ignoriert":"ignorato","aktuell":"aggiornato","verfügbar":"disponibile","Tage":"giorni","Std.":"h","Kopieren":"Copia","Kopiert":"Copiato","Feld leeren":"Svuota campo","Aktualisieren":"Aggiorna","Exportieren":"Esporta","Ändern":"Modifica","Anleitung":"Istruzioni","Einrichten…":"Configura…","Einschalten…":"Attiva…","Ausschalten":"Disattiva","Speichern …":"Salva …","Übernehmen …":"Applica …","Verwerfen":"Scarta","Bestätigen":"Conferma","Übernommen":"Applicato","ausstehend":"in sospeso","Keine Änderung":"Nessuna modifica","Änderung bestätigen":"Conferma la modifica","Änderungen bestätigen":"Conferma le modifiche","1 Änderung":"1 modifica","{0} Änderungen":"{0} modifiche","{0} Änderung(en) übernommen":"{0} modifica/e applicata/e","Zum Bestätigen „{0}“ eintippen":"Digitare «{0}» per confermare","Kein Treffer.":"Nessun risultato.","Seite öffnen":"Apri pagina","Seite neu laden":"Ricarica la pagina","LinPrint wurde aktualisiert":"LinPrint è stato aggiornato","Das ist neu":"Novità","Grösse":"Dimensione","Programm":"Programma","Diese Seite zeigt noch die alte Version. Bitte neu laden.":"Questa pagina mostra ancora la versione precedente. Ricaricare.","Navigation links: ein Klick zeigt genau diese Seite · Glocke mit allen Meldungen · Statusseite als Startseite":"Navigazione a sinistra: un clic mostra esattamente quella pagina · campanella con tutti i messaggi · pagina di stato come pagina iniziale","Neue Seite „Funktionen“: alle Schalter an einem Ort – jede Änderung mit Bestätigungsfenster":"Nuova pagina «Funzioni»: tutti gli interruttori in un unico posto – ogni modifica con finestra di conferma","Sicherer: Sicherung und Selbsttest bei jedem Update, automatisches Zurückrollen, gehärteter Modus, Sicherheitscheck":"Più sicuro: backup e autotest a ogni aggiornamento, ripristino automatico, modalità protetta, controllo di sicurezza","Eigene Zertifizierungsstelle (gilt nur für dieses Gerät) – Zertifikat einmal verteilen, Erneuerung automatisch":"Autorità di certificazione propria (valida solo per questo dispositivo) – distribuire il certificato una volta, rinnovo automatico","Büro-/Dokumentdrucker (HP, Brother) per Schalter, CUPS aus dem Browser installierbar":"Stampanti da ufficio/documenti (HP, Brother) tramite interruttore, CUPS installabile dal browser","PCs werden an MAC/Rechnername erkannt – Arbeitsplatz folgt dem PC auch bei neuer IP":"I PC sono riconosciuti tramite MAC/nome computer – la postazione segue il PC anche con un nuovo IP","Überwachung: NinjaOne, Action1, Checkmk, Uptime Kuma · Support-Ticket per E-Mail":"Monitoraggio: NinjaOne, Action1, Checkmk, Uptime Kuma · ticket di assistenza via e-mail","IP-Adresse im Browser oder per Datei auf der SD-Karte ändern – mit automatischer Rückkehr":"Modificare l’indirizzo IP nel browser o tramite un file sulla scheda SD – con ripristino automatico","Grau-Modus, „Vereinfacht | Erweitert“, Info-Seite, Web-Konsole „>_“, Neustart-Funktion":"Modalità grigia, «Semplificata | Avanzata», pagina info, console web «>_», funzione di riavvio","Nachdrucken bei Druckerausfall ist jetzt standardmässig aus":"La ristampa dopo un guasto della stampante è ora disattivata per impostazione predefinita","Funktionen":"Funzioni","Was auf diesem Gerät aktiv ist. Änderungen werden gesammelt und gemeinsam bestätigt.":"Cosa è attivo su questo dispositivo. Le modifiche vengono raccolte e confermate insieme.","Oberfläche":"Interfaccia","Daten & Updates":"Dati e aggiornamenti","Überwachung":"Monitoraggio","Weboberfläche":"Interfaccia web","Aus = nur noch per Shell bedienbar (Headless)":"Disattivo = utilizzabile solo tramite shell (headless)","Statusseite ohne Login":"Pagina di stato senza login","Startseite mit Ampel und Support-Kontakt":"Pagina iniziale con semaforo e contatto dell’assistenza","Aktionen auf der Statusseite":"Azioni nella pagina di stato","Testetikett und „Fortsetzen“ ohne Anmeldung":"Etichetta di prova e «Riprendi» senza login","Web-Konsole":"Console web","„>_“ oben rechts – nur LinPrint-Befehle, Passwort beim Öffnen":"«>_» in alto a destra – solo comandi LinPrint, password all’apertura","„Nochmals drucken“":"«Stampa di nuovo»","Letzte Aufträge 10 Min. im Arbeitsspeicher":"Ultimi lavori in memoria per 10 min","Nachdrucken, wenn der Drucker wieder erreichbar ist":"Ristampa quando la stampante è di nuovo raggiungibile","Aus = Auftrag schlägt sofort fehl (empfohlen). Ein = wartet höchstens 5 Min.":"Disattivo = il lavoro fallisce subito (consigliato). Attivo = attende al massimo 5 min.","HP, Brother und andere A4-Drucker. Aus = schlanker, nur Etikettendrucker":"HP, Brother e altre stampanti A4. Disattivo = più leggero, solo stampanti di etichette","Druckersuche im Hintergrund":"Ricerca stampanti in background","Nur eigenes Netz, schonend, pausiert beim Drucken":"Solo la propria rete, delicata, in pausa durante la stampa","PC-Erfassung":"Rilevamento PC","MAC und Rechnername für PC-Liste und Statistik":"MAC e nome computer per elenco PC e statistiche","Automatisch nach Updates suchen":"Cerca aggiornamenti automaticamente","Einzige Verbindung zu GitHub":"Unica connessione a GitHub","Status als benutzerdefiniertes Feld (linprintStatus)":"Stato come campo personalizzato (linprintStatus)","Statusdatei für Action1-Skripte (rmm/status.json)":"File di stato per gli script Action1 (rmm/status.json)","Local Check „LinPrint“ mit Messwerten":"Local check «LinPrint» con metriche","/health von aussen erreichbar, optional Push-URL":"/health raggiungibile dall’esterno, URL push facoltativo","Nachdrucken: Aufträge warten höchstens 5 Minuten, ältere werden verworfen.":"Ristampa: i lavori attendono al massimo 5 minuti, quelli più vecchi vengono scartati.","Testetikett und „Fortsetzen“ sind dann ohne Anmeldung möglich.":"Etichetta di prova e «Riprendi» sono poi possibili senza login.","Die Weboberfläche wird eingeschaltet, der Dienst startet kurz neu.":"L’interfaccia web viene attivata, il servizio si riavvia brevemente.","Weboberfläche ausschalten (Headless)":"Disattivare l’interfaccia web (headless)","Danach ist LinPrint nur noch über die Shell bedienbar (SSH oder RMM).":"LinPrint sarà poi utilizzabile solo tramite shell (SSH o RMM).","Auch ausschalten (strikt headless) – empfohlen":"Disattivare anche (strettamente headless) – consigliato","Weiter anzeigen (nur Status)":"Continuare a mostrare (solo stato)","Ports {0} geschlossen · offen bleibt nur die Druck-API {1}":"Porte {0} chiuse · resta aperta solo l’API di stampa {1}","{0} bleibt offen, aber nur für /status · Login und Verwaltung sind weg":"{0} resta aperta, ma solo per /status · login e gestione non sono più disponibili","Einstellungen, Drucker und Daten bleiben erhalten.":"Impostazioni, stampanti e dati vengono mantenuti.","LinPrint druckt weiter. Wieder einschalten per SSH oder RMM:":"LinPrint continua a stampare. Riattivare tramite SSH o RMM:","So schalten Sie sie wieder ein":"Come riattivarla","Weboberfläche ist aus":"L’interfaccia web è disattivata","Zum Bestätigen headless eintippen:":"Digitare headless per confermare:","Läuft weiter":"Continua a funzionare","Notausgang ohne Shell: leere Datei linprint-web-an auf die Boot-Partition legen (SD-Karte oder SSD; am Windows-PC als Laufwerk „bootfs“ sichtbar) und neu starten. Die Datei wird danach automatisch gelöscht.":"Uscita di emergenza senza shell: mettere un file vuoto linprint-web-an sulla partizione di avvio (scheda SD o SSD; visibile come unità «bootfs» su un PC Windows) e riavviare. Il file viene poi eliminato automaticamente.","Anzeige":"Visualizzazione","Logo & Name":"Logo e nome","Support & Hinweis":"Assistenza e avviso","Startseite für Tablet oder Bildschirm am Empfang – zeigt nur Druckername und Zustand.":"Pagina iniziale per tablet o schermo alla reception – mostra solo nome e stato della stampante.","Testetikett und „Fortsetzen“ erlauben":"Consenti etichetta di prova e «Riprendi»","Diese zwei Knöpfe funktionieren dann auf der Statusseite ohne Anmeldung.":"Questi due pulsanti funzionano poi nella pagina di stato senza login.","Erscheint auf der Statusseite (ohne Login) und unter dem Login. Für alle Pis gleich: per RMM mit":"Appare nella pagina di stato (senza login) e sotto il login. Uguale per tutti i Pi: tramite RMM con","verteilen.":"distribuire.","Name des Supports":"Nome dell’assistenza","Erreichbarkeit":"Reperibilità","Mo–Fr 8–17 Uhr":"Lu–ve 8–17","Text Fernwartungs-Knopf":"Testo del pulsante di assistenza remota","Fernwartungs-Link (https://)":"Link di assistenza remota (https://)","Fernwartung starten":"Avvia assistenza remota","Hinweis auf der Statusseite anzeigen":"Mostra avviso nella pagina di stato","Ein = der Hinweis erscheint oben auf der Statusseite (bis zum Enddatum). Ändern nur mit Admin-Anmeldung.":"Attivo = l’avviso appare in cima alla pagina di stato (fino alla data di fine). Modifica solo con login admin.","Mustertext":"Testo di esempio","– Mustertext einfügen –":"– Inserisci testo di esempio –","Mustertext einfügen":"Inserisci testo di esempio","Der bisherige Hinweistext wird ersetzt.":"Il testo dell’avviso attuale verrà sostituito.","Hinweistext":"Testo dell’avviso","Hinweis anzeigen bis (leer = ohne Ende)":"Mostra avviso fino al (vuoto = senza fine)","Bitte zuerst einen Hinweistext eingeben":"Inserire prima un testo di avviso","Entwickler unten auf der Statusseite anzeigen":"Mostra lo sviluppatore in fondo alla pagina di stato","Name der Praxis":"Nome dello studio","Support-Angaben bearbeiten":"Modifica i dati dell’assistenza","Infos kopieren":"Copia info","Über":"Informazioni","Entwickelt von":"Sviluppato da","Zertifikat gültig bis":"Certificato valido fino al","Sicherheit":"Sicurezza","LinPrint ist ein Open-Source-Projekt von Adrian Meier und wurde entwickelt für Arztpraxen: Etiketten und Dokumente aus Praxissoftware, Labor und Befundportal kommen zuverlässig auf Zebra- und Bürodruckern an – schlank auf einem Raspberry Pi, ohne Windows-Druckserver.":"LinPrint è un progetto open source di Adrian Meier, sviluppato per gli studi medici: etichette e documenti dal software dello studio, dal laboratorio e dal portale dei referti arrivano in modo affidabile alle stampanti Zebra e da ufficio – leggero su un Raspberry Pi, senza server di stampa Windows.","© 2026 Adrian Meier · Alle Rechte vorbehalten":"© 2026 Adrian Meier · Tutti i diritti riservati","Update-Kanal":"Canale di aggiornamento","Stabil":"Stabile","Update-Verlauf":"Cronologia aggiornamenti","Sicherungen vor Updates":"Backup prima degli aggiornamenti","Zurückspielen in der Shell:":"Ripristinare nella shell:","Vorher wird automatisch gesichert (Einstellungen + Programm, die letzten 3 bleiben).":"Prima viene fatto automaticamente un backup (impostazioni + programma, si conservano gli ultimi 3).","Der Druckdienst ist einige Sekunden nicht erreichbar.":"Il servizio di stampa non è raggiungibile per alcuni secondi.","Läuft die neue Version nicht, geht LinPrint automatisch auf {0} zurück.":"Se la nuova versione non funziona, LinPrint torna automaticamente alla {0}.","{0} wartende Aufträge gehen beim Neustart verloren.":"{0} lavori in attesa andranno persi al riavvio.","„Nochmals drucken“ ist nach dem Neustart leer ({0} Aufträge).":"«Stampa di nuovo» è vuoto dopo il riavvio ({0} lavori).","„Nochmals drucken“ ist danach leer":"«Stampa di nuovo» sarà poi vuoto","LinPrint neu starten…":"Riavvia LinPrint…","Gerät neu starten…":"Riavvia dispositivo…","Das Gerät ist etwa 1 Minute nicht erreichbar – Drucken geht in dieser Zeit nicht.":"Il dispositivo non è raggiungibile per circa 1 minuto – in questo periodo non è possibile stampare.","Gerät startet neu – Seite lädt automatisch neu":"Il dispositivo si riavvia – la pagina si ricarica automaticamente","Der Dienst startet kurz neu.":"Il servizio si riavvia brevemente.","Drucker entfernen":"Rimuovi stampante","Ist der Standard-Etikettendrucker – Aufträge ohne Druckerangabe schlagen danach fehl, bis ein neuer Standard gewählt ist.":"È la stampante di etichette predefinita – i lavori senza stampante falliranno finché non ne viene scelta una nuova.","Ist der Standard-Dokumentdrucker.":"È la stampante di documenti predefinita.","Wird von Arbeitsplätzen genutzt: {0} – diese drucken danach auf den Standarddrucker.":"Usata dalle postazioni: {0} – queste stamperanno poi sulla stampante predefinita.","{0} wartende Aufträge gehen verloren.":"{0} lavori in attesa andranno persi.","Die CUPS-Warteschlange wird gelöscht.":"La coda CUPS verrà eliminata.","Der Drucker selbst wird nicht verändert – er kann jederzeit wieder hinzugefügt werden.":"La stampante stessa non viene modificata – può essere aggiunta di nuovo in qualsiasi momento.","Etiketten":"Etichette","Seiten":"Pagine","Büro":"Ufficio","Büro-/Dokumentdrucker":"Stampanti da ufficio/documenti","Büro-/Dokumentdrucker hinzufügen…":"Aggiungi stampante da ufficio/documenti…","Im Netz suchen":"Cerca in rete","Noch kein Büro-/Dokumentdrucker. HP und Brother werden bei der Suche als Vorschlag angezeigt.":"Ancora nessuna stampante da ufficio/documenti. HP e Brother vengono proposte nella ricerca.","Büro-/Dokumentdrucker sind ausgeschaltet – LinPrint druckt nur auf Etikettendrucker. CUPS ist installiert.":"Le stampanti da ufficio/documenti sono disattivate – LinPrint stampa solo su stampanti di etichette. CUPS è installato.","Für HP-, Brother- und andere A4-Drucker braucht LinPrint CUPS. Ohne CUPS bleibt LinPrint schlanker – für reine Etikettendrucker ist es nicht nötig.":"Per stampanti HP, Brother e altre A4 LinPrint necessita di CUPS. Senza CUPS LinPrint resta più leggero – non serve per sole stampanti di etichette.","CUPS installieren…":"Installa CUPS…","CUPS installieren":"Installa CUPS","Folgende Pakete werden aus den offiziellen Paketquellen installiert:":"I seguenti pacchetti vengono installati dai repository ufficiali:","Etwa 100–200 MB, je nach Internet 3–15 Minuten. Die Installation läuft im Hintergrund weiter – auch wenn Sie diese Seite schliessen. Drucken auf Etikettendrucker geht währenddessen weiter. Am Ende startet LinPrint kurz neu.":"Circa 100–200 MB, 3–15 minuti a seconda della connessione. L’installazione continua in background – anche chiudendo questa pagina. Nel frattempo la stampa sulle stampanti di etichette continua. Alla fine LinPrint si riavvia brevemente.","Wird vorbereitet":"Preparazione","Paketlisten werden geladen":"Caricamento elenchi pacchetti","Pakete werden heruntergeladen":"Download dei pacchetti","Pakete werden entpackt":"Estrazione dei pacchetti","Pakete werden eingerichtet":"Configurazione dei pacchetti","Fertig – CUPS ist installiert":"Fatto – CUPS è installato","Läuft im Hintergrund weiter – Sie können diese Seite schliessen.":"Continua in background – è possibile chiudere questa pagina.","Installation fehlgeschlagen":"Installazione non riuscita","Auf dem Gerät erneut versuchen:":"Riprovare sul dispositivo:","Fertig – LinPrint startet kurz neu":"Fatto – LinPrint si riavvia brevemente","CUPS ist bereits installiert":"CUPS è già installato","{0} ist ein Büro-/Dokumentdrucker. Dafür braucht LinPrint CUPS – unter Drucker → Büro-/Dokumentdrucker einschalten bzw. installieren.":"{0} è una stampante da ufficio/documenti. LinPrint necessita di CUPS – attivarlo o installarlo in Stampanti → Stampanti da ufficio/documenti.","Büro-/Dokumentdrucker sind ausgeschaltet":"Le stampanti da ufficio/documenti sono disattivate","Büro-Drucker (CUPS) meldet einen Fehler":"La stampante da ufficio (CUPS) segnala un errore","Papier/Etiketten leer":"Carta/etichette esaurite","Klappe offen":"Coperchio aperto","Drucker pausiert":"Stampante in pausa","Drucker nicht erreichbar – eingeschaltet? Kabel?":"Stampante non raggiungibile – accesa? Cavo?","Drucker ist nicht eingerichtet":"La stampante non è configurata","Datei konnte nicht gelesen werden":"Impossibile leggere il file","wartet, bis der Drucker wieder erreichbar ist":"in attesa che la stampante sia di nuovo raggiungibile","Eingeschaltet? Kabel prüfen.":"Accesa? Controllare il cavo.","Neue Rolle einlegen, Klappe schliessen.":"Inserire un nuovo rotolo, chiudere il coperchio.","Klappe schliessen.":"Chiudere il coperchio.","„Fortsetzen“ drücken.":"Premere «Riprendi».","Klappe, Rolle und Farbband prüfen.":"Controllare coperchio, rotolo e nastro.","Danach den Auftrag im Befundportal nochmals drucken.":"Poi stampare di nuovo il lavoro dal portale dei referti.","Befehl an den Drucker":"Comando alla stampante","Druckereinstellungen speichern":"Salva impostazioni stampante","Die Einstellungen werden an {0} gesendet und im Drucker dauerhaft gespeichert.":"Le impostazioni vengono inviate a {0} e salvate in modo permanente nella stampante.","Zähler zurücksetzen":"Azzera contatore","Warteschlange leeren":"Svuota coda","Alle wartenden Aufträge werden gelöscht und nicht gedruckt.":"Tutti i lavori in attesa vengono eliminati e non stampati.","Sicherung wiederherstellen":"Ripristina backup","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt.":"Tutte le impostazioni, stampanti e postazioni attuali verranno sostituite dal backup.","Arbeitsplatz entfernen":"Rimuovi postazione","Zebra-Status vor jedem Druck prüfen":"Controlla lo stato Zebra prima di ogni stampa","Papier leer, Deckel offen … im Auftrag vermerken":"Annotare carta esaurita, coperchio aperto … nel lavoro","Aufträge bei Papier leer / Deckel offen zurückhalten":"Trattenere i lavori con carta esaurita / coperchio aperto","in LinPrint (umleitbar) statt im Drucker warten lassen":"in LinPrint (reindirizzabili) invece di attendere nella stampante","Aufträge zurückhalten":"Trattieni lavori","Unbekannter Druckername → Arbeitsplatz-/Standarddrucker":"Nome stampante sconosciuto → stampante della postazione/predefinita","Unbekannter Druckername → Standarddrucker":"Nome stampante sconosciuto → stampante predefinita","Statt einer Fehlermeldung wird auf den Drucker des Arbeitsplatzes bzw. den Standarddrucker gedruckt.":"Invece di un messaggio di errore, si stampa sulla stampante della postazione o su quella predefinita.","Nur HTTPS":"Solo HTTPS","HTTP-Ports schliessen – Portale müssen https:// verwenden":"Chiudere le porte HTTP – i portali devono usare https://","Druck-API":"API di stampa","Druck-API nur für":"API di stampa solo per","Minuten im Arbeitsspeicher":"Minuti in memoria","„Erneut drucken“":"«Stampa di nuovo»","Benachrichtigungen speichern":"Salva notifiche","Praxis-Stammdaten speichern":"Salva dati dello studio","Strasse Nr., PLZ Ort":"Via n., NPA località","Entität":"Entità","PCs":"PC","Suchen: Name, IP, MAC":"Cerca: nome, IP, MAC","Jeder PC, der druckt, erscheint hier – erkannt an MAC-Adresse, Rechnername oder URL-ID, auch wenn sich die IP ändert. Ein zugeordneter Arbeitsplatz folgt dem PC. Nur Metadaten, keine Inhalte.":"Ogni PC che stampa appare qui – riconosciuto da indirizzo MAC, nome computer o ID URL, anche se l’IP cambia. Una postazione assegnata segue il PC. Solo metadati, nessun contenuto.","PC-Erfassung ist ausgeschaltet – neue PCs erscheinen nicht. Einschalten unter Einstellungen → Funktionen.":"Il rilevamento PC è disattivato – i nuovi PC non compaiono. Attivarlo in Impostazioni → Funzioni.","Noch keine PCs – sie erscheinen nach dem ersten Druck.":"Ancora nessun PC – compaiono dopo la prima stampa.","Klicken zum Umbenennen":"Fare clic per rinominare","Name vergeben":"Assegna nome","Ignorieren":"Ignora","Wieder erfassen":"Rileva di nuovo","Arbeitsplatz zuordnen":"Assegna postazione","Der PC druckt dann auf die Drucker dieses Arbeitsplatzes – auch wenn sich seine IP ändert.":"Il PC stampa poi sulle stampanti di questa postazione – anche se il suo IP cambia.","per IP:":"per IP:","Zertifikat verteilen…":"Distribuisci certificato…","Arbeitsplätze / PCs":"Postazioni / PC","IP, Name, Browser, Benutzer":"IP, nome, browser, utente","Zeitraum":"Periodo","1 Jahr":"1 anno","Support-Ticket":"Ticket di assistenza","Für den IT-Support: Ticket per E-Mail an":"Per l’assistenza IT: ticket via e-mail a",". Praxis-Stammdaten und Gerät werden automatisch ergänzt.":". I dati dello studio e il dispositivo vengono aggiunti automaticamente.","Keine Patientendaten eintragen.":"Non inserire dati dei pazienti.","Betreff":"Oggetto","Dringlichkeit":"Urgenza","Normal":"Normale","Hoch – stört den Praxisbetrieb":"Alta – disturba l’attività dello studio","Dringend – Drucken geht nicht":"Urgente – la stampa non funziona","Was ist passiert?":"Cosa è successo?","Seit wann, welcher Drucker/PC, was wurde schon versucht?":"Da quando, quale stampante/PC, cosa è già stato provato?","Rückruf an":"Richiamare","Erfasst von":"Registrato da","Name des Supporters":"Nome del tecnico","Geräte-Infos anhängen (Version, Netzwerk, Zertifikat)":"Allega info dispositivo (versione, rete, certificato)","Diagnose anhängen":"Allega diagnostica","Letzte Druckfehler anhängen (nur Zeit, Drucker, Fehler)":"Allega gli ultimi errori di stampa (solo ora, stampante, errore)","Vorschau & senden …":"Anteprima e invio …","Im E-Mail-Programm öffnen":"Apri nel programma e-mail","Ticket senden":"Invia ticket","Ticket gesendet":"Ticket inviato","Kein E-Mail-Server":"Nessun server e-mail","Für das direkte Senden fehlt der SMTP-Server (Einstellungen → Benachrichtigungen). Ticket stattdessen im E-Mail-Programm öffnen?":"Manca il server SMTP per l’invio diretto (Impostazioni → Notifiche). Aprire invece il ticket nel programma e-mail?","– keine Adresse (Statusseite → E-Mail des Supports) –":"– nessun indirizzo (pagina di stato → e-mail dell’assistenza) –","Sicherheitscheck":"Controllo di sicurezza","Gehärteter Modus":"Modalità protetta","Nur HTTPS, Web-Konsole aus, keine Aktionen ohne Login, Druck-API nur aus dem Praxisnetz.":"Solo HTTPS, console web disattivata, nessuna azione senza login, API di stampa solo dalla rete dello studio.","{0} von {1} Punkten sicher eingestellt":"{0} punti su {1} impostati in modo sicuro","Admin-Konto mit Passwort":"Account admin con password","Druck-API nur für das Praxisnetz":"API di stampa solo per la rete dello studio","Aktionen auf der Statusseite ohne Login":"Azioni nella pagina di stato senza login","Eigene Zertifizierungsstelle":"Autorità di certificazione propria","Automatische Update-Prüfung":"Controllo aggiornamenti automatico","IP-Adresse kommt per DHCP":"L’indirizzo IP arriva tramite DHCP","Ist reserviert – nicht mehr anzeigen":"È riservato – non mostrare più","DHCP-Hinweis":"Avviso DHCP","Die IP-Adresse dieses Geräts ist im Router fest reserviert. Hinweis nicht mehr anzeigen?":"L’indirizzo IP di questo dispositivo è riservato nel router. Non mostrare più l’avviso?","Alles ist schon sicher eingestellt.":"Tutto è già impostato in modo sicuro.","Die einzelnen Einstellungen bleiben, wie sie sind – nur die Web-Konsole ist wieder möglich.":"Le singole impostazioni restano invariate – solo la console web torna disponibile.","Web-Konsole ist ausgeschaltet":"La console web è disattivata","Überwachung (RMM)":"Monitoraggio (RMM)","Ein/aus unter":"Attiva/disattiva in","(Standard aus). Es werden nur Zähler und Zustände gemeldet – nie Druckinhalte.":"(disattivato per impostazione predefinita). Vengono trasmessi solo contatori e stati – mai contenuti di stampa.","Aktueller Status":"Stato attuale","Agent gefunden":"Agente trovato","Skript:":"Script:","einmalig:":"una volta:","Warnung":"Avviso","Kritisch":"Critico","Uptime Kuma: Push-URL (optional)":"Uptime Kuma: URL push (facoltativo)","NinjaOne: benutzerdefiniertes Feld":"NinjaOne: campo personalizzato","Zertifikat verteilen":"Distribuisci certificato","Zertifikat herunterladen":"Scarica certificato","HTTPS-Zertifikat & Browser":"Certificato HTTPS e browser","Seite für die PCs":"Pagina per i PC","Datei":"File","Fingerabdruck":"Impronta","Ohne Admin (PowerShell)":"Senza admin (PowerShell)","Alle Benutzer (Admin)":"Tutti gli utenti (admin)","Per RMM (PowerShell)":"Tramite RMM (PowerShell)","Eigene Zertifizierungsstelle aktiv – das Stammzertifikat gilt nur für dieses Gerät. Erneuerungen laufen automatisch, die PCs müssen nichts mehr tun.":"Autorità di certificazione propria attiva – il certificato radice vale solo per questo dispositivo. I rinnovi sono automatici, i PC non devono fare più nulla.","Zurzeit selbst signiertes Zertifikat: nach jeder Erneuerung müssen alle PCs neu importieren. Mit der eigenen Zertifizierungsstelle nur noch einmal.":"Attualmente certificato autofirmato: dopo ogni rinnovo tutti i PC devono reimportarlo. Con l’autorità di certificazione propria solo una volta.","Auf eigene Zertifizierungsstelle umstellen…":"Passa all’autorità di certificazione propria…","Zurück auf bisheriges Zertifikat…":"Torna al certificato precedente…","Ein Stammzertifikat wird erstellt, das nur für dieses Gerät gilt (Name Constraints) – es kann keine anderen Webseiten beglaubigen.":"Viene creato un certificato radice valido solo per questo dispositivo (name constraints) – non può certificare altri siti web.","Die PCs tragen das Stammzertifikat EINMAL ein (Seite /zertifikat, RMM oder GPO). Danach erneuert LinPrint selbst.":"I PC installano il certificato radice UNA VOLTA (pagina /zertifikat, RMM o GPO). Poi LinPrint rinnova da solo.","Bis dahin zeigen die Browser eine Zertifikatswarnung – am besten zuerst per RMM/GPO verteilen.":"Fino ad allora i browser mostrano un avviso sul certificato – meglio distribuirlo prima tramite RMM/GPO.","Das bisherige selbst signierte Zertifikat wird wieder verwendet. Der Dienst startet kurz neu.":"Viene riutilizzato il certificato autofirmato precedente. Il servizio si riavvia brevemente.","Browser: Zugriff aufs lokale Netzwerk":"Browser: accesso alla rete locale","Ab Chrome/Edge {0} fragt der Browser beim ersten Druck aus einem Portal im Internet: „Geräte in Ihrem lokalen Netzwerk suchen und eine Verbindung herstellen“. Einmal „Zulassen“ – oder für alle PCs per Richtlinie {1}.":"Da Chrome/Edge {0} il browser chiede alla prima stampa da un portale Internet di «cercare dispositivi nella rete locale e connettersi». Fare clic una volta su «Consenti» – oppure per tutti i PC tramite il criterio {1}.","Portale":"Portali","noch keines erkannt":"nessuno rilevato","Betroffene PCs":"PC interessati","Richtlinie als .reg kopieren":"Copia criterio come .reg","Welche PCs/Browser dem LinPrint-Zertifikat vertrauen (seit Dienststart). „Warnung weggeklickt“ oder „abgelehnt“: Zertifikat auf dem PC importieren – Anleitung in der Konsole:":"Quali PC/browser si fidano del certificato LinPrint (dall’avvio del servizio). «Avviso ignorato» o «rifiutato»: importare il certificato sul PC – istruzioni nella console:","Schnittstelle":"Interfaccia","Gateway":"Gateway","IP-Adresse ändern":"Modifica indirizzo IP","Nach dem Übernehmen ist LinPrint unter der neuen Adresse erreichbar. Dort innerhalb von 2 Minuten „Bestätigen“ klicken – sonst kehrt der Pi automatisch zur alten Einstellung zurück. Am besten die IP zusätzlich im Router reservieren.":"Dopo l’applicazione LinPrint è raggiungibile al nuovo indirizzo. Fare clic su «Conferma» entro 2 minuti – altrimenti il Pi torna automaticamente alla vecchia impostazione. Meglio riservare anche l’IP nel router.","Feste IP":"IP fisso","Automatisch (DHCP)":"Automatico (DHCP)","IP-Adresse / Präfix":"Indirizzo IP / prefisso","DNS (durch Komma getrennt)":"DNS (separati da virgola)","Hostname (optional)":"Nome host (facoltativo)","Ohne Bildschirm: Datei":"Senza schermo: mettere il file","auf die Boot-Partition legen (Vorlage:":"sulla partizione di avvio (modello:","). Shell:":"). Shell:","Bitte IP-Adresse und Gateway eintragen":"Inserire indirizzo IP e gateway","Die Verbindung zu dieser Seite bricht ab.":"La connessione a questa pagina si interromperà.","Neu öffnen:":"Riaprire:","Die neue Adresse vergibt der Router – im Router nachsehen.":"Il router assegna il nuovo indirizzo – verificare nel router.","Dort innerhalb von 2 Minuten „Bestätigen“ klicken":"Fare clic su «Conferma» entro 2 minuti"," – sonst kehrt der Pi zur alten Einstellung zurück.":" – altrimenti il Pi torna alla vecchia impostazione.","Befundportale und PCs, die LinPrint per IP ansprechen, müssen angepasst werden. Das Zertifikat wird beim Bestätigen neu geladen.":"I portali dei referti e i PC che contattano LinPrint tramite IP devono essere adattati. Il certificato viene ricaricato alla conferma.","Wird übernommen – bitte die neue Adresse öffnen":"Applicazione in corso – aprire il nuovo indirizzo","Neue Netzwerkeinstellung":"Nuova impostazione di rete","Rückkehr zur alten Einstellung in {0} s":"Ritorno alla vecchia impostazione tra {0} s","Bestätigt – die neue Einstellung bleibt":"Confermato – la nuova impostazione resta","Die letzte IP-Änderung wurde nicht bestätigt und automatisch zurückgesetzt.":"L’ultima modifica dell’IP non è stata confermata ed è stata annullata automaticamente.","IP-Änderung aus dem Browser geht nur mit NetworkManager (Raspberry Pi OS Bookworm). Bitte in der Shell ändern.":"La modifica dell’IP dal browser richiede NetworkManager (Raspberry Pi OS Bookworm). Modificarla nella shell.","Druckaufträge und Admin-Änderungen – nur Metadaten, nie Druckinhalte oder Passwörter. Zeile anklicken für alle Details.":"Lavori di stampa e modifiche admin – solo metadati, mai contenuti o password. Fare clic su una riga per tutti i dettagli.","Als CSV-Datei exportieren (Excel)":"Esporta come file CSV (Excel)","Ganzes Systemlog als Datei herunterladen":"Scarica l’intero log di sistema come file","Weitere 25 anzeigen":"Mostra altri 25","Alle anzeigen":"Mostra tutti","Nur die letzten 25":"Solo gli ultimi 25","Mehr anzeigen":"Mostra di più","{0} von {1} Einträgen":"{0} voci su {1}","Letzte {0} von {1} Zeilen":"Ultime {0} righe su {1}","LinPrint-Konsole":"Console LinPrint","Passwort zum Öffnen der Konsole:":"Password per aprire la console:","schliesst nach 10 Min. ohne Eingabe":"si chiude dopo 10 min senza input","● verbunden":"● connesso","Minimieren":"Riduci","Maximieren":"Ingrandisci","Ausblenden (mit exit beenden)":"Nascondi (terminare con exit)","„help“ zeigt alle Befehle · „exit“ beendet die Konsole":"«help» mostra tutti i comandi · «exit» chiude la console","↑/↓ Verlauf · Tab ergänzt · clear leert · help zeigt alle Befehle · exit beendet":"↑/↓ cronologia · Tab completa · clear svuota · help mostra i comandi · exit chiude","Befehl":"Comando","Einrichtung":"Configurazione","Das Wichtigste für eine Praxis mit einem Etikettendrucker. Alles Weitere unter „Erweitert“ (oben rechts).":"L’essenziale per uno studio con una stampante di etichette. Tutto il resto in «Avanzata» (in alto a destra).","Erneut prüfen":"Verifica di nuovo","IT-Support Muster AG":"Assistenza IT Esempio SA","z.B. Etikettendrucker Empfang druckt nicht":"ad es. La stampante di etichette della reception non stampa","z.B. Frau Muster (MPA)":"ad es. Sig.ra Esempio (AM)","z.B. Praxis Dr. Muster":"ad es. Studio Dr. Esempio","z.B. Praxis am See":"ad es. Studio del Lago","z.B. Wartung am 20.12. von 12–13 Uhr":"ad es. Manutenzione il 20.12 dalle 12 alle 13","Wartungsarbeiten am TT.MM. von 12:00 bis 13:00 Uhr – Drucken ist in dieser Zeit nicht möglich.":"Manutenzione il GG.MM. dalle 12:00 alle 13:00 – in questo periodo non è possibile stampare.","Heute ab 18:00 Uhr wird LinPrint aktualisiert. Der Druckdienst ist dabei etwa 1 Minute nicht erreichbar.":"LinPrint verrà aggiornato oggi dalle 18:00. Il servizio di stampa non sarà raggiungibile per circa 1 minuto.","Der Etikettendrucker am Empfang ist gestört. Bitte vorübergehend den Drucker im Labor verwenden.":"La stampante di etichette della reception è guasta. Utilizzare temporaneamente la stampante del laboratorio.","Störung im Praxisnetz – der IT-Support ist informiert. Aufträge bitte später nochmals drucken.":"Guasto nella rete dello studio – l’assistenza IT è informata. Ristampare i lavori più tardi.","Neuer Etikettendrucker im Labor in Betrieb. Bei Problemen bitte den IT-Support anrufen.":"Nuova stampante di etichette in funzione in laboratorio. In caso di problemi chiamare l’assistenza IT.","Der IT-Support ist vom TT.MM. bis TT.MM. abwesend. In dringenden Fällen: Telefon 0XX XXX XX XX.":"L’assistenza IT è assente dal GG.MM. al GG.MM. In casi urgenti: telefono 0XX XXX XX XX.","Etikettenrollen gehen zur Neige – bitte rechtzeitig nachbestellen (Lager: Schrank Labor).":"I rotoli di etichette stanno finendo – riordinare per tempo (scorta: armadio del laboratorio).","Wartung":"Manutenzione","Druckerstörung":"Guasto stampante","Netzwerkstörung":"Guasto di rete","Neuer Drucker":"Nuova stampante","Support abwesend":"Assistenza assente","Etiketten nachbestellen":"Riordinare etichette","Hinweis ist ausgeschaltet – einschalten":"L’avviso è disattivato – attivare","Zertifikat & Browser":"Certificato e browser","Standarddrucker & Dienst":"Stampanti predefinite e servizio","Etikett prüfen":"Verifica etichetta","Anleitung (PDF)":"Istruzioni (PDF)"}}""")
# I18N-END
_I18N = {}


def load_i18n(cfg, lang):
    """Sprachdatei laden (mit Zwischenspeicher, neu bei Änderung). Eingebaute Übersetzungen ergänzen fehlende
    Texte – so sind nach einem Update (nur linprint.py wird ersetzt) alle Sprachen vollständig."""
    if lang not in UI_LANGS or lang == "de":
        return {}
    p = os.path.join(cfg.config_dir, "i18n", f"{lang}.json")
    try:
        mt = os.path.getmtime(p)
    except OSError:
        mt = -1
    if _I18N.get(lang, (None,))[0] != mt:
        data = {}
        if mt != -1:
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
        strings = {**I18N_BUILTIN.get(lang, {}), **(data.get("strings") or {})}
        _I18N[lang] = (mt, {**data, "language": lang, "strings": strings})
    return _I18N[lang][1]


def tr(cfg, lang, text):
    """Text übersetzen (genaue Übereinstimmung oder Muster mit {0}); sonst unverändert."""
    strings = load_i18n(cfg, lang).get("strings", {})
    if not strings or not text:
        return text
    if text in strings:
        return strings[text]
    for key, val in strings.items():
        if "{0}" in key:
            rx = "^" + re.sub(r"\\\{(\d)\\\}", r"(.+?)", re.escape(key)) + "$"
            m = re.match(rx, text)
            if m:
                return re.sub(r"\{(\d)\}", lambda g: m.group(int(g.group(1)) + 1), val)
    return text


def check_password(pw, stored):
    try:
        _, salt, _ = stored.split("$")
        return hmac.compare_digest(hash_password(pw, salt), stored)
    except ValueError:
        return False


def set_account(cfg, user, password):
    user = user.strip()
    if not re.match(r"^[A-Za-z0-9_.@-]{2,40}$", user):
        raise ValueError("Benutzername: 2–40 Zeichen, nur Buchstaben, Zahlen und _ . @ -")
    if len(password) < 8:
        raise ValueError("Passwort muss mindestens 8 Zeichen lang sein")
    cfg.set("security", "web_user", user)
    cfg.set("security", "web_password_hash", hash_password(password))
    cfg.set("security", "web_login", "true")
    cfg.save()  # neuer Hash -> alle bestehenden Sessions ungültig


def _session_key(cfg):
    return (cfg.session_secret() + cfg.get("security", "web_password_hash", "")).encode()


def make_session(cfg, user):
    exp = int(time.time() + int(cfg.get("security", "session_hours", "12")) * 3600)
    msg = f"{user}|{exp}"
    sig = hmac.new(_session_key(cfg), msg.encode(), "sha256").hexdigest()
    return base64.urlsafe_b64encode(f"{msg}|{sig}".encode()).decode()


SESSION_ACTIVE = {}  # Signatur der Sitzung -> letzte echte Bedienung (nur im Arbeitsspeicher)
SESSION_LOCK = threading.Lock()


def idle_limit(cfg):
    try:
        return max(0, int(cfg.get("security", "idle_minutes", "15") or 0)) * 60
    except ValueError:
        return 900


def check_session(cfg, token, touch=False):
    """Gültige Sitzung → Benutzername. Abgelaufen oder zu lange ohne Bedienung → None.
    touch=True: echte Bedienung (Klick, Eingabe, Seitenaufruf) – automatische Aktualisierung zählt nicht."""
    try:
        user, exp, sig = base64.urlsafe_b64decode(token.encode()).decode().rsplit("|", 2)
        good = hmac.new(_session_key(cfg), f"{user}|{exp}".encode(), "sha256").hexdigest()
        ok = (hmac.compare_digest(sig, good) and int(exp) > time.time()
              and user == cfg.get("security", "web_user"))
        if not ok:
            return None
        limit, now = idle_limit(cfg), time.time()
        with SESSION_LOCK:
            last = SESSION_ACTIVE.setdefault(sig, now)  # nach Neustart des Dienstes: ab jetzt zählen
            if limit and now - last > limit:
                SESSION_ACTIVE.pop(sig, None)
                return None
            if touch:
                SESSION_ACTIVE[sig] = now
            if len(SESSION_ACTIVE) > 500:
                for k in sorted(SESSION_ACTIVE, key=SESSION_ACTIVE.get)[:100]:
                    SESSION_ACTIVE.pop(k, None)
        return user
    except Exception:
        return None


def session_idle_left(cfg, token):
    """Sekunden bis zur Abmeldung wegen Inaktivität (None = aus)."""
    limit = idle_limit(cfg)
    if not limit:
        return None
    try:
        sig = base64.urlsafe_b64decode(token.encode()).decode().rsplit("|", 2)[2]
    except Exception:
        return None
    with SESSION_LOCK:
        last = SESSION_ACTIVE.get(sig, time.time())
    return max(0, int(limit - (time.time() - last)))


class LoginGuard:
    """Sperrt eine IP nach 5 Fehlversuchen für 5 Minuten."""

    def __init__(self):
        self.lock = threading.Lock()
        self.fails = {}

    def blocked(self, ip):
        with self.lock:
            n, until = self.fails.get(ip, (0, 0))
            return until > time.time() and int(until - time.time()) + 1

    def failed(self, ip):
        with self.lock:
            n, _ = self.fails.get(ip, (0, 0))
            n += 1
            self.fails[ip] = (0, time.time() + 300) if n >= 5 else (n, 0)

    def success(self, ip):
        with self.lock:
            self.fails.pop(ip, None)


GUARD = LoginGuard()


# ==========================================================================
# Druckerverbindungen (Netzwerk / USB) und Zebra
# ==========================================================================

class PrintError(Exception):
    pass


def tcp_reachable(ip, port, timeout=1.5):
    try:
        with socket.create_connection((ip, int(port)), timeout=timeout):
            return True
    except Exception:
        return False


def parse_ieee1284(s):
    d = {}
    for part in s.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip().upper()] = v.strip()
    return {"mfg": d.get("MFG") or d.get("MANUFACTURER", ""), "model": d.get("MDL") or d.get("MODEL", ""),
            "cmd": d.get("CMD") or d.get("COMMAND SET", ""), "serial": d.get("SN") or d.get("SERN", "")}


def usb_device_id(dev):
    """IEEE-1284-Geräte-ID eines /dev/usb/lpX (Hersteller, Modell, Sprache)."""
    import fcntl
    buf = bytearray(1024)
    req = (2 << 30) | (1024 << 16) | (ord("P") << 8) | 1  # LPIOC_GET_DEVICE_ID
    fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, req, buf)
    finally:
        os.close(fd)
    ln = int.from_bytes(buf[:2], "big")
    return parse_ieee1284(bytes(buf[2:ln]).decode("utf-8", "replace"))


def usb_lp_devices():
    out = []
    for dev in sorted(glob.glob("/dev/usb/lp*")):
        try:
            info = usb_device_id(dev)
        except OSError as e:
            info = {"mfg": "", "model": "", "cmd": "", "serial": "", "error": e.strerror}
        info["device"] = dev
        out.append(info)
    return out


def _usb_key(info):
    return f"{info.get('model', '')}|{info.get('serial', '')}"


def resolve_usb(p):
    """Gerätepfad finden – auch wenn sich lp0/lp1 nach dem Umstecken ändert."""
    dev, key = p.get("device", ""), p.get("usb_id", "")
    if not key:
        return dev
    try:
        if os.path.exists(dev) and _usb_key(usb_device_id(dev)) == key:
            return dev
    except OSError:
        if os.path.exists(dev):
            return dev
    for d in usb_lp_devices():
        if _usb_key(d) == key:
            return d["device"]
    return dev


class Link:
    """Bidirektionale Verbindung zu einem RAW-Drucker (TCP 9100 oder USB)."""

    def __init__(self, p, timeout=5.0):
        self.p, self.timeout, self.sock, self.fd = p, timeout, None, None

    def __enter__(self):
        if self.p.get("conn") == "usb":
            dev = resolve_usb(self.p)
            if not dev or not os.path.exists(dev):
                raise PrintError(f"USB-Drucker nicht verbunden ({self.p.get('device')})")
            try:
                self.fd = os.open(dev, os.O_RDWR)
            except OSError as e:
                raise PrintError(f"{dev}: {e.strerror}")
        else:
            try:
                self.sock = socket.create_connection((self.p["ip"], int(self.p.get("port") or 9100)),
                                                     timeout=self.timeout)
            except OSError as e:
                raise PrintError(f"{self.p.get('ip')}:{self.p.get('port', 9100)} nicht erreichbar ({e})")
        return self

    def send(self, data):
        if self.sock:
            self.sock.sendall(data)
        else:
            view = memoryview(data)
            while view:
                view = view[os.write(self.fd, view):]

    def read(self, timeout=2.0, until=None):
        buf, end = b"", time.time() + timeout
        fd = self.sock.fileno() if self.sock else self.fd
        while time.time() < end:
            r, _, _ = select.select([fd], [], [], max(0.0, end - time.time()))
            if not r:
                break
            chunk = self.sock.recv(4096) if self.sock else os.read(self.fd, 4096)
            if not chunk:
                if self.sock:
                    break
                time.sleep(0.05)
                continue
            buf += chunk
            if until and until(buf):
                break
        return buf

    def __exit__(self, *a):
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            self.sock.close()
        if self.fd is not None:
            os.close(self.fd)


PRINTER_LOCKS = collections.defaultdict(threading.Lock)


def _stx_blocks(b):
    return [m.decode("latin-1").strip() for m in re.findall(rb"\x02([^\x03]*)\x03", b)]


DPMM_TO_DPI = {6: 152, 8: 203, 12: 300, 24: 600}


def zebra_info(link):
    """~HI: Modell, Firmware, Auflösung."""
    link.send(b"~HI\r\n")
    blocks = _stx_blocks(link.read(2.5, until=lambda b: b"\x03" in b))
    if not blocks:
        return None
    f = [x.strip() for x in blocks[0].split(",")]
    dpmm = int(f[2]) if len(f) > 2 and f[2].isdigit() else None
    return {"model": f[0], "firmware": f[1] if len(f) > 1 else "",
            "dpi": DPMM_TO_DPI.get(dpmm), "memory": f[3] if len(f) > 3 else ""}


def zebra_status(link):
    """~HS: Papier, Druckkopf, Pause, Farbband, Temperatur."""
    link.send(b"~HS\r\n")
    blocks = _stx_blocks(link.read(2.5, until=lambda b: b.count(b"\x03") >= 3))
    if len(blocks) < 2:
        return None
    s1, s2 = blocks[0].split(","), blocks[1].split(",")

    def flag(lst, i):
        return len(lst) > i and lst[i].strip() == "1"

    st = {"paper_out": flag(s1, 1), "paused": flag(s1, 2), "buffer_full": flag(s1, 5),
          "under_temp": flag(s1, 10), "over_temp": flag(s1, 11),
          "head_open": flag(s2, 2), "ribbon_out": flag(s2, 3),
          "formats_waiting": int(s1[4]) if len(s1) > 4 and s1[4].strip().isdigit() else 0}
    texts = {"head_open": "Druckkopf offen", "paper_out": "Papier leer", "ribbon_out": "Farbband leer",
             "paused": "Pausiert", "buffer_full": "Puffer voll", "over_temp": "Druckkopf zu heiss",
             "under_temp": "Druckkopf zu kalt"}
    st["problems"] = [t for k, t in texts.items() if st[k]]
    return st


ZEBRA_VARS = [
    ("device.friendly_name", "Gerätename"),
    ("device.unique_id", "Seriennummer"),
    ("appl.name", "Firmware"),
    ("print.tone", "Druckdichte (0–30)"),
    ("media.speed", "Geschwindigkeit (ips)"),
    ("ezpl.print_method", "Druckverfahren"),
    ("ezpl.media_type", "Medienerkennung"),
    ("ezpl.print_width", "Druckbreite (Punkte)"),
    ("odometer.total_print_length", "Gedruckte Länge"),
]


def zebra_getvars(link, names):
    """SGD-Variablen lesen (Link-OS-Drucker wie ZD410/ZD411)."""
    link.send(b"".join(f'! U1 getvar "{n}"\r\n'.encode() for n in names))
    raw = link.read(3.0, until=lambda b: b.count(b'"') >= 2 * len(names))
    vals = [v.decode("utf-8", "replace") for v in re.findall(rb'"([^"]*)"', raw)]
    return {n: (vals[i] if i < len(vals) and vals[i] != "?" else "") for i, n in enumerate(names)}


def zebra_details(p):
    """Vollständige Abfrage für die Zebra-Ansicht."""
    with PRINTER_LOCKS[p["name"]]:
        with Link(p, timeout=4) as link:
            info = zebra_info(link) or {}
            status = zebra_status(link)
            sgd = zebra_getvars(link, [n for n, _ in ZEBRA_VARS])
    return {"info": info, "status": status, "vars": [{"key": k, "label": l, "value": sgd.get(k, "")} for k, l in ZEBRA_VARS],
            "reachable": True}


def quick_status(p):
    """Kurzstatus für Listen: (status, text)."""
    try:
        if p.get("language") == "zpl":
            with PRINTER_LOCKS[p["name"]]:
                with Link(p, timeout=1.5) as link:
                    st = zebra_status(link)
            if st is None:
                return "Available", "Bereit"
            if st["problems"]:
                return "Warning", ", ".join(st["problems"])
            return "Available", "Bereit"
        if p.get("conn") == "usb":
            return ("Available", "Verbunden") if os.path.exists(resolve_usb(p)) else ("Unreachable", "Nicht verbunden")
        return ("Available", "Erreichbar") if tcp_reachable(p["ip"], p["port"]) else ("Unreachable", "Nicht erreichbar")
    except PrintError:
        return "Unreachable", "Nicht erreichbar" if p.get("conn") != "usb" else "Nicht verbunden"
    except OSError as e:
        return "Unreachable", str(e)


ZEBRA_ACTIONS = {
    "calibrate": (b"~JC", "Medien kalibrieren"),
    "config": (b"~WC", "Konfigurationsetikett drucken"),
    "feed": (b"~PH", "Etikettenvorschub"),
    "pause": (b"~PP", "Pausieren"),
    "resume": (b"~PS", "Fortsetzen"),
    "cancel": (b"~JA", "Alle Aufträge im Drucker löschen"),
    "reset": (b"~JR", "Drucker neu starten"),
}


def zebra_action(p, action):
    if action not in ZEBRA_ACTIONS:
        raise ValueError("Unbekannte Aktion")
    with PRINTER_LOCKS[p["name"]]:
        with Link(p) as link:
            link.send(ZEBRA_ACTIONS[action][0] + b"\r\n")
    log.info("Zebra %s: %s", p["name"], ZEBRA_ACTIONS[action][1])


def zebra_settings(p, darkness=None, speed=None, method=None, media=None, width=None, length=None):
    """Einstellungen setzen und dauerhaft im Drucker speichern (^JUS)."""
    pre, cmd = b"", []
    if darkness not in (None, ""):
        d = int(float(darkness))
        if not 0 <= d <= 30:
            raise ValueError("Druckdichte 0–30")
        pre = f"~SD{d:02d}".encode()
    if speed not in (None, ""):
        s = int(float(speed))
        if not 1 <= s <= 14:
            raise ValueError("Geschwindigkeit 1–14 ips")
        cmd.append(f"^PR{s}")
    if method:
        cmd.append({"direct": "^MTD", "transfer": "^MTT"}[method])
    if media:
        cmd.append({"gap": "^MNY", "mark": "^MNM", "continuous": "^MNN"}[media])
    if width not in (None, ""):
        cmd.append(f"^PW{int(width)}")
    if length not in (None, ""):
        cmd.append(f"^LL{int(length)}")
    if not pre and not cmd:
        raise ValueError("Keine Einstellung angegeben")
    data = pre + ("^XA" + "".join(cmd) + "^JUS^XZ\r\n").encode()
    with PRINTER_LOCKS[p["name"]]:
        with Link(p) as link:
            link.send(data)
    log.info("Zebra %s: Einstellungen gespeichert (%s)", p["name"], data.decode().strip())


def zebra_send(p, zpl, read_reply=True):
    """Beliebige ZPL/SGD-Befehle senden, Antwort zurückgeben."""
    with PRINTER_LOCKS[p["name"]]:
        with Link(p) as link:
            link.send(zpl.encode("utf-8") + (b"" if zpl.endswith("\n") else b"\r\n"))
            return link.read(2.0).decode("latin-1") if read_reply else ""


def detect_dpi(p):
    try:
        with Link(p, timeout=3) as link:
            info = zebra_info(link)
        return (info or {}).get("dpi"), (info or {}).get("model", "")
    except Exception:
        return None, ""


# ==========================================================================
# Drucker auflisten
# ==========================================================================

def cups_available():
    return shutil.which("lpstat") is not None and shutil.which("lp") is not None


def cups_device_uris():
    if not shutil.which("lpstat"):
        return {}
    out = {}
    try:
        for line in _run(["lpstat", "-v"]).stdout.decode("utf-8", "replace").splitlines():
            m = re.match(r"^device for (\S+):\s*(\S+)", line)
            if m:
                out[m.group(1)] = m.group(2)
    except Exception:
        pass
    return out


def cups_printers():
    if not cups_available():
        return []
    result, uris = {}, cups_device_uris()
    try:
        for line in _run(["lpstat", "-p"]).stdout.decode("utf-8", "replace").splitlines():
            m = re.match(r"^printer\s+(\S+)\s+(.*)$", line)
            if m:
                rest = m.group(2).lower()
                result[m.group(1)] = "Disabled" if "disabled" in rest else ("Printing" if "printing" in rest else "Available")
        for name in _run(["lpstat", "-e"]).stdout.decode("utf-8", "replace").split():
            result.setdefault(name, "Available")
    except Exception as e:
        log.warning("CUPS-Abfrage fehlgeschlagen: %s", e)
    text = {"Available": "Bereit", "Disabled": "Deaktiviert", "Printing": "Druckt"}
    return [{"name": n, "type": "system", "status": s, "status_text": text[s], "uri": uris.get(n, "")}
            for n, s in sorted(result.items())]


def cups_default():
    if not cups_available():
        return ""
    try:
        m = re.search(r"destination:\s*(\S+)", _run(["lpstat", "-d"]).stdout.decode("utf-8", "replace"))
        return m.group(1) if m else ""
    except Exception:
        return ""


def raw_printers(cfg, check=True, zebra=False):
    out, plist = [], cfg.manual_printers()
    for p in plist:
        e = {"name": p["name"], "type": "usb" if p["conn"] == "usb" else "network", "conn": p["conn"],
             "ip": p.get("ip", ""), "port": str(p.get("port", "9100")), "device": p.get("device", ""),
             "language": p.get("language", "zpl"), "dpi": int(p.get("dpi") or 203), "model": p.get("model", "")}
        out.append(e)
    if check and out:
        def chk(pair):
            p, e = pair
            if zebra:
                e["status"], e["status_text"] = quick_status(p)
            elif p["conn"] == "usb":
                up = os.path.exists(resolve_usb(p))
                e["status"], e["status_text"] = ("Available", "Verbunden") if up else ("Unreachable", "Nicht verbunden")
            else:
                up = tcp_reachable(p["ip"], p["port"])
                e["status"], e["status_text"] = ("Available", "Erreichbar") if up else ("Unreachable", "Nicht erreichbar")
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            list(ex.map(chk, zip(plist, out)))
    return out


def all_printers(cfg, check=True, zebra=False):
    printers = raw_printers(cfg, check, zebra)
    names = {p["name"] for p in printers}
    if not cups_on(cfg):
        return printers
    return printers + [p for p in cups_printers() if p["name"] not in names]


def _printer_index(cfg):
    """[(name, ip, typ)] aller eingerichteten Drucker (eigene + CUPS)."""
    out = [(p["name"], p.get("ip") or "", "raw") for p in cfg.manual_printers()]
    for name, uri in cups_device_uris().items():
        host = urlparse(uri).hostname or ""
        out.append((name, host, "system"))
    return out


def find_printer(cfg, token, strict=True):
    """Drucker per Name, IP, Hostname oder eindeutigem Namensanfang finden (für die Shell – Namen sind oft lang).
    strict=False: unbekannt → token unverändert zurück."""
    if not token:
        return token
    idx = _printer_index(cfg)
    t = token.strip()
    tl = t.lower()
    for name, _, _ in idx:
        if name == t:
            return name
    hits = [n for n, _, _ in idx if n.lower() == tl]
    if len(hits) == 1:
        return hits[0]
    hits = [n for n, ip, _ in idx if ip and ip.lower() == tl]          # IP oder Hostname wie in der URI
    if len(set(hits)) == 1:
        return hits[0]
    pre = [n for n, _, _ in idx if n.lower().startswith(tl)] or [n for n, _, _ in idx if tl in n.lower()]
    if len(set(pre)) == 1:
        return pre[0]
    if not hits and not pre and not re.fullmatch(r"[\d.]+", t):      # Hostname auflösen (erst zuletzt – DNS kann dauern)
        try:
            ip = socket.gethostbyname(t)
            hits = [n for n, x, _ in idx if x == ip]
            if len(set(hits)) == 1:
                return hits[0]
        except OSError:
            pass
    cands = sorted(set(hits or pre))
    if cands and strict:
        raise SystemExit(f"„{token}“ ist nicht eindeutig: {', '.join(cands)}")
    if strict:
        raise SystemExit(f"Kein Drucker „{token}“ gefunden (Name, IP, Hostname oder Namensanfang). Liste: linprint printers")
    return token


PRINTER_ARGS = {"remove-printer": ["name"], "zebra": ["name"], "printer": ["name"], "reprint": ["printer"],
                "stats": ["printer"], "last": ["printer"], "queue": ["printer"], "default": ["label", "document"],
                "test": ["printer"]}


def resolve_printer_args(cfg, args):
    for attr in PRINTER_ARGS.get(args.cmd, []):
        v = getattr(args, attr, None)
        if v:
            setattr(args, attr, find_printer(cfg, v, strict=args.cmd not in ("last", "stats")))
    if args.cmd == "test" and (getattr(args, "what", "") or "print") == "print" and getattr(args, "target", None):
        args.target = find_printer(cfg, args.target)


OFFICE_RE = re.compile(r"\b(HP|Hewlett|OfficeJet|LaserJet|DeskJet|ENVY|Brother|HL-\w+|MFC-\w+|DCP-\w+)", re.I)


def office_brand(text):
    t = text or ""
    if re.search(r"\bBrother\b|\b(HL|MFC|DCP)-[A-Z]?\d", t, re.I):
        return "Brother"
    if re.search(r"\bHP\b|Hewlett|OfficeJet|LaserJet|DeskJet|\bENVY\b", t, re.I):
        return "HP"
    return ""


def office_short_name(text):
    """Kurzer, eindeutiger CUPS-Name: 'HP OfficeJet Pro 8025e' → HP_OJ8025, 'Brother HL-L2350DW' → Brother_HL-L2350."""
    t = text or ""
    b = office_brand(t)
    if b == "Brother":
        m = re.search(r"\b((?:HL|MFC|DCP)-[A-Z]?\d{3,4})", t, re.I)
        return f"Brother_{m.group(1).upper()}" if m else "Brother"
    if b == "HP":
        fam = next((k for w, k in (("officejet", "OJ"), ("laserjet", "LJ"), ("deskjet", "DJ"), ("envy", "ENVY"))
                    if w in t.lower()), "")
        m = re.search(r"\b([A-Z]?\d{3,5})[a-z]{0,3}\b", re.sub(r"(?i)officejet|laserjet|deskjet|pro|mfp|series", " ", t))
        mod = m.group(1).upper() if m else ""
        return "HP_" + "_".join(x for x in (fam, mod) if x) if (fam or mod) else "HP"
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", t)[:24].strip("_")
    return base or "Buerodrucker"


def get_raw(cfg, name):
    for p in cfg.manual_printers():
        if p["name"] == name:
            return p
    raise ValueError(f"Drucker '{name}' ist kein direkt verbundener (RAW/USB) Drucker")


# ==========================================================================
# Dokumente / Konvertierung
# ==========================================================================

def detect_kind(data):
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(b"%PDF"):
        return "pdf"
    low = head.lower()
    if b"<svg" in low:
        return "svg"
    if b"^xa" in low[:512] or head.startswith(b"~"):
        return "zpl"
    return None


def svg_to_pdf(svg_bytes):
    with tempfile.TemporaryDirectory(prefix="linprint-") as tmp:
        src, dst = os.path.join(tmp, "in.svg"), os.path.join(tmp, "out.pdf")
        with open(src, "wb") as f:
            f.write(svg_bytes)
        if shutil.which("rsvg-convert"):
            r = _run(["rsvg-convert", "-f", "pdf", "-o", dst, src], timeout=60)
        elif shutil.which("inkscape"):
            r = _run(["inkscape", src, "--export-type=pdf", f"--export-filename={dst}"], timeout=120)
        else:
            raise PrintError("SVG-Konvertierung nicht möglich: Paket 'librsvg2-bin' installieren")
        if r.returncode != 0 or not os.path.exists(dst):
            raise PrintError("SVG-Konvertierung fehlgeschlagen: " + _out(r))
        with open(dst, "rb") as f:
            return f.read()


def _read_pbm(path):
    with open(path, "rb") as f:
        data = f.read()
    tokens, i = [], 0
    while len(tokens) < 3:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b"#":
            while data[i:i + 1] not in (b"\n", b""):
                i += 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        tokens.append(data[i:j])
        i = j
    if tokens[0] != b"P4":
        raise PrintError("Unerwartetes Bildformat von pdftoppm")
    w, h = int(tokens[1]), int(tokens[2])
    return w, h, data[i + 1:i + 1 + ((w + 7) // 8) * h]


def _png_to_mono(png):
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise PrintError("Kein PNG")
    pos, idat, ihdr = 8, bytearray(), None
    while pos < len(png):
        ln, typ = struct.unpack(">I4s", png[pos:pos + 8])
        chunk = png[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", chunk)
        elif typ == b"IDAT":
            idat += chunk
        pos += 12 + ln
    w, h, depth, ctype, _, _, interlace = ihdr
    ch = {0: 1, 2: 3, 4: 2, 6: 4}.get(ctype)
    if depth != 8 or interlace or not ch:
        raise PrintError("PNG-Format nicht unterstützt")
    raw, stride = zlib.decompress(bytes(idat)), w * ch
    prev, out, p, bpr = bytearray(stride), bytearray(), 0, (w + 7) // 8
    for _ in range(h):
        ft, line = raw[p], bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        if ft == 1:
            for i in range(ch, stride):
                line[i] = (line[i] + line[i - ch]) & 255
        elif ft == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif ft == 3:
            for i in range(stride):
                left = line[i - ch] if i >= ch else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                b, c = prev[i], prev[i - ch] if i >= ch else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else (b if pb <= pc else c))) & 255
        prev = line
        row = bytearray(bpr)
        for x in range(w):
            px = line[x * ch:(x + 1) * ch]
            alpha = px[-1] if ch in (2, 4) else 255
            lum = px[0] if ch <= 2 else (px[0] * 299 + px[1] * 587 + px[2] * 114) // 1000
            if alpha > 127 and lum < 128:
                row[x >> 3] |= 0x80 >> (x & 7)
        out += row
    return w, h, bytes(out)


def bitmap_to_zpl(w, h, bits, copies=1):
    bpr = (w + 7) // 8
    total = bpr * h
    return (f"^XA^PW{w}^LL{h}^LH0,0^FO0,0^GFA,{total},{total},{bpr},"
            f"{bits[:total].hex().upper()}^FS^PQ{copies}^XZ\n").encode("ascii")


def pdf_to_zpl(pdf, dpi=203, copies=1):
    if not shutil.which("pdftoppm"):
        raise PrintError("PDF an ZPL-Drucker benötigt 'poppler-utils' (pdftoppm)")
    with tempfile.TemporaryDirectory(prefix="linprint-") as tmp:
        src = os.path.join(tmp, "in.pdf")
        with open(src, "wb") as f:
            f.write(pdf)
        r = _run(["pdftoppm", "-mono", "-r", str(dpi), src, os.path.join(tmp, "p")], timeout=120)
        pages = sorted(glob.glob(os.path.join(tmp, "p*.pbm")))
        if r.returncode != 0 or not pages:
            raise PrintError("PDF-Rasterung fehlgeschlagen: " + _out(r))
        return b"".join(bitmap_to_zpl(*_read_pbm(pg), copies=copies) for pg in pages)


def svg_to_zpl(svg, dpi=203, copies=1):
    if shutil.which("pdftoppm"):
        return pdf_to_zpl(svg_to_pdf(svg), dpi, copies)
    if not shutil.which("rsvg-convert"):
        raise PrintError("SVG an ZPL-Drucker benötigt 'librsvg2-bin'")
    with tempfile.TemporaryDirectory(prefix="linprint-") as tmp:
        src = os.path.join(tmp, "in.svg")
        with open(src, "wb") as f:
            f.write(svg)
        r = _run(["rsvg-convert", "-f", "png", "-d", str(dpi), "-p", str(dpi), src], timeout=60)
        if r.returncode != 0:
            raise PrintError("SVG-Konvertierung fehlgeschlagen: " + _out(r))
        return bitmap_to_zpl(*_png_to_mono(r.stdout), copies=copies)


def make_test_pdf(lines, size=(595, 842)):
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    w, h = size
    fs = 22 if w > 400 else 11
    text = ["BT", f"/F1 {fs} Tf", f"{int(w * 0.08)} {h - fs * 2} Td", f"({esc(lines[0])}) Tj", f"/F1 {fs * 6 // 11} Tf"]
    for ln in lines[1:]:
        text += [f"0 -{fs} Td", f"({esc(ln)}) Tj"]
    text.append("ET")
    stream = "\n".join(text).encode("latin-1", "replace")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>" % (w, h),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


def make_test_zpl(printer):
    now = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    return ("^XA^CI28\n^FO20,20^A0N,34,34^FDLinPrint Testdruck^FS\n"
            f"^FO20,65^A0N,24,24^FD{printer[:28]}^FS\n^FO20,95^A0N,24,24^FD{now}^FS\n"
            "^FO20,130^BY2^BCN,50,Y,N,N^FD123456789^FS\n^XZ\n").encode("utf-8")


# ==========================================================================
# Druckauftrag
# ==========================================================================

JOBS = collections.deque(maxlen=200)
JOBS_LOCK = threading.Lock()
START_TIME = time.time()


class RetryableError(PrintError):
    """Drucker vorübergehend nicht erreichbar – der Auftrag kann später erneut gesendet werden."""


def _pdf_pages(data):
    return max(1, len(re.findall(rb"/Type\s*/Page[^s]", data)))


def count_unit(cfg, printer, kind):
    """Etiketten oder Seiten? Eigene Etikettendrucker, ZPL/RAW und der Standard-Etikettendrucker zählen Etiketten,
    alles andere (Büro-/Dokumentdrucker über CUPS) Seiten."""
    mp = next((p for p in cfg.manual_printers() if p["name"] == printer), None)
    if mp is None:                                   # CUPS-/Büro-Drucker → immer Seiten
        return "labels" if kind == "zpl" else "pages"
    if (mp.get("language") or "zpl") != "zpl" and kind == "pdf":   # direkter Drucker ohne ZPL (z.B. Büro-Drucker an 9100)
        return "pages"
    return "labels"


def _deliver(cfg, printer, data, kind, copies, title):
    """Auftrag an den Drucker senden. Gibt (Meldung, Anzahl Etiketten/Seiten) zurück."""
    manual = {p["name"]: p for p in cfg.manual_printers()}
    if printer in manual:
        p = manual[printer]
        lang, dpi = p.get("language", "zpl"), int(p.get("dpi") or 203)
        sends = copies
        if lang == "zpl" and kind in ("pdf", "svg"):
            payload = (pdf_to_zpl if kind == "pdf" else svg_to_zpl)(data, dpi, copies)
            sends, labels = 1, payload.count(b"^XZ") * copies
        elif kind == "svg":
            payload, labels = svg_to_pdf(data), copies
        else:
            payload = data
            per = max(1, data.upper().count(b"^XZ")) if kind in ("zpl", "raw") else _pdf_pages(data)
            labels = per * copies
        warning = ""
        try:
            with PRINTER_LOCKS[printer]:
                with Link(p, timeout=float(cfg.get("network", "network_timeout", "5"))) as link:
                    if lang == "zpl" and cfg.getbool("printers", "status_check"):
                        try:
                            st = zebra_status(link)
                        except Exception:
                            st = None
                        if st and st["problems"]:
                            warning = ", ".join(st["problems"])
                            if cfg.getbool("queue", "hold_on_problem"):
                                raise RetryableError(f"Drucker meldet: {warning}")
                    for _ in range(sends):
                        link.send(payload)
        except PrintError as e:
            raise RetryableError(str(e))
        except OSError as e:
            raise RetryableError(f"Verbindung zu '{printer}' unterbrochen ({e})")
        where = resolve_usb(p) if p["conn"] == "usb" else f"{p['ip']}:{p.get('port', 9100)}"
        msg = f"An {where} gesendet ({len(payload)} Bytes)"
        if warning:
            msg += f" – Drucker meldet: {warning}, druckt nach dem Beheben"
        return msg, labels, warning
    if not cups_available():
        raise PrintError(f"Drucker '{printer}' ist nicht eingerichtet")
    if not cfg.getbool("cups", "enabled"):
        raise PrintError(f"'{printer}' ist ein Büro-/Dokumentdrucker, diese sind ausgeschaltet (Funktionen → Büro-/Dokumentdrucker)")
    payload = svg_to_pdf(data) if kind == "svg" else data
    cmd = ["lp", "-d", printer, "-n", str(copies), "-t", (title or f"linprint-{kind}")[:120]]
    if kind in ("zpl", "raw"):
        cmd += ["-o", "raw"]
    r = _run(cmd + ["-"], timeout=60, input_bytes=payload)
    if r.returncode != 0:
        raise PrintError(f"lp-Fehler: {_out(r)}")
    return _out(r), (_pdf_pages(payload) if kind in ("pdf", "svg") else 1) * copies, ""


# --------------------------------------------------------------------------
# Arbeitsplätze: Drucker anhand der IP des druckenden PCs wählen
# --------------------------------------------------------------------------

_HOST_CACHE = {}
CLIENTS = {}  # IP -> {"last", "count", "agent", "origin"} – zuletzt gesehene Arbeitsplätze
ORIGINS = {}  # Origin (Portal-Adresse) -> {"last", "ip"}
CLIENTS_LOCK = threading.Lock()


def stations_path(cfg):
    return os.path.join(cfg.config_dir, "stations.json")


def load_stations(cfg):
    try:
        with open(stations_path(cfg), encoding="utf-8") as f:
            data = json.load(f)
        return [s for s in data if isinstance(s, dict) and s.get("name") and s.get("match")]
    except FileNotFoundError:
        return []
    except Exception as e:
        log.error("stations.json konnte nicht gelesen werden: %s", e)
        return []


def save_stations(cfg, stations):
    os.makedirs(cfg.config_dir, exist_ok=True)
    tmp = stations_path(cfg) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(stations, f, indent=2, ensure_ascii=False)
    os.replace(tmp, stations_path(cfg))
    own(stations_path(cfg))


def _station_net(match):
    m = match.strip()
    try:
        return ipaddress.ip_network(m if "/" in m else m + ("/128" if ":" in m else "/32"), strict=False)
    except ValueError:  # Hostname (z.B. empfang-pc.praxis.local)
        ip, t = _HOST_CACHE.get(m, (None, 0))
        if time.time() - t > 300:
            try:
                ip = socket.gethostbyname(m)
            except OSError:
                ip = None
            _HOST_CACHE[m] = (ip, time.time())
        return ipaddress.ip_network(ip + "/32") if ip else None


def match_station(cfg, ip):
    """Arbeitsplatz mit der genauesten Übereinstimmung (einzelne IP vor Netz)."""
    try:
        addr = ipaddress.ip_address(ip)
    except (ValueError, TypeError):
        return None
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    best = None
    for s in load_stations(cfg):
        net = _station_net(s.get("match", ""))
        if net and net.version == addr.version and addr in net and (best is None or net.prefixlen > best[0]):
            best = (net.prefixlen, s)
    if best is None or best[0] < addr.max_prefixlen:   # einzelne IP gewinnt, sonst zugeordneter PC (MAC/Name) vor Netz
        try:
            ps = pc_station(cfg, str(addr))
        except Exception:
            ps = None
        if ps:
            return ps
    return best[1] if best else None


def save_station(cfg, name, match, label="", document="", override=False, old_name=None):
    name, match = (name or "").strip(), (match or "").strip()
    if not name or len(name) > 60:
        raise ValueError("Name des Arbeitsplatzes fehlt oder ist zu lang")
    if not match:
        raise ValueError("IP-Adresse, Netz oder Hostname fehlt")
    if not re.match(r"^[A-Za-z0-9.:/_-]{1,100}$", match):
        raise ValueError("Ungültige Adresse (z.B. 192.168.1.23, 192.168.1.0/28 oder empfang-pc)")
    names = {p["name"] for p in all_printers(cfg, check=False)}
    for v in (label, document):
        if v and v not in names:
            raise ValueError(f"Drucker '{v}' ist nicht eingerichtet")
    if not label and not document:
        raise ValueError("Mindestens einen Drucker wählen")
    stations = [s for s in load_stations(cfg) if s["name"] not in (name, old_name)]
    stations.append({"name": name, "match": match, "label": label or "", "document": document or "", "override": bool(override)})
    stations.sort(key=lambda s: s["name"].lower())
    save_stations(cfg, stations)
    log.info("Arbeitsplatz gespeichert: %s (%s) → Etikett %s, Dokument %s%s", name, match, label or "–",
             document or "–", ", immer" if override else "")


def remove_station(cfg, name):
    stations = load_stations(cfg)
    if not any(s["name"] == name for s in stations):
        raise ValueError(f"Arbeitsplatz '{name}' nicht gefunden")
    save_stations(cfg, [s for s in stations if s["name"] != name])
    log.info("Arbeitsplatz entfernt: %s", name)


def note_client(ip, agent="", origin=""):
    if not ip:
        return
    with CLIENTS_LOCK:
        c = CLIENTS.setdefault(ip, {"count": 0})
        c.update(last=time.time(), agent=(agent or "")[:160])
        if origin and origin != "null":
            c["origin"] = origin[:120]
            ORIGINS[origin[:120]] = {"last": time.time(), "ip": ip}
        c["count"] += 1
        if len(CLIENTS) > 500:
            for old in sorted(CLIENTS, key=lambda k: CLIENTS[k]["last"])[:100]:
                CLIENTS.pop(old, None)


def recent_clients(cfg):
    with CLIENTS_LOCK:
        items = sorted(CLIENTS.items(), key=lambda kv: -kv[1]["last"])[:50]
    out = []
    for ip, c in items:
        st = match_station(cfg, ip)
        out.append({"ip": ip, "last": datetime.datetime.fromtimestamp(c["last"]).isoformat(timespec="seconds"),
                    "count": c["count"], "agent": c.get("agent", ""), "browser": ua_info(c.get("agent", "")),
                    "origin": c.get("origin", ""), "host": ptr_name(ip), "station": st["name"] if st else ""})
    return out


def recent_origins():
    """Herkunft (Origin) der Druckanfragen – zeigt, welches Portal zuletzt gedruckt hat."""
    with CLIENTS_LOCK:
        items = sorted(ORIGINS.items(), key=lambda kv: -kv[1]["last"])[:20]
    return [{"origin": o, "ip": v["ip"], "last": datetime.datetime.fromtimestamp(v["last"]).isoformat(timespec="seconds")}
            for o, v in items]


# --------------------------------------------------------------------------
# Endpunkte: DNS-Name und Browser der druckenden PCs
# --------------------------------------------------------------------------

_PTR = {}  # IP -> (Name, Zeitpunkt)
_PTR_LOCK = threading.Lock()


def _ptr_lookup(ip):
    try:
        name = socket.gethostbyaddr(ip)[0]
    except (OSError, UnicodeError):
        name = ""
    with _PTR_LOCK:
        _PTR[ip] = (name, time.time())


def ptr_name(ip, wait=0.0):
    """DNS-Name einer IP (Reverse-Lookup im Hintergrund, 1 Std. zwischengespeichert). wait > 0: so lange warten."""
    if not ip or not re.match(r"^[0-9a-fA-F:.]+$", ip):
        return ""
    with _PTR_LOCK:
        hit = _PTR.get(ip)
        if hit and time.time() - hit[1] < 3600:
            return hit[0]
        if hit is None or time.time() - hit[1] >= 3600:
            _PTR[ip] = (hit[0] if hit else "", time.time() - 3600 + 30)  # Doppelabfragen 30 s unterdrücken
    t = threading.Thread(target=_ptr_lookup, args=(ip,), daemon=True)
    t.start()
    if wait:
        t.join(wait)
    with _PTR_LOCK:
        return _PTR.get(ip, ("", 0))[0]


def ua_info(agent):
    """Browser bzw. Programm und Betriebssystem aus dem User-Agent, z.B. „Edge 131 · Windows“."""
    a = agent or ""
    if not a:
        return ""
    m = None
    for rx, name in ((r"Edg[A-Z]*/(\d+)", "Edge"), (r"OPR/(\d+)", "Opera"), (r"Firefox/(\d+)", "Firefox"),
                     (r"SamsungBrowser/(\d+)", "Samsung Internet"), (r"Chrome/(\d+)", "Chrome"),
                     (r"Version/(\d+)[.\d]* .*Safari/", "Safari"), (r"Trident/.*rv:(\d+)", "Internet Explorer")):
        m = re.search(rx, a)
        if m:
            browser = f"{name} {m.group(1)}"
            break
    else:
        browser = re.split(r"[ ;(]", a, maxsplit=1)[0][:40]  # Programme: curl/8.5, Java/17, python-requests/2.31 …
    os_name = next((n for k, n in (("Windows", "Windows"), ("iPhone", "iOS"), ("iPad", "iPadOS"), ("Android", "Android"),
                                   ("Mac OS X", "macOS"), ("Macintosh", "macOS"), ("CrOS", "ChromeOS"), ("Linux", "Linux"))
                    if k in a), "")
    if "Citrix" in a or "ICA" in a:
        os_name = (os_name + " (Citrix)").strip()
    return f"{browser} · {os_name}" if os_name else browser


# --------------------------------------------------------------------------
# HTTPS: welche PCs/Browser vertrauen dem Zertifikat?
# --------------------------------------------------------------------------

TLS_SEEN = {}  # IP -> {"ok", "ok_agent", "ok_count", "fail", "fail_reason", "fail_count"}
TLS_LOCK = threading.Lock()
_TLS_REJECT = {"CERTIFICATE_UNKNOWN": "Zertifikat unbekannt", "UNKNOWN_CA": "Aussteller unbekannt",
               "BAD_CERTIFICATE": "Zertifikat abgelehnt", "CERTIFICATE_EXPIRED": "Zertifikat abgelaufen",
               "UNSUPPORTED_CERTIFICATE": "Zertifikat nicht unterstützt"}


SERVE_CFG = [None]       # Konfiguration des laufenden Dienstes (für Hintergrund-Hooks ohne cfg)
_PC_CERT = {}            # IP → zuletzt gemeldeter Zertifikat-Zustand


def pc_cert_note(ip, state):
    """Zertifikat-Spalte der PC-Liste + Glocke, wenn ein PC dem Zertifikat neu vertraut."""
    cfg = SERVE_CFG[0]
    if not cfg or _PC_CERT.get(ip) == state or not cfg.getbool("features", "pc_capture"):
        return
    _PC_CERT[ip] = state
    label = {"trusted": "vertraut", "accepted_after_warning": "Warnung weggeklickt", "rejected": "abgelehnt"}[state]

    def work():
        with PCS_LOCK:
            pcs = load_pcs(cfg)
            p = find_pc(pcs, ip=ip)
            if not p or p.get("cert") == label:
                return
            first = state == "trusted" and p.get("cert") != "vertraut"
            p["cert"] = label
            save_pcs(cfg, pcs)
        if first:
            NOTICES.add(f"{p.get('name') or short_host(p.get('host')) or ip} vertraut dem Zertifikat",
                        "Der PC druckt jetzt ohne Zertifikatswarnung.", "#pc-card", "info")
    try:
        _PC_POOL.submit(work)
    except RuntimeError:
        pass


def note_tls(ip, ok, agent="", error=None):
    """Merkt sich erfolgreiche HTTPS-Anfragen und vom Browser abgelehnte Zertifikate (nur im Arbeitsspeicher)."""
    if not ip:
        return
    ip = ip[7:] if ip.startswith("::ffff:") else ip
    if ip in ("127.0.0.1", "::1"):
        return  # eigene Tests (linprint test api, cert) nicht mitzählen
    if not ok:
        txt = str(error or "").upper()
        reason = next((v for k, v in _TLS_REJECT.items() if k in txt), None)
        if not reason:
            return  # Port-Scan, HTTP auf HTTPS-Port … – kein Zertifikatsproblem
    with TLS_LOCK:
        e = TLS_SEEN.setdefault(ip, {"ok": 0, "ok_count": 0, "fail": 0, "fail_count": 0})
        if ok:
            e.update(ok=time.time(), ok_agent=(agent or "")[:160])
            e["ok_count"] += 1
        else:
            e.update(fail=time.time(), fail_reason=reason)
            e["fail_count"] += 1
        state = ("rejected" if e["fail"] > e["ok"] else "accepted_after_warning") if e["fail"] else "trusted"
        if len(TLS_SEEN) > 500:
            for old in sorted(TLS_SEEN, key=lambda k: max(TLS_SEEN[k]["ok"], TLS_SEEN[k]["fail"]))[:100]:
                TLS_SEEN.pop(old, None)
    pc_cert_note(ip, state)


def tls_clients(cfg=None):
    with TLS_LOCK:
        items = sorted(TLS_SEEN.items(), key=lambda kv: -max(kv[1]["ok"], kv[1]["fail"]))[:50]
    fmt = lambda t: datetime.datetime.fromtimestamp(t).isoformat(timespec="seconds") if t else ""
    out = []
    for ip, e in items:
        if e["fail"] and e["fail"] > e["ok"]:
            state = "rejected"
        elif e["fail"]:
            state = "accepted_after_warning"
        else:
            state = "trusted"
        st = match_station(cfg, ip) if cfg else None
        out.append({"ip": ip, "host": ptr_name(ip), "station": st["name"] if st else "", "state": state,
                    "browser": ua_info(e.get("ok_agent", "")), "ok": fmt(e["ok"]), "ok_count": e["ok_count"],
                    "fail": fmt(e["fail"]), "fail_count": e["fail_count"], "reason": e.get("fail_reason", "")})
    return out


def resolve_printer(cfg, requested, kind, role, client_ip):
    """Reihenfolge: angefragter Drucker → Arbeitsplatz → Standarddrucker. Gibt (Drucker, Arbeitsplatz, Hinweis)."""
    station = match_station(cfg, client_ip) if client_ip else None
    section = role if role in ("document", "label") else ("document" if kind == "pdf" else "label")
    note = ""
    if requested:
        known = requested in {p["name"] for p in all_printers(cfg, check=False)}
        forced = station and station.get("override") and station.get(section)
        if known and not forced:
            return requested, station, ""
        if not known:
            if not cfg.getbool("printers", "unknown_fallback"):
                raise PrintError(f"Drucker '{requested}' ist nicht eingerichtet")
            note = f"'{requested}' unbekannt → "
    if station and station.get(section):
        return station[section], station, note + f"Arbeitsplatz {station['name']}"
    printer = cfg.get("printers", section) or (cups_default() if section == "document" else "")
    if not printer:
        raise PrintError(f"Kein Drucker angegeben und kein Standarddrucker für '{section}' konfiguriert")
    return printer, station, (note + "Standarddrucker") if note else ""


# --------------------------------------------------------------------------
# Statistik
# --------------------------------------------------------------------------

class Stats:
    """Gedruckte Etiketten pro Drucker und Tag (stats.json, max. 800 Tage)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.data = {"days": {}}
        self.path = None
        self.dirty = False

    def load(self, cfg, writable=False):
        p = os.path.join(cfg.root, "stats.json")
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("days"), dict):
                self.data = d
        except (OSError, ValueError):
            pass
        self.path = p if writable else None
        return self

    def unit(self, printer):
        """'labels' (Etiketten) oder 'pages' (Seiten auf Büro-/Dokumentdruckern) – getrennt gezählt."""
        return self.data.get("units", {}).get(printer, "labels")

    def add(self, printer, labels, jobs=1, client=None, unit="labels"):
        """client: {"ip", "station", "agent", "origin", "user", "source"} – Endpunkt, der gedruckt hat.
        unit: 'labels' oder 'pages' – die Anzahl steht immer in 'labels', die Einheit pro Drucker in data['units']."""
        now = datetime.datetime.now()
        day = now.date().isoformat()
        with self.lock:
            units = self.data.setdefault("units", {})
            if unit == "pages":
                units[printer] = "pages"
            else:
                units.pop(printer, None)
            e = self.data["days"].setdefault(day, {}).setdefault(printer, {"jobs": 0, "labels": 0})
            e["jobs"] += jobs
            e["labels"] += labels
            self.data.setdefault("since", day)
            if unit != "pages":  # Stosszeiten nur für Etiketten
                hours = self.data.setdefault("hours", {}).setdefault(day, [0] * 24)
                hours[now.hour] += labels
            if client is not None:
                key = client.get("ip") or f"({client.get('source') or 'lokal'})"
                c = self.data.setdefault("cdays", {}).setdefault(day, {}).setdefault(key, {}).setdefault(printer, [0, 0])
                c[0] += jobs
                c[1] += labels
                meta = self.data.setdefault("clients", {}).setdefault(key, {"first": now.isoformat(timespec="seconds")})
                meta.update({k: str(v)[:160] for k, v in client.items() if v and k != "ip"})
                fam = re.sub(r" \d+", "", ua_info(client.get("agent", ""))) if client.get("agent") else ""
                if fam:  # Etiketten pro Browser/Programm (ein PC kann mehrere nutzen)
                    b = meta.setdefault("browsers", {})
                    b[fam] = b.get(fam, 0) + labels
                meta.update(last=now.isoformat(timespec="seconds"), last_printer=printer)
            self.dirty = True

    def set_host(self, key, host):
        with self.lock:
            m = self.data.get("clients", {}).get(key)
            if m is not None and host and m.get("host") != host:
                m["host"] = host
                self.dirty = True

    def flush(self):
        if not (self.path and self.dirty):
            return
        with self.lock:
            days = self.data["days"]
            for d in sorted(days)[:-800]:
                days.pop(d, None)
            for key, keep in (("cdays", 400), ("hours", 90)):
                part = self.data.get(key, {})
                for d in sorted(part)[:-keep]:
                    part.pop(d, None)
            clients = self.data.get("clients", {})
            if len(clients) > 1000:  # selten gesehene Endpunkte zuerst entfernen
                for k in sorted(clients, key=lambda k: clients[k].get("last", ""))[:-1000]:
                    clients.pop(k, None)
            blob = json.dumps(self.data, ensure_ascii=False)
            self.dirty = False
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(blob)
            os.replace(tmp, self.path)
            own(self.path)
        except OSError as e:
            log.warning("Statistik konnte nicht gespeichert werden: %s", e)

    def summary(self, names=None):
        today = datetime.date.today()
        with self.lock:
            days = json.loads(json.dumps(self.data["days"]))
        printers = set(names or [])
        for d in days.values():
            printers |= set(d)
        out = []
        for name in sorted(printers, key=str.lower):
            def total(n):
                return sum(days.get((today - datetime.timedelta(days=i)).isoformat(), {}).get(name, {}).get("labels", 0)
                           for i in range(n))
            series = [days.get((today - datetime.timedelta(days=i)).isoformat(), {}).get(name, {}).get("labels", 0)
                      for i in range(13, -1, -1)]
            out.append({"name": name, "today": total(1), "week": total(7), "month": total(30), "unit": self.unit(name),
                        "total": sum(v.get(name, {}).get("labels", 0) for v in days.values()), "series": series})
        return {"since": self.data.get("since"), "printers": out}

    def clients_summary(self, printer=None, days=None, cfg=None):
        """Etiketten pro Endpunkt (PC/IP): heute, 7/30 Tage, gesamt, je Drucker. printer: nur dieser Drucker."""
        today = datetime.date.today()
        with self.lock:
            cdays = json.loads(json.dumps(self.data.get("cdays", {})))
            meta = json.loads(json.dumps(self.data.get("clients", {})))
        def window(n):
            return {(today - datetime.timedelta(days=i)).isoformat() for i in range(n)}
        win = {1: window(1), 7: window(7), 30: window(30)}
        out = {}
        for d, per in cdays.items():
            for key, prn in per.items():
                for name, (jobs, labels) in prn.items():
                    if printer and name != printer:
                        continue
                    e = out.setdefault(key, {"key": key, "today": 0, "week": 0, "month": 0, "total": 0, "jobs": 0,
                                             "jobs_period": 0, "labels_period": 0, "pages_period": 0, "printers": {}})
                    if self.unit(name) == "pages":  # Seiten getrennt von Etiketten
                        if days is None or d in win.get(days, window(days)):
                            e["pages_period"] += labels
                            e["jobs_period"] += jobs
                        continue
                    e["total"] += labels
                    e["jobs"] += jobs
                    for n, k in ((1, "today"), (7, "week"), (30, "month")):
                        if d in win[n]:
                            e[k] += labels
                    if days is None or d in win.get(days, window(days)):
                        e["labels_period"] += labels
                        e["jobs_period"] += jobs
                        e["printers"][name] = e["printers"].get(name, 0) + labels
        rows = []
        for key, e in out.items():
            m = meta.get(key, {})
            ip = key if not key.startswith("(") else ""
            st = match_station(cfg, ip) if (cfg and ip) else None
            e.update(ip=ip, host=m.get("host", "") or (ptr_name(ip) if ip else ""), browser=ua_info(m.get("agent", "")),
                     agent=m.get("agent", ""), origin=m.get("origin", ""), user=m.get("user", ""),
                     station=(st["name"] if st else m.get("station", "")), source=m.get("source", ""),
                     first=m.get("first", ""), last=m.get("last", ""), last_printer=m.get("last_printer", ""),
                     browsers=m.get("browsers", {}))
            if days is None or e["labels_period"] or e["jobs_period"]:
                rows.append(e)
        rows.sort(key=lambda r: (-(r["labels_period"] if days else r["total"]), r["key"]))
        return rows

    def hours_summary(self, days=30):
        """Etiketten pro Stunde (0–23) und pro Wochentag (Mo–So) der letzten n Tage."""
        today = datetime.date.today()
        keep = {(today - datetime.timedelta(days=i)).isoformat() for i in range(days)}
        hours, weekdays = [0] * 24, [0] * 7
        with self.lock:
            for d, h in self.data.get("hours", {}).items():
                if d in keep and isinstance(h, list):
                    for i, v in enumerate(h[:24]):
                        hours[i] += v
            for d, per in self.data.get("days", {}).items():
                if d in keep:
                    try:
                        weekdays[datetime.date.fromisoformat(d).weekday()] += sum(
                            v.get("labels", 0) for k, v in per.items() if self.unit(k) != "pages")
                    except ValueError:
                        pass
        return {"hours": hours, "weekdays": weekdays, "days": days}

    def today_total(self, unit="labels"):
        day = datetime.date.today().isoformat()
        with self.lock:
            return sum(v.get("labels", 0) for k, v in self.data["days"].get(day, {}).items() if self.unit(k) == unit)

    def today_by_printer(self):
        day = datetime.date.today().isoformat()
        with self.lock:
            return {k: v.get("labels", 0) for k, v in self.data["days"].get(day, {}).items()}


STATS = Stats()

ODOMETER = {}  # Druckername -> Zählerstände des Zebra
ODO_VARS = ["odometer.headnew", "odometer.headclean", "odometer.total_print_length", "odometer.total_label_count"]


def _cm(v):
    m = re.search(r"(\d+)\s*CENTIMETERS", v or "", re.I)
    return int(m.group(1)) if m else None


def read_odometer(p):
    with PRINTER_LOCKS[p["name"]]:
        with Link(p, timeout=3) as link:
            v = zebra_getvars(link, ODO_VARS)
    if not any(v.values()):
        return None
    labels = v.get("odometer.total_label_count", "").strip()
    return {"head_new_cm": _cm(v.get("odometer.headnew")), "head_clean_cm": _cm(v.get("odometer.headclean")),
            "total_cm": _cm(v.get("odometer.total_print_length")),
            "labels": int(labels) if labels.isdigit() else None,
            "time": datetime.datetime.now().isoformat(timespec="seconds")}


def refresh_odometers(cfg, names=None):
    for p in cfg.manual_printers():
        if p.get("language") != "zpl" or (names and p["name"] not in names):
            continue
        try:
            o = read_odometer(p)
            if o:
                ODOMETER[p["name"]] = o
        except Exception as e:
            log.debug("Zähler von %s nicht lesbar: %s", p["name"], e)


# --------------------------------------------------------------------------
# Druckwarteschlange
# --------------------------------------------------------------------------

class PrintQueue:
    """Hält Aufträge zurück, wenn ein Drucker nicht erreichbar ist, und sendet sie automatisch erneut.
    Druckinhalte liegen nur im Arbeitsspeicher (nie auf der Speicherkarte)."""

    MAX_ITEMS = 500

    def __init__(self):
        self.lock = threading.Lock()
        self.items = []
        self.wake = threading.Event()
        self.active = False
        self.cfg = None

    @staticmethod
    def retry_seconds(cfg):
        return max(3, int(cfg.get("queue", "retry_seconds", "10") or 10))

    def enabled(self, cfg):
        return self.active and cfg.getbool("queue", "enabled")

    def pending_for(self, printer):
        with self.lock:
            return any(i["printer"] == printer for i in self.items)

    def __len__(self):
        with self.lock:
            return len(self.items)

    def add(self, cfg, job, data, kind, copies, title, error=""):
        with self.lock:
            if len(self.items) >= self.MAX_ITEMS:
                raise PrintError("Warteschlange ist voll")
            self.items.append({"job": job, "printer": job["printer"], "data": data, "kind": kind, "copies": copies,
                               "title": title, "created": time.time(), "attempts": 1 if error else 0,
                               "next": time.time() + (self.retry_seconds(cfg) if error else 0), "error": error})
        self.wake.set()

    def snapshot(self):
        now = time.time()
        with self.lock:
            return [{"id": i["job"]["id"], "printer": i["printer"], "type": i["kind"], "copies": i["copies"],
                     "created": datetime.datetime.fromtimestamp(i["created"]).isoformat(timespec="seconds"),
                     "age": int(now - i["created"]), "attempts": i["attempts"], "error": i["error"],
                     "source": i["job"].get("source", ""), "station": i["job"].get("station", "")} for i in self.items]

    def _find(self, jid):
        for i in self.items:
            if i["job"]["id"] == jid:
                return i
        raise ValueError("Auftrag nicht (mehr) in der Warteschlange")

    def delete(self, jid):
        with self.lock:
            it = self._find(jid)
            self.items.remove(it)
        it["job"].update(status="deleted", message="aus der Warteschlange gelöscht")
        log.info("Druckjob %s aus der Warteschlange gelöscht", jid)

    def clear(self):
        with self.lock:
            items, self.items = self.items, []
        for it in items:
            it["job"].update(status="deleted", message="Warteschlange geleert")
        log.info("Warteschlange geleert (%d Aufträge)", len(items))
        return len(items)

    def retry(self, jid=None):
        with self.lock:
            for i in self.items:
                if jid is None or i["job"]["id"] == jid:
                    i["next"] = 0
        self.wake.set()

    def redirect(self, cfg, jid, printer):
        if printer not in {p["name"] for p in all_printers(cfg, check=False)}:
            raise ValueError(f"Drucker '{printer}' ist nicht eingerichtet")
        with self.lock:
            it = self._find(jid)
            it["printer"] = it["job"]["printer"] = printer
            it["next"] = 0
        log.info("Druckjob %s umgeleitet an %s", jid, printer)
        self.wake.set()

    def _finish(self, it, status, message):
        with self.lock:
            if it in self.items:
                self.items.remove(it)
        it["data"] = None
        it["job"].update(status=status, message=message)
        if status != "deleted" and self.cfg:
            _print_audit(self.cfg, it["job"], None, "SUCCESS" if status == "ok" else "ERROR",
                         "" if status == "ok" else message)

    def run(self, cfg, stop):
        self.cfg = cfg
        self.active = True
        while not stop.is_set():
            self.wake.wait(2)
            self.wake.clear()
            now, max_age = time.time(), int(cfg.get("queue", "max_age_minutes", "30") or 30) * 60
            with self.lock:
                items = list(self.items)
            blocked = set()  # Reihenfolge je Drucker einhalten
            for it in items:
                if stop.is_set():
                    break
                pr = it["printer"]
                if now - it["created"] > max_age:
                    self._finish(it, "expired", f"verworfen: Drucker war {max_age // 60} Min. nicht erreichbar")
                    log.warning("Druckjob %s für %s abgelaufen und verworfen", it["job"]["id"], pr)
                    ALERTS.safe_send(cfg, f"Auftrag verworfen: {pr}",
                                     f"Ein Druckauftrag für {pr} wurde verworfen, weil der Drucker {max_age // 60} Minuten "
                                     f"nicht bereit war. Bitte am Arbeitsplatz erneut drucken.")
                    continue
                if pr in blocked or it["next"] > now:
                    blocked.add(pr)
                    continue
                try:
                    msg, labels, warning = _deliver(cfg, pr, it["data"], it["kind"], it["copies"], it["title"])
                except RetryableError as e:
                    it["attempts"] += 1
                    it["error"] = str(e)
                    it["next"] = time.time() + self.retry_seconds(cfg)
                    blocked.add(pr)
                    continue
                except Exception as e:
                    self._finish(it, "error", f"Fehler beim erneuten Senden: {e}")
                    log.error("Druckjob %s: %s", it["job"]["id"], e)
                    continue
                n = it["attempts"]
                REPRINT.put(cfg, it["job"], it["data"], it["kind"], it["copies"], it["title"])
                it["job"]["warning"] = warning
                self._finish(it, "ok", (f"nachgedruckt nach {n} Fehlversuch(en) – " if n else "aus der Warteschlange gedruckt – ") + msg)
                STATS.add(pr, labels, unit=count_unit(cfg, pr, it["kind"]))
                log.info("Druckjob %s aus der Warteschlange gedruckt (%s)", it["job"]["id"], pr)
        self.active = False


QUEUE = PrintQueue()


# --------------------------------------------------------------------------
# Audit-Log (SQLite): Druckaufträge und Admin-Änderungen – nur Metadaten, nie Druckinhalte
# --------------------------------------------------------------------------

AUDIT_LOCK = threading.Lock()
AUDIT_KEEP_DAYS = 365
_SECRET_KEYS = ("password", "passwd", "current", "secret", "token", "api_key", "data", "zpl", "hash", "command")


def audit_path(cfg):
    return os.path.join(cfg.root, "audit.db")


def _audit_db(cfg):
    db = sqlite3.connect(audit_path(cfg), timeout=5)
    db.execute("""CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        username TEXT NOT NULL,
        category TEXT NOT NULL CHECK (category IN ('PRINT','ADMIN')),
        action TEXT NOT NULL,
        details TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL CHECK (status IN ('SUCCESS','ERROR')))""")
    db.execute("CREATE INDEX IF NOT EXISTS audit_logs_cat ON audit_logs(category, id)")
    return db


def audit_clean(details):
    """Geheimnisse und Druckdaten entfernen, lange Werte kürzen."""
    if isinstance(details, dict):
        return {k: ("***" if any(x in k.lower() for x in _SECRET_KEYS) else audit_clean(v))
                for k, v in details.items() if v not in (None, "")}
    if isinstance(details, (list, tuple)):
        return [audit_clean(v) for v in details][:20]
    if isinstance(details, str):
        return details[:300]
    return details


def log_audit(cfg, username, category, action, details=None, status="SUCCESS"):
    """Eintrag ins Audit-Log schreiben. Fehler beim Schreiben stören den Betrieb nie."""
    try:
        blob = json.dumps(audit_clean(details or {}), ensure_ascii=False)
        with AUDIT_LOCK:
            db = _audit_db(cfg)
            try:
                with db:
                    db.execute("INSERT INTO audit_logs (created_at, username, category, action, details, status) "
                               "VALUES (?,?,?,?,?,?)",
                               (datetime.datetime.now().isoformat(timespec="seconds"), (username or "-")[:80],
                                category, action, blob, "ERROR" if status == "ERROR" else "SUCCESS"))
                    if random.random() < 0.02:  # gelegentlich aufräumen
                        cutoff = (datetime.datetime.now() - datetime.timedelta(days=AUDIT_KEEP_DAYS)).isoformat()
                        db.execute("DELETE FROM audit_logs WHERE created_at < ?", (cutoff,))
            finally:
                db.close()
            own(audit_path(cfg))
    except Exception as e:
        log.warning("Audit-Log nicht schreibbar: %s", e)


def read_audit(cfg, category=None, limit=100):
    if not os.path.exists(audit_path(cfg)):
        return []
    with AUDIT_LOCK:
        db = _audit_db(cfg)
        try:
            db.row_factory = sqlite3.Row
            sql, args = "SELECT * FROM audit_logs", []
            if category in ("PRINT", "ADMIN"):
                sql, args = sql + " WHERE category = ?", [category]
            rows = db.execute(sql + " ORDER BY id DESC LIMIT ?", args + [max(1, min(int(limit), 1000))]).fetchall()
        finally:
            db.close()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["details"] = json.loads(d["details"])
        except ValueError:
            pass
        out.append(d)
    return out


def _print_audit(cfg, job, user, status, error=""):
    log_audit(cfg, user or f"{job.get('source', 'api')}@{job.get('client') or 'lokal'}", "PRINT", "PRINT_JOB",
              {"job": job.get("id"), "printer": job.get("printer"), "format": job.get("type"),
               "copies": job.get("copies"), "labels": job.get("labels"), "station": job.get("station"),
               "client": job.get("client"), "user": job.get("user"), "state": job.get("status"),
               "warning": job.get("warning"), "error": error, "unit": job.get("unit")}, status)


def endpoint_info(ip, station=None, source="api", user=None):
    """Angaben zum druckenden Endpunkt für die Statistik (keine Druckinhalte)."""
    with CLIENTS_LOCK:
        c = dict(CLIENTS.get(ip or "", {}))
    host = ptr_name(ip) if ip else ""
    if ip and not host:  # Name kommt im Hintergrund – später nachtragen
        def later():
            time.sleep(3)
            STATS.set_host(ip, ptr_name(ip))
        threading.Thread(target=later, daemon=True).start()
    return {"ip": ip or "", "station": station["name"] if station else "", "agent": c.get("agent", ""),
            "origin": c.get("origin", ""), "user": user or "", "source": source, "host": host}


def print_document(cfg, data, kind=None, printer=None, copies=1, title=None, source="api", role=None,
                   client_ip=None, user=None, client_user=None):
    """Druckauftrag mit Eintrag im Audit-Log (Erfolg, Warteschlange und Fehler).
    client_user: vom druckenden Programm mitgeschickter Benutzer (optional, z.B. Parameter user)."""
    try:
        job = _print_document(cfg, data, kind, printer, copies, title, source, role, client_ip, client_user or user)
    except PrintError as e:
        with JOBS_LOCK:
            last = JOBS[0] if JOBS and JOBS[0].get("status") == "error" and JOBS[0].get("message") == str(e) else None
        _print_audit(cfg, last or {"source": source, "client": client_ip, "printer": printer, "type": kind,
                                   "copies": copies, "status": "error"}, user, "ERROR", str(e))
        raise
    _print_audit(cfg, job, user, "SUCCESS")
    return job


def _print_document(cfg, data, kind=None, printer=None, copies=1, title=None, source="api", role=None,
                    client_ip=None, client_user=None):
    if not data:
        raise PrintError("Leeres Dokument")
    kind = (kind or detect_kind(data) or "").lower()
    kind = {"label": "zpl", "zebra": "zpl"}.get(kind, kind)
    if kind not in ("pdf", "svg", "zpl", "raw"):
        raise PrintError("Unbekanntes Format – erlaubt sind pdf, svg, zpl, raw")
    try:
        copies = max(1, min(int(copies or 1), 999))
    except ValueError:
        copies = 1
    printer, station, route = resolve_printer(cfg, printer, kind, role, client_ip)
    LAST_PRINT[0] = time.time()

    # Druckinhalte werden nie gespeichert – nur Metadaten für die Jobliste
    job = {"id": uuid.uuid4().hex[:12], "time": datetime.datetime.now().isoformat(timespec="seconds"),
           "printer": printer, "type": kind, "copies": copies, "bytes": len(data), "source": source,
           "client": client_ip or "", "station": station["name"] if station else "", "route": route,
           "user": (client_user or "")[:60], "status": "pending", "message": ""}
    with JOBS_LOCK:
        JOBS.appendleft(job)
    if QUEUE.enabled(cfg) and QUEUE.pending_for(printer):
        QUEUE.add(cfg, job, data, kind, copies, title)
        job.update(status="queued", message="wartet hinter älteren Aufträgen für diesen Drucker")
        return job
    try:
        msg, labels, warning = _deliver(cfg, printer, data, kind, copies, title)
    except RetryableError as e:
        if QUEUE.enabled(cfg):
            QUEUE.add(cfg, job, data, kind, copies, title, error=str(e))
            mins = cfg.get("queue", "max_age_minutes", "30")
            job.update(status="queued", message=f"{e} – wartet in der Warteschlange (max. {mins} Min.)")
            log.warning("Druckjob %s für %s in die Warteschlange: %s", job["id"], printer, e)
            return job
        job.update(status="error", message=str(e))
        log.error("Druckjob %s fehlgeschlagen: %s", job["id"], e)
        raise PrintError(str(e))
    except (PrintError, OSError, subprocess.SubprocessError, ValueError) as e:
        job.update(status="error", message=str(e) if isinstance(e, PrintError) else f"{type(e).__name__}: {e}")
        log.error("Druckjob %s fehlgeschlagen: %s", job["id"], job["message"])
        raise PrintError(job["message"])
    job.update(status="ok", message=msg, warning=warning)
    unit = count_unit(cfg, printer, kind)
    job["labels"], job["unit"] = labels, unit
    STATS.add(printer, labels, client=endpoint_info(client_ip, station, source, client_user), unit=unit)
    REPRINT.put(cfg, job, data, kind, copies, title)
    log.info("Druckjob %s: %s -> %s (%d Bytes, %dx%s)", job["id"], kind, printer, len(data), copies,
             f", {route}" if route else "")
    return job



# --------------------------------------------------------------------------
# Vorschau: das Bild, das nach der Umwandlung an den Zebra geht
# --------------------------------------------------------------------------

def bitmap_to_png(w, h, bits):
    """1-Bit-Bitmap (1 = schwarz) als PNG."""
    bpr = (w + 7) // 8
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += bytes(b ^ 0xFF for b in bits[y * bpr:(y + 1) * bpr])
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 1, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def preview_pages(data, kind, dpi=203, max_pages=4):
    """PDF/SVG wie bei der Umwandlung rastern. Gibt [(breite, höhe, png)] zurück."""
    kind = (kind or detect_kind(data) or "").lower()
    if kind not in ("pdf", "svg"):
        raise PrintError("Vorschau gibt es für PDF und SVG (ZPL wird unverändert gesendet)")
    zpl = pdf_to_zpl(data, dpi) if kind == "pdf" else svg_to_zpl(data, dpi)
    pages = []
    for m in re.finditer(rb"\^GFA,(\d+),\d+,(\d+),([0-9A-F]+)\^FS", zpl):
        total, bpr = int(m.group(1)), int(m.group(2))
        bits = bytes.fromhex(m.group(3).decode())
        h = total // bpr
        pw = re.search(rb"\^PW(\d+)", zpl[:m.start()][-200:])
        w = int(pw.group(1)) if pw else bpr * 8
        pages.append((w, h, bitmap_to_png(w, h, bits)))
        if len(pages) >= max_pages:
            break
    return pages


# --------------------------------------------------------------------------
# Erneut drucken: Inhalte kurz im Arbeitsspeicher (nie auf der Speicherkarte)
# --------------------------------------------------------------------------

class ReprintStore:
    MAX_ITEMS, MAX_BYTES = 100, 30 * 1024 * 1024

    def __init__(self):
        self.lock = threading.Lock()
        self.items = collections.OrderedDict()

    def minutes(self, cfg):
        try:
            return max(0, min(int(cfg.get("jobs", "reprint_minutes", "10") or 0), 120))
        except ValueError:
            return 0

    def put(self, cfg, job, data, kind, copies, title):
        mins = self.minutes(cfg)
        if not mins or len(data) > self.MAX_BYTES // 4:
            return
        with self.lock:
            self.items[job["id"]] = {"until": time.time() + mins * 60, "data": data, "kind": kind,
                                     "copies": copies, "title": title, "printer": job["printer"]}
            self._trim()

    def _trim(self):
        now = time.time()
        for k in [k for k, v in self.items.items() if v["until"] < now]:
            self.items.pop(k).clear()
        while len(self.items) > self.MAX_ITEMS or sum(len(v["data"]) for v in self.items.values()) > self.MAX_BYTES:
            self.items.popitem(last=False)[1].clear()

    def get(self, jid):
        with self.lock:
            self._trim()
            it = self.items.get(jid)
            return dict(it) if it else None

    def ids(self):
        with self.lock:
            self._trim()
            return {k: int(v["until"] - time.time()) for k, v in self.items.items()}

    def clear(self):
        with self.lock:
            for v in self.items.values():
                v.clear()
            self.items.clear()


REPRINT = ReprintStore()


def reprint_job(cfg, jid, printer=None, source="reprint", client_ip=None, user=None):
    it = REPRINT.get(jid)
    if not it:
        raise PrintError("Auftrag nicht mehr verfügbar (Inhalte werden nur kurz im Arbeitsspeicher gehalten)")
    job = print_document(cfg, it["data"], kind=it["kind"], printer=printer or it["printer"], copies=it["copies"],
                         title=it["title"], source=source, client_ip=client_ip, user=user)
    log.info("Druckjob %s erneut gedruckt als %s (%s)", jid, job["id"], job["printer"])
    return job


# --------------------------------------------------------------------------
# Freigabe der Druck-API nach IP-Adresse
# --------------------------------------------------------------------------

def api_allowed(cfg, ip):
    rules = [r.strip() for r in re.split(r"[,\s]+", cfg.get("security", "api_allow", "")) if r.strip()]
    if not rules or ip in ("127.0.0.1", "::1"):
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    for r in rules:
        net = _station_net(r)
        if net and net.version == addr.version and addr in net:
            return True
    return False


def validate_allowlist(value):
    rules = [r.strip() for r in re.split(r"[,\s]+", value or "") if r.strip()]
    for r in rules:
        if not re.match(r"^[A-Za-z0-9.:/_-]{1,100}$", r) or (not _station_net(r) and not re.match(r"^[A-Za-z][A-Za-z0-9.-]*$", r)):
            raise ValueError(f"Ungültiger Eintrag: {r} (z.B. 192.168.1.0/24, 192.168.1.23 oder empfang-pc)")
    return ", ".join(rules)


# --------------------------------------------------------------------------
# Gesundheitsstatus (für Checkmk, Uptime Kuma, Action1 …) – ohne Patientendaten
# --------------------------------------------------------------------------

def health(cfg):
    printers = cached_printers(cfg, max_age=60)
    down = [p for p in printers if p.get("status") in ("Unreachable", "Disabled")]
    warn = [p for p in printers if p.get("status") == "Warning"]
    ok = not down and not warn and not len(QUEUE)
    return {"status": "ok" if ok else "degraded", "version": VERSION, "uptime": int(time.time() - START_TIME),
            "printers": len(printers), "unreachable": len(down), "problems": len(warn), "queue": len(QUEUE)}


# --------------------------------------------------------------------------
# Benachrichtigungen (Webhook / E-Mail) bei Dauerstörungen
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# PCs (2.0.2): Arbeitsplätze an MAC / Rechnername / URL-ID wiedererkennen – auch wenn die IP wechselt.
# Nur Metadaten (Name, IP, MAC, Browser, Anzahl Drucke) – nie Inhalte. Schalter: features.pc_capture
# --------------------------------------------------------------------------

PCS_LOCK = threading.Lock()
_PC_SEEN = {}          # IP → letzte Erkennung (Zeit), damit Auflösungen nicht bei jedem Druck laufen
_PC_POOL = concurrent.futures.ThreadPoolExecutor(2, thread_name_prefix="pc")
PC_ERR = {}   # letzter Fehler der PC-Erfassung (für Diagnose)


def pcs_path(cfg):
    return os.path.join(cfg.config_dir, "pcs.json")


def load_pcs(cfg):
    d = _jread(pcs_path(cfg), {})
    return d if isinstance(d, dict) else {}


def save_pcs(cfg, pcs):
    if len(pcs) > 500:   # selten gesehene zuerst entfernen (benannte und zugeordnete bleiben)
        keep = sorted(pcs.values(), key=lambda p: (bool(p.get("name") or p.get("station")), p.get("last", "")))
        for p in keep[:len(pcs) - 500]:
            pcs.pop(p["id"], None)
    _jwrite(pcs_path(cfg), pcs)


def _proc_arp():
    out = {}
    for line in _read("/proc/net/arp").splitlines()[1:]:
        f = line.split()
        if len(f) >= 4 and f[3] != "00:00:00:00:00:00" and f[2] != "0x0":
            out[f[0]] = f[3].lower()
    return out


def gateway_ip():
    for line in _read("/proc/net/route").splitlines()[1:]:
        f = line.split()
        if len(f) > 2 and f[1] == "00000000":
            try:
                return socket.inet_ntoa(struct.pack("<L", int(f[2], 16)))
            except (ValueError, struct.error):
                pass
    return ""


def mac_for_ip(ip):
    """MAC aus dem ARP-Cache – nur im eigenen Netz sinnvoll. Die MAC des Routers wird ignoriert
    (sonst hätten alle PCs hinter einem Router dieselbe „MAC“)."""
    arp = _proc_arp()
    mac = arp.get(ip, "")
    gw = gateway_ip()
    if mac and gw and arp.get(gw) == mac and ip != gw:
        return ""
    return mac


def netbios_name(ip, timeout=0.8):
    """NetBIOS-Name eines Windows-PCs (NBSTAT, UDP 137) – ohne Zusatzpakete."""
    q = struct.pack(">HHHHHH", random.randint(0, 65535), 0, 1, 0, 0, 0) + b"\x20" + b"CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" + b"\x00" + struct.pack(">HH", 0x21, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(q, (ip, 137))
        data, _ = s.recvfrom(1024)
    except OSError:
        return ""
    finally:
        s.close()
    try:
        n = data[56]
        for i in range(n):
            e = data[57 + i * 18: 57 + (i + 1) * 18]
            name, suffix, flags = e[:15].decode("ascii", "replace").strip(), e[15], e[16]
            if suffix == 0x00 and not flags & 0x80:   # Rechnername (nicht Gruppe)
                return name
    except (IndexError, UnicodeError):
        pass
    return ""


def mdns_name(ip):
    if not shutil.which("avahi-resolve"):
        return ""
    try:
        r = subprocess.run(["avahi-resolve", "-a", ip], capture_output=True, text=True, timeout=2)
        p = r.stdout.split()
        return p[1] if len(p) >= 2 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def short_host(h):
    return (h or "").split(".")[0].upper() if h and not re.fullmatch(r"[\d.]+", h) else (h or "")


def identify_pc(ip, url_id=""):
    """Wer ist dieser PC? → {mac, host, via:[...]}. Kann ~1 s dauern (läuft im Hintergrund)."""
    via, host = [], ""
    if url_id:
        via.append("URL-ID")
    mac = mac_for_ip(ip)
    if mac:
        via.append("MAC")
    h = ptr_name(ip, wait=1.0)
    if h:
        host = h
        via.append("DNS")
    nb = netbios_name(ip)
    if nb:
        host = host or nb
        via.append("NetBIOS")
    if not host:
        md = mdns_name(ip)
        if md:
            host = md
            via.append("mDNS")
    return {"mac": mac, "host": host, "via": via}


def _pc_key(info, ip, url_id):
    if url_id:
        return "id:" + re.sub(r"[^A-Za-z0-9_.-]", "", url_id)[:40].lower()
    if info.get("mac"):
        return "mac:" + info["mac"]
    if info.get("host"):
        return "host:" + short_host(info["host"]).lower()
    return "ip:" + ip


def find_pc(pcs, ip="", mac="", host="", url_id=""):
    if url_id:
        p = pcs.get("id:" + re.sub(r"[^A-Za-z0-9_.-]", "", url_id)[:40].lower())
        if p:
            return p
    if mac and "mac:" + mac in pcs:
        return pcs["mac:" + mac]
    if host:
        hs = short_host(host).lower()
        for p in pcs.values():
            if p.get("host") and short_host(p["host"]).lower() == hs:
                return p
    if ip:
        cands = [p for p in pcs.values() if p.get("ip") == ip]
        if cands:
            return max(cands, key=lambda p: p.get("last", ""))
    return None


def note_pc(cfg, ip, agent="", url_id="", printed=True):
    """Bei jedem Druck (im Hintergrund): PC erkennen und Liste aktualisieren. Höchstens alle 10 Min. pro IP neu auflösen."""
    if not ip or not cfg.getbool("features", "pc_capture") or ip in ("127.0.0.1", "::1"):
        return
    ip = ip[7:] if ip.startswith("::ffff:") else ip
    now = time.time()
    fresh = now - _PC_SEEN.get((ip, url_id), 0) < 600

    def work():
        info = {"mac": "", "host": "", "via": ["URL-ID"] if url_id else []} if fresh else identify_pc(ip, url_id)
        with PCS_LOCK:
            pcs = load_pcs(cfg)
            p = find_pc(pcs, ip, info["mac"], info["host"], url_id) if not fresh else find_pc(pcs, ip, url_id=url_id)
            if p is None:
                if fresh:   # schon kürzlich erfasst, aber nicht gefunden (z.B. gelöscht) → neu auflösen
                    info.update(identify_pc(ip, url_id))
                key = _pc_key(info, ip, url_id)
                p = pcs.setdefault(key, {"id": key, "first": datetime.datetime.now().isoformat(timespec="seconds"),
                                         "prints": 0, "name": "", "station": "", "ignored": False})
            if p.get("ignored"):
                return
            if p.get("ip") and p["ip"] != ip:
                p["ip_prev"] = p["ip"]
            p["ip"] = ip
            for k in ("mac", "host"):
                if info.get(k):
                    p[k] = info[k]
            if info.get("via"):
                p["via"] = sorted(set(p.get("via", [])) | set(info["via"]))
            if agent:
                p["browser"] = ua_info(agent)
            p["last"] = datetime.datetime.now().isoformat(timespec="seconds")
            if printed:
                p["prints"] = int(p.get("prints", 0)) + 1
            save_pcs(cfg, pcs)
        _PC_SEEN[(ip, url_id)] = now

    def safe():
        try:
            work()
        except Exception as e:      # z.B. pcs.json nicht schreibbar – sichtbar im Log statt still verloren
            log.warning("PC-Erfassung fehlgeschlagen (%s): %s", ip, e)
            PC_ERR.update(when=time.time(), error=str(e)[:200])
    try:
        _PC_POOL.submit(safe)
    except RuntimeError:
        pass


def pc_station(cfg, ip):
    """Arbeitsplatz über die PC-Liste (MAC/Rechnername) – greift, wenn die IP gewechselt hat."""
    if not cfg.getbool("features", "pc_capture"):
        return None
    with PCS_LOCK:
        p = find_pc(load_pcs(cfg), ip=ip, mac=mac_for_ip(ip))   # MAC sofort aus dem ARP-Cache: neue IP? trotzdem erkannt
    if not p or not p.get("station") or p.get("ignored"):
        return None
    return next((s for s in load_stations(cfg) if s["name"] == p["station"]), None)


def pcs_list(cfg):
    with PCS_LOCK:
        pcs = load_pcs(cfg)
    out = []
    for p in pcs.values():
        st = p.get("station") or ((match_station(cfg, p.get("ip")) or {}).get("name", "") if p.get("ip") else "")
        out.append({**p, "display": p.get("name") or short_host(p.get("host")) or p.get("ip", ""),
                    "station_effective": st, "cert": p.get("cert", "")})
    out.sort(key=lambda p: (p.get("ignored", False), -(int(p.get("prints", 0))), p["display"].lower()))
    return out


def pc_action(cfg, action, pid, value=""):
    with PCS_LOCK:
        pcs = load_pcs(cfg)
        p = pcs.get(pid)
        if not p:
            # auch per Name, Rechnername, IP oder MAC (für die Shell)
            v = pid.lower()
            p = next((x for x in pcs.values() if v in (x.get("name", "").lower(), short_host(x.get("host")).lower(),
                                                        x.get("ip", ""), x.get("mac", ""))), None)
            if not p:
                raise ValueError(f"PC „{pid}“ nicht gefunden")
        if action == "rename":
            p["name"] = _clean_text(value, 40)
        elif action == "assign":
            if value and value not in {s["name"] for s in load_stations(cfg)}:
                raise ValueError(f"Arbeitsplatz „{value}“ gibt es nicht")
            p["station"] = value
        elif action == "ignore":
            p["ignored"] = True
        elif action == "unignore":
            p["ignored"] = False
        elif action == "remove":
            pcs.pop(p["id"], None)
        else:
            raise ValueError(f"Unbekannte Aktion: {action}")
        save_pcs(cfg, pcs)
        return p



TICKET_URGENCY = {"normal": "Normal", "hoch": "Hoch – stört den Praxisbetrieb", "dringend": "Dringend – Drucken geht nicht"}


def ticket_to(cfg):
    return (cfg.get("ticket", "email") or cfg.get("status", "support_email") or "").strip()


def build_ticket(cfg, data):
    """Support-Ticket als E-Mail: vorausgefüllt aus Praxis-Stammdaten, optional Diagnose/Geräteinfos.
    Nie Druckinhalte oder Patientendaten – nur das, was der Supporter einträgt plus Technik."""
    subj = _clean_text(data.get("subject"), 120)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(data.get("text") or "")).strip()[:4000]
    if not subj or not text:
        raise ValueError("Bitte Betreff und Beschreibung ausfüllen")
    urg = TICKET_URGENCY.get(str(data.get("urgency") or "normal"), "Normal")
    px = load_praxis(cfg)
    host = socket.gethostname()
    lines = [text, "", "─" * 40, f"Dringlichkeit: {urg}", ""]
    lines.append("Praxis")
    for k, lab, _ in PRAXIS_FIELDS:
        if px.get(k):
            lines.append(f"  {lab}: {px[k]}")
    callback = _clean_text(data.get("callback"), 160)
    if callback:
        lines.append(f"  Rückruf an: {callback}")
    lines.append(f"  Gerät: {host} · LinPrint {VERSION}")
    who = _clean_text(data.get("author"), 80)
    if who:
        lines.append(f"  Erfasst von: {who}")
    if data.get("with_info"):
        lines += ["", "Geräte-Infos", textwrap.indent(info_text(cfg), "  ")]
    if data.get("with_doctor"):
        lines += ["", "Diagnose"]
        for c in doctor(cfg):
            mark = {"ok": "✓", "warn": "!", "error": "✗"}.get(c.get("level"), "·")
            lines.append(f"  {mark} {c.get('check')}: {c.get('detail')}")
    if data.get("with_errors"):
        errs = [j for j in history_jobs(cfg, 50) if j.get("status") == "error"][:10]
        lines += ["", "Letzte Druckfehler (nur Zeit, Drucker, Fehler – keine Inhalte)"]
        lines += [f"  {j.get('time', '').replace('T', ' ')}  {j.get('printer')}: {j.get('message', '')[:140]}" for j in errs] or ["  keine"]
    site = px.get("name") or cfg.get("general", "site_name") or host
    prefix = f"[{px['customer_no']}] " if px.get("customer_no") else ""
    return {"to": ticket_to(cfg), "subject": f"{prefix}LinPrint {site}: {subj}", "body": "\n".join(lines),
            "reply_to": px.get("email", "")}


def send_ticket(cfg, data, user="-"):
    t = build_ticket(cfg, data)
    if not t["to"]:
        raise PrintError("Keine Ticket-Adresse – unter Statusseite die E-Mail des Supports eintragen")
    send_mail(cfg, t["to"], t["subject"], t["body"] + f"\n\n-- \nGesendet von LinPrint {VERSION} ({socket.gethostname()})",
              reply_to=t["reply_to"])
    log_audit(cfg, user, "ADMIN", "TICKET_SENT", {"to": t["to"], "subject": t["subject"]})
    return t


def cmd_ticket(cfg, args):
    data = {"subject": args.subject, "text": args.text or (sys.stdin.read() if not sys.stdin.isatty() else ""),
            "urgency": args.urgency, "with_info": True, "with_doctor": args.diagnose, "with_errors": True,
            "author": actor()}
    try:
        t = build_ticket(cfg, data)
    except ValueError as e:
        raise SystemExit(f"{e} – Aufruf: linprint ticket --subject \"…\" --text \"…\"")
    print(color("1", f"An: {t['to'] or '– keine Adresse –'}\nBetreff: {t['subject']}\n"))
    print(t["body"])
    if args.dry_run:
        return
    if not args.yes and not ask_confirm("\n  Ticket senden?"):
        raise SystemExit("Nicht gesendet.")
    try:
        send_ticket(cfg, data, actor())
    except (PrintError, OSError) as e:
        raise SystemExit(f"Senden fehlgeschlagen: {e}")
    ok(f"Ticket gesendet an {t['to']}")


def cmd_pc(cfg, args):
    a = args.action
    if a == "list":
        rows = pcs_list(cfg)
        if not cfg.getbool("features", "pc_capture"):
            print(color("33", "PC-Erfassung ist aus – einschalten: sudo linprint feature pc_capture on"))
        if not rows:
            print("Noch keine PCs erfasst (erscheinen nach dem ersten Druck).")
            return
        print(color("1", f"{'Name':<18}{'Rechnername':<18}{'IP':<16}{'MAC':<19}{'Erkannt über':<20}{'Drucke':>7}  Arbeitsplatz"))
        for p in rows:
            line = (f"{p['display'][:17]:<18}{short_host(p.get('host'))[:17]:<18}{p.get('ip', ''):<16}{p.get('mac', '') or '–':<19}"
                    f"{', '.join(p.get('via', [])) or '–':<20}{p.get('prints', 0):>7}  {p['station_effective'] or '–'}")
            print(color("2", line + "  (ignoriert)") if p.get("ignored") else line)
        return
    need_root(f"pc {a}", console=True)
    if not args.pc:
        raise SystemExit(f"Aufruf: linprint pc {a} PC   (PC = Name, Rechnername, IP oder MAC – Liste: linprint pc)")
    if a == "rename" and args.value is None:
        raise SystemExit(f"Aufruf: linprint pc {a} PC " + ("NAME" if a == "rename" else "ARBEITSPLATZ"))
    p = pc_action(cfg, a, args.pc, args.value or "")
    log_audit(cfg, actor(), "ADMIN", "PC_" + a.upper(), {"pc": p["id"], "value": args.value or "", "via": "shell"})
    ok({"rename": f"Name vergeben: {p.get('name')}", "assign": f"Arbeitsplatz: {p.get('station') or '–'}",
        "ignore": "wird ignoriert", "unignore": "wird wieder erfasst", "remove": "entfernt"}[a])



def send_mail(cfg, to, subject, body, reply_to=""):
    """E-Mail über den SMTP-Server aus den Benachrichtigungen (alerts.smtp_*)."""
    import smtplib
    from email.message import EmailMessage
    if not cfg.get("alerts", "smtp_host"):
        raise PrintError("Kein SMTP-Server eingetragen (Einstellungen → Benachrichtigungen)")
    host = socket.gethostname()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.get("alerts", "email_from") or cfg.get("alerts", "smtp_user") or f"linprint@{host}"
    msg["To"] = to
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)
    port = int(cfg.get("alerts", "smtp_port", "587") or 587)
    cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with cls(cfg.get("alerts", "smtp_host"), port, timeout=15) as s:
        if port != 465 and cfg.getbool("alerts", "smtp_starttls"):
            s.starttls(context=ssl.create_default_context())
        if cfg.get("alerts", "smtp_user"):
            s.login(cfg.get("alerts", "smtp_user"), cfg.get("alerts", "smtp_password"))
        s.send_message(msg)



# --------------------------------------------------------------------------
# Überwachung (2.0.2): NinjaOne, Action1, Checkmk, Uptime Kuma – je ein Schalter, Standard aus.
# Gemeinsame Grundlage: rmm_status() → Stufe 0/1/2 + Text. Nur Zähler und Zustände, keine Druckdaten.
# --------------------------------------------------------------------------

RMM_AGENTS = {   # Schalter → Pfade, an denen der Agent zu erkennen ist
    "ninjaone": ["/opt/NinjaRMMAgent"],
    "action1": ["/opt/action1", "/var/lib/action1", "/etc/systemd/system/action1_agent.service"],
    "checkmk": ["/usr/bin/check_mk_agent", "/usr/lib/check_mk_agent"],
}
NINJA_CLI = "/opt/NinjaRMMAgent/programdata/ninjarmm-cli"
CHECKMK_LOCAL = "/usr/lib/check_mk_agent/local/linprint"


def rmm_agent_present(name):
    return any(os.path.exists(p) for p in RMM_AGENTS.get(name, []))


def rmm_status(cfg):
    """(Stufe 0=OK 1=Warnung 2=Kritisch, Kurztext, Details) – für alle Überwachungen gleich."""
    h = health(cfg)
    lvl, parts = 0, []
    if h["unreachable"]:
        lvl, parts = 2, parts + [f"{h['unreachable']} Drucker nicht erreichbar"]
    if h["problems"]:
        lvl = max(lvl, 1)
        parts.append(f"{h['problems']} Drucker mit Störung")
    if h["queue"]:
        lvl = max(lvl, 1)
        parts.append(f"{h['queue']} Aufträge warten")
    ci = cert_info(cfg.cert_file) if os.path.exists(cfg.cert_file) else None
    if ci and ci["days_left"] < 14:
        lvl = max(lvl, 1)
        parts.append(f"Zertifikat läuft in {ci['days_left']} Tagen ab")
    if UPDATE.get("available"):
        parts.append(f"Update {UPDATE.get('latest')} verfügbar")
    text = "; ".join(parts) or f"{h['printers']} Drucker bereit"
    return lvl, text, {**h, "today": STATS.today_total(), "today_pages": STATS.today_total("pages")}


def rmm_write_files(cfg):
    """Statusdateien für Skripte der RMM-Agenten (Action1, NinjaOne-Skripte, Checkmk) – jede Minute."""
    d = os.path.join(cfg.root, "rmm")
    try:
        os.makedirs(d, mode=0o755, exist_ok=True)
        lvl, text, data = rmm_status(cfg)
        _jwrite(os.path.join(d, "status.json"), {"level": lvl, "text": text, "time": datetime.datetime.now().isoformat(timespec="seconds"), **data})
        os.chmod(os.path.join(d, "status.json"), 0o644)
        if cfg.getbool("rmm", "checkmk"):
            perf = f"printers={data['printers']}|unreachable={data['unreachable']}|queue={data['queue']}|labels_today={data['today']}"
            with open(os.path.join(d, "checkmk.txt.tmp"), "w") as f:
                f.write(f"{lvl} LinPrint {perf} {text} (LinPrint {VERSION})\n")
            os.replace(os.path.join(d, "checkmk.txt.tmp"), os.path.join(d, "checkmk.txt"))
            os.chmod(os.path.join(d, "checkmk.txt"), 0o644)
        if cfg.getbool("rmm", "ninjaone") and os.access(NINJA_CLI, os.X_OK):
            field = cfg.get("rmm", "ninja_field") or "linprintStatus"
            subprocess.run([NINJA_CLI, "set", field, f"{['OK', 'WARN', 'CRIT'][lvl]} {text}"[:200]],
                           capture_output=True, timeout=15)
    except Exception as e:
        log.debug("RMM-Statusdateien: %s", e)


def kuma_push(cfg):
    url = (cfg.get("rmm", "kuma_push_url") or "").strip()
    if not (cfg.getbool("rmm", "kuma") and url.startswith("https://")):
        return
    lvl, text, _ = rmm_status(cfg)
    sep = "&" if "?" in url else "?"
    q = urllib.parse.urlencode({"status": "down" if lvl == 2 else "up", "msg": text[:120], "ping": ""})
    try:
        with urllib.request.urlopen(url.split("?")[0] + "?" + q if "status=" in url else url + sep + q, timeout=10) as r:
            r.read(200)
    except Exception as e:
        log.debug("Uptime-Kuma-Push: %s", e)


def checkmk_install(cfg):
    """Local Check für den Checkmk-Agenten ablegen (root)."""
    os.makedirs(os.path.dirname(CHECKMK_LOCAL), exist_ok=True)
    with open(CHECKMK_LOCAL, "w") as f:
        f.write(f"#!/bin/sh\n# LinPrint – Status für Checkmk (wird jede Minute vom Dienst aktualisiert)\n"
                f"f={cfg.root}/rmm/checkmk.txt\n"
                f"if [ -f \"$f\" ] && [ $(( $(date +%s) - $(stat -c %Y \"$f\") )) -lt 300 ]; then cat \"$f\"; "
                f"else echo '2 LinPrint - LinPrint-Dienst liefert keinen Status'; fi\n")
    os.chmod(CHECKMK_LOCAL, 0o755)
    return CHECKMK_LOCAL


def cmd_rmm(cfg, args):
    a = args.action
    if a == "status":
        s = internal_call(cfg, "/internal/rmm") if fetch_summary(cfg) else None   # aktuelle Werte vom Dienst
        if s:
            lvl, text = int(s.get("level", 2)), s.get("text", "?")
        else:
            lvl, text = 2, "LinPrint-Dienst läuft nicht"
        print(f"{['OK', 'WARN', 'CRIT'][lvl]} - {text}")
        raise SystemExit(lvl)
    if a == "show":
        print(color("1", "Überwachung (RMM)\n"))
        for k, lab in (("ninjaone", "NinjaOne"), ("action1", "Action1"), ("checkmk", "Checkmk"), ("kuma", "Uptime Kuma")):
            on = cfg.getbool("rmm", k)
            agent = "" if k == "kuma" else (color("2", "  Agent gefunden") if rmm_agent_present(k) else color("2", "  kein Agent"))
            print(f"  {lab:<13} {color('32', 'Ein') if on else color('2', 'Aus')}{agent}")
        print(color("2", "\n  Ein/aus: sudo linprint feature rmm_ninjaone on|off  ·  Status für Skripte: linprint rmm status (Exit 0/1/2)"))
        return
    if a == "checkmk-install":
        need_root("rmm checkmk-install")
        ok(f"Checkmk Local Check abgelegt: {checkmk_install(cfg)}")
        cfg.set("rmm", "checkmk", "true")
        cfg.save()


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


# --------------------------------------------------------------------------
# Eigene Zertifizierungsstelle (2.0.2): Stammzertifikat, das NUR für dieses Gerät gilt (Name Constraints).
# Einmal auf den PCs eintragen – Erneuerungen des Serverzertifikats brauchen danach keinen Import mehr.
# Umstellung nur per Knopf / sudo linprint cert ca; zurück mit cert self.
# --------------------------------------------------------------------------

CA_SERVER_DAYS = 397


def ca_paths(cfg):
    d = os.path.join(cfg.root, "config", "https")
    return os.path.join(d, "ca.crt"), os.path.join(d, "ca.key")


def cert_mode(cfg):
    ca_crt, _ = ca_paths(cfg)
    return "ca" if cfg.get("security", "cert_mode") == "ca" and os.path.exists(ca_crt) else "self"


def trust_anchor(cfg):
    """Datei, die auf den PCs eingetragen werden muss (Stammzertifikat bzw. bisheriges Serverzertifikat)."""
    return ca_paths(cfg)[0] if cert_mode(cfg) == "ca" else cfg.cert_file


def _ossl(args, what):
    r = subprocess.run(["openssl"] + args, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise PrintError(f"{what} fehlgeschlagen: {r.stderr.strip()[:300]}")
    return r.stdout


def ca_constraints():
    """Erlaubte Namen der CA: Hostname(n), .local, localhost und die eigenen Netze – sonst nichts."""
    host = socket.gethostname()
    names = [f"DNS:{host}", f"DNS:{host}.local", "DNS:localhost"]
    fqdn = socket.getfqdn()
    if fqdn and "." in fqdn and fqdn != host:
        names.append(f"DNS:{fqdn}")
    nets = {str(n[1]) for n in local_networks()} | {"127.0.0.0/8"}
    for net in sorted(nets):
        n = ipaddress.ip_network(net, strict=False)
        if n.version == 4:
            names.append(f"IP:{n.network_address}/{n.netmask}")
    return names


def ca_create(cfg, days=3650):
    if not shutil.which("openssl"):
        raise PrintError("openssl ist nicht installiert")
    ca_crt, ca_key = ca_paths(cfg)
    os.makedirs(os.path.dirname(ca_crt), exist_ok=True)
    host = socket.gethostname()
    perm = ",".join("permitted;" + n for n in ca_constraints())
    _ossl(["req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-sha256", "-nodes",
           "-days", str(days), "-keyout", ca_key, "-out", ca_crt,
           "-subj", f"/CN=LinPrint CA {host}/O=LinPrint",
           "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
           "-addext", "keyUsage=critical,keyCertSign,cRLSign",
           "-addext", f"nameConstraints=critical,{perm}"], "Zertifizierungsstelle erstellen")
    os.chmod(ca_key, 0o600)
    os.chmod(ca_crt, 0o644)
    own(ca_key)
    own(ca_crt)
    return ca_crt


def ca_issue_server(cfg, days=CA_SERVER_DAYS):
    """Serverzertifikat von der eigenen CA (Kette: Server + CA in server.crt)."""
    ca_crt, ca_key = ca_paths(cfg)
    host = socket.gethostname()
    nets = [ipaddress.ip_network(a[3:], strict=False) for a in ca_constraints() if a.startswith("IP:")]
    ips = [ip for ip in local_ips() if ":" not in ip and any(ipaddress.ip_address(ip) in n for n in nets)]
    sans = ["DNS:localhost", f"DNS:{host}", f"DNS:{host}.local"] + [f"IP:{ip}" for ip in ips]
    fqdn = socket.getfqdn()
    if fqdn and "." in fqdn and fqdn != host:
        sans.append(f"DNS:{fqdn}")
    sans = list(dict.fromkeys(sans))
    d = tempfile.mkdtemp(prefix="linprint-ca-")
    try:
        key, csr, ext, crt = (os.path.join(d, x) for x in ("s.key", "s.csr", "s.ext", "s.crt"))
        _ossl(["req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", key, "-out", csr,
               "-subj", f"/CN={host}/O=LinPrint"], "Schlüssel erstellen")
        with open(ext, "w") as f:
            f.write("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                    "extendedKeyUsage=serverAuth\nsubjectAltName=" + ",".join(sans) + "\n")
        _ossl(["x509", "-req", "-in", csr, "-CA", ca_crt, "-CAkey", ca_key, "-CAcreateserial", "-sha256",
               "-days", str(days), "-extfile", ext, "-out", crt], "Serverzertifikat ausstellen")
        backup = cfg.cert_file + ".self"
        if cert_mode(cfg) != "ca" and os.path.exists(cfg.cert_file) and not os.path.exists(backup):
            shutil.copy2(cfg.cert_file, backup)          # bisheriges Zertifikat für „zurück“
            shutil.copy2(cfg.key_file, cfg.key_file + ".self")
        with open(cfg.cert_file + ".tmp", "w") as f:
            f.write(_read(crt) + _read(ca_crt))
        shutil.copy2(key, cfg.key_file + ".tmp")
        os.replace(cfg.key_file + ".tmp", cfg.key_file)
        os.replace(cfg.cert_file + ".tmp", cfg.cert_file)
        os.chmod(cfg.key_file, 0o600)
        os.chmod(cfg.cert_file, 0o644)
        own(cfg.key_file)
        own(cfg.cert_file)
        srl = os.path.join(os.path.dirname(ca_crt), "ca.srl")
        if os.path.exists(srl):
            own(srl)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return sans


def ca_enable(cfg, user="-"):
    """Umstellung per Knopf: CA anlegen (falls nötig), Serverzertifikat ausstellen, Dienst neu starten."""
    ca_crt, _ = ca_paths(cfg)
    if not os.path.exists(ca_crt):
        ca_create(cfg)
    sans = ca_issue_server(cfg)
    cfg.set("security", "cert_mode", "ca")
    cfg.save()
    log_audit(cfg, user, "ADMIN", "CERT_CA_ENABLED", {"san": sans})
    return sans


def ca_disable(cfg, user="-"):
    """Zurück auf das bisherige (selbst signierte) Zertifikat."""
    b = cfg.cert_file + ".self"
    if os.path.exists(b) and os.path.exists(cfg.key_file + ".self"):
        shutil.copy2(b, cfg.cert_file)
        shutil.copy2(cfg.key_file + ".self", cfg.key_file)
        own(cfg.cert_file)
        own(cfg.key_file)
    else:
        generate_cert(cfg)
    cfg.set("security", "cert_mode", "self")
    cfg.save()
    log_audit(cfg, user, "ADMIN", "CERT_CA_DISABLED", {})


def ca_renew_if_due(cfg):
    """Im Hintergrund (täglich): Serverzertifikat 30 Tage vor Ablauf von der CA erneuern – PCs müssen nichts tun."""
    if cert_mode(cfg) != "ca":
        return False
    ci = cert_info(cfg.cert_file)
    missing = [ip for ip in local_ips() if ci and ip not in ci["san"] and not ip.startswith("127.")]
    if ci and ci["days_left"] > 30 and not missing:
        return False
    ca_issue_server(cfg)
    ni = cert_info(cfg.cert_file)
    NOTICES.add("HTTPS-Zertifikat erneuert",
                f"Gültig bis {ni['expires']:%d.%m.%Y}. Ausgestellt von der eigenen Zertifizierungsstelle – auf den PCs ist nichts zu tun.",
                "#tls-card", "info")
    log_audit(cfg, "system", "ADMIN", "CERT_RENEWED", {"expires": f"{ni['expires']:%Y-%m-%d}"})
    return True


def cert_fingerprint(path):
    try:
        pem = _read(path)
        m = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", pem, re.S)
        der = ssl.PEM_cert_to_DER_cert(m.group(0))
        h = hashlib.sha256(der).hexdigest().upper()
        return ":".join(h[i:i + 2] for i in range(0, len(h), 2)), der
    except Exception:
        return "", b""


def cert_distribution(cfg):
    """Alles für das Verteilen: Links, Fingerabdruck, Befehle für RMM/GPO."""
    fp, _ = cert_fingerprint(trust_anchor(cfg))
    ip = primary_ip()
    port = cfg.get("network", "web_port_https") if cfg.getbool("network", "https_enabled") else cfg.get("network", "web_port_http")
    scheme = "https" if cfg.getbool("network", "https_enabled") else "http"
    base = f"{scheme}://{ip}:{port}"
    name = "linprint-ca.cer" if cert_mode(cfg) == "ca" else "linprint.cer"
    return {"mode": cert_mode(cfg), "fingerprint": fp, "page": f"{base}/zertifikat", "file": f"{base}/zertifikat/{name}",
            "name": name,
            "ps_user": f"Import-Certificate -FilePath .\\{name} -CertStoreLocation Cert:\\CurrentUser\\Root",
            "ps_machine": f"Import-Certificate -FilePath .\\{name} -CertStoreLocation Cert:\\LocalMachine\\Root",
            "certutil": f"certutil -addstore -f Root {name}",
            "rmm": (f"$f=\"$env:TEMP\\{name}\"; Invoke-WebRequest -Uri '{base}/zertifikat/{name}' -OutFile $f "
                    f"-SkipCertificateCheck; certutil -addstore -f Root $f"),
            "gpo": "Gruppenrichtlinie: Computerkonfiguration → Richtlinien → Windows-Einstellungen → Sicherheitseinstellungen "
                   "→ Richtlinien für öffentliche Schlüssel → Vertrauenswürdige Stammzertifizierungsstellen → Importieren"}


CERT_PAGE = r"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LinPrint – Zertifikat</title><style>body{font:15px/1.55 system-ui,sans-serif;max-width:760px;margin:30px auto;padding:0 18px;color:#1d2530;background:#f5f7f9}
h1{font-size:22px}code,.fp{font:13px ui-monospace,monospace;background:#e8edf1;padding:2px 6px;border-radius:4px;word-break:break-all}
.btn{display:inline-block;background:#0f766e;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:600;margin:6px 0}
.box{background:#fff;border:1px solid #d8dee4;border-radius:10px;padding:14px 18px;margin:14px 0}ol{padding-left:20px}small{color:#5b6672}</style></head><body>
<h1>Zertifikat für LinPrint ({{host}})</h1>
<p>Damit der Browser die Druckverbindung zu LinPrint ohne Warnung zulässt, muss dieses {{what}} auf dem PC eingetragen werden – einmalig.</p>
<p><a class="btn" href="/zertifikat/{{name}}" download>{{name}} herunterladen</a></p>
<div class="box"><b>Fingerabdruck (SHA-256) zum Vergleichen:</b><br><span class="fp">{{fp}}</span></div>
<div class="box"><b>Windows – ohne Administratorrechte (nur dieser Benutzer)</b><ol>
<li>Datei öffnen (Doppelklick) → <i>Zertifikat installieren…</i></li><li><i>Aktueller Benutzer</i> → Weiter</li>
<li><i>Alle Zertifikate in folgendem Speicher speichern</i> → Durchsuchen → <i>Vertrauenswürdige Stammzertifizierungsstellen</i></li>
<li>Fertig stellen, Sicherheitswarnung mit <i>Ja</i> bestätigen (Fingerabdruck vergleichen). Browser neu starten.</li></ol>
<small>Für alle Benutzer eines PCs: <i>Lokaler Computer</i> wählen (Administrator nötig). Für viele PCs: per RMM oder Gruppenrichtlinie (Anleitung in der LinPrint-Verwaltung).</small></div>
<div class="box"><b>Firefox</b>: Einstellungen → Datenschutz &amp; Sicherheit → Zertifikate anzeigen → Zertifizierungsstellen → Importieren.</div>
<p><small>{{note}}</small></p></body></html>"""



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
"""LinPrint Boot-Helfer (root). Aufgaben:
  (ohne Argument, beim Start)  Boot-Partition: linprint-firstboot/ (Erstinstallation, Admin, RMM-Skripte),
                               linprint-netz.txt (IP), linprint-web-an (Notausgang Weboberfläche)
  --apply-request              IP-Änderung aus der Weboberfläche (/opt/linprint/netz-request.json)
Bei jeder IP-Änderung: Rückkehr zur alten Einstellung nach 120 s, wenn nicht bestätigt."""
import ipaddress, json, os, re, shutil, subprocess, sys, time

ROOT = "/opt/linprint"
LP = ["/usr/bin/python3", ROOT + "/linprint.py", "--root", ROOT]
STATE = ROOT + "/netz-state.json"
CONFIRM = ROOT + "/netz-confirm"
FALLBACK = %d


def boot_dir():
    for d in ("/boot/firmware", "/boot"):
        if os.path.ismount(d) or os.path.exists(d + "/config.txt"):
            return d
    return "/boot"


def log(msg, where=None):
    line = time.strftime("%%Y-%%m-%%d %%H:%%M:%%S ") + msg
    print(line, flush=True)
    if where:
        try:
            with open(where, "a", encoding="utf-8") as f:
                f.write(line + "\r\n")
        except OSError:
            pass


def run(cmd, timeout=120, inp=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=inp)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)


def write_state(d):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, STATE)
    os.chmod(STATE, 0o644)


# ---------- Netzwerk (nur NetworkManager) ----------
def nm_con():
    rc, out = run(["nmcli", "-t", "-f", "NAME,DEVICE,TYPE", "connection", "show", "--active"], 15)
    for ln in out.splitlines():
        p = ln.split(":")
        if len(p) >= 3 and p[1] and p[1] != "lo" and "ethernet" in p[2]:
            return p[0]
    for ln in out.splitlines():
        p = ln.split(":")
        if len(p) >= 3 and p[1] and p[1] != "lo":
            return p[0]
    return ""


def nm_get(con):
    rc, out = run(["nmcli", "-t", "-g", "ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv4.ignore-auto-dns",
                   "connection", "show", con], 15)
    v = (out.splitlines() + [""] * 5)[:5]
    return dict(zip(["ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns", "ipv4.ignore-auto-dns"], v))


def nm_set(con, vals):
    args = []
    order = ["ipv4.method"] if vals.get("ipv4.method") == "auto" else []
    for k in order + [k for k in vals if k not in order]:
        args += [k, vals[k]]
    rc, out = run(["nmcli", "connection", "modify", con] + args, 30)
    if rc != 0:
        raise RuntimeError("NetworkManager: " + out[:200])
    run(["nmcli", "connection", "up", con], 60)


def validate(req):
    """Nur geprüfte Werte – nichts aus der Anfrage wird als Befehl ausgeführt."""
    out = {"mode": req.get("mode")}
    if out["mode"] not in ("dhcp", "static"):
        raise ValueError("MODUS muss dhcp oder statisch sein")
    if out["mode"] == "static":
        ip = ipaddress.ip_interface(str(req.get("ip", "")) if "/" in str(req.get("ip", "")) else str(req.get("ip", "")) + "/24")
        gw = ipaddress.ip_address(str(req.get("gateway", "")))
        if ip.version != 4 or gw not in ip.network:
            raise ValueError("Gateway liegt nicht im Netz der IP-Adresse")
        dns = [str(ipaddress.ip_address(x)) for x in re.split(r"[,\s]+", str(req.get("dns") or gw)) if x][:3]
        out.update(ip=str(ip), gateway=str(gw), dns=dns)
    hn = str(req.get("hostname") or "").strip()
    if hn:
        if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?", hn):
            raise ValueError("Ungültiger Hostname")
        out["hostname"] = hn
    return out


def set_hostname(name):
    run(["hostnamectl", "set-hostname", name], 15)
    hosts = open("/etc/hosts").read()
    hosts = re.sub(r"^127\.0\.1\.1\s.*$", "127.0.1.1\t" + name, hosts, flags=re.M) if re.search(r"^127\.0\.1\.1\s", hosts, re.M) \
        else hosts + "\n127.0.1.1\t" + name + "\n"
    with open("/etc/hosts", "w") as f:
        f.write(hosts)
    run(["systemctl", "restart", "avahi-daemon"], 20)


def default_gw():
    rc, out = run(["ip", "-4", "route", "show", "default"], 5)
    m = re.search(r"default via (\S+)", out)
    return m.group(1) if m else ""


def gateway_ok(gw, wait):
    end = time.time() + wait
    while time.time() < end:
        if gw and run(["ping", "-c", "1", "-W", "1", gw], 5)[0] == 0:
            return True
        time.sleep(2)
    return False


def apply_net(v, source, logf=None, auto_confirm=False):
    """Übernehmen mit Sicherheitsnetz: ohne Bestätigung (Web) bzw. ohne Gateway (Datei) nach FALLBACK s zurück."""
    con = nm_con()
    if not con or not shutil.which("nmcli"):
        raise RuntimeError("Keine aktive NetworkManager-Verbindung – IP bitte in der Shell ändern (linprint net set)")
    old = nm_get(con)
    if v["mode"] == "static":
        new = {"ipv4.method": "manual", "ipv4.addresses": v["ip"], "ipv4.gateway": v["gateway"],
               "ipv4.dns": ",".join(v["dns"]), "ipv4.ignore-auto-dns": "yes"}
    else:
        new = {"ipv4.method": "auto", "ipv4.addresses": "", "ipv4.gateway": "", "ipv4.dns": "", "ipv4.ignore-auto-dns": "no"}
    try:
        os.remove(CONFIRM)
    except OSError:
        pass
    deadline = time.time() + FALLBACK
    write_state({"state": "pending", "source": source, "new": v, "old": old, "deadline": deadline})
    log(f"IP-Änderung ({source}): {v} – Rückkehr in {FALLBACK} s ohne Bestätigung", logf)
    nm_set(con, new)
    if v.get("hostname"):
        set_hostname(v["hostname"])
    ok = False
    while time.time() < deadline:
        if os.path.exists(CONFIRM):
            ok = True
            break
        if auto_confirm:   # Datei auf der Boot-Partition: bestätigt, sobald das Gateway antwortet
            gw = v.get("gateway") if v["mode"] == "static" else default_gw()
            if gw and gateway_ok(gw, 3):
                ok = True
                break
        time.sleep(2)
    if ok:
        write_state({"state": "confirmed", "source": source, "new": v, "time": time.time()})
        log("IP-Änderung bestätigt – bleibt dauerhaft.", logf)
        run(["systemctl", "try-restart", "linprint"], 60)   # neues Zertifikat/Adressen laden
        return True
    log("Keine Bestätigung – alte Netzwerkeinstellungen werden wiederhergestellt.", logf)
    nm_set(con, old)
    write_state({"state": "reverted", "source": source, "new": v, "old": old, "time": time.time()})
    return False


def parse_netz(text):
    d = {}
    for ln in text.splitlines():
        ln = ln.split("#", 1)[0].strip()
        if "=" in ln:
            k, _, val = ln.partition("=")
            d[k.strip().upper()] = val.strip()
    mode = d.get("MODUS", "").lower()
    return {"mode": {"statisch": "static", "static": "static", "fest": "static", "dhcp": "dhcp"}.get(mode, mode),
            "ip": d.get("IP", ""), "gateway": d.get("GATEWAY", ""), "dns": d.get("DNS", ""), "hostname": d.get("HOSTNAME", "")}


# ---------- Boot-Partition ----------
def firstboot(bd):
    fb = os.path.join(bd, "linprint-firstboot")
    logf = os.path.join(fb, "protokoll.txt") if os.path.isdir(fb) else None
    inst = "/opt/linprint-install"
    debs = sorted(f for f in os.listdir(inst) if f.endswith(".deb")) if os.path.isdir(inst) else []
    if debs and run(["dpkg", "-s", "linprint"], 20)[0] != 0:
        log("Erstinstallation von LinPrint …", logf)
        for i in range(30):   # auf Netzwerk warten (max. 5 Min.)
            if run(["getent", "hosts", "deb.debian.org"], 10)[0] == 0:
                break
            time.sleep(10)
        run(["apt-get", "-o", "DPkg::Lock::Timeout=600", "update"], 900)
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
        r = subprocess.run(["apt-get", "-o", "DPkg::Lock::Timeout=600", "install", "-y", os.path.join(inst, debs[-1])],
                           capture_output=True, text=True, env=env, timeout=1800)
        if r.returncode == 0:
            log("LinPrint installiert.", logf)
            shutil.rmtree(inst, ignore_errors=True)
            acc = "/root/linprint-zugang.txt"
            if os.path.exists(acc) and os.path.isdir(fb) and not os.path.exists(os.path.join(fb, "linprint-admin.txt")):
                shutil.copy(acc, os.path.join(fb, "ZUGANG-bitte-loeschen.txt"))
                log("Erste Zugangsdaten: linprint-firstboot/ZUGANG-bitte-loeschen.txt – nach dem ersten Login Passwort ändern.", logf)
        else:
            log("Installation fehlgeschlagen: " + (r.stdout + r.stderr)[-600:], logf)
    if not os.path.isdir(fb):
        return
    adm = os.path.join(fb, "linprint-admin.txt")
    if os.path.exists(adm) and os.path.exists(ROOT + "/linprint.py"):
        d = {}
        for ln in open(adm, encoding="utf-8", errors="replace").read().splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, _, v = ln.partition("=")
                d[k.strip().upper()] = v.strip()
        user, pw = d.get("BENUTZER") or "admin", d.get("PASSWORT", "")
        os.remove(adm)   # Passwort nicht auf der Karte lassen
        if len(pw) >= 8:
            rc, out = run(LP + ["passwd", "--user", user, "--password-stdin"], 60, pw + "\n")
            log(f"Admin-Konto „{user}“ " + ("gesetzt." if rc == 0 else "NICHT gesetzt: " + out[-200:]), logf)
        else:
            log("linprint-admin.txt: PASSWORT fehlt oder kürzer als 8 Zeichen – nicht übernommen.", logf)
    rmm = os.path.join(fb, "rmm")
    if os.path.isdir(rmm):
        for f in sorted(os.listdir(rmm)):
            if f.endswith(".sh"):
                p = os.path.join(rmm, f)
                rc, out = run(["/bin/bash", p], 1800)
                log(f"RMM-Skript {f}: " + ("ok" if rc == 0 else f"Fehler {rc}: {out[-300:]}"), logf)
                os.replace(p, p + ".erledigt")
    zug = os.path.join(fb, "ZUGANG-bitte-loeschen.txt")
    if os.path.exists(zug):   # Passwort geändert? → Datei löschen
        ini = open(ROOT + "/linprint.ini", encoding="utf-8", errors="replace").read() if os.path.exists(ROOT + "/linprint.ini") else ""
        mark = "/var/lib/linprint-boot/zugang.hash"
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        h = re.search(r"^web_password_hash\s*=\s*(\S+)", ini, re.M)
        h = h.group(1) if h else ""
        if not os.path.exists(mark):
            open(mark, "w").write(h)
        elif open(mark).read() != h:
            os.remove(zug)
            log("Passwort wurde geändert – erste Zugangsdaten gelöscht.", logf)


def boot():
    bd = boot_dir()
    try:
        firstboot(bd)
    except Exception as e:
        log(f"Erststart: {e}")
    on = os.path.join(bd, "linprint-web-an")
    if os.path.exists(on):
        os.remove(on)
        rc, out = run(LP + ["web", "on"], 120)
        log("Notausgang: Weboberfläche " + ("eingeschaltet." if rc == 0 else "konnte nicht eingeschaltet werden: " + out[-200:]))
    for cand in (os.path.join(bd, "linprint-netz.txt"), os.path.join(bd, "linprint-firstboot", "linprint-netz.txt")):
        if not os.path.exists(cand):
            continue
        text = open(cand, encoding="utf-8", errors="replace").read()
        req = parse_netz(text)
        if not req["mode"]:
            continue   # Vorlage ohne Angaben
        res = cand[:-4] + "-ergebnis.txt"
        try:
            v = validate(req)
            ok = apply_net(v, "Datei linprint-netz.txt", res, auto_confirm=True)
            log("Übernommen." if ok else "Zurückgesetzt: Gateway nicht erreichbar – Angaben prüfen.", res)
        except Exception as e:
            log(f"Nicht übernommen: {e}", res)
        os.replace(cand, cand + ".erledigt")


def apply_request():
    p = ROOT + "/netz-request.json"
    try:
        req = json.load(open(p))
        os.remove(p)
        v = validate(req)
    except Exception as e:
        write_state({"state": "error", "error": str(e), "time": time.time()})
        return 1
    try:
        apply_net(v, "Weboberfläche")
    except Exception as e:
        write_state({"state": "error", "error": str(e), "time": time.time()})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(apply_request() if "--apply-request" in sys.argv else (boot() or 0))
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
SHELL_EQUIV = {
    "/ui/api/account": "passwd", "/ui/api/alerts": "config set alerts.…", "/ui/api/backup": "backup create",
    "/ui/api/restore": "backup restore", "/ui/api/branding": "logo · config set general.site_name",
    "/ui/api/capture": "capture", "/ui/api/cert/ca": "cert ca · cert self", "/ui/api/cups/add": "add-cups",
    "/ui/api/cups/delete": "remove-printer", "/ui/api/cups/install": "cups on", "/ui/api/defaults": "default",
    "/ui/api/features": "feature", "/ui/api/odometer": "zebra counter-clean|counter-head", "/ui/api/praxis": "praxis",
    "/ui/api/printers/add": "add-printer", "/ui/api/printers/delete": "remove-printer", "/ui/api/queue": "queue",
    "/ui/api/rmm": "config set rmm.…", "/ui/api/security": "config set security.… · net", "/ui/api/security/dhcp_ack": "security dhcp-ok",
    "/ui/api/security/harden": "security harden|unharden", "/ui/api/stations/delete": "station remove",
    "/ui/api/stations/fallback": "config set printers.unknown_fallback", "/ui/api/stations/save": "station add",
    "/ui/api/statuspage": "config set status.…", "/ui/api/update": "update · downgrade", "/ui/api/update/channel": "update --channel",
    "/ui/api/zebra/action": "zebra", "/ui/api/zebra/send": "zebra send", "/ui/api/zebra/settings": "zebra settings",
    "/ui/api/pcs": "pc", "/ui/api/netz": "net set", "/ui/api/netz/confirm": "net confirm", "/ui/api/ticket": "ticket",
    "/ui/api/restart": "restart · reboot",
}



def handbook_path(cfg):
    """Praxis-Handbuch (PDF): im Installationsordner (docs/) oder neben dem Programm."""
    for d in (os.path.join(cfg.root, "docs"), os.path.join(os.path.dirname(SCRIPT_PATH), "docs")):
        try:
            for n in sorted(os.listdir(d), reverse=True):
                if n.startswith("LinPrint_Praxis-Handbuch") and n.endswith(".pdf"):
                    return os.path.join(d, n)
        except OSError:
            continue
    return ""


def net_overview(cfg):
    """Aktuelle Netzwerkeinstellungen für die Weboberfläche."""
    gw_if, gw = default_route()
    iface = gw_if or next((e["name"] for e in net_interfaces() if not e["virtual"]), "")
    a = next((x for e in net_interfaces() if e["name"] == iface for x in e["addrs"] if x["family"] == "inet"), {})
    return {"iface": iface, "ip": a.get("ip", ""), "prefix": a.get("prefix", ""), "dhcp": a.get("dhcp"),
            "gateway": gw, "dns": dns_servers()[:3], "hostname": socket.gethostname(), "backend": net_backend(),
            "helper": os.path.exists(f"/etc/systemd/system/{NETZ_UNIT}"), "state": netz_state(cfg)}


class Alerts:
    def __init__(self):
        self.since = {}      # Drucker -> (Zeit, Problemtext)
        self.alerted = set()
        self.last = []       # zuletzt gesendete Meldungen (für die Weboberfläche)

    @staticmethod
    def configured(cfg):
        return bool(cfg.get("alerts", "webhook_url") or (cfg.get("alerts", "email_to") and cfg.get("alerts", "smtp_host")))

    def send(self, cfg, title, text):
        host = socket.gethostname()
        errors = []
        url = cfg.get("alerts", "webhook_url", "").strip()
        if url:
            try:
                if "ntfy" in url:
                    req = urllib.request.Request(url, data=text.encode(), headers={"Title": f"LinPrint {host}: {title}"})
                else:
                    body = json.dumps({"title": f"LinPrint {host}: {title}", "text": f"**LinPrint {host}** – {title}\n\n{text}",
                                       "content": f"**LinPrint {host}** – {title}\n{text}", "host": host,
                                       "event": title}).encode()
                    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    r.read(1000)
            except Exception as e:
                errors.append(f"Webhook: {e}")
        to = cfg.get("alerts", "email_to", "").strip()
        if to and cfg.get("alerts", "smtp_host"):
            try:
                send_mail(cfg, to, f"[LinPrint {host}] {title}", f"{text}\n\n-- \nLinPrint {VERSION} auf {host}")
            except Exception as e:
                errors.append(f"E-Mail: {e}")
        self.last.insert(0, {"time": datetime.datetime.now().isoformat(timespec="seconds"), "title": title,
                             "error": "; ".join(errors)})
        del self.last[20:]
        if errors:
            log.warning("Benachrichtigung '%s' fehlgeschlagen: %s", title, "; ".join(errors))
            raise PrintError("; ".join(errors))
        log.info("Benachrichtigung gesendet: %s", title)

    def safe_send(self, cfg, title, text):
        if not self.configured(cfg):
            return
        threading.Thread(target=lambda: self._try(cfg, title, text), daemon=True).start()

    def _try(self, cfg, title, text):
        try:
            self.send(cfg, title, text)
        except PrintError:
            pass

    def check(self, cfg, printers):
        """Wird alle 30 s aufgerufen. Meldet Störungen, die länger als alerts.after_minutes dauern."""
        if not self.configured(cfg):
            return
        limit = int(cfg.get("alerts", "after_minutes", "10") or 10) * 60
        now = time.time()
        current = {}
        for p in printers:
            if p.get("status") in ("Unreachable", "Warning", "Disabled"):
                current[p["name"]] = p.get("status_text") or p.get("status")
        for name, text in current.items():
            start, _ = self.since.get(name, (now, text))
            self.since[name] = (start, text)
            if now - start >= limit and name not in self.alerted:
                self.alerted.add(name)
                self.safe_send(cfg, f"Störung: {name}", f"Drucker {name}: {text} – seit {int((now - start) // 60)} Minuten.")
        for name in list(self.since):
            if name not in current:
                start, text = self.since.pop(name)
                if name in self.alerted:
                    self.alerted.discard(name)
                    self.safe_send(cfg, f"Wieder bereit: {name}",
                                   f"Drucker {name} ist wieder bereit (Störung „{text}“ dauerte {int((now - start) // 60)} Minuten).")


ALERTS = Alerts()


# --------------------------------------------------------------------------
# Status-Zwischenspeicher (für Weboberfläche und Shell-Status)
# --------------------------------------------------------------------------

STATUS_CACHE = {"time": 0, "printers": []}


def cached_printers(cfg, max_age=40):
    if time.time() - STATUS_CACHE["time"] > max_age:
        STATUS_CACHE.update(printers=all_printers(cfg, check=True, zebra=True), time=time.time())
    return STATUS_CACHE["printers"]


# --------------------------------------------------------------------------
# Ampel (einfache Ansicht, Statusseite) und Logo
# --------------------------------------------------------------------------

def printer_light(p):
    """Ampel eines Druckers: (Stufe ok/warn/bad, Bild, Hinweis für das Praxispersonal)."""
    st = p.get("status", "")
    t = f"{p.get('status_text', '')} {st}"
    if st in ("Available", "Idle"):
        return "ok", "ok", "Alles in Ordnung."
    if st == "Printing":
        return "ok", "ok", "Druckt gerade."
    if "Papier leer" in t:
        return "bad", "paper", "Neue Rolle einlegen, Klappe schliessen."
    if "Druckkopf offen" in t:
        return "bad", "head", "Klappe schliessen."
    if "Farbband leer" in t:
        return "bad", "ribbon", "Neues Farbband einlegen."
    if "Pausiert" in t:
        return "bad", "pause", "„Fortsetzen“ drücken."
    if st in ("Unreachable", "Disabled"):
        return "bad", "offline", "Eingeschaltet? Kabel prüfen."
    return "warn", "error", "Klappe, Rolle und Farbband prüfen."


def history_jobs(cfg, limit=30):
    """Letzte Aufträge: aus dem Arbeitsspeicher, nach einem Neustart ergänzt aus dem Audit-Log
    (nur Metadaten – „Nochmals drucken“ geht weiterhin nur für Aufträge im Arbeitsspeicher)."""
    with JOBS_LOCK:
        jobs = list(JOBS)[:limit]
    if len(jobs) >= limit:
        return jobs
    seen = {j.get("id") for j in jobs}
    try:
        rows = read_audit(cfg, "PRINT", limit * 3)
    except Exception:
        rows = []
    for e in rows:
        d = e.get("details") if isinstance(e.get("details"), dict) else {}
        jid, state = d.get("job"), d.get("state")
        if not jid or jid in seen or state not in ("ok", "error"):
            continue
        seen.add(jid)
        jobs.append({"id": jid, "time": e.get("created_at", ""), "printer": d.get("printer", ""),
                     "client": d.get("client", ""), "station": d.get("station", ""), "type": d.get("format", ""),
                     "copies": d.get("copies", 1), "status": state, "from_log": True,
                     "message": d.get("error", "") or e.get("error", ""), "unit": d.get("unit", "")})
        if len(jobs) >= limit:
            break
    return jobs


def printers_overview(cfg, max_age=15):
    """Drucker mit Ampel, heutigen Etiketten, wartenden Aufträgen und letztem Druck."""
    today = STATS.today_by_printer()
    waiting = collections.Counter(i["printer"] for i in QUEUE.snapshot())
    jobs = history_jobs(cfg, 60)
    last = {}
    for j in jobs:
        if j.get("status") == "ok":
            last.setdefault(j.get("printer"), j.get("time", ""))
    out = []
    for p in cached_printers(cfg, max_age=max_age):
        light, illu, hint = printer_light(p)
        out.append({**p, "light": light, "illu": illu, "hint": hint, "today": today.get(p["name"], 0),
                    "waiting": waiting.get(p["name"], 0), "last_print": last.get(p["name"], "")})
    return out


LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" aria-hidden="true">'
            '<rect width="64" height="64" rx="15" fill="#0f9488"/>'
            '<path d="M14 13h36a3 3 0 0 1 3 3v34H14a3 3 0 0 1-3-3V16a3 3 0 0 1 3-3z" fill="#fff"/>'
            '<path d="M44 50l9-9v9z" fill="#c7ece8"/>'
            '<path d="M23 19h7v7h7v7h-7v7h-7v-7h-7v-7h7z" fill="#0f9488"/>'
            '<g fill="#ff8c42"><rect x="40" y="20" width="2" height="14"/><rect x="43.5" y="20" width="1" height="14"/>'
            '<rect x="46" y="20" width="2.4" height="14"/></g></svg>')
LOGO_MAX = 512 * 1024


def logo_path(cfg):
    return os.path.join(cfg.config_dir, "logo")


def logo_info(cfg):
    t = cfg.get("general", "logo_type", "")
    try:
        return {"type": t, "v": int(os.path.getmtime(logo_path(cfg)))} if t else None
    except OSError:
        return None


def sniff_image(b):
    if b.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    head = b[:4096].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return "image/svg+xml"
    return None


def save_logo(cfg, blob):
    if len(blob) > LOGO_MAX:
        raise ValueError("Logo zu gross (max. 512 KB)")
    t = sniff_image(blob)
    if not t:
        raise ValueError("Das Logo muss ein PNG-, JPG-, WebP- oder SVG-Bild sein")
    if t == "image/svg+xml" and re.search(rb"<script|<foreignobject|\son\w+\s*=|javascript:", blob, re.I):
        raise ValueError("Das SVG enthält Skripte – bitte als PNG speichern")
    p = logo_path(cfg)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "wb") as f:
        f.write(blob)
    os.replace(p + ".tmp", p)
    own(p)
    cfg.set("general", "logo_type", t)


def remove_logo(cfg):
    try:
        os.remove(logo_path(cfg))
    except FileNotFoundError:
        pass
    cfg.set("general", "logo_type", "")


def brand_html(cfg):
    """Logo oben links: eigenes Logo der Praxis oder das LinPrint-Logo."""
    name = html.escape(cfg.get("general", "site_name", "").strip())
    li = logo_info(cfg)
    if li:
        return (f'<span class="brand"><img src="/logo?v={li["v"]}" alt="{name or "Logo"}">'
                + (f'<b class="bn">{name}</b>' if name else "") + "</span>")
    return (f'<span class="brand">{LOGO_SVG}<b>Lin<span>Print</span></b>'
            + (f"<small>{name}</small>" if name else "") + "</span>")


ILLU = {  # Bilder für Hinweise (einfache Ansicht, Statusseite)
    "ok": '<rect x="10" y="22" width="62" height="36" rx="7"/><path d="M10 34h62M28 58v9h26v-9"/>'
          '<circle cx="80" cy="18" r="12" fill="#1a7f37" stroke="none"/><path d="M74.5 18l4 4 7-8" stroke="#fff"/>',
    "paper": '<path d="M8 40h64v12a7 7 0 0 1-7 7H15a7 7 0 0 1-7-7z"/><path d="M8 40 18 12h46l8 28" stroke-dasharray="5 5"/>'
             '<circle cx="40" cy="24" r="9"/><circle cx="40" cy="24" r="3"/><path d="M84 12v24m-6-6 6 6 6-6" stroke="#d9480f"/>',
    "head": '<path d="M8 40h64v12a7 7 0 0 1-7 7H15a7 7 0 0 1-7-7z"/><path d="M8 40 20 10h44l8 30"/>'
            '<path d="M80 8a26 26 0 0 1 6 30" stroke="#d9480f"/><path d="M79 33l7 6 4-8" stroke="#d9480f"/>',
    "ribbon": '<circle cx="24" cy="34" r="13"/><circle cx="24" cy="34" r="4"/><circle cx="68" cy="34" r="13"/>'
              '<circle cx="68" cy="34" r="4"/><path d="M24 21h44M24 47h44"/>',
    "pause": '<rect x="10" y="22" width="62" height="36" rx="7"/><path d="M10 34h62M28 58v9h26v-9"/>'
             '<circle cx="80" cy="18" r="12" fill="#cf222e" stroke="none"/><path d="M76 12v12M84 12v12" stroke="#fff"/>',
    "offline": '<path d="M4 36h16"/><rect x="20" y="25" width="16" height="22" rx="3"/><path d="M36 30h9M36 42h9"/>'
               '<path d="M60 25h10a7 7 0 0 1 7 7v8a7 7 0 0 1-7 7H60z"/><path d="M77 36h15"/>'
               '<path d="M54 22l-5 9h7l-5 10" stroke="#cf222e"/>',
    "error": '<rect x="10" y="22" width="62" height="36" rx="7"/><path d="M10 34h62M28 58v9h26v-9"/>'
             '<path d="M80 4l13 23H67z" fill="#cf222e" stroke="none"/><path d="M80 11v8M80 23v.5" stroke="#fff"/>',
}
ILLU = {k: '<svg viewBox="0 0 96 72" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" '
           'stroke-linejoin="round" aria-hidden="true">' + v + "</svg>" for k, v in ILLU.items()}

STATUS_STRINGS = ["Erneut prüfen", "Bereit", "Achtung", "Druckt nicht", "Alles bereit", "Kein Drucker eingerichtet",
                  "1 Drucker druckt nicht", "{0} Drucker drucken nicht", "Drucker brauchen Aufmerksamkeit",
                  "Aufträge warten", "Drucker bereit", "Wartend", "Heute gedruckt", "Heute", "Zuletzt",
                  "Testetikett", "Fortsetzen", "Gesendet", "Netzwerk", "USB", "Büro (CUPS)",
                  "Aktualisiert {0}", "LinPrint ist nicht erreichbar – Anzeige vom {0}", "Vollbild",
                  "Statusseite", "Bitte kurz warten und erneut versuchen.", "Alles in Ordnung.", "Druckt gerade."]


class _ActionGuard:
    """Statusseite: höchstens eine Aktion pro IP alle 5 Sekunden."""

    def __init__(self):
        self.lock, self.last = threading.Lock(), {}

    def allow(self, ip):
        now = time.time()
        with self.lock:
            if now - self.last.get(ip, 0) < 5:
                return False
            self.last[ip] = now
            if len(self.last) > 500:
                self.last = {k: v for k, v in self.last.items() if now - v < 60}
            return True


STATUS_GUARD = _ActionGuard()


# --------------------------------------------------------------------------
# Update über GitHub-Releases
# --------------------------------------------------------------------------

UPDATE = {"available": False, "latest": "", "checked": "", "notes": "", "url": "", "sha_url": "", "html": "", "error": ""}


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def _http_get(url, limit=10 * 1024 * 1024, accept="*/*"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": f"LinPrint/{VERSION}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read(limit + 1)
        clock_from_http(r.headers.get("Date"))
    if len(data) > limit:
        raise PrintError("Download zu gross")
    return data


def _deb_assets(assets):
    deb = next((n for n in assets if re.fullmatch(r"linprint_[0-9][\w.~+-]*_all\.deb", n or "")), "")
    return {"deb_url": assets.get(deb, "") if deb else "", "deb_sha_url": assets.get(deb + ".sha256", "") if deb else ""}


CLOCK = {"drift": None, "source": "", "warned": False}


def clock_from_http(date_hdr):
    """Uhrzeit-Prüfung nebenbei: Datum der GitHub-Antwort mit der Uhr des Pi vergleichen."""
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
                  error="" if assets.get("linprint.py") else "Das Release enthält keine linprint.py")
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


RELEASES_CACHE = {"t": 0, "list": []}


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


def record_update(cfg, frm, to, via, result="ok", note="", user=""):
    """Protokoll „von → nach“: Update-Verlauf (letzte 30) + Audit-Log + Systemlog."""
    entry = {"t": datetime.datetime.now().isoformat(timespec="seconds"), "from": frm, "to": to, "via": via,
             "result": result, "note": note, "user": user}
    try:
        _jwrite(os.path.join(cfg.root, UPDATE_HISTORY), (update_history(cfg) + [entry])[-30:])
    except OSError as e:
        log.debug("Update-Verlauf nicht schreibbar: %s", e)
    label = UPDATE_VIA.get(via, via)
    status = "SUCCESS" if result == "ok" else "ERROR"
    action = "UPDATE_ROLLEDBACK" if result == "rollback" else "UPDATE_INSTALLED"
    log_audit(cfg, user or ("system" if via in ("deb", "auto-rollback") else "cli"), "ADMIN", action,
              {"von": frm, "nach": to, "über": label, **({"hinweis": note} if note else {})}, status)
    (log.warning if result != "ok" else log.info)("Update %s → %s %s%s", frm, to, label,
                                                  "" if result == "ok" else f" – {result}: {note}")
    return entry


def mark_update_pending(cfg, frm, to, via, user=""):
    """Nach dem Austausch der Programmdatei: neue Version muss sich innert UPDATE_MAX_STARTS Starts gesund melden."""
    _jwrite(os.path.join(cfg.root, UPDATE_PENDING), {"from": frm, "to": to, "via": via, "user": user,
                                                       "t": datetime.datetime.now().isoformat(timespec="seconds"),
                                                       "max_starts": UPDATE_MAX_STARTS, "self_starts": 0})


def install_guard(cfg):
    """Wächter-Skript ablegen (wird vom Dienst als ExecStartPre aufgerufen)."""
    path = os.path.join(cfg.root, "linprint-guard.py")
    if _read(path) != GUARD_SRC:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(GUARD_SRC)
        os.chmod(path + ".tmp", 0o755)
        os.replace(path + ".tmp", path)
        own(path)
    return path


def swap_to_backup(cfg):
    """linprint.py.bak wieder aktiv machen (neue Version → linprint.py.failed). True wenn erfolgreich."""
    target = os.path.join(cfg.root, "linprint.py")
    bak = target + ".bak"
    if not os.path.exists(bak):
        return False
    try:
        compile(_read(bak), bak, "exec")
        shutil.copy2(target, target + ".failed")
        shutil.copy2(bak, target + ".tmp")
        os.replace(target + ".tmp", target)
        own(target)
        return True
    except (OSError, SyntaxError, ValueError):
        return False


def post_update_selftest(cfg, ports=()):
    """Kurzer Selbsttest der neuen Version. Liefert eine Liste von Problemen (leer = gesund)."""
    problems = []
    try:
        Config(cfg.root)
    except Exception as e:
        problems.append(f"Einstellungen nicht lesbar: {e}")
    try:
        import sqlite3
        db = os.path.join(cfg.root, "audit.db")
        if os.path.exists(db):
            con = sqlite3.connect(db, timeout=5)
            con.execute("select 1")
            con.close()
    except Exception as e:
        problems.append(f"Audit-Log nicht lesbar: {e}")
    try:
        cfg.manual_printers()
    except Exception as e:
        problems.append(f"Druckerliste nicht lesbar: {e}")
    for host, port in ports:
        if not tcp_reachable(host, port, 3):
            problems.append(f"Port {port} antwortet nicht")
    return problems


def update_startup(cfg, ports=(), wait=8, exit_fn=None):
    """Beim Dienststart: Rollback-Meldung des Wächters übernehmen, Startversuche zählen und nach `wait` Sekunden
    Selbsttest – gesund → Verlauf „ok“, sonst zurück auf die vorherige Version."""
    rolled = _jread(os.path.join(cfg.root, UPDATE_ROLLED))
    if rolled:
        try:
            os.remove(os.path.join(cfg.root, UPDATE_ROLLED))
        except OSError:
            pass
        if not rolled.get("recorded"):
            record_update(cfg, rolled.get("to"), rolled.get("from"), "auto-rollback", "rollback", rolled.get("reason", ""))
        NOTICES.add(f"Update auf {rolled.get('to')} zurückgerollt",
                    f"{rolled.get('reason', '')}. LinPrint läuft wieder mit Version {VERSION}.", "#upd", "warn")
    path = os.path.join(cfg.root, UPDATE_PENDING)
    p = _jread(path)
    if not p:
        return None
    if p.get("to") != VERSION:   # Marker passt nicht zu dieser Version (z.B. Update manuell rückgängig gemacht)
        os.remove(path)
        return None
    p["self_starts"] = int(p.get("self_starts", 0)) + 1
    _jwrite(path, p)
    exit_fn = exit_fn or (lambda: os._exit(1))

    def fail(why):
        if swap_to_backup(cfg):
            try:
                os.remove(path)
            except OSError:
                pass
            record_update(cfg, p.get("to"), p.get("from"), "auto-rollback", "rollback", why)
            _jwrite(os.path.join(cfg.root, UPDATE_ROLLED), {"from": p.get("from"), "to": p.get("to"), "reason": why,
                                                            "recorded": True})
            log.error("Update %s → %s: %s – zurück auf %s", p.get("from"), p.get("to"), why, p.get("from"))
            exit_fn()
            return "rollback"
        log.error("Update %s → %s: %s – kein Zurückrollen möglich (linprint.py.bak fehlt)", p.get("from"), p.get("to"), why)
        return "failed"

    if p["self_starts"] > int(p.get("max_starts", UPDATE_MAX_STARTS)):
        return fail(f"Die neue Version ist nach {p['self_starts'] - 1} Startversuchen nicht gelaufen")

    def check():
        problems = post_update_selftest(cfg, ports)
        if problems:
            return fail("Selbsttest fehlgeschlagen: " + "; ".join(problems))
        try:
            os.remove(path)
        except OSError:
            pass
        record_update(cfg, p.get("from"), VERSION, p.get("via", "shell"), "ok", user=p.get("user", ""))
        return "ok"
    if wait <= 0:
        return check()
    t = threading.Timer(wait, check)
    t.daemon = True
    t.start()
    return "pending"


def queue_risk(cfg):
    """Was bei einem Neustart verloren geht (für Warnungen vor Update/Neustart)."""
    with REPRINT.lock:
        rp = len(REPRINT.items)
    return {"queue": len(QUEUE), "reprint": rp}


def restart_self_later(delay=1.5):
    """Unter systemd: Prozess beenden, systemd startet ihn mit dem neuen Stand neu (Restart=always)."""
    if not os.environ.get("INVOCATION_ID"):
        return False

    def bye():
        STATS.flush()
        os._exit(0)
    threading.Timer(delay, bye).start()
    return True


# --------------------------------------------------------------------------
# Sicherung und Wiederherstellung
# --------------------------------------------------------------------------

BACKUP_FILES = ["linprint.ini", "stats.json", "audit.db", "config/printer.conf", "config/stations.json", "config/praxis.json",
                "config/https/server.crt", "config/https/server.key", "config/logo"]


def _openssl_crypt(data, password, decrypt):
    if not shutil.which("openssl"):
        raise PrintError("openssl fehlt – Verschlüsselung nicht möglich")
    cmd = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-pass", "env:LP_BACKUP_PW"]
    if decrypt:
        cmd.append("-d")
    r = subprocess.run(cmd, input=data, capture_output=True, timeout=60, env=dict(os.environ, LP_BACKUP_PW=password))
    if r.returncode != 0:
        raise PrintError("Falsches Passwort oder beschädigte Datei" if decrypt else "Verschlüsselung fehlgeschlagen")
    return r.stdout


def make_backup(cfg, password=""):
    STATS.flush()
    buf = io.BytesIO()
    present = [f for f in BACKUP_FILES if os.path.exists(os.path.join(cfg.root, f))]
    manifest = {"app": NAME, "version": VERSION, "created": datetime.datetime.now().isoformat(timespec="seconds"),
                "host": socket.gethostname(), "files": present, "encrypted": bool(password)}
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        blob = json.dumps(manifest, indent=2).encode()
        ti = tarfile.TarInfo("manifest.json")
        ti.size, ti.mtime = len(blob), int(time.time())
        tar.addfile(ti, io.BytesIO(blob))
        for f in present:
            tar.add(os.path.join(cfg.root, f), arcname=f, recursive=False)
    data = buf.getvalue()
    if password:
        data = _openssl_crypt(data, password, decrypt=False)
    name = f"linprint-backup-{socket.gethostname()}-{datetime.date.today():%Y%m%d}.tar.gz" + (".enc" if password else "")
    log.info("Sicherung erstellt (%d Dateien%s)", len(present), ", verschlüsselt" if password else "")
    return data, name


def restore_backup(cfg, data, password=""):
    if data[:8] == b"Salted__":
        if not password:
            raise PrintError("Die Sicherung ist verschlüsselt – bitte Passwort angeben")
        data = _openssl_crypt(data, password, decrypt=True)
    try:
        tar = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    except tarfile.TarError:
        raise PrintError("Keine gültige LinPrint-Sicherung")
    with tar:
        members = {m.name: m for m in tar.getmembers()}
        if "manifest.json" not in members:
            raise PrintError("Keine gültige LinPrint-Sicherung (manifest.json fehlt)")
        manifest = json.load(tar.extractfile(members["manifest.json"]))
        for name, m in members.items():
            if name != "manifest.json" and (name not in BACKUP_FILES or not m.isfile()):
                raise PrintError(f"Unerwarteter Inhalt in der Sicherung: {name}")
        restored = []
        for name in BACKUP_FILES:
            if name not in members:
                continue
            content = tar.extractfile(members[name]).read()
            path = os.path.join(cfg.root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".restore"
            with open(tmp, "wb") as f:
                f.write(content)
            os.chmod(tmp, 0o600 if name.endswith(".key") else 0o640)
            os.replace(tmp, path)
            own(path)
            restored.append(name)
    cfg.load()
    if STATS.path:
        STATS.load(cfg, writable=True)
    log.warning("Sicherung vom %s (%s, Version %s) wiederhergestellt: %s", manifest.get("created"),
                manifest.get("host"), manifest.get("version"), ", ".join(restored))
    return manifest, restored


# --------------------------------------------------------------------------
# Zusammenfassung für die Shell-Statusanzeige
# --------------------------------------------------------------------------

def build_summary(cfg):
    printers = cached_printers(cfg, max_age=60)
    https = cfg.getbool("network", "https_enabled")
    return {"status": health(cfg)["status"], "version": VERSION, "uptime": int(time.time() - START_TIME), "running": True,
            "printers": [{"name": p["name"], "status": p.get("status", ""), "status_text": p.get("status_text", ""),
                          "type": p["type"]} for p in printers],
            "label": cfg.get("printers", "label"), "document": cfg.get("printers", "document"),
            "queue": len(QUEUE), "today": STATS.today_total(), "stations": len(load_stations(cfg)),
            "capture": capture_active(cfg),
            "update": {"available": UPDATE.get("available"), "latest": UPDATE.get("latest")},
            "web_mode": web_mode(cfg), "packaged": is_packaged(),
            "web": (f"{'https' if https else 'http'}://{socket.gethostname()}.local:"
                    f"{cfg.get('network', 'web_port_https' if https else 'web_port_http')}"
                    + ("/status" if web_mode(cfg) == "status" else "")) if web_mode(cfg) != "off" else "Weboberfläche aus (Headless)"}


# ==========================================================================
# Druckersuche
# ==========================================================================

def _ber_len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, val):
    return bytes([tag]) + _ber_len(len(val)) + val


def _ber_int(i):
    return _tlv(0x02, i.to_bytes(max(1, (i.bit_length() + 8) // 8), "big", signed=True))


def _ber_oid(oid):
    p = [int(x) for x in oid.split(".")]
    out = bytearray([40 * p[0] + p[1]])
    for n in p[2:]:
        chunk = [n & 0x7F]
        n >>= 7
        while n:
            chunk.append(0x80 | (n & 0x7F))
            n >>= 7
        out += bytes(reversed(chunk))
    return _tlv(0x06, bytes(out))


def snmp_message(oids, community="public", reqid=1, pdu_tag=0xA0, values=None):
    vbs = b"".join(_tlv(0x30, _ber_oid(o) + (_tlv(0x04, values[i].encode()) if values else b"\x05\x00"))
                   for i, o in enumerate(oids))
    pdu = _tlv(pdu_tag, _ber_int(reqid) + _ber_int(0) + _ber_int(0) + _tlv(0x30, vbs))
    return _tlv(0x30, _ber_int(1) + _tlv(0x04, community.encode()) + pdu)


def _ber_read(data, i=0):
    tag, ln = data[i], data[i + 1]
    i += 2
    if ln & 0x80:
        n = ln & 0x7F
        ln = int.from_bytes(data[i:i + n], "big")
        i += n
    return tag, data[i:i + ln], i + ln


def _ber_children(data):
    out, i = [], 0
    while i < len(data):
        t, v, i = _ber_read(data, i)
        out.append((t, v))
    return out


def snmp_parse(resp):
    _, msg, _ = _ber_read(resp)
    parts = _ber_children(msg)
    pdu = _ber_children(parts[2][1])
    vals = []
    for _, vb in _ber_children(pdu[3][1]):
        t, v = _ber_children(vb)[1]
        vals.append(v.replace(b"\x00", b"").decode("utf-8", "replace").strip() if t == 0x04 else None)
    return vals


SNMP_OIDS = ["1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.5.0", "1.3.6.1.2.1.25.3.2.1.3.1"]


def snmp_get(ip, oids=SNMP_OIDS, timeout=0.8, retries=1, port=161):
    reqid = random.randint(1, 2 ** 30)
    msg = snmp_message(oids, reqid=reqid)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        for _ in range(retries + 1):
            try:
                s.sendto(msg, (ip, port))
                data, _ = s.recvfrom(65535)
                return snmp_parse(data)
            except (socket.timeout, OSError):
                continue
            except Exception:
                return None
    return None


SKIP_IFACES = ("lo", "docker", "veth", "br-", "virbr", "vnet", "cni", "flannel", "tailscale", "zt", "wg")


def local_networks():
    nets = []
    try:
        import fcntl
        for _, name in socket.if_nameindex():
            if name.startswith(SKIP_IFACES):
                continue
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                req = struct.pack("256s", name[:15].encode())
                try:
                    addr = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, req)[20:24])
                    mask = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x891B, req)[20:24])
                except OSError:
                    continue
            iface = ipaddress.ip_interface(f"{addr}/{mask}")
            if iface.ip.is_loopback or iface.ip.is_link_local:
                continue
            net = iface.network
            if net.prefixlen < 22:
                net = ipaddress.ip_network(f"{addr}/24", strict=False)
            nets.append((name, net, addr))
    except Exception as e:
        log.debug("Netzwerkerkennung fehlgeschlagen: %s", e)
    if not nets:
        try:
            for ip in subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split():
                if ":" not in ip:
                    nets.append(("?", ipaddress.ip_network(f"{ip}/24", strict=False), ip))
        except Exception:
            pass
    return nets


def local_ips():
    ips = {"127.0.0.1"} | {n[2] for n in local_networks()}
    try:
        ips.add(socket.gethostbyname(socket.gethostname()))
    except Exception:
        pass
    return sorted(ips)


LABEL_RE = re.compile(r"zebra|zpl|\b(zd|zt|gk|gx|zq|zm|zc|zxp|zr|zp)\d", re.I)


def _unescape_avahi(s):
    return re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1))), s)


def avahi_discover(timeout=8):
    if not shutil.which("avahi-browse"):
        return []

    def browse(svc):
        try:
            r = _run(["avahi-browse", "-rpt", svc], timeout=timeout)
        except subprocess.TimeoutExpired:
            return []
        res = []
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            f = line.split(";")
            if len(f) < 10 or f[0] != "=" or f[2] != "IPv4":
                continue
            txt = dict(re.findall(r'"([^"=]+)=([^"]*)"', f[9]))
            ip, port, rp = f[7], f[8], txt.get("rp", "")
            uri = {"_ipp._tcp": f"ipp://{ip}:{port}/{rp or 'ipp/print'}",
                   "_ipps._tcp": f"ipps://{ip}:{port}/{rp or 'ipp/print'}",
                   "_pdl-datastream._tcp": f"socket://{ip}:{port}",
                   "_printer._tcp": f"lpd://{ip}/{rp or 'queue'}"}[svc]
            res.append({"ip": ip, "host": f[6].rstrip("."), "name": _unescape_avahi(f[3]),
                        "model": txt.get("ty", ""), "service": svc, "uri": uri, "port": int(port)})
        return res

    found = []
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for r in ex.map(browse, ["_ipp._tcp", "_ipps._tcp", "_pdl-datastream._tcp", "_printer._tcp"]):
            found += r
    return found


def lpinfo_devices(timeout=15):
    if not shutil.which("lpinfo"):
        return []
    try:
        r = _run(["lpinfo", "-l", "-v", "--timeout", "8"], timeout=timeout)
    except subprocess.TimeoutExpired:
        return []
    devs, cur = [], None
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        m = re.match(r"^Device:\s*uri\s*=\s*(\S+)", line)
        if m:
            cur = {"uri": m.group(1)}
            devs.append(cur)
            continue
        m = re.match(r"^\s+(\w[\w-]*)\s*=\s*(.*)$", line)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2).strip()
    return [d for d in devs if "://" in d["uri"]]


class Discovery:
    PORTS = (9100, 631, 515)

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "progress": 0, "total": 0, "results": [], "error": "",
                      "started": None, "finished": None, "networks": []}

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.state))

    def start(self, cfg, subnets=None, scan=True):
        with self.lock:
            if self.state["running"]:
                return False
            self.state.update(running=True, progress=0, total=0, results=[], error="",
                              started=datetime.datetime.now().isoformat(timespec="seconds"), finished=None)
        threading.Thread(target=self._run, args=(cfg, subnets, scan), name="discovery", daemon=True).start()
        return True

    def _set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def _tick(self, n=1):
        with self.lock:
            self.state["progress"] += n

    def _run(self, cfg, subnets, scan):
        try:
            self._set(results=discover(cfg, subnets, scan, progress=self._tick, total=lambda t: self._set(total=t),
                                       networks=lambda n: self._set(networks=n)))
        except Exception as e:
            log.exception("Druckersuche fehlgeschlagen")
            self._set(error=str(e))
        finally:
            self._set(running=False, finished=datetime.datetime.now().isoformat(timespec="seconds"))


DISCOVERY = Discovery()


def background_discovery(cfg):
    """Schonende Suche im eigenen Netz: neue, nicht eingerichtete Drucker als Info in der Glocke.
    Büro-Drucker (HP/Brother) nur, wenn Büro-/Dokumentdrucker (CUPS) eingeschaltet sind."""
    if not cfg.getbool("features", "discovery_background") or DISCOVERY.state["running"]:
        return []
    nets = [n[1] for n in local_networks() if n[1].num_addresses <= 1024]   # nur eigenes Netz, max. /22
    if not nets:
        return []
    try:
        res = discover(cfg, ",".join(map(str, nets)), gentle=True)
    except Exception as e:
        log.debug("Hintergrundsuche: %s", e)
        return []
    path = os.path.join(cfg.root, "discovery-seen.json")
    seen = set(_jread(path, []) or [])
    new = []
    for e in res:
        if e.get("configured") or (not e.get("label") and not (e.get("office") and cups_on(cfg))):
            continue
        key = e.get("mac") or e.get("ip") or e.get("key")
        if key in seen:
            continue
        seen.add(key)
        new.append(e)
        NOTICES.add(f"Neuer Drucker gefunden: {e.get('title')}",
                    f"{e.get('ip') or e.get('device', '')} – noch nicht eingerichtet. Unter Drucker → Drucker suchen hinzufügen.",
                    "#search-card")
    if new:
        try:
            _jwrite(path, sorted(seen)[-500:])
        except OSError:
            pass
        log.info("Hintergrundsuche: %d neue(r) Drucker", len(new))
    with DISCOVERY.lock:   # Ergebnis auch in „Drucker suchen“ anzeigen, wenn dort gerade nichts läuft
        if not DISCOVERY.state["running"]:
            DISCOVERY.state.update(results=res, finished=datetime.datetime.now().isoformat(timespec="seconds"),
                                   networks=[str(n) for n in nets], background=True)
    return new


def parse_subnets(text):
    nets = []
    for part in re.split(r"[\s,;]+", text or ""):
        if not part:
            continue
        net = ipaddress.ip_network(part if "/" in part else part + "/32", strict=False)
        if net.version != 4:
            raise ValueError(f"Nur IPv4-Netze: {part}")
        if net.num_addresses > 4096:
            raise ValueError(f"Netz zu gross (max. /20): {part}")
        nets.append(net)
    return nets


def _configured_index(cfg):
    ips, uris = {}, {}
    for p in cfg.manual_printers():
        if p.get("ip"):
            ips[p["ip"]] = p["name"]
        if p.get("device"):
            uris["usbdev:" + p.get("usb_id", p["device"])] = p["name"]
            uris["usbdev:" + p["device"]] = p["name"]
    for name, uri in cups_device_uris().items():
        uris[uri] = name
        host = urlparse(uri).hostname
        if host:
            ips.setdefault(host, name)
    return ips, uris


def _enrich(entry):
    ip = entry.get("ip")
    if not ip:
        return entry
    snmp = snmp_get(ip)
    if snmp:
        descr, sysname, hrdev = (snmp + [None, None, None])[:3]
        entry["snmp"] = True
        entry["model"] = entry.get("model") or hrdev or descr or ""
        entry["name"] = entry.get("name") or sysname or ""
        entry["description"] = descr or ""
    if not entry.get("host"):
        try:
            socket.setdefaulttimeout(1.5)
            entry["host"] = socket.gethostbyaddr(ip)[0]
        except Exception:
            entry["host"] = ""
        finally:
            socket.setdefaulttimeout(None)
    return entry


def _finish(entry, conf_ips, conf_uris):
    ip, ports = entry.get("ip"), entry.get("ports", [])
    uris = entry.setdefault("uris", {})
    if ip:
        if 9100 in ports:
            uris.setdefault("socket", f"socket://{ip}:9100")
        if 631 in ports:
            uris.setdefault("ipp", f"ipp://{ip}/ipp/print")
        if 515 in ports:
            uris.setdefault("lpd", f"lpd://{ip}/queue")
    text = " ".join(str(entry.get(k, "")) for k in ("model", "name", "description", "cmd"))
    entry["label"] = bool(LABEL_RE.search(text))
    if entry.get("conn") == "usb-direct":
        entry["suggest"] = "raw"
    elif entry["label"] and (9100 in ports or "socket" in uris):
        entry["suggest"] = "raw"
    elif "ipp" in uris or "ipps" in uris:
        entry["suggest"] = "everywhere"
    else:
        entry["suggest"] = "cups"
    conf = conf_ips.get(ip) if ip else ""
    if not conf and entry.get("device"):
        conf = conf_uris.get("usbdev:" + entry.get("usb_id", "")) or conf_uris.get("usbdev:" + entry["device"])
    entry["configured"] = conf or next((n for u, n in conf_uris.items() if u in uris.values()), "")
    entry["title"] = entry.get("model") or entry.get("name") or entry.get("host") or ip or entry.get("uri", "")
    m = re.search(r"\b(Z[A-Z]{1,2}\d{3,4}[a-z]?)", entry["title"])
    base = m.group(1) if m else re.sub(r"[^A-Za-z0-9_-]+", "_", entry["title"])[:30].strip("_")
    entry["suggested_name"] = base or "Drucker"
    brand = office_brand(text + " " + entry["title"])
    if brand and not entry["label"]:
        entry["office"] = brand
        entry["suggested_name"] = office_short_name(text + " " + entry["title"])
        entry["suggest"] = "everywhere" if ("ipp" in uris or "ipps" in uris) else "cups"
    entry["sources"] = sorted(set(entry.get("sources", [])))
    return entry


def probe_host(cfg, target):
    host, _, port = target.strip().partition(":")
    ip = socket.gethostbyname(host)
    ports = list(Discovery.PORTS) + ([int(port)] if port.isdigit() else [])
    open_ports = [p for p in ports if tcp_reachable(ip, p, 1.5)]
    entry = _enrich({"key": ip, "ip": ip, "ports": open_ports, "sources": ["manuell"], "conn": "network"})
    if port.isdigit() and int(port) in open_ports:
        entry.setdefault("uris", {})["socket"] = f"socket://{ip}:{port}"
        entry["raw_port"] = int(port)
    conf_ips, conf_uris = _configured_index(cfg)
    entry = _finish(entry, conf_ips, conf_uris)
    entry["reachable"] = bool(open_ports)
    return entry


LAST_PRINT = [0.0]   # Zeitpunkt des letzten Druckauftrags – Hintergrundsuche pausiert währenddessen


def _wait_idle(gentle):
    if gentle:
        while time.time() - LAST_PRINT[0] < 5:
            time.sleep(1)


def discover(cfg, subnets=None, scan=True, progress=lambda n=1: None, total=lambda t: None, networks=lambda n: None,
             gentle=False):
    """gentle=True (Hintergrundsuche): max. 32 parallel, kurze Timeouts, pausiert beim Drucken."""
    results = {}
    own_ips = set(local_ips())

    def merge(key, **kw):
        e = results.setdefault(key, {"key": key, "ports": [], "sources": [], "uris": {}})
        for k, v in kw.items():
            if k == "ports":
                e["ports"] = sorted(set(e["ports"]) | set(v))
            elif k == "sources":
                e["sources"] += v
            elif k == "uris":
                for uk, uv in v.items():
                    e["uris"].setdefault(uk, uv)
            elif v and not e.get(k):
                e[k] = v
        return e

    nets = parse_subnets(subnets) if subnets else [n[1] for n in local_networks()]
    networks([str(n) for n in nets])
    hosts = [str(h) for n in nets for h in (n.hosts() if n.num_addresses > 1 else [n.network_address])
             if str(h) not in own_ips] if scan else []
    tasks = [(h, p) for h in hosts for p in Discovery.PORTS]
    total(len(tasks) + 2)

    # USB direkt (/dev/usb/lp*)
    for d in usb_lp_devices():
        key = d["device"]
        merge(key, device=d["device"], usb_id=_usb_key(d), model=d.get("model") or "USB-Drucker",
              cmd=d.get("cmd", ""), mfg=d.get("mfg", ""), sources=["USB direkt"], conn="usb-direct",
              uris={"usbdev": d["device"]})

    with concurrent.futures.ThreadPoolExecutor(8) as side:
        f_avahi = side.submit(avahi_discover)
        f_lpinfo = side.submit(lpinfo_devices if cups_on(cfg) else list)
        open_ports = collections.defaultdict(list)
        if tasks:
            def check(t):
                _wait_idle(gentle)
                okp = tcp_reachable(t[0], t[1], 0.3 if gentle else 0.6)
                progress()
                return t, okp
            with concurrent.futures.ThreadPoolExecutor(32 if gentle else 128) as ex:
                for (h, p), okp in ex.map(check, tasks):
                    if okp:
                        open_ports[h].append(p)
        for h, ports in open_ports.items():
            merge(h, ip=h, ports=ports, sources=["Netzwerk-Scan"], conn="network", only631=ports == [631])
        for d in f_avahi.result():
            uk = {"_ipp._tcp": "ipp", "_ipps._tcp": "ipps", "_pdl-datastream._tcp": "socket",
                  "_printer._tcp": "lpd"}[d["service"]]
            merge(d["ip"], ip=d["ip"], host=d["host"], name=d["name"], model=d["model"], ports=[d["port"]],
                  sources=["Bonjour/mDNS"], uris={uk: d["uri"]}, conn="network")
            results[d["ip"]]["only631"] = False
        progress()
        have_avahi = bool(shutil.which("avahi-browse"))
        for d in f_lpinfo.result():
            uri, scheme = d["uri"], d["uri"].split(":", 1)[0]
            model = d.get("make-and-model", "") if d.get("make-and-model", "").lower() != "unknown" else ""
            if scheme == "usb" or d.get("class") == "direct":
                merge(uri, uri=uri, model=model or unquote(urlparse(uri).netloc + urlparse(uri).path).strip("/"),
                      name=d.get("info", ""), sources=["CUPS/USB"], uris={"usb": uri}, conn="usb")
            elif scheme.startswith("dnssd"):
                if not have_avahi:
                    merge(uri, uri=uri, model=model, name=d.get("info", ""), sources=["CUPS/DNS-SD"],
                          uris={"dnssd": uri}, conn="network")
            else:
                host = urlparse(uri).hostname
                if host:
                    try:
                        ip = socket.gethostbyname(host)
                    except OSError:
                        ip = host
                    merge(ip, ip=ip, model=model, name=d.get("info", ""), sources=["CUPS/SNMP"],
                          uris={"socket" if scheme == "socket" else scheme: uri}, conn="network")
                    results[ip]["only631"] = False
        progress()

    with concurrent.futures.ThreadPoolExecutor(8 if gentle else 32) as ex:
        list(ex.map(_enrich, [e for e in results.values() if e.get("ip")]))

    conf_ips, conf_uris = _configured_index(cfg)
    out = []
    for e in results.values():
        if e.pop("only631", False) and not e.get("snmp"):
            continue
        if e.get("ip") in own_ips:
            continue
        out.append(_finish(e, conf_ips, conf_uris))

    def sort_key(e):
        ipk = tuple(int(x) for x in e["ip"].split(".")) if e.get("ip") and re.match(r"^[\d.]+$", e["ip"]) else (999,)
        return (bool(e["configured"]), not e["label"], ipk)
    out.sort(key=sort_key)
    log.info("Druckersuche: %d Gerät(e) gefunden (%s)", len(out), ", ".join(map(str, nets)) or "ohne Scan")
    return out


def add_raw_printer(cfg, name, conn="network", ip="", port="9100", device="", language="zpl", dpi="auto",
                    usb_id="", model=""):
    """RAW-Drucker (Netzwerk oder USB) in printer.conf speichern – mit Auto-DPI."""
    name = name.strip()
    if not name or len(name) > 60:
        raise ValueError("Name fehlt oder ist zu lang")
    if language not in ("zpl", "passthrough"):
        raise ValueError("Sprache muss zpl oder passthrough sein")
    if conn == "usb":
        if not re.match(r"^/dev/usb/lp\d+$", device or ""):
            raise ValueError("USB-Gerät muss /dev/usb/lpN sein")
        if not usb_id:
            try:
                info = usb_device_id(device)
                usb_id, model = _usb_key(info), model or info.get("model", "")
            except OSError:
                pass
        entry = {"name": name, "conn": "usb", "device": device, "usb_id": usb_id}
    else:
        if not ip:
            raise ValueError("IP-Adresse fehlt")
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            socket.gethostbyname(ip)
        if not str(port).isdigit() or not 0 < int(port) < 65536:
            raise ValueError("Ungültiger Port")
        entry = {"name": name, "conn": "network", "ip": ip, "port": str(port)}
    entry["language"] = language
    if str(dpi) in ("", "0", "auto"):
        found, m = detect_dpi(dict(entry, port=entry.get("port", "9100"))) if language == "zpl" else (None, "")
        dpi, model = found or 203, model or m
    dpi = int(dpi)
    if dpi not in (152, 203, 300, 600):
        raise ValueError("DPI muss 152, 203, 300 oder 600 sein")
    entry["dpi"] = dpi
    if model:
        entry["model"] = model
    printers = [p for p in cfg.manual_printers() if p["name"] != name]
    printers.append(entry)
    cfg.save_manual_printers(printers)
    log.info("Drucker gespeichert: %s (%s)", name, entry)
    label = cfg.get("printers", "label")
    if entry.get("language", "zpl") == "zpl" and (not label or label not in {p["name"] for p in printers}):
        cfg.set("printers", "label", name)  # nur ein Drucker (90 % der Praxen): automatisch Standard
        cfg.save()
        log.info("%s ist jetzt Standard-Etikettendrucker", name)
    return entry


def sole_printer(cfg):
    """Name des einzigen Etiketten-/RAW-Druckers – oder None, wenn es keinen oder mehrere gibt."""
    raw = cfg.manual_printers()
    return raw[0]["name"] if len(raw) == 1 else None


WEB_URLS = {}            # ip → (url, zeitpunkt): erkannte Adresse der Druckeroberfläche
WEB_URL_LOCK = threading.Lock()


def _probe_web(ip):
    """Weboberfläche eines Druckers finden: https (443) vor http (80), sonst übliche Spezialports.
    Folgt einer Weiterleitung (viele Drucker leiten http → https oder auf einen anderen Port um)."""
    for scheme, port in (("https", 443), ("http", 80), ("https", 8443), ("http", 8080), ("http", 631)):
        try:
            with socket.create_connection((ip, port), timeout=0.8):
                pass
        except OSError:
            continue
        url = f"{scheme}://{ip}/" if port in (80, 443) else f"{scheme}://{ip}:{port}/"
        if scheme == "http":
            try:
                conn = http.client.HTTPConnection(ip, port, timeout=1.5)
                conn.request("HEAD", "/")
                r = conn.getresponse()
                loc = r.getheader("Location") or ""
                conn.close()
                if r.status in (301, 302, 303, 307, 308) and loc.startswith(("https://", "http://")):
                    url = loc if loc.endswith("/") or "?" in loc else loc
            except (OSError, http.client.HTTPException):
                pass
        return url
    return ""


def printer_host(p):
    """IP/Hostname eines Druckers – direkt oder aus der CUPS-Geräte-URI (ipp://10.0.0.5/…, socket://…:9100)."""
    if p.get("ip"):
        return p["ip"]
    m = re.match(r"^[a-z]+://(?:[^@/]*@)?\[?([0-9A-Za-z.:-]+?)\]?(?::\d+)?(?:/|$)", p.get("device") or p.get("uri") or "")
    return m.group(1) if m else ""


def printer_web_url(cfg, p):
    """Adresse der Druckeroberfläche: von Hand eingetragen, sonst erkannt (im Hintergrund, 1 Std. gemerkt)."""
    manual = (p.get("web_url") or cfg.get("printer_web", p["name"], "") or "").strip()
    if manual:
        return manual
    ip = printer_host(p)
    if not ip or p.get("conn") == "usb":
        return ""
    with WEB_URL_LOCK:
        hit = WEB_URLS.get(ip)
        if hit and time.time() - hit[1] < 3600:
            return hit[0]
        WEB_URLS[ip] = (hit[0] if hit else "", time.time())   # sofort antworten, im Hintergrund prüfen

    def work():
        url = _probe_web(ip)
        with WEB_URL_LOCK:
            WEB_URLS[ip] = (url, time.time())
    threading.Thread(target=work, daemon=True).start()
    return hit[0] if hit else ""


def overview_cards(cfg, printers):
    """Kacheln der Übersicht: IP, Weboberfläche, heute/gestern, letzter Druck, Fehler heute (nur Metadaten)."""
    names = [p["name"] for p in printers]
    try:
        summ = {x["name"]: x for x in STATS.summary(names)["printers"]}
    except Exception:
        summ = {}
    today = datetime.date.today().isoformat()
    with JOBS_LOCK:
        jobs = [dict(j) for j in JOBS]
    out = []
    for p in printers:
        st = summ.get(p["name"], {})
        ser = st.get("series") or []
        errs = sum(1 for j in jobs if j.get("printer") == p["name"] and j.get("status") == "error"
                   and str(j.get("time", "")).startswith(today))
        out.append({"name": p["name"], "type": p["type"], "host": printer_host(p), "web": printer_web_url(cfg, p),
                    "unit": st.get("unit") or ("pages" if p["type"] == "system" else "labels"),
                    "today": st.get("today", p.get("today", 0)), "yesterday": ser[-2] if len(ser) > 1 else 0,
                    "series": ser[-14:], "errors": errs, "waiting": p.get("waiting", 0), "last": p.get("last_print"),
                    "status": p["status"], "status_text": p.get("status_text", ""), "model": p.get("model", ""),
                    "conn": p.get("conn", "")})
    return out


def single_printer_info(cfg, p):
    """Daten für die Einzeldrucker-Ansicht: heute, letzter Druck, wer druckt heute, Web-URL des Druckers."""
    name = p["name"]
    row = next((x for x in STATS.summary([name])["printers"] if x["name"] == name), {})
    with JOBS_LOCK:
        last = next((dict(j) for j in JOBS if j.get("printer") == name and j.get("status") == "ok"), None)
    if not last:
        try:
            e = next((e for e in read_audit(cfg, "PRINT", 300)
                      if e["status"] == "SUCCESS" and (e.get("details") or {}).get("printer") == name), None)
        except Exception:
            e = None
        if e:
            d = e.get("details") or {}
            last = {"time": e["created_at"], "client": d.get("client", ""), "station": d.get("station", "")}
    if last and last.get("client"):
        last["host"] = ptr_name(last["client"])
    clients = [{k: c[k] for k in ("station", "host", "ip", "key", "browser", "labels_period")}
               for c in STATS.clients_summary(printer=name, days=1, cfg=cfg)[:8]]
    return {"name": name, "today": row.get("today", 0), "week": row.get("week", 0), "series": row.get("series", []),
            "last": last, "clients": clients, "odometer": ODOMETER.get(name),
            "web": printer_web_url(cfg, p)}


# ==========================================================================
# CUPS-Verwaltung
# ==========================================================================

_DRIVER_CACHE = {"time": 0, "list": []}


def cups_name(name):
    n = re.sub(r"[^A-Za-z0-9_.-]+", "_", name.strip()).strip("_")[:127]
    if not n:
        raise ValueError("Ungültiger Druckername")
    return n


def cups_add(name, uri, model="everywhere", description="", location=""):
    if not shutil.which("lpadmin"):
        raise PrintError("CUPS ist nicht installiert (sudo apt install cups)")
    name = cups_name(name)
    if not re.match(r"^[a-z][a-z0-9+.-]*:", uri or ""):
        raise ValueError("Ungültige Geräte-URI (z.B. ipp://192.168.1.20/ipp/print, socket://IP:9100, usb://...)")
    cmd = ["lpadmin", "-p", name, "-E", "-v", uri, "-o", "printer-is-shared=false"]
    if model and model != "raw":
        cmd += ["-m", model]
    if description:
        cmd += ["-D", description[:127]]
    if location:
        cmd += ["-L", location[:127]]
    r = _run(cmd, timeout=120)
    if r.returncode != 0:
        msg = _out(r)
        if any(w in msg.lower() for w in ("forbidden", "not authorized")):
            msg += f" – Dienst-Benutzer '{SERVICE_USER}' braucht CUPS-Adminrechte (sudo linprint service install)."
        raise PrintError(f"Drucker konnte nicht angelegt werden: {msg}")
    for c in (["cupsenable", name], ["cupsaccept", name]):
        if shutil.which(c[0]):
            _run(c, timeout=20)
    log.info("CUPS-Drucker angelegt: %s (%s, Treiber %s)", name, uri, model or "raw")
    return name


def cups_remove(name):
    if not shutil.which("lpadmin"):
        raise PrintError("CUPS ist nicht installiert")
    r = _run(["lpadmin", "-x", name], timeout=30)
    if r.returncode != 0:
        raise PrintError(f"Drucker konnte nicht entfernt werden: {_out(r)}")
    log.info("CUPS-Drucker entfernt: %s", name)


def cups_drivers(query=""):
    if not shutil.which("lpinfo"):
        return []
    if time.time() - _DRIVER_CACHE["time"] > 3600 or not _DRIVER_CACHE["list"]:
        try:
            lst = []
            for line in _run(["lpinfo", "-m"], timeout=90).stdout.decode("utf-8", "replace").splitlines():
                model, _, desc = line.partition(" ")
                if model:
                    lst.append({"model": model, "desc": desc.strip()})
            _DRIVER_CACHE.update(time=time.time(), list=lst)
        except subprocess.TimeoutExpired:
            pass
    words = [w for w in query.lower().split() if w]
    return [d for d in _DRIVER_CACHE["list"] if all(w in (d["model"] + " " + d["desc"]).lower() for w in words)][:100]


def cups_admin_group():
    groups = []
    try:
        with open("/etc/cups/cups-files.conf", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("SystemGroup"):
                    groups += line.split()[1:]
    except OSError:
        pass
    for g in groups or ["lpadmin"]:
        if g not in ("root", "wheel", "sudo", "admin"):
            return g
    return None


# ==========================================================================
# Zertifikat
# ==========================================================================

def cert_info(path):
    try:
        d = ssl._ssl._test_decode_cert(path)  # noqa
        exp = datetime.datetime.strptime(d["notAfter"], "%b %d %H:%M:%S %Y %Z")
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        return {"expires": exp, "days_left": (exp - now).days, "san": [v for _, v in d.get("subjectAltName", ())]}
    except Exception:
        return None


def generate_cert(cfg, days=3650, extra_san=()):
    if not shutil.which("openssl"):
        raise PrintError("openssl ist nicht installiert")
    os.makedirs(os.path.dirname(cfg.cert_file), exist_ok=True)
    host = socket.gethostname()
    sans = ["DNS:localhost", f"DNS:{host}", f"DNS:{host}.local", "IP:::1"] + [f"IP:{ip}" for ip in local_ips()]
    fqdn = socket.getfqdn()
    if fqdn and fqdn != host and "." in fqdn:
        sans.append(f"DNS:{fqdn}")
    for extra in extra_san:
        try:
            ipaddress.ip_address(extra)
            sans.append(f"IP:{extra}")
        except ValueError:
            sans.append(extra if extra.startswith(("DNS:", "IP:")) else f"DNS:{extra}")
    sans = list(dict.fromkeys(sans))
    cmd = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-nodes", "-days", str(days),
           "-keyout", cfg.key_file, "-out", cfg.cert_file, "-subj", f"/CN={host}/O=LinPrint",
           "-addext", "subjectAltName=" + ",".join(sans),
           "-addext", "basicConstraints=critical,CA:TRUE",
           "-addext", "keyUsage=critical,digitalSignature,keyEncipherment,keyCertSign",
           "-addext", "extendedKeyUsage=serverAuth"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise PrintError("Zertifikat konnte nicht erzeugt werden: " + r.stderr.strip())
    os.chmod(cfg.key_file, 0o600)
    os.chmod(cfg.cert_file, 0o644)
    own(cfg.key_file)
    own(cfg.cert_file)
    return sans


def trust_cert(path):
    for d, cmd in (("/usr/local/share/ca-certificates", ["update-ca-certificates"]),
                   ("/etc/pki/ca-trust/source/anchors", ["update-ca-trust", "extract"]),
                   ("/etc/ca-certificates/trust-source/anchors", ["trust", "extract-compat"])):
        if os.path.isdir(d) and shutil.which(cmd[0]):
            shutil.copy(path, os.path.join(d, "linprint.crt"))
            subprocess.run(cmd, check=False, capture_output=True)
            return d
    return None


# ==========================================================================
# Diagnose
# ==========================================================================

def doctor(cfg):
    res = []

    def add(level, check, detail=""):
        res.append({"level": level, "check": check, "detail": detail})

    add("ok" if sys.version_info >= (3, 8) else "error", "Python", sys.version.split()[0])
    add("ok" if os.path.exists(cfg.ini_path) else "error", "Konfiguration", cfg.ini_path)
    real = os.path.realpath(cfg.root)
    if any(real == d or real.startswith(d + "/") for d in ("/tmp", "/var/tmp", "/dev/shm", "/run")):
        add("warn", "Installationsordner", f"{cfg.root} ist flüchtig – Einstellungen gehen beim Neustart verloren "
            "(Standard: /opt/linprint)")
    txt, lvl = storage_text(cfg)
    add(lvl, "Datenträger", txt + (" → sudo linprint sdcard on" if lvl == "warn" else ""))
    allow = cfg.get("security", "api_allow")
    add("ok" if allow or cfg.get("security", "api_key") else "warn", "Zugriff Druck-API",
        f"nur {allow}" if allow else ("mit API-Token" if cfg.get("security", "api_key") else
                                      "alle Geräte im Netz → sudo linprint config set security.api_allow 192.168.1.0/24"))
    if Alerts.configured(cfg):
        add("ok", "Benachrichtigungen", ", ".join(x for x in (cfg.get("alerts", "webhook_url") and "Webhook",
                                                              cfg.get("alerts", "email_to") and "E-Mail") if x))
    if is_raspberry_pi():
        try:
            with open("/proc/device-tree/model", encoding="utf-8", errors="ignore") as f:
                add("ok", "Hardware", f.read().strip("\x00 \n"))
        except OSError:
            pass
        try:
            with open("/sys/class/thermal/thermal_zone0/temp") as f:
                t = int(f.read()) / 1000
            add("ok" if t < 75 else "warn", "CPU-Temperatur", f"{t:.0f} °C")
        except (OSError, ValueError):
            pass
    if shutil.which("systemctl"):
        en, ac = service_state()
        en_de = {"enabled": "aktiv", "disabled": "deaktiviert", "not-found": "nicht eingerichtet", "masked": "gesperrt"}.get(en, en)
        ac_de = {"active": "läuft", "inactive": "gestoppt", "failed": "fehlgeschlagen", "activating": "startet",
                 "deactivating": "wird beendet"}.get(ac, ac)
        add("ok" if en == "enabled" else "warn", "Autostart", en_de + ("" if en == "enabled" else " → sudo linprint service install"))
        add("ok" if ac == "active" else "warn", "Dienst", ac_de)
    else:
        add("warn", "systemd", "nicht vorhanden – Autostart manuell einrichten")

    wm = web_mode(cfg)
    add("ok", "Weboberfläche", WEB_MODE_TEXT[wm] + ("" if wm == "on" else " → einschalten: sudo linprint web on"))
    if is_packaged():
        add("ok", "Installation", "Debian-Paket (apt/dpkg)")
    if cfg.getbool("security", "web_login") and wm == "on":
        has = bool(cfg.get("security", "web_user") and cfg.get("security", "web_password_hash"))
        add("ok" if has else "error", "Login Weboberfläche",
            f"Benutzer '{cfg.get('security', 'web_user')}'" if has else "kein Passwort gesetzt → sudo linprint passwd")
    elif wm == "on":
        add("warn", "Login Weboberfläche", "deaktiviert (security.web_login = false)")

    ids = service_ids()
    if ids:
        wrong = []
        for d, _, files in os.walk(cfg.root):
            for n in [d] + [os.path.join(d, f) for f in files]:
                try:
                    if os.stat(n).st_uid != ids[0]:
                        wrong.append(os.path.relpath(n, cfg.root))
                except OSError:
                    pass
        add("ok" if not wrong else "error", "Dateirechte",
            "in Ordnung" if not wrong else f"{len(wrong)} Datei(en) falsch (z.B. {wrong[0]}) → sudo linprint fix-permissions")
        try:
            import grp as grpmod
            groups = [g.gr_name for g in grpmod.getgrall() if SERVICE_USER in g.gr_mem]
            add("ok" if "lp" in groups else "warn", "USB-Zugriff (Gruppe lp)",
                "ja" if "lp" in groups else "fehlt → sudo linprint service install")
        except Exception:
            pass
    else:
        add("warn", "Dienst-Benutzer", "'linprint' existiert noch nicht (sudo linprint service install)")

    for name, key, sect in (("API HTTP", "api_port_http", "http_enabled"), ("Web HTTP", "web_port_http", "http_enabled"),
                            ("API HTTPS", "api_port_https", "https_enabled"), ("Web HTTPS", "web_port_https", "https_enabled")):
        if cfg.getbool("network", sect) and not (name.startswith("Web") and wm == "off"):
            port = cfg.getint("network", key)
            up = tcp_reachable("127.0.0.1", port, 1)
            add("ok" if up else "warn", f"Port {port} ({name})", "erreichbar" if up else "nicht erreichbar")
    if cfg.getbool("network", "https_enabled"):
        ci = cert_info(cfg.cert_file) if os.path.exists(cfg.cert_file) else None
        if not ci:
            add("warn", "HTTPS-Zertifikat", "fehlt – wird beim Start erzeugt")
        else:
            add("ok" if ci["days_left"] > 30 else "warn", "HTTPS-Zertifikat",
                f"gültig bis {ci['expires']:%d.%m.%Y} ({ci['days_left']} Tage)")
            missing = [ip for ip in local_ips() if ip not in ci["san"]]
            if missing:
                add("warn", "Zertifikat-Adressen", f"IP {', '.join(missing)} fehlt → sudo linprint cert --trust")
    ntp = ntp_synced()
    drift = CLOCK.get("drift")
    if drift is not None and abs(drift) > 300:
        add("warn", "Uhrzeit", f"weicht um {abs(drift) // 60} Min. ab ({CLOCK['source']}) → Internet/NTP prüfen")
    elif ntp is False:
        add("warn", "Uhrzeit", "nicht mit einem Zeitserver abgeglichen (NTP) → sudo timedatectl set-ntp true")
    else:
        add("ok", "Uhrzeit", datetime.datetime.now().strftime("%d.%m.%Y %H:%M") + (" · NTP abgeglichen" if ntp else ""))
    if not cfg.getbool("cups", "enabled"):
        add("ok", "CUPS", "aus – nur Etikettendrucker" + (" (installiert, ungenutzt)" if cups_available() else ""))
    elif not cups_available():
        add("error", "CUPS", "eingeschaltet, aber nicht installiert → sudo linprint cups on")
    else:
        try:
            running = "is running" in _run(["lpstat", "-r"]).stdout.decode()
        except Exception:
            running = False
        add("ok" if running else "error", "CUPS", "läuft" if running else "läuft nicht → sudo systemctl enable --now cups")
        if running:
            for p in cups_printers():
                if p["status"] == "Disabled":
                    add("warn", f"Büro-Drucker {p['name']}", "angehalten → sudo cupsenable " + p["name"])
            grp = cups_admin_group()
            if grp and service_ids():
                try:
                    import grp as _g
                    members = _g.getgrnam(grp).gr_mem
                    add("ok" if SERVICE_USER in members else "warn", "CUPS-Rechte",
                        f"{SERVICE_USER} in Gruppe {grp}" if SERVICE_USER in members else f"fehlt → sudo usermod -aG {grp} {SERVICE_USER}")
                except KeyError:
                    pass
    for prog, pkg, what in (("pdftoppm", "poppler-utils", "PDF → ZPL"), ("rsvg-convert", "librsvg2-bin", "SVG"),
                            ("avahi-browse", "avahi-utils", "Bonjour-Suche"), ("openssl", "openssl", "Zertifikate")):
        add("ok" if shutil.which(prog) else "warn", what, prog if shutil.which(prog) else f"fehlt (Paket {pkg})")
    for p in raw_printers(cfg, check=True, zebra=True):
        add({"Available": "ok", "Warning": "warn"}.get(p["status"], "error"), f"Drucker {p['name']}",
            f"{p['device'] if p['conn'] == 'usb' else p['ip'] + ':' + p['port']} – {p['status_text']}")
    for k in ("document", "label"):
        v = cfg.get("printers", k)
        add("ok" if v else ("warn" if k == "label" else "ok"), {"label": "Standard Etikett", "document": "Standard Dokument"}[k], v or "nicht gesetzt")
    if cfg.getbool("features", "pc_capture"):
        if PC_ERR and time.time() - PC_ERR.get("when", 0) < 86400:
            add("warn", "PC-Erfassung", f"Fehler: {PC_ERR.get('error')} → sudo linprint fix-permissions")
        elif os.path.exists(cfg.config_dir) and not os.access(cfg.config_dir, os.W_OK):
            add("warn", "PC-Erfassung", f"{cfg.config_dir} nicht beschreibbar → sudo linprint fix-permissions")
        else:
            add("ok", "PC-Erfassung", f"{len(load_pcs(cfg))} PC(s) erfasst")
    return res


# ==========================================================================
# HTTP
# ==========================================================================

MAX_BODY = 100 * 1024 * 1024
DATA_KEYS = ("data", "content", "document", "file", "pdf", "zpl", "svg", "base64")


def decode_value(value, encoding=None):
    if isinstance(value, bytes):
        return value
    s = str(value)
    stripped = s.strip()
    if stripped.startswith("data:") and "," in stripped:
        stripped, encoding = stripped.split(",", 1)[1], "base64"
    enc = (encoding or "").lower()
    if enc == "base64":
        return base64.b64decode(stripped + "=" * (-len(stripped) % 4))
    if enc in ("text", "utf-8", "utf8", "raw", "plain"):
        return s.encode("utf-8")
    if detect_kind(s.encode("utf-8", "replace")):
        return s.encode("utf-8")
    try:
        return base64.b64decode(re.sub(r"\s+", "", stripped), validate=True)
    except Exception:
        return s.encode("utf-8")


def parse_multipart(body, content_type):
    msg = BytesParser(policy=HTTP_POLICY).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body)
    fields, files = {}, {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        if part.get_filename():
            files[name] = (part.get_filename(), payload, part.get_content_type())
        else:
            fields[name] = payload.decode("utf-8", "replace")
    return fields, files


# --------------------------------------------------------------------------
# Mitschnitt-Modus: unbekannte Anfragen (z.B. von einem Befundportal) analysieren,
# ohne Patientendaten ins Log zu schreiben
# --------------------------------------------------------------------------

SAFE_KEYS = {"printer", "printername", "type", "format", "copies", "encoding", "role", "dpi", "orientation",
             "rotate", "width", "height", "scale", "mode", "media", "labelsize", "papersize", "count", "quantity",
             "contenttype", "mimetype", "filename"}
_B64_RE = re.compile(r"^[A-Za-z0-9+/=_\-\s]+$")


_SAFE_FRAGMENTS = ("type", "format", "mode", "kind", "copies", "dpi", "orient", "rotat", "width", "height", "scale",
                   "encod", "printer", "media", "size", "count", "quantity", "role")


def _is_safe_key(key):
    k = key.lower().replace("_", "").replace("-", "")
    return k in SAFE_KEYS or any(f in k for f in _SAFE_FRAGMENTS)


def find_document(obj, depth=0):
    """Druckdaten in beliebigen JSON-Feldern finden (PDF/SVG/ZPL als Text, Base64 oder data:-URL)."""
    if depth > 6:
        return None
    if isinstance(obj, dict):
        items = list(obj.values())
    elif isinstance(obj, list):
        items = obj
    else:
        items = [obj]
    for v in items:
        if isinstance(v, (dict, list)):
            found = find_document(v, depth + 1)
            if found:
                return found
        elif isinstance(v, str) and len(v) >= 8:
            try:
                data = decode_value(v)
            except Exception:
                continue
            if detect_kind(data):
                return data
    return None


def capture_active(cfg):
    try:
        return float(cfg.get("logging", "capture_until", "0") or 0) > time.time()
    except ValueError:
        return False


def mask_zpl(text):
    """Feldinhalte (^FD…^FS) durch ihre Länge ersetzen – Aufbau bleibt sichtbar, Inhalt nicht."""
    text = re.sub(r"(\^F[DV])(.*?)(\^FS)", lambda m: f"{m.group(1)}<{len(m.group(2))} Zeichen>{m.group(3)}", text, flags=re.S)
    return re.sub(r"\s+", " ", text)


def _describe_value(key, v):
    if v is None or isinstance(v, (bool, int, float)):
        return json.dumps(v)
    if isinstance(v, dict):
        return "{" + ", ".join(f'"{k}": {_describe_value(str(k), x)}' for k, x in list(v.items())[:40]) + "}"
    if isinstance(v, list):
        return f"[{len(v)} Einträge" + (f": {_describe_value(key, v[0])}" if v else "") + "]"
    s = str(v)
    if _is_safe_key(key) and len(s) <= 80:
        return json.dumps(s, ensure_ascii=False)
    kind = detect_kind(s.encode("utf-8", "replace"))
    if kind == "zpl":
        return f'"<ZPL, {len(s)} Zeichen: {mask_zpl(s)[:160]}>"'
    if kind:
        return f'"<{kind.upper()}-Text, {len(s)} Zeichen>"'
    prefix = ""
    body = s
    if s.startswith("data:") and "," in s:
        prefix, body = s.split(",", 1)
        prefix = " " + prefix
    compact = re.sub(r"\s+", "", body)
    if len(compact) > 40 and _B64_RE.match(compact[:4000]):
        head = compact[:400]
        try:
            raw = base64.b64decode(head + "=" * (-len(head) % 4), altchars=b"-_" if ("-" in head or "_" in head) else None)
        except Exception:
            raw = b""
        return f'"<Base64{prefix}, {len(s)} Zeichen, Inhalt: {(detect_kind(raw) or "unbekannt").upper()}>"'
    return f'"<Text, {len(s)} Zeichen>"'


def describe_payload(body, ctype):
    if not body:
        return "ohne Inhalt"
    ct = (ctype or "").split(";")[0].strip().lower()
    try:
        if ct == "application/json" or body.lstrip()[:1] in (b"{", b"["):
            return "JSON " + _describe_value("", json.loads(body.decode("utf-8")))
        if ct == "multipart/form-data":
            fields, files = parse_multipart(body, ctype)
            parts = [f"{k}={_describe_value(k, v)}" for k, v in fields.items()]
            parts += [f'{k}=Datei ({fct}, {len(d)} Bytes, Inhalt: {(detect_kind(d) or "unbekannt").upper()})'
                      for k, (_, d, fct) in files.items()]
            return "Formular: " + ", ".join(parts)
        if ct == "application/x-www-form-urlencoded" and not detect_kind(body):
            f = {k: v[-1] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}
            return "Formular: " + ", ".join(f"{k}={_describe_value(k, v)}" for k, v in f.items())
    except Exception:
        pass
    kind = detect_kind(body)
    if kind == "zpl":
        return f"ZPL, {len(body)} Bytes: " + mask_zpl(body.decode("utf-8", "replace"))[:400]
    if kind:
        return f"{kind.upper()}, {len(body)} Bytes"
    return _describe_value("", body.decode("utf-8", "replace")) + f" ({len(body)} Bytes)"


def describe_request(h, body=b""):
    hdr = []
    for k in ("Origin", "Referer", "Content-Type", "Accept", "User-Agent"):
        v = h.headers.get(k)
        if v:
            if k == "Referer":
                pu = urlparse(v)
                v = f"{pu.scheme}://{pu.netloc}"
            hdr.append(f"{k}: {v[:90]}")
    for k, v in h.headers.items():
        if k.lower().startswith("x-") and k.lower() != "x-api-key":
            hdr.append(f"{k}: {v[:60]}")
    if h.headers.get("Authorization") or h.headers.get("X-Api-Key"):
        hdr.append("Anmeldedaten: vorhanden")
    u = urlparse(h.path)
    qs = "&".join(f"{k}={v[-1] if _is_safe_key(k) else '<' + str(len(v[-1])) + ' Zeichen>'}"
                  for k, v in parse_qs(u.query).items())
    proto = "HTTPS" if h.tls else "HTTP"
    return (f"{h.command} {u.path}{'?' + qs if qs else ''} [{proto} Port {h.server.server_port}, von {h.client_ip}] "
            f"{' | '.join(hdr)} → {describe_payload(body, h.headers.get('Content-Type', ''))}")


def log_api_request(h):
    """Nach jeder API-Anfrage: Mitschnitt schreiben bzw. unbekannte Aufrufe melden; Rest des Bodys verwerfen."""
    if not hasattr(h, "_body") and int(h.headers.get("Content-Length") or 0) > 0:
        try:
            h.read_body()  # unbekannte Pfade: Body lesen, damit Keep-Alive-Verbindungen sauber bleiben
        except Exception:
            pass
    status = getattr(h, "_status", None)
    if capture_active(h.cfg):
        log.info("MITSCHNITT %s → Antwort %s", describe_request(h, getattr(h, "_body", b"")), status)
    elif status == 404:
        log.warning("Unbekannter Aufruf: %s %s (%s, %s Bytes) – Details mit: linprint capture on",
                    h.command, urlparse(h.path).path, h.headers.get("Content-Type", "-"),
                    h.headers.get("Content-Length", "0"))


class BaseHandler(BaseHTTPRequestHandler):
    server_version = f"{NAME}/{VERSION}"
    protocol_version = "HTTP/1.1"
    timeout = 60
    cfg = None

    def log_message(self, fmt, *args):
        log.debug("%s %s", self.client_address[0], fmt % args)

    def parse_request(self):
        # Keep-Alive: Zustand der vorherigen Anfrage auf derselben Verbindung verwerfen
        self.__dict__.pop("_body", None)
        self.__dict__.pop("_status", None)
        ok = super().parse_request()
        if ok and self.tls:
            note_tls(self.client_address[0], True, self.headers.get("User-Agent", ""))
        return ok

    @property
    def tls(self):
        return isinstance(self.connection, ssl.SSLSocket)

    @property
    def client_ip(self):
        ip = self.client_address[0]
        return ip[7:] if ip.startswith("::ffff:") else ip

    def cors_headers(self):
        allowed = [o.strip() for o in self.cfg.get("security", "cors_origins", "*").split(",") if o.strip()]
        origin = self.headers.get("Origin")
        if "*" in allowed:
            self.send_header("Access-Control-Allow-Origin", origin or "*")
        elif origin and origin in allowed:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, Authorization, X-Api-Key, X-Printer, X-Type, X-Copies, X-Title, X-User")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Max-Age", "600")

    def do_OPTIONS(self):
        self.send_response(204)
        self.cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_body(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.cors_headers()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            if isinstance(v, list):
                for x in v:
                    self.send_header(k, x)
            else:
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, obj, code=200, extra=None):
        self.send_body(code, json.dumps(obj, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
                       "application/json; charset=utf-8", extra)

    def redirect(self, location, cookies=None):
        extra = {"Location": location}
        if cookies:
            extra["Set-Cookie"] = cookies
        self.send_body(303, b"", "text/plain", extra)

    def read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise PrintError("Dokument zu gross")
        self._body = self.rfile.read(length) if length else b""
        return self._body

    def send_response(self, code, message=None):
        self._status = code
        super().send_response(code, message)

    def route(self):
        u = urlparse(self.path)
        return (u.path.rstrip("/") or "/"), {k: v[-1] for k, v in parse_qs(u.query).items()}


def queue_action(cfg, d):
    a, jid = d.get("action"), d.get("id") or None
    if a == "retry":
        QUEUE.retry(jid)
        return "Wird sofort erneut gesendet"
    if a == "delete":
        QUEUE.delete(jid)
        return "Auftrag gelöscht"
    if a == "clear":
        return f"{QUEUE.clear()} Auftrag/Aufträge gelöscht"
    if a == "redirect":
        QUEUE.redirect(cfg, jid, d.get("printer") or "")
        return f"Umgeleitet an {d.get('printer')}"
    raise ValueError("Unbekannte Aktion")


class ApiHandler(BaseHandler):

    def route(self):
        """Stabile API-Version: /api/v1/… = bisherige Pfade (Befundportale können sich darauf verlassen)."""
        path, q = BaseHandler.route(self)
        low = path.lower()
        if low == "/api/v1" or low.startswith("/api/v1/"):
            path = path[7:] or "/"
        return path, q

    def authorized(self, q):
        key = self.cfg.get("security", "api_key", "")
        if not key:
            return True
        given = self.headers.get("X-Api-Key") or q.get("api_key", "")
        return hmac.compare_digest(given.encode(), key.encode())

    def printers_payload(self):
        printers = all_printers(self.cfg)
        doc, lab = self.cfg.get("printers", "document"), self.cfg.get("printers", "label")
        st = match_station(self.cfg, self.client_ip)  # Standarddrucker dieses Arbeitsplatzes
        if st:
            doc, lab = st.get("document") or doc, st.get("label") or lab
        return {"printers": [p["name"] for p in printers], "printerDetails": printers,
                "defaultPrinters": {"document": doc, "label": lab}, "document": doc, "label": lab,
                "systemDefault": cups_default()}

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            self._get()
        finally:
            log_api_request(self)

    def do_POST(self):
        try:
            self._post()
        finally:
            log_api_request(self)

    def do_OPTIONS(self):
        try:
            super().do_OPTIONS()
        finally:
            log_api_request(self)

    def _get(self):
        path, q = self.route()
        if path.lower() == "/health":  # ohne Login/Token: nur Zähler, keine Druckdaten
            if not self.cfg.getbool("rmm", "kuma") and self.client_ip not in ("127.0.0.1", "::1"):
                return self.send_json({"error": "not found – Überwachung (Uptime Kuma) ist ausgeschaltet"}, 404)
            h = health(self.cfg)
            return self.send_json(h, 503 if q.get("strict") and h["status"] != "ok" else 200)
        if not api_allowed(self.cfg, self.client_ip):
            log.warning("Druck-API: Zugriff von %s abgelehnt (security.api_allow)", self.client_ip)
            return self.send_json({"success": False, "error": "forbidden: IP nicht freigegeben"}, 403)
        if not self.authorized(q):
            return self.send_json({"success": False, "error": "unauthorized"}, 401)
        lp = path.lower()
        if lp == "/":
            return self.send_json({"service": NAME, "version": VERSION, "status": "running", "api": "v1",
                                   "endpoints": ["/getPrinters", "/status", "/jobs", "/print",
                                                 "/printPDF", "/printSVG", "/printZPL", "/printRaw"]})
        if lp in ("/getprinters", "/printers"):
            note_client(self.client_ip, self.headers.get("User-Agent", ""), self.headers.get("Origin", ""))
            return self.send_json(self.printers_payload())
        if lp.startswith("/internal/") and self.client_ip in ("127.0.0.1", "::1"):
            if lp == "/internal/rmm":
                lvl, text, data = rmm_status(self.cfg)
                return self.send_json({"level": lvl, "text": text, **data})
            if lp == "/internal/summary":
                return self.send_json(build_summary(self.cfg))
            if lp == "/internal/queue":
                return self.send_json({"queue": QUEUE.snapshot()})
            if lp == "/internal/clients":
                return self.send_json({"clients": recent_clients(self.cfg)})
            if lp == "/internal/tls":
                return self.send_json({"clients": tls_clients(self.cfg)})
            if lp == "/internal/origins":
                return self.send_json({"origins": recent_origins(), "clients": recent_clients(self.cfg)})
            if lp == "/internal/stats":
                STATS.flush()
                return self.send_json({"ok": True})
            if lp == "/internal/jobs":
                with JOBS_LOCK:
                    jobs = list(JOBS)[:50]
                return self.send_json({"jobs": jobs, "reprint": REPRINT.ids()})
        if lp in ("/status", "/version"):
            return self.send_json({"service": NAME, "version": VERSION, "status": "running", "api": "v1",
                                   "cups": cups_available(), "time": datetime.datetime.now().isoformat()})
        if lp == "/jobs":
            with JOBS_LOCK:
                return self.send_json({"jobs": list(JOBS)[:50]})
        self.send_json({"success": False, "error": "not found"}, 404)

    def _post(self):
        path, q = self.route()
        if path.lower() == "/internal/restart" and self.client_ip in ("127.0.0.1", "::1"):
            if not hmac.compare_digest(self.headers.get("X-LinPrint-Token", ""), INTERNAL_TOKEN):
                return self.send_json({"ok": False, "error": "Neustart nur als root (sudo linprint restart) oder aus der Web-Konsole"}, 403)
            try:
                d = json.loads(self.read_body().decode("utf-8") or "{}")
                tgt = "device" if d.get("target") == "device" else "service"
                ok_ = do_restart(self.cfg, tgt, "console", "Web-Konsole/Shell")
                return self.send_json({"ok": bool(ok_), "error": "" if ok_ else "Dienst läuft nicht unter systemd"})
            except ValueError as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
        if path.lower() == "/internal/queue" and self.client_ip in ("127.0.0.1", "::1"):
            try:
                d = json.loads(self.read_body().decode("utf-8") or "{}")
                return self.send_json({"ok": True, "message": queue_action(self.cfg, d)})
            except (ValueError, PrintError) as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
        if path.lower() == "/internal/reprint" and self.client_ip in ("127.0.0.1", "::1"):
            try:
                d = json.loads(self.read_body().decode("utf-8") or "{}")
                job = reprint_job(self.cfg, str(d.get("id", "")), d.get("printer") or None, source="cli")
                return self.send_json({"ok": True, "job": job})
            except (ValueError, PrintError) as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
        if not api_allowed(self.cfg, self.client_ip):
            log.warning("Druck-API: Zugriff von %s abgelehnt (security.api_allow)", self.client_ip)
            return self.send_json({"success": False, "error": "forbidden: IP nicht freigegeben"}, 403)
        if not self.authorized(q):
            return self.send_json({"success": False, "error": "unauthorized"}, 401)
        kinds = {"/print": None, "/printdocument": "pdf", "/printpdf": "pdf", "/printsvg": "svg",
                 "/printzpl": "zpl", "/printlabel": None, "/printraw": "raw"}
        lp = path.lower()
        if lp not in kinds:
            return self.send_json({"success": False, "error": "not found"}, 404)
        try:
            body = self.read_body()
            ctype = self.headers.get("Content-Type", "")
            ct = ctype.split(";")[0].strip().lower()
            params = dict(q)
            for h, k in (("X-Printer", "printer"), ("X-Type", "type"), ("X-Copies", "copies"), ("X-Title", "title")):
                if self.headers.get(h):
                    params.setdefault(k, self.headers[h])
            data = None
            if ct == "application/json":
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    payload = {"data": payload}
                for k in ("printer", "printerName", "printer_name", "type", "format", "copies", "title", "encoding", "role"):
                    if payload.get(k) not in (None, ""):
                        params["printer" if k in ("printerName", "printer_name") else k] = payload[k]
                for k in DATA_KEYS:
                    if payload.get(k):
                        data = decode_value(payload[k], params.get("encoding") or ("base64" if k == "base64" else None))
                        if k in ("pdf", "zpl", "svg"):
                            params.setdefault("type", k)
                        break
                if data is None or not detect_kind(data):
                    data = find_document(payload) or data
            elif ct == "multipart/form-data":
                fields, files = parse_multipart(body, ctype)
                params.update({k: v for k, v in fields.items() if k not in DATA_KEYS})
                if files:
                    _, data, fct = next(iter(files.values()))
                    if "pdf" in fct:
                        params.setdefault("type", "pdf")
                else:
                    for k in DATA_KEYS:
                        if fields.get(k):
                            data = decode_value(fields[k], params.get("encoding"))
                            break
            elif ct == "application/x-www-form-urlencoded" and not detect_kind(body):
                fields = {k: v[-1] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}
                params.update({k: v for k, v in fields.items() if k not in DATA_KEYS})
                for k in DATA_KEYS:
                    if fields.get(k):
                        data = decode_value(fields[k], params.get("encoding"))
                        break
            else:
                data = base64.b64decode(body) if params.get("encoding", "").lower() == "base64" else body
                if "pdf" in ct:
                    params.setdefault("type", "pdf")
                elif "svg" in ct:
                    params.setdefault("type", "svg")
            role = params.get("role") or ("label" if lp in ("/printzpl", "/printsvg", "/printlabel")
                                          else "document" if lp in ("/printpdf", "/printdocument") else None)
            kind = kinds[lp] or params.get("type") or params.get("format")
            detected = detect_kind(data or b"")
            if detected in ("pdf", "svg") and kind != detected:
                kind = detected
            note_client(self.client_ip, self.headers.get("User-Agent", ""), self.headers.get("Origin", ""))
            note_pc(self.cfg, self.client_ip, self.headers.get("User-Agent", ""),
                    str(params.get("pc") or self.headers.get("X-LinPrint-PC") or "")[:40])
            cuser = (params.get("user") or params.get("username") or self.headers.get("X-User")
                     or self.headers.get("X-LinPrint-User") or "")
            job = print_document(self.cfg, data or b"", kind=kind,
                                 printer=params.get("printer") or params.get("printerName"),
                                 copies=params.get("copies", 1), title=params.get("title"), role=role,
                                 client_ip=self.client_ip, client_user=str(cuser)[:60] or None)
            self.send_json({"success": True, "status": job["status"], "job": job})
        except (PrintError, ValueError, json.JSONDecodeError) as e:
            self.send_json({"success": False, "status": "error", "error": str(e)}, 400)
        except Exception as e:
            log.exception("Unerwarteter Fehler")
            self.send_json({"success": False, "status": "error", "error": str(e)}, 500)


ADMIN_AUDIT = {  # Pfad der Weboberfläche → Aktion im Audit-Log
    "/ui/api/account": "USER_UPDATED",
    "/ui/api/printers/add": "PRINTER_CREATED", "/ui/api/cups/add": "PRINTER_CREATED",
    "/ui/api/printers/delete": "PRINTER_DELETED", "/ui/api/cups/delete": "PRINTER_DELETED",
    "/ui/api/defaults": "PRINTER_UPDATED", "/ui/api/zebra/settings": "PRINTER_UPDATED",
    "/ui/api/zebra/action": "PRINTER_UPDATED", "/ui/api/zebra/send": "PRINTER_UPDATED",
    "/ui/api/odometer": "PRINTER_UPDATED",
    "/ui/api/stations/save": "STATION_SAVED", "/ui/api/stations/delete": "STATION_DELETED",
    "/ui/api/stations/fallback": "SETTINGS_CHANGED", "/ui/api/security": "SETTINGS_CHANGED",
    "/ui/api/alerts": "SETTINGS_CHANGED", "/ui/api/capture": "SETTINGS_CHANGED",
    "/ui/api/queue": "QUEUE_ACTION", "/ui/api/backup": "BACKUP_CREATED",
    "/ui/api/restore": "BACKUP_RESTORED", "/ui/api/update": "UPDATE_STARTED",
    "/ui/api/branding": "SETTINGS_CHANGED", "/ui/api/praxis": "SETTINGS_CHANGED",
    "/ui/api/features": "SETTINGS_CHANGED", "/ui/api/statuspage": "SETTINGS_CHANGED",
    "/ui/api/cups/install": "SETTINGS_CHANGED", "/ui/api/security/harden": "SETTINGS_CHANGED",
    "/ui/api/security/dhcp_ack": "SETTINGS_CHANGED", "/ui/api/update/channel": "SETTINGS_CHANGED", "/ui/api/cert/ca": "SETTINGS_CHANGED", "/ui/api/rmm": "SETTINGS_CHANGED",
}


class WebHandler(BaseHandler):

    def cors_headers(self):
        pass

    # --- Sprache --------------------------------------------------------
    def ui_lang(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "linprint_lang" and v in UI_LANGS:
                return v
        lang = self.cfg.get("general", "UI_LANGUAGE", "de").lower()
        return lang if lang in UI_LANGS else "de"

    # --- Login ------------------------------------------------------------
    def login_enabled(self):
        return self.cfg.getbool("security", "web_login")

    def note_web_pc(self):
        """Testdruck/Nochmals drucken aus der Weboberfläche: auch dieser PC erscheint unter „PCs“."""
        note_pc(self.cfg, self.client_ip, self.headers.get("User-Agent", ""))

    def session_token(self):
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "linprint_session":
                return v
        return ""

    def current_user(self, touch=None):
        """touch: zählt dieser Aufruf als Bedienung? Standard: POST, Seitenaufruf oder Header X-LP-Active."""
        if not self.login_enabled():
            return "-"
        v = self.session_token()
        if not v:
            return None
        if touch is None:
            touch = self.command == "POST" or self.headers.get("X-LP-Active") == "1" or not self.path.startswith("/ui/api/")
        return check_session(self.cfg, v, touch)

    def cookie(self, value, max_age):
        return (f"linprint_session={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
                + ("; Secure" if self.tls else ""))

    def same_origin(self):
        origin = self.headers.get("Origin")
        return not origin or urlparse(origin).netloc == self.headers.get("Host", "")

    def login_page(self, error="", code=200, lang=None, set_lang=False, idle=False):
        lang = lang or self.ui_lang()
        t = lambda x: html.escape(tr(self.cfg, lang, x))
        configured = bool(self.cfg.get("security", "web_user") and self.cfg.get("security", "web_password_hash"))
        notice = "" if configured else (
            f'<p class="note">{t("Es ist noch kein Admin-Konto eingerichtet.")}<br>{t("Auf dem Gerät ausführen:")}'
            '<br><code>sudo linprint passwd</code></p>')
        if not self.tls and self.cfg.getbool("network", "https_enabled"):
            notice += f'<p class="note warn">{t("Unverschlüsselte Verbindung – bitte HTTPS verwenden.")}</p>'
        if idle:
            notice += f'<p class="note">{t("Sie wurden nach längerer Inaktivität automatisch abgemeldet.")}</p>'
        langs = " · ".join(f'<a href="/login?lang={k}"{" class=on" if k == lang else ""}>{k.upper()}</a>' for k in UI_LANGS)
        page = (LOGIN_HTML.replace("{{error}}", f'<p class="err">{t(error)}</p>' if error else "")
                .replace("{{notice}}", notice).replace("{{version}}", VERSION).replace("{{langs}}", langs)
                .replace("{{lang}}", lang).replace("{{t_title}}", t("LinPrint – Anmelden"))
                .replace("{{t_sub}}", t("{0} · Druckerverwaltung").replace("{0}", html.escape(socket.gethostname())))
                .replace("{{t_user}}", t("Benutzername")).replace("{{t_pw}}", t("Passwort")).replace("{{t_login}}", t("Anmelden"))
                .replace("{{disabled}}", "" if configured else "disabled").replace("{{brand}}", brand_html(self.cfg))
                .replace("{{theme}}", ui_theme(self.cfg)).replace("{{support}}", support_html(self.cfg, t)))
        extra = {"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"}
        if set_lang:
            extra["Set-Cookie"] = (f"linprint_lang={lang}; Path=/; Max-Age=31536000; SameSite=Strict"
                                   + ("; Secure" if self.tls else ""))
        self.send_body(code, page.encode("utf-8"), "text/html; charset=utf-8", extra)

    def maybe_redirect_https(self):
        if (self.tls or not self.cfg.getbool("network", "https_enabled")
                or not self.cfg.getbool("security", "web_redirect_https")):
            return False
        host = self.headers.get("Host") or "localhost"
        if host.startswith("["):
            host = host.split("]")[0] + "]"
        elif ":" in host:
            host = host.rsplit(":", 1)[0]
        self.redirect(f"https://{host}:{self.cfg.get('network', 'web_port_https')}{self.path}")
        return True

    PUBLIC = ("/favicon.svg", "/favicon.ico", "/logo", "/status", "/status/", "/status/api", "/handbuch")
    status_only = False  # Headless mit Statusseite (sudo linprint web off --keep-status)

    def do_GET(self):
        path, q = self.route()
        if path in self.PUBLIC:  # ohne Login, auch über HTTP (Tablet am Empfang)
            return self.public_get(path)
        if path in ("/zertifikat", "/certificate"):   # Seite zum Verteilen (ohne Login, nur öffentliche Daten)
            d = cert_distribution(self.cfg)
            page = (CERT_PAGE.replace("{{host}}", html.escape(socket.gethostname())).replace("{{name}}", d["name"])
                    .replace("{{fp}}", d["fingerprint"] or "–")
                    .replace("{{what}}", "Stammzertifikat (gilt nur für dieses Gerät)" if d["mode"] == "ca" else "Zertifikat")
                    .replace("{{note}}", "Das Stammzertifikat ist auf die Adressen dieses Geräts beschränkt (Name Constraints) – "
                                         "es kann keine anderen Webseiten beglaubigen." if d["mode"] == "ca" else ""))
            return self.send_body(200, page.encode(), "text/html; charset=utf-8", {"X-Content-Type-Options": "nosniff"})
        if path.startswith("/zertifikat/") and path.endswith(".cer"):
            fp, der = cert_fingerprint(trust_anchor(self.cfg))
            if not der:
                return self.send_body(404, b"Kein Zertifikat vorhanden", "text/plain; charset=utf-8")
            return self.send_body(200, der, "application/pkix-cert",
                                  {"Content-Disposition": f'attachment; filename="{cert_distribution(self.cfg)["name"]}"'})
        if path in ("/linprint.crt", "/cert"):  # öffentliches Zertifikat (ohne Schlüssel) zum Importieren
            try:
                with open(trust_anchor(self.cfg), "rb") as f:
                    pem = f.read()
            except OSError:
                return self.send_body(404, b"Kein Zertifikat vorhanden", "text/plain; charset=utf-8")
            return self.send_body(200, pem, "application/x-x509-ca-cert",
                                  {"Content-Disposition": f'attachment; filename="linprint-{socket.gethostname()}.crt"'})
        if self.status_only:  # nur Statusseite: keine Anmeldung, keine Verwaltung über das Netz
            return self.redirect("/status") if path == "/" else self.send_body(
                404, b"Weboberflaeche ausgeschaltet (Headless) - nur /status ist erreichbar", "text/plain; charset=utf-8")
        if self.maybe_redirect_https():
            return
        if path == "/login":
            if q.get("lang") in UI_LANGS:
                return self.login_page(lang=q["lang"], set_lang=True)
            if not self.current_user() or not self.login_enabled():
                return self.login_page(idle=q.get("idle") == "1")
            return self.redirect("/")
        if path == "/logout":
            return self.redirect("/login", self.cookie("", 0))
        user = self.current_user()
        if (not user and path == "/" and self.cfg.getbool("general", "status_page")
                and "linprint_session=" not in self.headers.get("Cookie", "")):
            return self.public_get("/status")  # Startseite ohne Login: Statusseite mit Knopf „Anmelden“
        if not user:
            if path.startswith("/ui/api/"):
                return self.send_json({"ok": False, "error": "login required"}, 401)
            stale = "linprint_session=" in self.headers.get("Cookie", "")
            return self.redirect("/login", self.cookie("", 0) if stale else None)
        if path == "/":
            return self.send_body(200, WEB_UI.replace("{{brand}}", brand_html(self.cfg)).replace("{{theme}}", ui_theme(self.cfg)).encode("utf-8"), "text/html; charset=utf-8",
                                  {"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"})
        if path == "/ui/api/state":
            return self.send_json(self.state(user))
        if path == "/ui/api/info":
            return self.send_json(device_info(self.cfg))
        if path == "/ui/api/console/poll":
            return self.send_json(CONSOLE.poll(self.session_token(), q.get("job", ""), int(q.get("pos") or 0)))
        if path == "/ui/api/console/banner":
            if not web_console_on(self.cfg):
                return self.send_json({"ok": False, "error": "Web-Konsole ist ausgeschaltet"}, 403)
            return self.send_json({"wide": header_lines(cols=100, force=True), "narrow": header_lines(cols=60, force=True),
                                   "summary": status_lines_safe(self.cfg)})
        if path == "/ui/api/ping":
            return self.send_json({"ok": True, "idle_left": session_idle_left(self.cfg, self.session_token()),
                                   "idle_minutes": idle_limit(self.cfg) // 60})
        if path == "/ui/api/discover":
            return self.send_json(DISCOVERY.snapshot())
        if path == "/ui/api/drivers":
            return self.send_json({"drivers": cups_drivers(q.get("q", ""))})
        if path == "/ui/api/doctor":
            return self.send_json({"checks": doctor(self.cfg)})
        if path == "/ui/api/stats":
            names = [p["name"] for p in all_printers(self.cfg, check=False)]
            warn_km = int(self.cfg.get("stats", "head_warn_km", "0") or 0)
            try:
                days = int(q.get("days") or 30)
            except ValueError:
                days = 30
            return self.send_json({**STATS.summary(names), "odometer": ODOMETER, "head_warn_km": warn_km,
                                   "clients": STATS.clients_summary(q.get("printer") or None, None if days <= 0 else days, self.cfg),
                                   "activity": STATS.hours_summary(30), "tls": tls_clients(self.cfg),
                                   "origins": recent_origins()})
        if path == "/ui/api/audit":
            cat = {"print": "PRINT", "admin": "ADMIN"}.get(q.get("category", "").lower())
            return self.send_json({"entries": read_audit(self.cfg, cat, 100)})
        if path == "/ui/api/usb":
            return self.send_json({"devices": usb_lp_devices()})
        if path == "/ui/api/update/releases":
            try:
                rels = releases_cached(self.cfg, 0 if q.get("refresh") else 600)
            except PrintError as e:
                return self.send_json({"ok": False, "error": str(e)}, 502)
            return self.send_json({"current": VERSION, "releases": [
                {k: r[k] for k in ("tag", "date", "prerelease", "notes")} for r in rels]})
        if path == "/ui/api/update/progress":
            return self.send_json({**UPDATE_PROG, "current": VERSION})
        if path == "/ui/api/netz":
            return self.send_json(net_overview(self.cfg))
        if path == "/ui/api/security/check":
            ci = cert_info(self.cfg.cert_file) if os.path.exists(self.cfg.cert_file) else None
            lvl, text, _ = rmm_status(self.cfg)
            return self.send_json({"checks": security_checks(self.cfg), "hardened": is_hardened(self.cfg),
                                   "plan": [x[3] for x in hardened_plan(self.cfg)], "cert": {
                                       "mode": cert_mode(self.cfg), "expires": f"{ci['expires']:%d.%m.%Y}" if ci else "",
                                       **cert_distribution(self.cfg)}, "lna": lna_check(self.cfg),
                                   "rmm": {"level": lvl, "text": text, **{k: self.cfg.get("rmm", k) for k in DEFAULTS["rmm"]},
                                           "agents": {k: rmm_agent_present(k) for k in RMM_AGENTS},
                                           "health": f"http://{primary_ip()}:{self.cfg.get('network', 'api_port_http')}/health"
                                           if self.cfg.getbool("network", "http_enabled") else
                                           f"https://{primary_ip()}:{self.cfg.get('network', 'api_port_https')}/health"}})
        if path == "/ui/api/pcs":
            return self.send_json({"pcs": pcs_list(self.cfg), "capture": self.cfg.getbool("features", "pc_capture"),
                                   "stations": [s["name"] for s in load_stations(self.cfg)]})
        if path == "/ui/api/cups/install":
            return self.send_json({**cups_install_state(self.cfg), "enabled": self.cfg.getbool("cups", "enabled")})
        if path == "/ui/api/update":
            if q.get("check"):
                check_update(self.cfg)
            return self.send_json({**UPDATE, "current": VERSION, "repo": self.cfg.get("update", "repo"),
                                   "history": update_history(self.cfg)[-10:][::-1], "backups": list_update_backups(self.cfg),
                                   "risk": queue_risk(self.cfg)})
        if path == "/ui/api/zebra":
            try:
                return self.send_json(zebra_details(get_raw(self.cfg, q.get("name", ""))))
            except (PrintError, ValueError, OSError) as e:
                return self.send_json({"reachable": False, "error": str(e)})
        if path == "/ui/api/audit/export":
            cat = {"print": "PRINT", "admin": "ADMIN"}.get(q.get("category", "").lower())
            buf = io.StringIO()
            w = csv.writer(buf, delimiter=";")
            w.writerow(["Zeit", "Benutzer", "Bereich", "Aktion", "Details", "Status"])
            for e in read_audit(self.cfg, cat, 5000):
                w.writerow([e.get("created_at"), e.get("username"), e.get("category"), e.get("action"),
                            json.dumps(e.get("details"), ensure_ascii=False) if not isinstance(e.get("details"), str) else e.get("details"),
                            e.get("status")])
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "audit", "category": cat or "alle"})
            name = f"linprint-audit-{socket.gethostname()}-{datetime.date.today().isoformat()}.csv"
            return self.send_body(200, ("\ufeff" + buf.getvalue()).encode("utf-8"), "text/csv; charset=utf-8",
                                  {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/logs/export":
            data = b""
            for f in sorted(glob.glob(self.cfg.log_file + "*"), reverse=True):  # ältere Rotationen zuerst
                try:
                    with open(f, "rb") as fh:
                        data += fh.read()
                except OSError:
                    pass
            log_audit(self.cfg, user, "ADMIN", "LOGS_EXPORTED", {"what": "systemlog"})
            name = f"linprint-systemlog-{socket.gethostname()}-{datetime.date.today().isoformat()}.log"
            return self.send_body(200, data, "text/plain; charset=utf-8", {"Content-Disposition": f'attachment; filename="{name}"'})
        if path == "/ui/api/logs":
            lines = []
            if os.path.exists(self.cfg.log_file):
                with open(self.cfg.log_file, encoding="utf-8", errors="replace") as f:
                    lines = collections.deque(f, maxlen=300)
            return self.send_body(200, "".join(lines).encode("utf-8"), "text/plain; charset=utf-8")
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        if not self.same_origin():
            return self.send_json({"ok": False, "error": "forbidden"}, 403)
        path, _ = self.route()
        if path == "/status/api/action":
            return self.status_action()
        if self.status_only:
            return self.send_json({"ok": False, "error": "web interface disabled"}, 404)
        if path == "/login":
            return self.handle_login()
        if path == "/logout":
            return self.redirect("/login", self.cookie("", 0))
        user = self.current_user()
        if not user:
            return self.send_json({"ok": False, "error": "login required"}, 401)
        if "application/json" not in self.headers.get("Content-Type", ""):
            return self.send_json({"ok": False, "error": "forbidden"}, 403)
        try:
            data = json.loads(self.read_body().decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return self.send_json({"ok": False, "error": "invalid json"}, 400)
        action = ADMIN_AUDIT.get(path)
        if path == "/ui/api/odometer" and not data.get("reset"):
            action = None
        try:
            r = self.handle_api(path, data, user)
            if action:
                log_audit(self.cfg, user, "ADMIN", action, {"path": path, **data})
            return r
        except (ValueError, OSError, PrintError, subprocess.SubprocessError, KeyError) as e:
            if action:
                log_audit(self.cfg, user, "ADMIN", action, {"path": path, **data, "error": str(e)}, "ERROR")
            self.send_json({"ok": False, "error": str(e)}, 400)

    def handle_login(self):
        if self.maybe_redirect_https():
            return
        wait = GUARD.blocked(self.client_ip)
        if wait:
            return self.login_page(f"Zu viele Fehlversuche – bitte {wait} Sekunden warten.", 429)  # wird übersetzt
        fields = {k: v[-1] for k, v in parse_qs(self.read_body().decode("utf-8", "replace")).items()}
        user, pw = fields.get("user", "").strip(), fields.get("password", "")
        good_user = self.cfg.get("security", "web_user", "")
        stored = self.cfg.get("security", "web_password_hash", "")
        if good_user and stored and hmac.compare_digest(user, good_user) and check_password(pw, stored):
            GUARD.success(self.client_ip)
            log.info("Login: %s von %s", user, self.client_ip)
            hours = int(self.cfg.get("security", "session_hours", "12"))
            return self.redirect("/", self.cookie(make_session(self.cfg, user), hours * 3600))
        GUARD.failed(self.client_ip)
        log.warning("Fehlgeschlagener Login für '%s' von %s", user[:40], self.client_ip)
        time.sleep(1)
        self.login_page("Benutzername oder Passwort falsch.", 401)

    def public_get(self, path):
        sec = {"X-Content-Type-Options": "nosniff"}
        if path == "/handbuch":   # Praxis-Handbuch (PDF) ohne Login – auch von der Statusseite verlinkt
            hp = handbook_path(self.cfg)
            if not hp:
                return self.send_body(404, b"Handbuch nicht vorhanden", "text/plain; charset=utf-8", sec)
            with open(hp, "rb") as f:
                return self.send_body(200, f.read(), "application/pdf",
                                      {**sec, "Content-Disposition": 'inline; filename="LinPrint-Praxis-Handbuch.pdf"'})
        if path in ("/favicon.svg", "/favicon.ico"):
            return self.send_body(200, LOGO_SVG.encode(), "image/svg+xml", sec)
        if path == "/logo":
            li = logo_info(self.cfg)
            data, ctype = LOGO_SVG.encode(), "image/svg+xml"
            if li:
                try:
                    with open(logo_path(self.cfg), "rb") as f:
                        data, ctype = f.read(), li["type"]
                except OSError:
                    pass
            return self.send_body(200, data, ctype, {**sec, "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
        lang = self.ui_lang()
        t = lambda x: tr(self.cfg, lang, x)
        if not self.cfg.getbool("general", "status_page"):
            if path == "/status/api":
                return self.send_json({"ok": False, "error": "Statusseite ist ausgeschaltet"}, 404)
            msg = html.escape(t("Die Statusseite ist ausgeschaltet."))
            return self.send_body(404, f"<!DOCTYPE html><meta charset=utf-8><title>LinPrint</title><p>{msg}</p>".encode(),
                                  "text/html; charset=utf-8", sec)
        if path == "/status/api":
            return self.send_json(self.status_data(lang))
        login_btn = ""
        if not self.status_only and self.login_enabled():
            login_btn = (f'<a class="btn-login" href="/{"" if self.current_user(touch=False) else "login"}">'
                         f'{html.escape(t("Zur Verwaltung") if self.current_user(touch=False) else t("Anmelden"))}</a>')
        page = (STATUS_HTML.replace("{{lang}}", lang).replace("{{brand}}", brand_html(self.cfg))
                .replace("{{theme}}", ui_theme(self.cfg)).replace("{{login}}", login_btn)
                .replace("{{support}}", support_html(self.cfg, t))
                .replace("{{notice}}", notice_html(self.cfg, edit=bool(not self.status_only and self.current_user(touch=False)), t=t))
                .replace("{{footer}}", html.escape(f"LinPrint {VERSION} · {socket.gethostname()}"
                                                   + (f" · {AUTHOR}" if self.cfg.getbool("status", "show_author") else ""))
                         + (f' · <a href="/handbuch" style="color:inherit">{html.escape(t("Anleitung (PDF)"))}</a>' if handbook_path(self.cfg) else ""))
                .replace("{{title}}", html.escape(self.cfg.get("general", "site_name", "").strip() or "LinPrint")
                         + " – " + html.escape(t("Statusseite"))))
        return self.send_body(200, page.encode("utf-8"), "text/html; charset=utf-8", {**sec, "X-Frame-Options": "DENY"})

    def status_data(self, lang):
        """Statusseite: nur Name, Art und Zustand – keine IPs, Inhalte oder Einstellungen."""
        def t(x):
            return ", ".join(tr(self.cfg, lang, part) for part in str(x).split(", ")) if x else x
        printers = [{"name": p["name"], "kind": {"usb": "USB", "network": "Netzwerk"}.get(p["type"], "Büro (CUPS)"),
                     "raw": p["type"] in ("usb", "network"), "light": p["light"], "illu": p["illu"],
                     "hint": t(p["hint"]), "status_text": t(p.get("status_text", "")), "paused": "Pausiert" in p.get("status_text", ""),
                     "today": p["today"], "waiting": p["waiting"], "last_print": p["last_print"]}
                    for p in printers_overview(self.cfg)]
        return {"name": self.cfg.get("general", "site_name", ""), "version": VERSION,
                "time": datetime.datetime.now().isoformat(timespec="seconds"),
                "actions": self.cfg.getbool("general", "status_actions"), "printers": printers,
                "queue": len(QUEUE.snapshot()), "today": STATS.today_total(),
                "t": {k: tr(self.cfg, lang, k) for k in STATUS_STRINGS}}

    def status_action(self):
        if not (self.cfg.getbool("general", "status_page") and self.cfg.getbool("general", "status_actions")):
            return self.send_json({"ok": False, "error": "nicht erlaubt"}, 403)
        if "application/json" not in self.headers.get("Content-Type", ""):
            return self.send_json({"ok": False, "error": "forbidden"}, 403)
        if not STATUS_GUARD.allow(self.client_ip):
            return self.send_json({"ok": False, "error": tr(self.cfg, self.ui_lang(), "Bitte kurz warten und erneut versuchen.")}, 429)
        try:
            data = json.loads(self.read_body().decode("utf-8") or "{}")
            name, action, who = str(data.get("name", "")), data.get("action"), f"status:{self.client_ip}"
            p = get_raw(self.cfg, name)
            if action == "test":
                job = print_document(self.cfg, make_test_zpl(name), kind="zpl", printer=name, source="status", user=who)
                return self.send_json({"ok": True, "job": {"status": job["status"]}})
            if action == "resume":
                zebra_action(p, "resume")
                STATUS_CACHE["time"] = 0
                log_audit(self.cfg, who, "ADMIN", "PRINTER_UPDATED", {"printer": name, "action": "resume", "via": "status"})
                return self.send_json({"ok": True})
            return self.send_json({"ok": False, "error": "unbekannte Aktion"}, 400)
        except (ValueError, OSError, PrintError, json.JSONDecodeError) as e:
            return self.send_json({"ok": False, "error": str(e)}, 400)

    def state(self, user):
        printers = printers_overview(self.cfg)
        raw = [p for p in printers if p["type"] in ("network", "usb")]
        lang = self.ui_lang()
        i18n = load_i18n(self.cfg, lang)
        jobs = history_jobs(self.cfg, 30)
        en, ac = service_state()
        return {"version": VERSION, "author": AUTHOR, "hostname": socket.gethostname(), "rootdir": self.cfg.root,
                "user": user, "login": self.login_enabled(), "pi": is_raspberry_pi(),
                "cups": cups_available(), "lpadmin": bool(shutil.which("lpadmin")),
                "cups_enabled": self.cfg.getbool("cups", "enabled"), "cups_packages": CUPS_PACKAGES,
                "ticket_to": ticket_to(self.cfg), "smtp": bool(self.cfg.get("alerts", "smtp_host")),
                "netz": netz_state(self.cfg), "server_time": int(time.time() * 1000),
                "update_channel": update_channel(self.cfg),
                "svg": bool(shutil.which("rsvg-convert") or shutil.which("inkscape")),
                "zplconv": bool(shutil.which("pdftoppm")),
                "system": [p for p in printers if p["type"] == "system"],
                "overview": overview_cards(self.cfg, printers),
                "raw": [p for p in printers if p["type"] in ("network", "usb")],
                "defaults": {"document": self.cfg.get("printers", "document"), "label": self.cfg.get("printers", "label")},
                "net": {k: self.cfg.get("network", k) for k in DEFAULTS["network"]},
                "subnets": [str(n[1]) for n in local_networks()],
                "service": {"enabled": en, "active": ac},
                "capture_until": float(self.cfg.get("logging", "capture_until", "0") or 0),
                "queue": QUEUE.snapshot(), "queue_on": self.cfg.getbool("queue", "enabled"),
                "queue_max": self.cfg.get("queue", "max_age_minutes"), "worker": QUEUE.active,
                "stations": load_stations(self.cfg), "clients": recent_clients(self.cfg), "my_ip": self.client_ip,
                "unknown_fallback": self.cfg.getbool("printers", "unknown_fallback"),
                "update": {"available": UPDATE.get("available"), "latest": UPDATE.get("latest"),
                           "repo": self.cfg.get("update", "repo")},
                "today": STATS.today_total(), "today_pages": STATS.today_total("pages"), "reprint": REPRINT.ids(),
                "reprint_minutes": REPRINT.minutes(self.cfg),
                "api_allow": self.cfg.get("security", "api_allow"), "api_key": bool(self.cfg.get("security", "api_key")),
                "alerts": {**{k: self.cfg.get("alerts", k) for k in DEFAULTS["alerts"] if k != "smtp_password"},
                           "smtp_password_set": bool(self.cfg.get("alerts", "smtp_password")), "last": ALERTS.last[:5]},
                "status_check": self.cfg.getbool("printers", "status_check"),
                "storage": storage_text(self.cfg)[0],
                "hold_on_problem": self.cfg.getbool("queue", "hold_on_problem"),
                "default_view": self.cfg.get("general", "default_view", "auto"),
                "praxis": load_praxis(self.cfg), "web_mode": web_mode(self.cfg), "packaged": is_packaged(),
                "branding": {"site_name": self.cfg.get("general", "site_name", ""), "logo": bool(logo_info(self.cfg)),
                             "status_page": self.cfg.getbool("general", "status_page"),
                             "status_actions": self.cfg.getbool("general", "status_actions")},
                "lang": lang, "langs": UI_LANGS, "i18n": i18n, "jobs": jobs,
                "idle_left": session_idle_left(self.cfg, self.session_token()) if self.login_enabled() else None,
                "idle_minutes": idle_limit(self.cfg) // 60,
                "single": single_printer_info(self.cfg, raw[0]) if len(raw) == 1 else None,
                "features": features_state(self.cfg), "notices": NOTICES.current(self.cfg, printers),
                "whats_new": WHATS_NEW.get(VERSION, []), "sizes": update_sizes(),
                "web_console": web_console_on(self.cfg), "theme_default": ui_theme(self.cfg),
                "console_mode": self.cfg.get("general", "console_mode", "floating"),
                "status_cfg": {k: self.cfg.get("status", k) for k in DEFAULTS["status"]},
                "notice_templates": NOTICE_TEMPLATES}

    def _set_default(self, name, which):
        if which in ("document", "label"):
            self.cfg.set("printers", which, name)
            self.cfg.save()

    def handle_api(self, path, data, user):
        result = {}
        if path == "/ui/api/capture":
            minutes = max(0, min(int(data.get("minutes") or 0), 24 * 60))
            set_capture(self.cfg, minutes)
            return self.send_json({"ok": True})
        if path == "/ui/api/account":
            if not check_password(str(data.get("current", "")), self.cfg.get("security", "web_password_hash", "")):
                raise ValueError("Aktuelles Passwort ist falsch")
            new_user = str(data.get("user") or self.cfg.get("security", "web_user"))
            new_pw = str(data.get("password", ""))
            if new_pw != str(data.get("password2", "")):
                raise ValueError("Die neuen Passwörter stimmen nicht überein")
            set_account(self.cfg, new_user, new_pw)
            log.info("Admin-Konto geändert (%s) über die Weboberfläche", new_user)
            hours = int(self.cfg.get("security", "session_hours", "12"))
            return self.send_json({"ok": True}, extra={"Set-Cookie": self.cookie(make_session(self.cfg, new_user), hours * 3600)})
        if path == "/ui/api/printers/add":
            entry = add_raw_printer(self.cfg, str(data.get("name", "")), data.get("conn", "network"),
                                    str(data.get("ip", "")).strip(), str(data.get("port") or "9100").strip(),
                                    str(data.get("device", "")), data.get("language", "zpl"), data.get("dpi", "auto"),
                                    data.get("usb_id", ""), data.get("model", ""))
            self._set_default(entry["name"], data.get("set_default"))
            result["printer"] = entry
        elif path == "/ui/api/printers/delete":
            name = data.get("name")
            self.cfg.save_manual_printers([p for p in self.cfg.manual_printers() if p["name"] != name])
            for k in ("document", "label"):
                if self.cfg.get("printers", k) == name:
                    self._set_default("", k)
            log.info("Drucker entfernt: %s", name)
        elif path == "/ui/api/cups/add":
            name = cups_add(str(data.get("name", "")), str(data.get("uri", "")).strip(),
                            data.get("model") or "everywhere", data.get("description", ""), data.get("location", ""))
            self._set_default(name, data.get("set_default"))
            result["name"] = name
        elif path == "/ui/api/cups/install":
            result.update(cups_install_start(self.cfg))
        elif path == "/ui/api/pcs":
            a = str(data.get("action", ""))
            p = pc_action(self.cfg, a, str(data.get("id", "")), str(data.get("value", "") or ""))
            log_audit(self.cfg, user, "ADMIN", "PC_" + a.upper(), {"pc": p["id"], "value": data.get("value", "")})
        elif path == "/ui/api/netz":
            result["request"] = netz_request(self.cfg, data, user)
        elif path == "/ui/api/clock":   # Browser meldet Abweichung zur eigenen Uhr
            d = float(data.get("drift", 0))
            if abs(d) > 300:
                note_clock(d, "Browser")
        elif path == "/ui/api/update/channel":
            ch = "test" if data.get("channel") == "test" else "stable"
            self.cfg.set("update", "channel", ch)
            self.cfg.save()
            RELEASES_CACHE["t"] = 0
            check_update(self.cfg)
            result["channel"] = ch
        elif path == "/ui/api/netz/confirm":
            netz_confirm(self.cfg, user)
        elif path == "/ui/api/security/harden":
            result["changes"] = set_hardened(self.cfg, bool(data.get("on")))
            result["restart"] = restart_self_later(2.5)
        elif path == "/ui/api/security/dhcp_ack":
            self.cfg.set("security", "dhcp_ack", "true")
            self.cfg.save()
        elif path == "/ui/api/cert/ca":
            if data.get("on"):
                result["san"] = ca_enable(self.cfg, user)
            else:
                ca_disable(self.cfg, user)
            result["restart"] = restart_self_later(2.5)
        elif path == "/ui/api/rmm":
            url = str(data.get("kuma_push_url", self.cfg.get("rmm", "kuma_push_url")) or "").strip()
            if url and not url.startswith("https://"):
                raise ValueError("Die Push-URL muss mit https:// beginnen")
            self.cfg.set("rmm", "kuma_push_url", url[:300])
            fld = re.sub(r"[^A-Za-z0-9_]", "", str(data.get("ninja_field", self.cfg.get("rmm", "ninja_field")) or ""))[:60]
            self.cfg.set("rmm", "ninja_field", fld or "linprintStatus")
            self.cfg.save()
        elif path == "/ui/api/ticket":
            if data.get("preview"):
                result.update(build_ticket(self.cfg, data))
            else:
                result.update(send_ticket(self.cfg, data, user))
        elif path == "/ui/api/restart":
            tgt = "device" if data.get("target") == "device" else "service"
            if not do_restart(self.cfg, tgt, user, "Weboberfläche"):
                raise PrintError("LinPrint läuft nicht als Dienst – Neustart nur auf dem Gerät möglich")
            result["target"] = tgt
        elif path == "/ui/api/cups/delete":
            cups_remove(str(data.get("name", "")))
        elif path == "/ui/api/defaults":
            for k in ("document", "label"):
                if k in data:
                    self.cfg.set("printers", k, data[k] or "")
            self.cfg.save()
        elif path == "/ui/api/discover":
            subnets = str(data.get("subnets", "")).strip() or None
            if subnets:
                parse_subnets(subnets)
            if not DISCOVERY.start(self.cfg, subnets, scan=data.get("scan", True)):
                raise ValueError("Es läuft bereits eine Suche")
        elif path == "/ui/api/probe":
            result["device"] = probe_host(self.cfg, str(data.get("ip", "")))
        elif path == "/ui/api/queue":
            result["message"] = queue_action(self.cfg, data)
        elif path == "/ui/api/reprint":
            self.note_web_pc()
            result["job"] = reprint_job(self.cfg, str(data.get("id", "")), data.get("printer") or None, source="webui",
                                        client_ip=self.client_ip, user=user)
        elif path == "/ui/api/preview":
            if data.get("job"):
                it = REPRINT.get(str(data["job"]))
                if not it:
                    raise PrintError("Auftrag nicht mehr im Speicher")
                blob, kind, printer = it["data"], it["kind"], it["printer"]
            else:
                blob = base64.b64decode(str(data.get("data", "")), validate=True)
                kind, printer = data.get("kind") or None, data.get("printer") or ""
            p = next((x for x in self.cfg.manual_printers() if x["name"] == printer), None)
            dpi = int((p or {}).get("dpi") or data.get("dpi") or 203)
            pages = preview_pages(blob, kind, dpi)
            result.update(dpi=dpi, printer=printer, pages=[{"w": w, "h": h, "mm": [round(w / dpi * 25.4, 1), round(h / dpi * 25.4, 1)],
                                                             "png": base64.b64encode(png).decode()} for w, h, png in pages])
        elif path == "/ui/api/print_file":
            blob = base64.b64decode(str(data.get("data", "")), validate=True)
            result["job"] = print_document(self.cfg, blob, kind=data.get("kind") or None, printer=data.get("printer") or None,
                                           copies=data.get("copies", 1), title=str(data.get("title") or "")[:80], source="webui",
                                           client_ip=self.client_ip, user=user)
        elif path == "/ui/api/security":
            if "api_allow" in data:
                self.cfg.set("security", "api_allow", validate_allowlist(str(data.get("api_allow", ""))))
            restart = False
            if "https_only" in data:
                on = bool(data.get("https_only"))
                if on and not self.cfg.getbool("network", "https_enabled"):
                    raise ValueError("HTTPS ist ausgeschaltet – zuerst HTTPS aktivieren")
                if self.cfg.getbool("network", "http_enabled") == on:
                    self.cfg.set("network", "http_enabled", "false" if on else "true")
                    restart = True
            for k in ("status_check",):
                if k in data:
                    self.cfg.set("printers", k, "true" if data[k] else "false")
            if "hold_on_problem" in data:
                self.cfg.set("queue", "hold_on_problem", "true" if data["hold_on_problem"] else "false")
            if "reprint_minutes" in data:
                self.cfg.set("jobs", "reprint_minutes", str(max(0, min(int(data["reprint_minutes"] or 0), 120))))
                if not REPRINT.minutes(self.cfg):
                    REPRINT.clear()
            self.cfg.save()
            log.info("Sicherheits-/Druckeinstellungen geändert (%s)", user)
            if restart:
                log.warning("HTTP %s – Dienst startet neu (%s)", "ausgeschaltet" if data.get("https_only") else "eingeschaltet", user)
                result["restart"] = restart_self_later()
        elif path == "/ui/api/alerts":
            for k in DEFAULTS["alerts"]:
                if k not in data:
                    continue
                v = str(data[k]).strip()
                if k == "smtp_password" and not v:
                    continue  # leer = unverändert
                key = f"alerts.{k}"
                self.cfg.set("alerts", k, validate_config_value(key, v) if (v or CONFIG_DOCS[key][1] == "str") else DEFAULTS["alerts"][k])
            self.cfg.save()
        elif path == "/ui/api/alerts/test":
            ALERTS.send(self.cfg, "Testmeldung", f"Testmeldung aus der Weboberfläche ({user}). Benachrichtigungen funktionieren.")
        elif path == "/ui/api/stations/save":
            save_station(self.cfg, str(data.get("name", "")), str(data.get("match", "")), data.get("label") or "",
                         data.get("document") or "", bool(data.get("override")), data.get("old_name") or None)
        elif path == "/ui/api/stations/delete":
            remove_station(self.cfg, str(data.get("name", "")))
        elif path == "/ui/api/stations/fallback":
            self.cfg.set("printers", "unknown_fallback", "true" if data.get("on") else "false")
            self.cfg.save()
        elif path == "/ui/api/odometer":
            p = get_raw(self.cfg, data.get("name", ""))
            which = {"clean": "odometer.headclean", "head": "odometer.headnew"}.get(data.get("reset"))
            if which:
                zebra_send(p, f'! U1 setvar "{which}" "0"\r\n')
                log.info("Zähler %s von %s zurückgesetzt (%s)", which, p["name"], user)
            o = read_odometer(p)
            if o:
                ODOMETER[p["name"]] = o
            result["odometer"] = o
        elif path == "/ui/api/backup":
            blob, name = make_backup(self.cfg, str(data.get("password") or ""))
            log.info("Sicherung über die Weboberfläche heruntergeladen (%s)", user)
            result.update(name=name, data=base64.b64encode(blob).decode("ascii"))
        elif path == "/ui/api/restore":
            blob = base64.b64decode(str(data.get("data", "")), validate=True)
            manifest, restored = restore_backup(self.cfg, blob, str(data.get("password") or ""))
            result.update(manifest=manifest, restored=restored, restart=restart_self_later())
        elif path == "/ui/api/update":
            want = str(data.get("version") or "").strip().lstrip("vV")
            if want:
                rel = next((r for r in releases_cached(self.cfg) if r["tag"] == want), None)
                if not rel:
                    raise PrintError(f"Version {want} ist auf GitHub nicht verfügbar")
                if want == VERSION:
                    raise PrintError(f"Version {want} ist bereits installiert")
                result["started"] = start_update_job(self.cfg, user, rel)
                result["target"] = want
                result["downgrade"] = _vtuple(want) < _vtuple(VERSION)
            else:
                if not UPDATE.get("available"):
                    check_update(self.cfg)
                if not UPDATE.get("available"):
                    raise PrintError(UPDATE.get("error") or f"LinPrint {VERSION} ist aktuell")
                result["started"] = start_update_job(self.cfg, user)
                result["target"] = UPDATE.get("latest", "")
            if not result["started"]:
                raise PrintError("Es läuft bereits ein Update")
        elif path == "/ui/api/zebra/action":
            zebra_action(get_raw(self.cfg, data.get("name", "")), data.get("action", ""))
        elif path == "/ui/api/zebra/settings":
            zebra_settings(get_raw(self.cfg, data.get("name", "")), data.get("darkness"), data.get("speed"),
                           data.get("method") or None, data.get("media") or None, data.get("width"), data.get("length"))
        elif path == "/ui/api/zebra/send":
            result["reply"] = zebra_send(get_raw(self.cfg, data.get("name", "")), str(data.get("zpl", "")))
            log.info("ZPL-Konsole: %d Zeichen an %s (%s)", len(str(data.get("zpl", ""))), data.get("name"), user)
        elif path == "/ui/api/branding":
            if "site_name" in data:
                name = re.sub(r"[\x00-\x1f\x7f]", "", str(data.get("site_name") or "")).strip()[:60]
                self.cfg.set("general", "site_name", name)
            if data.get("remove_logo"):
                remove_logo(self.cfg)
            if data.get("logo_data"):
                save_logo(self.cfg, base64.b64decode(str(data["logo_data"]), validate=True))
            for k in ("status_page", "status_actions"):
                if k in data:
                    self.cfg.set("general", k, "true" if data[k] else "false")
            self.cfg.save()
        elif path == "/ui/api/praxis":
            return self.send_json({"ok": True, "praxis": save_praxis(self.cfg, data)})
        elif path == "/ui/api/features":
            result["applied"] = apply_features(self.cfg, data.get("changes") or {}, user)
            result["features"] = features_state(self.cfg)
        elif path == "/ui/api/statuspage":
            save_status_cfg(self.cfg, data)
        elif path == "/ui/api/notices/dismiss":
            NOTICES.dismiss(str(data.get("id") or ""), bool(data.get("all")), [n["id"] for n in NOTICES.current(self.cfg)])
        elif path == "/ui/api/console/open":
            if not web_console_on(self.cfg):
                return self.send_json({"ok": False, "error": "Web-Konsole ist ausgeschaltet"}, 403)
            if self.login_enabled() and not check_password(str(data.get("password") or ""),
                                                           self.cfg.get("security", "web_password_hash")):
                log_audit(self.cfg, user, "ADMIN", "CONSOLE_OPEN", {"ip": self.client_ip}, "ERROR")
                return self.send_json({"ok": False, "error": "Passwort falsch"}, 403)
            CONSOLE.open(self.session_token(), user, self.client_ip)
            log_audit(self.cfg, user, "ADMIN", "CONSOLE_OPEN", {"ip": self.client_ip})
        elif path == "/ui/api/console/run":
            if not web_console_on(self.cfg):
                return self.send_json({"ok": False, "error": "Web-Konsole ist ausgeschaltet"}, 403)
            result.update(CONSOLE.run(self.cfg, self.session_token(), user, self.client_ip, str(data.get("cmd") or "")))
        elif path == "/ui/api/console/input":
            CONSOLE.send_input(self.session_token(), str(data.get("job") or ""), str(data.get("text") or ""))
        elif path == "/ui/api/console/cancel":
            CONSOLE.cancel(self.session_token(), str(data.get("job") or ""))
        elif path == "/ui/api/console/exit":
            CONSOLE.close(self.session_token())
            log_audit(self.cfg, user, "ADMIN", "CONSOLE_EXIT", {"ip": self.client_ip})
        elif path == "/ui/api/test":
            printer, kind = data.get("printer"), data.get("type", "pdf")
            if kind == "zpl":
                doc = make_test_zpl(printer)
            else:
                doc = make_test_pdf(["LinPrint Testdruck", f"Drucker: {printer}", f"Host: {socket.gethostname()}",
                                     f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}"],
                                    size=(158, 90) if data.get("label") else (595, 842))
            self.note_web_pc()
            result["job"] = print_document(self.cfg, doc, kind=kind, printer=printer, source="webui",
                                           client_ip=self.client_ip, user=user)
        else:
            return self.send_json({"ok": False, "error": "not found"}, 404)
        self.send_json({"ok": True, **result})


CSS = r"""
:root{--bg:#e8ecf0;--card:#fff;--ink:#141a24;--mute:#4f5868;--line:#b8c1cc;--field:#7d8796;--acc:#0f766e;--onacc:#fff;--acc2:#1d2430;--ok:#16702f;--bad:#c01f2a;--warn:#7d5400;
 --soft:#e4e9ef;--okbg:#d3f5dc;--badbg:#ffe3e0;--warnbg:#fff0c7;--warnink:#5c4000;--accbg:#d7f3ef;--head:#1d2430;--shadow:rgba(0,0,0,.25);color-scheme:light}
:root[data-theme=dark]{--bg:#0f1318;--card:#171c23;--ink:#e3e8ef;--mute:#8d97a8;--line:#2a313c;--acc:#2dd4bf;--onacc:#062a26;--ok:#3fb950;--bad:#f85149;--warn:#d29922;
 --soft:#222934;--okbg:#12301c;--badbg:#3a1618;--warnbg:#33290f;--warnink:#e3b341;--accbg:#0f302c;--head:#0a0d11;--shadow:rgba(0,0,0,.6);color-scheme:dark}
:root[data-theme=gray]{--bg:#2b3036;--card:#353b43;--ink:#e8ebf0;--mute:#a7b0bc;--line:#4a525d;--field:#5c6571;--acc:#4fd1bf;--onacc:#0b2a26;--ok:#56c271;--bad:#ff7b72;--warn:#e3b341;
 --soft:#3e454e;--okbg:#2e4a38;--badbg:#553336;--warnbg:#4d4329;--warnink:#f0c869;--accbg:#2f5450;--head:#23272d;--shadow:rgba(0,0,0,.45);color-scheme:dark}
@media(prefers-color-scheme:dark){:root[data-theme=auto]{--bg:#0f1318;--card:#171c23;--ink:#e3e8ef;--mute:#8d97a8;--line:#2a313c;--acc:#2dd4bf;--onacc:#062a26;--ok:#3fb950;--bad:#f85149;--warn:#d29922;
 --soft:#222934;--okbg:#12301c;--badbg:#3a1618;--warnbg:#33290f;--warnink:#e3b341;--accbg:#0f302c;--head:#0a0d11;--shadow:rgba(0,0,0,.6);color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink)}
button{font:inherit;border:1px solid var(--field,var(--line));background:var(--card);border-radius:7px;padding:7px 14px;min-height:34px;cursor:pointer;color:var(--ink);line-height:1.2}
/* vereinfachte Ansicht – die letzten 10 Drucke sichtbar, weitere mit Scrollbalken */
.rscroll{max-height:560px;overflow:auto}.rscroll th{position:sticky;top:0;background:var(--card);z-index:1}
@media(max-width:700px){.rscroll{max-height:none}.rscroll tr:nth-child(n+12){display:none}}
/* Speichern einheitlich unten links in der Karte (Punkt 31) */
.savebar{display:flex;gap:8px;margin-top:16px;padding-top:14px;border-top:1px solid var(--line)}@media(max-width:700px){.savebar button{flex:1}}
.rs-btns{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.rs-btns .small{flex-basis:100%;color:var(--mute)}.rs-btns button{display:inline-flex;align-items:center;gap:6px}
td.act details.menu>summary,.acts details.menu>summary{min-height:34px;min-width:34px;justify-content:center;padding:0 8px;border-radius:7px;border-color:var(--field,var(--line))}
button:hover{border-color:var(--acc);color:var(--acc)}button.pri{background:var(--acc);color:var(--onacc);border-color:var(--acc)}
.idle-warn{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:60;background:var(--card);color:var(--ink);border:2px solid var(--acc);
 border-radius:12px;box-shadow:0 8px 30px var(--shadow);padding:16px 22px;display:flex;flex-direction:column;gap:10px;align-items:center;text-align:center;max-width:92vw}
.idle-warn[hidden]{display:none}#idle-sec{color:var(--acc);font-size:1.15em}
button.pri:hover{filter:brightness(1.08);color:#fff}button.del:hover{border-color:var(--bad);color:var(--bad)}button:disabled{opacity:.5;cursor:default}
input,select,textarea{font:inherit;padding:7px 9px;border:1px solid var(--field,var(--line));border-radius:6px;background:var(--card);color:var(--ink)}
code{background:var(--soft);padding:1px 5px;border-radius:4px}
.brand{display:inline-flex;align-items:center;gap:10px;vertical-align:middle}.brand svg{width:30px;height:30px;flex:none}
.brand b{font-weight:700}.brand b span{color:#2dd4bf}
.brand img{max-height:38px;max-width:200px;object-fit:contain;background:#fff;border-radius:6px;padding:3px 6px}
.brand small{font-size:.68em;font-weight:500;opacity:.8;padding-left:10px;border-left:1px solid currentColor}
"""
THEME_JS = r"""<script>(function(){var t="{{theme}}";try{t=localStorage.getItem("lp-theme")||t}catch(e){}document.documentElement.dataset.theme=t})()</script>"""

AMPEL_CSS = r"""
.sum{display:flex;align-items:center;gap:18px;padding:14px 18px;border-radius:12px;background:var(--card);border:1px solid var(--line);border-left:8px solid var(--ok)}
.sum.warn{border-left-color:var(--warn)}.sum.bad{border-left-color:var(--bad)}.sum-b{min-width:0}
.lamp3{display:flex;flex-direction:column;gap:5px;background:#1d2430;padding:7px;border-radius:14px;flex:none}
.lamp3 i{width:20px;height:20px;border-radius:50%;background:#3a4456;display:block}
.lamp3.bad i.r{background:#ff4b4b;box-shadow:0 0 12px #ff4b4b}.lamp3.warn i.y{background:#ffc531;box-shadow:0 0 12px #ffc531}
.lamp3.ok i.g{background:#2fd158;box-shadow:0 0 12px #2fd158}
.sum-t{font-size:clamp(18px,2.4vw,26px);font-weight:800;line-height:1.2}
.tiles{display:flex;flex-direction:column;gap:12px}
.band{border-radius:12px;padding:14px 22px;display:flex;align-items:center;gap:14px;flex-wrap:wrap;color:#fff;background:#16702f}
.band.bad{background:#c01f2a}.band.warn{background:#8a5a00}.band-t{font-size:20px;font-weight:700}
.band-f{margin-left:auto;display:flex;gap:18px;font-size:15px;opacity:.95;flex-wrap:wrap}.band-f b{font-weight:700}
.prow{background:var(--card);border:1px solid var(--line);border-left:10px solid var(--ok);border-radius:12px;display:grid;
 grid-template-columns:48px minmax(180px,1.1fr) minmax(200px,1.6fr) auto auto;align-items:center;gap:22px;padding:16px 22px}
.prow.bad{border-left-color:var(--bad);background:color-mix(in srgb,var(--badbg) 45%,var(--card))}.prow.warn{border-left-color:var(--warn)}
.pdot{width:36px;height:36px;border-radius:50%;background:var(--ok);box-shadow:0 0 0 7px var(--okbg)}
.pdot.bad{background:var(--bad);box-shadow:0 0 0 7px var(--badbg)}.pdot.warn{background:var(--warn);box-shadow:0 0 0 7px var(--warnbg)}
.pn{font-size:13px;color:var(--mute);text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.ps{font-size:28px;font-weight:800;line-height:1.1;color:var(--ok)}.bad .ps{color:var(--bad)}.warn .ps{color:var(--warn)}.psub{font-size:14px;color:var(--mute)}
.phint{display:flex;gap:14px;align-items:center;font-size:15px}.phint svg{width:72px;height:auto;flex:none;color:var(--bad)}.warn .phint svg{color:var(--warn)}.ok .phint{color:var(--mute)}
.pkpi{display:flex;gap:22px}.pkpi div{text-align:center;min-width:52px}.pkpi b{display:block;font-size:22px;font-variant-numeric:tabular-nums}
.pkpi span{font-size:11px;color:var(--mute);text-transform:uppercase;letter-spacing:.05em}.pacts{display:flex;gap:8px;flex-wrap:wrap}
@media(max-width:900px){.prow{grid-template-columns:40px 1fr;gap:12px 16px}.phint,.pkpi,.pacts{grid-column:1/-1}.pdot{width:28px;height:28px}.ps{font-size:24px}}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;display:flex;flex-direction:column;gap:8px;border-top:6px solid var(--ok)}
.tile.warn{border-top-color:var(--warn)}.tile.bad{border-top-color:var(--bad)}
.tile .th{display:flex;align-items:center;gap:8px}.tile .nm{font-size:16px;font-weight:700;flex:1;min-width:0;overflow-wrap:anywhere}
.dot{width:14px;height:14px;border-radius:50%;background:var(--ok);flex:none;box-shadow:0 0 0 4px var(--okbg)}
.dot.warn{background:var(--warn);box-shadow:0 0 0 4px var(--warnbg)}.dot.bad{background:var(--bad);box-shadow:0 0 0 4px var(--badbg)}

.big{font-size:clamp(20px,2.2vw,26px);font-weight:800;color:var(--ok);line-height:1.15}.big.warn{color:var(--warn)}.big.bad{color:var(--bad)}
.stt{font-size:13px;color:var(--mute)}
.help{display:flex;gap:12px;align-items:center;background:var(--soft);border-radius:8px;padding:8px 10px}
.help svg{width:84px;height:63px;flex:none;color:var(--ink)}.tile .hint{font-size:13.5px;color:var(--ink);margin:0}
.facts{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;color:var(--mute)}.facts b{color:var(--ink);font-weight:700}
.tile .acts{margin-top:auto;display:flex;flex-wrap:wrap;gap:6px}.tile .acts button{padding:9px 14px;font-size:14px}
.tile .badge{margin-left:0;display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:var(--soft);color:var(--mute)}
"""

AMPEL_JS = r"""
const LT={ok:"Bereit",warn:"Achtung",bad:"Druckt nicht"};
const hhmm=s=>s?String(s).slice(11,16):"–";
const LORD={bad:0,warn:1,ok:2};
function sortPs(ps){return ps.slice().sort((a,b)=>(LORD[a.light||"warn"]-LORD[b.light||"warn"])||String(a.name).localeCompare(String(b.name)))}
function sumHTML(ps,queue,today,tx,extra){const bad=ps.filter(p=>p.light==="bad").length,warn=ps.filter(p=>p.light==="warn").length;
 const lvl=!ps.length?"warn":bad?"bad":(warn||queue)?"warn":"ok",n=ps.length;
 const title=!n?tx("Kein Drucker eingerichtet"):bad?(n===1?tx("Drucker druckt nicht"):tx(bad===1?"{0} von {1} Druckern druckt nicht":"{0} von {1} Druckern drucken nicht").replace("{0}",bad).replace("{1}",n))
  :warn?tx("Drucker brauchen Aufmerksamkeit"):queue?tx("Aufträge warten"):n===1?tx("Drucker ist bereit"):tx("Alle Drucker bereit");
 const ic=lvl==="ok"?"✓":"⚠";
 return `<div class="band ${lvl}" role="status"><span class="band-t">${ic} ${esc(title)}</span><span class="band-f"><span>${esc(tx("Heute gedruckt"))} <b>${today}</b></span><span>${esc(tx("Wartend"))} <b>${queue}</b></span>${extra||""}</span></div>`}
function tileHTML(p,tx,acts){const l=p.light||"warn",sub=p.status_text&&p.status_text!==tx(LT[l])?p.status_text:tx(p.kind||"");
 return `<div class="prow ${l}"><span class="pdot ${l}"></span><div class="pname"><div class="pn">${esc(p.name)}</div><div class="ps">${esc(tx(LT[l]))}</div><div class="psub">${esc(sub)}</div></div>
 <div class="phint">${l==="ok"?"":(ILLU[p.illu]||"")}<span>${esc(p.hint||"")}</span></div>
 <div class="pkpi"><div><b>${p.today||0}</b><span>${esc(tx("Heute"))}</span></div><div><b>${p.waiting||0}</b><span>${esc(tx("Wartend"))}</span></div><div><b>${hhmm(p.last_print)}</b><span>${esc(tx("Zuletzt"))}</span></div></div>
 ${acts?`<div class="pacts">${acts}</div>`:""}</div>`}
"""

STATUS_HTML = r"""<!DOCTYPE html><html lang="{{lang}}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="/favicon.svg"><title>{{title}}</title>""" + THEME_JS + r"""<style>""" + CSS + AMPEL_CSS + r"""
header{background:var(--head);color:#fff;padding:12px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header h1{margin:0;font-size:20px}
header .right{margin-left:auto;display:flex;gap:12px;align-items:center;color:#aab3c2;font-size:13px}
header button{background:transparent;color:#fff;border-color:#3a4456}header button:hover{color:#2dd4bf;border-color:#2dd4bf}
.clock{font-size:24px;font-weight:700;color:#fff;font-variant-numeric:tabular-nums}
main{max-width:1400px;margin:16px auto;padding:0 14px;display:grid;gap:14px}
.off{background:var(--badbg);color:var(--bad);border-radius:8px;padding:10px 14px;font-weight:600;display:none}
footer{text-align:center;color:var(--mute);font-size:12px;padding:6px 0 20px}
#toast{position:fixed;left:50%;transform:translateX(-50%);bottom:20px;padding:10px 16px;border-radius:8px;color:#fff;display:none;z-index:10;max-width:90vw}
@media(max-width:600px){header{padding:10px 12px}.clock{font-size:18px}#upd{display:none}main{padding:0 8px;margin:10px auto}}
.btn-login{background:var(--acc);color:var(--onacc);text-decoration:none;font-weight:600;border-radius:8px;padding:7px 14px;font-size:13px}
.notice{background:var(--accbg);border:1px solid var(--line);border-radius:10px;padding:10px 14px;font-size:14px}.notice b{color:var(--acc)}
.notice .nedit{float:right;color:var(--acc);font-size:13px;text-decoration:none;font-weight:600}.notice.empty{background:transparent;border-style:dashed;padding:8px 14px}
.sup{display:flex;gap:18px;align-items:center;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--acc);border-radius:12px;padding:14px 18px}
.sup-tx{flex:1;min-width:200px}.sup-tx b{font-size:15px}.sup-tx div{color:var(--mute);font-size:13px}.sup-tx a{color:var(--acc)}
.sup-tel{font-size:20px;font-weight:700;color:var(--acc);text-decoration:none}
.sup-btn{background:var(--acc);color:var(--onacc);text-decoration:none;font-weight:600;border-radius:8px;padding:9px 14px}
</style></head><body>
<header><h1>{{brand}}</h1><div class="right"><span id="upd"></span><button id="recheck" onclick="recheck()"></button><span class="clock" id="clock"></span>{{login}}</div></header>
<main>{{notice}}<div class="off" id="off"></div><div id="sum"></div><div id="tiles" class="tiles"></div>{{support}}</main>
<footer>{{footer}}</footer><div id="toast"></div>
<script>const ILLU=""" + json.dumps(ILLU) + r""";
const $=id=>document.getElementById(id);let D=null,LAST=0,V0="";
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const J=v=>esc(JSON.stringify(v));const T=k=>(D&&D.t&&D.t[k])||k;
const hm=(d,s)=>d.toLocaleTimeString(document.documentElement.lang||"de",s?{hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}:{hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
""" + AMPEL_JS + r"""
function toast(m,ok=true){const e=$("toast");e.textContent=m;e.style.background=ok?"#1a7f37":"#cf222e";e.style.display="block";clearTimeout(e._t);e._t=setTimeout(()=>e.style.display="none",4000)}
function tick(){$("clock").textContent=hm(new Date())}
let RC=0;function recheck(){if(Date.now()-RC<3000)return;RC=Date.now();$("recheck").disabled=true;refresh().finally(()=>setTimeout(()=>$("recheck").disabled=false,3000))}
function render(){const ps=sortPs(D.printers);$("sum").innerHTML=sumHTML(ps,D.queue,D.today,T);
 $("tiles").innerHTML=ps.map(p=>{let a="";if(D.actions&&p.raw){a=`<button class="pri" onclick='doAct(${J(p.name)},"test")'>${esc(T("Testetikett"))}</button>`;
  if(p.paused)a+=`<button onclick='doAct(${J(p.name)},"resume")'>${esc(T("Fortsetzen"))}</button>`}return tileHTML(p,T,a)}).join("");
 }
async function refresh(){try{const r=await fetch("/status/api",{cache:"no-store"});if(!r.ok)throw new Error(r.status);D=await r.json();LAST=Date.now();
  if(V0&&V0!==D.version)return location.reload();V0=D.version;$("off").style.display="none";render();
  $("upd").textContent=T("Aktualisiert {0}").replace("{0}",hm(new Date(),1));$("recheck").textContent=T("Erneut prüfen")}
 catch(e){if(D){$("off").textContent=T("LinPrint ist nicht erreichbar – Anzeige vom {0}").replace("{0}",hm(new Date(LAST)));$("off").style.display="block"}}}
async function doAct(name,action){try{const r=await fetch("/status/api/action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,action})});
 const j=await r.json().catch(()=>({}));if(!r.ok||j.ok===false)throw new Error(j.error||r.statusText);toast(T("Gesendet"));setTimeout(refresh,1500)}catch(e){toast(e.message,false)}}
tick();setInterval(tick,5000);refresh();setInterval(refresh,10000);
</script></body></html>"""

LOGIN_HTML = r"""<!DOCTYPE html><html lang="{{lang}}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="/favicon.svg"><title>{{t_title}}</title>""" + THEME_JS + r"""<style>""" + CSS + r"""
body{display:flex;flex-direction:column;min-height:100vh;align-items:center;justify-content:center;background:var(--head);margin:0;padding:20px 0}
.box{background:var(--card);border-radius:12px;padding:30px 32px;width:min(380px,92vw);box-shadow:0 20px 50px rgba(0,0,0,.35)}
h1{margin:0;font-size:22px}h1 .brand b span{color:var(--acc)}.sub{color:var(--mute);font-size:13px;margin:4px 0 22px}
label{display:block;font-size:12px;color:var(--mute);margin:0 0 4px}input{width:100%;margin-bottom:14px}
button{width:100%;padding:10px}.err{background:var(--badbg);color:var(--bad);padding:8px 10px;border-radius:6px;font-size:13px}
.note{background:var(--warnbg);color:var(--warnink);padding:8px 10px;border-radius:6px;font-size:13px}.note.warn{background:var(--soft);color:var(--mute)}
.foot{margin-top:18px;font-size:11px;color:var(--mute);text-align:center}
.langs{margin-top:10px;font-size:12px;text-align:center;color:var(--mute)}.langs a{color:var(--mute);text-decoration:none;padding:2px 4px}
.langs a.on{color:var(--acc);font-weight:700}
.sup{display:flex;gap:14px;align-items:center;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--acc);border-radius:12px;padding:12px 16px}
.sup-tx{flex:1}.sup-tx div{color:var(--mute);font-size:12px}.sup-tx a,.sup-tel{color:var(--acc)}.sup-tel{font-weight:700;text-decoration:none}
.sup-btn{background:var(--acc);color:var(--onacc);text-decoration:none;font-weight:600;border-radius:8px;padding:7px 12px}
</style></head><body><form class="box" method="post" action="/login">
<h1>{{brand}}</h1><div class="sub">{{t_sub}}</div>
{{error}}{{notice}}
<label for="u">{{t_user}}</label><input id="u" name="user" autocomplete="username" autofocus required {{disabled}}>
<label for="p">{{t_pw}}</label><input id="p" name="password" type="password" autocomplete="current-password" required {{disabled}}>
<button class="pri" {{disabled}}>{{t_login}}</button>
<div class="langs">{{langs}}</div>
<div class="foot">LinPrint v{{version}} · by Adrian Meier</div></form>
<div style="max-width:420px;margin:14px auto">{{support}}</div></body></html>"""

WEB_UI = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="/favicon.svg"><title>LinPrint – Druckerverwaltung</title>""" + THEME_JS + r"""
<style>""" + CSS + AMPEL_CSS + r"""
header{background:var(--head);color:#fff;padding:12px 24px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header h1{font-size:19px;margin:0;font-weight:700}
.chip{font-size:12px;padding:2px 9px;border-radius:10px;background:#2d3646;color:#cfd6e0}.chip.ok{background:#1a7f37;color:#fff}.chip.bad{background:#cf222e;color:#fff}
.chip.upd{background:#ff8c42;color:#1d2430;cursor:pointer;border:none}.chip.q{background:#9a6700;color:#fff}
header .right{margin-left:auto;display:flex;gap:10px;align-items:center;font-size:13px;color:#aab3c2}
header button,header select{background:transparent;color:#fff;border-color:#3a4456}header select{padding:4px 6px;border-radius:6px}header select option{color:#1d2430}header button:hover{color:#2dd4bf;border-color:#2dd4bf}
main{max-width:1150px;margin:20px auto;padding:0 16px;display:grid;gap:16px}main>*,.grid2>*{min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px 18px;box-shadow:0 1px 3px rgba(20,26,36,.08)}
.card h2{font-size:15px;margin:0 0 12px;display:flex;align-items:center;gap:10px}.sp{flex:1}
.tw{overflow-x:auto}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:middle}
th{font-size:12px;color:var(--mute);font-weight:600;text-transform:uppercase;letter-spacing:.03em}
td.act{text-align:right}td.act button{margin:2px 0}.small{font-size:12px;color:var(--mute)}
.st{font-weight:600}.st.Available,.st.ok{color:var(--ok)}.st.Unreachable,.st.Disabled,.st.error{color:var(--bad)}.st.Warning,.st.Printing,.st.warn{color:var(--warn)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:end}.row label,.form label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--mute)}
.badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:var(--soft);color:var(--mute);margin-left:6px}
.badge.on{background:var(--okbg);color:var(--ok)}.badge.lab{background:var(--accbg);color:var(--acc)}.badge.warn{background:var(--warnbg);color:var(--warnink)}.empty{color:var(--mute);font-style:italic}
#toast{position:fixed;right:20px;bottom:20px;padding:10px 14px;border-radius:6px;color:#fff;display:none;max-width:460px;z-index:10}
pre{background:#0f1419;color:#d6dde6;padding:12px;border-radius:6px;max-height:320px;overflow:auto;font-size:12px;margin:0;white-space:pre-wrap}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:850px){.grid2{grid-template-columns:1fr}}
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:13px}.kv>span:nth-child(odd){color:var(--mute)}
.bar{height:6px;background:var(--soft);border-radius:3px;overflow:hidden;margin:10px 0}.bar div{height:100%;background:var(--acc);width:0;transition:width .3s}
dialog{border:none;border-radius:10px;padding:0;width:min(600px,95vw);box-shadow:0 10px 40px var(--shadow);background:var(--card);color:var(--ink)}
dialog::backdrop{background:rgba(15,20,25,.5)}dialog h3{margin:0;padding:16px 20px;border-bottom:1px solid var(--line);font-size:16px}
.form{padding:16px 20px;display:grid;gap:12px;max-height:72vh;overflow:auto}.form .two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
svg.ic{width:1.05em;height:1.05em;vertical-align:-.17em;flex:none}
button:has(>svg.ic:only-child){padding-left:8px;padding-right:8px}
details.menu{position:relative;display:inline-block}
details.menu>summary{list-style:none;cursor:pointer;display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:6px;padding:5px 9px;user-select:none}
details.menu>summary::-webkit-details-marker{display:none}
details.menu[open]>summary{border-color:var(--acc,#0d9488)}
details.menu .pop{position:absolute;right:0;top:calc(100% + 6px);z-index:50;min-width:210px;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 28px rgba(0,0,0,.18);padding:6px;display:flex;flex-direction:column;gap:2px}
details.menu .pop button,details.menu .pop .mi{display:flex;align-items:center;gap:10px;width:100%;margin:0;text-align:left;border:0;background:transparent;color:var(--ink);padding:8px 10px;border-radius:6px;font-size:13px;cursor:pointer}
details.menu .pop button:hover,details.menu .pop .mi:hover{background:var(--hover,rgba(13,148,136,.10));color:var(--ink)}
details.menu .pop button.del{color:var(--bad)}
details.menu .pop .mi select{margin-left:auto;color:var(--ink);background:var(--card);border-color:var(--line)}
details.menu .pop hr{border:0;border-top:1px solid var(--line);margin:4px 2px;width:auto}
header details.menu>summary{color:#fff;border-color:#3a4456;font-size:13px}header details.menu>summary:hover{color:#2dd4bf;border-color:#2dd4bf}
header .mode{display:inline-flex;align-items:center;gap:6px}
td.act details.more>summary{padding:5px 8px}
.form .pair{display:flex;gap:8px}.form .pair input{flex:1 1 0;min-width:0}
.cat{margin:0 0 14px}.cat-bar{display:flex;justify-content:flex-end;gap:8px;margin:4px 0 10px}.cat-bar button{font-size:12px;padding:4px 10px}
.cat-h{display:flex;align-items:center;gap:10px;width:100%;text-align:left;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:13px 16px;font-size:15px;font-weight:700;cursor:pointer;box-shadow:var(--shadow,none)}
.cat-h:hover{border-color:var(--acc)}.cat-h .chev{transition:transform .15s;transform:rotate(90deg);color:var(--mute)}
.cat.closed .cat-h .chev{transform:none}.cat.closed .cat-b{display:none}
.cat-b{padding-top:12px;display:flex;flex-direction:column;gap:14px}.cat-b>*{margin-top:0!important;margin-bottom:0!important}
.cat-i{font-size:12px;font-weight:600;padding:2px 9px;border-radius:999px;background:var(--soft,rgba(0,0,0,.05));color:var(--mute)}.cat-i:empty{display:none}
.cat-i.bad{background:var(--badbg);color:var(--bad)}.cat-i.warn{background:var(--warnbg);color:var(--warnink,var(--warn))}
.cat-n{margin-left:auto;font-size:12px;font-weight:400;color:var(--mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.cat:not(.closed) .cat-n{visibility:hidden}
@media(max-width:700px){.cat-n{display:none}}
h3.sub{display:flex;align-items:center;gap:8px;font-size:14px;margin:18px 0 8px}h3.sub .sp{flex:1}
#px-docs td input{width:100%;min-width:90px}
.form input,.form select,.form textarea{width:100%}.foot{padding:12px 20px;border-top:1px solid var(--line);display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap}
.seg{display:flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}.seg label{flex:1;flex-direction:row!important;align-items:center;justify-content:center;gap:6px;padding:8px;cursor:pointer;color:var(--ink)!important;font-size:13px!important}
.seg input{width:auto}.btns{display:inline-flex;gap:8px;flex-wrap:wrap}.vpick{margin-top:16px;border-top:1px solid var(--line);padding-top:6px}.vpick select{max-width:420px}.updprog{margin-top:14px;border:1px solid var(--line);border-radius:10px;padding:14px 16px;background:var(--soft)}.updprog.ok{border-color:var(--ok)}.updprog.bad{border-color:var(--bad)}.up-h{display:flex;justify-content:space-between;gap:12px;margin-bottom:8px}.up-h span{font-variant-numeric:tabular-nums;font-weight:700;color:var(--acc)}.up-bar{height:14px;background:var(--card);border:1px solid var(--line);border-radius:7px;overflow:hidden}.up-bar div{height:100%;width:0;background:var(--acc);transition:width .35s}.updprog.ok .up-bar div{background:var(--ok)}.updprog.bad .up-bar div{background:var(--bad)}.up-s{margin-top:8px;color:var(--mute);line-height:1.6}.illu-s{flex:none;width:150px}.big.lt-ok{color:var(--ok)!important}.big.lt-warn{color:var(--warn)!important}.big.lt-bad{color:var(--bad)!important}.illu-s svg{width:150px;height:auto;display:block}.seg label+label{border-left:1px solid var(--line)}.hint{font-size:12px;color:var(--mute);margin:0}
.alert{background:var(--warnbg);color:var(--warnink);border-radius:6px;padding:8px 10px;font-size:13px}.alert.bad{background:var(--badbg);color:var(--bad)}.alert.ok{background:var(--okbg);color:var(--ok)}
.spark{display:flex;align-items:flex-end;gap:2px;height:30px;min-width:140px}.spark i{flex:1;background:var(--acc);opacity:.85;border-radius:2px 2px 0 0;min-height:1px}
.spark i.z{background:var(--line);opacity:1}.num{text-align:right;font-variant-numeric:tabular-nums}.meter{height:6px;background:var(--soft);border-radius:3px;overflow:hidden;margin-top:4px}
.prev{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start;margin-top:12px}.prev figure{margin:0;background:var(--soft);padding:10px;border-radius:8px}
.prev img{display:block;background:#fff;border:1px dashed var(--line);image-rendering:pixelated;max-width:100%}.prev figcaption{font-size:12px;color:var(--mute);margin-top:6px}
.pw{position:relative}.pw button{position:absolute;right:4px;bottom:4px;padding:3px 7px;font-size:12px}.str{height:4px;border-radius:2px;background:var(--soft);margin-top:4px;overflow:hidden}
.str div{height:100%;width:0;transition:width .2s}.inl{display:flex;gap:6px;align-items:end}.inl>label{flex:1}
.meter div{height:100%;background:var(--ok)}.meter div.w{background:var(--warn)}.meter div.b{background:var(--bad)}.notes{white-space:pre-wrap;font-size:12px;color:var(--mute);max-height:160px;overflow:auto;background:var(--soft);padding:8px;border-radius:6px}
.acts{display:flex;flex-wrap:wrap;gap:6px}h4{margin:6px 0 0;font-size:13px}
footer{text-align:center;color:var(--mute);font-size:12px;padding:10px 0 24px}
/* ---- Navigation links (nur erweiterte Ansicht, breite Bildschirme) ---- */
#side{display:none}
@media(min-width:1200px){
 body:not(.simple) #side{display:block;position:fixed;left:14px;top:76px;width:205px;max-height:calc(100vh - 96px);overflow:auto;background:var(--card);
  border:1px solid var(--line);border-radius:8px;padding:8px 6px;font-size:13px;z-index:5}
 body:not(.simple) main,body:not(.simple) footer{margin-left:max(240px,calc((100vw - 1150px) / 2));margin-right:auto}
}
#side details{margin:2px 0}#side summary{cursor:pointer;list-style:none;padding:6px 8px;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--mute);border-radius:6px;display:flex;align-items:center;gap:6px}
#side summary::-webkit-details-marker{display:none}#side summary::before{content:"";width:6px;height:6px;border:solid currentColor;border-width:0 1.6px 1.6px 0;transform:rotate(-45deg);transition:transform .15s;display:inline-block;margin:0 8px 2px 2px}#side details[open]>summary::before{transform:rotate(45deg)}
#side summary:hover{background:var(--soft)}#side a{display:block;padding:5px 8px 5px 22px;color:var(--ink);text-decoration:none;border-left:3px solid transparent;border-radius:0 6px 6px 0}
#side a:hover{background:var(--soft)}#side a.on{border-left-color:var(--acc);color:var(--acc);font-weight:600;background:var(--accbg)}#side a.off{display:none}
.chips{display:flex;flex-wrap:wrap;gap:4px}.chips .badge{margin:0}
.hours{display:flex;align-items:flex-end;gap:2px;height:46px;margin-top:6px}.hours i{flex:1;background:var(--acc);opacity:.85;border-radius:2px 2px 0 0;min-height:2px}.hours i.z{background:var(--line);opacity:1}
.hlab{display:flex;gap:2px;font-size:10px;color:var(--mute)}.hlab span{flex:1;text-align:center}
/* ---- Einfache Ansicht ---- */
body.simple .adv{display:none!important}body:not(.simple) .simple-only{display:none!important}
/* ---- Einzeldrucker (nur ein Etikettendrucker – die meisten Praxen) ---- */
.one{display:grid;gap:16px}.hero{display:flex;gap:22px;align-items:center;flex-wrap:wrap}
.lamp{width:76px;height:76px;border-radius:50%;flex:none;background:var(--ok);box-shadow:0 0 0 8px var(--okbg)}
.lamp.warn{background:#e8a317;box-shadow:0 0 0 8px var(--warnbg)}.lamp.bad{background:var(--bad);box-shadow:0 0 0 8px var(--badbg)}
.hero .tx{flex:1;min-width:220px}.hero .nm{font-size:14px;color:var(--mute);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.hero .big{font-size:30px;font-weight:800;line-height:1.15;margin:2px 0 6px}.hero .hint{font-size:15px;margin:0}
.bigbtns{display:flex;flex-wrap:wrap;gap:10px}.bigbtns button,.bigbtns a.btn{padding:14px 20px;font-size:15px;font-weight:600;border-radius:8px}
a.btn{display:inline-flex;align-items:center;border:1px solid var(--line);color:var(--ink);text-decoration:none;background:var(--card)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.kpi{border:1px solid var(--line);border-radius:10px;padding:12px 16px}.kpi .l{font-size:12px;color:var(--mute);text-transform:uppercase;letter-spacing:.03em}
.kpi .v{font-size:24px;font-weight:800;margin-top:2px}.kpi .s{font-size:13px;color:var(--mute)}
.who{display:grid;gap:6px}.who div{display:grid;grid-template-columns:minmax(120px,1fr) 2fr 50px;gap:10px;align-items:center;font-size:14px}
.who i{display:block;height:8px;border-radius:4px;background:var(--acc)}.who b{text-align:right}
.steps{margin:6px 0 0;padding-left:22px;font-size:15px}.steps li{margin:4px 0}
.meta{font-size:13px;color:var(--mute)}
.setup{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:12px}
.setup button{display:flex;align-items:flex-start;gap:14px;text-align:left;padding:16px;border-radius:12px;min-height:88px;height:100%;white-space:normal}
.setup button .ic{width:24px;height:24px;flex:none;color:var(--acc);margin-top:1px}.setup button .tx{display:flex;flex-direction:column;gap:3px}
.setup button b{font-size:14.5px}.setup button .tx span{font-size:12.5px;color:var(--mute);font-weight:400;line-height:1.35}
@media(max-width:900px){.setup{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:600px){.setup{grid-template-columns:1fr;gap:8px}.setup button{min-height:0;padding:11px 14px;align-items:center}.setup button .ic{width:20px;height:20px}
 .setup button .tx span{font-size:12px}}.meta a{color:var(--acc)}
.mine{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px}.big-btn{padding:11px 16px!important;font-size:15px}
.pers{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap}.pers>.form{flex:1;min-width:260px}
.logo-prev{width:170px;height:96px;border:1px dashed var(--line);border-radius:8px;display:flex;align-items:center;justify-content:center;background:#fff;padding:10px}
.logo-prev img,.logo-prev svg{max-width:100%;max-height:100%}label.chk{flex-direction:row!important;align-items:center;gap:8px;color:var(--ink)!important;font-size:13px!important}label.chk input{width:auto!important}
header .mode{font-weight:600}
/* ---- Tablet ---- */
@media(max-width:1000px){td.act button,td.act select{margin:2px 0}.card h2{flex-wrap:wrap}}
/* ---- Handy: Tabellen als Karten, alles untereinander ---- */
@media(max-width:700px){
 header{padding:10px 12px;gap:8px}header h1{font-size:17px}header .right{margin-left:0;width:100%;justify-content:flex-end;flex-wrap:wrap;gap:6px}
 header #meta{margin-right:auto}
 /* Handy: oben nur das Nötige – Praxisname, Dienst-Chip und Text der Ansicht weglassen (Probleme zeigt die Glocke) */
 header .brand small,header #svc-chip,#u-name{display:none}header .right{flex-wrap:nowrap;width:auto;margin-left:auto}
 header{flex-wrap:nowrap}#b-mode button{padding:6px 9px;font-size:12.5px}header .hb,#u-menu summary{height:38px;min-width:38px}
 main{margin:10px auto;padding:0 8px;gap:10px}.card{padding:12px}.card h2{font-size:14px;gap:6px}
 .tw{overflow:visible}table,tbody,tr,td{display:block;width:100%}tr:has(th){display:none}
 tr{border-bottom:1px solid var(--line);padding:8px 0;display:grid;grid-template-columns:1fr 1fr;gap:4px 12px}td{border:none;padding:0;min-width:0}
 td:first-child,td.act,td.small,td:has(.spark),td:has(button),td:has(.meter){grid-column:1/-1}td.num{text-align:left}td[style*="width:28px"]{display:none}
 td[data-label]:not(.act):not([data-label=""])::before{content:attr(data-label);display:block;font-size:10.5px;color:var(--mute);text-transform:uppercase;letter-spacing:.03em}
 td.act{text-align:left;padding-top:6px;display:flex;flex-wrap:wrap;gap:6px}td.act button,td.act select{margin:0;flex:1 1 auto}
 .row{gap:8px}.row>label{flex:1 1 100%}.row>label input,.row>label select{width:100%}.row>button{flex:1 1 auto}
 .inl{flex-direction:column;align-items:stretch}.form .two{grid-template-columns:1fr}
 .kv code{white-space:normal;word-break:break-all}
 dialog{width:100vw;max-width:100vw;max-height:100vh;border-radius:0}.form{max-height:calc(100vh - 120px)}
 .spark{min-width:0;width:100%}.prev img{width:100%;height:auto}
 #toast{left:10px;right:10px;bottom:10px;max-width:none}
 button,select,input{min-height:36px}
}
/* ---- 2.0.2 ---- */
header .hb{position:relative;display:inline-flex;align-items:center;justify-content:center;min-width:36px;height:32px;padding:0 9px}
header .hb .n{position:absolute;top:-6px;right:-7px;background:#f85149;color:#fff;font-size:10.5px;font-weight:700;border-radius:999px;padding:0 5px;line-height:16px;border:2px solid var(--head)}
header .hb .d{position:absolute;bottom:-3px;right:-3px;width:9px;height:9px;border-radius:50%;background:#58a6ff;border:2px solid var(--head)}
header .hb.on{border-color:#2dd4bf;color:#2dd4bf}
#b-con{font:700 13px ui-monospace,Menlo,Consolas,monospace}
body.simple #b-con{display:none!important}
.seg{display:inline-flex;align-items:center;gap:8px;font-size:13px;color:#aab3c2}
.seg .sw2{display:inline-flex;border:1px solid #3a4456;border-radius:8px;overflow:hidden}
.seg .sw2 button{border:0;border-radius:0;background:transparent;color:#cfd6e0;padding:5px 11px}
.seg .sw2 button.on{background:var(--acc);color:var(--onacc);font-weight:600;cursor:default}
.seg .sw2 button:not(.on):hover{background:rgba(255,255,255,.08);color:#fff}
/* Meldungen (Glocke) */
#nt{position:fixed;top:calc(var(--hh,57px) + 16px);right:16px;width:min(430px,94vw);max-height:calc(100vh - 88px);overflow:auto;background:var(--card);color:var(--ink);
 border:1px solid var(--line);border-radius:12px;box-shadow:0 12px 32px var(--shadow);z-index:40;display:none;flex-direction:column}
#nt.open{display:flex}
#nt .ph{display:flex;align-items:center;gap:10px;padding:12px 16px;border-bottom:1px solid var(--line);font-weight:700}
#nt .ph span{font-weight:500;font-size:12px;color:var(--mute)}#nt .ph button{margin-left:auto;border:0;background:none;color:var(--acc);font-weight:600;padding:0}
#nt .it{display:flex;gap:12px;padding:12px 16px;border-bottom:1px solid var(--soft);text-align:left;align-items:flex-start}
#nt .it .ic2{width:10px;height:10px;border-radius:50%;margin-top:5px;flex:none}
#nt .it.bad .ic2{background:var(--bad)}#nt .it.warn .ic2{background:#d29922}#nt .it.info .ic2{background:#58a6ff}
#nt .it .bd{flex:1;min-width:0}#nt .it b{display:block;font-size:13.5px}#nt .it .bd>span{display:block;font-size:12.5px;color:var(--mute)}
#nt .it .ac{margin-top:6px}#nt .it .ac a{color:var(--acc);font-weight:600;font-size:12.5px;cursor:pointer;text-decoration:none}
#nt .it .x{border:0;background:none;color:var(--mute);font-size:16px;line-height:1;padding:2px 4px}
#nt .pf{padding:9px 16px;font-size:12px;color:var(--mute);background:var(--soft)}
#nt .empty{padding:18px 16px}
/* 2.0.3: Seitenleiste in voller Höhe, breiter, mit Symbolen */
@media(min-width:1200px){
 html body:not(.simple) #side{left:0!important;top:var(--hh,57px)!important;bottom:0;width:256px;max-height:none!important;border-radius:0;border-width:0 1px 0 0;
  padding:10px 10px 0;font-size:14px;display:flex!important;flex-direction:column;overflow:auto}
 body:not(.simple) main,body:not(.simple) footer{margin-left:max(280px,calc((100vw - 1150px) / 2))}
 body.pages main{margin:16px 20px 0 280px!important}
}
#side summary{padding:8px 10px 3px;font-size:11px;letter-spacing:.08em}
#side a{display:flex!important;align-items:center;gap:11px;height:33px;padding:0 10px!important;border-radius:8px!important;border-left:0!important;position:relative;font-weight:500}
#side a .ic{width:17px;height:17px;color:var(--mute);flex:none}#side a.on{background:var(--accbg)}#side a.on .ic{color:var(--acc)}
#side a.on::before{content:"";position:absolute;left:-10px;top:6px;bottom:6px;width:3px;border-radius:2px;background:var(--acc)}
#side a span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#nav-ver{margin-top:auto!important;padding:10px!important;height:auto!important}
/* zusammengelegte Bereiche */
.card .sub-card{border:0;padding:0;margin:0 0 16px;background:none;box-shadow:none}.card .sub-card>h2{font-size:14px}
.tab-off{display:none!important}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin:0 0 12px}.tabs button{border:0;background:none;border-radius:0;padding:8px 14px;color:var(--mute);font-weight:600;border-bottom:2px solid transparent;margin-bottom:-1px}
.tabs button.on{color:var(--acc);border-bottom-color:var(--acc)}
/* Übersicht: Druckerkacheln */
.ovg{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}
.ovg .pt{border:1px solid var(--line);border-left:4px solid var(--ok);border-radius:12px;padding:14px 16px;display:flex;flex-direction:column;gap:10px;cursor:pointer;background:var(--soft)}
.ovg .pt.bad{border-left-color:var(--bad)}.ovg .pt:hover{border-color:var(--acc)}
.ovg .t{display:flex;align-items:center;gap:8px}.ovg .t b{font-size:15.5px}.ovg .tag{font-size:11px;font-weight:700;border:1px solid var(--line);border-radius:6px;padding:1px 7px;color:var(--mute)}
.ovg .st{margin-left:auto;font-weight:700;font-size:13px;text-align:right}.ovg .st.ok{color:var(--ok)}.ovg .st.bad{color:var(--bad)}
.ovg .ip{color:var(--mute);font:12.5px ui-monospace,monospace}.ovg .ip a{color:var(--acc);font:600 13px system-ui,sans-serif;margin-left:6px;text-decoration:none}
.ovg .kp{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}.ovg .kp div{background:rgba(0,0,0,.12);border-radius:8px;padding:7px 9px;min-width:0}
.ovg .kp b{display:block;font-size:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.ovg .kp span{color:var(--mute);font-size:11.5px}
.ovg .spark{height:24px}
@media(max-width:600px){.ovg{grid-template-columns:1fr}.ovg .kp b{font-size:14px}}
/* Navigation: Version unten links */
#nav-ver{display:block;margin:10px 8px 2px;padding-top:8px;border-top:1px solid var(--line);font-size:12px;color:var(--mute);text-decoration:none}
#nav-ver:hover{color:var(--acc)}
/* Seitenmodus (Desktop): links gewählt = rechts angezeigt, Seite füllt das Fenster */
@media(min-width:1200px){
 body.pages{overflow:hidden}
 body.pages main{max-width:none;margin:16px 16px 0 240px;height:calc(100vh - var(--hh,57px) - 32px);overflow:auto;display:flex;flex-direction:column;gap:14px;padding:0 4px 0 0}
 body.pages footer{display:none}
 body.pages .cat-bar,body.pages .cat-h{display:none}
 body.pages main .cat{display:none;margin:0}body.pages main .cat.pg-on{display:flex;flex-direction:column;flex:1}
 body.pages .cat.pg-on>.cat-b{display:flex!important;flex-direction:column;gap:14px;padding-top:0;flex:1}
 body.pages .cat-b>.pg-hide,body.pages .cat-b .pg-hide{display:none!important}
 body.pages .cat.one .grid2{grid-template-columns:1fr}
 body.pages .cat.one .cat-b>:not(.pg-hide){flex:1;display:flex;flex-direction:column}
 body.pages .cat.one pre{max-height:calc(100vh - 230px);flex:1}
 body.pages #side summary.on{background:var(--accbg);color:var(--acc)}
 body.pages #side{max-height:none}
}
#side .nb{margin-left:auto;font-size:10px;font-weight:700;padding:1px 7px;border-radius:999px;text-transform:none;letter-spacing:0}#side .nb:empty{display:none}
#side .nb.bad{background:var(--badbg);color:var(--bad)}#side .nb.warn{background:var(--warnbg);color:var(--warnink,var(--warn))}
/* Schiebeschalter */
.fx-g{margin:0 0 6px}.fx-g h3{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);margin:14px 0 4px}
.fx{display:flex;align-items:center;gap:14px;padding:11px 10px;border-top:1px solid var(--soft);border-radius:8px}
.fx .tx{flex:1}.fx .tx b{display:block;font-weight:600}.fx .tx span{color:var(--mute);font-size:12.5px}
.fx.pend{background:var(--warnbg)}.fx.pend .tr{outline:2px dashed var(--warn);outline-offset:2px}
.tag{font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:var(--soft);color:var(--mute);margin-left:8px}
.tag.pend{background:var(--warnbg);color:var(--warnink,var(--warn));border:1px solid var(--warn)}.tag.done{background:var(--okbg);color:var(--ok)}
.sw{display:flex;align-items:center;gap:9px;min-width:92px;justify-content:flex-end;cursor:pointer;border:0;background:none;padding:0}
.sw .lb{font-size:12.5px;font-weight:600;min-width:26px;text-align:right;color:var(--mute);white-space:nowrap}.sw.is-on .lb{color:#3fb26b}
.sw .tr{width:46px;height:26px;border-radius:999px;background:#7d8796;position:relative;transition:.2s}
.sw .tr::after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.35);transition:.2s}
.sw.is-on .tr{background:#3fb26b}.sw.is-on .tr::after{left:23px}
.sw:focus-visible .tr{outline:2px solid var(--acc);outline-offset:2px}
#chg{position:fixed;left:50%;transform:translateX(-50%);bottom:16px;width:min(900px,94vw);background:var(--card);border:1px solid var(--acc);border-radius:12px;
 box-shadow:0 10px 28px var(--shadow);display:none;align-items:center;gap:12px;padding:12px 16px;z-index:30}
#chg.open{display:flex}#chg b{color:var(--acc);white-space:nowrap}#chg .sp{flex:1}#chg button{white-space:nowrap}
#chg .lst{color:var(--mute);font-size:13px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media(min-width:1200px){body.pages #chg{left:calc(50% + 120px);width:min(900px,calc(100vw - 290px))}}
dialog.cf{width:min(560px,95vw)}dialog.cf.red{border:1px solid var(--bad)}dialog.cf.red h3{color:var(--bad)}
.cf .bd{padding:14px 20px}.cf table td{padding:8px 0}.cf td.o{color:var(--mute);text-align:right;width:60px}.cf td.a{text-align:center;width:28px;color:var(--mute)}
.cf td.n{font-weight:700;width:52px;color:#3fb26b}.cf td.n.off{color:var(--mute)}.cf .hint{margin-top:10px;font-size:12.5px;color:var(--mute)}
.cf .ft{display:flex;justify-content:flex-end;gap:10px;padding:14px 20px;background:var(--soft)}
.cf .rad{display:flex;flex-direction:column;gap:8px;margin:6px 0 12px}
.cf .rad label{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:1px solid var(--line);border-radius:10px;font-size:13.5px;color:var(--ink);flex-direction:row}
.cf .rad label small{display:block;color:var(--mute)}
.cf .cmd{display:flex;align-items:center;font-family:ui-monospace,Menlo,monospace;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:6px 6px 6px 12px;color:var(--acc);font-size:13px}
.cf .cmd span{flex:1}
button.danger{background:var(--bad);color:#fff;border-color:var(--bad)}button.danger:hover{color:#fff;filter:brightness(1.08)}
/* Info */
#info .kv{grid-template-columns:150px 1fr}#info h3{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);margin:16px 0 6px}
#info code{word-break:break-all}#info .about{margin:0 0 10px;max-width:640px;line-height:1.5}
body.pages main .grid2:not(:has(> :not(.pg-hide))){display:none!important}
dialog.cf .ft .del:disabled{opacity:.45;cursor:not-allowed}
dialog.cf.red .ft .del{background:var(--bad);border-color:var(--bad);color:#fff}
.del.ghost{background:transparent;border-color:transparent;color:var(--mute)}.del.ghost:hover{color:var(--bad);border-color:var(--bad)}
.tile .del.ghost{margin-left:auto}.why{color:var(--mute);margin-top:2px;max-width:280px}
main input:not([type]),main input[type=text],main input[type=email],main input[type=tel],main input[type=url],main textarea,dialog input:not([type]),dialog input[type=text]{padding-right:30px}
#xclr{position:fixed;z-index:9999;width:22px;height:22px;border-radius:50%;border:0;padding:0;display:none;align-items:center;justify-content:center;
 background:var(--line);color:var(--ink);font:600 14px/1 system-ui;cursor:pointer;opacity:.85}#xclr:hover{opacity:1;background:var(--mute);color:var(--bg)}
#spg-card h3.sub{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);margin:18px 0 8px;padding-top:12px;border-top:1px solid var(--line)}
#spg-card h3.sub:first-of-type{border-top:0;padding-top:0;margin-top:6px}#spg-card .fx{margin:0 0 6px}
#spg-card textarea{width:100%;resize:vertical;min-height:44px;font:inherit}
pre.tkpre{max-height:46vh;overflow:auto;white-space:pre-wrap;font-size:12px;background:var(--bg);padding:10px;border-radius:6px}
.pcn{cursor:text;border-bottom:1px dashed var(--line);font-weight:600}.pcn:hover{border-color:var(--acc)}tr.muted td{opacity:.55}
details.uh{margin-top:14px}details.uh summary{cursor:pointer;font-weight:600}details.uh .st{font-weight:700}
/* Web-Konsole */
#con{position:fixed;left:16px;right:16px;bottom:16px;height:min(500px,70vh);background:#14171b;border:1px solid var(--line);border-radius:12px;
 box-shadow:0 14px 36px var(--shadow);display:none;flex-direction:column;overflow:hidden;z-index:45}
@media(min-width:1200px){body:not(.simple) #con{left:240px}}
/* 2.0.3: Konsole freischwebend (verschiebbar, Grösse änderbar), als eigener Tab oder angedockt */
#con.float{left:auto;right:auto;bottom:auto;width:min(780px,94vw);height:min(460px,70vh);resize:both;overflow:hidden;min-width:360px;min-height:220px;box-shadow:0 24px 60px rgba(0,0,0,.55)}
#con.float .hd{cursor:move;user-select:none}#con.float.max{top:calc(var(--hh,57px) + 16px)!important;left:16px!important;width:calc(100vw - 32px);height:calc(100vh - var(--hh,57px) - 32px)}
#con .hd select{height:28px;min-height:28px;padding:0 6px;font-size:12px;background:var(--bg);color:var(--ink);border-color:var(--line)}
#con-st:not(.on){display:none}
body.con-only>*:not(#con){display:none!important}body.con-only #con-mode{display:none}body.con-only #con{display:flex!important;inset:0!important;width:auto!important;height:auto!important;border-radius:0;resize:none}
@media(max-width:700px){#con.float{left:6px!important;top:auto!important;right:6px!important;bottom:6px!important;width:auto;height:70vh;resize:none}#con .hd select{display:none}}
#con.open{display:flex}#con.max{top:calc(var(--hh,57px) + 16px);height:auto}#con.min{height:44px}
#con .hd{height:44px;flex:none;display:flex;align-items:center;gap:10px;padding:0 10px 0 14px;background:var(--card);border-bottom:1px solid var(--line);font-size:13px;color:var(--ink)}
#con .hd .st{color:#56c271;font-size:12px}#con .hd .m{color:var(--mute);font-size:12px}#con .hd .sp{flex:1}
#con .hd button{border:0;background:none;color:var(--mute);padding:4px 7px}#con .hd button:hover{color:var(--ink)}
#con-out{margin:0;padding:12px 16px;flex:1;overflow:auto;font:13px/1.45 ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;color:#d6dde6;white-space:pre-wrap;word-break:break-word;background:#14171b;border-radius:0;max-height:none}
#con-out .logo{line-height:1.0;white-space:pre;font-family:"DejaVu Sans Mono",Menlo,Consolas,monospace}
#con .in{display:flex;align-items:center;gap:8px;padding:8px 16px 12px;font:13px ui-monospace,Menlo,Consolas,monospace;background:#14171b}
#con .in .p{color:#4fd1bf;white-space:nowrap}#con .in input{flex:1;background:transparent;border:0;color:#e8ebf0;font:inherit;padding:2px 0;outline:none}
#con-auth{padding:18px 16px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;color:#d6dde6;font-size:13px}
#con-auth input{background:#0f1318;color:#e8ebf0;border:1px solid #4a525d} @media(max-width:700px){#con .hd .m{display:none}#con .hd b{white-space:nowrap}#con-out{font-size:11px}} #con-err{flex-basis:100%;color:#ff7b72;font-weight:600;min-height:1.2em}#con-err:empty{display:none}
#con-out .logo.sm{font-size:9px;line-height:1.15}#con-out .logo{overflow:hidden;max-width:100%}
.logbox{max-height:560px;overflow:auto;border:1px solid var(--line);border-radius:8px}
.logbox table{margin:0}.logbox thead th{position:sticky;top:0;background:var(--card);z-index:1}
.logbox tr.lrow{cursor:pointer}.logbox tr.lrow:hover td{background:var(--soft)}
.logbox tr.lrow td:first-child::before{content:"▸";color:var(--mute);margin-right:6px;display:inline-block;transition:transform .15s}
.logbox tr.lrow.open td:first-child::before{transform:rotate(90deg)}
.logbox tr.ldet td{background:var(--soft);font-family:ui-monospace,Menlo,monospace;font-size:12px;white-space:pre-wrap;word-break:break-word}
.logbox .lsum{max-width:420px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.logmore{display:flex;gap:10px;align-items:center;justify-content:space-between;margin-top:8px;font-size:12.5px;color:var(--mute)}
#logs{max-height:520px}
#side .chv{display:inline-flex;width:16px;height:16px;align-items:center;justify-content:center;cursor:pointer;flex:none;margin-left:-4px}
#side .chv::before{content:"";width:6px;height:6px;border:solid currentColor;border-width:0 1.6px 1.6px 0;transform:rotate(-45deg);transition:transform .15s;display:inline-block}
#side details[open]>summary .chv::before{transform:rotate(45deg)}
#side summary::before{display:none!important}
</style></head><body>
<header><h1>{{brand}}</h1><span class="chip" id="svc-chip">…</span><span class="chip q" id="q-chip" style="display:none"></span>
 <button class="chip upd" id="upd-chip" style="display:none" onclick="openUpdate()"></button>
 <div class="right"><button class="hb" id="b-con" title="LinPrint-Konsole" onclick="conToggle()" style="display:none">&gt;_</button>
  <button class="hb" id="b-bell" title="Meldungen" onclick="ntToggle()"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg><span class="n" id="nt-n" hidden></span><span class="d" id="nt-d" hidden></span></button>
  <span class="seg"><span class="sw2" id="b-mode"><button data-m="simple">Vereinfacht</button><button data-m="advanced">Erweitert</button></span></span>
  <details class="menu um" id="u-menu"><summary title="Konto, Sprache, Darstellung"><i data-ic="user"></i><span id="u-name">Menü</span><i data-ic="chev"></i></summary>
   <div class="pop">
    <button id="b-acc" onclick="closeMenus();openAccount()"><i data-ic="key"></i><span>Konto &amp; Passwort</span></button>
    <label class="mi"><i data-ic="globe"></i><span>Sprache</span><select id="b-lang" onchange="setLang(this.value)"></select></label>
    <label class="mi"><i data-ic="sun"></i><span>Darstellung</span><select id="b-theme" onchange="setTheme(this.value)"></select></label>
    <hr><button id="b-out" onclick="location='/logout'"><i data-ic="logout"></i><span>Abmelden</span></button>
   </div></details></div></header>
<nav id="side" aria-label="Navigation"></nav>
<main>
 <section class="card adv" id="ov-card"><h2>Übersicht</h2><p class="hint">Alle eingerichteten Drucker auf einen Blick – Klick auf eine Kachel öffnet den Drucker.</p><div id="ov" class="ovg"></div></section>
<div class="grid2 adv" id="top-grid">
  <section class="card"><h2 data-t="defaults">Standarddrucker</h2>
   <div class="row">
    <label><span data-t="labelprinter">Etikettendrucker (ZPL/SVG)</span><select id="d-label"></select></label>
    <label><span data-t="docprinter">Dokumentdrucker (PDF)</span><select id="d-doc"></select></label>
    <button class="pri" onclick="saveDefaults()" data-t="save">Speichern</button>
   </div></section>
  <section class="card"><h2 data-t="service">Dienst</h2><div class="kv" id="svc"></div></section>
 </div>
 <section class="card" id="q-card" style="display:none"><h2><span>Warteschlange</span><span class="badge warn" id="q-count"></span><span class="sp"></span>
  <button onclick='qAct({action:"retry"})'>Alle jetzt senden</button><button class="del" onclick='cfAsk("Warteschlange leeren","Alle wartenden Aufträge werden gelöscht und nicht gedruckt.","Alle löschen",true).then(o=>o&&qAct({action:"clear"}))'>Alle löschen</button></h2>
  <p class="hint" id="q-hint"></p><div id="queue"></div></section>
 <section class="card simple-only" id="simple-card"><h2><span id="simple-title">Übersicht</span><span class="sp"></span><a class="small" id="st-link" href="/status" target="_blank" rel="noopener">Statusseite <i data-ic="ext"></i></a><button onclick="load()" title="Aktualisieren"><i data-ic="refresh"></i></button></h2>
  <div id="sum"></div><div id="simple"></div><div id="simple-search"></div></section>
 <section class="card simple-only" id="simple-setup" style="display:none"><h2>Einrichtung</h2>
  <p class="hint">Das Wichtigste für eine Praxis mit einem Etikettendrucker. Alles Weitere unter „Erweitert“ (oben rechts).</p>
  <div class="setup" id="setup-btns"></div></section>
 <section class="card simple-only" id="recent-card"><h2>Letzte Drucke</h2><div id="recent"></div></section>
 <section class="card adv" id="raw-card"><h2><span data-t="raw">Zebra- und Etikettendrucker</span><span class="sp"></span><button onclick="load()" title="Aktualisieren"><i data-ic="refresh"></i></button></h2><div id="raw"></div></section>
 <section class="card adv" id="search-card"><h2 data-t="search">Drucker suchen</h2>
  <div class="row">
   <label><span data-t="subnets">Netzwerk(e)</span><input id="s-net" size="30" placeholder="automatisch"></label>
   <button class="pri" id="s-btn" onclick="startSearch()" data-t="scan">Suchen (Netzwerk + USB)</button>
   <span style="width:10px"></span>
   <label><span data-t="probe">Einzelne IP prüfen</span><input id="s-ip" size="16" placeholder="192.168.1.50"></label>
   <button onclick="probe()" data-t="check">Prüfen</button>
   <button onclick="openAdd({})" data-t="manualadd">Manuell hinzufügen…</button>
  </div>
  <div class="bar" id="s-bar" style="display:none"><div></div></div>
  <div id="s-res"></div>
 </section>
 <section class="card adv" id="pv-card"><h2>Etikett prüfen &amp; drucken</h2>
  <p class="hint">PDF oder SVG (z.B. eine Vorlage aus dem Befundportal) wählen: Die Vorschau zeigt genau das Bild, das nach der Umwandlung an den Zebra geht – in dessen Auflösung, ohne Papier zu verbrauchen.</p>
  <div class="row" style="margin-top:10px"><label>Datei (PDF/SVG)<input type="file" id="pv-file" accept=".pdf,.svg,application/pdf,image/svg+xml"></label>
   <label>Drucker<select id="pv-printer"></select></label><button onclick="previewFile()">Vorschau</button><button class="pri" onclick="printFile()">Drucken</button></div>
  <div id="pv-out"></div></section>
 <section class="card adv" id="sys-card"><h2 data-t="system">Büro-/Dokumentdrucker (CUPS)</h2><div id="sys"></div></section>
 <section class="card adv" id="st-card"><h2><span>Arbeitsplätze</span><span class="sp"></span><button onclick="openStation({})">Arbeitsplatz hinzufügen…</button></h2>
  <p class="hint">Jeder PC druckt auf „seinen“ Drucker – erkannt an der IP-Adresse. Gilt, wenn das Befundportal keinen oder einen unbekannten Drucker schickt;
   mit „immer“ auch dann, wenn ein anderer Drucker angefragt wird. Dein PC: <code id="my-ip"></code></p>
  <div id="stations"></div>
  <h4 style="margin-top:14px">Zuletzt gesehene PCs</h4><div id="clients"></div>
  <div class="fx" style="margin-top:10px"><div class="tx"><b>Unbekannter Druckername → Arbeitsplatz-/Standarddrucker</b><span>Statt einer Fehlermeldung wird auf den Drucker des Arbeitsplatzes bzw. den Standarddrucker gedruckt.</span></div>
   <button class="sw" id="fallback" role="switch" onclick='swAsk("fallback","Unbekannter Druckername → Standarddrucker",S.unknown_fallback,v=>api("/ui/api/stations/fallback",{on:v}))'><span class="lb">Aus</span><span class="tr"></span></button></div></section>
 <section class="card adv" id="pc-card"><h2><span>PCs</span><span class="sp"></span><input id="pc-q" placeholder="Suchen: Name, IP, MAC" oninput="pcRender()" style="width:220px;margin:0;font:400 13px/1.3 inherit;padding:6px 30px 6px 9px">
  <button onclick="loadPcs()" title="Aktualisieren"><i data-ic="refresh"></i></button></h2>
  <p class="hint">Jeder PC, der druckt, erscheint hier – erkannt an MAC-Adresse, Rechnername oder URL-ID, auch wenn sich die IP ändert. Ein zugeordneter Arbeitsplatz folgt dem PC. Nur Metadaten, keine Inhalte.</p>
  <div id="pcs"><p class="empty">…</p></div></section>
 <section class="card adv" id="stats-card"><h2><span>Statistik</span><span class="btns"><button class="sv pri" data-v="printer">Drucker</button><button class="sv" data-v="client">Arbeitsplätze / PCs</button></span>
  <span class="sp"></span><span class="small" id="st-since"></span><button onclick="loadStats()" title="Aktualisieren"><i data-ic="refresh"></i></button></h2>
  <div class="row" id="st-filter" style="display:none;margin-bottom:10px"><label>Drucker<select id="st-printer" onchange="loadStats()"></select></label>
   <label>Zeitraum<select id="st-days" onchange="loadStats()"><option value="1">Heute</option><option value="7">7 Tage</option><option value="30" selected>30 Tage</option><option value="365">1 Jahr</option><option value="0">Gesamt</option></select></label>
   <label>Suchen<input id="st-q" placeholder="IP, Name, Browser, Benutzer" oninput="renderStats()"></label></div>
  <div id="stats"><p class="empty">–</p></div><div id="st-act"></div></section>
 <section class="card adv" id="net-card"><h2><span>Netzwerk</span><span class="sp"></span><button onclick="loadNet()" title="Aktualisieren"><i data-ic="refresh"></i></button></h2>
  <div id="net-now"><p class="empty">…</p></div>
  <h3 class="sub" style="margin-top:16px">IP-Adresse ändern</h3>
  <p class="hint">Nach dem Übernehmen ist LinPrint unter der neuen Adresse erreichbar. Dort innerhalb von 2 Minuten „Bestätigen“ klicken – sonst kehrt der Pi automatisch zur alten Einstellung zurück. Am besten die IP zusätzlich im Router reservieren.</p>
  <div class="form" style="padding:0;max-height:none">
   <div class="seg"><label><input type="radio" name="nmode" value="static" checked onchange="netMode()"> Feste IP</label><label><input type="radio" name="nmode" value="dhcp" onchange="netMode()"> Automatisch (DHCP)</label></div>
   <div id="net-static"><div class="two"><label>IP-Adresse / Präfix<input id="net-ip" placeholder="192.168.1.50/24"></label><label>Gateway<input id="net-gw" placeholder="192.168.1.1"></label></div>
    <div class="two"><label>DNS (durch Komma getrennt)<input id="net-dns" placeholder="192.168.1.1, 1.1.1.1"></label><label>Hostname (optional)<input id="net-host" placeholder="linprint-empfang"></label></div></div>
   <div><button class="pri" onclick="netAsk()">Übernehmen …</button></div></div>
  <p class="small" style="margin-top:12px">Ohne Bildschirm: Datei <code>linprint-netz.txt</code> auf die Boot-Partition legen (Vorlage: <code>linprint net template</code>). Shell: <code>sudo linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1</code></p></section>
 <section class="card adv" id="ca-card"><h2>Zertifikat verteilen</h2><div id="ca"><p class="empty">…</p></div></section>
 <section class="card adv" id="tls-card"><h2><span>HTTPS-Zertifikat &amp; Browser</span><span class="sp"></span><a class="small" href="/linprint.crt">Zertifikat herunterladen</a><button onclick="loadStats()" title="Aktualisieren"><i data-ic="refresh"></i></button></h2>
  <p class="hint">Welche PCs/Browser dem LinPrint-Zertifikat vertrauen (seit Dienststart). „Warnung weggeklickt“ oder „abgelehnt“: Zertifikat auf dem PC importieren – Anleitung in der Konsole: <code>linprint cert</code></p>
  <div id="tls"></div></section>
 <section class="card adv" id="jobs-card"><h2 data-t="jobs">Letzte Druckaufträge</h2><div id="jobs"></div></section>
 <div class="grid2 adv">
  <section class="card adv" id="sc-card"><h2><span>Sicherheitscheck</span><span class="sp"></span><button onclick="loadSec()" title="Aktualisieren"><i data-ic="refresh"></i></button></h2>
   <div class="fx" style="margin:0 0 12px"><div class="tx"><b>Gehärteter Modus</b><span>Nur HTTPS, Web-Konsole aus, keine Aktionen ohne Login, Druck-API nur aus dem Praxisnetz.</span></div>
    <button class="sw" id="sc-hard" role="switch" onclick="hardAsk()"><span class="lb">Aus</span><span class="tr"></span></button></div>
   <div id="sc"><p class="empty">…</p></div></section>
  <section class="card adv" id="rmm-card"><h2>Überwachung (RMM)</h2>
   <p class="hint">Ein/aus unter <a onclick="pgShow('fx-card',true)" style="color:var(--acc);cursor:pointer">Funktionen</a> (Standard aus). Es werden nur Zähler und Zustände gemeldet – nie Druckinhalte.</p>
   <div id="rmm"></div>
   <div class="form two" style="margin-top:10px;padding:0"><label>Uptime Kuma: Push-URL (optional)<input id="rmm-kuma_push_url" placeholder="https://kuma.example.ch/api/push/…"></label>
    <label>NinjaOne: benutzerdefiniertes Feld<input id="rmm-ninja_field" placeholder="linprintStatus"></label></div>
   <div><button onclick="rmmSave()">Speichern …</button></div></section>
  <section class="card" id="sec-card"><h2>Sicherheit &amp; Druckverhalten</h2>
   <div class="form" style="padding:0;max-height:none">
    <div class="inl"><label>Druck-API nur für diese PCs/Netze (leer = alle)<input id="sec-allow" placeholder="z.B. 192.168.1.0/24, empfang-pc"></label>
     <button onclick="saveAllow()">Speichern</button></div>
    <p class="hint" id="sec-allow-hint"></p>
    <div class="fx"><div class="tx"><b>Nur HTTPS</b><span>HTTP-Ports schliessen – Portale müssen https:// verwenden</span></div>
     <button class="sw" id="sec-https" role="switch" onclick="httpsOnly()"><span class="lb">Aus</span><span class="tr"></span></button></div>
    <div class="fx"><div class="tx"><b>Zebra-Status vor jedem Druck prüfen</b><span>Papier leer, Deckel offen … im Auftrag vermerken</span></div>
     <button class="sw" id="sec-check" role="switch" onclick='swAsk("sec-check","Zebra-Status vor jedem Druck prüfen",S.status_check,v=>api("/ui/api/security",{status_check:v}))'><span class="lb">Aus</span><span class="tr"></span></button></div>
    <div class="fx"><div class="tx"><b>Aufträge bei Papier leer / Deckel offen zurückhalten</b><span>in LinPrint (umleitbar) statt im Drucker warten lassen</span></div>
     <button class="sw" id="sec-hold" role="switch" onclick='swAsk("sec-hold","Aufträge zurückhalten",S.hold_on_problem,v=>api("/ui/api/security",{hold_on_problem:v}))'><span class="lb">Aus</span><span class="tr"></span></button></div>
    <div class="inl"><label>„Erneut drucken“: Inhalte so lange im Arbeitsspeicher halten (Minuten, 0 = aus)<input id="sec-rp" type="number" min="0" max="120"></label>
     <button onclick='cfChange("„Erneut drucken“",[["Minuten im Arbeitsspeicher",S.reprint_minutes,$("sec-rp").value]]).then(o=>o&&secSave({reprint_minutes:$("sec-rp").value}))'>Speichern</button></div>
   </div></section>
  <section class="card" id="al-card"><h2>Benachrichtigungen<span class="sp"></span><button onclick="alertTest()">Test senden</button></h2>
   <p class="hint">Meldung an den IT-Support, wenn ein Drucker länger gestört ist, Aufträge verworfen wurden oder der Pi neu gestartet hat. Ohne Patientendaten.</p>
   <div class="form" style="padding:0;max-height:none;margin-top:8px">
    <label>Webhook (Teams, Slack, Discord, ntfy …)<input id="al-webhook_url" placeholder="https://ntfy.sh/meine-praxis-drucker"></label>
    <div class="two"><label>E-Mail an<input id="al-email_to" placeholder="support@example.ch"></label><label>Absender<input id="al-email_from"></label></div>
    <div class="two"><label>SMTP-Server<input id="al-smtp_host"></label><label>Port<input id="al-smtp_port" type="number"></label></div>
    <div class="two"><label>SMTP-Benutzer<input id="al-smtp_user" autocomplete="off"></label><label>SMTP-Passwort<input id="al-smtp_password" type="password" autocomplete="new-password"></label></div>
    <div class="two"><label>Melden nach (Minuten)<input id="al-after_minutes" type="number" min="1"></label>
     <label style="flex-direction:row;align-items:center;gap:8px;margin-top:18px"><input type="checkbox" id="al-on_start" style="width:auto"> Meldung bei Neustart</label></div>
    <div><button class="pri" onclick="alertSave()">Speichern</button></div><div id="al-last"></div>
   </div></section>
 </div>
 <div class="grid2 adv">
  <section class="card" id="bk-card"><h2>Sicherung</h2>
   <p class="hint">Einstellungen, Drucker, Arbeitsplätze, Statistik und HTTPS-Zertifikat als eine Datei – für Hardwaretausch oder einen neuen Pi. Druckinhalte sind nie enthalten.</p>
   <div class="row" style="margin-top:10px"><label>Passwort (optional, verschlüsselt die Datei)<input id="bk-pw" type="password" autocomplete="new-password"></label>
    <button class="pri" onclick="backup()">Sicherung herunterladen</button></div>
   <h4 style="margin-top:14px">Wiederherstellen</h4>
   <div class="row"><label>Sicherungsdatei<input id="rs-file" type="file" accept=".gz,.enc,.tar.gz"></label>
    <label>Passwort<input id="rs-pw" type="password" autocomplete="off"></label><button class="del" onclick="restore()">Wiederherstellen</button></div></section>
  <section class="card" id="upd-card"><h2>Update<span class="sp"></span><button onclick="checkUpdate()">Jetzt prüfen</button></h2><div id="upd"></div></section>
 </div>
 <section class="card adv" id="tk-card"><h2>Support-Ticket</h2>
  <p class="hint">Für den IT-Support: Ticket per E-Mail an <b id="tk-to">–</b>. Praxis-Stammdaten und Gerät werden automatisch ergänzt. <b>Keine Patientendaten eintragen.</b></p>
  <div class="form" style="padding:0;max-height:none">
   <div class="two"><label>Betreff<input id="tk-subject" maxlength="120" placeholder="z.B. Etikettendrucker Empfang druckt nicht"></label>
    <label>Dringlichkeit<select id="tk-urgency"><option value="normal">Normal</option><option value="hoch">Hoch – stört den Praxisbetrieb</option><option value="dringend">Dringend – Drucken geht nicht</option></select></label></div>
   <label>Was ist passiert?<textarea id="tk-text" rows="5" maxlength="4000" placeholder="Seit wann, welcher Drucker/PC, was wurde schon versucht?"></textarea></label>
   <div class="two"><label>Rückruf an<input id="tk-callback" maxlength="160"></label><label>Erfasst von<input id="tk-author" maxlength="80" placeholder="Name des Supporters"></label></div>
   <label class="chk"><input type="checkbox" id="tk-info" checked> Geräte-Infos anhängen (Version, Netzwerk, Zertifikat)</label>
   <label class="chk"><input type="checkbox" id="tk-doctor" checked> Diagnose anhängen</label>
   <label class="chk"><input type="checkbox" id="tk-errors" checked> Letzte Druckfehler anhängen (nur Zeit, Drucker, Fehler)</label>
   <div class="btns"><button class="pri" onclick="tkSend()">Vorschau &amp; senden …</button><button onclick="tkMail()">Im E-Mail-Programm öffnen</button></div></div></section>
 <section class="card adv" id="px-card"><h2><span>Praxis</span></h2>
  <p class="hint">Stammdaten der Praxis für den IT-Support und für Support-Tickets. Der Praxisname erscheint auch neben dem Logo und auf der Statusseite. Keine Patientendaten.</p>
  <div class="form px" style="padding:0;max-height:none">
   <div class="two"><label>Praxisname<input id="px-name" maxlength="60" placeholder="z.B. Praxis am See"></label>
    <label>Ansprechperson<input id="px-contact" maxlength="120" placeholder="z.B. Frau Muster (MPA)"></label></div>
   <label>Adresse<textarea id="px-address" rows="2" maxlength="300" placeholder="Strasse Nr., PLZ Ort"></textarea></label>
   <div class="two"><label>Telefon<input id="px-phone" maxlength="120" inputmode="tel" placeholder="044 123 45 67"></label>
    <label>E-Mail<input id="px-email" maxlength="120" type="email" placeholder="info@praxis.ch"></label></div>
   <div class="two"><label>Kunden-/Vertragsnummer beim IT-Support<input id="px-customer_no" maxlength="120"></label>
    <label>GLPI-Entität / Standort<span class="pair"><input id="px-glpi_entity" maxlength="120" placeholder="Entität"><input id="px-glpi_location" maxlength="120" placeholder="Standort"></span></label></div>
  </div>
  <h3 class="sub"><span>Ärztinnen und Ärzte</span><span class="sp"></span><button onclick="pxAdd()">+ Hinzufügen</button></h3>
  <div id="px-docs"></div>
  <div class="savebar"><button class="pri" onclick="savePraxis()">Speichern …</button></div></section>
 <section class="card adv" id="doc-card"><h2><span data-t="diag">Diagnose</span><span class="sp"></span><button onclick="loadDoctor()" data-t="run">Prüfen</button></h2><div id="doc"><p class="empty">–</p></div></section>
 <section class="card adv" id="audit-card"><h2><span>Logs</span><span class="sp"></span>
  <span class="btns"><button class="af pri" data-c="">Alle</button><button class="af" data-c="print">Drucker</button><button class="af" data-c="admin">Admin</button></span>
  <button onclick="loadAudit()" title="Aktualisieren"><i data-ic="refresh"></i></button>
  <button onclick="location='/ui/api/audit/export'+(AUD?'?category='+AUD:'')" title="Als CSV-Datei exportieren (Excel)"><i data-ic="download"></i> Exportieren</button></h2>
  <p class="hint">Druckaufträge und Admin-Änderungen – nur Metadaten, nie Druckinhalte oder Passwörter. Zeile anklicken für alle Details.</p>
  <div id="audit" class="logbox"></div><div class="logmore" id="audit-more"></div></section>
 <section class="card adv" id="log-card"><h2>Systemlog <span class="sp"></span><button onclick="loadLogs()" data-t="reload">Neu laden</button>
  <button onclick="location='/ui/api/logs/export'" title="Ganzes Systemlog als Datei herunterladen"><i data-ic="download"></i> Exportieren</button></h2>
  <pre id="logs"></pre><div class="logmore" id="logs-more"></div></section>
 <section class="card adv" id="fx-card"><h2>Funktionen</h2><p class="hint">Was auf diesem Gerät aktiv ist. Änderungen werden gesammelt und gemeinsam bestätigt.</p><div id="fx"></div></section>
 <section class="card adv" id="spg-card"><h2>Statusseite</h2>
  <h3 class="sub">Anzeige</h3>
  <div class="fx"><div class="tx"><b>Statusseite ohne Login</b><span>Startseite für Tablet oder Bildschirm am Empfang – zeigt nur Druckername und Zustand.</span></div>
   <button class="sw" id="pz-status" role="switch" onclick="brandAsk('status_page')"><span class="lb">Aus</span><span class="tr"></span></button></div>
  <div class="fx"><div class="tx"><b>Testetikett und „Fortsetzen“ erlauben</b><span>Diese zwei Knöpfe funktionieren dann auf der Statusseite ohne Anmeldung.</span></div>
   <button class="sw" id="pz-act" role="switch" onclick="brandAsk('status_actions')"><span class="lb">Aus</span><span class="tr"></span></button></div>
  <h3 class="sub">Logo &amp; Name</h3>
  <div class="pers"><div class="logo-prev" id="pz-prev"></div>
   <div class="form" style="padding:0;max-height:none">
    <label>Name der Praxis (optional, erscheint neben dem Logo)<input id="pz-name" maxlength="60" placeholder="z.B. Praxis Dr. Muster"></label>
    <label>Eigenes Logo (optional: PNG, JPG, WebP oder SVG, max. 512 KB)<input id="pz-file" type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml"></label>
    <div class="acts"><button class="pri" onclick="saveBrand()">Speichern</button><button class="del" id="pz-rm" onclick="saveBrand(true)">Eigenes Logo entfernen</button></div>
    <p class="hint"><span>Die Statusseite zeigt nur Druckername und Zustand – keine Druckinhalte, IP-Adressen oder Einstellungen. Ideal für ein Tablet oder einen Bildschirm am Empfang.</span><br><a id="pz-link" href="/status" target="_blank" rel="noopener">/status</a></p>
   </div></div>
  <h3 class="sub">Support &amp; Hinweis</h3><p class="hint">Erscheint auf der Statusseite (ohne Login) und unter dem Login. Für alle Pis gleich: per RMM mit <code>sudo linprint config set status.support_phone …</code> verteilen.</p>
  <div class="form" style="padding:0;max-height:none"><div class="two"><label>Name des Supports<input id="sp-support_name" placeholder="IT-Support Muster AG"></label><label>Telefon<input id="sp-support_phone" placeholder="044 123 45 67"></label></div>
  <div class="two"><label>E-Mail<input id="sp-support_email"></label><label>Erreichbarkeit<input id="sp-support_hours" placeholder="Mo–Fr 8–17 Uhr"></label></div>
  <div class="two"><label>Text Fernwartungs-Knopf<input id="sp-remote_label"></label><label>Fernwartungs-Link (https://)<input id="sp-remote_url" placeholder="https://get.teamviewer.com/…"></label></div>
  <div class="fx" style="margin:6px 0 2px"><div class="tx"><b>Hinweis auf der Statusseite anzeigen</b><span>Ein = der Hinweis erscheint oben auf der Statusseite (bis zum Enddatum). Ändern nur mit Admin-Anmeldung.</span></div>
   <button class="sw" id="sp-notice_enabled" role="switch" aria-checked="false" onclick="spgNt()"><span class="lb">Aus</span><span class="tr"></span></button></div>
  <label>Mustertext<select id="sp-tpl" onchange="spgTpl(this)"><option value="">– Mustertext einfügen –</option></select></label>
  <div class="two"><label>Hinweistext<span class="xw"><textarea id="sp-notice_text" rows="2" maxlength="300" placeholder="z.B. Wartung am 20.12. von 12–13 Uhr"></textarea></span></label><label>Hinweis anzeigen bis (leer = ohne Ende)<input id="sp-notice_until" type="date"></label></div>
  <label class="chk"><input type="checkbox" id="sp-show_author"> Entwickler unten auf der Statusseite anzeigen</label>
  <div><button class="pri" onclick="spgSave()">Speichern …</button></div></div></section>
 <section class="card adv" id="info-card"><h2>Info</h2><div id="info"><p class="empty">…</p></div></section>
</main>
<div id="nt"></div>
<div id="chg"><b id="chg-n"></b><span class="lst" id="chg-l"></span><span class="sp"></span><button onclick="fxDiscard()">Verwerfen</button><button class="pri" onclick="fxConfirm()">Übernehmen …</button></div>
<dialog id="cf-dlg" class="cf"></dialog>
<div id="con"><div class="hd"><span style="font:700 13px ui-monospace,monospace;color:#4fd1bf">&gt;_</span><b>LinPrint-Konsole</b><span class="st" id="con-st" title="Schliesst nach 10 Min. ohne Eingabe">● verbunden</span><span class="sp"></span>
 <select id="con-mode" title="Darstellung der Konsole" onchange="conMode(this.value)"><option value="floating">Freischwebend</option><option value="tab">Neuer Tab</option><option value="docked">Angedockt</option></select>
 <button title="Minimieren" onclick="$('con').classList.toggle('min');$('con').classList.remove('max')">▁</button><button title="Maximieren" onclick="$('con').classList.toggle('max');$('con').classList.remove('min')">▢</button><button title="Ausblenden (mit exit beenden)" onclick="conToggle()">×</button></div>
 <div id="con-auth"><span>Passwort zum Öffnen der Konsole:</span><input type="password" id="con-pw" autocomplete="current-password"><button class="pri" onclick="conOpen($('con-pw').value)">Öffnen</button><div id="con-err" role="alert"></div></div>
 <pre id="con-out"></pre><div class="in" id="con-in-row"><span class="p" id="con-p"></span><input id="con-in" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="send" aria-label="Befehl"></div></div>
<footer>LinPrint <span id="ver"></span> · by Adrian Meier</footer>

<dialog id="dlg"><form method="dialog" onsubmit="return false">
 <h3 id="dlg-title">Drucker hinzufügen</h3>
 <div class="form">
  <div class="seg"><label><input type="radio" name="kind" value="raw" onchange="setKind()"> Zebra / direkt (empfohlen)</label>
   <label><input type="radio" name="kind" value="cups" onchange="setKind()"> CUPS-Warteschlange</label></div>
  <label>Name<input id="f-name" placeholder="z.B. Empfang_ZD411" required></label>
  <div id="k-raw" class="form" style="padding:0;overflow:visible">
   <div class="seg"><label><input type="radio" name="conn" value="network" onchange="setKind()"> Netzwerk</label>
    <label><input type="radio" name="conn" value="usb" onchange="setKind()"> USB</label></div>
   <div class="two" id="c-net"><label>IP-Adresse<input id="f-ip"></label><div class="inl"><label>Port<input id="f-port" value="9100"></label><button type="button" onclick="testConn()">Verbindung testen</button></div></div>
   <div class="inl" id="c-usb"><label>USB-Gerät<select id="f-dev"></select></label><button type="button" onclick="loadUsb()" title="Aktualisieren"><i data-ic="refresh"></i></button></div>
   <p class="hint" id="f-test"></p>
   <div class="two"><label>Druckersprache<select id="f-lang"><option value="zpl">ZPL (Zebra) – PDF/SVG werden umgewandelt</option><option value="passthrough">Unverändert senden</option></select></label>
   <label>Auflösung<select id="f-dpi"><option value="auto">automatisch erkennen</option><option>203</option><option>300</option><option>600</option><option>152</option></select></label></div>
  </div>
  <div id="k-cups" class="form" style="padding:0;overflow:visible">
   <label>Geräte-URI<input id="f-uri" list="f-uris" placeholder="ipp://192.168.1.20/ipp/print"><datalist id="f-uris"></datalist></label>
   <label>Treiber<select id="f-model"></select></label>
   <div class="row"><input id="f-dq" placeholder="Treiber suchen, z.B. Brother" style="flex:1"><button type="button" onclick="drivers()">Suchen</button></div>
   <div class="two"><label>Beschreibung<input id="f-desc"></label><label>Standort<input id="f-loc"></label></div>
  </div>
  <label>Als Standard verwenden<select id="f-def"><option value="">nein</option><option value="label">Etikettendrucker</option><option value="document">Dokumentdrucker</option></select></label>
  <p class="hint" id="f-hint"></p>
 </div>
 <div class="foot"><button type="button" onclick="dlg.close()">Abbrechen</button><button class="pri" id="f-ok" type="button" onclick="submitAdd()">Hinzufügen</button></div>
</form></dialog>

<dialog id="zdlg"><form method="dialog" onsubmit="return false">
 <h3 id="z-title">Zebra</h3>
 <div class="form" id="z-body"><p class="empty">Verbinde…</p></div>
 <div class="foot"><button type="button" onclick="zdlg.close()">Schliessen</button></div>
</form></dialog>

<dialog id="adlg"><form method="dialog" onsubmit="return false">
 <h3>Admin-Konto</h3>
 <div class="form">
  <label>Benutzername<input id="a-user" autocomplete="username"></label>
  <label>Aktuelles Passwort<input id="a-cur" type="password" autocomplete="current-password"></label>
  <div class="two"><label class="pw">Neues Passwort<input id="a-pw" type="password" autocomplete="new-password" oninput="pwStrength()"><button type="button" onclick="pwShow()" title="Passwort anzeigen"><i data-ic="eye"></i></button></label>
  <label>Wiederholen<input id="a-pw2" type="password" autocomplete="new-password" oninput="pwStrength()"></label></div>
  <div><div class="str"><div id="a-str"></div></div><p class="hint" id="a-strt"></p></div>
  <p class="hint">Mindestens 8 Zeichen. Nach dem Ändern werden alle anderen Anmeldungen beendet.<br>Passwort vergessen? Auf dem Gerät: <code>sudo linprint passwd</code></p>
 </div>
 <div class="foot"><button type="button" onclick="adlg.close()">Abbrechen</button><button class="pri" type="button" onclick="saveAccount()">Speichern</button></div>
</form></dialog>
<dialog id="pdlg" style="width:min(820px,96vw)"><form method="dialog" onsubmit="return false"><h3 id="p-title">Vorschau</h3>
 <div class="form" id="p-body"></div><div class="foot"><button type="button" onclick="pdlg.close()">Schliessen</button></div></form></dialog>
<dialog id="sdlg"><form method="dialog" onsubmit="return false">
 <h3 id="s-title">Arbeitsplatz</h3>
 <div class="form">
  <div class="two"><label>Name<input id="st-name" placeholder="z.B. Empfang"></label>
  <label>IP-Adresse, Netz oder Hostname<input id="st-match" placeholder="192.168.1.23"></label></div>
  <div class="two"><label>Etikettendrucker<select id="st-label"></select></label><label>Dokumentdrucker<select id="st-doc"></select></label></div>
  <label style="flex-direction:row;align-items:center;gap:8px"><input type="checkbox" id="st-over" style="width:auto"> immer diese Drucker verwenden (auch wenn das Befundportal einen anderen Drucker schickt)</label>
  <p class="hint">Netz-Schreibweise für mehrere PCs: <code>192.168.1.0/24</code>. Die genauere Angabe gewinnt (einzelne IP vor Netz).</p>
 </div>
 <div class="foot"><button type="button" onclick="sdlg.close()">Abbrechen</button><button class="pri" type="button" onclick="saveStation()">Speichern</button></div>
</form></dialog>
<div id="toast"></div>
<div id="idle-warn" class="idle-warn" role="alertdialog" aria-live="assertive" hidden><b data-t>Noch angemeldet?</b>
 <span><span data-t>Aus Sicherheitsgründen werden Sie abgemeldet in</span> <b id="idle-sec">60</b> s.</span>
 <button class="pri" id="idle-stay" onclick="stayActive().then(()=>{$('idle-warn').hidden=true})" data-t>Angemeldet bleiben</button></div>
<script>
const ILLU=""" + json.dumps(ILLU) + r""";""" + AMPEL_JS + r"""
let L={},S=null,D=null,pollT=null,RES=[],ST=null;const $=id=>document.getElementById(id);const dlg=$("dlg"),zdlg=$("zdlg"),adlg=$("adlg"),sdlg=$("sdlg");
const pdlg=$("pdlg");let USB=null;
const IC={download:'<path d="M12 4v12"/><path d="M7 11l5 5 5-5"/><path d="M5 20h14"/>',user:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
 chev:'<path d="M6 9l6 6 6-6"/>',key:'<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M16 7l3 3M14 9l2 2"/>',
 globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
 logout:'<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4"/><path d="M10 17l-5-5 5-5M5 12h11"/>',
 auto:'<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
 sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
 moon:'<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
 view:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11"/>',
 more:'<circle cx="5" cy="12" r="1.7" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.7" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.7" fill="currentColor" stroke="none"/>',
 refresh:'<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
 ext:'<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
 check:'<path d="M5 12.5l4.5 4.5L19 7"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 eye:'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 warn:'<path d="M12 3.5l9.5 17h-19z"/><path d="M12 10v4.5M12 17.5v.3"/>'};
Object.assign(IC,{tag:'<path d="M3 3h8l10 10-8 8L3 11z"/><circle cx="7.5" cy="7.5" r="1.5"/>',swap:'<path d="M4 8h13l-3-3M20 16H7l3 3"/>',
 pin:'<path d="M12 21s-7-6-7-11a7 7 0 0114 0c0 5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',home:'<path d="M3 11l9-7 9 7v9H3z"/>',
 queue:'<path d="M4 6h16M4 12h16M4 18h10"/>',list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',printer:'<path d="M6 9V3h12v6M6 18H4v-7h16v7h-2M7 14h10v7H7z"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.5-4.5"/>',desk:'<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
 pc:'<rect x="4" y="4" width="16" height="11" rx="1"/><path d="M2 19h20"/>',chart:'<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',bld:'<path d="M4 21V5l8-3 8 3v16M9 21v-5h6v5"/>',
 ticket:'<path d="M4 7h16v4a2 2 0 000 4v4H4v-4a2 2 0 000-4z"/>',status:'<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
 sliders:'<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',lock:'<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 018 0v3"/>',
 bell:'<path d="M6 16V11a6 6 0 0112 0v5l2 2H4z"/><path d="M10 21h4"/>',pulse:'<path d="M3 12h4l3-7 4 14 3-7h4"/>',net:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18"/>',
 cert:'<rect x="4" y="3" width="16" height="13" rx="2"/><path d="M9 21l3-3 3 3v-5H9z"/>',doc:'<path d="M6 3h9l4 4v14H6z"/><path d="M9 11h7M9 15h7"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
 save:'<path d="M12 3v12M7 10l5 5 5-5M4 19h16"/>'});
const ic=n=>`<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${IC[n]||""}</svg>`;
function icons(root){(root||document).querySelectorAll("i[data-ic]").forEach(e=>{e.outerHTML=ic(e.dataset.ic)})}
icons();
const more=html=>`<details class="menu more"><summary title="Weitere Aktionen" aria-label="Weitere Aktionen">${ic("more")}</summary><div class="pop">${html}</div></details>`;
function closeMenus(except){document.querySelectorAll("details.menu[open]").forEach(d=>{if(d!==except)d.open=false})}
document.addEventListener("click",e=>{const m=e.target.closest("details.menu");closeMenus(m);
 if(m&&e.target.closest(".pop button"))setTimeout(()=>{m.open=false},0)});
document.addEventListener("keydown",e=>{if(e.key==="Escape")closeMenus()});
document.addEventListener("toggle",e=>{const d=e.target;if(!(d.matches&&d.matches("details.more"))||!d.open)return;
 const r=d.querySelector("summary").getBoundingClientRect(),pop=d.querySelector(".pop");pop.style.position="fixed";
 pop.style.right=Math.max(8,innerWidth-r.right)+"px";pop.style.top=(r.bottom+6)+"px";pop.style.left="auto";
 const h=pop.getBoundingClientRect().height;if(r.bottom+6+h>innerHeight-8)pop.style.top=Math.max(8,r.top-6-h)+"px"},true);
addEventListener("scroll",()=>document.querySelectorAll("details.more[open]").forEach(d=>d.open=false),{passive:true});
/* Status im Browser-Tab: Punkt am Symbol und „⚠ 1 Störung“ im Titel */
let FAV=null,FAVK="";
async function tabStatus(){if(!S)return;const ps=[...(S.raw||[]),...(S.system||[])];
 const bad=ps.filter(p=>!["Available","Printing"].includes(p.status)),hard=bad.filter(p=>["Unreachable","Disabled","Error"].includes(p.status));
 const lvl=hard.length?"bad":bad.length||S.queue.length?"warn":"ok",n=bad.length;
 const base=T("LinPrint – Druckerverwaltung");
 document.title=n?`⚠ ${n} ${T(n===1?"Störung":"Störungen")} – ${base}`:S.queue.length?`⚠ ${S.queue.length} ${T("wartend")} – ${base}`:base;
 if(FAVK===lvl)return;FAVK=lvl;
 try{if(FAV===null)FAV=await (await fetch("/favicon.svg")).text()}catch(e){FAV=""}
 let link=document.querySelector("link[rel=icon]");if(!link){link=document.createElement("link");link.rel="icon";document.head.appendChild(link)}
 if(lvl==="ok"||!FAV){link.href="/favicon.svg";return}
 const vb=(FAV.match(/viewBox="([^"]+)"/)||[,"0 0 64 64"])[1].split(/\s+/).map(Number),w=vb[2]||64,h=vb[3]||64,r=w*.21;
 const dot=`<circle cx="${vb[0]+w-r}" cy="${vb[1]+h-r}" r="${r}" fill="${lvl==="bad"?"#dc2626":"#f59e0b"}" stroke="#fff" stroke-width="${w*.05}"/>`;
 link.href="data:image/svg+xml,"+encodeURIComponent(FAV.replace(/<\/svg>\s*$/,dot+"</svg>"))}
const THEMES={gray:["gray","Darstellung: Grau"],dark:["moon","Darstellung: Dunkel"],light:["sun","Darstellung: Hell"],auto:["auto","Darstellung: Automatisch"]};
const THEME_NAMES={gray:"Grau",dark:"Dunkel",light:"Hell",auto:"Automatisch (System)"};
function showTheme(){const c=document.documentElement.dataset.theme||"gray";   /* Auswahlliste wie bei der Sprache */
 $("b-theme").innerHTML=Object.keys(THEMES).map(k=>`<option value="${k}"${k===c?" selected":""}>${esc(T(THEME_NAMES[k]))}</option>`).join("")}
function setTheme(n){if(!THEMES[n])return;document.documentElement.dataset.theme=n;try{localStorage.setItem("lp-theme",n)}catch(e){}showTheme()}
function cycleTheme(){const k=Object.keys(THEMES),c=document.documentElement.dataset.theme||"gray",n=k[(k.indexOf(c)+1)%k.length];
 document.documentElement.dataset.theme=n;try{localStorage.setItem("lp-theme",n)}catch(e){}showTheme()}
const fmtLen=cm=>cm==null?"–":cm>=100000?(cm/100000).toFixed(2)+" km":(cm/100).toFixed(1)+" m";
const ago=s=>s>=60?Math.floor(s/60)+" Min":s+" s";
const allNames=()=>[...S.raw,...S.system].map(p=>p.name);
const opts=(sel,none)=>`<option value="">${none}</option>`+allNames().map(n=>`<option ${n===sel?"selected":""}>${esc(n)}</option>`).join("");
const t=(k,d)=>L[k]||d;
// ---- Übersetzung: jeder sichtbare Text wird beim Einfügen übersetzt (auch Dialoge, Meldungen, Druckerstatus) ----
let TR={},TRP=[],LANG="de";const SKIP=new Set(["SCRIPT","STYLE","PRE","CODE","TEXTAREA"]);
const norm=x=>x.replace(/\s+/g," ");
function setTR(strings){TR={};TRP=[];for(const k in (strings||{})){const n=norm(k);TR[n]=strings[k];
 if(n.includes("{0}"))TRP.push([new RegExp("^"+n.replace(/[.*+?^${}()|[\]\\]/g,"\\$&").replace(/\\\{(\d)\\\}/g,"(.+?)")+"$"),strings[k]])}
 TRP.sort((a,b)=>b[0].source.length-a[0].source.length)}
function tr1(k,d){if(TR[k]!=null)return TR[k];if(d>3)return null;
 for(const [re,v] of TRP){const m=k.match(re);if(m)return v.replace(/\{(\d)\}/g,(_,i)=>{const x=m[+i+1],y=tr1(x,d+1);return y==null?x:y})}
 for(const sep of [" · "," – ",", "]){if(k.includes(sep)){const ps=k.split(sep),tp=ps.map(p=>tr1(p,d+1));if(tp.some(x=>x!=null))return ps.map((p,i)=>tp[i]==null?p:tp[i]).join(sep)}}
 return null}
function T(s){if(LANG==="de"||!s)return s;const m=String(s).match(/^(\s*)([\s\S]*?)(\s*)$/),k=norm(m[2]);if(!k)return s;const r=tr1(k,0);return r==null?s:m[1]+r+m[3]}
function trNode(n){if(n.parentElement&&SKIP.has(n.parentElement.tagName))return;const v=T(n.nodeValue);if(v!==n.nodeValue)n.nodeValue=v}
function trTree(r){if(LANG==="de"||!r)return;if(r.nodeType===3)return trNode(r);if(r.nodeType!==1||SKIP.has(r.tagName))return;
 const w=document.createTreeWalker(r,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode())trNode(n);
 for(const e of [r,...r.querySelectorAll("[placeholder],[title]")])for(const a of ["placeholder","title"]){const v=e.getAttribute&&e.getAttribute(a);if(v){const x=T(v);if(x!==v)e.setAttribute(a,x)}}}
function labelTables(root){(root.querySelectorAll?[...(root.tagName==="TABLE"?[root]:[]),...root.querySelectorAll("table")]:[]).forEach(tb=>{
 const hs=[...tb.querySelectorAll("tr:first-child th")].map(h=>T(h.textContent.trim()));if(!hs.length)return;
 tb.querySelectorAll("tr").forEach(r=>[...r.children].forEach((c,i)=>{if(c.tagName==="TD"&&c.dataset.label!==(hs[i]||""))c.dataset.label=hs[i]||""}))})}
new MutationObserver(ms=>{for(const m of ms)m.addedNodes.forEach(n=>{if(n.nodeType===1)labelTables(n)})})
 .observe(document.documentElement,{childList:true,subtree:true});
new MutationObserver(ms=>{if(LANG==="de")return;for(const m of ms){if(m.type==="characterData")trNode(m.target);
 else if(m.type==="attributes"){const v=m.target.getAttribute(m.attributeName),x=T(v);if(v&&x!==v)m.target.setAttribute(m.attributeName,x)}
 else m.addedNodes.forEach(trTree)}})
 .observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:["placeholder","title"]});
const _confirm=window.confirm.bind(window);window.confirm=m=>_confirm(T(m));
function setLang(l){document.cookie=`linprint_lang=${l};path=/;max-age=31536000;SameSite=Strict${location.protocol==="https:"?";Secure":""}`;location.reload()}
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const J=v=>esc(JSON.stringify(v));
function toast(msg,ok=true){const e=$("toast");e.textContent=msg;e.style.background=ok==="warn"?"#9a6700":ok?"#1a7f37":"#cf222e";e.style.display="block";clearTimeout(e._t);e._t=setTimeout(()=>e.style.display="none",ok===true?4000:9000)}
/* Meldung nach einem Druck: grün = gedruckt, gelb = wartet, rot = Fehler (Punkt 21/25) */
function jobToast(j){if(!j)return toast(T("Gesendet"));const lab=j.unit==="pages"||j.type==="pdf"&&!(S.raw||[]).some(p=>p.name===j.printer)?T("Dokument gedruckt"):T("Etikett gedruckt");
 if(j.status==="queued")return toast(T("Drucker nicht erreichbar – Auftrag wartet in der Warteschlange")+" ("+j.printer+")","warn");
 if(j.status==="error")return toast(T("Druck fehlgeschlagen")+" – "+(j.message||j.printer),false);
 toast("✓ "+lab+" – "+j.printer)}
async function api(p,b){const r=await fetch(p,b?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}:{});
 if(r.status===401){location="/login";throw new Error("Bitte anmelden")}
 const j=await r.json().catch(()=>({}));if(!r.ok||j.ok===false)throw new Error(j.error||r.statusText);return j}
function applyLang(){document.querySelectorAll("[data-t]").forEach(e=>{if(!e.dataset.orig)e.dataset.orig=e.textContent;e.textContent=t(e.dataset.t,e.dataset.orig)})}
function defBtns(n){return `<button onclick='setDef("label",${J(n)})'>Als Standard für Etiketten</button>
 <button onclick='setDef("document",${J(n)})'>Als Standard für Dokumente</button>`}
async function setDef(k,n){if(await cfChange("Standarddrucker",[[k==="label"?"Standard Etikett":"Standard Dokument",S.defaults[k]||"",n]]))act(()=>api("/ui/api/defaults",{[k]:n}),"Gespeichert")}
function tags(n){const d=S.defaults;return (n===d.label?`<span class="badge on">Standard Etikett</span>`:"")+(n===d.document?`<span class="badge on">Standard Dokument</span>`:"")}
/* Link zur Weboberfläche des Druckers (LinPrint erkennt https/Port selbst, siehe printer_web_url) */
function webLink(name){const o=(S&&S.overview||[]).find(x=>x.name===name);return o&&o.web?`<div class="small"><a href="${esc(o.web)}" target="_blank" rel="noopener" style="color:var(--acc)" title="${esc(T("Viele Drucker nutzen ein eigenes Zertifikat – eine Warnung im Browser beim ersten Öffnen ist normal."))}">${esc(T("Druckeroberfläche"))} ↗</a></div>`:""}
function rawRow(p){const n=J(p.name);const where=p.conn==="usb"?`USB ${esc(p.device)}`:`${esc(p.ip)}:${esc(p.port)}`;
 return `<tr><td><b>${esc(p.name)}</b>${tags(p.name)}<div class="small">${esc(p.model||"")}</div></td><td>${where}<div class="small">${p.language==="zpl"?"ZPL":"unverändert"} · ${esc(p.dpi)} dpi</div>${webLink(p.name)}</td>
 <td class="st ${esc(p.status)}">${esc(p.status_text)}</td><td class="act">${p.language==="zpl"?`<button class="pri" onclick='openZebra(${n})'>Verwalten</button>`:""}
 <button onclick='testPrint(${n},"zpl")'>Testetikett</button>
 ${more(defBtns(p.name)+`<hr><button class="del" onclick='delPrinter(${n},"raw")'>Entfernen</button>`)}</td></tr>`}
/* Büro-/Dokumentdrucker: Schalter, Installation aus dem Browser, Liste */
let CUPSP=null;
function sysRender(){const e=$("sys");if(!e||!S)return;
 if(CUPSP){e.innerHTML=cupsProgHTML(CUPSP);return}
 if(S.cups&&S.cups_enabled){e.innerHTML=`<div class="btns" style="margin-bottom:10px"><button class="pri" onclick='openAdd({suggest:"cups"})'>${esc(T("Büro-/Dokumentdrucker hinzufügen…"))}</button>
   <button onclick="pgShow('search-card',true)">${esc(T("Im Netz suchen"))}</button></div>`+(S.system.length?table(S.system,sysRow,["Drucker","Geräte-URI","Status"]):`<p class="empty">${esc(T("Noch kein Büro-/Dokumentdrucker. HP und Brother werden bei der Suche als Vorschlag angezeigt."))}</p>`);return}
 if(S.cups){e.innerHTML=`<p class="hint">${esc(T("Büro-/Dokumentdrucker sind ausgeschaltet – LinPrint druckt nur auf Etikettendrucker. CUPS ist installiert."))}</p>
   <div class="btns"><button class="pri" onclick="cupsSwitch(true)">${esc(T("Einschalten…"))}</button></div>`;return}
 e.innerHTML=`<p class="hint">${esc(T("Für HP-, Brother- und andere A4-Drucker braucht LinPrint CUPS. Ohne CUPS bleibt LinPrint schlanker – für reine Etikettendrucker ist es nicht nötig."))}</p>
  <div class="btns"><button class="pri" onclick="cupsInstall()">${esc(T("CUPS installieren…"))}</button></div>`}
function cupsSwitch(on){cfAsk("Änderung bestätigen",`<table><tr><td>${esc(T("Büro-/Dokumentdrucker (CUPS)"))}</td><td class="o">${esc(T(on?"Aus":"Ein"))}</td><td class="a">→</td><td class="n${on?"":" off"}">${esc(T(on?"Ein":"Aus"))}</td></tr></table>`,"Bestätigen",!on,true)
 .then(o=>o&&api("/ui/api/features",{changes:{cups:on}}).then(()=>{toast(T("Übernommen"));load()}).catch(x=>toast(x.message,false)))}
function cupsInstall(){cfAsk("CUPS installieren",`<p>${esc(T("Folgende Pakete werden aus den offiziellen Paketquellen installiert:"))}</p><p><code>${(S.cups_packages||[]).map(esc).join(" ")}</code></p>
 <div class="hint">${esc(T("Etwa 100–200 MB, je nach Internet 3–15 Minuten. Die Installation läuft im Hintergrund weiter – auch wenn Sie diese Seite schliessen. Drucken auf Etikettendrucker geht währenddessen weiter. Am Ende startet LinPrint kurz neu."))}</div>`,"Installieren",false,true)
 .then(async o=>{if(!o)return;try{const r=await api("/ui/api/cups/install",{});if(r.installed){toast(T("CUPS ist bereits installiert"));return load()}CUPSP={pct:2,step:T("Wird vorbereitet"),running:true};sysRender();cupsPoll()}catch(x){toast(x.message,false)}})}
function cupsProgHTML(u){return `<div class="updprog${u.error?" bad":u.pct>=100?" ok":""}"><div class="up-h"><b>${esc(u.error?T("Installation fehlgeschlagen"):T(u.step))}</b><span>${u.pct} %</span></div>
 <div class="up-bar"><div style="width:${u.pct}%"></div></div><div class="up-s small">${u.error?`<pre style="white-space:pre-wrap">${esc(u.error)}</pre>${esc(T("Auf dem Gerät erneut versuchen:"))} <code>sudo linprint cups on</code>`:
 esc(T("Läuft im Hintergrund weiter – Sie können diese Seite schliessen."))}</div></div>`}
async function cupsPoll(){let u=null;try{u=await api("/ui/api/cups/install")}catch(x){}
 if(u){CUPSP=u;sysRender();if(u.error){CUPSP=null;$("sys").innerHTML=cupsProgHTML(u);return}
  if(u.installed&&!u.running){CUPSP={...u,pct:100,step:T("Fertig – LinPrint startet kurz neu")};sysRender();setTimeout(()=>{CUPSP=null;load()},6000);return}}
 setTimeout(cupsPoll,1500)}
function sysRow(p){const n=J(p.name);return `<tr><td><b>${esc(p.name)}</b>${tags(p.name)}</td><td class="small">${esc(p.uri)}${webLink(p.name)}</td><td class="st ${esc(p.status)}">${esc(p.status_text)}</td>
 <td class="act"><button onclick='testPrint(${n},"pdf")'>Testseite</button> ${more(defBtns(p.name)+`<hr><button class="del" onclick='delPrinter(${n},"system")'>Entfernen</button>`)}</td></tr>`}
function table(list,row,head){return `<div class="tw"><table><tr>${head.map(h=>`<th>${h}</th>`).join("")}<th></th></tr>${list.map(row).join("")}</table></div>`}
/* Abmeldung bei Inaktivität: nur Klicks/Eingaben zählen, automatische Aktualisierung nicht */
let IDLE_END=0,lastPing=0;
function idleSet(s){if(s==null){IDLE_END=0;return}IDLE_END=Date.now()+s*1000}
async function stayActive(){lastPing=Date.now();try{const r=await fetch("/ui/api/ping",{headers:{"X-LP-Active":"1"}});
 if(r.status===401){location="/login?idle=1";return}idleSet((await r.json()).idle_left)}catch(e){}}
["click","keydown","input"].forEach(ev=>addEventListener(ev,e=>{if(e.target&&e.target.id==="idle-stay")return;if(IDLE_END&&Date.now()-lastPing>20000)stayActive()},{capture:true,passive:true}));
setInterval(()=>{if(!IDLE_END)return;const left=Math.round((IDLE_END-Date.now())/1000),w=$("idle-warn");
 if(left<=0){location="/login?idle=1";return}
 if(left<=60){w.hidden=false;$("idle-sec").textContent=left}else w.hidden=true},1000);
async function load(){S=await api("/ui/api/state");idleSet(S.idle_left);L=Object.assign({},S.i18n||{});showMode();try{renderOv()}catch(e){}
 if(!$("b-lang").options.length)$("b-lang").innerHTML=Object.entries(S.langs).map(([k,v])=>`<option value="${k}" title="${v}">${k.toUpperCase()}</option>`).join("");
 $("b-lang").value=S.lang;
 if(LANG!==S.lang){LANG=S.lang;setTR(L.strings);document.documentElement.lang=LANG;
  trTree(document.body);document.title=T("LinPrint – Druckerverwaltung")}
 applyLang();
 $("u-name").textContent=S.login?S.user:T("Menü");$("b-acc").style.display=$("b-out").style.display=S.login?"":"none";
 tabStatus();catInfo();$("ver").textContent="v"+S.version;if(typeof ui202==="function")ui202();
 const sv=S.service,on=sv.active==="active";$("svc-chip").textContent=on?"Dienst aktiv":(sv.active==="unbekannt"?"Dienst ohne Autostart":"Dienst: "+sv.active);$("svc-chip").title=sv.active==="unbekannt"?"LinPrint läuft, aber nicht als systemd-Dienst – Autostart einrichten: sudo linprint service install":"";$("svc-chip").className="chip "+(on?"ok":(sv.active==="unbekannt"?"":"bad"));
 const qn=S.queue.length;$("q-chip").style.display=$("q-card").style.display=qn?"":"none";$("q-chip").textContent=qn+" wartend";$("q-count").textContent=qn;
 $("q-hint").textContent=`Drucker nicht erreichbar – LinPrint sendet automatisch erneut. Aufträge älter als ${S.queue_max} Min. werden verworfen. Inhalte liegen nur im Arbeitsspeicher.`;
 $("queue").innerHTML=qn?table(S.queue,i=>`<tr><td>${esc(i.created.slice(11))}<div class="small">vor ${ago(i.age)}</div></td><td><b>${esc(i.printer)}</b><div class="small">${esc(i.type)} · ${i.copies}× ${i.station?"· "+esc(i.station):""}</div></td>
  <td class="small">${i.attempts} Versuch(e)<br>${esc(i.error)}</td><td class="act"><button onclick='qAct({action:"retry",id:${J(i.id)}})'>Jetzt senden</button>
  <select onchange='if(this.value)qAct({action:"redirect",id:${J(i.id)},printer:this.value})'>${opts("","Umleiten an…")}</select>
  <button class="del" onclick='qAct({action:"delete",id:${J(i.id)}})'>Löschen</button></td></tr>`,["Seit","Drucker","Fehler"]):"";
 const u=S.update;$("upd-chip").style.display=u.available?"":"none";if(u.available)$("upd-chip").textContent="Update "+u.latest+" verfügbar";
 $("my-ip").textContent=S.my_ip;swSet("fallback",!!S.unknown_fallback);
 $("stations").innerHTML=S.stations.length?table(S.stations,s=>`<tr><td><b>${esc(s.name)}</b></td><td><code>${esc(s.match)}</code></td><td>${esc(s.label||"–")}</td><td>${esc(s.document||"–")}</td>
  <td>${s.override?'<span class="badge lab">immer</span>':'<span class="small">wenn nichts angegeben</span>'}</td>
  <td class="act"><button onclick='openStation(${J(s)})'>Bearbeiten</button><button class="del" onclick='cfAsk("Arbeitsplatz entfernen",${J(s.name)},"Entfernen",true).then(o=>o&&act(()=>api("/ui/api/stations/delete",{name:${J(s.name)}}),"Entfernt"))'>Entfernen</button></td></tr>`,
  ["Arbeitsplatz","Adresse","Etikett","Dokument","Regel"]):`<p class="empty">Noch keine Arbeitsplätze – alle PCs drucken auf die Standarddrucker.</p>`;
 $("clients").innerHTML=S.clients.length?table(S.clients,c=>`<tr><td><code>${esc(c.ip)}</code>${c.ip===S.my_ip?' <span class="badge">dieser PC</span>':""}</td><td class="small">${esc(c.last.replace("T"," "))} · ${c.count} Anfragen</td>
  <td>${c.station?`<span class="badge on">${esc(c.station)}</span>`:'<span class="badge warn">nicht zugeordnet</span>'}</td>
  <td class="act">${c.station?"":`<button onclick='openStation({match:${J(c.ip)}})'>Zuordnen…</button>`}</td></tr>`,["PC (IP)","Zuletzt","Arbeitsplatz"]):`<p class="empty">Seit dem Start hat noch kein PC gedruckt.</p>`;
 $("raw").innerHTML=S.raw.length?table(S.raw,rawRow,["Drucker","Verbindung","Status"]):`<p class="empty">Noch kein Drucker eingerichtet – unten „Suchen“ klicken.</p>`;
 sysRender();
 if(!$("s-net").value)$("s-net").placeholder="automatisch: "+(S.subnets.join(", ")||"–");
 const all=[...S.raw,...S.system].map(p=>p.name);
 for(const [id,k] of [["d-doc","document"],["d-label","label"]]){const s=$(id);
  s.innerHTML=`<option value="">– keiner –</option>`+all.map(n=>`<option ${n===S.defaults[k]?"selected":""}>${esc(n)}</option>`).join("");
  if(S.defaults[k]&&!all.includes(S.defaults[k]))s.innerHTML+=`<option selected>${esc(S.defaults[k])}</option>`}
 const n=S.net,yn=v=>v?"ja":"nein";const host=location.hostname;
 $("svc").innerHTML=`<span>Gerät</span><span>${esc(S.hostname)}${S.pi?" (Raspberry Pi)":""}</span>
 <span>Autostart</span><span>${sv.enabled==="enabled"?"aktiv":"nicht eingerichtet"}</span>
 <span>API-Adresse</span><span>${apiAddr(n,host)}</span>
 <span>Heute gedruckt</span><span>${S.today} ${T("Etiketten")}${S.today_pages?` · ${S.today_pages} ${T("Seiten")}`:""}</span>
 <span>Speicher</span><span>${esc(S.storage)}</span>
 <span>PDF→ZPL / SVG</span><span>${yn(S.zplconv)} / ${yn(S.svg)}</span>
 <span>Mitschnitt</span><span>${capText()}</span>
 <span>Neustart</span><span class="btns rs-btns"><button onclick="restartAsk('service')">${ic("refresh")} ${esc(T("LinPrint neu starten…"))}</button>
  <button class="del" onclick="restartAsk('device')">${ic("pulse")} ${esc(T("Raspberry Pi neu starten…"))}</button>
  <span class="small">${esc(T("LinPrint = nur der Druckdienst (wenige Sekunden) · Raspberry Pi = ganzes Gerät (ca. 1 Minute)"))}</span></span>`;
 const RP=S.reprint||{};
 renderSimple();renderBrand();renderPraxis();tkFill();netzBanner();clockCheck();
 const STX={ok:"gedruckt",queued:"wartet",error:"Fehler",expired:"verworfen",deleted:"gelöscht",pending:"läuft"};
 $("jobs").innerHTML=S.jobs.length?table(S.jobs,j=>`<tr><td>${esc(j.time.replace("T"," "))}</td><td>${esc(j.type)}</td><td>${esc(j.printer)}${j.route?`<div class="small">${esc(j.route)}</div>`:""}</td>
  <td>${esc(j.source)}${j.client?`<div class="small">${esc(j.client)}</div>`:""}</td>
  <td class="st ${j.status==="queued"||j.warning?"warn":j.status==="ok"?"ok":"error"}">${j.warning?"gesendet ("+esc(j.warning)+")":esc(STX[j.status]||j.status)}</td><td class="small">${esc(j.message)}</td>
  <td class="act">${RP[j.id]?`${["pdf","svg"].includes(j.type)?`<button onclick='previewJob(${J(j.id)})'>Vorschau</button>`:""}
   <select onchange='if(this.value)reprint(${J(j.id)},this.value);this.value=""'><option value="">Erneut drucken…</option><option value="${esc(j.printer)}">auf ${esc(j.printer)}</option>${allNames().filter(n=>n!==j.printer).map(n=>`<option>${esc(n)}</option>`).join("")}</select>`:""}</td></tr>`,
  ["Zeit","Typ","Drucker","Quelle","Status","Info"]):`<p class="empty">Noch keine Aufträge.</p>`;
 const lbl=[...S.raw,...S.system].map(p=>p.name),pv=$("pv-printer"),cur=pv.value||S.defaults.label;
 pv.innerHTML=lbl.map(n=>`<option ${n===cur?"selected":""}>${esc(n)}</option>`).join("");
 if(document.activeElement!==$("sec-allow"))$("sec-allow").value=S.api_allow||"";
 $("sec-allow-hint").innerHTML=S.api_allow?`Andere Geräte erhalten „403“. Die Weboberfläche ist davon nicht betroffen.`:`Derzeit darf jedes Gerät im Netz drucken.${S.api_key?" (API-Token aktiv)":""} Empfohlen: Praxisnetz eintragen, z.B. <code>${esc((S.subnets[0]||"192.168.1.0/24"))}</code>.`;
 swSet("sec-https",S.net.http_enabled!=="true");swSet("sec-check",!!S.status_check);swSet("sec-hold",!!S.hold_on_problem);
 if(document.activeElement!==$("sec-rp"))$("sec-rp").value=S.reprint_minutes;
 for(const k of ["webhook_url","email_to","email_from","smtp_host","smtp_port","smtp_user","after_minutes"]){const e=$("al-"+k);if(document.activeElement!==e&&!e.dataset.dirty)e.value=S.alerts[k]||""}
 $("al-on_start").checked=S.alerts.on_start==="true";$("al-smtp_password").placeholder=S.alerts.smtp_password_set?"(gespeichert – leer lassen)":"";
 $("al-last").innerHTML=S.alerts.last.length?`<h4>Zuletzt gesendet</h4>`+S.alerts.last.map(a=>`<div class="small">${esc(a.time.replace("T"," "))} · ${esc(a.title)} ${a.error?`<span style="color:var(--bad)">– ${esc(a.error)}</span>`:"✓"}</div>`).join(""):""}
// ---- Einfache Ansicht ----
// Ansichtswahl: ein Drucker → einfach, mehrere → erweitert. Eine Umschaltung von Hand gilt, bis sich das ändert
// (z.B. ein zweiter Drucker dazukommt).
function autoMode(){const n=S?S.raw.length:0,dv=(S&&S.default_view)||"auto";return dv==="advanced"?dv:(n<=1?"simple":"advanced")}  // "simple" (Standard bis 1.7) = auto
function getMode(){let m="",at="";try{m=localStorage.getItem("lp-mode")||"";at=localStorage.getItem("lp-mode-n")||""}catch(e){}
 const many=S&&S.raw.length>1;if(m&&at!==""&&(at==="many")!==!!many)m="";return m||autoMode()}
function showMode(){const simple=getMode()==="simple";document.body.classList.toggle("simple",simple);
 $("b-mode").querySelectorAll("button").forEach(b=>{const on=(b.dataset.m==="simple")===simple;b.classList.toggle("on",on);
  b.textContent=T(b.dataset.m==="simple"?"Vereinfacht":"Erweitert");b.title=T(on?"Aktive Ansicht":(b.dataset.m==="simple"?"Wechseln zur vereinfachten Ansicht":"Wechseln zur erweiterten Ansicht"))});
 if(typeof pgShow==="function")setTimeout(()=>pgShow(location.hash.slice(1)||"g0"),0)}
function toggleMode(){const n=getMode()==="simple"?"advanced":"simple";try{localStorage.setItem("lp-mode",n);localStorage.setItem("lp-mode-n",S&&S.raw.length>1?"many":"one")}catch(e){}showMode();if(n==="advanced"){loadStats().catch(()=>{});loadAudit().catch(()=>{});loadLogs()}}
function hintFor(p){const t=(p.status_text||"")+" "+(p.status||"");
 if(p.status==="Available")return["","Alles in Ordnung."];
 if(/Papier leer/.test(t))return["warn","Neue Rolle einlegen, Klappe schliessen."];
 if(/Druckkopf offen/.test(t))return["warn","Klappe des Druckers schliessen."];
 if(/Farbband leer/.test(t))return["warn","Neues Farbband einlegen."];
 if(/Pausiert/.test(t))return["warn","Der Drucker ist pausiert – „Fortsetzen“ drücken."];
 if(p.status==="Unreachable"||p.status==="Disabled")return["bad","Eingeschaltet? Kabel prüfen."];
 return["warn","Der Drucker meldet eine Störung – Klappe, Etikettenrolle und Farbband prüfen."]}
const STEPS={"Papier leer":["Klappe des Druckers öffnen.","Neue Etikettenrolle einlegen – Etiketten zeigen nach oben, unter den Führungen durch.","Klappe fest schliessen, bis sie einrastet.","Wenn die Etiketten danach versetzt sind: „Kalibrieren“ drücken."],
 "Druckkopf offen":["Klappe des Druckers fest schliessen, bis sie einrastet.","Wartende Etiketten druckt der Drucker danach selbst."],
 "Pausiert":["Unten auf „Fortsetzen“ drücken – oder die Taste am Drucker einmal drücken."],
 "Unreachable":["Ist der Drucker eingeschaltet (Licht an)?","Netzwerk- bzw. USB-Kabel am Drucker und an der Wand prüfen.","Drucker aus- und wieder einschalten, eine Minute warten.","Danach den Auftrag im Befundportal nochmals drucken."]};
function stepsFor(p){const t=(p.status_text||"")+" "+(p.status||"");for(const k in STEPS)if(t.includes(k))return STEPS[k];
 return p.status==="Disabled"?STEPS.Unreachable:p.status==="Available"?null:["Klappe, Etikettenrolle und Farbband prüfen.","Drucker aus- und wieder einschalten."]}
function renderSingle(){const p=S.raw[0],o=S.single,n=J(p.name),zpl=p.language==="zpl";const [cls0,h0]=hintFor(p);
 const cls=p.light?(p.light==="ok"?"":p.light):cls0,h=p.hint||h0;
 const big=p.status==="Available"?"Bereit":(p.status_text||"Störung"),st=stepsFor(p);
 const t=x=>x?new Date(x).toLocaleTimeString("de-CH",{hour:"2-digit",minute:"2-digit"}):"";
 const day=x=>{if(!x)return"";const d=new Date(x),now=new Date();return d.toDateString()===now.toDateString()?"heute":d.toLocaleDateString("de-CH")};
 const L=o.last,who=L?(L.station||(L.host||"").split(".")[0]||L.client||""):"";
 const q=S.queue.filter(x=>x.printer===p.name).length,mx=Math.max(1,...o.clients.map(c=>c.labels_period));
 const where=p.type==="usb"?"USB":`${esc(p.ip)}`;
 $("simple").innerHTML=`<div class="one">
 <div class="hero"><div class="lamp ${cls}" title="${esc(p.status_text)}"></div><div class="tx">
  <div class="nm">Etikettendrucker ${esc(p.name)}</div><div class="big st ${esc(p.status)} lt-${cls||"ok"}">${esc(big)}</div><p class="hint">${esc(h)}</p>
  <div class="meta">${esc(p.model||"Zebra")} · ${where}${o.web?` · <a href="${esc(o.web)}" target="_blank" rel="noopener">Website des Druckers</a>`:""}</div></div></div>
 ${st?`<div class="alert ${cls==="bad"?"bad":""}" style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">${(typeof ILLU!=="undefined"&&ILLU[p.illu])?`<span class="illu-s">${ILLU[p.illu]}</span>`:""}<div style="flex:1;min-width:220px"><b>So beheben Sie das:</b><ol class="steps">${st.map(s=>`<li>${esc(s)}</li>`).join("")}</ol></div></div>`:""}
 <div class="bigbtns"><button class="pri" onclick='testPrint(${n},"${zpl?"zpl":"pdf"}")'>Testetikett drucken</button>
  ${zpl?`<button onclick='simpleAct(${n},"calibrate")'>Kalibrieren</button>`:""}
  ${zpl&&/Pausiert/.test(p.status_text||"")?`<button onclick='simpleAct(${n},"resume")'>Fortsetzen</button>`:""}
  ${S.jobs.find(j=>j.printer===p.name&&(S.reprint||{})[j.id]!=null)?`<button onclick='reprintLast(${n})'>Letztes Etikett nochmals</button>`:""}
  <button class="del ghost" onclick='delPrinter(${n},"raw")'>${esc(T("Drucker entfernen"))}</button></div>
 <div class="kpis"><div class="kpi"><div class="l">Heute gedruckt</div><div class="v">${o.today}</div><div class="s">Etiketten auf ${esc(p.name)} · 7 Tage: ${o.week}</div></div>
  <div class="kpi"><div class="l">Letzter Druck</div><div class="v">${L?t(L.time):"–"}</div><div class="s">${L?esc(day(L.time)+(who?" · "+who:"")):esc(T("noch keiner auf {0}").replace("{0}",p.name))}</div></div>
  <div class="kpi"><div class="l">Warteschlange</div><div class="v">${q?q+" warten":"leer"}</div><div class="s">${q?"werden automatisch gedruckt":"alles gedruckt"}</div></div></div>
 ${o.clients.length?`<div><h4>Wer druckt heute</h4><div class="who" style="margin-top:8px">${o.clients.map(c=>{const nm=c.station||(c.host||"").split(".")[0]||c.ip||c.key;
   return `<div><span>${esc(nm)}<span class="small"> ${esc(c.ip&&c.ip!==nm?c.ip:"")}</span></span><i style="width:${Math.max(3,100*c.labels_period/mx)}%"></i><b>${c.labels_period}</b></div>`}).join("")}</div></div>`:""}
 ${S.system.length?`<p class="meta">Dokumentdrucker: ${S.system.map(x=>esc(x.name)+" ("+esc(x.status_text)+")").join(", ")}</p>`:""}
 </div>`}
/* Übersicht: Kachel pro Drucker mit IP, Druckeroberfläche und kleiner Statistik */
function renderOv(){const box=$("ov");if(!box||!S)return;const cs=S.overview||[];
 if(!cs.length){box.innerHTML=`<p class="empty">${esc(T("Noch kein Drucker eingerichtet."))} <a href="#search-card" onclick="pgShow('search-card',true);return false">${esc(T("Drucker suchen"))}</a></p>`;return}
 box.innerHTML=cs.map(c=>{const ok=["Available","Printing"].includes(c.status),pg=c.unit==="pages",mx=Math.max(...(c.series||[0]),1);
  const d=c.yesterday?Math.round(100*(c.today-c.yesterday)/c.yesterday):null,last=c.last?String(c.last).slice(11,16)||String(c.last):"–";
  const link=c.web?`<a href="${esc(c.web)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" title="${esc(T("Viele Drucker nutzen ein eigenes Zertifikat – eine Warnung im Browser beim ersten Öffnen ist normal."))}">${esc(T("Druckeroberfläche"))} ↗</a>`:(c.conn==="usb"?"":`<span class="small">${esc(T("keine Weboberfläche"))}</span>`);
  return `<div class="pt ${ok?"":"bad"}" onclick="pgShow('${c.type==="system"?"sys-card":"raw-card"}',true)"><div class="t"><b>${esc(c.name)}</b><span class="tag">${esc(T(c.type==="system"?"Büro · CUPS":"Etikett"))}</span>
   <span class="st ${ok?"ok":"bad"}">● ${esc(c.status_text||c.status)}</span></div>
   <div class="ip">${esc(c.conn==="usb"?"USB":c.host||"–")}${c.model?" · "+esc(c.model):""} ${link}</div>
   <div class="kp"><div><b>${c.today}</b><span>${esc(T(pg?"Seiten heute":"heute"))}</span></div><div><b>${d===null?"–":(d>0?"+":"")+d+"%"}</b><span>${esc(T("zu gestern"))}</span></div>
   <div><b>${esc(last)}</b><span>${esc(T("letzter Druck"))}</span></div><div><b class="${c.errors?"bad":""}">${c.errors}</b><span>${esc(T("Fehler heute"))}</span></div></div>
   <div class="spark">${(c.series||[]).map(v=>`<i class="${v?"":"z"}" style="height:${v?Math.max(8,100*v/mx):4}%" title="${v}"></i>`).join("")}</div></div>`}).join("")}
const reprintLast=n=>{const j=S.jobs.find(j=>j.printer===n&&(S.reprint||{})[j.id]!=null);if(j)reprint(j.id,n)};
function renderSetup(){const p=S.raw[0],box=$("simple-setup");box.style.display=S.raw.length<=1?"":"none";if(S.raw.length>1)return;
 const b=(t,s,f,i)=>`<button onclick="${f}">${ic(i||"more")}<span class="tx"><b>${t}</b><span>${s}</span></span></button>`;
 $("setup-btns").innerHTML=(p?[
  p.language==="zpl"?b("Druckqualität &amp; Etiketten","Druckdichte, Geschwindigkeit, Etikettenart",`openZebra(${esc(JSON.stringify(p.name))})`,"tag"):"",
  b("Drucker ersetzen","Neuen oder anderen Drucker suchen","simpleSearch()","swap"),
  b("Drucker-Adresse ändern","Neue IP, z.B. nach Wechsel des Netzwerks","changeAddr()","pin"),
 ]:[b("Drucker suchen","Netzwerk und USB durchsuchen","simpleSearch()","search"),b("Manuell hinzufügen","IP-Adresse des Druckers eingeben","openAdd({suggest:'raw'})","printer")]).join("")+
  b("Passwort ändern","Anmeldung an dieser Seite","openAccount()","key")+
  b("Sicherung herunterladen","Für den Austausch des Geräts","backup()","save")+
  b(S.update&&S.update.available?"Update auf "+esc(S.update.latest):"Updates","Neue Version installieren","openUpdate()","refresh")}
function changeAddr(){const p=S.raw[0];openAdd({suggest:"raw",label:true,ip:p.ip,suggested_name:p.name,raw_port:+p.port||9100,device:p.device||""});
 $("dlg-title").textContent="Drucker-Adresse ändern: "+p.name}
function simpleSearch(){$("simple-search").innerHTML='<p class="hint" style="margin-top:14px">Suche läuft – Netzwerk und USB …</p>';startSearch()}
function renderSimpleSearch(){const box=$("simple-search");if(!box||!document.body.classList.contains("simple")||!D||(!D.running&&!D.finished))return;
 const z=(D.results||[]).filter(d=>d.label||d.raw_port);
 box.innerHTML=`<h4 style="margin-top:16px">${D.running?"Suche läuft …":z.length+" Etikettendrucker gefunden"}</h4>`+(z.length?`<div class="setup">${z.map(d=>{const i=RES.indexOf(d);
  return d.configured?`<button disabled>${ic("printer")}<span class="tx"><b>${esc(d.title)}</b><span>${esc(d.ip||d.device||"")} · bereits eingerichtet</span></span></button>`
   :`<button onclick="openAdd(RES[${i}])">${ic("printer")}<span class="tx"><b>${esc(d.title)}</b><span>${esc(d.ip||d.device||"")} · übernehmen…</span></span></button>`}).join("")}</div>`
  :(D.running?"":'<p class="hint">Kein Etikettendrucker gefunden. Ist er eingeschaltet und am Netzwerk/USB? Sonst „Manuell hinzufügen“.</p>'))}
function renderSimple(){$("simple-title").textContent=S.raw.length===1?"Mein Etikettendrucker":"Übersicht";renderSetup();
 const b=S.branding||{};$("st-link").style.display=b.status_page?"":"none";
 if(S.raw.length===1&&S.single){$("sum").innerHTML="";renderSingle();return renderRecent()}
 if(!S.raw.length&&!S.system.length){$("sum").innerHTML="";$("simple").innerHTML=`<div class="one"><div class="hero"><div class="lamp bad"></div><div class="tx"><div class="big bad">Noch kein Drucker</div>
  <p class="hint">Zebra-Drucker einschalten und mit dem Netzwerk oder per USB mit dem Pi verbinden, dann suchen.</p></div></div>
  <div class="bigbtns"><button class="pri" onclick="simpleSearch()">Drucker suchen</button><button onclick="openAdd({suggest:'raw'})">Manuell hinzufügen</button></div></div>`;return renderRecent()}
 const all=sortPs([...S.raw,...S.system].map(p=>({...p,kind:kindOf(p)}))),id=x=>x,sv=S.service.active;
 $("sum").innerHTML=sumHTML(all,S.queue.length,S.today,id,`<span>Dienst <b>${sv==="active"||sv==="unbekannt"?"aktiv":esc(sv)}</b></span>`);
 $("simple").innerHTML=`<div class="tiles" style="margin-top:12px">${all.map(p=>{const n=J(p.name),raw=p.type!=="system",zpl=p.language==="zpl";
  return tileHTML(p,id,`<button class="pri" onclick='testPrint(${n},"${raw?"zpl":"pdf"}")'>${raw?"Testetikett":"Testseite"}</button>
  ${zpl?`<button onclick='simpleAct(${n},"calibrate")'>Kalibrieren</button>`:""}
  ${zpl&&/Pausiert/.test(p.status_text||"")?`<button onclick='simpleAct(${n},"resume")'>Fortsetzen</button>`:""}
  <button class="del ghost" title="${esc(T("Drucker entfernen"))}" aria-label="${esc(T("Drucker entfernen"))}" onclick='delPrinter(${n},${J(p.type==="system"?"system":"raw")})'>${ic("trash")}</button>`)}).join("")}</div>`;
 renderRecent()}
const kindOf=p=>p.type==="usb"?"USB":p.type==="network"?"Netzwerk":"Büro (CUPS)";
const JST={ok:[ic("check"),"Gedruckt","ok"],error:[ic("x"),"Fehler","error"],queued:[ic("clock"),"Wartet","warn"],pending:[ic("clock"),"Wird gesendet","warn"]};
/* Fehlergrund in verständlichen Worten (Letzte Drucke) */
function whyText(j){const m=String(j.message||""),w=String(j.warning||""),x=(m+" "+w).toLowerCase();
 if(j.status==="ok"&&!w)return"";
 if(/papier|paper/.test(x))return T("Papier/Etiketten leer");if(/kopf offen|head open|klappe/.test(x))return T("Klappe offen");
 if(/farbband|ribbon/.test(x))return T("Farbband leer");if(/pausiert|paused/.test(x))return T("Drucker pausiert");
 if(/nicht erreichbar|timed out|timeout|refused|unreachable|no route|unterbrochen/.test(x))return T("Drucker nicht erreichbar – eingeschaltet? Kabel?");
 if(/ausgeschaltet \(funktionen/.test(x))return T("Büro-/Dokumentdrucker sind ausgeschaltet");
 if(/lp-fehler|cups/.test(x))return T("Büro-Drucker (CUPS) meldet einen Fehler");
 if(/nicht eingerichtet|unbekannt|unknown printer/.test(x))return T("Drucker ist nicht eingerichtet");
 if(/format|leeres dokument/.test(x))return T("Datei konnte nicht gelesen werden");
 if(j.status==="queued")return T("wartet, bis der Drucker wieder erreichbar ist");
 return (w||m).slice(0,90)}
function renderRecent(){const RP=S.reprint||{},jobs=(S.jobs||[]).filter(j=>JST[j.status]),mine=jobs.find(j=>j.status==="ok"&&RP[j.id]&&j.client===S.my_ip);
 $("recent").innerHTML=(mine?`<div class="mine"><button class="pri big-btn" onclick='reprint(${J(mine.id)})'>↻ Mein letztes Etikett nochmals drucken</button><span class="small">${esc(hhmm(mine.time))} · ${esc(mine.printer)}</span></div>`:"")
 +(jobs.length?`<div class="rscroll">`+table(jobs.slice(0,30),j=>{const [ic,tx,cl]=JST[j.status];return `<tr><td>${esc(hhmm(j.time))}</td><td>${esc(j.station||j.client||"–")}</td><td>${esc(j.printer)}</td>
  <td class="st ${cl}">${ic} <span>${tx}</span>${whyText(j)?`<div class="small why" title="${esc(j.message||"")}">${esc(whyText(j))}</div>`:""}</td><td class="act">${j.status==="ok"&&RP[j.id]?`<button onclick='reprint(${J(j.id)})'>Nochmals drucken</button>`:""}</td></tr>`},["Zeit","Arbeitsplatz","Drucker","Status"])+`</div>`
 :`<p class="empty">Noch keine Druckaufträge.</p>`)
 +`<p class="hint" style="margin-top:8px">${S.reprint_minutes?`Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte. „Nochmals drucken“ ist ${S.reprint_minutes} Minuten lang möglich.`:"Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte."}</p>`}
// ---- Praxis-Stammdaten ----
const PXF=["name","contact","address","phone","email","customer_no","glpi_entity","glpi_location"];
const PXD=[["name","Name","Dr. med. Anna Muster"],["specialty","Fachrichtung","Allgemeinmedizin"],["zsr","ZSR-Nr.","A123456"],["gln","GLN","7601000000000"],["sender","Einsender-Nr.","Labor"]];
let PXDOCS=null,PXDIRTY=false;
function renderPraxis(){const p=S.praxis;if(!p||PXDIRTY)return;
 PXF.forEach(k=>{const el=$("px-"+k);if(el&&document.activeElement!==el)el.value=p[k]||""});
 PXDOCS=p.doctors.map(d=>({...d}));pxDocs()}
function pxDocs(){const e=$("px-docs");if(!PXDOCS)return;
 e.innerHTML=PXDOCS.length?table(PXDOCS.map((d,i)=>({...d,i})),d=>`<tr>${PXD.map(([k,l,ph])=>`<td data-label="${l}"><input data-i="${d.i}" data-k="${k}" value="${esc(d[k]||"")}" placeholder="${ph}" maxlength="120"></td>`).join("")}
  <td class="act"><button class="del" title="Entfernen" onclick="pxDel(${d.i})">Entfernen</button></td></tr>`,PXD.map(x=>x[1])):
  '<p class="empty">Noch keine Ärztinnen/Ärzte erfasst.</p>'}
function pxAdd(){PXDIRTY=true;PXDOCS=PXDOCS||[];PXDOCS.push({name:"",specialty:"",zsr:"",gln:"",sender:""});pxDocs();
 const ins=$("px-docs").querySelectorAll('input[data-k="name"]');if(ins.length)ins[ins.length-1].focus()}
function pxDel(i){PXDIRTY=true;PXDOCS.splice(i,1);pxDocs()}
document.addEventListener("input",e=>{const t=e.target;if(t.closest&&t.closest("#px-card")){PXDIRTY=true;
 if(t.dataset.k)PXDOCS[+t.dataset.i][t.dataset.k]=t.value}});
async function savePraxis(){const body={doctors:(PXDOCS||[]).filter(d=>Object.values(d).some(v=>String(v).trim()))};
 PXF.forEach(k=>body[k]=$("px-"+k).value);const old=S.praxis||{};
 const rows=PXF.map(k=>[($("px-"+k).closest("label")||{}).firstChild?($("px-"+k).closest("label").firstChild.textContent||k):k,old[k]||"",body[k]||""]);
 rows.push(["Ärztinnen und Ärzte",(old.doctors||[]).length,body.doctors.length]);
 const docsChanged=JSON.stringify(old.doctors||[])!==JSON.stringify(body.doctors);if(docsChanged&&rows[rows.length-1][1]===rows[rows.length-1][2])rows[rows.length-1][2]+=" ("+T("geändert")+")";
 if(!await cfChange("Praxis-Stammdaten speichern",rows))return;
 try{const r=await api("/ui/api/praxis",body);PXDIRTY=false;S.praxis=r.praxis;renderPraxis();toast("Praxis-Stammdaten gespeichert")}
 catch(e){toast(e.message,false)}}
// ---- Personalisieren ----
let PZK="";
function renderBrand(){const b=S.branding||{};if(document.activeElement!==$("pz-name"))$("pz-name").value=b.site_name||"";
 swSet("pz-status",!!b.status_page);swSet("pz-act",!!b.status_actions);$("pz-act").disabled=!b.status_page;BRAND=b;$("pz-rm").style.display=b.logo?"":"none";
 const k=String(b.logo)+(b.site_name||"");if(k!==PZK){PZK=k;$("pz-prev").innerHTML=`<img src="/logo?t=${Date.now()}" alt="">`}
 const n=S.net||{},u=location.origin+"/status";
 $("pz-link").href=u;$("pz-link").textContent=u}
async function saveBrand(rm){const f=$("pz-file").files[0],body={site_name:$("pz-name").value},b=S.branding||{};
 if(!await cfChange(rm?"Eigenes Logo entfernen":"Logo & Name",[["Name der Praxis",b.site_name||"",body.site_name],["Logo",b.logo?"eigenes":"Standard",rm?"Standard":(f?f.name:(b.logo?"eigenes":"Standard"))]],"",!!rm))return;
 if(rm)body.remove_logo=true;
 else if(f){if(f.size>512*1024)return toast("Logo zu gross (max. 512 KB)",false);
  body.logo_data=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(String(r.result).split(",")[1]||"");r.onerror=no;r.readAsDataURL(f)})}
 try{await api("/ui/api/branding",body);toast("Gespeichert");setTimeout(()=>location.reload(),700)}catch(e){toast(e.message,false)}}
const brandSet=o=>act(()=>api("/ui/api/branding",o),"Gespeichert");
let BRAND={};
function swSet(id,on){const b=$(id);b.classList.toggle("is-on",on);b.setAttribute("aria-checked",on);b.querySelector(".lb").textContent=T(on?"Ein":"Aus")}
function brandAsk(k){const on=!BRAND[k],lab={status_page:"Statusseite ohne Login",status_actions:"Testetikett und „Fortsetzen“ ohne Login"}[k];
 cfAsk("Änderung bestätigen",`<table><tr><td>${esc(T(lab))}</td><td class="o">${esc(T(on?"Aus":"Ein"))}</td><td class="a">→</td><td class="n${on?"":" off"}">${esc(T(on?"Ein":"Aus"))}</td></tr></table>`,"Bestätigen",false,true)
 .then(o=>o&&brandSet({[k]:on}))}
function goSearch(){try{localStorage.setItem("lp-mode","advanced")}catch(e){}showMode();setTimeout(()=>{const el=$("search-card");if(el)el.scrollIntoView({behavior:"smooth"});startSearch()},200)}
const simpleAct=(n,a)=>act(async()=>{await api("/ui/api/zebra/action",{name:n,action:a});toast(a==="calibrate"?"Kalibrierung gestartet – der Drucker schiebt kurz Etiketten vor":"Fortgesetzt")});
// ---- Audit-Log ----
let AUD="";
const AUD_TXT={LOGS_EXPORTED:"Logs exportiert",CONSOLE_OPEN:"Konsole geöffnet",CONSOLE_EXIT:"Konsole beendet",CONSOLE_COMMAND:"Konsolen-Befehl",PRINT_JOB:"Druckauftrag",USER_UPDATED:"Konto geändert",PRINTER_CREATED:"Drucker angelegt",PRINTER_DELETED:"Drucker entfernt",
 PRINTER_UPDATED:"Drucker geändert",STATION_SAVED:"Arbeitsplatz gespeichert",STATION_DELETED:"Arbeitsplatz entfernt",SETTINGS_CHANGED:"Einstellung geändert",
 QUEUE_ACTION:"Warteschlange",BACKUP_CREATED:"Sicherung erstellt",BACKUP_RESTORED:"Sicherung wiederhergestellt",UPDATE_INSTALLED:"Update installiert",UPDATE_STARTED:"Update gestartet",UPDATE_ROLLEDBACK:"Update zurückgerollt",SERVICE_RESTART:"LinPrint neu gestartet",TICKET_SENT:"Ticket gesendet",NETWORK_CHANGE:"Netzwerk geändert",NETWORK_CONFIRMED:"Netzwerk bestätigt",CERT_CA_ENABLED:"Eigene Zertifizierungsstelle aktiviert",CERT_CA_DISABLED:"Zurück auf bisheriges Zertifikat",CERT_RENEWED:"Zertifikat erneuert",PC_RENAME:"PC benannt",PC_ASSIGN:"PC zugeordnet",PC_IGNORE:"PC ignoriert",PC_UNIGNORE:"PC wieder erfasst",PC_REMOVE:"PC entfernt",DEVICE_REBOOT:"Gerät neu gestartet"};
function audDetails(e){const d=e.details||{};if(e.category==="PRINT")
  return [d.printer,d.format&&d.format.toUpperCase(),d.copies&&d.copies+"×",d.station,d.warning,d.error].filter(Boolean).map(esc).join(" · ");
 return Object.entries(d).filter(([k])=>k!=="path").map(([k,v])=>`<span class="small">${esc(k)}:</span> ${esc(typeof v==="object"?JSON.stringify(v):v)}`).join(" · ")}
let AUD_N=25,AUD_E=[];
async function loadAudit(){const r=await api("/ui/api/audit"+(AUD?"?category="+AUD:""));AUD_E=r.entries||[];
 document.querySelectorAll(".af").forEach(b=>b.classList.toggle("pri",b.dataset.c===AUD));audRender()}
function audRender(){const all=AUD_E,show=all.slice(0,AUD_N);
 $("audit").innerHTML=show.length?`<table><thead><tr><th>${esc(T("Zeit"))}</th><th>${esc(T("Benutzer"))}</th><th>${esc(T("Bereich"))}</th><th>${esc(T("Aktion"))}</th><th>${esc(T("Details"))}</th><th>${esc(T("Status"))}</th></tr></thead><tbody>`+
  show.map((e,i)=>`<tr class="lrow" data-i="${i}"><td>${esc(e.created_at.replace("T"," "))}</td><td>${esc(e.username)}</td>
  <td><span class="badge ${e.category==="PRINT"?"lab":""}">${e.category==="PRINT"?"Drucker":"Admin"}</span></td><td>${esc(AUD_TXT[e.action]||e.action)}</td>
  <td class="small lsum">${audDetails(e)}</td><td class="st ${e.status==="SUCCESS"?"ok":"error"}">${e.status==="SUCCESS"?"OK":"Fehler"}</td></tr>`).join("")+`</tbody></table>`
  :`<p class="empty" style="padding:12px">Noch keine Einträge.</p>`;
 $("audit-more").innerHTML=all.length?`<span>${esc(T("{0} von {1} Einträgen").replace("{0}",show.length).replace("{1}",all.length))}</span><span>`+
  (all.length>AUD_N?`<button onclick="AUD_N+=25;audRender()">${esc(T("Weitere 25 anzeigen"))}</button> <button onclick="AUD_N=1e9;audRender()">${esc(T("Alle anzeigen"))}</button>`:"")+
  (AUD_N>25?` <button onclick="AUD_N=25;audRender();$('audit').scrollTop=0">${esc(T("Nur die letzten 25"))}</button>`:"")+`</span>`:""}
$("audit").addEventListener("click",e=>{const tr=e.target.closest("tr.lrow");if(!tr)return;const n=tr.nextElementSibling;
 if(n&&n.classList.contains("ldet")){n.remove();tr.classList.remove("open");return}
 const en=AUD_E[+tr.dataset.i];let d=en.details;try{if(typeof d==="string")d=JSON.parse(d)}catch(x){}
 tr.insertAdjacentHTML("afterend",`<tr class="ldet"><td colspan="6">${esc(typeof d==="string"?d:JSON.stringify(d,null,2))}</td></tr>`);tr.classList.add("open")});
document.addEventListener("click",e=>{const b=e.target.closest(".af");if(b){AUD=b.dataset.c;loadAudit().catch(x=>toast(x.message,false))}});
// ---- Erneut drucken / Vorschau ----
const reprint=(id,pr)=>act(async()=>{const r=await api("/ui/api/reprint",{id,printer:pr});jobToast(r.job)});
function showPreview(r,title){$("p-title").textContent=title;$("p-body").innerHTML=`<p class="hint">So geht es an ${esc(r.printer||"den Drucker")} (${r.dpi} dpi). Weiss = nicht gedruckt.</p><div class="prev">`+
 r.pages.map((p,i)=>`<figure><img src="data:image/png;base64,${p.png}" width="${Math.min(p.w,760)}"><figcaption>Seite ${i+1}: ${p.w}×${p.h} Punkte · ${p.mm[0]}×${p.mm[1]} mm</figcaption></figure>`).join("")+`</div>`;pdlg.showModal()}
async function previewJob(id){try{showPreview(await api("/ui/api/preview",{job:id}),"Vorschau des Auftrags")}catch(e){toast(e.message,false)}}
async function fileB64(f){const buf=new Uint8Array(await f.arrayBuffer());let s="";for(let i=0;i<buf.length;i+=32768)s+=String.fromCharCode.apply(null,buf.subarray(i,i+32768));return btoa(s)}
async function previewFile(){const f=$("pv-file").files[0];if(!f)return toast("Bitte eine PDF- oder SVG-Datei wählen",false);
 try{const r=await api("/ui/api/preview",{data:await fileB64(f),printer:$("pv-printer").value,kind:f.name.toLowerCase().endsWith(".svg")?"svg":"pdf"});
  $("pv-out").innerHTML=`<div class="prev">`+r.pages.map((p,i)=>`<figure><img src="data:image/png;base64,${p.png}" width="${Math.min(p.w,700)}"><figcaption>Seite ${i+1}: ${p.w}×${p.h} Punkte · ${p.mm[0]}×${p.mm[1]} mm · ${r.dpi} dpi</figcaption></figure>`).join("")+`</div>`}catch(e){toast(e.message,false)}}
async function printFile(){const f=$("pv-file").files[0];if(!f)return toast("Bitte eine Datei wählen",false);
 try{const r=await api("/ui/api/print_file",{data:await fileB64(f),printer:$("pv-printer").value,title:f.name,kind:f.name.toLowerCase().endsWith(".svg")?"svg":(f.name.toLowerCase().endsWith(".zpl")?"zpl":"pdf")});toast(r.job.status==="queued"?"In der Warteschlange: "+r.job.message:"Gesendet: "+r.job.message,r.job.status!=="error");load()}catch(e){toast(e.message,false)}}
// ---- Sicherheit ----
const secSave=b=>act(async()=>{const r=await api("/ui/api/security",b);if(r.restart)waitRestart()},"Gespeichert");
const saveAllow=async()=>{const v=$("sec-allow").value.trim();if(await cfChange("Druck-API",[["Druck-API nur für",S.api_allow||"alle",v||"alle"]],v?"":"Jedes Gerät im Netz darf dann drucken."))secSave({api_allow:v})};
function httpsOnly(){const cb={checked:S.net.http_enabled==="true"};const n=S.net;const msg=cb.checked?`HTTP-Ports ${n.api_port_http} und ${n.web_port_http} werden geschlossen.\n\nWICHTIG: Wenn das Befundportal heute http://…:${n.api_port_http} verwendet, muss die Adresse vorher auf https://…:${n.api_port_https} umgestellt werden – sonst wird nicht mehr gedruckt.\n\nDer Dienst startet kurz neu. Fortfahren?`:"HTTP-Ports wieder öffnen? Der Dienst startet kurz neu.";
 cfAsk(cb.checked?"Nur HTTPS":"HTTP wieder öffnen",msg,"Übernehmen",cb.checked).then(o=>{if(o)secSave({https_only:cb.checked})})}
/* Neustart von LinPrint bzw. des Geräts – rotes Fenster mit allem, was dabei verloren geht */
async function restartAsk(t){let rk={};try{rk=(await api("/ui/api/update")).risk||{}}catch(e){}
 const dev=t==="device",li=[dev?T("Das Gerät ist etwa 1 Minute nicht erreichbar – Drucken geht in dieser Zeit nicht."):T("Der Druckdienst ist einige Sekunden nicht erreichbar.")];
 if(rk.queue)li.push("⚠ "+T("{0} wartende Aufträge gehen beim Neustart verloren.").replace("{0}",rk.queue));
 li.push(T("„Nochmals drucken“ ist danach leer")+(rk.reprint?` (${rk.reprint})`:"")+".");
 if(!await cfAskType(dev?"Raspberry Pi neu starten":"LinPrint neu starten",`<div class="hint">${li.map(x=>"• "+esc(x)).join("<br>")}</div>`,dev?"reboot":"restart",dev?"Raspberry Pi neu starten":"Neu starten"))return;
 try{await api("/ui/api/restart",{target:t});if(dev){toast(T("Gerät startet neu – Seite lädt automatisch neu"));setTimeout(function w(){fetch("/ui/api/state").then(x=>x.ok?location.reload():setTimeout(w,4000)).catch(()=>setTimeout(w,4000))},30000)}else waitRestart()}
 catch(e){toast(e.message,false)}}
/* ---- Sicherheitscheck, gehärteter Modus, Zertifizierungsstelle, Browser, Überwachung ---- */
let SEC=null;
async function loadSec(){try{SEC=await api("/ui/api/security/check");secRender();caRender();rmmRender()}catch(e){}}
function secRender(){if(!SEC||!$("sc"))return;swSet("sc-hard",SEC.hardened);const sy={ok:'<span class="st ok">✓</span>',warn:'<span class="st warn">!</span>',info:'<span class="st" style="color:var(--acc)">i</span>'};
 const n=SEC.checks.filter(c=>c.level==="ok").length;
 const fixBtn=c=>c.fix==="dhcp_ack"?`<button onclick="dhcpAck()">${esc(T("Ist reserviert – nicht mehr anzeigen"))}</button>`:c.fix==="cert:ca"&&SEC.cert.mode!=="ca"?`<button onclick="pgShow('ca-card',true)">${esc(T("Einrichten…"))}</button>`:
  c.fix==="lna"?`<button onclick="pgShow('ca-card',true)">${esc(T("Anleitung"))}</button>`:c.fix.startsWith("feature:")?`<button onclick="pgShow('fx-card',true)">${esc(T("Funktionen"))}</button>`:c.fix.startsWith("security:")?`<button onclick="pgShow('sec-card',true)">${esc(T("Ändern"))}</button>`:"";
 $("sc").innerHTML=`<p class="small">${esc(T("{0} von {1} Punkten sicher eingestellt").replace("{0}",n).replace("{1}",SEC.checks.length))}</p>`+table(SEC.checks,c=>`<tr><td style="width:26px">${sy[c.level]}</td><td><b>${esc(T(c.title))}</b><div class="small">${esc(c.detail)}</div></td><td class="act">${c.level==="ok"?"":fixBtn(c)}</td></tr>`,["","Punkt"])}
function hardAsk(){const on=!SEC.hardened;const li=on?(SEC.plan.length?SEC.plan:[T("Alles ist schon sicher eingestellt.")]):[T("Die einzelnen Einstellungen bleiben, wie sie sind – nur die Web-Konsole ist wieder möglich.")];
 cfAsk(on?"Gehärteten Modus einschalten":"Gehärteten Modus ausschalten",`<div class="hint">${li.map(x=>"• "+esc(x)).join("<br>")}</div><p class="small">${esc(T("Der Dienst startet kurz neu."))}</p>`,"Bestätigen",on,true)
 .then(async o=>{if(!o)return;try{const r=await api("/ui/api/security/harden",{on});toast(T("Übernommen"));if(r.restart)waitRestart();else loadSec()}catch(e){toast(e.message,false)}})}
function dhcpAck(){cfAsk("DHCP-Hinweis",T("Die IP-Adresse dieses Geräts ist im Router fest reserviert. Hinweis nicht mehr anzeigen?"),"Nicht mehr anzeigen").then(o=>o&&api("/ui/api/security/dhcp_ack",{}).then(loadSec))}
function caRender(){if(!SEC||!$("ca"))return;const c=SEC.cert,ca=c.mode==="ca",L=SEC.lna;
 const row=(k,v,cp)=>`<span>${esc(T(k))}</span><span><code>${esc(v)}</code>${cp?` <button class="small" onclick='copyTxt(${J(v)},this)'>${ic("copy")}</button>`:""}</span>`;
 $("ca").innerHTML=`<div class="alert ${ca?"ok":""}" style="margin-bottom:12px">${ca?esc(T("Eigene Zertifizierungsstelle aktiv – das Stammzertifikat gilt nur für dieses Gerät. Erneuerungen laufen automatisch, die PCs müssen nichts mehr tun.")):
  esc(T("Zurzeit selbst signiertes Zertifikat: nach jeder Erneuerung müssen alle PCs neu importieren. Mit der eigenen Zertifizierungsstelle nur noch einmal."))}</div>
 <div class="kv" style="grid-template-columns:170px 1fr">${row("Seite für die PCs",c.page,1)}${row("Datei",c.file,1)}${row("Fingerabdruck",c.fingerprint||"–")}
  ${row("Ohne Admin (PowerShell)",c.ps_user,1)}${row("Alle Benutzer (Admin)",c.certutil,1)}${row("Per RMM (PowerShell)",c.rmm,1)}<span>GPO</span><span class="small">${esc(T(c.gpo))}</span></div>
 <div class="btns" style="margin-top:12px"><button onclick="window.open('/zertifikat','_blank','noopener')">${esc(T("Seite öffnen"))}</button>
  ${ca?`<button class="del" onclick="caAsk(false)">${esc(T("Zurück auf bisheriges Zertifikat…"))}</button>`:`<button class="pri" onclick="caAsk(true)">${esc(T("Auf eigene Zertifizierungsstelle umstellen…"))}</button>`}</div>
 <h3 class="sub" style="margin-top:18px">${esc(T("Browser: Zugriff aufs lokale Netzwerk"))}</h3>
 <p class="hint">${esc(T("Ab Chrome/Edge {0} fragt der Browser beim ersten Druck aus einem Portal im Internet: „Geräte in Ihrem lokalen Netzwerk suchen und eine Verbindung herstellen“. Einmal „Zulassen“ – oder für alle PCs per Richtlinie {1}.").replace("{0}",L.min_version).replace("{1}",L.policy))}</p>
 <div class="kv" style="grid-template-columns:170px 1fr"><span>${esc(T("Portale"))}</span><span>${L.origins.length?L.origins.map(esc).join(", "):esc(T("noch keines erkannt"))}</span>
  <span>${esc(T("Betroffene PCs"))}</span><span>${L.affected_pcs}</span></div>
 <div class="btns" style="margin-top:8px"><button onclick='copyTxt(SEC.lna.reg,this)'>${ic("copy")} ${esc(T("Richtlinie als .reg kopieren"))}</button></div>`}
function caAsk(on){cfAsk(on?"Eigene Zertifizierungsstelle":"Bisheriges Zertifikat",on?`<div class="hint">• ${esc(T("Ein Stammzertifikat wird erstellt, das nur für dieses Gerät gilt (Name Constraints) – es kann keine anderen Webseiten beglaubigen."))}<br>
 • ${esc(T("Die PCs tragen das Stammzertifikat EINMAL ein (Seite /zertifikat, RMM oder GPO). Danach erneuert LinPrint selbst."))}<br>
 • ${esc(T("Bis dahin zeigen die Browser eine Zertifikatswarnung – am besten zuerst per RMM/GPO verteilen."))}<br>• ${esc(T("Der Dienst startet kurz neu."))}</div>`:
 `<div class="hint">${esc(T("Das bisherige selbst signierte Zertifikat wird wieder verwendet. Der Dienst startet kurz neu."))}</div>`,on?"Umstellen":"Zurück",true,true)
 .then(async o=>{if(!o)return;try{const r=await api("/ui/api/cert/ca",{on});toast(T("Übernommen"));if(r.restart)waitRestart();else loadSec()}catch(e){toast(e.message,false)}})}
function rmmRender(){if(!SEC||!$("rmm"))return;const r=SEC.rmm,L=["OK","Warnung","Kritisch"],cl=["ok","warn","error"];
 const ag=k=>r.agents[k]?`<span class="tag">${esc(T("Agent gefunden"))}</span>`:"";
 $("rmm").innerHTML=`<div class="kv" style="grid-template-columns:170px 1fr"><span>${esc(T("Aktueller Status"))}</span><span class="st ${cl[r.level]}">${esc(T(L[r.level]))} – ${esc(r.text)}</span>
  <span>NinjaOne</span><span>${esc(T(r.ninjaone==="true"?"Ein":"Aus"))} ${ag("ninjaone")}</span><span>Action1</span><span>${esc(T(r.action1==="true"?"Ein":"Aus"))} ${ag("action1")} <span class="small">${esc(T("Skript:"))} <code>linprint rmm status</code> (Exit 0/1/2)</span></span>
  <span>Checkmk</span><span>${esc(T(r.checkmk==="true"?"Ein":"Aus"))} ${ag("checkmk")} <span class="small">${esc(T("einmalig:"))} <code>sudo linprint rmm checkmk-install</code></span></span>
  <span>Uptime Kuma</span><span>${esc(T(r.kuma==="true"?"Ein":"Aus"))} <span class="small">HTTP-Monitor: <code>${esc(r.health)}</code></span></span></div>`;
 for(const k of ["kuma_push_url","ninja_field"]){const e=$("rmm-"+k);if(e&&document.activeElement!==e)e.value=r[k]||""}}
function rmmSave(){const d={kuma_push_url:$("rmm-kuma_push_url").value.trim(),ninja_field:$("rmm-ninja_field").value.trim()},r=SEC.rmm,ch=[];
 if(d.kuma_push_url!==(r.kuma_push_url||""))ch.push(["Uptime Kuma Push-URL",r.kuma_push_url||"–",d.kuma_push_url||"–"]);if(d.ninja_field!==(r.ninja_field||""))ch.push(["NinjaOne-Feld",r.ninja_field||"–",d.ninja_field||"–"]);
 if(!ch.length)return toast(T("Keine Änderung"));cfAsk("Änderungen bestätigen",`<table>${ch.map(([k,a,b])=>`<tr><td>${esc(T(k))}</td><td class="o" style="width:auto">${esc(a)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(b)}</td></tr>`).join("")}</table>`,"Bestätigen",false,true)
 .then(async o=>{if(!o)return;try{await api("/ui/api/rmm",d);toast(T("Gespeichert"));loadSec()}catch(e){toast(e.message,false)}})}
/* ---- Netzwerk (mit Rückkehr nach 2 Min.) ---- */
let NET=null;
async function loadNet(){try{NET=await api("/ui/api/netz");netRender()}catch(e){}}
function netMode(){$("net-static").style.display=radio("nmode")==="static"?"":"none"}
function netRender(){if(!NET)return;const n=NET;
 $("net-now").innerHTML=`<div class="kv" style="grid-template-columns:170px 1fr"><span>${esc(T("Schnittstelle"))}</span><span>${esc(n.iface||"–")} <span class="small">(${esc(n.backend||"?")})</span></span>
  <span>IP</span><span><b>${esc(n.ip||"–")}/${esc(n.prefix||"")}</b> ${n.dhcp===true?`<span class="tag">DHCP</span>`:n.dhcp===false?`<span class="tag">${esc(T("fest"))}</span>`:""}</span>
  <span>Gateway</span><span>${esc(n.gateway||"–")}</span><span>DNS</span><span>${esc((n.dns||[]).join(", ")||"–")}</span><span>Hostname</span><span>${esc(n.hostname)} · ${esc(n.hostname)}.local</span></div>
  ${n.state&&n.state.state==="reverted"?`<div class="alert warn" style="margin-top:10px">${esc(T("Die letzte IP-Änderung wurde nicht bestätigt und automatisch zurückgesetzt."))}</div>`:""}
  ${n.state&&n.state.state==="error"?`<div class="alert bad" style="margin-top:10px">${esc(n.state.error||"")}</div>`:""}
  ${n.backend!=="networkmanager"?`<div class="alert warn" style="margin-top:10px">${esc(T("IP-Änderung aus dem Browser geht nur mit NetworkManager (Raspberry Pi OS Bookworm). Bitte in der Shell ändern."))}</div>`:""}`;
 if(document.activeElement.closest&&!document.activeElement.closest("#net-card")){if(!$("net-ip").value&&n.ip)$("net-ip").placeholder=`${n.ip}/${n.prefix}`;if(!$("net-gw").value&&n.gateway)$("net-gw").placeholder=n.gateway}}
async function netAsk(){const m=radio("nmode"),d={mode:m,ip:$("net-ip").value.trim(),gateway:$("net-gw").value.trim(),dns:$("net-dns").value.trim(),hostname:$("net-host").value.trim()};
 if(m==="static"&&(!d.ip||!d.gateway))return toast(T("Bitte IP-Adresse und Gateway eintragen"),false);
 const ip=(d.ip||"").split("/")[0],port=location.port?":"+location.port:"",url=m==="static"?`${location.protocol}//${ip}${port}/`:"";
 const body=`<table><tr><td>IP</td><td class="o" style="width:auto">${esc(NET.ip+"/"+NET.prefix)}${NET.dhcp?" (DHCP)":""}</td><td class="a">→</td><td class="n" style="width:auto">${esc(m==="static"?d.ip:"DHCP")}</td></tr>
  ${m==="static"?`<tr><td>Gateway</td><td class="o" style="width:auto">${esc(NET.gateway)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(d.gateway)}</td></tr>`:""}
  ${d.hostname?`<tr><td>Hostname</td><td class="o" style="width:auto">${esc(NET.hostname)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(d.hostname)}</td></tr>`:""}</table>
  <div class="hint">• ${esc(T("Die Verbindung zu dieser Seite bricht ab."))}<br>• ${url?esc(T("Neu öffnen:"))+` <b>${esc(url)}</b>`:esc(T("Die neue Adresse vergibt der Router – im Router nachsehen."))}<br>
  • <b>${esc(T("Dort innerhalb von 2 Minuten „Bestätigen“ klicken"))}</b>${esc(T(" – sonst kehrt der Pi zur alten Einstellung zurück."))}<br>
  • ${esc(T("Befundportale und PCs, die LinPrint per IP ansprechen, müssen angepasst werden. Das Zertifikat wird beim Bestätigen neu geladen."))}</div>`;
 if(!await cfAskType("IP-Adresse ändern",body,"ip","Übernehmen"))return;
 try{await api("/ui/api/netz",d);toast(T("Wird übernommen – bitte die neue Adresse öffnen"));if(url)setTimeout(()=>{location.href=url},4000)}catch(e){toast(e.message,false)}}
/* Banner: IP-Änderung wartet auf Bestätigung (auf der NEUEN Adresse) */
function netzBanner(){const st=S&&S.netz;let b=$("netz-ban");if(!st||st.state!=="pending"){if(b)b.remove();return}
 if(!b){b=document.createElement("div");b.id="netz-ban";b.className="alert warn";b.style.cssText="position:fixed;left:50%;transform:translateX(-50%);top:70px;z-index:60;display:flex;gap:14px;align-items:center;box-shadow:0 6px 20px #0006";document.body.appendChild(b)}
 b.innerHTML=`<b>${esc(T("Neue Netzwerkeinstellung"))}</b><span>${esc(T("Rückkehr zur alten Einstellung in {0} s").replace("{0}",st.left))}</span><button class="pri" onclick="netzOk()">${esc(T("Bestätigen"))}</button>`}
async function netzOk(){try{await api("/ui/api/netz/confirm",{});toast(T("Bestätigt – die neue Einstellung bleibt"));const b=$("netz-ban");if(b)b.remove()}catch(e){toast(e.message,false)}}
/* ---- Uhrzeit: Browser-Uhr mit der Uhr des Pi vergleichen (einmal pro Sitzung) ---- */
let CLK=false;
function clockCheck(){if(CLK||!S||!S.server_time)return;CLK=true;const d=(Date.now()-S.server_time)/1000;
 if(Math.abs(d)>300)api("/ui/api/clock",{drift:-d}).catch(()=>{})}
/* ---- Update-Kanal ---- */
async function setChannel(ch){if(!await cfChange("Update-Kanal",[["Update-Kanal",S.update_channel==="test"?"Test":"Stabil",ch==="test"?"Test":"Stabil"]],
 ch==="test"?"Test: auch Vorabversionen – für Testgeräte, nicht für den Praxisbetrieb.":""))return renderUpdate(false);
 try{await api("/ui/api/update/channel",{channel:ch});S.update_channel=ch;toast(T("Übernommen"));renderUpdate(false)}catch(e){toast(e.message,false)}}
/* ---- Support-Ticket ---- */
function tkData(){return {subject:$("tk-subject").value,text:$("tk-text").value,urgency:$("tk-urgency").value,callback:$("tk-callback").value,author:$("tk-author").value,
 with_info:$("tk-info").checked,with_doctor:$("tk-doctor").checked,with_errors:$("tk-errors").checked}}
function tkFill(){if(!S)return;const px=S.praxis||{};$("tk-to").textContent=S.ticket_to||T("– keine Adresse (Statusseite → E-Mail des Supports) –");
 if(!$("tk-callback").value&&document.activeElement!==$("tk-callback"))$("tk-callback").value=[px.contact,px.phone].filter(Boolean).join(", ")}
async function tkSend(){let t;try{t=await api("/ui/api/ticket",{...tkData(),preview:true})}catch(e){return toast(e.message,false)}
 if(!S.smtp)return cfAsk("Kein E-Mail-Server",T("Für das direkte Senden fehlt der SMTP-Server (Einstellungen → Benachrichtigungen). Ticket stattdessen im E-Mail-Programm öffnen?"),"Im E-Mail-Programm öffnen").then(o=>o&&tkMail());
 if(!await cfAsk("Ticket senden",`<p><b>${esc(T("An"))}:</b> ${esc(t.to||"–")}<br><b>${esc(T("Betreff"))}:</b> ${esc(t.subject)}</p><pre class="tkpre">${esc(t.body)}</pre>`,"Senden",false,true))return;
 try{await api("/ui/api/ticket",tkData());toast(T("Ticket gesendet"));$("tk-subject").value="";$("tk-text").value=""}catch(e){toast(e.message,false)}}
async function tkMail(){try{const t=await api("/ui/api/ticket",{...tkData(),preview:true});
 location.href="mailto:"+encodeURIComponent(t.to||"")+"?subject="+encodeURIComponent(t.subject)+"&body="+encodeURIComponent(t.body.slice(0,1800))}catch(e){toast(e.message,false)}}
/* ---- PCs ---- */
let PCS=null;
async function loadPcs(){try{PCS=await api("/ui/api/pcs");pcRender()}catch(e){$("pcs").innerHTML=`<p class="empty">${esc(e.message)}</p>`}}
function pcRender(){if(!PCS)return;const q=($("pc-q").value||"").toLowerCase().trim();
 const rows=PCS.pcs.filter(p=>!q||[p.display,p.host,p.ip,p.mac,p.browser,p.station_effective].join(" ").toLowerCase().includes(q));
 const off=PCS.capture?"":`<div class="alert warn" style="margin-bottom:10px">${esc(T("PC-Erfassung ist ausgeschaltet – neue PCs erscheinen nicht. Einschalten unter Einstellungen → Funktionen."))}</div>`;
 if(!rows.length){$("pcs").innerHTML=off+`<p class="empty">${esc(T(q?"Kein Treffer.":"Noch keine PCs – sie erscheinen nach dem ersten Druck."))}</p>`;return}
 const stOpts=v=>`<option value="">${esc(T("– automatisch –"))}</option>`+PCS.stations.map(n=>`<option ${n===v?"selected":""}>${esc(n)}</option>`).join("");
 $("pcs").innerHTML=off+table(rows,p=>{const id=J(p.id);return `<tr class="${p.ignored?"muted":""}">
  <td><span class="pcn" tabindex="0" title="${esc(T("Klicken zum Umbenennen"))}" onclick='pcEdit(this,${id})'>${esc(p.display)}</span>${p.ignored?` <span class="tag">${esc(T("ignoriert"))}</span>`:""}
   <div class="small">${esc(p.host||"")}</div></td>
  <td><code>${esc(p.ip||"–")}</code>${p.ip_prev?`<div class="small">${esc(T("vorher"))} ${esc(p.ip_prev)}</div>`:""}</td>
  <td class="small"><code>${esc(p.mac||"–")}</code></td><td class="small">${esc((p.via||[]).join(", ")||"–")}</td>
  <td class="small">${esc(p.browser||"–")}</td><td class="small">${esc((p.last||"").replace("T"," ").slice(0,16))}</td>
  <td class="num">${p.prints||0}</td><td class="small">${esc(p.cert||"–")}</td>
  <td><select onchange='pcAssign(${id},this)' data-old="${esc(p.station||"")}">${stOpts(p.station||"")}</select>${!p.station&&p.station_effective?`<div class="small">${esc(T("per IP:"))} ${esc(p.station_effective)}</div>`:""}</td>
  <td class="act">${more(`<button onclick='pcEdit(this.closest("tr").querySelector(".pcn"),${id})'>${esc(T("Name vergeben"))}</button>
   <button onclick="pgShow('ca-card',true)">${esc(T("Zertifikat verteilen…"))}</button>
   <button onclick='pcDo(${id},"${p.ignored?"unignore":"ignore"}")'>${esc(T(p.ignored?"Wieder erfassen":"Ignorieren"))}</button><hr>
   <button class="del" onclick='pcDo(${id},"remove")'>${esc(T("Entfernen"))}</button>`)}</td></tr>`},
  ["Name","IP","MAC","Erkannt über","Browser","Zuletzt","Drucke","Zertifikat","Arbeitsplatz"])}
function pcEdit(el,id){if(el.querySelector("input"))return;const old=el.textContent,p=PCS.pcs.find(x=>x.id===id),cur=(p&&p.name)||"";
 el.innerHTML=`<input value="${esc(cur)}" maxlength="40" placeholder="${esc(old)}" style="margin:0;width:170px">`;const i=el.querySelector("input");i.focus();i.select();
 const done=async save=>{const v=i.value.trim();el.textContent=old;if(!save||v===cur)return;
  if(await cfAsk("Name vergeben",`<table><tr><td>${esc(p.host||p.ip)}</td><td class="o">${esc(cur||"–")}</td><td class="a">→</td><td class="n">${esc(v||"–")}</td></tr></table>`,"Bestätigen",false,true))pcSend(id,"rename",v)};
 i.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();done(true)}if(e.key==="Escape")done(false)};i.onblur=()=>setTimeout(()=>{if(el.contains(i))done(false)},150)}
async function pcAssign(id,sel){const v=sel.value,o=sel.dataset.old,p=PCS.pcs.find(x=>x.id===id);
 if(!await cfAsk("Arbeitsplatz zuordnen",`<table><tr><td>${esc(p.display)}</td><td class="o">${esc(o||T("automatisch"))}</td><td class="a">→</td><td class="n">${esc(v||T("automatisch"))}</td></tr></table>
  <div class="hint">${esc(T("Der PC druckt dann auf die Drucker dieses Arbeitsplatzes – auch wenn sich seine IP ändert."))}</div>`,"Bestätigen",false,true)){sel.value=o;return}pcSend(id,"assign",v)}
async function pcDo(id,a){const p=PCS.pcs.find(x=>x.id===id);
 const t={ignore:["PC ignorieren","Der PC wird nicht mehr erfasst und nicht mehr angezeigt (Drucken geht weiter)."],unignore:["Wieder erfassen","Der PC wird wieder erfasst."],
  remove:["PC entfernen","Der Eintrag wird gelöscht. Druckt der PC wieder, erscheint er neu (ohne Namen und Zuordnung)."]}[a];
 if(await cfAsk(t[0],`<p><b>${esc(p.display)}</b></p><div class="hint">${esc(T(t[1]))}</div>`,a==="remove"?"Entfernen":"Bestätigen",a==="remove",true))pcSend(id,a,"")}
async function pcSend(id,a,v){try{await api("/ui/api/pcs",{action:a,id,value:v});toast(T("Übernommen"));loadPcs()}catch(e){toast(e.message,false);loadPcs()}}
function waitRestart(){toast("Dienst startet neu…");setTimeout(function w(){fetch("/ui/api/state").then(x=>x.ok?location.reload():setTimeout(w,2000)).catch(()=>setTimeout(w,2000))},4000)}
// ---- Benachrichtigungen ----
document.addEventListener("input",e=>{if(e.target.id&&e.target.id.startsWith("al-"))e.target.dataset.dirty=1});
function alertBody(){const b={on_start:$("al-on_start").checked};for(const k of ["webhook_url","email_to","email_from","smtp_host","smtp_port","smtp_user","smtp_password","after_minutes"])b[k]=$("al-"+k).value;return b}
const alertSave=async()=>{const ch=[...document.querySelectorAll("[id^=al-][data-dirty]")].map(e=>[(e.closest("label")||{}).textContent||e.id,"…",e.type==="password"?"••••":(e.type==="checkbox"?onoff(e.checked):e.value)]);
 if(!ch.length)return toast(T("Keine Änderung"));if(!await cfAsk("Benachrichtigungen speichern",`<table>${ch.map(([k,,b])=>`<tr><td>${esc(k.trim().slice(0,40))}</td><td class="a">→</td><td class="n" style="width:auto">${esc(b||"–")}</td></tr>`).join("")}</table>`,"Bestätigen",false,true))return;
 return act(async()=>{await api("/ui/api/alerts",alertBody());document.querySelectorAll("[id^=al-]").forEach(e=>delete e.dataset.dirty);$("al-smtp_password").value=""},"Gespeichert")};
const alertTest=()=>act(async()=>{await api("/ui/api/alerts",alertBody());await api("/ui/api/alerts/test",{});toast("Testmeldung gesendet")});
// ---- Drucker hinzufügen: testen / USB ----
async function testConn(){const ip=$("f-ip").value.trim(),port=$("f-port").value.trim()||"9100",e=$("f-test");if(!ip){e.textContent="Bitte IP-Adresse eingeben";return}
 e.textContent="prüfe…";try{const d=(await api("/ui/api/probe",{ip:ip+":"+port})).device;
  e.innerHTML=d.reachable?`<span style="color:var(--ok)">${ic("check")} erreichbar</span>${d.model?" · "+esc(d.model):""}${d.ports&&d.ports.length?" · Ports "+[...new Set(d.ports)].join(", "):""}`:`<span style="color:var(--bad)">${ic("x")} Port ${esc(port)} auf ${esc(ip)} nicht erreichbar</span> – IP, Kabel, Drucker eingeschaltet?`;
  if(d.reachable&&d.model&&!$("f-name").value)$("f-name").value=d.suggested_name||""}catch(x){e.textContent=x.message}}
async function loadUsb(){const sel=$("f-dev"),cur=sel.value;try{USB=(await api("/ui/api/usb")).devices;
 sel.innerHTML=USB.length?USB.map(d=>`<option value="${esc(d.device)}" ${d.device===cur?"selected":""}>${esc(d.device)} – ${esc([d.mfg,d.model].filter(Boolean).join(" ")||d.error||"unbekannt")}</option>`).join(""):`<option value="">kein USB-Drucker gefunden</option>`;
 $("f-test").textContent=USB.length?"":"Kein Gerät unter /dev/usb/lp*. Drucker eingeschaltet und per USB verbunden?"}catch(e){toast(e.message,false)}}
// ---- Passwort ----
function pwShow(){for(const id of ["a-pw","a-pw2"]){const e=$(id);e.type=e.type==="password"?"text":"password"}}
function pwStrength(){const p=$("a-pw").value;let sc=0;if(p.length>=8)sc++;if(p.length>=12)sc++;if(/[a-z]/.test(p)&&/[A-Z]/.test(p))sc++;if(/\d/.test(p))sc++;if(/[^A-Za-z0-9]/.test(p))sc++;
 const L=[["zu kurz","var(--bad)"],["schwach","var(--bad)"],["mittel","var(--warn)"],["gut","var(--warn)"],["stark","var(--ok)"],["sehr stark","var(--ok)"]],i=p.length<8?0:sc;
 const b=$("a-str");b.style.width=(p?Math.max(10,i*20):0)+"%";b.style.background=L[i][1];
 $("a-strt").textContent=p?`Stärke: ${L[i][0]}`+($("a-pw2").value&&$("a-pw2").value!==p?" · Wiederholung stimmt nicht überein":""):""}
function apiAddr(n,host){const h=esc(host);if(n.tls_autodetect==="true"&&n.http_enabled==="true")
  return `<code>http://${h}:${esc(n.api_port_http)}/</code> <span class="small">(für das Befundportal; nimmt auch https an)</span>`;
 return n.https_enabled==="true"?`<code>https://${h}:${esc(n.api_port_https)}/</code>`:`<code>http://${h}:${esc(n.api_port_http)}/</code>`}
const qAct=b=>act(async()=>{const r=await api("/ui/api/queue",b);toast(r.message)});
function openStation(s){$("s-title").textContent=s.name?"Arbeitsplatz bearbeiten":"Arbeitsplatz hinzufügen";$("st-name").value=s.name||"";$("st-match").value=s.match||"";
 $("st-label").innerHTML=opts(s.label??S.defaults.label,"– Standard –");$("st-doc").innerHTML=opts(s.document??"","– Standard –");$("st-over").checked=!!s.override;
 $("st-name").dataset.old=s.name||"";sdlg.showModal();(s.match?$("st-name"):$("st-match")).focus()}
async function saveStation(){try{await api("/ui/api/stations/save",{name:$("st-name").value,match:$("st-match").value,label:$("st-label").value,document:$("st-doc").value,
 override:$("st-over").checked,old_name:$("st-name").dataset.old});sdlg.close();toast("Arbeitsplatz gespeichert");load()}catch(e){toast(e.message,false)}}
// ---- Statistik ----
let SV="printer";
document.addEventListener("click",e=>{const b=e.target.closest(".sv");if(!b)return;SV=b.dataset.v;
 document.querySelectorAll(".sv").forEach(x=>x.classList.toggle("pri",x===b));$("st-filter").style.display=SV==="client"?"":"none";renderStats()});
async function loadStats(){const sel=$("st-printer"),pr=sel.value||"",days=$("st-days").value;
 ST=await api("/ui/api/stats?days="+encodeURIComponent(days)+"&printer="+encodeURIComponent(pr));
 $("st-since").textContent=ST.since?"seit "+new Date(ST.since).toLocaleDateString("de-CH"):"";
 sel.innerHTML='<option value="">Alle Drucker</option>'+ST.printers.map(p=>`<option${p.name===pr?" selected":""}>${esc(p.name)}</option>`).join("");
 renderStats();renderTls()}
function renderStats(){if(!ST)return;if(SV==="client")return renderClients();
 const rows=ST.printers.filter(p=>p.total||ST.odometer[p.name]);
 if(!rows.length){$("stats").innerHTML='<p class="empty">Noch keine Etiketten gedruckt.</p>';$("st-act").innerHTML="";return}
 const rowFn=(p,zebra)=>{const mx=Math.max(...p.series,1),o=ST.odometer[p.name];
  const sp=`<div class="spark" title="letzte 14 Tage">${p.series.map((v,i)=>`<i class="${v?"":"z"}" style="height:${v?Math.max(8,100*v/mx):4}%" title="${v}"></i>`).join("")}</div>`;
  let head='<span class="small">–</span>';if(o){const km=(o.head_new_cm||0)/100000,w=ST.head_warn_km,pc=w?Math.min(100,100*km/w):0;
   head=`Druckkopf: <b>${fmtLen(o.head_new_cm)}</b><div class="small">seit Reinigung ${fmtLen(o.head_clean_cm)} · gesamt ${fmtLen(o.total_cm)}${o.labels!=null?" · "+o.labels+" Etiketten":""}</div>
   ${w?`<div class="meter" title="${km.toFixed(1)} von ${w} km"><div class="${pc>=100?"b":pc>=85?"w":""}" style="width:${pc}%"></div></div>`:""}
   <div class="acts" style="margin-top:4px"><button onclick='odo(${J(p.name)},"clean")'>Reinigung erfasst</button><button onclick='odo(${J(p.name)},"head")'>Neuer Druckkopf</button></div>`}
  const ends=ST.clients.filter(c=>c.printers[p.name]).length;
  return `<tr><td data-label="Drucker"><b>${esc(p.name)}</b> <span class="tag">${esc(T(p.unit==="pages"?"Seiten":"Etiketten"))}</span>${ends?`<div class="small"><a href="#" onclick='return byPrinter(${J(p.name)})'>${ends} Arbeitsplätze/PCs →</a></div>`:""}</td><td class="num" data-label="Heute">${p.today}</td><td class="num" data-label="7 Tage">${p.week}</td><td class="num" data-label="30 Tage">${p.month}</td><td class="num" data-label="Gesamt">${p.total}</td><td>${sp}</td>${zebra?`<td>${head}</td>`:""}</tr>`};
 /* Etiketten (mit Zebra-Zähler) und Büro-Drucker (Seiten) getrennt – Seiten haben keinen Druckkopf-Zähler */
 const rl=rows.filter(p=>p.unit!=="pages"),rp=rows.filter(p=>p.unit==="pages");
 $("stats").innerHTML=(rl.length?`<h4>${esc(T("Etikettendrucker"))}</h4>`+table(rl,p=>rowFn(p,true),["Drucker","Heute","7 Tage","30 Tage","Gesamt","Verlauf","Zähler (Zebra)"]):"")+
  (rp.length?`<h4 style="margin-top:16px">${esc(T("Büro-/Dokumentdrucker (Seiten)"))}</h4>`+table(rp,p=>rowFn(p,false),["Drucker","Heute","7 Tage","30 Tage","Gesamt","Verlauf"]):"");
 const h=(ST.activity||{}).hours||[],mx=Math.max(...h,1);
 $("st-act").innerHTML=h.some(v=>v)?`<h4 style="margin-top:14px">Stosszeiten (Etiketten pro Stunde, 30 Tage)</h4>
  <div class="hours">${h.map((v,i)=>`<i class="${v?"":"z"}" style="height:${v?Math.max(6,100*v/mx):3}%" title="${i}–${i+1} Uhr: ${v}"></i>`).join("")}</div>
  <div class="hlab">${h.map((v,i)=>`<span>${i%3===0?i:""}</span>`).join("")}</div>`:""}
function byPrinter(n){SV="client";document.querySelectorAll(".sv").forEach(x=>x.classList.toggle("pri",x.dataset.v==="client"));
 $("st-filter").style.display="";$("st-printer").value=n;loadStats().catch(e=>toast(e.message,false));return false}
function renderClients(){$("st-act").innerHTML="";const q=($("st-q").value||"").toLowerCase();
 const rows=ST.clients.filter(c=>!q||[c.station,c.host,c.ip,c.key,c.browser,c.user,c.origin].join(" ").toLowerCase().includes(q));
 if(!rows.length){$("stats").innerHTML='<p class="empty">Keine Drucke in diesem Zeitraum'+($("st-printer").value?" auf diesem Drucker":"")+'.</p>';return}
 const total=rows.reduce((a,c)=>a+c.labels_period,0)||1;
 const fmt=t=>t?new Date(t).toLocaleString("de-CH",{dateStyle:"short",timeStyle:"short"}):"–";
 $("stats").innerHTML=`<p class="hint" style="margin-bottom:8px">${rows.length} Endpunkte · ${total} Etiketten im gewählten Zeitraum. Name aus dem DNS (Reverse-Lookup); Benutzer nur, wenn das druckende Programm ihn mitschickt (Parameter <code>user</code>).</p>`+
 table(rows,c=>{const pc=100*c.labels_period/total,who=c.station||(c.host?c.host.split(".")[0]:"")||c.key;
  const prn=Object.entries(c.printers).sort((a,b)=>b[1]-a[1]).map(([n,v])=>`<span class="badge lab">${esc(n)} ${v}</span>`).join("");
  return `<tr><td data-label="Arbeitsplatz / PC"><b>${esc(who)}</b>${c.station?"":`<div class="small">nicht zugeordnet</div>`}</td>
   <td data-label="IP / DNS-Name"><code>${esc(c.ip||c.key)}</code><div class="small">${esc(c.host||"")}</div></td>
   <td data-label="Browser / Programm">${esc(c.browser||"–")}<div class="small">${esc(c.origin||"")}</div></td>
   <td data-label="Benutzer">${esc(c.user||"–")}</td><td data-label="Drucker"><div class="chips">${prn}</div></td>
   <td class="num" data-label="Etiketten"><b>${c.labels_period}</b><div class="meter" title="${pc.toFixed(0)} %"><div style="width:${pc}%"></div></div></td>
   <td class="num" data-label="Aufträge">${c.jobs_period}</td><td class="small" data-label="Zuletzt">${fmt(c.last)}</td>
   <td class="act">${c.ip&&!c.station?`<button onclick='openStation({match:${J(c.ip)}})'>Zuordnen…</button>`:""}</td></tr>`},
  ["Arbeitsplatz / PC","IP / DNS-Name","Browser / Programm","Benutzer","Drucker","Etiketten","Aufträge","Zuletzt"])}
function renderTls(){const t=ST.tls||[];const lab={trusted:'<span class="st ok">${ic("check")} vertraut</span>',accepted_after_warning:'<span class="st warn">! Warnung weggeklickt</span>',rejected:'<span class="st error">${ic("x")} abgelehnt</span>'};
 $("tls").innerHTML=t.length?table(t,c=>`<tr><td data-label="PC"><b>${esc(c.station||(c.host||"").split(".")[0]||c.ip)}</b><div class="small">${esc(c.ip)}</div></td>
  <td data-label="Browser">${esc(c.browser||"–")}</td><td data-label="Status">${lab[c.state]||""}${c.reason?`<div class="small">${esc(c.reason)}</div>`:""}</td>
  <td class="small" data-label="Zuletzt">${esc((c.ok||c.fail||"").replace("T"," "))}</td></tr>`,["PC","Browser","Status","Zuletzt"]):'<p class="empty">Noch keine HTTPS-Verbindungen von anderen PCs seit dem Start des Dienstes.</p>'}
// ---- Navigation (links, aufklappbare Gruppen) ----
/* Navigation 2.0.3: sechs Kategorien wie in Enterprise-Anwendungen, mit Symbolen */
const NAV=[["Übersicht",[["ov-card","Übersicht","home"],["top-grid","Dienst & Standarddrucker","sliders"],["q-card","Warteschlange","queue"],["jobs-card","Letzte Drucke","list"]]],
 ["Drucker",[["raw-card","Etikettendrucker","tag"],["sys-card","Büro-Drucker (CUPS)","printer"],["search-card","Drucker suchen","search"]]],
 ["Arbeitsplätze",[["st-card","Arbeitsplätze","desk"],["pc-card","PCs","pc"],["stats-card","Statistik","chart"]]],
 ["Praxis",[["px-card","Praxis-Stammdaten","bld"],["spg-card","Statusseite","status"],["tk-card","Support-Ticket","ticket"]]],
 ["Einstellungen",[["fx-card","Funktionen","sliders"],["sec-card","Sicherheit","lock"],["al-card","Benachrichtigungen","bell"],["rmm-card","Überwachung (RMM)","pulse"],["net-card","Netzwerk","net"]]],
 ["System",[["bk-card","Sicherung","save"],["upd-card","Update","refresh"],["tls-card","Zertifikate","cert"],["doc-card","Diagnose","pulse"],["audit-card","Logs","doc"],["info-card","Info","info"]]]];
/* Bereiche zusammenlegen (Sicherheit + Check, Zertifikate + Verteilen, Logs + Systemlog), „Etikett prüfen“ entfällt */
function layoutInit(){const sub=(id,into,first)=>{const a=$(id),b=$(into);if(!a||!b)return;a.classList.add("sub-card");a.classList.remove("adv");
  first?b.insertBefore(a,b.querySelector(":scope>h2")?b.querySelector(":scope>h2").nextSibling:b.firstChild):b.appendChild(a)};
 sub("sc-card","sec-card",true);sub("ca-card","tls-card",false);
 const pv=$("pv-card");if(pv)pv.style.display="none";
 const au=$("audit-card"),lg=$("log-card");if(au&&lg){const h=au.querySelector("h2");
  const tb=document.createElement("div");tb.className="tabs";tb.innerHTML=`<button class="on" data-tab="a">${esc(T("Aktivität"))}</button><button data-tab="s">${esc(T("Systemlog"))}</button>`;
  [...au.children].forEach(c=>{if(c!==h)c.classList.add("tab-a")});h.classList.add("tab-a-h");h.after(tb);
  lg.classList.add("sub-card","tab-s","tab-off");lg.classList.remove("adv");au.appendChild(lg);
  tb.addEventListener("click",e=>{const t=e.target.closest("button");if(!t)return;tb.querySelectorAll("button").forEach(x=>x.classList.toggle("on",x===t));const sys=t.dataset.tab==="s";
   au.querySelectorAll(".tab-a").forEach(x=>x.classList.toggle("tab-off",sys));lg.classList.toggle("tab-off",!sys);h.querySelector(".btns")&&(h.querySelector(".btns").style.visibility=sys?"hidden":"");
   if(sys)loadLogs()})}}
layoutInit();
function navInit(){let closed=[];try{closed=JSON.parse(localStorage.getItem("lp-nav")||"[]")}catch(e){}
 $("side").innerHTML=NAV.map(([g,items],i)=>`<details data-g="${i}"${closed.includes(i)?"":" open"}><summary>${esc(g)}</summary>${items.map(([id,l,icn])=>`<a href="#${id}" data-id="${id}">${ic(icn||"more")}<span>${esc(T(l))}</span></a>`).join("")}</details>`).join("");
 $("side").addEventListener("toggle",e=>{if(NAV_FIT)return;const c=[...$("side").querySelectorAll("details")].filter(d=>!d.open).map(d=>+d.dataset.g);try{localStorage.setItem("lp-nav",JSON.stringify(c))}catch(e){}},true);
 $("side").addEventListener("click",e=>{const a=e.target.closest("a");if(!a)return;e.preventDefault();const el=$(a.dataset.id);if(el){catOpenFor(el);window.scrollTo({top:el.getBoundingClientRect().top+scrollY-12,behavior:"smooth"})}});
 const obs=new IntersectionObserver(es=>{es.forEach(x=>{if(x.isIntersecting){$("side").querySelectorAll("a").forEach(a=>a.classList.toggle("on",a.dataset.id===x.target.id))}})},{rootMargin:"-10% 0px -75% 0px"});
 NAV.forEach(([,items])=>items.forEach(([id])=>{const el=$(id);if(el)obs.observe(el)}));
 const place=()=>{const h=document.querySelector("header").getBoundingClientRect().bottom;$("side").style.top=Math.max(12,h+12)+"px";
  $("side").querySelectorAll("a").forEach(a=>{const el=$(a.dataset.id);a.classList.toggle("off",!el||(getComputedStyle(el).display==="none"&&!el.classList.contains("pg-hide")))})};
 addEventListener("scroll",place,{passive:true});addEventListener("resize",place);setInterval(place,2000);place()}
navInit();
/* Punkt 9: kein Scrollbalken in der Navigation – passt sie nicht ins Fenster, bleiben nur die aktive und die zuletzt geöffnete Kategorie offen */
let NAV_FIT=false,NAV_LAST=null;
function navFit(){const sd=$("side");if(!sd||getComputedStyle(sd).display==="none")return;NAV_FIT=true;
 let closed=[];try{closed=JSON.parse(localStorage.getItem("lp-nav")||"[]")}catch(e){}
 const ds=[...sd.querySelectorAll("details")];ds.forEach(d=>d.open=!closed.includes(+d.dataset.g));
 if(sd.scrollHeight>sd.clientHeight+1){const act=sd.querySelector("a.on,summary.on"),ag=act?act.closest("details"):null;
  ds.forEach(d=>{if(d!==ag&&d!==NAV_LAST&&sd.scrollHeight>sd.clientHeight+1)d.open=false})}
 setTimeout(()=>NAV_FIT=false,0)}
$("side").addEventListener("click",e=>{const d=e.target.closest("details");if(d&&e.target.closest(".chv,summary"))NAV_LAST=d;setTimeout(navFit,0)},true);
addEventListener("resize",()=>{clearTimeout(navFit.t);navFit.t=setTimeout(navFit,150)});setTimeout(navFit,300);
/* Hauptseite in Kategorien (auf-/zuklappbar, Zustand pro Browser gespeichert) */
const CAT_DEFAULT_OPEN=[0,1];
function catState(){try{const v=JSON.parse(localStorage.getItem("lp-cat")||"null");if(Array.isArray(v))return v}catch(e){}return CAT_DEFAULT_OPEN}
function catSave(){const open=[...document.querySelectorAll("main .cat")].filter(c=>!c.classList.contains("closed")).map(c=>+c.dataset.g);
 try{localStorage.setItem("lp-cat",JSON.stringify(open))}catch(e){}}
function catInit(){const main=document.querySelector("main"),open=catState();
 const bar=document.createElement("div");bar.className="cat-bar adv";
 bar.innerHTML=`<button onclick="catAll(true)">${esc(T("Alle aufklappen"))}</button><button onclick="catAll(false)">${esc(T("Alle zuklappen"))}</button>`;
 main.appendChild(bar);
 NAV.forEach(([g,items],i)=>{const tops=[];
  items.forEach(([id])=>{let el=$(id);if(!el||id==="q-card")return;while(el.parentElement&&el.parentElement!==main)el=el.parentElement;if(!tops.includes(el))tops.push(el)});
  if(!tops.length)return;
  const c=document.createElement("section");c.className="cat adv"+(open.includes(i)?"":" closed");c.dataset.g=i;
  c.innerHTML=`<button class="cat-h" aria-expanded="${open.includes(i)}"><svg class="ic chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg><span class="cat-t">${esc(T(g))}</span><span class="cat-i" id="cat-i-${i}"></span><span class="cat-n">${items.map(x=>esc(T(x[1]))).join(" · ")}</span></button><div class="cat-b"></div>`;
  tops.forEach(t=>c.querySelector(".cat-b").appendChild(t));main.appendChild(c)});
 main.addEventListener("click",e=>{const h=e.target.closest(".cat-h");if(!h)return;const c=h.parentElement;
  c.classList.toggle("closed");h.setAttribute("aria-expanded",!c.classList.contains("closed"));catSave();
  if(!c.classList.contains("closed")&&c.dataset.g==="5"&&typeof loadDoctor==="function")loadDoctor().catch(()=>{})})}
function catAll(o){document.querySelectorAll("main .cat").forEach(c=>{c.classList.toggle("closed",!o);c.querySelector(".cat-h").setAttribute("aria-expanded",o)});catSave()}
function catOpenFor(el){const c=el.closest&&el.closest(".cat");if(c&&c.classList.contains("closed")){c.classList.remove("closed");c.querySelector(".cat-h").setAttribute("aria-expanded","true");catSave()}}
function catInfo(){if(!S)return;const set=(i,t,cl)=>{const e=$("cat-i-"+i);if(e){e.textContent=t;e.className="cat-i"+(cl?" "+cl:"")}};
 const ps=[...(S.raw||[]),...(S.system||[])],bad=ps.filter(p=>!["Available","Printing"].includes(p.status)).length;
 set(1,bad?`${bad} ${T(bad===1?"Störung":"Störungen")}`:`${ps.length} ${T("Drucker")}`,bad?"bad":"");
 set(0,S.queue&&S.queue.length?`${S.queue.length} ${T("wartend")}`:"",S.queue&&S.queue.length?"warn":"");
 const st=(S.stations||[]).length;set(2,st?`${st} ${T("Arbeitsplätze")}`:"","");
 const px=S.praxis||{};set(3,px.name||"","");
 set(5,S.update&&S.update.available?`${T("Update")} ${S.update.latest}`:"",S.update&&S.update.available?"warn":"")}
catInit();
async function odo(n,w){const txt=w==="head"?"Druckkopf-Zähler auf 0 setzen? (nur nach dem Einbau eines neuen Druckkopfs)":"Zähler „seit Reinigung“ auf 0 setzen?";
 if(!await cfAsk("Zähler zurücksetzen",txt,"Auf 0 setzen",true))return;try{await api("/ui/api/odometer",{name:n,reset:w});toast("Zähler zurückgesetzt");loadStats()}catch(e){toast(e.message,false)}}
// ---- Sicherung ----
async function backup(){try{const r=await api("/ui/api/backup",{password:$("bk-pw").value});const bin=Uint8Array.from(atob(r.data),c=>c.charCodeAt(0));
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([bin],{type:"application/octet-stream"}));a.download=r.name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 toast("Sicherung heruntergeladen"+($("bk-pw").value?" (verschlüsselt)":" – enthält Passwort-Hash und HTTPS-Schlüssel, sicher aufbewahren"))}catch(e){toast(e.message,false)}}
async function restore(){const f=$("rs-file").files[0];if(!f)return toast("Bitte eine Sicherungsdatei wählen",false);
 if(!await cfAsk("Sicherung wiederherstellen","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt.","Wiederherstellen",true))return;
 const buf=new Uint8Array(await f.arrayBuffer());let s="";for(let i=0;i<buf.length;i+=32768)s+=String.fromCharCode.apply(null,buf.subarray(i,i+32768));
 try{const r=await api("/ui/api/restore",{data:btoa(s),password:$("rs-pw").value});
  toast(`Wiederhergestellt: ${r.restored.length} Dateien vom ${(r.manifest.created||"").replace("T"," ")}`+(r.restart?" – Dienst startet neu…":""));
  setTimeout(()=>location.reload(),r.restart?6000:1500)}catch(e){toast(e.message,false)}}
// ---- Update ----
let UPD=null;
async function renderUpdate(check){const e=$("upd");if(check)e.innerHTML='<p class="empty">prüfe GitHub…</p>';
 const u=await api("/ui/api/update"+(check?"?check=1":"")).catch(x=>({error:x.message}));UPD=u;
 if(!u.repo){e.innerHTML=`<p class="hint">Updates sind aus. Auf dem Gerät einmalig das GitHub-Repository eintragen:<br><code>sudo linprint config set update.repo LinPrint/LinPrint</code></p>`;return u}
 e.innerHTML=`<div class="kv"><span>Installiert</span><span>${esc(u.current)}</span><span>Neueste</span><span>${esc(u.latest||"–")}</span>
  <span>Repository</span><span><code>${esc(u.repo)}</code></span><span>Geprüft</span><span>${esc((u.checked||"noch nie").replace("T"," "))}</span>
  <span>Kanal</span><span class="btns"><button class="${(S.update_channel||"stable")==="stable"?"pri":""}" onclick="${(S.update_channel||"stable")==="stable"?"":"setChannel('stable')"}">Stabil</button><button class="${S.update_channel==="test"?"pri":""}" onclick="${S.update_channel==="test"?"":"setChannel('test')"}">Test</button>
   ${u.prerelease?` <span class="tag">Vorabversion</span>`:""}</span></div>
  ${u.error?`<div class="alert bad" style="margin-top:10px">${esc(u.error)}</div>`:""}${u.info?`<div class="alert ok" style="margin-top:10px">${esc(u.info)}</div>`:""}
  ${u.available?`<div class="alert" style="margin-top:10px">Version ${esc(u.latest)} ist verfügbar.</div>${u.notes?`<h4>Änderungen</h4><div class="notes">${mdLite(u.notes)}</div>`:""}
   <div style="margin-top:10px"><button class="pri" id="upd-btn" onclick="doUpdate()">Jetzt aktualisieren</button></div>`:(u.latest?`<div class="alert ok" style="margin-top:10px">LinPrint ist aktuell.</div>`:"")}
  <div class="vpick" id="vpick"><h4>Bestimmte Version installieren</h4>
   <p class="hint">Zum Beispiel zuerst auf eine Zwischenversion statt direkt auf die neueste – oder zurück auf eine ältere Version.</p>
   <div class="btns"><button onclick="loadVersions()" id="v-load">Verfügbare Versionen anzeigen</button></div><div id="v-list"></div></div>${updHist(u)}`;return u}
function updHist(u){const h=u.history||[],b=u.backups||[];if(!h.length&&!b.length)return"";
 const sy={ok:'<span class="st ok">✓</span>',rollback:'<span class="st warn">↺</span>',failed:'<span class="st bad">✗</span>'};
 const via={web:"über Weboberfläche",shell:"über Shell",deb:"über Debian-Paket",rollback:"Rollback","auto-rollback":"automatisches Rollback"};
 return `<details class="uh"><summary>${esc(T("Update-Verlauf"))} (${h.length})</summary><div class="tw"><table>${h.map(x=>`<tr><td style="width:24px">${sy[x.result]||"·"}</td><td class="small">${esc((x.t||"").replace("T"," "))}</td>
  <td><b>${esc(x.from)} → ${esc(x.to)}</b></td><td class="small">${esc(T(via[x.via]||x.via))}${x.user?" · "+esc(x.user):""}${x.note?"<br>"+esc(x.note):""}</td></tr>`).join("")}</table></div>
  ${b.length?`<h4>${esc(T("Sicherungen vor Updates"))}</h4><p class="hint">${b.map(x=>esc(x.name)+" · "+Math.round(x.size/1024)+" KB").join("<br>")}<br>${esc(T("Zurückspielen in der Shell:"))} <code>sudo linprint backup restore /opt/linprint/backups/…</code></p>`:""}</details>`}
async function loadVersions(){const box=$("v-list");box.innerHTML='<p class="empty">frage GitHub…</p>';
 let r;try{r=await api("/ui/api/update/releases")}catch(e){box.innerHTML=`<div class="alert bad">${esc(e.message)}</div>`;return}
 if(!r.releases.length){box.innerHTML='<p class="hint">Auf GitHub ist noch keine Version veröffentlicht.</p>';return}
 const cmp=(a,b)=>{const x=a.split(".").map(Number),y=b.split(".").map(Number);for(let i=0;i<3;i++){if((x[i]||0)!==(y[i]||0))return (x[i]||0)-(y[i]||0)}return 0};
 VREL=r.releases;$("v-load").style.display="none";
 box.innerHTML=`<label>Version<select id="v-sel" onchange="showVer()">${r.releases.map(v=>{const c=cmp(v.tag,r.current);
  return `<option value="${esc(v.tag)}"${c===0?" disabled":""}>${esc(v.tag)} · ${esc(v.date)} · ${c===0?"installiert":c>0?"neuer":"älter (Downgrade)"}${v.prerelease?" · Vorabversion":""}</option>`}).join("")}</select></label>
  <div id="v-info"></div><div class="btns" style="margin-top:10px"><button class="pri" id="v-btn" onclick="installVer()">Diese Version installieren</button></div>`;
 const first=r.releases.find(v=>cmp(v.tag,r.current)!==0);if(first)$("v-sel").value=first.tag;showVer()}
let VREL=[];
/* Release-Notizen: nur **fett**, `code` und Listen – alles andere bleibt Text */
function mdLite(t){return String(t||"").split(/\r?\n/).map(l=>{let h=esc(l).replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/`([^`]+)`/g,"<code>$1</code>");
 if(/^\s*[-*] /.test(l))h="• "+h.replace(/^\s*[-*] /,"");if(/^#+ /.test(l))h="<b>"+h.replace(/^#+ /,"")+"</b>";return h}).join("<br>")}
function showVer(){const v=VREL.find(x=>x.tag===$("v-sel").value);if(!v)return;const down=S&&v.tag.split(".").map(Number).join(".")&&((a,b)=>{const x=a.split(".").map(Number),y=b.split(".").map(Number);for(let i=0;i<3;i++){if((x[i]||0)!==(y[i]||0))return (x[i]||0)<(y[i]||0)}return false})(v.tag,S.version);
 $("v-info").innerHTML=(down?`<div class="alert warn" style="margin-top:10px"><b>Downgrade auf ${esc(v.tag)}:</b> Funktionen der neueren Version fallen weg. Einstellungen, Drucker und Statistik bleiben erhalten; Einstellungen, die nur die neuere Version kennt, werden ignoriert.</div>`:"")
  +(v.notes?`<h4>Änderungen in ${esc(v.tag)}</h4><div class="notes">${mdLite(v.notes)}</div>`:"")}
function installVer(){const v=$("v-sel").value;if(v)doUpdate(v)}
const checkUpdate=()=>renderUpdate(true).then(load);
function openUpdate(){$("upd").scrollIntoView({behavior:"smooth"});renderUpdate(false)}
async function doUpdate(ver){const down=ver&&$("v-info")&&$("v-info").querySelector(".warn");
 const to=ver||(UPD&&UPD.latest)||"",rk=(UPD&&UPD.risk)||{};
 const li=[T("Vorher wird automatisch gesichert (Einstellungen + Programm, die letzten 3 bleiben)."),T("Der Druckdienst ist einige Sekunden nicht erreichbar."),
  T("Läuft die neue Version nicht, geht LinPrint automatisch auf {0} zurück.").replace("{0}",S.version)];
 if(rk.queue)li.push("⚠ "+T("{0} wartende Aufträge gehen beim Neustart verloren.").replace("{0}",rk.queue));
 if(rk.reprint)li.push(T("„Nochmals drucken“ ist nach dem Neustart leer ({0} Aufträge).").replace("{0}",rk.reprint));
 if(!await cfAsk(down?"Downgrade bestätigen":"Update bestätigen",`<table><tr><td>${esc(T("Version"))}</td><td class="o">${esc(S.version)}</td><td class="a">→</td><td class="n">${esc(to)}</td></tr></table>
  <div class="hint">${li.map(esc).join("<br>")}</div>`,down?"Downgrade installieren":"Jetzt aktualisieren",!!down||!!rk.queue,true))return;
 const b=ver?$("v-btn"):$("upd-btn"),lbl=b.textContent;b.disabled=true;b.textContent="Wird installiert…";
 const box=document.createElement("div");box.className="updprog";box.id="updprog";
 box.innerHTML=`<div class="up-h"><b id="up-t">Update wird vorbereitet</b><span id="up-p">0 %</span></div><div class="up-bar"><div id="up-f"></div></div><div class="up-s small" id="up-s"></div>`;
 b.parentNode.after(box);const set=(p,t,cls)=>{$("up-f").style.width=p+"%";$("up-p").textContent=p+" %";if(t)$("up-t").textContent=t;if(cls)box.className="updprog "+cls};
 let target="",steps=[];const show=(fin)=>{$("up-s").innerHTML=steps.map((x,i)=>(i<steps.length-1||fin?"✓ ":"… ")+esc(x)).join("<br>")};
 const log=t=>{if(t&&!steps.includes(t)){steps.push(t);show(false)}};
 try{const r=await api("/ui/api/update",ver?{version:ver}:{});target=r.target||""}catch(e){toast(e.message,false);set(0,"Update fehlgeschlagen: "+e.message,"bad");b.disabled=false;b.textContent=lbl;return}
 let restarting=false,t0=Date.now();
 (async function poll(){let u=null;try{const x=await fetch("/ui/api/update/progress",{cache:"no-store"});if(x.ok)u=await x.json()}catch(e){}
  if(u&&u.current===target&&target&&(restarting||!u.running)&&u.current!==S.version){set(100,"Fertig – LinPrint "+target+" läuft","ok");log("Dienst neu gestartet");show(true);b.textContent="Installiert";
   $("upd").querySelectorAll(".alert:not(.ok):not(.bad)").forEach(x=>{if(!x.closest(".updprog"))x.style.display="none"});setTimeout(()=>location.reload(),2500);return}
  if(u&&!restarting){if(u.error){set(u.pct||0,"Update fehlgeschlagen: "+u.error,"bad");toast(u.error,false);b.disabled=false;b.textContent=lbl;return}
   if(u.steps&&u.steps.length){steps=u.steps.slice();show(false)}set(u.pct,u.step);if(!u.running&&u.version){if(u.restart){restarting=true}else{set(100,u.step,"ok");return}}}
  else if(!u){restarting=true}
  if(restarting){const p=Math.min(99,92+Math.floor((Date.now()-t0)/1500));set(p,"Dienst startet neu – bitte warten …")}
  if(Date.now()-t0>180000){set(99,"Der Dienst antwortet nicht – bitte Seite neu laden","bad");return}
  setTimeout(poll,restarting?1500:400)})()}
let LOG_N=25,LOG_L=[];
async function loadLogs(){const r=await fetch("/ui/api/logs");if(r.status===401)return;LOG_L=(await r.text()).replace(/\n$/,"").split("\n");logRender()}
function logRender(){const e=$("logs"),n=Math.min(LOG_N,LOG_L.length);e.textContent=LOG_L.slice(-n).join("\n");e.scrollTop=e.scrollHeight;
 $("logs-more").innerHTML=`<span>${esc(T("Letzte {0} von {1} Zeilen").replace("{0}",n).replace("{1}",LOG_L.length))}</span><span>`+
  (LOG_L.length>LOG_N?`<button onclick="LOG_N+=100;logRender()">${esc(T("Mehr anzeigen"))}</button>`:"")+(LOG_N>25?` <button onclick="LOG_N=25;logRender()">${esc(T("Nur die letzten 25"))}</button>`:"")+`</span>`}
async function loadDoctor(){$("doc").innerHTML='<p class="empty">prüfe…</p>';const r=await api("/ui/api/doctor");
 $("doc").innerHTML=`<div class="tw"><table>${r.checks.map(c=>`<tr><td class="st ${c.level}" style="width:28px">${ic(c.level==="ok"?"check":c.level==="warn"?"warn":"x")}</td><td>${esc(c.check)}</td><td class="small">${esc(c.detail)}</td></tr>`).join("")}</table></div>`}
async function act(fn,okmsg){try{const r=await fn();if(okmsg)toast(okmsg);await load();return r}catch(e){toast(e.message,false)}}
const saveDefaults=async()=>{const d={document:$("d-doc").value,label:$("d-label").value};
 if(await cfChange("Standarddrucker",[["Standard Etikett",S.defaults.label||"",d.label],["Standard Dokument",S.defaults.document||"",d.document]]))act(()=>api("/ui/api/defaults",d),"Gespeichert")};
/* Drucker entfernen – überall mit rotem Warnfenster (auch in der vereinfachten Ansicht) */
function delPrinter(n,type){const li=[],q=(S.queue||[]).filter(x=>x.printer===n).length,st=(S.stations||[]).filter(s=>s.label===n||s.document===n).map(s=>s.name);
 if(S.defaults.label===n)li.push(T("Ist der Standard-Etikettendrucker – Aufträge ohne Druckerangabe schlagen danach fehl, bis ein neuer Standard gewählt ist."));
 if(S.defaults.document===n)li.push(T("Ist der Standard-Dokumentdrucker."));
 if(st.length)li.push(T("Wird von Arbeitsplätzen genutzt: {0} – diese drucken danach auf den Standarddrucker.").replace("{0}",st.join(", ")));
 if(q)li.push(T("{0} wartende Aufträge gehen verloren.").replace("{0}",q));
 if(type==="system")li.push(T("Die CUPS-Warteschlange wird gelöscht."));
 li.push(T("Der Drucker selbst wird nicht verändert – er kann jederzeit wieder hinzugefügt werden."));
 cfAsk("Drucker entfernen",`<p><b>${esc(n)}</b></p><div class="hint">${li.map(x=>"• "+esc(x)).join("<br>")}</div>`,"Entfernen",true,true)
 .then(o=>o&&act(()=>api(type==="system"?"/ui/api/cups/delete":"/ui/api/printers/delete",{name:n}),"Entfernt"))}
const testPrint=(n,k)=>act(async()=>{const r=await api("/ui/api/test",{printer:n,type:k,label:k!=="zpl"&&n===S.defaults.label});jobToast(r.job)});
// ---- Mitschnitt ----
function capText(){const u=S.capture_until*1000;return u>Date.now()?`<b style="color:#d9480f">aktiv</b> bis ${new Date(u).toLocaleTimeString("de-CH",{hour:"2-digit",minute:"2-digit"})} <button onclick="setCapture(0)">Stoppen</button>`
 :`aus <button onclick="setCapture(60)" title="Protokolliert alle Anfragen an die Druck-API (ohne Patientendaten)">60 Min. starten</button>`}
const setCapture=m=>act(()=>api("/ui/api/capture",{minutes:m}),m?"Mitschnitt läuft – jetzt im Befundportal drucken, Ergebnis unten im Log":"Mitschnitt beendet").then(loadLogs);
// ---- Konto ----
function openAccount(){$("a-user").value=S.user;$("a-cur").value=$("a-pw").value=$("a-pw2").value="";pwStrength();adlg.showModal()}
async function saveAccount(){try{await api("/ui/api/account",{user:$("a-user").value,current:$("a-cur").value,password:$("a-pw").value,password2:$("a-pw2").value});adlg.close();toast("Konto gespeichert");load()}catch(e){toast(e.message,false)}}
// ---- Zebra ----
let ZN="";
async function openZebra(name){ZN=name;$("z-title").textContent="Zebra verwalten: "+name;$("z-body").innerHTML='<p class="empty">Verbinde mit dem Drucker…</p>';zdlg.showModal();
 const d=await api("/ui/api/zebra?name="+encodeURIComponent(name)).catch(e=>({reachable:false,error:e.message}));
 if(!d.reachable){$("z-body").innerHTML=`<div class="alert bad">Drucker nicht erreichbar: ${esc(d.error||"")}</div>`;return}
 const st=d.status,v=Object.fromEntries(d.vars.map(x=>[x.key,x.value])),i=d.info||{};
 const stat=!st?`<div class="alert">Status nicht verfügbar</div>`:st.problems.length?`<div class="alert bad">${ic("warn")} ${esc(st.problems.join(" · "))}</div>`:`<div class="alert ok">${ic("check")} Bereit</div>`;
 const num=x=>x?String(parseFloat(x)):"";const pm=(v["ezpl.print_method"]||"").toLowerCase(),mt=(v["ezpl.media_type"]||"").toLowerCase();
 $("z-body").innerHTML=`${stat}<div class="kv"><span>Modell</span><span>${esc(i.model||"–")}</span><span>Firmware</span><span>${esc(i.firmware||v["appl.name"]||"–")}</span>
 <span>Auflösung</span><span>${esc(i.dpi||"–")} dpi</span>${d.vars.filter(x=>x.value&&!["appl.name"].includes(x.key)).map(x=>`<span>${esc(x.label)}</span><span>${esc(x.value)}</span>`).join("")}</div>
 <h4>Aktionen</h4><div class="acts">${[["calibrate","Kalibrieren"],["feed","Vorschub"],["config","Konfig-Etikett"],["pause","Pause"],["resume","Fortsetzen"],["cancel","Aufträge löschen"],["reset","Neustart"]]
  .map(([a,l])=>`<button type="button" onclick='zAction("${a}")'>${l}</button>`).join("")}</div>
 <h4>Einstellungen</h4><div class="two">
 <label>Druckdichte (0–30)<input id="z-dark" type="number" min="0" max="30" value="${esc(num(v["print.tone"]))}"></label>
 <label>Geschwindigkeit (ips)<input id="z-speed" type="number" min="1" max="14" value="${esc(num(v["media.speed"]))}"></label>
 <label>Druckverfahren<select id="z-method"><option value="">unverändert</option><option value="direct" ${pm.includes("direct")?"selected":""}>Thermodirekt</option><option value="transfer" ${pm.includes("trans")?"selected":""}>Thermotransfer</option></select></label>
 <label>Medium<select id="z-media"><option value="">unverändert</option><option value="gap" ${mt.includes("gap")||mt.includes("web")?"selected":""}>Etiketten mit Lücke</option><option value="mark" ${mt.includes("mark")?"selected":""}>Schwarze Markierung</option><option value="continuous" ${mt.includes("cont")?"selected":""}>Endlos</option></select></label>
 <label>Druckbreite (Punkte)<input id="z-width" type="number" value="${esc(v["ezpl.print_width"]||"")}"></label>
 <label>Etikettenlänge (Punkte)<input id="z-len" type="number" placeholder="unverändert"></label></div>
 <div><button class="pri" type="button" onclick="zSave()">Im Drucker speichern</button></div>
 <h4>ZPL-/SGD-Konsole</h4><textarea id="z-cmd" rows="3" placeholder='z.B. ! U1 getvar "ip.addr"'></textarea>
 <div><button type="button" onclick="zSend()">Senden</button></div><pre id="z-out" style="display:none"></pre>`}
async function zAction(a){if(["cancel","reset"].includes(a)&&!await cfAsk("Befehl an den Drucker",a==="reset"?"Drucker zurücksetzen?":"Aufträge im Drucker abbrechen?","Ausführen",true))return;try{await api("/ui/api/zebra/action",{name:ZN,action:a});toast("Befehl gesendet")}catch(e){toast(e.message,false)}}
async function zSave(){if(!await cfAsk("Druckereinstellungen speichern",T("Die Einstellungen werden an {0} gesendet und im Drucker dauerhaft gespeichert.").replace("{0}",ZN),"Speichern"))return;try{await api("/ui/api/zebra/settings",{name:ZN,darkness:$("z-dark").value,speed:$("z-speed").value,method:$("z-method").value,media:$("z-media").value,width:$("z-width").value,length:$("z-len").value});toast("Einstellungen gespeichert")}catch(e){toast(e.message,false)}}
async function zSend(){try{const r=await api("/ui/api/zebra/send",{name:ZN,zpl:$("z-cmd").value});const o=$("z-out");o.style.display="block";o.textContent=r.reply||"(keine Antwort)"}catch(e){toast(e.message,false)}}
// ---- Suche ----
async function startSearch(){try{await api("/ui/api/discover",{subnets:$("s-net").value});poll()}catch(e){toast(e.message,false)}}
async function poll(){clearTimeout(pollT);D=await api("/ui/api/discover");const bar=$("s-bar");
 $("s-btn").disabled=D.running;bar.style.display=D.running?"block":"none";bar.firstChild.style.width=(D.total?Math.round(100*D.progress/D.total):5)+"%";
 renderResults(D.results,D.running?`Suche läuft in ${esc(D.networks.join(", "))} und an USB …`:(D.finished?`${D.results.length} Gerät(e) gefunden.`:""));
 renderSimpleSearch();if(D.error)toast(D.error,false);if(D.running)pollT=setTimeout(poll,800);else if(D.finished)load()}
function renderResults(list,head){RES=list;if(!head&&!list.length){$("s-res").innerHTML="";return}
 $("s-res").innerHTML=`<p class="small">${head}</p>`+(list.length?table(list,(d)=>{const i=RES.indexOf(d);return `<tr><td><b>${esc(d.title)}</b>${d.label?'<span class="badge lab">Zebra/Etikett</span>':""}${d.office?`<span class="badge">${esc(d.office)} · ${esc(T("Büro"))}</span>`:""}<div class="small">${esc(d.name&&d.name!==d.title?d.name:"")} ${esc(d.host||"")}</div></td>
 <td>${esc(d.ip||d.device||(d.conn==="usb"?"USB (CUPS)":""))}<div class="small">${d.ports.length?"Ports "+d.ports.join(", "):""}</div></td>
 <td class="small">${esc(d.sources.join(", "))}</td>
 <td class="act">${d.configured?`<span class="badge on">eingerichtet: ${esc(d.configured)}</span>`:`<button class="pri" onclick="openAdd(RES[${i}])">Hinzufügen…</button>`}</td></tr>`},["Gerät","Adresse","Gefunden über"]):"")}
async function probe(){const ip=$("s-ip").value.trim();if(!ip)return;try{const r=await api("/ui/api/probe",{ip});const d=r.device;
 if(!d.reachable){toast(`${ip}: keine Druckerports erreichbar`,false);return}renderResults([d],"Ergebnis für "+esc(ip)+":")}catch(e){toast(e.message,false)}}
// ---- Hinzufügen ----
const radio=n=>document.querySelector(`input[name=${n}]:checked`).value;
function setKind(){const k=radio("kind"),c=radio("conn");$("k-raw").style.display=k==="raw"?"grid":"none";$("k-cups").style.display=k==="cups"?"grid":"none";
 $("c-net").style.display=c==="network"?"grid":"none";$("c-usb").style.display=c==="usb"?"flex":"none";if(c==="usb"&&!USB)loadUsb();
 $("f-hint").textContent=k==="raw"?"Für Zebra-Drucker (ZD410, ZD411, ZD421, …). Die Auflösung wird automatisch vom Drucker gelesen.":"Für Büro-/Dokumentdrucker. „Driverless“ passt für die meisten neueren Geräte."}
function setModels(list,sel){$("f-model").innerHTML=[{model:"everywhere",desc:"Driverless (IPP Everywhere / AirPrint) – empfohlen"},{model:"raw",desc:"Raw – Daten unverändert"},...list]
 .map(d=>`<option value="${esc(d.model)}" ${d.model===sel?"selected":""}>${esc(d.desc||d.model)}</option>`).join("")}
async function drivers(){const q=$("f-dq").value.trim();if(!q)return;try{const r=await api("/ui/api/drivers?q="+encodeURIComponent(q));
 setModels(r.drivers,r.drivers[0]&&r.drivers[0].model);toast(r.drivers.length+" Treiber gefunden",!!r.drivers.length)}catch(e){toast(e.message,false)}}
let ADD={};
function openAdd(d){ADD=d||{};const cupsOk=S.lpadmin&&S.cups_enabled;
 if(d.office&&!cupsOk&&d.suggest!=="raw")return cfAsk("Büro-/Dokumentdrucker",T("{0} ist ein Büro-/Dokumentdrucker. Dafür braucht LinPrint CUPS – unter Drucker → Büro-/Dokumentdrucker einschalten bzw. installieren.").replace("{0}",d.title),"Dorthin wechseln").then(o=>o&&pgShow("sys-card",true));
 const raw=d.suggest==="raw"||!cupsOk||(!(d.ip||d.uri)&&d.suggest!=="cups");
 document.querySelector(`input[name=kind][value=${raw?"raw":"cups"}]`).checked=true;
 document.querySelector(`input[name=conn][value=${d.device?"usb":"network"}]`).checked=true;
 document.querySelector("input[name=kind][value=cups]").disabled=!cupsOk;
 $("f-name").value=d.suggested_name||"";$("f-ip").value=d.ip||"";$("f-port").value=d.raw_port||9100;USB=null;$("f-test").textContent="";
 $("f-dev").innerHTML=d.device?`<option>${esc(d.device)}</option>`:"";
 $("f-lang").value=(d.label||d.device||!d.ip)?"zpl":"passthrough";$("f-dpi").value="auto";
 const u=d.uris||{};$("f-uri").value=u.ipps||u.ipp||u.usb||u.dnssd||u.socket||u.lpd||"";
 $("f-uris").innerHTML=Object.values(u).map(x=>`<option value="${esc(x)}">`).join("");setModels([],"everywhere");
 $("f-dq").value=(d.model||"").split(/[ ,]/).slice(0,2).join(" ");$("f-desc").value=d.title||"";$("f-loc").value="";
 $("f-def").value=(d.label&&!S.defaults.label)?"label":"";$("dlg-title").textContent=d.title?"Hinzufügen: "+d.title:"Drucker manuell hinzufügen";setKind();dlg.showModal()}
async function submitAdd(){const k=radio("kind"),b=$("f-ok");b.disabled=true;b.textContent="Wird eingerichtet…";
 try{const def=$("f-def").value;
  if(k==="raw"){const r=await api("/ui/api/printers/add",{name:$("f-name").value,conn:radio("conn"),ip:$("f-ip").value,port:$("f-port").value,device:$("f-dev").value,
   usb_id:ADD.usb_id||"",model:ADD.model||"",language:$("f-lang").value,dpi:$("f-dpi").value,set_default:def});toast(`Hinzugefügt (${r.printer.dpi} dpi)`)}
  else{const r=await api("/ui/api/cups/add",{name:$("f-name").value,uri:$("f-uri").value,model:$("f-model").value,description:$("f-desc").value,location:$("f-loc").value,set_default:def});toast("Angelegt als "+r.name)}
  dlg.close();await load();if(D&&D.results.length)poll()}catch(e){toast(e.message,false)}finally{b.disabled=false;b.textContent="Hinzufügen"}}
/* ================= 2.0.2: Navigation, Glocke, Funktionen, Info, Web-Konsole ================= */
IC.trash='<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>';
IC.bell='<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>';
IC.gray='<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor"/>';
IC.copy='<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>';
const SMALL=()=>!matchMedia("(min-width:1200px)").matches;
/* ---- Vereinfacht | Erweitert ---- */
$("b-mode").addEventListener("click",e=>{const b=e.target.closest("button");if(b&&!b.classList.contains("on"))toggleMode()});
/* ---- Seitenmodus (Desktop): links gewählt = rechts angezeigt (Variante A) ---- */
function pgOn(){return !SMALL()&&!document.body.classList.contains("simple")}
/* Inhalte der einzelnen Bereiche bei Bedarf laden (auch ohne Seitenmodus, z.B. auf dem Handy) */
function pgLoad(id,g){if(id==="doc-card"||(g===5&&!id))loadDoctor().catch(()=>{});if(id==="info-card"||(NAV[g]&&NAV[g][0]==="Info"&&!id))loadInfo();if(id==="net-card")loadNet();
 if(["sc-card","rmm-card","ca-card","tls-card","sec-card"].includes(id)||(!id&&NAV[g]&&["Einstellungen","System"].includes(NAV[g][0])))loadSec();if(id==="pc-card"||(NAV[g]&&NAV[g][0]==="Arbeitsplätze"&&!id))loadPcs()}
let PG_CUR=null;
function pgShow(sel,push){const b=document.body;b.classList.toggle("pages",pgOn());if(!pgOn()){PG_CUR=null;if(push&&sel&&$(sel)){catOpenFor($(sel));$(sel).scrollIntoView({behavior:"smooth"});pgLoad(sel,-1)}return}
 let g=0,id=null;if(sel&&/^g\d+$/.test(sel)){g=+sel.slice(1)}else if(sel&&$(sel)){id=sel;const it=NAV.findIndex(([,items])=>items.some(x=>x[0]===sel));g=it<0?0:it}
 if(!NAV[g])g=0;
 document.querySelectorAll("main .cat").forEach(c=>{const on=+c.dataset.g===g;c.classList.toggle("pg-on",on);c.classList.toggle("one",on&&!!id);c.classList.remove("closed")});
 NAV.forEach(([,items])=>items.forEach(([x])=>{const el=$(x);if(el&&x!=="q-card")el.classList.toggle("pg-hide",!!id&&x!==id&&NAV[g][1].some(y=>y[0]===x))}));
 document.querySelectorAll("main .cat:not(.pg-on) .pg-hide").forEach(e=>e.classList.remove("pg-hide"));
 $("side").querySelectorAll("a").forEach(a=>a.classList.toggle("on",a.dataset.id===id));
 $("side").querySelectorAll("summary").forEach(s=>s.classList.toggle("on",!id&&+s.parentElement.dataset.g===g));
 const d=$("side").querySelector(`details[data-g="${g}"]`);if(d)d.open=true;
 const h="#"+(id||"g"+g);if(push&&location.hash!==h)history.pushState(null,"",h);
 try{localStorage.setItem("lp-page",id||"g"+g)}catch(e){}
 const key=id||"g"+g;if(key===PG_CUR&&!push)return;   /* gleiche Seite (z.B. automatische Aktualisierung): Scrollposition bleibt */
 PG_CUR=key;if(typeof navFit==="function")setTimeout(navFit,0);window.scrollTo(0,0);const mn=document.querySelector("main");if(mn)mn.scrollTop=0;pgLoad(id,g)}
$("side").addEventListener("click",e=>{const sm=e.target.closest("summary"),a=e.target.closest("a");
 if(a&&a.id==="nav-ver"){e.preventDefault();e.stopImmediatePropagation();return pgShow("info-card",true)}
 if(!pgOn())return;
 if(sm&&!e.target.closest(".chv")){e.preventDefault();e.stopImmediatePropagation();pgShow("g"+sm.parentElement.dataset.g,true)}
 else if(a){e.preventDefault();e.stopImmediatePropagation();pgShow(a.dataset.id,true)}},true);
addEventListener("popstate",()=>pgShow(location.hash.slice(1)||"g0"));
matchMedia("(min-width:1200px)").addEventListener("change",()=>pgShow(location.hash.slice(1)||"g0"));
(function(){$("side").querySelectorAll("summary").forEach((s,i)=>{const t=s.textContent;s.innerHTML=`<span class="chv" title="${esc(T("Auf-/zuklappen"))}"></span><span class="sg">${esc(t)}</span><span class="nb" id="nb-${i}"></span>`});
 $("side").querySelectorAll(".chv").forEach(c=>c.addEventListener("click",e=>{e.preventDefault();e.stopPropagation();const d=c.closest("details");d.open=!d.open},true));
 const v=document.createElement("a");v.id="nav-ver";v.href="#info-card";v.dataset.id="nav-ver";$("side").appendChild(v);
 let start=location.hash.slice(1);if(!start){try{start=localStorage.getItem("lp-page")||"g0"}catch(e){start="g0"}}pgShow(start);
 if(pgOn())setTimeout(()=>window.scrollTo(0,0),50)})();
/* Ohne Seitenmodus (Handy, schmale Fenster): Bereiche laden, sobald sie sichtbar werden */
(function(){const seen=new Set();const ob=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting&&!pgOn()&&!seen.has(e.target.id)){seen.add(e.target.id);pgLoad(e.target.id,-1)}}));
 ["info-card","pc-card","doc-card","net-card","sc-card","ca-card","rmm-card","tls-card"].forEach(i=>{const el=$(i);if(el)ob.observe(el)})})();
const _catInfo=catInfo;catInfo=function(){_catInfo();if(!S)return;NAV.forEach((_,i)=>{const src=$("cat-i-"+i),n=$("nb-"+i);if(!n)return;
 const cl=src?(src.className.match(/\b(bad|warn)\b/)||[])[1]:"";n.textContent=cl?src.textContent:"";n.className="nb"+(cl?" "+cl:"")})};
/* ---- Glocke ---- */
function ntRender(){const L=(S&&S.notices)||[],prob=L.filter(n=>n.level!=="info").length,inf=L.length-prob;
 $("nt-n").hidden=!prob;$("nt-n").textContent=prob;$("nt-d").hidden=!inf;
 $("b-bell").title=T("Meldungen")+(L.length?` · ${prob} ${T(prob===1?"Problem":"Probleme")} · ${L.length} ${T("Meldungen gesamt")}`:"");
 $("b-bell").classList.toggle("on",$("nt").classList.contains("open"));
 $("nt").innerHTML=`<div class="ph">${esc(T("Meldungen"))} <span>${prob} ${esc(T(prob===1?"Problem":"Probleme"))} · ${inf} ${esc(T(inf===1?"Info":"Infos"))}</span>${L.length?`<button onclick="ntDismiss('',true)">${esc(T("Alle löschen"))}</button>`:""}</div>`+
  (L.length?L.map(n=>`<div class="it ${n.level}"><div class="ic2"></div><div class="bd"><b>${esc(T(n.title))}</b>${n.text?`<span>${esc(T(n.text))}</span>`:""}${n.link?`<div class="ac"><a onclick='ntGo(${J(n.link)})'>${esc(T("Öffnen"))} →</a></div>`:""}</div><button class="x" title="${esc(T("Löschen"))}" onclick='ntDismiss(${J(n.id)})'>×</button></div>`).join(""):`<p class="empty">${esc(T("Keine Meldungen – alles in Ordnung."))}</p>`)+
  (prob?`<div class="pf">${esc(T("Gelöschte Probleme erscheinen wieder, wenn sie erneut auftreten."))}</div>`:"")}
function ntToggle(o){const e=$("nt");e.classList.toggle("open",o===undefined?!e.classList.contains("open"):o);ntRender()}
function ntGo(id){ntToggle(false);pgShow(id,true)}
async function ntDismiss(id,all){try{await api("/ui/api/notices/dismiss",{id,all:!!all});await load()}catch(e){toast(e.message,false)}}
document.addEventListener("click",e=>{if($("nt").classList.contains("open")&&!e.target.closest("#nt,#b-bell"))ntToggle(false)});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&$("nt").classList.contains("open"))ntToggle(false)});
/* ---- Bestätigungsfenster ---- */
let CF_RES=null;
/* Bestätigungsfenster statt Browser-Dialog: cfAsk(Titel, Text/HTML, Knopf, rot) → Promise<bool> */
function cfAsk(title,body,ok,red,html){return new Promise(res=>{if(CF_RES)CF_RES(false);CF_RES=res;
 const b=html?body:esc(T(body)).replace(/\n/g,"<br>");
 const d=cfOpen(`<h3>${esc(T(title))}</h3><div class="bd">${b}</div><div class="ft"><button class="focus" onclick="cfDone(false)">${esc(T("Abbrechen"))}</button><button class="${red?"del":"pri"}" onclick="cfDone(true)">${esc(T(ok||"Bestätigen"))}</button></div>`,red);
 d.onclose=()=>{if(CF_RES){const r=CF_RES;CF_RES=null;r(false)}}})}
/* „×“ in Eingabefeldern: leert das Feld mit einem Klick (Text, E-Mail, Telefon, Suche, Mehrzeilig) */
(function(){const ok=e=>e&&!e.readOnly&&!e.disabled&&(e.tagName==="TEXTAREA"||(e.tagName==="INPUT"&&/^(text|search|email|tel|url|)$/.test(e.getAttribute("type")||"")))&&!e.closest("#con");
 let cur=null,b=null;const mk=()=>{b=document.createElement("button");b.id="xclr";b.type="button";b.textContent="×";b.title=T("Feld leeren");b.tabIndex=-1;
  b.addEventListener("mousedown",ev=>ev.preventDefault());b.addEventListener("click",()=>{if(!cur)return;cur.value="";cur.dispatchEvent(new Event("input",{bubbles:true}));cur.dispatchEvent(new Event("change",{bubbles:true}));cur.focus();place()})};
 function place(){if(!b)mk();const host=cur&&(cur.closest("dialog[open]")||document.body);if(!cur||!cur.value){b.style.display="none";return}
  if(b.parentNode!==host)host.appendChild(b);const r=cur.getBoundingClientRect();if(!r.width){b.style.display="none";return}
  b.style.display="flex";b.style.left=(r.right-28)+"px";b.style.top=(cur.tagName==="TEXTAREA"?r.top+6:r.top+(r.height-22)/2)+"px"}
 document.addEventListener("focusin",e=>{if(ok(e.target)){cur=e.target;place()}});
 document.addEventListener("input",e=>{if(e.target===cur)place()});
 document.addEventListener("focusout",e=>{if(e.target===cur)setTimeout(()=>{if(document.activeElement!==cur){cur=null;if(b)b.style.display="none"}},120)});
 document.addEventListener("scroll",()=>{if(cur)place()},true);window.addEventListener("resize",()=>{if(cur)place()})})();
/* Bestätigung durch Eintippen eines Worts (z.B. „restart“) – Knopf erst danach aktiv */
function cfAskType(title,body,word,ok){return new Promise(res=>{if(CF_RES)CF_RES(false);CF_RES=res;
 const d=cfOpen(`<h3>${esc(T(title))}</h3><div class="bd">${body}<label style="margin-top:14px;display:block">${esc(T("Zum Bestätigen „{0}“ eintippen").replace("{0}",word))}
  <input id="cf-word" style="display:block;width:100%;margin:6px 0 0" autocomplete="off" spellcheck="false" autocapitalize="off" placeholder="${esc(word)}"></label></div>
  <div class="ft"><button onclick="cfDone(false)">${esc(T("Abbrechen"))}</button><button class="del" id="cf-go" disabled onclick="cfDone(true)">${esc(T(ok))}</button></div>`,true);
 const i=$("cf-word"),g=$("cf-go");i.oninput=()=>{g.disabled=i.value.trim().toLowerCase()!==word};i.onkeydown=e=>{if(e.key==="Enter"&&!g.disabled)cfDone(true)};setTimeout(()=>i.focus(),40);
 d.onclose=()=>{if(CF_RES){const r=CF_RES;CF_RES=null;r(false)}}})}
/* Einheitliche Bestätigung für Änderungen: Tabelle „bisher → neu“ */
function cfChange(title,rows,note,red){const R=rows.filter(r=>String(r[1])!==String(r[2]));if(!R.length){toast(T("Keine Änderung"));return Promise.resolve(false)}
 return cfAsk(title||"Änderungen bestätigen",`<table>${R.map(([k,a,b])=>`<tr><td>${esc(T(k))}</td><td class="o" style="width:auto">${esc(a===""||a==null?"–":T(String(a)))}</td><td class="a">→</td><td class="n" style="width:auto">${esc(b===""||b==null?"–":T(String(b)))}</td></tr>`).join("")}</table>${note?`<div class="hint">${esc(T(note))}</div>`:""}`,"Bestätigen",!!red,true)}
const onoff=v=>v?"Ein":"Aus";
async function swAsk(id,label,cur,fn){const v=!cur;if(!await cfChange("Änderung bestätigen",[[label,onoff(!!cur),onoff(v)]]))return;
 try{await fn(v);toast(T("Übernommen"));await load()}catch(e){toast(e.message,false)}}
function cfDone(v){const r=CF_RES;CF_RES=null;$("cf-dlg").close();if(r)r(v)}
function cfOpen(html,red){const d=$("cf-dlg");d.className="cf"+(red?" red":"");d.innerHTML=html;d.showModal();setTimeout(()=>{const c=d.querySelector(".focus");if(c)c.focus()},30);return d}
function copyTxt(t,btn){const done=()=>{if(btn){const o=btn.innerHTML;btn.innerHTML=esc(T("Kopiert"))+" ✓";btn.classList.add("pri");setTimeout(()=>{btn.innerHTML=o;btn.classList.remove("pri")},1600)}};
 if(navigator.clipboard&&isSecureContext)navigator.clipboard.writeText(t).then(done).catch(()=>{});else{const a=document.createElement("textarea");a.value=t;document.body.appendChild(a);a.select();try{document.execCommand("copy")}catch(e){}a.remove();done()}}
/* ---- Funktionen (gesammelte Änderungen, eine Bestätigung) ---- */
let PEND={},DONE={};
function fxRender(){if(!S||!S.features)return;let g=null,h="";
 S.features.forEach(f=>{const on=f.key in PEND?PEND[f.key]:f.on,pend=f.key in PEND;
  if(f.group!==g){h+=(g?"</div>":"")+`<div class="fx-g"><h3>${esc(T(f.group))}</h3>`;g=f.group}
  const tag=pend?`<span class="tag pend">${esc(T("ausstehend"))}</span>`:DONE[f.key]?`<span class="tag done">${esc(T("Übernommen"))} ✓</span>`:"";
  h+=`<div class="fx${pend?" pend":""}"><div class="tx"><b>${esc(T(f.label))}${tag}</b><span>${esc(T(f.desc))}</span></div>
  <button class="sw${on?" is-on":""}" role="switch" aria-checked="${on}" onclick='fxToggle(${J(f.key)})'><span class="lb">${esc(T(on?"Ein":"Aus"))}</span><span class="tr"></span></button></div>`});
 $("fx").innerHTML=h+(g?"</div>":"");const n=Object.keys(PEND).length;$("chg").classList.toggle("open",n>0);
 $("chg-n").textContent=n===1?T("1 Änderung"):T("{0} Änderungen").replace("{0}",n);
 $("chg-l").textContent=Object.keys(PEND).map(k=>T(S.features.find(f=>f.key===k).label)).join(" · ")}
function fxToggle(k){const f=S.features.find(x=>x.key===k);if(!f)return;const cur=k in PEND?PEND[k]:f.on;
 if(k==="web_ui"&&cur)return headlessDlg();
 if(!cur===f.on)delete PEND[k];else PEND[k]=!cur;fxRender()}
function fxDiscard(){PEND={};fxRender()}
function fxConfirm(){const rows=Object.keys(PEND).map(k=>{const f=S.features.find(x=>x.key===k);
  return `<tr><td>${esc(T(f.label))}</td><td class="o">${esc(T(f.on?"Ein":"Aus"))}</td><td class="a">→</td><td class="n${PEND[k]?"":" off"}">${esc(T(PEND[k]?"Ein":"Aus"))}</td></tr>`}).join("");
 const notes=[];if(PEND.retry)notes.push(T("Nachdrucken: Aufträge warten höchstens 5 Minuten, ältere werden verworfen."));
 if(PEND.status_actions)notes.push(T("Testetikett und „Fortsetzen“ sind dann ohne Anmeldung möglich."));
 if(PEND.web_ui)notes.push(T("Die Weboberfläche wird eingeschaltet, der Dienst startet kurz neu."));
 cfOpen(`<h3>${esc(T("Änderungen bestätigen"))}</h3><div class="bd"><table>${rows}</table>${notes.length?`<div class="hint">${notes.map(esc).join("<br>")}</div>`:""}</div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" onclick="fxApply()">${esc(T("Bestätigen"))}</button></div>`)}
async function fxApply(changes){const ch=changes||PEND;$("cf-dlg").close();
 try{const r=await api("/ui/api/features",{changes:ch});DONE={};(r.applied||[]).forEach(a=>DONE[a.key]=1);PEND={};S.features=r.features;fxRender();
  toast(r.applied&&r.applied.length?T("{0} Änderung(en) übernommen").replace("{0}",r.applied.length):T("Keine Änderung"));
  setTimeout(()=>{DONE={};fxRender()},4000);load().catch(()=>{})}catch(e){toast(e.message,false)}}
addEventListener("beforeunload",e=>{if(Object.keys(PEND).length){e.preventDefault();e.returnValue=""}});
/* ---- Headless-Warnung ---- */
function headlessDlg(){const n=S.net||{},http=String(n.http_enabled)==="true",https=String(n.https_enabled)!=="false";
 const wp=[http?n.web_port_http:null,https?n.web_port_https:null].filter(Boolean).join("/"),ap=[http?n.api_port_http:null,https?n.api_port_https:null].filter(Boolean).join("/");
 const run=["Druck-API (Befundportal)"];(S.features||[]).forEach(f=>{if(f.on&&/^(rmm_|kuma)/.test(f.key))run.push(f.label)});
 cfOpen(`<h3>⚠ ${esc(T("Weboberfläche ausschalten (Headless)"))}</h3><div class="bd">
 <p style="margin-top:0">${esc(T("Danach ist LinPrint nur noch über die Shell bedienbar (SSH oder RMM)."))}</p>
 <p class="small"><b>${esc(T("Läuft weiter"))}:</b> ${run.map(x=>"✓ "+esc(T(x))).join(" &nbsp; ")}</p>
 <b>${esc(T("Statusseite"))}</b><div class="rad">
 <label><input type="radio" name="hl" value="off" checked><span><b>${esc(T("Auch ausschalten (strikt headless) – empfohlen"))}</b><small>${esc(T("Ports {0} geschlossen · offen bleibt nur die Druck-API {1}").replace("{0}",wp).replace("{1}",ap))}</small></span></label>
 <label><input type="radio" name="hl" value="status"><span><b>${esc(T("Weiter anzeigen (nur Status)"))}</b><small>${esc(T("{0} bleibt offen, aber nur für /status · Login und Verwaltung sind weg").replace("{0}",wp))}</small></span></label></div>
 <b>${esc(T("So schalten Sie sie wieder ein"))}</b><div class="cmd" style="margin-top:6px"><span>sudo linprint web on</span><button onclick="copyTxt('sudo linprint web on',this)">${ic("copy")} ${esc(T("Kopieren"))}</button></div>
 <p class="small">${esc(T("Notausgang ohne Shell: leere Datei linprint-web-an auf die Boot-Partition legen (SD-Karte oder SSD; am Windows-PC als Laufwerk „bootfs“ sichtbar) und neu starten. Die Datei wird danach automatisch gelöscht."))}</p>
 <label style="display:flex;flex-direction:row;align-items:center;gap:10px;color:var(--ink)">${esc(T("Zum Bestätigen headless eintippen:"))}<input id="hl-in" autocomplete="off" style="flex:1;font-family:ui-monospace,monospace" oninput="$('hl-ok').disabled=this.value.trim().toLowerCase()!=='headless'"></label></div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="danger" id="hl-ok" disabled onclick="headlessGo()">${esc(T("Ausschalten"))}</button></div>`,true)}
async function headlessGo(){const keep=(document.querySelector('input[name=hl]:checked')||{}).value==="status";
 try{await api("/ui/api/features",{changes:{web_ui:{on:false,keep_status:keep}}});$("cf-dlg").close();
  document.body.innerHTML=`<div style="max-width:620px;margin:12vh auto;padding:24px;font:15px system-ui;color:var(--ink)"><h2>${esc(T("Weboberfläche ist aus"))}</h2>
  <p>${esc(T("LinPrint druckt weiter. Wieder einschalten per SSH oder RMM:"))}</p><pre style="background:#14171b;color:#4fd1bf;padding:12px;border-radius:8px">sudo linprint web on</pre></div>`}catch(e){toast(e.message,false)}}
/* ---- Statusseite: Support & Hinweis ---- */
const SPG=["support_name","support_phone","support_email","support_hours","remote_label","remote_url","notice_text","notice_until"];
let SPG_NT=null;
const spNtOn=()=>SPG_NT!==null?SPG_NT:String(S.status_cfg.notice_enabled)==="true";
function spgNtShow(){const b=$("sp-notice_enabled"),on=spNtOn();b.classList.toggle("is-on",on);b.setAttribute("aria-checked",on);b.querySelector(".lb").textContent=T(on?"Ein":"Aus")}
function spgNt(){SPG_NT=!spNtOn();spgNtShow()}
function spgTpl(sel){const t=(S.notice_templates||[])[+sel.value-1];sel.value="";if(!t)return;const e=$("sp-notice_text");
 const go=()=>{e.value=T(t[1]);e.focus();const i=e.value.indexOf("TT.MM.");if(i>=0)e.setSelectionRange(i,i+6);if(!spNtOn()){SPG_NT=true;spgNtShow()}};
 if(e.value.trim()&&e.value.trim()!==T(t[1]))cfAsk("Mustertext einfügen","Der bisherige Hinweistext wird ersetzt.","Ersetzen").then(o=>o&&go());else go()}
function spgFill(){if(!S||!S.status_cfg||document.activeElement.closest("#spg-card"))return;SPG.forEach(k=>{const e=$("sp-"+k);if(e)e.value=S.status_cfg[k]||""});$("sp-show_author").checked=String(S.status_cfg.show_author)!=="false";
 SPG_NT=null;spgNtShow();const tp=$("sp-tpl");if(tp&&tp.options.length<2)(S.notice_templates||[]).forEach((t,i)=>tp.add(new Option(T(t[0])+" – "+T(t[1]).slice(0,60)+(t[1].length>60?"…":""),i+1)))}
function spgSave(){const ch=[],d={};SPG.forEach(k=>{const v=$("sp-"+k).value.trim();if(v!==(S.status_cfg[k]||"")){ch.push([k,S.status_cfg[k]||"–",v||"–"]);d[k]=v}});
 const sa=$("sp-show_author").checked;if(sa!==(String(S.status_cfg.show_author)!=="false")){ch.push(["show_author",sa?"Aus":"Ein",sa?"Ein":"Aus"]);d.show_author=sa}
 {const on=spNtOn(),was=String(S.status_cfg.notice_enabled)==="true";if(on!==was){ch.push(["notice_enabled",was?"Ein":"Aus",on?"Ein":"Aus"]);d.notice_enabled=on}
  if(on&&!$("sp-notice_text").value.trim())return toast(T("Bitte zuerst einen Hinweistext eingeben"),false)}
 if(!ch.length)return toast(T("Keine Änderung"));
 const lab=k=>T({support_name:"Name des Supports",support_phone:"Telefon",support_email:"E-Mail",support_hours:"Erreichbarkeit",remote_label:"Text Fernwartungs-Knopf",remote_url:"Fernwartungs-Link",notice_text:"Hinweistext",notice_until:"Hinweis bis",notice_enabled:"Hinweis anzeigen",show_author:"Entwickler unten anzeigen"}[k]);
 cfOpen(`<h3>${esc(T("Änderungen bestätigen"))}</h3><div class="bd"><table>${ch.map(([k,a,b])=>`<tr><td>${esc(lab(k))}</td><td class="o" style="width:auto">${esc(a)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(b)}</td></tr>`).join("")}</table></div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="sp-ok">${esc(T("Bestätigen"))}</button></div>`);
 $("sp-ok").onclick=async()=>{$("cf-dlg").close();try{await api("/ui/api/statuspage",d);toast(T("Gespeichert"));await load();spgFill();loadInfo()}catch(e){toast(e.message,false)}}}
/* ---- Info ---- */
let INFO=null;
async function loadInfo(){try{INFO=await api("/ui/api/info");const d=INFO,u=d.uptime||0,kv=(a)=>`<div class="kv">${a.map(([k,v])=>`<span>${esc(T(k))}</span><span>${v}</span>`).join("")}</div>`;
 $("info").innerHTML=`<h3>LinPrint</h3>`+kv([["Version",esc(d.version)],["Update-Kanal",esc(T(d.channel==="test"?"Test":"Stabil"))],
   ["Update",d.update.available?`<a onclick="pgShow('upd-card',true)" style="color:var(--acc);cursor:pointer">${esc(d.update.latest)} ${esc(T("verfügbar"))}</a>`:esc(T("aktuell"))]])+
  `<h3>${esc(T("Gerät"))}</h3>`+kv([["Modell",esc(d.model)],["System",esc(d.os)+` <span class="small">Kernel ${esc(d.kernel)} · Python ${esc(d.python)}</span>`],
   ["Speicher",esc(d.storage)+(d.disk&&d.disk.total_gb?` · ${d.disk.free_gb} ${esc(T("von"))} ${d.disk.total_gb} GB ${esc(T("frei"))}`:"")],["Arbeitsspeicher",`${d.mem_mb} MB (${d.mem_free_mb} MB ${esc(T("frei"))})`],
   ["Hostname",esc(d.hostname)],["IP",esc((d.ips||[]).join(", ")||"–")],["MAC",esc(d.mac||"–")],["Laufzeit",`${Math.floor(u/86400)} ${esc(T("Tage"))} ${Math.floor(u%86400/3600)} ${esc(T("Std."))}`]])+
  `<h3>${esc(T("Sicherheit"))}</h3>`+kv([["Zertifikat gültig bis",esc(d.cert.expires||"–")],["Fingerabdruck",`<code>${esc(d.cert.fingerprint||"–")}</code>`],["Gehärteter Modus",esc(T(d.hardened?"ja":"nein"))]])+
  `<h3>${esc(T("Über"))}</h3><p class="about">${esc(T(d.about||""))}</p>`+kv([["Entwickelt von",esc(d.author)],["Copyright",esc(T(d.copyright||""))],["GitHub",`<a href="https://github.com/${esc(d.repo)}" target="_blank" rel="noopener" style="color:var(--acc)">github.com/${esc(d.repo)}</a>`]].concat(
   infoSup(d.support)))+
  `<p style="margin-top:16px"><button onclick="copyTxt(infoText(),this)">${ic("copy")} ${esc(T("Infos kopieren"))}</button></p>`}catch(e){$("info").innerHTML=`<p class="empty">${esc(e.message)}</p>`}}
/* Support-Angaben wie auf der Statusseite (Statusseite → Support & Hinweis) */
function infoSup(x){x=x||{};const r=[];if(x.support_name||x.support_phone||x.support_email)r.push(["Support",esc([x.support_name,x.support_phone,x.support_email].filter(Boolean).join(" · "))]);
 if(x.support_hours)r.push(["Erreichbarkeit",esc(x.support_hours)]);
 if(x.remote_url)r.push(["Fernwartung",`<a href="${esc(x.remote_url)}" target="_blank" rel="noopener" style="color:var(--acc)">${esc(x.remote_label||T("Fernwartung starten"))}</a>`]);
 r.push(["",`<a onclick="pgShow('spg-card',true)" style="color:var(--acc);cursor:pointer" class="small">✎ ${esc(T("Support-Angaben bearbeiten"))}</a>`]);return r}
function infoText(){const d=INFO;if(!d)return"";const u=d.uptime||0;return [`LinPrint ${d.version} (${d.channel})${d.update.available?" · Update "+d.update.latest+" verfügbar":" · aktuell"}`,
 `Gerät: ${d.model}`,`System: ${d.os} · Kernel ${d.kernel} · Python ${d.python}`,`Speicher: ${d.storage} · RAM ${d.mem_mb} MB`,
 `Netzwerk: ${d.hostname} · ${(d.ips||[]).join(", ")} · MAC ${d.mac||"–"}`,`Laufzeit: ${Math.floor(u/86400)} Tage ${Math.floor(u%86400/3600)} Std.`,
 `Zertifikat: gültig bis ${d.cert.expires||"–"} · SHA-256 ${d.cert.fingerprint||"–"}`,`Gehärtet: ${d.hardened?"ja":"nein"} · Weboberfläche: ${d.web_mode}`,
 ...(d.support&&(d.support.support_name||d.support.support_phone)?[`Support: ${[d.support.support_name,d.support.support_phone,d.support.support_email,d.support.support_hours].filter(Boolean).join(" · ")}`]:[]),"",d.about||"",d.copyright||""].join("\n")}
/* ---- Web-Konsole ---- */
const CON={open:false,ok:false,job:null,pos:0,raw:"",el:null,hist:[],hi:-1,timer:null};
const A16=["#1b1f24","#ff7b72","#56c271","#e3b341","#58a6ff","#d2a8ff","#4fd1bf","#d6dde6"],A16B=["#6e7681","#ffa198","#7ee787","#f2cc60","#79c0ff","#e2c5ff","#76e3ea","#ffffff"];
function x256(n){if(n<8)return A16[n];if(n<16)return A16B[n-8];if(n>=232){const v=8+(n-232)*10;return`rgb(${v},${v},${v})`}n-=16;const c=[0,95,135,175,215,255];return`rgb(${c[Math.floor(n/36)]},${c[Math.floor(n/6)%6]},${c[n%6]})`}
function ansi(s){s=s.replace(/\r\n/g,"\n").split("\n").map(l=>l.includes("\r")?l.slice(l.lastIndexOf("\r")+1):l).join("\n");
 let out="",st={},last=0,m;const re=/\x1b\[([\d;?]*)([A-Za-z])/g;
 const flush=t=>{if(!t)return;const css=(st.c?`color:${st.c};`:"")+(st.b?"font-weight:700;":"")+(st.d?"opacity:.65;":"");out+=css?`<span style="${css}">${esc(t)}</span>`:esc(t)};
 while((m=re.exec(s))){flush(s.slice(last,m.index));last=re.lastIndex;if(m[2]!=="m")continue;const p=(m[1]||"0").split(";").map(Number);
  for(let i=0;i<p.length;i++){const v=p[i];if(v===0)st={};else if(v===1)st.b=1;else if(v===2)st.d=1;else if(v===22){st.b=0;st.d=0}else if(v===39)st.c=0;
   else if(v>=30&&v<=37)st.c=A16[v-30];else if(v>=90&&v<=97)st.c=A16B[v-90];else if(v===38&&p[i+1]===5){st.c=x256(p[i+2]);i+=2}}}
 flush(s.slice(last));return out}
const CMDS=["status","info","doctor","printer","printers","ping","last","queue","station","stats","top","most","analyse","zebra","net","ifconfig","port","show","cert",
 "config","feature","web","update","rollback","downgrade","backup","alerts","discover","probe","default","test","capture","praxis","version","help","clear","exit"];
const SUBS={printer:["info","ping","test","web"],zebra:["status","info","calibrate","feed","config","pause","resume","cancel"],config:["get","set","list"],
 feature:["on","off"],web:["on","off","status"],cert:["status","renew"],update:["--check","--list","--version","--yes"],backup:["list","restore"]};
function conOut(h){const o=$("con-out");o.insertAdjacentHTML("beforeend",h);o.scrollTop=o.scrollHeight}
function conPrompt(){return`<span style="color:#4fd1bf">linprint (${esc((S&&S.user&&S.user!=="-")?S.user:"admin")}) ❯</span> `}
/* Darstellung der Konsole: freischwebend (Standard), neuer Tab oder angedockt – pro Browser gemerkt, Vorgabe aus den Einstellungen */
function conModeGet(){let m="";try{m=localStorage.getItem("lp-con-mode")||""}catch(e){}return m||(S&&S.console_mode)||"floating"}
function conApply(){const c=$("con"),m=conModeGet();c.classList.toggle("float",m!=="docked"&&!document.body.classList.contains("con-only"));$("con-mode").value=m==="tab"?"floating":m;
 if(c.classList.contains("float")){let pos=null;try{pos=JSON.parse(localStorage.getItem("lp-con-pos")||"null")}catch(e){}
  const w=Math.min(780,innerWidth*.94),x=pos?Math.min(Math.max(0,pos[0]),innerWidth-120):Math.max(10,innerWidth-w-24),y=pos?Math.min(Math.max(50,pos[1]),innerHeight-80):Math.max(70,innerHeight-Math.min(460,innerHeight*.7)-24);
  c.style.left=x+"px";c.style.top=y+"px"}else{c.style.left="";c.style.top=""}}
function conMode(m){if(m==="tab"){window.open(location.pathname+"?konsole=1","linprint-konsole");$("con-mode").value=conModeGet()==="docked"?"docked":"floating";if(CON.open)conToggle();return}
 try{localStorage.setItem("lp-con-mode",m)}catch(e){}conApply()}
(function(){const c=$("con"),h=c.querySelector(".hd");let d=null;
 h.addEventListener("pointerdown",e=>{if(!c.classList.contains("float")||e.target.closest("button,select"))return;const r=c.getBoundingClientRect();d=[e.clientX-r.left,e.clientY-r.top];h.setPointerCapture(e.pointerId)});
 h.addEventListener("pointermove",e=>{if(!d)return;c.style.left=Math.min(Math.max(0,e.clientX-d[0]),innerWidth-120)+"px";c.style.top=Math.min(Math.max(0,e.clientY-d[1]),innerHeight-44)+"px"});
 h.addEventListener("pointerup",()=>{if(!d)return;d=null;try{localStorage.setItem("lp-con-pos",JSON.stringify([parseInt(c.style.left),parseInt(c.style.top)]))}catch(e){}});
 if(/[?&]konsole=1/.test(location.search)){document.body.classList.add("con-only");document.title="LinPrint – Konsole";
  const go=()=>{if(S){if(!CON.open)conToggle()}else setTimeout(go,300)};setTimeout(go,300)}})();
function conToggle(){if(!S||!S.web_console)return toast(T("Web-Konsole ist ausgeschaltet"),false);if(!CON.open&&conModeGet()==="tab"&&!document.body.classList.contains("con-only")){window.open(location.pathname+"?konsole=1","linprint-konsole");return}CON.open=!CON.open;$("con").classList.toggle("open",CON.open);$("b-con").classList.toggle("on",CON.open);
 if(CON.open){conApply();if(!CON.ok)conAuth();else $("con-in").focus()}}
function conAuth(){$("con-st").classList.remove("on");$("con-auth").style.display="flex";$("con-in-row").style.display="none";$("con-out").style.display="none";
 if(!S.login){conOpen("");return}$("con-pw").value="";setTimeout(()=>$("con-pw").focus(),30)}
/* Kopf der Konsole (Logo + Kurzstatus) – beim Öffnen und nach „clear“; schmales Fenster → kleines Logo */
async function conBanner(){const b=await api("/ui/api/console/banner"),w=$("con-out").clientWidth||$("con").clientWidth,wide=w>860;
 conOut(`<div class="logo${wide?"":" sm"}">${ansi((wide?b.wide:b.narrow).join("\n"))}</div>\n${ansi(b.summary.join("\n"))}\n\n`)}
async function conOpen(pw){$("con-err").textContent="";try{await api("/ui/api/console/open",{password:pw});CON.ok=true;$("con-st").classList.add("on");$("con-auth").style.display="none";$("con-out").style.display="";$("con-in-row").style.display="flex";
 $("con-out").innerHTML="";await conBanner();
 let first=true;try{first=!localStorage.getItem("lp-con-hint");localStorage.setItem("lp-con-hint","1")}catch(e){}
 conOut(`<span style="color:#8d97a8">${esc(T(first?"↑/↓ Verlauf · Tab ergänzt · clear leert · help zeigt alle Befehle · exit beendet":"„help“ zeigt alle Befehle · „exit“ beendet die Konsole"))}</span>\n\n`);
 $("con-in").focus()}catch(e){const wrong=/passwort|password|falsch|401|403/i.test(e.message);
  $("con-err").textContent=wrong?T("Passwort falsch"):e.message;$("con-pw").select()}}
async function conExit(){if(CON.job)await conCancel();try{await api("/ui/api/console/exit",{})}catch(e){}CON.ok=false;CON.open=false;CON.hist=[];
 $("con").classList.remove("open","max","min");$("b-con").classList.remove("on");$("con-out").innerHTML="";toast(T("LinPrint-Konsole beendet"))}
async function conRun(line){const t=line.trim();conOut(conPrompt()+esc(line)+"\n");if(!t)return;CON.hist.push(t);CON.hi=CON.hist.length;
 const tl=t.toLowerCase();if(tl==="exit"||tl==="quit")return conExit();if(tl==="clear"){$("con-out").innerHTML="";conBanner().catch(()=>{});return}
 if(tl==="banner"){try{const b=await api("/ui/api/console/banner");conOut(`<div class="logo">${ansi(b.wide.join("\n"))}</div>\n`)}catch(e){}return}
 try{const r=await api("/ui/api/console/run",{cmd:t});if(!r.job)return;CON.job=r.job;CON.pos=0;CON.raw="";
  CON.el=document.createElement("span");$("con-out").appendChild(CON.el);conPoll()}catch(e){conOut(`<span style="color:#ff7b72">✗ ${esc(e.message)}</span>\n`);if(/abgelaufen|nicht geöffnet/.test(e.message)){CON.ok=false;conAuth()}}}
async function conPoll(){if(!CON.job)return;try{const r=await api(`/ui/api/console/poll?job=${CON.job}&pos=${CON.pos}`);
  CON.err=0;if(r.out){CON.raw+=r.out;CON.pos=r.pos;CON.el.insertAdjacentHTML("beforeend",ansi(r.out));const o=$("con-out");if(o.scrollHeight-o.scrollTop-o.clientHeight<120)o.scrollTop=o.scrollHeight}
  if(r.done){if(CON.raw&&!CON.raw.endsWith("\n"))conOut("\n");CON.job=null;$("con-p").innerHTML=conPrompt();return}
  $("con-p").innerHTML="";CON.timer=setTimeout(conPoll,300)}catch(e){CON.err=(CON.err||0)+1;   /* kurze Netz-Aussetzer (z.B. beim Seitenwechsel) nicht als Abbruch werten */
  if(CON.err<6&&!/abgelaufen|nicht geöffnet|unbekannt/i.test(e.message)){CON.timer=setTimeout(conPoll,600*CON.err);return}
  CON.job=null;CON.err=0;conOut(`<span style="color:#ff7b72">✗ ${esc(e.message)}</span>\n`);$("con-p").innerHTML=conPrompt()}}
async function conCancel(){if(!CON.job)return;clearTimeout(CON.timer);const j=CON.job;try{await api("/ui/api/console/cancel",{job:j})}catch(e){}conOut("^C\n");setTimeout(conPoll,600)}
function conComplete(inp){const v=inp.value,parts=v.split(/\s+/);let opts;
 if(parts.length<=1)opts=CMDS.filter(c=>c.startsWith(parts[0]));else opts=(SUBS[parts[0]]||[]).filter(c=>c.startsWith(parts[parts.length-1]));
 if(opts.length===1){parts[parts.length-1]=opts[0];inp.value=parts.join(" ")+" "}else if(opts.length>1){conOut(conPrompt()+esc(v)+"\n  "+opts.map(esc).join("  ")+"\n")}}
$("con-in").addEventListener("keydown",e=>{const i=e.target;
 if(e.key==="Enter"){e.preventDefault();const v=i.value;i.value="";if(CON.job){conOut(esc(v)+"\n");api("/ui/api/console/input",{job:CON.job,text:v}).catch(()=>{});return}conRun(v);return}
 if(e.key==="c"&&e.ctrlKey){e.preventDefault();if(CON.job)conCancel();else{conOut(conPrompt()+esc(i.value)+"^C\n");i.value=""}return}
 if(e.key==="l"&&e.ctrlKey){e.preventDefault();$("con-out").innerHTML="";conBanner().catch(()=>{});return}
 if(e.key==="d"&&e.ctrlKey){e.preventDefault();conExit();return}
 if(e.key==="Tab"){e.preventDefault();if(!CON.job)conComplete(i);return}
 if(e.key==="ArrowUp"&&CON.hist.length){e.preventDefault();CON.hi=Math.max(0,CON.hi-1);i.value=CON.hist[CON.hi]||""}
 if(e.key==="ArrowDown"&&CON.hist.length){e.preventDefault();CON.hi=Math.min(CON.hist.length,CON.hi+1);i.value=CON.hist[CON.hi]||""}});
$("con-pw").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();conOpen($("con-pw").value)}});
$("con-out").addEventListener("click",()=>{if(!getSelection().toString())$("con-in").focus()});

/* ---- Nach einem Update: Fenster „Was ist neu“ mit „Seite neu laden“ ---- */
let V_PAGE=null,WN_SHOWN=false;
function whatsNew(){if(!S||WN_SHOWN)return;if(V_PAGE===null)V_PAGE=S.version;
 let seen=null;try{seen=localStorage.getItem("lp-seen-ver")}catch(e){}
 const stale=S.version!==V_PAGE,fresh=seen&&seen!==S.version;
 if(!seen){try{localStorage.setItem("lp-seen-ver",S.version)}catch(e){}if(!stale)return}
 if(!stale&&!fresh)return;WN_SHOWN=true;const from=stale?V_PAGE:seen;
 const items=(S.whats_new||[]).map(x=>`<li>${esc(T(x))}</li>`).join("");
 cfOpen(`<h3>${esc(T("LinPrint wurde aktualisiert"))}</h3><div class="bd"><p style="margin-top:0"><b>${esc(from)} → ${esc(S.version)}</b></p>
 ${items?`<b>${esc(T("Das ist neu"))}</b><ul style="margin:6px 0 12px;padding-left:20px;line-height:1.6">${items}</ul>`:""}
 <p class="small">${esc(T("Grösse"))}: ${esc(T("Programm"))} ${S.sizes&&S.sizes.program_kb||"–"} KB · ${esc(T("Einstellungen, Drucker und Daten bleiben erhalten."))}</p>
 ${stale?`<p class="small" style="color:var(--warnink,var(--warn))">${esc(T("Diese Seite zeigt noch die alte Version. Bitte neu laden."))}</p>`:""}</div>
 <div class="ft"><button onclick="wnClose()">${esc(T("Schliessen"))}</button><button class="pri focus" onclick="wnClose(true)">${esc(T("Seite neu laden"))}</button></div>`)}
function wnClose(reload){try{localStorage.setItem("lp-seen-ver",S.version)}catch(e){}$("cf-dlg").close();if(reload)location.reload()}
function setHH(){const h=document.querySelector("header");if(h)document.documentElement.style.setProperty("--hh",Math.round(h.getBoundingClientRect().height)+"px")}
setHH();addEventListener("resize",setHH);
/* ---- bei jedem Laden ---- */
function ui202(){whatsNew();ntRender();if(!document.activeElement.closest("#fx"))fxRender();spgFill();$("nav-ver").textContent="v"+S.version;
 $("b-con").style.display=S.web_console?"":"none";if(!S.web_console&&CON.open){CON.open=false;$("con").classList.remove("open")}
 $("con-p").innerHTML=CON.job?"":conPrompt();
 if(document.body.classList.contains("pages")!==pgOn())pgShow(location.hash.slice(1)||"g0")}

showTheme();load().then(()=>{loadLogs();loadAudit().catch(()=>{});loadStats().catch(()=>{});renderUpdate(false).catch(()=>{});poll().catch(()=>{})}).catch(e=>toast(e.message,false));
setInterval(()=>{if(!dlg.open&&!zdlg.open&&!adlg.open&&!sdlg.open&&!pdlg.open&&!$("cf-dlg").open&&!document.activeElement.closest("#queue,#jobs,form,.card input,.card select,#con"))load().catch(()=>{})},8000);
</script></body></html>
"""


# ==========================================================================
# Server
# ==========================================================================

# ==========================================================================
# 2.0.2: Funktionen-Schalter, Meldungen (Glocke), Info, Statusseite, Web-Konsole
# ==========================================================================

# Kurz und verständlich – erscheint nach einem Update einmal im Fenster „Was ist neu“
WHATS_NEW = {
    "2.0.2": [
        "Navigation links: ein Klick zeigt genau diese Seite · Glocke mit allen Meldungen · Statusseite als Startseite",
        "Neue Seite „Funktionen“: alle Schalter an einem Ort – jede Änderung mit Bestätigungsfenster",
        "Sicherer: Sicherung und Selbsttest bei jedem Update, automatisches Zurückrollen, gehärteter Modus, Sicherheitscheck",
        "Eigene Zertifizierungsstelle (gilt nur für dieses Gerät) – Zertifikat einmal verteilen, Erneuerung automatisch",
        "Büro-/Dokumentdrucker (HP, Brother) per Schalter, CUPS aus dem Browser installierbar",
        "PCs werden an MAC/Rechnername erkannt – Arbeitsplatz folgt dem PC auch bei neuer IP",
        "Überwachung: NinjaOne, Action1, Checkmk, Uptime Kuma · Support-Ticket per E-Mail",
        "IP-Adresse im Browser oder per Datei auf der SD-Karte ändern – mit automatischer Rückkehr",
        "Grau-Modus, „Vereinfacht | Erweitert“, Info-Seite, Web-Konsole „>_“, Neustart-Funktion",
        "Nachdrucken bei Druckerausfall ist jetzt standardmässig aus",
    ],
}


def update_sizes():
    try:
        prog = os.path.getsize(SCRIPT_PATH)
    except OSError:
        prog = 0
    return {"program_kb": round(prog / 1024)}


def ui_theme(cfg):
    t = (cfg.get("general", "ui_theme", "gray") or "gray").strip().lower()
    return t if t in ("gray", "dark", "light", "auto") else "gray"


# Schlüssel → (Abschnitt, Option, Gruppe, Bezeichnung, Beschreibung, Art)
# Art: bool = "true"/"false", minutes = Minuten > 0 an / 0 aus, web = network.web_mode
FEATURES = [
    ("web_ui", "network", "web_mode", "Oberfläche", "Weboberfläche", "Aus = nur noch per Shell bedienbar (Headless)", "web"),
    ("status_page", "general", "status_page", "Oberfläche", "Statusseite ohne Login", "Startseite mit Ampel und Support-Kontakt", "bool"),
    ("status_actions", "general", "status_actions", "Oberfläche", "Aktionen auf der Statusseite", "Testetikett und „Fortsetzen“ ohne Anmeldung", "bool"),
    ("web_console", "security", "web_console", "Oberfläche", "Web-Konsole", "„>_“ oben rechts – nur LinPrint-Befehle, Passwort beim Öffnen", "bool"),
    ("reprint", "jobs", "reprint_minutes", "Drucken", "„Nochmals drucken“", "Letzte Aufträge 10 Min. im Arbeitsspeicher", "minutes"),
    ("retry", "queue", "enabled", "Drucken", "Nachdrucken, wenn der Drucker wieder erreichbar ist",
     "Aus = Auftrag schlägt sofort fehl (empfohlen). Ein = wartet höchstens 5 Min.", "bool"),
    ("cups", "cups", "enabled", "Drucken", "Büro-/Dokumentdrucker (CUPS)",
     "HP, Brother und andere A4-Drucker. Aus = schlanker, nur Etikettendrucker", "cups"),
    ("discovery_background", "features", "discovery_background", "Drucken", "Druckersuche im Hintergrund",
     "Nur eigenes Netz, schonend, pausiert beim Drucken", "bool"),
    ("pc_capture", "features", "pc_capture", "Daten & Updates", "PC-Erfassung", "MAC und Rechnername für PC-Liste und Statistik", "bool"),
    ("update_check", "update", "check", "Daten & Updates", "Automatisch nach Updates suchen", "Einzige Verbindung zu GitHub", "bool"),
    ("rmm_ninjaone", "rmm", "ninjaone", "Überwachung", "NinjaOne", "Status als benutzerdefiniertes Feld (linprintStatus)", "bool"),
    ("rmm_action1", "rmm", "action1", "Überwachung", "Action1", "Statusdatei für Action1-Skripte (rmm/status.json)", "bool"),
    ("rmm_checkmk", "rmm", "checkmk", "Überwachung", "Checkmk", "Local Check „LinPrint“ mit Messwerten", "bool"),
    ("kuma", "rmm", "kuma", "Überwachung", "Uptime Kuma", "/health von aussen erreichbar, optional Push-URL", "bool"),
]
FEATURE_KEYS = {f[0]: f for f in FEATURES}


def feature_on(cfg, key):
    _, sec, opt, _, _, _, kind = FEATURE_KEYS[key]
    if kind == "cups":
        return cups_on(cfg)
    if kind == "web":
        return web_mode(cfg) == "on"
    if kind == "minutes":
        try:
            return int(cfg.get(sec, opt, "0") or 0) > 0
        except ValueError:
            return False
    return cfg.getbool(sec, opt)


def features_state(cfg):
    return [{"key": k, "group": g, "label": lab, "desc": d, "on": feature_on(cfg, k), "kind": kind}
            for k, _, _, g, lab, d, kind in FEATURES]


def apply_features(cfg, changes, user="-"):
    """Gesammelte Schalter-Änderungen übernehmen. Weboberfläche aus → Neustart (Headless)."""
    applied, restart = [], False
    for key, val in changes.items():
        if key not in FEATURE_KEYS:
            raise ValueError(f"Unbekannte Funktion: {key}")
        _, sec, opt, _, label, _, kind = FEATURE_KEYS[key]
        on = bool(val.get("on") if isinstance(val, dict) else val)
        if feature_on(cfg, key) == on:
            continue
        if kind == "web":
            keep = isinstance(val, dict) and val.get("keep_status")
            cfg.set("network", "web_mode", "on" if on else ("status" if keep else "off"))
            restart = True
        elif kind == "minutes":
            cfg.set(sec, opt, "10" if on else "0")
        elif kind == "cups" and on and not cups_available():
            raise ValueError("CUPS ist nicht installiert – unter Drucker → Büro-/Dokumentdrucker „CUPS installieren“ wählen")
        else:
            cfg.set(sec, opt, "true" if on else "false")
        applied.append({"key": key, "label": label, "on": on})
    if applied:
        cfg.save()
    if restart:
        restart_self_later(2.5)
    return applied


def _clean_text(v, n=200):
    return re.sub(r"[\x00-\x1f\x7f]", "", str(v or "")).strip()[:n]


def save_status_cfg(cfg, data):
    for k in DEFAULTS["status"]:
        if k not in data:
            continue
        v = data[k]
        if k in ("show_author", "notice_enabled"):
            cfg.set("status", k, "true" if v else "false")
            continue
        v = _clean_text(v, 300 if k == "notice_text" else 120)
        if k == "remote_url" and v and not v.lower().startswith("https://"):
            raise ValueError("Der Fernwartungs-Link muss mit https:// beginnen")
        if k == "notice_until" and v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("Datum bitte als JJJJ-MM-TT")
        cfg.set("status", k, v)
    cfg.save()


def support_html(cfg, t=lambda x: x):
    g = lambda k: cfg.get("status", k, "") or ""
    name, phone, mail, hours, url = g("support_name"), g("support_phone"), g("support_email"), g("support_hours"), g("remote_url")
    if not (name or phone or mail or url):
        return ""
    e = html.escape
    tel = re.sub(r"[^\d+]", "", phone)
    sub = " · ".join(x for x in [e(hours), f'<a href="mailto:{e(mail)}">{e(mail)}</a>' if mail else ""] if x)
    btn = (f'<a class="sup-btn" href="{e(url)}" target="_blank" rel="noopener">{e(g("remote_label") or t("Fernwartung starten"))}</a>'
           if url.lower().startswith("https://") else "")
    return (f'<div class="sup"><div class="sup-tx"><b>{e(name or t("IT-Support"))}</b><div>{sub}</div></div>'
            + (f'<a class="sup-tel" href="tel:{e(tel)}">{e(phone)}</a>' if phone else "") + btn + "</div>")


COPYRIGHT_YEAR = "2026"
ABOUT_TEXT = ("LinPrint ist ein Open-Source-Projekt von Adrian Meier und wurde entwickelt für Arztpraxen: "
              "Etiketten und Dokumente aus Praxissoftware, Labor und Befundportal kommen zuverlässig auf Zebra- "
              "und Bürodruckern an – schlank auf einem Raspberry Pi, ohne Windows-Druckserver.")
NOTICE_TEMPLATES = [
    ("Wartung", "Wartungsarbeiten am TT.MM. von 12:00 bis 13:00 Uhr – Drucken ist in dieser Zeit nicht möglich."),
    ("Update", "Heute ab 18:00 Uhr wird LinPrint aktualisiert. Der Druckdienst ist dabei etwa 1 Minute nicht erreichbar."),
    ("Druckerstörung", "Der Etikettendrucker am Empfang ist gestört. Bitte vorübergehend den Drucker im Labor verwenden."),
    ("Netzwerkstörung", "Störung im Praxisnetz – der IT-Support ist informiert. Aufträge bitte später nochmals drucken."),
    ("Neuer Drucker", "Neuer Etikettendrucker im Labor in Betrieb. Bei Problemen bitte den IT-Support anrufen."),
    ("Support abwesend", "Der IT-Support ist vom TT.MM. bis TT.MM. abwesend. In dringenden Fällen: Telefon 0XX XXX XX XX."),
    ("Etiketten nachbestellen", "Etikettenrollen gehen zur Neige – bitte rechtzeitig nachbestellen (Lager: Schrank Labor)."),
]


def notice_html(cfg, edit=False, t=lambda x: x):
    txt, until = cfg.get("status", "notice_text", ""), cfg.get("status", "notice_until", "")
    link = f' <a class="nedit" href="/#spg-card">✎ {html.escape(t("Bearbeiten"))}</a>' if edit else ""
    if not cfg.getbool("status", "notice_enabled"):
        return (f'<div class="notice empty"><a class="nedit" href="/#spg-card">✎ {html.escape(t("Hinweis ist ausgeschaltet – einschalten"))}</a></div>'
                if edit else "")
    if not txt or (until and datetime.date.today().isoformat() > until):
        return f'<div class="notice empty"><a class="nedit" href="/#spg-card">+ {html.escape(t("Hinweis hinzufügen"))}</a></div>' if edit else ""
    return f'<div class="notice"><b>{html.escape(t("Hinweis"))}:</b> {html.escape(txt)}{link}</div>'


class Notices:
    """Meldungen für die Glocke: aktuelle Probleme (verschwinden von selbst) und Infos (bis gelesen, max. 7 Tage)."""
    def __init__(self):
        self.lock = threading.Lock()
        self.infos = []          # {id, level, title, text, link, time}
        self.dismissed = {}      # id → Zeitpunkt
        self.n = 0

    def add(self, title, text="", link="", level="info"):
        with self.lock:
            self.n += 1
            self.infos.append({"id": f"i{int(time.time())}-{self.n}", "level": level, "title": title, "text": text,
                               "link": link, "time": datetime.datetime.now().isoformat(timespec="seconds")})
            self.infos = self.infos[-30:]

    def dismiss(self, nid, everything=False, current=()):
        with self.lock:
            now = time.time()
            if everything:
                for n in list(current) or []:
                    self.dismissed[n] = now
                self.infos = []
                self.dismissed["*"] = now
            elif nid.startswith("i"):
                self.infos = [i for i in self.infos if i["id"] != nid]
            else:
                self.dismissed[nid] = now

    def current(self, cfg, printers=None):
        out = []
        printers = printers if printers is not None else printers_overview(cfg)
        for p in printers:
            if p.get("light") in ("bad", "warn"):
                out.append({"id": "printer:" + p["name"], "level": "bad" if p["light"] == "bad" else "warn",
                            "title": f"Drucker „{p['name']}“: {p.get('status_text') or p.get('status') or 'Störung'}",
                            "text": p.get("hint", ""), "link": "raw-card" if p.get("type") in ("network", "usb") else "sys-card"})
        q = QUEUE.snapshot()
        if q:
            out.append({"id": "queue", "level": "warn", "title": f"{len(q)} Auftrag/Aufträge warten",
                        "text": "Drucker nicht erreichbar – Warteschlange prüfen", "link": "q-card"})
        if UPDATE.get("available"):
            out.append({"id": "update:" + str(UPDATE.get("latest")), "level": "warn",
                        "title": f"Update verfügbar: {VERSION} → {UPDATE.get('latest')}", "text": "", "link": "upd-card"})
        now = time.time()
        with self.lock:
            active = {n["id"] for n in out}
            # behobene Probleme vergessen, damit sie beim nächsten Auftreten wieder erscheinen
            for k in [k for k in self.dismissed if k != "*" and not k.startswith("i") and k not in active]:
                del self.dismissed[k]
            shown = [n for n in out if not (n["id"] in self.dismissed and now - self.dismissed[n["id"]] < 86400)]
            cutoff = (datetime.datetime.now() - datetime.timedelta(days=7)).isoformat()
            self.infos = [i for i in self.infos if i["time"] >= cutoff]
            return shown + list(reversed(self.infos))


NOTICES = Notices()


def _read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip("\x00\n ")
    except OSError:
        return default


def default_iface():
    for line in _read("/proc/net/route").splitlines()[1:]:
        parts = line.split()
        if len(parts) > 2 and parts[1] == "00000000":
            return parts[0]
    return ""


def device_info(cfg):
    """Angaben für den Reiter „Info“ und `linprint info` – ohne Geheimnisse."""
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?', _read("/etc/os-release"), re.M))
    mem = dict(re.findall(r"^(\w+):\s+(\d+)", _read("/proc/meminfo"), re.M))
    try:
        du = shutil.disk_usage(cfg.root)
        disk = {"total_gb": round(du.total / 1e9, 1), "free_gb": round(du.free / 1e9, 1)}
    except OSError:
        disk = {}
    try:
        up = int(float(_read("/proc/uptime", "0").split()[0]))
    except (ValueError, IndexError):
        up = 0
    iface = default_iface()
    ci = cert_info(cfg.cert_file) or {}
    fp = ""
    try:
        with open(cfg.cert_file, encoding="ascii") as f:
            fp = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest().upper()
            fp = ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))
    except (OSError, ValueError):
        pass
    hardened = is_hardened(cfg)
    return {"version": VERSION, "channel": update_channel(cfg),
            "update": {"available": bool(UPDATE.get("available")), "latest": UPDATE.get("latest")},
            "model": _read("/proc/device-tree/model") or platform.machine(),
            "os": osr.get("PRETTY_NAME", platform.platform()), "kernel": platform.release(),
            "python": platform.python_version(), "storage": storage_text(cfg)[0],
            "mem_mb": round(int(mem.get("MemTotal", 0)) / 1024), "mem_free_mb": round(int(mem.get("MemAvailable", 0)) / 1024),
            "disk": disk, "hostname": socket.gethostname(), "ips": local_ips(), "iface": iface,
            "mac": _read(f"/sys/class/net/{iface}/address") if iface else "", "uptime": up,
            "cert": {"expires": ci["expires"].date().isoformat() if ci.get("expires") else "", "days_left": ci.get("days_left"),
                     "fingerprint": fp},
            "hardened": hardened, "web_mode": web_mode(cfg), "author": AUTHOR,
            "repo": cfg.get("update", "repo"), "support": {k: cfg.get("status", k) for k in DEFAULTS["status"]},
            "about": ABOUT_TEXT, "copyright": f"© {COPYRIGHT_YEAR} {AUTHOR} · Alle Rechte vorbehalten"}


def info_text(cfg):
    d = device_info(cfg)
    up = d["uptime"]
    lines = [f"LinPrint {d['version']} (Kanal {d['channel']})" + (f" · Update {d['update']['latest']} verfügbar" if d["update"]["available"] else " · aktuell"),
             f"Gerät:        {d['model']}",
             f"System:       {d['os']} · Kernel {d['kernel']} · Python {d['python']}",
             f"Speicher:     {d['storage']} · RAM {d['mem_mb']} MB ({d['mem_free_mb']} MB frei)"
             + (f" · Disk {d['disk'].get('free_gb')} von {d['disk'].get('total_gb')} GB frei" if d["disk"] else ""),
             f"Netzwerk:     {d['hostname']} · {', '.join(d['ips']) or '–'} · MAC {d['mac'] or '–'}",
             f"Laufzeit:     {up // 86400} Tage {up % 86400 // 3600} Std.",
             f"Zertifikat:   gültig bis {d['cert']['expires'] or '–'} · SHA-256 {d['cert']['fingerprint'] or '–'}",
             f"Gehärtet:     {'ja' if d['hardened'] else 'nein'} · Weboberfläche: {WEB_MODE_TEXT.get(d['web_mode'], d['web_mode'])}",
             ABOUT_TEXT, f"© {COPYRIGHT_YEAR} {d['author']} · Alle Rechte vorbehalten · https://github.com/{d['repo']}"]
    sup = d["support"]
    if sup.get("support_name") or sup.get("support_phone"):
        lines.append(f"Support:      {sup.get('support_name')} {sup.get('support_phone')} {sup.get('support_email')}".rstrip())
    return "\n".join(lines)


def status_lines_safe(cfg):
    """Kurzübersicht für die Web-Konsole (ANSI-Farben, ohne Netzwerkaufruf an sich selbst)."""
    dot = lambda lvl: {"ok": "\033[32m●\033[0m", "warn": "\033[33m●\033[0m", "bad": "\033[31m●\033[0m"}.get(lvl, "●")
    ps = printers_overview(cfg)
    lines = [f"  {dot('ok')} Dienst        läuft · LinPrint {VERSION}"]
    if not ps:
        lines.append(f"  {dot('warn')} Drucker       noch keiner eingerichtet")
    col = {"ok": "32", "warn": "33", "bad": "31"}
    if len(ps) == 1:
        p = ps[0]
        lines.append(f"  {dot(p['light'])} Drucker       {p['name']:<18} {p.get('status_text') or p.get('status') or ''}")
    elif ps:      # mehrere Drucker: ein Punkt für die Gesamtlage, Drucker mit Pfeil, getrennt nach Etikett / Büro (CUPS)
        bad = sum(1 for p in ps if p.get("light") == "bad")
        lines.append(f"  {dot('bad' if bad == len(ps) else 'warn' if bad else 'ok')} Drucker       {len(ps) - bad} bereit"
                     + (f" · {bad} gestört" if bad else ""))
        w = min(30, max(len(p["name"]) for p in ps))
        for kind, lab in (("raw", "Etikett"), ("system", "Büro (CUPS)")):
            grp = [p for p in ps if (p["type"] == "system") == (kind == "system")]
            for i, p in enumerate(grp):
                st = p.get("status_text") or p.get("status") or ""
                lines.append(f"    \033[2m{lab if i == 0 else '':<13}\033[0m → {p['name'][:30]:<{w}}  "
                             f"\033[{col.get(p.get('light'), '0')}m{st}\033[0m")
    q = QUEUE.snapshot()
    lines.append(f"  {dot('warn' if q else 'ok')} Warteschlange {len(q) if q else 'leer'}  ·  heute {STATS.today_total()} Etiketten")
    lines.append(f"  {dot('warn' if UPDATE.get('available') else 'ok')} Update        "
                 + (f"{UPDATE.get('latest')} verfügbar" if UPDATE.get("available") else f"aktuell ({VERSION})"))
    return lines


# Befehle, die die Web-Konsole ausführen darf (alles andere → SSH)
CONSOLE_SUBWORDS = {   # Unterbefehle, die in der Web-Konsole klein geschrieben werden (Gross-/Kleinschreibung egal)
    "on", "off", "list", "show", "set", "get", "status", "add", "remove", "rename", "ignore", "unignore", "merge", "create",
    "restore", "clean", "head", "test", "renew", "ca", "self", "trust", "confirm", "rollback", "template", "channel", "send",
    "calibrate", "feed", "pause", "resume", "cancel", "config", "info", "summary", "enable", "disable", "check", "install",
    "counter-clean", "counter-head", "clear", "flush", "redirect", "station", "cert", "assign",
}
CONSOLE_ALLOWED = {
    "status", "queue", "station", "stats", "top", "analyse", "most", "last", "printer", "ping", "net", "ifconfig",
    "ipconfig", "port", "show", "backup", "sdcard", "reprint", "alerts", "update", "downgrade", "rollback", "doctor",
    "discover", "probe", "printers", "add-printer", "add-cups", "drivers", "remove-printer", "default", "zebra",
    "config", "capture", "test", "cert", "firewall", "web", "praxis", "preview", "version", "help", "info", "feature",
    "cups", "restart", "reboot", "pc", "ticket", "rmm", "security",
}


class Console:
    """Web-Konsole: pro Sitzung höchstens ein laufender Befehl, eigene Prozessgruppe, sauberer Abbruch."""
    IDLE = 600          # Sekunden ohne Eingabe → Konsole zu
    MAX_RUNTIME = 600   # Sekunden pro Befehl

    def __init__(self):
        self.lock = threading.Lock()
        self.sessions = {}   # token → {"user", "ip", "last", "job"}
        self.jobs = {}       # job_id → {"proc", "buf", "done", "code", "token", "started"}

    def _session(self, token):
        s = self.sessions.get(token)
        if not s or time.time() - s["last"] > self.IDLE:
            if s:
                self.close(token)
            raise PermissionError("Konsole nicht geöffnet oder abgelaufen – bitte neu öffnen")
        s["last"] = time.time()
        return s

    def open(self, token, user, ip):
        with self.lock:
            self.sessions[token] = {"user": user, "ip": ip, "last": time.time(), "job": None}

    def close(self, token):
        s = self.sessions.pop(token, None)
        if s and s.get("job"):
            self._kill(s["job"])

    def run(self, cfg, token, user, ip, line):
        with self.lock:
            s = self._session(token)
        try:
            args = shlex.split(line)
        except ValueError as e:
            raise ValueError(f"Eingabe nicht lesbar: {e}")
        if args and args[0].lower() in ("sudo", "linprint"):
            args[0] = args[0].lower()
            if args[0] == "sudo" and len(args) > 1:
                args[1] = args[1].lower()
        if args[:2] == ["sudo", "linprint"]:
            args = args[2:]
        elif args[:1] == ["linprint"]:
            args = args[1:]
        if args:   # Befehl und Unterbefehl klein (Handys schreiben das erste Wort gross); Werte bleiben exakt
            args[0] = args[0].lower()
            if len(args) > 1 and args[1].lower() in CONSOLE_SUBWORDS:
                args[1] = args[1].lower()
            args = [a.lower() if i and a.lower() in ("on", "off") else a for i, a in enumerate(args)]
        if not args:
            return {"job": None}
        if args[0] not in CONSOLE_ALLOWED:
            raise ValueError(f"Unbekannter Befehl „{args[0]}“ – nur LinPrint-Befehle. Für alles andere SSH verwenden.")
        if s.get("job") and not self.jobs.get(s["job"], {}).get("done", True):
            self._kill(s["job"])
        env = {**os.environ, "LINPRINT_COLOR": "1", "LINPRINT_NO_BANNER": "1", "COLUMNS": "110", "PYTHONUNBUFFERED": "1",
               "TERM": "xterm-256color", "LINPRINT_CONSOLE": "1", "LINPRINT_INTERNAL_TOKEN": INTERNAL_TOKEN,
               "LINPRINT_CONSOLE_USER": str(user)[:40]}
        proc = subprocess.Popen([sys.executable, SCRIPT_PATH, "--root", cfg.root] + args, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        jid = uuid.uuid4().hex[:12]
        job = {"proc": proc, "buf": "", "done": False, "code": None, "token": token, "started": time.time()}
        self.jobs[jid] = job
        s["job"] = jid
        threading.Thread(target=self._reader, args=(jid,), daemon=True).start()
        t = threading.Timer(self.MAX_RUNTIME, self._kill, args=(jid,))
        t.daemon = True
        t.start()
        log_audit(cfg, user, "ADMIN", "CONSOLE_COMMAND", {"cmd": " ".join(args)[:200], "ip": ip})
        return {"job": jid}

    def _reader(self, jid):
        job = self.jobs[jid]
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        fd = job["proc"].stdout.fileno()
        while True:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            job["buf"] += dec.decode(chunk)
            if len(job["buf"]) > 400_000:
                job["buf"] = job["buf"][-300_000:]
        job["buf"] += dec.decode(b"", final=True)
        job["code"] = job["proc"].wait()
        job["done"] = True
        # alte Jobs aufräumen
        for k in [k for k, j in self.jobs.items() if j["done"] and time.time() - j["started"] > 3600]:
            self.jobs.pop(k, None)

    def _kill(self, jid):
        job = self.jobs.get(jid)
        if not job or job["done"]:
            return
        pgid = job["proc"].pid
        for sig, wait in ((signal.SIGINT, 2), (signal.SIGTERM, 2), (signal.SIGKILL, 1)):
            try:
                os.killpg(pgid, sig)
            except (ProcessLookupError, PermissionError):
                return
            try:
                job["proc"].wait(wait)
                return
            except subprocess.TimeoutExpired:
                continue

    def _job(self, token, jid):
        job = self.jobs.get(jid)
        if not job or job["token"] != token:
            raise PermissionError("Unbekannter Konsolen-Auftrag")
        return job

    def poll(self, token, jid, pos):
        with self.lock:
            self._session(token)
        job = self._job(token, jid)
        buf = job["buf"]
        return {"ok": True, "out": buf[pos:], "pos": len(buf), "done": job["done"], "code": job["code"]}

    def send_input(self, token, jid, text):
        with self.lock:
            self._session(token)
        job = self._job(token, jid)
        if job["done"]:
            return
        try:
            job["proc"].stdin.write((text + "\n").encode("utf-8"))
            job["proc"].stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def cancel(self, token, jid):
        self._job(token, jid)
        threading.Thread(target=self._kill, args=(jid,), daemon=True).start()


CONSOLE = Console()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    ssl_ctx = None
    allow_plain = True

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            try:
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except OSError:
                pass
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = APP, self.server_address[1]

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, ssl.SSLError, socket.timeout, TimeoutError)):
            log.debug("Verbindung von %s abgebrochen: %s", client_address[0], exc)
        else:
            log.exception("Fehler bei Anfrage von %s", client_address[0])

    def finish_request(self, request, client_address):
        """HTTP oder HTTPS am ersten Byte erkennen (0x16 = TLS-Handshake)."""
        if self.ssl_ctx:
            request.settimeout(30)
            try:
                first = request.recv(1, socket.MSG_PEEK)
            except OSError:
                return
            if not first:
                return
            if first[0] == 0x16:
                try:
                    request = self.ssl_ctx.wrap_socket(request, server_side=True)
                except (ssl.SSLError, OSError) as e:
                    log.debug("TLS-Handshake mit %s fehlgeschlagen: %s", client_address[0], e)
                    note_tls(client_address[0], False, error=e)
                    return
            elif not self.allow_plain:
                msg = b"Bitte HTTPS verwenden (https://)"
                request.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Type: text/plain; charset=utf-8\r\n"
                                b"Connection: close\r\nContent-Length: %d\r\n\r\n%s" % (len(msg), msg))
                return
        super().finish_request(request, client_address)


def make_server(bind, port, handler):
    v6 = ":" in bind
    if v6 and not socket.has_ipv6:
        bind, v6 = "0.0.0.0", False
    cls = type("Server6" if v6 else "Server4", (Server,), {"address_family": socket.AF_INET6 if v6 else socket.AF_INET})
    try:
        return cls((bind, port), handler)
    except OSError as e:
        if v6 and e.errno in (97, 99):
            return make_server("0.0.0.0", port, handler)
        raise


def ssl_context(cfg):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cfg.cert_file, cfg.key_file)
    return ctx


def serve(cfg, debug=False):
    try:
        ensure_layout(cfg)
    except PermissionError as e:
        print(f"Warnung: {e} – bitte mit sudo oder als Benutzer '{SERVICE_USER}' starten.", file=sys.stderr)
    setup_logging(cfg, console=debug, level="DEBUG" if debug else None)
    try:   # eigene CA: neue IP/Hostname (z.B. nach IP-Änderung) sofort ins Serverzertifikat
        ca_renew_if_due(cfg)
    except Exception as e:
        log.warning("Zertifikat prüfen: %s", e)
    if getattr(cfg, "migrated", None):  # Einstellungen von vor 2.0.2 übernommen
        try:
            cfg.save()
            for m in cfg.migrated:
                log.info("Einstellungen übernommen: %s", m)
            if any(m.startswith("queue.enabled") for m in cfg.migrated):
                NOTICES.add("Nachdrucken bei Druckerausfall ist jetzt aus",
                            "Aufträge schlagen sofort fehl, statt später unbemerkt gedruckt zu werden. Ändern unter Funktionen.",
                            "fx-card")
        except OSError as e:
            log.warning("Einstellungen konnten nicht gespeichert werden: %s", e)
    bind = cfg.get("network", "bind", "::")
    plan = []
    http_on, https_on = cfg.getbool("network", "http_enabled"), cfg.getbool("network", "https_enabled")
    auto = cfg.getbool("network", "tls_autodetect")
    ctx = None
    if https_on:
        if not (os.path.exists(cfg.cert_file) and os.path.exists(cfg.key_file)):
            log.warning("Kein HTTPS-Zertifikat vorhanden – erzeuge selbstsigniertes Zertifikat")
            try:
                generate_cert(cfg)
            except Exception as e:
                log.error("Zertifikat konnte nicht erzeugt werden: %s", e)
        try:
            ctx = ssl_context(cfg)
            ci = cert_info(cfg.cert_file)
            if ci and ci["days_left"] < 30:
                log.warning("HTTPS-Zertifikat läuft in %d Tagen ab – erneuern: sudo linprint cert --trust", ci["days_left"])
        except (OSError, ssl.SSLError) as e:
            log.error("HTTPS kann nicht gestartet werden: %s", e)
    # (Name, Handler, Port, TLS-Kontext, unverschlüsselt erlaubt)
    mode = web_mode(cfg)
    web = WebHandler if mode == "on" else type("StatusHandler", (WebHandler,), {"status_only": True})
    if http_on:
        plan += [("API", ApiHandler, cfg.getint("network", "api_port_http"), ctx if auto else None, True)]
        if mode != "off":
            plan += [("Web", web, cfg.getint("network", "web_port_http"), ctx if auto else None, True)]
    if ctx:
        plan += [("API", ApiHandler, cfg.getint("network", "api_port_https"), ctx, http_on and auto)]
        if mode != "off":
            plan += [("Web", web, cfg.getint("network", "web_port_https"), ctx, http_on and auto)]
    if mode != "on":
        log.info("Weboberfläche %s (sudo linprint web on)", "aus – nur Statusseite" if mode == "status" else "aus (Headless)")
    if not plan:
        log.error("Kein Listener aktiv – Abbruch")
        sys.exit(1)
    if cfg.getbool("security", "web_login") and not cfg.get("security", "web_password_hash"):
        log.warning("Kein Admin-Passwort gesetzt – Weboberfläche gesperrt. Setzen mit: sudo linprint passwd")
    cfg.session_secret()

    servers = []
    for name, handler, port, ctx, plain in plan:
        h = type(handler.__name__, (handler,), {"cfg": cfg})
        srv = None
        for attempt in range(10):
            try:
                srv = make_server(bind, port, h)
                break
            except OSError as e:
                if e.errno != 98 or attempt == 9:
                    hint = ""
                    if e.errno == 98:
                        _, ac = service_state()
                        hint = (" – der LinPrint-Dienst läuft bereits (sudo systemctl stop linprint)" if ac == "active"
                                else " – Port wird von einem anderen Programm benutzt (ss -ltnp)")
                    log.error("%s: Port %d kann nicht geöffnet werden: %s%s", name, port, e.strerror, hint)
                    for s in servers:
                        s.server_close()
                    sys.exit(1)
                time.sleep(1)
        srv.ssl_ctx, srv.allow_plain = ctx, plain
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, name=f"{name}:{port}", daemon=True).start()
        log.info("%s läuft auf Port %d (%s)", name, port,
                 "HTTP + HTTPS" if ctx and plain else ("HTTPS" if ctx else "HTTP"))

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGHUP, lambda *_: cfg.reload_if_changed())

    check_host = bind if bind not in ("::", "0.0.0.0", "") else "127.0.0.1"
    check_port = plan[0][2]
    wd_usec = int(os.environ.get("WATCHDOG_USEC", "0") or 0)

    STATS.load(cfg, writable=True)
    threading.Thread(target=QUEUE.run, args=(cfg, stop), name="queue", daemon=True).start()

    def background():
        """Druckerstatus (30 s), Statistik speichern (60 s), Zebra-Zähler (30 Min.), Updates (12 Std.)."""
        last = {"status": 0, "flush": 0, "odo": 0, "update": time.time() - 12 * 3600 + 120}
        while not stop.wait(5):
            now = time.time()
            try:
                if now - last["status"] >= 30:
                    STATUS_CACHE.update(printers=all_printers(cfg, check=True, zebra=True), time=time.time())
                    last["status"] = now
                    ALERTS.check(cfg, STATUS_CACHE["printers"])
                    REPRINT.ids()  # abgelaufene Inhalte aus dem Speicher entfernen
                if now - last["flush"] >= (900 if cfg.getbool("system", "sd_protect") else 60):
                    STATS.flush()
                    last["flush"] = now
                if now - last["odo"] >= 1800:
                    refresh_odometers(cfg)
                    last["odo"] = now
                if now - last["update"] >= 12 * 3600 and cfg.getbool("update", "check") and cfg.get("update", "repo"):
                    check_update(cfg)
                    last["update"] = now
                if now - last.setdefault("rmm", 0) >= 60:
                    last["rmm"] = now
                    if any(cfg.getbool("rmm", k) for k in ("ninjaone", "action1", "checkmk")):
                        threading.Thread(target=rmm_write_files, args=(cfg,), daemon=True).start()
                    if cfg.getbool("rmm", "kuma") and cfg.get("rmm", "kuma_push_url"):
                        threading.Thread(target=kuma_push, args=(cfg,), daemon=True).start()
                if now - last.setdefault("ca", now - 86400 + 300) >= 86400:
                    last["ca"] = now
                    try:
                        if ca_renew_if_due(cfg):
                            restart_self_later(3)   # neues Zertifikat laden
                    except Exception as e:
                        log.warning("Zertifikat-Erneuerung: %s", e)
                if now - last.setdefault("disc", now - 6 * 3600 + 180) >= 6 * 3600:   # 3 Min. nach Start, dann alle 6 h
                    last["disc"] = now
                    threading.Thread(target=background_discovery, args=(cfg,), name="discovery-bg", daemon=True).start()
            except Exception as e:
                log.debug("Hintergrundaufgabe fehlgeschlagen: %s", e)
    threading.Thread(target=background, name="background", daemon=True).start()

    def start_notice():
        if not cfg.getbool("alerts", "on_start"):
            return
        try:
            with open("/proc/uptime") as f:
                up = float(f.read().split()[0])
        except (OSError, ValueError):
            up = 9e9
        why = "nach einem Neustart des Geräts (z.B. Stromausfall)" if up < 600 else "der Dienst wurde neu gestartet"
        ALERTS.safe_send(cfg, "Dienst gestartet", f"LinPrint {VERSION} läuft wieder – {why}.")
    t = threading.Timer(45, start_notice)
    t.daemon = True
    t.start()

    def housekeeping():
        fails = 0
        while not stop.wait(min(10, wd_usec / 3e6) if wd_usec else 5):
            try:
                cfg.reload_if_changed()
            except Exception as e:
                log.debug("Reload fehlgeschlagen: %s", e)
            if wd_usec:
                if tcp_reachable(check_host, check_port, 3):
                    fails = 0
                    sd_notify("WATCHDOG=1")
                else:
                    fails += 1
                    log.warning("Selbsttest fehlgeschlagen (%d)", fails)
                    if fails < 3:
                        sd_notify("WATCHDOG=1")
    threading.Thread(target=housekeeping, name="housekeeping", daemon=True).start()

    SERVE_CFG[0] = cfg
    log.info("LinPrint %s gestartet (ROOTDIR=%s)", VERSION, cfg.root)
    sd_notify(f"READY=1\nSTATUS=LinPrint {VERSION} läuft")
    try:
        install_guard(cfg)
    except OSError as e:
        log.debug("Wächter nicht schreibbar: %s", e)
    try:
        update_startup(cfg, ports=[(check_host, check_port)])
    except Exception as e:
        log.warning("Update-Prüfung beim Start: %s", e)
    if debug:
        print("\nDebug-Modus aktiv – beenden mit Strg+C\n")
    stop.wait()
    sd_notify("STOPPING=1")
    STATS.flush()
    REPRINT.clear()
    if len(QUEUE):
        log.warning("%d wartende Druckaufträge gehen beim Beenden verloren", len(QUEUE))
    log.info("LinPrint wird beendet")
    for s in servers:
        s.shutdown()
        s.server_close()


# ==========================================================================
# Schriftzug und Statusanzeige in der Shell
# ==========================================================================

_GLYPHS = {
    "L": ["██╗     ", "██║     ", "██║     ", "██║     ", "███████╗", "╚══════╝"],
    "I": ["██╗", "██║", "██║", "██║", "██║", "╚═╝"],
    "N": ["███╗   ██╗", "████╗  ██║", "██╔██╗ ██║", "██║╚██╗██║", "██║ ╚████║", "╚═╝  ╚═══╝"],
    "P": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔═══╝ ", "██║     ", "╚═╝     "],
    "R": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██║  ██║", "╚═╝  ╚═╝"],
    "T": ["████████╗", "╚══██╔══╝", "   ██║   ", "   ██║   ", "   ██║   ", "   ╚═╝   "],
}
_PRINT_GRADIENT = [80, 43, 37, 36, 30, 30]  # Petrol, oben hell → unten dunkel


def _fancy_terminal():
    enc = (getattr(sys.stdout, "encoding", "") or "").lower()
    return sys.stdout.isatty() and "utf" in enc and os.environ.get("TERM", "") not in ("dumb", "")


HEADER_BARCODE = "██▏▌▕█▏▏██▕▐▏█▌▕▏██▏▐▕█▏▌▕▐█▏▕██▏▌█"
HEADER_BAR_SHADES = (44, 43, 37, 36, 30, 29)  # Petrol, oben hell → unten dunkel
HEADER_DIGITS = "4 711202 617019 2"
HEADER_SUB = "Etiketten-Druckdienst für Zebra & CUPS"


def _logo_rows():
    rows = []
    for row in range(6):
        out = ""
        for idx, ch in enumerate("LINPRINT"):
            main, shade = (255, 244) if idx < 3 else (_PRINT_GRADIENT[row], 23)
            for c in _GLYPHS[ch][row] + " ":
                if c == "█":
                    out += f"\033[38;5;{main}m{c}"
                elif c.strip():
                    out += f"\033[38;5;{shade}m{c}"
                else:
                    out += c
        rows.append(out + "\033[0m")
    return rows


def header_lines(cols=None, right=None, force=False):
    """Kopf als Liste von Zeilen (ANSI). Breite ≥ 100: Rahmen mit Barcode und Logo,
    ≥ 76: Rahmen mit Logo, ≥ 70: Logo ohne Rahmen, sonst kleiner Schriftzug."""
    cols = cols or shutil.get_terminal_size((100, 24)).columns
    right = right or f"v{VERSION} · by {AUTHOR}"
    logo, lw = _logo_rows(), 67
    if cols < 70:
        if force:
            return [f"\033[38;5;36m{ln}\033[0m" for ln in BANNER.strip("\n").splitlines()] + \
                   [f"\033[2m  {HEADER_SUB}\033[0m", f"\033[2m  {right}\033[0m"]
        return [color("38;5;36", ln) for ln in BANNER.strip("\n").splitlines()] + \
               [color("2", f"  {HEADER_SUB}"), color("2", f"  {right}")]
    if cols < 76:
        return ["  " + r for r in logo] + [f"  \033[1m{HEADER_SUB}\033[0m", f"  \033[38;5;244m{right}\033[0m"]
    room = cols - (2 + 4 + lw + 1 + 2)          # Platz für den Strichcode links vom Logo
    # die Fusszeile (Untertitel + rechter Text) braucht auch Platz neben dem Strichcode
    room = min(room, cols - (2 + 4 + len(HEADER_SUB) + len(right) + 2 + 1 + 2 + 1))
    bar = HEADER_BARCODE[:room] if room >= 12 else ""
    left = len(bar) + 4 if bar else 0
    inner = 2 + left + lw + 1
    o = lambda t: f"\033[38;5;30m{t}\033[0m"
    lines = [o("╭" + "─" * inner + "╮"), o("│") + " " * inner + o("│")]
    for i, r in enumerate(logo):
        b = f"\033[38;5;{HEADER_BAR_SHADES[i]}m{bar}\033[0m    " if bar else ""
        lines.append(o("│") + "  " + b + r + " " + o("│"))
    lines.append(o("│") + " " * inner + o("│"))
    gap = inner - 2 - left - len(HEADER_SUB) - len(right) - 2
    digits = f"\033[38;5;30m{(HEADER_DIGITS if len(bar) > len(HEADER_DIGITS) else HEADER_DIGITS.replace(' ', '')[:len(bar)]).center(len(bar))}\033[0m    " if bar else ""
    lines.append(o("│") + "  " + digits + f"\033[1m{HEADER_SUB}\033[0m" + " " * max(1, gap)
                 + f"\033[38;5;244m{right}\033[0m  " + o("│"))
    lines.append(o("╰" + "─" * inner + "╯"))
    return lines


def big_banner():
    """Grosser Kopf: eingerahmt, Barcode links, Schriftzug „LinPrint“ rechts."""
    if not _fancy_terminal():
        return color("38;5;37", BANNER.rstrip("\n"))
    return "\n".join(header_lines())


def _dot(level):
    return color({"ok": "32", "warn": "33", "error": "31"}.get(level, "2"), "●")


def _uptime(sec):
    d, rest = divmod(int(sec), 86400)
    h, m = rest // 3600, (rest % 3600) // 60
    return f"{d} T {h} Std" if d else (f"{h} Std {m} Min" if h else f"{m} Min")


def fetch_summary(cfg):
    """Status vom laufenden Dienst holen (nur lokal, schnell – nutzt dessen Zwischenspeicher)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    targets = []
    if cfg.getbool("network", "http_enabled"):
        targets.append(f"http://127.0.0.1:{cfg.get('network', 'api_port_http')}")
    if cfg.getbool("network", "https_enabled"):
        targets.append(f"https://127.0.0.1:{cfg.get('network', 'api_port_https')}")
    for base in targets:
        try:
            with opener.open(base + "/internal/summary", timeout=2) as r:
                return json.load(r)
        except Exception:
            continue
    return None


INTERNAL_TOKEN = secrets.token_hex(16)   # nur für Befehle aus der Web-Konsole (z.B. Neustart)


def internal_call(cfg, path, data=None):
    """Lokaler Aufruf an den laufenden Dienst (Warteschlange, Arbeitsplätze)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    bases = []
    if cfg.getbool("network", "http_enabled"):
        bases.append(f"http://127.0.0.1:{cfg.get('network', 'api_port_http')}")
    if cfg.getbool("network", "https_enabled"):
        bases.append(f"https://127.0.0.1:{cfg.get('network', 'api_port_https')}")
    last = None
    for base in bases:
        try:
            req = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                                         headers={"Content-Type": "application/json",
                                                  "X-LinPrint-Token": os.environ.get("LINPRINT_INTERNAL_TOKEN", "")})
            with opener.open(req, timeout=10) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                raise PrintError(json.load(e).get("error", str(e)))
            except ValueError:
                raise PrintError(str(e))
        except Exception as e:
            last = e
    raise PrintError(f"Der LinPrint-Dienst ist nicht erreichbar ({last}) – läuft er? sudo systemctl start linprint")


def _stc(p):
    """Zustand eines Druckers in Farbe: grün bereit, gelb Warnung, rot Störung (ohne Farbe als Text)."""
    c = {"Available": "32", "Printing": "32", "Warning": "33"}.get(p.get("status"), "31")
    return color(c, p.get("status_text") or p.get("status") or "")


def status_lines(cfg, summary):
    L = []

    def row(level, label, text):
        L.append(f"  {_dot(level)} {color('1', f'{label:<14}')}{text}")

    if summary:
        row("ok", "Dienst", f"läuft seit {_uptime(summary['uptime'])}" + color("2", f"  ·  {summary['web']}"))
        ps = summary.get("printers", [])
        if not ps:
            row("warn", "Drucker", "noch keiner eingerichtet – linprint discover -i")
        lv = lambda p: {"Available": "ok", "Warning": "warn", "Printing": "ok"}.get(p["status"], "error")
        if len(ps) == 1:      # ein Drucker: wie bisher eine Zeile mit Punkt
            p = ps[0]
            row(lv(p), "Drucker", f"{p['name']:<20} {_stc(p)}")
        elif ps:              # mehrere: ein Punkt für die Gesamtlage, Drucker mit Pfeil, getrennt nach Art
            bad = sum(1 for p in ps if lv(p) == "error")
            row("error" if bad == len(ps) else "warn" if bad else "ok", "Drucker",
                f"{len(ps) - bad} bereit" + (f" · {bad} gestört" if bad else ""))
            w = min(30, max(len(p["name"]) for p in ps))
            for kind, lab in (("raw", "Etikett"), ("system", "Büro (CUPS)")):
                grp = [p for p in ps if (p.get("type") == "system") == (kind == "system")]
                for i, p in enumerate(grp[:8]):
                    L.append(f"    {color('2', f'{lab if i == 0 else "":<13}')} → {p['name'][:30]:<{w}}  {_stc(p)}")
                if len(grp) > 8:
                    L.append(color("2", f"                    … und {len(grp) - 8} weitere (linprint printers)"))
        q = summary.get("queue", 0)
        row("warn" if q else "ok", "Warteschlange",
            (f"{q} Auftrag/Aufträge warten – linprint queue" if q else "leer") +
            color("2", f"  ·  heute {summary.get('today', 0)} Etiketten"))
        if summary.get("stations"):
            row("ok", "Arbeitsplätze", f"{summary['stations']} zugeordnet")
        up = summary.get("update") or {}
        if up.get("available"):
            row("warn", "Update", f"Version {up.get('latest')} verfügbar – sudo linprint update")
        elif up.get("latest"):
            row("ok", "Update", f"aktuell ({VERSION})")
        if summary.get("capture"):
            row("warn", "Mitschnitt", "aktiv – linprint capture show")
    else:
        en, ac = service_state()
        if ac == "active":
            row("warn", "Dienst", "läuft, antwortet aber nicht – linprint service logs")
        elif ac in ("inactive", "failed"):
            row("error", "Dienst", f"{'gestoppt' if ac == 'inactive' else 'fehlgeschlagen'} – sudo systemctl start linprint")
        else:
            row("warn", "Dienst", "nicht installiert – sudo linprint service install")
    return "\n".join(L)


def print_header(cfg, summary="fetch"):
    print(big_banner())
    print()
    print(status_lines(cfg, fetch_summary(cfg) if summary == "fetch" else summary))
    print()


def status_check(summary):
    """Für Überwachung (NinjaOne, Nagios …): (Exit-Code, Text). 0 = alles bereit, 1 = Störung, 2 = Dienst aus."""
    if not summary:
        return 2, "CRITICAL: LinPrint-Dienst antwortet nicht"
    ps = summary.get("printers", [])
    bad = [f"{p['name']}: {p.get('status_text') or p.get('status')}" for p in ps
           if p.get("status") not in ("Available", "Printing")]
    q = summary.get("queue", 0)
    if not ps:
        return 1, "WARNING: kein Drucker eingerichtet"
    if bad or q:
        return 1, "WARNING: " + "; ".join(bad + ([f"{q} Auftrag/Aufträge in der Warteschlange"] if q else []))
    return 0, f"OK: {len(ps)} Drucker bereit, heute {summary.get('today', 0)} Etiketten (LinPrint {summary.get('version')})"


def cmd_status(cfg, args):
    summary = fetch_summary(cfg)
    if getattr(args, "check", False):
        code, text = status_check(summary)
        print(text)
        raise SystemExit(code)
    if args.json:
        print(json.dumps(summary or {"running": False, "service": service_state()}, ensure_ascii=False, indent=2))
        return
    if args.motd and not sys.stdout.isatty():
        return
    if os.environ.get("LINPRINT_NO_BANNER") and not args.motd:
        print(status_lines(cfg, summary) + "\n")
        return
    print_header(cfg, summary)
    if not args.motd:
        print(color("2", "  Befehle: linprint --help  ·  Diagnose: linprint doctor  ·  Drucker: linprint printers\n"))


MOTD_PATH = "/etc/profile.d/linprint.sh"
MOTD_SCRIPT = """# LinPrint: Schriftzug und Status beim Anmelden – abschalten mit: sudo linprint motd off
case $- in *i*) ;; *) return 0 2>/dev/null || exit 0 ;; esac
if [ -t 1 ] && command -v linprint >/dev/null 2>&1; then
  linprint status --motd 2>/dev/null
fi
"""


def set_motd(on):
    if on:
        with open(MOTD_PATH, "w") as f:
            f.write(MOTD_SCRIPT)
        os.chmod(MOTD_PATH, 0o644)
    elif os.path.exists(MOTD_PATH):
        os.remove(MOTD_PATH)


def cmd_motd(cfg, args):
    if args.action == "status":
        print("Status beim Anmelden: " + ("an" if os.path.exists(MOTD_PATH) else "aus"))
        return
    need_root(f"motd {args.action}")
    set_motd(args.action == "on")
    print("Beim nächsten Anmelden (SSH/Konsole) werden Schriftzug und Status angezeigt." if args.action == "on"
          else "Anzeige beim Anmelden abgeschaltet.")


# ==========================================================================
# Warteschlange, Arbeitsplätze, Statistik, Sicherung, Update (CLI)
# ==========================================================================

def _ago(sec):
    return f"{sec // 60} Min" if sec >= 60 else f"{sec} s"


def cmd_queue(cfg, args):
    a = args.action
    if a == "list":
        items = internal_call(cfg, "/internal/queue")["queue"]
        if not items:
            print("Die Warteschlange ist leer.")
        for i in items:
            print(f"{i['id']}  {i['printer']:<18} {i['type']:<4} {i['copies']}x  wartet {_ago(i['age']):<7} "
                  f"{i['attempts']} Versuche  {color('2', i['error'][:60])}")
        return
    payload = {"action": a, "id": args.id, "printer": args.printer}
    if a in ("delete", "redirect") and not args.id:
        raise SystemExit(f"Aufruf: linprint queue {a} ID" + (" DRUCKER" if a == "redirect" else ""))
    r = internal_call(cfg, "/internal/queue", payload)
    print(r.get("message", "OK"))


def cmd_station(cfg, args):
    a = args.action
    if a == "list":
        st = load_stations(cfg)
        if not st:
            print("Keine Arbeitsplätze zugeordnet – Beispiel: linprint station add Empfang 192.168.1.23 --label ZD411")
        for s in st:
            print(f"{s['name']:<20} {s['match']:<20} Etikett: {s['label'] or '–':<16} Dokument: {s['document'] or '–':<16}"
                  + (" [immer]" if s.get("override") else ""))
    elif a == "add":
        if not args.address:
            raise SystemExit("Aufruf: linprint station add NAME ADRESSE --label DRUCKER [--document DRUCKER] [--always]")
        save_station(cfg, args.name, args.address, args.label or "", args.document or "", args.always)
        print(f"Arbeitsplatz '{args.name}' gespeichert.")
    elif a == "remove":
        remove_station(cfg, args.name)
        print(f"Arbeitsplatz '{args.name}' entfernt.")
    else:  # clients
        items = internal_call(cfg, "/internal/clients")["clients"]
        if not items:
            print("Noch keine Anfragen von Arbeitsplätzen seit dem Start des Dienstes.")
        for c in items:
            print(f"{c['ip']:<18} zuletzt {c['last'].replace('T', ' ')}  {c['count']:>4} Anfragen  "
                  f"{('→ ' + c['station']) if c['station'] else color('33', 'nicht zugeordnet')}")


def cmd_stats(cfg, args):
    if getattr(args, "by", "printer") == "client" or getattr(args, "printer", None):
        return print_clients(cfg, getattr(args, "printer", None), max(1, getattr(args, "days", 30) or 30))
    st = load_stats_live(cfg).summary([p["name"] for p in all_printers(cfg, check=False)])
    print(color("1", f"Gedruckte Etiketten{' seit ' + st['since'] if st.get('since') else ''}\n"))
    print(f"  {'Drucker':<22}{'Heute':>7}{'7 Tage':>9}{'30 Tage':>9}{'Gesamt':>10}   letzte 14 Tage")
    bars = " ▁▂▃▄▅▆▇█"
    for p in st["printers"]:
        mx = max(p["series"]) or 1
        spark = "".join(bars[round(v / mx * 8)] if v else "·" for v in p["series"])
        print(f"  {p['name'][:21]:<22}{p['today']:>7}{p['week']:>9}{p['month']:>9}{p['total']:>10}   {color('38;5;37', spark)}")
    zebras = [p for p in cfg.manual_printers() if p.get("language") == "zpl"]
    if zebras and not args.no_odometer:
        print(color("1", "\nZähler der Zebra-Drucker\n"))
        warn_km = int(cfg.get("stats", "head_warn_km", "0") or 0)
        for p in zebras:
            try:
                o = read_odometer(p)
            except Exception:
                o = None
            if not o:
                print(f"  {p['name']:<22}{color('2', 'nicht abfragbar')}")
                continue
            km = (o["head_new_cm"] or 0) / 100000
            flag = color("33", f"  ! Druckkopf über {warn_km} km") if warn_km and km >= warn_km else ""
            print(f"  {p['name']:<22}Druckkopf {_fmt_len(o['head_new_cm']):>10} · seit Reinigung {_fmt_len(o['head_clean_cm']):>10}"
                  f" · gesamt {_fmt_len(o['total_cm']):>10}" + (f" · {o['labels']} Etiketten" if o['labels'] is not None else "") + flag)


def _fmt_len(cm):
    if cm is None:
        return "–"
    return f"{cm / 100000:.2f} km" if cm >= 100000 else f"{cm / 100:.1f} m"


def cmd_backup(cfg, args):
    if args.action == "create":
        need_root("backup create")
        pw = ""
        if args.encrypt:
            pw = ask_password("Passwort für die Sicherung")
        data, name = make_backup(cfg, pw)
        path = args.file or os.path.join(os.getcwd(), name)
        with open(path, "wb") as f:
            f.write(data)
        os.chmod(path, 0o600)
        print(f"Sicherung gespeichert: {path} ({len(data) // 1024} KB" + (", verschlüsselt)" if pw else ")"))
        if not pw:
            print(color("33", "  Hinweis: enthält Passwort-Hash und HTTPS-Schlüssel – sicher aufbewahren (oder --encrypt)."))
    else:
        need_root("backup restore")
        if not args.file:
            raise SystemExit("Aufruf: sudo linprint backup restore DATEI")
        with open(args.file, "rb") as f:
            data = f.read()
        pw = getpass.getpass("  Passwort der Sicherung: ") if data[:8] == b"Salted__" else ""
        manifest, restored = restore_backup(cfg, data, pw)
        print(f"Wiederhergestellt: Sicherung vom {manifest.get('created', '?').replace('T', ' ')} "
              f"({manifest.get('host', '?')}, Version {manifest.get('version', '?')})")
        for r in restored:
            print(f"  {color('32', '✓')} {r}")
        own_tree(cfg.root)
        if service_state()[1] == "active":
            systemctl("restart", "linprint")
            print("Dienst neu gestartet.")


def cmd_sdcard(cfg, args):
    kind = root_storage()
    label = {"sd": "SD-Karte", "ssd": "SSD/Festplatte"}.get(kind, "unbekannt")
    if args.action == "status":
        on = cfg.getbool("system", "sd_protect")
        print(f"Datenträger:        {label}")
        print(f"SD-Karten-Schutz:   {'an' if on else 'aus'}")
        print(f"Logs:               {cfg.log_dir}" + ("  (Arbeitsspeicher, nach Neustart leer)" if on else ""))
        print(f"Systemprotokoll:    {'im Arbeitsspeicher' if os.path.exists(JOURNALD_DROPIN) else 'auf dem Datenträger'}")
        if kind == "sd" and not on:
            print(color("33", "\nEmpfehlung: sudo linprint sdcard on"))
        return
    need_root(f"sdcard {args.action}")
    on = args.action == "on"
    if on and kind == "ssd" and not args.force:
        print("Der Pi startet von einer SSD/Festplatte – der Schutz ist dort nicht nötig.")
        print("Trotzdem einschalten:  sudo linprint sdcard on --force")
        return
    cfg.set("system", "sd_protect", "true" if on else "false")
    cfg.save()
    if on:
        os.makedirs(os.path.dirname(JOURNALD_DROPIN), exist_ok=True)
        with open(JOURNALD_DROPIN, "w") as f:
            f.write("# LinPrint: Systemprotokoll im Arbeitsspeicher halten (SD-Karte schonen)\n"
                    "[Journal]\nStorage=volatile\nRuntimeMaxUse=48M\n")
    elif os.path.exists(JOURNALD_DROPIN):
        os.remove(JOURNALD_DROPIN)
    systemctl("restart", "systemd-journald")
    if service_state()[1] == "active":
        if os.path.exists(UNIT_PATH):  # RuntimeDirectory in älteren Unit-Dateien nachrüsten
            with open(UNIT_PATH, "w") as f:
                f.write(unit_text(cfg))
            systemctl("daemon-reload")
        systemctl("restart", "linprint")
    if on:
        ok("SD-Karten-Schutz an")
        print("    · LinPrint-Logs liegen im Arbeitsspeicher (/run/linprint), nach einem Neustart sind sie leer")
        print("    · Statistik wird alle 15 Minuten statt jede Minute gespeichert")
        print("    · Systemprotokoll (journald) im Arbeitsspeicher, max. 48 MB")
    else:
        ok("SD-Karten-Schutz aus – Logs wieder unter " + os.path.join(cfg.root, "logs"))


def cmd_reprint(cfg, args):
    if not args.id:
        r = internal_call(cfg, "/internal/jobs")
        avail = r.get("reprint", {})
        jobs = [j for j in r["jobs"] if j["id"] in avail]
        if not jobs:
            mins = cfg.get("jobs", "reprint_minutes", "10")
            print(f"Keine Aufträge zum erneuten Drucken (Inhalte bleiben {mins} Min. im Arbeitsspeicher)."
                  if mins != "0" else "„Erneut drucken“ ist ausgeschaltet (jobs.reprint_minutes = 0).")
        for j in jobs:
            print(f"{j['id']}  {j['time'].replace('T', ' ')}  {j['type']:<4} {j['printer']:<20} noch {avail[j['id']] // 60} Min")
        if jobs:
            print("\nErneut drucken:  linprint reprint ID [--printer NAME]")
        return
    r = internal_call(cfg, "/internal/reprint", {"id": args.id, "printer": args.printer})
    j = r["job"]
    print(f"Erneut gesendet an {j['printer']}: {j['message']}")


def cmd_alerts(cfg, args):
    if args.action == "test":
        if not Alerts.configured(cfg):
            raise SystemExit("Keine Benachrichtigung eingerichtet. Beispiel:\n"
                             "  sudo linprint config set alerts.webhook_url https://ntfy.sh/meine-praxis-drucker")
        Alerts().send(cfg, "Testmeldung", "Testmeldung von der Kommandozeile. Benachrichtigungen funktionieren.")
        print("Testmeldung gesendet.")
    else:
        for k in DEFAULTS["alerts"]:
            v = cfg.get("alerts", k)
            print(f"  alerts.{k:<16} {'********' if k == 'smtp_password' and v else v}")


# ==========================================================================
# CLI-Befehle
# ==========================================================================

def in_web_console():
    return os.environ.get("LINPRINT_CONSOLE") == "1"


def need_root(action, console=False):
    """Root nötig. console=True: in der Web-Konsole (angemeldeter Admin, läuft als Dienst-Benutzer) erlaubt –
    gilt nur für reine Einstellungen, die der Dienst selbst schreiben darf."""
    if is_root() or (console and in_web_console()):
        return
    if in_web_console():
        raise SystemExit(f"„{action}“ braucht Root-Rechte und geht in der Web-Konsole nicht – "
                         f"bitte in der Weboberfläche ändern oder per SSH:  sudo linprint {action}")
    raise SystemExit(f"'{action}' benötigt root-Rechte – bitte mit sudo ausführen:  sudo linprint {action}")


def actor():
    """Wer handelt: in der Web-Konsole der angemeldete Admin, sonst der Shell-Benutzer."""
    u = os.environ.get("LINPRINT_CONSOLE_USER") if in_web_console() else ""
    return f"{u} (Web-Konsole)" if u else getpass.getuser()


def sudo_hint():
    """In der Web-Konsole ohne „sudo“ (gibt es dort nicht)."""
    return "" if in_web_console() else "sudo "


WEB_MODES = ("on", "status", "off")


def web_mode(cfg):
    m = (cfg.get("network", "web_mode", "on") or "on").strip().lower()
    return m if m in WEB_MODES else "on"


def web_ports(cfg):
    ports = []
    if cfg.getbool("network", "http_enabled"):
        ports.append(cfg.getint("network", "web_port_http"))
    if cfg.getbool("network", "https_enabled"):
        ports.append(cfg.getint("network", "web_port_https"))
    return ports


def configured_ports(cfg):
    """Ports, die LinPrint öffnet (Firewall): Druck-API immer, Weboberfläche nur wenn nicht Headless."""
    ports = []
    if cfg.getbool("network", "http_enabled"):
        ports.append(cfg.getint("network", "api_port_http"))
    if cfg.getbool("network", "https_enabled"):
        ports.append(cfg.getint("network", "api_port_https"))
    return ports + (web_ports(cfg) if web_mode(cfg) != "off" else [])


# --------------------------------------------------------------------------
# Praxis-Stammdaten (Grundlage für Support-Tickets in 2.1; Name = general.site_name)
# --------------------------------------------------------------------------

PRAXIS_FIELDS = [  # Schlüssel, Bezeichnung, Shell-Namen
    ("name", "Praxisname", ("name", "praxis", "praxisname")),
    ("address", "Adresse", ("adresse", "address")),
    ("phone", "Telefon", ("telefon", "tel", "phone")),
    ("email", "E-Mail", ("email", "e-mail", "mail")),
    ("contact", "Ansprechperson", ("ansprechperson", "kontakt", "contact")),
    ("customer_no", "Kunden-/Vertragsnr.", ("kundennummer", "vertragsnummer", "kunde", "customer_no")),
    ("glpi_entity", "GLPI-Entität", ("glpi-entitaet", "glpi-entität", "entitaet", "entität", "glpi_entity")),
    ("glpi_location", "GLPI-Standort", ("glpi-standort", "standort", "glpi_location")),
]
DOCTOR_FIELDS = [("name", "Name"), ("specialty", "Fachrichtung"), ("zsr", "ZSR-Nr."), ("gln", "GLN"), ("sender", "Einsender-Nr.")]


def praxis_path(cfg):
    return os.path.join(cfg.config_dir, "praxis.json")


def load_praxis(cfg):
    try:
        with open(praxis_path(cfg), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    out = {k: str(d.get(k, "") or "") for k, _, _ in PRAXIS_FIELDS if k != "name"}
    out["name"] = cfg.get("general", "site_name", "") or ""
    out["doctors"] = [{k: str(x.get(k, "") or "") for k, _ in DOCTOR_FIELDS}
                      for x in d.get("doctors", []) if isinstance(x, dict) and x.get("name")]
    return out


def _clean_doctor(x):
    doc = {k: re.sub(r"\s+", " ", str(x.get(k, "") or "")).strip()[:120] for k, _ in DOCTOR_FIELDS}
    if not doc["name"]:
        raise ValueError("Ärztin/Arzt: Name fehlt")
    doc["zsr"] = doc["zsr"].upper().replace(".", "").replace(" ", "")
    if doc["zsr"] and not re.fullmatch(r"[A-Z]\d{6}", doc["zsr"]):
        raise ValueError(f"ZSR-Nummer '{doc['zsr']}': ein Buchstabe und 6 Ziffern, z.B. A123456")
    doc["gln"] = doc["gln"].replace(" ", "")
    if doc["gln"] and not re.fullmatch(r"\d{13}", doc["gln"]):
        raise ValueError(f"GLN '{doc['gln']}': 13 Ziffern, z.B. 7601000000000")
    return doc


def save_praxis(cfg, data):
    """Prüft und speichert die Praxis-Stammdaten. Gibt die gespeicherten Daten zurück."""
    cur = load_praxis(cfg)
    for k, _, _ in PRAXIS_FIELDS:
        if k in data:
            v = str(data.get(k) or "").strip()
            limit = 300 if k == "address" else 60 if k == "name" else 120
            if len(v) > limit:
                raise ValueError(f"{k}: zu lang (max. {limit} Zeichen)")
            cur[k] = v.replace("\r", "") if k == "address" else re.sub(r"\s+", " ", v)
    if cur["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cur["email"]):
        raise ValueError("E-Mail-Adresse ungültig")
    if "doctors" in data:
        if not isinstance(data["doctors"], list) or len(data["doctors"]) > 50:
            raise ValueError("Liste der Ärztinnen/Ärzte ungültig (max. 50)")
        cur["doctors"] = [_clean_doctor(x) for x in data["doctors"] if isinstance(x, dict) and any(x.values())]
    cfg.set("general", "site_name", cur["name"])
    cfg.save()
    os.makedirs(cfg.config_dir, exist_ok=True)
    tmp = praxis_path(cfg) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in cur.items() if k != "name"}, f, indent=2, ensure_ascii=False)
    os.chmod(tmp, 0o640)
    os.replace(tmp, praxis_path(cfg))
    own(praxis_path(cfg))
    return cur


def praxis_lines(d):
    L = [color("1", "Praxis-Stammdaten")]
    for k, label, names in PRAXIS_FIELDS:
        v = d.get(k) or color("2", "–")
        L.append(f"  {label + ':':<22}{str(v).replace(chr(10), ', ')}" + color("2", f"   ({names[0]})"))
    L.append("")
    L.append(color("1", f"Ärztinnen/Ärzte ({len(d['doctors'])})"))
    for i, doc in enumerate(d["doctors"], 1):
        extra = " · ".join(f"{lab} {doc[k]}" for k, lab in DOCTOR_FIELDS[2:] if doc[k])
        L.append(f"  {i}) {doc['name']}" + (f" – {doc['specialty']}" if doc["specialty"] else "") + color("2", f"   {extra}" if extra else ""))
    if not d["doctors"]:
        L.append(color("2", "  noch keine – sudo linprint praxis arzt add \"Dr. med. Muster\" --fach Allgemeinmedizin"))
    return L


def cmd_praxis(cfg, args):
    d = load_praxis(cfg)
    if args.action == "show":
        print("\n".join(praxis_lines(d)))
        print(color("2", "\n  Ändern: sudo linprint praxis set FELD WERT  ·  sudo linprint praxis arzt add|remove …"))
        return
    need_root(f"praxis {args.action}", console=True)
    if args.action == "set":
        if len(args.values) < 1:
            raise SystemExit("Beispiel: sudo linprint praxis set telefon \"044 123 45 67\"  (leerer Wert löscht)")
        name = args.values[0].lower()
        key = next((k for k, _, names in PRAXIS_FIELDS if name in names), None)
        if not key:
            raise SystemExit("Unbekanntes Feld. Möglich: " + ", ".join(n[0] for _, _, n in PRAXIS_FIELDS))
        save_praxis(cfg, {key: " ".join(args.values[1:])})
        ok(f"{dict((k, l) for k, l, _ in PRAXIS_FIELDS)[key]} gespeichert")
        return
    sub = (args.values[0].lower() if args.values else "list")
    if sub in ("add", "neu"):
        if len(args.values) < 2:
            raise SystemExit('Beispiel: sudo linprint praxis arzt add "Dr. med. Muster" --fach Allgemeinmedizin --gln 7601000000000')
        doc = {"name": " ".join(args.values[1:]), "specialty": args.fach or "", "zsr": args.zsr or "",
               "gln": args.gln or "", "sender": args.einsender or ""}
        save_praxis(cfg, {"doctors": d["doctors"] + [doc]})
        ok(f"{doc['name']} hinzugefügt")
    elif sub in ("remove", "rm", "delete", "entfernen"):
        if len(args.values) < 2:
            raise SystemExit("Beispiel: sudo linprint praxis arzt remove 2   (Nummer aus: linprint praxis)")
        what = " ".join(args.values[1:])
        idx = int(what) - 1 if what.isdigit() else next((i for i, x in enumerate(d["doctors"]) if x["name"].lower() == what.lower()), -1)
        if not 0 <= idx < len(d["doctors"]):
            raise SystemExit(f"'{what}' nicht gefunden – Liste: linprint praxis")
        gone = d["doctors"].pop(idx)
        save_praxis(cfg, {"doctors": d["doctors"]})
        ok(f"{gone['name']} entfernt")
    else:
        print("\n".join(praxis_lines(d)[len(PRAXIS_FIELDS) + 2:]))


# --------------------------------------------------------------------------
# Shell-Ergänzungen: Praxis-Logo, Etikett-Vorschau als PNG
# --------------------------------------------------------------------------

def cmd_logo(cfg, args):
    info = logo_info(cfg)
    if args.action == "status":
        print("Praxis-Logo: " + (f"gesetzt ({info['type']}, {_bytes(os.path.getsize(logo_path(cfg)))})" if info else "keins (LinPrint-Logo)"))
        print(color("2", "Ändern: sudo linprint logo set DATEI (PNG/JPG/WebP/SVG, max. 512 KB) · sudo linprint logo remove"))
        return
    need_root(f"logo {args.action}", console=True)
    if args.action == "set":
        if not args.file:
            raise SystemExit("Datei angeben: sudo linprint logo set /pfad/logo.png")
        with open(args.file, "rb") as f:
            save_logo(cfg, f.read(LOGO_MAX + 1))
        cfg.save()
        ok("Praxis-Logo gesetzt – erscheint oben links in Weboberfläche, Anmeldung und Statusseite")
    else:
        remove_logo(cfg)
        cfg.save()
        ok("Praxis-Logo entfernt")


def cmd_preview(cfg, args):
    with open(args.file, "rb") as f:
        data = f.read(MAX_BODY)
    dpi = args.dpi or 203
    pages = preview_pages(data, args.type, dpi=dpi, max_pages=args.pages)
    if not pages:
        raise SystemExit("Keine Seite erkannt")
    base = args.out or os.path.splitext(os.path.basename(args.file))[0] + "-vorschau.png"
    for i, (w, h, png) in enumerate(pages, 1):
        out = base if len(pages) == 1 else re.sub(r"(\.png)?$", f"-{i}.png", base, count=1)
        with open(out, "wb") as f:
            f.write(png)
        mm = lambda px: px * 25.4 / dpi
        ok(f"{out}  ({w}×{h} Punkte ≈ {mm(w):.0f}×{mm(h):.0f} mm bei {dpi} dpi)")
    print(color("2", "  So sieht der Zebra das Etikett (schwarz/weiss, wie bei der Umwandlung)."))


WEB_MODE_TEXT = {"on": "an", "status": "aus – nur Statusseite (ohne Login)", "off": "aus (Headless)"}


def cmd_feature(cfg, args):
    """Funktionen-Schalter in der Shell – dieselben wie in der Weboberfläche unter „Funktionen“."""
    if not args.name:
        group, fs = None, features_state(cfg)
        order = list(dict.fromkeys(f["group"] for f in fs))      # jede Gruppe nur einmal, in der Reihenfolge des ersten Auftretens
        for f in sorted(fs, key=lambda f: order.index(f["group"])):
            if f["group"] != group:
                group = f["group"]
                print(color("1", f"\n  {group}"))
            print(f"  {_dot('ok' if f['on'] else '')} {f['key']:<22} {'Ein' if f['on'] else 'Aus':<4} {f['label']}")
        print(color("2", f"\n  Ändern: {sudo_hint()}linprint feature NAME on|off"))
        return
    key = args.name.replace("-", "_")
    if key not in FEATURE_KEYS:
        raise SystemExit(f"Unbekannte Funktion „{args.name}“ – Liste: linprint feature")
    if key == "web_ui":
        raise SystemExit("Weboberfläche: sudo linprint web on | off | off --keep-status")
    if not args.state:
        print(f"{key}: {'Ein' if feature_on(cfg, key) else 'Aus'}")
        return
    need_root(f"feature {key} {args.state}", console=True)
    on = args.state == "on"
    if feature_on(cfg, key) == on:
        print(f"{FEATURE_KEYS[key][4]} ist bereits {'ein' if on else 'aus'}.")
        return
    if not args.yes and not ask_confirm(f"{FEATURE_KEYS[key][4]}: {'Aus → Ein' if on else 'Ein → Aus'} – übernehmen?"):
        print("Abgebrochen – nichts verändert.")
        return
    apply_features(cfg, {key: on}, actor())
    log_audit(cfg, actor(), "ADMIN", "SETTINGS_CHANGED", {"feature": key, "on": on, "via": "shell"})
    ok(f"{FEATURE_KEYS[key][4]}: {'Ein' if on else 'Aus'}")


def ask_confirm(prompt):
    """Rückfrage [j/N]. Ohne Terminal (und ohne Web-Konsole) nie stillschweigend ja."""
    if not sys.stdin.isatty() and os.environ.get("LINPRINT_CONSOLE") != "1":
        raise SystemExit("Ohne Terminal nur mit --yes")
    try:
        return input(f"{prompt} [j/N]: ").strip().lower() in ("j", "ja", "y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def cmd_web(cfg, args):
    """Weboberfläche ein-/ausschalten, ohne Neuinstallation (Headless-Modus)."""
    cur = web_mode(cfg)
    if args.action == "status":
        print(f"Weboberfläche:  {WEB_MODE_TEXT[cur]}")
        if cur != "off":
            print(f"Ports:          {', '.join(map(str, web_ports(cfg)))}" + ("  (nur /status)" if cur == "status" else ""))
        print("Druck-API:      " + ", ".join(map(str, [p for p in configured_ports(cfg) if p not in web_ports(cfg)])) + " (immer an)")
        print(color("2", "Ändern: sudo linprint web on | off | off --keep-status"))
        return
    need_root(f"web {args.action}")
    new = "on" if args.action == "on" else ("status" if args.keep_status else "off")
    if new == cur:
        print(f"Weboberfläche ist bereits {WEB_MODE_TEXT[cur]}.")
        return
    cfg.set("network", "web_mode", new)
    cfg.save()
    if new == "off":
        _firewall_close(web_ports(cfg))
    elif shutil.which("ufw") or shutil.which("firewall-cmd"):
        firewall_open(cfg)
    if service_state()[1] == "active":
        systemctl("restart", "linprint")
    ok(f"Weboberfläche {WEB_MODE_TEXT[new]}")
    if new == "off":
        print("    · Ports " + ", ".join(map(str, web_ports(cfg))) + " geschlossen, kein Admin-Login im Netz")
        print("    · Druck-API, Warteschlange, Arbeitsplätze, Statistik und alle Shell-Befehle laufen weiter")
    elif new == "status":
        print("    · nur die Statusseite (ohne Login) ist erreichbar, z.B. für das Tablet am Empfang")


def firewall_open(cfg):
    ports = configured_ports(cfg)
    if shutil.which("ufw"):
        active = "Status: active" in _run(["ufw", "status"]).stdout.decode()
        for p in ports:
            _run(["ufw", "allow", f"{p}/tcp", "comment", "LinPrint"])
        return f"ufw ({'aktiv' if active else 'inaktiv'}): Ports {', '.join(map(str, ports))} freigegeben"
    if shutil.which("firewall-cmd"):
        for p in ports:
            _run(["firewall-cmd", "--permanent", f"--add-port={p}/tcp"])
        _run(["firewall-cmd", "--reload"])
        return f"firewalld: Ports {', '.join(map(str, ports))} freigegeben"
    return None


def cmd_firewall(cfg, args):
    need_root("firewall")
    r = firewall_open(cfg)
    print(r or "Keine Firewall (ufw/firewalld) installiert – nichts zu tun.")


def unit_text(cfg):
    home_like = any(cfg.root == p or cfg.root.startswith(p + "/") for p in ("/home", "/root", "/run/user"))
    return f"""[Unit]
Description=LinPrint Druckdienst (Zebra/ZPL, PDF, SVG)
Documentation=file://{cfg.root}/README.md
After=network-online.target cups.service avahi-daemon.service
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=notify
NotifyAccess=main
User={SERVICE_USER}
Group={SERVICE_USER}
SupplementaryGroups=lp
Environment=LINPRINT_ROOT={cfg.root}
Environment=PYTHONUNBUFFERED=1
WorkingDirectory={cfg.root}
ExecStartPre=-{sys.executable} {os.path.join(cfg.root, "linprint-guard.py")}
ExecStart={sys.executable} {os.path.join(cfg.root, "linprint.py")} run
ExecReload=/bin/kill -HUP $MAINPID
Restart=always
RestartSec=5
WatchdogSec=60
TimeoutStartSec=90
TimeoutStopSec=20
UMask=0027
NoNewPrivileges=true
ProtectSystem=full
{"ProtectHome=read-only" if home_like else "ProtectHome=true"}
PrivateTmp=true
ReadWritePaths={cfg.root}
RuntimeDirectory=linprint
RuntimeDirectoryMode=0750
RuntimeDirectoryPreserve=restart

[Install]
WantedBy=multi-user.target
"""


def systemd_running():
    return os.path.isdir("/run/systemd/system")


def service_install(cfg, quiet=False):
    if not systemd_running():
        fail("systemd läuft nicht – Autostart nicht möglich. Manuell starten:  linprint run")
        return False
    ensure_layout(cfg)
    target = os.path.join(cfg.root, "linprint.py")
    if os.path.abspath(SCRIPT_PATH) != target:
        shutil.copy2(SCRIPT_PATH, target)
        os.chmod(target, 0o755)
    install_guard(cfg)
    if not service_ids():
        subprocess.run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin",
                        "--home-dir", cfg.root, "--user-group", SERVICE_USER], check=True)
    for grp in filter(None, ("lp", cups_admin_group())):
        _run(["usermod", "-aG", grp, SERVICE_USER])
    own_tree(cfg.root)
    if not is_packaged():  # beim Debian-Paket kommt der Befehl als /usr/bin/linprint
        with open(WRAPPER_PATH, "w") as f:
            f.write(f'#!/bin/sh\nLINPRINT_ROOT="{cfg.root}" exec {sys.executable} "{target}" "$@"\n')
        os.chmod(WRAPPER_PATH, 0o755)
    with open(UNIT_PATH, "w") as f:
        f.write(unit_text(cfg))
    try:
        install_cups_helper(cfg)
        install_boot_helper(cfg)
    except OSError as e:
        warn(f"Hilfsdienste (CUPS-Installation, IP-Einrichtung, Boot-Partition) nicht eingerichtet: {e}")
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    _run(["systemctl", "enable", "linprint"])
    _run(["systemctl", "restart", "linprint"])
    for _ in range(10):
        time.sleep(1)
        en, ac = service_state()
        if ac == "active":
            break
    if not quiet or ac != "active":
        if ac == "active":
            ok(f"Dienst läuft, Autostart: {en}")
        else:
            fail(f"Dienst ist '{ac}'. Letzte Meldungen:")
            subprocess.run(["journalctl", "-u", "linprint", "-n", "25", "--no-pager"], check=False)
    return ac == "active"


def cmd_service(cfg, args):
    act = args.action
    if not shutil.which("systemctl") or not systemd_running():
        raise SystemExit("systemd läuft auf diesem System nicht – Dienst manuell starten:  linprint run")
    if act == "status":
        os.execvp("systemctl", ["systemctl", "status", "linprint", "--no-pager"])
    if act == "logs":
        os.execvp("journalctl", ["journalctl", "-u", "linprint", "-n", "100", "-f"])
    need_root(f"service {act}")
    if act == "install":
        service_install(cfg)
    elif act == "uninstall":
        systemctl("disable", "--now", "linprint")
        if os.path.exists(UNIT_PATH):
            os.remove(UNIT_PATH)
        systemctl("daemon-reload")
        print("Dienst entfernt (Dateien bleiben erhalten).")
    else:
        subprocess.run(["systemctl", act, "linprint"], check=False)
        subprocess.run(["systemctl", "--no-pager", "--lines=0", "status", "linprint"], check=False)


def ask(prompt, default=""):
    v = input(f"  {prompt}" + (f" [{default}]" if default != "" else "") + ": ").strip()
    return v or default


def ask_yes(prompt, default=True):
    v = input(f"  {prompt} ({'J/n' if default else 'j/N'}): ").strip().lower()
    return default if not v else v in ("j", "ja", "y", "yes")


def ask_password(prompt="Passwort"):
    while True:
        pw = getpass.getpass(f"  {prompt} (min. 8 Zeichen): ")
        if len(pw) < 8:
            warn("Zu kurz.")
            continue
        if pw != getpass.getpass("  Wiederholen: "):
            warn("Stimmt nicht überein.")
            continue
        return pw


def step(n, total, title):
    print(color("1", f"\n[{n}/{total}] {title}"))


def primary_ip():
    nets = local_networks()
    return nets[0][2] if nets else "127.0.0.1"


def setup_printers(cfg):
    """Zebra-Drucker suchen, auswählen und hinzufügen (auch vom Installer aufgerufen)."""
    nets = ", ".join(str(n[1]) for n in local_networks()) or "–"
    print(f" {color('33', '/')} {color('33', f'Zebra-Drucker werden gesucht ({nets} und USB, ca. 15 s)')}", end="", flush=True)
    devs = [d for d in discover(cfg) if not d["configured"]]
    zebras = [d for d in devs if d["label"] or d.get("conn") == "usb-direct"]
    print("\r\033[K" if sys.stdout.isatty() else "", end="")
    if not zebras:
        print(f" {color('33', '!')} {color('33', 'Keine neuen Zebra-Drucker gefunden')}")
        print(color("2", "     Später: linprint discover -i  ·  linprint add-printer NAME IP  ·  Weboberfläche"))
        return []
    print(f" {color('1;92', '✓')} {color('1;92', f'{len(zebras)} Zebra-Drucker gefunden')}")
    for i, d in enumerate(zebras, 1):
        where = d.get("device") or d.get("ip")
        print(f"     {color('38;5;37', str(i))}) {d['title'][:40]:<40} {color('36', where)}")
    if not sys.stdin.isatty():
        return []
    sel = ask("Welche hinzufügen? (z.B. 1,2 · Enter = alle · n = keine)", "")
    idx = range(len(zebras)) if sel == "" else ([] if sel.lower().startswith("n") else
                                               [int(x) - 1 for x in re.findall(r"\d+", sel) if 0 < int(x) <= len(zebras)])
    added = []
    for i in idx:
        d = zebras[i]
        name = ask(f"Name für {d['title'][:30]}", f"{d['suggested_name']}_{len(added) + 1}" if len(idx) > 1 else d["suggested_name"])
        try:
            if d.get("device"):
                e = add_raw_printer(cfg, name, "usb", device=d["device"], usb_id=d.get("usb_id", ""), model=d.get("model", ""))
            else:
                e = add_raw_printer(cfg, name, "network", ip=d["ip"], port=str(d.get("raw_port", 9100)), model=d.get("model", ""))
            ok(f"{name} hinzugefügt ({e['dpi']} dpi)")
            added.append(name)
        except (ValueError, PrintError, OSError) as ex:
            fail(f"{name}: {ex}")
    if added and not cfg.get("printers", "label"):
        cfg.set("printers", "label", added[0])
        cfg.save()
        ok(f"Standard-Etikettendrucker: {added[0]}")
    if added and is_root():
        own_tree(cfg.root)
    return added


def cmd_setup(cfg, args):
    auto = args.yes
    if args.printers_only:
        ensure_layout(cfg)
        setup_printers(cfg)
        return
    if not args.no_banner:
        print(big_banner())
        print(color("1", "\n  Einrichtung\n"))
    if not is_root():
        warn("Ohne sudo können Zertifikat, Firewall und Autostart nicht eingerichtet werden.")
        print("    Empfohlen:  sudo linprint setup\n")
    ensure_layout(cfg)
    cfg.set("general", "rootdir", cfg.root)

    if args.advanced and not auto:
        step(0, 3, "Erweiterte Einstellungen")
        for key in ("network.http_enabled", "network.https_enabled", "network.api_port_http", "network.api_port_https",
                    "network.web_port_http", "network.web_port_https", "security.cors_origins", "general.UI_LANGUAGE",
                    "logging.level"):
            sec, k = key.split(".")
            val = ask(f"{CONFIG_DOCS[key][0]}", cfg.get(sec, k))
            cfg.set(sec, k, validate_config_value(key, val))
        cfg.save()

    # 1 – Admin-Konto
    step(1, 3, "Admin-Konto für die Weboberfläche")
    have = bool(cfg.get("security", "web_password_hash"))
    generated = None
    if auto:
        if not have:
            generated = secrets.token_urlsafe(9)
            set_account(cfg, "admin", generated)
            ok("Konto 'admin' mit zufälligem Passwort angelegt")
        else:
            ok(f"Konto '{cfg.get('security', 'web_user')}' bleibt bestehen")
    elif have and not ask_yes(f"Konto '{cfg.get('security', 'web_user')}' existiert. Passwort neu setzen?", False):
        ok("Konto bleibt bestehen")
    else:
        while True:
            try:
                set_account(cfg, ask("Benutzername", cfg.get("security", "web_user") or "admin"), ask_password())
                ok("Konto gespeichert")
                break
            except ValueError as e:
                warn(str(e))

    # 2 – Drucker
    step(2, 3, "Zebra-Drucker suchen (Netzwerk und USB)")
    if auto:
        print("  übersprungen – Drucker später in der Weboberfläche hinzufügen")
    elif ask_yes("Jetzt suchen?", True):
        setup_printers(cfg)
    else:
        print("  übersprungen")

    # 3 – Dienst
    step(3, 3, "Dienst einrichten")
    if is_root():
        if cfg.getbool("network", "https_enabled"):
            if not os.path.exists(cfg.cert_file):
                cmd_cert(cfg, argparse.Namespace(days=3650, san=[], trust=True), quiet=True)
                ok("HTTPS-Zertifikat erstellt")
            else:
                ok("HTTPS-Zertifikat vorhanden")
        fw = firewall_open(cfg)
        if fw:
            ok(fw)
        if shutil.which("systemctl") and systemd_running():
            if service_install(cfg, quiet=True):
                ok("Autostart aktiviert, Dienst läuft")
        else:
            warn("systemd fehlt – Dienst manuell starten:  linprint run")
        own_tree(cfg.root)
    else:
        warn("übersprungen (sudo nötig)")

    https = cfg.getbool("network", "https_enabled")
    proto, port = ("https", cfg.get("network", "web_port_https")) if https else ("http", cfg.get("network", "web_port_http"))
    host = socket.gethostname()
    user = cfg.get("security", "web_user")
    print(color("38;5;37", "\n  ──────────────────────────────────────────────"))
    print(color("1", "  LinPrint ist bereit!"))
    print(f"  Weboberfläche:  {proto}://{host}.local:{port}")
    print(f"                  {proto}://{primary_ip()}:{port}")
    print(f"  Benutzer:       {user}")
    if generated:
        print(f"  Passwort:       {color('1', generated)}   (ändern: sudo linprint passwd)")
    if cfg.getbool("network", "http_enabled"):
        auto_tls = https and cfg.getbool("network", "tls_autodetect")
        print(f"  Druck-API:      http://{primary_ip()}:{cfg.get('network', 'api_port_http')}/"
              + ("   (Befundportal; nimmt auch https an)" if auto_tls else ""))
    else:
        print(f"  Druck-API:      https://{primary_ip()}:{cfg.get('network', 'api_port_https')}/")
    print(color("38;5;37", "  ──────────────────────────────────────────────"))
    print("  Hilfe: linprint --help   ·   Prüfen: linprint doctor\n")


def cmd_passwd(cfg, args):
    if args.disable:
        cfg.set("security", "web_login", "false")
        cfg.save()
        print("Login für die Weboberfläche deaktiviert (nicht empfohlen).")
        return
    user = args.user or (cfg.get("security", "web_user") or "admin")
    if args.password_stdin:
        pw = sys.stdin.readline().rstrip("\n")
    else:
        if not args.user:
            user = ask("Benutzername", user)
        pw = ask_password("Neues Passwort")
    set_account(cfg, user, pw)
    print(f"Konto '{user}' gespeichert – alle bestehenden Anmeldungen wurden beendet.")


def cmd_doctor(cfg, args):
    sym = {"ok": color("32", "✓"), "warn": color("33", "!"), "error": color("31", "✗")}
    worst = "ok"
    print(color("1", f"LinPrint {VERSION} – Diagnose\n"))
    for c in doctor(cfg):
        print(f" {sym[c['level']]} {c['check']:<26} {c['detail']}")
        if c["level"] == "error" or (c["level"] == "warn" and worst == "ok"):
            worst = c["level"]
    sys.exit(1 if worst == "error" else 0)


def cmd_fix_permissions(cfg, args):
    need_root("fix-permissions")
    if not service_ids():
        raise SystemExit(f"Benutzer '{SERVICE_USER}' existiert nicht – zuerst: sudo linprint service install")
    own_tree(cfg.root)
    if os.path.exists(cfg.key_file):
        os.chmod(cfg.key_file, 0o600)
    print("Dateirechte korrigiert.")


def _print_devices(devs):
    if not devs:
        print("Keine Drucker gefunden.")
        return
    for i, d in enumerate(devs, 1):
        where = d.get("device") or d.get("ip") or ("USB (CUPS)" if d.get("conn") == "usb" else "")
        conf = f"  [eingerichtet: {d['configured']}]" if d.get("configured") else ""
        zeb = " [Zebra]" if d.get("label") else ""
        print(f"{i:>2}. {d['title'][:40]:<40}{zeb:<8} {where:<16} {','.join(map(str, d.get('ports', []))):<10}{conf}")


def cmd_discover(cfg, args):
    setup_logging(cfg)
    nets = args.subnet or ", ".join(str(n[1]) for n in local_networks()) or "–"
    print(f"Suche Drucker ({'nur USB/Bonjour/CUPS' if args.no_scan else nets + ' + USB'}) …")
    devs = discover(cfg, args.subnet, scan=not args.no_scan)
    _print_devices(devs)
    if devs and args.interactive and sys.stdin.isatty():
        sel = input("\nNummer zum Hinzufügen (leer = beenden): ").strip()
        if sel.isdigit() and 1 <= int(sel) <= len(devs):
            d = devs[int(sel) - 1]
            if d["suggest"] == "raw" or not shutil.which("lpadmin"):
                name = ask("Name", d["suggested_name"])
                e = (add_raw_printer(cfg, name, "usb", device=d["device"], usb_id=d.get("usb_id", ""), model=d.get("model", ""))
                     if d.get("device") else add_raw_printer(cfg, name, "network", ip=d["ip"], port=str(d.get("raw_port", 9100)),
                                                             model=d.get("model", "")))
                print(f"'{name}' hinzugefügt ({e['dpi']} dpi).")
            else:
                u = d.get("uris", {})
                name = cups_add(ask("Name", d["suggested_name"]), ask("Geräte-URI", u.get("ipps") or u.get("ipp") or u.get("usb") or u.get("socket", "")),
                                ask("Treiber", "everywhere"), d.get("title", ""))
                print(f"CUPS-Drucker '{name}' angelegt.")
            if ask_yes("Als Standard-Etikettendrucker setzen?", d.get("label", False)):
                cfg.set("printers", "label", name)
                cfg.save()


def cmd_probe(cfg, args):
    d = probe_host(cfg, args.target)
    if not d["reachable"]:
        raise SystemExit(f"{args.target}: keine Druckerports (9100/631/515) erreichbar.")
    _print_devices([d])


def cmd_printers(cfg, args):
    doc, lab = cfg.get("printers", "document"), cfg.get("printers", "label")
    printers = all_printers(cfg, check=True, zebra=True)
    if not printers:
        print("Keine Drucker eingerichtet – suchen mit:  linprint discover -i")
    for p in printers:
        flags = " ".join(f for f, on in (("[ETIKETT]", p["name"] == lab), ("[DOKUMENT]", p["name"] == doc)) if on)
        if p["type"] == "system":
            where = f"CUPS {p.get('uri', '')}"
        else:
            where = (f"USB {p['device']}" if p["conn"] == "usb" else f"{p['ip']}:{p['port']}") + f" {p['dpi']}dpi"
        print(f"{p['name']:<26} {where[:40]:<40} {p.get('status_text', ''):<20} {flags}")


def _parse_address(addr, port):
    if addr.startswith("/dev/"):
        return "usb", "", "9100", addr
    if addr.startswith("usb:"):
        return "usb", "", "9100", addr[4:]
    host, _, p = addr.partition(":")
    return "network", host, p or port, ""


def cmd_add_printer(cfg, args):
    conn, ip, port, dev = _parse_address(args.address, args.port)
    e = add_raw_printer(cfg, args.name, conn, ip, port, dev, args.language, args.dpi)
    where = e.get("device") or f"{e['ip']}:{e['port']}"
    st, txt = quick_status(e)
    print(f"Drucker '{e['name']}' gespeichert: {where}, {e['language']}, {e['dpi']} dpi – {txt}")
    if args.default:
        cfg.set("printers", "label", e["name"])
        cfg.save()
        print("Als Standard-Etikettendrucker gesetzt.")


def cmd_remove_printer(cfg, args):
    if any(p["name"] == args.name for p in cfg.manual_printers()):
        cfg.save_manual_printers([p for p in cfg.manual_printers() if p["name"] != args.name])
        print(f"Drucker '{args.name}' entfernt.")
    else:
        cups_remove(args.name)
        print(f"CUPS-Drucker '{args.name}' entfernt.")
    for k in ("document", "label"):
        if cfg.get("printers", k) == args.name:
            cfg.set("printers", k, "")
            cfg.save()


# --------------------------------------------------------------------------
# CUPS-Schalter (2.0.2): Büro-/Dokumentdrucker nur, wenn gebraucht. Installation aus dem Browser über eine
# feste systemd-Einheit (root) – LinPrint darf nur genau diese Einheit starten (polkit), nur feste Pakete.
# --------------------------------------------------------------------------

CUPS_PACKAGES = ["cups", "cups-client", "hplip", "printer-driver-brlaser"]
CUPS_UNIT = "linprint-cups-install.service"
CUPS_POLKIT = "/etc/polkit-1/rules.d/50-linprint.rules"


def cups_on(cfg):
    """Büro-/Dokumentdrucker aktiv: Schalter an UND CUPS installiert."""
    return cfg.getbool("cups", "enabled") and cups_available()


def cups_log_path(cfg):
    return os.path.join(cfg.root, "cups-install.log")


def cups_unit_text(cfg):
    pk = " ".join(CUPS_PACKAGES)
    return f"""[Unit]
Description=LinPrint: CUPS für Büro-/Dokumentdrucker installieren (feste Paketliste)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
Environment=DEBIAN_FRONTEND=noninteractive
StandardOutput=truncate:{cups_log_path(cfg)}
StandardError=inherit
ExecStart=/usr/bin/apt-get -o DPkg::Lock::Timeout=300 update
ExecStart=/usr/bin/apt-get -o DPkg::Lock::Timeout=300 install -y --no-install-recommends {pk}
ExecStart=/bin/systemctl enable --now cups
ExecStart=-/usr/sbin/usermod -aG lpadmin {SERVICE_USER}
ExecStartPost=/bin/systemctl --no-block try-restart linprint.service
TimeoutStartSec=1800
"""


def cups_polkit_text():
    return f"""// LinPrint: der Dienst darf nur die feste CUPS-Installation starten – sonst nichts.
polkit.addRule(function(action, subject) {{
    if (action.id == "org.freedesktop.systemd1.manage-units" && subject.user == "{SERVICE_USER}" &&
        (action.lookup("unit") == "{CUPS_UNIT}" || action.lookup("unit") == "linprint-netz-apply.service") &&
        action.lookup("verb") == "start") {{
        return polkit.Result.YES;
    }}
    // „Gerät neu starten“ aus der Weboberfläche (nur Neustart, kein Herunterfahren)
    if ((action.id == "org.freedesktop.login1.reboot" || action.id == "org.freedesktop.login1.reboot-multiple-sessions")
        && subject.user == "{SERVICE_USER}") {{
        return polkit.Result.YES;
    }}
}});
"""


def install_cups_helper(cfg):
    """Einheit + polkit-Regel ablegen (nur als root, z.B. bei install/pkg configure)."""
    if not is_root() or not systemd_running():
        return False
    with open(f"/etc/systemd/system/{CUPS_UNIT}", "w") as f:
        f.write(cups_unit_text(cfg))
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
        raise PrintError("Installation aus dem Browser ist noch nicht eingerichtet. Einmalig auf dem Gerät: sudo linprint cups on")
    r = subprocess.run(["systemctl", "start", "--no-block", CUPS_UNIT], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise PrintError("CUPS-Installation konnte nicht gestartet werden: " + (r.stderr.strip() or r.stdout.strip())[:200]
                         + " – auf dem Gerät: sudo linprint cups on")
    cfg.set("cups", "enabled", "true")
    cfg.save()
    log.warning("CUPS-Installation gestartet (Pakete: %s)", ", ".join(CUPS_PACKAGES))
    return {"started": True}


def restart_risk_lines(risk):
    li = []
    if risk.get("queue"):
        li.append(f"{risk['queue']} wartende Aufträge in der Warteschlange gehen verloren.")
    if risk.get("reprint"):
        li.append(f"„Nochmals drucken“ ist danach leer ({risk['reprint']} Aufträge).")
    return li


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
    what = "Gerät (Raspberry Pi) neu starten" if dev else "LinPrint neu starten"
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


def cmd_default(cfg, args):
    if args.document is None and args.label is None:
        print(f"label    = {cfg.get('printers', 'label') or '–'}\ndocument = {cfg.get('printers', 'document') or '–'}")
        return
    names = {p["name"] for p in all_printers(cfg, check=False)}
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
            rels = fetch_releases(cfg)
        except PrintError as e:
            raise SystemExit(str(e))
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
            raise SystemExit(f"Version {want} nicht gefunden. Verfügbar: {', '.join(r['tag'] for r in rels) or '–'}")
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
        rels = [r for r in fetch_releases(cfg) if _vtuple(r["tag"]) < _vtuple(VERSION)]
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


# --------------------------------------------------------------------------
# .deb-Paket: Einrichtung nach dem Installieren, Aufräumen vor dem Entfernen
# (aufgerufen von postinst/prerm, siehe packaging/; gleicher Code wie install.sh)
# --------------------------------------------------------------------------

def is_packaged():
    return os.path.exists(DPKG_LIST)


def _pkg_write_access(cfg, user, pw):
    ip = primary_ip() or "<IP>"
    https = cfg.getbool("network", "https_enabled")
    port = cfg.get("network", "web_port_https" if https else "web_port_http")
    proto = "https" if https else "http"
    text = (f"LinPrint {VERSION} – Zugangsdaten (nach dem Notieren löschen: sudo rm {ACCESS_FILE})\n"
            f"Weboberfläche: {proto}://{socket.gethostname()}.local:{port}  oder  {proto}://{ip}:{port}\n"
            f"Benutzer:      {user}\nPasswort:      {pw}\n"
            f"Druck-API:     http://{ip}:{cfg.get('network', 'api_port_http')}/\n")
    try:
        fd = os.open(ACCESS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
    except OSError:
        pass
    return text


def pkg_configure(cfg, old_version=""):
    """postinst configure: Benutzer, Einstellungen, Konto, Zertifikat, Firewall, Dienst.
    LINPRINT_PKG_DEFER=1 (install.sh): nur Dateien/Rechte – der Installer übernimmt den Rest.
    LINPRINT_WEB=off|status beim ersten Installieren: ohne Weboberfläche (Headless)."""
    fresh = not os.path.exists(cfg.ini_path)
    ensure_layout(cfg)
    os.chmod(cfg.root, 0o750)  # Passwort-Hash und Schlüssel nur für root und den Dienst
    if not service_ids():
        _run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin",
              "--home-dir", cfg.root, "--user-group", SERVICE_USER])
    for grp in filter(None, ("lp", cups_admin_group())):
        _run(["usermod", "-aG", grp, SERVICE_USER])
    if os.path.exists(WRAPPER_PATH) and "LINPRINT_ROOT" in _read(WRAPPER_PATH):
        os.remove(WRAPPER_PATH)  # alter Befehl aus install.sh – das Paket bringt /usr/bin/linprint
    if os.environ.get("LINPRINT_PKG_DEFER"):
        own_tree(cfg.root)
        return
    if old_version and old_version != VERSION and os.path.exists(os.path.join(cfg.root, "linprint.py.bak")):
        try:   # neue Version muss sich gesund melden, sonst zurück (Wächter + Selbsttest)
            mark_update_pending(cfg, old_version, VERSION, "deb")
        except OSError:
            pass
    print(f"LinPrint {VERSION}: " + (f"Update von {old_version}" if old_version else
                                     "Einrichtung" if fresh else "bestehende Installation übernommen (Einstellungen bleiben)"))
    if fresh:
        mode = (os.environ.get("LINPRINT_WEB") or "").strip().lower()
        if mode in WEB_MODES:
            cfg.set("network", "web_mode", mode)
            cfg.save()
    if not cfg.get("security", "web_password_hash"):
        pw = secrets.token_urlsafe(9)
        user = cfg.get("security", "web_user") or "admin"
        set_account(cfg, user, pw)
        print(textwrap.indent(_pkg_write_access(cfg, user, pw), "  "))
    if cfg.getbool("network", "https_enabled") and not os.path.exists(cfg.cert_file):
        try:
            generate_cert(cfg)
            trust_cert(cfg.cert_file)
            print("  HTTPS-Zertifikat erstellt (10 Jahre gültig)")
        except Exception as e:
            print(f"  Hinweis: Zertifikat konnte nicht erstellt werden ({e}) – später: sudo linprint cert --trust")
    if fresh:
        fw = firewall_open(cfg)
        if fw:
            print("  Firewall: " + fw.split(": ", 1)[-1])
        try:
            set_motd(True)
        except OSError:
            pass
    own_tree(cfg.root)
    if systemd_running():
        if service_install(cfg, quiet=True):
            print("  Dienst läuft (systemd, Autostart)")
    else:
        print("  systemd läuft nicht (Container?) – Dienst manuell starten: linprint run")


def pkg_remove(cfg, purge=False):
    """prerm remove: Dienst stoppen und alles ausserhalb von /opt/linprint entfernen."""
    systemctl("disable", "--now", "linprint")
    for path in (UNIT_PATH, MOTD_PATH, WRAPPER_PATH, f"/etc/systemd/system/{CUPS_UNIT}", CUPS_POLKIT, BOOT_HELPER,
                 f"/etc/systemd/system/{BOOT_UNIT}", f"/etc/systemd/system/{NETZ_UNIT}"):
        if os.path.exists(path):
            os.remove(path)
    if os.path.exists(JOURNALD_DROPIN):
        os.remove(JOURNALD_DROPIN)
        systemctl("restart", "systemd-journald")
    _untrust_cert()
    _firewall_close(sorted(set(configured_ports(cfg)) | set(web_ports(cfg))))
    systemctl("daemon-reload")


def cmd_pkg(cfg, args):
    need_root("pkg")
    if args.action == "configure":
        pkg_configure(cfg, args.old or "")
    elif args.action == "remove":
        pkg_remove(cfg)
    elif args.action == "image-files":
        image_files(args.old)
    elif args.action == "firstboot-files":
        print(firstboot_files(args.old or "."))


# --------------------------------------------------------------------------
# Netzwerk: anzeigen (ifconfig), ändern (IP, DHCP, DNS, Hostname), testen
# --------------------------------------------------------------------------

NET_ROLLBACK_UNIT = "linprint-net-rollback"
NET_STATE = "/run/linprint-net-rollback.json"
DHCPCD_CONF = "/etc/dhcpcd.conf"
DHCPCD_BEGIN, DHCPCD_END = "# >>> LinPrint (linprint net set)", "# <<< LinPrint"


def default_route():
    """(Schnittstelle, Gateway) der Standardroute."""
    for ln in _read("/proc/net/route").splitlines()[1:]:
        f = ln.split()
        if len(f) > 2 and f[1] == "00000000":
            try:
                return f[0], socket.inet_ntoa(struct.pack("<L", int(f[2], 16)))
            except (ValueError, struct.error):
                return f[0], ""
    return "", ""


def dns_servers():
    return re.findall(r"^nameserver\s+(\S+)", _read("/etc/resolv.conf"), re.M)


def net_interfaces():
    """Schnittstellen mit Zustand, MAC, Adressen (DHCP/fest), Geschwindigkeit und Datenmenge."""
    out = []
    data = []
    if shutil.which("ip"):
        try:
            data = json.loads(_run(["ip", "-j", "addr", "show"], timeout=5).stdout.decode() or "[]")
        except (ValueError, OSError, subprocess.SubprocessError):
            data = []
    if not data:
        for name in sorted(os.listdir("/sys/class/net")) if os.path.isdir("/sys/class/net") else []:
            data.append({"ifname": name, "operstate": _read(f"/sys/class/net/{name}/operstate").strip().upper(),
                         "address": _read(f"/sys/class/net/{name}/address").strip(), "addr_info": []})
    for d in data:
        name = d.get("ifname", "")
        if name == "lo":
            continue
        sysd = f"/sys/class/net/{name}"
        speed = _read(f"{sysd}/speed").strip()
        wifi = os.path.isdir(f"{sysd}/wireless")
        addrs = []
        for a in d.get("addr_info", []):
            addrs.append({"family": a.get("family"), "ip": a.get("local"), "prefix": a.get("prefixlen"),
                          "dhcp": bool(a.get("dynamic")), "scope": a.get("scope", "")})
        if not d.get("addr_info"):  # ohne iproute2: IPv4 per ioctl lesen (DHCP unbekannt)
            try:
                import fcntl
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    req = struct.pack("256s", name[:15].encode())
                    addr = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, req)[20:24])
                    mask = socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x891B, req)[20:24])
                addrs.append({"family": "inet", "ip": addr, "prefix": ipaddress.ip_network(f"0.0.0.0/{mask}").prefixlen,
                              "dhcp": None, "scope": "global"})
            except (OSError, ValueError, ImportError):
                pass
        e = {"name": name, "state": (d.get("operstate") or "").upper(), "mac": d.get("address", ""),
             "addrs": addrs, "speed": int(speed) if speed.lstrip("-").isdigit() and int(speed) > 0 else None,
             "wifi": wifi, "rx": int(_read(f"{sysd}/statistics/rx_bytes").strip() or 0),
             "tx": int(_read(f"{sysd}/statistics/tx_bytes").strip() or 0),
             "virtual": not os.path.exists(f"{sysd}/device")}
        if wifi and shutil.which("iwgetid"):
            try:
                e["ssid"] = _run(["iwgetid", "-r", name], timeout=3).stdout.decode().strip()
            except (OSError, subprocess.SubprocessError):
                pass
        out.append(e)
    return out


def net_backend():
    """Wer verwaltet das Netzwerk? networkmanager, dhcpcd, networkd, ifupdown oder ''."""
    def active(unit):
        return shutil.which("systemctl") and _run(["systemctl", "is-active", unit], timeout=5).stdout.decode().strip() == "active"
    if shutil.which("nmcli") and active("NetworkManager"):
        return "networkmanager"
    if active("dhcpcd"):
        return "dhcpcd"
    if active("systemd-networkd"):
        return "networkd"
    if os.path.exists("/etc/network/interfaces"):
        return "ifupdown"
    return ""


def nm_connection(iface):
    r = _run(["nmcli", "-t", "-f", "NAME,DEVICE", "connection", "show", "--active"], timeout=10)
    for ln in _out(r).splitlines():
        name, _, dev = ln.rpartition(":")
        if dev == iface:
            return name.replace("\\:", ":")
    return ""


def nm_get(con):
    fields = ["ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns", "ipv4.ignore-auto-dns"]
    r = _run(["nmcli", "-g", ",".join(fields), "connection", "show", con], timeout=10)
    vals = _out(r).splitlines() if r.returncode == 0 else []
    vals += [""] * (len(fields) - len(vals))
    return dict(zip(fields, (v.replace("\\:", ":").replace(" | ", ",") for v in vals)))


def _nm_args(values):
    args = []
    for k, v in values.items():
        args += [k, v]
    return args


def rollback_pending():
    try:
        with open(NET_STATE, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    if _run(["systemctl", "is-active", NET_ROLLBACK_UNIT + ".timer"], timeout=5).stdout.decode().strip() != "active":
        return None
    st["left"] = max(0, int(st.get("deadline", 0) - time.time()))
    return st


def _schedule_rollback(revert_sh, seconds, state):
    for u in (".timer", ".service"):
        _run(["systemctl", "stop", NET_ROLLBACK_UNIT + u], timeout=10)
    _run(["systemctl", "reset-failed", NET_ROLLBACK_UNIT + ".service"], timeout=10)
    r = _run(["systemd-run", f"--unit={NET_ROLLBACK_UNIT}", f"--on-active={seconds}s",
              "--timer-property=AccuracySec=1s", "/bin/sh", "-c", revert_sh + f"; rm -f {NET_STATE}"], timeout=15)
    if r.returncode != 0:
        raise PrintError("Sicherheits-Rückkehr konnte nicht geplant werden: " + _out(r))
    state["deadline"] = time.time() + seconds
    with open(NET_STATE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def _detached(cmd):
    """Befehl ausserhalb dieser Sitzung ausführen – läuft weiter, auch wenn die SSH-Verbindung abbricht."""
    if shutil.which("systemd-run"):
        return _run(["systemd-run", f"--unit=linprint-net-apply-{int(time.time())}", "--collect"] + cmd, timeout=20)
    return _run(cmd, timeout=60)


def _dhcpcd_block(conf_text):
    m = re.search(re.escape(DHCPCD_BEGIN) + r"\n(.*?)" + re.escape(DHCPCD_END) + r"\n?", conf_text, re.S)
    vals = {}
    if m:
        for ln in m.group(1).splitlines():
            ln = ln.strip()
            if ln.startswith("interface "):
                vals["interface"] = ln.split(None, 1)[1]
            elif ln.startswith("static ") and "=" in ln:
                k, _, v = ln[7:].partition("=")
                vals[k.strip()] = v.strip()
    return (conf_text[:m.start()] + conf_text[m.end():]) if m else conf_text, vals


def _dhcpcd_write(iface, vals):
    text = _read(DHCPCD_CONF)
    rest, _ = _dhcpcd_block(text)
    block = ""
    keep = {k: v for k, v in vals.items() if v and k != "interface"}
    if keep:
        block = f"{DHCPCD_BEGIN}\ninterface {iface}\n" + "".join(f"static {k}={v}\n" for k, v in keep.items()) + DHCPCD_END + "\n"
    with open(DHCPCD_CONF, "w", encoding="utf-8") as f:
        f.write(rest.rstrip("\n") + "\n\n" + block if block else rest)


def parse_ip_arg(value, netmask=None):
    if "/" not in value and netmask:
        value = f"{value}/{netmask}"
    elif "/" not in value:
        value += "/24"
    try:
        iface = ipaddress.ip_interface(value)
    except ValueError:
        raise SystemExit(f"Ungültige Adresse: {value}  (Beispiel: 192.168.1.50/24)")
    if iface.version != 4:
        raise SystemExit("Nur IPv4 kann hier fest eingestellt werden.")
    if iface.ip in (iface.network.network_address, iface.network.broadcast_address) and iface.network.prefixlen < 31:
        raise SystemExit(f"{iface.ip} ist Netz- oder Broadcast-Adresse von {iface.network}.")
    return iface


def _split_dns(v):
    out = []
    for x in re.split(r"[,\s]+", v or ""):
        if not x:
            continue
        try:
            out.append(str(ipaddress.ip_address(x)))
        except ValueError:
            raise SystemExit(f"Ungültiger DNS-Server: {x}")
    return out


def print_net(cfg):
    gw_if, gw = default_route()
    backend = net_backend()
    print(color("1", "Netzwerk\n"))
    for e in net_interfaces():
        up = e["state"] in ("UP", "UNKNOWN") and any(a["family"] == "inet" for a in e["addrs"])
        state = color("32", "● verbunden") if up else (color("33", "● ohne IP") if e["state"] == "UP" else color("2", "○ getrennt"))
        kind = "WLAN" + (f" „{e['ssid']}“" if e.get("ssid") else "") if e["wifi"] else ("virtuell" if e["virtual"] else "LAN")
        speed = f"{e['speed']} Mbit/s" if e["speed"] else ""
        star = color("38;5;37", " ★ Standardroute") if e["name"] == gw_if else ""
        print(f"  {color('1', e['name']):<18} {state}  {color('2', ' · '.join(x for x in (kind, speed) if x))}{star}")
        if e["mac"]:
            print(f"      MAC        {e['mac']}")
        for a in e["addrs"]:
            if a["family"] == "inet":
                print(f"      IPv4       {a['ip']}/{a['prefix']}  " + color("2", "" if a["dhcp"] is None else "(DHCP)" if a["dhcp"] else "(fest)"))
        v6 = [a for a in e["addrs"] if a["family"] == "inet6"]
        for a in v6[:2]:
            print(f"      IPv6       {a['ip']}/{a['prefix']}" + color("2", f"  ({a['scope']})" if a["scope"] else ""))
        print(color("2", f"      Daten      empfangen {_bytes(e['rx'])} · gesendet {_bytes(e['tx'])}"))
    host = socket.gethostname()
    print()
    kv = lambda k, v: print(f"  {color('38;5;110', (k + ':').ljust(14))} {v}")
    kv("Gateway", f"{gw or '–'}" + (f" über {gw_if}" if gw_if else ""))
    kv("DNS", ", ".join(dns_servers()) or "–")
    kv("Hostname", f"{host}  ·  {host}.local" + (f"  ·  {socket.getfqdn()}" if "." in socket.getfqdn() else ""))
    names = {"networkmanager": "NetworkManager", "dhcpcd": "dhcpcd", "networkd": "systemd-networkd", "ifupdown": "ifupdown"}
    nm_txt = names.get(backend, "unbekannt")
    if backend == "networkmanager" and gw_if:
        con = nm_connection(gw_if)
        if con:
            nm_txt += f" (Verbindung „{con}“, {'DHCP' if nm_get(con)['ipv4.method'] == 'auto' else 'feste IP'})"
    kv("Verwaltung", nm_txt)
    ip = primary_ip()
    proto = "https" if cfg.getbool("network", "https_enabled") else "http"
    wport = cfg.get("network", "web_port_https" if proto == "https" else "web_port_http")
    kv("LinPrint", f"{proto}://{ip}:{wport}  ·  Druck-API http://{ip}:{cfg.get('network', 'api_port_http')}/")
    rb = rollback_pending()
    if rb:
        print(color("33", f"\n  ! Netzwerkänderung nicht bestätigt – automatische Rückkehr in {rb['left']} s."
                          f"  Bestätigen: sudo linprint net confirm"))
    print()


def cmd_net(cfg, args):
    a = args.action
    if a in ("show", None):
        return print_net(cfg)
    if a == "test":
        return run_checks("Netzwerk & Internet", net_checks(cfg))
    if a == "template":
        bd = next((d for d in ("/boot/firmware", "/boot") if os.path.isdir(d)), "")
        if bd and is_root() and not os.path.exists(os.path.join(bd, "linprint-netz.txt")):
            with open(os.path.join(bd, "linprint-netz.txt"), "w", encoding="utf-8", newline="\r\n") as f:
                f.write(NETZ_TEMPLATE)
            ok(f"Vorlage abgelegt: {bd}/linprint-netz.txt (am PC als Laufwerk „bootfs“ sichtbar)")
        else:
            print(NETZ_TEMPLATE)
        return
    if a == "confirm":
        need_root("net confirm")
        if not rollback_pending():
            print("Keine Netzwerkänderung wartet auf Bestätigung.")
            return
        for u in (".timer", ".service"):
            _run(["systemctl", "stop", NET_ROLLBACK_UNIT + u], timeout=10)
        try:
            os.remove(NET_STATE)
        except OSError:
            pass
        ok("Neue Netzwerkeinstellungen bestätigt – sie bleiben dauerhaft.")
        log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {"network": "bestätigt"})
        _cert_hint(cfg)
        return
    if a == "rollback":
        need_root("net rollback")
        if not rollback_pending():
            raise SystemExit("Keine Netzwerkänderung, die zurückgesetzt werden kann.")
        _run(["systemctl", "stop", NET_ROLLBACK_UNIT + ".timer"], timeout=10)
        _run(["systemctl", "start", NET_ROLLBACK_UNIT + ".service"], timeout=60)
        ok("Vorherige Netzwerkeinstellungen wiederhergestellt.")
        return
    # --- set
    what = (args.values[:1] or [""])[0].lower()
    vals = args.values[1:]
    if what not in ("ip", "dhcp", "dns", "hostname"):
        raise SystemExit("Aufruf: linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1 [--dns 192.168.1.1]\n"
                         "        linprint net set dhcp  ·  linprint net set dns 192.168.1.1,1.1.1.1  ·  linprint net set hostname NAME")
    need_root(f"net set {what}")
    if what == "hostname":
        return _set_hostname(cfg, vals[0] if vals else "", args.yes)
    iface = args.iface or default_route()[0] or next((e["name"] for e in net_interfaces() if not e["virtual"]), "")
    if not iface:
        raise SystemExit("Keine Netzwerkschnittstelle gefunden – mit --iface eth0 angeben.")
    backend = net_backend()
    if backend not in ("networkmanager", "dhcpcd"):
        raise SystemExit(f"Netzwerkverwaltung „{backend or 'unbekannt'}“ wird für Änderungen nicht unterstützt "
                         "(nur NetworkManager – Standard ab Raspberry Pi OS Bookworm/Debian Desktop – und dhcpcd).\n"
                         "Bitte manuell ändern, z.B. /etc/network/interfaces oder /etc/systemd/network/.")
    cur_ip = next((f"{x['ip']}/{x['prefix']}" for e in net_interfaces() if e["name"] == iface
                   for x in e["addrs"] if x["family"] == "inet"), "–")
    new = {}
    if what == "ip":
        if not vals:
            raise SystemExit("IP-Adresse fehlt, z.B.: sudo linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1")
        ipi = parse_ip_arg(vals[0], args.netmask)
        gw = args.gateway or default_route()[1]
        if not gw:
            raise SystemExit("Gateway fehlt: --gateway 192.168.1.1")
        try:
            if ipaddress.ip_address(gw) not in ipi.network:
                warn(f"Gateway {gw} liegt nicht im Netz {ipi.network} – bitte prüfen.")
        except ValueError:
            raise SystemExit(f"Ungültiges Gateway: {gw}")
        dns = _split_dns(args.dns) if args.dns else dns_servers()[:2] or [gw]
        new = {"ip": str(ipi), "gateway": gw, "dns": dns}
        desc = f"feste IP {ipi}  ·  Gateway {gw}  ·  DNS {', '.join(dns)}"
    elif what == "dhcp":
        new = {"dhcp": True}
        desc = "IP-Adresse automatisch (DHCP)"
    else:
        dns = _split_dns(" ".join(vals) or args.dns)
        if not dns:
            raise SystemExit("DNS-Server angeben, z.B.: sudo linprint net set dns 192.168.1.1,1.1.1.1")
        new = {"dns": dns}
        desc = f"DNS {', '.join(dns)}"
    print(color("1", f"\nNetzwerk ändern ({iface}, {backend})"))
    print(f"  bisher:  {cur_ip} · Gateway {default_route()[1] or '–'} · DNS {', '.join(dns_servers()) or '–'}")
    print(f"  neu:     {desc}\n")
    if what in ("ip", "dhcp"):
        warn("Ändert sich die IP, müssen Portal-/Browser-Einstellungen, die LinPrint per IP ansprechen, angepasst werden.")
        warn("Das HTTPS-Zertifikat enthält die alte IP – danach: sudo linprint cert status")
    if os.environ.get("SSH_CONNECTION"):
        warn("Du bist per SSH verbunden: die Verbindung bricht ab, wenn sich die IP ändert. Danach neu verbinden und "
             "innerhalb der Frist „sudo linprint net confirm“ ausführen.")
    secs = max(30, min(args.timeout, 900))
    if not args.no_rollback:
        print(color("2", f"  Sicherheitsnetz: ohne Bestätigung werden nach {secs} s die alten Einstellungen wiederhergestellt."))
    if not args.yes and not ask_yes("Jetzt übernehmen?", False):
        raise SystemExit("Abgebrochen – nichts verändert.")
    if backend == "networkmanager":
        con = nm_connection(iface)
        if not con:
            raise SystemExit(f"Keine aktive NetworkManager-Verbindung für {iface}.")
        old = nm_get(con)
        if what == "ip":
            change = {"ipv4.method": "manual", "ipv4.addresses": new["ip"], "ipv4.gateway": new["gateway"],
                      "ipv4.dns": ",".join(new["dns"]), "ipv4.ignore-auto-dns": "yes"}
        elif what == "dhcp":
            change = {"ipv4.method": "auto", "ipv4.addresses": "", "ipv4.gateway": "", "ipv4.dns": "",
                      "ipv4.ignore-auto-dns": "no"}
        else:
            change = {"ipv4.dns": ",".join(new["dns"]), "ipv4.ignore-auto-dns": "yes"}
        # Reihenfolge: bei „auto“ zuerst die Methode, bei „manual“ zuerst die Adresse
        revert_vals = {k: old.get(k, "") for k in change}
        if revert_vals.get("ipv4.method") == "auto":
            revert_vals = {"ipv4.method": "auto", **{k: v for k, v in revert_vals.items() if k != "ipv4.method"}}
        revert = ("nmcli connection modify " + shlex_join([con] + _nm_args(revert_vals))
                  + " && nmcli connection up " + shlex_join([con]))
        if not args.no_rollback:
            _schedule_rollback(revert, secs, {"backend": backend, "iface": iface, "old": old, "new": new})
        r = _run(["nmcli", "connection", "modify", con] + _nm_args(change), timeout=20)
        if r.returncode != 0:
            _run(["systemctl", "stop", NET_ROLLBACK_UNIT + ".timer"], timeout=10)
            raise SystemExit("NetworkManager hat die Änderung abgelehnt: " + _out(r))
        _detached(["nmcli", "connection", "up", con])
    else:  # dhcpcd
        text = _read(DHCPCD_CONF)
        _, cur = _dhcpcd_block(text)
        bak = DHCPCD_CONF + ".linprint-bak"
        shutil.copy2(DHCPCD_CONF, bak)
        if what == "ip":
            cur.update(ip_address=new["ip"], routers=new["gateway"], domain_name_servers=" ".join(new["dns"]))
        elif what == "dhcp":
            cur = {}
        else:
            cur["domain_name_servers"] = " ".join(new["dns"])
        revert = f"cp {bak} {DHCPCD_CONF} && systemctl restart dhcpcd"
        if not args.no_rollback:
            _schedule_rollback(revert, secs, {"backend": backend, "iface": iface, "new": new})
        _dhcpcd_write(iface, cur)
        _detached(["systemctl", "restart", "dhcpcd"])
    log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {"network": desc, "iface": iface})
    print()
    ok(f"Übernommen: {desc}")
    if args.no_rollback:
        return
    print(f"  Prüfen: Ist LinPrint unter der neuen Adresse erreichbar? Dann bestätigen (Frist {secs} s):")
    print(f"     {color('1', 'sudo linprint net confirm')}   ·   sofort zurück: sudo linprint net rollback")
    if sys.stdin.isatty():
        print("  Oder hier mit j + Enter bestätigen: ", end="", flush=True)
        ready, _, _ = select.select([sys.stdin], [], [], secs - 5)
        if ready and sys.stdin.readline().strip().lower().startswith(("j", "y")):
            args.action = "confirm"
            cmd_net(cfg, args)
        elif not ready:
            print("\n  Keine Bestätigung – die alten Einstellungen werden wiederhergestellt.")


def shlex_join(parts):
    import shlex
    return " ".join(shlex.quote(p) for p in parts)


def _set_hostname(cfg, name, yes=False):
    if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?", name or ""):
        raise SystemExit("Ungültiger Hostname (Buchstaben, Ziffern, Bindestrich; max. 63 Zeichen), z.B. praxis-drucker")
    old = socket.gethostname()
    print(f"Hostname: {old} → {color('1', name)}   (im Netz: {name}.local)")
    if not yes and not ask_yes("Übernehmen?", True):
        raise SystemExit("Abgebrochen.")
    r = _run(["hostnamectl", "set-hostname", name], timeout=15) if shutil.which("hostnamectl") else None
    if not r or r.returncode != 0:
        with open("/etc/hostname", "w") as f:
            f.write(name + "\n")
        _run(["hostname", name])
    hosts = _read("/etc/hosts")
    if re.search(r"^127\.0\.1\.1\s", hosts, re.M):
        hosts = re.sub(r"^127\.0\.1\.1\s.*$", f"127.0.1.1\t{name}", hosts, flags=re.M)
    else:
        hosts += f"\n127.0.1.1\t{name}\n"
    with open("/etc/hosts", "w") as f:
        f.write(hosts)
    if shutil.which("systemctl"):
        _run(["systemctl", "restart", "avahi-daemon"], timeout=20)
    log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {"hostname": f"{old} -> {name}"})
    ok(f"Hostname geändert: {name} (Bonjour: {name}.local)")
    _cert_hint(cfg)


def _cert_hint(cfg):
    missing = cert_missing_names(cfg)
    if missing:
        warn("Das HTTPS-Zertifikat passt nicht mehr (fehlt: " + ", ".join(missing) + ").")
        print("    Neu erstellen: sudo linprint cert renew   (Browser müssen dem neuen Zertifikat danach wieder vertrauen)")


# --------------------------------------------------------------------------
# Ports
# --------------------------------------------------------------------------

PORT_NAMES = {"api-http": ("api_port_http", "Druck-API (HTTP)"), "api-https": ("api_port_https", "Druck-API (HTTPS)"),
              "web-http": ("web_port_http", "Weboberfläche (HTTP)"), "web-https": ("web_port_https", "Weboberfläche (HTTPS)")}
PORT_ALIASES = {"api": "api-http", "web": "web-https", "http": "web-http", "https": "web-https"}


def port_listening(port, host="127.0.0.1"):
    return tcp_reachable(host, port, timeout=0.6)


def cmd_port(cfg, args):
    if args.action in ("show", None):
        fw = ""
        if shutil.which("ufw") and is_root():
            fw = _run(["ufw", "status"], timeout=5).stdout.decode()
        print(color("1", "Ports\n"))
        print(f"  {'Name':<11}{'Port':>7}   {'Zweck':<22}{'aktiv':<8}{'lauscht':<9}" + ("Firewall" if fw else ""))
        for n, (key, label) in PORT_NAMES.items():
            p = cfg.getint("network", key)
            enabled = cfg.getbool("network", "https_enabled" if "https" in n else "http_enabled")
            listen = port_listening(p)
            fwtxt = ""
            if fw:
                fwtxt = color("32", "offen") if re.search(rf"^{p}/tcp\s+ALLOW", fw, re.M) else (
                    color("33", "zu") if "Status: active" in fw else color("2", "inaktiv"))
            print(f"  {n:<11}{p:>7}   {label:<22}{(color('32', 'ja') if enabled else color('2', 'nein')):<17}"
                  f"{(color('32', 'ja') if listen else (color('31', 'nein') if enabled else color('2', '–'))):<18}{fwtxt}")
        print(color("2", "\n  Ändern: sudo linprint port set api-http 33598   ·   Namen: " + ", ".join(PORT_NAMES)))
        return
    name = PORT_ALIASES.get((args.name or "").lower(), (args.name or "").lower())
    if name not in PORT_NAMES or not args.port:
        raise SystemExit("Aufruf: sudo linprint port set NAME PORT   (NAME: " + ", ".join(PORT_NAMES) + ")")
    need_root("port set")
    key, label = PORT_NAMES[name]
    try:
        port = int(args.port)
    except ValueError:
        raise SystemExit("Port muss eine Zahl sein.")
    if not 1024 <= port <= 65535:
        raise SystemExit("Port 1024–65535 wählen (Ports unter 1024 darf der Dienst-Benutzer nicht öffnen).")
    old = cfg.getint("network", key)
    if port == old:
        print(f"{label} verwendet bereits Port {port}.")
        return
    others = {cfg.getint("network", k): l for n, (k, l) in PORT_NAMES.items() if n != name}
    if port in others:
        raise SystemExit(f"Port {port} wird schon von „{others[port]}“ verwendet.")
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", port))
        s.close()
    except OSError:
        raise SystemExit(f"Port {port} ist bereits von einem anderen Programm belegt (prüfen: ss -ltnp | grep {port}).")
    print(f"{label}: Port {old} → {color('1', str(port))}")
    if name.startswith("api"):
        warn("Das Befundportal bzw. die Arbeitsplätze erwarten die Druck-API meist auf 33598/33599 – "
             "nur ändern, wenn dort der neue Port eingetragen wird!")
    if not args.yes and not ask_yes("Ändern und Dienst neu starten?", False):
        raise SystemExit("Abgebrochen – nichts verändert.")
    cfg.set("network", key, str(port))
    cfg.save()
    fw = firewall_open(cfg)
    if fw:
        ok(fw)
    log_audit(cfg, "cli", "ADMIN", "SETTINGS_CHANGED", {key: f"{old} -> {port}"})
    if service_state()[1] == "active":
        systemctl("restart", "linprint")
        for _ in range(20):
            time.sleep(0.5)
            if port_listening(port):
                break
        (ok if port_listening(port) else fail)(f"Dienst lauscht {'jetzt' if port_listening(port) else 'NICHT'} auf Port {port}")
    print(color("2", "  Alten Port in der Firewall schliessen (falls gewünscht): sudo ufw delete allow " + f"{old}/tcp"))


# --------------------------------------------------------------------------
# Ping und Erreichbarkeit
# --------------------------------------------------------------------------

def _tcp_ms(host, port, timeout=1.5):
    t = time.time()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.time() - t) * 1000
    except OSError:
        return None


def resolve_target(cfg, target):
    """Drucker-Name, IP oder DNS-Name → (Adresse, Beschreibung, Druckereintrag)."""
    p = next((x for x in cfg.manual_printers() if x["name"].lower() == target.lower()), None)
    if p:
        if p.get("conn") == "usb":
            return "", f"Drucker {p['name']} (USB {p.get('device')})", p
        return p.get("ip", ""), f"Drucker {p['name']}", p
    try:
        ipaddress.ip_address(target)
        return target, "", None
    except ValueError:
        pass
    return target, "", None


def cmd_ping(cfg, args):
    target = args.target or sole_printer(cfg)
    if not target:
        raise SystemExit("Ziel angeben: linprint ping DRUCKER|IP|DNS-NAME")
    addr, desc, p = resolve_target(cfg, target)
    if p and not addr:
        print(f"{desc}: USB-Drucker – kein Netzwerk-Ping möglich. Zustand: linprint printer info {p['name']}")
        st, txt = quick_status(p)
        print(f"  Status: {txt}")
        return
    print(color("1", f"Ping {target}") + (color("2", f"  ({desc})") if desc else ""))
    t = time.time()
    try:
        infos = socket.getaddrinfo(addr, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        fail(f"Name nicht auflösbar: {addr} ({e.strerror}) – DNS prüfen: linprint test net")
        raise SystemExit(1)
    ips = list(dict.fromkeys(i[4][0] for i in infos))
    ip = next((i for i in ips if ":" not in i), ips[0])
    dns_ms = (time.time() - t) * 1000
    if ip != addr:
        ok(f"DNS: {addr} → {', '.join(ips[:4])}  ({dns_ms:.0f} ms)")
    ptr = ptr_name(ip, wait=2)
    print(f"  {color('2', 'Name (Reverse-DNS):')} {ptr or '–'}")
    print()
    if shutil.which("ping"):
        rc = subprocess.call(["ping", "-c", str(max(1, min(args.count, 100))), "-W", "2", ip])
        print()
        (ok if rc == 0 else fail)("antwortet auf Ping" if rc == 0 else "keine Antwort auf Ping (evtl. blockiert die Firewall ICMP)")
    else:
        warn("ping ist nicht installiert – nur TCP-Prüfung")
    ports = [(9100, "RAW/Zebra"), (80, "Web"), (443, "HTTPS"), (631, "IPP/CUPS"), (6101, "Zebra-Status")]
    if p:
        ports = [(int(p.get("port") or 9100), "Druckport")] + [x for x in ports if x[0] not in (int(p.get("port") or 9100), 443)]
    with concurrent.futures.ThreadPoolExecutor(len(ports)) as ex:
        res = list(ex.map(lambda pp: (pp, _tcp_ms(ip, pp[0])), ports))
    print("  " + "   ".join((color("32", f"✓ {port} {name} {ms:.0f} ms") if ms is not None else color("2", f"– {port} {name}"))
                           for (port, name), ms in res))
    if p and res[0][1] is None:
        fail(f"Druckport {res[0][0][0]} nicht erreichbar – Drucker an? Kabel/WLAN? IP geändert? → linprint discover")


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
                     ("RMM (PowerShell)", d["rmm"]), ("GPO", d["gpo"])):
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
            "Im System-Trust-Store des Pi eingetragen" if _read(sys_copy).strip() == _read(cfg.cert_file).strip()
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


# --------------------------------------------------------------------------
# Tests: Druck-API, Netzwerk, Portale
# --------------------------------------------------------------------------

def run_checks(title, checks):
    print(color("1", title))
    icons = {"ok": color("32", "✓"), "warn": color("33", "!"), "error": color("31", "✗"), "info": color("2", "·")}
    for level, label, detail in checks:
        print(f"  {icons.get(level, '·')} {label:<34} {color('2', detail)}")
    bad = sum(1 for c in checks if c[0] == "error")
    print()
    return bad


def _local_get(url, headers=None, method="GET"):
    ctx = ssl._create_unverified_context()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, headers=headers or {}, method=method)
    t = time.time()
    try:
        with opener.open(req, timeout=5) as r:
            return r.status, r.read(200000), dict(r.headers), (time.time() - t) * 1000
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000), dict(e.headers), (time.time() - t) * 1000


def api_checks(cfg):
    out = []
    key = cfg.get("security", "api_key", "")
    hdr = {"X-Api-Key": key} if key else {}
    bases = []
    if cfg.getbool("network", "http_enabled"):
        bases.append(("HTTP", f"http://127.0.0.1:{cfg.get('network', 'api_port_http')}"))
        if cfg.getbool("network", "https_enabled") and cfg.getbool("network", "tls_autodetect"):
            bases.append(("HTTPS auf HTTP-Port", f"https://127.0.0.1:{cfg.get('network', 'api_port_http')}"))
    if cfg.getbool("network", "https_enabled"):
        bases.append(("HTTPS", f"https://127.0.0.1:{cfg.get('network', 'api_port_https')}"))
    for label, base in bases:
        try:
            code, body, _, ms = _local_get(base + "/health")
            h = json.loads(body or b"{}")
            out.append(("ok" if code == 200 else "warn", f"Druck-API {label}", f"{base}/health → {code} in {ms:.0f} ms, Status {h.get('status', '?')}"))
        except Exception as e:
            out.append(("error", f"Druck-API {label}", f"{base} antwortet nicht ({e})"))
            continue
        try:
            code, body, _, ms = _local_get(base + "/getPrinters", hdr)
            if code == 200:
                d = json.loads(body)
                out.append(("ok", f"  getPrinters ({label})", f"{len(d.get('printers', []))} Drucker, Etikett: {d.get('label') or '–'}, "
                                                              f"Dokument: {d.get('document') or '–'} ({ms:.0f} ms)"))
            else:
                out.append(("warn" if code in (401, 403) else "error", f"  getPrinters ({label})", f"HTTP {code}: {body[:80]!r}"))
        except Exception as e:
            out.append(("error", f"  getPrinters ({label})", str(e)))
    ip = primary_ip()
    if ip != "127.0.0.1":
        ms = _tcp_ms(ip, cfg.getint("network", "api_port_http"))
        out.append(("ok" if ms is not None else "error", "Erreichbar über LAN-IP", f"{ip}:{cfg.get('network', 'api_port_http')}"
                    + (f" ({ms:.0f} ms)" if ms is not None else " – Bind-Adresse/Firewall prüfen")))
    if bases:
        try:
            code, _, h, _ = _local_get(bases[0][1] + "/getPrinters", {"Origin": "https://portal.example", "Access-Control-Request-Method": "GET",
                                                                     "Access-Control-Request-Private-Network": "true"}, method="OPTIONS")
            pna = h.get("Access-Control-Allow-Private-Network") == "true"
            acao = h.get("Access-Control-Allow-Origin", "")
            out.append(("ok" if pna and acao else "warn", "Browser-Freigabe (CORS/PNA)",
                        "Chrome/Edge dürfen aus dem Portal drucken" if pna and acao else
                        f"Origin erlaubt: {acao or 'nein'}, Private-Network: {'ja' if pna else 'nein'} – security.cors_origins prüfen"))
        except Exception as e:
            out.append(("warn", "Browser-Freigabe (CORS/PNA)", str(e)))
    if cfg.get("security", "api_allow"):
        out.append(("info", "Freigegebene PCs/Netze", cfg.get("security", "api_allow")))
    if key:
        out.append(("info", "API-Token", "aktiv – Portal muss X-Api-Key mitsenden"))
    try:
        org = internal_call(cfg, "/internal/origins")
        for o in org.get("origins", [])[:5]:
            out.append(("info", "Portal zuletzt gesehen", f"{o['origin']} von {o['ip']}, {_when(o['last'])}"))
        if not org.get("origins") and org.get("clients"):
            c = org["clients"][0]
            out.append(("info", "Letzte Anfrage", f"{c['ip']} ({c['browser'] or c['agent'][:30]}), {_when(c['last'])}"))
    except PrintError as e:
        out.append(("error", "LinPrint-Dienst", str(e)))
    return out


def check_url(url, timeout=6):
    """DNS, TCP, TLS (Zertifikat) und HTTP eines Dienstes prüfen. Gibt [(Stufe, Bezeichnung, Detail)]."""
    import http.client
    u = urlparse(url if "://" in url else "https://" + url)
    host, https = u.hostname or "", u.scheme == "https"
    port = u.port or (443 if https else 80)
    out = []
    t = time.time()
    try:
        ips = list(dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)))
        out.append(("ok", "DNS", f"{host} → {', '.join(ips[:3])} ({(time.time() - t) * 1000:.0f} ms)"))
    except socket.gaierror as e:
        return out + [("error", "DNS", f"{host} nicht auflösbar ({e.strerror}) – DNS-Server prüfen")]
    ms = _tcp_ms(host, port, timeout)
    if ms is None:
        return out + [("error", "Verbindung", f"Port {port} nicht erreichbar – Firewall/Proxy?")]
    out.append(("ok", "Verbindung", f"Port {port} in {ms:.0f} ms"))
    ctx = ssl.create_default_context()
    if https:
        try:
            with socket.create_connection((host, port), timeout=timeout) as s:
                with ctx.wrap_socket(s, server_hostname=host) as tl:
                    cert = tl.getpeercert()
                    ver = tl.version()
            exp = datetime.datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
            days = (exp - datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)).days
            issuer = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "?")
            out.append(("ok" if days > 14 else "warn", "Zertifikat", f"gültig, {ver}, Aussteller {issuer}, noch {days} Tage"))
        except ssl.SSLCertVerificationError as e:
            hint = " – evtl. SSL-Inspektion der Firewall (deren Zertifikat fehlt auf dem Pi)" if "self" in str(e) or "issuer" in str(e) else ""
            out.append(("error", "Zertifikat", f"{e.verify_message}{hint}"))
            ctx = ssl._create_unverified_context()
        except (ssl.SSLError, OSError) as e:
            out.append(("error", "TLS", str(e)))
            return out
    try:
        cls = http.client.HTTPSConnection if https else http.client.HTTPConnection
        conn = cls(host, port, timeout=timeout, **({"context": ctx} if https else {}))
        t = time.time()
        conn.request("GET", u.path or "/", headers={"User-Agent": f"LinPrint/{VERSION} (Verbindungstest)"})
        r = conn.getresponse()
        ms = (time.time() - t) * 1000
        conn.close()
        lvl = "ok" if r.status < 400 else ("warn" if r.status < 500 else "error")
        loc = r.getheader("Location")
        out.append((lvl, "HTTP", f"{r.status} {r.reason} in {ms:.0f} ms" + (f" → {loc[:60]}" if loc else "")))
    except Exception as e:
        out.append(("error", "HTTP", str(e)))
    return out


def net_checks(cfg):
    out = []
    gw_if, gw = default_route()
    ifs = {e["name"]: e for e in net_interfaces()}
    e = ifs.get(gw_if)
    v4 = [a for a in (e or {}).get("addrs", []) if a["family"] == "inet"]
    out.append(("ok" if v4 else "error", "Netzwerkkarte", f"{gw_if or '–'}: " + (", ".join(f"{a['ip']}/{a['prefix']}" for a in v4) or "keine IPv4-Adresse")))
    if gw:
        has_ping = bool(shutil.which("ping"))
        rc = subprocess.call(["ping", "-c", "1", "-W", "2", gw], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) \
            if has_ping else (0 if _tcp_ms(gw, 80) is not None or _tcp_ms(gw, 443) is not None else 1)
        out.append(("ok" if rc == 0 else "warn", "Gateway / Router", f"{gw} " + (
            "antwortet" if rc == 0 else "antwortet nicht auf Ping" if has_ping else "nicht per TCP 80/443 erreichbar (ping fehlt)")))
    else:
        out.append(("error", "Gateway / Router", "keine Standardroute"))
    t = time.time()
    try:
        socket.getaddrinfo("github.com", 443)
        out.append(("ok", "DNS-Auflösung", f"{', '.join(dns_servers()) or 'System'} ({(time.time() - t) * 1000:.0f} ms)"))
    except socket.gaierror as e:
        out.append(("error", "DNS-Auflösung", f"fehlgeschlagen ({e.strerror}) – DNS: {', '.join(dns_servers()) or '–'}"))
    ms = _tcp_ms("github.com", 443, 4)
    out.append(("ok" if ms is not None else "warn", "Internet (Updates)", f"github.com:443 in {ms:.0f} ms" if ms is not None else "nicht erreichbar"))
    try:
        r = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True, timeout=3)
        out.append(("ok" if r.stdout.strip() == "yes" else "warn", "Uhrzeit synchronisiert",
                    "ja" if r.stdout.strip() == "yes" else "nein – Zertifikatsprüfungen können fehlschlagen"))
    except (OSError, subprocess.SubprocessError):
        pass
    if shutil.which("systemctl"):
        av = _run(["systemctl", "is-active", "avahi-daemon"], timeout=5).stdout.decode().strip()
        out.append(("ok" if av == "active" else "warn", "Bonjour (mDNS)", f"{socket.gethostname()}.local " + ("aktiv" if av == "active" else "aus")))
    return out


def cmd_test(cfg, args):
    what = getattr(args, "what", None) or "print"
    target = getattr(args, "target", None)
    if what in ("api", "all"):
        bad = run_checks("Druck-API (wie ein Arbeitsplatz)", api_checks(cfg))
        if what == "api":
            raise SystemExit(1 if bad else 0)
    if what in ("net", "network", "connection", "all"):
        bad = run_checks("Netzwerk & Internet", net_checks(cfg))
        if what != "all":
            raise SystemExit(1 if bad else 0)
    if what in ("portal", "url", "all"):
        targets = [target] if target and what != "all" else [t.strip() for t in cfg.get("diagnose", "targets", "").split(",") if t.strip()]
        if not targets:
            print(color("1", "Portale / Dienste"))
            print("  Keine Adressen eingetragen. Einmal hinterlegen (mehrere mit Komma):")
            print("    sudo linprint config set diagnose.targets https://portal.example.ch,https://labor.example.ch")
            print("  Oder direkt testen: linprint test portal https://portal.example.ch\n")
        bad = 0
        for t in targets:
            bad += run_checks(f"Dienst {t}", check_url(t))
        if what != "all":
            raise SystemExit(1 if bad else 0)
        return
    # --- Testdruck
    printer = getattr(args, "printer", None) or target
    if args.file:
        with open(args.file, "rb") as f:
            data = f.read()
        kind = None if args.type == "auto" else args.type
    elif args.type == "zpl":
        data, kind = make_test_zpl(printer or "label"), "zpl"
    else:
        data, kind = make_test_pdf(["LinPrint Testdruck", f"Host: {socket.gethostname()}",
                                    f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}"]), "pdf"
    if printer and args.type == "pdf" and not args.file:
        raw = next((p for p in cfg.manual_printers() if p["name"] == printer), None)
        if raw and raw.get("language") == "zpl":
            data, kind = make_test_zpl(printer), "zpl"  # Zebra: Testetikett statt A4-Seite
    setup_logging(cfg, console=True)
    t = time.time()
    job = print_document(cfg, data, kind=kind, printer=printer, copies=args.copies, source="cli")
    print(f"{color('32', '✓')} Testdruck an {job['printer']} gesendet ({(time.time() - t) * 1000:.0f} ms) – {job['message']}"
          + (f"  [{job['route']}]" if job.get("route") else ""))
    if job.get("warning"):
        warn(job["warning"])


# --------------------------------------------------------------------------
# show … – alles Wichtige für den Support unter einem Befehl
# --------------------------------------------------------------------------

SHOW_MAP = {
    "printer": ["printer", "info"], "printers": ["printers"], "last": ["last"], "most": ["top"], "top": ["top"],
    "cert": ["cert", "status"], "certificate": ["cert", "status"], "net": ["net", "show"], "network": ["net", "show"],
    "ip": ["net", "show"], "ifconfig": ["net", "show"], "ports": ["port", "show"], "port": ["port", "show"],
    "clients": ["stats", "--by", "client"], "endpoints": ["stats", "--by", "client"], "queue": ["queue"],
    "stats": ["stats"], "config": ["config", "list"], "stations": ["station", "list"], "update": ["update", "--list"],
    "version": ["version"], "portal": ["test", "api"],
}


def cmd_show(cfg, args):
    what = (args.what or "").lower()
    if what in ("system", "sys", "info"):
        print(system_info_lines(cfg) + "\n")
        return
    if what not in SHOW_MAP:
        print(color("1", "show – Übersicht für den Support"))
        for k, d in (("printer NAME", "alles zu einem Drucker (Zebra, Netzwerk, Web-URL, Nutzung)"),
                     ("last", "letzte Drucke – wann, wo, von wem"), ("most", "Analyse: meistgenutzte Drucker/PCs/Browser"),
                     ("clients", "Etiketten pro Arbeitsplatz/PC"), ("cert", "Zertifikat und Browser-Vertrauen"),
                     ("net", "Netzwerk (wie ifconfig)"), ("ports", "Ports und ob sie lauschen"), ("system", "CPU, RAM, Speicher"),
                     ("queue", "Warteschlange"), ("config", "alle Einstellungen"), ("portal", "Druck-API wie ein Arbeitsplatz testen"),
                     ("update", "verfügbare Versionen")):
            print(f"   {color('38;5;37', ('show ' + k).ljust(20))} {d}")
        return
    argv = SHOW_MAP[what] + list(args.rest or [])
    if what == "printer" and not args.rest and not sole_printer(cfg):
        argv = ["printers"]  # mehrere Drucker: Liste; ein Drucker: direkt dessen Infos
    os.environ["LINPRINT_NO_BANNER"] = "1"
    main((["--root", args.root] if getattr(args, "root", None) else []) + ["-q"] + argv)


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
    "cert": ("HTTPS-Zertifikat: Gültigkeit, enthaltene Adressen, Fingerabdruck, ob Pi und Dienst es verwenden und welche "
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
    p.add_argument("action", nargs="?", default="info", choices=["info", "ping", "test", "web"])
    p.add_argument("name", nargs="?", help="Name des Druckers (bei nur einem Drucker optional)")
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
    add("doctor", "Installation prüfen")
    add("info", "Version, Gerät, Zertifikat und Support anzeigen")
    fp = add("feature", "Funktionen ein-/ausschalten (wie Weboberfläche → Funktionen)")
    fp.add_argument("name", nargs="?", help="Funktion, z.B. retry, web_console, status_page")
    fp.add_argument("state", nargs="?", choices=["on", "off"], help="on oder off")
    fp.add_argument("--yes", action="store_true", help="ohne Rückfrage (für RMM-Skripte)")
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
    p.add_argument("--device", action="store_true", help="das Gerät (Raspberry Pi) neu starten")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage (für RMM-Skripte)")
    p = add("reboot", "Gerät (Raspberry Pi) neu starten – wie restart --device")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage (für RMM-Skripte)")
    p = add("cups", "Büro-/Dokumentdrucker (CUPS) ein/aus – aus = schlanker")
    p.add_argument("action", nargs="?", default="status", choices=["status", "on", "off"])
    p.add_argument("--purge", action="store_true", help="bei off: CUPS-Pakete deinstallieren")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfrage")
    p = add("drivers", "CUPS-Treiber suchen")
    p.add_argument("query", nargs="*")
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
    p.add_argument("--zsr", help="ZSR-Nummer, z.B. A123456")
    p.add_argument("--gln", help="GLN (13 Ziffern)")
    p.add_argument("--einsender", help="Einsender-Nummer (Labor)")
    p = add("logo", "Praxis-Logo setzen/entfernen")
    p.add_argument("action", nargs="?", default="status", choices=["status", "set", "remove"])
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
    "remove-printer": "PRINTER_DELETED", "default": "PRINTER_UPDATED", "zebra": "PRINTER_UPDATED",
    "config": "SETTINGS_CHANGED", "station": "STATION_SAVED", "sdcard": "SETTINGS_CHANGED",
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
    if (args.cmd not in ("run", "debug", "setup", "status", "service", "capture", "pkg") and not args.quiet
            and sys.stdout.isatty() and not os.environ.get("LINPRINT_NO_BANNER") and cfg.getbool("general", "cli_banner")):
        try:
            print_header(cfg)
        except Exception:
            pass
    handlers = {
        "run": lambda: serve(cfg), "debug": lambda: serve(cfg, debug=True),
        "setup": lambda: cmd_setup(cfg, args), "doctor": lambda: cmd_doctor(cfg, args),
        "info": lambda: print(info_text(cfg)), "feature": lambda: cmd_feature(cfg, args),
        "passwd": lambda: cmd_passwd(cfg, args), "service": lambda: cmd_service(cfg, args),
        "discover": lambda: cmd_discover(cfg, args), "probe": lambda: cmd_probe(cfg, args),
        "printers": lambda: cmd_printers(cfg, args), "add-printer": lambda: cmd_add_printer(cfg, args),
        "add-cups": lambda: cmd_add_cups(cfg, args), "drivers": lambda: cmd_drivers(cfg, args),
        "pc": lambda: cmd_pc(cfg, args), "ticket": lambda: cmd_ticket(cfg, args),
        "rmm": lambda: cmd_rmm(cfg, args), "security": lambda: cmd_security(cfg, args), "cups": lambda: cmd_cups(cfg, args), "restart": lambda: cmd_restart(cfg, args),
        "reboot": lambda: (setattr(args, "device", True), cmd_restart(cfg, args)),
        "remove-printer": lambda: cmd_remove_printer(cfg, args), "default": lambda: cmd_default(cfg, args),
        "zebra": lambda: cmd_zebra(cfg, args), "config": lambda: cmd_config(cfg, args),
        "test": lambda: cmd_test(cfg, args), "cert": lambda: cmd_cert(cfg, args),
        "capture": lambda: cmd_capture(cfg, args),
        "status": lambda: cmd_status(cfg, args), "motd": lambda: cmd_motd(cfg, args),
        "queue": lambda: cmd_queue(cfg, args), "station": lambda: cmd_station(cfg, args),
        "stats": lambda: cmd_stats(cfg, args), "backup": lambda: cmd_backup(cfg, args),
        "update": lambda: cmd_update(cfg, args), "downgrade": lambda: cmd_downgrade(cfg, args),
        "rollback": lambda: cmd_rollback(cfg, args), "uninstall": lambda: cmd_uninstall(cfg, args),
        "net": lambda: cmd_net(cfg, args), "ifconfig": lambda: print_net(cfg), "ipconfig": lambda: print_net(cfg),
        "port": lambda: cmd_port(cfg, args), "ping": lambda: cmd_ping(cfg, args), "printer": lambda: cmd_printer(cfg, args),
        "last": lambda: cmd_last(cfg, args), "top": lambda: cmd_top(cfg, args), "analyse": lambda: cmd_top(cfg, args),
        "most": lambda: cmd_top(cfg, args), "show": lambda: cmd_show(cfg, args),
        "reprint": lambda: cmd_reprint(cfg, args), "sdcard": lambda: cmd_sdcard(cfg, args), "alerts": lambda: cmd_alerts(cfg, args),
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


if __name__ == "__main__":
    main()

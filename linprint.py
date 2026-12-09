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

Credits: adrithekid
"""

import argparse
import base64
import collections
import concurrent.futures
import configparser
import datetime
import getpass
import glob
import hashlib
import hmac
import html
import ipaddress
import json
import logging
import logging.handlers
import os
import random
import re
import secrets
import select
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import uuid
import zlib
from email.parser import BytesParser
from email.policy import HTTP as HTTP_POLICY
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

VERSION = "1.2.0"
APP = "linprint"
NAME = "LinPrint"
AUTHOR = "adrithekid"
SCRIPT_PATH = os.path.abspath(__file__)
DEFAULT_ROOT = "/opt/linprint"
SERVICE_USER = "linprint"
UNIT_PATH = "/etc/systemd/system/linprint.service"
WRAPPER_PATH = "/usr/local/bin/linprint"

log = logging.getLogger(APP)

BANNER = r"""
 _    _      ___     _     _
| |  (_)_ _ | _ \_ _(_)_ _| |_
| |__| | ' \|  _/ '_| | ' \  _|
|____|_|_||_|_| |_| |_|_||_\__|
"""


def color(code, text):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else text


def print_banner(subtitle=""):
    print(color("38;5;208", BANNER.rstrip("\n")))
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
    "logging": {"level": "INFO", "retention_days": "7"},
    "printers": {"document": "", "label": ""},
    "general": {"rootdir": "", "UI_LANGUAGE": "de"},
    "network": {
        "bind": "::",
        "http_enabled": "true",
        "https_enabled": "true",
        "api_port_http": "33598",
        "web_port_http": "33600",
        "api_port_https": "33599",
        "web_port_https": "33601",
        "network_timeout": "5",
    },
    "security": {
        "web_login": "true",
        "web_user": "",
        "web_password_hash": "",
        "session_hours": "12",
        "session_secret": "",
        "web_redirect_https": "true",
        "cors_origins": "*",
        "api_key": "",
    },
}

# Schlüssel -> (Beschreibung, Typ, Neustart nötig)
CONFIG_DOCS = {
    "general.UI_LANGUAGE": ("Sprache der Weboberfläche: de, en, fr, it", "choice:de,en,fr,it", False),
    "logging.level": ("Detailgrad des Logs: DEBUG, INFO, WARNING, ERROR", "choice:DEBUG,INFO,WARNING,ERROR", False),
    "logging.retention_days": ("Wie viele Tage Logdateien aufbewahrt werden", "int", True),
    "printers.document": ("Standard-Dokumentdrucker (PDF ohne Druckerangabe)", "str", False),
    "printers.label": ("Standard-Etikettendrucker (ZPL/SVG ohne Druckerangabe)", "str", False),
    "network.bind": ("Lausch-Adresse: '::' = alle (IPv4+IPv6), '127.0.0.1' = nur lokal", "str", True),
    "network.http_enabled": ("HTTP-Ports aktivieren (true/false)", "bool", True),
    "network.https_enabled": ("HTTPS-Ports aktivieren (true/false)", "bool", True),
    "network.api_port_http": ("API-Port HTTP", "port", True),
    "network.api_port_https": ("API-Port HTTPS", "port", True),
    "network.web_port_http": ("Weboberfläche HTTP", "port", True),
    "network.web_port_https": ("Weboberfläche HTTPS", "port", True),
    "network.network_timeout": ("Timeout für Netzwerkdrucker in Sekunden", "int", False),
    "security.web_login": ("Login für die Weboberfläche verlangen (true/false)", "bool", False),
    "security.web_user": ("Admin-Benutzername (Passwort: linprint passwd)", "str", False),
    "security.session_hours": ("Wie lange ein Login gültig bleibt (Stunden)", "int", False),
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


class Config:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.ini_path = os.path.join(self.root, "linprint.ini")
        self.lock = threading.RLock()
        self._mtime = 0
        self.load()

    config_dir = property(lambda s: os.path.join(s.root, "config"))
    log_dir = property(lambda s: os.path.join(s.root, "logs"))
    log_file = property(lambda s: os.path.join(s.root, "logs", "linprint.log"))
    printer_conf = property(lambda s: os.path.join(s.root, "config", "printer.conf"))
    cert_file = property(lambda s: os.path.join(s.root, "config", "https", "server.crt"))
    key_file = property(lambda s: os.path.join(s.root, "config", "https", "server.key"))

    def load(self):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        cp.read_dict(DEFAULTS)
        if os.path.exists(self.ini_path):
            cp.read(self.ini_path, encoding="utf-8")
            self._mtime = os.path.getmtime(self.ini_path)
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


def check_session(cfg, token):
    try:
        user, exp, sig = base64.urlsafe_b64decode(token.encode()).decode().rsplit("|", 2)
        good = hmac.new(_session_key(cfg), f"{user}|{exp}".encode(), "sha256").hexdigest()
        return (hmac.compare_digest(sig, good) and int(exp) > time.time()
                and user == cfg.get("security", "web_user")) and user
    except Exception:
        return None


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
    return printers + [p for p in cups_printers() if p["name"] not in names]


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


def print_document(cfg, data, kind=None, printer=None, copies=1, title=None, source="api", role=None):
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
    if not printer:
        section = role if role in ("document", "label") else ("document" if kind == "pdf" else "label")
        printer = cfg.get("printers", section) or (cups_default() if section == "document" else "")
        if not printer:
            raise PrintError(f"Kein Drucker angegeben und kein Standarddrucker für '{section}' konfiguriert")

    # Druckinhalte werden nie gespeichert – nur Metadaten für die Jobliste
    job = {"id": uuid.uuid4().hex[:12], "time": datetime.datetime.now().isoformat(timespec="seconds"),
           "printer": printer, "type": kind, "copies": copies, "bytes": len(data),
           "source": source, "status": "pending", "message": ""}
    manual = {p["name"]: p for p in cfg.manual_printers()}
    try:
        if printer in manual:
            p = manual[printer]
            lang, dpi = p.get("language", "zpl"), int(p.get("dpi") or 203)
            sends = copies
            if lang == "zpl" and kind == "pdf":
                payload, sends = pdf_to_zpl(data, dpi, copies), 1
            elif lang == "zpl" and kind == "svg":
                payload, sends = svg_to_zpl(data, dpi, copies), 1
            elif kind == "svg":
                payload = svg_to_pdf(data)
            else:
                payload = data
            with PRINTER_LOCKS[printer]:
                with Link(p, timeout=float(cfg.get("network", "network_timeout", "5"))) as link:
                    for _ in range(sends):
                        link.send(payload)
            where = resolve_usb(p) if p["conn"] == "usb" else f"{p['ip']}:{p.get('port', 9100)}"
            job["message"] = f"An {where} gesendet ({len(payload)} Bytes)"
        else:
            if not cups_available():
                raise PrintError(f"Drucker '{printer}' unbekannt")
            payload = svg_to_pdf(data) if kind == "svg" else data
            cmd = ["lp", "-d", printer, "-n", str(copies), "-t", (title or f"linprint-{kind}")[:120]]
            if kind in ("zpl", "raw"):
                cmd += ["-o", "raw"]
            r = _run(cmd + ["-"], timeout=60, input_bytes=payload)
            if r.returncode != 0:
                raise PrintError(f"lp-Fehler: {_out(r)}")
            job["message"] = _out(r)
        job["status"] = "ok"
        log.info("Druckjob %s: %s -> %s (%d Bytes, %dx)", job["id"], kind, printer, len(data), copies)
    except (PrintError, OSError, subprocess.SubprocessError, ValueError) as e:
        job["status"] = "error"
        job["message"] = str(e) if isinstance(e, PrintError) else f"{type(e).__name__}: {e}"
        log.error("Druckjob %s fehlgeschlagen: %s", job["id"], job["message"])
        with JOBS_LOCK:
            JOBS.appendleft(job)
        raise PrintError(job["message"])
    with JOBS_LOCK:
        JOBS.appendleft(job)
    return job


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


def discover(cfg, subnets=None, scan=True, progress=lambda n=1: None, total=lambda t: None, networks=lambda n: None):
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
        f_lpinfo = side.submit(lpinfo_devices)
        open_ports = collections.defaultdict(list)
        if tasks:
            def check(t):
                okp = tcp_reachable(t[0], t[1], 0.6)
                progress()
                return t, okp
            with concurrent.futures.ThreadPoolExecutor(128) as ex:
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

    with concurrent.futures.ThreadPoolExecutor(32) as ex:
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
    return entry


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
        add("ok" if en == "enabled" else "warn", "Autostart", en + ("" if en == "enabled" else " → sudo linprint service install"))
        add("ok" if ac == "active" else "warn", "Dienst", ac)
    else:
        add("warn", "systemd", "nicht vorhanden – Autostart manuell einrichten")

    if cfg.getbool("security", "web_login"):
        has = bool(cfg.get("security", "web_user") and cfg.get("security", "web_password_hash"))
        add("ok" if has else "error", "Login Weboberfläche",
            f"Benutzer '{cfg.get('security', 'web_user')}'" if has else "kein Passwort gesetzt → sudo linprint passwd")
    else:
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
        if cfg.getbool("network", sect):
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
    if cups_available():
        try:
            running = "is running" in _run(["lpstat", "-r"]).stdout.decode()
        except Exception:
            running = False
        add("ok" if running else "warn", "CUPS", "läuft" if running else "läuft nicht → sudo systemctl enable --now cups")
    else:
        add("ok", "CUPS", "nicht installiert (nur nötig für Büro-/Dokumentdrucker)")
    for prog, pkg, what in (("pdftoppm", "poppler-utils", "PDF → ZPL"), ("rsvg-convert", "librsvg2-bin", "SVG"),
                            ("avahi-browse", "avahi-utils", "Bonjour-Suche"), ("openssl", "openssl", "Zertifikate")):
        add("ok" if shutil.which(prog) else "warn", what, prog if shutil.which(prog) else f"fehlt (Paket {pkg})")
    for p in raw_printers(cfg, check=True, zebra=True):
        add({"Available": "ok", "Warning": "warn"}.get(p["status"], "error"), f"Drucker {p['name']}",
            f"{p['device'] if p['conn'] == 'usb' else p['ip'] + ':' + p['port']} – {p['status_text']}")
    for k in ("document", "label"):
        v = cfg.get("printers", k)
        add("ok" if v else ("warn" if k == "label" else "ok"), f"Standard {k}", v or "nicht gesetzt")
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


class BaseHandler(BaseHTTPRequestHandler):
    server_version = f"{NAME}/{VERSION}"
    protocol_version = "HTTP/1.1"
    timeout = 60
    cfg = None

    def log_message(self, fmt, *args):
        log.debug("%s %s", self.client_address[0], fmt % args)

    @property
    def tls(self):
        return bool(getattr(self.server, "ssl_ctx", None))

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
                         "Content-Type, Authorization, X-Api-Key, X-Printer, X-Type, X-Copies, X-Title")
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
        return self.rfile.read(length) if length else b""

    def route(self):
        u = urlparse(self.path)
        return (u.path.rstrip("/") or "/"), {k: v[-1] for k, v in parse_qs(u.query).items()}


class ApiHandler(BaseHandler):

    def authorized(self, q):
        key = self.cfg.get("security", "api_key", "")
        if not key:
            return True
        given = self.headers.get("X-Api-Key") or q.get("api_key", "")
        return hmac.compare_digest(given.encode(), key.encode())

    def printers_payload(self):
        printers = all_printers(self.cfg)
        doc, lab = self.cfg.get("printers", "document"), self.cfg.get("printers", "label")
        return {"printers": [p["name"] for p in printers], "printerDetails": printers,
                "defaultPrinters": {"document": doc, "label": lab}, "document": doc, "label": lab,
                "systemDefault": cups_default()}

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path, q = self.route()
        if not self.authorized(q):
            return self.send_json({"success": False, "error": "unauthorized"}, 401)
        lp = path.lower()
        if lp == "/":
            return self.send_json({"service": NAME, "version": VERSION, "status": "running",
                                   "endpoints": ["/getPrinters", "/status", "/jobs", "/print",
                                                 "/printPDF", "/printSVG", "/printZPL", "/printRaw"]})
        if lp in ("/getprinters", "/printers"):
            return self.send_json(self.printers_payload())
        if lp in ("/status", "/health", "/version"):
            return self.send_json({"service": NAME, "version": VERSION, "status": "running",
                                   "cups": cups_available(), "time": datetime.datetime.now().isoformat()})
        if lp == "/jobs":
            with JOBS_LOCK:
                return self.send_json({"jobs": list(JOBS)[:50]})
        self.send_json({"success": False, "error": "not found"}, 404)

    def do_POST(self):
        path, q = self.route()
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
                for k in ("printer", "printerName", "type", "format", "copies", "title", "encoding", "role"):
                    if payload.get(k) not in (None, ""):
                        params[k] = payload[k]
                for k in DATA_KEYS:
                    if payload.get(k):
                        data = decode_value(payload[k], params.get("encoding") or ("base64" if k == "base64" else None))
                        if k in ("pdf", "zpl", "svg"):
                            params.setdefault("type", k)
                        break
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
            job = print_document(self.cfg, data or b"", kind=kind,
                                 printer=params.get("printer") or params.get("printerName"),
                                 copies=params.get("copies", 1), title=params.get("title"), role=role)
            self.send_json({"success": True, "status": "ok", "job": job})
        except (PrintError, ValueError, json.JSONDecodeError) as e:
            self.send_json({"success": False, "status": "error", "error": str(e)}, 400)
        except Exception as e:
            log.exception("Unerwarteter Fehler")
            self.send_json({"success": False, "status": "error", "error": str(e)}, 500)


class WebHandler(BaseHandler):

    def cors_headers(self):
        pass

    # --- Login ------------------------------------------------------------
    def login_enabled(self):
        return self.cfg.getbool("security", "web_login")

    def current_user(self):
        if not self.login_enabled():
            return "-"
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "linprint_session":
                return check_session(self.cfg, v)
        return None

    def cookie(self, value, max_age):
        return (f"linprint_session={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
                + ("; Secure" if self.tls else ""))

    def same_origin(self):
        origin = self.headers.get("Origin")
        return not origin or urlparse(origin).netloc == self.headers.get("Host", "")

    def login_page(self, error="", code=200):
        configured = bool(self.cfg.get("security", "web_user") and self.cfg.get("security", "web_password_hash"))
        notice = "" if configured else (
            '<p class="note">Es ist noch kein Admin-Konto eingerichtet.<br>Auf dem Gerät ausführen:'
            '<br><code>sudo linprint passwd</code></p>')
        if not self.tls and self.cfg.getbool("network", "https_enabled"):
            notice += '<p class="note warn">Unverschlüsselte Verbindung – bitte HTTPS verwenden.</p>'
        page = (LOGIN_HTML.replace("{{error}}", f'<p class="err">{html.escape(error)}</p>' if error else "")
                .replace("{{notice}}", notice).replace("{{version}}", VERSION)
                .replace("{{host}}", html.escape(socket.gethostname()))
                .replace("{{disabled}}", "" if configured else "disabled"))
        self.send_body(code, page.encode("utf-8"), "text/html; charset=utf-8",
                       {"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"})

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

    def do_GET(self):
        if self.maybe_redirect_https():
            return
        path, q = self.route()
        if path == "/login":
            return self.login_page() if self.current_user() is None or not self.login_enabled() else self.redirect("/")
        if path == "/logout":
            return self.redirect("/login", self.cookie("", 0))
        user = self.current_user()
        if not user:
            if path.startswith("/ui/api/"):
                return self.send_json({"ok": False, "error": "login required"}, 401)
            return self.redirect("/login")
        if path == "/":
            return self.send_body(200, WEB_UI.encode("utf-8"), "text/html; charset=utf-8",
                                  {"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"})
        if path == "/ui/api/state":
            return self.send_json(self.state(user))
        if path == "/ui/api/discover":
            return self.send_json(DISCOVERY.snapshot())
        if path == "/ui/api/drivers":
            return self.send_json({"drivers": cups_drivers(q.get("q", ""))})
        if path == "/ui/api/doctor":
            return self.send_json({"checks": doctor(self.cfg)})
        if path == "/ui/api/zebra":
            try:
                return self.send_json(zebra_details(get_raw(self.cfg, q.get("name", ""))))
            except (PrintError, ValueError, OSError) as e:
                return self.send_json({"reachable": False, "error": str(e)})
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
        try:
            return self.handle_api(path, data, user)
        except (ValueError, OSError, PrintError, subprocess.SubprocessError, KeyError) as e:
            self.send_json({"ok": False, "error": str(e)}, 400)

    def handle_login(self):
        if self.maybe_redirect_https():
            return
        wait = GUARD.blocked(self.client_ip)
        if wait:
            return self.login_page(f"Zu viele Fehlversuche – bitte {wait} Sekunden warten.", 429)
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

    def state(self, user):
        printers = all_printers(self.cfg, check=True, zebra=True)
        lang = self.cfg.get("general", "UI_LANGUAGE", "de")
        i18n = {}
        p = os.path.join(self.cfg.config_dir, "i18n", f"{lang}.json")
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    i18n = json.load(f)
            except Exception:
                pass
        with JOBS_LOCK:
            jobs = list(JOBS)[:30]
        en, ac = service_state()
        return {"version": VERSION, "author": AUTHOR, "hostname": socket.gethostname(), "rootdir": self.cfg.root,
                "user": user, "login": self.login_enabled(), "pi": is_raspberry_pi(),
                "cups": cups_available(), "lpadmin": bool(shutil.which("lpadmin")),
                "svg": bool(shutil.which("rsvg-convert") or shutil.which("inkscape")),
                "zplconv": bool(shutil.which("pdftoppm")),
                "system": [p for p in printers if p["type"] == "system"],
                "raw": [p for p in printers if p["type"] in ("network", "usb")],
                "defaults": {"document": self.cfg.get("printers", "document"), "label": self.cfg.get("printers", "label")},
                "net": {k: self.cfg.get("network", k) for k in DEFAULTS["network"]},
                "subnets": [str(n[1]) for n in local_networks()],
                "service": {"enabled": en, "active": ac},
                "lang": lang, "i18n": i18n, "jobs": jobs}

    def _set_default(self, name, which):
        if which in ("document", "label"):
            self.cfg.set("printers", which, name)
            self.cfg.save()

    def handle_api(self, path, data, user):
        result = {}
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
        elif path == "/ui/api/zebra/action":
            zebra_action(get_raw(self.cfg, data.get("name", "")), data.get("action", ""))
        elif path == "/ui/api/zebra/settings":
            zebra_settings(get_raw(self.cfg, data.get("name", "")), data.get("darkness"), data.get("speed"),
                           data.get("method") or None, data.get("media") or None, data.get("width"), data.get("length"))
        elif path == "/ui/api/zebra/send":
            result["reply"] = zebra_send(get_raw(self.cfg, data.get("name", "")), str(data.get("zpl", "")))
            log.info("ZPL-Konsole: %d Zeichen an %s (%s)", len(str(data.get("zpl", ""))), data.get("name"), user)
        elif path == "/ui/api/test":
            printer, kind = data.get("printer"), data.get("type", "pdf")
            if kind == "zpl":
                doc = make_test_zpl(printer)
            else:
                doc = make_test_pdf(["LinPrint Testdruck", f"Drucker: {printer}", f"Host: {socket.gethostname()}",
                                     f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}"],
                                    size=(158, 90) if data.get("label") else (595, 842))
            result["job"] = print_document(self.cfg, doc, kind=kind, printer=printer, source="webui")
        else:
            return self.send_json({"ok": False, "error": "not found"}, 404)
        self.send_json({"ok": True, **result})


CSS = r"""
:root{--bg:#f4f5f7;--card:#fff;--ink:#1d2430;--mute:#6a7385;--line:#e3e6eb;--acc:#d9480f;--acc2:#1d2430;--ok:#1a7f37;--bad:#cf222e;--warn:#9a6700}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink)}
button{font:inherit;border:1px solid var(--line);background:#fff;border-radius:6px;padding:5px 11px;cursor:pointer;color:var(--ink)}
button:hover{border-color:var(--acc);color:var(--acc)}button.pri{background:var(--acc);color:#fff;border-color:var(--acc)}
button.pri:hover{filter:brightness(1.08);color:#fff}button.del:hover{border-color:var(--bad);color:var(--bad)}button:disabled{opacity:.5;cursor:default}
input,select,textarea{font:inherit;padding:7px 9px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}
code{background:#eef1f5;padding:1px 5px;border-radius:4px}
"""

LOGIN_HTML = r"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>LinPrint – Anmelden</title><style>""" + CSS + r"""
body{display:flex;min-height:100vh;align-items:center;justify-content:center;background:#1d2430}
.box{background:#fff;border-radius:12px;padding:30px 32px;width:min(380px,92vw);box-shadow:0 20px 50px rgba(0,0,0,.35)}
h1{margin:0;font-size:22px}h1 span{color:var(--acc)}.sub{color:var(--mute);font-size:13px;margin:4px 0 22px}
label{display:block;font-size:12px;color:var(--mute);margin:0 0 4px}input{width:100%;margin-bottom:14px}
button{width:100%;padding:10px}.err{background:#ffebe9;color:var(--bad);padding:8px 10px;border-radius:6px;font-size:13px}
.note{background:#fff4d6;color:#6b4c00;padding:8px 10px;border-radius:6px;font-size:13px}.note.warn{background:#eef1f5;color:var(--mute)}
.foot{margin-top:18px;font-size:11px;color:var(--mute);text-align:center}
</style></head><body><form class="box" method="post" action="/login">
<h1>Lin<span>Print</span></h1><div class="sub">{{host}} · Druckerverwaltung</div>
{{error}}{{notice}}
<label for="u">Benutzername</label><input id="u" name="user" autocomplete="username" autofocus required {{disabled}}>
<label for="p">Passwort</label><input id="p" name="password" type="password" autocomplete="current-password" required {{disabled}}>
<button class="pri" {{disabled}}>Anmelden</button>
<div class="foot">LinPrint v{{version}} · by adrithekid</div></form></body></html>"""

WEB_UI = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LinPrint – Druckerverwaltung</title>
<style>""" + CSS + r"""
header{background:#1d2430;color:#fff;padding:12px 24px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header h1{font-size:19px;margin:0;font-weight:700}header h1 span{color:#ff8c42}
.chip{font-size:12px;padding:2px 9px;border-radius:10px;background:#2d3646;color:#cfd6e0}.chip.ok{background:#1a7f37;color:#fff}.chip.bad{background:#cf222e;color:#fff}
header .right{margin-left:auto;display:flex;gap:10px;align-items:center;font-size:13px;color:#aab3c2}
header button{background:transparent;color:#fff;border-color:#3a4456}header button:hover{color:#ff8c42;border-color:#ff8c42}
main{max-width:1150px;margin:20px auto;padding:0 16px;display:grid;gap:16px}main>*,.grid2>*{min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px 18px}
.card h2{font-size:15px;margin:0 0 12px;display:flex;align-items:center;gap:10px}.sp{flex:1}
.tw{overflow-x:auto}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:middle}
th{font-size:12px;color:var(--mute);font-weight:600;text-transform:uppercase;letter-spacing:.03em}
td.act{text-align:right}td.act button{margin:2px 0}.small{font-size:12px;color:var(--mute)}
.st{font-weight:600}.st.Available,.st.ok{color:var(--ok)}.st.Unreachable,.st.Disabled,.st.error{color:var(--bad)}.st.Warning,.st.Printing,.st.warn{color:var(--warn)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:end}.row label,.form label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--mute)}
.badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:#eef1f5;color:var(--mute);margin-left:6px}
.badge.on{background:#dafbe1;color:var(--ok)}.badge.lab{background:#fff0e6;color:var(--acc)}.empty{color:var(--mute);font-style:italic}
#toast{position:fixed;right:20px;bottom:20px;padding:10px 14px;border-radius:6px;color:#fff;display:none;max-width:460px;z-index:10}
pre{background:#0f1419;color:#d6dde6;padding:12px;border-radius:6px;max-height:320px;overflow:auto;font-size:12px;margin:0;white-space:pre-wrap}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:850px){.grid2{grid-template-columns:1fr}}
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:13px}.kv>span:nth-child(odd){color:var(--mute)}
.bar{height:6px;background:#eef1f5;border-radius:3px;overflow:hidden;margin:10px 0}.bar div{height:100%;background:var(--acc);width:0;transition:width .3s}
dialog{border:none;border-radius:10px;padding:0;width:min(600px,95vw);box-shadow:0 10px 40px rgba(0,0,0,.25)}
dialog::backdrop{background:rgba(15,20,25,.5)}dialog h3{margin:0;padding:16px 20px;border-bottom:1px solid var(--line);font-size:16px}
.form{padding:16px 20px;display:grid;gap:12px;max-height:72vh;overflow:auto}.form .two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.form input,.form select,.form textarea{width:100%}.foot{padding:12px 20px;border-top:1px solid var(--line);display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap}
.seg{display:flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}.seg label{flex:1;flex-direction:row!important;align-items:center;justify-content:center;gap:6px;padding:8px;cursor:pointer;color:var(--ink)!important;font-size:13px!important}
.seg input{width:auto}.seg label+label{border-left:1px solid var(--line)}.hint{font-size:12px;color:var(--mute);margin:0}
.alert{background:#fff4d6;color:#6b4c00;border-radius:6px;padding:8px 10px;font-size:13px}.alert.bad{background:#ffebe9;color:var(--bad)}.alert.ok{background:#dafbe1;color:var(--ok)}
.acts{display:flex;flex-wrap:wrap;gap:6px}h4{margin:6px 0 0;font-size:13px}
footer{text-align:center;color:var(--mute);font-size:12px;padding:10px 0 24px}
</style></head><body>
<header><h1>Lin<span>Print</span></h1><span class="chip" id="svc-chip">…</span>
 <div class="right"><span id="meta"></span><button id="b-acc" onclick="openAccount()">Konto</button><button id="b-out" onclick="location='/logout'">Abmelden</button></div></header>
<main>
 <div class="grid2">
  <section class="card"><h2 data-t="defaults">Standarddrucker</h2>
   <div class="row">
    <label><span data-t="labelprinter">Etikettendrucker (ZPL/SVG)</span><select id="d-label"></select></label>
    <label><span data-t="docprinter">Dokumentdrucker (PDF)</span><select id="d-doc"></select></label>
    <button class="pri" onclick="saveDefaults()" data-t="save">Speichern</button>
   </div></section>
  <section class="card"><h2 data-t="service">Dienst</h2><div class="kv" id="svc"></div></section>
 </div>
 <section class="card"><h2><span data-t="raw">Zebra- und Etikettendrucker</span><span class="sp"></span><button onclick="load()">↻</button></h2><div id="raw"></div></section>
 <section class="card"><h2 data-t="search">Drucker suchen</h2>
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
 <section class="card" id="sys-card"><h2 data-t="system">Büro-/Dokumentdrucker (CUPS)</h2><div id="sys"></div></section>
 <section class="card"><h2 data-t="jobs">Letzte Druckaufträge</h2><div id="jobs"></div></section>
 <section class="card"><h2><span data-t="diag">Diagnose</span><span class="sp"></span><button onclick="loadDoctor()" data-t="run">Prüfen</button></h2><div id="doc"><p class="empty">–</p></div></section>
 <section class="card"><h2>Log <span class="sp"></span><button onclick="loadLogs()" data-t="reload">Neu laden</button></h2><pre id="logs"></pre></section>
</main>
<footer>LinPrint <span id="ver"></span> · by adrithekid</footer>

<dialog id="dlg"><form method="dialog" onsubmit="return false">
 <h3 id="dlg-title">Drucker hinzufügen</h3>
 <div class="form">
  <div class="seg"><label><input type="radio" name="kind" value="raw" onchange="setKind()"> Zebra / direkt (empfohlen)</label>
   <label><input type="radio" name="kind" value="cups" onchange="setKind()"> CUPS-Warteschlange</label></div>
  <label>Name<input id="f-name" placeholder="z.B. Empfang_ZD411" required></label>
  <div id="k-raw" class="form" style="padding:0;overflow:visible">
   <div class="seg"><label><input type="radio" name="conn" value="network" onchange="setKind()"> Netzwerk</label>
    <label><input type="radio" name="conn" value="usb" onchange="setKind()"> USB</label></div>
   <div class="two" id="c-net"><label>IP-Adresse<input id="f-ip"></label><label>Port<input id="f-port" value="9100"></label></div>
   <label id="c-usb">USB-Gerät<input id="f-dev" placeholder="/dev/usb/lp0"></label>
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
  <div class="two"><label>Neues Passwort<input id="a-pw" type="password" autocomplete="new-password"></label>
  <label>Wiederholen<input id="a-pw2" type="password" autocomplete="new-password"></label></div>
  <p class="hint">Mindestens 8 Zeichen. Nach dem Ändern werden alle anderen Anmeldungen beendet.<br>Passwort vergessen? Auf dem Gerät: <code>sudo linprint passwd</code></p>
 </div>
 <div class="foot"><button type="button" onclick="adlg.close()">Abbrechen</button><button class="pri" type="button" onclick="saveAccount()">Speichern</button></div>
</form></dialog>
<div id="toast"></div>
<script>
let L={},S=null,D=null,pollT=null,RES=[];const $=id=>document.getElementById(id);const dlg=$("dlg"),zdlg=$("zdlg"),adlg=$("adlg");
const t=(k,d)=>L[k]||d;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const J=v=>esc(JSON.stringify(v));
function toast(msg,ok=true){const e=$("toast");e.textContent=msg;e.style.background=ok?"#1a7f37":"#cf222e";e.style.display="block";clearTimeout(e._t);e._t=setTimeout(()=>e.style.display="none",ok?4000:9000)}
async function api(p,b){const r=await fetch(p,b?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}:{});
 if(r.status===401){location="/login";throw new Error("Bitte anmelden")}
 const j=await r.json().catch(()=>({}));if(!r.ok||j.ok===false)throw new Error(j.error||r.statusText);return j}
function applyLang(){document.querySelectorAll("[data-t]").forEach(e=>{if(!e.dataset.orig)e.dataset.orig=e.textContent;e.textContent=t(e.dataset.t,e.dataset.orig)})}
function defBtns(n){return `<button onclick='act(()=>api("/ui/api/defaults",{label:${J(n)}}),"Gespeichert")'>als Etikett</button>
 <button onclick='act(()=>api("/ui/api/defaults",{document:${J(n)}}),"Gespeichert")'>als Dokument</button>`}
function tags(n){const d=S.defaults;return (n===d.label?`<span class="badge on">Standard Etikett</span>`:"")+(n===d.document?`<span class="badge on">Standard Dokument</span>`:"")}
function rawRow(p){const n=J(p.name);const where=p.conn==="usb"?`USB ${esc(p.device)}`:`${esc(p.ip)}:${esc(p.port)}`;
 return `<tr><td><b>${esc(p.name)}</b>${tags(p.name)}<div class="small">${esc(p.model||"")}</div></td><td>${where}<div class="small">${p.language==="zpl"?"ZPL":"unverändert"} · ${esc(p.dpi)} dpi</div></td>
 <td class="st ${esc(p.status)}">${esc(p.status_text)}</td><td class="act">${p.language==="zpl"?`<button class="pri" onclick='openZebra(${n})'>Verwalten</button>`:""}
 <button onclick='testPrint(${n},"zpl")'>Testetikett</button> ${defBtns(p.name)}
 <button class="del" onclick='delPrinter(${n},"raw")'>Entfernen</button></td></tr>`}
function sysRow(p){const n=J(p.name);return `<tr><td><b>${esc(p.name)}</b>${tags(p.name)}</td><td class="small">${esc(p.uri)}</td><td class="st ${esc(p.status)}">${esc(p.status_text)}</td>
 <td class="act"><button onclick='testPrint(${n},"pdf")'>Testseite</button> ${defBtns(p.name)} <button class="del" onclick='delPrinter(${n},"system")'>Entfernen</button></td></tr>`}
function table(list,row,head){return `<div class="tw"><table><tr>${head.map(h=>`<th>${h}</th>`).join("")}<th></th></tr>${list.map(row).join("")}</table></div>`}
async function load(){S=await api("/ui/api/state");L=Object.assign({},S.i18n||{});applyLang();
 $("meta").textContent=S.login?`👤 ${S.user}`:"";$("b-acc").style.display=$("b-out").style.display=S.login?"":"none";$("ver").textContent="v"+S.version;
 const sv=S.service,on=sv.active==="active";$("svc-chip").textContent=on?"Dienst aktiv":(sv.active==="unbekannt"?"Testmodus":"Dienst: "+sv.active);$("svc-chip").className="chip "+(on?"ok":(sv.active==="unbekannt"?"":"bad"));
 $("raw").innerHTML=S.raw.length?table(S.raw,rawRow,["Drucker","Verbindung","Status"]):`<p class="empty">Noch kein Drucker eingerichtet – unten „Suchen“ klicken.</p>`;
 $("sys").innerHTML=S.cups?(S.system.length?table(S.system,sysRow,["Drucker","Geräte-URI","Status"]):`<p class="empty">Keine CUPS-Drucker.</p>`):`<p class="empty">CUPS ist nicht installiert (nur für Büro-/Dokumentdrucker nötig: <code>sudo apt install cups</code>).</p>`;
 if(!$("s-net").value)$("s-net").placeholder="automatisch: "+(S.subnets.join(", ")||"–");
 const all=[...S.raw,...S.system].map(p=>p.name);
 for(const [id,k] of [["d-doc","document"],["d-label","label"]]){const s=$(id);
  s.innerHTML=`<option value="">– keiner –</option>`+all.map(n=>`<option ${n===S.defaults[k]?"selected":""}>${esc(n)}</option>`).join("");
  if(S.defaults[k]&&!all.includes(S.defaults[k]))s.innerHTML+=`<option selected>${esc(S.defaults[k])}</option>`}
 const n=S.net,yn=v=>v?"ja":"nein";const host=location.hostname;
 $("svc").innerHTML=`<span>Gerät</span><span>${esc(S.hostname)}${S.pi?" (Raspberry Pi)":""}</span>
 <span>Autostart</span><span>${sv.enabled==="enabled"?"aktiv":"nicht eingerichtet"}</span>
 <span>API-Adresse</span><span><code>${n.https_enabled==="true"?"https://"+esc(host)+":"+esc(n.api_port_https):"http://"+esc(host)+":"+esc(n.api_port_http)}/</code></span>
 <span>PDF→ZPL / SVG</span><span>${yn(S.zplconv)} / ${yn(S.svg)}</span>`;
 $("jobs").innerHTML=S.jobs.length?table(S.jobs,j=>`<tr><td>${esc(j.time.replace("T"," "))}</td><td>${esc(j.type)}</td><td>${esc(j.printer)}</td><td>${esc(j.source)}</td>
  <td class="st ${esc(j.status)}">${esc(j.status)}</td><td class="small">${esc(j.message)}</td></tr>`,["Zeit","Typ","Drucker","Quelle","Status","Info"]).replace("<th></th>",""):`<p class="empty">Noch keine Aufträge.</p>`}
async function loadLogs(){const r=await fetch("/ui/api/logs");if(r.status===401)return;const e=$("logs");e.textContent=await r.text();e.scrollTop=e.scrollHeight}
async function loadDoctor(){$("doc").innerHTML='<p class="empty">prüfe…</p>';const r=await api("/ui/api/doctor");
 $("doc").innerHTML=`<div class="tw"><table>${r.checks.map(c=>`<tr><td class="st ${c.level}" style="width:28px">${c.level==="ok"?"✓":c.level==="warn"?"!":"✗"}</td><td>${esc(c.check)}</td><td class="small">${esc(c.detail)}</td></tr>`).join("")}</table></div>`}
async function act(fn,okmsg){try{const r=await fn();if(okmsg)toast(okmsg);await load();return r}catch(e){toast(e.message,false)}}
const saveDefaults=()=>act(()=>api("/ui/api/defaults",{document:$("d-doc").value,label:$("d-label").value}),"Gespeichert");
const delPrinter=(n,type)=>{if(confirm("Drucker entfernen? "+n+(type==="system"?"\n(Die CUPS-Warteschlange wird gelöscht.)":"")))
 act(()=>api(type==="system"?"/ui/api/cups/delete":"/ui/api/printers/delete",{name:n}),"Entfernt")};
const testPrint=(n,k)=>act(async()=>{const r=await api("/ui/api/test",{printer:n,type:k,label:k!=="zpl"&&n===S.defaults.label});toast("Gesendet: "+r.job.message)});
// ---- Konto ----
function openAccount(){$("a-user").value=S.user;$("a-cur").value=$("a-pw").value=$("a-pw2").value="";adlg.showModal()}
async function saveAccount(){try{await api("/ui/api/account",{user:$("a-user").value,current:$("a-cur").value,password:$("a-pw").value,password2:$("a-pw2").value});adlg.close();toast("Konto gespeichert");load()}catch(e){toast(e.message,false)}}
// ---- Zebra ----
let ZN="";
async function openZebra(name){ZN=name;$("z-title").textContent="Zebra verwalten: "+name;$("z-body").innerHTML='<p class="empty">Verbinde mit dem Drucker…</p>';zdlg.showModal();
 const d=await api("/ui/api/zebra?name="+encodeURIComponent(name)).catch(e=>({reachable:false,error:e.message}));
 if(!d.reachable){$("z-body").innerHTML=`<div class="alert bad">Drucker nicht erreichbar: ${esc(d.error||"")}</div>`;return}
 const st=d.status,v=Object.fromEntries(d.vars.map(x=>[x.key,x.value])),i=d.info||{};
 const stat=!st?`<div class="alert">Status nicht verfügbar</div>`:st.problems.length?`<div class="alert bad">⚠ ${esc(st.problems.join(" · "))}</div>`:`<div class="alert ok">✓ Bereit</div>`;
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
async function zAction(a){if(["cancel","reset"].includes(a)&&!confirm("Wirklich ausführen?"))return;try{await api("/ui/api/zebra/action",{name:ZN,action:a});toast("Befehl gesendet")}catch(e){toast(e.message,false)}}
async function zSave(){try{await api("/ui/api/zebra/settings",{name:ZN,darkness:$("z-dark").value,speed:$("z-speed").value,method:$("z-method").value,media:$("z-media").value,width:$("z-width").value,length:$("z-len").value});toast("Einstellungen gespeichert")}catch(e){toast(e.message,false)}}
async function zSend(){try{const r=await api("/ui/api/zebra/send",{name:ZN,zpl:$("z-cmd").value});const o=$("z-out");o.style.display="block";o.textContent=r.reply||"(keine Antwort)"}catch(e){toast(e.message,false)}}
// ---- Suche ----
async function startSearch(){try{await api("/ui/api/discover",{subnets:$("s-net").value});poll()}catch(e){toast(e.message,false)}}
async function poll(){clearTimeout(pollT);D=await api("/ui/api/discover");const bar=$("s-bar");
 $("s-btn").disabled=D.running;bar.style.display=D.running?"block":"none";bar.firstChild.style.width=(D.total?Math.round(100*D.progress/D.total):5)+"%";
 renderResults(D.results,D.running?`Suche läuft in ${esc(D.networks.join(", "))} und an USB …`:(D.finished?`${D.results.length} Gerät(e) gefunden.`:""));
 if(D.error)toast(D.error,false);if(D.running)pollT=setTimeout(poll,800);else if(D.finished)load()}
function renderResults(list,head){RES=list;if(!head&&!list.length){$("s-res").innerHTML="";return}
 $("s-res").innerHTML=`<p class="small">${head}</p>`+(list.length?table(list,(d)=>{const i=RES.indexOf(d);return `<tr><td><b>${esc(d.title)}</b>${d.label?'<span class="badge lab">Zebra/Etikett</span>':""}<div class="small">${esc(d.name&&d.name!==d.title?d.name:"")} ${esc(d.host||"")}</div></td>
 <td>${esc(d.ip||d.device||(d.conn==="usb"?"USB (CUPS)":""))}<div class="small">${d.ports.length?"Ports "+d.ports.join(", "):""}</div></td>
 <td class="small">${esc(d.sources.join(", "))}</td>
 <td class="act">${d.configured?`<span class="badge on">eingerichtet: ${esc(d.configured)}</span>`:`<button class="pri" onclick="openAdd(RES[${i}])">Hinzufügen…</button>`}</td></tr>`},["Gerät","Adresse","Gefunden über"]):"")}
async function probe(){const ip=$("s-ip").value.trim();if(!ip)return;try{const r=await api("/ui/api/probe",{ip});const d=r.device;
 if(!d.reachable){toast(`${ip}: keine Druckerports erreichbar`,false);return}renderResults([d],"Ergebnis für "+esc(ip)+":")}catch(e){toast(e.message,false)}}
// ---- Hinzufügen ----
const radio=n=>document.querySelector(`input[name=${n}]:checked`).value;
function setKind(){const k=radio("kind"),c=radio("conn");$("k-raw").style.display=k==="raw"?"grid":"none";$("k-cups").style.display=k==="cups"?"grid":"none";
 $("c-net").style.display=c==="network"?"grid":"none";$("c-usb").style.display=c==="usb"?"flex":"none";
 $("f-hint").textContent=k==="raw"?"Für Zebra-Drucker (ZD410, ZD411, ZD421, …). Die Auflösung wird automatisch vom Drucker gelesen.":"Für Büro-/Dokumentdrucker. „Driverless“ passt für die meisten neueren Geräte."}
function setModels(list,sel){$("f-model").innerHTML=[{model:"everywhere",desc:"Driverless (IPP Everywhere / AirPrint) – empfohlen"},{model:"raw",desc:"Raw – Daten unverändert"},...list]
 .map(d=>`<option value="${esc(d.model)}" ${d.model===sel?"selected":""}>${esc(d.desc||d.model)}</option>`).join("")}
async function drivers(){const q=$("f-dq").value.trim();if(!q)return;try{const r=await api("/ui/api/drivers?q="+encodeURIComponent(q));
 setModels(r.drivers,r.drivers[0]&&r.drivers[0].model);toast(r.drivers.length+" Treiber gefunden",!!r.drivers.length)}catch(e){toast(e.message,false)}}
let ADD={};
function openAdd(d){ADD=d||{};const raw=d.suggest==="raw"||!S.lpadmin||!(d.ip||d.uri);
 document.querySelector(`input[name=kind][value=${raw?"raw":"cups"}]`).checked=true;
 document.querySelector(`input[name=conn][value=${d.device?"usb":"network"}]`).checked=true;
 document.querySelector("input[name=kind][value=cups]").disabled=!S.lpadmin;
 $("f-name").value=d.suggested_name||"";$("f-ip").value=d.ip||"";$("f-port").value=d.raw_port||9100;$("f-dev").value=d.device||"";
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
load().then(()=>{loadLogs();poll().catch(()=>{})}).catch(e=>toast(e.message,false));setInterval(()=>{if(!dlg.open&&!zdlg.open&&!adlg.open)load().catch(()=>{})},20000);
</script></body></html>
"""


# ==========================================================================
# Server
# ==========================================================================

class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    ssl_ctx = None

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
        if self.ssl_ctx:
            request.settimeout(30)
            try:
                request = self.ssl_ctx.wrap_socket(request, server_side=True)
            except (ssl.SSLError, OSError) as e:
                log.debug("TLS-Handshake mit %s fehlgeschlagen: %s", client_address[0], e)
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
    bind = cfg.get("network", "bind", "::")
    plan = []
    if cfg.getbool("network", "http_enabled"):
        plan += [("API HTTP", ApiHandler, cfg.getint("network", "api_port_http"), None),
                 ("Web HTTP", WebHandler, cfg.getint("network", "web_port_http"), None)]
    if cfg.getbool("network", "https_enabled"):
        ctx = None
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
        if ctx:
            plan += [("API HTTPS", ApiHandler, cfg.getint("network", "api_port_https"), ctx),
                     ("Web HTTPS", WebHandler, cfg.getint("network", "web_port_https"), ctx)]
    if not plan:
        log.error("Kein Listener aktiv – Abbruch")
        sys.exit(1)
    if cfg.getbool("security", "web_login") and not cfg.get("security", "web_password_hash"):
        log.warning("Kein Admin-Passwort gesetzt – Weboberfläche gesperrt. Setzen mit: sudo linprint passwd")
    cfg.session_secret()

    servers = []
    for name, handler, port, ctx in plan:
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
        srv.ssl_ctx = ctx
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, name=name, daemon=True).start()
        log.info("%s läuft auf Port %d", name, port)

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGHUP, lambda *_: cfg.reload_if_changed())

    check_host = bind if bind not in ("::", "0.0.0.0", "") else "127.0.0.1"
    check_port = plan[0][2]
    wd_usec = int(os.environ.get("WATCHDOG_USEC", "0") or 0)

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

    log.info("LinPrint %s gestartet (ROOTDIR=%s)", VERSION, cfg.root)
    sd_notify(f"READY=1\nSTATUS=LinPrint {VERSION} läuft")
    if debug:
        print("\nDebug-Modus aktiv – beenden mit Strg+C\n")
    stop.wait()
    sd_notify("STOPPING=1")
    log.info("LinPrint wird beendet")
    for s in servers:
        s.shutdown()
        s.server_close()


# ==========================================================================
# CLI-Befehle
# ==========================================================================

def need_root(action):
    if not is_root():
        raise SystemExit(f"'{action}' benötigt root-Rechte – bitte mit sudo ausführen:  sudo linprint {action}")


def configured_ports(cfg):
    ports = []
    if cfg.getbool("network", "http_enabled"):
        ports += [cfg.getint("network", "api_port_http"), cfg.getint("network", "web_port_http")]
    if cfg.getbool("network", "https_enabled"):
        ports += [cfg.getint("network", "api_port_https"), cfg.getint("network", "web_port_https")]
    return ports


def cmd_cert(cfg, args, quiet=False):
    ensure_layout(cfg)
    sans = generate_cert(cfg, getattr(args, "days", 3650), getattr(args, "san", None) or [])
    if not quiet:
        print(f"Zertifikat erzeugt: {cfg.cert_file}\n  Adressen: {', '.join(sans)}")
    if getattr(args, "trust", False):
        need_root("cert --trust")
        d = trust_cert(cfg.cert_file)
        if not quiet:
            print(f"Im System-Trust-Store eingetragen ({d})." if d else "Kein unterstützter Trust-Store gefunden.")
    _, ac = service_state()
    if ac == "active" and is_root():
        systemctl("restart", "linprint")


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
    if not service_ids():
        subprocess.run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin",
                        "--home-dir", cfg.root, "--user-group", SERVICE_USER], check=True)
    for grp in filter(None, ("lp", cups_admin_group())):
        _run(["usermod", "-aG", grp, SERVICE_USER])
    own_tree(cfg.root)
    with open(WRAPPER_PATH, "w") as f:
        f.write(f'#!/bin/sh\nLINPRINT_ROOT="{cfg.root}" exec {sys.executable} "{target}" "$@"\n')
    os.chmod(WRAPPER_PATH, 0o755)
    with open(UNIT_PATH, "w") as f:
        f.write(unit_text(cfg))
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


def cmd_setup(cfg, args):
    auto = args.yes
    if not args.no_banner:
        print_banner("Einrichtung")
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
        nets = ", ".join(str(n[1]) for n in local_networks()) or "–"
        print(f"  Suche in {nets} und an USB … (ca. 10–20 Sekunden)")
        devs = [d for d in discover(cfg) if not d["configured"]]
        zebras = [d for d in devs if d["label"] or d.get("conn") == "usb-direct"]
        if not zebras:
            warn("Keine Zebra-Drucker gefunden. Netzwerkdrucker in einem anderen Netz?")
            print("    Später hinzufügen:  linprint add-printer NAME IP   oder über die Weboberfläche")
        else:
            for i, d in enumerate(zebras, 1):
                where = d.get("device") or d.get("ip")
                print(f"   {i}) {d['title'][:40]:<40} {where}")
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
    print(color("38;5;208", "\n  ──────────────────────────────────────────────"))
    print(color("1", "  LinPrint ist bereit!"))
    print(f"  Weboberfläche:  {proto}://{host}.local:{port}")
    print(f"                  {proto}://{primary_ip()}:{port}")
    print(f"  Benutzer:       {user}")
    if generated:
        print(f"  Passwort:       {color('1', generated)}   (ändern: sudo linprint passwd)")
    api_port = cfg.get("network", "api_port_https" if https else "api_port_http")
    print(f"  Druck-API:      {proto}://{primary_ip()}:{api_port}/")
    print(color("38;5;208", "  ──────────────────────────────────────────────"))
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


def cmd_add_cups(cfg, args):
    name = cups_add(args.name, args.uri, args.model, args.description or "", args.location or "")
    print(f"CUPS-Drucker '{name}' angelegt ({args.uri}, Treiber: {args.model}).")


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
            if v["value"]:
                print(f"  {v['label'] + ':':<26}{v['value']}")
    elif a == "settings":
        zebra_settings(p, args.darkness, args.speed, args.method, args.media, args.width, args.length)
        print("Einstellungen gesendet und im Drucker gespeichert.")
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
                print(color("38;5;208", f"[{sec}]"))
                last = sec
            val = cfg.get(sec, k, "")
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
        sec, k = key.split(".", 1)
        print(cfg.get(sec, k, ""))
        return
    if len(a) != 2:
        raise SystemExit("Aufruf: linprint config [list | get SCHLÜSSEL | set SCHLÜSSEL WERT]")
    key, value = a
    if key not in CONFIG_DOCS:
        if key in ("security.web_password_hash", "security.session_secret"):
            raise SystemExit("Passwort bitte mit 'linprint passwd' setzen.")
        raise SystemExit(f"Unbekannter Schlüssel '{key}' – Liste: linprint config list")
    value = validate_config_value(key, value)
    sec, k = key.split(".", 1)
    cfg.set(sec, k, value)
    cfg.save()
    restart = CONFIG_DOCS[key][2]
    print(f"{key} = {value}" + ("   → wirksam nach: sudo systemctl restart linprint" if restart
                                 else "   → wird vom Dienst automatisch übernommen"))


def cmd_test(cfg, args):
    if args.file:
        with open(args.file, "rb") as f:
            data = f.read()
        kind = None if args.type == "auto" else args.type
    elif args.type == "zpl":
        data, kind = make_test_zpl(args.printer or "label"), "zpl"
    else:
        data, kind = make_test_pdf(["LinPrint Testdruck", f"Host: {socket.gethostname()}",
                                    f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}"]), "pdf"
    setup_logging(cfg, console=True)
    job = print_document(cfg, data, kind=kind, printer=args.printer, copies=args.copies, source="cli")
    print(f"OK – {job['message']}")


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

Konto & Konfiguration
  sudo linprint passwd                 Admin-Benutzer/Passwort setzen
  linprint config list                 Alle Einstellungen mit Erklärung
  sudo linprint config set network.http_enabled false

Dienst
  sudo linprint service install|restart|stop    ·   linprint service status|logs

Dokumentation: README.md  ·  LinPrint by adrithekid
"""

CMD_HELP = {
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
    "test": ("Testdruck senden.", "  linprint test --printer Empfang --type zpl\n  linprint test --printer Empfang --file etikett.pdf"),
    "cert": ("HTTPS-Zertifikat neu erzeugen (z.B. nach IP-Wechsel).",
             "  sudo linprint cert --trust\n  sudo linprint cert --trust --san drucker.praxis.local"),
    "firewall": ("Ports in ufw/firewalld freigeben.", "  sudo linprint firewall"),
    "fix-permissions": ("Dateirechte für den Dienst-Benutzer reparieren.", "  sudo linprint fix-permissions"),
    "run": ("Dienst im Vordergrund starten (wird von systemd verwendet).", "  linprint run"),
    "debug": ("Im Vordergrund mit ausführlicher Ausgabe starten (Dienst vorher stoppen).",
              "  sudo systemctl stop linprint && sudo -u linprint linprint debug"),
    "version": ("Version anzeigen.", "  linprint version"),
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
    ap.add_argument("--version", action="version", version=f"{NAME} {VERSION} by {AUTHOR}", help="Version anzeigen")
    sub = ap.add_subparsers(dest="cmd", metavar="BEFEHL", title="Befehle")

    def add(name, short):
        desc, ex = CMD_HELP.get(name, (short, ""))
        return _german(sub.add_parser(name, help=short, description=desc, formatter_class=fmt, add_help=False,
                                      epilog=("Beispiele:\n" + ex) if ex else None))

    p = add("setup", "Einrichtungsassistent")
    p.add_argument("-y", "--yes", action="store_true", help="ohne Rückfragen (zufälliges Passwort)")
    p.add_argument("--advanced", action="store_true", help="zusätzlich Ports und Protokolle abfragen")
    p.add_argument("--no-banner", action="store_true", help=argparse.SUPPRESS)
    add("doctor", "Installation prüfen")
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
    p = add("add-cups", "CUPS-Warteschlange anlegen")
    p.add_argument("name"); p.add_argument("uri")
    p.add_argument("--model", default="everywhere", help="everywhere (driverless), raw oder Treiber")
    p.add_argument("--description"); p.add_argument("--location")
    p = add("drivers", "CUPS-Treiber suchen")
    p.add_argument("query", nargs="*")
    p = add("remove-printer", "Drucker entfernen")
    p.add_argument("name")
    p = add("default", "Standarddrucker anzeigen/setzen")
    p.add_argument("--label"); p.add_argument("--document")
    p = add("zebra", "Zebra-Drucker verwalten")
    p.add_argument("action", choices=["status", "info", "calibrate", "config-label", "feed", "pause", "resume",
                                      "cancel", "reset", "settings", "send"])
    p.add_argument("name", help="Name des Druckers")
    p.add_argument("command", nargs="*", help="bei 'send': ZPL/SGD-Befehl")
    p.add_argument("--file", help="bei 'send': Datei senden")
    p.add_argument("--darkness", type=int, help="Druckdichte 0–30")
    p.add_argument("--speed", type=int, help="Geschwindigkeit in Zoll/s (ZD41x: 2–6)")
    p.add_argument("--method", choices=["direct", "transfer"], help="Thermodirekt oder Thermotransfer")
    p.add_argument("--media", choices=["gap", "mark", "continuous"], help="Medienerkennung")
    p.add_argument("--width", type=int, help="Druckbreite in Punkten (z.B. 448 bei 2\" / 203 dpi)")
    p.add_argument("--length", type=int, help="Etikettenlänge in Punkten")
    p = add("config", "Einstellungen anzeigen/ändern")
    p.add_argument("args", nargs="*", metavar="list|get|set ...")
    p = add("test", "Testdruck senden")
    p.add_argument("--printer"); p.add_argument("--type", default="pdf", choices=["pdf", "zpl", "svg", "raw", "auto"])
    p.add_argument("--file"); p.add_argument("--copies", type=int, default=1)
    p = add("cert", "HTTPS-Zertifikat erzeugen")
    p.add_argument("--trust", action="store_true", help="im System-Trust-Store eintragen")
    p.add_argument("--days", type=int, default=3650)
    p.add_argument("--san", action="append", help="zusätzlicher Hostname/IP")
    add("firewall", "Ports in der Firewall freigeben")
    add("fix-permissions", "Dateirechte reparieren")
    add("run", "Dienst starten (systemd)")
    add("debug", "Im Vordergrund mit Debug-Ausgabe")
    add("version", "Version anzeigen")
    p = add("help", "Hilfe anzeigen")
    p.add_argument("topic", nargs="?")
    return ap, sub


def main(argv=None):
    ap, sub = build_parser()
    args = ap.parse_args(argv)
    if not args.cmd:
        print_banner()
        ap.print_help()
        return
    if args.cmd == "help":
        if args.topic and args.topic in sub.choices:
            sub.choices[args.topic].print_help()
        else:
            print_banner()
            ap.print_help()
        return
    if args.cmd == "version":
        print(f"{NAME} {VERSION} by {AUTHOR}")
        return
    cfg = Config(args.root or find_root())
    handlers = {
        "run": lambda: serve(cfg), "debug": lambda: serve(cfg, debug=True),
        "setup": lambda: cmd_setup(cfg, args), "doctor": lambda: cmd_doctor(cfg, args),
        "passwd": lambda: cmd_passwd(cfg, args), "service": lambda: cmd_service(cfg, args),
        "discover": lambda: cmd_discover(cfg, args), "probe": lambda: cmd_probe(cfg, args),
        "printers": lambda: cmd_printers(cfg, args), "add-printer": lambda: cmd_add_printer(cfg, args),
        "add-cups": lambda: cmd_add_cups(cfg, args), "drivers": lambda: cmd_drivers(cfg, args),
        "remove-printer": lambda: cmd_remove_printer(cfg, args), "default": lambda: cmd_default(cfg, args),
        "zebra": lambda: cmd_zebra(cfg, args), "config": lambda: cmd_config(cfg, args),
        "test": lambda: cmd_test(cfg, args), "cert": lambda: cmd_cert(cfg, args),
        "firewall": lambda: cmd_firewall(cfg, args), "fix-permissions": lambda: cmd_fix_permissions(cfg, args),
    }
    try:
        handlers[args.cmd]()
    except PermissionError as e:
        raise SystemExit(f"Keine Berechtigung ({e.filename}) – bitte mit sudo ausführen.")
    except (PrintError, ValueError) as e:
        raise SystemExit(f"Fehler: {e}")
    except (KeyboardInterrupt, EOFError):
        print()
        raise SystemExit(130)
    finally:
        if is_root() and args.cmd != "run" and os.path.isdir(cfg.root) and service_ids():
            own_tree(cfg.root)


if __name__ == "__main__":
    main()

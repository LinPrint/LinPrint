#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
linprint – Druckdienst für Linux

Lokale HTTP/HTTPS-API zum Drucken von PDF, SVG und ZPL sowie eine
Weboberfläche zur Druckerverwaltung. Druckt über CUPS (System-Drucker)
oder direkt RAW über TCP Port 9100 (Netzwerk-/Zebra-Drucker).

Nur Python-Standardbibliothek. Externe Programme (optional):
  lp / lpstat  (cups-client)   -> System-Drucker
  rsvg-convert (librsvg2-bin)  -> SVG nach PDF
  openssl                      -> HTTPS-Zertifikate

Aufruf:  linprint --help
"""

import argparse
import base64
import collections
import configparser
import datetime
import getpass
import hashlib
import hmac
import ipaddress
import json
import logging
import logging.handlers
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from email.parser import BytesParser
from email.policy import HTTP as HTTP_POLICY
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

VERSION = "1.0.0"
APP = "linprint"
SCRIPT_PATH = os.path.abspath(__file__)
DEFAULT_ROOT = "/opt/linprint"

log = logging.getLogger(APP)


# --------------------------------------------------------------------------
# Konfiguration
# --------------------------------------------------------------------------

DEFAULTS = {
    "logging": {"level": "INFO", "retention_days": "7"},
    "printers": {"document": "", "label": ""},
    "general": {"rootdir": "", "UI_LANGUAGE": "de"},
    "network": {
        "bind": "0.0.0.0",
        "http_enabled": "true",
        "https_enabled": "true",
        "api_port_http": "33598",
        "web_port_http": "33600",
        "api_port_https": "33599",
        "web_port_https": "33601",
        "network_timeout": "5",
    },
    "security": {
        # Kommagetrennte Liste erlaubter Origins für Browser-Aufrufe (CORS),
        # z.B. https://befundportal.example.ch  –  "*" erlaubt alle.
        "cors_origins": "*",
        # Optionaler Login für die Weboberfläche (linprint passwd)
        "web_user": "",
        "web_password_hash": "",
        # Optionales API-Token (Header "X-Api-Key" oder ?api_key=)
        "api_key": "",
    },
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
        self.cp = configparser.ConfigParser(interpolation=None)
        self.cp.optionxform = str  # Gross-/Kleinschreibung der Keys behalten
        self.load()

    # Pfade
    @property
    def config_dir(self):
        return os.path.join(self.root, "config")

    @property
    def log_dir(self):
        return os.path.join(self.root, "logs")

    @property
    def printer_conf(self):
        return os.path.join(self.config_dir, "printer.conf")

    @property
    def cert_file(self):
        return os.path.join(self.config_dir, "https", "server.crt")

    @property
    def key_file(self):
        return os.path.join(self.config_dir, "https", "server.key")

    def load(self):
        with self.lock:
            self.cp.read_dict(DEFAULTS)
            if os.path.exists(self.ini_path):
                self.cp.read(self.ini_path, encoding="utf-8")
            if not self.cp.get("general", "rootdir"):
                self.cp.set("general", "rootdir", self.root)

    def save(self):
        with self.lock:
            os.makedirs(self.root, exist_ok=True)
            tmp = self.ini_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                self.cp.write(f)
            os.replace(tmp, self.ini_path)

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

    # Manuelle Netzwerkdrucker (printer.conf, JSON)
    def manual_printers(self):
        try:
            with open(self.printer_conf, encoding="utf-8") as f:
                data = json.load(f)
            return [p for p in data if isinstance(p, dict) and p.get("name")]
        except FileNotFoundError:
            return []
        except Exception as e:
            log.error("printer.conf konnte nicht gelesen werden: %s", e)
            return []

    def save_manual_printers(self, printers):
        with self.lock:
            os.makedirs(self.config_dir, exist_ok=True)
            tmp = self.printer_conf + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(printers, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.printer_conf)


def ensure_layout(cfg):
    for d in (cfg.root, cfg.config_dir, cfg.log_dir,
              os.path.join(cfg.config_dir, "https"),
              os.path.join(cfg.config_dir, "i18n")):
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
            os.path.join(cfg.log_dir, "linprint.log"), when="midnight",
            backupCount=max(1, cfg.getint("logging", "retention_days")), encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except Exception as e:
        print(f"Warnung: Logdatei nicht beschreibbar ({e})", file=sys.stderr)
        console = True
    if console:
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        root.addHandler(sh)


# --------------------------------------------------------------------------
# Drucker
# --------------------------------------------------------------------------

def _run(cmd, timeout=20, input_bytes=None):
    env = dict(os.environ, LANG="C", LC_ALL="C")
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env, input=input_bytes)


def cups_available():
    return shutil.which("lpstat") is not None and shutil.which("lp") is not None


def cups_printers():
    """System-Drucker aus CUPS: [{name, status}]"""
    if not cups_available():
        return []
    result = {}
    try:
        r = _run(["lpstat", "-p"])
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            m = re.match(r"^printer\s+(\S+)\s+(.*)$", line)
            if m:
                name, rest = m.group(1), m.group(2).lower()
                if "disabled" in rest:
                    st = "Disabled"
                elif "printing" in rest:
                    st = "Printing"
                else:
                    st = "Available"
                result[name] = st
        # Klassen / Ziele ohne "printer"-Zeile ergänzen
        r = _run(["lpstat", "-e"])
        for name in r.stdout.decode("utf-8", "replace").split():
            result.setdefault(name, "Available")
    except Exception as e:
        log.warning("CUPS-Abfrage fehlgeschlagen: %s", e)
    return [{"name": n, "type": "system", "status": s} for n, s in sorted(result.items())]


def cups_default():
    if not cups_available():
        return ""
    try:
        out = _run(["lpstat", "-d"]).stdout.decode("utf-8", "replace")
        m = re.search(r"destination:\s*(\S+)", out)
        return m.group(1) if m else ""
    except Exception:
        return ""


def tcp_reachable(ip, port, timeout=1.5):
    try:
        with socket.create_connection((ip, int(port)), timeout=timeout):
            return True
    except Exception:
        return False


def network_printers(cfg, check=True):
    out = []
    for p in cfg.manual_printers():
        entry = {"name": p["name"], "type": "network", "ip": p.get("ip", ""),
                 "port": str(p.get("port", "9100"))}
        if check:
            entry["status"] = "Available" if tcp_reachable(entry["ip"], entry["port"]) else "Unreachable"
        out.append(entry)
    return out


def all_printers(cfg, check=True):
    printers = network_printers(cfg, check)
    names = {p["name"] for p in printers}
    printers += [p for p in cups_printers() if p["name"] not in names]
    return printers


# --------------------------------------------------------------------------
# Dokumente
# --------------------------------------------------------------------------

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
            try:
                import cairosvg  # type: ignore
                cairosvg.svg2pdf(bytestring=svg_bytes, write_to=dst)
                r = None
            except ImportError:
                raise PrintError("SVG-Konvertierung nicht möglich: bitte 'librsvg2-bin' (rsvg-convert) installieren")
        if r is not None and r.returncode != 0:
            raise PrintError("SVG-Konvertierung fehlgeschlagen: " + r.stderr.decode("utf-8", "replace").strip())
        with open(dst, "rb") as f:
            return f.read()


def make_test_pdf(lines):
    """Minimales einseitiges A4-PDF ohne externe Bibliotheken."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    text = ["BT", "/F1 22 Tf", "60 770 Td", f"({esc(lines[0])}) Tj", "/F1 12 Tf"]
    for ln in lines[1:]:
        text += ["0 -22 Td", f"({esc(ln)}) Tj"]
    text.append("ET")
    stream = "\n".join(text).encode("latin-1", "replace")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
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
    return ("^XA^CI28\n^FO30,30^A0N,40,40^FDlinprint Testdruck^FS\n"
            f"^FO30,90^A0N,28,28^FD{printer[:30]}^FS\n"
            f"^FO30,130^A0N,28,28^FD{now}^FS\n"
            "^FO30,180^BY2^BCN,60,Y,N,N^FD123456789^FS\n^XZ\n").encode("utf-8")


# --------------------------------------------------------------------------
# Druckauftrag
# --------------------------------------------------------------------------

class PrintError(Exception):
    pass


JOBS = collections.deque(maxlen=200)
JOBS_LOCK = threading.Lock()
PRINTER_LOCKS = collections.defaultdict(threading.Lock)


def record_job(job):
    with JOBS_LOCK:
        JOBS.appendleft(job)


def print_document(cfg, data, kind=None, printer=None, copies=1, title=None, source="api"):
    if not data:
        raise PrintError("Leeres Dokument")
    kind = (kind or detect_kind(data) or "").lower()
    if kind in ("label", "zebra"):
        kind = "zpl"
    if kind not in ("pdf", "svg", "zpl", "raw"):
        raise PrintError("Unbekanntes Format – erlaubt sind pdf, svg, zpl, raw")
    copies = max(1, min(int(copies or 1), 999))

    if not printer:
        section = "document" if kind == "pdf" else "label"
        printer = cfg.get("printers", section) or (cups_default() if kind == "pdf" else "")
        if not printer:
            raise PrintError(f"Kein Drucker angegeben und kein Standarddrucker für '{section}' konfiguriert")

    job = {"id": uuid.uuid4().hex[:12], "time": datetime.datetime.now().isoformat(timespec="seconds"),
           "printer": printer, "type": kind, "copies": copies, "bytes": len(data),
           "title": title or f"linprint-{kind}", "source": source, "status": "pending", "message": ""}

    manual = {p["name"]: p for p in cfg.manual_printers()}
    try:
        with PRINTER_LOCKS[printer]:
            if printer in manual:
                p = manual[printer]
                payload = svg_to_pdf(data) if kind == "svg" else data
                timeout = float(cfg.get("network", "network_timeout", "5"))
                for _ in range(copies):
                    with socket.create_connection((p["ip"], int(p.get("port") or 9100)), timeout=timeout) as s:
                        s.sendall(payload)
                job["message"] = f"RAW an {p['ip']}:{p.get('port', 9100)} gesendet"
            else:
                if not cups_available():
                    raise PrintError("CUPS (lp) ist nicht installiert – nur Netzwerkdrucker möglich")
                payload = svg_to_pdf(data) if kind == "svg" else data
                cmd = ["lp", "-d", printer, "-n", str(copies), "-t", job["title"][:120]]
                if kind in ("zpl", "raw"):
                    cmd += ["-o", "raw"]
                r = _run(cmd + ["-"], timeout=60, input_bytes=payload)
                out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
                if r.returncode != 0:
                    raise PrintError(f"lp-Fehler: {out}")
                m = re.search(r"request id is (\S+)", out)
                job["cups_job"] = m.group(1) if m else ""
                job["message"] = out
        job["status"] = "ok"
        log.info("Druckjob %s: %s -> %s (%d Bytes, %dx)", job["id"], kind, printer, len(data), copies)
    except PrintError as e:
        job["status"], job["message"] = "error", str(e)
        log.error("Druckjob %s fehlgeschlagen: %s", job["id"], e)
        record_job(job)
        raise
    except (OSError, subprocess.SubprocessError) as e:
        job["status"], job["message"] = "error", f"{type(e).__name__}: {e}"
        log.error("Druckjob %s fehlgeschlagen: %s", job["id"], job["message"])
        record_job(job)
        raise PrintError(job["message"])
    record_job(job)
    return job


# --------------------------------------------------------------------------
# HTTP-Grundlagen
# --------------------------------------------------------------------------

MAX_BODY = 100 * 1024 * 1024  # 100 MB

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
    # automatisch: Klartext-Formate erkennen, sonst Base64 versuchen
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
    server_version = f"{APP}/{VERSION}"
    protocol_version = "HTTP/1.1"
    timeout = 60
    cfg = None  # wird gesetzt

    def log_message(self, fmt, *args):
        log.debug("%s %s", self.client_address[0], fmt % args)

    # CORS --------------------------------------------------------------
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

    # Antworten ---------------------------------------------------------
    def send_body(self, code, body, ctype):
        self.send_response(code)
        self.cors_headers()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, obj, code=200):
        self.send_body(code, json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"),
                       "application/json; charset=utf-8")

    def read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise PrintError("Dokument zu gross")
        return self.rfile.read(length) if length else b""

    def route(self):
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        return u.path.rstrip("/") or "/", q


# --------------------------------------------------------------------------
# Druck-API
# --------------------------------------------------------------------------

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
        return {
            "printers": [p["name"] for p in printers],
            "printerDetails": printers,
            "defaultPrinters": {"document": doc, "label": lab},
            "document": doc,
            "label": lab,
            "systemDefault": cups_default(),
        }

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path, q = self.route()
        if not self.authorized(q):
            return self.send_json({"success": False, "error": "unauthorized"}, 401)
        if path == "/":
            return self.send_json({"service": APP, "version": VERSION, "status": "running",
                                   "endpoints": ["/getPrinters", "/status", "/jobs", "/print",
                                                 "/printPDF", "/printSVG", "/printZPL"]})
        if path.lower() in ("/getprinters", "/printers"):
            return self.send_json(self.printers_payload())
        if path.lower() in ("/status", "/health", "/version"):
            return self.send_json({"service": APP, "version": VERSION, "status": "running",
                                   "cups": cups_available(), "time": datetime.datetime.now().isoformat()})
        if path.lower() == "/jobs":
            with JOBS_LOCK:
                return self.send_json({"jobs": list(JOBS)[:50]})
        self.send_json({"success": False, "error": "not found"}, 404)

    def do_POST(self):
        path, q = self.route()
        if not self.authorized(q):
            return self.send_json({"success": False, "error": "unauthorized"}, 401)
        kinds = {"/print": None, "/printdocument": "pdf", "/printpdf": "pdf",
                 "/printsvg": "svg", "/printzpl": "zpl", "/printlabel": None, "/printraw": "raw"}
        lp = path.lower()
        if lp not in kinds:
            return self.send_json({"success": False, "error": "not found"}, 404)
        try:
            body = self.read_body()
            ctype = self.headers.get("Content-Type", "")
            params = dict(q)
            for h, k in (("X-Printer", "printer"), ("X-Type", "type"), ("X-Copies", "copies"), ("X-Title", "title")):
                if self.headers.get(h):
                    params.setdefault(k, self.headers[h])
            data = None
            ct = ctype.split(";")[0].strip().lower()

            if ct == "application/json":
                payload = json.loads(body.decode("utf-8") or "{}")
                for k in ("printer", "printerName", "type", "format", "copies", "title", "encoding"):
                    if payload.get(k) not in (None, ""):
                        params[k] = payload[k]
                for k in DATA_KEYS:
                    if payload.get(k):
                        data = decode_value(payload[k], params.get("encoding") or ("base64" if k == "base64" else None))
                        params.setdefault("type", k if k in ("pdf", "zpl", "svg") else None)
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
                data = body
                if params.get("encoding", "").lower() == "base64":
                    data = base64.b64decode(body)
                if "pdf" in ct:
                    params.setdefault("type", "pdf")
                elif "svg" in ct:
                    params.setdefault("type", "svg")

            kind = kinds[lp] or params.get("type") or params.get("format")
            job = print_document(self.cfg, data or b"", kind=kind,
                                 printer=params.get("printer") or params.get("printerName"),
                                 copies=params.get("copies", 1), title=params.get("title"))
            self.send_json({"success": True, "status": "ok", "job": job})
        except (PrintError, ValueError, json.JSONDecodeError) as e:
            self.send_json({"success": False, "status": "error", "error": str(e)}, 400)
        except Exception as e:  # pragma: no cover
            log.exception("Unerwarteter Fehler")
            self.send_json({"success": False, "status": "error", "error": str(e)}, 500)


# --------------------------------------------------------------------------
# Weboberfläche
# --------------------------------------------------------------------------

def hash_password(pw, salt=None):
    salt = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()
    return f"pbkdf2${salt}${dk}"


def check_password(pw, stored):
    try:
        _, salt, _ = stored.split("$")
        return hmac.compare_digest(hash_password(pw, salt), stored)
    except ValueError:
        return False


class WebHandler(BaseHandler):

    def cors_headers(self):  # Weboberfläche: kein CORS
        pass

    def authorized(self):
        user = self.cfg.get("security", "web_user", "")
        pw_hash = self.cfg.get("security", "web_password_hash", "")
        if not user or not pw_hash:
            return True
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Basic "):
            try:
                u, p = base64.b64decode(auth[6:]).decode("utf-8").split(":", 1)
                return hmac.compare_digest(u, user) and check_password(p, pw_hash)
            except Exception:
                return False
        return False

    def deny(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", f'Basic realm="{APP}"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def state(self):
        printers = all_printers(self.cfg)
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
        net = {k: self.cfg.get("network", k) for k in DEFAULTS["network"]}
        return {
            "version": VERSION, "hostname": socket.gethostname(), "rootdir": self.cfg.root,
            "cups": cups_available(), "svg": bool(shutil.which("rsvg-convert") or shutil.which("inkscape")),
            "system": [p for p in printers if p["type"] == "system"],
            "network": [p for p in printers if p["type"] == "network"],
            "defaults": {"document": self.cfg.get("printers", "document"), "label": self.cfg.get("printers", "label")},
            "net": net, "lang": lang, "i18n": i18n, "jobs": jobs,
        }

    def do_GET(self):
        if not self.authorized():
            return self.deny()
        path, q = self.route()
        if path == "/":
            return self.send_body(200, WEB_UI.encode("utf-8"), "text/html; charset=utf-8")
        if path == "/ui/api/state":
            return self.send_json(self.state())
        if path == "/ui/api/logs":
            lf = os.path.join(self.cfg.log_dir, "linprint.log")
            lines = []
            if os.path.exists(lf):
                with open(lf, encoding="utf-8", errors="replace") as f:
                    lines = f.readlines()[-300:]
            return self.send_body(200, "".join(lines).encode("utf-8"), "text/plain; charset=utf-8")
        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        if not self.authorized():
            return self.deny()
        path, _ = self.route()
        try:
            data = json.loads(self.read_body().decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return self.send_json({"ok": False, "error": "invalid json"}, 400)
        try:
            if path == "/ui/api/printers/add":
                name = str(data.get("name", "")).strip()
                ip = str(data.get("ip", "")).strip()
                port = str(data.get("port") or "9100").strip()
                if not name or not ip:
                    raise ValueError("Name und IP sind Pflicht")
                try:
                    ipaddress.ip_address(ip)
                except ValueError:
                    socket.gethostbyname(ip)  # Hostname erlaubt
                if not port.isdigit() or not 0 < int(port) < 65536:
                    raise ValueError("Ungültiger Port")
                printers = [p for p in self.cfg.manual_printers() if p["name"] != name]
                printers.append({"name": name, "ip": ip, "port": port})
                self.cfg.save_manual_printers(printers)
                log.info("Netzwerkdrucker gespeichert: %s (%s:%s)", name, ip, port)
            elif path == "/ui/api/printers/delete":
                name = data.get("name")
                self.cfg.save_manual_printers([p for p in self.cfg.manual_printers() if p["name"] != name])
                log.info("Netzwerkdrucker entfernt: %s", name)
            elif path == "/ui/api/defaults":
                for k in ("document", "label"):
                    if k in data:
                        self.cfg.set("printers", k, data[k] or "")
                self.cfg.save()
                log.info("Standarddrucker: document=%s label=%s",
                         self.cfg.get("printers", "document"), self.cfg.get("printers", "label"))
            elif path == "/ui/api/test":
                printer, kind = data.get("printer"), data.get("type", "pdf")
                if kind == "zpl":
                    doc = make_test_zpl(printer)
                else:
                    doc = make_test_pdf(["linprint Testdruck", f"Drucker: {printer}",
                                         f"Host: {socket.gethostname()}",
                                         f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}",
                                         f"Version: {VERSION}"])
                job = print_document(self.cfg, doc, kind=kind, printer=printer, title="linprint Testdruck",
                                     source="webui")
                return self.send_json({"ok": True, "job": job})
            else:
                return self.send_json({"ok": False, "error": "not found"}, 404)
            self.send_json({"ok": True})
        except (ValueError, OSError, PrintError) as e:
            self.send_json({"ok": False, "error": str(e)}, 400)


WEB_UI = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>linprint – Druckerkonfiguration</title>
<style>
:root{--bg:#f4f5f7;--card:#fff;--ink:#1d2430;--mute:#6a7385;--line:#e3e6eb;--acc:#1f6feb;--ok:#1a7f37;--bad:#cf222e;--warn:#9a6700}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink)}
header{background:#1d2430;color:#fff;padding:14px 24px;display:flex;align-items:center;gap:16px}
header h1{font-size:18px;margin:0;font-weight:600}header .meta{color:#aab3c2;font-size:12px;margin-left:auto;text-align:right}
main{max-width:1100px;margin:20px auto;padding:0 16px;display:grid;gap:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px 18px}
.card h2{font-size:15px;margin:0 0 12px}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:middle}
th{font-size:12px;color:var(--mute);font-weight:600;text-transform:uppercase;letter-spacing:.03em}
.st{font-weight:600}.st.Available{color:var(--ok)}.st.Unreachable,.st.Disabled{color:var(--bad)}.st.Printing{color:var(--warn)}
button{font:inherit;border:1px solid var(--line);background:#fff;border-radius:6px;padding:4px 10px;cursor:pointer}
button:hover{border-color:var(--acc);color:var(--acc)}button.pri{background:var(--acc);color:#fff;border-color:var(--acc)}
button.pri:hover{filter:brightness(1.1);color:#fff}button.del:hover{border-color:var(--bad);color:var(--bad)}
input,select{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:#fff}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:end}.row label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--mute)}
.badge{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:#eef1f5;color:var(--mute);margin-left:6px}
.badge.on{background:#dafbe1;color:var(--ok)}.empty{color:var(--mute);font-style:italic}
#toast{position:fixed;right:20px;bottom:20px;padding:10px 14px;border-radius:6px;color:#fff;display:none;max-width:420px}
pre{background:#0f1419;color:#d6dde6;padding:12px;border-radius:6px;max-height:320px;overflow:auto;font-size:12px;margin:0}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:800px){.grid2{grid-template-columns:1fr}}
.kv{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;font-size:13px}.kv span:nth-child(odd){color:var(--mute)}
code{background:#eef1f5;padding:1px 5px;border-radius:4px}
</style></head><body>
<header><h1>linprint</h1><span id="h-sub"></span><div class="meta" id="meta"></div></header>
<main>
 <div class="grid2">
  <section class="card"><h2 data-t="defaults">Standarddrucker</h2>
   <div class="row">
    <label><span data-t="docprinter">Dokumentdrucker (PDF)</span><select id="d-doc"></select></label>
    <label><span data-t="labelprinter">Etikettendrucker (ZPL/SVG)</span><select id="d-label"></select></label>
    <button class="pri" onclick="saveDefaults()" data-t="save">Speichern</button>
   </div></section>
  <section class="card"><h2 data-t="service">Dienst</h2><div class="kv" id="svc"></div></section>
 </div>
 <section class="card"><h2 data-t="system">System Printer (CUPS)</h2><div id="sys"></div></section>
 <section class="card"><h2 data-t="manual">Configured Printers (Manual) – Netzwerk / Zebra RAW</h2>
  <div id="net"></div>
  <div class="row" style="margin-top:12px">
   <label>Name<input id="n-name" placeholder="Zebra Lab Direct"></label>
   <label>Printer IP<input id="n-ip" placeholder="192.168.1.50"></label>
   <label>Port<input id="n-port" value="9100" size="6"></label>
   <button class="pri" onclick="addPrinter()" data-t="add">Hinzufügen</button>
  </div></section>
 <section class="card"><h2 data-t="jobs">Letzte Druckjobs</h2><div id="jobs"></div></section>
 <section class="card"><h2>Log <button onclick="loadLogs()" style="margin-left:8px" data-t="reload">Neu laden</button></h2><pre id="logs"></pre></section>
</main>
<div id="toast"></div>
<script>
const T={de:{},en:{defaults:"Default printers",docprinter:"Document printer (PDF)",labelprinter:"Label printer (ZPL/SVG)",save:"Save",service:"Service",system:"System Printer (CUPS)",manual:"Configured Printers (Manual) – network / Zebra RAW",add:"Add",jobs:"Recent print jobs",reload:"Reload",none:"– none –",test:"Test",asdoc:"as document",aslabel:"as label",del:"Delete",empty:"No entries",saved:"Saved",confirm:"Delete printer?"}};
let L={},S=null;
const t=(k,d)=>L[k]||d;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function toast(msg,ok=true){const e=document.getElementById("toast");e.textContent=msg;e.style.background=ok?"#1a7f37":"#cf222e";e.style.display="block";clearTimeout(e._t);e._t=setTimeout(()=>e.style.display="none",4000)}
async function api(p,b){const r=await fetch(p,b?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}:{});const j=await r.json().catch(()=>({}));if(!r.ok||j.ok===false)throw new Error(j.error||r.statusText);return j}
function applyLang(){document.querySelectorAll("[data-t]").forEach(e=>{const k=e.dataset.t;if(!e.dataset.orig)e.dataset.orig=e.textContent;e.textContent=t(k,e.dataset.orig)})}
function row(p){const d=S.defaults;const tags=(p.name===d.document?`<span class="badge on">PDF</span>`:"")+(p.name===d.label?`<span class="badge on">Label</span>`:"");
 return `<tr><td>${esc(p.name)}${tags}</td>${p.type==="network"?`<td>${esc(p.ip)}:${esc(p.port)}</td>`:""}<td class="st ${esc(p.status)}">${esc(p.status)}</td>
 <td style="text-align:right;white-space:nowrap"><button onclick='setDef(${JSON.stringify(p.name)},"document")'>${t("asdoc","als Dokument")}</button>
 <button onclick='setDef(${JSON.stringify(p.name)},"label")'>${t("aslabel","als Etikett")}</button>
 <button onclick='testPrint(${JSON.stringify(p.name)},"pdf")'>${t("test","Test")} PDF</button>
 <button onclick='testPrint(${JSON.stringify(p.name)},"zpl")'>${t("test","Test")} ZPL</button>
 ${p.type==="network"?`<button class="del" onclick='delPrinter(${JSON.stringify(p.name)})'>${t("del","Löschen")}</button>`:""}</td></tr>`}
function table(list,net){if(!list.length)return `<p class="empty">${t("empty","Keine Einträge")}</p>`;
 return `<table><tr><th>Name</th>${net?"<th>IP:Port</th>":""}<th>Status</th><th></th></tr>${list.map(row).join("")}</table>`}
async function load(){S=await api("/ui/api/state");L=Object.assign({},T[S.lang]||T.en,S.i18n||{});if(S.lang==="de")L=Object.assign({},S.i18n||{});applyLang();
 document.getElementById("meta").innerHTML=`${esc(S.hostname)}<br>v${esc(S.version)}`;
 document.getElementById("sys").innerHTML=S.cups?table(S.system,false):`<p class="empty">CUPS (lp/lpstat) nicht installiert – nur Netzwerkdrucker verfügbar.</p>`;
 document.getElementById("net").innerHTML=table(S.network,true);
 const all=[...S.network,...S.system].map(p=>p.name);
 for(const [id,k] of [["d-doc","document"],["d-label","label"]]){const s=document.getElementById(id);
  s.innerHTML=`<option value="">${t("none","– keiner –")}</option>`+all.map(n=>`<option ${n===S.defaults[k]?"selected":""}>${esc(n)}</option>`).join("");
  if(S.defaults[k]&&!all.includes(S.defaults[k]))s.innerHTML+=`<option selected>${esc(S.defaults[k])}</option>`}
 const n=S.net;
 document.getElementById("svc").innerHTML=`<span>ROOTDIR</span><span><code>${esc(S.rootdir)}</code></span>
 <span>API HTTP</span><span>${n.http_enabled==="true"?":"+esc(n.api_port_http):"aus"}</span>
 <span>API HTTPS</span><span>${n.https_enabled==="true"?":"+esc(n.api_port_https):"aus"}</span>
 <span>Web UI</span><span>:${esc(n.web_port_http)} / :${esc(n.web_port_https)}</span>
 <span>CUPS</span><span>${S.cups?"ja":"nein"}</span><span>SVG→PDF</span><span>${S.svg?"ja":"nein (librsvg2-bin fehlt)"}</span>`;
 document.getElementById("jobs").innerHTML=S.jobs.length?`<table><tr><th>Zeit</th><th>Typ</th><th>Drucker</th><th>Quelle</th><th>Status</th><th>Info</th></tr>`+
  S.jobs.map(j=>`<tr><td>${esc(j.time.replace("T"," "))}</td><td>${esc(j.type)}</td><td>${esc(j.printer)}</td><td>${esc(j.source)}</td>
  <td class="st ${j.status==="ok"?"Available":"Unreachable"}">${esc(j.status)}</td><td style="font-size:12px;color:#6a7385">${esc(j.message)}</td></tr>`).join("")+"</table>":`<p class="empty">${t("empty","Keine Einträge")}</p>`}
async function loadLogs(){const r=await fetch("/ui/api/logs");const e=document.getElementById("logs");e.textContent=await r.text();e.scrollTop=e.scrollHeight}
async function act(fn){try{await fn();await load()}catch(e){toast(e.message,false)}}
const saveDefaults=()=>act(async()=>{await api("/ui/api/defaults",{document:document.getElementById("d-doc").value,label:document.getElementById("d-label").value});toast(t("saved","Gespeichert"))});
const setDef=(n,k)=>act(async()=>{await api("/ui/api/defaults",{[k]:n});toast(t("saved","Gespeichert"))});
const addPrinter=()=>act(async()=>{await api("/ui/api/printers/add",{name:document.getElementById("n-name").value,ip:document.getElementById("n-ip").value,port:document.getElementById("n-port").value});
 document.getElementById("n-name").value="";document.getElementById("n-ip").value="";toast(t("saved","Gespeichert"))});
const delPrinter=n=>{if(confirm(t("confirm","Drucker löschen?")+" "+n))act(()=>api("/ui/api/printers/delete",{name:n}))};
const testPrint=(n,k)=>act(async()=>{const r=await api("/ui/api/test",{printer:n,type:k});toast("OK: "+r.job.message)});
load().catch(e=>toast(e.message,false));loadLogs();setInterval(()=>load().catch(()=>{}),15000);
</script></body></html>
"""


# --------------------------------------------------------------------------
# Server starten
# --------------------------------------------------------------------------

class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    ssl_ctx = None

    def finish_request(self, request, client_address):
        # TLS-Handshake im Worker-Thread, damit langsame Clients andere nicht blockieren
        if self.ssl_ctx:
            request.settimeout(30)
            try:
                request = self.ssl_ctx.wrap_socket(request, server_side=True)
            except (ssl.SSLError, OSError) as e:
                log.debug("TLS-Handshake mit %s fehlgeschlagen: %s", client_address[0], e)
                return
        super().finish_request(request, client_address)


def ssl_context(cfg):
    if not (os.path.exists(cfg.cert_file) and os.path.exists(cfg.key_file)):
        raise SystemExit(f"HTTPS ist aktiviert, aber kein Zertifikat vorhanden ({cfg.cert_file}).\n"
                         f"Erzeugen mit:  sudo linprint cert --trust   oder HTTPS deaktivieren.")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cfg.cert_file, cfg.key_file)
    return ctx


def serve(cfg, debug=False):
    ensure_layout(cfg)
    setup_logging(cfg, console=debug, level="DEBUG" if debug else None)
    bind = cfg.get("network", "bind", "0.0.0.0")
    plan = []
    if cfg.getbool("network", "http_enabled"):
        plan += [("API HTTP", ApiHandler, cfg.getint("network", "api_port_http"), None),
                 ("Web HTTP", WebHandler, cfg.getint("network", "web_port_http"), None)]
    if cfg.getbool("network", "https_enabled"):
        ctx = ssl_context(cfg)
        plan += [("API HTTPS", ApiHandler, cfg.getint("network", "api_port_https"), ctx),
                 ("Web HTTPS", WebHandler, cfg.getint("network", "web_port_https"), ctx)]
    if not plan:
        raise SystemExit("Weder HTTP noch HTTPS aktiviert – nichts zu tun.")

    servers = []
    for name, handler, port, ctx in plan:
        h = type(handler.__name__, (handler,), {"cfg": cfg})
        try:
            srv = Server((bind, port), h)
        except OSError as e:
            raise SystemExit(f"{name}: Port {port} kann nicht geöffnet werden ({e})")
        srv.ssl_ctx = ctx
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, name=name, daemon=True).start()
        log.info("%s läuft auf %s://%s:%d", name, "https" if ctx else "http", bind, port)

    log.info("linprint %s gestartet (ROOTDIR=%s, CUPS=%s)", VERSION, cfg.root, cups_available())
    if debug:
        print("\nDebug-Modus aktiv – beenden mit Strg+C\n")
    stop = threading.Event()
    try:
        import signal
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
    except Exception:
        pass
    try:
        while not stop.is_set():
            stop.wait(1)
    except KeyboardInterrupt:
        pass
    log.info("linprint wird beendet")
    for s in servers:
        s.shutdown()
        s.server_close()


# --------------------------------------------------------------------------
# Setup / Verwaltung (Ersatz für setupGUI)
# --------------------------------------------------------------------------

def need_root(action):
    if os.geteuid() != 0:
        raise SystemExit(f"'{action}' benötigt root-Rechte – bitte mit sudo ausführen.")


def local_ips():
    ips = {"127.0.0.1"}
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout
        ips.update(out.split())
    except Exception:
        pass
    try:
        ips.add(socket.gethostbyname(socket.gethostname()))
    except Exception:
        pass
    return sorted(i for i in ips if i)


def cmd_cert(cfg, args):
    if not shutil.which("openssl"):
        raise SystemExit("openssl ist nicht installiert.")
    ensure_layout(cfg)
    host = socket.gethostname()
    sans = ["DNS:localhost", f"DNS:{host}"] + [f"IP:{ip}" for ip in local_ips()]
    try:
        fqdn = socket.getfqdn()
        if fqdn and fqdn != host:
            sans.append(f"DNS:{fqdn}")
    except Exception:
        pass
    for extra in args.san or []:
        sans.append(extra if ":" in extra else (f"IP:{extra}" if re.match(r"^[\d.:]+$", extra) else f"DNS:{extra}"))
    os.makedirs(os.path.dirname(cfg.cert_file), exist_ok=True)
    cmd = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-nodes",
           "-days", str(args.days), "-keyout", cfg.key_file, "-out", cfg.cert_file,
           "-subj", f"/CN={host}/O=linprint",
           "-addext", "subjectAltName=" + ",".join(dict.fromkeys(sans)),
           "-addext", "basicConstraints=critical,CA:TRUE",
           "-addext", "keyUsage=critical,digitalSignature,keyEncipherment,keyCertSign",
           "-addext", "extendedKeyUsage=serverAuth"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("Zertifikat konnte nicht erzeugt werden:\n" + r.stderr)
    os.chmod(cfg.key_file, 0o640)
    owner = service_user_exists()
    if owner and os.geteuid() == 0:
        shutil.chown(cfg.key_file, group=owner)
    print(f"Zertifikat erzeugt: {cfg.cert_file}\n  SAN: {', '.join(dict.fromkeys(sans))}")
    if args.trust:
        trust_cert(cfg.cert_file)
    print("Für andere Arbeitsstationen: server.crt dort als vertrauenswürdige Stammzertifizierungsstelle importieren.")


def trust_cert(path):
    need_root("cert --trust")
    targets = [("/usr/local/share/ca-certificates", "linprint.crt", ["update-ca-certificates"]),  # Debian/Ubuntu
               ("/etc/pki/ca-trust/source/anchors", "linprint.crt", ["update-ca-trust", "extract"]),  # RHEL/Fedora
               ("/etc/ca-certificates/trust-source/anchors", "linprint.crt", ["trust", "extract-compat"])]  # Arch
    for d, name, cmd in targets:
        if os.path.isdir(d) and shutil.which(cmd[0]):
            shutil.copy(path, os.path.join(d, name))
            subprocess.run(cmd, check=False)
            print(f"Zertifikat im System-Trust-Store installiert ({d}).")
            print("Hinweis: Chrome/Firefox unter Linux nutzen eigene NSS-Stores – ggf. dort manuell importieren\n"
                  "         (certutil -d sql:$HOME/.pki/nssdb -A -t C,, -n linprint -i server.crt).")
            return
    print("Kein unterstützter Trust-Store gefunden – Zertifikat bitte manuell importieren.")


def configured_ports(cfg):
    ports = []
    if cfg.getbool("network", "http_enabled"):
        ports += [cfg.getint("network", "api_port_http"), cfg.getint("network", "web_port_http")]
    if cfg.getbool("network", "https_enabled"):
        ports += [cfg.getint("network", "api_port_https"), cfg.getint("network", "web_port_https")]
    return ports


def cmd_firewall(cfg, args):
    need_root("firewall")
    ports = configured_ports(cfg)
    if shutil.which("ufw"):
        for p in ports:
            subprocess.run(["ufw", "allow", f"{p}/tcp", "comment", "linprint"], check=False)
        print("ufw-Regeln angelegt für Ports:", ", ".join(map(str, ports)))
    elif shutil.which("firewall-cmd"):
        for p in ports:
            subprocess.run(["firewall-cmd", "--permanent", f"--add-port={p}/tcp"], check=False)
        subprocess.run(["firewall-cmd", "--reload"], check=False)
        print("firewalld-Regeln angelegt für Ports:", ", ".join(map(str, ports)))
    else:
        print("Weder ufw noch firewalld gefunden. Bitte Ports manuell öffnen:", ", ".join(map(str, ports)))


SERVICE_USER = "linprint"
UNIT_PATH = "/etc/systemd/system/linprint.service"


def service_user_exists():
    try:
        import pwd
        pwd.getpwnam(SERVICE_USER)
        return SERVICE_USER
    except (KeyError, ImportError):
        return None


def cmd_service(cfg, args):
    act = args.action
    if act == "status":
        os.execvp("systemctl", ["systemctl", "status", "linprint", "--no-pager"])
    need_root(f"service {act}")
    if act == "install":
        if not service_user_exists():
            subprocess.run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin",
                            "--home-dir", cfg.root, SERVICE_USER], check=True)
        for grp in ("lp", "lpadmin"):
            subprocess.run(["usermod", "-aG", grp, SERVICE_USER], check=False, capture_output=True)
        subprocess.run(["chown", "-R", f"{SERVICE_USER}:{SERVICE_USER}", cfg.root], check=False)
        unit = f"""[Unit]
Description=linprint Druckdienst (PDF/SVG/ZPL über HTTPS-API)
After=network-online.target cups.service
Wants=network-online.target

[Service]
Type=simple
User={SERVICE_USER}
Group={SERVICE_USER}
Environment=LINPRINT_ROOT={cfg.root}
ExecStart={sys.executable} {SCRIPT_PATH} run
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
ProtectSystem=full
ProtectHome=true
PrivateTmp=true
ReadWritePaths={cfg.root}

[Install]
WantedBy=multi-user.target
"""
        with open(UNIT_PATH, "w") as f:
            f.write(unit)
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "enable", "--now", "linprint"], check=True)
        print(f"Dienst installiert und gestartet ({UNIT_PATH}). Start erfolgt ab jetzt automatisch beim Booten.")
    elif act == "uninstall":
        subprocess.run(["systemctl", "disable", "--now", "linprint"], check=False)
        if os.path.exists(UNIT_PATH):
            os.remove(UNIT_PATH)
        subprocess.run(["systemctl", "daemon-reload"], check=False)
        print("Dienst entfernt.")
    else:
        subprocess.run(["systemctl", act, "linprint"], check=False)
        subprocess.run(["systemctl", "--no-pager", "--lines=0", "status", "linprint"], check=False)


def ask(prompt, default=""):
    v = input(f"{prompt} [{default}]: ").strip()
    return v or default


def ask_yes(prompt, default=True):
    d = "J/n" if default else "j/N"
    v = input(f"{prompt} ({d}): ").strip().lower()
    return default if not v else v in ("j", "ja", "y", "yes")


def cmd_setup(cfg, args):
    """Interaktiver Assistent – Einrichtung Schritt für Schritt."""
    print(f"\n=== linprint {VERSION} – Einrichtung ===\n")
    root = ask("ROOTDIR (Installationsverzeichnis)", cfg.root)
    if os.path.abspath(root) != cfg.root:
        cfg = Config(root)
    ensure_layout(cfg)
    cfg.set("general", "rootdir", cfg.root)
    cfg.set("general", "UI_LANGUAGE", ask("Sprache der Weboberfläche (de/en)", cfg.get("general", "UI_LANGUAGE")))

    print("\n-- Logging --")
    cfg.set("logging", "level", ask("Log level (DEBUG/INFO/WARNING/ERROR)", cfg.get("logging", "level")).upper())
    cfg.set("logging", "retention_days", ask("Aufbewahrung Logdateien (Tage)", cfg.get("logging", "retention_days")))

    print("\n-- Ports --")
    cfg.set("network", "http_enabled", str(ask_yes("HTTP aktivieren?", cfg.getbool("network", "http_enabled"))).lower())
    cfg.set("network", "https_enabled", str(ask_yes("HTTPS aktivieren?", cfg.getbool("network", "https_enabled"))).lower())
    for k, label in (("api_port_http", "API Port HTTP"), ("web_port_http", "Web Config Port HTTP"),
                     ("api_port_https", "API Port HTTPS"), ("web_port_https", "Web Config Port HTTPS")):
        cfg.set("network", k, ask(label, cfg.get("network", k)))
    cfg.set("security", "cors_origins",
            ask("Erlaubte Browser-Origins (CORS, kommagetrennt, * = alle)", cfg.get("security", "cors_origins")))

    print("\n-- Standarddrucker --")
    names = [p["name"] for p in all_printers(cfg, check=False)]
    if names:
        print("Verfügbare Drucker:\n  " + "\n  ".join(names))
    else:
        print("(noch keine Drucker gefunden – Netzwerkdrucker können später in der Weboberfläche ergänzt werden)")
    cfg.set("printers", "document", ask("Dokumentdrucker (PDF)", cfg.get("printers", "document")))
    cfg.set("printers", "label", ask("Etikettendrucker (ZPL/SVG)", cfg.get("printers", "label")))
    cfg.save()
    print(f"\nKonfiguration gespeichert: {cfg.ini_path}")

    is_root = os.geteuid() == 0
    if cfg.getbool("network", "https_enabled") and (not os.path.exists(cfg.cert_file)
                                                    or ask_yes("Neues HTTPS-Zertifikat erzeugen?", False)):
        trust = is_root and ask_yes("Zertifikat auch im System-Trust-Store eintragen?", True)
        cmd_cert(cfg, argparse.Namespace(days=3650, san=[], trust=trust))
    if is_root:
        if ask_yes("Firewall-Regeln anlegen?", True):
            cmd_firewall(cfg, None)
        if ask_yes("Als systemd-Dienst installieren und starten?", True):
            cmd_service(cfg, argparse.Namespace(action="install"))
    else:
        print("\nHinweis: Für Zertifikat-Trust, Firewall und Dienst bitte 'sudo linprint setup' ausführen.")
    port = cfg.get("network", "web_port_https" if cfg.getbool("network", "https_enabled") else "web_port_http")
    proto = "https" if cfg.getbool("network", "https_enabled") else "http"
    print(f"\nFertig. Weboberfläche: {proto}://localhost:{port}\n"
          f"Test im Vordergrund:  linprint debug\n")


def cmd_printers(cfg, args):
    doc, lab = cfg.get("printers", "document"), cfg.get("printers", "label")
    printers = all_printers(cfg)
    if not printers:
        print("Keine Drucker gefunden.")
    for p in printers:
        flags = " ".join(f for f, on in (("[PDF]", p["name"] == doc), ("[LABEL]", p["name"] == lab)) if on)
        where = f"{p['ip']}:{p['port']}" if p["type"] == "network" else "CUPS"
        print(f"{p['name']:<35} {where:<22} {p.get('status', ''):<12} {flags}")


def cmd_add_printer(cfg, args):
    printers = [p for p in cfg.manual_printers() if p["name"] != args.name]
    printers.append({"name": args.name, "ip": args.ip, "port": str(args.port)})
    cfg.save_manual_printers(printers)
    print(f"Netzwerkdrucker '{args.name}' ({args.ip}:{args.port}) gespeichert.")


def cmd_remove_printer(cfg, args):
    cfg.save_manual_printers([p for p in cfg.manual_printers() if p["name"] != args.name])
    print(f"Netzwerkdrucker '{args.name}' entfernt.")


def cmd_default(cfg, args):
    if args.document is not None:
        cfg.set("printers", "document", args.document)
    if args.label is not None:
        cfg.set("printers", "label", args.label)
    cfg.save()
    print(f"document = {cfg.get('printers', 'document')}\nlabel    = {cfg.get('printers', 'label')}")


def cmd_config(cfg, args):
    if args.key:
        if "." not in args.key:
            raise SystemExit("Schlüssel im Format abschnitt.name, z.B. network.api_port_http")
        sec, key = args.key.split(".", 1)
        if args.value is None:
            print(cfg.get(sec, key, ""))
            return
        cfg.set(sec, key, args.value)
        cfg.save()
        print(f"{sec}.{key} = {args.value}  (Dienst neu starten: sudo linprint service restart)")
    else:
        with open(cfg.ini_path, encoding="utf-8") as f:
            print(f.read())


def cmd_passwd(cfg, args):
    user = ask("Benutzername für die Weboberfläche (leer = Login deaktivieren)", cfg.get("security", "web_user"))
    if not user:
        cfg.set("security", "web_user", "")
        cfg.set("security", "web_password_hash", "")
        cfg.save()
        print("Login für die Weboberfläche deaktiviert.")
        return
    pw = getpass.getpass("Passwort: ")
    if pw != getpass.getpass("Passwort wiederholen: "):
        raise SystemExit("Passwörter stimmen nicht überein.")
    cfg.set("security", "web_user", user)
    cfg.set("security", "web_password_hash", hash_password(pw))
    cfg.save()
    print("Login gespeichert. Dienst neu starten: sudo linprint service restart")


def cmd_test(cfg, args):
    if args.file:
        with open(args.file, "rb") as f:
            data = f.read()
        kind = args.type
    elif args.type == "zpl":
        data, kind = make_test_zpl(args.printer or "label"), "zpl"
    else:
        data, kind = make_test_pdf(["linprint Testdruck", f"Host: {socket.gethostname()}",
                                    f"Zeit: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}"]), "pdf"
    setup_logging(cfg, console=True)
    job = print_document(cfg, data, kind=kind, printer=args.printer, copies=args.copies, source="cli")
    print(json.dumps(job, indent=2, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(prog=APP, description="linprint – Druckdienst für Linux (PDF/SVG/ZPL)")
    ap.add_argument("--root", help="ROOTDIR (Standard: $LINPRINT_ROOT oder /opt/linprint)")
    ap.add_argument("--version", action="version", version=f"{APP} {VERSION}")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("run", help="Dienst starten (für systemd)")
    sub.add_parser("debug", help="Im Vordergrund mit Debug-Ausgabe starten")
    sub.add_parser("setup", help="Interaktive Einrichtung")
    p = sub.add_parser("cert", help="Selbstsigniertes HTTPS-Zertifikat erzeugen")
    p.add_argument("--trust", action="store_true", help="im System-Trust-Store eintragen (root)")
    p.add_argument("--days", type=int, default=3650)
    p.add_argument("--san", action="append", help="zusätzlicher Hostname/IP (mehrfach möglich)")
    sub.add_parser("firewall", help="Ports in ufw/firewalld freigeben (root)")
    p = sub.add_parser("service", help="systemd-Dienst verwalten")
    p.add_argument("action", choices=["install", "uninstall", "start", "stop", "restart", "status"])
    sub.add_parser("printers", help="Alle Drucker auflisten")
    p = sub.add_parser("add-printer", help="Netzwerkdrucker (RAW/9100) hinzufügen")
    p.add_argument("name"); p.add_argument("ip"); p.add_argument("port", nargs="?", default="9100")
    p = sub.add_parser("remove-printer", help="Netzwerkdrucker entfernen")
    p.add_argument("name")
    p = sub.add_parser("default", help="Standarddrucker setzen")
    p.add_argument("--document"); p.add_argument("--label")
    p = sub.add_parser("config", help="Konfiguration anzeigen oder ändern")
    p.add_argument("key", nargs="?"); p.add_argument("value", nargs="?")
    sub.add_parser("passwd", help="Login für die Weboberfläche setzen")
    p = sub.add_parser("test", help="Testdruck senden")
    p.add_argument("--printer"); p.add_argument("--type", default="pdf", choices=["pdf", "zpl", "svg", "raw"])
    p.add_argument("--file"); p.add_argument("--copies", type=int, default=1)

    args = ap.parse_args(argv)
    cfg = Config(args.root or find_root())
    handlers = {
        "run": lambda: serve(cfg), "debug": lambda: serve(cfg, debug=True),
        "setup": lambda: cmd_setup(cfg, args), "cert": lambda: cmd_cert(cfg, args),
        "firewall": lambda: cmd_firewall(cfg, args), "service": lambda: cmd_service(cfg, args),
        "printers": lambda: cmd_printers(cfg, args), "add-printer": lambda: cmd_add_printer(cfg, args),
        "remove-printer": lambda: cmd_remove_printer(cfg, args), "default": lambda: cmd_default(cfg, args),
        "config": lambda: cmd_config(cfg, args), "passwd": lambda: cmd_passwd(cfg, args),
        "test": lambda: cmd_test(cfg, args),
    }
    if not args.cmd:
        ap.print_help()
        return
    try:
        handlers[args.cmd]()
    except PrintError as e:
        raise SystemExit(f"Fehler: {e}")


if __name__ == "__main__":
    main()

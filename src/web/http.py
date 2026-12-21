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
        head, stripped = stripped.split(",", 1)
        if ";base64" not in head.lower():   # data:image/svg+xml;utf8,<svg …> bzw. URL-kodiert
            import urllib.parse
            return urllib.parse.unquote(stripped).encode("utf-8")
        encoding = "base64"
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
    return (f"{h.command} {u.path}{'?' + qs if qs else ''} [{proto} über Port {h.server.server_port}, von {h.client_ip}] "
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
        res = getattr(h, "_result", "")
        log.info("MITSCHNITT %s → Antwort %s%s", describe_request(h, getattr(h, "_body", b"")), status, f": {res}" if res else "")
    elif status == 404 and urlparse(h.path).path.lower() != "/health":   # 2.0.9 (Punkt 106): Kuma aus → still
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
        if isinstance(obj, dict):   # für den Mitschnitt: Grund bzw. Ergebnis (nie Inhalte)
            j = obj.get("job") if isinstance(obj.get("job"), dict) else None
            self._result = str(obj.get("error") or (j and f"{j.get('type', '').upper()} – {j.get('message', '')}") or "")[:200]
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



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

    def post_documents(self):
        """POST / mit {"function": "print", "documents": […]} (Befundportal)."""
        try:
            body = self.read_body().decode("utf-8", "replace")
            ct = (self.headers.get("Content-Type") or "").lower()
            if "x-www-form-urlencoded" in ct and not body.lstrip().startswith(("{", "[")):
                import urllib.parse   # Formular statt JSON: Feld json/payload/documents bzw. die Felder selbst
                form = {k: v[0] for k, v in urllib.parse.parse_qs(body).items()}
                raw = form.get("json") or form.get("payload") or form.get("documents")
                payload = json.loads(raw) if raw else form
            else:
                payload = json.loads(body or "{}")
            note_client(self.client_ip, self.headers.get("User-Agent", ""), self.headers.get("Origin", ""))
            note_pc(self.cfg, self.client_ip, self.headers.get("User-Agent", ""), str(self.headers.get("X-LinPrint-PC") or "")[:40])
            jobs = portal_documents(self.cfg, payload, self.client_ip,
                                    str(payload.get("user") or self.headers.get("X-User") or "")[:60] if isinstance(payload, dict) else None)
            st = "queued" if any(j["status"] == "queued" for j in jobs) else jobs[-1]["status"]
            portal_watch(True)
            return self.send_json({"success": True, "status": st, "jobs": jobs, "job": jobs[-1]})
        except (PrintError, ValueError, json.JSONDecodeError, binascii.Error) as e:
            portal_watch(False, e)
            return self.send_json({"success": False, "status": "error", "error": str(e), "message": str(e)}, 400)
        except Exception as e:
            log.exception("Unerwarteter Fehler")
            return self.send_json({"success": False, "status": "error", "error": str(e), "message": str(e)}, 500)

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
        # 2.0.5: „printers“ als Objekte mit name (so liest es das Befundportal: printers[].name, default.sticker);
        # die reinen Namen stehen weiter in „printerNames“
        objs = [{"name": p["name"], "uid": p["name"], "type": "label" if p.get("type") != "system" else "document",
                 "model": p.get("model", ""), "status": p.get("status", ""), "isDefault": p["name"] in (lab, doc)} for p in printers]
        return {"printers": objs, "printerNames": [p["name"] for p in printers], "printerDetails": printers,
                "default": {"sticker": lab, "label": lab, "document": doc},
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
        if path.lower() in ("/favicon.ico", "/favicon.svg", "/robots.txt") or path.lower().startswith("/apple-touch-icon"):
            # 2.0.7: Browser fragen das automatisch – still beantworten statt „Unbekannter Aufruf“
            if path.lower().startswith("/favicon"):
                return self.send_body(200, LOGO_SVG.encode(), "image/svg+xml", {"Cache-Control": "max-age=86400"})
            return self.send_body(204, b"", "text/plain")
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
        if lp in ("/", "/documents", "/printdocuments") and "multipart" not in self.headers.get("Content-Type", "").lower():
            return self.post_documents()   # JSON, text/plain (ohne CORS-Vorabfrage) oder Formular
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


PORTAL_WATCH = {"fails": 0, "warned": False, "keys": set(), "last_error": ""}
PORTAL_FAIL_LIMIT = 3


def portal_watch(ok, error="", keys=()):   # ok: True/False = Auftrag gelungen/gescheitert, None = nur Felder
    """2.1.0: Druckaufträge vom Portal beobachten. Mehrere Fehler in Folge oder neue, unbekannte Felder → Meldung in
    der Glocke (und Benachrichtigung über die Glocke hinaus nicht). Gespeichert werden nur Feldnamen und Fehlertext."""
    w = PORTAL_WATCH
    new = sorted(set(keys) - w["keys"])
    if new:
        w["keys"] |= set(new)
        log.warning("Befundportal schickt neue Felder: %s", ", ".join(new[:20]))
        NOTICES.add("Befundportal schickt Aufträge in neuer Form",
                    f"Neue Felder: {', '.join(new[:10])} – bitte einen Testdruck aus dem Portal prüfen", level="warn")
    if ok is None:   # nur Felder geprüft
        return
    if ok:
        if w["warned"]:
            NOTICES.add("Befundportal druckt wieder", "Aufträge kommen wieder an")
        w.update(fails=0, warned=False, last_error="")
        return
    w["fails"] += 1
    w["last_error"] = str(error)[:200]
    if w["fails"] >= PORTAL_FAIL_LIMIT and not w["warned"]:
        w["warned"] = True
        log.warning("Befundportal: %d Aufträge in Folge fehlgeschlagen (%s)", w["fails"], w["last_error"])
        NOTICES.add("Druckaufträge vom Befundportal schlagen fehl",
                    f"{w['fails']} in Folge – zuletzt: {w['last_error']}", link="log-card", level="bad")


PORTAL_PRINT_FUNCS = {"print", "printdocuments", "printdocument", "printsticker", "printstickers", "printlabel", "printlabels"}
PORTAL_DATA_KEYS = ("data", "content", "base64", "file", "image", "svg", "png", "pdf", "document")
PORTAL_ZPL_KEYS = ("zpl", "ZPL", "rawZpl", "zplData", "raw")
PORTAL_DOC_TYPES = {"document", "doc", "pdf", "a4", "report", "page", "befund", "letter", "dokument"}
PORTAL_KNOWN = {"type", "printer", "printerName", "data", "zpl", "mimeType", "jobName", "nbCopies", "twoSidedPrinting",
                "copies", "quantity", "count", "name", "title", "content", "base64", "file", "image", "svg", "png", "pdf",
                "document", "ZPL", "rawZpl", "zplData", "raw", "contentType", "mime", "format", "kind", "duplex", "printerType"}


def portal_normalize(d):
    """Andere Feldnamen auf das bekannte Format abbilden (data, zpl, mimeType, type, nbCopies, printer)."""
    d = dict(d)
    if not d.get("data"):
        for k in PORTAL_DATA_KEYS:
            if isinstance(d.get(k), str) and d[k].strip():
                d["data"] = d[k]
                break
    if not d.get("zpl"):
        for k in PORTAL_ZPL_KEYS[1:]:
            if isinstance(d.get(k), str) and "^XA" in d[k].upper():
                d["zpl"] = d[k]
                break
    if isinstance(d.get("data"), str) and "^XA" in d["data"][:200].upper() and not d.get("zpl"):
        d["zpl"], d["data"] = d["data"], None
    d["mimeType"] = d.get("mimeType") or d.get("contentType") or d.get("mime") or d.get("format") or ""
    if not d.get("type") and (d.get("kind") or d.get("printerType")):
        d["type"] = d.get("kind") or d.get("printerType")
    d["nbCopies"] = d.get("nbCopies") or d.get("copies") or d.get("quantity") or d.get("count") or 1
    d["printer"] = d.get("printer") or d.get("printerName") or None
    return d


def portal_documents(cfg, payload, client_ip=None, client_user=None):
    """2.0.5: Auftrag im Format {"function": "print", "documents": [{type, data, zpl, mimeType, jobName, nbCopies}]}
    (Befundportal, POST an die Grundadresse). Ohne Druckername: Etikettendrucker des Arbeitsplatzes bzw. Standard.
    Mitgeschickte ZPL wird direkt gedruckt, wenn der Drucker ZPL kann (printers.portal_image=true: immer das Bild).
    jobName enthält oft Patientendaten – wird weder gespeichert noch protokolliert."""
    if isinstance(payload, list):   # andere Portale: direkt eine Liste von Dokumenten
        payload = {"documents": payload}
    if not isinstance(payload, dict):
        raise ValueError("Auftrag muss ein JSON-Objekt sein")
    fn = re.sub(r"[^a-z]", "", str(payload.get("function") or payload.get("action") or "print").lower())
    if fn not in PORTAL_PRINT_FUNCS:
        raise ValueError(f"Funktion „{fn[:20]}“ wird nicht unterstützt (nur print)")
    docs = next((payload[k] for k in ("documents", "document", "docs", "items", "files", "labels", "stickers") if payload.get(k)), None)
    if docs is None and any(payload.get(k) for k in PORTAL_DATA_KEYS + PORTAL_ZPL_KEYS):
        docs = [payload]   # einzelnes Dokument ohne Liste
    if isinstance(docs, dict):
        docs = [docs]
    if not isinstance(docs, list) or not docs:
        raise ValueError("Keine Dokumente im Auftrag (documents)")
    unknown = sorted({k for d in docs if isinstance(d, dict) for k in d} - PORTAL_KNOWN)
    if unknown:   # nie ein Fehler – nur für den Mitschnitt/Log (Feldnamen, nie Inhalte)
        log.debug("Portal: unbekannte Felder ignoriert: %s", ", ".join(unknown[:20]))
        portal_watch(None, keys=[str(k)[:40] for k in unknown[:20]])   # 2.1.0: neue Form melden (nur Feldnamen)
    printer = payload.get("printer") or payload.get("printerName") or None
    image = cfg.getbool("printers", "portal_image")
    jobs = []
    for d in docs[:50]:
        if not isinstance(d, dict):
            continue
        d = portal_normalize(d)
        dtype = str(d.get("type") or "").lower()
        role = "document" if dtype in PORTAL_DOC_TYPES else "label"
        target = d.get("printer") or d.get("printerName") or printer
        zpl_ok = False
        if d.get("zpl") and not image:
            try:
                name = resolve_printer(cfg, target, "zpl", role, client_ip)[0]
                p = next((x for x in cfg.manual_printers() if x.get("name") == name), None)
                zpl_ok = bool(p) and p.get("language", "zpl") == "zpl"
            except PrintError:
                zpl_ok = False
        if zpl_ok and d.get("data") and p.get("label_fit") == "fixed" and label_fix(p):
            zpl_ok = False   # 2.0.9: festes Format – immer die Vorlage (Bild) nehmen und selbst setzen
        elif zpl_ok and d.get("data") and p.get("label_fit", "auto") != "off":
            try:   # 2.0.5: ZPL bleibt (scharfe Barcodes) und wird nötigenfalls nur verschoben; das Bild nur, wenn
                # die ZPL für eine andere Auflösung erzeugt wurde oder der Inhalt grösser ist als das Etikett
                svg = decode_value(d["data"])
                info = svg_label_info(svg) if detect_kind(svg) == "svg" else None
                chk = label_fit_check(p, info, str(d["zpl"]).encode("utf-8")) if info else None
                zinf = zpl_fit(p, str(d["zpl"]).encode("utf-8"))[1]
                need_img = bool(chk and chk.get("zpl_dpi")) or bool(zinf and zinf.get("toobig")) or _svg_too_big(p, svg)
                if need_img and p.get("label_fit", "auto") == "auto":
                    zpl_ok = False
                elif need_img:
                    note_label_warn(p, chk or zinf, "nur gewarnt")
                elif chk and not zinf:
                    note_label_warn(p, dict(chk, mismatch=False), "")
            except (ValueError, binascii.Error):
                pass
        if zpl_ok:
            data, kind = str(d["zpl"]).encode("utf-8"), "zpl"
        elif d.get("data"):
            data = decode_value(d["data"])
            mt = str(d.get("mimeType") or "").lower()
            kind = detect_kind(data) or ("svg" if "svg" in mt else "pdf" if "pdf" in mt else "png" if "png" in mt else None)
            if kind == "pdf" and role == "label":
                role = "document"   # PDF geht nie an den Zebra – immer an den Büro-/Dokumentdrucker
            if kind == "pdf" and target and any(x.get("name") == target and x.get("language", "zpl") == "zpl"
                                                for x in cfg.manual_printers()):
                raise PrintError(f"PDF-Dokumente werden nicht auf dem Etikettendrucker „{target}“ gedruckt – "
                                 "bitte im Portal einen Büro-/Dokumentdrucker wählen")
        elif d.get("zpl"):
            data, kind = str(d["zpl"]).encode("utf-8"), "zpl"
        else:
            raise ValueError("Dokument ohne Inhalt (data/zpl)")
        jobs.append(print_document(cfg, data, kind=kind, printer=target, copies=d.get("nbCopies") or d.get("copies") or 1,
                                   title="Befundportal", role=role, client_ip=client_ip, client_user=client_user))
    if not jobs:
        raise ValueError("Keine druckbaren Dokumente im Auftrag")
    return jobs



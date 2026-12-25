import logging
import inspect
import re
import struct
import subprocess
"""Unit-Tests für LinPrint (ohne Hardware):  python3 -m unittest discover -s tests"""
import base64
import hashlib
import importlib.util
import io
import json
import shutil
import os
import socket
import sys
import tarfile
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("linprint", os.path.join(HERE, "..", "linprint.py"))
lp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lp)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Sink:
    """Minimaler Drucker: nimmt Daten auf Port an."""

    def __init__(self, port):
        self.data = []
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", port))
        self.srv.listen()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            buf = b""
            c.settimeout(1)
            try:
                while True:
                    b = c.recv(65536)
                    if not b:
                        break
                    buf += b
            except socket.timeout:
                pass
            c.close()
            if buf:
                self.data.append(buf)

    def close(self):
        self.srv.close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, "config"))
        with open(os.path.join(self.tmp.name, "config", "printer.conf"), "w") as f:
            f.write("[]")
        self.cfg = lp.Config(self.tmp.name)
        self.cfg.set("network", "network_timeout", "1")
        self.cfg.save()
        lp.JOBS.clear()
        lp.STATS.__init__()

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, name, port):
        lst = self.cfg.manual_printers()
        lst.append({"name": name, "conn": "network", "ip": "127.0.0.1", "port": str(port), "language": "passthrough",
                    "dpi": 203})
        self.cfg.save_manual_printers(lst)


class StationTests(Base):
    def test_longest_prefix_wins(self):
        self.add("A", 1)
        self.add("B", 2)
        lp.save_station(self.cfg, "Netz", "10.0.0.0/24", label="A")
        lp.save_station(self.cfg, "Empfang", "10.0.0.23", label="B")
        self.assertEqual(lp.match_station(self.cfg, "10.0.0.23")["name"], "Empfang")
        self.assertEqual(lp.match_station(self.cfg, "10.0.0.99")["name"], "Netz")
        self.assertEqual(lp.match_station(self.cfg, "::ffff:10.0.0.23")["name"], "Empfang")
        self.assertIsNone(lp.match_station(self.cfg, "10.0.1.1"))

    def test_routing(self):
        self.add("A", 1)
        self.add("B", 2)
        self.cfg.set("printers", "label", "A")
        lp.save_station(self.cfg, "Labor", "10.0.0.5", label="B")
        r = lambda req, ip: lp.resolve_printer(self.cfg, req, "zpl", "label", ip)[0]
        self.assertEqual(r(None, "10.0.0.5"), "B")          # Arbeitsplatz
        self.assertEqual(r(None, "10.0.0.6"), "A")          # Standard
        self.assertEqual(r("A", "10.0.0.5"), "A")           # angefragter Drucker gewinnt
        self.assertEqual(r("Unbekannt", "10.0.0.5"), "B")   # unbekannt → Arbeitsplatz
        lp.save_station(self.cfg, "Labor", "10.0.0.5", label="B", override=True)
        self.assertEqual(r("A", "10.0.0.5"), "B")           # immer
        self.cfg.set("printers", "unknown_fallback", "false")
        with self.assertRaises(lp.PrintError):
            r("Unbekannt", "10.0.0.7")

    def test_validation(self):
        with self.assertRaises(ValueError):
            lp.save_station(self.cfg, "X", "10.0.0.1", label="fehlt")
        with self.assertRaises(ValueError):
            lp.save_station(self.cfg, "X", "10.0.0.1; rm -rf /", label="")


class QueueTests(Base):
    def test_queue_and_retry_in_order(self):
        port = free_port()
        self.add("Z", port)
        q = lp.PrintQueue()
        q.active = True
        old = lp.QUEUE
        lp.QUEUE = q
        self.cfg.set("queue", "enabled", "true")  # Nachdrucken ist ab 2.0.2 standardmässig aus
        try:
            j1 = lp.print_document(self.cfg, b"^XA^FDeins^XZ", printer="Z")
            j2 = lp.print_document(self.cfg, b"^XA^FDzwei^XZ", printer="Z")
            self.assertEqual((j1["status"], j2["status"]), ("queued", "queued"))
            self.assertEqual(len(q), 2)
            sink = Sink(port)
            stop = threading.Event()
            self.cfg.set("queue", "retry_seconds", "3")
            q.retry()
            t = threading.Thread(target=q.run, args=(self.cfg, stop), daemon=True)
            t.start()
            for _ in range(50):
                if len(sink.data) == 2:
                    break
                time.sleep(0.1)
            stop.set()
            t.join(5)       # 2.1.3: der Zähler wird erst nach dem Status erhöht – sonst selten 1 statt 2
            sink.close()
            self.assertEqual([b"eins" in d for d in sink.data], [True, False])
            self.assertEqual((j1["status"], j2["status"]), ("ok", "ok"))
            self.assertEqual(len(q), 0)
            self.assertEqual(lp.STATS.today_total(), 2)
        finally:
            lp.QUEUE = old

    def test_expired(self):
        self.add("Z", free_port())
        q = lp.PrintQueue()
        job = {"id": "x", "printer": "Z"}
        q.add(self.cfg, job, b"data", "raw", 1, None, error="weg")
        q.items[0]["created"] -= 31 * 60
        stop = threading.Event()
        threading.Timer(0.5, stop.set).start()
        q.wake.set()
        q.run(self.cfg, stop)
        self.assertEqual(job["status"], "expired")
        self.assertIsNone(q.items[0]["data"] if q.items else None)

    def test_without_queue_raises(self):
        self.add("Z", free_port())
        with self.assertRaises(lp.PrintError):
            lp.print_document(self.cfg, b"x", kind="raw", printer="Z")  # Worker nicht aktiv


class BackupTests(Base):
    def test_roundtrip(self):
        lp.save_stations(self.cfg, [{"name": "E", "match": "10.0.0.1", "label": "", "document": "", "override": False}])
        data, name = lp.make_backup(self.cfg)
        self.assertTrue(name.endswith(".tar.gz"))
        os.remove(lp.stations_path(self.cfg))
        manifest, restored = lp.restore_backup(self.cfg, data)
        self.assertIn("config/stations.json", restored)
        self.assertEqual(lp.load_stations(self.cfg)[0]["name"], "E")

    def test_encrypted(self):
        if not lp.shutil.which("openssl"):
            self.skipTest("openssl fehlt")
        data, name = lp.make_backup(self.cfg, "geheim")
        self.assertTrue(data.startswith(b"Salted__"))
        with self.assertRaises(lp.PrintError):
            lp.restore_backup(self.cfg, data, "falsch")
        lp.restore_backup(self.cfg, data, "geheim")

    def test_rejects_foreign_paths(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for n in ("manifest.json", "../evil"):
                ti = tarfile.TarInfo(n)
                ti.size = 2
                t.addfile(ti, io.BytesIO(b"{}"))
        with self.assertRaises(lp.PrintError):
            lp.restore_backup(self.cfg, buf.getvalue())


class UpdateTests(Base):
    def test_update_flow(self):
        new_src = read(lp.SCRIPT_PATH).replace(f'VERSION = "{lp.VERSION}"', 'VERSION = "99.0.0"', 1)
        blob = new_src.encode()
        target = os.path.join(self.tmp.name, "linprint.py")
        with open(target, "w") as f:
            f.write("# alt\n")
        release = {"tag_name": "v99.0.0", "body": "Neu", "html_url": "x",
                   "assets": [{"name": "linprint.py", "browser_download_url": "u1"},
                              {"name": "linprint.py.sha256", "browser_download_url": "u2"}]}
        files = {"u1": blob, "u2": (hashlib.sha256(blob).hexdigest() + "  linprint.py\n").encode()}

        def fake_get(url, limit=0, accept=""):
            return json.dumps(release).encode() if "api.github.com" in url else files[url]
        old = lp._http_get
        lp._http_get = fake_get
        try:
            self.cfg.set("update", "repo", "LinPrint/LinPrint")
            self.assertTrue(lp.check_update(self.cfg)["available"])
            self.assertEqual(lp.apply_update(self.cfg), "99.0.0")
            self.assertIn('VERSION = "99.0.0"', read(target))
            self.assertEqual(read(target + ".bak"), "# alt\n")
            files["u2"] = b"0" * 64
            with self.assertRaises(lp.PrintError):
                lp.apply_update(self.cfg)
        finally:
            lp._http_get = old

    def test_version_compare(self):
        self.assertGreater(lp._vtuple("1.10.0"), lp._vtuple("1.9.3"))
        self.assertEqual(lp._vtuple("v1.4.0"), lp._vtuple("1.4.0"))
        # 2.0.3: Vorabversionen (-rc) sind älter als die finale Version
        self.assertLess(lp._vtuple("2.0.3-rc1"), lp._vtuple("2.0.3-rc2"))
        self.assertLess(lp._vtuple("2.0.3-rc2"), lp._vtuple("2.0.3"))
        self.assertLess(lp._vtuple("2.0.2"), lp._vtuple("2.0.3-rc1"))
        self.assertGreater(lp._vtuple("2.0.4"), lp._vtuple("2.0.3"))


class StatsTests(Base):
    def test_summary(self):
        lp.STATS.add("Z", 3)
        lp.STATS.add("Z", 2)
        s = lp.STATS.summary(["Z", "Leer"])
        z = [p for p in s["printers"] if p["name"] == "Z"][0]
        self.assertEqual((z["today"], z["total"], z["series"][-1]), (5, 5, 5))
        self.assertEqual(lp._cm("1489 INCHES, 3784 CENTIMETERS"), 3784)


class V15Tests(Base):
    def test_allowlist(self):
        self.assertTrue(lp.api_allowed(self.cfg, "10.0.0.5"))            # leer = alle
        self.cfg.set("security", "api_allow", lp.validate_allowlist("10.0.0.0/24 192.168.5.7"))
        self.assertTrue(lp.api_allowed(self.cfg, "10.0.0.5"))
        self.assertTrue(lp.api_allowed(self.cfg, "::ffff:192.168.5.7"))
        self.assertTrue(lp.api_allowed(self.cfg, "127.0.0.1"))           # lokal immer
        self.assertFalse(lp.api_allowed(self.cfg, "10.0.1.5"))
        with self.assertRaises(ValueError):
            lp.validate_allowlist("10.0.0.0/24; rm -rf /")

    def test_reprint_store_expires_and_can_be_disabled(self):
        st = lp.ReprintStore()
        job = {"id": "a", "printer": "Z"}
        st.put(self.cfg, job, b"data", "raw", 1, None)
        self.assertIsNotNone(st.get("a"))
        st.items["a"]["until"] = time.time() - 1
        self.assertIsNone(st.get("a"))
        self.cfg.set("jobs", "reprint_minutes", "0")
        st.put(self.cfg, {"id": "b", "printer": "Z"}, b"x", "raw", 1, None)
        self.assertIsNone(st.get("b"))

    def test_reprint_and_status_warning(self):
        port = free_port()
        self.add("Z", port)
        sink = Sink(port)
        try:
            job = lp.print_document(self.cfg, b"^XA^FDx^XZ", kind="raw", printer="Z")
            again = lp.reprint_job(self.cfg, job["id"])
            self.assertEqual(again["status"], "ok")
            for _ in range(30):
                if len(sink.data) == 2:
                    break
                time.sleep(0.1)
            self.assertEqual(len(sink.data), 2)
        finally:
            sink.close()

    def test_png_preview(self):
        png = lp.bitmap_to_png(16, 2, bytes([0xFF, 0x00, 0x00, 0xFF]))
        self.assertTrue(png.startswith(b"\x89PNG"))
        if lp.shutil.which("pdftoppm"):
            pages = lp.preview_pages(lp.make_test_pdf(["Test"], size=(158, 90)), "pdf", 203)
            self.assertEqual((pages[0][0], pages[0][1]), (446, 254))   # 55.8 × 31.8 mm bei 203 dpi
        with self.assertRaises(lp.PrintError):
            lp.preview_pages(b"^XA^XZ", "zpl")

    def test_alerts_after_minutes(self):
        sent = []
        a = lp.Alerts()
        a.safe_send = lambda cfg, t, x: sent.append(t)
        self.cfg.set("alerts", "webhook_url", "http://127.0.0.1:1/x")
        self.cfg.set("alerts", "after_minutes", "10")
        down = [{"name": "Z", "status": "Unreachable", "status_text": "Nicht erreichbar"}]
        a.check(self.cfg, down)
        self.assertEqual(sent, [])
        a.since["Z"] = (time.time() - 601, "Nicht erreichbar")
        a.check(self.cfg, down)
        a.check(self.cfg, down)                      # nur einmal melden
        a.check(self.cfg, [{"name": "Z", "status": "Available"}])
        self.assertEqual(sent, ["Störung: Z", "Wieder bereit: Z"])

    def test_health(self):
        lp.STATUS_CACHE.update(time=time.time(), printers=[{"name": "Z", "status": "Available"}])
        self.assertEqual(lp.health(self.cfg)["status"], "ok")
        lp.STATUS_CACHE.update(printers=[{"name": "Z", "status": "Unreachable"}])
        self.assertEqual(lp.health(self.cfg)["status"], "degraded")
        lp.STATUS_CACHE.update(time=0, printers=[])


class V16Tests(Base):
    def test_i18n_files_complete(self):
        import re as _re
        root = os.path.join(HERE, "..", "config", "i18n")
        ph = lambda x: sorted(_re.findall(r"\{\d\}", x))
        for lang in ("en", "fr", "it"):
            with open(os.path.join(root, f"{lang}.json"), encoding="utf-8") as f:
                strings = json.load(f)["strings"]
            self.assertGreater(len(strings), 300, lang)
            for de, txt in strings.items():
                self.assertTrue(txt.strip(), f"{lang}: leer für {de!r}")
                self.assertEqual(ph(de), ph(txt), f"{lang}: Platzhalter in {de!r}")

    def test_translate(self):
        cfg = lp.Config(os.path.join(HERE, ".."))
        self.assertEqual(lp.tr(cfg, "fr", "Benutzername"), "Nom d'utilisateur")
        self.assertEqual(lp.tr(cfg, "it", "Zu viele Fehlversuche – bitte 60 Sekunden warten."),
                         "Troppi tentativi falliti – attendere 60 secondi.")
        self.assertEqual(lp.tr(cfg, "de", "Benutzername"), "Benutzername")
        self.assertEqual(lp.tr(cfg, "xx", "Benutzername"), "Benutzername")
        self.assertEqual(lp.tr(cfg, "en", "unbekannter Text"), "unbekannter Text")

    def test_sd_protect_moves_logs_to_ram(self):
        self.assertTrue(self.cfg.log_file.startswith(self.tmp.name))
        self.cfg.set("system", "sd_protect", "true")
        self.assertEqual(self.cfg.log_dir, lp.RAM_LOG_DIR)
        self.assertIn("RuntimeDirectory=linprint", lp.unit_text(self.cfg))

    def test_storage_detection(self):
        orig = lp.subprocess.run
        try:
            for dev, want in (("/dev/mmcblk0p2", "sd"), ("/dev/sda2", "ssd"), ("/dev/nvme0n1p2", "ssd"), ("overlay", "")):
                lp.subprocess.run = lambda *a, **k: type("R", (), {"stdout": dev + "\n"})()
                self.assertEqual(lp.root_storage(), want, dev)
        finally:
            lp.subprocess.run = orig

    def test_python38_syntax(self):
        import ast
        ast.parse(read(lp.SCRIPT_PATH), feature_version=(3, 8))


class AuditTests(Base):
    def test_log_and_filter(self):
        lp.log_audit(self.cfg, "admin", "ADMIN", "SETTINGS_CHANGED", {"path": "/ui/api/alerts", "smtp_password": "geheim",
                                                                     "data": "JVBERi0", "after_minutes": "10"})
        lp.log_audit(self.cfg, "admin", "ADMIN", "USER_UPDATED", {"current": "alt", "password": "neu"}, "ERROR")
        rows = lp.read_audit(self.cfg)
        self.assertEqual([r["action"] for r in rows], ["USER_UPDATED", "SETTINGS_CHANGED"])
        self.assertEqual(rows[0]["status"], "ERROR")
        self.assertNotIn("geheim", json.dumps(rows))
        self.assertNotIn("JVBERi0", json.dumps(rows))
        self.assertNotIn('"neu"', json.dumps(rows))
        self.assertEqual(rows[1]["details"]["after_minutes"], "10")
        self.assertEqual(lp.read_audit(self.cfg, "PRINT"), [])

    def test_print_jobs_are_audited(self):
        port = free_port()
        self.add("Z", port)
        sink = Sink(port)
        try:
            lp.print_document(self.cfg, b"^XA^FDPatient Muster^XZ", kind="raw", printer="Z", user="tester")
        finally:
            sink.close()
        with self.assertRaises(lp.PrintError):
            lp.print_document(self.cfg, b"", printer="Z")
        rows = lp.read_audit(self.cfg, "PRINT")
        self.assertEqual([r["status"] for r in rows], ["ERROR", "SUCCESS"])
        self.assertEqual(rows[1]["username"], "tester")
        self.assertEqual(rows[1]["details"]["printer"], "Z")
        self.assertNotIn("Muster", json.dumps(rows))  # nie Druckinhalte



class VersionPickTests(Base):
    """Weboberfläche: bestimmte Version installieren (nicht nur die neueste)."""

    def test_update_job_with_release(self):
        calls = []
        real_install, real_restart = lp.install_release, lp.restart_self_later
        lp.install_release = lambda cfg, rel, progress=False, report=None, **kw: (calls.append(rel["tag"]), report and report(50, "x"), rel["tag"])[2]
        lp.restart_self_later = lambda delay=1.5: False
        try:
            self.assertTrue(lp.start_update_job(self.cfg, "admin", {"tag": "1.9.0", "url": "u", "sha_url": ""}))
            for _ in range(50):
                if not lp.UPDATE_PROG["running"]:
                    break
                time.sleep(0.05)
            self.assertEqual(calls, ["1.9.0"])
            self.assertEqual(lp.UPDATE_PROG["version"], "1.9.0")
            self.assertEqual(lp.UPDATE_PROG["pct"], 100)
            self.assertFalse(lp.UPDATE_PROG["error"])
        finally:
            lp.install_release, lp.restart_self_later = real_install, real_restart


class BuiltinI18nTests(Base):
    """Nach einem Update fehlen neue Texte in den alten Sprachdateien – die eingebauten Übersetzungen springen ein."""

    def test_builtin_fallback(self):
        d = os.path.join(self.cfg.config_dir, "i18n")
        os.makedirs(d, exist_ok=True)
        for l in ("fr", "it", "en"):
            try:
                os.remove(os.path.join(d, f"{l}.json"))
            except OSError:
                pass
        lp._I18N.clear()
        self.assertEqual(lp.tr(self.cfg, "fr", "Angemeldet bleiben"), "Rester connecté")
        with open(os.path.join(d, "it.json"), "w", encoding="utf-8") as f:
            json.dump({"language": "it", "strings": {"Speichern": "Salva (alt)"}}, f)
        lp._I18N.clear()
        self.assertEqual(lp.tr(self.cfg, "it", "Speichern"), "Salva (alt)")          # Datei hat Vorrang
        self.assertEqual(lp.tr(self.cfg, "it", "Angemeldet bleiben"), "Resta connesso")  # fehlt → eingebaut


class IdleLogoutTests(Base):
    """Abmeldung nach Inaktivität: nur echte Bedienung zählt, Auto-Aktualisierung nicht."""

    def test_idle_logout(self):
        lp.set_account(self.cfg, "admin", "geheim123")
        self.cfg.set("security", "idle_minutes", "15")
        tok = lp.make_session(self.cfg, "admin")
        now = [1_000_000.0]
        real = lp.time.time
        lp.time.time = lambda: now[0]
        try:
            self.assertEqual(lp.check_session(self.cfg, tok, touch=True), "admin")
            now[0] += 10 * 60
            self.assertEqual(lp.check_session(self.cfg, tok), "admin")      # Polling: zählt nicht
            self.assertEqual(lp.session_idle_left(self.cfg, tok), 5 * 60)
            now[0] += 6 * 60
            self.assertIsNone(lp.check_session(self.cfg, tok))              # 16 Min ohne Bedienung
            tok2 = lp.make_session(self.cfg, "admin")
            lp.check_session(self.cfg, tok2, touch=True)
            now[0] += 14 * 60
            lp.check_session(self.cfg, tok2, touch=True)                    # Klick verlängert
            now[0] += 14 * 60
            self.assertEqual(lp.check_session(self.cfg, tok2), "admin")
            self.cfg.set("security", "idle_minutes", "0")                   # aus
            now[0] += 3600
            self.assertEqual(lp.check_session(self.cfg, tok2), "admin")
            self.assertIsNone(lp.session_idle_left(self.cfg, tok2))
        finally:
            lp.time.time = real


class LoginLoopTests(Base):
    """Altes Cookie nach Neuinstallation darf keine Umleitungsschleife erzeugen."""

    def test_stale_cookie_no_loop(self):
        import http.client, threading
        lp.set_account(self.cfg, "admin", "geheim123")
        stale = lp.make_session(self.cfg, "admin")
        self.cfg.set("security", "session_secret", "neu-nach-installation")
        self.cfg.set("network", "https_enabled", "false")
        self.cfg.save()
        self.assertIsNone(lp.check_session(self.cfg, stale))
        h = type("W", (lp.WebHandler,), {"cfg": self.cfg})
        srv = lp.make_server("127.0.0.1", 0, h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def get(path):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
                c.request("GET", path, headers={"Cookie": f"linprint_session={stale}"})
                r = c.getresponse(); r.read(); c.close()
                return r
            self.assertEqual(get("/login").status, 200)
            r = get("/")
            self.assertIn(r.status, (302, 303))
            self.assertIn("Max-Age=0", r.getheader("Set-Cookie") or "")
        finally:
            srv.shutdown(); srv.server_close()


class StatusPageTests(Base):
    """1.8: Statusseite ohne Login, Ampel, Logo."""

    def _srv(self):
        import threading
        self.cfg.set("network", "https_enabled", "false"); self.cfg.save()
        h = type("W", (lp.WebHandler,), {"cfg": self.cfg})
        srv = lp.make_server("127.0.0.1", 0, h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        return srv.server_address[1]

    def _req(self, port, method, path, body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request(method, path, body=body, headers={"Content-Type": "application/json"} if body else {})
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, data

    def test_light(self):
        self.assertEqual(lp.printer_light({"status": "Available"})[0], "ok")
        self.assertEqual(lp.printer_light({"status": "Warning", "status_text": "Papier leer"})[:2], ("bad", "paper"))
        self.assertEqual(lp.printer_light({"status": "Unreachable"})[:2], ("bad", "offline"))
        self.assertEqual(lp.printer_light({"status": "Warning", "status_text": "Etwas Neues"})[0], "warn")

    def test_status_public_without_ips(self):
        self.add("Empfang", 9)  # Port 9: nicht erreichbar
        lp.STATUS_CACHE["time"] = 0
        port = self._srv()
        st, html_ = self._req(port, "GET", "/status")
        self.assertEqual(st, 200); self.assertIn(b"lamp3", html_)
        st, data = self._req(port, "GET", "/status/api")
        d = json.loads(data)
        self.assertEqual(st, 200); self.assertEqual(d["printers"][0]["light"], "bad")
        self.assertNotIn("127.0.0.1", data.decode())
        st, page = self._req(port, "GET", "/")  # 2.0.2: Startseite ohne Login = Statusseite
        self.assertEqual(st, 200); self.assertIn(b"lamp3", page); self.assertIn(b'href="/login"', page)
        self.assertEqual(self._req(port, "GET", "/ui/api/state")[0], 401)  # Rest bleibt geschützt
        self.cfg.set("general", "status_page", "false"); self.cfg.save()
        self.assertEqual(self._req(port, "GET", "/")[0], 303)
        self.assertEqual(self._req(port, "GET", "/status/api")[0], 404)

    def test_status_action_guard(self):
        self.add("Empfang", 9)
        self.cfg.set("general", "status_actions", "true"); self.cfg.save()  # ab 2.0.2 standardmässig aus
        port = self._srv()
        st1, _ = self._req(port, "POST", "/status/api/action", json.dumps({"name": "Nix", "action": "resume"}))
        st2, _ = self._req(port, "POST", "/status/api/action", json.dumps({"name": "Empfang", "action": "resume"}))
        self.assertEqual((st1, st2), (400, 429))
        self.cfg.set("general", "status_actions", "false"); self.cfg.save()
        self.assertEqual(self._req(port, "POST", "/status/api/action", json.dumps({"name": "Empfang", "action": "test"}))[0], 403)

    def test_logo(self):
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
        lp.save_logo(self.cfg, png)
        self.assertEqual(lp.logo_info(self.cfg)["type"], "image/png")
        self.assertIn('src="/logo?v=', lp.brand_html(self.cfg))
        with self.assertRaises(ValueError):
            lp.save_logo(self.cfg, b"<svg onload=alert(1)></svg>")
        with self.assertRaises(ValueError):
            lp.save_logo(self.cfg, b"GIF89a")
        lp.remove_logo(self.cfg)
        self.assertIsNone(lp.logo_info(self.cfg))
        self.assertIn("Lin<span>Print</span>", lp.brand_html(self.cfg))

class BannerTests(unittest.TestCase):
    def test_header_fits_terminal(self):
        import re as _re
        plain = lambda x: _re.sub(r"\x1b\[[0-9;]*m", "", x)
        for cols in (60, 72, 80, 100, 111, 140):
            lines = lp.header_lines(cols)
            widths = {len(plain(l)) for l in lines}
            self.assertLessEqual(max(widths), cols, cols)
            if cols >= 76:
                self.assertEqual(len(widths), 1, f"Rahmen ungleichmässig bei {cols}")
        self.assertIn(lp.HEADER_BARCODE, plain("".join(lp.header_lines(120))))
        self.assertNotIn(lp.HEADER_BARCODE, plain("".join(lp.header_lines(110))))

    def test_system_info(self):
        cfg = lp.Config(os.path.join(HERE, ".."))
        info = lp.system_info(cfg)
        for k in ("Gerät", "System", "CPU", "Netzwerk", "Uhrzeit"):
            self.assertIn(k, info)

    def test_banner_widths_consistent(self):
        for ch, rows in lp._GLYPHS.items():
            self.assertEqual(len({len(r) for r in rows}), 1, ch)


class SupportConsole18(unittest.TestCase):
    """Neu in 1.8: Endpunkt-Statistik, Browser, TLS, Updates/Downgrade, Netzwerk, Parser."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = lp.Config(self.tmp.name)
        lp.ensure_layout(self.cfg)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ua_info(self):
        self.assertEqual(lp.ua_info("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                                    "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.2903.70"), "Edge 131 · Windows")
        self.assertEqual(lp.ua_info("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"),
                         "Firefox 133 · Windows")
        self.assertEqual(lp.ua_info("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
                                    "Version/18.1 Safari/605.1.15"), "Safari 18 · macOS")
        self.assertEqual(lp.ua_info("curl/8.5.0"), "curl/8.5.0")
        self.assertEqual(lp.ua_info(""), "")

    def test_stats_per_endpoint(self):
        st = lp.Stats()
        edge = "Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36 Edg/131.0"
        st.add("Empfang", 3, client={"ip": "192.168.1.23", "agent": edge, "user": "mpa1", "origin": "https://portal.example"})
        st.add("Labor", 2, client={"ip": "192.168.1.23", "agent": edge})
        st.add("Labor", 5, client={"ip": "192.168.1.40", "agent": "curl/8.5.0"})
        st.add("Labor", 1, client={"source": "cli"})
        rows = st.clients_summary(days=30)
        self.assertEqual([r["key"] for r in rows], ["192.168.1.23", "192.168.1.40", "(cli)"])
        a = rows[0]
        self.assertEqual((a["today"], a["total"], a["labels_period"]), (5, 5, 5))
        self.assertEqual(a["printers"], {"Empfang": 3, "Labor": 2})
        self.assertEqual((a["user"], a["origin"], a["browser"]), ("mpa1", "https://portal.example", "Edge 131 · Windows"))
        self.assertEqual(a["browsers"], {"Edge · Windows": 5})
        only = st.clients_summary(printer="Empfang", days=30)
        self.assertEqual([(r["key"], r["labels_period"]) for r in only], [("192.168.1.23", 3)])
        act = st.hours_summary(30)
        self.assertEqual(sum(act["hours"]), 11)
        self.assertEqual(sum(act["weekdays"]), 11)
        # Speichern und laden
        st.path = os.path.join(self.tmp.name, "stats.json")
        st.dirty = True
        st.flush()
        again = lp.Stats().load(self.cfg)
        self.assertEqual(again.clients_summary(days=30)[0]["total"], 5)

    def test_tls_tracking(self):
        lp.TLS_SEEN.clear()
        lp.note_tls("::ffff:192.168.1.50", False, error="[SSL: SSLV3_ALERT_CERTIFICATE_UNKNOWN] sslv3 alert certificate unknown")
        lp.note_tls("192.168.1.50", True, "Mozilla/5.0 (Windows NT 10.0; rv:133.0) Gecko/20100101 Firefox/133.0")
        lp.note_tls("192.168.1.51", False, error="[SSL: WRONG_VERSION_NUMBER] wrong version number")  # kein Zertifikatsproblem
        lp.note_tls("127.0.0.1", False, error="UNKNOWN_CA")  # eigene Tests
        c = lp.tls_clients()
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0]["ip"], c[0]["state"], c[0]["reason"]), ("192.168.1.50", "accepted_after_warning", "Zertifikat unbekannt"))
        lp.note_tls("192.168.1.50", False, error="TLSV1_ALERT_UNKNOWN_CA")
        self.assertEqual(lp.tls_clients()[0]["state"], "rejected")
        lp.TLS_SEEN.clear()

    def _src(self, version):
        return f'#!/usr/bin/env python3\nVERSION = "{version}"\nprint("ok")\n'.encode()

    def test_install_release_and_checks(self):
        target = os.path.join(self.tmp.name, "linprint.py")
        with open(target, "wb") as f:
            f.write(self._src("1.8.0"))
        files = {"u/1.7.0": self._src("1.7.0"), "u/sha": hashlib.sha256(self._src("1.7.0")).hexdigest().encode() + b"  linprint.py\n",
                 "u/bad": b"0" * 64}
        orig = lp._http_get
        lp._http_get = lambda url, limit=0, accept="": files[url]
        try:
            with self.assertRaises(lp.PrintError):  # Prüfsumme falsch
                lp.install_release(self.cfg, {"tag": "1.7.0", "url": "u/1.7.0", "sha_url": "u/bad"})
            with self.assertRaises(lp.PrintError):  # Version passt nicht zum Tag
                lp.install_release(self.cfg, {"tag": "1.6.0", "url": "u/1.7.0", "sha_url": ""})
            self.assertEqual(lp.install_release(self.cfg, {"tag": "1.7.0", "url": "u/1.7.0", "sha_url": "u/sha"}), "1.7.0")
        finally:
            lp._http_get = orig
        self.assertEqual(lp.file_version(target), "1.7.0")
        self.assertEqual(lp.file_version(target + ".bak"), "1.8.0")

    def test_fetch_releases(self):
        rel = lambda tag, asset=True, draft=False: {"tag_name": tag, "draft": draft, "published_at": "2026-12-01T10:00:00Z",
                                                     "assets": [{"name": "linprint.py", "browser_download_url": "x"}] if asset else []}
        data = json.dumps([rel("v1.7.0"), rel("v1.10.0"), rel("v1.9.0", asset=False), rel("v2.0.0", draft=True), rel("1.8.0")]).encode()
        orig = lp._http_get
        lp._http_get = lambda url, limit=0, accept="": data
        try:
            tags = [r["tag"] for r in lp.fetch_releases(self.cfg)]
        finally:
            lp._http_get = orig
        self.assertEqual(tags, ["1.10.0", "1.8.0", "1.7.0"])

    def test_network_helpers(self):
        self.assertEqual(str(lp.parse_ip_arg("192.168.1.50")), "192.168.1.50/24")
        self.assertEqual(str(lp.parse_ip_arg("10.0.0.5", "255.255.0.0")), "10.0.0.5/16")
        for bad in ("192.168.1.0/24", "300.1.1.1", "fe80::1/64"):
            with self.assertRaises(SystemExit):
                lp.parse_ip_arg(bad)
        self.assertEqual(lp._split_dns("192.168.1.1, 1.1.1.1"), ["192.168.1.1", "1.1.1.1"])
        conf = os.path.join(self.tmp.name, "dhcpcd.conf")
        with open(conf, "w") as f:
            f.write("hostname\nclientid\n")
        old = lp.DHCPCD_CONF
        lp.DHCPCD_CONF = conf
        try:
            lp._dhcpcd_write("eth0", {"ip_address": "192.168.1.50/24", "routers": "192.168.1.1"})
            rest, vals = lp._dhcpcd_block(lp._read(conf))
            self.assertEqual(vals, {"interface": "eth0", "ip_address": "192.168.1.50/24", "routers": "192.168.1.1"})
            self.assertIn("clientid", rest)
            lp._dhcpcd_write("eth0", {})  # zurück auf DHCP: Block entfernt
            self.assertNotIn("LinPrint", lp._read(conf))
            self.assertIn("clientid", lp._read(conf))
        finally:
            lp.DHCPCD_CONF = old

    def test_status_check_exit_codes(self):
        self.assertEqual(lp.status_check(None)[0], 2)
        ok = {"version": "2.0.0", "queue": 0, "today": 3, "printers": [{"name": "Empfang", "status": "Available"}]}
        self.assertEqual(lp.status_check(ok)[0], 0)
        bad = dict(ok, printers=[{"name": "Empfang", "status": "Warning", "status_text": "Papier leer"}])
        code, text = lp.status_check(bad)
        self.assertEqual(code, 1); self.assertIn("Papier leer", text)
        self.assertEqual(lp.status_check(dict(ok, printers=[]))[0], 1)

    def test_parser_new_commands(self):
        ap, sub = lp.build_parser()
        a = ap.parse_args(["net", "set", "ip", "192.168.1.50/24", "--gateway", "192.168.1.1"])
        self.assertEqual((a.action, a.values, a.gateway, a.timeout), ("set", ["ip", "192.168.1.50/24"], "192.168.1.1", 120))
        self.assertEqual(ap.parse_args(["cert"]).action, None)
        self.assertEqual(ap.parse_args(["test", "api"]).what, "api")
        self.assertEqual(ap.parse_args(["test", "--printer", "X", "--type", "zpl"]).what, "print")
        a = ap.parse_args(["show", "printer", "Empfang"])
        self.assertEqual((a.what, a.rest), ("printer", ["Empfang"]))
        self.assertEqual(ap.parse_args(["update", "--version", "1.7.0"]).version, "1.7.0")
        self.assertIsNone(ap.parse_args(["uninstall"]).purge)
        self.assertFalse(ap.parse_args(["uninstall", "--keep-data"]).purge)
        for cmd in (["ifconfig"], ["ipconfig"], ["port", "set", "web-https", "8443"], ["ping", "Empfang"], ["last", "-n", "5"],
                    ["top", "--days", "7"], ["most"], ["printer", "info", "Empfang"], ["rollback"], ["downgrade", "1.7.0"]):
            ap.parse_args(cmd)

    def test_check_url_local(self):
        import http.server
        srv = http.server.HTTPServer(("127.0.0.1", 0), type("H", (http.server.BaseHTTPRequestHandler,), {
            "do_GET": lambda self: (self.send_response(204), self.end_headers()), "log_message": lambda *a: None}))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            res = lp.check_url(f"http://127.0.0.1:{srv.server_address[1]}/")
        finally:
            srv.shutdown()
        self.assertEqual([r[1] for r in res], ["DNS", "Verbindung", "HTTP"])
        self.assertTrue(all(r[0] == "ok" for r in res), res)
        self.assertEqual(lp.check_url("http://127.0.0.1:1/")[-1][0], "error")

    def test_cert_missing_names(self):
        if not lp.shutil.which("openssl"):
            self.skipTest("openssl fehlt")
        lp.generate_cert(self.cfg, days=30)
        self.assertEqual(lp.cert_missing_names(self.cfg), [])
        d = lp.cert_details(self.cfg.cert_file)
        self.assertTrue(d["self_signed"])
        self.assertEqual(len(d["fingerprint"].split(":")), 32)

    def test_single_printer_defaults(self):
        self.assertIsNone(lp.sole_printer(self.cfg))
        lp.add_raw_printer(self.cfg, "Empfang", "network", "127.0.0.1", "1", dpi="203")
        self.assertEqual(lp.sole_printer(self.cfg), "Empfang")
        self.assertEqual(self.cfg.get("printers", "label"), "Empfang")  # erster Drucker wird automatisch Standard
        lp.add_raw_printer(self.cfg, "Labor", "network", "127.0.0.1", "2", dpi="203")
        self.assertIsNone(lp.sole_printer(self.cfg))
        self.assertEqual(self.cfg.get("printers", "label"), "Empfang")  # bleibt beim ersten


class V20Tests(Base):
    """2.0: Headless-Modus, Praxis-Stammdaten, Debian-Paket."""

    def test_web_mode_ports(self):
        self.assertEqual(lp.web_mode(self.cfg), "on")
        self.assertEqual(sorted(lp.configured_ports(self.cfg)), [33598, 33599, 33600, 33601])
        self.cfg.set("network", "web_mode", "off")
        self.assertEqual(sorted(lp.configured_ports(self.cfg)), [33598, 33599])  # Druck-API bleibt offen
        self.cfg.set("network", "web_mode", "status")
        self.assertIn(33601, lp.configured_ports(self.cfg))
        self.cfg.set("network", "web_mode", "quatsch")
        self.assertEqual(lp.web_mode(self.cfg), "on")

    def test_status_only_handler(self):
        import http.client
        self.cfg.set("network", "https_enabled", "false"); self.cfg.save()
        h = type("S", (lp.WebHandler,), {"cfg": self.cfg, "status_only": True})
        srv = lp.make_server("127.0.0.1", 0, h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        port = srv.server_address[1]

        def req(method, path):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c.request(method, path, body=b"{}" if method == "POST" else None,
                      headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
            r = c.getresponse(); r.read(); c.close()
            return r.status, r.getheader("Location")
        self.assertEqual(req("GET", "/status")[0], 200)
        self.assertEqual(req("GET", "/"), (303, "/status"))
        self.assertEqual(req("GET", "/login")[0], 404)
        self.assertEqual(req("POST", "/login")[0], 404)
        self.assertEqual(req("POST", "/ui/api/security")[0], 404)

    def test_praxis_roundtrip_and_validation(self):
        d = lp.save_praxis(self.cfg, {"name": "Praxis am See", "phone": "044 123 45 67", "email": "info@praxis.ch",
                                      "doctors": [{"name": "Dr. A", "zsr": "a 123.456", "gln": "7601 000 000 001"}]})
        self.assertEqual(self.cfg.get("general", "site_name"), "Praxis am See")  # Name = Statusseite
        again = lp.load_praxis(lp.Config(self.tmp.name))
        self.assertEqual(again["phone"], "044 123 45 67")
        self.assertEqual(again["doctors"][0]["zsr"], "A123456")
        self.assertEqual(again["doctors"][0]["gln"], "7601000000001")
        self.assertEqual(d["doctors"], again["doctors"])
        for bad in ({"email": "kein-mail"}, {"doctors": [{"name": "X", "gln": "123"}]},
                    {"doctors": [{"name": "X", "zsr": "12345"}]}, {"doctors": [{"specialty": "ohne Name"}]}):
            with self.assertRaises(ValueError):
                lp.save_praxis(self.cfg, bad)
        self.assertIn("config/praxis.json", lp.BACKUP_FILES)

    def test_deb_assets(self):
        a = lp._deb_assets({"linprint.py": "u1", "linprint_2.0.0_all.deb": "u2", "linprint_2.0.0_all.deb.sha256": "u3"})
        self.assertEqual(a, {"deb_url": "u2", "deb_sha_url": "u3"})
        self.assertEqual(lp._deb_assets({"linprint.py": "u1"})["deb_url"], "")

    def test_parser_new_commands(self):
        ap, _ = lp.build_parser()
        self.assertEqual(ap.parse_args(["web", "off", "--keep-status"]).keep_status, True)
        a = ap.parse_args(["praxis", "arzt", "add", "Dr.", "Muster", "--gln", "7601000000001"])
        self.assertEqual((a.action, a.values, a.gln), ("arzt", ["add", "Dr.", "Muster"], "7601000000001"))
        self.assertEqual(ap.parse_args(["preview", "x.pdf", "--dpi", "300"]).dpi, 300)
        self.assertEqual(ap.parse_args(["pkg", "configure", "1.9.1"]).old, "1.9.1")


class V202Tests(Base):
    """2.0.2: Migration, Funktionen-Schalter, Meldungen, Konsole, Info."""

    def test_migration_keeps_old_behaviour(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, "linprint.ini"), "w") as f:
            f.write("[general]\nsite_name = Alt\n[queue]\nenabled = true\n")
        c = lp.Config(d)
        self.assertEqual(c.get("general", "ui_theme"), "auto")          # alte Installation: bisherige Farbe
        self.assertEqual(c.get("general", "status_actions"), "true")    # bisheriges Verhalten
        self.assertEqual(c.get("queue", "enabled"), "false")            # bewusst umgestellt
        self.assertTrue(c.migrated)
        c.save(); c2 = lp.Config(d)
        self.assertEqual(c2.migrated, [])                                # nur einmal
        n = lp.Config(tempfile.mkdtemp())                                # Neuinstallation
        self.assertEqual((n.get("general", "ui_theme"), n.get("queue", "enabled")), ("gray", "false"))

    def test_features_apply(self):
        self.assertFalse(lp.feature_on(self.cfg, "retry"))
        r = lp.apply_features(self.cfg, {"retry": True, "reprint": False})
        self.assertEqual({a["key"] for a in r}, {"retry", "reprint"})
        self.assertTrue(self.cfg.getbool("queue", "enabled")); self.assertEqual(self.cfg.get("jobs", "reprint_minutes"), "0")
        self.assertEqual(lp.apply_features(self.cfg, {"retry": True}), [])
        with self.assertRaises(ValueError):
            lp.apply_features(self.cfg, {"gibtsnicht": True})

    def test_status_cfg_validation(self):
        with self.assertRaises(ValueError):
            lp.save_status_cfg(self.cfg, {"remote_url": "http://unsicher"})
        lp.save_status_cfg(self.cfg, {"support_phone": "044 123\x0045 67", "remote_url": "https://x.example"})
        h = lp.support_html(self.cfg)
        self.assertIn('href="tel:0441234567"', h); self.assertIn("https://x.example", h)

    def test_notices_dismiss_and_return(self):
        n = lp.Notices()
        bad = [{"name": "Empfang", "light": "bad", "status_text": "Nicht erreichbar", "type": "network", "hint": ""}]
        ids = lambda ps: [x["id"] for x in n.current(self.cfg, ps) if x["id"].startswith("printer:")]
        self.assertEqual(ids(bad), ["printer:Empfang"])
        n.dismiss("printer:Empfang")                                     # 2.0.4: Störungen lassen sich nicht wegklicken
        self.assertEqual(ids(bad), ["printer:Empfang"])
        n.add("Info", "Text"); self.assertEqual(n.current(self.cfg, [])[-1]["level"], "info")
        n.dismiss("", everything=True)                                   # „Infos löschen“: Infos weg, Störung bleibt
        self.assertEqual([x for x in n.current(self.cfg, []) if x["level"] == "info"], [])
        self.assertEqual(ids(bad), ["printer:Empfang"])
        cur = n.current(self.cfg, bad)[0]
        self.assertTrue(cur["sticky"]); self.assertEqual(cur["printer"], "Empfang")

    def test_console_rejects_other_commands_and_cancels(self):
        c = lp.Console(); c.open("tok", "admin", "127.0.0.1")
        with self.assertRaises(ValueError):
            c.run(self.cfg, "tok", "admin", "127.0.0.1", "rm -rf /")
        with self.assertRaises(PermissionError):
            c.run(self.cfg, "fremd", "admin", "127.0.0.1", "status")
        old = lp.CONSOLE_ALLOWED
        lp.CONSOLE_ALLOWED = old | {"sleepy"}
        try:
            import subprocess as sp
            orig = sp.Popen
            lp.subprocess.Popen = lambda *a, **k: orig(["sleep", "30"], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.STDOUT, start_new_session=True)
            try:
                j = c.run(self.cfg, "tok", "admin", "127.0.0.1", "sleepy")["job"]
            finally:
                lp.subprocess.Popen = orig
            t0 = time.time(); c._kill(j)
            for _ in range(50):
                if c.jobs[j]["done"]:
                    break
                time.sleep(0.1)
            self.assertTrue(c.jobs[j]["done"]); self.assertLess(time.time() - t0, 6)
        finally:
            lp.CONSOLE_ALLOWED = old

    def test_console_disabled_403(self):
        self.cfg.set("security", "web_console", "false"); self.cfg.set("security", "web_login", "false")
        self.cfg.set("network", "https_enabled", "false"); self.cfg.save()
        import threading, http.client
        h = type("W", (lp.WebHandler,), {"cfg": self.cfg})
        srv = lp.make_server("127.0.0.1", 0, h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        c.request("POST", "/ui/api/console/run", body="{}", headers={"Content-Type": "application/json",
                  "Origin": f"http://127.0.0.1:{srv.server_address[1]}"})
        self.assertEqual(c.getresponse().status, 403)

    def test_info_and_feature_parser(self):
        d = lp.device_info(self.cfg)
        self.assertEqual(d["version"], lp.VERSION); self.assertEqual(d["author"], "Adrian Meier")
        self.assertIn("LinPrint", lp.info_text(self.cfg))
        ap, _ = lp.build_parser()
        a = ap.parse_args(["feature", "retry", "on", "--yes"])
        self.assertEqual((a.name, a.state, a.yes), ("retry", "on", True))



class V202UpdateTests(Base):
    """2.0.2: Sicherung vor Update, Verlauf von → nach, Selbsttest/Rollback, Wächter, Hinweis-Schalter."""

    def _prog(self, version):
        path = os.path.join(self.cfg.root, "linprint.py")
        with open(path, "w") as f:
            f.write(f'VERSION = "{version}"\n')
        return path

    def test_backup_keeps_three(self):
        self._prog("2.0.1")
        for i in range(5):
            lp.update_backup(self.cfg, "2.0.1", f"2.0.{i}")
        b = lp.list_update_backups(self.cfg)
        self.assertEqual(len(b), 3)
        import tarfile
        with tarfile.open(os.path.join(lp.backups_dir(self.cfg), b[0]["name"])) as t:
            names = t.getnames()
        self.assertIn("programm/linprint.py", names); self.assertIn("manifest.json", names)

    def test_backup_failure_aborts(self):
        with open(os.path.join(self.cfg.root, "backups"), "w") as f:   # Datei statt Ordner → Sicherung unmöglich
            f.write("x")
        with self.assertRaises(lp.PrintError) as e:
            lp.update_backup(self.cfg, "1", "2")
        self.assertIn("abgebrochen", str(e.exception))

    def test_history_von_nach(self):
        lp.record_update(self.cfg, "2.0.1", "2.0.2", "web", user="admin")
        lp.record_update(self.cfg, "2.0.2", "2.0.1", "rollback")
        h = lp.update_history(self.cfg)
        self.assertEqual([(x["from"], x["to"], x["via"]) for x in h], [("2.0.1", "2.0.2", "web"), ("2.0.2", "2.0.1", "rollback")])

    def test_startup_ok_and_rollback(self):
        self._prog(lp.VERSION)
        lp.mark_update_pending(self.cfg, "2.0.1", lp.VERSION, "web", "admin")
        self.assertEqual(lp.update_startup(self.cfg, wait=0), "ok")
        self.assertFalse(os.path.exists(os.path.join(self.cfg.root, lp.UPDATE_PENDING)))
        self.assertEqual(lp.update_history(self.cfg)[-1]["result"], "ok")
        # Selbsttest schlägt fehl → zurück auf .bak
        target = self._prog(lp.VERSION)
        with open(target + ".bak", "w") as f:
            f.write('VERSION = "2.0.1"\n')
        lp.mark_update_pending(self.cfg, "2.0.1", lp.VERSION, "shell")
        exited = []
        r = lp.update_startup(self.cfg, ports=[("127.0.0.1", 1)], wait=0, exit_fn=lambda: exited.append(1))
        self.assertEqual(r, "rollback"); self.assertEqual(exited, [1])
        self.assertIn('"2.0.1"', open(target).read())
        self.assertEqual(lp.update_history(self.cfg)[-1]["result"], "rollback")

    def test_startup_too_many_starts(self):
        target = self._prog(lp.VERSION)
        with open(target + ".bak", "w") as f:
            f.write('VERSION = "2.0.1"\n')
        lp.mark_update_pending(self.cfg, "2.0.1", lp.VERSION, "web")
        p = os.path.join(self.cfg.root, lp.UPDATE_PENDING)
        d = json.load(open(p)); d["self_starts"] = lp.UPDATE_MAX_STARTS; json.dump(d, open(p, "w"))
        self.assertEqual(lp.update_startup(self.cfg, wait=0, exit_fn=lambda: None), "rollback")

    def test_guard_rolls_back(self):
        target = self._prog("9.9.9")
        with open(target + ".bak", "w") as f:
            f.write('VERSION = "2.0.1"\n')
        guard = lp.install_guard(self.cfg)
        lp.mark_update_pending(self.cfg, "2.0.1", "9.9.9", "web")
        env = dict(os.environ, LINPRINT_ROOT=self.cfg.root)
        for i in range(lp.UPDATE_MAX_STARTS):
            subprocess.run([sys.executable, guard], env=env, check=True, capture_output=True)
            self.assertIn("9.9.9", open(target).read())
        subprocess.run([sys.executable, guard], env=env, check=True, capture_output=True)
        self.assertIn("2.0.1", open(target).read())
        self.assertTrue(os.path.exists(os.path.join(self.cfg.root, lp.UPDATE_ROLLED)))

    def test_notice_switch(self):
        lp.save_status_cfg(self.cfg, {"notice_text": "Wartung heute"})
        self.assertEqual(lp.notice_html(self.cfg), "")                       # Standard: aus
        self.assertIn("einschalten", lp.notice_html(self.cfg, edit=True))
        lp.save_status_cfg(self.cfg, {"notice_enabled": True})
        self.assertIn("Wartung heute", lp.notice_html(self.cfg))
        self.assertTrue(len(lp.NOTICE_TEMPLATES) >= 5)
        self.assertIn("Adrian Meier", lp.ABOUT_TEXT)



class V202PrinterTests(Base):
    """2.0.2: Etiketten/Seiten getrennt, Drucker per IP/Namensanfang, Büro-Namen, CUPS-Schalter."""

    def test_units_separate(self):
        st = lp.Stats()
        st.add("Labor", 3)
        st.add("HP_OJ_8025", 5, unit="pages")
        self.assertEqual(st.today_total(), 3)
        self.assertEqual(st.today_total("pages"), 5)
        units = {p["name"]: p["unit"] for p in st.summary()["printers"]}
        self.assertEqual(units, {"Labor": "labels", "HP_OJ_8025": "pages"})
        self.assertEqual(sum(st.hours_summary()["hours"]), 3)          # Stosszeiten nur Etiketten

    def test_count_unit(self):
        self.cfg.save_manual_printers([{"name": "Labor", "type": "network", "ip": "10.0.0.6", "port": 9100,
                                        "language": "zpl", "dpi": 203}])
        self.assertEqual(lp.count_unit(self.cfg, "Labor", "pdf"), "labels")
        self.assertEqual(lp.count_unit(self.cfg, "Buero", "pdf"), "pages")
        self.assertEqual(lp.count_unit(self.cfg, "Buero", "zpl"), "labels")

    def test_find_printer(self):
        self.cfg.save_manual_printers([
            {"name": "Empfang_ZD411_links", "type": "network", "ip": "10.0.0.5", "port": 9100, "language": "zpl", "dpi": 203},
            {"name": "Labor_ZD421", "type": "network", "ip": "10.0.0.6", "port": 9100, "language": "zpl", "dpi": 203}])
        self.assertEqual(lp.find_printer(self.cfg, "10.0.0.6"), "Labor_ZD421")
        self.assertEqual(lp.find_printer(self.cfg, "emp"), "Empfang_ZD411_links")
        with self.assertRaises(SystemExit):
            lp.find_printer(self.cfg, "zd4")                               # nicht eindeutig
        self.assertEqual(lp.find_printer(self.cfg, "gibtsnicht", strict=False), "gibtsnicht")

    def test_office_names(self):
        self.assertEqual(lp.office_short_name("HP OfficeJet Pro 8025e"), "HP_OJ_8025")
        self.assertEqual(lp.office_short_name("Brother HL-L2350DW series"), "Brother_HL-L2350")
        self.assertEqual(lp.office_brand("Zebra ZD411"), "")
        e = lp._finish({"ip": "10.0.0.9", "ports": [631, 9100], "model": "HP LaserJet Pro M404dn"}, {}, {})
        self.assertEqual((e["office"], e["suggested_name"], e["suggest"]), ("HP", "HP_LJ_M404", "everywhere"))

    def test_cups_switch(self):
        self.assertFalse(self.cfg.getbool("cups", "enabled"))              # Neuinstallation: aus
        self.assertFalse(lp.feature_on(self.cfg, "cups"))
        if not lp.cups_available():
            with self.assertRaises(ValueError):
                lp.apply_features(self.cfg, {"cups": True})
        self.assertIn("polkit.addRule", lp.cups_polkit_text())
        self.assertIn("linprint-cups-install.service", lp.cups_polkit_text())
        unit = lp.cups_unit_text(self.cfg)
        self.assertIn("printer-driver-brlaser", unit); self.assertNotIn("linprint.py", unit)   # keine beschreibbare Datei als root


class V202RestartTests(Base):
    def test_restart_parser_and_polkit(self):
        ap, _ = lp.build_parser()
        a = ap.parse_args(["restart", "--device", "--yes"])
        self.assertTrue(a.device and a.yes)
        self.assertTrue(ap.parse_args(["reboot", "-y"]).yes)
        self.assertIn("org.freedesktop.login1.reboot", lp.cups_polkit_text())
        self.assertNotIn("power-off", lp.cups_polkit_text())
        self.assertIn("restart", lp.CONSOLE_ALLOWED)


class V202PcTicketTests(Base):
    """2.0.2: PCs (MAC/Name/URL-ID), Arbeitsplatz folgt dem PC, Ticket per E-Mail."""

    def test_pc_registry_and_station(self):
        self.cfg.save_manual_printers([{"name": "Labor", "type": "network", "ip": "10.0.0.6", "port": 9100,
                                        "language": "zpl", "dpi": 203}])
        lp.save_station(self.cfg, "Empfang", "10.9.9.0/24", label="Labor")
        pcs = {"mac:aa:bb:cc:dd:ee:ff": {"id": "mac:aa:bb:cc:dd:ee:ff", "mac": "aa:bb:cc:dd:ee:ff", "ip": "10.0.0.20",
                                         "host": "EMPF-PC1.praxis.local", "name": "", "station": "", "prints": 3}}
        lp.save_pcs(self.cfg, pcs)
        p = lp.find_pc(lp.load_pcs(self.cfg), host="empf-pc1")
        self.assertEqual(p["id"], "mac:aa:bb:cc:dd:ee:ff")
        lp.pc_action(self.cfg, "rename", "empf-pc1", "Empfang links")
        lp.pc_action(self.cfg, "assign", "Empfang links", "Empfang")
        self.assertEqual(lp.load_pcs(self.cfg)["mac:aa:bb:cc:dd:ee:ff"]["station"], "Empfang")
        self.assertEqual(lp.match_station(self.cfg, "10.0.0.20")["name"], "Empfang")   # folgt dem PC, nicht dem Netz
        with self.assertRaises(ValueError):
            lp.pc_action(self.cfg, "assign", "Empfang links", "GibtsNicht")
        lp.pc_action(self.cfg, "ignore", "10.0.0.20")
        self.assertIsNone(lp.match_station(self.cfg, "10.0.0.20"))
        lp.pc_action(self.cfg, "remove", "10.0.0.20")
        self.assertEqual(lp.load_pcs(self.cfg), {})

    def test_gateway_mac_ignored(self):
        real_arp, real_gw = lp._proc_arp, lp.gateway_ip
        lp._proc_arp = lambda: {"10.0.0.1": "11:11:11:11:11:11", "172.16.5.9": "11:11:11:11:11:11", "10.0.0.7": "22:22:22:22:22:22"}
        lp.gateway_ip = lambda: "10.0.0.1"
        try:
            self.assertEqual(lp.mac_for_ip("172.16.5.9"), "")          # PC hinter dem Router → Router-MAC zählt nicht
            self.assertEqual(lp.mac_for_ip("10.0.0.7"), "22:22:22:22:22:22")
        finally:
            lp._proc_arp, lp.gateway_ip = real_arp, real_gw

    def test_pc_key(self):
        self.assertEqual(lp._pc_key({"mac": "", "host": ""}, "10.0.0.5", "Empf 1!"), "id:empf1")
        self.assertEqual(lp._pc_key({"mac": "aa", "host": "x"}, "10.0.0.5", ""), "mac:aa")
        self.assertEqual(lp._pc_key({"mac": "", "host": "PC7.local"}, "10.0.0.5", ""), "host:pc7")

    def test_ticket(self):
        with self.assertRaises(ValueError):
            lp.build_ticket(self.cfg, {"subject": "", "text": "x"})
        self.cfg.set("status", "support_email", "support@muster-it.ch")
        lp.save_praxis(self.cfg, {"name": "Praxis Test", "customer_no": "K-42", "phone": "044 1"})
        t = lp.build_ticket(self.cfg, {"subject": "Drucker", "text": "geht nicht", "urgency": "dringend", "with_info": False})
        self.assertEqual(t["to"], "support@muster-it.ch")
        self.assertTrue(t["subject"].startswith("[K-42] LinPrint Praxis Test"))
        self.assertIn("Dringend", t["body"]); self.assertIn("044 1", t["body"])
        self.cfg.set("ticket", "email", "tickets@x.ch")
        self.assertEqual(lp.ticket_to(self.cfg), "tickets@x.ch")


class V202SecurityTests(Base):
    """2.0.2: Überwachung, /api/v1, gehärteter Modus, eigene Zertifizierungsstelle, Browser-Prüfung."""

    def _api(self):
        h = type("H", (lp.ApiHandler,), {"cfg": self.cfg})
        srv = lp.make_server("127.0.0.1", 0, h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        return srv.server_address[1]

    def test_api_v1_and_health(self):
        port = self._api()
        import http.client
        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5); c.request("GET", path)
            r = c.getresponse(); d = r.read(); c.close(); return r.status, d
        st, d = get("/api/v1/health")
        self.assertEqual(st, 200)                                     # localhost: immer
        self.assertIn(b'"version"', d)
        st, d = get("/api/v1")
        self.assertEqual(json.loads(d)["api"], "v1")

    def test_rmm_status_and_checkmk(self):
        lvl, text, data = lp.rmm_status(self.cfg)
        self.assertEqual(lvl, 0)
        self.cfg.set("rmm", "checkmk", "true")
        lp.rmm_write_files(self.cfg)
        line = open(os.path.join(self.cfg.root, "rmm", "checkmk.txt")).read()
        self.assertTrue(line.startswith("0 LinPrint printers=0"))
        self.assertEqual(json.load(open(os.path.join(self.cfg.root, "rmm", "status.json")))["level"], 0)
        self.assertFalse(lp.feature_on(self.cfg, "kuma"))              # Neuinstallation: aus

    def test_legacy_rmm_off(self):
        """2.0.3: Überwachung ist auch nach dem Update standardmässig aus (einmalige Umstellung)."""
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        with open(os.path.join(d, "linprint.ini"), "w") as f:
            f.write("[general]\nsite_name = Alt\n")
        self.assertFalse(lp.Config(d).getbool("rmm", "kuma"))
        with open(os.path.join(d, "linprint.ini"), "w") as f:
            f.write("[general]\nconfig_version = 2\n[rmm]\naction1 = true\nkuma = true\n")
        c = lp.Config(d)
        self.assertFalse(c.getbool("rmm", "action1")); self.assertFalse(c.getbool("rmm", "kuma"))
        self.assertTrue(any("rmm.action1=false" in m for m in c.migrated))
        with open(os.path.join(d, "linprint.ini"), "w") as f:     # danach bewusst eingeschaltet → bleibt an
            f.write("[general]\nconfig_version = 3\n[rmm]\naction1 = true\n")
        self.assertTrue(lp.Config(d).getbool("rmm", "action1"))

    def test_hardened(self):
        self.cfg.set("network", "http_enabled", "true"); self.cfg.set("network", "https_enabled", "true")
        self.assertTrue(lp.web_console_on(self.cfg))
        plan = [x[3] for x in lp.hardened_plan(self.cfg)]
        self.assertTrue(any("HTTPS" in p for p in plan))
        lp.set_hardened(self.cfg, True)
        self.assertFalse(lp.web_console_on(self.cfg)); self.assertFalse(self.cfg.getbool("network", "http_enabled"))
        self.assertTrue(any(c["key"] == "hardened" and c["level"] == "ok" for c in lp.security_checks(self.cfg)))

    def test_ca(self):
        if not shutil.which("openssl"):
            self.skipTest("openssl fehlt")
        lp.ensure_layout(self.cfg); lp.generate_cert(self.cfg)
        self_fp = lp.cert_fingerprint(self.cfg.cert_file)[0]
        self.assertEqual(lp.cert_mode(self.cfg), "self")
        lp.ca_enable(self.cfg)
        self.assertEqual(lp.cert_mode(self.cfg), "ca")
        ca_crt, _ = lp.ca_paths(self.cfg)
        r = subprocess.run(["openssl", "verify", "-CAfile", ca_crt, self.cfg.cert_file], capture_output=True, text=True)
        self.assertIn("OK", r.stdout)
        txt = subprocess.run(["openssl", "x509", "-in", ca_crt, "-noout", "-text"], capture_output=True, text=True).stdout
        self.assertIn("Name Constraints: critical", txt)
        d = lp.cert_distribution(self.cfg)
        self.assertEqual(d["name"], "linprint-ca.cer"); self.assertIn("/zertifikat", d["page"])
        self.assertEqual(lp.trust_anchor(self.cfg), ca_crt)
        lp.ca_disable(self.cfg)
        self.assertEqual((lp.cert_mode(self.cfg), lp.cert_fingerprint(self.cfg.cert_file)[0]), ("self", self_fp))

    def test_lna(self):
        l = lp.lna_check(self.cfg)
        self.assertEqual(l["policy"], "LocalNetworkAccessAllowedForUrls")
        self.assertIn("Policies\\Google\\Chrome", l["reg"])


class V202ImageNetTests(Base):
    """2.0.2: Boot-Helfer (linprint-netz.txt), IP aus der Weboberfläche, Image-Dateien."""

    def _helper(self):
        ns = {"__name__": "boot"}
        exec(compile(lp.BOOT_SRC, "linprint-boot.py", "exec"), ns)
        return ns

    def test_netz_file(self):
        h = self._helper()
        self.assertEqual(h["parse_netz"](lp.NETZ_TEMPLATE)["mode"], "")          # Vorlage: nichts tun
        r = h["parse_netz"]("MODUS=statisch\r\nIP=192.168.1.50/24\nGATEWAY=192.168.1.1 # Router\nDNS=192.168.1.1, 1.1.1.1\nHOSTNAME=lp-empfang")
        v = h["validate"](r)
        self.assertEqual((v["mode"], v["ip"], v["gateway"], v["dns"], v["hostname"]),
                         ("static", "192.168.1.50/24", "192.168.1.1", ["192.168.1.1", "1.1.1.1"], "lp-empfang"))
        with self.assertRaises(ValueError):
            h["validate"]({"mode": "static", "ip": "192.168.1.50/24", "gateway": "10.0.0.1"})
        with self.assertRaises(ValueError):
            h["validate"]({"mode": "dhcp", "hostname": "bad name;rm -rf"})
        self.assertEqual(h["validate"]({"mode": "dhcp"})["mode"], "dhcp")

    def test_netz_request_validation(self):
        with self.assertRaises(ValueError):
            lp.netz_request(self.cfg, {"mode": "static", "ip": "192.168.1.50/24", "gateway": "10.0.0.1"})
        with self.assertRaises(ValueError):
            lp.netz_request(self.cfg, {"mode": "dhcp", "hostname": "x y"})
        if not os.path.exists("/etc/systemd/system/" + lp.NETZ_UNIT):
            with self.assertRaises(lp.PrintError):
                lp.netz_request(self.cfg, {"mode": "dhcp"})
        self.assertEqual(lp.netz_state(self.cfg), {})

    def test_image_files(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        lp.image_files(d)
        self.assertTrue(os.path.islink(os.path.join(d, "etc/systemd/system/multi-user.target.wants", lp.BOOT_UNIT)))
        helper = open(os.path.join(d, lp.BOOT_HELPER.lstrip("/"))).read()
        self.assertNotIn("linprint.py\", \"--apply", helper)
        fb = lp.firstboot_files(d)
        self.assertIn(b"\r\n", open(os.path.join(fb, "linprint-netz.txt"), "rb").read())   # Windows-lesbar
        self.assertTrue(os.path.exists(os.path.join(fb, "linprint-admin.txt.vorlage")))

    def test_preinst_syntax(self):
        r = subprocess.run(["sh", "-n", os.path.join(os.path.dirname(lp.__file__), "packaging", "debian", "preinst")])
        self.assertEqual(r.returncode, 0)


class V202ParityDesignTests(Base):
    """2.0.2: Alles aus der Weboberfläche auch in der Shell (#27) und einheitliches Design (#34)."""

    def test_every_web_change_has_shell(self):
        ap, sub = lp.build_parser()
        cmds = set(sub.choices)
        for path in lp.ADMIN_AUDIT:
            self.assertIn(path, lp.SHELL_EQUIV, f"{path}: kein Shell-Gegenstück dokumentiert")
        for path, how in lp.SHELL_EQUIV.items():
            for part in how.split(" · "):
                self.assertIn(part.split()[0], cmds, f"{path} → „{part}“: Befehl fehlt")
        for f in lp.FEATURES:   # jeder Schalter: feature NAME on|off und config set
            self.assertIn(f"{f[1]}.{f[2]}", lp.CONFIG_DOCS)
            ap.parse_args(["feature", f[0], "on", "--yes"])
        internal = {"security.web_password_hash", "security.session_secret", "general.rootdir", "general.logo_type",
                    "general.config_version"}
        for sec in ("status", "rmm", "cups", "ticket", "update", "features", "queue", "security", "general"):
            for k in lp.DEFAULTS.get(sec, {}):
                if f"{sec}.{k}" not in internal:
                    self.assertIn(f"{sec}.{k}", lp.CONFIG_DOCS, f"{sec}.{k} nicht per config set änderbar")

    def test_uniform_design(self):
        ui = lp.WEB_UI
        import re
        calls = [m.start() for m in re.finditer(r"(?<![\w.])confirm\(", ui)]
        self.assertEqual(calls, [], "Browser-confirm() statt Bestätigungsfenster")
        self.assertNotRegex(ui, r"(?<![\w.])alert\(")
        self.assertNotRegex(ui, r'<input type="checkbox"[^>]*onchange=[^>]*api\(', "Schalter ohne Bestätigung")
        self.assertNotRegex(ui, r'<input type="checkbox"[^>]*onchange=[^>]*secSave', "Schalter ohne Bestätigung")
        for m in re.finditer(r'<button class="sw"[^>]*>', ui):
            self.assertIn('role="switch"', m.group(0))
        self.assertNotIn("Ansicht:", ui)
        self.assertEqual(lp.ui_theme(lp.Config(tempfile.mkdtemp())), "gray")


class V203Tests(Base):
    """2.0.3: Fehlerbehebungen und neue Funktionen."""

    def test_count_unit(self):
        self.cfg.save_manual_printers([{"name": "Z", "type": "network", "ip": "10.0.0.5", "port": 9100, "language": "zpl"},
                                       {"name": "HP9100", "type": "network", "ip": "10.0.0.6", "port": 9100, "language": "passthrough"}])
        self.assertEqual(lp.count_unit(self.cfg, "Z", "pdf"), "labels")          # Zebra: PDF wird zu ZPL → Etiketten
        self.assertEqual(lp.count_unit(self.cfg, "HP_Buero", "pdf"), "pages")    # CUPS-Drucker → Seiten
        self.assertEqual(lp.count_unit(self.cfg, "HP9100", "pdf"), "pages")      # direkter Büro-Drucker → Seiten

    def test_feature_groups_contiguous(self):
        groups = [f[3] for f in lp.FEATURES]
        seen = []
        for g in groups:
            if seen and seen[-1] == g:
                continue
            self.assertNotIn(g, seen, f"Gruppe „{g}“ erscheint doppelt")
            seen.append(g)

    def test_status_lines_grouped(self):
        summ = {"uptime": 60, "web": "https://x", "queue": 0, "today": 0,
                "printers": [{"name": "Labor", "status": "Available", "status_text": "Bereit", "type": "network"},
                             {"name": "Empfang", "status": "Unreachable", "status_text": "Nicht erreichbar", "type": "network"},
                             {"name": "HP_Buero", "status": "Available", "status_text": "Bereit", "type": "system"}]}
        r = lp.status_lines(self.cfg, summ)
        txt = r if isinstance(r, str) else "\n".join(r)
        self.assertIn("2 bereit · 1 gestört", txt)
        self.assertIn("→ Labor", txt); self.assertIn("Büro (CUPS)", txt)

    def test_port_check(self):
        with self.assertRaises(ValueError):
            lp.port_check(self.cfg, "api-http", 80)
        with self.assertRaises(ValueError):
            lp.port_check(self.cfg, "api-http", self.cfg.getint("network", "web_port_https"))
        with self.assertRaises(ValueError):
            lp.port_check(self.cfg, "gibts-nicht", 40000)

    def test_debug_notes_and_report(self):
        ns = lp.debug_note_action(self.cfg, "add", "admin", text="Etikett halb gedruckt")
        self.assertEqual(ns[0]["text"], "Etikett halb gedruckt")
        lp.debug_note_action(self.cfg, "edit", "admin", ns[0]["id"], "neu")
        self.assertEqual(lp.debug_notes(self.cfg)[0]["text"], "neu")
        rep = lp.diagnose_report(self.cfg)
        self.assertIn("Debug-Notizen", rep); self.assertIn("== Prüfungen ==", rep)
        self.assertNotRegex(rep, r"(?i)password\s*=\s*[^*\s]")
        lp.debug_note_action(self.cfg, "delete", "admin", ns[0]["id"])
        self.assertEqual(lp.debug_notes(self.cfg), [])

    def test_printer_host(self):
        self.assertEqual(lp.printer_host({"device": "ipp://10.10.30.60/ipp/print"}), "10.10.30.60")
        self.assertEqual(lp.printer_host({"uri": "socket://hp.local:9100"}), "hp.local")
        self.assertEqual(lp.printer_host({"ip": "1.2.3.4"}), "1.2.3.4")
        self.cfg.cp.add_section("printer_web"); self.cfg.set("printer_web", "Z", "https://10.0.0.5:8443/")
        self.assertEqual(lp.printer_web_url(self.cfg, {"name": "Z", "ip": "10.0.0.5"}), "https://10.0.0.5:8443/")

    def test_web_console_may_change_settings(self):
        old = os.environ.get("LINPRINT_CONSOLE")
        os.environ["LINPRINT_CONSOLE"] = "1"
        try:
            lp.need_root("feature x on", console=True)            # erlaubt
            if not lp.is_root():
                with self.assertRaises(SystemExit) as e:
                    lp.need_root("update")                           # braucht weiterhin root
                self.assertIn("Web-Konsole nicht", str(e.exception))
            self.assertEqual(lp.sudo_hint(), "")
        finally:
            os.environ.pop("LINPRINT_CONSOLE", None) if old is None else os.environ.__setitem__("LINPRINT_CONSOLE", old)

    def test_cert_mac_linux(self):
        d = lp.cert_distribution(self.cfg)
        self.assertTrue(d["name_pem"].endswith(".crt"))
        self.assertIn("add-trusted-cert", d["mac"]); self.assertIn("update-ca-certificates", d["linux_deb"])
        self.assertIn("update-ca-trust", d["linux_rpm"]); self.assertIn("sha256", d["verify"])

    def test_ui_2_0_3(self):
        ui = lp.WEB_UI
        for k in ('id="ov-card"', 'id="con-mode"', 'id="b-dbg"', 'id="con-err"', 'autocapitalize="off"', 'id="ports"',
                  'data-c="auth"', "/ui/api/doctor/export"):
            self.assertIn(k, ui)
        self.assertNotIn('["pv-card"', ui)                           # „Etikett prüfen“ nicht mehr in der Navigation
        self.assertNotIn("cycleTheme()\" title", ui)                # Darstellung als Auswahlliste


class V204Tests(Base):
    """2.0.4: Fehlerbehebungen und Feinschliff aus dem Test von 2.0.3."""

    def test_status_check_default_off(self):
        self.assertEqual(lp.DEFAULTS["printers"]["status_check"], "false")

    def test_test_label_adapts_to_label_size(self):
        self.cfg.save_manual_printers([{"name": "Z", "type": "network", "ip": "10.0.0.5", "port": 9100, "language": "zpl", "dpi": 203}])
        old = lp.label_geometry
        lp.label_geometry = lambda p, max_age=600: {"width": 448, "length": 200}
        try:
            z = lp.make_test_zpl("Z", self.cfg).decode()
        finally:
            lp.label_geometry = old
        self.assertIn("^PW448^LL200", z); self.assertIn("56×25 mm", z)
        self.assertNotIn("^PW", lp.make_test_zpl("Z").decode())          # ohne cfg wie bisher

    def test_label_geometry_unreachable(self):
        lp._LABEL_GEOM.clear()
        self.assertIsNone(lp.label_geometry({"name": "X", "type": "network", "ip": "127.0.0.1", "port": 1, "conn": "network"}))

    def test_debug_note_double_click(self):
        a = lp.debug_note_action(self.cfg, "add", "admin", text="Etikett halb gedruckt")
        b = lp.debug_note_action(self.cfg, "add", "admin", text="Etikett halb gedruckt")
        self.assertEqual(len(a), 1); self.assertEqual(len(b), 1)
        self.assertEqual(lp.debug_note_action(self.cfg, "clear", "admin"), [])

    def test_console_guard_separate(self):
        self.assertIsNot(lp.CON_GUARD, lp.GUARD)
        g = lp.LoginGuard()
        for _ in range(5):
            g.failed("10.0.0.9")
        self.assertTrue(g.blocked("10.0.0.9"))

    def test_external_it_field(self):
        lp.save_praxis(self.cfg, {"external_it": "Muster Informatik AG, 044 123 45 67"})
        self.assertEqual(lp.load_praxis(self.cfg)["external_it"], "Muster Informatik AG, 044 123 45 67")

    def test_no_support_bar_on_login(self):
        # 2.0.7 (Punkt 56): „Betreut von“ steht wieder auf der Statusseite, nicht auf der Anmeldeseite
        self.assertIn("{{support}}", lp.STATUS_HTML); self.assertNotIn("{{support}}", lp.LOGIN_HTML)

    def test_cups_off_clears_document_default(self):
        self.cfg.set("cups", "enabled", "true"); self.cfg.set("printers", "document", "HP_Buero")
        old = lp.cups_on
        lp.cups_on = lambda cfg: cfg.getbool("cups", "enabled")
        try:
            lp.apply_features(self.cfg, {"cups": False})
        finally:
            lp.cups_on = old
        self.assertFalse(self.cfg.getbool("cups", "enabled")); self.assertEqual(self.cfg.get("printers", "document"), "")

    def test_ui_2_0_4(self):
        ui = lp.WEB_UI
        for k in ("function autoDlg", "function goPrinter", "ntClearInfos", "dbgClear", "dbgSize", "zMore", 'id="px-external_it"',
                  'id="sp-show_author" role="switch"', "\" dot \"+kind", 'sub("rmm-card","fx-card"', "label.typeconf"):
            self.assertIn(k, ui)
        self.assertNotIn("Alle löschen\"))}</button>`:\"\"}</div>`", ui)
        self.assertNotIn("prompt(T(\"Notiz bearbeiten\")", ui)           # kein Browser-Dialog mehr


class V205Tests(Base):
    def test_reset_only_debug(self):
        with self.assertRaises(lp.PrintError):
            lp.config_reset(self.cfg, ["printers"])

    def test_reset_parts(self):
        self.cfg.set("features", "debug_mode", "true")
        self.cfg.set("security", "web_user", "chef")
        self.cfg.set("network", "web_port", "43600")
        self.cfg.set("alerts", "enabled", "true") if self.cfg.cp.has_section("alerts") else None
        self.cfg.save()
        self.add("Labor", 19100)
        lp.save_praxis(self.cfg, {"name": "Praxis Test"})
        lp.save_stations(self.cfg, [{"name": "Empfang", "printer": "Labor"}])
        r = lp.config_reset(self.cfg, list(lp.RESET_DEFAULT), "t")
        cfg = lp.Config(self.tmp.name)
        self.assertEqual(cfg.manual_printers(), [])
        self.assertEqual(cfg.get("security", "web_user"), "chef")          # Admin bleibt
        self.assertEqual(cfg.get("network", "web_port"), "43600")          # Port bleibt
        self.assertTrue(cfg.getbool("features", "debug_mode"))              # Test-Gerät bleibt erreichbar
        self.assertFalse(os.path.exists(lp.stations_path(cfg)))
        self.assertTrue(os.path.exists(lp.praxis_path(cfg)))               # Praxis nur auf Wunsch
        self.assertTrue(os.path.exists(os.path.join(lp.backups_dir(cfg), r["backup"])))
        with self.assertRaises(lp.PrintError):
            lp.config_reset(cfg, [])

    def test_cups_remove_unit_fixed(self):
        u = lp.cups_remove_unit_text(self.cfg)
        self.assertIn("purge -y " + " ".join(lp.CUPS_PACKAGES), u)
        self.assertNotIn("linprint.py", u)                                  # Root-Helfer startet nie die beschreibbare Datei
        self.assertIn(lp.CUPS_REMOVE_UNIT, lp.cups_polkit_text())

    def test_reset_ui_needs_word_and_debug(self):
        ui = lp.WEB_UI
        self.assertIn('id="rst-box" class="dbgonly"', ui)
        self.assertIn('w.value.trim().toLowerCase()==="reset"', ui)

    def test_no_missing_translations(self):
        import importlib.util as iu
        spec = iu.spec_from_file_location("i18n_audit", os.path.join(HERE, "..", "tools", "i18n_audit.py"))
        au = iu.module_from_spec(spec); spec.loader.exec_module(au)
        for lang in ("en", "fr", "it"):
            self.assertEqual(au.missing(lp, lang), [], f"fehlende Übersetzungen ({lang}) – tools/i18n_source.py ergänzen")

    def _portal_payload(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect x="10" y="10" width="80" height="40"/></svg>'
        return {"function": "print", "documents": [{"type": "sticker", "mimeType": "image/svg+xml",
                "data": "data:image/svg+xml;base64," + base64.b64encode(svg).decode(),
                "zpl": "^XA^CI28^FO24,24^ANN,28^FDTest^FS^XZ", "jobName": "Muster Max 01.01.1970", "nbCopies": 2,
                "twoSidedPrinting": True}]}

    def test_portal_documents_zpl(self):
        sink = Sink(19387); self.addCleanup(sink.close)
        self.cfg.save_manual_printers([{"name": "ZD411", "conn": "network", "ip": "127.0.0.1", "port": "19387", "language": "zpl", "dpi": 203}])
        self.cfg.set("printers", "label", "ZD411"); self.cfg.save()
        jobs = lp.portal_documents(self.cfg, self._portal_payload(), "127.0.0.1")
        time.sleep(1.5)
        self.assertEqual(jobs[0]["printer"], "ZD411"); self.assertEqual(jobs[0]["type"], "zpl"); self.assertEqual(jobs[0]["copies"], 2)
        sent = b"".join(sink.data)
        self.assertIn(b"^FDTest^FS", sent)
        self.assertNotIn("Muster", json.dumps(jobs))                         # jobName (Patientendaten) wird nicht gespeichert
        with self.assertRaises(ValueError):
            lp.portal_documents(self.cfg, {"function": "print", "documents": []})

    def test_getprinters_objects_for_portal(self):
        self.add("ZD411", 19388); self.cfg.set("printers", "label", "ZD411"); self.cfg.save()
        h = type("H", (), {"cfg": self.cfg, "client_ip": "10.0.0.5"})()
        d = lp.ApiHandler.printers_payload(h) if hasattr(lp, "ApiHandler") else None
        if d is None:
            self.skipTest("Handler-Klasse anders benannt")
        self.assertEqual(d["printers"][0]["name"], "ZD411")                 # Portal liest printers[].name
        self.assertEqual(d["default"]["sticker"], "ZD411")
        self.assertEqual(d["printerNames"], ["ZD411"])

    def test_portal_post_root_routed(self):
        src = open(lp.SCRIPT_PATH, encoding="utf-8").read()
        self.assertIn('if lp in ("/", "/documents", "/printdocuments") and "multipart" not in', src)

    def test_nav_2_0_5(self):
        ui = lp.WEB_UI
        for k in ('"Diagnose & Logs"', "function palOpen", "function mbarInit", "function navRail", 'id="b-about"', "NAV_SEP=[3,5,8,12,17]", "function sendDlg", "function debugOnDlg", "function renamePrinter",
                  "body.rail.pages main{margin-left:88px!important}", "env(safe-area-inset-bottom)"):
            self.assertIn(k, ui)
        self.assertNotIn('"info-card","Info","info"', ui)                    # Info nicht mehr im Menü links



class V209Tests(unittest.TestCase):
    def test_fixed_label_format(self):
        mm = lambda v: v * 96 / 25.4

        def portal(w, h, left, top):   # Portal: Fläche + Rand, Inhalt immer gleich gross
            bars = "".join(f'<rect x="{i * 3}" y="0" width="{2 if i % 2 else 1.5}" height="40"/>' for i in range(30))
            return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{mm(w + left)}" height="{mm(h + top)}">'
                    f'<g transform="translate({mm(left)},{mm(top)})"><g transform="translate(4,22)">{bars}</g></g></svg>').encode()
        self.assertEqual(lp.parse_label_fix("55, 31, 3, 3"), "55,31,3,3")
        with self.assertRaises(lp.PrintError):
            lp.parse_label_fix("5,3")
        if not lp.shutil.which("rsvg-convert"):
            self.skipTest("rsvg-convert fehlt")
        p = {"name": "t", "dpi": "203", "label_fit": "fixed", "fix_mm": "55,31,3,3"}
        a, b = lp.svg_fixed_zpl(p, portal(55, 31, 3, 3)), lp.svg_fixed_zpl(p, portal(60, 31, 6, 9))
        self.assertIn(b"^PW456^LL256", a)   # 2.1.0: mittig auf der Rolle 57 × 32 mm bei 203 dpi
        self.assertEqual(a, b)              # falsche Portal-Einstellung → gleiches Etikett
        for bad in ((60, 21, 6, 3), (40, 20, 0, 0), (57, 32, 2, 3)):   # auch zu kleine Fläche im Portal
            self.assertEqual(lp.svg_fixed_zpl(p, portal(*bad)), a, bad)
        lp.DEFAULTS["label"]["center"] = "false"   # Schalter aus → wie 2.0.11 (Rand 3/3, 58 × 34 mm)
        try:
            self.assertIn(b"^PW464^LL272", lp.svg_fixed_zpl(p, portal(55, 31, 3, 3)))
        finally:
            lp.DEFAULTS["label"]["center"] = "true"

    def test_port80_relay_testwidth(self):
        import errno as en
        self.assertIn("sudo linprint repair", lp.port80_error(OSError(en.EACCES, "Permission denied")))
        orig80, lp.port80_user = lp.port80_user, (lambda: "nginx")
        try:
            self.assertIn("nginx", lp.port80_error(OSError(en.EADDRINUSE, "Address in use")))
        finally:
            lp.port80_user = orig80
        tmp = tempfile.TemporaryDirectory()
        cfg = lp.Config(tmp.name)
        with self.assertRaises(ValueError):
            lp.relay_save(cfg, "http://x.example/a", "t")
        with self.assertRaises(ValueError):
            lp.relay_save(cfg, "https://x.example/a", "")
        lp.relay_save(cfg, "https://x.example/a", "geheim")
        lp.relay_save(cfg, "https://x.example/b", "")          # Token bleibt
        self.assertEqual(cfg.get("debug", "relay_token"), "geheim")
        lp.relay_save(cfg, "", "")
        self.assertEqual(cfg.get("debug", "relay_url"), "")
        tmp.cleanup()

        class C:
            def manual_printers(s):
                return [{"name": "z", "language": "zpl", "dpi": "203", "label_fit": "fixed", "fix_mm": "55,40,3,3"}]   # unbekannte Rolle

            def get(s, sec, key, default=""):
                return default
        orig = lp.label_geometry
        lp.label_geometry = lambda p, max_age=600: {"width": 448, "length": 248}
        try:
            z = lp.make_test_zpl("z", C()).decode()
        finally:
            lp.label_geometry = orig
        self.assertIn("^GB400,", z)                           # 2.0.9: Rahmen 1,5 mm eingerückt, endet vor der Druckbreite (448 - 24 - 2×12)
        self.assertIn("z", lp.TEST_WIDTH_WARN)

    def test_praxis_website(self):
        tmp = tempfile.TemporaryDirectory()
        cfg = lp.Config(tmp.name)
        self.assertEqual(lp.save_praxis(cfg, {"website": "praxis.ch"})["website"], "https://praxis.ch")
        with self.assertRaises(ValueError):
            lp.save_praxis(cfg, {"website": "kein web"})
        tmp.cleanup()

    def test_label_unset_and_test_label(self):
        class C:
            def __init__(s, ps): s.ps = ps
            def manual_printers(s): return s.ps
        fixed = {"name": "A", "language": "zpl", "dpi": "203", "label_fit": "fixed", "fix_mm": "55,31,3,3"}
        self.assertEqual(lp.label_unset(C([fixed, {"name": "B", "language": "zpl"}, {"name": "C", "language": "raw"}])), ["B"])
        z = lp.make_test_zpl("A", C([fixed])).decode()
        self.assertIn("^PW464^LL272^LH24,24", z)
        self.assertIn("55 × 31 mm, Rand 3/3", z)

    def test_new_zebra_fixed_by_default(self):
        tmp = tempfile.TemporaryDirectory()
        cfg = lp.Config(tmp.name)
        lp.add_raw_printer(cfg, "ZD411", ip="127.0.0.1", dpi=203)
        p = lp.get_raw(cfg, "ZD411")
        self.assertEqual((p["label_fit"], p["fix_mm"]), ("fixed", "55,31,3,3"))
        self.assertEqual(lp.label_unset(cfg), ["ZD411"])          # führend, aber noch zu bestätigen
        lp.set_printer_label(cfg, "ZD411", fit="fixed", fix="55,31,3,3")
        self.assertEqual(lp.label_unset(cfg), [])
        lp.add_raw_printer(cfg, "ZD411", ip="127.0.0.1", dpi=203)   # neu eingerichtet: Einstellungen bleiben
        self.assertEqual(lp.label_unset(cfg), [])
        tmp.cleanup()

    def test_easy_address_llmnr(self):
        self.assertEqual(lp.easy_name_check(" Drucker "), "drucker")
        with self.assertRaises(lp.PrintError):
            lp.easy_name_check("drucker.local")
        q = lp.struct.pack(">HHHHHH", 0x1234, 0, 1, 0, 0, 0) + b"\x07drucker\x00" + lp.struct.pack(">HH", 1, 1)
        r = lp.llmnr_reply(q, "drucker", "192.168.1.50")
        self.assertEqual(r[:2], b"\x12\x34")
        self.assertTrue(r.endswith(lp.socket.inet_aton("192.168.1.50")))
        self.assertIsNone(lp.llmnr_reply(q, "andere", "192.168.1.50"))
        self.assertIn(b"URL=http", lp.easy_shortcut(lp.Config(tempfile.mkdtemp())))

    def test_firefox_policy_and_llmnr_opt_in(self):
        cfg = lp.Config(tempfile.mkdtemp())
        pol = json.loads(lp.firefox_policies(cfg, "www.portal.example.ch, portal.example.ch"))["policies"]
        self.assertEqual(pol["Preferences"]["network.lna.skip-domains"]["Value"], "www.portal.example.ch,portal.example.ch")
        self.assertTrue(pol["Certificates"]["ImportEnterpriseRoots"])
        self.assertFalse(cfg.getbool("status", "easy_llmnr"))   # LLMNR nur mit eigenem Schalter

    def test_nav_dot_by_card(self):
        self.assertIn('add("upd-card"', lp.WEB_UI)
        self.assertNotIn("add(10,", lp.WEB_UI)


class V209StableTests(unittest.TestCase):
    """2.0.9 stable: Rollenwechsel, Zebra-Abfragen, Vergleich zu gestern, Statistik zurücksetzen."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = lp.Config(self.tmp)
        self.cfg.save_manual_printers([{"name": "Z", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "zpl"}])
        lp._LAST_PROBLEM.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_roll_change_auto_resume_only_after_head_open(self):
        calls, orig = [], lp.zebra_action
        lp.zebra_action = lambda p, a: calls.append((p["name"], a))
        orig_geom = lp.label_geometry
        lp.label_geometry = lambda p, max_age=600: None
        try:
            lp.roll_change_check(self.cfg, [{"name": "Z", "status": "Warning", "status_text": "Pausiert"}])
            self.assertEqual(calls, [])                      # von Hand pausiert → bleibt pausiert
            lp.roll_change_check(self.cfg, [{"name": "Z", "status": "Warning", "status_text": "Druckkopf offen, Pausiert"}])
            e = [{"name": "Z", "status": "Warning", "status_text": "Pausiert"}]
            lp.roll_change_check(self.cfg, e)
            self.assertEqual(calls, [("Z", "resume")])
            self.assertEqual(e[0]["status"], "Available")
            self.cfg.set("printers", "auto_resume", "false")
            lp.roll_change_check(self.cfg, [{"name": "Z", "status": "Warning", "status_text": "Papier leer"}])
            lp.roll_change_check(self.cfg, [{"name": "Z", "status": "Warning", "status_text": "Pausiert"}])
            self.assertEqual(len(calls), 1)                  # Schalter aus → kein automatisches Fortsetzen
        finally:
            lp.zebra_action, lp.label_geometry = orig, orig_geom

    def test_getvars_missing_answer_does_not_shift(self):
        class L:
            def __init__(self):
                self.q = []
            def send(self, b):
                n = b.decode().split('"')[1]
                self.q.append(b"" if n == "b" else f'"{n.upper()}"'.encode())
            def read(self, timeout=0, until=None, idle=None):
                return self.q.pop(0)
        v = lp.zebra_getvars(L(), ["a", "b", "c"])
        self.assertEqual(v, {"a": "A", "b": "", "c": "C"})

    def test_yesterday_same_time(self):
        import datetime as dt
        st = lp.Stats()
        y = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        st.data = {"days": {y: {"Z": {"jobs": 100, "labels": 100}}}, "hours": {y: [0] * 8 + [50] + [0] * 3 + [50] + [0] * 11}}
        noon = dt.datetime.combine(dt.date.today(), dt.time(10, 0))
        self.assertAlmostEqual(st.yesterday_share(noon), 0.5)
        st.reset()
        self.assertEqual(st.all_time_total(), 0)

    def test_link_read_idle_stops_early(self):
        a, b = socket.socketpair()
        try:
            link = lp.Link({"name": "x"})
            link.sock = a
            b.sendall(b"\x02abc\x03")
            t = time.time()
            link.read(3.0, until=lambda d: d.count(b"\x03") >= 3, idle=0.2)
            self.assertLess(time.time() - t, 1.0)
            link.sock = None
        finally:
            a.close(); b.close()


class V2011MediaTests(unittest.TestCase):
    """2.0.11: neue Rolle erkennen, Vorschlag, PDF an kleinere Rolle anpassen."""

    def setUp(self):
        lp.MEDIA_SUGGEST.clear()

    def test_suggestion_for_smaller_roll_and_cleared_when_fitting(self):
        p = {"name": "Z", "language": "zpl", "dpi": 203, "label_fit": "fixed", "fix_mm": "55,31,3,3"}
        m = lp.media_check(p, {"width": 400, "length": 200})          # 50 × 25 mm
        self.assertTrue(m and m["smaller"])
        self.assertEqual(m["fix"], "49,24,2.5,2.5")                   # 2.1.2: 51 × 25 (880199-025D) zuerst
        self.assertEqual(m["choices"][1]["roll"], "57x25")             # dann die bisherige Breite
        self.assertEqual(len(m["choices"]), 6)                         # alle Rollen mit 25 mm Länge zur Auswahl
        self.assertIn("Z", lp.MEDIA_SUGGEST)
        self.assertIsNone(lp.media_check(p, {"width": 400, "length": 266}))   # ZD410 wie bei Adrian: 50 × 33 mm → kein Vorschlag
        self.assertNotIn("Z", lp.MEDIA_SUGGEST)

    def test_longer_roll_also_suggested(self):
        p = {"name": "L", "language": "zpl", "dpi": 203, "label_fit": "fixed", "fix_mm": "55,31,3,3"}
        m = lp.media_check(p, {"width": 448, "length": 400})          # 56 × 50 mm
        self.assertTrue(m and not m["smaller"])
        self.assertEqual(m["fix"], "55,50,3,3")                       # 2.1.0: Katalog 57 × 51

    def test_suggestion_keeps_min_area(self):
        self.assertEqual(lp.media_suggestion((55, 31, 3, 3), 12, 11), (12.0, 11.0, 0.0, 0.0))

    def test_no_suggestion_without_fixed_format(self):
        p = {"name": "Y", "language": "zpl", "dpi": 203, "label_fit": "auto"}
        self.assertIsNone(lp.media_check(p, {"width": 400, "length": 200}))

    @unittest.skipUnless(shutil.which("pdftoppm"), "pdftoppm fehlt")
    def test_pdf_shrinks_to_measured_label(self):
        pdf = lp.make_test_pdf(["Test"], size=(283, 170))      # ca. 100 × 60 mm
        p = {"name": "P", "language": "zpl", "dpi": 203, "ip": "127.0.0.1", "port": "1"}
        orig = lp.printer_label_dots
        lp.printer_label_dots = lambda x: (400, 200, 203)
        try:
            z = lp.pdf_fit_zpl(p, pdf)
        finally:
            lp.printer_label_dots = orig
        self.assertIsNotNone(z)
        self.assertIn(b"^PW400^LL200", z)
        lp.printer_label_dots = lambda x: (2000, 2000, 203)
        try:
            self.assertIsNone(lp.pdf_fit_zpl(p, pdf))          # passt → nie vergrössern
        finally:
            lp.printer_label_dots = orig


class V210BuildTests(unittest.TestCase):
    """2.1.0: Code liegt in src/, linprint.py wird daraus gebaut – beides muss übereinstimmen."""

    def test_linprint_py_matches_src(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if not os.path.isdir(os.path.join(root, "src")):
            self.skipTest("kein src/ (z. B. installierte Kopie)")
        r = subprocess.run([sys.executable, os.path.join(root, "tools", "build.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


    def test_platforms_separated(self):
        root = os.path.dirname(HERE)
        if not os.path.isdir(os.path.join(root, "src")):
            self.skipTest("kein src/")
        sys.path.insert(0, os.path.join(root, "tools"))
        import build
        lin, win = build.parts("linux"), build.parts("windows")
        self.assertFalse([p for p in lin if p.startswith("plattform/windows/")])
        self.assertFalse([p for p in win if p.startswith("plattform/linux/")])
        shared = [p for p in lin if not p.startswith("plattform/")]
        self.assertEqual(shared, [p for p in win if not p.startswith("plattform/")])   # gemeinsamer Kern gleich
        compile(build.build("windows"), "linprint-windows.py", "exec")

    def test_compare_detects_unchanged(self):
        root = os.path.dirname(HERE)
        if not os.path.isdir(os.path.join(root, "src")):
            self.skipTest("kein src/")
        sys.path.insert(0, os.path.join(root, "tools"))
        import build
        same, msg = build.compare(build.build("linux"), "HEAD")
        if same is None:
            self.skipTest(msg)
        self.assertIn("Linux", msg)

class V210RenderTests(unittest.TestCase):
    """2.1.0: austauschbarer SVG-Renderer, JPG/GIF drucken."""

    def _img(self, fmt):
        # kleinste gültige Bilder ohne Zusatzpakete
        if fmt == "gif":
            return b"GIF89a" + struct.pack("<HH", 40, 20) + b"\x00\x00\x00;"
        if fmt == "jpg":   # SOI + APP0 + SOF0 (40 × 20)
            return (b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
                    + b"\xff\xc0" + struct.pack(">HBHH", 11, 8, 20, 40) + b"\x01\x01\x11\x00\xff\xd9")
        raise ValueError(fmt)

    def test_detect_and_size(self):
        for fmt in ("jpg", "gif"):
            img = self._img(fmt)
            self.assertEqual(lp.detect_kind(img), fmt)
            self.assertEqual(tuple(lp.image_size(img)), (40, 20))
            svg = lp.image_to_svg(img)
            self.assertIn(b'width="40px" height="20px"', svg)
            self.assertIn(b"image/jpeg" if fmt == "jpg" else b"image/gif", svg)

    def test_unknown_image_rejected(self):
        with self.assertRaises(lp.PrintError):
            lp.image_size(b"BM" + b"\x00" * 40)

    def test_renderer_falls_back_when_missing(self):
        class C:
            def get(self, s, k, f=None):
                return "resvg" if (s, k) == ("label", "svg_renderer") else f
        old, okf = lp.SERVE_CFG[0], lp._renderer_ok
        lp.SERVE_CFG[0] = C()
        lp._renderer_ok = lambda n: n == "rsvg"
        try:
            self.assertEqual(lp.svg_renderer(), "rsvg")       # resvg nicht da → rsvg-convert
            lp._renderer_ok = lambda n: n == "resvg"
            self.assertEqual(lp.svg_renderer(), "resvg")
            lp._renderer_ok = lambda n: False
            self.assertIsNone(lp.svg_renderer())
        finally:
            lp.SERVE_CFG[0], lp._renderer_ok = old, okf

    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert fehlt")
    def test_png_path_scales_px_to_dots(self):
        old = lp.svg_renderer
        lp.svg_renderer = lambda: "rsvg"
        orig_which = lp.shutil.which
        try:
            lp.shutil.which = lambda n: None if n == "pdftoppm" else orig_which(n)
            z = lp.svg_to_zpl(b'<svg xmlns="http://www.w3.org/2000/svg" width="96px" height="48px"><rect width="96" height="48"/></svg>', 203)
            self.assertIn(b"^PW203^LL102", z)                 # 96 px = 1 Zoll = 203 Punkte
        finally:
            lp.svg_renderer, lp.shutil.which = old, orig_which


class V210RollTests(unittest.TestCase):
    """2.1.0: Rollenkatalog ZD410/ZD411, selbst erkennen, lernen."""

    def setUp(self):
        lp.MEDIA_SUGGEST.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = lp.Config(self.tmp.name)
        self.cfg.save_manual_printers([{"name": "Z", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "zpl",
                                        "dpi": 203, "label_fit": "fixed", "fix_mm": "55,31,3,3"}])
        self.old, lp.SERVE_CFG[0] = lp.SERVE_CFG[0], self.cfg
        lp.NOTICES.infos = []

    def tearDown(self):
        lp.SERVE_CFG[0] = self.old
        self.tmp.cleanup()

    def p(self):
        return self.cfg.manual_printers()[0]

    def test_catalog(self):
        cat = {(r["w"], r["h"]): r for r in lp.roll_catalog(self.cfg)}
        self.assertEqual(cat[(57, 32)]["fix"], "55,31,3,3")
        self.assertEqual(cat[(57, 32)]["part"], "800262-125")
        for k in ((57, 25), (57, 19), (57, 38), (57, 51), (25, 25)):
            self.assertIn(k, cat)
        for r in cat.values():
            lp.parse_label_fix(r["fix"])   # gültig
        self.assertEqual(lp.printer_roll(self.p(), self.cfg), {"w": 57, "h": 32})

    def test_standard_roll_no_suggestion(self):
        self.assertIsNone(lp.media_check(self.p(), {"width": 400, "length": 266}))   # 33 mm gemessen
        self.assertIsNone(lp.media_check(self.p(), {"width": 448, "length": 256}))   # 32 mm

    def test_unique_roll_only_suggested(self):
        """2.1.2: auch ein einziger Treffer wird nur vorgeschlagen, nie selbst umgestellt."""
        m = lp.media_check(self.p(), {"width": 448, "length": 304})                  # 38 mm → nur 57 × 38
        self.assertEqual([c["roll"] for c in m["choices"]], ["57x38"])
        self.assertEqual(self.p()["fix_mm"], "55,31,3,3")
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix=m["fix"], roll=m["roll"])
        self.assertIsNone(lp.media_check(self.p(), {"width": 448, "length": 304}))   # danach: passt

    def test_part_number_then_previous_width_first(self):
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix="49,29,3,3", roll="51x30")
        m = lp.media_check(self.p(), {"width": 448, "length": 256 + 48})             # 38 mm
        self.assertTrue(m)
        m = lp.media_check(self.p(), {"width": 448, "length": 200})                  # 25 mm
        self.assertEqual(m["choices"][0], {"roll": "51x25", "fix": "49,24,2.5,2.5", "part": "880199-025D", "learned": False})

    def test_ambiguous_without_previous_width_suggests(self):
        self.cfg.save_manual_printers([dict(self.p(), fix_mm="45,30,3,3", roll_mm="")])
        p = self.p()
        p.pop("roll_mm", None)
        m = lp.media_check(p, {"width": 448, "length": 200})                         # 25 mm, bisher ca. 47 mm breit
        self.assertTrue(m and len(m["choices"]) == 6)
        self.assertEqual(self.p()["fix_mm"], "45,30,3,3")                            # nichts geändert

    def test_unknown_roll_learned(self):
        self.cfg.set("printers", "roll_catalog", "false")                           # nur Vorschlag
        p = self.p()
        m = lp.media_check(p, {"width": 448, "length": 352})                         # 44 mm – nicht im Katalog
        self.assertTrue(m and not m["choices"])
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix="55,42,3,3", roll="57x44")
        self.assertIn("57x44=55,42,3,3", self.cfg.get("label", "learned_rolls"))
        self.cfg.set("printers", "roll_catalog", "true")
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix="55,31,3,3", roll="57x32")
        m = lp.media_check(self.p(), {"width": 448, "length": 352})                  # nächstes Mal: zuerst vorgeschlagen
        self.assertEqual((m["fix"], m["choices"][0]["learned"]), ("55,42,3,3", True))

    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert fehlt")
    def test_left_margin_max_3mm(self):
        svg = (b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60">'
               b'<rect x="10" y="10" width="20" height="20"/></svg>')                  # schmaler Inhalt
        z = lp.svg_fixed_zpl(dict(self.p(), ip=""), svg)
        m = re.search(rb"\^GFA,\d+,\d+,(\d+),", z)
        bpr = int(m.group(1))
        data = z[m.end():z.index(b"^FS", m.end())].decode()
        rows = [data[i:i + bpr * 2] for i in range(0, len(data), bpr * 2)]
        first = min(r.find(next(c for c in r if c != "0")) // 2 * 8 for r in rows if r.strip("0"))
        self.assertLessEqual(first, round(3 * 203 / 25.4) + 8)                       # Inhalt beginnt spätestens bei 3 mm

    def test_bad_roll_rejected(self):
        with self.assertRaises(lp.PrintError):
            lp.set_printer_label(self.cfg, "Z", roll="5x3")


class V210PrivacyTests(unittest.TestCase):
    """2.1.0: Druckinhalte und Namen aus dem Portal landen nirgends (Log, Aufträge, Diagnose, Ticket, Glocke)."""

    MARK = "Muster Hans"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = lp.Config(self.tmp.name)
        self.cfg.set("queue", "enabled", "false")
        self.cfg.save_manual_printers([{"name": "Z", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "zpl", "dpi": 203}])
        self.cfg.set("printers", "label", "Z")
        lp.NOTICES.infos = []
        lp.PORTAL_WATCH.update(fails=0, warned=False, keys=set(), last_error="")

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_content_anywhere(self):
        root = logging.getLogger()
        old = root.level
        root.setLevel(logging.DEBUG)
        try:
            with self.assertLogs(level="DEBUG") as cm:
                logging.getLogger().debug("start")
                try:
                    lp.portal_documents(self.cfg, {"printer": "Z", "documents": [
                        {"type": "label", "zpl": f"^XA^FO20,20^FD{self.MARK} 01.02.1960^FS^XZ", "jobName": f"{self.MARK} Etikett",
                         "patientNeu": self.MARK}]}, "127.0.0.1", "mpa")
                except lp.PrintError:
                    pass
        finally:
            root.setLevel(old)
        places = {"log": "\n".join(cm.output), "jobs": repr(list(lp.JOBS)), "notices": repr(lp.NOTICES.infos),
                  "diagnose": repr(lp.diagnose_report(self.cfg)),
                  "ticket": repr(lp.build_ticket(self.cfg, {"subject": "x", "text": "y", "with_info": 1, "with_doctor": 1, "with_errors": 1}))}
        for where, text in places.items():
            self.assertNotIn(self.MARK, text, where)
        self.assertIn("patientNeu", places["notices"])          # neues Feld gemeldet – nur der Name, nie der Wert

    def test_cups_title_neutral(self):
        src = inspect.getsource(lp._deliver)
        self.assertIn('"-t", f"linprint-{kind}"', src)

    def test_cups_keep_files(self):
        conf = os.path.join(self.tmp.name, "cupsd.conf")
        with open(conf, "w") as f:
            f.write("LogLevel warn\nMaxLogSize 0\n")
        self.assertTrue(lp.cups_keeps_files(conf))              # CUPS-Standard: 1 Tag
        self.assertTrue(lp.cups_stop_keeping_files(conf))
        self.assertFalse(lp.cups_keeps_files(conf))
        self.assertFalse(lp.cups_stop_keeping_files(conf))      # nur einmal
        self.assertIn("LogLevel warn", open(conf).read())
        self.assertIsNone(lp.cups_keeps_files(conf + ".fehlt"))

    def test_reprint_expires_without_access(self):
        store = lp.ReprintStore()
        store.put(self.cfg, {"id": "a", "printer": "Z"}, b"^XA^XZ", "zpl", 1, "")
        store.items["a"]["until"] = time.time() - 1
        store.expire()
        self.assertEqual(len(store.items), 0)

    def test_tmpdir_in_ram(self):
        d = lp.content_tmpdir()
        self.assertIn(d, ("/dev/shm", None))

    def test_portal_failures_warned_once_and_cleared(self):
        for _ in range(5):
            lp.portal_watch(False, "Drucker 'X' ist nicht eingerichtet")
        bad = [n for n in lp.NOTICES.infos if n["level"] == "bad"]
        self.assertEqual(len(bad), 1)
        lp.portal_watch(True)
        self.assertTrue(any("wieder" in n["title"] for n in lp.NOTICES.infos))
        lp.portal_watch(True, keys=["neu1"])
        lp.portal_watch(True, keys=["neu1"])
        self.assertEqual(sum("neuer Form" in n["title"] for n in lp.NOTICES.infos), 1)


class V210ChannelTests(unittest.TestCase):
    """2.1.0: stabiler Kanal zeigt nur stabile Versionen (plus die installierte), Test-Kanal alle."""

    RELS = [{"tag": "2.1.9", "prerelease": True}, {"tag": "2.0.11", "prerelease": False},
            {"tag": "2.0.9", "prerelease": True}, {"tag": "2.0.8", "prerelease": False}]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = lp.Config(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def tags(self):
        return [r["tag"] for r in lp.releases_for_channel(self.cfg, self.RELS + [{"tag": lp.VERSION, "prerelease": True}])]

    def test_stable_only_stable(self):
        self.cfg.set("update", "channel", "stable")
        self.assertEqual(self.tags(), ["2.0.11", "2.0.8", lp.VERSION])             # installierte immer sichtbar
        self.assertIn("Test-Kanal", lp.hidden_prerelease_error(self.cfg, self.RELS, "2.0.9"))
        self.assertIsNone(lp.hidden_prerelease_error(self.cfg, self.RELS, "1.0.0"))

    def test_test_channel_all(self):
        self.cfg.set("update", "channel", "test")
        self.assertEqual(len(self.tags()), 5)
        self.assertIsNone(lp.hidden_prerelease_error(self.cfg, self.RELS, "2.0.9"))


if __name__ == "__main__":
    unittest.main()


PORTAL_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="223px" height="132px"><rect width="100%" height="100%" fill="white"/>'
              '<g transform="rotate(0) translate(8 11)"><svg width="174px" height="16px" x="4px" y="0px"><text x="0" y="13" font-size="15px">XXXX</text></svg>'
              '<svg width="208px" height="38px" x="0px" y="30px"><svg width="149px" height="38px" x="0px" y="0px" viewBox="0 0 149 38"><g style="fill:#000;">'
              + "".join(f'<rect x="{x}" y="0" width="{w}" height="38"/>' for x, w in
                        [(0, 1.5), (3, 1.5), (6, 1.5), (9, 4.5), (18, 1.5), (24, 1.5), (27, 4.5), (33, 4.5), (39, 1.5), (42, 4.5), (51, 1.5), (57, 1.5)])
              + '</g></svg></svg></g></svg>').encode()


class V205bTests(Base):
    """2.0.5, Punkte 22–44."""

    def test_svg_label_info_and_mismatch(self):
        i = lp.svg_label_info(PORTAL_SVG)
        self.assertEqual((i["w"], i["h"], i["ox"], i["oy"], i["module"]), (223.0, 132.0, 8.0, 11.0, 1.5))
        p = {"name": "T", "dpi": 203, "label_w_mm": "55"}
        lp._LABEL_GEOM["T"] = (9e18, {"width": 448, "length": 248})
        chk = lp.label_fit_check(p, i)
        self.assertTrue(chk["mismatch"])
        self.assertEqual((chk["portal"], chk["rand"], chk["label"]), ("57 × 32 mm", "2/3 mm", "55 × 31 mm"))
        lp._LABEL_GEOM["T"] = (9e18, {"width": 456, "length": 256})
        self.assertFalse(lp.label_fit_check({"name": "T", "dpi": 203}, i)["mismatch"])

    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert fehlt")
    def test_fit_keeps_barcode_modules_whole(self):
        import re as _re
        lp._LABEL_GEOM["T"] = (9e18, {"width": 440, "length": 248})
        z = lp.svg_fit_zpl({"name": "T", "dpi": 203}, PORTAL_SVG)
        m = _re.search(rb"\^GFA,(\d+),\d+,(\d+),([0-9A-F]+)", z)
        bpr, bits = int(m.group(2)), bytes.fromhex(m.group(3).decode())
        widths = None
        for y in range(int(m.group(1)) // bpr):
            runs = [len(r) for r in _re.findall("1+", "".join(f"{b:08b}" for b in bits[y * bpr:(y + 1) * bpr]))]
            if len(runs) >= 10:
                widths = set(runs)
                break
        self.assertEqual(widths, {3, 9})   # 1,5 px → 3 Punkte, 4,5 px → 9 Punkte, gleichmässig

    def test_zpl_shift(self):
        p = {"dpi": 203, "shift_x_mm": "1", "shift_y_mm": "0"}
        self.assertIn(b"^LH8,0", lp.zpl_shift(b"^XA^FO1,1^FDx^FS^XZ", p))
        self.assertIn(b"^LH18,5", lp.zpl_shift(b"^XA^LH10,5^XZ", p))

    def test_portal_tolerant(self):
        d = lp.portal_normalize({"content": "data:image/svg+xml;utf8,%3Csvg%2F%3E", "copies": 2, "kind": "label"})
        self.assertEqual((d["nbCopies"], d["type"]), (2, "label"))
        self.assertEqual(lp.decode_value(d["data"]), b"<svg/>")
        d = lp.portal_normalize({"data": "^XA^FDx^FS^XZ"})
        self.assertTrue(d["zpl"].startswith("^XA"))
        self.assertEqual(lp.detect_kind(b"\x89PNG\r\n\x1a\n"), "png")

    def test_exports(self):
        lp.STATS.add("Labor", 3)
        name, text = lp.export_csv(self.cfg, "stats")
        self.assertTrue(text.startswith("﻿Datum;Drucker;"))
        self.assertIn(";Labor;Etiketten;3;1", text)
        for w in lp.EXPORTS:
            self.assertTrue(lp.export_csv(self.cfg, w)[0].endswith(".csv"))
        with self.assertRaises(lp.PrintError):
            lp.export_csv(self.cfg, "stats", "gestern")

    def test_debugging_cli_dispatch_and_repair(self):
        src = open(lp.__file__, encoding="utf-8").read()
        self.assertIn('"debugging": lambda: cmd_debugging(cfg, args)', src)
        self.assertEqual(src.count("def cmd_debug(cfg, args):"), 1)
        self.assertIn("sudo linprint repair", src)

    def test_set_printer_label_and_address(self):
        self.cfg.save_manual_printers([{"name": "Z", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "zpl", "dpi": 203}])
        r = lp.set_printer_label(self.cfg, "Z", "55", "warn", "0.7", "-1")
        self.assertEqual(r, {"label_w_mm": "55", "label_fit": "warn", "shift_x_mm": "0.5", "shift_y_mm": "-1", "fix_mm": "", "roll_mm": ""})
        with self.assertRaises(lp.PrintError):
            lp.set_printer_label(self.cfg, "Z", "500")
        with self.assertRaises(lp.PrintError):   # niemand antwortet → nicht speichern
            lp.set_printer_address(self.cfg, "Z", "127.0.0.1", "1")
        self.assertEqual(self.cfg.manual_printers()[0]["port"], "1")

    def test_ui_points(self):
        ui = lp.WEB_UI
        for s in ("function helperErr", "function progDlg", "function ovInfo", "function expDlg", "function labHTML",
                  "function capList", "Prüfen & Speichern", "body.sheet header:has(details[open])", 'cfAsk("Drucker umbenennen"'):
            self.assertIn(s, ui)


class V205cTests(Base):
    """Punkt 45: ZPL des Portals mittig aufs Etikett (ohne Bild, Barcode bleibt nativ)."""
    Z = (b"^XA^CI28^FO24,24^ANN,28^FDx x^FS^FO24,56^ANN,21^FDxx^FS^FO24,168^ANN,21^FDxx^FS^FO24,192^ANN,21^FDxx^FS"
         b"^FO24,216^ANN,28^FDxx^FS^FO16,88^BY3^B2N,80,N,,^FD2650271201^FS^XZ")

    def test_box_and_move(self):
        self.assertEqual(lp.zpl_content_box(self.Z), (16, 24, 244))
        lp._LABEL_GEOM["Z"] = (9e18, {"width": 448, "length": 248})   # 56 × 31 mm
        z, inf = lp.zpl_fit({"name": "Z", "dpi": 203}, self.Z)
        self.assertEqual(inf["moved"], -10)
        self.assertEqual(lp.zpl_content_box(z), (16, 14, 234))
        self.assertIn(b"^B2N,80", z)
        lp._LABEL_GEOM["Z"] = (9e18, {"width": 448, "length": 290})   # passt mit Rand → unverändert
        self.assertIsNone(lp.zpl_fit({"name": "Z", "dpi": 203}, self.Z)[1])
        lp._LABEL_GEOM["Z"] = (9e18, {"width": 448, "length": 200})   # zu klein → Bild nötig
        self.assertTrue(lp.zpl_fit({"name": "Z", "dpi": 203}, self.Z)[1]["toobig"])


class V206Tests(Base):
    def test_remote_url(self):
        self.assertEqual(lp.remote_url_norm("get.teamviewer.com/abc"), "https://get.teamviewer.com/abc")
        self.assertTrue(lp.remote_url_norm("anydesk:123").startswith("anydesk:"))
        for bad in ("http://x.ch", "javascript:alert(1)", "https://a b"):
            with self.assertRaises(ValueError):
                lp.remote_url_norm(bad)

    def test_mail_test_errors(self):
        with self.assertRaises(lp.PrintError):
            lp.mail_test(self.cfg, "kein-mail")
        with self.assertRaises(lp.PrintError) as c:
            lp.mail_test(self.cfg, "a@b.ch")
        self.assertIn("SMTP", str(c.exception))

    def test_ui_206(self):
        ui = lp.WEB_UI
        for s in ('id="mail-card"', 'id="sup-card"', 'id="spv-card"', "function mailState", "function conFit", "let CAPF", "function tkTest"):
            self.assertIn(s, ui)
        self.assertTrue(lp._vtuple(lp.VERSION) >= lp._vtuple("2.0.6"))


class V207Tests(Base):
    def test_version(self):
        self.assertTrue(lp._vtuple(lp.VERSION) >= lp._vtuple("2.0.7"))

    def test_document_printer_never_zebra(self):   # Punkt 71
        self.cfg.save_manual_printers([{"name": "ZD411", "conn": "network", "ip": "10.0.0.5", "port": "9100", "language": "zpl", "dpi": 203}])
        with self.assertRaises(lp.PrintError):
            lp.check_document_printer(self.cfg, "ZD411")
        lp.check_document_printer(self.cfg, "")
        lp.check_document_printer(self.cfg, "HP_Buero")
        self.cfg.set("printers", "document", "ZD411")
        self.assertEqual(lp.fix_document_printer(self.cfg), "ZD411")
        self.assertEqual(self.cfg.get("printers", "document"), "")

    def test_notice_window(self):   # Punkt 75
        self.assertEqual(lp.notice_time_norm("2026-12-16T8:05"), "2026-12-16 08:05")
        self.assertEqual(lp.notice_time_norm("2026-12-16"), "2026-12-16")
        for bad in ("16.12.2026", "2026-12-16 25:00", "2026-13-01"):
            with self.assertRaises(ValueError):
                lp.notice_time_norm(bad)
        lp.save_status_cfg(self.cfg, {"notice_text": "Wartung", "notice_enabled": True,
                                      "notice_from": "2026-12-16 08:00", "notice_until": "2026-12-16"})
        dt = lambda s: lp.datetime.datetime.fromisoformat(s)
        self.assertEqual(lp.notice_phase(self.cfg, dt("2026-12-16T07:59")), "planned")
        self.assertEqual(lp.notice_phase(self.cfg, dt("2026-12-16T12:00")), "active")
        self.assertEqual(lp.notice_phase(self.cfg, dt("2026-12-16T23:59")), "active")
        self.assertEqual(lp.notice_phase(self.cfg, dt("2026-12-17T00:00:30")), "expired")
        with self.assertRaises(ValueError):
            lp.save_status_cfg(self.cfg, {"notice_from": "2026-12-17 10:00", "notice_until": "2026-12-17 09:00"})

    def test_praxis_split(self):   # Punkt 78
        self.assertEqual(lp.doctor_split("Dr. med. Hans Muster"), ("Dr. med.", "Hans", "Muster"))
        self.assertEqual(lp.doctor_split("Prof. Dr. med. Anna Maria Beispiel"), ("Prof. Dr. med.", "Anna Maria", "Beispiel"))
        self.assertEqual(lp.doctor_split("Muster"), ("", "", "Muster"))
        self.assertEqual(lp.address_split("Seestrasse 12, 8000 Zürich"), ("Seestrasse 12", "8000", "Zürich"))
        self.assertEqual(lp.address_split("Seestrasse 12\nCH-8001 Zürich"), ("Seestrasse 12", "8001", "Zürich"))
        os.makedirs(self.cfg.config_dir, exist_ok=True)
        with open(lp.praxis_path(self.cfg), "w", encoding="utf-8") as f:   # Format vor 2.0.7
            json.dump({"address": "Seestrasse 12, 8000 Zürich", "doctors": [{"name": "Dr. med. Hans Muster", "gln": "7601000000000"}]}, f)
        d = lp.load_praxis(self.cfg)
        self.assertEqual((d["street"], d["zip"], d["city"]), ("Seestrasse 12", "8000", "Zürich"))
        self.assertEqual(d["doctors"][0]["first_name"], "Hans")
        with self.assertRaises(ValueError):
            lp.save_praxis(self.cfg, {"doctors": [{"name": "X", "gln": "4000000000000"}]})
        with self.assertRaises(ValueError):
            lp.save_praxis(self.cfg, {"zip": "80"})
        d = lp.save_praxis(self.cfg, {"zip": "8001", "doctors": [{"title": "Dr. med.", "first_name": "Eva", "name": "Test"}]})
        self.assertEqual(lp.doctor_display(d["doctors"][0]), "Dr. med. Eva Test")

    def test_maintenance_schedule(self):   # Punkt 79
        self.assertEqual(lp.maint_cfg(self.cfg)["mode"], "off")
        self.assertIsNone(lp.maint_next(self.cfg))
        self.cfg.set("maintenance", "mode", "reboot")
        n = lp.maint_next(self.cfg, lp.datetime.datetime(2026, 12, 15, 21, 0))   # Dienstag
        self.assertEqual(n, lp.datetime.datetime(2026, 12, 20, 2, 0))   # Sonntag 02:00
        with self.assertRaises(ValueError):
            lp.maint_set(self.cfg, {"time": "25:00"})
        self.cfg.set("maintenance", "interval", "monthly"); self.cfg.set("maintenance", "monthday", "1")
        self.assertEqual(lp.maint_next(self.cfg, lp.datetime.datetime(2026, 12, 15, 21, 0)), lp.datetime.datetime(2027, 1, 1, 2, 0))
        self.assertIn("LINPRINT-MAINT-OK", lp.maint_script_text())
        self.assertIn("%i", lp.maint_unit_text(self.cfg))
        self.assertIn("linprint-maintenance@security.service", lp.cups_polkit_text())
        self.assertIn(lp.os_info()["family"], ("debian", "other"))

    def test_feature_regroup(self):   # Punkt 55
        g = {k: grp for k, _, _, grp, _, _, _ in lp.FEATURES}
        self.assertEqual(g["web_console"], "Sicherheit")
        self.assertEqual(g["status_page"], "Statusseite")
        self.assertEqual(g["status_check"], "Drucken")
        self.assertNotIn('id="sec-check"', lp.WEB_UI)

    def test_ui_207(self):
        ui = lp.WEB_UI
        for s in ('id="maint-card"', "function maintRun", "function dbgPageList", "function goHome", "function imgShrink",
                  '"E-Mail & Meldungen"', "function pxCheck", "if(d.open)return"):
            self.assertIn(s, ui)
        self.assertNotIn('"goPrinter("+esc(J(', ui)   # Punkt 62
        self.cfg.set("status", "notice_enabled", "false")
        self.assertIn('target="_top"', lp.notice_html(self.cfg, edit=True))   # Punkt 58

    def test_browser_log_count(self):   # Punkt 63
        self.cfg.set("features", "debug_mode", "true"); self.cfg.set("debug", "browser_log", "true")
        with self.assertLogs("linprint", "WARNING") as cm:
            lp.browser_log(self.cfg, [{"kind": "Netzwerk", "msg": "Failed to fetch", "where": "/ui/api/state", "n": 6}])
        self.assertIn("(6×)", cm.output[0])


class V208Tests(Base):
    def test_version(self):
        self.assertGreaterEqual(tuple(map(int, lp.VERSION.split("."))), (2, 0, 8))

    def test_totp_rfc6238(self):   # Punkt 82 – Testvektor RFC 6238 (SHA1, T=59 → 94287082)
        sec = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(lp.totp(sec, 59 // 30), "287082")
        self.assertEqual(lp.tfa_check_code(sec, "287082", 0, now=59), 1)
        self.assertIsNone(lp.tfa_check_code(sec, "287082", 1, now=59))   # nur einmal gültig
        self.assertIsNone(lp.tfa_check_code(sec, "000000", 0, now=59))

    def test_tfa_flow(self):
        self.cfg.set("security", "web_user", "admin")
        self.assertFalse(lp.tfa_enabled(self.cfg))
        s = lp.tfa_setup_start(self.cfg)
        self.assertIn("<svg", s["qr"]); self.assertTrue(s["uri"].startswith("otpauth://totp/"))
        sec = s["secret"].replace(" ", "")
        with self.assertRaises(lp.PrintError):
            lp.tfa_setup_finish(self.cfg, "000000", "t")
        codes = lp.tfa_setup_finish(self.cfg, lp.totp(sec, int(time.time() // 30)), "t")
        self.assertEqual(len(codes), 10)
        self.assertTrue(lp.tfa_enabled(self.cfg))
        self.assertEqual(oct(os.stat(lp.tfa_path(self.cfg)).st_mode & 0o777), "0o600")
        self.assertIsNone(lp.tfa_verify(self.cfg, lp.totp(sec, int(time.time() // 30))))   # schon verbraucht
        self.assertEqual(lp.tfa_verify(self.cfg, codes[0].upper()), "recovery")
        self.assertIsNone(lp.tfa_verify(self.cfg, codes[0]))
        self.assertEqual(lp.tfa_status(self.cfg)["codes_left"], 9)
        tok = lp.tfa_trust_cookie(self.cfg, "admin")[0]
        self.assertTrue(lp.tfa_trusted(self.cfg, "admin", tok)); self.assertFalse(lp.tfa_trusted(self.cfg, "x", tok))
        lp.tfa_forget_devices(self.cfg, "t")
        self.assertFalse(lp.tfa_trusted(self.cfg, "admin", tok))
        self.cfg.set("security", "2fa_required", "true")
        self.assertTrue(lp.tfa_required(self.cfg))
        lp.tfa_reset(self.cfg, "t")
        self.assertFalse(lp.tfa_enabled(self.cfg)); self.assertTrue(lp.tfa_status(self.cfg)["setup_needed"] in (True, False))

    def test_tfa_secret_never_logged(self):
        self.assertNotIn("2fa.json", " ".join(getattr(lp, "BACKUP_FILES", [])))
        self.assertIn("user", lp.CONSOLE_ALLOWED)
        self.assertIn('if os.environ.get("LINPRINT_CONSOLE")', open(lp.__file__, encoding="utf-8").read())

    def test_qr(self):
        for t in ("hi", "otpauth://totp/LinPrint:admin@host?secret=" + "A" * 32 + "&issuer=LinPrint&digits=6&period=30"):
            m = lp.qr_matrix(t)
            self.assertEqual((len(m) - 17) % 4, 0)
            self.assertTrue(m[0][0] and m[6][6] and not m[1][1])   # Suchmuster
        self.assertIn("█", lp.qr_terminal("hi"))

    def test_copyright_and_disk(self):   # Punkte 80/81
        self.assertTrue(lp.copyright_line().startswith("© 2026"))
        self.assertIn("{{copyright}}", lp.LOGIN_HTML)
        d = lp.disk_free()
        self.assertIn("root", d); self.assertIn("low", d)
        sh = lp.maint_script_text()
        self.assertIn("check_space", sh); self.assertIn("500", sh); self.assertIn("Kein Update, kein Neustart", sh)
        self.assertLess(sh.index("check_space"), sh.index("$APT update"))


class V211Tests(unittest.TestCase):
    """2.1.1: Rollenwechsel sicher erkennen (Punkt 8), Linux/Windows über #@plattform getrennt (Punkte 1/2)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = lp.Config(self.tmp)
        self.cfg.save_manual_printers([{"name": "Z", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "zpl"}])
        lp._LAST_PROBLEM.clear()
        lp.ROLL_BUSY.clear()

    def tearDown(self):
        lp.ROLL_BUSY.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_roll_watch_polls_fast_with_zebra(self):
        self.assertTrue(lp.roll_watch(self.cfg))
        self.cfg.set("printers", "roll_catalog", "false")
        self.cfg.set("printers", "calibrate_on_roll", "false")
        self.assertFalse(lp.roll_watch(self.cfg))
        self.cfg.set("printers", "roll_catalog", "true")
        self.cfg.save_manual_printers([{"name": "P", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "passthrough"}])
        self.assertFalse(lp.roll_watch(self.cfg))        # kein Zebra → wie bisher 30 s

    def test_job_waits_while_roll_is_measured(self):
        old = lp.ROLL_WAIT
        lp.ROLL_WAIT = 0.3
        try:
            lp.ROLL_BUSY["Z"] = threading.Event()
            t = time.time(); lp.roll_wait("Z")
            self.assertGreaterEqual(time.time() - t, 0.25)  # wartet (höchstens ROLL_WAIT)
            lp.ROLL_BUSY["Z"].set()
            t = time.time(); lp.roll_wait("Z"); lp.roll_wait("unbekannt")
            self.assertLess(time.time() - t, 0.1)            # gemessen → sofort weiter
        finally:
            lp.ROLL_WAIT = old

    def test_head_open_close_calibrates_and_measures(self):
        calls, geoms = [], []
        orig = (lp.zebra_action, lp.label_geometry, lp.time.sleep)
        lp.zebra_action = lambda p, a: calls.append(a)
        lp.label_geometry = lambda p, max_age=600: geoms.append(max_age) or {"width": 448, "length": 400}
        lp.time.sleep = lambda s: None
        lp._HEAD_CLOSE["Z"] = "feed"                       # Zebra misst beim Schliessen nicht selbst
        try:
            lp.roll_change_check(self.cfg, [{"name": "Z", "status": "Warning", "status_text": "Druckkopf offen"}])
            lp.roll_change_check(self.cfg, [{"name": "Z", "status": "Available", "status_text": "Bereit"}])
            self.assertIn("Z", lp.ROLL_BUSY)
            self.assertTrue(lp.ROLL_BUSY["Z"].wait(3))       # nach dem Messen wieder frei
            self.assertEqual(calls, ["calibrate"])
            self.assertEqual(geoms, [0, 0])                  # frisch gemessen (zweimal, grosse Etiketten)
        finally:
            lp.zebra_action, lp.label_geometry, lp.time.sleep = orig
            lp._HEAD_CLOSE.pop("Z", None)

    def test_measure_error_releases_jobs(self):
        orig = (lp.label_geometry, lp.time.sleep)
        lp.time.sleep = lambda s: None

        def boom(p, max_age=600):
            raise lp.PrintError("nicht erreichbar")
        lp.label_geometry = boom
        self.cfg.set("printers", "calibrate_on_roll", "false")
        try:
            lp.ROLL_BUSY["Z"] = threading.Event()
            lp.after_roll(self.cfg, self.cfg.manual_printers()[0])
            self.assertTrue(lp.ROLL_BUSY["Z"].is_set())      # Fehler → Aufträge nicht blockiert
        finally:
            lp.label_geometry, lp.time.sleep = orig

    def test_platform_parts(self):
        spec_b = importlib.util.spec_from_file_location("lpbuild", os.path.join(HERE, "..", "tools", "build.py"))
        b = importlib.util.module_from_spec(spec_b); spec_b.loader.exec_module(b)
        lin, win = b.build("linux"), b.build("windows")
        self.assertEqual(lin, read(os.path.join(HERE, "..", "linprint.py")))
        self.assertIn("/dev/usb/lp", lin); self.assertNotIn("winspool", lin)
        self.assertIn("winspool.drv", win); self.assertNotIn('glob.glob("/dev/usb/lp*")', win)
        self.assertNotIn("signal.SIGHUP", win)           # gibt es unter Windows nicht
        self.assertIn('DEFAULT_ROOT = os.path.join(_PROGRAMDATA, "LinPrint")', win)
        src = os.path.join(HERE, "..", "src")
        for d, _, files in os.walk(src):
            for n in files:
                if not n.endswith(".py"):
                    continue
                for ln in read(os.path.join(d, n)).splitlines():
                    if ln.startswith("#@plattform "):
                        rel = ln.split(" ", 1)[1].strip()
                        for plat in ("linux", "windows"):
                            self.assertTrue(os.path.exists(os.path.join(src, "plattform", plat, rel)), f"{plat}/{rel} fehlt")
        compile(win, "linprint-windows.py", "exec")


class V211UpdateTests(unittest.TestCase):
    """2.1.1: kein Update bei gleicher Datei (Punkt 5), Plattform in den Release Notes (6), Was ist neu installiert (7)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = lp.Config(self.tmp)
        self.cfg.set("update", "repo", "LinPrint/LinPrint")
        self.orig = lp._http_get

    def tearDown(self):
        lp._http_get = self.orig
        lp.RELEASES_CACHE.update(t=0, list=[])
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _fake(self, codesha):
        rel = {"tag_name": "v9.9.9", "body": "x", "html_url": "h", "prerelease": False,
               "assets": [{"name": "linprint.py", "browser_download_url": "u/linprint.py"},
                          {"name": "linprint.py.codesha256", "browser_download_url": "u/codesha"}]}

        def get(url, limit=0, accept=""):
            return (codesha + "  linprint.py\n").encode() if url == "u/codesha" else json.dumps(rel).encode()
        lp._http_get = get

    def test_code_sha_ignores_version_line(self):
        a = b'#!x\nVERSION = "2.1.0"\nprint(1)\n'
        self.assertEqual(lp.code_sha(a), lp.code_sha(a.replace(b"2.1.0", b"2.1.1")))
        self.assertNotEqual(lp.code_sha(a), lp.code_sha(a.replace(b"print(1)", b"print(2)")))
        spec_b = importlib.util.spec_from_file_location("lpbuild2", os.path.join(HERE, "..", "tools", "build.py"))
        b = importlib.util.module_from_spec(spec_b); spec_b.loader.exec_module(b)
        self.assertEqual(b.code_sha(b.build("linux")), lp.code_sha(open(lp.__file__, "rb").read()))

    def test_same_file_no_update(self):
        self._fake(lp.own_code_sha())
        u = lp.check_update(self.cfg)
        self.assertFalse(u["available"]); self.assertTrue(u["same_code"]); self.assertIn("nur neue Nummer", u["info"])
        self._fake("0" * 64)
        u = lp.check_update(self.cfg)
        self.assertTrue(u["available"]); self.assertFalse(u["same_code"])

    def test_installed_whats_new(self):
        d = lp.installed_notes(self.cfg)
        self.assertEqual(d["current_whats_new"], lp.WHATS_NEW.get(lp.VERSION, []))   # 2.1.4: nur Windows
        self.assertTrue(d["current_url"].endswith(f"/releases/tag/v{lp.VERSION}"))
        lp.RELEASES_CACHE.update(t=time.time(), list=[{"tag": lp.VERSION, "notes": "## Neu"}])
        self.assertEqual(lp.installed_notes(self.cfg)["current_notes"], "## Neu")
        self.assertIn("updCurrent(u)", lp.APP_JS if hasattr(lp, "APP_JS") else read(os.path.join(HERE, "..", "src", "web", "ui", "app.js")))

    def test_release_notes_name_platform(self):
        notes = read(os.path.join(HERE, "..", "docs", f"RELEASE_NOTES_{lp.VERSION}.md"))
        for ln in notes.splitlines():
            if ln.startswith("- ") and not ln.startswith("- Installer"):
                self.assertRegex(ln, r"^- \*\*\[(Linux|Windows|beide)\]\*\*", ln)


class V212RollTests(unittest.TestCase):
    """2.1.2 (Punkt 23): vorschlagen → übernehmen → Testdruck ohne Meldung. Mit einem nachgebauten Zebra, der nach
    jedem Auftrag dessen Länge/Breite (^LL/^PW) meldet statt der eingelegten Rolle."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = lp.Config(self.tmp)
        self.old, lp.SERVE_CFG[0] = lp.SERVE_CFG[0], self.cfg
        self.orig = (lp.Link, lp.zebra_getvars, lp.zebra_action, lp.time.sleep)
        self.z = z = {"width": 448, "length": 256, "real": 256}

        class FakeLink:
            def __init__(s, p, timeout=5):
                pass

            def __enter__(s):
                return s

            def __exit__(s, *a):
                pass

        def action(p, a):
            if a == "calibrate":
                z["length"] = z["real"]
        lp.Link = FakeLink
        lp.zebra_getvars = lambda link, names: {"ezpl.print_width": str(z["width"]), "zpl.label_length": str(z["length"]),
                                                "ezpl.head_close_action": "feed"}
        lp.zebra_action = action
        lp.time.sleep = lambda s: None
        self.reset()

    def reset(self, **kw):
        for d in (lp.MEDIA_SUGGEST, lp.LABEL_WARN, lp.TEST_WIDTH_WARN, lp.ROLL_LEN, lp._LABEL_GEOM, lp._HEAD_CLOSE):
            d.clear()
        self.z.update(width=448, length=256, real=256)
        self.cfg.save_manual_printers([{"name": "Z", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "zpl",
                                        "dpi": 203, "label_fit": "fixed", "fix_mm": "55,31,3,3", **kw}])

    def tearDown(self):
        lp.Link, lp.zebra_getvars, lp.zebra_action, lp.time.sleep = self.orig
        for d in (lp.MEDIA_SUGGEST, lp.LABEL_WARN, lp.TEST_WIDTH_WARN, lp.ROLL_LEN, lp._LABEL_GEOM, lp._HEAD_CLOSE):
            d.clear()
        lp.SERVE_CFG[0] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def p(self):
        return self.cfg.manual_printers()[0]

    def insert(self, mm):
        self.z["real"] = round(mm * 203 / 25.4)
        lp.after_roll(self.cfg, self.p())

    def print_testlabel(self):
        zpl = lp.make_test_zpl("Z", self.cfg).decode()
        self.z["width"], self.z["length"] = int(re.search(r"\^PW(\d+)", zpl).group(1)), int(re.search(r"\^LL(\d+)", zpl).group(1))
        lp._LABEL_GEOM.clear()                       # Zwischenspeicher abgelaufen → Zebra meldet den letzten Auftrag
        lp.label_geometry(self.p(), max_age=0)
        return zpl

    def quiet(self, what):
        self.assertEqual((dict(lp.MEDIA_SUGGEST), dict(lp.LABEL_WARN), dict(lp.TEST_WIDTH_WARN)), ({}, {}, {}), what)

    def test_every_catalog_roll(self):
        for r in lp.roll_catalog(self.cfg):
            key = lp._roll_key(r["w"], r["h"])
            self.reset(fix_mm="55,60,3,3")           # vorher eine andere Rolle
            self.insert(r["h"])
            self.assertEqual(self.p()["fix_mm"], "55,60,3,3", key)            # nichts von selbst umgestellt
            c = next(x for x in lp.MEDIA_SUGGEST["Z"]["choices"] if x["roll"] == key)
            lp.set_printer_label(self.cfg, "Z", fit="fixed", fix=c["fix"], roll=c["roll"])
            for i in range(3):
                zpl = self.print_testlabel()
                self.quiet(f"{key}, Testdruck {i + 1}")
                self.assertLessEqual(int(re.search(r"\^PW(\d+)", zpl).group(1)), 448, key)   # nie breiter als der Druckkopf

    def test_unknown_length(self):
        self.insert(44)
        m = lp.MEDIA_SUGGEST["Z"]
        self.assertEqual((m["choices"], m["roll"]), ([], "57x44"))
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix=m["fix"], roll=m["roll"])
        self.print_testlabel(); self.print_testlabel()
        self.quiet("57x44")

    def test_missed_roll_change_no_loop(self):
        """Wechsel nicht bemerkt, Testdruck im alten Format, übernehmen, Testdruck: der Vorschlag darf nicht zurückkommen."""
        self.z["length"] = 200                       # 25 mm, ohne after_roll
        lp.label_geometry(self.p(), max_age=0)
        c = lp.MEDIA_SUGGEST["Z"]["choices"][0]
        self.z["length"] = 272                       # Testetikett 34 mm im alten Format
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix=c["fix"], roll=c["roll"])
        for i in range(3):
            self.print_testlabel()
            self.quiet(f"Testdruck {i + 1}")
        self.insert(32)                              # echter Wechsel wird weiterhin erkannt
        self.assertIn("Z", lp.MEDIA_SUGGEST)

    def test_suggestion_stays_until_accepted(self):
        self.insert(51)                              # klein → gross; Druck mit altem Format darf den Vorschlag nicht löschen
        self.print_testlabel()
        self.assertIn("Z", lp.MEDIA_SUGGEST)

    def test_back_to_wide_roll(self):
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix="49,24,2.5,2.5", roll="51x25")
        self.insert(25); self.print_testlabel()           # Druckbreite im Zebra jetzt nur noch ca. 51 mm
        self.assertLess(self.z["width"], 420)
        self.insert(32)
        c = lp.MEDIA_SUGGEST["Z"]["choices"][0]
        self.assertEqual(c["roll"], "57x32")
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix=c["fix"], roll=c["roll"])
        self.print_testlabel()
        self.quiet("zurück auf 57 × 32")

    def test_width_guessed_by_211_is_asked_once(self):
        self.reset(fix_mm="55,24,2.5,2.5", roll_mm="57x25")                  # so stellte 2.1.1 selbst um
        self.insert(25)
        c = lp.MEDIA_SUGGEST["Z"]["choices"][0]
        self.assertEqual(c["roll"], "51x25")
        lp.set_printer_label(self.cfg, "Z", fit="fixed", fix=c["fix"], roll=c["roll"])
        self.insert(25); self.print_testlabel()
        self.quiet("bestätigt")
        self.reset(roll_mm="57x32"); self.insert(32)
        self.quiet("Standardrolle fragt nicht")

    def test_measured_length_dropped_when_printer_was_off(self):
        self.insert(32)
        self.assertIn("Z", lp.ROLL_LEN)
        lp.roll_change_check(self.cfg, [{"name": "Z", "status": "Unreachable", "status_text": "Nicht erreichbar"}])
        self.assertNotIn("Z", lp.ROLL_LEN)


class V214WindowsTests(unittest.TestCase):
    """2.1.4: Windows-Datei – holt beim Update nie die Linux-Datei; Linux enthält keine Windows-Teile."""

    @classmethod
    def setUpClass(cls):
        spec_b = importlib.util.spec_from_file_location("lpbuild3", os.path.join(HERE, "..", "tools", "build.py"))
        b = importlib.util.module_from_spec(spec_b); spec_b.loader.exec_module(b)
        cls.tmp = tempfile.mkdtemp()
        path = os.path.join(cls.tmp, "lpwin.py")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(b.build("windows"))
        spec_w = importlib.util.spec_from_file_location("lpwin", path)
        cls.w = importlib.util.module_from_spec(spec_w); spec_w.loader.exec_module(cls.w)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_update_uses_windows_assets_only(self):
        w = self.w
        cfg = w.Config(self.tmp); cfg.set("update", "repo", "LinPrint/LinPrint")
        A = lambda *n: [{"name": x, "browser_download_url": "u/" + x} for x in n]
        rels = [{"tag_name": "v99.2.0", "body": "", "assets": A("linprint.py", "linprint.py.sha256", "linprint_99_all.deb")},
                {"tag_name": "v99.1.0", "body": "", "assets": A("linprint.py", "linprint-windows.py", "linprint-windows.py.sha256", "LinPrint-99.1.0-x64.msi")}]
        orig = w._linux_http_get
        try:
            w._linux_http_get = lambda url, limit=0, accept="": json.dumps(rels).encode()
            got = w.fetch_releases(cfg)
            self.assertEqual([(r["tag"], r["url"], r["sha_url"]) for r in got],
                             [("99.1.0", "u/linprint-windows.py", "u/linprint-windows.py.sha256")])
            w._linux_http_get = lambda url, limit=0, accept="": json.dumps(rels[0]).encode()
            self.assertFalse(w.check_update(cfg)["available"])       # Release ohne Windows-Datei → kein Update
        finally:
            w._linux_http_get = orig

    def test_features(self):
        self.assertTrue(any(f[0] == "tray" for f in self.w.FEATURES))
        self.assertFalse(any(f[0] == "tray" for f in lp.FEATURES))
        self.assertNotIn("winreg", read(os.path.join(HERE, "..", "linprint.py")))
        self.assertIn(self.w.VERSION, self.w.WHATS_NEW)

    def test_doctor_has_no_linux_checks(self):
        cfg = self.w.Config(self.tmp); self.w.ensure_layout(cfg)
        checks = self.w.doctor(cfg)
        self.assertFalse({"systemd", "Dienst-Benutzer"} & {c["check"] for c in checks})
        self.assertFalse([c for c in checks if c["level"] == "info"])


class V215Tests(unittest.TestCase):
    """2.1.5: Zugangsdatei nach dem Passwortwechsel, Suche mit Zwischenergebnissen/Abbruch, doctor ohne avahi."""

    def test_access_file_removed_when_password_changed(self):
        root = tempfile.mkdtemp(); cfg = lp.Config(root); f = os.path.join(root, "zugang.txt")
        orig = lp.ACCESS_FILE; lp.ACCESS_FILE = f
        try:
            lp.set_account(cfg, "admin", "Gg5h-Test-1234")
            with open(f, "w", encoding="utf-8") as h:
                h.write("| Benutzer:  admin |\n| Passwort:  Gg5h-Test-1234 |\n")
            self.assertFalse(lp.access_file_cleanup(cfg)); self.assertTrue(os.path.exists(f))
            lp.set_account(cfg, "admin", "neues-Passwort-1")
            self.assertTrue(lp.access_file_cleanup(cfg)); self.assertFalse(os.path.exists(f))
            self.assertFalse(lp.access_file_cleanup(cfg))
        finally:
            lp.ACCESS_FILE = orig

    def test_discovery_streams_and_cancels(self):
        cfg = lp.Config(tempfile.mkdtemp()); d = lp.Discovery(); seen, go = [], threading.Event()
        def fake(cfg, subnets, scan, progress, total, networks, found, cancelled, step):
            total(3); step("net"); progress(); found({"key": "1", "title": "A"}); seen.append(1); go.wait(5)
            seen.append(cancelled()); found({"key": "2", "title": "B"}); return [{"key": "3"}]
        orig = lp.discover; lp.discover = fake
        try:
            self.assertTrue(d.start(cfg)); 
            for _ in range(100):
                if seen: break
                time.sleep(0.02)
            s = d.snapshot(); self.assertEqual([r["key"] for r in s["results"]], ["1"]); self.assertTrue(s["running"])
            d.cancel(); self.assertFalse(d.snapshot()["running"]); go.set(); time.sleep(0.2)
            self.assertEqual(seen, [1, True]); self.assertEqual([r["key"] for r in d.snapshot()["results"]], ["1"])
            self.assertTrue(d.start(cfg)); time.sleep(0.3); self.assertEqual([r["key"] for r in d.snapshot()["results"]], ["3"])
        finally:
            lp.discover = orig

    def test_no_redirect_to_closed_https_port(self):
        cfg = lp.Config(tempfile.mkdtemp()); got = []
        h = type("H", (), {"tls": False, "cfg": cfg, "headers": {"Host": "127.0.0.1:33600"}, "path": "/", "redirect": lambda s, u: got.append(u)})()
        old = dict(lp.RUNNING_PORTS)
        try:
            lp.RUNNING_PORTS.clear(); lp.RUNNING_PORTS["Web"] = [33600]
            self.assertFalse(lp.WebHandler.maybe_redirect_https(h))
            lp.RUNNING_PORTS["Web"] = [33600, 33601]
            self.assertTrue(lp.WebHandler.maybe_redirect_https(h)); self.assertEqual(got, ["https://127.0.0.1:33601/"])
        finally:
            lp.RUNNING_PORTS.clear(); lp.RUNNING_PORTS.update(old)

    def test_new_printer_listed_at_once(self):
        cfg = lp.Config(tempfile.mkdtemp()); lp.ensure_layout(cfg); old = dict(lp.STATUS_CACHE)
        A = {"name": "A", "conn": "network", "ip": "127.0.0.1", "port": "1", "language": "zpl", "dpi": "203"}
        try:
            lp.STATUS_CACHE.update(printers=[{"name": "A", "status": "Unreachable", "status_text": "x"}], time=time.time())
            cfg.save_manual_printers([A, dict(A, name="B")]); lp.printers_changed(cfg)
            self.assertEqual([(p["name"], p["status"]) for p in lp.STATUS_CACHE["printers"]], [("A", "Unreachable"), ("B", "Available")])
            orig = lp.all_printers   # Abfrage lief schon, als C dazukam: ihr altes Ergebnis zählt nicht
            def slow(c, check=True, zebra=False):
                r = orig(c, False, False)
                if check:
                    cfg.save_manual_printers([A, dict(A, name="C")]); lp.all_printers = orig; lp.printers_changed(cfg)
                return r
            lp.all_printers = slow; lp._refresh_status(cfg)
            self.assertEqual([p["name"] for p in lp.STATUS_CACHE["printers"]], ["A", "C"])
        finally:
            lp.STATUS_CACHE.clear(); lp.STATUS_CACHE.update(old)

    def test_doctor_prints_info_level(self):
        orig = lp.doctor; lp.doctor = lambda cfg: [{"level": "info", "check": "Bonjour-Suche", "detail": "nicht installiert"}]
        try:
            with self.assertRaises(SystemExit) as e:
                lp.cmd_doctor(None, type("A", (), {})())
            self.assertEqual(e.exception.code, 0)
        finally:
            lp.doctor = orig

    def test_msi_start_keeps_downgrade(self):
        src = read(os.path.join(HERE, "..", "packaging", "windows", "linprint-start.py"))
        d = tempfile.mkdtemp(); app = os.path.join(d, "app"); os.mkdir(app); ns = {"os": os, "re": re, "shutil": shutil}
        ship, tgt = os.path.join(app, "linprint.py"), os.path.join(d, "linprint.py")
        ns.update(ROOT=d, APP=app, SHIPPED=ship, TARGET=tgt)
        exec(src[src.index("def version("):src.index("def guard(")], ns)
        def put(p, v):
            with open(p, "w") as f: f.write(f'VERSION = "{v}"\n')
        ver = lambda: ns["version"](tgt)
        put(ship, "2.1.6"); ns["install_files"](); self.assertEqual(ver(), (2, 1, 6))       # Neuinstallation
        put(tgt, "2.1.5"); ns["install_files"](); self.assertEqual(ver(), (2, 1, 5))        # Downgrade im Browser bleibt
        put(ship, "2.1.7"); ns["install_files"](); self.assertEqual(ver(), (2, 1, 7))       # neue .msi
        put(tgt, "2.1.9"); put(ship, "2.1.8"); ns["install_files"](); self.assertEqual(ver(), (2, 1, 9))   # neuer als die .msi
        with open(tgt, "w") as f: f.write("kaputt")
        ns["install_files"](); self.assertEqual(ver(), (2, 1, 8))


class V215WindowsTests(V214WindowsTests):
    def _with(self, rels, fn):
        w = self.w; orig = w._linux_http_get
        w._linux_http_get = lambda url, limit=0, accept="": json.dumps(rels).encode()
        try:
            return fn()
        finally:
            w._linux_http_get = orig

    def test_no_stable_windows_release(self):
        w = self.w; cfg = w.Config(tempfile.mkdtemp())
        self.assertEqual(w.update_channel(cfg), "test")
        A = lambda *n: [{"name": x, "browser_download_url": "u/" + x} for x in n]
        rels = [{"tag_name": "v99.1", "prerelease": True, "assets": A("linprint-windows.py")}, {"tag_name": "v98.0", "prerelease": False, "assets": A("linprint.py")}]
        cfg.set("update", "channel", "stable")
        u = dict(self._with(rels, lambda: w.check_update(cfg)))
        self.assertTrue(u["switch_test"]); self.assertFalse(u["error"]); self.assertFalse(u["available"])
        rels[1]["assets"] = A("linprint.py", "linprint-windows.py")
        u = dict(self._with(rels, lambda: w.check_update(cfg)))
        self.assertEqual((u["latest"], u["available"], u["switch_test"], u["url"]), ("98.0", True, False, "u/linprint-windows.py"))
        cfg.set("update", "channel", "test")
        self.assertEqual(self._with(rels, lambda: w.check_update(cfg))["latest"], "99.1")

    def test_texts_without_cups_and_sudo(self):
        w = self.w
        self.assertNotIn("sudo linprint", w.WEB_UI); self.assertNotIn("(CUPS)", w.WEB_UI)
        self.assertNotIn('onclick="cupsRemove()"', w.WEB_UI)
        self.assertIn("Büro-Drucker (Windows)", w.WEB_UI)
        self.assertIn("Büro-Drucker (Windows)", w.I18N_BUILTIN["en"])
        self.assertIn("(Windows)", w.FEATURE_KEYS["cups"][4])
        self.assertIn("sudo linprint", lp.WEB_UI)
        self.assertEqual(str(w.PrintError("bitte mit sudo ausführen:  sudo linprint x")), "bitte als Administrator ausführen:  linprint x")

    def test_msi_hint(self):
        w = self.w; cfg = w.Config(tempfile.mkdtemp()); orig = w.INSTALL_DIR; w.INSTALL_DIR = tempfile.mkdtemp()
        try:
            self.assertEqual(w.update_platform_info(cfg), {})
            os.mkdir(os.path.join(w.INSTALL_DIR, "app"))
            for v, exp in (("2.1.4", "2.1.4"), (w.MSI_MIN, None)):
                with open(os.path.join(w.INSTALL_DIR, "app", "linprint.py"), "w") as f: f.write(f'VERSION = "{v}"\n')
                self.assertEqual(w.update_platform_info(cfg).get("msi", {}).get("installed"), exp)
        finally:
            w.INSTALL_DIR = orig

    def test_windows_printers_only_when_chosen(self):
        """Punkte 34/35: nichts von selbst übernehmen, virtuelle weg, Zebra an LPT1: zu den Etikettendruckern."""
        w = self.w; root = tempfile.mkdtemp(); cfg = w.Config(root); w.ensure_layout(cfg)
        P = lambda n, port, drv="", st="Normal", host="", d=False: {"name": n, "port": port, "driver": drv, "status": st, "host": host, "keep": False, "default": d}
        wins = [P("NPI907259 (HP LaserJet CM1415fnw)", "WSD-fa4b", "HP LaserJet CM1415fnw", "Offline"), P("PDF-XChange Lite", "PXCL"), P("PDF24", "\\\\.\\pipe\\PDFPrint"),
                P("ZDesigner ZD411-203dpi ZPL", "LPT1:", "ZDesigner ZD411-203dpi ZPL"), P("Zebra USB", "USB001", "ZDesigner ZD410"),
                P("Brother Labor", "IP_10.0.0.9", "Brother HL-L2350DW", host="10.0.0.9", d=True), P("Fax", "SHRFAX:"), P("Etwas (umgeleitet 2)", "TS003")]
        orig = (w._win_printers, w.cups_available, w.SERVE_CFG[0], w._linux_discover)
        w._win_printers = lambda max_age=5: wins; w.cups_available = lambda: True; w.SERVE_CFG[0] = cfg
        try:
            w.win_choice_init(cfg)
            self.assertEqual((w.cups_printers(), w.cups_device_uris(), w.cups_default()), ([], {}, ""))
            seen = []; res = w.discover(cfg, scan=False, found=seen.append)
            by = {e["title"]: e for e in res}
            self.assertEqual(set(by), {"NPI907259 (HP LaserJet CM1415fnw)", "Brother Labor", "ZDesigner ZD411-203dpi ZPL", "ZDesigner ZD410"})
            self.assertEqual({e["title"] for e in seen}, set(by))
            self.assertEqual(by["NPI907259 (HP LaserJet CM1415fnw)"]["note"], "nicht verbunden")
            z = by["ZDesigner ZD411-203dpi ZPL"]
            self.assertTrue(z["label"]); self.assertEqual(z["suggest"], "raw"); self.assertIn("LPT1:", z["note"]); self.assertFalse(by["ZDesigner ZD410"].get("note"))
            self.assertNotIn("Brother Labor", {e["title"] for e in w.discover(cfg, scan=False, gentle=True)})
            self.assertRaises(w.PrintError, w.cups_add, "PDF24", "")
            self.assertEqual(w.cups_add("Brother Labor", "windows"), "Brother Labor")
            self.assertTrue(cfg.getbool("cups", "enabled")); self.assertEqual(w.cups_default(), "Brother Labor")
            self.assertEqual([(p["name"], p["status_text"]) for p in w.cups_printers()], [("Brother Labor", "Bereit")])
            self.assertEqual({e["title"]: e["configured"] for e in w.discover(cfg, scan=False)}["Brother Labor"], "Brother Labor")
            w.cups_add("NPI907259 (HP LaserJet CM1415fnw)", ""); self.assertIn("Nicht verbunden", [p["status_text"] for p in w.cups_printers()])
            wins.pop(0); self.assertIn("In Windows nicht mehr vorhanden", [p["status_text"] for p in w.cups_printers()])
            cfg.set("printers", "document", "Brother Labor"); w.cups_remove("Brother Labor")
            self.assertEqual(cfg.get("printers", "document"), ""); self.assertNotIn("Brother Labor", w.win_chosen())
            os.remove(w.win_choice_path()); cfg.set("printers", "document", "Brother Labor"); w.win_choice_init(cfg)
            self.assertEqual(w.win_chosen(), ["Brother Labor"])
        finally:
            w._win_printers, w.cups_available, w.SERVE_CFG[0], w._linux_discover = orig


class V216UserTests(Base):
    """Punkt 36: mehrere Benutzer mit Rollen – Schutz im Server, nicht nur in der Oberfläche."""

    def setUp(self):
        super().setUp()
        import threading
        lp.set_account(self.cfg, "admin", "Haupt-1234")
        self.cfg.set("network", "https_enabled", "false"); self.cfg.save()
        h = type("W", (lp.WebHandler,), {"cfg": self.cfg})
        srv = lp.make_server("127.0.0.1", 0, h); self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))

    def req(self, tok, method, path, body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        h = {"Cookie": f"linprint_session={tok}"}
        if body is not None:
            h["Content-Type"] = "application/json"
        c.request(method, path, body=None if body is None else json.dumps(body), headers=h)
        r = c.getresponse(); d = r.read(); c.close()
        try:
            return r.status, json.loads(d)
        except ValueError:
            return r.status, {}

    def on(self):
        self.cfg.set("features", "multi_user", "true"); self.cfg.save()

    def test_off_by_default(self):
        self.assertFalse(lp.users_on(self.cfg))
        t = lp.make_session(self.cfg, "admin")
        self.assertEqual(self.req(t, "POST", "/ui/api/users/add", {"user": "anna"})[1]["ok"], False)
        pw = lp.user_add(self.cfg, "anna")
        self.assertIsNone(lp.user_login(self.cfg, "anna", pw))     # Schalter aus → kein Login
        self.on(); self.assertTrue(lp.user_login(self.cfg, "anna", pw))
        s = lp.make_session(self.cfg, "anna"); self.assertEqual(lp.check_session(self.cfg, s), "anna")
        self.cfg.set("features", "multi_user", "false"); self.assertIsNone(lp.check_session(self.cfg, s))
        self.assertEqual(lp.check_session(self.cfg, t), "admin")

    def test_store(self):
        self.on(); pw = lp.user_add(self.cfg, "Anna", "Anna Muster")
        with open(lp.users_path(self.cfg), encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn(pw, raw); self.assertEqual(os.stat(lp.users_path(self.cfg)).st_mode & 0o777, 0o600)
        self.assertNotIn("hash", json.dumps(lp.users_list(self.cfg)))
        for bad in ("anna", "ADMIN", "-", "a|b", "x", "", "a b"):
            self.assertRaises(lp.PrintError, lp.user_add, self.cfg, bad)
        self.assertRaises(lp.PrintError, lp.user_add, self.cfg, "ok1", "", "root")
        for f in (lp.user_delete, lp.user_reset_password):
            self.assertRaises(lp.PrintError, f, self.cfg, "admin")
        self.assertRaises(lp.PrintError, lp.user_lock, self.cfg, "admin", True)
        self.assertIsNone(lp.user_login(self.cfg, "gibtsnicht", "x")); self.assertIsNone(lp.user_login(self.cfg, "Anna", ""))

    def test_sessions_end(self):
        self.on(); lp.user_add(self.cfg, "a1"); lp.user_add(self.cfg, "a2")
        s1, s2 = lp.make_session(self.cfg, "a1"), lp.make_session(self.cfg, "a2")
        self.assertIsNone(lp.check_session(self.cfg, base64.urlsafe_b64encode(base64.urlsafe_b64decode(s1).replace(b"a1", b"a2", 1)).decode()))
        lp.user_reset_password(self.cfg, "a1")
        self.assertIsNone(lp.check_session(self.cfg, s1)); self.assertEqual(lp.check_session(self.cfg, s2), "a2")
        lp.user_lock(self.cfg, "a2", True); self.assertIsNone(lp.check_session(self.cfg, s2))
        lp.user_lock(self.cfg, "a2", False); self.assertEqual(lp.check_session(self.cfg, s2), "a2")
        lp.user_delete(self.cfg, "a2"); self.assertIsNone(lp.check_session(self.cfg, s2))

    def test_first_password(self):
        self.on(); pw = lp.user_add(self.cfg, "anna"); t = lp.make_session(self.cfg, "anna")
        self.assertTrue(self.req(t, "GET", "/ui/api/state")[1]["must_change"])
        st, r = self.req(t, "POST", "/ui/api/test", {"printer": "x"}); self.assertEqual((st, r.get("must_change")), (403, True))
        self.assertFalse(self.req(t, "POST", "/ui/api/account", {"current": pw, "password": pw, "password2": pw})[1]["ok"])
        self.assertTrue(self.req(t, "POST", "/ui/api/account", {"user": "admin2", "current": pw, "password": "Neues-9876", "password2": "Neues-9876"})[1]["ok"])
        self.assertTrue(lp.user_login(self.cfg, "anna", "Neues-9876")); self.assertEqual(self.cfg.get("security", "web_user"), "admin")
        self.assertTrue(lp.user_login(self.cfg, "admin", "Haupt-1234")); self.assertIsNone(lp.check_session(self.cfg, t))

    def test_role_default_deny(self):
        """Jeder Pfad im Quelltext ausser den erlaubten muss für „Benutzer“ 403 liefern."""
        self.on(); lp.user_add(self.cfg, "anna"); lp.user_set_password(self.cfg, "anna", "Neues-9876")
        t = lp.make_session(self.cfg, "anna")
        src = open(lp.__file__, encoding="utf-8").read()
        paths = {p for p in re.findall(r'"(/ui/api/[a-z0-9_/]+?)/?"', src)}
        self.assertGreater(len(paths), 60)
        before = open(self.cfg.path, encoding="utf-8").read() if hasattr(self.cfg, "path") else ""
        for p in sorted(paths):
            if p not in lp.USER_POST:
                st, r = self.req(t, "POST", p, {}); self.assertEqual(st, 403, p); self.assertTrue(r.get("forbidden"), p)
            if p not in lp.USER_GET:
                st, _ = self.req(t, "GET", p); self.assertEqual(st, 403, p)
        for p, d in (("/ui/api/zebra/action", {"action": "reset"}), ("/ui/api/queue", {"action": "clear"}), ("/ui/api/queue", {"action": "delete"}),
                     ("/ui/api/preview", {"data": "x"}), ("/ui/api/printers/label", {"name": "Labor", "fit": "fixed", "fix": "1,1,1,1"}),
                     ("/ui/api/users/add", {"user": "x1", "role": "admin"}), ("/ui/api/features", {"changes": {"web_console": True}})):
            self.assertEqual(self.req(t, "POST", p, d)[0], 403, p)
        for p in ("//ui/api/users", "/ui/api/users/", "/ui/api/../api/users", "/ui/api/state/../users", "/ui/API/users"):
            self.assertIn(self.req(t, "GET", p)[0], (403, 404), p)
        if before:
            self.assertEqual(open(self.cfg.path, encoding="utf-8").read(), before)
        self.assertEqual([u["user"] for u in lp.users_load(self.cfg)], ["anna"])

    def test_state_filtered(self):
        self.on(); self.cfg.set("security", "api_allow", "10.99.0.0/16"); self.cfg.save()
        lp.user_add(self.cfg, "anna"); lp.user_set_password(self.cfg, "anna", "Neues-9876")
        a = self.req(lp.make_session(self.cfg, "admin"), "GET", "/ui/api/state")[1]
        u = self.req(lp.make_session(self.cfg, "anna"), "GET", "/ui/api/state")[1]
        self.assertEqual((a["role"], u["role"], a["main_account"], u["main_account"]), ("admin", "user", True, False))
        self.assertEqual(set(a), set(u)); self.assertNotIn("10.99.0.0", json.dumps(u))

    def test_admin_api(self):
        self.on(); t = lp.make_session(self.cfg, "admin")
        r = self.req(t, "POST", "/ui/api/users/add", {"user": "chef", "role": "admin", "name": "Chef"})[1]
        self.assertTrue(r["ok"]); lp.user_set_password(self.cfg, "chef", "Neues-9876")
        c = lp.make_session(self.cfg, "chef")
        self.assertEqual(self.req(c, "GET", "/ui/api/users")[0], 200)
        for a in ("lock", "delete", "password", "save", "2fa_reset"):
            self.assertFalse(self.req(c, "POST", "/ui/api/users/" + a, {"user": "admin", "on": True, "role": "user"})[1]["ok"], a)
            self.assertFalse(self.req(c, "POST", "/ui/api/users/" + a, {"user": "chef", "on": True, "role": "user"})[1]["ok"], a)
        self.assertFalse(self.req(c, "POST", "/ui/api/features", {"changes": {"multi_user": False}})[1]["ok"]); self.assertTrue(lp.users_on(self.cfg))
        self.assertTrue(self.req(t, "POST", "/ui/api/users/save", {"user": "chef", "role": "user"})[1]["ok"])
        self.assertEqual(self.req(c, "GET", "/ui/api/users")[0], 403)      # Rolle gilt sofort
        log_ = json.dumps(lp.read_audit(self.cfg, "", 50)) if lp.read_audit(self.cfg, "", 50) else ""
        self.assertNotIn(r["password"], log_)

    def test_2fa_per_user(self):
        self.on(); lp.user_add(self.cfg, "anna")
        sec = lp.tfa_setup_start(self.cfg, "anna")["secret"].replace(" ", "")
        lp.tfa_setup_finish(self.cfg, lp.totp(sec, int(time.time() // 30)), "anna", "anna")
        self.assertTrue(lp.tfa_enabled(self.cfg, "anna")); self.assertFalse(lp.tfa_enabled(self.cfg)); self.assertFalse(lp.tfa_enabled(self.cfg, "admin"))
        p = lp.tfa_path(self.cfg, "anna"); lp.user_delete(self.cfg, "anna"); self.assertFalse(os.path.exists(p))

    def test_factory_reset(self):
        self.on(); lp.user_add(self.cfg, "anna"); t = lp.make_session(self.cfg, "admin")
        self.cfg.save_manual_printers([{"name": "Labor", "conn": "network", "ip": "127.0.0.9", "port": "9100", "language": "zpl", "dpi": "203"}])
        orig = lp.do_restart; lp.do_restart = lambda *a, **k: "ok"
        try:
            self.assertFalse(self.req(t, "POST", "/ui/api/factory_reset", {"password": "falsch"})[1]["ok"]); self.assertTrue(self.cfg.manual_printers())
            r = self.req(t, "POST", "/ui/api/factory_reset", {"password": "Haupt-1234"})[1]
        finally:
            lp.do_restart = orig
        self.assertTrue(r["ok"], r); self.assertTrue(r["backup"])
        c = lp.Config(self.cfg.root)
        self.assertEqual((c.manual_printers(), lp.users_load(c), lp.users_on(c)), ([], [], False))
        self.assertTrue(lp.user_login(c, "admin", "Haupt-1234")); self.assertFalse(c.getbool("features", "debug_mode"))


class V216WindowsTests(V214WindowsTests):
    def test_installer_ports(self):
        """Ports aus dem Setup: übernehmen, wenn gewählt – unveränderte Vorgaben und Unsinn ändern nichts."""
        w = self.w; cfg = w.Config(tempfile.mkdtemp()); w.ensure_layout(cfg)
        g = lambda: ",".join(cfg.get("network", k) for k in ("api_port_http", "api_port_https", "web_port_http", "web_port_https"))
        self.assertTrue(w.installer_ports(cfg, "28598,28599,28600,28601")); self.assertEqual(g(), "28598,28599,28600,28601")
        for v in ("33598,33599,33600,33601", "", None, "1,2,3,4", "28598,28598,28600,28601", "28598,28599,28600", "a,b,c,d", "99999,28599,28600,28601"):
            self.assertFalse(w.installer_ports(cfg, v), v); self.assertEqual(g(), "28598,28599,28600,28601")

    def test_factory_and_users(self):
        w = self.w; cfg = w.Config(tempfile.mkdtemp()); w.ensure_layout(cfg)
        w.set_account(cfg, "admin", "Haupt-1234"); cfg.set("features", "multi_user", "true"); cfg.save()
        w.user_add(cfg, "anna"); w._win_choice_save(cfg, []) if hasattr(w, "_win_choice_save") else None
        w.factory_reset(cfg, "admin")
        self.assertEqual((w.users_load(cfg), w.users_on(cfg)), ([], False))
        self.assertTrue(w.user_login(cfg, "admin", "Haupt-1234"))

# --- Windows (2.1.1): Pfade unter C:\ProgramData\LinPrint ------------------------------------------------
PLATFORM = "windows"
_PROGRAMDATA = os.environ.get("ProgramData") or r"C:\ProgramData"
DEFAULT_ROOT = os.path.join(_PROGRAMDATA, "LinPrint")
SERVICE_USER = ""                                        # Windows: der Dienst läuft als LocalSystem
RAM_LOG_DIR = os.path.join(DEFAULT_ROOT, "logs")         # kein /run – SD-Schutz gibt es unter Windows nicht
_UNUSED = os.path.join(DEFAULT_ROOT, "_nicht_verwendet")   # Linux-Dateien (systemd, dpkg) gibt es hier nie
JOURNALD_DROPIN = os.path.join(_UNUSED, "journald.conf")
UNIT_PATH = os.path.join(_UNUSED, "linprint.service")
WRAPPER_PATH = os.path.join(DEFAULT_ROOT, "linprint.cmd")
DPKG_LIST = os.path.join(_UNUSED, "dpkg.list")
ACCESS_FILE = os.path.join(DEFAULT_ROOT, "linprint-zugang.txt")
SERVICE_NAME = "LinPrint"
# Programmordner der .msi (C:\Program Files\LinPrint): python\python.exe → zwei Ebenen höher. Dort liegen die
# mitgelieferten Hilfsprogramme (bin\: pdftoppm, linprint-pdfprint, resvg, openssl) – kein Zusatzpaket nötig.
INSTALL_DIR = os.environ.get("LINPRINT_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))
BIN_DIR = os.path.join(INSTALL_DIR, "bin")
SERVICE_EXE = os.path.join(BIN_DIR, "linprint-service.exe")                # Dienst-Starter (packaging/windows)
PDFPRINT_EXE = os.path.join(BIN_DIR, "linprint-pdfprint.exe")              # PDF an Windows-Drucker (PDFium)
REG_KEY = r"SOFTWARE\LinPrint"                                             # Adresse und Schalter für das Tray-Symbol
if os.name == "nt" and os.path.isdir(BIN_DIR):
    # python\\ dazu: dort liegt vcruntime140.dll, die openssl und resvg brauchen (fehlt auf frischen Windows-Servern)
    os.environ["PATH"] = os.pathsep.join([BIN_DIR, os.path.join(INSTALL_DIR, "python"), os.environ.get("PATH", "")])
    os.environ.setdefault("OPENSSL_CONF", os.path.join(BIN_DIR, "openssl.cnf"))
    if os.path.exists(os.path.join(BIN_DIR, "cacert.pem")):   # frisches Windows kennt evtl. das GitHub-Stammzertifikat nicht
        os.environ.setdefault("SSL_CERT_FILE", os.path.join(BIN_DIR, "cacert.pem"))
for _s in (sys.stdout, sys.stderr):   # Ausgabe in Datei/Konsole der Weboberfläche: immer UTF-8
    try:
        if _s is not None and not _s.isatty():
            _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):
        pass

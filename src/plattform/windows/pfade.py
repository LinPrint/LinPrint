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
BIN_DIR = os.path.join(DEFAULT_ROOT, "bin")                                # Hilfsprogramme (ab 2.1.4 im Installer)
SERVICE_EXE = os.path.join(BIN_DIR, "linprint-service.exe")                # Dienst-Wrapper (WinSW)
SUMATRA_EXE = os.path.join(BIN_DIR, "SumatraPDF.exe")                      # PDF an Windows-Drucker

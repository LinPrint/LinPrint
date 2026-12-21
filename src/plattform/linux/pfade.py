DEFAULT_ROOT = "/opt/linprint"
SERVICE_USER = "linprint"
RAM_LOG_DIR = "/run/linprint"
JOURNALD_DROPIN = "/etc/systemd/journald.conf.d/linprint-sd.conf"
UNIT_PATH = "/etc/systemd/system/linprint.service"
WRAPPER_PATH = "/usr/local/bin/linprint"
DPKG_LIST = "/var/lib/dpkg/info/linprint.list"   # vorhanden = als .deb-Paket installiert
ACCESS_FILE = "/root/linprint-zugang.txt"        # Zugangsdaten nach der Paket-Installation

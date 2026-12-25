"""LinPrint unter Windows starten (aufgerufen von linprint-service.exe, läuft als SYSTEM).

Liegt im Programmordner und wird von Updates nicht verändert: sichert den Datenordner, legt linprint.py dort ab,
rollt ein Update zurück, das nicht startet (Wächter), und startet LinPrint."""
import ctypes
import os
import re
import runpy
import shutil
import subprocess
import sys
import time

APP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ["LINPRINT_ROOT"]
TARGET = os.path.join(ROOT, "linprint.py")
SHIPPED = os.path.join(APP, "linprint.py")
SYSTEM, ADMINS = "S-1-5-18", "S-1-5-32-544"
SYS32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, creationflags=0x08000000, timeout=300)


def owner_sid(path):
    """Besitzer eines Ordners als SID (GetNamedSecurityInfo)."""
    adv, k32 = ctypes.WinDLL("advapi32"), ctypes.WinDLL("kernel32")
    P = ctypes.c_void_p
    adv.GetNamedSecurityInfoW.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.c_ulong, P, P, P, P, P]
    adv.ConvertSidToStringSidW.argtypes = [P, P]
    k32.LocalFree.argtypes = [P]
    sid, sd, txt = P(), P(), ctypes.c_wchar_p()
    if adv.GetNamedSecurityInfoW(path, 1, 1, ctypes.byref(sid), None, None, None, ctypes.byref(sd)):
        return ""
    adv.ConvertSidToStringSidW(sid, ctypes.byref(txt))
    out = txt.value or ""
    k32.LocalFree(ctypes.cast(txt, P))
    k32.LocalFree(sd)
    return out


def secure_root():
    """Datenordner nur für SYSTEM und Administratoren: linprint.py läuft als SYSTEM, darin stehen auch Schlüssel.
    Hat ihn ein normaler Benutzer angelegt (ProgramData darf jeder), wird er beiseitegestellt und nie benutzt."""
    if os.path.lexists(ROOT):
        link = os.path.islink(ROOT) or os.path.isjunction(ROOT)
        if link or not os.path.isdir(ROOT) or owner_sid(ROOT) not in (SYSTEM, ADMINS):
            os.rename(ROOT, f"{ROOT}.fremd-{int(time.time())}")
            print("Datenordner gehörte einem normalen Benutzer – beiseitegestellt, neuer Ordner angelegt")
    fresh = not os.path.isdir(ROOT)
    if fresh:
        os.mkdir(ROOT)
    icacls = os.path.join(SYS32, "icacls.exe")
    r = run(icacls, ROOT, "/inheritance:r", "/grant:r", f"*{SYSTEM}:(OI)(CI)F", f"*{ADMINS}:(OI)(CI)F")
    if r.returncode:
        raise SystemExit("Rechte des Datenordners nicht gesetzt: " + (r.stdout + r.stderr).decode("mbcs", "replace"))
    if fresh:
        run(icacls, ROOT, "/setowner", f"*{ADMINS}")


def version(path):
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r'^VERSION = "([^"]+)"', f.read(20000), re.M)
        return tuple(int(x) for x in re.findall(r"\d+", m.group(1)))
    except (OSError, AttributeError, ValueError):
        return ()


def shipped_mark():
    """Kennzeichen der mitgelieferten Datei: Version und Zeitpunkt der Installation."""
    try:
        return "%s %d" % (".".join(map(str, version(SHIPPED))), os.stat(SHIPPED).st_ctime)
    except OSError:
        return ""


def install_files():
    """Neuere Version aus der .msi einmal übernehmen. Danach gilt, was in der Weboberfläche gewählt wird – auch ein
    Downgrade unter die Version der .msi bleibt (ab 2.1.5), bis eine .msi neu installiert wird."""
    mark, now = os.path.join(ROOT, "msi-version.txt"), shipped_mark()
    try:
        with open(mark, encoding="utf-8") as f:
            seen = f.read().strip()
    except OSError:
        seen = ""
    if not version(TARGET) or (seen != now and version(SHIPPED) > version(TARGET)):
        shutil.copyfile(SHIPPED, TARGET + ".tmp")
        os.replace(TARGET + ".tmp", TARGET)
        for old in (TARGET + ".bak", os.path.join(ROOT, "update-pending.json")):
            if os.path.exists(old):
                os.remove(old)
    if seen != now:
        with open(mark, "w", encoding="utf-8") as f:
            f.write(now)
    docs = os.path.join(APP, "docs")
    if os.path.isdir(docs):
        shutil.copytree(docs, os.path.join(ROOT, "docs"), dirs_exist_ok=True, copy_function=shutil.copyfile)


def guard():
    """Wächter: rollt ein Update zurück, das nach mehreren Startversuchen nicht läuft."""
    path = os.path.join(ROOT, "linprint-guard.py")
    if os.path.exists(os.path.join(ROOT, "update-pending.json")) and os.path.exists(path):
        r = subprocess.run([sys.executable, "-X", "utf8", path], capture_output=True, creationflags=0x08000000, timeout=60)
        print(r.stdout.decode("utf-8", "replace").strip())


if __name__ == "__main__":
    secure_root()
    install_files()
    guard()
    sys.stdout.flush()
    sys.argv = [TARGET, "--root", ROOT, "run"]
    runpy.run_path(TARGET, run_name="__main__")

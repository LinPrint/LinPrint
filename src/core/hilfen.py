# ==========================================================================
# Hilfsfunktionen
# ==========================================================================

def _run(cmd, timeout=20, input_bytes=None):
    env = dict(os.environ, LANG="C", LC_ALL="C")
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env, input=input_bytes)


def _out(r):
    return (r.stdout + r.stderr).decode("utf-8", "replace").strip()


#@plattform system.py


def storage_text(cfg):
    kind = root_storage()
    on = cfg.getbool("system", "sd_protect")
    if kind == "sd":
        return ("SD-Karte, Schutz aktiv" if on else "SD-Karte, Schutz aus"), ("ok" if on else "warn")
    if kind == "ssd":
        return ("SSD/Festplatte" + (", Schutz aktiv" if on else "")), "ok"
    return ("unbekannt" + (", Schutz aktiv" if on else "")), "ok"


#@plattform geraet.py



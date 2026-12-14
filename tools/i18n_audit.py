"""Fehlende Übersetzungen der Weboberfläche finden (2.0.5).

    python3 tools/i18n_audit.py            Liste der deutschen Texte ohne Übersetzung
    python3 tools/i18n_audit.py --count    nur die Anzahl

Geprüft werden alle festen Texte in T("…") sowie sichtbare Texte, placeholder und title im HTML der Weboberfläche.
"""
import html
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP = re.compile(r"^[▁▢\s\d.,:;/·•–—\-+×%()\[\]>_<=|!?…*#@&'\"„“«»→←↑↓↺✓✗●○]*$")
# Fachbegriffe, Namen und Beispiele, die in allen Sprachen gleich bleiben
SAME = {"LinPrint", "CUPS", "ZPL", "PDF", "SVG", "HTTPS", "HTTP", "IP", "USB", "RMM", "NinjaOne", "Action1", "Checkmk", "Uptime Kuma", "GitHub",
        "Zebra", "Webhook", "SMTP", "STARTTLS", "API", "MAC", "DHCP", "Strg+K", "Esc", "Enter", "admin", "dpi", "mm", "km", "OK", "ZD410", "ZD411",
        "Alt+K", "Alt+N", "Alt+M", "Alt+1 … 6", "reset", "deinstallieren", "headless", "Bonjour", "GLPI", "Debian", "Raspberry Pi", "Version",
        "DNS", "GPO", "Hostname", "Test", "user", "PC", "Strg+K · /", "LinPrint ·", "· by Adrian Meier", "linprintStatus", "linprint-empfang",
        "linprint-netz.txt", "s.", "downgrade --version X.Y.Z"}


def load():
    spec = importlib.util.spec_from_file_location("lp_audit", os.path.join(HERE, "..", "linprint.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def texts(ui):
    out = set()
    scripts = re.findall(r"<script>(.*?)</script>", ui, re.S)
    for js in scripts:
        for q in ('"', "'"):
            for t in re.findall(r"\bT\(" + q + r"((?:[^" + q + r"\\]|\\.)+)" + q + r"\)", js):
                out.add(t.encode().decode("unicode_escape").encode("latin-1").decode("utf-8") if "\\" in t else t)
    for js in scripts:   # sichtbare Texte in HTML-Vorlagen des Skripts (`…<b>Text</b>…`) und b("Titel","Untertitel")
        for t in re.findall(r">([^<>$`{}\\]+)<", js):
            if re.search(r"[A-Za-zÄÖÜäöü]{3}", t) and not re.search(r"[=;(){}]|&&|\|\|", t):
                out.add(html.unescape(t).strip())
        for a, b in re.findall(r'\bb\("([^"]+)","([^"]+)"', js):
            out.update((a, b))
    body = re.sub(r"<script>.*?</script>|<style>.*?</style>", " ", ui, flags=re.S)
    body = re.sub(r"\$\{[^}]*\}", " ", body)
    for t in re.findall(r">([^<>]+)<", body):
        out.add(html.unescape(t).strip())
    for t in re.findall(r'\s(?:placeholder|title|aria-label)="([^"$]+)"', body):
        out.add(html.unescape(t).strip())
    out = {" ".join(html.unescape(t).split()) for t in out}
    return {t for t in out if t and not SKIP.match(t) and t not in SAME and not t.startswith(("sudo ", "http", "/", "linprint ", "ipp://", "'", '"', ","))
            and "{{" not in t and "@" not in t and not re.search(r"^[a-z_0-9]+:$", t)}


def missing(m, lang="en"):
    have = m.I18N_BUILTIN.get(lang, {})
    pats = [re.compile("^" + re.sub(r"\\\{\d\\\}", ".+?", re.escape(k)) + "$") for k in have if "{0}" in k]
    return sorted(t for t in texts(m.WEB_UI) if t not in have and not any(p.match(t) for p in pats))


if __name__ == "__main__":
    mod = load()
    res = {lang: missing(mod, lang) for lang in ("en", "fr", "it")}
    if "--count" in sys.argv:
        print({k: len(v) for k, v in res.items()})
    else:
        for t in res["en"]:
            print(t)
        print(f"-- {len(res['en'])} ohne Englisch, {len(res['fr'])} ohne Französisch, {len(res['it'])} ohne Italienisch", file=sys.stderr)

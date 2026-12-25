"""Weboberfläche in Safari bzw. WebKit prüfen (läuft auf GitHub, 2.1.6):

    python tests/browser_safari.py webkit    – Playwright-WebKit, Ansichten iPhone, iPad und Desktop
    python tests/browser_safari.py safari    – echtes Safari auf macOS (Selenium, vorher: sudo safaridriver --enable)

Startet LinPrint mit Beispieldaten in einem Wegwerf-Ordner und geht durch alle Seiten und Fenster."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "..", "linprint.py")
BASE = "http://127.0.0.1:33600"
bad = []


def ok(name, cond, info=""):
    print(("OK    " if cond else "::error::FEHLER ") + name, info, flush=True)
    if not cond:
        bad.append(name)


def server():
    sp = importlib.util.spec_from_file_location("lp", FILE)
    lp = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(lp)
    root = tempfile.mkdtemp()
    cfg = lp.Config(root)
    lp.ensure_layout(cfg)
    cfg.save_manual_printers([{"name": n, "conn": "network", "ip": "127.0.0.1", "port": p, "language": "zpl", "dpi": "203"}
                              for n, p in (("Labor", "9191"), ("Empfang", "9192"))])
    lp.set_account(cfg, "admin", "Test-1234-abc")
    cfg.set("features", "multi_user", "true")
    cfg.set("features", "debug_mode", "true")
    cfg.set("features", "discovery_background", "false")
    cfg.set("network", "https_enabled", "false")
    cfg.save()
    lp.user_add(cfg, "anna", "Anna Muster")
    lp.user_set_password(cfg, "anna", "Neues-9876x")
    lp.user_add(cfg, "neu", "Neu", "user", "Erstes-Passwort1")
    p = subprocess.Popen([sys.executable, FILE, "run"], env={**os.environ, "LINPRINT_ROOT": root})
    for _ in range(60):
        time.sleep(1)
        if lp.tcp_reachable("127.0.0.1", 33600, 1):
            return p
    raise SystemExit("LinPrint startet nicht")


LOGIN = """const f=document.querySelector('form'),i=f.querySelectorAll('input');
 const u=[...i].find(e=>e.name==='user'||e.name==='username'),p=[...i].find(e=>e.type==='password');u.value=%s;p.value=%s;
 setTimeout(()=>f.requestSubmit?f.requestSubmit():f.submit(),50);return true"""
WAIT = "for(let i=0;i<60;i++){if(typeof S!=='undefined'&&S&&S.version)return true;await new Promise(r=>setTimeout(r,250))}return false"
CLOSE = "document.querySelectorAll('dialog[open]').forEach(d=>d.close());"
PAGES = """const out=[],w=ms=>new Promise(r=>setTimeout(r,ms));window.__err=[];addEventListener('error',e=>__err.push(e.message));addEventListener('unhandledrejection',e=>__err.push(String(e.reason)));
 %s if(document.body.classList.contains('simple'))toggleMode();await w(500);
 for(const id of NAV.flatMap(n=>n[1].map(x=>x[0]))){if(navOff(id))continue;pgShow(id,true);await w(450);const e=$(id),r=e.getBoundingClientRect();
  const t=document.body.innerText;out.push([id,r.width>50&&r.height>20,document.documentElement.scrollWidth-innerWidth,/Invalid Date|NaN|undefined|\\[object/.test(t)?(t.match(/.{0,40}(Invalid Date|NaN|undefined|\\[object).{0,30}/)||[''])[0]:''])}
 return {out,err:__err}""" % CLOSE
DIALOGS = """const out=[],w=ms=>new Promise(r=>setTimeout(r,ms));
 for(const [n,f] of Object.entries({suche:()=>simpleSearch(),drucker:()=>openAdd({}),konto:()=>openAccount(),zweifaktor:()=>tfaDlg(),benutzer:()=>usrLoad().then(()=>usrDlg()),werk:()=>facDlg(),
  format:()=>lbfDlg('Labor'),umbenennen:()=>renamePrinter('Labor'),platz:()=>openStation({}),zurueck:()=>resetDlg()})){%s await w(100);f();await w(900);
  const d=document.querySelector('dialog[open]');if(!d){out.push([n,false,'öffnet nicht']);continue}
  const r=d.getBoundingClientRect(),b=[...d.querySelectorAll('button')].filter(e=>e.offsetParent).pop();if(b)b.scrollIntoView({block:'nearest'});const q=b?b.getBoundingClientRect():r;
  out.push([n,r.left>=-1&&r.right<=innerWidth+1&&r.top>=-1&&q.bottom<=innerHeight+1&&d.matches(':modal'),[r.left,r.top,r.right,r.bottom].map(Math.round).join()+' Fenster '+innerWidth+'x'+innerHeight]);
  if(n==='suche')fsClose()}
 %s return {out,err:window.__err||[]}""" % (CLOSE, CLOSE)
USER = """const v=s=>{const e=document.querySelector(s);return !!(e&&e.offsetParent&&getComputedStyle(e).display!=='none')};%s
 const r=await fetch('/ui/api/users');return {rolle:S.role,einfach:document.body.classList.contains('simple'),glocke:v('#b-bell'),konsole:v('#b-con'),modus:v('#b-mode'),einrichtung:v('#simple-setup'),
 test:v('#simple button.pri'),users:r.status,breite:document.documentElement.scrollWidth-innerWidth}""" % CLOSE
FORCE = """const w=ms=>new Promise(r=>setTimeout(r,ms));await w(900);if(!$('pf-go'))return 'kein Fenster';$('pf-c').value='Erstes-Passwort1';$('pf-n').value=$('pf-w').value='Safari-4711x';$('pf-go').click();await w(1500);
 return $('cf-dlg').open?$('pf-e').textContent:S.must_change?'noch nicht geändert':'gut'"""


def check(name, go, js, fresh):
    fresh()
    go(BASE + "/status")
    ok(f"{name}: Statusseite", js("return document.body.innerText.length>40&&document.documentElement.scrollWidth-innerWidth<=1"))

    def login(user, pw):
        fresh()
        go(BASE + "/login")
        js(LOGIN % (json.dumps(user), json.dumps(pw)))
        time.sleep(2)
        ok(f"{name}: Anmeldung {user}", js(WAIT))
        time.sleep(1.5)
    login("admin", "Test-1234-abc")
    r = js(PAGES)
    for p, vis, over, txt in r["out"]:
        ok(f"{name}: Seite {p}", vis and over <= 1 and not txt, f"Überstand {over} {txt}")
    r2 = js(DIALOGS)
    for n, good, info in r2["out"]:
        ok(f"{name}: Fenster {n}", good, info)
    ok(f"{name}: keine Skriptfehler", not r["err"] and not r2["err"], str((r["err"] + r2["err"])[:5]))
    login("anna", "Neues-9876x")
    u = js(USER)
    ok(f"{name}: Rolle Benutzer", u["rolle"] == "user" and u["einfach"] and u["test"] and u["users"] == 403 and u["breite"] <= 1
       and not (u["glocke"] or u["konsole"] or u["modus"] or u["einrichtung"]), json.dumps(u))
    if name in ("iPhone", "Safari"):
        login("neu", "Erstes-Passwort1")
        r = js(FORCE)
        ok(f"{name}: eigenes Passwort setzen", r == "gut", r)


def webkit():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.webkit.launch()
        print("WebKit", b.version)
        for name, dev in (("iPhone", p.devices["iPhone 13"]), ("iPhone quer", p.devices["iPhone 13 landscape"]), ("iPad", p.devices["iPad (gen 7)"]),
                          ("Desktop", {"viewport": {"width": 1366, "height": 820}})):
            box = {}

            def fresh():
                if box:
                    box["c"].close()
                box["c"] = b.new_context(**dev, locale="de-CH")
                box["g"] = box["c"].new_page()
                box["g"].on("pageerror", lambda e: ok(f"{name}: Skriptfehler", False, str(e)))
            check(name, lambda u: box["g"].goto(u), lambda c: box["g"].evaluate("async()=>{" + c + "}"), fresh)


def safari():
    from selenium import webdriver
    d = webdriver.Safari()
    print("Safari", d.capabilities.get("browserVersion"))
    d.set_window_size(1300, 850)
    d.set_script_timeout(120)

    def js(c):
        r = d.execute_async_script("const _d=arguments[arguments.length-1];(async()=>{" + c + "})().then(v=>_d({v}),e=>_d({e:String(e)}))")
        if "e" in r:
            raise RuntimeError(r["e"])
        return r.get("v")

    def fresh():
        d.get(BASE + "/logout")
        d.delete_all_cookies()
    try:
        check("Safari", d.get, js, fresh)
    finally:
        d.quit()


if __name__ == "__main__":
    srv = server()
    try:
        safari() if sys.argv[1:] == ["safari"] else webkit()
    finally:
        srv.terminate()
    print(f"{len(bad)} Fehler")
    sys.exit(1 if bad else 0)

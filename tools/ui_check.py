"""2.0.5: Automatische Prüfung der Weboberfläche in allen Sprachen und Bildschirmgrössen (braucht Playwright).

    python3 tools/ui_check.py [http://127.0.0.1:33600] [benutzer] [passwort]

Meldet
  * abgeschnittene Knöpfe (Text passt nicht, „Aktualisier…“)
  * deutsche Reste in der englischen/französischen/italienischen Oberfläche
Ändert nichts – öffnet nur Seiten und Reiter.
"""
import asyncio
import os
import re
import sys

from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:33600"
USER = sys.argv[2] if len(sys.argv) > 2 else "admin"
PW = sys.argv[3] if len(sys.argv) > 3 else ""
SIZES = {"desktop": (1366, 820), "laptop": (1024, 700), "handy": (390, 844), "handy-desktopansicht": (980, 1900)}
DE = re.compile(r"[äöüÄÖÜß]|\b(und|nicht|oder|wird|werden|Drucker|Einstellungen|Speichern|Abbrechen|hinzufügen|löschen|Sicherung|Arbeitsplätze?)\b")
ALLOW = re.compile(r"Adrian Meier|IT-Büro|Praxis Dr\. Muster|LinPrint|Zebra|Labor|Empfang|Befundportal|^[A-ZÄÖÜ][a-zäöü]+ ?[A-ZÄÖÜ]?[a-zäöü]*$")

JS_PAGES = "NAV.flatMap((n,g)=>n[1].map(x=>x[0]))"
JS_TRUNC = r"""() => [...document.querySelectorAll('button, a.btn, summary')].filter(b => { if (b.closest('.caprow')) return false;
  const r = b.getBoundingClientRect(); if (!r.width || !r.height || getComputedStyle(b).visibility === 'hidden') return false;
  if (b.closest('#side') && document.body.classList.contains('rail')) return false;
  const t = b.innerText.trim(); if (!t || t.length < 2) return false;
  return b.scrollWidth > b.clientWidth + 1 || [...b.querySelectorAll('*')].some(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow === 'ellipsis');
}).map(b => b.innerText.trim().replace(/\s+/g, ' ').slice(0, 60))"""
JS_LAYOUT = r"""() => { const out = [], vis = e => { const r = e.getBoundingClientRect(); return r.width && r.height && getComputedStyle(e).visibility !== 'hidden' };
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push('Seite breiter als Fenster: ' + (document.documentElement.scrollWidth - innerWidth) + ' px');
  for (const c of [...document.querySelectorAll('main section.card')].filter(vis)) { const cr = c.getBoundingClientRect();
    for (const e of c.querySelectorAll('code,span,a,button,input,select,p,td,div')) { if (!vis(e)) continue; const r = e.getBoundingClientRect();
      let sc = e.parentElement, scroll = false; while (sc && sc !== c) { const o = getComputedStyle(sc).overflowX; if (o === 'auto' || o === 'scroll' || o === 'hidden') { scroll = true; break } sc = sc.parentElement }
      if (!scroll && (r.right > cr.right + 2 || r.left < cr.left - 2)) { out.push('Abgeschnitten in ' + c.id + ': ' + e.tagName.toLowerCase() + ' „' + (e.innerText || '').trim().slice(0, 30) + '“'); break } } }
  for (const b of [...document.querySelectorAll('main button[disabled],main input[disabled]')].filter(vis)) {
    const box = b.closest('label,.fx,div'); if (!b.title && !(box && /keine|fehlt|nur|zuerst|erst/i.test(box.innerText || ''))) out.push('Gesperrt ohne Grund: ' + (b.id || b.innerText || '').slice(0, 30)) }
  const blocks = [...document.querySelectorAll('main h2,main h3,main h4,main label,main input,main select,main textarea,main p,main .alert')].filter(vis);
  for (const b of [...document.querySelectorAll('main button')].filter(vis)) { const r = b.getBoundingClientRect();
    for (const e of blocks) { if (e.contains(b) || b.contains(e)) continue; const q = e.getBoundingClientRect();
      if (q.right <= r.left || q.left >= r.right) continue;
      const gap = q.top >= r.bottom ? q.top - r.bottom : r.top >= q.bottom ? r.top - q.bottom : -1;
      if (gap >= 0 && gap < 6) { out.push('Abstand ' + Math.round(gap) + ' px: „' + b.innerText.trim().slice(0, 30) + '“ ↔ ' + e.tagName.toLowerCase() + ' „' + (e.innerText || e.placeholder || '').trim().slice(0, 30) + '“'); break } } }
  return out }"""
JS_MENU = r"""async () => { const out = []; const ds = [...document.querySelectorAll('main details.menu')].filter(d => d.getBoundingClientRect().width).slice(0, 3);
  for (const d of ds) { d.scrollIntoView({block:'center'}); await new Promise(r => setTimeout(r, 80)); d.open = true; d.dispatchEvent(new Event('toggle')); await new Promise(r => setTimeout(r, 120)); const p = d.querySelector('.pop');
    if (p) { const r = p.getBoundingClientRect(); if (r.left < 0 || r.right > innerWidth + 1 || r.top < 0 || r.bottom > innerHeight + 1) out.push('Menü ausserhalb: ' + Math.round(r.left) + ',' + Math.round(r.top) + ' ' + Math.round(r.width) + '×' + Math.round(r.height)) }
    d.open = false; document.body.classList.remove('sheet') } return out }"""
JS_TEXT = r"""() => { const out = new Set(); const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) { const p = n.parentElement; if (!p || p.closest('script,style,code,pre,kbd,textarea,#con,.notes,#dbg,[data-noi18n]')) continue;
    const r = p.getBoundingClientRect(); if (!r.width || !r.height) continue; const t = n.nodeValue.replace(/\s+/g, ' ').trim(); if (t.length > 2) out.add(t) }
  return [...out] }"""


async def run():
    trunc, german, layout = {}, {}, {}
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        for lang in os.environ.get("LANGS", "de,en,fr,it").split(","):
            for size, (w, h) in SIZES.items():
                if os.environ.get("SIZES") and size not in os.environ["SIZES"].split(","):
                    continue
                ctx = await br.new_context(viewport={"width": w, "height": h}, is_mobile=size.startswith("handy"), has_touch=size.startswith("handy"))
                q = await ctx.new_page()
                await q.goto(BASE + "/login")
                await q.fill("#u", USER); await q.fill("#p", PW); await q.press("#p", "Enter")
                await q.wait_for_timeout(1200)
                await q.evaluate(f"localStorage.setItem('lp-seen-ver','9.9.9')")
                await ctx.add_cookies([{"name": "linprint_lang", "value": lang, "url": BASE}])
                for view in ("advanced", "simple"):
                    await q.evaluate(f"localStorage.setItem('lp-mode','{view}')")
                    await q.goto(BASE + "/"); await q.wait_for_timeout(1800)
                    await q.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>d.close())")
                    pages = await q.evaluate(JS_PAGES) if view == "advanced" else ["simple"]
                    for pg in pages:
                        if view == "advanced":
                            await q.evaluate(f"pgShow('{pg}',true)"); await q.wait_for_timeout(450)
                        key = f"{lang}/{size}/{view}/{pg}"
                        for t in await q.evaluate(JS_TRUNC):
                            trunc.setdefault(t, set()).add(key)
                        if lang == "de":
                            for t in await q.evaluate(JS_LAYOUT) + await q.evaluate(JS_MENU):
                                layout.setdefault(t, set()).add(f"{size}/{view}/{pg}")
                        if lang != "de":
                            for t in await q.evaluate(JS_TEXT):
                                if DE.search(t) and not ALLOW.search(t):
                                    german.setdefault(t, set()).add(f"{lang}/{view}/{pg}")
                await ctx.close()
        await br.close()
    print(f"Abgeschnittene Knöpfe: {len(trunc)}")
    for t, where in sorted(trunc.items()):
        print(f"  „{t}“  {', '.join(sorted(where)[:4])}{' …' if len(where) > 4 else ''}")
    print(f"Deutsche Reste in en/fr/it: {len(german)}")
    for t, where in sorted(german.items()):
        print(f"  „{t[:90]}“  {', '.join(sorted(where)[:3])}{' …' if len(where) > 3 else ''}")
    print(f"Layout (Breite, Abstände, Menüs): {len(layout)}")
    for t, where in sorted(layout.items()):
        print(f"  {t}  {', '.join(sorted(where)[:3])}{' …' if len(where) > 3 else ''}")
    return 1 if trunc or german or layout else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(run()))

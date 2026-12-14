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
SIZES = {"desktop": (1366, 820), "laptop": (1024, 700), "handy": (390, 844)}
DE = re.compile(r"[äöüÄÖÜß]|\b(und|nicht|oder|wird|werden|Drucker|Einstellungen|Speichern|Abbrechen|hinzufügen|löschen|Sicherung|Arbeitsplätze?)\b")
ALLOW = re.compile(r"Adrian Meier|IT-Büro|Praxis Dr\. Muster|LinPrint|Zebra|Labor|Empfang|Befundportal|^[A-ZÄÖÜ][a-zäöü]+ ?[A-ZÄÖÜ]?[a-zäöü]*$")

JS_PAGES = "NAV.flatMap((n,g)=>n[1].map(x=>x[0]))"
JS_TRUNC = r"""() => [...document.querySelectorAll('button, a.btn, summary')].filter(b => {
  const r = b.getBoundingClientRect(); if (!r.width || !r.height || getComputedStyle(b).visibility === 'hidden') return false;
  if (b.closest('#side') && document.body.classList.contains('rail')) return false;
  const t = b.innerText.trim(); if (!t || t.length < 2) return false;
  return b.scrollWidth > b.clientWidth + 1 || [...b.querySelectorAll('*')].some(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow === 'ellipsis');
}).map(b => b.innerText.trim().replace(/\s+/g, ' ').slice(0, 60))"""
JS_TEXT = r"""() => { const out = new Set(); const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) { const p = n.parentElement; if (!p || p.closest('script,style,code,pre,kbd,textarea,#con,.notes,#dbg,[data-noi18n]')) continue;
    const r = p.getBoundingClientRect(); if (!r.width || !r.height) continue; const t = n.nodeValue.replace(/\s+/g, ' ').trim(); if (t.length > 2) out.add(t) }
  return [...out] }"""


async def run():
    trunc, german = {}, {}
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        for lang in os.environ.get("LANGS", "de,en,fr,it").split(","):
            for size, (w, h) in SIZES.items():
                if os.environ.get("SIZES") and size not in os.environ["SIZES"].split(","):
                    continue
                ctx = await br.new_context(viewport={"width": w, "height": h}, is_mobile=size == "handy", has_touch=size == "handy")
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
    return 1 if trunc or german else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(run()))

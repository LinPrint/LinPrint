CSS = r"""
:root{--bg:#e8ecf0;--card:#fff;--ink:#141a24;--mute:#4f5868;--line:#b8c1cc;--field:#7d8796;--acc:#0f766e;--onacc:#fff;--acc2:#1d2430;--ok:#16702f;--bad:#c01f2a;--warn:#7d5400;
 --soft:#e4e9ef;--okbg:#d3f5dc;--badbg:#ffe3e0;--warnbg:#fff0c7;--warnink:#5c4000;--accbg:#d7f3ef;--head:#1d2430;--shadow:rgba(0,0,0,.25);color-scheme:light}
:root[data-theme=dark]{--bg:#0f1318;--card:#171c23;--ink:#e3e8ef;--mute:#8d97a8;--line:#2a313c;--acc:#2dd4bf;--onacc:#062a26;--ok:#3fb950;--bad:#f85149;--warn:#d29922;
 --soft:#222934;--okbg:#12301c;--badbg:#3a1618;--warnbg:#33290f;--warnink:#e3b341;--accbg:#0f302c;--head:#0a0d11;--shadow:rgba(0,0,0,.6);color-scheme:dark}
:root[data-theme=gray]{--bg:#2b3036;--card:#353b43;--ink:#e8ebf0;--mute:#a7b0bc;--line:#4a525d;--field:#5c6571;--acc:#4fd1bf;--onacc:#0b2a26;--ok:#56c271;--bad:#ff7b72;--warn:#e3b341;
 --soft:#3e454e;--okbg:#2e4a38;--badbg:#553336;--warnbg:#4d4329;--warnink:#f0c869;--accbg:#2f5450;--head:#23272d;--shadow:rgba(0,0,0,.45);color-scheme:dark}
@media(prefers-color-scheme:dark){:root[data-theme=auto]{--bg:#0f1318;--card:#171c23;--ink:#e3e8ef;--mute:#8d97a8;--line:#2a313c;--acc:#2dd4bf;--onacc:#062a26;--ok:#3fb950;--bad:#f85149;--warn:#d29922;
 --soft:#222934;--okbg:#12301c;--badbg:#3a1618;--warnbg:#33290f;--warnink:#e3b341;--accbg:#0f302c;--head:#0a0d11;--shadow:rgba(0,0,0,.6);color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink)}
button{font:inherit;border:1px solid var(--field,var(--line));background:var(--card);border-radius:7px;padding:7px 14px;min-height:34px;cursor:pointer;color:var(--ink);line-height:1.2}
/* vereinfachte Ansicht – die letzten 10 Drucke sichtbar, weitere mit Scrollbalken */
.rscroll{max-height:560px;overflow:auto}.rscroll th{position:sticky;top:0;background:var(--card);z-index:1}
@media(max-width:700px){.rscroll{max-height:none}.rscroll tr:nth-child(n+12){display:none}}
/* Speichern einheitlich unten links in der Karte (Punkt 31) */
.savebar{display:flex;gap:8px;margin-top:16px;padding-top:14px;border-top:1px solid var(--line)}@media(max-width:700px){.savebar button{flex:1}}
.chk-steps{margin:6px 0 0;padding-left:0;list-style:none;display:grid;gap:3px}.chk-steps li.ok{color:var(--ok)}.chk-steps li.bad{color:var(--bad)}.chk-steps li.run{color:var(--mute)}
.rs-btns{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.rs-btns .small{flex-basis:100%;color:var(--mute)}.rs-btns button{display:inline-flex;align-items:center;gap:6px}
td.act details.menu>summary,.acts details.menu>summary{min-height:34px;min-width:34px;justify-content:center;padding:0 8px;border-radius:7px;border-color:var(--field,var(--line))}
button:hover{border-color:var(--acc);color:var(--acc)}button.pri{background:var(--acc);color:var(--onacc);border-color:var(--acc)}
.idle-warn{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:60;background:var(--card);color:var(--ink);border:2px solid var(--acc);
 border-radius:12px;box-shadow:0 8px 30px var(--shadow);padding:16px 22px;display:flex;flex-direction:column;gap:10px;align-items:center;text-align:center;max-width:92vw}
.idle-warn[hidden]{display:none}#idle-sec{color:var(--acc);font-size:1.15em}
button.pri:hover{filter:brightness(1.08);color:#fff}button.del:hover{border-color:var(--bad);color:var(--bad)}button:disabled{opacity:.5;cursor:default}
input,select,textarea{font:inherit;padding:7px 9px;border:1px solid var(--field,var(--line));border-radius:6px;background:var(--card);color:var(--ink)}
code{background:var(--soft);padding:1px 5px;border-radius:4px}main code,dialog code{overflow-wrap:anywhere}.kv>*,.card,main .grid2>*{min-width:0}main table{max-width:100%}
.brand{display:inline-flex;align-items:center;gap:10px;vertical-align:middle}.brand svg{width:30px;height:30px;flex:none}
.brand b{font-weight:700}.brand b span{color:#2dd4bf}
.brand img{max-height:38px;max-width:200px;object-fit:contain;background:#fff;border-radius:6px;padding:3px 6px}
.brand small{font-size:.68em;font-weight:500;opacity:.8;padding-left:10px;border-left:1px solid currentColor}
"""
THEME_JS = r"""<script>(function(){var t="{{theme}}";try{t=localStorage.getItem("lp-theme")||t}catch(e){}document.documentElement.dataset.theme=t})()</script>"""
# 2.0.9: Statusseite ohne Login folgt immer der Einstellung (nicht der persönlichen Wahl im Browser)
STATUS_THEME_JS = r"""<script>document.documentElement.dataset.theme="{{theme}}"</script>"""

AMPEL_CSS = r"""
.sum{display:flex;align-items:center;gap:18px;padding:14px 18px;border-radius:12px;background:var(--card);border:1px solid var(--line);border-left:8px solid var(--ok)}
.sum.warn{border-left-color:var(--warn)}.sum.bad{border-left-color:var(--bad)}.sum-b{min-width:0}
.lamp3{display:flex;flex-direction:column;gap:5px;background:#1d2430;padding:7px;border-radius:14px;flex:none}
.lamp3 i{width:20px;height:20px;border-radius:50%;background:#3a4456;display:block}
.lamp3.bad i.r{background:#ff4b4b;box-shadow:0 0 12px #ff4b4b}.lamp3.warn i.y{background:#ffc531;box-shadow:0 0 12px #ffc531}
.lamp3.ok i.g{background:#2fd158;box-shadow:0 0 12px #2fd158}
.sum-t{font-size:clamp(18px,2.4vw,26px);font-weight:800;line-height:1.2}
.tiles{display:flex;flex-direction:column;gap:12px}
.band{border-radius:12px;padding:14px 22px;display:flex;align-items:center;gap:14px;flex-wrap:wrap;color:#fff;background:#16702f}
.band.bad{background:#c01f2a}.band.warn{background:#8a5a00}.band-t{font-size:20px;font-weight:700}
.band-f{margin-left:auto;display:flex;gap:18px;font-size:15px;opacity:.95;flex-wrap:wrap}.band-f b{font-weight:700}
.prow{background:var(--card);border:1px solid var(--line);border-left:10px solid var(--ok);border-radius:12px;display:grid;
 grid-template-columns:48px minmax(180px,1.1fr) minmax(200px,1.6fr) auto auto;align-items:center;gap:22px;padding:16px 22px}
.prow.bad{border-left-color:var(--bad);background:color-mix(in srgb,var(--badbg) 45%,var(--card))}.prow.warn{border-left-color:var(--warn)}
.pdot{width:36px;height:36px;border-radius:50%;background:var(--ok);box-shadow:0 0 0 7px var(--okbg)}
.pdot.bad{background:var(--bad);box-shadow:0 0 0 7px var(--badbg)}.pdot.warn{background:var(--warn);box-shadow:0 0 0 7px var(--warnbg)}
.pn{font-size:13px;color:var(--mute);text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.ps{font-size:28px;font-weight:800;line-height:1.1;color:var(--ok)}.bad .ps{color:var(--bad)}.warn .ps{color:var(--warn)}.psub{font-size:14px;color:var(--mute)}
.phint{display:flex;gap:14px;align-items:center;font-size:15px}.phint svg{width:72px;height:auto;flex:none;color:var(--bad)}.warn .phint svg{color:var(--warn)}.ok .phint{color:var(--mute)}
.pkpi{display:flex;gap:22px}.pkpi div{text-align:center;min-width:52px}.pkpi b{display:block;font-size:22px;font-variant-numeric:tabular-nums}
.pkpi span{font-size:11px;color:var(--mute);text-transform:uppercase;letter-spacing:.05em}.pacts{display:flex;gap:8px;flex-wrap:wrap}
@media(max-width:900px){.prow{grid-template-columns:40px 1fr;gap:12px 16px}.phint,.pkpi,.pacts{grid-column:1/-1}.pdot{width:28px;height:28px}.ps{font-size:24px}}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;display:flex;flex-direction:column;gap:8px;border-top:6px solid var(--ok)}
.tile.warn{border-top-color:var(--warn)}.tile.bad{border-top-color:var(--bad)}
.tile .th{display:flex;align-items:center;gap:8px}.tile .nm{font-size:16px;font-weight:700;flex:1;min-width:0;overflow-wrap:anywhere}
.dot{width:14px;height:14px;border-radius:50%;background:var(--ok);flex:none;box-shadow:0 0 0 4px var(--okbg)}
.dot.warn{background:var(--warn);box-shadow:0 0 0 4px var(--warnbg)}.dot.bad{background:var(--bad);box-shadow:0 0 0 4px var(--badbg)}

.big{font-size:clamp(20px,2.2vw,26px);font-weight:800;color:var(--ok);line-height:1.15}.big.warn{color:var(--warn)}.big.bad{color:var(--bad)}
.stt{font-size:13px;color:var(--mute)}
.help{display:flex;gap:12px;align-items:center;background:var(--soft);border-radius:8px;padding:8px 10px}
.help svg{width:84px;height:63px;flex:none;color:var(--ink)}.tile .hint{font-size:13.5px;color:var(--ink);margin:0}
.facts{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;color:var(--mute)}.facts b{color:var(--ink);font-weight:700}
.tile .acts{margin-top:auto;display:flex;flex-wrap:wrap;gap:6px;align-items:stretch}.tile .acts>details.menu{display:flex}.tile .acts>details.menu>summary{display:flex;align-items:center;justify-content:center;height:auto;min-height:100%;box-sizing:border-box;min-width:44px}.tile .acts button{padding:9px 14px;font-size:14px}
.tile .badge{margin-left:0;display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;background:var(--soft);color:var(--mute)}
"""

AMPEL_JS = r"""
const LT={ok:"Bereit",warn:"Achtung",bad:"Druckt nicht"};
const hhmm=s=>s?String(s).slice(11,16):"–";
const LORD={bad:0,warn:1,ok:2};
function sortPs(ps){return ps.slice().sort((a,b)=>(LORD[a.light||"warn"]-LORD[b.light||"warn"])||String(a.name).localeCompare(String(b.name)))}
function sumHTML(ps,queue,today,tx,extra){const bad=ps.filter(p=>p.light==="bad").length,warn=ps.filter(p=>p.light==="warn").length;
 const lvl=!ps.length?"warn":bad?"bad":(warn||queue)?"warn":"ok",n=ps.length;
 const title=!n?tx("Kein Drucker eingerichtet"):bad?(n===1?tx("Drucker druckt nicht"):tx(bad===1?"{0} von {1} Druckern druckt nicht":"{0} von {1} Druckern drucken nicht").replace("{0}",bad).replace("{1}",n))
  :warn?tx("Drucker brauchen Aufmerksamkeit"):queue?tx("Aufträge warten"):n===1?tx("Drucker ist bereit"):tx("Alle Drucker bereit");
 const ic=lvl==="ok"?"✓":"⚠";
 return `<div class="band ${lvl}" role="status"><span class="band-t">${ic} ${esc(title)}</span><span class="band-f"><span>${esc(tx("Heute gedruckt"))} <b>${today}</b></span><span>${esc(tx("Wartend"))} <b>${queue}</b></span>${extra||""}</span></div>`}
function tileHTML(p,tx,acts){const l=p.light||"warn",sub=p.status_text&&p.status_text!==tx(LT[l])?p.status_text:tx(p.kind||"");
 return `<div class="prow ${l}" data-printer="${esc(p.name)}"><span class="pdot ${l}"></span><div class="pname"><div class="pn">${esc(p.name)}</div><div class="ps">${esc(tx(LT[l]))}</div><div class="psub">${esc(sub)}</div></div>
 <div class="phint">${l==="ok"?"":(ILLU[p.illu]||"")}<span>${esc(p.hint||"")}</span></div>
 <div class="pkpi"><div><b>${p.today||0}</b><span>${esc(tx("Heute"))}</span></div><div><b>${p.waiting||0}</b><span>${esc(tx("Wartend"))}</span></div><div><b>${hhmm(p.last_print)}</b><span>${esc(tx("Zuletzt"))}</span></div></div>
 ${acts?`<div class="pacts">${acts}</div>`:""}</div>`}
"""

STATUS_HTML = r"""<!DOCTYPE html><html lang="{{lang}}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="/favicon.svg"><title>{{title}}</title>""" + STATUS_THEME_JS + r"""<style>""" + CSS + AMPEL_CSS + r"""
header{background:var(--head);color:#fff;padding:12px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header h1{margin:0;font-size:20px}
header .right{margin-left:auto;display:flex;gap:12px;align-items:center;color:#aab3c2;font-size:13px}
@media(max-width:600px){#recheck{display:none}}   /* 2.0.9: Handy – aktualisiert sich alle 10 s selbst, Knopf nimmt nur Platz weg */
header button{background:transparent;color:#fff;border-color:#3a4456}header button:hover{color:#2dd4bf;border-color:#2dd4bf}
.clock{font-size:24px;font-weight:700;color:#fff;font-variant-numeric:tabular-nums}
main{max-width:1400px;margin:16px auto;padding:0 14px;display:grid;gap:14px}
.off{background:var(--badbg);color:var(--bad);border-radius:8px;padding:10px 14px;font-weight:600;display:none}
footer{text-align:center;color:var(--mute);font-size:12px;padding:6px 0 20px}
#toast{position:fixed;left:50%;transform:translateX(-50%);bottom:20px;padding:10px 16px;border-radius:8px;color:#fff;display:none;z-index:10;max-width:90vw}
@media(max-width:600px){header{padding:10px 12px}.clock{font-size:18px}#upd{display:none}main{padding:0 8px;margin:10px auto}}
#recheck .ri{display:none}
/* 2.0.7 (Punkt 69): Kopfzeile auf dem Handy in einer Zeile, Knöpfe kompakt */
@media(max-width:600px){header{flex-wrap:nowrap;gap:8px}header h1{flex:1;min-width:0;font-size:17px;overflow:hidden}header h1 .brand{min-width:0;max-width:100%}header h1 .brand small{display:none}
 header h1 .brand b,header h1 .brand small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 header .right{gap:8px;flex:none}#recheck{padding:6px 10px;font-size:17px;line-height:1}#recheck .rt{display:none}#recheck .ri{display:inline}
 .clock{font-size:16px}.btn-login{padding:6px 10px}
 .band{padding:12px 16px;gap:6px}.band-t{font-size:18px;width:100%}.band-f{margin-left:0;gap:14px;font-size:14px}}
.sup-h{font-size:12px;color:var(--mute);text-transform:uppercase;letter-spacing:.05em;font-weight:600}
.btn-login{background:var(--acc);color:var(--onacc);text-decoration:none;font-weight:600;border-radius:8px;padding:7px 14px;font-size:13px}
.notice{background:var(--accbg);border:1px solid var(--line);border-radius:10px;padding:10px 14px;font-size:14px}.notice b{color:var(--acc)}
.notice .nedit{float:right;color:var(--acc);font-size:13px;text-decoration:none;font-weight:600}.notice.empty{background:transparent;border-style:dashed;padding:8px 14px}
.sup{display:flex;gap:18px;align-items:center;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--acc);border-radius:12px;padding:14px 18px}
.sup-tx{flex:1;min-width:200px}.sup-tx b{font-size:15px}.sup-tx div{color:var(--mute);font-size:13px}.sup-tx a{color:var(--acc)}
.sup-tel{font-size:20px;font-weight:700;color:var(--acc);text-decoration:none}
.sup-btn{background:var(--acc);color:var(--onacc);text-decoration:none;font-weight:600;border-radius:8px;padding:9px 14px}
</style></head><body>
<header><h1>{{brand}}</h1><div class="right"><span id="upd"></span><button id="recheck" onclick="recheck()"><span class="ri" aria-hidden="true">↻</span><span class="rt"></span></button><span class="clock" id="clock"></span>{{login}}</div></header>
<main>{{notice}}<div class="off" id="off"></div><div id="sum"></div><div id="tiles" class="tiles"></div>{{support}}</main>
<footer>{{footer}}</footer><div id="toast"></div>
<script>const ILLU=""" + json.dumps(ILLU) + r""";
const $=id=>document.getElementById(id);let D=null,LAST=0,V0="",N0=null;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const J=v=>esc(JSON.stringify(v));const T=k=>(D&&D.t&&D.t[k])||k;
const hm=(d,s)=>d.toLocaleTimeString(document.documentElement.lang||"de",s?{hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}:{hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
""" + AMPEL_JS + r"""
function toast(m,ok=true){const e=$("toast");e.textContent=m;e.style.background=ok?"#1a7f37":"#cf222e";e.style.display="block";clearTimeout(e._t);e._t=setTimeout(()=>e.style.display="none",4000)}
function tick(){$("clock").textContent=hm(new Date())}
let RC=0;function recheck(){if(Date.now()-RC<3000)return;RC=Date.now();$("recheck").disabled=true;refresh().finally(()=>setTimeout(()=>$("recheck").disabled=false,3000))}
function setH(id,h){const e=$(id);if(e&&e._h!==h){e._h=h;e.innerHTML=h}}   /* 2.0.9: nur bei Änderung neu zeichnen – kein Flackern */
function render(){const ps=sortPs(D.printers);setH("sum",sumHTML(ps,D.queue,D.today,T,D.total!=null?`<span>${esc(T("Total gedruckt"))} <b>${D.total}</b></span>`:""));
 setH("tiles",ps.map(p=>{let a="";if(D.actions&&p.raw){a=`<button class="pri" onclick='doAct(${J(p.name)},"test")'>${esc(T("Testetikett"))}</button>`;
  if(p.paused)a+=`<button onclick='doAct(${J(p.name)},"resume")'>${esc(T("Fortsetzen"))}</button>`}return tileHTML(p,T,a)}).join(""));
 }
async function refresh(){try{const r=await fetch("/status/api",{cache:"no-store"});if(!r.ok)throw new Error(r.status);D=await r.json();LAST=Date.now();
  if(D.theme&&document.documentElement.dataset.theme!==D.theme)document.documentElement.dataset.theme=D.theme;
  if(V0&&V0!==D.version)return location.reload();V0=D.version;if(N0!==null&&N0!==(D.notice||""))return location.reload();N0=D.notice||"";/* 2.0.7: Hinweis erscheint/verschwindet zur eingestellten Zeit */$("off").style.display="none";render();
  $("upd").textContent=T("Aktualisiert {0}").replace("{0}",hm(new Date(),1));$("recheck").querySelector(".rt").textContent=T("Erneut prüfen");$("recheck").title=T("Erneut prüfen")}
 catch(e){if(D){$("off").textContent=T("LinPrint ist nicht erreichbar – Anzeige vom {0}").replace("{0}",hm(new Date(LAST)));$("off").style.display="block"}}}
async function doAct(name,action){try{const r=await fetch("/status/api/action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,action})});
 const j=await r.json().catch(()=>({}));if(!r.ok||j.ok===false)throw new Error(j.error||r.statusText);toast(T("Gesendet"));setTimeout(refresh,1500)}catch(e){toast(e.message,false)}}
tick();setInterval(tick,5000);refresh();setInterval(refresh,10000);
</script></body></html>"""

LOGIN_HTML = r"""<!DOCTYPE html><html lang="{{lang}}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="/favicon.svg"><title>{{t_title}}</title>""" + THEME_JS + r"""<style>""" + CSS + r"""
body{display:flex;flex-direction:column;min-height:100vh;align-items:center;justify-content:center;background:var(--head);margin:0;padding:20px 0}
.box{background:var(--card);border-radius:12px;padding:30px 32px;width:min(380px,92vw);box-shadow:0 20px 50px rgba(0,0,0,.35)}
h1{margin:0;font-size:22px}h1 .brand b span{color:var(--acc)}.sub{color:var(--mute);font-size:13px;margin:4px 0 22px}
label{display:block;font-size:12px;color:var(--mute);margin:0 0 4px}input{width:100%;margin-bottom:14px}
button{width:100%;padding:10px}.err{background:var(--badbg);color:var(--bad);padding:8px 10px;border-radius:6px;font-size:13px}
.note{background:var(--accbg);color:var(--ink);border-left:3px solid var(--acc);padding:8px 10px;border-radius:6px;font-size:13px}.note.warn{background:var(--soft);color:var(--mute)}
input:-webkit-autofill,input:-webkit-autofill:hover,input:-webkit-autofill:focus{-webkit-box-shadow:0 0 0 1000px var(--card) inset!important;-webkit-text-fill-color:var(--ink)!important;caret-color:var(--ink);transition:background-color 9999s}
input:autofill{background:var(--card)!important;color:var(--ink)!important}
input:focus{border-color:var(--acc)}
.foot{margin-top:18px;font-size:11px;color:var(--mute);text-align:center}
.langs{margin-top:10px;font-size:12px;text-align:center;color:var(--mute)}.langs a{color:var(--mute);text-decoration:none;padding:2px 4px}
.langs a.on{color:var(--acc);font-weight:700}
.sup{display:flex;gap:14px;align-items:center;flex-wrap:wrap;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--acc);border-radius:12px;padding:12px 16px}
.sup-tx{flex:1}.sup-tx div{color:var(--mute);font-size:12px}.sup-tx a,.sup-tel{color:var(--acc)}.sup-tel{font-weight:700;text-decoration:none}
.sup-btn{background:var(--acc);color:var(--onacc);text-decoration:none;font-weight:600;border-radius:8px;padding:7px 12px}
</style></head><body><form class="box" method="post" action="/login">
<h1>{{brand}}</h1><div class="sub">{{t_sub}}</div>
{{error}}{{notice}}
{{fields}}
<div class="langs">{{langs}}</div>
<div class="foot">LinPrint {{version}} · {{copyright}}</div></form>
</body></html>"""

WEB_UI = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="/favicon.svg"><title>LinPrint – Druckerverwaltung</title>""" + THEME_JS + r"""
<style>""" + CSS + AMPEL_CSS + r"""
#@include web/ui/app.css
#@include web/ui/app.html
const ILLU=""" + json.dumps(ILLU) + r""";""" + AMPEL_JS + r"""
#@include web/ui/app.js
</script></body></html>
"""



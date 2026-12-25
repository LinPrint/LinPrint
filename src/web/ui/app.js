let L={},S=null,D=null,pollT=null,RES=[],ST=null;const $=id=>document.getElementById(id);const dlg=$("dlg"),zdlg=$("zdlg"),adlg=$("adlg"),sdlg=$("sdlg");
const pdlg=$("pdlg");let USB=null;
const IC={download:'<path d="M12 4v12"/><path d="M7 11l5 5 5-5"/><path d="M5 20h14"/>',user:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
 chev:'<path d="M6 9l6 6 6-6"/>',key:'<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M16 7l3 3M14 9l2 2"/>',
 globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
 logout:'<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4"/><path d="M10 17l-5-5 5-5M5 12h11"/>',
 auto:'<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
 sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
 moon:'<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
 view:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11"/>',
 more:'<circle cx="5" cy="12" r="1.7" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.7" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.7" fill="currentColor" stroke="none"/>',
 refresh:'<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
 ext:'<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
 check:'<path d="M5 12.5l4.5 4.5L19 7"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 eye:'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 warn:'<path d="M12 3.5l9.5 17h-19z"/><path d="M12 10v4.5M12 17.5v.3"/>'};
Object.assign(IC,{shield:'<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',trash:'<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/>',edit:'<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
 img:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 17l-5-5-9 8"/>',copy2:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',tag:'<path d="M3 3h8l10 10-8 8L3 11z"/><circle cx="7.5" cy="7.5" r="1.5"/>',swap:'<path d="M4 8h13l-3-3M20 16H7l3 3"/>',
 pin:'<path d="M12 21s-7-6-7-11a7 7 0 0114 0c0 5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',home:'<path d="M3 11l9-7 9 7v9H3z"/>',
 queue:'<path d="M4 6h16M4 12h16M4 18h10"/>',list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h1M3 12h1M3 18h1"/>',printer:'<path d="M6 9V3h12v6M6 18H4v-7h16v7h-2M7 14h10v7H7z"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.5-4.5"/>',desk:'<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
 pc:'<rect x="4" y="4" width="16" height="11" rx="1"/><path d="M2 19h20"/>',chart:'<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',bld:'<path d="M4 21V5l8-3 8 3v16M9 21v-5h6v5"/>',
 ticket:'<path d="M4 7h16v4a2 2 0 000 4v4H4v-4a2 2 0 000-4z"/>',status:'<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
 sliders:'<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',lock:'<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 018 0v3"/>',
 bell:'<path d="M6 16V11a6 6 0 0112 0v5l2 2H4z"/><path d="M10 21h4"/>',pulse:'<path d="M3 12h4l3-7 4 14 3-7h4"/>',net:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18"/>',
 cert:'<rect x="4" y="3" width="16" height="13" rx="2"/><path d="M9 21l3-3 3 3v-5H9z"/>',doc:'<path d="M6 3h9l4 4v14H6z"/><path d="M9 11h7M9 15h7"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
 save:'<path d="M12 3v12M7 10l5 5 5-5M4 19h16"/>'});
const ic=n=>`<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${IC[n]||""}</svg>`;
function icons(root){(root||document).querySelectorAll("i[data-ic]").forEach(e=>{e.outerHTML=ic(e.dataset.ic)})}
icons();
const more=html=>`<details class="menu more"><summary title="Weitere Aktionen" aria-label="Weitere Aktionen">${ic("more")}</summary><div class="pop">${html}</div></details>`;
function closeMenus(except){document.querySelectorAll("details.menu[open]").forEach(d=>{if(d!==except)d.open=false})}
document.addEventListener("click",e=>{const m=e.target.closest("details.menu");closeMenus(m);
 if(m&&e.target.closest(".pop button"))setTimeout(()=>{m.open=false},0)});
document.addEventListener("keydown",e=>{if(e.key==="Escape")closeMenus()});
document.addEventListener("toggle",e=>{const d=e.target;if(!(d.matches&&d.matches("details.more"))||!d.open)return;
 const r=d.querySelector("summary").getBoundingClientRect(),pop=d.querySelector(".pop");pop.style.position="fixed";
 pop.style.right=Math.max(8,innerWidth-r.right)+"px";pop.style.top=(r.bottom+6)+"px";pop.style.left="auto";
 const h=pop.getBoundingClientRect().height;if(r.bottom+6+h>innerHeight-8)pop.style.top=Math.max(8,r.top-6-h)+"px"},true);
addEventListener("scroll",()=>document.querySelectorAll("details.more[open]").forEach(d=>d.open=false),{passive:true});
/* Status im Browser-Tab: Punkt am Symbol und „⚠ 1 Störung“ im Titel */
let FAV=null,FAVK="";
async function tabStatus(){if(!S)return;const ps=[...(S.raw||[]),...(S.system||[])];
 const bad=ps.filter(p=>!["Available","Printing"].includes(p.status)),hard=bad.filter(p=>["Unreachable","Disabled","Error"].includes(p.status));
 const lvl=hard.length?"bad":bad.length||S.queue.length?"warn":"ok",n=bad.length;
 const base=T("LinPrint – Druckerverwaltung");
 document.title=n?`⚠ ${n} ${T(n===1?"Störung":"Störungen")} – ${base}`:S.queue.length?`⚠ ${S.queue.length} ${T("wartend")} – ${base}`:base;
 if(FAVK===lvl)return;FAVK=lvl;
 try{if(FAV===null)FAV=await (await fetch("/favicon.svg")).text()}catch(e){FAV=""}
 let link=document.querySelector("link[rel=icon]");if(!link){link=document.createElement("link");link.rel="icon";document.head.appendChild(link)}
 if(lvl==="ok"||!FAV){link.href="/favicon.svg";return}
 const vb=(FAV.match(/viewBox="([^"]+)"/)||[,"0 0 64 64"])[1].split(/\s+/).map(Number),w=vb[2]||64,h=vb[3]||64,r=w*.21;
 const dot=`<circle cx="${vb[0]+w-r}" cy="${vb[1]+h-r}" r="${r}" fill="${lvl==="bad"?"#dc2626":"#f59e0b"}" stroke="#fff" stroke-width="${w*.05}"/>`;
 link.href="data:image/svg+xml,"+encodeURIComponent(FAV.replace(/<\/svg>\s*$/,dot+"</svg>"))}
const THEMES={gray:["gray","Darstellung: Grau"],dark:["moon","Darstellung: Dunkel"],light:["sun","Darstellung: Hell"],auto:["auto","Darstellung: Automatisch"]};
const THEME_NAMES={gray:"Grau",dark:"Dunkel",light:"Hell",auto:"Automatisch (System)"};
function showTheme(){const c=document.documentElement.dataset.theme||"gray";   /* Auswahlliste wie bei der Sprache */
 $("b-theme").innerHTML=Object.keys(THEMES).map(k=>`<option value="${k}"${k===c?" selected":""}>${esc(T(THEME_NAMES[k]))}</option>`).join("")}
function setTheme(n){if(!THEMES[n])return;document.documentElement.dataset.theme=n;try{localStorage.setItem("lp-theme",n)}catch(e){}showTheme()}
function cycleTheme(){const k=Object.keys(THEMES),c=document.documentElement.dataset.theme||"gray",n=k[(k.indexOf(c)+1)%k.length];
 document.documentElement.dataset.theme=n;try{localStorage.setItem("lp-theme",n)}catch(e){}showTheme()}
const fmtLen=cm=>cm==null?"–":cm>=100000?(cm/100000).toFixed(2)+"\u00a0km":(cm/100).toFixed(1)+"\u00a0m";
const ago=s=>s>=60?Math.floor(s/60)+" Min":s+" s";
const allNames=()=>[...S.raw,...S.system].map(p=>p.name);
const isZpl=n=>(S.raw||[]).some(r=>r.name===n&&(r.language||"zpl")==="zpl");
const opts=(sel,none,doc)=>`<option value="">${none}</option>`+allNames().filter(n=>!doc||!isZpl(n)).map(n=>`<option ${n===sel?"selected":""}>${esc(n)}</option>`).join("");
const t=(k,d)=>L[k]||d;
// ---- Übersetzung: jeder sichtbare Text wird beim Einfügen übersetzt (auch Dialoge, Meldungen, Druckerstatus) ----
let TR={},TRP=[],LANG="de";const SKIP=new Set(["SCRIPT","STYLE","PRE","CODE","TEXTAREA"]);
const norm=x=>x.replace(/\s+/g," ");
function setTR(strings){TR={};TRP=[];for(const k in (strings||{})){const n=norm(k);TR[n]=strings[k];
 if(n.includes("{0}"))TRP.push([new RegExp("^"+n.replace(/[.*+?^${}()|[\]\\]/g,"\\$&").replace(/\\\{(\d)\\\}/g,"(.+?)")+"$"),strings[k]])}
 TRP.sort((a,b)=>b[0].source.length-a[0].source.length)}
function tr1(k,d){if(TR[k]!=null)return TR[k];if(d>3)return null;
 for(const [re,v] of TRP){const m=k.match(re);if(m)return v.replace(/\{(\d)\}/g,(_,i)=>{const x=m[+i+1],y=tr1(x,d+1);return y==null?x:y})}
 for(const sep of [" · "," → "," – ",", "]){if(k.includes(sep)){const ps=k.split(sep),tp=ps.map(p=>tr1(p,d+1));if(tp.some(x=>x!=null))return ps.map((p,i)=>tp[i]==null?p:tp[i]).join(sep)}}
 return null}
function T(s){if(LANG==="de"||!s)return s;const m=String(s).match(/^(\s*)([\s\S]*?)(\s*)$/),k=norm(m[2]);if(!k)return s;const r=tr1(k,0);return r==null?s:m[1]+r+m[3]}
function trNode(n){if(n.parentElement&&SKIP.has(n.parentElement.tagName))return;const v=T(n.nodeValue);if(v!==n.nodeValue)n.nodeValue=v}
function trTree(r){if(LANG==="de"||!r)return;if(r.nodeType===3)return trNode(r);if(r.nodeType!==1||SKIP.has(r.tagName))return;
 const w=document.createTreeWalker(r,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode())trNode(n);
 for(const e of [r,...r.querySelectorAll("[placeholder],[title],[aria-label]")])for(const a of ["placeholder","title","aria-label"]){const v=e.getAttribute&&e.getAttribute(a);if(v){const x=T(v);if(x!==v)e.setAttribute(a,x)}}}
function labelTables(root){(root.querySelectorAll?[...(root.tagName==="TABLE"?[root]:[]),...root.querySelectorAll("table")]:[]).forEach(tb=>{
 const hs=[...tb.querySelectorAll("tr:first-child th")].map(h=>T(h.textContent.trim()));if(!hs.length)return;
 tb.querySelectorAll("tr").forEach(r=>[...r.children].forEach((c,i)=>{if(c.tagName==="TD"&&c.dataset.label!==(hs[i]||""))c.dataset.label=hs[i]||""}))})}
new MutationObserver(ms=>{for(const m of ms)m.addedNodes.forEach(n=>{if(n.nodeType===1)labelTables(n)})})
 .observe(document.documentElement,{childList:true,subtree:true});
new MutationObserver(ms=>{if(LANG==="de")return;for(const m of ms){if(m.type==="characterData")trNode(m.target);
 else if(m.type==="attributes"){const v=m.target.getAttribute(m.attributeName),x=T(v);if(v&&x!==v)m.target.setAttribute(m.attributeName,x)}
 else m.addedNodes.forEach(trTree)}})
 .observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:["placeholder","title","aria-label"]});
const _confirm=window.confirm.bind(window);window.confirm=m=>_confirm(T(m));
function setLang(l){document.cookie=`linprint_lang=${l};path=/;max-age=31536000;SameSite=Strict${location.protocol==="https:"?";Secure":""}`;location.reload()}
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const J=v=>esc(JSON.stringify(v));
function toast(msg,ok=true){const e=$("toast");e.textContent=msg;e.style.background=ok==="warn"?"#9a6700":ok?"#1a7f37":"#cf222e";e.style.display="block";clearTimeout(e._t);e._t=setTimeout(()=>e.style.display="none",ok===true?4000:9000)}
/* Meldung nach einem Druck: grün = gedruckt, gelb = wartet, rot = Fehler (Punkt 21/25) */
function jobToast(j){if(!j)return toast(T("Gesendet"));const lab=j.unit==="pages"||j.type==="pdf"&&!(S.raw||[]).some(p=>p.name===j.printer)?T("Dokument gedruckt"):T("Etikett gedruckt");
 if(j.status==="queued")return toast(T("Drucker nicht erreichbar – Auftrag wartet in der Warteschlange")+" ("+j.printer+")","warn");
 if(j.status==="error")return toast(T("Druck fehlgeschlagen")+" – "+(j.message||j.printer),false);
 toast("✓ "+lab+" – "+j.printer)}
let HID_AT=document.hidden?performance.now():0;document.addEventListener("visibilitychange",()=>{if(document.hidden)HID_AT=performance.now();else{HID_AT=0;if(typeof load==="function"&&S)load().catch(()=>{})}});
async function api(p,b){const t0=performance.now(),vis0=!document.hidden;let r;try{r=await fetch(p,b?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}:{})}
 catch(e){if(typeof brPush==="function"&&vis0&&!document.hidden&&navigator.onLine!==false)brPush("Netzwerk",e.message,p.split("?")[0]);throw e}
 if(r.status===401){location="/login";throw new Error("Bitte anmelden")}
 const ms=performance.now()-t0,frozen=!vis0||document.hidden||(HID_AT&&HID_AT>t0);/* 2.0.7: Wartezeit im Hintergrund/Schlaf ist nicht „langsam“ */
 if(typeof brPush==="function"&&(r.status>=500||(ms>3000&&!frozen)))brPush(r.status>=500?"Abfrage "+r.status:"Langsam",Math.round(ms)+" ms",p.split("?")[0]);
 const j=await r.json().catch(()=>({}));if(!r.ok||j.ok===false)throw new Error(j.error||r.statusText);return j}
function applyLang(){document.querySelectorAll("[data-t]").forEach(e=>{if(!e.dataset.orig)e.dataset.orig=e.textContent;e.textContent=t(e.dataset.t,e.dataset.orig)})}
function defBtns(n){return `<button onclick='setDef("label",${J(n)})'>Als Standard für Etiketten</button>`+(isZpl(n)?"":`
 <button onclick='setDef("document",${J(n)})'>Als Standard für Dokumente</button>`)}
async function setDef(k,n){if(await cfChange("Standarddrucker",[[k==="label"?"Etikettendrucker (ZPL/SVG)":"Dokumentdrucker (PDF)",S.defaults[k]||"",n]]))act(()=>api("/ui/api/defaults",{[k]:n}),T("Standarddrucker")+": "+(n||"–"))}
function tags(n){const d=S.defaults;return (n===d.label?`<span class="badge on">Standard Etikett</span>`:"")+(n===d.document?`<span class="badge on">Standard Dokument</span>`:"")}
/* Link zur Weboberfläche des Druckers (LinPrint erkennt https/Port selbst, siehe printer_web_url) */
function webLink(name){const o=(S&&S.overview||[]).find(x=>x.name===name);return o&&o.web?`<div class="small"><a href="${esc(o.web)}" target="_blank" rel="noopener" style="color:var(--acc)" title="${esc(T("Viele Drucker nutzen ein eigenes Zertifikat – eine Warnung im Browser beim ersten Öffnen ist normal."))}">${esc(T("Druckeroberfläche"))} ↗</a></div>`:""}
function labWarn(n,big){const w=(S.label_warn||{})[n];if(!w)return"";const t=T("Etikettenformat passt nicht")+": "+T("Portal")+" "+w.portal+" · "+T("Drucker")+" "+w.label;
 return big?`<div class="alert" style="margin-top:10px">${esc(t)} – ${esc(T(w.action||""))}.${isUser()?"":` <a href="#" onclick='openZebra(${J(n)});return false'>${esc(T("Etikettengrösse …"))}</a>`}</div>`:`<div class="small warn-t" title="${esc(t)}">${esc(T("Etikettenformat passt nicht"))}</div>`}
const isUser=()=>!!(S&&S.role==="user");/* 2.1.6: Rolle „Benutzer“ */
/* 2.0.7 (Punkt 60): Drucker mit Problem rot wie auf Übersicht und Statusseite; passende Aktion zuerst */
const pLight=p=>["Available","Printing"].includes(p.status)?"ok":p.status?"bad":"warn";
function rawRow(p){const n=J(p.name);const where=p.conn==="usb"?`USB ${esc(p.device)}`:`${esc(p.ip)}:${esc(p.port)}`;const lt=pLight(p),paused=/Pausiert/.test(p.status_text||"")&&p.language==="zpl";
 const hint=lt==="ok"?"":T(hintFor(p)[1]).replace(T("Der Drucker ist pausiert – „Fortsetzen“ drücken."),T("Taste Pause am Drucker drücken oder „Fortsetzen“."));
 return `<tr data-printer="${esc(p.name)}" class="${lt==="ok"?"":"prob"}"><td><b>${esc(p.name)}</b><span class="tagrow">${tags(p.name)}</span><div class="small">${esc(p.model||"")}</div></td><td>${where}<div class="small">${p.language==="zpl"?"ZPL":"unverändert"} · ${esc(p.dpi)} dpi</div>${webLink(p.name)}</td>
 <td class="st ${lt==="ok"?esc(p.status):"bad"}">${lt==="ok"?"":`<b class="pst">${esc(T("Druckt nicht"))}</b> – `}${esc(p.status_text)}${hint?`<div class="phn">${esc(hint)}</div>`:""}${labWarn(p.name)}</td><td class="act">
 ${paused?`<button class="pri" onclick='simpleAct(${n},"resume")'>${esc(T("Fortsetzen"))}</button>`:""}${p.language==="zpl"?`<button class="${paused?"":"pri"}" onclick='openZebra(${n})'>Verwalten</button>`:""}
 <button onclick='testPrint(${n},"zpl")'>Testetikett</button>
 ${more(defBtns(p.name)+`<button onclick='renamePrinter(${n})'>${esc(T("Umbenennen…"))}</button><hr><button class="del" onclick='delPrinter(${n},"raw")'>Entfernen</button>`)}</td></tr>`}
/* 2.0.5: Drucker umbenennen – derselbe Name in LinPrint, im Befundportal und auf dem Zebra */
function renamePrinter(old){closeMenus();const d=cfOpen(`<h3>${esc(T("Drucker umbenennen"))}</h3><div class="bd">
  <label class="fl" style="display:flex;flex-direction:column;gap:6px">${esc(T("Neuer Name"))}<input id="rn-in" maxlength="20" autocomplete="off" spellcheck="false" value="${esc(old)}"></label>
  <div class="alert ok" style="margin-top:10px">${esc(T("Dieser Name erscheint im Befundportal unter „Drucker“ und auf dem Zebra selbst (Gerätename)."))}</div>
  <p class="small" id="rn-prev"></p>
  <p class="small">${esc(T("Standarddrucker, Arbeitsplätze, Statistik und Warteschlange übernehmen den neuen Namen. Ist der Zebra gerade nicht erreichbar, wird der Name dort nachgetragen."))}</p>
  <p class="small">${esc(T("1–20 Zeichen: Buchstaben, Zahlen, Leerzeichen, - und _"))}</p></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="rn-go">${esc(T("Umbenennen …"))}</button></div>`);
 const i=$("rn-in"),g=$("rn-go"),ok=v=>/^[A-Za-z0-9ÄÖÜäöüÀ-ÿ][A-Za-z0-9ÄÖÜäöüÀ-ÿ _-]{0,19}$/.test(v)&&v!==old;
 const up=()=>{const v=i.value.trim();g.disabled=!ok(v);$("rn-prev").innerHTML=`${esc(T("Befundportal"))} → ${esc(T("Drucker"))}: <b>${esc(v||"–")}</b>`};
 i.oninput=up;i.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();if(!g.disabled)g.click()}};up();setTimeout(()=>{i.focus();i.select()},40);
 g.onclick=async()=>{const v=i.value.trim();await new Promise(r=>{d.addEventListener("close",()=>setTimeout(r,0),{once:true});d.close()});
  if(!await cfAsk("Drucker umbenennen",`<table><tr><td>${esc(T("Name"))}</td><td class="o">${esc(old)}</td><td class="a">→</td><td class="n">${esc(v)}</td></tr></table><p class="small">${esc(T("Dieser Name erscheint im Befundportal unter „Drucker“ und auf dem Zebra selbst (Gerätename)."))}</p>`,"Umbenennen",false,true))return;
  try{const r=await api("/ui/api/printers/rename",{name:old,new:v});
   toast(T(r.zebra==="pending"?"Umbenannt – auf dem Zebra wird der Name nachgetragen, sobald er erreichbar ist":r.zebra==="ok"?"Umbenannt – auch auf dem Zebra":"Umbenannt")+": "+old+" → "+v,true);load()}catch(x){toast(x.message,false)}}}
/* Büro-/Dokumentdrucker: Schalter, Installation aus dem Browser, Liste */
let CUPSP=null;
function sysRender(){const fp=$("fx-cupsp");if(fp)fp.innerHTML=CUPSP&&!CUPSP.remove?cupsProgHTML(CUPSP):"";
 if(CUPSP){const pd=$("prog-dlg");if(!pd||!pd.dataset.cups){progDlg(T(CUPSP.remove?"CUPS deinstallieren":"CUPS installieren"));$("prog-dlg").dataset.cups=1}
  if($("prog-bd"))$("prog-bd").innerHTML=cupsProgHTML(CUPSP);progPill(CUPSP.pct>=100||CUPSP.error?null:T(CUPSP.remove?"CUPS wird deinstalliert":"CUPS wird installiert")+" … "+CUPSP.pct+" %")}
 else{const pd=$("prog-dlg");if(pd&&pd.dataset.cups){delete pd.dataset.cups}}const e=$("sys");if(!e||!S)return;
 if(CUPSP){e.innerHTML=cupsProgHTML(CUPSP);return}
 if(S.cups&&S.cups_enabled){e.innerHTML=`<div class="btns" style="margin-bottom:10px"><button class="pri" onclick='openAdd({suggest:"cups"})'>${esc(T("Büro-/Dokumentdrucker hinzufügen…"))}</button>
   <button onclick="pgShow('search-card',true)">${esc(T("Im Netz suchen"))}</button></div>`+(S.system.length?table(S.system,sysRow,["Drucker","Geräte-URI","Status"]):`<p class="empty">${esc(T("Noch kein Büro-/Dokumentdrucker. HP und Brother werden bei der Suche als Vorschlag angezeigt."))}</p>`)
   +`<div class="btns" style="margin-top:14px;justify-content:flex-end"><button onclick="cupsSwitch(false)">${esc(T("Ausschalten…"))}</button><button class="del" onclick="cupsRemove()">${esc(T("CUPS deinstallieren…"))}</button></div>`;return}
 if(S.cups){e.innerHTML=`<p class="hint">${esc(T("Büro-/Dokumentdrucker sind ausgeschaltet – LinPrint druckt nur auf Etikettendrucker. CUPS ist installiert."))}</p>
   <div class="btns"><button class="pri" onclick="cupsSwitch(true)">${esc(T("Einschalten…"))}</button><button class="del" onclick="cupsRemove()">${esc(T("Deinstallieren…"))}</button></div>`;return}
 e.innerHTML=`<p class="hint">${esc(T("Für HP-, Brother- und andere A4-Drucker braucht LinPrint CUPS. Ohne CUPS bleibt LinPrint schlanker – für reine Etikettendrucker ist es nicht nötig."))}</p>
  <div class="btns"><button class="pri" onclick="cupsInstall()">${esc(T("CUPS installieren…"))}</button></div>`}
/* 2.0.4: Ausschalten = nur deaktivieren (CUPS bleibt installiert); Deinstallieren nur per Shell */
async function cupsSwitch(on){if(!on){const n=(S.system||[]).length;
  const d=cfOpen(`<h3>${esc(T("Büro-/Dokumentdrucker (CUPS) ausschalten"))}</h3><div class="bd">
  <p style="margin-top:0">${esc(T("LinPrint druckt danach nicht mehr auf Büro-/Dokumentdrucker. CUPS bleibt installiert – die Warteschlangen bleiben erhalten und lassen sich jederzeit wieder einschalten."))}</p>
  ${n?`<div class="alert bad">${esc(T("{0} Büro-/Dokumentdrucker werden nicht mehr verwendet; der Standard-Dokumentdrucker wird geleert.").replace("{0}",n))}</div>`:""}
  <p><button onclick="backup()">${ic("save")} ${esc(T("Vorher Sicherung herunterladen"))}</button></p>
  <div class="hint">${esc(T("Wird CUPS gar nicht mehr gebraucht, lässt es sich auch ganz entfernen (löscht alle Büro-Warteschlangen)."))}</div></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="del" onclick="$('cf-dlg').close();cupsRemove()">${esc(T("Deinstallieren…"))}</button><button class="del" id="cups-off">${esc(T("Nur ausschalten"))}</button></div>`,true);
  $("cups-off").onclick=()=>{d.close();api("/ui/api/features",{changes:{cups:false}}).then(()=>{toast(T("Übernommen"));load()}).catch(x=>toast(x.message,false))};return}
 cfAsk("Änderung bestätigen",`<table><tr><td>${esc(T("Büro-/Dokumentdrucker (CUPS)"))}</td><td class="o">${esc(T(on?"Aus":"Ein"))}</td><td class="a">→</td><td class="n${on?"":" off"}">${esc(T(on?"Ein":"Aus"))}</td></tr></table>`,"Bestätigen",!on,true)
 .then(o=>o&&api("/ui/api/features",{changes:{cups:on}}).then(()=>{toast(T("Übernommen"));load()}).catch(x=>toast(x.message,false)))}
/* 2.0.5: Konfiguration zurücksetzen (nur Debugging) – Häkchen wählen, „reset“ eintippen; Knopf erst mit Auswahl + Wort */
const RST=[["printers","Drucker",1,"Etiketten- und Büro-Drucker"],["settings","Einstellungen",1,"Funktionen, RMM, Benachrichtigungen, Sicherheit, Ansicht"],
 ["pcs","Arbeitsplätze und PCs",1,""],["stats","Statistik, Letzte Drucke und Meldungen",1,""],["notes","Debugging-Notizen",1,""],
 ["praxis","Praxis-Stammdaten",0,""],["statuspage","Statusseite",0,"Logo, Name, Hinweis, Support"],["certs","Zertifikate",0,"Werden neu erzeugt – alle PCs müssen das Zertifikat neu importieren."]];
function resetDlg(){const d=cfOpen(`<h3>${esc(T("Konfiguration zurücksetzen"))}</h3><div class="bd">
  <p style="margin-top:0">${esc(T("Ausgewählte Teile werden auf den Zustand einer Neuinstallation zurückgesetzt."))}</p>
  <div class="rstl">${RST.map(([k,n,on,h])=>`<label class="chk"><input type="checkbox" data-r="${k}"${on?" checked":""}> <span><b>${esc(T(n))}</b>${h?`<br><span class="small${k==="certs"?" bad":""}">${esc(T(h))}</span>`:""}</span></label>`).join("")}</div>
  <div class="alert ok" style="margin-top:12px">${esc(T("Bleibt immer: IP-Adresse/Netzwerk, Ports, Admin-Konto mit Passwort."))}</div>
  <p class="small">${esc(T("Vorher wird automatisch eine Sicherung angelegt (System → Sicherung)."))}</p>
  <label class="typeconf">${esc(T("Zum Bestätigen „{0}“ eintippen").replace("{0}","reset"))}<input id="rst-w" autocomplete="off" spellcheck="false" autocapitalize="off" placeholder="reset"></label></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="del" id="rst-go" disabled>${esc(T("Zurücksetzen"))}</button></div>`,true);
 const w=$("rst-w"),g=$("rst-go"),sel=()=>[...d.querySelectorAll("[data-r]")].filter(c=>c.checked).map(c=>c.dataset.r);
 const upd=()=>{g.disabled=!(sel().length&&w.value.trim().toLowerCase()==="reset")};d.querySelectorAll("[data-r]").forEach(c=>c.onchange=upd);w.oninput=upd;
 w.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();if(!g.disabled)g.click()}};
 g.onclick=()=>{const p=sel();d.close();api("/ui/api/reset",{parts:p,confirm:"reset"}).then(r=>{toast(T("Zurückgesetzt – LinPrint startet neu"));setTimeout(()=>location.reload(),6000)}).catch(x=>toast(x.message,false))}}
/* 2.0.5: Logo oben links → Übersicht */
(function(){const h=$("b-home");if(h)h.title=T("Zur Übersicht")})();
/* 2.0.5: ⋯-Menüs – auf dem Handy als Fenster von unten, am Computer passend zum Platz */
document.addEventListener("toggle",e=>{const d=e.target;if(!d.matches||!d.matches("details.menu")||!d.open)return;const p=d.querySelector(".pop");if(!p)return;
 if(MOB()){p.style.position=p.style.left=p.style.right=p.style.top=p.style.bottom="";p.classList.remove("up");document.body.classList.add("sheet");return}
 if(d.matches(".more"))return;p.style.left=p.style.right=p.style.top=p.style.bottom="";p.classList.remove("up");
 const r=p.getBoundingClientRect();if(r.left<8){p.style.left="0";p.style.right="auto"}if(r.bottom>innerHeight-8&&d.getBoundingClientRect().top>r.height+16)p.classList.add("up")},true);
document.addEventListener("toggle",e=>{if(e.target.matches&&e.target.matches("details.menu")&&!e.target.open&&!document.querySelector("details.menu[open]"))document.body.classList.remove("sheet")},true);
document.addEventListener("click",e=>{if(document.body.classList.contains("sheet")&&!e.target.closest("details.menu .pop,details.menu>summary")){document.querySelectorAll("details.menu[open]").forEach(x=>x.open=false);document.body.classList.remove("sheet")}},true);
/* 2.0.5: Reiter oben – Verlauf rechts, wenn es weitergeht */
setInterval(()=>{const t=$("pgtabs");if(t)t.classList.toggle("more",t.scrollWidth>t.clientWidth+4&&t.scrollLeft+t.clientWidth<t.scrollWidth-4)},700);
/* 2.0.5: „Über LinPrint“ – Kontakt für Debugging (debug.dev_email, falls eingetragen) */
const _loadInfo205=loadInfo;loadInfo=async function(){await _loadInfo205();const d=S&&S.debug_set,e=$("info");
 if(e&&d&&d.dev&&!e.querySelector(".devmail"))e.insertAdjacentHTML("beforeend",`<div class="kv devmail" style="margin-top:12px"><span>${esc(T("Debugging / Fehlermeldungen"))}</span><span><a href="mailto:${esc(d.dev)}">${esc(d.dev)}</a></span></div>`)};
/* 2.0.5: Bereich „Debugging“ (nur im Debugging-Modus) */
function dbgAddPage(){const t=$("dbgp-t");if(!t.value.trim())return;$("dbg-t").value=t.value;dbgAdd().then(()=>{t.value=""})}
function dbgPage(){const d=S&&S.debug_set;if(!d)return;
 const sw=(id,on,title,sub,dis)=>`<div class="fx"><div class="tx"><b>${esc(T(title))}</b><span>${sub}</span></div><button class="sw" id="${id}" role="switch" aria-checked="${!!on}"${dis?" disabled":""}><span class="lb">${esc(T(on?"Ein":"Aus"))}</span><span class="tr"></span></button></div>`;
 if($("dbg-sw")&&!document.activeElement.closest("#dbg-sw")){$("dbg-sw").innerHTML=
  sw("dbg-dev",d.send_dev,"Senden an den Entwickler erlauben",d.dev?esc(d.dev)+" · "+esc(T("nur nach Klick auf „Senden …“")):`<span class="warn-t">${esc(T("Keine Entwickler-Adresse eingetragen – unten unter „Entwickler-Adresse“ eintragen."))}</span>`,!d.dev)+
  sw("dbg-br",d.browser_log,"Browser-Fehler der Weboberfläche mitschreiben",esc(T("Fehler, langsame Abfragen, Browser und Bildschirmgrösse – keine Feldinhalte, keine Patientendaten")))+
  sw("dbg-pimg",(S.features.find(f=>f.key==="portal_image")||{}).on,"Etiketten vom Portal immer als Bild drucken",esc(T("Notfall-Schalter: Aus = automatisch (ZPL, wenn mitgeschickt und passend, sonst Bild). Ein = immer das Bild, z.B. wenn die ZPL eines Portals falsch druckt.")));
  $("dbg-sw").querySelectorAll(".sw").forEach(b=>{b.classList.toggle("is-on",b.getAttribute("aria-checked")==="true");b.onclick=()=>b.id==="dbg-pimg"?dbgImg(b.getAttribute("aria-checked")!=="true"):dbgSet(b.id==="dbg-dev"?"send_dev":"browser_log",b.getAttribute("aria-checked")!=="true")})}
 if($("dbg-to")&&document.activeElement!==$("dbg-to"))$("dbg-to").value=d.report_email||"";if($("dbg-dev-in")&&document.activeElement!==$("dbg-dev-in"))$("dbg-dev-in").value=d.dev||"";
 if($("dbg-to-h"))$("dbg-to-h").innerHTML=d.to?`${esc(T("Gesendet wird an"))} <b>${esc(d.to)}</b>${d.smtp?"":" – "+esc(T("SMTP-Server fehlt (Benachrichtigungen), bis dahin nur Herunterladen"))}`:esc(T("Kein Empfänger – nur Herunterladen. Adresse unten eintragen oder unter Praxis → Statusseite die Support-E-Mail."));
 if($("dbg-tls"))$("dbg-tls").innerHTML=d.tls&&d.tls.length?d.tls.map(c=>`<div class="alert ${c.state==="rejected"?"bad":""}" style="margin-bottom:8px"><b>${esc(c.host||c.ip)}</b> (${esc(c.ip)}) – ${esc(T(c.state==="rejected"?"Zertifikat abgelehnt":"Warnung im Browser weggeklickt"))}${c.fail?" · "+esc(c.fail.replace("T"," ")):""}<br><span class="small">${esc(T("Lösung: auf diesem PC das Zertifikat installieren (Zertifikate → Eigene CA), Browser neu starten."))}</span></div>`).join(""):`<p class="empty">${esc(T("Alle PCs vertrauen dem Zertifikat."))}</p>`;
 if($("dbg-cap")){$("dbg-cap").innerHTML=capText(true);capList()}}
async function dbgSet(k,v){if(!await cfChange("Debugging",[[k==="send_dev"?"Senden an den Entwickler erlauben":"Browser-Fehler mitschreiben",onoff(!v),onoff(v)]]))return;
 try{await api("/ui/api/debug/settings",{[k]:v});toast(T("Übernommen"));await load();brInit()}catch(e){toast(e.message,false)}}
async function dbgImg(v){if(!await cfChange("Änderung bestätigen",[["Etiketten vom Portal immer als Bild drucken",onoff(!v),onoff(v)]]))return;
 try{await api("/ui/api/features",{changes:{portal_image:v}});toast(T("Übernommen")+": "+T("Etiketten vom Portal immer als Bild drucken")+" – "+T(onoff(v)));load()}catch(e){toast(e.message,false)}}
async function dbgSaveDev(){const v=$("dbg-dev-in").value.trim();if(!await cfChange("Debugging",[["Entwickler-Adresse",S.debug_set.dev||"",v]]))return;
 try{await api("/ui/api/debug/settings",{dev_email:v});toast(T("Gespeichert")+": "+(v||"–"));load()}catch(e){toast(e.message,false)}}
async function dbgSaveTo(){const v=$("dbg-to").value.trim();if(!await cfChange("Debugging",[["Empfänger",S.debug_set.report_email||"",v]]))return;
 try{await api("/ui/api/debug/settings",{report_email:v});toast(T("Gespeichert")+": "+(v||T("Support-E-Mail")));load()}catch(e){toast(e.message,false)}}
/* Senden mit Vorschau: Häkchen pro Teil, IPs/Rechnernamen unkenntlich, Herunterladen immer möglich */
async function sendDlg(parts){const d=S.debug_set||{},P=[["diag","Diagnose (Prüfungen, Gerät, Funktionen)"],["log","Systemlog"],["notes","Debugging-Notizen"]];
 const dl=cfOpen(`<h3>${esc(T("Debugging-Infos senden"))}</h3><div class="bd">
  <div class="rstl">${P.map(([k,l])=>`<label class="chk"><input type="checkbox" data-p="${k}"${parts.includes(k)?" checked":""}> <span>${esc(T(l))}</span></label>`).join("")}
  <label class="chk"><input type="checkbox" id="sd-anon"> <span>${esc(T("IP-Adressen und Rechnernamen unkenntlich machen"))}</span></label></div>
  <div id="sd-st" style="margin-top:12px">${mailState(d)}</div>
  <pre id="sd-prev" style="max-height:38vh;margin-top:10px">${esc(T("Vorschau wird geladen …"))}</pre></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button id="sd-dl">${esc(T("Herunterladen"))}</button><button class="pri" id="sd-go">${esc(T("Senden"))}</button></div>`);
 const sel=()=>[...dl.querySelectorAll("[data-p]")].filter(c=>c.checked).map(c=>c.dataset.p),anon=()=>$("sd-anon").checked;let txt="";
 const prev=async()=>{try{const r=await api("/ui/api/debug/preview",{parts:sel(),anon:anon()});txt=r.text;$("sd-prev").textContent=txt}catch(e){$("sd-prev").textContent=e.message}};
 dl.querySelectorAll("input").forEach(c=>c.onchange=prev);prev();
 $("sd-dl").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([txt],{type:"text/plain"}));a.download=`linprint-debug-${new Date().toISOString().slice(0,16).replace(/[:T]/g,"")}.txt`;a.click()};
 $("sd-go").onclick=async()=>{const b=$("sd-go"),st=$("sd-st");
  if(!d.to||!d.smtp||!sel().length){st.innerHTML=mailState(d,!sel().length);st.querySelector(".alert").classList.add("flash");return}
  b.disabled=true;b.textContent=T("Wird gesendet …");
  try{const r=await api("/ui/api/debug/send",{parts:sel(),anon:anon()});dl.close();toast(T("Logs gesendet an {0}").replace("{0}",r.to))}
  catch(e){b.disabled=false;b.textContent=T("Nochmals senden");st.innerHTML=`<div class="alert bad"><b>${esc(T("Senden fehlgeschlagen"))}</b><br>${esc(e.message)}<div class="btns" style="margin-top:8px"><button type="button" onclick="$('sd-dl').click()">${ic("download")} ${esc(T("Stattdessen herunterladen"))}</button><button type="button" onclick="$('cf-dlg').close();pgShow('mail-card',true)">${esc(T("E-Mail-Einstellungen …"))}</button></div></div>`;toast(T("Senden fehlgeschlagen"),false)}}}
async function mailTest(){const to=$("mt-to").value.trim(),st=$("mt-st");if(!to)return toast(T("Bitte eine Empfänger-Adresse eingeben"),false);
 if(document.querySelector("[id^=al-smtp][data-dirty],#al-email_from[data-dirty]")){st.innerHTML=`<div class="alert">${esc(T("Zuerst die geänderten Einstellungen speichern."))}</div>`;return}
 st.innerHTML=`<div class="alert">${esc(T("Wird gesendet …"))}</div>`;
 try{await api("/ui/api/mail/test",{to});st.innerHTML=`<div class="alert ok">${esc(T("Test-E-Mail gesendet an {0}").replace("{0}",to))}</div>`;toast(T("Test-E-Mail gesendet an {0}").replace("{0}",to))}
 catch(e){st.innerHTML=`<div class="alert bad"><b>${esc(T("Senden fehlgeschlagen"))}</b><br>${esc(e.message)}</div>`;toast(T("Senden fehlgeschlagen"),false)}}
/* 2.0.9 (Punkt 112): Empfangsdienst auf der E-Mail-Seite */
function relayFill(){const d=(S&&S.debug_set)||{},u=$("rl-url");if(!u)return;if(!u.dataset.dirty)u.value=d.relay_url||"";
 $("rl-tok").placeholder=d.relay?T("(gespeichert – leer lassen)"):"";$("rl-off").hidden=!d.relay_url;
 $("rl-st").innerHTML=d.relay?`<b>✓ ${esc(T("eingerichtet"))}</b>`:esc(T("nicht eingerichtet"))}
async function relaySave(){const d=S.debug_set||{},u=$("rl-url").value.trim(),t=$("rl-tok").value.trim();
 if(!await cfChange(T("Empfangsdienst"),[["Adresse",d.relay_url||"",u],...(t?[["Token",d.relay?"••••":"","••••"]]:[])]))return;
 act(async()=>{await api("/ui/api/relay",{url:u,token:t});$("rl-tok").value="";delete $("rl-url").dataset.dirty;await load()},T("Gespeichert"))}
async function relayOff(){if(!await cfChange(T("Empfangsdienst"),[["Adresse",(S.debug_set||{}).relay_url||"",""]]))return;
 act(async()=>{await api("/ui/api/relay",{url:"",token:""});$("rl-url").value="";await load()},T("Empfangsdienst ausgeschaltet"))}
const relayTest=()=>act(async()=>{await api("/ui/api/relay/test",{});toast(T("Testnachricht an den Empfangsdienst gesendet"))});
function mailUse(){relayFill();const e=$("mail-use");if(!e||!S)return;const a=S.alerts||{},d=S.debug_set||{},sup=S.mail_support||"",tk=S.ticket_email||"";
 const row=(l,to,go)=>`<span>${esc(T(l))}</span><span>${to?esc(to):`<span class="warn-t">${esc(T("kein Empfänger"))}</span>`} · <a href="#" onclick="pgShow('${go}',true);return false">${esc(T("ändern …"))}</a></span>`;
 e.innerHTML=(a.smtp_host?"":`<span></span><span class="warn-t">${esc(T("Kein SMTP-Server eingetragen – es werden keine E-Mails versendet."))}</span>`)+
  row("Benachrichtigungen",a.email_to,"al-card")+row("Support-Tickets",tk||sup,"tk-card")+(d.relay?`<span>${esc(T("Debugging „Senden …“"))}</span><span>${esc(T("Empfangsdienst (ohne SMTP)"))}</span>`:row("Debugging „Senden …“",d.to,"dbgt-card"));
 const h=$("al-mailhint");if(h)h.innerHTML=a.smtp_host?esc(T("Versand über"))+" "+esc(a.smtp_host):`${esc(T("Kein SMTP-Server eingetragen."))} <a href="#" onclick="pgShow('mail-card',true);return false">${esc(T("E-Mail einrichten …"))}</a>`}
/* Klarer Zustand vor dem Senden: bereit / SMTP fehlt / Empfänger fehlt – Knopf ist nie stumm gesperrt */
function mailState(d,noparts){if(noparts)return `<div class="alert">${esc(T("Bitte mindestens einen Teil auswählen."))}</div>`;
 if(d.relay)return `<div class="alert ok">${esc(T("Bereit"))} – ${esc(T("geht an den Empfangsdienst"))}</div>`;
 if(!d.smtp)return `<div class="alert">${esc(T("Kein SMTP-Server eingetragen – E-Mails können nicht versendet werden."))} <a href="#" onclick="$('cf-dlg').close();pgShow('mail-card',true);return false">${esc(T("E-Mail einrichten …"))}</a> ${esc(T("Bis dahin: Herunterladen."))}</div>`;
 if(!d.to)return `<div class="alert">${esc(T("Kein Empfänger eingetragen."))} <a href="#" onclick="$('cf-dlg').close();pgShow('dbgt-card',true);return false">${esc(T("Empfänger eintragen …"))}</a></div>`;
 return `<div class="alert ok">${esc(T("Bereit"))} – ${esc(T("geht an"))} <b>${esc(d.to)}</b></div>`}
/* Einschalten des Debugging-Modus: Fenster mit zwei Häkchen (standardmässig leer) */
function debugOnDlg(){const d=(S&&S.debug_set)||{};const dl=cfOpen(`<h3>${esc(T("Debugging-Modus einschalten"))}</h3><div class="bd">
  <p style="margin-top:0">${esc(T("Im Debugging-Modus gibt es den Bereich „Debugging“ mit Notizen, Logs und Mitschnitt."))}</p>
  <div class="rstl" style="grid-template-columns:1fr">
  <div><label class="chk"><input type="checkbox" id="do-dev"${d.dev?"":" disabled"}> <span><b>${esc(T("Debugging-Infos an den Entwickler senden erlauben"))}</b><br><span class="small">${d.dev?esc(d.dev)+" · ":""}${esc(T("Gesendet wird nur nach Klick auf „Senden …“, mit Vorschau. Keine Druckinhalte und keine Passwörter."))}</span></span></label>
  ${d.dev?"":`<div class="alert warn" style="margin-top:8px">${esc(T("Keine Entwickler-Adresse eingetragen – hier eintragen, dann lässt sich das Senden erlauben."))}
   <label class="fl" style="display:flex;flex-direction:column;gap:6px;margin-top:8px">${esc(T("Entwickler-Adresse (E-Mail)"))}<input id="do-mail" type="email" autocomplete="off" data-lpignore="true" data-1p-ignore data-bwignore placeholder="name@beispiel.ch"></label></div>`}</div>
  <label class="chk"><input type="checkbox" id="do-br"> <span><b>${esc(T("Browser-Fehler der Weboberfläche mitschreiben"))}</b><br><span class="small">${esc(T("Fehler, langsame Abfragen, Browser und Bildschirmgrösse – keine Feldinhalte, keine Patientendaten"))}</span></span></label></div>
  <p class="small">${esc(T("Beides lässt sich unter Debugging → Werkzeuge wieder ausschalten. Beim Beenden des Debugging-Modus geht beides automatisch aus."))}</p></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="do-go">${esc(T("Einschalten"))}</button></div>`);
 const MRX=/^[^@\s]+@[^@\s]+\.[^@\s]+$/,mi=$("do-mail");if(mi)mi.oninput=()=>{const okm=MRX.test(mi.value.trim());$("do-dev").disabled=!okm;if(!okm)$("do-dev").checked=false};
 $("do-go").onclick=async()=>{const mail=mi?mi.value.trim():"";if(mail&&!MRX.test(mail)){toast(T("Ungültige E-Mail-Adresse"),false);return}
  const v={on:true,send_dev:$("do-dev").checked&&!!(d.dev||mail),browser_log:$("do-br").checked};dl.close();
  try{if(mail){await api("/ui/api/features",{changes:{debug_mode:{on:true,send_dev:false,browser_log:v.browser_log}}});await api("/ui/api/debug/settings",{dev_email:mail,send_dev:v.send_dev})}
   else await api("/ui/api/features",{changes:{debug_mode:v}});toast(T("Übernommen"));delete PEND.debug_mode;await load();brInit()}catch(e){toast(e.message,false)}}}
/* Browser-Fehler mitschreiben (nur wenn eingeschaltet): Fehler, Promise-Fehler, fehlgeschlagene/langsame Abfragen */
let BR={q:[],on:false,t:0};
function brCtx(){return [PG_CUR||"",document.body.classList.contains("simple")?"vereinfacht":"erweitert",innerWidth+"×"+innerHeight,LANG,(navigator.userAgent.match(/(Firefox|Edg|Chrome|Safari)\/[\d.]+/)||[""])[0]].join(" · ")}
function brPush(kind,msg,where){if(!BR.on||document.hidden)return;msg=String(msg||"").slice(0,300);where=String(where||"").slice(0,120);
 const k=kind+"|"+(kind==="Langsam"?"":msg)+"|"+where,o=BR.q.find(e=>e.k===k);if(o){o.n=(o.n||1)+1;if(kind==="Langsam")o.msg=msg;return}   /* 2.0.7: gleiche Meldung zusammenfassen */
 if(BR.q.length>30)return;BR.q.push({k,kind,msg,where,ctx:brCtx(),n:1});
 clearTimeout(BR.t);BR.t=setTimeout(brFlush,3000)}
function brFlush(){if(!BR.q.length)return;const ev=BR.q.splice(0).map(({k,...e})=>e);fetch("/ui/api/debug/browser",{method:"POST",headers:{"Content-Type":"application/json","X-Requested-With":"linprint"},body:JSON.stringify({events:ev})}).catch(()=>{})}
function brInit(){BR.on=!!(S&&S.debug&&S.debug_set&&S.debug_set.browser_log)}
addEventListener("error",e=>brPush("Fehler",e.message,(e.filename||"").split("/").pop()+":"+e.lineno));
addEventListener("unhandledrejection",e=>brPush("Promise",e.reason&&(e.reason.message||e.reason),""));
/* 2.0.5: CUPS aus dem Browser deinstallieren – rotes Fenster, Wort eintippen, Fortschritt, läuft im Hintergrund weiter */
async function cupsRemove(){const n=(S.system||[]).length;
 if(!await cfAskType("CUPS deinstallieren",`<p style="margin-top:0">${esc(T("Folgende Pakete werden entfernt:"))}</p><p><code>${(S.cups_packages||[]).map(esc).join(" ")}</code></p>
  <div class="alert bad">${esc(T("Alle Büro-/Dokumentdrucker (CUPS-Warteschlangen) werden gelöscht."))}${n?" "+esc(T("Betroffen: {0} Drucker.").replace("{0}",n)):""} ${esc(T("Etikettendrucker sind nicht betroffen."))}</div>
  <p><button onclick="backup()">${ic("save")} ${esc(T("Vorher Sicherung herunterladen"))}</button></p><p class="small">${esc(T("Am Ende startet LinPrint kurz neu. Später wieder installierbar mit „CUPS installieren…“."))}</p>`,"deinstallieren","Deinstallieren"))return;
 try{const r=await api("/ui/api/cups/remove",{});if(r.started===false){toast(T("CUPS ist nicht installiert"));return load()}
  CUPSP={pct:5,step:T("Wird vorbereitet"),running:true,remove:true};sysRender();cupsRemovePoll()}catch(x){helperErr(x.message)}}
async function cupsRemovePoll(){let u=null;try{u=await api("/ui/api/cups/remove")}catch(x){}
 if(u){CUPSP={...u,remove:true};sysRender();if(u.error){CUPSP=null;$("sys").innerHTML=cupsProgHTML({...u,remove:true});return}
  if(!u.installed&&!u.running){CUPSP={...u,remove:true,pct:100,step:T("Fertig – LinPrint startet kurz neu")};sysRender();toast(T("CUPS wurde deinstalliert"));setTimeout(()=>{CUPSP=null;load()},6000);return}}
 setTimeout(cupsRemovePoll,1500)}
function cupsInstall(){cfAsk("CUPS installieren",`<p>${esc(T("Folgende Pakete werden aus den offiziellen Paketquellen installiert:"))}</p><p><code>${(S.cups_packages||[]).map(esc).join(" ")}</code></p>
 <div class="hint">${esc(T("Etwa 100–200 MB, je nach Internet 3–15 Minuten. Die Installation läuft im Hintergrund weiter – auch wenn Sie diese Seite schliessen. Drucken auf Etikettendrucker geht währenddessen weiter. Am Ende startet LinPrint kurz neu."))}</div>`,"Installieren",false,true)
 .then(async o=>{if(!o)return;try{const r=await api("/ui/api/cups/install",{});if(r.installed){toast(T("CUPS ist bereits installiert"));return load()}CUPSP={pct:2,step:T("Wird vorbereitet"),running:true};sysRender();cupsPoll()}catch(x){helperErr(x.message)}})}
/* Fehlender root-Helfer: klares Fenster mit dem einen Befehl zum Kopieren statt roter Meldung */
function helperErr(m){if(!/linprint repair/.test(m))return toast(m,false);const c="sudo linprint repair";
 cfOpen(`<h3>${esc(T("Einmalige Einrichtung nötig"))}</h3><div class="bd"><p style="margin-top:0">${esc(T("Für Installieren und Deinstallieren aus dem Browser braucht LinPrint zwei feste Helfer. Sie fehlen, weil LinPrint über die Weboberfläche aktualisiert wurde – das darf keine root-Rechte nutzen."))}</p>
  <p>${esc(T("Einmal auf dem Gerät (SSH oder Bildschirm) eingeben – danach geht es immer aus dem Browser:"))}</p>
  <p style="display:flex;gap:8px;align-items:center"><code>${c}</code><button class="small" onclick='copyTxt(${J(c)},this)'>${ic("copy")} ${esc(T("Kopieren"))}</button></p>
  <p class="small">${esc(T("Installiert nichts – richtet nur die Helfer ein. Jeder andere sudo-linprint-Befehl erledigt das ebenfalls automatisch."))}</p></div>
  <div class="ft"><button class="pri focus" onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button></div>`)}
function cupsProgHTML(u){return `<div class="updprog${u.error?" bad":u.pct>=100?" ok":""}"><div class="up-h"><b>${esc(u.error?T(u.remove?"Deinstallation fehlgeschlagen":"Installation fehlgeschlagen"):T(u.step))}</b><span>${u.pct} %</span></div>
 <div class="up-bar"><div style="width:${u.pct}%"></div></div><div class="up-s small">${u.error?`<pre style="white-space:pre-wrap">${esc(u.error)}</pre>${esc(T("Auf dem Gerät erneut versuchen:"))} <code>${u.remove?"sudo linprint cups off --purge":"sudo linprint cups on"}</code>`:
 esc(T("Läuft im Hintergrund weiter – Sie können diese Seite schliessen."))}</div></div>`}
async function cupsPoll(){let u=null;try{u=await api("/ui/api/cups/install")}catch(x){}
 if(u){CUPSP=u;sysRender();if(u.error){CUPSP=null;$("sys").innerHTML=cupsProgHTML(u);return}
  if(u.installed&&!u.running){CUPSP={...u,pct:100,step:T("Fertig – LinPrint startet kurz neu")};sysRender();setTimeout(()=>{CUPSP=null;load()},6000);return}}
 setTimeout(cupsPoll,1500)}
function sysRow(p){const n=J(p.name);return `<tr data-printer="${esc(p.name)}"><td><b>${esc(p.name)}</b>${tags(p.name)}</td><td class="small">${esc(p.uri)}${webLink(p.name)}</td><td class="st ${esc(p.status)}">${esc(p.status_text)}</td>
 <td class="act"><button onclick='testPrint(${n},"pdf")'>Testseite</button> ${more(defBtns(p.name)+`<hr><button class="del" onclick='delPrinter(${n},"system")'>Entfernen</button>`)}</td></tr>`}
function table(list,row,head){return `<div class="tw"><table><tr>${head.map(h=>`<th>${h}</th>`).join("")}<th></th></tr>${list.map(row).join("")}</table></div>`}
/* Abmeldung bei Inaktivität: nur Klicks/Eingaben zählen, automatische Aktualisierung nicht */
let IDLE_END=0,lastPing=0;
function idleSet(s){if(s==null){IDLE_END=0;return}IDLE_END=Date.now()+s*1000}
async function stayActive(){lastPing=Date.now();try{const r=await fetch("/ui/api/ping",{headers:{"X-LP-Active":"1"}});
 if(r.status===401){location="/login?idle=1";return}idleSet((await r.json()).idle_left)}catch(e){}}
["click","keydown","input"].forEach(ev=>addEventListener(ev,e=>{if(e.target&&e.target.id==="idle-stay")return;if(IDLE_END&&Date.now()-lastPing>20000)stayActive()},{capture:true,passive:true}));
setInterval(()=>{if(!IDLE_END)return;const left=Math.round((IDLE_END-Date.now())/1000),w=$("idle-warn");
 if(left<=0){location="/login?idle=1";return}
 if(left<=60){w.hidden=false;$("idle-sec").textContent=left}else w.hidden=true},1000);
async function load(){S=await api("/ui/api/state");idleSet(S.idle_left);L=Object.assign({},S.i18n||{});showMode();try{renderOv();renderPorts()}catch(e){}
 try{tfaMark();navVer();setTimeout(tfaForce,400)}catch(e){}   /* 2.0.8 */
 if(!$("b-lang").options.length)$("b-lang").innerHTML=Object.entries(S.langs).map(([k,v])=>`<option value="${k}" title="${v}">${k.toUpperCase()}</option>`).join("");
 $("b-lang").value=S.lang;
 if(LANG!==S.lang){LANG=S.lang;setTR(L.strings);document.documentElement.lang=LANG;
  trTree(document.body);document.title=T("LinPrint – Druckerverwaltung")}
 applyLang();
 $("u-name").textContent=S.login?S.display_name||S.user:T("Menü");$("b-acc").style.display=$("b-out").style.display=S.login?"":"none";
 document.body.classList.toggle("ruser",S.role==="user");if(S.must_change)setTimeout(pwForce,300);
 tabStatus();catInfo();$("ver").textContent=T("Version")+" "+S.version;if(typeof ui202==="function")ui202();
 const sv=S.service,on=sv.active==="active",noAuto=autoOff();
 $("svc-chip").textContent=T(noAuto?"Autostart aus":on?"Dienst aktiv":"Dienst: "+sv.active);
 $("svc-chip").title=noAuto?T("Autostart aus – startet nach Neustart nicht")+" · "+T("Klicken für Erklärung und Befehl"):"";$("svc-chip").className="chip "+(noAuto?"warn":on?"ok":"bad");
 $("svc-chip").style.cursor=noAuto?"pointer":"";$("svc-chip").onclick=noAuto?autoDlg:null;
 const qn=S.queue.length;$("q-chip").style.display=$("q-card").style.display=qn?"":"none";$("q-chip").textContent=qn+" wartend";$("q-count").textContent=qn;
 $("q-hint").textContent=`Drucker nicht erreichbar – LinPrint sendet automatisch erneut. Aufträge älter als ${S.queue_max} Min. werden verworfen. Inhalte liegen nur im Arbeitsspeicher.`;
 $("queue").innerHTML=qn?table(S.queue,i=>`<tr><td>${esc(i.created.slice(11))}<div class="small">vor ${ago(i.age)}</div></td><td><b>${esc(i.printer)}</b><div class="small">${esc(i.type)} · ${i.copies}× ${i.station?"· "+esc(i.station):""}</div></td>
  <td class="small">${i.attempts} Versuch(e)<br>${esc(i.error)}</td><td class="act"><button onclick='qAct({action:"retry",id:${J(i.id)}})'>Jetzt senden</button>
  <select onchange='if(this.value)qAct({action:"redirect",id:${J(i.id)},printer:this.value})'>${opts("","Umleiten an…")}</select>
  <button class="del" onclick='qAct({action:"delete",id:${J(i.id)}})'>Löschen</button></td></tr>`,["Seit","Drucker","Fehler"]):"";
 const u=S.update;$("upd-chip").style.display=u.available?"":"none";if(u.available){$("upd-chip").innerHTML=`<span class="ul">${esc(T("Update {0} verfügbar").replace("{0}",u.latest))}</span><span class="us">${esc(u.latest)}</span>`;$("upd-chip").title=T("Update {0} verfügbar").replace("{0}",u.latest)}
 $("my-ip").textContent=S.my_ip;swSet("fallback",!!S.unknown_fallback);
 $("stations").innerHTML=S.stations.length?table(S.stations,s=>`<tr><td><b>${esc(s.name)}</b></td><td><code>${esc(s.match)}</code></td><td>${esc(s.label||"–")}</td><td>${esc(s.document||"–")}</td>
  <td>${s.override?'<span class="badge lab">immer</span>':'<span class="small">wenn nichts angegeben</span>'}</td>
  <td class="act"><button onclick='openStation(${J(s)})'>Bearbeiten</button><button class="del" onclick='cfAsk("Arbeitsplatz entfernen",${J(s.name)},"Entfernen",true).then(o=>o&&act(()=>api("/ui/api/stations/delete",{name:${J(s.name)}}),T("Arbeitsplatz entfernt")+": "+${J(s.name)}))'>Entfernen</button></td></tr>`,
  ["Arbeitsplatz","Adresse","Etikett","Dokument","Regel"]):`<p class="empty">Noch keine Arbeitsplätze – alle PCs drucken auf die Standarddrucker.</p>`;
 $("clients").innerHTML=S.clients.length?table(S.clients,c=>`<tr><td><code>${esc(c.ip)}</code>${c.ip===S.my_ip?' <span class="badge">dieser PC</span>':""}</td><td class="small">${esc(c.last.replace("T"," "))} · ${c.count} Anfragen</td>
  <td>${c.station?`<span class="badge on">${esc(c.station)}</span>`:'<span class="badge warn">nicht zugeordnet</span>'}</td>
  <td class="act">${c.station?"":`<button onclick='openStation({match:${J(c.ip)}})'>Zuordnen…</button>`}</td></tr>`,["PC (IP)","Zuletzt","Arbeitsplatz"]):`<p class="empty">Seit dem Start hat noch kein PC gedruckt.</p>`;
 $("raw").innerHTML=S.raw.length?table(S.raw,rawRow,["Drucker","Verbindung","Status"]):`<p class="empty">Noch kein Drucker eingerichtet – unten „Suchen“ klicken.</p>`;
 sysRender();
 if(!$("s-net").value)$("s-net").placeholder="automatisch: "+(S.subnets.join(", ")||"–");
 const all=[...S.raw,...S.system].map(p=>p.name);
 for(const [id,k] of [["d-doc","document"],["d-label","label"]]){const s=$(id);
  /* 2.0.7: Dokumentdrucker (PDF) nie ein Etikettendrucker */
  const L=k==="document"?all.filter(n=>!isZpl(n)):all;
  s.innerHTML=`<option value="">${esc(T(k==="document"&&!L.length?"– kein Dokumentdrucker –":"– keiner –"))}</option>`+L.map(n=>`<option ${n===S.defaults[k]?"selected":""}>${esc(n)}</option>`).join("");
  if(S.defaults[k]&&!L.includes(S.defaults[k])&&k!=="document")s.innerHTML+=`<option selected>${esc(S.defaults[k])}</option>`}
 const dh=$("d-doc-h");if(dh)dh.textContent=all.some(n=>!isZpl(n))?"":T("PDF-Druck braucht einen normalen Drucker (CUPS) – Etikettendrucker drucken keine PDF.");
 const n=S.net,yn=v=>v?"ja":"nein";const host=location.hostname;
 $("svc").innerHTML=`<span>Gerät</span><span>${esc(S.hostname)}${S.pi?" (Raspberry Pi)":""}</span>
 <span>Autostart</span><span>${noAuto?`<span class="st warn">${esc(T("Autostart aus – startet nach Neustart nicht"))}</span> <button onclick="autoDlg()">${esc(T("Einrichten…"))}</button>`:esc(T("aktiv"))}</span>
 <span>API-Adresse</span><span>${apiAddr(n,host)}</span>
 <span>Heute gedruckt</span><span>${S.today} ${T("Etiketten")}${S.today_pages?` · ${S.today_pages} ${T("Seiten")}`:""}${S.today_cmp&&S.today_cmp.pct!==null?` <span class="small">(${S.today_cmp.pct>0?"+":""}${S.today_cmp.pct} % ${esc(T("zu gestern"))})</span>`:""}</span>
 <span>Speicher</span><span>${esc(S.storage)}</span>
 <span>PDF→ZPL / SVG</span><span>${yn(S.zplconv)} / ${yn(S.svg)}</span>
 <span>Mitschnitt</span><span>${capText()}</span>
 <span>Neustart</span><span class="btns rs-btns"><button onclick="restartAsk('service')">${ic("refresh")} ${esc(T("LinPrint neu starten…"))}</button>
  <button class="del" onclick="restartAsk('device')">${ic("pulse")} ${esc(T(S.pi?"Raspberry Pi neu starten…":"Gerät neu starten…"))}</button>
  <span class="small">${esc(T(S.pi?"LinPrint = nur der Druckdienst (wenige Sekunden) · Raspberry Pi = ganzes Gerät (ca. 1 Minute)":"LinPrint = nur der Druckdienst (wenige Sekunden) · Gerät = ganzer Rechner (ca. 1 Minute)"))}</span></span>`;
 const RP=S.reprint||{};
 renderSimple();mediaBanner();renderBrand();renderPraxis();ezRender();ffRender();tkFill();netzBanner();clockCheck();
 const STX={ok:"gedruckt",queued:"wartet",error:"Fehler",expired:"verworfen",deleted:"gelöscht",pending:"läuft"};
 const jsc=$("jobs").querySelector(".jscroll"),jtop=jsc?jsc.scrollTop:0;
 $("jobs").innerHTML=S.jobs.length?jobCards(STX,RP)+`<div class="rscroll jscroll">`+table(S.jobs,j=>`<tr><td>${esc(j.time.replace("T"," "))}</td><td>${esc(j.type)}</td><td>${esc(j.printer)}${j.route?`<div class="small">${esc(j.route)}</div>`:""}</td>
  <td>${esc(j.source)}${j.client?`<div class="small">${esc(j.client)}</div>`:""}</td>
  <td class="st ${j.status==="queued"||j.warning?"warn":j.status==="ok"?"ok":"error"}">${j.warning?"gesendet ("+esc(j.warning)+")":esc(STX[j.status]||j.status)}</td><td class="small">${esc(j.message)}</td>
  <td class="act jact">${RP[j.id]?`<span class="btns">${["pdf","svg"].includes(j.type)?`<button class="small" onclick='previewJob(${J(j.id)})'>${ic("eye")} ${esc(T("Vorschau"))}</button>`:""}
   <button class="small pri" onclick='reprintAsk(${J(j.id)},${J(j.printer)})' title="${esc(T("auf {0}").replace("{0}",j.printer))}">${ic("refresh")} ${esc(T("Erneut drucken"))}</button>
   ${allNames().length>1?`<select class="small" aria-label="${esc(T("Auf anderem Drucker"))}" onchange='if(this.value)reprintAsk(${J(j.id)},this.value);this.value=""'><option value="">${esc(T("Anderer Drucker…"))}</option>${allNames().filter(n=>n!==j.printer).map(n=>`<option>${esc(n)}</option>`).join("")}</select>`:""}</span>`
   :j.status==="ok"?`<span class="small" title="${esc(T("Nochmals drucken ist {0} Minuten lang möglich – danach sind die Inhalte gelöscht.").replace("{0}",S.reprint_minutes||10))}">–</span>`:""}</td></tr>`,
  ["Zeit","Typ","Drucker","Quelle","Status","Info",""])+`</div><p class="small" style="margin-top:6px">${esc(T("{0} Aufträge (die letzten 200) – nur Metadaten, keine Inhalte.").replace("{0}",S.jobs.length))}</p>`:`<p class="empty">Noch keine Aufträge.</p>`;
 if(jtop&&$("jobs").querySelector(".jscroll"))$("jobs").querySelector(".jscroll").scrollTop=jtop;
 const lbl=[...S.raw,...S.system].map(p=>p.name),pv=$("pv-printer"),cur=pv.value||S.defaults.label;
 pv.innerHTML=lbl.map(n=>`<option ${n===cur?"selected":""}>${esc(n)}</option>`).join("");
 /* 2.0.5: „Nur HTTPS“ und „Druck-API nur für das Praxisnetz“ stehen nur noch im Sicherheitscheck (kein doppelter Eintrag) */
 if($("sec-allow-hint"))$("sec-allow-hint").innerHTML=S.api_allow?`Andere Geräte erhalten „403“. Die Weboberfläche ist davon nicht betroffen.`:`Derzeit darf jedes Gerät im Netz drucken.${S.api_key?" (API-Token aktiv)":""} Empfohlen: Praxisnetz eintragen, z.B. <code>${esc((S.subnets[0]||"192.168.1.0/24"))}</code>.`;
 if($("sec-https"))swSet("sec-https",S.net.http_enabled!=="true");
 for(const k of ["webhook_url","email_to","email_from","smtp_host","smtp_port","smtp_user","after_minutes"]){const e=$("al-"+k);if(document.activeElement!==e&&!e.dataset.dirty)e.value=S.alerts[k]||""}
 $("al-on_start").checked=S.alerts.on_start==="true";if(!$("al-smtp_starttls").dataset.dirty)$("al-smtp_starttls").checked=S.alerts.smtp_starttls!=="false";mailUse();$("al-smtp_password").placeholder=S.alerts.smtp_password_set?"(gespeichert – leer lassen)":"";
 $("al-last").innerHTML=S.alerts.last.length?`<h4>Zuletzt gesendet</h4>`+S.alerts.last.map(a=>`<div class="small">${esc(a.time.replace("T"," "))} · ${esc(a.title)} ${a.error?`<span style="color:var(--bad)">– ${esc(a.error)}</span>`:"✓"}</div>`).join(""):""}
/* 2.0.4: Autostart – ohne ihn steht der Druckdienst nach Stromausfall/Neustart still */
function autoOff(){const sv=(S&&S.service)||{};return sv.active==="unbekannt"||(sv.enabled!=="enabled"&&sv.enabled!=="unbekannt")}
function autoDlg(){const sv=S.service||{},cmd=sv.active==="unbekannt"?"sudo linprint service install":"sudo systemctl enable linprint";
 cfOpen(`<h3>${esc(T("Autostart aus"))}</h3><div class="bd"><p style="margin-top:0">${esc(T("LinPrint startet nach einem Stromausfall oder Neustart nicht von selbst – bis jemand ihn von Hand startet, wird nicht gedruckt."))}</p>
 <b>${esc(T("Einschalten (auf dem Gerät, per SSH oder RMM):"))}</b><div class="cmd" style="margin-top:6px"><span>${esc(cmd)}</span><button onclick="copyTxt(${J(cmd)},this)">${ic("copy")} ${esc(T("Kopieren"))}</button></div>
 <div class="hint">${esc(T(sv.active==="unbekannt"?"LinPrint läuft zurzeit nicht als systemd-Dienst. Der Befehl richtet Dienst, Benutzer, Rechte, Autostart und Watchdog ein.":"Der Dienst läuft, ist aber für den Systemstart nicht aktiviert."))}</div></div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button></div>`)}
// ---- Einfache Ansicht ----
// Ansichtswahl: ein Drucker → einfach, mehrere → erweitert. Eine Umschaltung von Hand gilt, bis sich das ändert
// (z.B. ein zweiter Drucker dazukommt).
function autoMode(){const n=S?S.raw.length:0,dv=(S&&S.default_view)||"auto";return dv==="advanced"?dv:(n<=1?"simple":"advanced")}  // "simple" (Standard bis 1.7) = auto
function getMode(){if(S&&S.role==="user")return "simple";/* 2.1.6: Rolle Benutzer = vereinfachte Ansicht */let m="",at="";try{m=localStorage.getItem("lp-mode")||"";at=localStorage.getItem("lp-mode-n")||""}catch(e){}
 const many=S&&S.raw.length>1;if(m&&at!==""&&(at==="many")!==!!many)m="";return m||autoMode()}
function showMode(){const simple=getMode()==="simple";document.body.classList.toggle("simple",simple);
 $("b-mode").querySelectorAll("button").forEach(b=>{const on=(b.dataset.m==="simple")===simple;b.classList.toggle("on",on);
  b.textContent=T(b.dataset.m==="simple"?"Vereinfacht":"Erweitert");b.title=T(on?"Aktive Ansicht":(b.dataset.m==="simple"?"Wechseln zur vereinfachten Ansicht":"Wechseln zur erweiterten Ansicht"))});
 if(typeof pgShow==="function")setTimeout(()=>pgShow(location.hash.slice(1)||"g0"),0)}
function toggleMode(){const n=getMode()==="simple"?"advanced":"simple";try{localStorage.setItem("lp-mode",n);localStorage.setItem("lp-mode-n",S&&S.raw.length>1?"many":"one")}catch(e){}showMode();if(n==="advanced"){loadStats().catch(()=>{});loadAudit().catch(()=>{});loadLogs()}}
function hintFor(p){const t=(p.status_text||"")+" "+(p.status||"");
 if(p.status==="Available")return["","Alles in Ordnung."];
 if(/Papier leer/.test(t))return["warn","Neue Rolle einlegen, Klappe schliessen."];
 if(/Druckkopf offen/.test(t))return["warn","Klappe des Druckers schliessen."];
 if(/Farbband leer/.test(t))return["warn","Neues Farbband einlegen."];
 if(/Pausiert/.test(t))return["warn","Der Drucker ist pausiert – „Fortsetzen“ drücken."];
 if(p.status==="Unreachable"||p.status==="Disabled")return["bad","Eingeschaltet? Kabel prüfen."];
 return["warn","Der Drucker meldet eine Störung – Klappe, Etikettenrolle und Farbband prüfen."]}
const STEPS={"Papier leer":["Klappe des Druckers öffnen.","Neue Etikettenrolle einlegen – Etiketten zeigen nach oben, unter den Führungen durch.","Klappe fest schliessen, bis sie einrastet.","Wenn die Etiketten danach versetzt sind: „Kalibrieren“ drücken."],
 "Druckkopf offen":["Klappe des Druckers fest schliessen, bis sie einrastet.","Wartende Etiketten druckt der Drucker danach selbst."],
 "Pausiert":["Unten auf „Fortsetzen“ drücken – oder die Taste am Drucker einmal drücken."],
 "Unreachable":["Ist der Drucker eingeschaltet (Licht an)?","Netzwerk- bzw. USB-Kabel am Drucker und an der Wand prüfen.","Drucker aus- und wieder einschalten, eine Minute warten.","Danach den Auftrag im Befundportal nochmals drucken."]};
function stepsFor(p){const t=(p.status_text||"")+" "+(p.status||"");for(const k in STEPS)if(t.includes(k))return STEPS[k];
 return p.status==="Disabled"?STEPS.Unreachable:p.status==="Available"?null:["Klappe, Etikettenrolle und Farbband prüfen.","Drucker aus- und wieder einschalten."]}
function renderSingle(){const p=S.raw[0],o=S.single,n=J(p.name),zpl=p.language==="zpl";const [cls0,h0]=hintFor(p);
 const cls=p.light?(p.light==="ok"?"":p.light):cls0,h=p.hint||h0;
 const big=p.status==="Available"?"Bereit":(p.status_text||"Störung"),st=stepsFor(p);
 const t=x=>x?new Date(x).toLocaleTimeString("de-CH",{hour:"2-digit",minute:"2-digit"}):"";
 const day=x=>{if(!x)return"";const d=new Date(x),now=new Date();return d.toDateString()===now.toDateString()?"heute":d.toLocaleDateString("de-CH")};
 const L=o.last,who=L?(L.station||(L.host||"").split(".")[0]||L.client||""):"";
 const q=S.queue.filter(x=>x.printer===p.name).length,mx=Math.max(1,...o.clients.map(c=>c.labels_period));
 const where=p.type==="usb"?"USB":`${esc(p.ip)}`;
 $("simple").innerHTML=`<div class="one">
 <div class="hero"><div class="lamp ${cls}" title="${esc(p.status_text)}"></div><div class="tx">
  <div class="nm">Etikettendrucker ${esc(p.name)}</div><div class="big st ${esc(p.status)} lt-${cls||"ok"}">${esc(big)}</div><p class="hint">${esc(h)}</p>
  <div class="meta">${esc(p.model||"Zebra")} · ${where}${o.web&&!isUser()?` · <a href="${esc(o.web)}" target="_blank" rel="noopener">Website des Druckers</a>`:""}</div></div></div>${labWarn(p.name,true)}
 ${st?`<div class="alert ${cls==="bad"?"bad":""}" style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">${(typeof ILLU!=="undefined"&&ILLU[p.illu])?`<span class="illu-s">${ILLU[p.illu]}</span>`:""}<div style="flex:1;min-width:220px"><b>So beheben Sie das:</b><ol class="steps">${st.map(s=>`<li>${esc(s)}</li>`).join("")}</ol></div></div>`:""}
 <div class="bigbtns"><button class="pri" onclick='testPrint(${n},"${zpl?"zpl":"pdf"}")'>Testetikett drucken</button>
  ${zpl?`<button onclick='simpleAct(${n},"calibrate")'>Kalibrieren</button>`:""}
  ${zpl&&/Pausiert/.test(p.status_text||"")?`<button onclick='simpleAct(${n},"resume")'>Fortsetzen</button>`:""}
  ${S.jobs.find(j=>j.printer===p.name&&(S.reprint||{})[j.id]!=null)?`<button onclick='reprintLast(${n})'>Letztes Etikett nochmals</button>`:""}
  ${zpl?zMore(n):""}</div>
 <div class="kpis"><div class="kpi"><div class="l">Heute gedruckt</div><div class="v">${o.today}</div><div class="s">Etiketten auf ${esc(p.name)} · 7 Tage: ${o.week}</div></div>
  <div class="kpi"><div class="l">Letzter Druck</div><div class="v">${L?t(L.time):"–"}</div><div class="s">${L?esc(day(L.time)+(who?" · "+who:"")):esc(T("noch keiner auf {0}").replace("{0}",p.name))}</div></div>
  <div class="kpi"><div class="l">Warteschlange</div><div class="v">${q?q+" warten":"leer"}</div><div class="s">${q?"werden automatisch gedruckt":"alles gedruckt"}</div></div></div>
 ${o.clients.length?`<div><h4>Wer druckt heute</h4><div class="who" style="margin-top:8px">${o.clients.map(c=>{const nm=c.station||(c.host||"").split(".")[0]||c.ip||c.key;
   return `<div><span>${esc(nm)}<span class="small"> ${esc(c.ip&&c.ip!==nm?c.ip:"")}</span></span><i style="width:${Math.max(3,100*c.labels_period/mx)}%"></i><b>${c.labels_period}</b></div>`}).join("")}</div></div>`:""}
 ${S.system.length?`<p class="meta">Dokumentdrucker: ${S.system.map(x=>esc(x.name)+" ("+esc(x.status_text)+")").join(", ")}</p>`:""}
 </div>`}
/* Übersicht: Kachel pro Drucker mit IP, Druckeroberfläche und kleiner Statistik */
function renderOv(){const box=$("ov");if(!box||!S)return;const cs=S.overview||[];
 if(!cs.length){box.innerHTML=`<p class="empty">${esc(T("Noch kein Drucker eingerichtet."))} <a href="#search-card" onclick="pgShow('search-card',true);return false">${esc(T("Drucker suchen"))}</a></p>`;return}
 box.innerHTML=cs.map(c=>{const ok=["Available","Printing"].includes(c.status),pg=c.unit==="pages",mx=Math.max(...(c.series||[0]),1);
  const d=c.yesterday?Math.round(100*(c.today-c.yesterday)/c.yesterday):null,last=c.last?String(c.last).slice(11,16)||String(c.last):"–";
  const link=c.web?`<a href="${esc(c.web)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" title="${esc(T("Viele Drucker nutzen ein eigenes Zertifikat – eine Warnung im Browser beim ersten Öffnen ist normal."))}">${esc(T("Druckeroberfläche"))} ↗</a>`:(c.conn==="usb"?"":`<span class="small">${esc(T("keine Weboberfläche"))}</span>`);
  return `<div class="pt ${ok?"":"bad"}" data-ov="${esc(c.name)}" onclick='${c.type==="system"?"pgShow(\"sys-card\",true)":"goPrinter("+J(c.name)+")"}'><div class="t"><b>${esc(c.name)}</b><span class="tag">${esc(T(c.type==="system"?"Büro · CUPS":"Etikett"))}</span>
   <span class="st ${ok?"ok":"bad"}">● ${esc(c.status_text||c.status)}</span></div>
   <div class="ip">${esc(c.conn==="usb"?"USB":c.host||"–")}${c.model?" · "+esc(c.model):""} ${link}</div>
   <div class="kp"><div><b>${c.today}</b><span>${esc(T(pg?"Seiten heute":"Heute"))}</span></div><div><b>${d===null?"–":(d>0?"+":"")+d+"%"}</b><span title="${esc(T("Heute bis jetzt gegen gestern bis zur gleichen Uhrzeit"))}">${esc(T("vs. gestern"))}</span></div>
   <div><b>${esc(last)}</b><span>${esc(T("Letzter Druck"))}</span></div><div><b class="${c.errors?"bad":""}">${c.errors}</b><span>${esc(T("Fehler heute"))}</span></div></div>
   ${(c.series||[]).some(v=>v)?"":"<!--"}<div class="spark">${(c.series||[]).map(v=>`<i class="${v?"":"z"}" style="height:${v?Math.max(8,100*v/mx):4}%" title="${v}"></i>`).join("")}</div>${(c.series||[]).some(v=>v)?"":"-->"}</div>`}).join("")}
/* Punkt 28: Ports in der Weboberfläche (rotes Fenster, Dienst startet neu) */
const PORTS=[["api-http","api_port_http","Druck-API (HTTP)"],["api-https","api_port_https","Druck-API (HTTPS)"],["web-http","web_port_http","Weboberfläche (HTTP)"],["web-https","web_port_https","Weboberfläche (HTTPS)"]];
function renderPorts(){const b=$("ports");if(!b||!S||!S.net)return;if(b.querySelector("input:focus"))return;
 b.innerHTML=`<div class="kv">${PORTS.map(([n,k,l])=>`<span>${esc(T(l))}</span><span class="inl" style="max-width:320px"><input type="number" min="1024" max="65535" id="pt-${n}" value="${esc(S.net[k])}"><button onclick='portAsk(${J(n)},${J(k)},${J(l)})'>${esc(T("Ändern …"))}</button><button class="small" title="${esc(T("Kopieren"))}" aria-label="${esc(T("Kopieren"))}" onclick='copyTxt("${n.endsWith("https")?"https":"http"}://"+location.hostname+":"+$("pt-${n}").value,this)'>${ic("copy")}</button></span>`).join("")}</div>`}
function portAsk(n,k,l){const v=$("pt-"+n).value.trim();if(v===String(S.net[k]))return toast(T("Keine Änderung"),"warn");
 const api_=n.startsWith("api");cfAskType(T("Port ändern"),`<p><b>${esc(T(l))}</b>: ${esc(S.net[k])} → <b>${esc(v)}</b></p><div class="hint">• ${esc(T("Der Dienst startet kurz neu."))}<br>${api_?"• <b>"+esc(T("Das Befundportal und alle Arbeitsplätze müssen danach den neuen Port verwenden – sonst wird nicht mehr gedruckt."))+"</b><br>":""}• ${esc(T("Firewall: auf dem Gerät ggf. sudo linprint firewall ausführen."))}</div>`,"port",T("Port ändern"))
 .then(o=>o&&api("/ui/api/ports",{name:n,port:+v}).then(r=>{toast(T("Port geändert – Dienst startet neu"));if(r.restart)waitRestart()}).catch(e=>toast(e.message,false)))}
const reprintLast=n=>{const j=S.jobs.find(j=>j.printer===n&&(S.reprint||{})[j.id]!=null);if(j)reprint(j.id,n)};
function renderSetup(){const p=S.raw[0],box=$("simple-setup");box.style.display=S.raw.length<=1?"":"none";if(S.raw.length>1)return;
 const b=(t,s,f,i)=>`<button onclick="${f}">${ic(i||"more")}<span class="tx"><b>${t}</b><span>${s}</span></span></button>`;
 $("setup-btns").innerHTML=(p?[
  p.language==="zpl"?b("Druckqualität &amp; Etiketten","Druckdichte, Geschwindigkeit, Etikettenart",`openZebra(${esc(JSON.stringify(p.name))})`,"tag"):"",
  b("Drucker ersetzen","Neuen oder anderen Drucker suchen","simpleSearch()","swap"),
  b("Adresse des Druckers ändern","Neue IP des Zebra, z.B. nach Wechsel des Netzwerks","changeAddr()","pin"),
 ]:[b("Drucker suchen","Netzwerk und USB durchsuchen","simpleSearch()","search"),b("Manuell hinzufügen","IP-Adresse des Druckers eingeben","openAdd({suggest:'raw'})","printer")]).join("")+
  b("Passwort ändern","Anmeldung an dieser Seite","openAccount()","key")+
  b("Sicherung herunterladen","Für den Austausch des Geräts","backup()","save")+
  b(S.update&&S.update.available?"Update auf "+esc(S.update.latest):"Updates","Neue Version installieren","openUpdate()","refresh")}
function changeAddr(){const p=S.raw[0];if(!p)return;if(p.conn==="usb")return toast(T("USB-Drucker haben keine IP-Adresse"),false);
 const d=cfOpen(`<h3>${esc(T("Adresse des Druckers „{0}“ ändern").replace("{0}",p.name))}</h3><div class="bd">
  <div class="alert">${esc(T("Gemeint ist der Zebra-Drucker, nicht dieses LinPrint-Gerät."))}</div>
  <label class="fl" style="display:flex;flex-direction:column;gap:6px;margin-top:10px">${esc(T("Neue IP-Adresse des Druckers"))}<input id="ca-ip" autocomplete="off" spellcheck="false" placeholder="${esc(p.ip||"")}" value="${esc(p.ip||"")}"></label>
  <p class="small">${esc(T("Bisher"))}: ${esc((p.ip||"–")+":"+(p.port||"9100"))}</p>
  <details style="margin-top:6px"><summary>${esc(T("Mehr …"))}</summary><label class="fl" style="display:flex;flex-direction:column;gap:6px;margin-top:8px">${esc(T("Port"))}<input id="ca-port" type="number" min="1" max="65535" value="${esc(p.port||"9100")}"></label></details>
  <p class="small">${esc(T("Name, Standarddrucker, Arbeitsplätze und Statistik bleiben unverändert. Vor dem Speichern wird die Verbindung geprüft."))}</p>
  <p class="small"><a href="#" onclick="$('cf-dlg').close();simpleSearch();return false">${esc(T("Neue Adresse unbekannt? Drucker im Netzwerk suchen"))}</a></p></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="ca-go">${esc(T("Prüfen & Speichern"))}</button></div>`);
 setTimeout(()=>{$("ca-ip").focus();$("ca-ip").select()},40);
 $("ca-go").onclick=async()=>{const ip=$("ca-ip").value.trim(),port=$("ca-port").value.trim();if(!ip)return;const g=$("ca-go");g.disabled=true;g.textContent=T("Prüfe …");
  try{const r=await api("/ui/api/printers/address",{name:p.name,ip,port});d.close();toast(T("Adresse geändert")+": "+p.name+" → "+r.ip+":"+r.port,true);load()}
  catch(e){g.disabled=false;g.textContent=T("Prüfen & Speichern");toast(e.message,false)}}}
function simpleSearch(){startSearch()}
function renderSimple(){$("simple-title").textContent=S.raw.length===1?"Mein Etikettendrucker":"Übersicht";renderSetup();
 const b=S.branding||{};$("st-link").style.display=b.status_page?"":"none";
 if(S.raw.length===1&&S.single){$("sum").innerHTML="";renderSingle();return renderRecent()}
 if(!S.raw.length&&!S.system.length){$("sum").innerHTML="";$("simple").innerHTML=`<div class="one"><div class="hero"><div class="lamp bad"></div><div class="tx"><div class="big bad">Noch kein Drucker</div>
  <p class="hint">${esc(T(S.pi?"Zebra-Drucker einschalten und mit dem Netzwerk oder per USB mit dem Pi verbinden, dann suchen.":"Zebra-Drucker einschalten und mit dem Netzwerk oder per USB mit diesem Gerät verbinden, dann suchen."))}</p></div></div>
  ${isUser()?`<p class="hint">${esc(T("Drucker richtet ein Administrator ein."))}</p>`:`<div class="bigbtns"><button class="pri" onclick="simpleSearch()">Drucker suchen</button><button onclick="openAdd({suggest:'raw'})">Manuell hinzufügen</button></div>`}</div>`;return renderRecent()}
 const all=sortPs([...S.raw,...S.system].map(p=>({...p,kind:kindOf(p)}))),id=x=>x,sv=S.service.active;
 $("sum").innerHTML=sumHTML(all,S.queue.length,S.today,id,`<span>Dienst <b>${sv==="active"||sv==="unbekannt"?"aktiv":esc(sv)}</b></span>`);
 $("simple").innerHTML=`<div class="tiles" style="margin-top:12px">${all.map(p=>{const n=J(p.name),raw=p.type!=="system",zpl=p.language==="zpl";
  return tileHTML(p,id,`<button class="pri" onclick='testPrint(${n},"${raw?"zpl":"pdf"}")'>${raw?"Testetikett":"Testseite"}</button>
  ${zpl?`<button onclick='simpleAct(${n},"calibrate")'>Kalibrieren</button>`:""}
  ${zpl&&/Pausiert/.test(p.status_text||"")?`<button onclick='simpleAct(${n},"resume")'>Fortsetzen</button>`:""}
  ${zpl?zMore(n):""}`)}).join("")}</div>`;
 renderRecent()}
const kindOf=p=>p.type==="usb"?"USB":p.type==="network"?"Netzwerk":"Büro (CUPS)";
const JST={ok:[ic("check"),"Gedruckt","ok"],error:[ic("x"),"Fehler","error"],queued:[ic("clock"),"Wartet","warn"],pending:[ic("clock"),"Wird gesendet","warn"]};
/* Fehlergrund in verständlichen Worten (Letzte Drucke) */
function whyText(j){const m=String(j.message||""),w=String(j.warning||""),x=(m+" "+w).toLowerCase();
 if(j.status==="ok"&&!w)return"";
 if(/papier|paper/.test(x))return T("Papier/Etiketten leer");if(/kopf offen|head open|klappe/.test(x))return T("Klappe offen");
 if(/farbband|ribbon/.test(x))return T("Farbband leer");if(/pausiert|paused/.test(x))return T("Drucker pausiert");
 if(/nicht erreichbar|timed out|timeout|refused|unreachable|no route|unterbrochen/.test(x))return T("Drucker nicht erreichbar – eingeschaltet? Kabel?");
 if(/ausgeschaltet \(funktionen/.test(x))return T("Büro-/Dokumentdrucker sind ausgeschaltet");
 if(/lp-fehler|cups/.test(x))return T("Büro-Drucker (CUPS) meldet einen Fehler");
 if(/nicht eingerichtet|unbekannt|unknown printer/.test(x))return T("Drucker ist nicht eingerichtet");
 if(/format|leeres dokument/.test(x))return T("Datei konnte nicht gelesen werden");
 if(j.status==="queued")return T("wartet, bis der Drucker wieder erreichbar ist");
 return (w||m).slice(0,90)}
/* 2.1.3: Handy – ein Auftrag pro Zeile, nach Tagen gruppiert; Einzelheiten beim Antippen (bleiben beim Aktualisieren offen) */
const JOB_OPEN=new Set();
const LOC=()=>({de:"de-CH",en:"en-GB",fr:"fr-CH",it:"it-CH"})[LANG]||"de-CH";
function jobTog(el){el.open?JOB_OPEN.add(el.dataset.id):JOB_OPEN.delete(el.dataset.id)}
function dayName(d){const k=x=>[x.getFullYear(),x.getMonth(),x.getDate()].join("-"),n=new Date(),y=new Date(n.getFullYear(),n.getMonth(),n.getDate()-1);
 return k(d)===k(n)?T("Heute"):k(d)===k(y)?T("Gestern"):d.toLocaleDateString(LOC(),{weekday:"long",day:"numeric",month:"long"})}
function jobCards(STX,RP){let day=null,h="";
 S.jobs.forEach(j=>{const d=new Date(j.time),n=isNaN(d)?"":dayName(d),cl=j.status==="queued"||j.status==="pending"||j.warning?"warn":j.status==="ok"?"ok":"bad";
  if(n!==day){h+=(day===null?"":"</div>")+`<div class="jday">${esc(n)}</div><div class="jgrp">`;day=n}
  const src=[j.client,j.source].filter(Boolean).join(" · "),info=[j.warning,j.message].filter(Boolean).join(" · "),row=(l,v)=>v?`<dt>${esc(T(l))}</dt><dd>${esc(v)}</dd>`:"";
  h+=`<details data-id="${esc(j.id)}" ontoggle="jobTog(this)"${JOB_OPEN.has(String(j.id))?" open":""}><summary><span class="jz">${esc(isNaN(d)?"":d.toLocaleTimeString("de-CH",{hour:"2-digit",minute:"2-digit"}))}</span><span class="jp">${esc(j.printer)}</span><span class="jc ${cl}">${esc(T(j.warning?"gesendet":STX[j.status]||j.status))}</span><i class="jv"></i></summary>
   <div class="jd"><dl>${row("Typ",String(j.type||"").toUpperCase())}${row("Quelle",src)}${row("Info",info)}</dl>${RP[j.id]?`<div class="btns">${["pdf","svg"].includes(j.type)?`<button class="small" onclick='previewJob(${J(j.id)})'>${ic("eye")} ${esc(T("Vorschau"))}</button>`:""}<button class="small pri" onclick='reprintAsk(${J(j.id)},${J(j.printer)})'>${ic("refresh")} ${esc(T("Erneut drucken"))}</button>${allNames().length>1?`<select class="small" aria-label="${esc(T("Auf anderem Drucker"))}" onchange='if(this.value)reprintAsk(${J(j.id)},this.value);this.value=""'><option value="">${esc(T("Anderer Drucker…"))}</option>${allNames().filter(x=>x!==j.printer).map(x=>`<option>${esc(x)}</option>`).join("")}</select>`:""}</div>`:""}</div></details>`});
 return `<div class="jl">${h}</div></div>`}
function renderRecent(){const RP=S.reprint||{},jobs=(S.jobs||[]).filter(j=>JST[j.status]),mine=jobs.find(j=>j.status==="ok"&&RP[j.id]&&j.client===S.my_ip);
 $("recent").innerHTML=(mine?`<div class="mine"><button class="pri big-btn" onclick='reprint(${J(mine.id)})'>↻ Mein letztes Etikett nochmals drucken</button><span class="small">${esc(hhmm(mine.time))} · ${esc(mine.printer)}</span></div>`:"")
 +(jobs.length?`<div class="rscroll">`+table(jobs.slice(0,30),j=>{const [ic,tx,cl]=JST[j.status];return `<tr><td>${esc(hhmm(j.time))}</td><td>${esc(j.station||j.client||"–")}</td><td>${esc(j.printer)}</td>
  <td class="st ${cl}">${ic} <span>${tx}</span>${whyText(j)?`<div class="small why" title="${esc(j.message||"")}">${esc(whyText(j))}</div>`:""}</td><td class="act">${j.status==="ok"&&RP[j.id]?`<button onclick='reprint(${J(j.id)})'>Nochmals drucken</button>`:""}</td></tr>`},["Zeit","Arbeitsplatz","Drucker","Status"])+`</div>`
 :`<p class="empty">Noch keine Druckaufträge.</p>`)
 +`<p class="hint" style="margin-top:8px">${S.reprint_minutes?`Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte. „Nochmals drucken“ ist ${S.reprint_minutes} Minuten lang möglich.`:"Nur Zeit, Arbeitsplatz und Drucker – keine Inhalte."}</p>`}
// ---- Praxis-Stammdaten ----
const PXF=["name","contact","street","zip","city","phone","email","website","customer_no","glpi_entity","glpi_location","external_it"];
/* 2.0.7: Titel, Vorname, Name getrennt; Karten statt enger Tabelle; Prüfung direkt am Feld */
const PXD=[["title","Titel","Dr. med."],["first_name","Vorname","Anna"],["name","Name","Muster"],["specialty","Fachrichtung","Allgemeinmedizin"],["zsr","ZSR-Nr.","A123456"],["gln","GLN","7601000000000"],["sender","Einsender-Nr.","Labor"]];
const PXV={zsr:v=>!v||/^[A-Za-z]\d{6}$/.test(v.replace(/[.\s]/g,""))||T("Ein Buchstabe und 6 Ziffern, z.B. A123456"),
 gln:v=>!v||/^7601\d{9}$/.test(v.replace(/\s/g,""))||T("13 Ziffern, beginnt mit 7601"),name:v=>!!v.trim()||T("Name fehlt"),
 zip:v=>!v||/^\d{4,5}$/.test(v)||T("4 Ziffern, z.B. 8000")};
function pxCheck(el){const k=el.dataset.k||el.id.replace("px-",""),f=PXV[k];if(!f)return true;const r=f(el.value);const ok=r===true;
 el.classList.toggle("bad",!ok);let m=el.parentElement.querySelector(".ferr");if(!ok){if(!m){m=document.createElement("span");m.className="ferr";el.after(m)}m.textContent=r}else if(m)m.remove();return ok}
let PXDOCS=null,PXDIRTY=false;
function renderPraxis(){const p=S.praxis;if(!p||PXDIRTY)return;
 PXF.forEach(k=>{const el=$("px-"+k);if(el&&document.activeElement!==el)el.value=p[k]||""});
 PXDOCS=p.doctors.map(d=>({...d}));pxDocs()}
function pxDocs(){const e=$("px-docs");if(!PXDOCS)return;const tl=(S.praxis&&S.praxis.titles)||[];
 e.innerHTML=`<datalist id="px-titles">${tl.map(t=>`<option value="${esc(t)}">`).join("")}</datalist>`+(PXDOCS.length?PXDOCS.map((d,i)=>`<div class="pxdoc"><div class="pxh"><b>${esc([d.title,d.first_name,d.name].filter(Boolean).join(" ")||T("Neue Ärztin / neuer Arzt"))}</b>
  <button class="icon del" title="${esc(T("Entfernen"))}" aria-label="${esc(T("Entfernen"))}" onclick="pxDel(${i})">${ic("trash")}</button></div>
  <div class="pxg">${PXD.map(([k,l,ph])=>`<label>${esc(T(l))}<input data-i="${i}" data-k="${k}" value="${esc(d[k]||"")}" placeholder="${esc(ph)}" maxlength="120"${k==="title"?' list="px-titles"':""}${k==="gln"||k==="zsr"?' autocomplete="off" data-lpignore="true" data-1p-ignore="true" data-form-type="other"':""}${k==="gln"?' inputmode="numeric"':""}></label>`).join("")}</div></div>`).join(""):
  `<p class="empty">${esc(T("Noch keine Ärztinnen/Ärzte erfasst."))}</p>`);e.querySelectorAll("input[data-k]").forEach(i=>{if(i.value)pxCheck(i)})}
function pxAdd(){PXDIRTY=true;PXDOCS=PXDOCS||[];PXDOCS.push({title:"",first_name:"",name:"",specialty:"",zsr:"",gln:"",sender:""});pxDocs();
 const ins=$("px-docs").querySelectorAll('input[data-k="title"]');if(ins.length){ins[ins.length-1].focus();ins[ins.length-1].scrollIntoView({block:"center",behavior:"smooth"})}}
async function pxDel(i){const d=PXDOCS[i],n=[d.title,d.first_name,d.name].filter(Boolean).join(" ");
 if(n&&!await cfAsk("Entfernen",`<p>${esc(T("„{0}“ aus der Liste entfernen? Wirksam erst nach „Speichern“.").replace("{0}",n))}</p>`,"Entfernen",true,true))return;
 PXDIRTY=true;PXDOCS.splice(i,1);pxDocs()}
document.addEventListener("input",e=>{const t=e.target;if(t.closest&&t.closest("#px-card")){PXDIRTY=true;
 if(t.dataset.k){PXDOCS[+t.dataset.i][t.dataset.k]=t.value;if(t.classList.contains("bad"))pxCheck(t)}else if(t.id==="px-zip"&&t.classList.contains("bad"))pxCheck(t)}});
document.addEventListener("focusout",e=>{const t=e.target;if(t.closest&&t.closest("#px-card")&&(t.dataset.k||t.id==="px-zip")){pxCheck(t);
 if(t.dataset.k){const h=t.closest(".pxdoc").querySelector(".pxh b"),d=PXDOCS[+t.dataset.i];if(h&&d)h.textContent=[d.title,d.first_name,d.name].filter(Boolean).join(" ")||T("Neue Ärztin / neuer Arzt")}}});
async function savePraxis(){let bad=0;$("px-card").querySelectorAll("#px-docs input[data-k],#px-zip").forEach(i=>{if(!(i.dataset.k==="name"&&!PXDOCS[+i.dataset.i].first_name&&!PXDOCS[+i.dataset.i].title&&!i.value&&!Object.values(PXDOCS[+i.dataset.i]).some(v=>String(v).trim()))&&!pxCheck(i))bad++});
 if(bad){toast(T("Bitte die rot markierten Felder prüfen"),false);const f=$("px-card").querySelector("input.bad");if(f)f.focus();return}
 const body={doctors:(PXDOCS||[]).filter(d=>Object.values(d).some(v=>String(v).trim()))};
 PXF.forEach(k=>body[k]=$("px-"+k).value);const old=S.praxis||{};
 const rows=PXF.map(k=>[($("px-"+k).closest("label")||{}).firstChild?($("px-"+k).closest("label").firstChild.textContent||k):k,old[k]||"",body[k]||""]);
 rows.push(["Ärztinnen und Ärzte",(old.doctors||[]).length,body.doctors.length]);
 const docsChanged=JSON.stringify(old.doctors||[])!==JSON.stringify(body.doctors);if(docsChanged&&rows[rows.length-1][1]===rows[rows.length-1][2])rows[rows.length-1][2]+=" ("+T("geändert")+")";
 if(!await cfChange("Praxis-Stammdaten speichern",rows))return;
 try{const r=await api("/ui/api/praxis",body);PXDIRTY=false;S.praxis=r.praxis;renderPraxis();toast("Praxis-Stammdaten gespeichert")}
 catch(e){toast(e.message,false)}}
// ---- Personalisieren ----
let PZK="";
function renderBrand(){const b=S.branding||{};if(document.activeElement!==$("pz-name"))$("pz-name").value=b.site_name||"";
 swSet("pz-status",!!b.status_page);swSet("pz-act",!!b.status_actions);$("pz-act").disabled=!b.status_page;BRAND=b;$("pz-rm").style.display=b.logo?"":"none";
 const k=String(b.logo)+(b.site_name||"");if(k!==PZK){PZK=k;$("pz-prev").innerHTML=`<img src="/logo?t=${Date.now()}" alt="">`}
 const n=S.net||{},u=location.origin+"/status";
 $("pz-link").href=u;$("pz-link").textContent=u}
/* 2.0.7: Logo-Upload – Vorschau vor dem Speichern, grosse Fotos automatisch verkleinern, klare Fehlermeldungen */
let PZ_IMG=null;
const b64of=blob=>new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(String(r.result).split(",")[1]||"");r.onerror=()=>no(new Error(T("Datei konnte nicht gelesen werden")));r.readAsDataURL(blob)});
async function imgShrink(f,max=800,limit=480*1024){
 if(/svg/i.test(f.type)||/\.svg$/i.test(f.name)){if(f.size>512*1024)throw new Error(T("SVG zu gross (max. 512 KB)"));const t=await f.text();
  if(/<script|<foreignobject|\son\w+\s*=|javascript:/i.test(t))throw new Error(T("Das SVG enthält Skripte – bitte als PNG speichern"));return {blob:f,name:f.name,type:"image/svg+xml"}}
 if(!/^image\/(png|jpeg|webp)$/i.test(f.type)&&!/\.(png|jpe?g|webp)$/i.test(f.name))throw new Error(T("Format nicht unterstützt – bitte PNG, JPG, WebP oder SVG"));
 const url=URL.createObjectURL(f);try{const im=await new Promise((ok,no)=>{const i=new Image();i.onload=()=>ok(i);i.onerror=()=>no(new Error(T("Bild konnte nicht geöffnet werden – Format nicht unterstützt (z.B. HEIC). Bitte als JPG oder PNG speichern.")));i.src=url});
  if(f.size<=limit&&im.naturalWidth<=max&&im.naturalHeight<=max)return {blob:f,name:f.name,type:f.type};
  const s=Math.min(1,max/Math.max(im.naturalWidth,im.naturalHeight)),c=document.createElement("canvas");c.width=Math.max(1,Math.round(im.naturalWidth*s));c.height=Math.max(1,Math.round(im.naturalHeight*s));
  c.getContext("2d").drawImage(im,0,0,c.width,c.height);const jpg=/jpe?g/i.test(f.type);let q=.9,b=null;
  for(let i=0;i<6;i++){b=await new Promise(ok=>c.toBlob(ok,jpg?"image/jpeg":"image/png",q));if(!b||b.size<=limit)break;if(!jpg){b=await new Promise(ok=>c.toBlob(ok,"image/webp",.9));if(b&&b.size<=limit)break}q-=.12;if(!jpg)break}
  if(!b||b.size>512*1024)throw new Error(T("Bild zu gross – bitte ein kleineres Bild wählen"));return {blob:b,name:f.name,type:b.type,shrunk:true}}finally{URL.revokeObjectURL(url)}}
async function pzPick(inp){const f=inp.files[0];PZ_IMG=null;if(!f)return;try{PZ_IMG=await imgShrink(f);
  const u=URL.createObjectURL(PZ_IMG.blob);$("pz-prev").innerHTML=`<img src="${u}" alt=""><span class="badge warn" style="margin-top:6px">${esc(T("Vorschau – noch nicht gespeichert"))}</span>`;PZK="";
  $("pz-fh").textContent=PZ_IMG.shrunk?T("Automatisch verkleinert auf {0} KB").replace("{0}",Math.round(PZ_IMG.blob.size/1024)):T("Bereit – mit „Speichern“ übernehmen")}
 catch(e){inp.value="";$("pz-fh").textContent="";toast(e.message,false)}}
async function saveBrand(rm){const f=$("pz-file").files[0],body={site_name:$("pz-name").value},b=S.branding||{};
 if(f&&!rm&&!PZ_IMG){await pzPick($("pz-file"));if(!PZ_IMG)return}
 if(!await cfChange(rm?"Eigenes Logo entfernen":"Logo & Name",[["Name der Praxis",b.site_name||"",body.site_name],["Logo",b.logo?"eigenes":"Standard",rm?"Standard":(f?f.name:(b.logo?"eigenes":"Standard"))]],"",!!rm))return;
 if(rm)body.remove_logo=true;
 else if(PZ_IMG){try{body.logo_data=await b64of(PZ_IMG.blob)}catch(e){return toast(e.message,false)}}
 try{await api("/ui/api/branding",body);toast(T(rm?"Logo entfernt":body.logo_data?"Bild gespeichert":"Gespeichert"));PZ_IMG=null;$("pz-file").value="";$("pz-fh").textContent="";PZK="";setTimeout(()=>location.reload(),900)}catch(e){toast(T("Bild konnte nicht gespeichert werden")+": "+e.message,false)}}
const brandSet=o=>act(()=>api("/ui/api/branding",o),"Gespeichert");
let BRAND={};
function swSet(id,on){const b=$(id);b.classList.toggle("is-on",on);b.setAttribute("aria-checked",on);b.querySelector(".lb").textContent=T(on?"Ein":"Aus")}
function brandAsk(k){const on=!BRAND[k],lab={status_page:"Statusseite ohne Login",status_actions:"Testetikett und „Fortsetzen“ ohne Login"}[k];
 cfAsk("Änderung bestätigen",`<table><tr><td>${esc(T(lab))}</td><td class="o">${esc(T(on?"Aus":"Ein"))}</td><td class="a">→</td><td class="n${on?"":" off"}">${esc(T(on?"Ein":"Aus"))}</td></tr></table>`,"Bestätigen",false,true)
 .then(o=>o&&brandSet({[k]:on}))}
const simpleAct=(n,a)=>act(async()=>{await api("/ui/api/zebra/action",{name:n,action:a});toast({calibrate:"Kalibrierung gestartet – der Drucker schiebt kurz Etiketten vor",feed:"Ein Etikett vorgeschoben",config:"Konfigurationsetikett wird gedruckt"}[a]||"Fortgesetzt")});
/* 2.0.4: vereinfachte Ansicht – Vorschub und Konfigurationsetikett im ⋯-Menü; Entfernen nur in der erweiterten Ansicht */
/* 2.0.5: Vorschub/Konfigurationsetikett als ganze Knöpfe, wenn sie in die Zeile passen – sonst im ⋯-Menü */
const zMore=n=>{zLater();
 return `<button class="zx" onclick='simpleAct(${n},"feed")'>${esc(T("Vorschub (1 Etikett)"))}</button><button class="zx" onclick='simpleAct(${n},"config")'>${esc(T("Konfigurationsetikett drucken"))}</button><span class="zm">`+more(`<button onclick='closeMenus();simpleAct(${n},"feed")'>${esc(T("Vorschub (1 Etikett)"))}</button><button onclick='closeMenus();simpleAct(${n},"config")'>${esc(T("Konfigurationsetikett drucken"))}</button>`)+`</span>`};
function zFit(){new Set([...document.querySelectorAll(".zx")].map(b=>b.parentElement)).forEach(row=>{const x=row.querySelectorAll(":scope>.zx"),m=row.querySelector(":scope>.zm");
  x.forEach(b=>b.style.display="");if(m)m.style.display="none";const vis=[...row.children].filter(c=>c.offsetParent);if(!vis.length)return;
  const top=vis[0].offsetTop;if(vis.some(c=>c.offsetTop>top+4)){x.forEach(b=>b.style.display="none");if(m)m.style.display=""}})}
function zLater(){cancelAnimationFrame(zFit.r);zFit.r=requestAnimationFrame(zFit);clearTimeout(zFit.t);zFit.t=setTimeout(zFit,150)}
addEventListener("resize",zLater);new MutationObserver(zLater).observe(document.body,{attributes:true,attributeFilter:["class"]});
// ---- Audit-Log ----
let AUD="";
const AUD_TXT={USER_CREATED:"Benutzer angelegt",USER_DELETED:"Benutzer gelöscht",FORBIDDEN:"Zugriff verweigert",LOGIN:"Angemeldet",LOGIN_FAILED:"Fehlversuch",LOGOUT:"Abgemeldet",LOGS_EXPORTED:"Logs exportiert",CONSOLE_OPEN:"Konsole geöffnet",CONSOLE_AUTH_FAILED:"Konsole: Passwort falsch",CONSOLE_EXIT:"Konsole beendet",CONSOLE_COMMAND:"Konsolen-Befehl",PRINT_JOB:"Druckauftrag",USER_UPDATED:"Konto geändert",PRINTER_CREATED:"Drucker angelegt",PRINTER_DELETED:"Drucker entfernt",
 PRINTER_UPDATED:"Drucker geändert",STATION_SAVED:"Arbeitsplatz gespeichert",STATION_DELETED:"Arbeitsplatz entfernt",SETTINGS_CHANGED:"Einstellung geändert",
 QUEUE_ACTION:"Warteschlange",BACKUP_CREATED:"Sicherung erstellt",BACKUP_RESTORED:"Sicherung wiederhergestellt",UPDATE_INSTALLED:"Update installiert",UPDATE_STARTED:"Update gestartet",UPDATE_ROLLEDBACK:"Update zurückgerollt",SERVICE_RESTART:"LinPrint neu gestartet",TICKET_SENT:"Ticket gesendet",NETWORK_CHANGE:"Netzwerk geändert",NETWORK_CONFIRMED:"Netzwerk bestätigt",CERT_CA_ENABLED:"Eigene Zertifizierungsstelle aktiviert",CERT_CA_DISABLED:"Zurück auf bisheriges Zertifikat",CERT_RENEWED:"Zertifikat erneuert",PC_RENAME:"PC benannt",PC_ASSIGN:"PC zugeordnet",PC_IGNORE:"PC ignoriert",PC_UNIGNORE:"PC wieder erfasst",PC_REMOVE:"PC entfernt",DEVICE_REBOOT:"Gerät neu gestartet"};
function audDetails(e){const d=e.details||{};if(e.category==="PRINT")
  return [d.printer,d.format&&d.format.toUpperCase(),d.copies&&d.copies+"×",d.station,d.warning,d.error].filter(Boolean).map(esc).join(" · ");
 return Object.entries(d).filter(([k])=>k!=="path").map(([k,v])=>`<span class="small">${esc(k)}:</span> ${esc(typeof v==="object"?JSON.stringify(v):v)}`).join(" · ")}
let AUD_N=25,AUD_E=[];
async function loadAudit(){const r=await api("/ui/api/audit"+(AUD?"?category="+AUD:""));AUD_E=r.entries||[];
 document.querySelectorAll(".af").forEach(b=>b.classList.toggle("pri",b.dataset.c===AUD));audRender()}
function audRender(){const all=AUD_E,show=all.slice(0,AUD_N);
 $("audit").innerHTML=show.length?`<table><thead><tr><th>${esc(T("Zeit"))}</th><th>${esc(T("Benutzer"))}</th><th>${esc(T("Bereich"))}</th><th>${esc(T("Aktion"))}</th><th>${esc(T("Details"))}</th><th>${esc(T("Status"))}</th></tr></thead><tbody>`+
  show.map((e,i)=>`<tr class="lrow" data-i="${i}"><td>${esc(e.created_at.replace("T"," "))}</td><td>${esc(e.username)}</td>
  <td><span class="badge ${e.category==="PRINT"?"lab":e.category==="AUTH"?"on":""}">${e.category==="PRINT"?"Drucker":e.category==="AUTH"?"Anmeldung":"Admin"}</span></td><td>${esc(AUD_TXT[e.action]||e.action)}</td>
  <td class="small lsum">${audDetails(e)}</td><td class="st ${e.status==="SUCCESS"?"ok":"error"}">${e.status==="SUCCESS"?"OK":"Fehler"}</td></tr>`).join("")+`</tbody></table>`
  :`<p class="empty" style="padding:12px">Noch keine Einträge.</p>`;
 $("audit-more").innerHTML=all.length?`<span>${esc(T("{0} von {1} Einträgen").replace("{0}",show.length).replace("{1}",all.length))}</span><span>`+
  (all.length>AUD_N?`<button onclick="AUD_N+=25;audRender()">${esc(T("Weitere 25 anzeigen"))}</button> <button onclick="AUD_N=1e9;audRender()">${esc(T("Alle anzeigen"))}</button>`:"")+
  (AUD_N>25?` <button onclick="AUD_N=25;audRender();$('audit').scrollTop=0">${esc(T("Nur die letzten 25"))}</button>`:"")+`</span>`:""}
$("audit").addEventListener("click",e=>{const tr=e.target.closest("tr.lrow");if(!tr)return;const n=tr.nextElementSibling;
 if(n&&n.classList.contains("ldet")){n.remove();tr.classList.remove("open");return}
 const en=AUD_E[+tr.dataset.i];let d=en.details;try{if(typeof d==="string")d=JSON.parse(d)}catch(x){}
 tr.insertAdjacentHTML("afterend",`<tr class="ldet"><td colspan="6">${esc(typeof d==="string"?d:JSON.stringify(d,null,2))}</td></tr>`);tr.classList.add("open")});
document.addEventListener("click",e=>{const b=e.target.closest(".af");if(b){AUD=b.dataset.c;loadAudit().catch(x=>toast(x.message,false))}});
// ---- Erneut drucken / Vorschau ----
const reprint=(id,pr)=>act(async()=>{const r=await api("/ui/api/reprint",{id,printer:pr});jobToast(r.job)});
/* 2.0.9: Knöpfe neu – „Erneut drucken“ mit Rückfrage, anderer Drucker per Auswahl */
function reprintAsk(id,pr){cfAsk("Erneut drucken",T("Den Auftrag nochmals auf {0} drucken?").replace("{0}",pr),"Drucken").then(o=>o&&reprint(id,pr))}
function showPreview(r,title){$("p-title").textContent=title;$("p-body").innerHTML=`<p class="hint">So geht es an ${esc(r.printer||"den Drucker")} (${r.dpi} dpi). Weiss = nicht gedruckt.</p><div class="prev">`+
 r.pages.map((p,i)=>`<figure><img src="data:image/png;base64,${p.png}" width="${Math.min(p.w,760)}"><figcaption>Seite ${i+1}: ${p.w}×${p.h} Punkte · ${p.mm[0]}×${p.mm[1]} mm</figcaption></figure>`).join("")+`</div>`;pdlg.showModal()}
async function previewJob(id){try{showPreview(await api("/ui/api/preview",{job:id}),"Vorschau des Auftrags")}catch(e){toast(e.message,false)}}
async function fileB64(f){const buf=new Uint8Array(await f.arrayBuffer());let s="";for(let i=0;i<buf.length;i+=32768)s+=String.fromCharCode.apply(null,buf.subarray(i,i+32768));return btoa(s)}
async function previewFile(){const f=$("pv-file").files[0];if(!f)return toast(T("Bitte eine SVG- oder PNG-Datei wählen"),false);
 try{const r=await api("/ui/api/preview",{data:await fileB64(f),printer:$("pv-printer").value,kind:f.name.toLowerCase().endsWith(".png")?"png":"svg"});
  $("pv-out").innerHTML=(r.fit?`<div class="alert ${r.fit.mismatch?"":"ok"}">${esc(T("Vorlage"))}: ${esc(r.fit.portal)} (${esc(T("Rand"))} ${esc(r.fit.rand)}) · ${esc(T("Etikett"))}: ${esc(r.fit.label)}${r.fit.mismatch?" – "+esc(T("wird automatisch angepasst (mittig, ggf. verkleinert)")):" – "+esc(T("passt"))}</div>`:"")+`<div class="prev">`+r.pages.map((p,i)=>`<figure><img src="data:image/png;base64,${p.png}" width="${Math.min(p.w,700)}"><figcaption>Seite ${i+1}: ${p.w}×${p.h} Punkte · ${p.mm[0]}×${p.mm[1]} mm · ${r.dpi} dpi</figcaption></figure>`).join("")+`</div>`}catch(e){toast(e.message,false)}}
async function printFile(){const f=$("pv-file").files[0];if(!f)return toast("Bitte eine Datei wählen",false);
 try{const r=await api("/ui/api/print_file",{data:await fileB64(f),printer:$("pv-printer").value,title:f.name,kind:f.name.toLowerCase().endsWith(".png")?"png":(f.name.toLowerCase().endsWith(".zpl")?"zpl":"svg")});toast(r.job.status==="queued"?"In der Warteschlange: "+r.job.message:"Gesendet: "+r.job.message,r.job.status!=="error");load()}catch(e){toast(e.message,false)}}
// ---- Sicherheit ----
const secSave=b=>act(async()=>{const r=await api("/ui/api/security",b);if(r.restart)waitRestart()},"Gespeichert");
const saveAllow=async()=>{const v=$("sec-allow").value.trim();if(await cfChange("Druck-API",[["Druck-API nur für",S.api_allow||"alle",v||"alle"]],v?"":"Jedes Gerät im Netz darf dann drucken."))secSave({api_allow:v})};
function allowDlg(){const d=cfOpen(`<h3>${esc(T("Druck-API nur für das Praxisnetz"))}</h3><div class="bd"><label>${esc(T("Druck-API nur für diese PCs/Netze (leer = alle)"))}<input id="sec-allow" autocomplete="off" placeholder="z.B. 192.168.1.0/24, empfang-pc" style="display:block;width:100%;margin-top:6px"></label><p class="hint" id="sec-allow-hint"></p>
  <div class="alert" style="margin-top:12px">${esc(T("Pro Login im Befundportal lässt sich nur eine Druckdienst-Adresse eintragen. Diese Einschränkung ist darum vor allem sinnvoll, wenn die Praxis mehrere Logins (Zugangsdaten) im Befundportal hat. Dann nur die PCs oder das Praxisnetz eintragen, von denen aus gedruckt werden darf."))}</div></div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="allow-ok">${esc(T("Speichern"))}</button></div>`);
 $("sec-allow").value=S.api_allow||"";$("sec-allow-hint").innerHTML=S.api_allow?esc(T("Andere Geräte erhalten „403“. Die Weboberfläche ist davon nicht betroffen.")):`${esc(T("Derzeit darf jedes Gerät im Netz drucken."))} ${esc(T("Empfohlen: Praxisnetz eintragen, z.B."))} <code>${esc(S.subnets[0]||"192.168.1.0/24")}</code>`;
 $("allow-ok").onclick=()=>{d.close();saveAllow()};setTimeout(()=>$("sec-allow").focus(),40)}
function httpsOnly(){const cb={checked:S.net.http_enabled==="true"};const n=S.net;const msg=cb.checked?`HTTP-Ports ${n.api_port_http} und ${n.web_port_http} werden geschlossen.\n\nWICHTIG: Wenn das Befundportal heute http://…:${n.api_port_http} verwendet, muss die Adresse vorher auf https://…:${n.api_port_https} umgestellt werden – sonst wird nicht mehr gedruckt.\n\nDer Dienst startet kurz neu. Fortfahren?`:"HTTP-Ports wieder öffnen? Der Dienst startet kurz neu.";
 cfAsk(cb.checked?"Nur HTTPS":"HTTP wieder öffnen",msg,"Übernehmen",cb.checked).then(o=>{if(o)secSave({https_only:cb.checked})})}
/* Neustart von LinPrint bzw. des Geräts – rotes Fenster mit allem, was dabei verloren geht */
async function restartAsk(t){let rk={};try{rk=(await api("/ui/api/update")).risk||{}}catch(e){}
 const dev=t==="device",li=[dev?T("Das Gerät ist etwa 1 Minute nicht erreichbar – Drucken geht in dieser Zeit nicht."):T("Der Druckdienst ist einige Sekunden nicht erreichbar.")];
 if(rk.queue)li.push("⚠ "+T("{0} wartende Aufträge gehen beim Neustart verloren.").replace("{0}",rk.queue));
 li.push(T("„Nochmals drucken“ ist danach leer")+(rk.reprint?` (${rk.reprint})`:"")+".");
 const devT=S&&S.pi?"Raspberry Pi neu starten":"Gerät neu starten";
 if(!await cfAskType(dev?devT:"LinPrint neu starten",`<div class="hint">${li.map(x=>"• "+esc(x)).join("<br>")}</div>`,dev?"reboot":"restart",dev?devT:"Neu starten"))return;
 try{await api("/ui/api/restart",{target:t});if(dev){toast(T("Gerät startet neu – Seite lädt automatisch neu"));setTimeout(function w(){fetch("/ui/api/state").then(x=>x.ok?location.reload():setTimeout(w,4000)).catch(()=>setTimeout(w,4000))},30000)}else waitRestart()}
 catch(e){toast(e.message,false)}}
/* ---- Sicherheitscheck, gehärteter Modus, Zertifizierungsstelle, Browser, Überwachung ---- */
let SEC=null;
async function loadSec(){try{SEC=await api("/ui/api/security/check");secRender();caRender();rmmRender()}catch(e){}}
/* 2.0.9: Schalter direkt im Sicherheitscheck statt „Ändern“/„Funktionen“ – die Änderung landet in der Leiste „Änderungen bestätigen“ */
function fxSw(k){const f=S&&S.features&&S.features.find(x=>x.key===k);if(!f)return"";const on=k in PEND?PEND[k]:f.on;
 return `<button class="sw${on?" is-on":""}" role="switch" aria-checked="${on}" title="${esc(T(f.label))}" onclick='fxToggle(${J(k)});secRender()'><span class="lb">${esc(T(on?"Ein":"Aus"))}</span><span class="tr"></span></button>`}
function secRender(){if(!SEC||!$("sc"))return;swSet("sc-hard",SEC.hardened);const sy={ok:'<span class="st ok">✓</span>',warn:'<span class="st warn">!</span>',info:'<span class="st" style="color:var(--acc)">i</span>'};
 const n=SEC.checks.filter(c=>c.level==="ok").length;
 const fixBtn=c=>c.fix==="dhcp_ack"?`<button onclick="dhcpAck()">${esc(T("Ist reserviert – nicht mehr anzeigen"))}</button>`:c.fix==="cert:ca"&&SEC.cert.mode!=="ca"?`<button onclick="pgShow('ca-card',true)">${esc(T("Einrichten…"))}</button>`:
  c.fix==="tfa"?`<button onclick="tfaDlg()">${esc(T("Einrichten…"))}</button>`:c.fix==="lna"?`<button onclick="pgShow('ca-card',true)">${esc(T("Anleitung"))}</button>`:c.fix.startsWith("feature:")&&fxSw(c.fix.slice(8))?fxSw(c.fix.slice(8)):c.fix.startsWith("feature:")?(/web_console|console/.test(c.fix)?`<button onclick="$('fx-sec').scrollIntoView({behavior:'smooth',block:'center'})">${esc(T("Ändern"))}</button>`:/status_/.test(c.fix)?`<button onclick="pgShow('spg-card',true)">${esc(T("Statusseite"))}</button>`:`<button onclick="pgShow('fx-card',true)">${esc(T("Funktionen"))}</button>`):c.fix==="security:api_allow"?`<button onclick="allowDlg()">${esc(T("Einstellen…"))}</button>`:c.fix.startsWith("security:")?`<button onclick="pgShow('sec-card',true)">${esc(T("Ändern"))}</button>`:"";
 $("sc").innerHTML=`<p class="small">${esc(T("{0} von {1} Punkten sicher eingestellt").replace("{0}",n).replace("{1}",SEC.checks.length))}</p>`+table(SEC.checks,c=>`<tr><td style="width:26px">${sy[c.level]}</td><td><b>${esc(T(c.title))}</b><div class="small">${esc(c.detail)}</div></td><td class="act">${c.key==="https"?`<button class="sw" id="sec-https" role="switch" onclick="httpsOnly()" title="${esc(T("HTTP-Ports schliessen – Portale müssen https:// verwenden"))}"><span class="lb">Aus</span><span class="tr"></span></button>`:c.key==="api_allow"?fixBtn(c):(c.fix||"").startsWith("feature:")?fixBtn(c):c.level==="ok"?"":fixBtn(c)}</td></tr>`,["","Punkt"]);
 if($("sec-https"))swSet("sec-https",S.net.http_enabled!=="true")}
function hardAsk(){const on=!SEC.hardened;const li=on?(SEC.plan.length?SEC.plan:[T("Alles ist schon sicher eingestellt.")]):[T("Die einzelnen Einstellungen bleiben, wie sie sind – nur die Web-Konsole ist wieder möglich.")];
 cfAsk(on?"Gehärteten Modus einschalten":"Gehärteten Modus ausschalten",`<div class="hint">${li.map(x=>"• "+esc(x)).join("<br>")}</div><p class="small">${esc(T("Der Dienst startet kurz neu."))}</p>`,"Bestätigen",on,true)
 .then(async o=>{if(!o)return;try{const r=await api("/ui/api/security/harden",{on});toast(T("Übernommen"));if(r.restart)waitRestart();else loadSec()}catch(e){toast(e.message,false)}})}
function dhcpAck(){cfAsk("DHCP-Hinweis",T("Die IP-Adresse dieses Geräts ist im Router fest reserviert. Hinweis nicht mehr anzeigen?"),"Nicht mehr anzeigen").then(o=>o&&api("/ui/api/security/dhcp_ack",{}).then(()=>{toast(T("Übernommen"));loadSec()}).catch(e=>toast(e.message,false)))}
function caRender(){if(!SEC||!$("ca"))return;const c=SEC.cert,ca=c.mode==="ca",L=SEC.lna;
 const row=(k,v,cp)=>`<span>${esc(T(k))}</span><span><code>${esc(v)}</code>${cp?` <button class="small" onclick='copyTxt(${J(v)},this)'>${ic("copy")}</button>`:""}</span>`;
 $("ca").innerHTML=`<div class="alert ${ca?"ok":""}" style="margin-bottom:12px">${ca?esc(T("Eigene Zertifizierungsstelle aktiv – das Stammzertifikat gilt nur für dieses Gerät. Erneuerungen laufen automatisch, die PCs müssen nichts mehr tun.")):
  esc(T("Zurzeit selbst signiertes Zertifikat: nach jeder Erneuerung müssen alle PCs neu importieren. Mit der eigenen Zertifizierungsstelle nur noch einmal."))+` <button class="pri" style="margin-left:6px" onclick="caAsk(true)">${esc(T("Eigene CA einrichten…"))}</button>`}</div>
 <div class="kv" style="grid-template-columns:170px 1fr">${row("Seite für die PCs",c.page,1)}${row("Datei",c.file,1)}${row("Fingerabdruck",c.fingerprint||"–")}
  ${row("Nur dieser Benutzer, ohne Admin (PowerShell)",c.ps_user,1)}${row("Alle Benutzer (Admin)",c.certutil,1)}${row("Per RMM (PowerShell)",c.rmm,1)}<span>GPO</span><span class="small">${esc(T(c.gpo))}</span>
  ${c.mac?row("macOS (Terminal)",c.mac,1)+row("Linux Debian/Ubuntu",c.linux_deb,1)+row("Linux Fedora/RHEL",c.linux_rpm,1)+row("Linux openSUSE/SLES",c.linux_suse,1)+row("Chrome/Firefox unter Linux",c.nss,1)+`<span></span><span class="small">${esc(T("Braucht certutil: "))}<code>${esc(c.nss_pkg||"")}</code></span>`+row("Fingerabdruck prüfen",c.verify,1):""}</div>
 <div class="btns" style="margin-top:12px"><button onclick="window.open('/zertifikat','_blank','noopener')">${esc(T("Seite öffnen"))}</button>
  ${ca?`<button class="del" onclick="caAsk(false)">${esc(T("Zurück auf bisheriges Zertifikat…"))}</button>`:`<button class="pri" onclick="caAsk(true)">${esc(T("Auf eigene Zertifizierungsstelle umstellen…"))}</button>`}</div>
 <h3 class="sub" style="margin-top:18px">${esc(T("Browser: Zugriff aufs lokale Netzwerk"))}</h3>
 <p class="hint">${esc(T("Ab Chrome/Edge {0} fragt der Browser beim ersten Druck aus einem Portal im Internet: „Geräte in Ihrem lokalen Netzwerk suchen und eine Verbindung herstellen“. Einmal „Zulassen“ – oder für alle PCs per Richtlinie {1}.").replace("{0}",L.min_version).replace("{1}",L.policy))}</p>
 <div class="kv" style="grid-template-columns:170px 1fr"><span>${esc(T("Portale"))}</span><span>${L.origins.length?L.origins.map(esc).join(", "):esc(T("noch keines erkannt"))}</span>
  <span>${esc(T("Betroffene PCs"))}</span><span>${L.affected_pcs}</span></div>
 <div class="btns" style="margin-top:8px"><button onclick='copyTxt(SEC.lna.reg,this)'>${ic("copy")} ${esc(T("Richtlinie als .reg kopieren"))}</button></div>`}
function caAsk(on){cfAsk(on?"Eigene Zertifizierungsstelle":"Bisheriges Zertifikat",on?`<div class="hint">• ${esc(T("Ein Stammzertifikat wird erstellt, das nur für dieses Gerät gilt (Name Constraints) – es kann keine anderen Webseiten beglaubigen."))}<br>
 • ${esc(T("Die PCs tragen das Stammzertifikat EINMAL ein (Seite /zertifikat, RMM oder GPO). Danach erneuert LinPrint selbst."))}<br>
 • ${esc(T("Bis dahin zeigen die Browser eine Zertifikatswarnung – am besten zuerst per RMM/GPO verteilen."))}<br>• ${esc(T("Der Dienst startet kurz neu."))}</div>`:
 `<div class="hint">${esc(T("Das bisherige selbst signierte Zertifikat wird wieder verwendet. Der Dienst startet kurz neu."))}</div>`,on?"Umstellen":"Zurück",true,true)
 .then(async o=>{if(!o)return;try{const r=await api("/ui/api/cert/ca",{on});toast(T("Übernommen"));if(r.restart)waitRestart();else loadSec()}catch(e){toast(e.message,false)}})}
function rmmRender(){if(!SEC||!$("rmm"))return;const r=SEC.rmm,L=["OK","Warnung","Kritisch"],cl=["ok","warn","error"];
 const ag=k=>r.agents[k]?`<span class="tag">${esc(T("Agent gefunden"))}</span>`:"";
 $("rmm").innerHTML=`<div class="kv" style="grid-template-columns:170px 1fr"><span>${esc(T("Aktueller Status"))}</span><span class="st ${cl[r.level]}">${esc(T(L[r.level]))} – ${esc(r.text)}</span>
  <span>NinjaOne</span><span>${esc(T(r.ninjaone==="true"?"Ein":"Aus"))} ${ag("ninjaone")}</span><span>Action1</span><span>${esc(T(r.action1==="true"?"Ein":"Aus"))} ${ag("action1")} <span class="small">${esc(T("Skript:"))} <code>linprint rmm status</code> (Exit 0/1/2)</span></span>
  <span>Checkmk</span><span>${esc(T(r.checkmk==="true"?"Ein":"Aus"))} ${ag("checkmk")} <span class="small">${esc(T("einmalig:"))} <code>sudo linprint rmm checkmk-install</code></span></span>
  <span>Uptime Kuma</span><span>${esc(T(r.kuma==="true"?"Ein":"Aus"))} <span class="small">HTTP-Monitor: <code>${esc(r.health)}</code></span></span></div>`;
 for(const k of ["kuma_push_url","ninja_field"]){const e=$("rmm-"+k);if(e&&document.activeElement!==e)e.value=r[k]||""}}
function rmmSave(){const d={kuma_push_url:$("rmm-kuma_push_url").value.trim(),ninja_field:$("rmm-ninja_field").value.trim()},r=SEC.rmm,ch=[];
 if(d.kuma_push_url!==(r.kuma_push_url||""))ch.push(["Uptime Kuma Push-URL",r.kuma_push_url||"–",d.kuma_push_url||"–"]);if(d.ninja_field!==(r.ninja_field||""))ch.push(["NinjaOne-Feld",r.ninja_field||"–",d.ninja_field||"–"]);
 if(!ch.length)return toast(T("Keine Änderung"));cfAsk("Änderungen bestätigen",`<table>${ch.map(([k,a,b])=>`<tr><td>${esc(T(k))}</td><td class="o" style="width:auto">${esc(a)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(b)}</td></tr>`).join("")}</table>`,"Bestätigen",false,true)
 .then(async o=>{if(!o)return;try{await api("/ui/api/rmm",d);toast(T("Gespeichert"));loadSec()}catch(e){toast(e.message,false)}})}
/* ---- Netzwerk (mit Rückkehr nach 2 Min.) ---- */
let NET=null;
async function loadNet(){try{NET=await api("/ui/api/netz");netRender()}catch(e){}}
function netMode(){$("net-static").style.display=radio("nmode")==="static"?"":"none"}
function netRender(){if(!NET)return;const n=NET;
 $("net-now").innerHTML=`<div class="kv" style="grid-template-columns:170px 1fr"><span>${esc(T("Schnittstelle"))}</span><span>${esc(n.iface||"–")} <span class="small">(${esc(n.backend||"?")})</span></span>
  <span>IP</span><span><b>${esc(n.ip||"–")}/${esc(n.prefix||"")}</b> ${n.dhcp===true?`<span class="tag">DHCP</span>`:n.dhcp===false?`<span class="tag">${esc(T("fest"))}</span>`:""}</span>
  <span>Gateway</span><span>${esc(n.gateway||"–")}</span><span>DNS</span><span>${esc((n.dns||[]).join(", ")||"–")}</span><span>Hostname</span><span>${esc(n.hostname)} · ${esc(n.hostname)}.local</span></div>
  ${n.state&&n.state.state==="reverted"?`<div class="alert warn" style="margin-top:10px">${esc(T("Die letzte IP-Änderung wurde nicht bestätigt und automatisch zurückgesetzt."))}</div>`:""}
  ${n.state&&n.state.state==="error"?`<div class="alert bad" style="margin-top:10px">${esc(n.state.error||"")}</div>`:""}
  ${n.backend!=="networkmanager"?`<div class="alert warn" style="margin-top:10px">${esc(T(S.pi?"IP-Änderung aus dem Browser geht nur mit NetworkManager (Raspberry Pi OS Bookworm). Bitte in der Shell ändern.":"IP-Änderung aus dem Browser geht nur mit NetworkManager. Bitte in der Shell bzw. im Betriebssystem ändern."))}</div>`:""}`;
 if(document.activeElement.closest&&!document.activeElement.closest("#net-card")){if(!$("net-ip").value&&n.ip)$("net-ip").placeholder=`${n.ip}/${n.prefix}`;if(!$("net-gw").value&&n.gateway)$("net-gw").placeholder=n.gateway}}
async function netAsk(){const m=radio("nmode"),d={mode:m,ip:$("net-ip").value.trim(),gateway:$("net-gw").value.trim(),dns:$("net-dns").value.trim(),hostname:$("net-host").value.trim()};
 if(m==="static"&&(!d.ip||!d.gateway))return toast(T("Bitte IP-Adresse und Gateway eintragen"),false);
 const ip=(d.ip||"").split("/")[0],port=location.port?":"+location.port:"",url=m==="static"?`${location.protocol}//${ip}${port}/`:"";
 const body=`<table><tr><td>IP</td><td class="o" style="width:auto">${esc(NET.ip+"/"+NET.prefix)}${NET.dhcp?" (DHCP)":""}</td><td class="a">→</td><td class="n" style="width:auto">${esc(m==="static"?d.ip:"DHCP")}</td></tr>
  ${m==="static"?`<tr><td>Gateway</td><td class="o" style="width:auto">${esc(NET.gateway)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(d.gateway)}</td></tr>`:""}
  ${d.hostname?`<tr><td>Hostname</td><td class="o" style="width:auto">${esc(NET.hostname)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(d.hostname)}</td></tr>`:""}</table>
  <div class="hint">• ${esc(T("Die Verbindung zu dieser Seite bricht ab."))}<br>• ${url?esc(T("Neu öffnen:"))+` <b>${esc(url)}</b>`:esc(T("Die neue Adresse vergibt der Router – im Router nachsehen."))}<br>
  • <b>${esc(T("Dort innerhalb von 2 Minuten „Bestätigen“ klicken"))}</b>${esc(T(" – sonst kehrt das Gerät zur alten Einstellung zurück."))}<br>
  • ${esc(T("Befundportale und PCs, die LinPrint per IP ansprechen, müssen angepasst werden. Das Zertifikat wird beim Bestätigen neu geladen."))}</div>`;
 if(!await cfAskType("IP-Adresse ändern",body,"ip","Übernehmen"))return;
 try{await api("/ui/api/netz",d);toast(T("Wird übernommen – bitte die neue Adresse öffnen"));if(url)setTimeout(()=>{location.href=url},4000)}catch(e){toast(e.message,false)}}
/* Banner: IP-Änderung wartet auf Bestätigung (auf der NEUEN Adresse) */
function netzBanner(){const st=S&&S.netz;let b=$("netz-ban");if(!st||st.state!=="pending"){if(b)b.remove();return}
 if(!b){b=document.createElement("div");b.id="netz-ban";b.className="alert warn";b.style.cssText="position:fixed;left:50%;transform:translateX(-50%);top:70px;z-index:60;display:flex;gap:14px;align-items:center;box-shadow:0 6px 20px #0006";document.body.appendChild(b)}
 b.innerHTML=`<b>${esc(T("Neue Netzwerkeinstellung"))}</b><span>${esc(T("Rückkehr zur alten Einstellung in {0} s").replace("{0}",st.left))}</span><button class="pri" onclick="netzOk()">${esc(T("Bestätigen"))}</button>`}
async function netzOk(){try{await api("/ui/api/netz/confirm",{});toast(T("Bestätigt – die neue Einstellung bleibt"));const b=$("netz-ban");if(b)b.remove()}catch(e){toast(e.message,false)}}
/* ---- Uhrzeit: Browser-Uhr mit der Uhr des Pi vergleichen (einmal pro Sitzung) ---- */
let CLK=false;
function clockCheck(){if(CLK||!S||!S.server_time)return;CLK=true;const d=(Date.now()-S.server_time)/1000;
 if(Math.abs(d)>300)api("/ui/api/clock",{drift:-d}).catch(()=>{})}
/* ---- Update-Kanal ---- */
async function setChannel(ch){if(!await cfChange("Update-Kanal",[["Update-Kanal",S.update_channel==="test"?"Test":"Stabil",ch==="test"?"Test":"Stabil"]],
 ch==="test"?"Test: auch Vorabversionen – für Testgeräte, nicht für den Praxisbetrieb.":""))return renderUpdate(false);
 try{await api("/ui/api/update/channel",{channel:ch});S.update_channel=ch;toast(T("Übernommen"));renderUpdate(false)}catch(e){toast(e.message,false)}}
/* ---- Support-Ticket ---- */
function tkData(){return {subject:$("tk-subject").value,text:$("tk-text").value,urgency:$("tk-urgency").value,callback:$("tk-callback").value,author:$("tk-author").value,
 with_info:$("tk-info").checked,with_doctor:$("tk-doctor").checked,with_errors:$("tk-errors").checked}}
async function tkSaveTo(){const v=$("tk-email").value.trim();if(v&&!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v))return toast(T("Ungültige E-Mail-Adresse"),false);
 if(!await cfChange("Ticket-Empfänger",[["E-Mail",S.ticket_email||"",v]]))return;
 try{await api("/ui/api/ticket/settings",{email:v});toast(T("Ticket-Empfänger gespeichert")+": "+(v||T("Support-E-Mail")));load()}catch(e){toast(e.message,false)}}
async function tkTest(){const to=S.ticket_to,st=$("tk-st");if(!to){st.innerHTML=`<div class="alert">${esc(T("Kein Empfänger – Adresse eintragen oder unter Support → Betreut von die Support-E-Mail."))}</div>`;return}
 st.innerHTML=`<div class="alert">${esc(T("Wird gesendet …"))}</div>`;
 try{await api("/ui/api/mail/test",{to,ticket:true});st.innerHTML=`<div class="alert ok">${esc(T("Test-Ticket gesendet an {0}").replace("{0}",to))}</div>`;toast(T("Test-Ticket gesendet an {0}").replace("{0}",to))}
 catch(e){st.innerHTML=`<div class="alert bad"><b>${esc(T("Senden fehlgeschlagen"))}</b><br>${esc(e.message)}</div>`;toast(T("Senden fehlgeschlagen"),false)}}
function tkFill(){if(!S)return;if($("tk-email")&&document.activeElement!==$("tk-email")){$("tk-email").value=S.ticket_email||"";$("tk-email").placeholder=S.mail_support||"support@…"}const px=S.praxis||{};$("tk-to").textContent=S.ticket_to||T("– keine Adresse (Statusseite → E-Mail des Supports) –");
 if(!$("tk-callback").value&&document.activeElement!==$("tk-callback"))$("tk-callback").value=[px.contact,px.phone].filter(Boolean).join(", ")}
async function tkSend(){let t;try{t=await api("/ui/api/ticket",{...tkData(),preview:true})}catch(e){return toast(e.message,false)}
 if(!S.smtp)return cfAsk("Kein E-Mail-Server",T("Für das direkte Senden fehlt der SMTP-Server (Einstellungen → Benachrichtigungen). Ticket stattdessen im E-Mail-Programm öffnen?"),"Im E-Mail-Programm öffnen").then(o=>o&&tkMail());
 if(!await cfAsk("Ticket senden",`<p><b>${esc(T("An"))}:</b> ${esc(t.to||"–")}<br><b>${esc(T("Betreff"))}:</b> ${esc(t.subject)}</p><pre class="tkpre">${esc(t.body)}</pre>`,"Senden",false,true))return;
 try{await api("/ui/api/ticket",tkData());toast(T("Ticket gesendet"));$("tk-subject").value="";$("tk-text").value=""}catch(e){toast(e.message,false)}}
async function tkMail(){try{const t=await api("/ui/api/ticket",{...tkData(),preview:true});
 location.href="mailto:"+encodeURIComponent(t.to||"")+"?subject="+encodeURIComponent(t.subject)+"&body="+encodeURIComponent(t.body.slice(0,1800))}catch(e){toast(e.message,false)}}
/* ---- PCs ---- */
let PCS=null;
async function loadPcs(){try{PCS=await api("/ui/api/pcs");pcRender()}catch(e){$("pcs").innerHTML=`<p class="empty">${esc(e.message)}</p>`}}
function pcRender(){if(!PCS)return;const q=($("pc-q").value||"").toLowerCase().trim();
 const rows=PCS.pcs.filter(p=>!q||[p.display,p.host,p.ip,p.mac,p.browser,p.station_effective].join(" ").toLowerCase().includes(q));
 const off=PCS.capture?"":`<div class="alert warn" style="margin-bottom:10px">${esc(T("PC-Erfassung ist ausgeschaltet – neue PCs erscheinen nicht. Einschalten unter Einstellungen → Funktionen."))}</div>`;
 if(!rows.length){$("pcs").innerHTML=off+`<p class="empty">${esc(T(q?"Kein Treffer.":"Noch keine PCs – sie erscheinen nach dem ersten Druck."))}</p>`;return}
 const stOpts=v=>`<option value="">${esc(T("– automatisch –"))}</option>`+PCS.stations.map(n=>`<option ${n===v?"selected":""}>${esc(n)}</option>`).join("");
 /* 2.0.7 (Punkt 67): Handy – kompakte Karte pro PC statt einer Zeile pro Feld */
 if(MOB()){const day=s=>{const t=(s||"").replace("T"," ").slice(0,16),d=new Date().toISOString().slice(0,10);return t.startsWith(d)?T("heute")+" "+t.slice(11):t};
  const cert={"Warnung weggeklickt":"warn","vertraut":"on","abgelehnt":"bad"};
  $("pcs").innerHTML=off+`<div class="pcl">`+rows.map(p=>{const id=J(p.id),meta=[p.ip,p.browser,day(p.last)].filter(Boolean).map(esc).join(" · ");
   return `<div class="pcc${p.ignored?" muted":""}"><div class="pch"><span class="pcn" tabindex="0" onclick='pcEdit(this,${id})'>${esc(p.display)}</span>
    <span class="badge on" title="${esc(T("Drucke"))}">${p.prints||0} ${esc(T("Drucke"))}</span></div>
    <div class="small">${meta}${p.mac?" · MAC "+esc(p.mac):""}</div>
    ${p.cert&&p.cert!=="–"?`<div><span class="badge ${cert[p.cert]||""}">${esc(T(p.cert))}</span>${p.ignored?` <span class="badge">${esc(T("ignoriert"))}</span>`:""}</div>`:p.ignored?`<div><span class="badge">${esc(T("ignoriert"))}</span></div>`:""}
    <div class="pcf"><select onchange='pcAssign(${id},this)' data-old="${esc(p.station||"")}" aria-label="${esc(T("Arbeitsplatz"))}">${stOpts(p.station||"")}</select>
    ${more(`<button onclick='pcEdit(this.closest(".pcc").querySelector(".pcn"),${id})'>${esc(T("Name vergeben"))}</button>
     <button onclick="pgShow('ca-card',true)">${esc(T("Zertifikat verteilen…"))}</button>
     <button onclick='pcDo(${id},"${p.ignored?"unignore":"ignore"}")'>${esc(T(p.ignored?"Wieder erfassen":"Ignorieren"))}</button><hr>
     <button class="del" onclick='pcDo(${id},"remove")'>${esc(T("Entfernen"))}</button>`)}</div>
    ${!p.station&&p.station_effective?`<div class="small">${esc(T("per IP:"))} ${esc(p.station_effective)}</div>`:""}</div>`}).join("")+`</div>`;return}
 $("pcs").innerHTML=off+table(rows,p=>{const id=J(p.id);return `<tr class="${p.ignored?"muted":""}">
  <td><span class="pcn" tabindex="0" title="${esc(T("Klicken zum Umbenennen"))}" onclick='pcEdit(this,${id})'>${esc(p.display)}</span>${p.ignored?` <span class="tag">${esc(T("ignoriert"))}</span>`:""}
   <div class="small">${esc(p.host||"")}</div></td>
  <td><code>${esc(p.ip||"–")}</code>${p.ip_prev?`<div class="small">${esc(T("vorher"))} ${esc(p.ip_prev)}</div>`:""}</td>
  <td class="small"><code>${esc(p.mac||"–")}</code></td><td class="small">${esc((p.via||[]).join(", ")||"–")}</td>
  <td class="small">${esc(p.browser||"–")}</td><td class="small">${esc((p.last||"").replace("T"," ").slice(0,16))}</td>
  <td class="num">${p.prints||0}</td><td class="small">${esc(p.cert||"–")}</td>
  <td><select onchange='pcAssign(${id},this)' data-old="${esc(p.station||"")}">${stOpts(p.station||"")}</select>${!p.station&&p.station_effective?`<div class="small">${esc(T("per IP:"))} ${esc(p.station_effective)}</div>`:""}</td>
  <td class="act">${more(`<button onclick='pcEdit(this.closest("tr").querySelector(".pcn"),${id})'>${esc(T("Name vergeben"))}</button>
   <button onclick="pgShow('ca-card',true)">${esc(T("Zertifikat verteilen…"))}</button>
   <button onclick='pcDo(${id},"${p.ignored?"unignore":"ignore"}")'>${esc(T(p.ignored?"Wieder erfassen":"Ignorieren"))}</button><hr>
   <button class="del" onclick='pcDo(${id},"remove")'>${esc(T("Entfernen"))}</button>`)}</td></tr>`},
  ["Name","IP","MAC","Erkannt über","Browser","Zuletzt","Drucke","Zertifikat","Arbeitsplatz"])}
function pcEdit(el,id){if(el.querySelector("input"))return;const old=el.textContent,p=PCS.pcs.find(x=>x.id===id),cur=(p&&p.name)||"";
 el.innerHTML=`<input value="${esc(cur)}" maxlength="40" placeholder="${esc(old)}" style="margin:0;width:170px">`;const i=el.querySelector("input");i.focus();i.select();
 const done=async save=>{const v=i.value.trim();el.textContent=old;if(!save||v===cur)return;
  if(await cfAsk("Name vergeben",`<table><tr><td>${esc(p.host||p.ip)}</td><td class="o">${esc(cur||"–")}</td><td class="a">→</td><td class="n">${esc(v||"–")}</td></tr></table>`,"Bestätigen",false,true))pcSend(id,"rename",v)};
 i.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();done(true)}if(e.key==="Escape")done(false)};i.onblur=()=>setTimeout(()=>{if(el.contains(i))done(false)},150)}
async function pcAssign(id,sel){const v=sel.value,o=sel.dataset.old,p=PCS.pcs.find(x=>x.id===id);
 if(!await cfAsk("Arbeitsplatz zuordnen",`<table><tr><td>${esc(p.display)}</td><td class="o">${esc(o||T("automatisch"))}</td><td class="a">→</td><td class="n">${esc(v||T("automatisch"))}</td></tr></table>
  <div class="hint">${esc(T("Der PC druckt dann auf die Drucker dieses Arbeitsplatzes – auch wenn sich seine IP ändert."))}</div>`,"Bestätigen",false,true)){sel.value=o;return}pcSend(id,"assign",v)}
async function pcDo(id,a){const p=PCS.pcs.find(x=>x.id===id);
 const t={ignore:["PC ignorieren","Der PC wird nicht mehr erfasst und nicht mehr angezeigt (Drucken geht weiter)."],unignore:["Wieder erfassen","Der PC wird wieder erfasst."],
  remove:["PC entfernen","Der Eintrag wird gelöscht. Druckt der PC wieder, erscheint er neu (ohne Namen und Zuordnung)."]}[a];
 if(await cfAsk(t[0],`<p><b>${esc(p.display)}</b></p><div class="hint">${esc(T(t[1]))}</div>`,a==="remove"?"Entfernen":"Bestätigen",a==="remove",true))pcSend(id,a,"")}
async function pcSend(id,a,v){try{await api("/ui/api/pcs",{action:a,id,value:v});toast(T("Übernommen"));loadPcs()}catch(e){toast(e.message,false);loadPcs()}}
function waitRestart(){toast("Dienst startet neu…");setTimeout(function w(){fetch("/ui/api/state").then(x=>x.ok?location.reload():setTimeout(w,2000)).catch(()=>setTimeout(w,2000))},4000)}
// ---- Benachrichtigungen ----
document.addEventListener("input",e=>{if(e.target.id&&e.target.id.startsWith("al-"))e.target.dataset.dirty=1});
function alertBody(){const b={on_start:$("al-on_start").checked,smtp_starttls:$("al-smtp_starttls").checked};for(const k of ["webhook_url","email_to","email_from","smtp_host","smtp_port","smtp_user","smtp_password","after_minutes"])b[k]=$("al-"+k).value;return b}
const alertSave=async(title)=>{const ch=[...document.querySelectorAll("[id^=al-][data-dirty]")].map(e=>[(e.closest("label")||{}).textContent||e.id,"…",e.type==="password"?"••••":(e.type==="checkbox"?onoff(e.checked):e.value)]);
 if(!ch.length)return toast(T("Keine Änderung"));if(!await cfAsk(typeof title==="string"?title:"Benachrichtigungen speichern",`<table>${ch.map(([k,,b])=>`<tr><td>${esc(k.trim().slice(0,40))}</td><td class="a">→</td><td class="n" style="width:auto">${esc(b||"–")}</td></tr>`).join("")}</table>`,"Bestätigen",false,true))return;
 return act(async()=>{await api("/ui/api/alerts",alertBody());document.querySelectorAll("[id^=al-]").forEach(e=>delete e.dataset.dirty);$("al-smtp_password").value=""},"Gespeichert")};
const alertTest=()=>act(async()=>{await api("/ui/api/alerts",alertBody());await api("/ui/api/alerts/test",{});toast("Testmeldung gesendet")});
// ---- Drucker hinzufügen: testen / USB ----
async function testConn(){const ip=$("f-ip").value.trim(),port=$("f-port").value.trim()||"9100",e=$("f-test");if(!ip){e.textContent="Bitte IP-Adresse eingeben";return}
 e.textContent="prüfe…";try{const d=(await api("/ui/api/probe",{ip:ip+":"+port})).device;
  e.innerHTML=d.reachable?`<span style="color:var(--ok)">${ic("check")} erreichbar</span>${d.model?" · "+esc(d.model):""}${d.ports&&d.ports.length?" · Ports "+[...new Set(d.ports)].join(", "):""}`:`<span style="color:var(--bad)">${ic("x")} Port ${esc(port)} auf ${esc(ip)} nicht erreichbar</span> – IP, Kabel, Drucker eingeschaltet?`;
  if(d.reachable&&d.model&&!$("f-name").value)$("f-name").value=d.suggested_name||""}catch(x){e.textContent=x.message}}
async function loadUsb(){const sel=$("f-dev"),cur=sel.value;try{USB=(await api("/ui/api/usb")).devices;
 sel.innerHTML=USB.length?USB.map(d=>`<option value="${esc(d.device)}" ${d.device===cur?"selected":""}>${esc(d.device)} – ${esc([d.mfg,d.model].filter(Boolean).join(" ")||d.error||"unbekannt")}</option>`).join(""):`<option value="">kein USB-Drucker gefunden</option>`;
 $("f-test").textContent=USB.length?"":"Kein Gerät unter /dev/usb/lp*. Drucker eingeschaltet und per USB verbunden?"}catch(e){toast(e.message,false)}}
// ---- Passwort ----
function pwShow(){for(const id of ["a-pw","a-pw2"]){const e=$(id);e.type=e.type==="password"?"text":"password"}}
function pwStrength(){const p=$("a-pw").value;let sc=0;if(p.length>=8)sc++;if(p.length>=12)sc++;if(/[a-z]/.test(p)&&/[A-Z]/.test(p))sc++;if(/\d/.test(p))sc++;if(/[^A-Za-z0-9]/.test(p))sc++;
 const L=[["zu kurz","var(--bad)"],["schwach","var(--bad)"],["mittel","var(--warn)"],["gut","var(--warn)"],["stark","var(--ok)"],["sehr stark","var(--ok)"]],i=p.length<8?0:sc;
 const b=$("a-str");b.style.width=(p?Math.max(10,i*20):0)+"%";b.style.background=L[i][1];
 $("a-strt").textContent=p?`Stärke: ${L[i][0]}`+($("a-pw2").value&&$("a-pw2").value!==p?" · Wiederholung stimmt nicht überein":""):""}
function apiAddr(n,host){const h=esc(host);if(n.tls_autodetect==="true"&&n.http_enabled==="true")
  return `<code>https://${h}:${esc(n.api_port_http)}/</code> <span class="small">(${esc(T("im Befundportal immer mit https:// eintragen – http wird von https-Portalen blockiert"))})</span>`;
 return n.https_enabled==="true"?`<code>https://${h}:${esc(n.api_port_https)}/</code>`:`<code>http://${h}:${esc(n.api_port_http)}/</code>`}
const qAct=b=>act(async()=>{const r=await api("/ui/api/queue",b);toast(r.message)});
/* 2.0.9: PC aus der Liste wählen – viele PCs haben DHCP, darum Zuordnung über den PC (MAC/Rechnername) statt nur über die IP */
let ST_PCS=[];
async function stPcs(sel){try{ST_PCS=((await api("/ui/api/pcs")).pcs||[]).filter(p=>!p.ignored)}catch(e){ST_PCS=[]}
 $("st-pc").innerHTML=`<option value="">${esc(T("– von Hand eingeben –"))}</option>`+ST_PCS.map(p=>`<option value="${esc(p.id)}"${p.id===sel?" selected":""}>${esc(p.display)}${p.ip&&p.ip!==p.display?" · "+esc(p.ip):""}${p.mac?" · MAC":""}${p.station?" · "+esc(T("Arbeitsplatz {0}").replace("{0}",p.station)):""}</option>`).join("");
 $("st-pc").parentElement.hidden=!ST_PCS.length;$("st-pchint").hidden=!ST_PCS.length}
function stPcPick(){const p=ST_PCS.find(x=>x.id===$("st-pc").value);if(!p)return;$("st-match").value=p.ip||"";if(!$("st-name").value)$("st-name").value=p.name||p.display||"";
 if(!p.mac)toast(T("Dieser PC hat keine MAC-Adresse (anderes Netz) – bei DHCP besser eine Reservierung im Router einrichten."),false)}
function openStation(s){$("s-title").textContent=s.name?"Arbeitsplatz bearbeiten":"Arbeitsplatz hinzufügen";$("st-name").value=s.name||"";$("st-match").value=s.match||"";
 stPcs(s.pc||"");
 $("st-label").innerHTML=opts(s.label??S.defaults.label,"– Standard –");$("st-doc").innerHTML=opts(s.document??"","– Standard –",1);$("st-over").checked=!!s.override;
 $("st-name").dataset.old=s.name||"";sdlg.showModal();(s.match?$("st-name"):$("st-match")).focus()}
async function saveStation(){try{await api("/ui/api/stations/save",{name:$("st-name").value,match:$("st-match").value,label:$("st-label").value,document:$("st-doc").value,
 override:$("st-over").checked,old_name:$("st-name").dataset.old});const pc=$("st-pc").value;if(pc)await api("/ui/api/pcs",{action:"assign",id:pc,value:$("st-name").value});sdlg.close();toast(T("Arbeitsplatz gespeichert")+": "+$("st-name").value);load()}catch(e){toast(e.message,false)}}
// ---- Statistik ----
let SV="printer";
document.addEventListener("click",e=>{const b=e.target.closest(".sv");if(!b)return;SV=b.dataset.v;
 document.querySelectorAll(".sv").forEach(x=>x.classList.toggle("pri",x===b));$("st-filter").style.display=SV==="client"?"":"none";renderStats()});
async function loadStats(){const sel=$("st-printer"),pr=sel.value||"",days=$("st-days").value;
 ST=await api("/ui/api/stats?days="+encodeURIComponent(days)+"&printer="+encodeURIComponent(pr));
 $("st-since").textContent=ST.since?"seit "+new Date(ST.since).toLocaleDateString("de-CH"):"";
 sel.innerHTML='<option value="">Alle Drucker</option>'+ST.printers.map(p=>`<option${p.name===pr?" selected":""}>${esc(p.name)}</option>`).join("");
 renderStats();renderTls()}
/* 2.0.9: Gesamt mit LinPrint, heute gegen gestern, Meter aus den Zebra-Zählern */
const fmtN=n=>(+n||0).toLocaleString("de-CH");
function cmpTxt(c){if(!c)return"";if(c.pct===null)return T("gestern: keine Drucke");return (c.pct>0?"+":"")+c.pct+" % "+T("zu gestern")+" ("+c.yesterday+")"}
function statsSum(){const e=$("st-sum");if(!e||!ST)return;const m=Object.values(ST.odometer||{}).reduce((a,o)=>a+(o.total_cm||0),0);
 e.innerHTML=`<div><span class="small">${esc(T("Heute"))}</span><b>${ST.compare.today}</b><span class="small">${esc(cmpTxt(ST.compare))}</span></div>
 <div><span class="small">${esc(T("Gesamt mit LinPrint"))}</span><b>${fmtN(ST.total)}</b><span class="small">${esc(T("Etiketten"))}${ST.since?" · "+esc(T("seit {0}").replace("{0}",new Date(ST.since).toLocaleDateString("de-CH"))):""}</span></div>
 ${m?`<div><span class="small">${esc(T("Gedruckt laut Zebra"))}</span><b>${fmtLen(m)}</b><span class="small">${esc(T("alle Zebra zusammen"))}</span></div>`:""}
 <div><span class="small">${esc(T("Arbeitsplätze/PCs"))}</span><b>${(ST.clients||[]).length}</b><span class="small">${esc(T("haben gedruckt"))}</span></div>`}
async function statsReset(){if(!await cfAsk("Statistik zurücksetzen",T("Alle Zählerstände von LinPrint (Etiketten, Seiten, Arbeitsplätze, Stosszeiten) werden gelöscht. Die Zähler im Zebra bleiben. Tipp: vorher exportieren."),"Zurücksetzen",true))return;
 act(()=>api("/ui/api/stats/reset",{confirm:"reset"}),T("Statistik zurückgesetzt")).then(loadStats)}
function renderStats(){if(!ST)return;statsSum();if(SV==="client")return renderClients();
 const rows=ST.printers.filter(p=>p.total||ST.odometer[p.name]);
 if(!rows.length){$("stats").innerHTML='<p class="empty">Noch keine Etiketten gedruckt.</p>';$("st-act").innerHTML="";return}
 const rowFn=(p,zebra)=>{const mx=Math.max(...p.series,1),o=ST.odometer[p.name];
  const sp=`<div class="spark" title="letzte 14 Tage">${p.series.map((v,i)=>`<i class="${v?"":"z"}" style="height:${v?Math.max(8,100*v/mx):4}%" title="${v}"></i>`).join("")}</div>`;
  let head=`<span class="small mute">${esc(T(zebra?"wird gelesen …":"–"))}</span>`;if(o){const km=(o.head_new_cm||0)/100000,w=ST.head_warn_km,pc=w?Math.min(100,100*km/w):0;
   head=`Druckkopf: <b>${fmtLen(o.head_new_cm)}</b><div class="small">seit Reinigung ${fmtLen(o.head_clean_cm)} · gesamt ${fmtLen(o.total_cm)}${o.labels!=null?" · "+o.labels+" Etiketten":""}</div>
   ${w?`<div class="meter" title="${km.toFixed(1)} von ${w} km"><div class="${pc>=100?"b":pc>=85?"w":""}" style="width:${pc}%"></div></div>`:""}
   <div class="acts" style="margin-top:4px"><button onclick='odo(${J(p.name)},"clean")'>Reinigung erfasst</button><button onclick='odo(${J(p.name)},"head")'>Neuer Druckkopf</button></div>`}
  const ends=ST.clients.filter(c=>c.printers[p.name]).length;
  return `<tr><td data-label="Drucker"><b>${esc(p.name)}</b> <span class="tag">${esc(T(p.unit==="pages"?"Seiten":"Etiketten"))}</span>${ends?`<div class="small"><a href="#" class="nw" onclick='return byPrinter(${J(p.name)})'>${ends} ${esc(T(ends===1?"Arbeitsplatz/PC":"Arbeitsplätze/PCs"))}&nbsp;→</a></div>`:""}</td><td class="num" data-label="Heute">${fmtN(p.today)}</td><td class="num" data-label="7 Tage">${fmtN(p.week)}</td><td class="num" data-label="30 Tage">${fmtN(p.month)}</td><td class="num" data-label="Gesamt"><b>${fmtN(p.total)}</b></td><td>${sp}</td>${zebra?`<td>${head}</td>`:""}</tr>`};
 /* Etiketten (mit Zebra-Zähler) und Büro-Drucker (Seiten) getrennt – Seiten haben keinen Druckkopf-Zähler */
 const rl=rows.filter(p=>p.unit!=="pages"),rp=rows.filter(p=>p.unit==="pages");
 $("stats").innerHTML=(rl.length?`<h4>${esc(T("Etikettendrucker"))}</h4>`+table(rl,p=>rowFn(p,true),["Drucker","Heute","7 Tage","30 Tage","Gesamt","Verlauf","Zähler (Zebra)"]):"")+
  (rp.length?`<h4 style="margin-top:16px">${esc(T("Büro-/Dokumentdrucker (Seiten)"))}</h4>`+table(rp,p=>rowFn(p,false),["Drucker","Heute","7 Tage","30 Tage","Gesamt","Verlauf"]):"");
 const h=(ST.activity||{}).hours||[],mx=Math.max(...h,1);
 $("st-act").innerHTML=h.some(v=>v)?`<h4 style="margin-top:14px">Stosszeiten (Etiketten pro Stunde, 30 Tage)</h4>
  <div class="hours">${h.map((v,i)=>`<i class="${v?"":"z"}" style="height:${v?Math.max(6,100*v/mx):3}%" title="${i}–${i+1} Uhr: ${v}"></i>`).join("")}</div>
  <div class="hlab">${h.map((v,i)=>`<span>${i%3===0?i:""}</span>`).join("")}</div>`:""}
function byPrinter(n){SV="client";document.querySelectorAll(".sv").forEach(x=>x.classList.toggle("pri",x.dataset.v==="client"));
 $("st-filter").style.display="";$("st-printer").value=n;loadStats().catch(e=>toast(e.message,false));return false}
function renderClients(){$("st-act").innerHTML="";const q=($("st-q").value||"").toLowerCase();
 const rows=ST.clients.filter(c=>!q||[c.station,c.host,c.ip,c.key,c.browser,c.user,c.origin].join(" ").toLowerCase().includes(q));
 if(!rows.length){$("stats").innerHTML='<p class="empty">Keine Drucke in diesem Zeitraum'+($("st-printer").value?" auf diesem Drucker":"")+'.</p>';return}
 const total=rows.reduce((a,c)=>a+c.labels_period,0)||1;
 const fmt=t=>t?new Date(t).toLocaleString("de-CH",{dateStyle:"short",timeStyle:"short"}):"–";
 const isSt=c=>c.key==="(status)",stIp=c=>String(c.user||"").replace(/^status:/,"");   /* 2.1.3: Testdrucke von der Statusseite sind kein PC */
 $("stats").innerHTML=`<p class="hint" style="margin-bottom:8px">${rows.length} Endpunkte · ${total} Etiketten im gewählten Zeitraum. Name aus dem DNS (Reverse-Lookup); Benutzer nur, wenn das druckende Programm ihn mitschickt (Parameter <code>user</code>).</p>`+
 `<div class="cc">${rows.map(c=>{const st=isSt(c),pc=100*c.labels_period/total,who=st?T("Statusseite"):c.station||(c.host?c.host.split(".")[0]:"")||c.ip||c.key,
  sub=st?T("Testdrucke ohne Anmeldung"):[who===c.ip||who===c.key?"":c.ip,c.host&&c.host!==who?c.host:""].filter(Boolean).join(" · "),r=(l,v)=>v?`<span>${esc(T(l))}</span><div title="${esc(v)}">${esc(v)}</div>`:"";
  return `<div class="ck"><div class="h"><div class="ico">${ic(st?"pulse":"desk")}</div><div class="t"><b title="${esc(who)}">${esc(who)}</b><div class="s">${esc([sub,st||c.station?"":T("nicht zugeordnet")].filter(Boolean).join(" · "))}</div></div>${c.ip&&!c.station?`<button onclick='openStation({match:${J(c.ip)}})'>${esc(T("Zuordnen…"))}</button>`:""}</div>
   <div class="k"><div><span>${esc(T("Etiketten"))}</span><b>${fmtN(c.labels_period)}</b></div><div><span>${esc(T("Aufträge"))}</span><b>${fmtN(c.jobs_period)}</b></div><div><span>${esc(T("Zuletzt"))}</span><b>${esc(fmt(c.last))}</b></div></div>
   <div class="meter" title="${pc.toFixed(0)} %"><div style="width:${pc}%"></div></div>
   <div class="r"><span>${esc(T("Drucker"))}</span><div>${Object.entries(c.printers).sort((a,b)=>b[1]-a[1]).map(([n,v])=>`<div class="pr"><span title="${esc(n)}">${esc(n)}</span><b>${fmtN(v)}</b></div>`).join("")}</div>${st?r("Von",stIp(c)):r("Browser",c.browser)+r("Portal",c.origin)+r("Benutzer",c.user)}</div></div>`}).join("")}</div>`+
 table(rows,c=>{const st=isSt(c),pc=100*c.labels_period/total,who=st?T("Statusseite"):c.station||(c.host?c.host.split(".")[0]:"")||c.key;
  const prn=Object.entries(c.printers).sort((a,b)=>b[1]-a[1]).map(([n,v])=>`<span class="badge lab">${esc(n)} ${v}</span>`).join("");
  return `<tr><td data-label="Arbeitsplatz / PC"><b>${esc(who)}</b>${st?`<div class="small">${esc(T("Testdrucke ohne Anmeldung"))}</div>`:c.station?"":`<div class="small">nicht zugeordnet</div>`}</td>
   <td data-label="IP / DNS-Name"><code>${esc(st?stIp(c)||"–":c.ip||c.key)}</code><div class="small">${esc(c.host||"")}</div></td>
   <td data-label="Browser / Programm">${esc(c.browser||"–")}<div class="small">${esc(c.origin||"")}</div></td>
   <td data-label="Benutzer">${esc(st?"–":c.user||"–")}</td><td data-label="Drucker"><div class="chips">${prn}</div></td>
   <td class="num" data-label="Etiketten"><b>${c.labels_period}</b><div class="meter" title="${pc.toFixed(0)} %"><div style="width:${pc}%"></div></div></td>
   <td class="num" data-label="Aufträge">${c.jobs_period}</td><td class="small" data-label="Zuletzt">${fmt(c.last)}</td>
   <td class="act">${c.ip&&!c.station?`<button onclick='openStation({match:${J(c.ip)}})'>Zuordnen…</button>`:""}</td></tr>`},
  ["Arbeitsplatz / PC","IP / DNS-Name","Browser / Programm","Benutzer","Drucker","Etiketten","Aufträge","Zuletzt"])}
function renderTls(){const t=ST.tls||[];const lab={trusted:'<span class="st ok">${ic("check")} vertraut</span>',accepted_after_warning:'<span class="st warn">! Warnung weggeklickt</span>',rejected:'<span class="st error">${ic("x")} abgelehnt</span>'};
 $("tls").innerHTML=t.length?table(t,c=>`<tr><td data-label="PC"><b>${esc(c.station||(c.host||"").split(".")[0]||c.ip)}</b><div class="small">${esc(c.ip)}</div></td>
  <td data-label="Browser">${esc(c.browser||"–")}</td><td data-label="Status">${lab[c.state]||""}${c.reason?`<div class="small">${esc(c.reason)}</div>`:""}</td>
  <td class="small" data-label="Zuletzt">${esc((c.ok||c.fail||"").replace("T"," "))}</td></tr>`,["PC","Browser","Status","Zuletzt"]):'<p class="empty">Noch keine HTTPS-Verbindungen von anderen PCs seit dem Start des Dienstes.</p>'}
// ---- Navigation (links, aufklappbare Gruppen) ----
/* Navigation 2.0.3: sechs Kategorien wie in Enterprise-Anwendungen, mit Symbolen */
/* 2.0.5: Menü links = flache Liste (wie Claude), zusammengelegte Bereiche als Reiter auf der Seite.
   [Name, [[Karte, Reiter, Symbol]…], Symbol, Gruppe (Handy-Leiste unten), versteckt] */
const NAV=[["Übersicht",[["ov-card","Übersicht","home"],["top-grid","Dienst & Standarddrucker","sliders"]],"home",0],
 ["Drucker",[["raw-card","Etikettendrucker","tag"],["sys-card","Büro-Drucker (CUPS)","printer"],["search-card","Drucker suchen","search"]],"printer",1],
 ["Aufträge",[["jobs-card","Letzte Drucke","list"]],"queue",0],
 ["Arbeitsplätze",[["st-card","Arbeitsplätze","desk"],["pc-card","PCs","pc"]],"desk",2],
 ["Statistik",[["stats-card","Statistik","chart"]],"chart",2],
 ["Praxis",[["px-card","Stammdaten","bld"]],"bld",3],
 ["Statusseite",[["spg-card","Einstellungen","status"],["spv-card","Vorschau","eye"]],"status",3],
 ["Support",[["tk-card","Ticket","ticket"],["sup-card","Betreut von","bld"]],"ticket",3],
 ["Funktionen",[["fx-card","Funktionen","sliders"]],"sliders",4],
 ["Sicherheit",[["sec-card","Sicherheit","lock"],["usr-card","Benutzerkonten","user"]],"lock",4],
 ["E-Mail & Meldungen",[["mail-card","E-Mail-Versand","mail"],["al-card","Benachrichtigungen","bell"]],"mail",4],   /* 2.0.7 (Punkt 61) */
 ["Netzwerk",[["net-card","Netzwerk","net"]],"net",4],
 ["Update",[["upd-card","Update","refresh"]],"refresh",5],
 ["Sicherung",[["bk-card","Sicherung","archive"]],"archive",5],
 ["Zertifikate",[["tls-card","HTTPS-Zertifikat","cert2"],["ca-card","Eigene CA","cert2"]],"cert2",5],
 ["Diagnose & Logs",[["doc-card","Diagnose","pulse"],["audit-card","Logs","doc"],["log-card","Systemlog","doc"]],"pulse",5],
 ["Über LinPrint",[["info-card","Über LinPrint","info"]],"info",5,1],
 ["Debugging",[["dbgn-card","Notizen","doc"],["dbgl-card","Logs","pulse"],["dbgc-card","Mitschnitt","eye"],["dbgt-card","Werkzeuge","sliders"]],"bug",6,"dbg"]];
const navHid=i=>NAV[i][4]===1||(NAV[i][4]==="dbg"&&!(S&&S.debug));
const NAV_SEP=[3,5,8,12,17];
const NAV_HELP=["Alle Drucker auf einen Blick · Dienst, Autostart, Standarddrucker","Etikettendrucker · Büro-Drucker (CUPS) · Drucker suchen",
 "Letzte Drucke · erneut drucken · Vorschau · wartende Aufträge oben","Arbeitsplätze (welcher PC druckt wohin) · PCs mit MAC und Rechnername","Heute und zu gestern · pro Drucker und Arbeitsplatz · Zebra-Zähler · Export",
 "Stammdaten der Praxis","Statusseite ohne Login · Hinweis · Logo · Vorschau","Support-Ticket · Ticket-Empfänger · Betreut von · Fernwartung","Funktionen ein/aus · Wartung (Update & Neustart) · NinjaOne · Action1 · Checkmk · Uptime Kuma","Sicherheits-Check · Login · Benutzer · Konsole · gehärteter Modus",
 "SMTP-Server · Test-E-Mail · Benachrichtigungen (E-Mail, Webhook)","IP-Adresse · Ports · Firewall","Update · Versionswahl · Rollback","Sicherung herunterladen · wiederherstellen",
 "HTTPS-Zertifikat · Eigene CA · auf PCs verteilen","Diagnose · Logs · Systemlog","Version · Gerät · Lizenz · Dokumente · Betreut von",
 "Notizen · Logs senden · Mitschnitt · Werkzeuge (nur im Debugging-Modus)"];
const GRP=[["Übersicht","home"],["Drucker","printer"],["Arbeitsplätze","desk"],["Praxis","bld"],["Einstellungen","sliders"],["System","server"],["Debugging","bug"]];
Object.assign(IC,{bug:'<path d="M8 9a4 4 0 018 0v5a4 4 0 01-8 0z"/><path d="M12 9v9M4 13h4M16 13h4M5 7l3 2M19 7l-3 2M5 19l3-2M19 19l-3-2M10 5l-1-2M14 5l1-2"/>',cert2:'<path d="M13 20H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v6"/><path d="M8 7h6"/><path d="M8 11h4"/><circle cx="17" cy="15.5" r="3"/><path d="M15.3 18.2L14.5 22l2.5-1.4 2.5 1.4-.8-3.8"/>',
 archive:'<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9"/><path d="M10 13h4"/>',
 mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
 server:'<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>'});
const MOB=()=>matchMedia("(max-width:899px)").matches;
/* Bereiche zusammenlegen (Sicherheit + Check, Zertifikate + Verteilen, Logs + Systemlog), „Etikett prüfen“ entfällt */
function layoutInit(){const sub=(id,into,first)=>{const a=$(id),b=$(into);if(!a||!b)return;a.classList.add("sub-card");a.classList.remove("adv");
  first?b.insertBefore(a,b.querySelector(":scope>h2")?b.querySelector(":scope>h2").nextSibling:b.firstChild):b.appendChild(a)};
 sub("sc-card","sec-card",true);
  sub("maint-card","fx-card",false);   /* 2.0.7: Wartung unter Funktionen */
  sub("rmm-card","fx-card",false);   /* 2.0.4: Überwachung (RMM) unter Funktionen zusammengeführt */
 const pv=$("pv-card");if(pv)pv.style.display="none";
}
layoutInit();
/* Menü links: Suche oben, flache Liste mit Trennlinien, unten Version und Einklappen (Zustand im Browser) */
function navInit(){const sd=$("side");
 let h=`<button type="button" class="srch" id="nav-srch">${ic("search")}<span class="t">${esc(T("Suchen"))}</span><kbd>Strg+K</kbd></button>`;
 NAV.forEach(([l,,icn,,hid],i)=>{if(hid===1)return;const dc=hid==="dbg"?' dbgnav':'';if(NAV_SEP.includes(i))h+=`<div class="sep${dc}" role="separator"></div>`;
  h+=`<a href="#g${i}" data-g="${i}" class="${dc.trim()}" aria-label="${esc(T(l))}">${ic(icn)}<span class="t">${esc(T(l))}</span>${hid==="dbg"?`<span class="tg">${esc(T("Test"))}</span>`:""}<span class="nb" id="nb-${i}"></span></a>`});
 sd.innerHTML=h+`<div class="nft"><div class="nvw"><a id="nav-ver" href="#info-card"></a><span id="nav-copy"></span></div><button type="button" id="nav-col"></button></div>`;
 sd.addEventListener("click",e=>{const a=e.target.closest("a[data-g]");if(a){e.preventDefault();navTip();pgShow("g"+a.dataset.g,true);return}
  if(e.target.closest("#nav-ver")){e.preventDefault();pgShow("info-card",true);return}
  if(e.target.closest("#nav-col")){navRail(!document.body.classList.contains("rail"));return}
  if(e.target.closest("#nav-srch"))palOpen()});
 sd.addEventListener("mouseover",e=>{if(!matchMedia("(hover:hover)").matches)return;const t=e.target.closest("a[data-g],#nav-ver,#nav-col,#nav-srch");if(t!==NAV_TIP.el){clearTimeout(NAV_TIP.t);navTip();if(t)NAV_TIP.t=setTimeout(()=>navTip(t),350);NAV_TIP.el=t}});
 sd.addEventListener("mouseleave",()=>{clearTimeout(NAV_TIP.t);NAV_TIP.el=null;navTip()});
 /* 2.0.5: mit der Tastatur bedienbar – ↑/↓ nächster Eintrag, Pos1/Ende erster/letzter, Enter öffnet (scrollt mit) */
 sd.addEventListener("keydown",e=>{if(!["ArrowDown","ArrowUp","Home","End"].includes(e.key)||e.altKey||e.ctrlKey||e.metaKey)return;
  const L=[...sd.querySelectorAll("#nav-srch,a[data-g],#nav-ver,#nav-col")].filter(x=>x.offsetParent);let i=L.indexOf(document.activeElement);if(i<0)return;
  e.preventDefault();i=e.key==="Home"?0:e.key==="End"?L.length-1:Math.max(0,Math.min(L.length-1,i+(e.key==="ArrowDown"?1:-1)));
  L[i].focus();L[i].scrollIntoView({block:"nearest"})});
 let r=false;try{r=localStorage.getItem("lp-rail")==="1"}catch(e){}navRail(r,true)}
const NAV_KEY=[0,1,3,5,6,10];   /* Alt+1…6 → Bereich (wie die Leiste unten auf dem Handy) */
let NAV_TIP={el:null,t:0};
function navTip(t){let b=$("nav-tip");if(!t){if(b)b.hidden=true;return}
 if(!b){b=document.createElement("div");b.id="nav-tip";b.setAttribute("role","tooltip");document.body.appendChild(b)}
 let html="";if(t.dataset.g!=null){const g=+t.dataset.g,nb=$("nb-"+g),k=NAV_KEY.indexOf(g);
  const help=T(NAV_HELP[g]||"").split(" · ").filter(x=>!(navOff("sys-card")&&/CUPS|Windows/.test(x))).join(" · ");
  html=`<b>${esc(T(NAV[g][0]))}</b>${nb&&nb.title?`<span class="r ${nb.classList.contains("bad")?"bad":"warn"}">● ${esc(nb.title)}</span>`:""}<span>${esc(help)}</span>${k>=0?`<span class="k">Alt+${k+1}</span>`:""}`}
 else if(t.id==="nav-srch")html=`<b>${esc(T("Suchen"))}</b><span>${esc(T("Menü, Einstellungen, Drucker, PCs und Befehle"))}</span><span class="k">Strg+K · /</span>`;
 else if(t.id==="nav-ver")html=`<b>${esc(T("Über LinPrint"))}</b><span>${esc(T(NAV_HELP[navIdx("info-card")]||""))}</span>`;
 else html=`<b>${esc(T(document.body.classList.contains("rail")?"Menü ausklappen":"Menü einklappen"))}</b><span class="k">[</span>`;
 b.innerHTML=html;b.hidden=false;const r=t.getBoundingClientRect();b.style.left=(r.right+10)+"px";b.style.top=Math.max(8,Math.min(r.top-4,innerHeight-b.offsetHeight-8))+"px"}
function navRail(on,quiet){navTip();NAV_TIP.el=null;document.body.classList.toggle("rail",!!on);if(!quiet)try{localStorage.setItem("lp-rail",on?"1":"0")}catch(e){}
 const c=$("nav-col");if(c){c.textContent=on?"»":"«";c.setAttribute("aria-label",T(on?"Menü ausklappen":"Menü einklappen"))}navVer()}
function navVer(){const v=$("nav-ver");if(v&&S){const r=document.body.classList.contains("rail");v.textContent=r?S.version:T("Version")+" "+S.version;
 const c=$("nav-copy");if(c){c.textContent=S.copyright||"";}v.title=r?(S.copyright||""):"";}const u=$("u-copy");if(u&&S)u.textContent="LinPrint "+S.version+" · "+(S.copyright||"")}
navInit();
function navFit(){}
/* Hauptseite in Kategorien (auf-/zuklappbar, Zustand pro Browser gespeichert) */
const CAT_DEFAULT_OPEN=[0,1];
function catState(){try{const v=JSON.parse(localStorage.getItem("lp-cat")||"null");if(Array.isArray(v))return v}catch(e){}return CAT_DEFAULT_OPEN}
function catSave(){const open=[...document.querySelectorAll("main .cat")].filter(c=>!c.classList.contains("closed")).map(c=>+c.dataset.g);
 try{localStorage.setItem("lp-cat",JSON.stringify(open))}catch(e){}}
function catInit(){const main=document.querySelector("main"),open=catState();
 /* 2.0.5: Karten aus gemeinsamen Rastern lösen (z.B. Sicherheit + Benachrichtigungen, Update + Sicherung) – jede Seite hat ihre eigene Karte */
 NAV.forEach(([,items])=>items.forEach(([id])=>{const el=$(id),w=el&&el.parentElement;
  if(w&&w!==main&&w.classList.contains("grid2")&&w.parentElement===main){main.insertBefore(el,w);if(!w.children.length)w.remove()}}));
 const bar=document.createElement("div");bar.className="cat-bar adv";
 bar.innerHTML=`<button onclick="catAll(true)">${esc(T("Alle aufklappen"))}</button><button onclick="catAll(false)">${esc(T("Alle zuklappen"))}</button>`;
 main.appendChild(bar);
 NAV.forEach(([g,items],i)=>{const tops=[];
  items.forEach(([id])=>{let el=$(id);if(!el||id==="q-card")return;while(el.parentElement&&el.parentElement!==main)el=el.parentElement;if(!tops.includes(el))tops.push(el)});
  if(!tops.length)return;
  const c=document.createElement("section");c.className="cat adv"+(open.includes(i)?"":" closed");c.dataset.g=i;
  c.innerHTML=`<button class="cat-h" aria-expanded="${open.includes(i)}"><svg class="ic chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg><span class="cat-t">${esc(T(g))}</span><span class="cat-i" id="cat-i-${i}"></span><span class="cat-n">${items.map(x=>esc(T(x[1]))).join(" · ")}</span></button><div class="cat-b"></div>`;
  tops.forEach(t=>c.querySelector(".cat-b").appendChild(t));main.appendChild(c)});
 main.addEventListener("click",e=>{const h=e.target.closest(".cat-h");if(!h)return;const c=h.parentElement;
  c.classList.toggle("closed");h.setAttribute("aria-expanded",!c.classList.contains("closed"));catSave();
  if(!c.classList.contains("closed")&&c.dataset.g==="5"&&typeof loadDoctor==="function")loadDoctor().catch(()=>{})})}
function catAll(o){document.querySelectorAll("main .cat").forEach(c=>{c.classList.toggle("closed",!o);c.querySelector(".cat-h").setAttribute("aria-expanded",o)});catSave()}
function catOpenFor(el){const c=el.closest&&el.closest(".cat");if(c&&c.classList.contains("closed")){c.classList.remove("closed");c.querySelector(".cat-h").setAttribute("aria-expanded","true");catSave()}}
function catInfo(){}
catInit();
async function odo(n,w){const txt=w==="head"?"Druckkopf-Zähler auf 0 setzen? (nur nach dem Einbau eines neuen Druckkopfs)":"Zähler „seit Reinigung“ auf 0 setzen?";
 if(!await cfAsk("Zähler zurücksetzen",txt,"Auf 0 setzen",true))return;try{await api("/ui/api/odometer",{name:n,reset:w});toast("Zähler zurückgesetzt");loadStats()}catch(e){toast(e.message,false)}}
// ---- Sicherung ----
async function backup(){try{const r=await api("/ui/api/backup",{password:$("bk-pw").value});const bin=Uint8Array.from(atob(r.data),c=>c.charCodeAt(0));
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([bin],{type:"application/octet-stream"}));a.download=r.name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 toast("Sicherung heruntergeladen"+($("bk-pw").value?" (verschlüsselt)":" – enthält Passwort-Hash und HTTPS-Schlüssel, sicher aufbewahren"))}catch(e){toast(e.message,false)}}
async function restore(){const f=$("rs-file").files[0];if(!f)return toast("Bitte eine Sicherungsdatei wählen",false);
 if(!await cfAsk("Sicherung wiederherstellen","Alle aktuellen Einstellungen, Drucker und Arbeitsplätze werden durch die Sicherung ersetzt.","Wiederherstellen",true))return;
 const buf=new Uint8Array(await f.arrayBuffer());let s="";for(let i=0;i<buf.length;i+=32768)s+=String.fromCharCode.apply(null,buf.subarray(i,i+32768));
 try{const r=await api("/ui/api/restore",{data:btoa(s),password:$("rs-pw").value});
  toast(`Wiederhergestellt: ${r.restored.length} Dateien vom ${(r.manifest.created||"").replace("T"," ")}`+(r.restart?" – Dienst startet neu…":""));
  setTimeout(()=>location.reload(),r.restart?6000:1500)}catch(e){toast(e.message,false)}}
// ---- Update ----
let UPD=null;
async function renderUpdate(check){const e=$("upd");if(check)e.innerHTML='<p class="empty">prüfe GitHub…</p>';
 const u=await api("/ui/api/update"+(check?"?check=1":"")).catch(x=>({error:x.message}));UPD=u;
 if(!u.repo){e.innerHTML=`<p class="hint">Updates sind aus. Auf dem Gerät einmalig das GitHub-Repository eintragen:<br><code>sudo linprint config set update.repo LinPrint/LinPrint</code></p>`;return u}
 e.innerHTML=`<div class="kv"><span>Installiert</span><span>${esc(u.current)}</span><span>Neueste</span><span>${esc(u.latest||"–")}</span>
  <span>Repository</span><span><code>${esc(u.repo)}</code></span><span>Geprüft</span><span>${esc((u.checked||"noch nie").replace("T"," "))}</span>
  <span>Kanal</span><span class="btns"><button class="${(S.update_channel||"stable")==="stable"?"pri":""}" onclick="${(S.update_channel||"stable")==="stable"?"":"setChannel('stable')"}">Stabil</button><button class="${S.update_channel==="test"?"pri":""}" onclick="${S.update_channel==="test"?"":"setChannel('test')"}">Test</button>
   ${u.prerelease?` <span class="tag">Vorabversion</span>`:""}</span></div>
  ${u.error?`<div class="alert bad" style="margin-top:10px">${esc(u.error)}</div>`:""}${u.info?`<div class="alert ${u.switch_test?"":"ok"}" style="margin-top:10px">${esc(T(u.info))}${u.switch_test?`<div class="btns" style="margin-top:8px"><button class="pri" onclick="setChannel('test')">${esc(T("Zum Kanal „Test“ wechseln"))}</button></div>`:""}</div>`:""}${updMsi(u)}
  ${u.available?`<div class="alert" style="margin-top:10px">Version ${esc(u.latest)} ist verfügbar.</div>${u.notes?`<h4>Änderungen</h4><div class="notes">${mdLite(u.notes)}</div>`:""}
   <div style="margin-top:10px"><button class="pri" id="upd-btn" onclick="doUpdate()">Jetzt aktualisieren</button></div>`:(u.latest&&!u.error&&!u.info?`<div class="alert ok" style="margin-top:10px">LinPrint ist aktuell.</div>`:"")}
  ${updCurrent(u)}
  <div class="vpick" id="vpick"><h4>Bestimmte Version installieren</h4>
   <p class="hint">Zum Beispiel zuerst auf eine Zwischenversion statt direkt auf die neueste – oder zurück auf eine ältere Version.</p>
   <div class="btns"><button onclick="loadVersions()" id="v-load">Verfügbare Versionen anzeigen</button></div><div id="v-list"></div></div>${updHist(u)}`;return u}
/* 2.1.1 (Punkt 7): „Was ist neu“ auch für die installierte Version – nicht nur, wenn ein Update ansteht */
/* 2.1.5 (Punkt 31): Windows – Dienst-Starter, Tray und Hilfsprogramme kommen nur mit der .msi */
function updMsi(u){return u.msi?`<div class="alert warn" style="margin-top:10px"><b>${esc(T("Neue .msi empfohlen"))}</b><br>${esc(T("LinPrint {0} läuft, die Hilfsprogramme stammen aber noch aus Version {1}. Die neue .msi einfach darüber installieren – Einstellungen bleiben erhalten.").replace("{0}",u.current).replace("{1}",u.msi.installed))}
 <div class="btns" style="margin-top:8px"><a class="btn" href="${esc(u.msi.url)}" target="_blank" rel="noopener">${ic("download")} ${esc(T("Zum Download auf GitHub"))}</a></div></div>`:""}
function updCurrent(u){const w=u.current_whats_new||[];if(!w.length&&!u.current_notes)return"";
 return `<details class="upd-cur" style="margin-top:12px"${u.available?"":" open"}><summary><b>${esc(T("Was ist neu in {0}").replace("{0}",u.current))}</b> <span class="small">(${esc(T("installiert"))})</span></summary>
  ${w.length?`<ul>${w.map(x=>`<li>${esc(T(x))}</li>`).join("")}</ul>`:""}
  ${u.current_notes?`<div class="notes">${mdLite(u.current_notes)}</div>`:(u.current_url?`<p class="small"><a href="${esc(u.current_url)}" target="_blank" rel="noopener">${esc(T("Alle Änderungen auf GitHub"))} ↗</a></p>`:"")}</details>`}
function updHist(u){const h=u.history||[],b=u.backups||[];if(!h.length&&!b.length)return"";
 const sy={ok:'<span class="st ok">✓</span>',rollback:'<span class="st warn">↺</span>',failed:'<span class="st bad">✗</span>'};
 const via={web:"über Weboberfläche",shell:"über Shell",deb:"über Debian-Paket",rollback:"Rollback","auto-rollback":"automatisches Rollback"};
 return `<details class="uh"><summary>${esc(T("Update-Verlauf"))} (${h.length})</summary><div class="tw uhs"><table>${h.map(x=>`<tr><td style="width:24px">${sy[x.result]||"·"}</td><td class="small">${esc((x.t||"").replace("T"," "))}</td>
  <td><b>${esc(x.from)} → ${esc(x.to)}</b></td><td class="small">${esc(T(via[x.via]||x.via))}${x.user?" · "+esc(x.user):""}${x.note?"<br>"+esc(x.note):""}</td></tr>`).join("")}</table></div>
  ${b.length?`<h4>${esc(T("Sicherungen vor Updates"))} (${b.length})</h4><p class="hint uhs">${b.map(x=>esc(x.name)+" · "+Math.round(x.size/1024)+" KB").join("<br>")}<br>${esc(T("Zurückspielen in der Shell:"))} <code>sudo linprint backup restore /opt/linprint/backups/…</code></p>`:""}</details>`}
async function loadVersions(){const box=$("v-list");box.innerHTML='<p class="empty">frage GitHub…</p>';
 let r;try{r=await api("/ui/api/update/releases")}catch(e){box.innerHTML=`<div class="alert bad">${esc(e.message)}</div>`;return}
 if(!r.releases.length){box.innerHTML='<p class="hint">Auf GitHub ist noch keine Version veröffentlicht.</p>';return}
 const cmp=(a,b)=>{const x=a.split(".").map(Number),y=b.split(".").map(Number);for(let i=0;i<3;i++){if((x[i]||0)!==(y[i]||0))return (x[i]||0)-(y[i]||0)}return 0};
 VREL=r.releases;if(!r.releases.some(v=>cmp(v.tag,r.current)!==0)){box.innerHTML=`<p class="hint">${esc(T("Es gibt in diesem Kanal keine andere Version als die installierte."))}</p>`;return}   /* 2.1.5 */
 $("v-load").style.display="none";
 box.innerHTML=`<label>Version<select id="v-sel" onchange="showVer()">${r.releases.map(v=>{const c=cmp(v.tag,r.current);
  return `<option value="${esc(v.tag)}"${c===0?" disabled":""}>${esc(v.tag)} · ${esc(v.date)} · ${c===0?"installiert":c>0?"neuer":"älter (Downgrade)"}${v.prerelease?" · Vorabversion":""}</option>`}).join("")}</select></label>
  <p class="small" style="color:var(--mute)">${esc(T(r.channel==="test"?"Test-Kanal: alle Versionen, auch Vorabversionen.":"Stabiler Kanal: nur stabile Versionen. Vorabversionen im Test-Kanal."))}</p>
  <div id="v-info"></div><div class="btns" style="margin-top:10px"><button class="pri" id="v-btn" onclick="installVer()">Diese Version installieren</button></div>`;
 const first=r.releases.find(v=>cmp(v.tag,r.current)!==0);if(first)$("v-sel").value=first.tag;showVer()}
let VREL=[];
/* Release-Notizen: nur **fett**, `code` und Listen – alles andere bleibt Text */
function mdLite(t){return String(t||"").split(/\r?\n/).map(l=>{let h=esc(l).replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/`([^`]+)`/g,"<code>$1</code>");
 if(/^\s*[-*] /.test(l))h="• "+h.replace(/^\s*[-*] /,"");if(/^#+ /.test(l))h="<b>"+h.replace(/^#+ /,"")+"</b>";return h}).join("<br>")}
function showVer(){const v=VREL.find(x=>x.tag===$("v-sel").value);if(!v)return;const down=S&&v.tag.split(".").map(Number).join(".")&&((a,b)=>{const x=a.split(".").map(Number),y=b.split(".").map(Number);for(let i=0;i<3;i++){if((x[i]||0)!==(y[i]||0))return (x[i]||0)<(y[i]||0)}return false})(v.tag,S.version);
 $("v-info").innerHTML=(down?`<div class="alert warn" style="margin-top:10px"><b>Downgrade auf ${esc(v.tag)}:</b> Funktionen der neueren Version fallen weg. Einstellungen, Drucker und Statistik bleiben erhalten; Einstellungen, die nur die neuere Version kennt, werden ignoriert.</div>`:"")
  +(v.notes?`<h4>Änderungen in ${esc(v.tag)}</h4><div class="notes">${mdLite(v.notes)}</div>`:"")}
function installVer(){const v=$("v-sel").value;if(v)doUpdate(v)}
const checkUpdate=()=>renderUpdate(true).then(load);
function openUpdate(){if(document.body.classList.contains("simple"))return updCheckDlg();pgShow("upd-card",true);renderUpdate(false)}
/* 2.0.5: Update-Prüfung als Fenster – zeigt sofort „aktuell“, „Update verfügbar“ oder den Grund, warum nicht geprüft werden konnte */
async function updCheckDlg(){const ch=T((S.update_channel||"stable")==="test"?"Test":"Stabil");
 const d=cfOpen(`<h3>${esc(T("Updates"))}</h3><div class="bd" id="ucd"><p class="empty">${esc(T("prüfe GitHub…"))}</p></div><div class="ft" id="ucd-ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button></div>`);
 const u=await api("/ui/api/update?check=1").catch(x=>({error:x.message}));UPD=u;if(!d.open)return;
 const when=u.checked?String(u.checked).replace("T"," ").slice(0,16):"";let h;
 if(!u.repo)h=`<div class="alert warn">${esc(T("Updates sind aus – kein GitHub-Repository eingetragen."))}</div>`;
 else if(u.error&&!u.latest)h=`<div class="alert bad">${esc(T("Update-Prüfung nicht möglich"))}: ${esc(u.error)}</div><p class="small">${esc(T("Internetverbindung des Geräts prüfen und später erneut versuchen."))}</p>`;
 else if(u.available){h=`<div class="alert warn"><b>${esc(T("Update {0} verfügbar").replace("{0}",u.latest))}</b> · ${esc(T("installiert"))}: ${esc(u.current)}</div>`+
  (u.notes?`<pre class="small" style="white-space:pre-wrap;max-height:200px;overflow:auto;margin:10px 0 0">${esc(String(u.notes).slice(0,900))}</pre>`:"");
  $("ucd-ft").insertAdjacentHTML("beforeend",`<button class="pri" onclick="$('cf-dlg').close();doUpdate()">${esc(T("Installieren …"))}</button>`)}
 else if(u.switch_test)h=`<div class="alert">${esc(T(u.info))}<div class="btns" style="margin-top:8px"><button class="pri" onclick="setChannel('test').then(updCheckDlg)">${esc(T("Zum Kanal „Test“ wechseln"))}</button></div></div>`;
 else h=`<div class="alert ok"><b>${esc(T("LinPrint {0} ist aktuell").replace("{0}",u.current))}</b></div>`;
 h+=updMsi(u);
 $("ucd").innerHTML=h+`<p class="small" style="margin-top:10px">${esc(T("Kanal"))}: ${esc(ch)}${when?" · "+esc(T("geprüft"))+" "+esc(when):""}</p>`}
/* 2.0.5: Fortschritt langer Vorgänge im eigenen Fenster – schliessbar, läuft weiter; oben eine Pille zum Wiederöffnen */
function progDlg(title){let d=$("prog-dlg");if(!d){d=document.createElement("dialog");d.id="prog-dlg";d.className="cf";document.body.appendChild(d)}
 d.innerHTML=`<h3>${esc(title)}</h3><div class="bd" id="prog-bd"></div><div class="ft"><span class="small" style="flex:1">${esc(T("Schliessen ist möglich – der Vorgang läuft im Hintergrund weiter."))}</span><button class="focus" onclick="$('prog-dlg').close()">${esc(T("Schliessen"))}</button></div>`;
 if(!d.open)d.showModal();return $("prog-bd")}
/* ---- 2.0.8 (Punkt 82): Zwei-Faktor-Anmeldung ---- */
const tfaCodesHTML=c=>`<div class="tfacodes">${c.map(x=>`<span>${esc(x)}</span>`).join("")}</div>
 <div class="btns"><button onclick='copyTxt(${J(c.join("\n"))},this)'>${esc(T("Kopieren"))}</button><button onclick='tfaDl(${J(c)})'>${esc(T("Herunterladen"))}</button><button onclick='tfaPrint(${J(c)})'>${esc(T("Drucken"))}</button></div>
 <div class="alert warn" style="margin-top:8px">${esc(T("Jetzt sicher aufbewahren – jeder Code gilt einmal. Sie werden nicht mehr angezeigt."))}</div>`;
function tfaDl(c){const b=new Blob([`LinPrint – Notfallcodes (${S.tfa.user}@${S.hostname||""})\n${new Date().toLocaleString()}\n\n`+c.join("\n")+"\n"],{type:"text/plain"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="LinPrint-Notfallcodes.txt";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function tfaPrint(c){const w=window.open("","_blank");if(!w)return toast(T("Popup blockiert"),false);w.document.write(`<pre style="font:16px monospace">LinPrint – ${esc(T("Notfallcodes"))}\n${esc(S.tfa.user)}\n\n${c.map(esc).join("\n")}</pre>`);w.document.close();w.print()}
async function tfaDlg(force){let st;try{st=await api("/ui/api/2fa");S.tfa=st}catch(e){return toast(e.message,false)}
 if(!st.enabled){let s;try{s=await api("/ui/api/2fa/setup",{})}catch(e){return toast(e.message,false)}
  const d=cfOpen(`<h3>${esc(T("Zwei-Faktor-Anmeldung einrichten"))}</h3><div class="bd">
   ${force?`<div class="alert warn" style="margin-top:0">${esc(T("2FA ist Pflicht – bitte jetzt einrichten, danach geht es weiter."))}</div>`:""}
   <p style="margin-top:0">${esc(T("1. Authenticator-App öffnen (z.B. Microsoft Authenticator, Google Authenticator, Bitwarden) und den QR-Code scannen."))}</p>
   <div class="tfaqr"><div class="qr">${s.qr}</div><div><div class="small">${esc(T("Oder Schlüssel eingeben:"))}</div><div class="tfasec">${esc(s.secret)}</div>
    <button class="small" style="margin-top:6px" onclick='copyTxt(${J(s.secret.replace(/ /g,""))},this)'>${esc(T("Kopieren"))}</button></div></div>
   <p class="tfastep">${esc(T("2. Den angezeigten 6-stelligen Code eingeben:"))}</p><input id="tfa-c" class="tfac focus" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="123456">
   <div id="tfa-e" class="ferr"></div></div>
   <div class="ft">${force?"":`<button onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button>`}<button class="pri" id="tfa-ok">${esc(T("Bestätigen"))}</button></div>`);
  if(force)d.oncancel=e=>e.preventDefault();
  const go=async()=>{const c=$("tfa-c").value.replace(/\D/g,"");if(c.length!==6){$("tfa-e").textContent=T("6 Ziffern eingeben");return}
   try{const r=await api("/ui/api/2fa/enable",{code:c});S.tfa=await api("/ui/api/2fa");tfaMark();
    cfOpen(`<h3>${esc(T("2FA ist aktiv"))} ✓</h3><div class="bd"><p style="margin-top:0">${esc(T("Notfallcodes – falls das Handy verloren geht:"))}</p>${tfaCodesHTML(r.codes)}</div>
     <div class="ft"><button class="pri" onclick="$('cf-dlg').close()">${esc(T("Gespeichert – fertig"))}</button></div>`);toast(T("2FA eingerichtet"));if(typeof loadSec==="function")loadSec()}
   catch(e){$("tfa-e").textContent=T(e.message);$("tfa-c").select()}};
  $("tfa-ok").onclick=go;$("tfa-c").addEventListener("keydown",e=>{if(e.key==="Enter")go()});return}
 const d=cfOpen(`<h3>${esc(T("Zwei-Faktor-Anmeldung"))}</h3><div class="bd">
  <p style="margin-top:0"><span class="badge on">${esc(T("Aktiv"))}</span> ${st.required?`<span class="badge">${esc(T("Pflicht"))}</span>`:""}
   <span class="small">${esc(T("seit {0}").replace("{0}",(st.since||"").slice(0,10)))} · ${esc(T("{0} Notfallcodes übrig").replace("{0}",st.codes_left))}</span></p>
  ${st.codes_left<=3?`<div class="alert warn">${esc(T("Nur noch wenige Notfallcodes – neue erzeugen."))}</div>`:""}
  <label>${esc(T("Aktueller Code aus der App (für Änderungen)"))}<input id="tfa-c" class="tfac focus" inputmode="numeric" autocomplete="one-time-code" maxlength="11"></label><div id="tfa-e" class="ferr"></div>
  <div class="btns" style="margin-top:12px"><button onclick="tfaAct('codes')">${esc(T("Neue Notfallcodes …"))}</button>
   <button onclick="tfaAct('forget')">${esc(T("Vertraute Geräte abmelden"))}</button>
   ${st.required?"":`<button class="del" onclick="tfaAct('disable')">${esc(T("2FA ausschalten …"))}</button>`}</div>
  ${st.required?`<p class="small">${esc(T("Ausschalten ist nicht möglich, solange 2FA Pflicht ist (Sicherheit). Notfall am Gerät: sudo linprint user 2fa reset"))}</p>`:""}</div>
  <div class="ft"><button onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button></div>`)}
async function tfaAct(a){const c=($("tfa-c")||{}).value||"";
 if(a==="forget"){try{await api("/ui/api/2fa/forget",{});toast(T("Alle vertrauten Geräte abgemeldet"))}catch(e){toast(e.message,false)}return}
 if(!c.trim()){$("tfa-e").textContent=T("Bitte zuerst den aktuellen Code eingeben");$("tfa-c").focus();return}
 try{if(a==="codes"){const r=await api("/ui/api/2fa/codes",{code:c});cfOpen(`<h3>${esc(T("Neue Notfallcodes"))}</h3><div class="bd"><p style="margin-top:0">${esc(T("Die alten Codes sind ab jetzt ungültig."))}</p>${tfaCodesHTML(r.codes)}</div>
   <div class="ft"><button class="pri" onclick="$('cf-dlg').close()">${esc(T("Gespeichert – fertig"))}</button></div>`)}
  else{$("cf-dlg").close();await new Promise(r=>setTimeout(r,60));if(!await cfAsk("2FA ausschalten",`<div class="alert bad">${esc(T("Danach genügt wieder das Passwort zur Anmeldung."))}</div>`,"Ausschalten",true,true))return;
   await api("/ui/api/2fa/disable",{code:c});toast(T("2FA ausgeschaltet"))}
  S.tfa=await api("/ui/api/2fa");tfaMark();if(typeof loadSec==="function")loadSec()}catch(e){if($("tfa-e")){$("tfa-e").textContent=T(e.message)}else toast(e.message,false)}}
function tfaMark(){const bb=$("b-2fa");if(bb)bb.hidden=!(S&&S.login);const t=$("b-2fa-t");if(t&&S.tfa){t.textContent=T(S.tfa.enabled?"aktiv":"aus");t.className="tag "+(S.tfa.enabled?"done":"pend")}tfaSecRender()}
function tfaSecRender(){const e=$("tfa-sec");if(!e||!S.tfa)return;const t=S.tfa;
 e.innerHTML=`<h3 class="sub">${esc(T("Zwei-Faktor-Anmeldung"))}</h3>
 <div class="fx"><div class="tx"><b>${esc(T("2FA Pflicht für Admins"))}</b><span>${esc(T(t.hardened?"Im gehärteten Modus immer Pflicht":"Anmeldung nur mit Code aus der Authenticator-App"))}</span></div>
  <button class="sw${t.required?" is-on":""}" role="switch" aria-checked="${t.required}" ${t.hardened?`disabled title="${esc(T("Im gehärteten Modus immer Pflicht"))}"`:""} onclick="tfaReq(${!t.required})"><span class="lb">${esc(T(t.required?"Ein":"Aus"))}</span><span class="tr"></span></button></div>
 <div class="fx"><div class="tx"><b>${esc(T("„Diesem Gerät vertrauen“"))}</b><span>${esc(T("Wie lange ein Browser ohne Code angemeldet werden darf"))}</span></div>
  <select id="tfa-days" onchange="tfaDays(this)" style="width:auto">${[0,7,30].map(v=>`<option value="${v}"${v===t.trust_days?" selected":""}>${esc(v?T("{0} Tage").replace("{0}",v):T("Aus"))}</option>`).join("")}</select></div>
 <div class="tw"><table><tr><th>${esc(T("Admin"))}</th><th>${esc(T("Status"))}</th><th></th></tr><tr><td><b>${esc(t.user||"–")}</b></td>
  <td>${t.enabled?`<span class="st ok">${esc(T("2FA aktiv"))}</span> <span class="small">${esc(T("{0} Notfallcodes übrig").replace("{0}",t.codes_left))}</span>`:`<span class="st warn">${esc(T("nicht eingerichtet"))}</span>`}</td>
  <td class="act"><button onclick="tfaDlg()">${esc(T(t.enabled?"Verwalten…":"Einrichten…"))}</button></td></tr></table></div>
 <p class="small">${esc(T("Notfall (Handy verloren), nur direkt am Gerät:"))} <code>sudo linprint user 2fa reset</code></p>`}
async function tfaReq(v){if(v&&!S.tfa.enabled)return toast(T("Zuerst 2FA für das eigene Konto einrichten – sonst sperren Sie sich aus"),false);
 if(!await cfChange("Zwei-Faktor-Anmeldung",[["2FA Pflicht für Admins",S.tfa.required?"Ein":"Aus",v?"Ein":"Aus"]]))return;
 try{const r=await api("/ui/api/2fa/settings",{required:v});S.tfa=r.tfa;tfaMark();toast(T("Gespeichert"));if(typeof loadSec==="function")loadSec()}catch(e){toast(e.message,false)}}
async function tfaDays(sel){const v=+sel.value,o=S.tfa.trust_days,lab=x=>x?T("{0} Tage").replace("{0}",x):T("Aus");
 if(!await cfChange("Zwei-Faktor-Anmeldung",[["„Diesem Gerät vertrauen“",lab(o),lab(v)]])){sel.value=o;return}
 try{const r=await api("/ui/api/2fa/settings",{trust_days:v});S.tfa=r.tfa;tfaMark();toast(T("Gespeichert"))}catch(e){sel.value=o;toast(e.message,false)}}
let TFA_FORCED=false;function tfaForce(){if(S&&!S.must_change&&S.tfa&&S.tfa.setup_needed&&!TFA_FORCED&&S.login){TFA_FORCED=true;tfaDlg(true).finally(()=>{TFA_FORCED=false})}}
/* ---- 2.1.6 (Punkt 36): Benutzer und Rollen ---- */
let USR=null;const ROLE={admin:"Administrator",user:"Benutzer"};
async function usrLoad(){try{USR=await api("/ui/api/users");usrRender()}catch(e){$("usr").innerHTML=`<p class="empty">${esc(e.message)}</p>`}}
function usrRender(){if(!USR)return;$("usr").innerHTML=table(USR.users,u=>{const n=J(u.user),fix=u.main||u.me;
  return `<tr><td><b>${esc(u.user)}</b>${u.name?`<div class="small">${esc(u.name)}</div>`:""}${u.me?` <span class="badge">${esc(T("Sie"))}</span>`:""}</td>
  <td><span class="badge${u.role==="admin"?" on":""}">${esc(T(ROLE[u.role]))}</span>${u.main?` <span class="small">${esc(T("Hauptkonto"))}</span>`:""}</td>
  <td>${u.locked?`<span class="st bad">${esc(T("gesperrt"))}</span>`:u.must_change?`<span class="st warn">${esc(T("Passwort noch nicht geändert"))}</span>`:`<span class="st ok">${esc(T("aktiv"))}</span>`}${u.tfa?`<div class="small">${esc(T("2FA aktiv"))}</div>`:""}</td>
  <td class="small">${u.last_login?esc(new Date(u.last_login).toLocaleString(LOC(),{dateStyle:"short",timeStyle:"short"})):"–"}</td>
  <td class="act">${fix?(u.me?`<button onclick="openAccount()">${esc(T("Passwort ändern"))}</button>`:""):`<button onclick='usrDlg(${n})'>${esc(T("Bearbeiten"))}</button> ${more(`<button onclick='usrAct(${n},"password")'>${esc(T("Neues Passwort…"))}</button>
   ${u.tfa?`<button onclick='usrAct(${n},"2fa_reset")'>${esc(T("2FA zurücksetzen…"))}</button>`:""}<button onclick='usrAct(${n},"${u.locked?"unlock":"lock"}")'>${esc(T(u.locked?"Entsperren":"Sperren…"))}</button><button class="del" onclick='usrAct(${n},"delete")'>${esc(T("Löschen…"))}</button>`)}`}</td></tr>`},
  [T("Benutzer"),T("Rolle"),T("Status"),T("Zuletzt angemeldet")])}
function usrDlg(name){const u=name?USR.users.find(x=>x.user===name):null;
 const d=cfOpen(`<h3>${esc(T(u?"Benutzer bearbeiten":"Benutzer anlegen"))}</h3><div class="bd"><div class="form" style="padding:0">
  <label>${esc(T("Benutzername"))}<input id="us-n" class="${u?"":"focus"}" maxlength="40" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(u?u.user:"")}"${u?" readonly":""}></label>
  <label>${esc(T("Anzeigename (optional)"))}<input id="us-l" maxlength="60" autocomplete="off" value="${esc(u?u.name:"")}"></label>
  <label>${esc(T("Rolle"))}<select id="us-r">${Object.entries(ROLE).reverse().map(([k,v])=>`<option value="${k}"${(u?u.role:"user")===k?" selected":""}>${esc(T(v))}</option>`).join("")}</select></label></div>
  ${u?"":`<p class="small">${esc(T("LinPrint erzeugt ein Passwort und zeigt es einmal an. Bei der ersten Anmeldung muss es geändert werden."))}</p>`}<div id="us-e" class="ferr"></div></div>
  <div class="ft"><button onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="us-go">${esc(T(u?"Speichern":"Anlegen"))}</button></div>`);
 const go=async()=>{const b=$("us-go"),n=$("us-n").value.trim();if(!n){$("us-e").textContent=T("Benutzername fehlt");return}b.disabled=true;
  try{const r=await api("/ui/api/users/"+(u?"save":"add"),{user:n,name:$("us-l").value,role:$("us-r").value});await usrLoad();if(u){d.close();toast(T("Gespeichert"))}else usrPw(n,r.password,true)}
  catch(e){b.disabled=false;$("us-e").textContent=T(e.message)}};
 $("us-go").onclick=go;$("us-n").onkeydown=$("us-l").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();go()}}}
function usrPw(n,pw,neu){cfOpen(`<h3>${esc(T(neu?"Benutzer angelegt":"Neues Passwort"))}</h3><div class="bd">
  <div class="kv" style="align-items:center"><span>${esc(T("Benutzername"))}</span><span class="inl"><code>${esc(n)}</code><button class="small" onclick='copyTxt(${J(n)},this)'>${esc(T("Kopieren"))}</button></span>
  <span>${esc(T("Passwort"))}</span><span class="inl"><code style="font-size:15px">${esc(pw)}</code><button class="small" onclick='copyTxt(${J(pw)},this)'>${esc(T("Kopieren"))}</button></span></div>
  <div class="alert warn" style="margin-top:12px">${esc(T("Dieses Passwort wird nur jetzt angezeigt. Bitte persönlich weitergeben – bei der ersten Anmeldung muss es geändert werden."))}</div></div>
  <div class="ft"><button class="pri" onclick="$('cf-dlg').close()">${esc(T("Fertig"))}</button></div>`)}
const USR_ACT={password:["Neues Passwort","Das bisherige Passwort gilt nicht mehr, und der Benutzer wird überall abgemeldet.","Neues Passwort erzeugen"],
 "2fa_reset":["2FA zurücksetzen","Danach genügt das Passwort, bis der Benutzer 2FA neu einrichtet – z.B. wenn das Handy verloren ging.","Zurücksetzen"],
 lock:["Benutzer sperren","Der Benutzer wird sofort abgemeldet und kann sich nicht mehr anmelden. Das Konto bleibt erhalten.","Sperren"],
 delete:["Benutzer löschen","Das Konto wird endgültig gelöscht. Einträge im Protokoll bleiben.","Löschen"]};
async function usrAct(n,a){const t=USR_ACT[a];if(t&&!await cfAsk(t[0],`<p style="margin-top:0"><b>${esc(n)}</b></p><p>${esc(T(t[1]))}</p>`,t[2],a!=="password",true))return;
 try{const r=await api("/ui/api/users/"+(a==="unlock"?"lock":a),{user:n,on:a==="lock"});await usrLoad();if(a==="password")usrPw(n,r.password);else toast(T("Gespeichert")+": "+n)}catch(e){toast(e.message,false)}}
/* Erste Anmeldung mit einem Einmal-Passwort: zuerst ein eigenes setzen */
function pwForce(){if(!S||!S.must_change||$("cf-dlg").open&&$("pf-go"))return;
 const d=cfOpen(`<h3>${esc(T("Eigenes Passwort setzen"))}</h3><div class="bd"><p style="margin-top:0">${esc(T("Willkommen bei LinPrint. Bitte ersetzen Sie das erhaltene Passwort durch ein eigenes – danach geht es weiter."))}</p>
  <form class="form" style="padding:0" onsubmit="return false"><input type="text" autocomplete="username" value="${esc(S.user)}" hidden>
  <label>${esc(T("Erhaltenes Passwort"))}<input id="pf-c" class="focus" type="password" autocomplete="current-password"></label>
  <label>${esc(T("Neues Passwort (mindestens 8 Zeichen)"))}<input id="pf-n" type="password" autocomplete="new-password"></label>
  <label>${esc(T("Wiederholen"))}<input id="pf-w" type="password" autocomplete="new-password"></label></form><div id="pf-e" class="ferr"></div></div>
  <div class="ft"><button onclick="location='/logout'">${esc(T("Abmelden"))}</button><button class="pri" id="pf-go">${esc(T("Speichern"))}</button></div>`);
 d.oncancel=e=>{if(S.must_change)e.preventDefault()};
 const go=async()=>{const b=$("pf-go");b.disabled=true;try{await api("/ui/api/account",{current:$("pf-c").value,password:$("pf-n").value,password2:$("pf-w").value});S.must_change=false;d.close();toast(T("Passwort gespeichert"));load()}
  catch(e){b.disabled=false;$("pf-e").textContent=T(e.message)}};
 $("pf-go").onclick=go;["pf-c","pf-n","pf-w"].forEach(i=>$(i).onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();go()}})}
/* ---- 2.1.6 (Punkt 38): Werkseinstellung ---- */
function facDlg(){const li=["Alle Drucker und Standarddrucker","Alle Einstellungen, Benachrichtigungen und Überwachung","Weitere Benutzer","Arbeitsplätze und PCs","Statistik, letzte Drucke und Meldungen","Praxis-Stammdaten und Statusseite mit Logo"];
 const d=cfOpen(`<h3>${esc(T("Auf Werkseinstellung zurücksetzen"))}</h3><div class="bd"><b>${esc(T("Wird gelöscht:"))}</b><ul style="margin:6px 0 12px;padding-left:20px;line-height:1.6">${li.map(x=>`<li>${esc(T(x))}</li>`).join("")}</ul>
  <div class="alert ok">${esc(T("Bleibt: IP-Adresse, Ports, Hauptkonto mit Passwort und 2FA, Protokoll und Sicherungen."))}</div>
  <label class="chk" style="margin-top:12px"><input type="checkbox" id="fa-c"> <span>${esc(T("Auch Zertifikate neu erzeugen"))}<br><span class="small">${esc(T("Alle PCs müssen das Zertifikat danach neu importieren."))}</span></span></label>
  <div class="form" style="padding:0;margin-top:12px"><label>${esc(T("Zum Bestätigen Ihr Passwort"))}<input id="fa-p" class="focus" type="password" autocomplete="current-password"></label>
  ${S.tfa&&S.tfa.enabled?`<label>${esc(T("2FA-Code"))}<input id="fa-2" inputmode="numeric" autocomplete="one-time-code" maxlength="11"></label>`:""}</div><div id="fa-e" class="ferr"></div></div>
  <div class="ft"><button onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="del" id="fa-go">${esc(T("Zurücksetzen"))}</button></div>`,true);
 const go=async()=>{const b=$("fa-go");b.disabled=true;try{await api("/ui/api/factory_reset",{password:$("fa-p").value,code:($("fa-2")||{}).value||"",certs:$("fa-c").checked});d.close();toast(T("Zurückgesetzt – LinPrint startet neu"));setTimeout(()=>location.reload(),7000)}
  catch(e){b.disabled=false;$("fa-e").textContent=T(e.message)}};
 $("fa-go").onclick=go;$("fa-p").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();go()}}}
/* ---- 2.0.7: Wartung (Systemupdate + Neustart) ---- */
let MT=null,MT_POLL=0;const MT_DAYS={mon:"Montag",tue:"Dienstag",wed:"Mittwoch",thu:"Donnerstag",fri:"Freitag",sat:"Samstag",sun:"Sonntag"};
const fmtDT=v=>{if(!v)return"–";const d=new Date(v);return d.toLocaleString(LANG==="en"?"en-GB":"de-CH",{weekday:"short",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})};
async function loadMaint(){MT=await api("/ui/api/maintenance");maintFill();if(MT.progress&&MT.progress.running&&!MT_POLL)maintProg()}
function maintVis(){const iv=$("mt-interval").value,on=$("mt-mode").value!=="off",up=$("mt-mode").value==="update_reboot";
 $("mt-wd-l").style.display=iv==="weekly"?"":"none";$("mt-md-l").style.display=iv==="monthly"?"":"none";
 ["mt-interval","mt-weekday","mt-monthday","mt-time"].forEach(i=>{$(i).disabled=!on;$(i).title=on?"":T("Zuerst oben wählen, was passieren soll")});$("mt-updates").disabled=!up;$("mt-updates").title=up?"":T("Nur bei „Systemupdate und Neustart“")}
function maintFill(){if(!MT)return;const o=MT.os||{};
 if(!$("maint-card").contains(document.activeElement)){["mode","updates","interval","weekday","monthday","time"].forEach(k=>{const e=$("mt-"+k);if(e)e.value=MT[k]});
  if(MT.mode==="off"){$("mt-interval").value="weekly";$("mt-weekday").value="sun";$("mt-time").value="02:00"}}
 const upOpt=$("mt-mode").querySelector('option[value="update_reboot"]');upOpt.disabled=!o.apt;$("mt-run-u").disabled=!o.apt;
 $("mt-run-u").title=o.apt?"":T("Systemupdate wird auf diesem System nicht unterstützt – nur Neustart möglich");
 const dk=MT.disk||{},gb=mb=>mb==null?"?":mb>=1024?(mb/1024).toFixed(1).replace(".",LANG==="en"?".":",")+" GB":mb+" MB";
 const dsk=dk.root!=null?` · <span class="${dk.low?"st bad":dk.warn?"st warn":""}">${esc(T("{0} frei").replace("{0}",gb(dk.root)))}</span>`:"";
 $("maint-os").innerHTML=`${esc(T("System"))}: <b>${esc(o.name||"–")} ${esc(o.version||"")}</b> · ${esc(o.hardware||"")}${dsk} · ${o.apt?esc(T("Systemupdate unterstützt")):`<span class="st warn">${esc(T("Systemupdate nicht unterstützt – nur Neustart möglich"))}</span>`}`+
  (MT.helper?"":`<div class="alert warn" style="margin-top:8px">${esc(T("Einmalig auf dem Gerät nötig, damit LinPrint Updates installieren darf:"))} <code>sudo linprint repair</code></div>`);
 $("maint-next").innerHTML=MT.mode==="off"?`<p class="hint" style="margin-top:8px">${esc(T("Aus – es wird nichts automatisch aktualisiert oder neu gestartet."))}</p>`:
  `<p style="margin-top:8px"><span class="badge on">${esc(T("Nächste Wartung"))}: ${esc(fmtDT(MT.next))}</span> <span class="small">${esc(T(MT.summary))}</span></p>`;
 const L=MT.last||{},res={ok:["ok","OK"],error:["error","Fehlgeschlagen"],running:["warn","Läuft"],skipped:["warn","Übersprungen"]}[L.result]||["",""];
 $("maint-last").innerHTML=L.time?`<div class="small">${esc(T("Zuletzt"))}: ${esc(fmtDT(L.time))} · <span class="st ${res[0]}">${esc(T(res[1]))}</span>${L.error?" – "+esc(L.error):""}${(L.printers_down||[]).length?" · "+esc(T("nicht erreichbar"))+": "+esc(L.printers_down.join(", ")):""}</div>`:"";
 maintVis()}
document.addEventListener("change",e=>{if(e.target&&/^mt-(mode|interval)$/.test(e.target.id))maintVis()});
async function maintSave(){if(!MT)await loadMaint();const d={};["mode","updates","interval","weekday","monthday","time"].forEach(k=>d[k]=$("mt-"+k).value);
 if(d.mode!=="off"&&!/^\d{2}:\d{2}$/.test(d.time))return toast(T("Uhrzeit bitte als HH:MM"),false);
 const lab={mode:"Wartung",updates:"Updates",interval:"Rhythmus",weekday:"Wochentag",monthday:"Tag im Monat",time:"Uhrzeit"},
  val=(k,v)=>k==="mode"?{off:"Aus",update_reboot:"Systemupdate und Neustart",reboot:"Nur Neustart"}[v]:k==="updates"?{security:"Nur Sicherheitsupdates",all:"Alle Updates"}[v]:k==="interval"?{daily:"Täglich",weekly:"Wöchentlich",monthly:"Monatlich"}[v]:k==="weekday"?MT_DAYS[v]:String(v);
 const rows=Object.keys(d).filter(k=>d.mode!=="off"||k==="mode").map(k=>[lab[k],val(k,MT[k]),val(k,d[k])]);
 if(!await cfChange("Wartung",rows,d.mode==="update_reboot"?"Vor jedem Update wird automatisch eine Sicherung erstellt. Kein Neustart, solange gedruckt wird.":""))return;
 try{const r=await api("/ui/api/maintenance",d);MT=r.maintenance;maintFill();toast(T("Wartung")+": "+T(MT.summary))}catch(e){toast(e.message,false)}}
async function maintCheck(){$("maint-check").innerHTML=`<p class="small">${esc(T("Suche Updates …"))}</p>`;
 try{const r=await api("/ui/api/maintenance/check");$("maint-check").innerHTML=!r.supported?`<p class="small">${esc(T("Systemupdate wird auf diesem System nicht unterstützt."))}</p>`:
  `<p>${r.total?`<span class="badge warn">${esc(T("{0} Updates verfügbar").replace("{0}",r.total))}</span> ${r.security?`<span class="badge" style="background:#e0313122;color:#e03131">${esc(T("davon {0} Sicherheitsupdates").replace("{0}",r.security))}</span>`:""}`:`<span class="badge on">${esc(T("System ist aktuell"))}</span>`}
  ${r.lists?`<span class="small"> · ${esc(T("Paketlisten vom {0}").replace("{0}",fmtDT(r.lists)))}</span>`:""}</p>`+
  (r.disk&&r.disk.low?`<div class="alert warn">${esc(T("Wenig Speicherplatz: {0} MB frei auf / (mindestens 500 MB nötig). Vor dem Update wird automatisch aufgeräumt – reicht es nicht, wird nicht aktualisiert.").replace("{0}",r.disk.root))}</div>`:"")}catch(e){$("maint-check").innerHTML="";toast(e.message,false)}}
async function maintRun(mode){const up=mode==="update_reboot",u=MT&&MT.updates==="all"?T("alle Updates"):T("nur Sicherheitsupdates");
 if(!await cfAskType(up?"Update und Neustart jetzt durchführen":"Gerät jetzt neu starten",`<p style="margin-top:0">${esc(up?T("Ablauf: Sicherung → Systemupdate ({0}) → Neustart.").replace("{0}",u):T("Das Gerät startet jetzt neu."))}</p>
  <div class="alert bad">${esc(T("Das Gerät ist danach einige Minuten nicht erreichbar – Drucken geht in dieser Zeit nicht."))}</div>`,"wartung",up?"Jetzt durchführen":"Neu starten"))return;
 try{await api("/ui/api/maintenance/run",{confirm:"wartung",mode});toast(T("Wartung gestartet"));if(up)maintProg();else waitRestart()}catch(e){helperErr(e.message)}}
async function maintProg(){progDlg(T("Update und Neustart"));let gone=0;const t0=Date.now();
 const step=async()=>{let r=null;try{r=await api("/ui/api/maintenance")}catch(e){}
  const bd=$("prog-bd");if(!bd)return;
  if(r){MT=r;const p=r.progress||{};gone=0;
   bd.innerHTML=`<div class="updprog${p.error?" bad":""}"><div class="up-h"><b>${esc(T(p.error?"Wartung fehlgeschlagen":p.step||"Wird vorbereitet"))}</b><span>${p.pct||0} %</span></div><div class="up-bar"><div style="width:${p.pct||0}%"></div></div>
    ${p.error?`<p>${esc(p.error)}</p>`:""}<pre class="small" style="max-height:220px;overflow:auto;white-space:pre-wrap">${esc((p.log||[]).slice(-14).join("\n"))}</pre></div>`;
   progPill(p.error||!p.running?null:T("Wartung läuft")+" … "+(p.pct||0)+" %");
   if(p.error){MT_POLL=0;toast(T("Wartung fehlgeschlagen"),false);return}
   if(!p.running&&r.last&&r.last.result==="ok"&&Date.now()-t0>20000){MT_POLL=0;progPill(null);bd.innerHTML=`<div class="alert ok">${esc(T("Wartung erfolgreich – Gerät ist wieder bereit."))}</div>`;toast(T("Wartung erfolgreich"));loadMaint();return}}
  else{gone++;bd.innerHTML=`<div class="updprog"><div class="up-h"><b>${esc(T("Gerät startet neu – bitte warten …"))}</b><span>98 %</span></div><div class="up-bar"><div style="width:98%"></div></div></div>`;progPill(T("Gerät startet neu …"))}
  if(Date.now()-t0>3600000){MT_POLL=0;return}MT_POLL=setTimeout(step,r?2000:4000)};step()}
/* 2.0.7 (Punkt 68): Logo oben links → Übersicht, nach oben, offene Menüs schliessen */
function goHome(e){if(e&&(e.ctrlKey||e.metaKey||e.shiftKey))return true;if(e)e.preventDefault();try{closeMenus()}catch(x){}
 document.querySelectorAll("details[open]").forEach(d=>{if(d.closest("header"))d.open=false});if($("nt")&&$("nt").classList.contains("open"))ntToggle(false);
 document.querySelectorAll("dialog[open]").forEach(d=>{if(d.id!=="prog-dlg")d.close()});
 if(typeof pgOn==="function"&&pgOn())pgShow("ov-card",true);setTimeout(()=>window.scrollTo({top:0,behavior:"smooth"}),30);return false}
function progPill(txt){let p=$("prog-pill");if(!txt){if(p)p.remove();return}
 if(!p){p=document.createElement("button");p.id="prog-pill";p.type="button";p.className="tag";p.onclick=()=>{const d=$("prog-dlg");if(d&&!d.open)d.showModal()};const h=document.querySelector("header"),m=h&&h.querySelector("#b-mode");if(m)(m.closest(".seg")||m).before(p);else if(h)h.appendChild(p)}
 p.textContent=txt;p.hidden=!!($("prog-dlg")&&$("prog-dlg").open)}
document.addEventListener("close",e=>{if(e.target&&e.target.id==="prog-dlg"){const p=$("prog-pill");if(p)p.hidden=false}},true);
async function doUpdate(ver,force){const vt=v=>String(v||"").split(".").map(Number),cmp=(a,b)=>{a=vt(a);b=vt(b);for(let i=0;i<3;i++){if((a[i]||0)!==(b[i]||0))return (a[i]||0)-(b[i]||0)}return 0};
 const down=ver&&cmp(ver,S.version)<0,same=ver&&cmp(ver,S.version)===0;
 if(!ver&&!(UPD&&UPD.available))return toast(T((UPD&&UPD.error)||"LinPrint ist aktuell."),!(UPD&&UPD.error));
 const to=ver||(UPD&&UPD.latest)||"",rk=(UPD&&UPD.risk)||{};
 const li=[T("Vorher wird automatisch gesichert (Einstellungen + Programm, die letzten 3 bleiben)."),T("Der Druckdienst ist einige Sekunden nicht erreichbar."),
  T("Läuft die neue Version nicht, geht LinPrint automatisch auf {0} zurück.").replace("{0}",S.version)];
 if(rk.queue)li.push("⚠ "+T("{0} wartende Aufträge gehen beim Neustart verloren.").replace("{0}",rk.queue));
 if(rk.reprint)li.push(T("„Nochmals drucken“ ist nach dem Neustart leer ({0} Aufträge).").replace("{0}",rk.reprint));
 if(!await cfAsk(down?"Downgrade bestätigen":"Update bestätigen",`<table><tr><td>${esc(T("Version"))}</td><td class="o">${esc(S.version)}</td><td class="a">→</td><td class="n">${esc(to)}</td></tr></table>
  <div class="hint">${li.map(esc).join("<br>")}</div>`,down?"Downgrade installieren":same?"Neu installieren":"Jetzt aktualisieren",!!down||!!rk.queue,true))return;
 const b=(ver?$("v-btn"):$("upd-btn"))||(()=>{const x=document.createElement("button");x.hidden=true;$("upd").appendChild(x);return x})(),lbl=b.textContent;b.disabled=true;b.textContent="Wird installiert…";
 const box=document.createElement("div");box.className="updprog";box.id="updprog";
 box.innerHTML=`<div class="up-h"><b id="up-t">Update wird vorbereitet</b><span id="up-p">0 %</span></div><div class="up-bar"><div id="up-f"></div></div><div class="up-s small" id="up-s"></div>`;
 progDlg(T("Update auf {0}").replace("{0}",to)).appendChild(box);const set=(p,t,cls)=>{$("up-f").style.width=p+"%";$("up-p").textContent=p+" %";if(t)$("up-t").textContent=t;if(cls)box.className="updprog "+cls;progPill(cls==="ok"||cls==="bad"?null:T("Update läuft")+" … "+p+" %")};
 let target="",steps=[];const show=(fin)=>{$("up-s").innerHTML=steps.map((x,i)=>(i<steps.length-1||fin?"✓ ":"… ")+esc(x)).join("<br>")};
 const log=t=>{if(t&&!steps.includes(t)){steps.push(t);show(false)}};
 try{const r=await api("/ui/api/update",ver?{version:ver,force:!!force}:{});target=r.target||""}catch(e){toast(e.message,false);set(0,"Update fehlgeschlagen: "+e.message,"bad");b.disabled=false;b.textContent=lbl;return}
 let restarting=false,t0=Date.now();
 (async function poll(){let u=null;try{const x=await fetch("/ui/api/update/progress",{cache:"no-store"});if(x.ok)u=await x.json()}catch(e){}
  if(u&&u.current===target&&target&&(restarting||!u.running)&&u.current!==S.version){set(100,"Fertig – LinPrint "+target+" läuft","ok");log("Dienst neu gestartet");show(true);b.textContent="Installiert";
   $("upd").querySelectorAll(".alert:not(.ok):not(.bad)").forEach(x=>{if(!x.closest(".updprog"))x.style.display="none"});setTimeout(()=>location.reload(),2500);return}
  if(u&&!restarting){if(u.error){set(u.pct||0,"Update fehlgeschlagen: "+u.error,"bad");toast(u.error,false);b.disabled=false;b.textContent=lbl;return}
   if(u.steps&&u.steps.length){steps=u.steps.slice();show(false)}set(u.pct,u.step);if(!u.running&&u.version){if(u.restart){restarting=true}else{set(100,u.step,"ok");return}}}
  else if(!u){restarting=true}
  if(restarting){const p=Math.min(99,92+Math.floor((Date.now()-t0)/1500));set(p,"Dienst startet neu – bitte warten …")}
  if(Date.now()-t0>180000){set(99,"Der Dienst antwortet nicht – bitte Seite neu laden","bad");return}
  setTimeout(poll,restarting?1500:400)})()}
let LOG_N=25,LOG_L=[];
async function loadLogs(){const r=await fetch("/ui/api/logs");if(r.status===401)return;LOG_L=(await r.text()).replace(/\n$/,"").split("\n");logRender()}
function logRender(){const e=$("logs"),n=Math.min(LOG_N,LOG_L.length);e.textContent=LOG_L.slice(-n).join("\n");e.scrollTop=e.scrollHeight;
 $("logs-more").innerHTML=`<span>${esc(T("Letzte {0} von {1} Zeilen").replace("{0}",n).replace("{1}",LOG_L.length))}</span><span>`+
  (LOG_L.length>LOG_N?`<button onclick="LOG_N+=100;logRender()">${esc(T("Mehr anzeigen"))}</button>`:"")+(LOG_N>25?` <button onclick="LOG_N=25;logRender()">${esc(T("Nur die letzten 25"))}</button>`:"")+`</span>`}
async function loadDoctor(){$("doc").innerHTML='<p class="empty">prüfe…</p>';const r=await api("/ui/api/doctor");
 $("doc").innerHTML=`<div class="tw"><table>${r.checks.map(c=>`<tr><td class="st ${c.level}" style="width:28px">${ic(c.level==="ok"?"check":c.level==="warn"?"warn":c.level==="info"?"info":"x")}</td><td>${esc(c.check)}</td><td class="small">${esc(c.detail)}</td></tr>`).join("")}</table></div>`}
async function act(fn,okmsg){try{const r=await fn();if(okmsg)toast(okmsg);await load();return r}catch(e){toast(e.message,false)}}
const saveDefaults=async()=>{const d={document:$("d-doc").value,label:$("d-label").value};
 if(await cfChange("Standarddrucker",[["Etikettendrucker (ZPL/SVG)",S.defaults.label||"",d.label],["Dokumentdrucker (PDF)",S.defaults.document||"",d.document]]))act(()=>api("/ui/api/defaults",d),T("Standarddrucker gespeichert")+": "+(d.label||"–")+(d.document?" · "+d.document:""))};
/* Drucker entfernen – überall mit rotem Warnfenster (auch in der vereinfachten Ansicht) */
function delPrinter(n,type){const li=[],q=(S.queue||[]).filter(x=>x.printer===n).length,st=(S.stations||[]).filter(s=>s.label===n||s.document===n).map(s=>s.name);
 if(S.defaults.label===n)li.push(T("Ist der Standard-Etikettendrucker – Aufträge ohne Druckerangabe schlagen danach fehl, bis ein neuer Standard gewählt ist."));
 if(S.defaults.document===n)li.push(T("Ist der Standard-Dokumentdrucker."));
 if(st.length)li.push(T("Wird von Arbeitsplätzen genutzt: {0} – diese drucken danach auf den Standarddrucker.").replace("{0}",st.join(", ")));
 if(q)li.push(T("{0} wartende Aufträge gehen verloren.").replace("{0}",q));
 if(type==="system")li.push(T("Die CUPS-Warteschlange wird gelöscht."));
 li.push(T("Der Drucker selbst wird nicht verändert – er kann jederzeit wieder hinzugefügt werden."));
 cfAsk("Drucker entfernen",`<p><b>${esc(n)}</b></p><div class="hint">${li.map(x=>"• "+esc(x)).join("<br>")}</div>`,"Entfernen",true,true)
 .then(o=>o&&act(()=>api(type==="system"?"/ui/api/cups/delete":"/ui/api/printers/delete",{name:n}),"✓ "+T("Drucker entfernt")+" – "+n))}
const testPrint=(n,k)=>act(async()=>{const r=await api("/ui/api/test",{printer:n,type:k,label:k!=="zpl"&&n===S.defaults.label});jobToast(r.job);if(r.width_warn)widthWarn(n,r.width_warn)});
/* 2.0.9 (Punkt 107): Format + Rand links breiter als die Druckbreite des Zebra → rechts abgeschnitten */
function widthWarn(n,w){cfOpen(`<h3>${esc(T("Etikett zu breit für den Drucker"))}</h3><div class="bd">
 <p>${esc(T("Format und Rand links ergeben {0} mm, der Drucker druckt aber höchstens {1} mm breit. Rechts wird deshalb abgeschnitten.").replace("{0}",w.need).replace("{1}",w.max))}</p>
 <p class="small">${esc(T("Lösung: Rand links verkleinern (z.B. auf 1 mm) oder die Breite des Formats anpassen."))}</p></div>
 <div class="ft"><button onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button><button class="pri focus" onclick="$('cf-dlg').close();lbfDlg('${esc(n).replace(/'/g,"\\'")}')">${esc(T("Format anpassen …"))}</button></div>`)}
// ---- Mitschnitt ----
function capText(full){const u=S.capture_until*1000,on=u>Date.now(),min=on?Math.max(1,Math.round((u-Date.now())/60000)):0;
 const st=on?`<b class="cap-on">${esc(T("Läuft"))} – ${esc(T("noch {0} Min.").replace("{0}",min))}</b>`:`<b class="cap-off">${esc(T("Aus"))}</b>`;
 const btn=on?`<button onclick="setCapture(0)">${esc(T("Beenden"))}</button>`:(full?`<button onclick="setCapture(15)">${esc(T("15 Min. starten"))}</button>`:"")+`<button onclick="setCapture(60)" title="${esc(T("Protokolliert alle Anfragen an die Druck-API (ohne Patientendaten)"))}">${esc(T("60 Min. starten"))}</button>`;
 return `<span class="capbox">${st}<span class="btns">${btn}${full?`<a class="btn" href="/ui/api/debug/part?which=capture">${ic("download")} ${esc(T("Herunterladen"))}</a>`:S.debug?` <a href="#dbgc-card" onclick="pgShow('dbgc-card',true);return false">${esc(T("Details …"))}</a>`:""}</span></span>`}
let CAPF="all";
async function capList(){const e=$("dbg-capl");if(!e)return;let r={items:[]};try{r=await api("/ui/api/capture/list")}catch(x){}
 const kind=i=>i.method==="POST"?"print":/getprinters/i.test(i.path||"")?"list":"other",F=[["all","Alle"],["print","Drucke"],["list","Druckerliste"],["other","Andere"]];
 const it=r.items.filter(i=>CAPF==="all"||kind(i)===CAPF);
 e.innerHTML=`<div class="capf">${F.map(([k,l])=>`<button type="button" class="${CAPF===k?"on":""}" onclick="CAPF='${k}';capList()">${esc(T(l))}</button>`).join("")}</div>`+
  (it.length?`<div class="capbox2">${it.map(i=>{const bad=+i.status>=400;return `<details class="caprow${bad?" bad":""}"><summary><span class="nw">${esc(i.t.slice(11))}</span><b>${esc(i.method||"")}</b><code>${esc(i.path||"")}</code><span>${esc(i.ip||"")}</span><span class="cst">${esc(i.status||"–")}</span><span class="cres">${esc(i.result||"")}</span></summary><code class="capd">${esc(i.text)}</code></details>`}).join("")}</div>`
  :`<p class="empty">${esc(T(S.capture_until*1000>Date.now()?"Noch keine Aufrufe – jetzt im Portal drucken. Kommt nichts an, blockiert meist der Browser (Firefox: lokales Netz bzw. Zertifikat) – siehe Zertifikate → Firefox.":"Noch nichts aufgezeichnet. Mitschnitt starten und im Portal drucken."))}</p>`)}
/* 2.0.9: Start/Beenden liegen am selben Platz – ein Doppelklick beendete den Mitschnitt nach 3 s wieder */
let CAP_T=0;const setCapture=m=>{if(Date.now()-CAP_T<2500)return Promise.resolve();CAP_T=Date.now();return capDo(m)};
const capDo=m=>act(()=>api("/ui/api/capture",{minutes:m}),m?T("Mitschnitt läuft – jetzt im Portal drucken")+" ("+m+" Min.)":T("Mitschnitt beendet")).then(()=>{loadLogs();if(typeof dbgPage==="function"&&S.debug)dbgPage()});
// ---- Konto ----
function openAccount(){$("a-user").value=S.user;$("a-user").readOnly=!S.main_account;$("a-user").title=S.main_account?"":T("Den Benutzernamen kann nur ein Administrator ändern (neu anlegen).");$("a-cur").value=$("a-pw").value=$("a-pw2").value="";pwStrength();adlg.showModal()}
async function saveAccount(){try{await api("/ui/api/account",{user:$("a-user").value,current:$("a-cur").value,password:$("a-pw").value,password2:$("a-pw2").value});adlg.close();toast("Konto gespeichert");load()}catch(e){toast(e.message,false)}}
// ---- Zebra ----
let ZN="";
/* 2.0.5: Übersicht – Gerät, Netzwerk, Aktivität, Praxis + Erreichbarkeit 24 h (nur erweiterte Ansicht) */
let OV_T=0;
async function ovInfo(force){if(!S||!$("ov4")||document.body.classList.contains("simple"))return;if(!force&&Date.now()-OV_T<30000)return;OV_T=Date.now();
 let o;try{o=await api("/ui/api/overview")}catch(e){return}
 const cp=v=>v?` <button class="small" title="${esc(T("Kopieren"))}" aria-label="${esc(T("Kopieren"))}" onclick='copyTxt(${J(String(v))},this)'>${ic("copy")}</button>`:"";
 const dt=x=>{if(!x)return"–";const d=typeof x==="number"?new Date(x*1000):new Date(String(x).replace(" ","T"));return isNaN(d)?String(x):d.toLocaleString(LANG==="en"?"en-GB":"de-CH",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"})};
 const ago=t=>{if(!t)return"–";const s=Date.now()/1000-t,d=Math.floor(s/86400),h=Math.floor(s/3600);return d>=1?T("seit {0} Tagen").replace("{0}",d):h>=1?T("seit {0} Std.").replace("{0}",h):T("seit {0} Min.").replace("{0}",Math.max(1,Math.floor(s/60)))};
 const kv=r=>`<div class="kv">${r.filter(x=>x).map(([a,b])=>`<span>${esc(T(a))}</span><span>${b}</span>`).join("")}</div>`;
 const card=(t,go,r)=>`<section class="card"><h2>${esc(T(t))}<span class="sp"></span><a href="#" onclick="pgShow('${go}',true);return false">${esc(T("Mehr …"))}</a></h2>${kv(r)}</section>`;
 const dv=o.device,nw=o.network,ac=o.activity,px=o.praxis,pt=dv.ports||{};
 $("ov4").innerHTML=card("Gerät","doc-card",[["Hostname",esc(dv.host)],["Modell",esc(dv.model||"–")],["System",esc(dv.os||"–")],["LinPrint",esc(dv.version)],
   dv.mac?["MAC",esc(dv.mac)+cp(dv.mac)]:null,["Druck-API",esc(pt.api_port_http+" · "+pt.api_port_https)+cp(pt.api_port_http)],["Web",esc(pt.web_port_http+" · "+pt.web_port_https)+cp(pt.web_port_https)],
   (dv.temp!=null||dv.mem_free!=null)?["Zustand",esc([dv.temp!=null?dv.temp+" °C":"",dv.mem_free!=null?dv.mem_free+" % "+T("frei"):""].filter(x=>x).join(" · "))]:null])+
  card("Netzwerk","net-card",[["IP-Adresse",esc(nw.ip||"–")+cp(nw.ip)],nw.static!=null?["Modus",esc(T(nw.static?"Feste IP":"Automatisch (DHCP)"))]:null,["Gateway",esc(nw.gateway||"–")],
   ["DNS",esc((nw.dns||[]).join(", ")||"–")],["Erreichbar",[nw.https?`<span style="color:#56c271">HTTPS</span>`:"",nw.http?"HTTP":""].filter(x=>x).join(" · ")||"–"]])+
  card("Aktivität","jobs-card",[["Dienst aktiv",esc(ac.service_since?ago(ac.service_since):"–")+((dv.activity||{}).start_reason?`<br><span class="small">${esc(T("Start")+": "+T(dv.activity.start_reason))}</span>`:"")],["Gerätestart",esc(dt(ac.boot))],
   ["Letzter Druck",ac.last_print?esc(dt(ac.last_print.time)+(ac.last_print.who?" · "+ac.last_print.who:"")):"–"],["Anmeldung",ac.last_login?esc(dt(ac.last_login.time)+" · "+(ac.last_login.user||"")):"–"],
   ["Installiert",esc(ac.installed?dt(ac.installed).split(",")[0]:"–")],["Letztes Update",ac.last_update?esc(dt(ac.last_update.t).split(",")[0]+" · "+ac.last_update.to):"–"]])+
  card("Praxis","px-card",[["Praxis",esc(px.name||"–")],px.website?["Website",`<a href="${esc(px.website)}" target="_blank" rel="noopener">${esc(px.website.replace(/^https?:\/\//,""))}</a>`]:null,["Betreut von",esc(px.support||"–")],["Support",px.email?`<a href="mailto:${esc(px.email)}">${esc(px.email)}</a>`:"–"],["Telefon",esc(px.phone||"–")]]);
 const mob=MOB(),R=o.reach||{},seg=a=>{let v=a||[];if(mob){const x=[];for(let i=0;i<24;i++)x.push(Math.max(...v.slice(i*4,i*4+4)));v=x}return v.map(l=>`<i class="${l<0?"n":l>=2?"r":l===1?"w":""}"></i>`).join("")};
 const names=((S&&S.raw)||[]).filter(p=>p.language==="zpl").map(p=>p.name),mx=Math.max(1,...o.hours);
 const rc=$("reach-card");rc.hidden=false;rc.innerHTML=`<h2>${esc(T("Erreichbarkeit – letzte 24 Stunden"))}<span class="sp"></span><span class="lg"><span style="color:#56c271">■</span> ${esc(T("erreichbar"))} &nbsp; <span style="color:#e0a93b">■</span> ${esc(T("langsam"))} &nbsp; <span style="color:#e05252">■</span> ${esc(T("nicht erreichbar"))}</span></h2>
  <div class="rows">${names.map(n=>`<span>${esc(n)}</span><div class="rbar">${seg(R[n])}</div>`).join("")}${R.__gateway?`<span>${esc(T("Netz (Gateway)"))}</span><div class="rbar">${seg(R.__gateway)}</div>`:""}
  <span>${esc(T("Drucke / Std."))}</span><div class="jobs">${o.hours.map(v=>`<i style="height:${Math.max(2,v/mx*100)}%;${v?"":"opacity:.15"}" title="${v}"></i>`).join("")}</div>
  <div class="ax"><span>${esc(T("vor 24 Std."))}</span><span>${esc(T("vor 12 Std."))}</span><span>${esc(T("jetzt"))}</span></div></div>`}
/* 2.0.5: Exporte (CSV für Excel) – Knopf „Exportieren …“ in den Karten */
const EXP={"stats-card":["stats","Statistik"],"jobs-card":["jobs","Aufträge"],"pc-card":["pcs","Arbeitsplätze/PCs"],"raw-card":["printers","Drucker"],
 "audit-card":["audit","Aktivitätsprotokoll"],"al-card":["alerts","Benachrichtigungen"],"upd-card":["updates","Update-Verlauf"],"sc-card":["security","Sicherheitscheck"]};
function expInit(){document.querySelectorAll('a.btn[href*="/ui/api/"]').forEach(a=>{if(!a.querySelector("svg")&&!a.dataset.ic){a.dataset.ic=1;a.insertAdjacentHTML("afterbegin",ic("download"))}});Object.entries(EXP).forEach(([id,[w]])=>{const h=$(id)&&$(id).querySelector("h2");if(!h||h.querySelector(".exp"))return;
 const b=document.createElement("button");b.type="button";b.className="small exp";b.innerHTML=ic("download")+" "+esc(T("Exportieren …"));b.onclick=e=>{e.stopPropagation();expDlg(w)};
 const sp=h.querySelector(".sp");if(!sp){const x=document.createElement("span");x.className="sp";h.appendChild(x)}h.appendChild(b)})}
function expDlg(w){const lbl=(Object.values(EXP).find(x=>x[0]===w)||[w,w])[1],range=!["pcs","printers","security"].includes(w),iso=d=>d.toISOString().slice(0,10);
 const d=cfOpen(`<h3>${esc(T("Exportieren"))}: ${esc(T(lbl))}</h3><div class="bd">
  ${range?`<label class="fl" style="display:flex;flex-direction:column;gap:6px">${esc(T("Zeitraum"))}<select id="ex-r"><option value="7">${esc(T("Letzte 7 Tage"))}</option><option value="30" selected>${esc(T("Letzte 30 Tage"))}</option><option value="365">${esc(T("Letztes Jahr"))}</option><option value="all">${esc(T("Alles"))}</option><option value="own">${esc(T("Eigener Zeitraum …"))}</option></select></label>
  <div class="two" id="ex-own" hidden style="margin-top:10px"><label>${esc(T("Von"))}<input type="date" id="ex-f"></label><label>${esc(T("Bis"))}<input type="date" id="ex-t"></label></div>`:""}
  <p class="small">${esc(T("CSV-Datei für Excel (Semikolon, Umlaute korrekt). Enthält nie Druckinhalte, Auftragsnamen oder Passwörter."))}${w==="jobs"?" "+esc(T("Aufträge: die letzten 200 seit dem Start des Dienstes.")):""}</p></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="ex-go">${ic("download")} ${esc(T("Herunterladen"))}</button></div>`);
 const r=$("ex-r");if(r)r.onchange=()=>{$("ex-own").hidden=r.value!=="own"};
 $("ex-go").onclick=()=>{let f="",t="";if(r){if(r.value==="own"){f=$("ex-f").value;t=$("ex-t").value}else if(r.value!=="all"){const x=new Date();x.setDate(x.getDate()-(+r.value)+1);f=iso(x)}}
  const a=document.createElement("a");a.href="/ui/api/export?what="+w+(f?"&from="+f:"")+(t?"&to="+t:"");a.download="";document.body.appendChild(a);a.click();a.remove();d.close();toast(T("Export erstellt")+": "+T(lbl))}}
/* 2.0.5: Etikettengrösse – Vorlage des Portals automatisch mittig/verkleinert aufs Etikett */
function labHTML(name,dpi,v){const c=(S.label_cfg||{})[name]||{},w=(S.label_warn||{})[name],dp=parseFloat(dpi)||203,mm=x=>x?(Math.round(parseFloat(x)*25.4/dp*2)/2):"";
 const len=mm(v["zpl.label_length"]),pw=mm(v["ezpl.print_width"]);
 return `<h4>${esc(T("Etikettengrösse"))}</h4>${w?`<div class="alert">${esc(T("Portal schickt {0} (Rand {1}), im Drucker liegt {2}").replace("{0}",w.portal).replace("{1}",w.rand).replace("{2}",w.label))} – ${esc(T(w.action||""))}. ${esc(T("Am besten im Portal korrigieren."))}</div>`:""}
 <p class="hint">${esc(T("Länge misst der Zebra beim Kalibrieren selbst, die Breite nicht – darum hier die Breite der Etiketten eintragen."))} ${esc(T("Erkannt"))}: ${pw?esc(pw+" mm "+T("Druckbreite")):"–"} · ${len?esc(len+" mm "+T("Länge")):esc(T("Länge unbekannt – Kalibrieren"))}</p>
 <div class="two"><label>${esc(T("Etikettenbreite (mm)"))}<input id="lb-w" type="number" min="0" max="120" step="0.5" value="${esc(c.label_w_mm||"")}" placeholder="${esc(pw||"")}"></label>
 <label title="${esc(T("Automatisch: mittig setzen und bei Bedarf verkleinern, Barcodes bleiben scharf"))}">${esc(T("Wenn die Vorlage nicht passt"))}<select id="lb-fit" onchange="$('lb-fixbox').hidden=this.value!=='fixed'">${[["fixed","Festes Format (empfohlen)"],["auto","Automatisch anpassen"],["warn","Nur warnen"],["off","Aus – unverändert drucken"]].map(([k,l])=>`<option value="${k}"${(c.label_fit||"auto")===k?" selected":""}>${esc(T(l))}</option>`).join("")}</select></label>
 <label>${esc(T("Feinabgleich links/rechts (mm)"))}<input id="lb-x" type="number" min="-10" max="10" step="0.5" value="${esc(c.shift_x_mm||"0")}"></label>
 <label>${esc(T("Feinabgleich oben/unten (mm)"))}<input id="lb-y" type="number" min="-10" max="10" step="0.5" value="${esc(c.shift_y_mm||"0")}"></label></div>
 <div id="lb-fixbox"${(c.label_fit||"auto")==="fixed"?"":" hidden"}><p class="hint">${esc(T("Jeder Auftrag wird so gesetzt – egal, was im Portal eingestellt ist. Werte wie im Portal unter „Etiketten Voreinstellungen“."))}</p>
 <div class="four">${["Breite (mm)","Höhe (mm)","Rand links (mm)","Rand oben (mm)"].map((l,i)=>`<label>${esc(T(l))}<input id="lb-f${i}" type="number" min="0" max="300" step="0.5" value="${esc((c.fix_mm||"55,31,3,3").split(",")[i]||"")}"></label>`).join("")}</div></div>
 <div class="btns" style="margin-top:10px"><button type="button" onclick='labSave(${J(name)})'>${esc(T("Etikettengrösse speichern …"))}</button></div>`}
async function labSave(name){const c=(S.label_cfg||{})[name]||{},n={width:$("lb-w").value,fit:$("lb-fit").value,shift_x:$("lb-x").value||"0",shift_y:$("lb-y").value||"0"};
 if(n.fit==="fixed")n.fix=[0,1,2,3].map(i=>$("lb-f"+i).value||"0").join(",");
 if(!await cfChange("Etikettengrösse",[["Etikettenbreite (mm)",c.label_w_mm||"",n.width],["Wenn die Vorlage nicht passt",c.label_fit||"auto",n.fit],...(n.fit==="fixed"?[["Festes Format (B,H,links,oben)",c.fix_mm||"",n.fix]]:[]),["Feinabgleich links/rechts (mm)",c.shift_x_mm||"0",n.shift_x],["Feinabgleich oben/unten (mm)",c.shift_y_mm||"0",n.shift_y]]))return;
 try{await api("/ui/api/printers/label",{name,...n});toast(T("Etikettengrösse gespeichert")+": "+name);await load()}catch(e){toast(e.message,false)}}
async function openZebra(name){ZN=name;$("z-title").textContent="Zebra verwalten: "+name;$("z-save").hidden=true;$("z-body").innerHTML='<p class="empty">Verbinde mit dem Drucker…</p>';zdlg.showModal();
 const d=await api("/ui/api/zebra?name="+encodeURIComponent(name)).catch(e=>({reachable:false,error:e.message}));
 $("z-save").hidden=!d.reachable;
 if(!d.reachable){$("z-body").innerHTML=`<div class="alert bad">Drucker nicht erreichbar: ${esc(d.error||"")}</div>`;return}
 const st=d.status,v=Object.fromEntries(d.vars.map(x=>[x.key,x.value])),i=d.info||{};
 const stat=!st?`<div class="alert">Status nicht verfügbar</div>`:st.problems.length?`<div class="alert bad">${ic("warn")} ${esc(st.problems.join(" · "))}</div>`:`<div class="alert ok">${ic("check")} Bereit</div>`;
 const num=x=>x?String(parseFloat(x)):"";const pm=(v["ezpl.print_method"]||"").toLowerCase(),mt=(v["ezpl.media_type"]||"").toLowerCase();
 $("z-body").innerHTML=`${stat}<div class="kv"><span>Modell</span><span>${esc(i.model||"–")}</span><span>Firmware</span><span>${esc(i.firmware||v["appl.name"]||"–")}</span>
 <span>Auflösung</span><span>${esc(i.dpi||"–")} dpi</span>${d.vars.filter(x=>x.value&&!["appl.name"].includes(x.key)).map(x=>`<span>${esc(x.label)}</span><span>${esc(x.value)}</span>`).join("")}</div>
 ${labHTML(name,i.dpi||v["dpi"],v)}
 <h4>Aktionen</h4><div class="acts">${[["calibrate","Kalibrieren"],["feed","Vorschub"],["config","Konfig-Etikett"],["pause","Pause"],["resume","Fortsetzen"],["cancel","Aufträge löschen"],["reset","Neustart"]]
  .map(([a,l])=>`<button type="button" onclick='zAction("${a}")'>${l}</button>`).join("")}</div>
 <h4>Einstellungen</h4><div class="two">
 <label>Druckdichte (0–30)<input id="z-dark" type="number" min="0" max="30" value="${esc(num(v["print.tone"]))}"></label>
 <label>Geschwindigkeit (ips)<input id="z-speed" type="number" min="1" max="14" value="${esc(num(v["media.speed"]))}"></label>
 <label>Druckverfahren<select id="z-method"><option value="">unverändert</option><option value="direct" ${pm.includes("direct")?"selected":""}>Thermodirekt</option><option value="transfer" ${pm.includes("trans")?"selected":""}>Thermotransfer</option></select></label>
 <label>Medium<select id="z-media"><option value="">unverändert</option><option value="gap" ${mt.includes("gap")||mt.includes("web")?"selected":""}>Etiketten mit Lücke</option><option value="mark" ${mt.includes("mark")?"selected":""}>Schwarze Markierung</option><option value="continuous" ${mt.includes("cont")?"selected":""}>Endlos</option></select></label>
 <label>Druckbreite (Punkte)<input id="z-width" type="number" value="${esc(v["ezpl.print_width"]||"")}"></label>
 <label>Etikettenlänge (Punkte)<input id="z-len" type="number" placeholder="unverändert"></label></div>
 <h4>ZPL-/SGD-Konsole <button type="button" class="small" onclick="zHelp()" title="Nützliche Befehle">ⓘ Befehle</button></h4><textarea id="z-cmd" rows="3" placeholder='z.B. ! U1 getvar "ip.addr"'></textarea>
 <div><button type="button" onclick="zSend()">Senden</button></div><pre id="z-out" style="display:none"></pre>`}
/* 2.0.9: nützliche Befehle zum Übernehmen bzw. Kopieren – nur lesende oder harmlose Befehle sind direkt übernehmbar */
const ZHELP=[["Abfragen",[["! U1 getvar \"ip.addr\"","IP-Adresse"],["! U1 getvar \"device.unique_id\"","Seriennummer"],["! U1 getvar \"appl.name\"","Firmware"],
 ["! U1 getvar \"ezpl.print_width\"","Druckbreite (Punkte)"],["! U1 getvar \"zpl.label_length\"","Etikettenlänge (Punkte)"],["! U1 getvar \"print.tone\"","Druckdichte"],
 ["! U1 getvar \"odometer.total_print_length\"","Gedruckte Länge"],["~HS","Status (Papier, Klappe, Pause)"],["~HI","Modell und Auflösung"]]],
 ["Etiketten",[["~JC","Medien kalibrieren (Etikettenlänge neu messen)"],["~PH","Ein Etikett vorschieben"],["~PS","Fortsetzen (Pause aufheben)"],["~WC","Konfigurationsetikett drucken"]]],
 ["Vorsicht",[["~JA","Alle Aufträge im Drucker löschen"],["! U1 setvar \"ezpl.media_type\" \"gap/notch\"","Etiketten mit Lücke (dauerhaft)"],["^XA^JUS^XZ","Einstellungen im Drucker speichern"]]]];
function zHelp(){cfOpen(`<h3>${esc(T("Nützliche Befehle"))}</h3><div class="bd zhelp">${ZHELP.map(([g,l])=>`<h4>${esc(T(g))}</h4><table>${l.map(([c,d])=>`<tr><td><code>${esc(c)}</code></td><td class="small">${esc(T(d))}</td>
 <td class="act"><button class="small" onclick='zUse(${J(c)})'>${esc(T("Übernehmen"))}</button><button class="small" onclick='copyTxt(${J(c)},this)'>${esc(T("Kopieren"))}</button></td></tr>`).join("")}</table>`).join("")}
 <p class="hint">${esc(T("„Vorsicht“: ändert den Drucker dauerhaft. Antworten erscheinen unter dem Senden-Knopf."))}</p></div>
 <div class="ft"><button onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button></div>`)}
function zUse(c){$("cf-dlg").close();const e=$("z-cmd");if(e){e.value=c;e.focus()}}
async function zAction(a){if(["cancel","reset"].includes(a)&&!await cfAsk("Befehl an den Drucker",a==="reset"?"Drucker zurücksetzen?":"Aufträge im Drucker abbrechen?","Ausführen",true))return;try{await api("/ui/api/zebra/action",{name:ZN,action:a});toast("Befehl gesendet")}catch(e){toast(e.message,false)}}
async function zSave(){if(!await cfAsk("Druckereinstellungen speichern",T("Die Einstellungen werden an {0} gesendet und im Drucker dauerhaft gespeichert.").replace("{0}",ZN),"Speichern"))return;try{await api("/ui/api/zebra/settings",{name:ZN,darkness:$("z-dark").value,speed:$("z-speed").value,method:$("z-method").value,media:$("z-media").value,width:$("z-width").value,length:$("z-len").value});toast("Einstellungen gespeichert")}catch(e){toast(e.message,false)}}
async function zSend(){try{const r=await api("/ui/api/zebra/send",{name:ZN,zpl:$("z-cmd").value});const o=$("z-out");o.style.display="block";o.textContent=r.reply||"(keine Antwort)"}catch(e){toast(e.message,false)}}
// ---- Suche ----
/* 2.1.5 (Punkt 27): Suche im eigenen Fenster wie ein Installer – suchen, auswählen, hinzufügen, fertig */
let FS=null;
async function startSearch(){
 FS={view:"list",sel:{},name:{},extra:[],res:[],off:false};const d=$("fs-dlg");d.oncancel=e=>{e.preventDefault();fsClose()};
 D={running:true,results:[],networks:[],progress:0,total:0,step:"usb"};fsRender();if(!d.open)d.showModal();
 try{await api("/ui/api/discover",{subnets:$("s-net").value})}
 catch(e){if(!/bereits eine Suche/.test(e.message)){D={running:false,finished:"x",results:[],networks:[],error:e.message};return fsRender()}}
 poll()}
async function poll(){clearTimeout(pollT);const f=FS;let x;try{x=await api("/ui/api/discover")}catch(e){x={...(D||{results:[],networks:[]}),running:false,finished:"x",error:e.message}}
 if(f!==FS)return;D=x;$("s-btn").disabled=D.running;
 renderResults(D.results,D.running?`${esc(T("Suche läuft …"))}`:(D.finished?`${D.results.length} Gerät(e) gefunden.`:""));
 if(FS)fsRender();if(D.running)pollT=setTimeout(poll,600);else if(D.finished)load()}
async function fsClose(){if(FS&&FS.view==="add")return;const run=D&&D.running;clearTimeout(pollT);FS=null;$("fs-dlg").close();$("s-btn").disabled=false;
 if(run){try{await api("/ui/api/discover/cancel",{})}catch(e){}poll()}}
const fsList=()=>[...D.results,...FS.extra.filter(e=>!D.results.some(d=>d.key===e.key))];
const fsUris=d=>{const u=d.uris||{};return u.ipps||u.ipp||""};
/* Haken möglich: Etikettendrucker direkt; Büro-Drucker nur mit eingeschaltetem CUPS und IPP. Alles andere über „Einrichten …“ */
/* d.win: in Windows eingerichteter Drucker – nur auswählen, Name bleibt wie in Windows */
const fsKind=d=>d.configured?"":d.win?"win":d.label&&d.suggest==="raw"?"raw":d.office&&S.lpadmin&&S.cups_enabled&&fsUris(d)?"cups":"";
function fsName(d,i){if(d.win)return d.win;if(FS.name[d.key]!=null)return FS.name[d.key];
 const used=new Set([...allNames(),...Object.entries(FS.name).filter(x=>x[0]!==d.key).map(x=>x[1])].map(x=>x.toLowerCase())),b=d.suggested_name||"Drucker";
 let n=b,k=2;while(used.has(n.toLowerCase()))n=b+"_"+k++;return FS.name[d.key]=n}
function fsRow(d){const k=fsKind(d);if(k&&FS.sel[d.key]===undefined)FS.sel[d.key]=k==="raw"&&!d.note;
 const on=k&&FS.sel[d.key],J1=J(d.key),ad=d.win?d.office!=="Windows"?d.office:"Windows":d.ip||d.device||(d.conn==="usb"?"USB":""),how=d.win?"Windows":d.note&&d.device?"Windows":d.device||/^usb/.test(d.conn||"")?"USB":T("Netzwerk");
 return `<div class="fs-r${d.configured||(d.win&&d.note)?" off":""}"><label class="fs-m">${k?`<input type="checkbox"${on?" checked":""} onchange="fsSel(${J1},this.checked)">`:`<span class="fs-i">${ic(d.configured?"check":"printer")}</span>`}
  <span class="fs-t"><b>${esc(d.title)}</b><span class="small">${esc(ad===how?how:how+" · "+ad)}${d.note?` · ${esc(T(d.note))}`:""}${d.configured?` · ${esc(T("bereits eingerichtet"))}: ${esc(d.configured)}`:""}</span></span></label>
  ${on&&k!=="win"?`<label class="fs-n"><span class="small">${esc(T("Name"))}</span><input maxlength="60" autocomplete="off" spellcheck="false" value="${esc(fsName(d))}" data-k="${esc(d.key)}" oninput="FS.name[this.dataset.k]=this.value;fsFoot()"></label>`:""}
  ${!k&&!d.configured?`<button onclick="fsSetup(${J1})">${esc(T("Einrichten …"))}</button>`:""}</div>`}
function fsSel(k,v){FS.sel[k]=v;fsRender(true)}
function fsSetup(k){const d=fsList().find(x=>x.key===k);fsClose();openAdd(d)}
const fsPicked=()=>fsList().filter(d=>fsKind(d)&&FS.sel[d.key]);
function fsBar(p,title,sub,cls){return `<div class="fs-p ${cls||""}"><div class="up-h"><b>${esc(title)}</b><span>${p==null?"":p+" %"}</span></div><div class="up-bar"><div style="width:${p==null?100:p}%"></div></div><div class="small">${esc(sub)}</div></div>`}
function fsPct(){if(!D.running)return 100;const p=D.total?Math.floor(96*Math.min(1,D.progress/D.total)):2;FS.pct=Math.max(FS.pct||2,p);return FS.pct}
/* Kopf mit Schritten wie im Installer */
function fsHead(n){const st=["Suchen","Auswählen","Hinzufügen","Fertig"];
 return `<div class="fs-h"><h3>${esc(T("Drucker suchen"))}</h3><ol>${st.map((x,i)=>`<li class="${i<n?"ok":i===n?"on":""}">${esc(T(x))}</li>`).join("")}</ol></div>`}
/* Nur neu zeichnen, wenn sich etwas geändert hat – sonst verliert das Namensfeld beim Tippen den Cursor */
function fsRender(force){if(!FS||FS.view!=="list")return;const d=$("fs-dlg"),l=fsList(),sig=JSON.stringify([l.map(x=>[x.key,x.title,x.configured,x.suggest]),D.running,D.error,FS.sel]);
 if(!$("fs-top"))d.innerHTML=`<div id="fs-top"></div><div class="bd"><div id="fs-bar"></div><div id="fs-l"></div></div><div class="ft" id="fs-ft"></div>`;
 $("fs-top").innerHTML=fsHead(D.running?0:1);
 const nets=(D.networks||[]).join(", "),z=l.filter(x=>x.label),neu=z.filter(x=>!x.configured).length,
  step=D.step==="usb"?T("USB-Anschlüsse werden geprüft"):D.step==="info"?T("Modelle werden abgefragt"):T("Netzwerk {0} wird geprüft").replace("{0}",nets||"…");
 const fin=neu===1?T("1 neuer Etikettendrucker gefunden"):neu?T("{0} neue Etikettendrucker gefunden").replace("{0}",neu):T(z.length?"Keine weiteren Etikettendrucker gefunden":"Kein Etikettendrucker gefunden");
 $("fs-bar").innerHTML=D.error?`<div class="alert bad">${esc(T("Suche fehlgeschlagen"))}: ${esc(T(D.error))}</div>`:D.running?fsBar(fsPct(),T("Drucker werden gesucht"),step):fsBar(null,fin,nets?T("Durchsucht: {0} und USB").replace("{0}",nets):T("Durchsucht: USB"),neu?"ok":"");
 if(!force&&sig===FS.sig)return fsFoot();FS.sig=sig;
 const of=l.filter(x=>!x.label&&x.office),ot=l.filter(x=>!x.label&&!x.office),
  open={};document.querySelectorAll("#fs-l details").forEach(e=>open[e.id]=e.open);
 const grp=(id,t,a)=>a.length?`<details id="${id}"${open[id]?" open":""}><summary>${esc(T(t))} (${a.length})</summary>${a.map(fsRow).join("")}</details>`:"";
 const more=`<div class="row fs-ip"><label>${esc(T("IP-Adresse des Druckers"))}<input id="fs-ip" inputmode="decimal" autocomplete="off" placeholder="192.168.1.50" value="${esc(($("fs-ip")||{}).value||"")}" onkeydown="if(event.key==='Enter')fsProbe()"></label>
   <button id="fs-pb" onclick="fsProbe()">${esc(T("Prüfen"))}</button><button onclick="fsClose();openAdd({suggest:'raw'})">${esc(T("Manuell hinzufügen…"))}</button></div><div class="small" id="fs-pm"></div>`;
 const none=!D.running&&!z.length?`<ul class="fs-tip"><li>${esc(T("Ist der Drucker eingeschaltet?"))}</li><li>${esc(T("Ist er am gleichen Netzwerk oder per USB angeschlossen?"))}</li><li>${esc(T("Ist er in einem anderen Netz, die IP-Adresse unten eingeben."))}</li></ul>`:"";
 const ae=document.activeElement,fk=ae&&ae.dataset?ae.dataset.k:null,fp=fk?ae.selectionStart:0;
 $("fs-l").innerHTML=z.map(fsRow).join("")+none+grp("fs-of","Büro-/Dokumentdrucker",of)+grp("fs-ot","Andere Geräte",ot)+(D.running?"":`<details id="fs-mo"${open["fs-mo"]||(!z.length&&open["fs-mo"]===undefined)?" open":""}><summary>${esc(T("Drucker nicht dabei?"))}</summary>${more}</details>`);
 if(fk){const e=[...document.querySelectorAll("#fs-l input[data-k]")].find(x=>x.dataset.k===fk);if(e){e.focus();e.setSelectionRange(fp,fp)}}
 fsFoot()}
function fsFoot(){if(!FS||FS.view!=="list")return;const p=fsPicked(),nm=p.map(d=>fsName(d).trim()),low=nm.map(x=>x.toLowerCase()),have=allNames().map(x=>x.toLowerCase());
 const bad=nm.some(x=>!x)?T("Name fehlt"):low.some((x,i)=>low.indexOf(x)!==i||have.includes(x))?T("Jeder Drucker braucht einen eigenen Namen"):"";
 const h=`<span class="small fs-e">${esc(bad)}</span>`+(D.running?`<button onclick="fsClose()">${esc(T("Abbrechen"))}</button>`
   :`<button onclick="fsClose()">${esc(T("Schliessen"))}</button><button onclick="startSearch()">${ic("refresh")} ${esc(T("Nochmals suchen"))}</button>`)
  +(p.length||!D.running?`<button class="pri" ${p.length&&!bad&&!D.running?"":"disabled"} onclick="fsAdd()">${esc(p.length===1?T("1 Drucker hinzufügen"):p.length?T("{0} Drucker hinzufügen").replace("{0}",p.length):T("Hinzufügen"))}</button>`:"");
 if($("fs-ft").dataset.h!==h){$("fs-ft").dataset.h=h;$("fs-ft").innerHTML=h}}
async function fsProbe(){const ip=$("fs-ip").value.trim(),m=$("fs-pm"),b=$("fs-pb");if(!ip)return;b.disabled=true;m.textContent=T("Prüfe …");const f=FS;
 try{const d=(await api("/ui/api/probe",{ip})).device;if(f!==FS)return;
  if(!d.reachable)m.textContent=T("Drucker nicht erreichbar – eingeschaltet? Netzwerkkabel? IP richtig?");
  else{FS.extra=[...FS.extra.filter(x=>x.key!==d.key),d];fsRender(true);const n=$("fs-pm");if(n)n.textContent=T("Gefunden: {0}").replace("{0}",d.title)}}
 catch(e){m.textContent=e.message}finally{const x=$("fs-pb");if(x)x.disabled=false}}
async function fsAdd(){const todo=fsPicked().map(d=>({d,kind:fsKind(d),name:fsName(d).trim(),st:""}));if(!todo.length)return;FS.view="add";FS.res=todo;let i=0;
 for(const t of todo){t.st="run";fsAddView(i/todo.length*100,t);
  try{const def=t.kind==="raw"&&!S.defaults.label&&!todo.some(x=>x.def)?"label":"";
   if(t.kind==="raw"){const r=await api("/ui/api/printers/add",{name:t.name,conn:t.d.device?"usb":"network",ip:t.d.ip||"",port:t.d.raw_port||9100,device:t.d.device||"",usb_id:t.d.usb_id||"",model:t.d.model||"",language:"zpl",dpi:"auto",set_default:def});
    t.msg=r.printer.dpi+" dpi";t.def=def}
   else{const r=await api("/ui/api/cups/add",{name:t.name,uri:t.kind==="win"?"windows":fsUris(t.d),model:"everywhere",description:t.d.title||"",location:"",set_default:""});t.name=r.name||t.name}
   t.st="ok"}catch(e){t.st="bad";t.msg=e.message}
  i++}
 fsAddView(100,null);FS.view="done";fsDone();try{await load()}catch(e){}if(FS&&FS.view==="done"&&$("fs-dl"))$("fs-dl").innerHTML=fsDl()}
const fsDl=()=>`${esc(T("Standard-Etikettendrucker"))}<select onchange="fsDef(this)">${opts(S.defaults.label,esc(T("– keiner –")),false)}</select>`;
const fsStat=t=>`<div class="fs-r"><span class="fs-i ${t.st}">${t.st==="ok"?ic("check"):t.st==="bad"?ic("x"):t.st==="run"?"…":ic("printer")}</span><span class="fs-t"><b>${esc(t.name)}</b><span class="small">${esc(t.d.title)}${t.msg?" · "+esc(T(t.msg)):""}</span></span>`;
function fsAddView(p,t){$("fs-top").innerHTML=fsHead(2);$("fs-bar").innerHTML=fsBar(Math.round(p),T("Drucker werden hinzugefügt"),t?t.name:"");$("fs-l").innerHTML=FS.res.map(x=>fsStat(x)+"</div>").join("");
 $("fs-ft").dataset.h="";$("fs-ft").innerHTML=`<button class="pri" disabled>${esc(T("Bitte warten …"))}</button>`}
function fsDone(){if(!FS)return;const ok=FS.res.filter(t=>t.st==="ok"),bad=FS.res.length-ok.length,raw=ok.filter(t=>t.kind==="raw");
 $("fs-top").innerHTML=fsHead(3);
 $("fs-bar").innerHTML=fsBar(null,bad?T("{0} von {1} Druckern hinzugefügt").replace("{0}",ok.length).replace("{1}",FS.res.length):T(ok.length===1?"Drucker hinzugefügt":"Alle Drucker hinzugefügt"),bad?T("Fehler stehen beim Drucker."):T("LinPrint kann jetzt drucken."),bad?"bad":"ok");
 $("fs-l").innerHTML=FS.res.map(t=>fsStat(t)+(t.st==="ok"&&t.kind==="raw"?`<button onclick="fsTest(${J(t.name)},this)">${esc(T("Testetikett"))}</button>`:"")+"</div>").join("")
  +(raw.length?`<label class="fs-d" id="fs-dl"></label>`:"");
 $("fs-ft").innerHTML=`${bad?`<button onclick="fsRetry()">${esc(T("Fehlgeschlagene nochmals versuchen"))}</button>`:`<button onclick="startSearch()">${esc(T("Weitere suchen"))}</button>`}<button class="pri focus" onclick="fsClose()">${esc(T("Fertig"))}</button>`}
function fsRetry(){const ok=new Set(FS.res.filter(t=>t.st==="ok").map(t=>t.d.key));ok.forEach(k=>FS.sel[k]=false);FS.view="list";$("fs-ft").dataset.h="";poll();fsRender(true)}
async function fsTest(n,b){b.disabled=true;try{await api("/ui/api/test",{printer:n,type:"zpl"});b.textContent=T("Gesendet")+" ✓"}catch(e){toast(e.message,false)}b.disabled=false}
async function fsDef(e){try{await api("/ui/api/defaults",{label:e.value});toast(T("Gespeichert"));load()}catch(x){toast(x.message,false)}}
function renderResults(list,head){RES=list;if(!head&&!list.length){$("s-res").innerHTML="";return}
 /* 2.0.9: Etikettendrucker und Büro-/Dokumentdrucker klar getrennt (Zebra erschien in der CUPS-Suche) */
 const row=(d)=>{const i=RES.indexOf(d);return `<tr><td><b>${esc(d.title)}</b>${d.label?'<span class="badge lab">Zebra/Etikett</span>':""}${d.office?`<span class="badge">${esc(d.office)} · ${esc(T("Büro"))}</span>`:""}<div class="small">${esc(d.name&&d.name!==d.title?d.name:"")} ${esc(d.host||"")}</div></td>
 <td>${esc(d.ip||d.device||(d.conn==="usb"?"USB (CUPS)":""))}<div class="small">${d.ports.length?"Ports "+d.ports.join(", "):""}</div></td>
 <td class="small">${esc(d.sources.join(", "))}</td>
 <td class="act">${d.configured?`<span class="badge on">eingerichtet: ${esc(d.configured)}</span>`:`<button class="pri" onclick="openAdd(RES[${i}])">Hinzufügen…</button>`}</td></tr>`};
 const grp=[[T("Etikettendrucker (Zebra)"),list.filter(d=>d.label)],[T("Büro-/Dokumentdrucker"),list.filter(d=>!d.label&&d.office)],
  [T("Andere Geräte"),list.filter(d=>!d.label&&!d.office)]].filter(g=>g[1].length);
 $("s-res").innerHTML=`<p class="small">${head}</p>`+grp.map(([t,l])=>`<h4 class="sgrp">${esc(t)} <span class="small">(${l.length})</span></h4>`+table(l,row,["Gerät","Adresse","Gefunden über"])).join("")}
async function probe(){const ip=$("s-ip").value.trim();if(!ip)return;try{const r=await api("/ui/api/probe",{ip});const d=r.device;
 if(!d.reachable){toast(`${ip}: keine Druckerports erreichbar`,false);return}renderResults([d],"Ergebnis für "+esc(ip)+":")}catch(e){toast(e.message,false)}}
// ---- Hinzufügen ----
const radio=n=>document.querySelector(`input[name=${n}]:checked`).value;
function setKind(){const k=radio("kind"),c=radio("conn");$("k-raw").style.display=k==="raw"?"grid":"none";$("k-cups").style.display=k==="cups"?"grid":"none";
 $("c-net").style.display=c==="network"?"grid":"none";$("c-usb").style.display=c==="usb"?"flex":"none";if(c==="usb"&&!USB)loadUsb();
 $("f-hint").textContent=k==="raw"?"Für Zebra-Drucker (ZD410, ZD411, ZD421, …). Die Auflösung wird automatisch vom Drucker gelesen.":"Für Büro-/Dokumentdrucker. „Driverless“ passt für die meisten neueren Geräte."}
function setModels(list,sel){$("f-model").innerHTML=[{model:"everywhere",desc:"Driverless (IPP Everywhere / AirPrint) – empfohlen"},{model:"raw",desc:"Raw – Daten unverändert"},...list]
 .map(d=>`<option value="${esc(d.model)}" ${d.model===sel?"selected":""}>${esc(d.desc||d.model)}</option>`).join("")}
async function drivers(){const q=$("f-dq").value.trim();if(!q)return;try{const r=await api("/ui/api/drivers?q="+encodeURIComponent(q));
 setModels(r.drivers,r.drivers[0]&&r.drivers[0].model);toast(r.drivers.length+" Treiber gefunden",!!r.drivers.length)}catch(e){toast(e.message,false)}}
let ADD={};
async function winAdd(d){try{await api("/ui/api/cups/add",{name:d.win,uri:"windows"});toast("✓ "+T("Drucker hinzugefügt")+" – "+d.win);await load();poll()}catch(e){toast(e.message,false)}}
function openAdd(d){ADD=d||{};if(ADD.win)return winAdd(ADD);const cupsOk=S.lpadmin&&S.cups_enabled;
 if(d.office&&!cupsOk&&d.suggest!=="raw")return cfAsk("Büro-/Dokumentdrucker",T("{0} ist ein Büro-/Dokumentdrucker. Dafür braucht LinPrint CUPS – unter Drucker → Büro-/Dokumentdrucker einschalten bzw. installieren.").replace("{0}",d.title),"Dorthin wechseln").then(o=>o&&pgShow("sys-card",true));
 const raw=d.suggest==="raw"||!cupsOk||(!(d.ip||d.uri)&&d.suggest!=="cups");
 document.querySelector(`input[name=kind][value=${raw?"raw":"cups"}]`).checked=true;
 document.querySelector(`input[name=conn][value=${d.device?"usb":"network"}]`).checked=true;
 document.querySelector("input[name=kind][value=cups]").disabled=!cupsOk;
 $("f-name").value=d.suggested_name||"";$("f-ip").value=d.ip||"";$("f-port").value=d.raw_port||9100;USB=null;$("f-test").textContent="";
 $("f-dev").innerHTML=d.device?`<option>${esc(d.device)}</option>`:"";
 $("f-lang").value=(d.label||d.device||!d.ip)?"zpl":"passthrough";$("f-dpi").value="auto";
 const u=d.uris||{};$("f-uri").value=u.ipps||u.ipp||u.usb||u.dnssd||u.socket||u.lpd||"";
 $("f-uris").innerHTML=Object.values(u).map(x=>`<option value="${esc(x)}">`).join("");setModels([],"everywhere");
 $("f-dq").value=(d.model||"").split(/[ ,]/).slice(0,2).join(" ");$("f-desc").value=d.title||"";$("f-loc").value="";
 $("f-def").value=(d.label&&!S.defaults.label)?"label":"";$("dlg-title").textContent=d.title?"Hinzufügen: "+d.title:"Drucker manuell hinzufügen";setKind();dlg.showModal()}
/* Punkt 23: in der vereinfachten Ansicht nur hinzufügen, wenn der Drucker erreichbar ist – Prüfschritte sichtbar */
async function reachSteps(){const ip=$("f-ip").value.trim(),port=$("f-port").value.trim()||"9100",e=$("f-test");
 const st=[[T("Adresse eingegeben"),!!ip]];const draw=(x)=>e.innerHTML=`<ol class="chk-steps">${x.map(([t,v])=>`<li class="${v===true?"ok":v===false?"bad":"run"}">${v===true?ic("check"):v===false?ic("x"):"…"} ${esc(t)}</li>`).join("")}</ol>`;
 if(!ip){draw(st);return false}st.push([T("Netzwerk: Drucker antwortet auf Port {0}").replace("{0}",port),null]);draw(st);
 let d=null;try{d=(await api("/ui/api/probe",{ip:ip+":"+port})).device}catch(x){}
 st[1][1]=!!(d&&d.reachable);if(!st[1][1]){st.push([T("Drucker nicht erreichbar – eingeschaltet? Netzwerkkabel? IP richtig?"),false]);draw(st);return false}
 st.push([d.model?T("Drucker erkannt: {0}").replace("{0}",d.model):T("Drucker antwortet (Modell unbekannt)"),true]);draw(st);
 if(d.model&&!$("f-name").value)$("f-name").value=d.suggested_name||"";return true}
async function submitAdd(){const k=radio("kind"),b=$("f-ok");
 if(k==="raw"&&radio("conn")!=="usb"&&document.body.classList.contains("simple")&&!(await reachSteps()))return toast(T("Drucker nicht erreichbar – nicht hinzugefügt"),false);
 b.disabled=true;b.textContent="Wird eingerichtet…";
 try{const def=$("f-def").value;
  if(k==="raw"){const r=await api("/ui/api/printers/add",{name:$("f-name").value,conn:radio("conn"),ip:$("f-ip").value,port:$("f-port").value,device:$("f-dev").value,
   usb_id:ADD.usb_id||"",model:ADD.model||"",language:$("f-lang").value,dpi:$("f-dpi").value,set_default:def});toast(`✓ ${T("Drucker hinzugefügt")} – ${r.printer.name||$("f-name").value} (${r.printer.dpi} dpi)`)}
  else{const r=await api("/ui/api/cups/add",{name:$("f-name").value,uri:$("f-uri").value,model:$("f-model").value,description:$("f-desc").value,location:$("f-loc").value,set_default:def});toast("Angelegt als "+r.name)}
  dlg.close();await load();if(D&&D.results.length&&!D.running)poll()}catch(e){toast(e.message,false)}finally{b.disabled=false;b.textContent="Hinzufügen"}}
/* ================= 2.0.2: Navigation, Glocke, Funktionen, Info, Web-Konsole ================= */
IC.trash='<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>';
IC.bell='<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>';
IC.gray='<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor"/>';
IC.copy='<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>';
const SMALL=()=>!matchMedia("(min-width:1200px)").matches;
/* ---- Vereinfacht | Erweitert ---- */
$("b-mode").addEventListener("click",e=>{const b=e.target.closest("button");if(b&&!b.classList.contains("on"))toggleMode()});
/* ---- Seitenmodus (erweiterte Ansicht, alle Bildschirme): links/unten gewählt = eine Seite mit Reitern ---- */
function pgOn(){return !document.body.classList.contains("simple")}
function pgLoad(id){const L={"doc-card":()=>loadDoctor().catch(()=>{}),"info-card":loadInfo,"net-card":loadNet,"pc-card":loadPcs,"log-card":loadLogs,"usr-card":()=>usrLoad(),
  "dbgn-card":()=>{dbgLoad();dbgPage()},"dbgl-card":dbgPage,"dbgc-card":dbgPage,"dbgt-card":dbgPage,"fx-card":()=>loadMaint().catch(()=>{})};
 if(L[id])L[id]();if(["sc-card","rmm-card","ca-card","tls-card","sec-card","fx-card"].includes(id))loadSec()}
function pgFind(sel){if(sel&&/^g\d+$/.test(sel)&&NAV[+sel.slice(1)])return [+sel.slice(1),null,null];
 const el=sel&&$(sel);if(el){for(let g=0;g<NAV.length;g++)for(const [x] of NAV[g][1]){const c=$(x);if(x===sel)return [g,x,null];if(c&&c.contains(el))return [g,x,sel]}}
 return [0,null,null]}
/* Reiter, die gerade nicht gelten: Büro-Drucker (CUPS) erst, wenn unter Funktionen eingeschaltet */
function navOff(id){return (id==="sys-card"&&!(S&&S.cups&&S.cups_enabled))||(id==="usr-card"&&!(S&&S.users_on))}
function pgTab(g,id){let m={};try{m=JSON.parse(localStorage.getItem("lp-tab")||"{}")}catch(e){}
 if(id===undefined)return NAV[g][1].some(x=>x[0]===m[g]&&!navOff(x[0]))?m[g]:NAV[g][1].find(x=>!navOff(x[0]))[0];m[g]=id;try{localStorage.setItem("lp-tab",JSON.stringify(m))}catch(e){}}
let PG_CUR=null,PG_G=0;
function pgShow(sel,push){const b=document.body;b.classList.toggle("pages",pgOn());if(!pgOn()){PG_CUR=null;if(push&&sel&&$(sel)){catOpenFor($(sel));$(sel).scrollIntoView({behavior:"smooth"});pgLoad(sel)}return}
 let [g,id,inner]=pgFind(sel);if(navHid(g)&&NAV[g][4]==="dbg"){g=0;id=null;inner=null}if(!id||navOff(id)){id=pgTab(g);inner=null}pgTab(g,id);PG_G=g;
 document.querySelectorAll("main .cat").forEach(c=>{const on=+c.dataset.g===g;c.classList.toggle("pg-on",on);c.classList.toggle("one",on);c.classList.remove("closed")});
 NAV.forEach(([,it],gi)=>it.forEach(([x])=>{const el=$(x);if(el)el.classList.toggle("pg-hide",gi===g&&x!==id)}));
 {const oc=$("ov-card"),o4=$("ov4"),rc=$("reach-card");if(oc&&o4&&o4.previousElementSibling!==oc){oc.after(o4);if(rc)o4.after(rc)}}
 ["ov4","reach-card"].forEach(x=>{const el=$(x);if(el)el.classList.toggle("pg-hide",id!=="ov-card")});
 if(id==="spv-card"&&(id!==PG_CUR||push)){const f=$("spv-frame");if(f)f.src="/status?t="+Date.now()}/* 2.0.9: nicht bei jeder Aktualisierung neu laden (blinkte alle ~10 s weiss) */if(id==="ov-card"&&typeof ovInfo==="function")ovInfo();
 $("side").querySelectorAll("a[data-g]").forEach(a=>{const on=+a.dataset.g===g;a.classList.toggle("on",on);on?a.setAttribute("aria-current","page"):a.removeAttribute("aria-current")});
 pgTabs();mbarMark();if(document.scrollingElement)document.scrollingElement.scrollLeft=0;document.body.scrollLeft=0;
 const h="#"+id;if(push&&location.hash!==h)history.pushState(null,"",h);
 try{localStorage.setItem("lp-page2",id)}catch(e){}
 if(id===PG_CUR&&!push&&!inner)return;   /* gleiche Seite (z.B. automatische Aktualisierung): Scrollposition bleibt */
 const js=document.querySelector("#jobs .jscroll");if(js&&id!==PG_CUR)js.scrollTop=0;   /* 2.1.2: Aufträge beginnen beim Öffnen mit dem neuesten */
 PG_CUR=id;window.scrollTo(0,0);const mn=document.querySelector("main");if(mn)mn.scrollTop=0;pgLoad(id);
 if(inner)setTimeout(()=>{const e=$(inner);if(e)e.scrollIntoView({behavior:"smooth",block:"start"})},80)}
/* Reiter oben auf der Seite; auf dem Handy alle Seiten der gewählten Kategorie (wischbar) */
function pgTabs(){let t=$("pgtabs");const main=document.querySelector("main");if(!t){t=document.createElement("div");t.id="pgtabs";t.className="tabs";t.setAttribute("role","tablist");
  main.insertBefore(t,main.firstChild);t.addEventListener("click",e=>{const x=e.target.closest("button");if(x)pgShow(x.dataset.id,true)});
  t.addEventListener("keydown",e=>{if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;const B=[...t.querySelectorAll("button")];let i=B.indexOf(document.activeElement);if(i<0)return;
   e.preventDefault();i=e.key==="Home"?0:e.key==="End"?B.length-1:(i+(e.key==="ArrowRight"?1:-1)+B.length)%B.length;const id=B[i].dataset.id;pgShow(id,true);
   const n=t.querySelector(`[data-id="${id}"]`);if(n)n.focus()})}
 const g=PG_G,grp=NAV[g][3],L=(MOB()?NAV.filter((n,i)=>n[3]===grp&&!navHid(i)).flatMap(n=>n[1].length>1?n[1]:[[n[1][0][0],n[0]]]):NAV[g][1]).filter(x=>!navOff(x[0]));
 const simple=document.body.classList.contains("simple"),ct=pgTab(g),key=L.map(x=>x[0]).join()+"|"+ct+"|"+LANG+"|"+simple;if(t.dataset.k===key)return;t.dataset.k=key;
 if(L.length<2||simple){t.hidden=true;t.innerHTML="";return}t.hidden=false;const cur=L.some(x=>x[0]===ct)?ct:L[0][0];
 t.innerHTML=L.map(([id,l])=>`<button type="button" role="tab" data-id="${id}" class="${id===cur?"on":""}" aria-selected="${id===cur}">${esc(T(l))}</button>`).join("");
 const on=t.querySelector(".on");if(on&&MOB())on.scrollIntoView({block:"nearest",inline:"center"})}
addEventListener("popstate",()=>pgShow(location.hash.slice(1)||"g0"));
matchMedia("(max-width:899px)").addEventListener("change",()=>{pgTabs();mbarMark()});
/* Handy (erweiterte Ansicht): Leiste unten mit 6 Symbolen; langes Drücken zeigt den Namen */
function mbarInit(){const m=document.createElement("nav");m.id="mbar";m.setAttribute("aria-label",T("Bereiche"));
 m.innerHTML=GRP.map(([l,icn],i)=>`<button type="button" data-grp="${i}"${i===6?' class="dbgnav"':""} aria-label="${esc(T(l))}">${ic(icn)}<span class="nb" id="mb-${i}"></span></button>`).join("");
 document.body.appendChild(m);let lp=0;
 m.addEventListener("click",e=>{const b=e.target.closest("button");if(!b||b.dataset.long)return;mbarGo(+b.dataset.grp)});
 m.addEventListener("pointerdown",e=>{const b=e.target.closest("button");if(!b)return;delete b.dataset.long;clearTimeout(lp);
  lp=setTimeout(()=>{b.dataset.long="1";mbarTip(b)},500)});
 ["pointerup","pointercancel","pointerleave"].forEach(ev=>m.addEventListener(ev,()=>{clearTimeout(lp);setTimeout(()=>{m.querySelectorAll("[data-long]").forEach(x=>delete x.dataset.long)},50)}));
 m.addEventListener("contextmenu",e=>e.preventDefault())}
function mbarGo(grp){let id=null;try{id=JSON.parse(localStorage.getItem("lp-grp")||"{}")[grp]}catch(e){}
 const ok=id&&NAV.some(n=>n[3]===grp&&n[1].some(x=>x[0]===id));pgShow(ok?id:"g"+NAV.findIndex(n=>n[3]===grp),true)}
function mbarTip(b){let t=$("mbar-tip");if(!t){t=document.createElement("div");t.id="mbar-tip";document.body.appendChild(t)}
 t.textContent=b.getAttribute("aria-label");const r=b.getBoundingClientRect();t.style.left=Math.max(8,Math.min(r.left+r.width/2-60,innerWidth-128))+"px";t.hidden=false;
 clearTimeout(mbarTip.t);mbarTip.t=setTimeout(()=>t.hidden=true,1400)}
function mbarMark(){const m=$("mbar");if(!m)return;const grp=NAV[PG_G][3];
 m.querySelectorAll("button").forEach(b=>{const on=+b.dataset.grp===grp;b.classList.toggle("on",on);on?b.setAttribute("aria-current","page"):b.removeAttribute("aria-current")});
 if(PG_CUR)try{const x=JSON.parse(localStorage.getItem("lp-grp")||"{}");x[grp]=PG_CUR;localStorage.setItem("lp-grp",JSON.stringify(x))}catch(e){}}
mbarInit();
(function(){let start=location.hash.slice(1);if(!start){try{start=localStorage.getItem("lp-page2")||"g0"}catch(e){start="g0"}}pgShow(start);
 if(pgOn())setTimeout(()=>window.scrollTo(0,0),50)})();
/* Ohne Seitenmodus (Handy, schmale Fenster): Bereiche laden, sobald sie sichtbar werden */
(function(){const seen=new Set();const ob=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting&&!pgOn()&&!seen.has(e.target.id)){seen.add(e.target.id);pgLoad(e.target.id,-1)}}));
 ["info-card","pc-card","doc-card","net-card","sc-card","ca-card","rmm-card","tls-card"].forEach(i=>{const el=$(i);if(el)ob.observe(el)})})();
/* Menü: roter Punkt mit Zahl = Störung (Druck betroffen), gelber Punkt = etwas zu tun (Druck läuft); kein Punkt = alles in Ordnung */
/* 2.0.9 (Punkt 95): Punkt per Karte statt fester Nummer – bleibt richtig, wenn das Menü umsortiert wird */
const navIdx=c=>NAV.findIndex(n=>n[1].some(t=>t[0]===c));
function navWarn(){const w={};const add=(c,t)=>{const i=navIdx(c);if(i>=0)(w[i]=w[i]||[]).push(t)};
 (S.label_unset||[]).forEach(n=>add("raw-card",T("Etikettenformat für {0} festlegen").replace("{0}",n)));
 if(autoOff())add("ov-card",T("Autostart aus – startet nach Neustart nicht"));
 if(S.queue&&S.queue.length)add("jobs-card",`${S.queue.length} ${T("wartend")}`);
 if(S.update&&S.update.available)add("upd-card",T("Update {0} verfügbar").replace("{0}",S.update.latest));
 if(S.cert_days!=null&&S.cert_days<30)add("tls-card",T("Zertifikat läuft in {0} Tagen ab").replace("{0}",S.cert_days));
 return w}
function navDot(n,kind,num,t){if(!n)return;n.className="nb"+(kind?" dot "+kind:"");n.textContent=kind==="bad"?(num>9?"9+":String(num)):"";n.title=t||"";
 if(t){n.setAttribute("aria-label",t);n.setAttribute("role","status")}else{n.removeAttribute("aria-label");n.removeAttribute("role")}}
const _catInfo=catInfo;catInfo=function(){_catInfo();if(!S)return;setTimeout(lbfAuto,600);if(!S.debug&&NAV[PG_G]&&NAV[PG_G][4]==="dbg"&&pgOn())pgShow("g0");const bad=badPrinters().length,w=navWarn(),gb={},gw={};
 NAV.forEach((n,i)=>{let k="",t="";if(i===navIdx("raw-card")&&bad){k="bad";t=`${bad} ${T(bad===1?"Störung":"Störungen")}`;gb[n[3]]=bad}
  else if(w[i]){k="warn";t=w[i].join(" · ");(gw[n[3]]=gw[n[3]]||[]).push(t)}
  navDot($("nb-"+i),k,bad,t)});
 if(PG_CUR&&navOff(PG_CUR)&&pgOn())pgShow("raw-card");else pgTabs();
 GRP.forEach((_,i)=>navDot($("mb-"+i),gb[i]?"bad":gw[i]?"warn":"",gb[i],gb[i]?`${gb[i]} ${T(gb[i]===1?"Störung":"Störungen")}`:(gw[i]||[]).join(" · ")));navVer()};
/* Klick auf „Drucker“ mit rotem Punkt → direkt zum (ersten) gestörten Drucker */
$("side").addEventListener("click",e=>{const a=e.target.closest('a[data-g="1"]');if(!a)return;
 const b=badPrinters();if(!b.length)return;setTimeout(()=>{goPrinter(b[0].name);b.slice(1).forEach(p=>{const r=document.querySelector(`#raw [data-printer="${CSS.escape(p.name)}"],#sys [data-printer="${CSS.escape(p.name)}"]`);if(r){r.classList.remove("flash");void r.offsetWidth;r.classList.add("flash")}})},200)});
/* 2.0.5: Suche (Strg+K oder /) und Tastenkürzel – nur Navigation; Aktionen öffnen die normalen Bestätigungsfenster */
function palItems(){const R=[],seen=new Set(),add=(t,sub,ico,go,kw)=>{t=String(t||"").trim();if(!t)return;const k=t+"|"+sub;if(seen.has(k))return;seen.add(k);R.push({t,sub,ico,go,kw:(t+" "+sub+" "+(kw||"")).toLowerCase()})};
 NAV.forEach(([l,it,icn],g)=>{if(NAV[g][4]==="dbg"&&!S.debug)return;add(T(l),T("Menü"),icn,()=>pgShow("g"+g,true),T(NAV_HELP[g]||""));if(it.length>1)it.forEach(([id,tl,ti])=>{if(!navOff(id))add(T(tl),T(l),ti,()=>pgShow(id,true))})});
 const C=[["Nach Updates suchen","refresh",()=>openUpdate()],["Drucker suchen","search",()=>pgShow("search-card",true)],["Sicherung herunterladen …","archive",()=>pgShow("bk-card",true)],
  ["Meldungen öffnen","bell",()=>ntToggle(true)],["Konto & Passwort","key",()=>openAccount()],["Über LinPrint","info",()=>aboutOpen()],["Tastenkürzel anzeigen","more",()=>keysDlg()]];
 if(S&&S.web_console)C.push(["Konsole öffnen","more",()=>conToggle()]);
 C.forEach(([t,i,f])=>add(T(t),T("Befehl"),i,f));
 [...((S&&S.raw)||[]),...((S&&S.system)||[])].forEach(p=>add(p.name,T("Drucker")+(p.ip?" · "+p.ip:"")+(p.model?" · "+p.model:""),"printer",()=>goPrinter(p.name),[p.ip,p.uri,p.model,p.serial,p.host].join(" ")));
 ((S&&S.stations)||[]).forEach(s=>add(s.name,T("Arbeitsplatz")+(s.match?" · "+s.match:""),"desk",()=>pgShow("st-card",true),s.match));
 ((PCS&&PCS.pcs)||[]).forEach(p=>add(p.display||p.host||p.ip,T("PC")+" · "+[p.ip,p.mac].filter(Boolean).join(" · "),"pc",()=>{pgShow("pc-card",true);setTimeout(()=>{const q=$("pc-q");if(q){q.value=p.ip||p.host||"";pcRender()}},150)},[p.host,p.ip,p.mac].join(" ")));
 NAV.forEach(([l,it],g)=>it.forEach(([id,tl])=>{const c=$(id);if(!c||navOff(id)||(NAV[g][4]==="dbg"&&!S.debug))return;c.querySelectorAll("h2,h3,h4,label,.fx .tx b").forEach(e=>{if(e.closest("[hidden],.tab-off"))return;
   const n=[...e.childNodes].find(x=>x.nodeType===3&&x.textContent.trim()),f=e.firstElementChild,tx=(n?n.textContent:f&&f.tagName==="SPAN"&&f.textContent.trim()?f.textContent:e.textContent).trim().replace(/\s+/g," ").replace(/[:…]+$/,"").slice(0,70);if(tx.length<3)return;
   add(tx,T(l)+(it.length>1?" › "+T(tl):""),"sliders",()=>{pgShow(id,true);setTimeout(()=>palFlash(e),150)})})}));
 return R}
let PAL={sel:0,list:[],all:[]};
function palOpen(){if(!S||isUser()||document.body.classList.contains("simple"))return;if(typeof closeMenus==="function")closeMenus();let d=$("pal");
 if(!d){d=document.createElement("dialog");d.id="pal";d.setAttribute("aria-label",T("Suchen"));
  d.innerHTML=`<div class="pi">${ic("search")}<input id="pal-q" autocomplete="off" spellcheck="false" autocapitalize="off" placeholder="${esc(T("Menü, Einstellungen, Drucker, PCs, Befehle …"))}" aria-label="${esc(T("Suchen"))}"><button type="button" class="pesc" onclick="$('pal').close()" title="${esc(T("Schliessen"))} (Esc)">Esc</button></div><div id="pal-l" role="listbox"></div><div class="pf">↑↓ ${esc(T("auswählen"))} · Enter ${esc(T("öffnen"))} · Esc ${esc(T("schliessen"))}</div>`;
  document.body.appendChild(d);const q=$("pal-q");q.oninput=()=>{PAL.sel=0;palRender()};
  q.onkeydown=e=>{if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();PAL.sel=Math.max(0,Math.min(PAL.list.length-1,PAL.sel+(e.key==="ArrowDown"?1:-1)));palRender(true)}
   else if(e.key==="Enter"){e.preventDefault();palGo(PAL.sel)}};
  $("pal-l").addEventListener("click",e=>{const r=e.target.closest("[data-i]");if(r)palGo(+r.dataset.i)});
  d.addEventListener("click",e=>{if(e.target===d)d.close()})}
 PAL.all=palItems();$("pal-q").value="";PAL.sel=0;palRender();d.showModal();setTimeout(()=>$("pal-q").focus(),20)}
function palRender(keep){const q=$("pal-q").value.toLowerCase().trim(),w=q.split(/\s+/).filter(Boolean),M=T("Menü"),B=T("Befehl");
 PAL.list=(w.length?PAL.all.filter(x=>w.every(t=>x.kw.includes(t))).map((x,i)=>[x,(x.t.toLowerCase().startsWith(q)?0:x.t.toLowerCase().includes(q)?1:2)*1000+i]).sort((a,b)=>a[1]-b[1]).map(a=>a[0])
  :PAL.all.filter(x=>x.sub===M||x.sub===B)).slice(0,40);
 $("pal-l").innerHTML=PAL.list.length?PAL.list.map((x,i)=>`<div class="pr${i===PAL.sel?" on":""}" data-i="${i}" role="option" aria-selected="${i===PAL.sel}">${ic(x.ico)}<span><b>${esc(x.t)}</b><small>${esc(x.sub)}</small></span></div>`).join(""):`<p class="empty">${esc(T("Kein Treffer."))}</p>`;
 const on=$("pal-l").querySelector(".on");if(on&&keep)on.scrollIntoView({block:"nearest"})}
function palGo(i){const x=PAL.list[i];if(!x)return;$("pal").close();x.go()}
function palFlash(e){const c=e.closest(".fx,label")||e;c.scrollIntoView({behavior:"smooth",block:"center"});c.classList.remove("flash");void c.offsetWidth;c.classList.add("flash")}
function keysDlg(){cfOpen(`<h3>${esc(T("Tastenkürzel"))}</h3><div class="bd"><table class="keys">${[["Strg+K · /","Suchen"],["?","Diese Übersicht"],["Alt+1 … 6","Übersicht · Drucker · Arbeitsplätze · Praxis · Einstellungen · System"],
  ["Alt+K","Konsole"],["Alt+N","Debugging-Notizen (nur im Debugging-Modus)"],["Alt+M","Meldungen (Glocke)"],["[","Menü ein-/ausklappen"],["Esc","Schliessen"]].map(([k,t])=>`<tr><td><kbd>${esc(k)}</kbd></td><td>${esc(T(t))}</td></tr>`).join("")}</table>
  <p class="small">${esc(T("Tastenkürzel öffnen nur Bereiche – sie ändern nie etwas. Beim Schreiben in einem Feld sind sie aus."))}</p></div><div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button></div>`)}
document.addEventListener("keydown",e=>{if(!S||document.body.classList.contains("simple")||e.defaultPrevented||e.isComposing)return;
 const t=e.target;if(t&&(t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)))return;
 const mod=e.ctrlKey||e.metaKey;if(mod&&!e.altKey&&e.code==="KeyK"){e.preventDefault();palOpen();return}
 if(document.querySelector("dialog[open]"))return;
 if(e.altKey&&!mod){const c=e.code;
  if(/^Digit[1-6]$/.test(c)){e.preventDefault();const g=+c.slice(5)-1;MOB()?mbarGo(g):pgShow("g"+NAV_KEY[g],true)}
  else if(c==="KeyK"&&S.web_console){e.preventDefault();conToggle()}
  else if(c==="KeyN"&&S.debug){e.preventDefault();dbgToggle()}
  else if(c==="KeyM"){e.preventDefault();ntToggle()}return}
 if(mod||e.altKey)return;
 if(e.key==="/"){e.preventDefault();palOpen()}else if(e.key==="?"){e.preventDefault();keysDlg()}
 else if(e.key==="["&&!MOB()){e.preventDefault();navRail(!document.body.classList.contains("rail"))}});
/* „Über LinPrint“ (oben rechts im Admin-Menü und unten links die Version) */
function aboutOpen(){if(pgOn())return pgShow("info-card",true);
 loadInfo().then(()=>cfOpen(`<h3>${esc(T("Über LinPrint"))}</h3><div class="bd">${$("info").innerHTML}</div><div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Schliessen"))}</button></div>`))}
/* ---- Glocke ---- */
function ntRender(){const L=(S&&S.notices)||[],prob=L.filter(n=>n.level!=="info").length,inf=L.length-prob;
 $("nt-n").hidden=!prob;$("nt-n").textContent=prob;$("nt-d").hidden=!inf;
 $("b-bell").title=T("Meldungen")+(L.length?` · ${prob} ${T(prob===1?"Problem":"Probleme")} · ${L.length} ${T("Meldungen gesamt")}`:"");
 $("b-bell").classList.toggle("on",$("nt").classList.contains("open"));
 $("nt").innerHTML=`<div class="ph">${esc(T("Meldungen"))} <span>${prob} ${esc(T(prob===1?"Problem":"Probleme"))} · ${inf} ${esc(T(inf===1?"Info":"Infos"))}</span>${inf?`<button onclick="ntClearInfos(${inf})">${esc(T("Infos löschen"))}</button>`:""}</div>`+
  (L.length?L.map(n=>`<div class="it ${n.level}"><div class="ic2"></div><div class="bd"><b>${esc(T(n.title))}</b>${n.text?`<span>${esc(T(n.text))}</span>`:""}${n.media?`<div class="ac">${mediaBtns(n.media.printer)}</div>`:""}${n.copy_api?`<div class="ac"><code class="apiu">${esc(apiUrl())}</code> <button class="small pri" onclick='copyTxt(apiUrl(),this)'>${esc(T("Kopieren"))}</button> <button class="small" onclick="apiHintDone()">${esc(T("Erledigt"))}</button></div>`:""}${n.link?`<div class="ac"><a onclick='ntGo(${J(n.link)},${J(n.printer||"")})'>${esc(T(n.printer?"Zum Drucker":"Öffnen"))} →</a>${n.sticky?` <span class="small" style="margin-left:8px">${esc(T("Verschwindet, sobald behoben"))}</span>`:""}</div>`:""}</div>${n.sticky?"":`<button class="x" title="${esc(T("Löschen"))}" aria-label="${esc(T("Löschen"))}" onclick='ntDismiss(${J(n.id)})'>×</button>`}</div>`).join(""):`<p class="empty">${esc(T("Keine Meldungen – alles in Ordnung."))}</p>`)}
async function ntClearInfos(n){if(!await cfAsk("Infos löschen",T("{0} Infos werden gelöscht. Aktive Probleme bleiben stehen, bis sie behoben sind.").replace("{0}",n),"Löschen"))return;ntDismiss("",true)}
/* 2.0.9: Adresse der Druck-API (HTTPS) für das Befundportal */
function apiUrl(){const n=(S&&S.net)||{},h=location.hostname.includes(":")?"["+location.hostname+"]":location.hostname;
 return n.https_enabled==="false"?`http://${h}:${n.api_port_http||33598}`:`https://${h}:${n.api_port_https||33599}`}
function apiHintDone(){api("/ui/api/notice/api_done",{}).then(()=>{toast(T("Übernommen"));load()}).catch(e=>toast(e.message,false))}
function ntToggle(o){const e=$("nt");e.classList.toggle("open",o===undefined?!e.classList.contains("open"):o);ntRender()}
function ntGo(id,printer){ntToggle(false);if(String(id).startsWith("labfmt:"))return lbfDlg(id.slice(7));if(printer)return goPrinter(printer);pgShow(id,true)}
/* 2.0.9 (Punkt 102): Etikettenformat festlegen – Fenster nach dem Hinzufügen eines Zebra bzw. bei der ersten Anmeldung */
/* 2.0.11: neue Rolle erkannt – Vorschlag mit einem Klick übernehmen, „Anpassen …“ öffnet das Format vorausgefüllt */
function mediaBtns(n){const m=(S.media_suggest||{})[n];if(!m)return"";const C=m.choices||[];
 /* 2.1.2: ein Knopf pro passender Rolle, der wahrscheinlichste zuerst – der Klick übernimmt */
 const mm=x=>esc(x.replace("x"," × "))+" mm",one=C.length?C:[{roll:m.roll,part:""}];
 return one.map((c,i)=>`<button class="small${i?"":" pri"}" onclick='mediaTake(${J(n)},${i})'>${i?"":esc(T("Übernehmen"))+": "}${mm(c.roll)}${c.part?" · "+esc(c.part):""}</button>`).join(" ")+(isUser()?"":` <button class="small" onclick='mediaDlg(${J(n)})'>${esc(T("Anpassen …"))}</button>`)}
function mediaBanner(){const L=Object.entries((S&&S.media_suggest)||{});
 const h=L.map(([n,m])=>`<div class="alert warn msug-i"><b>${esc(T("Neue Rolle bei {0}").replace("{0}",n))}: ${esc(T("ca. {0} mm lang").replace("{0}",m.h))}</b>
  <span class="small">${esc(T("Eingestellt: {0} mm. LinPrint passt die Etiketten bis dahin selbst an.").replace("{0}",m.current.split(",").slice(0,2).join(" × ")))}</span>
  <div class="btns">${mediaBtns(n)}</div></div>`).join("");["msug-s","msug-r"].forEach(id=>{const e=$(id);if(e&&e._h!==h){e._h=h;e.innerHTML=h}})}
function mediaTake(n,i){const m=(S.media_suggest||{})[n];if(!m)return;const c=(m.choices||[])[i||0],fix=c?c.fix:m.fix,
 roll=c?c.roll:m.roll;   /* unbekannte Rolle → wird gelernt */
 api("/ui/api/printers/label",{name:n,fit:"fixed",fix,roll}).then(()=>{toast("✓ "+T("Etikettenformat festgelegt")+": "+n+" ("+fix+")");load()}).catch(e=>toast(e.message,false))}
function mediaDlg(n){const m=(S.media_suggest||{})[n];lbfDlg(n,m?m.fix:null,m)}
function lbfDlg(name,pre,media){const v=(pre||((S.label_cfg||{})[name]||{}).fix_mm||"55,31,3,3").split(",");
 const d=cfOpen(`<h3>${esc(T("Etikettenformat festlegen"))}: ${esc(name)}</h3><div class="bd">
  <p class="small">${esc(T("Jeder Auftrag wird so gesetzt – egal, was im Portal eingestellt ist. Werte wie im Portal unter „Etiketten Voreinstellungen“."))}</p>
  ${media?`<div class="alert">${esc(T("Gemessen: ca. {0} mm lang. Die Breite kann der Drucker nicht messen – bitte Rollenbreite prüfen.").replace("{0}",media.h))}
   <label class="fl" style="display:flex;gap:8px;align-items:center;margin-top:6px">${esc(T("Rollenbreite"))}<select id="lbf-rw">${(S.roll_widths||[]).map(w=>`<option value="${w}"${Math.abs(w-media.w)<=1?" selected":""}>${w} mm</option>`).join("")}</select></label></div>`:""}
  <div class="four">${["Breite (mm)","Höhe (mm)","Rand links (mm)","Rand oben (mm)"].map((l,i)=>`<label class="fl" style="display:flex;flex-direction:column;gap:6px">${esc(T(l))}<input class="${i?"":"focus"}" type="number" min="0" max="300" step="0.5" value="${v[i]}"></label>`).join("")}</div></div>
  <div class="ft"><button onclick="$('cf-dlg').close()">${esc(T("Später"))}</button><button class="pri" id="lbf-go">${esc(T("Festlegen"))}</button></div>`);
 const rw=$("lbf-rw");if(rw)rw.onchange=()=>{const ins=d.querySelectorAll(".four input");ins[0].value=Math.max(10,+rw.value-(+ins[2].value||0))};
 $("lbf-go").onclick=async()=>{const fix=[...d.querySelectorAll(".four input")].map(i=>i.value||"0").join(",");
  const rw=$("lbf-rw"),roll=media&&rw?rw.value+"x"+media.h:undefined;
  try{await api("/ui/api/printers/label",{name,fit:"fixed",fix,roll});d.close();toast(T("Etikettenformat festgelegt")+": "+name+" ("+fix+")");await load()}catch(e){toast(e.message,false)}}}
let LBF_T=0;
function lbfAuto(){if(!S||!S.label_unset||!S.label_unset.length||document.body.classList.contains("simple"))return;
 if(document.querySelector("dialog[open]")){clearTimeout(LBF_T);LBF_T=setTimeout(lbfAuto,3000);return}   /* anderes Fenster offen → später */
 const n=S.label_unset.find(x=>{try{return !sessionStorage.getItem("lp-lbf-"+x)}catch(e){return false}});if(!n)return;
 try{sessionStorage.setItem("lp-lbf-"+n,"1")}catch(e){}lbfDlg(n)}
/* 2.0.4: direkt zum gestörten Drucker springen und ihn kurz hervorheben (Glocke, Menüpunkt, Übersicht) */
function goPrinter(name){const simple=document.body.classList.contains("simple");if(!simple)pgShow("raw-card",true);
 setTimeout(()=>{const sel=`[data-printer="${CSS.escape(name)}"]`;const el=document.querySelector(simple?"#simple "+sel:"#raw "+sel+",#sys "+sel)||document.querySelector(sel);if(!el)return;
  el.scrollIntoView({behavior:"smooth",block:"center"});el.classList.remove("flash");void el.offsetWidth;el.classList.add("flash")},simple?0:150)}
function badPrinters(){return [...((S&&S.raw)||[]),...((S&&S.system)||[])].filter(p=>!["Available","Printing"].includes(p.status))}
async function ntDismiss(id,all){try{await api("/ui/api/notices/dismiss",{id,all:!!all});await load()}catch(e){toast(e.message,false)}}
document.addEventListener("click",e=>{if($("nt").classList.contains("open")&&!e.target.closest("#nt,#b-bell"))ntToggle(false)});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&$("nt").classList.contains("open"))ntToggle(false)});
/* 2.0.4: Tastatur in Dialogen – Esc schliesst (wie „Abbrechen“, Browser-Standard), Enter in einem Eingabefeld = Hauptknopf;
   rote Dialoge nie per Enter (Fokus liegt auf „Abbrechen“, Tipp-Bestätigung erst mit korrektem Wort). Nach dem Schliessen Fokus zurück. */
(function(){const sm=HTMLDialogElement.prototype.showModal;
 HTMLDialogElement.prototype.showModal=function(){const prev=document.activeElement;sm.call(this);
  this.addEventListener("close",()=>{try{if(prev&&prev.isConnected&&prev.focus&&!document.querySelector("dialog[open]"))prev.focus()}catch(e){}},{once:true})};
 document.addEventListener("keydown",e=>{if(e.key!=="Enter"||e.isComposing||e.defaultPrevented)return;const t=e.target,d=t.closest&&t.closest("dialog[open]");
  if(!d||d.classList.contains("red")||t.tagName!=="INPUT"||t.form||/^(checkbox|radio|file|button|submit)$/.test(t.type)||t.onkeydown)return;
  const b=[...d.querySelectorAll(".ft button.pri,.foot button.pri")].filter(x=>!x.disabled&&x.offsetParent!==null).pop();if(b){e.preventDefault();b.click()}})})();
/* ---- Bestätigungsfenster ---- */
let CF_RES=null;
/* Bestätigungsfenster statt Browser-Dialog: cfAsk(Titel, Text/HTML, Knopf, rot) → Promise<bool> */
function cfAsk(title,body,ok,red,html){return new Promise(res=>{if(CF_RES)CF_RES(false);CF_RES=res;
 const b=html?body:esc(T(body)).replace(/\n/g,"<br>");
 const d=cfOpen(`<h3>${esc(T(title))}</h3><div class="bd">${b}</div><div class="ft"><button class="focus" onclick="cfDone(false)">${esc(T("Abbrechen"))}</button><button class="${red?"del":"pri"}" onclick="cfDone(true)">${esc(T(ok||"Bestätigen"))}</button></div>`,red);
 d.onclose=()=>{if(d.open)return;/* 2.0.7: verspätetes close-Ereignis des vorherigen Fensters ignorieren */if(CF_RES){const r=CF_RES;CF_RES=null;r(false)}}})}
/* „×“ in Eingabefeldern: leert das Feld mit einem Klick (Text, E-Mail, Telefon, Suche, Mehrzeilig) */
(function(){const ok=e=>e&&!e.readOnly&&!e.disabled&&(e.tagName==="TEXTAREA"||(e.tagName==="INPUT"&&/^(text|search|email|tel|url|)$/.test(e.getAttribute("type")||"")))&&!e.closest("#con");
 let cur=null,b=null;const mk=()=>{b=document.createElement("button");b.id="xclr";b.type="button";b.textContent="×";b.title=T("Feld leeren");b.tabIndex=-1;
  b.addEventListener("mousedown",ev=>ev.preventDefault());b.addEventListener("click",()=>{if(!cur)return;cur.value="";cur.dispatchEvent(new Event("input",{bubbles:true}));cur.dispatchEvent(new Event("change",{bubbles:true}));cur.focus();place()})};
 function place(){if(!b)mk();const host=cur&&(cur.closest("dialog[open]")||document.body);if(!cur||!cur.value){b.style.display="none";return}
  if(b.parentNode!==host)host.appendChild(b);const r=cur.getBoundingClientRect();if(!r.width){b.style.display="none";return}
  b.style.display="flex";b.style.left=(r.right-28)+"px";b.style.top=(cur.tagName==="TEXTAREA"?r.top+6:r.top+(r.height-22)/2)+"px"}
 document.addEventListener("focusin",e=>{if(ok(e.target)){cur=e.target;place()}});
 document.addEventListener("input",e=>{if(e.target===cur)place()});
 document.addEventListener("focusout",e=>{if(e.target===cur)setTimeout(()=>{if(document.activeElement!==cur){cur=null;if(b)b.style.display="none"}},120)});
 document.addEventListener("scroll",()=>{if(cur)place()},true);window.addEventListener("resize",()=>{if(cur)place()})})();
/* Bestätigung durch Eintippen eines Worts (z.B. „restart“) – Knopf erst danach aktiv */
function cfAskType(title,body,word,ok){return new Promise(res=>{if(CF_RES)CF_RES(false);CF_RES=res;
 const d=cfOpen(`<h3>${esc(T(title))}</h3><div class="bd">${body}<label class="typeconf">${esc(T("Zum Bestätigen „{0}“ eintippen").replace("{0}",word))}
  <input id="cf-word" autocomplete="off" spellcheck="false" autocapitalize="off" placeholder="${esc(word)}"></label></div>
  <div class="ft"><button onclick="cfDone(false)">${esc(T("Abbrechen"))}</button><button class="del" id="cf-go" disabled onclick="cfDone(true)">${esc(T(ok))}</button></div>`,true);
 const i=$("cf-word"),g=$("cf-go");i.oninput=()=>{g.disabled=i.value.trim().toLowerCase()!==word};i.onkeydown=e=>{if(e.key==="Enter"&&!g.disabled)cfDone(true)};setTimeout(()=>i.focus(),40);
 d.onclose=()=>{if(d.open)return;/* 2.0.7: verspätetes close-Ereignis des vorherigen Fensters ignorieren */if(CF_RES){const r=CF_RES;CF_RES=null;r(false)}}})}
/* Einheitliche Bestätigung für Änderungen: Tabelle „bisher → neu“ */
function cfChange(title,rows,note,red){const R=rows.filter(r=>String(r[1])!==String(r[2]));if(!R.length){toast(T("Keine Änderung"));return Promise.resolve(false)}
 const nv=v=>v===""||v==null||v==="–"?T("nicht gesetzt"):T(String(v));   /* 2.0.7: leer = „nicht gesetzt“ statt „–“ */
 return cfAsk(title||"Änderungen bestätigen",`<table>${R.map(([k,a,b])=>`<tr><td>${esc(T(k))}</td><td class="o" style="width:auto">${esc(nv(a))}</td><td class="a">→</td><td class="n" style="width:auto">${esc(nv(b))}</td></tr>`).join("")}</table>${note?`<div class="hint">${esc(T(note))}</div>`:""}`,"Bestätigen",!!red,true)}
const onoff=v=>v?"Ein":"Aus";
async function swAsk(id,label,cur,fn){const v=!cur;if(!await cfChange("Änderung bestätigen",[[label,onoff(!!cur),onoff(v)]]))return;
 try{await fn(v);toast(T("Übernommen")+": "+T(label)+" – "+T(onoff(v)));await load()}catch(e){toast(e.message,false)}}
function cfDone(v){const r=CF_RES;CF_RES=null;$("cf-dlg").close();if(r)r(v)}
function cfOpen(html,red){const d=$("cf-dlg");d.className="cf"+(red?" red":"");d.innerHTML=html;d.showModal();setTimeout(()=>{const c=d.querySelector(".focus");if(c)c.focus()},30);return d}
function copyTxt(t,btn){const done=()=>{if(btn){const o=btn.innerHTML;btn.innerHTML=esc(T("Kopiert"))+" ✓";btn.classList.add("pri");setTimeout(()=>{btn.innerHTML=o;btn.classList.remove("pri")},1600)}};
 if(navigator.clipboard&&isSecureContext)navigator.clipboard.writeText(t).then(done).catch(()=>{});else{const a=document.createElement("textarea");a.value=t;document.body.appendChild(a);a.select();try{document.execCommand("copy")}catch(e){}a.remove();done()}}
/* ---- Funktionen (gesammelte Änderungen, eine Bestätigung) ---- */
let PEND={},DONE={};
/* 2.0.7 (Punkt 55): Schalter erscheinen dort, wo sie hingehören – Funktionen, Sicherheit; Statusseite hat eigene Schalter */
const FX_AT={"Sicherheit":"fx-sec","Statusseite":null,"Überwachung":"fx-rmm"};   /* 2.0.9: RMM-Schalter zusammen mit den RMM-Feldern */
function fxRender(){if(!S||!S.features)return;const out={fx:""};let g=null,tgt="fx";
 S.features.forEach(f=>{if(f.key==="portal_image")return;const at=f.group in FX_AT?FX_AT[f.group]:"fx";if(!at)return;const on=f.key in PEND?PEND[f.key]:f.on,pend=f.key in PEND;
  if(f.group!==g){if(g)out[tgt]+="</div>";tgt=at;out[tgt]=out[tgt]||"";out[tgt]+=`<div class="fx-g">${at==="fx"?`<h3>${esc(T(f.group))}</h3>`:""}`;g=f.group}
  const tag=pend?`<span class="tag pend">${esc(T("ausstehend"))}</span>`:DONE[f.key]?`<span class="tag done">${esc(T("Übernommen"))} ✓</span>`:"";
  const mins=f.kind==="minutes"&&on&&!pend?`<span class="fxmin"><input type="number" min="1" max="120" id="fx-min-${esc(f.key)}" value="${esc(S.reprint_minutes||10)}" aria-label="${esc(T("Minuten"))}"> ${esc(T("Min."))} <button class="small" onclick='fxMin(${J(f.key)})'>${esc(T("Speichern"))}</button></span>`:"";
  out[tgt]+=`<div class="fx${pend?" pend":""}"><div class="tx"><b>${esc(T(f.label))}${tag}</b><span>${esc(T(f.desc))}</span>${mins}</div>
  <button class="sw${on?" is-on":""}" role="switch" aria-checked="${on}" onclick='fxToggle(${J(f.key)})'><span class="lb">${esc(T(on?"Ein":"Aus"))}</span><span class="tr"></span></button></div>`});
 if(g)out[tgt]+="</div>";Object.keys(out).forEach(k=>{const e=$(k);if(e&&!(e.contains(document.activeElement)&&document.activeElement.tagName==="INPUT"))e.innerHTML=out[k]});const n=Object.keys(PEND).length;$("chg").classList.toggle("open",n>0);
 $("chg-n").textContent=n===1?T("1 Änderung"):T("{0} Änderungen").replace("{0}",n);
 $("chg-l").textContent=Object.keys(PEND).map(k=>T(S.features.find(f=>f.key===k).label)).join(" · ")}
function fxToggle(k){const f=S.features.find(x=>x.key===k);if(!f)return;const cur=k in PEND?PEND[k]:f.on;
 if(k==="web_ui"&&cur)return headlessDlg();
 if(k==="cups"&&cur&&f.on)return cupsSwitch(false);
 if(k==="debug_mode"&&!cur&&!f.on)return debugOnDlg();
 if(k==="cups"&&!cur&&!S.cups){delete PEND.cups;fxRender();return cupsInstall()}   /* 2.0.5: nicht installiert → direkt installieren */
 if(!cur===f.on)delete PEND[k];else PEND[k]=!cur;fxRender()}
function fxDiscard(){PEND={};fxRender()}
async function fxMin(k){const v=+$("fx-min-"+k).value;if(!(v>=1&&v<=120))return toast(T("Minuten: 1–120"),false);
 if(await cfChange("„Nochmals drucken“",[["Minuten im Arbeitsspeicher",S.reprint_minutes,v]]))secSave({reprint_minutes:v})}
function fxConfirm(){const rows=Object.keys(PEND).map(k=>{const f=S.features.find(x=>x.key===k);
  return `<tr><td>${esc(T(f.label))}</td><td class="o">${esc(T(f.on?"Ein":"Aus"))}</td><td class="a">→</td><td class="n${PEND[k]?"":" off"}">${esc(T(PEND[k]?"Ein":"Aus"))}</td></tr>`}).join("");
 const notes=[];if(PEND.retry)notes.push(T("Nachdrucken: Aufträge warten höchstens 5 Minuten, ältere werden verworfen."));
 if(PEND.status_actions)notes.push(T("Testetikett und „Fortsetzen“ sind dann ohne Anmeldung möglich."));
 if(PEND.multi_user)notes.push(T("Weitere Konten legen Sie danach unter Sicherheit → Benutzerkonten an. Ihr heutiges Konto bleibt das Hauptkonto und ist immer Administrator."));
 if(PEND.multi_user===false)notes.push(T("Alle Benutzer ausser dem Hauptkonto werden sofort abgemeldet. Ihre Konten bleiben gespeichert und sind nach dem Einschalten wieder da."));
 if(PEND.web_ui)notes.push(T("Die Weboberfläche wird eingeschaltet, der Dienst startet kurz neu."));
 cfOpen(`<h3>${esc(T("Änderungen bestätigen"))}</h3><div class="bd"><table>${rows}</table>${notes.length?`<div class="hint">${notes.map(esc).join("<br>")}</div>`:""}</div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" onclick="fxApply()">${esc(T("Bestätigen"))}</button></div>`)}
async function fxApply(changes){const ch=changes||PEND;$("cf-dlg").close();
 try{const r=await api("/ui/api/features",{changes:ch});DONE={};(r.applied||[]).forEach(a=>DONE[a.key]=1);PEND={};S.features=r.features;fxRender();
  toast(r.applied&&r.applied.length?T("{0} Änderung(en) übernommen").replace("{0}",r.applied.length):T("Keine Änderung"));
  setTimeout(()=>{DONE={};fxRender()},4000);load().catch(()=>{});if(typeof loadSec==="function")loadSec()}catch(e){toast(e.message,false)}}
addEventListener("beforeunload",e=>{if(Object.keys(PEND).length){e.preventDefault();e.returnValue=""}});
/* ---- Headless-Warnung ---- */
function headlessDlg(){const n=S.net||{},http=String(n.http_enabled)==="true",https=String(n.https_enabled)!=="false";
 const wp=[http?n.web_port_http:null,https?n.web_port_https:null].filter(Boolean).join("/"),ap=[http?n.api_port_http:null,https?n.api_port_https:null].filter(Boolean).join("/");
 const run=["Druck-API (Befundportal)"];(S.features||[]).forEach(f=>{if(f.on&&/^(rmm_|kuma)/.test(f.key))run.push(f.label)});
 const rmm=(S.features||[]).some(f=>f.on&&/^rmm_(ninja|action1)/.test(f.key));
 cfOpen(`<h3>⚠ ${esc(T("Weboberfläche ausschalten (Headless)"))}</h3><div class="bd">
 <p style="margin-top:0">${esc(T(rmm?"Danach ist LinPrint nur noch über die Shell bedienbar: per SSH oder über den RMM-Agenten auf dem Gerät (z. B. NinjaOne/Action1 – führt Befehle lokal aus).":"Danach ist LinPrint nur noch über die Shell bedienbar: per SSH oder an der Konsole des Geräts."))}</p>
 <p class="small"><b>${esc(T("Läuft weiter"))}:</b> ${run.map(x=>"✓ "+esc(T(x))).join(" &nbsp; ")}</p>
 <b>${esc(T("Statusseite"))}</b><div class="rad">
 <label><input type="radio" name="hl" value="off" checked><span><b>${esc(T("Auch ausschalten (strikt headless) – empfohlen"))}</b><small>${esc(T("Ports {0} geschlossen · offen bleibt nur die Druck-API {1}").replace("{0}",wp).replace("{1}",ap))}</small></span></label>
 <label><input type="radio" name="hl" value="status"><span><b>${esc(T("Weiter anzeigen (nur Status)"))}</b><small>${esc(T("{0} bleibt offen, aber nur für /status · Login und Verwaltung sind weg").replace("{0}",wp))}</small></span></label></div>
 <b>${esc(T("So schalten Sie sie wieder ein"))}</b><div class="cmd" style="margin-top:6px"><span>sudo linprint web on</span><button onclick="copyTxt('sudo linprint web on',this)">${ic("copy")} ${esc(T("Kopieren"))}</button></div>
 <p class="small">${esc(T(S.pi?"Notausgang ohne Shell: leere Datei linprint-web-an auf die Boot-Partition legen (SD-Karte oder SSD; am Windows-PC als Laufwerk „bootfs“ sichtbar) und neu starten. Die Datei wird danach automatisch gelöscht.":"Notausgang: per SSH oder an der Konsole des Geräts sudo linprint web on ausführen."))}</p>
 <label class="typeconf">${esc(T("Zum Bestätigen headless eintippen:"))}<input id="hl-in" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="headless" oninput="$('hl-ok').disabled=this.value.trim().toLowerCase()!=='headless'" onkeydown="if(event.key==='Enter'&&!$('hl-ok').disabled)headlessGo()"></label></div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="danger" id="hl-ok" disabled onclick="headlessGo()">${esc(T("Ausschalten"))}</button></div>`,true)}
async function headlessGo(){const keep=(document.querySelector('input[name=hl]:checked')||{}).value==="status";
 try{await api("/ui/api/features",{changes:{web_ui:{on:false,keep_status:keep}}});$("cf-dlg").close();
  document.body.innerHTML=`<div style="max-width:620px;margin:12vh auto;padding:24px;font:15px system-ui;color:var(--ink)"><h2>${esc(T("Weboberfläche ist aus"))}</h2>
  <p>${esc(T("LinPrint druckt weiter. Wieder einschalten per SSH oder RMM:"))}</p><pre style="background:#14171b;color:#4fd1bf;padding:12px;border-radius:8px">sudo linprint web on</pre></div>`}catch(e){toast(e.message,false)}}
/* ---- Statusseite: Support & Hinweis ---- */
const SPG=["support_name","support_phone","support_email","support_hours","remote_label","remote_url","notice_text","notice_from","notice_until"];
/* 2.0.7: Hinweis mit Zeitraum von–bis (Datum + Uhrzeit, Uhrzeit optional) */
function spDTsplit(){["notice_from","notice_until"].forEach(k=>{const v=(S.status_cfg[k]||"").split(" ");$("sp-"+k+"-d").value=v[0]||"";$("sp-"+k+"-t").value=v[1]||""})}
function spDTjoin(){let ok=true;["notice_from","notice_until"].forEach(k=>{const d=$("sp-"+k+"-d").value,t=$("sp-"+k+"-t").value;if(t&&!d){ok=false}$("sp-"+k).value=d?d+(t?" "+t:""):""});
 if(!ok){toast(T("Bitte zur Uhrzeit auch ein Datum wählen"),false);return false}
 const f=$("sp-notice_from").value,u=$("sp-notice_until").value;if(f&&u){const F=f.length===10?f+" 00:00":f,U=u.length===10?u+" 23:59":u;if(U<=F){toast(T("„Anzeigen bis“ muss nach „Anzeigen ab“ liegen"),false);return false}}return true}
function spPhase(){const e=$("sp-nphase");if(!e||!S||!S.status_cfg)return;const c=S.status_cfg,on=String(c.notice_enabled)==="true",now=new Date(),p=v=>v?new Date(v.replace(" ","T")+(v.length===10?"T00:00":"")):null;
 const f=p(c.notice_from),u0=c.notice_until,u=u0?new Date(u0.replace(" ","T")+(u0.length===10?"T23:59:59":":59")):null,d=x=>x.toLocaleString(LANG==="en"?"en-GB":"de-CH",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});
 let h="";if(!on)h=`<span class="badge">${esc(T("Aus"))}</span>`;else if(!(c.notice_text||"").trim())h="";else if(f&&now<f)h=`<span class="badge warn">${esc(T("geplant ab {0}").replace("{0}",d(f)))}</span>`;
 else if(u&&now>u)h=`<span class="badge">${esc(T("abgelaufen"))}</span>`;else h=`<span class="badge on">${esc(T("sichtbar"))}${u?" "+esc(T("bis {0}").replace("{0}",d(u))):""}</span>`;
 e.innerHTML=h?`<div style="margin-top:8px">${h}</div>`:""}
let SPG_NT=null;
const spNtOn=()=>SPG_NT!==null?SPG_NT:String(S.status_cfg.notice_enabled)==="true";
function spgNtShow(){const b=$("sp-notice_enabled"),on=spNtOn();b.classList.toggle("is-on",on);b.setAttribute("aria-checked",on);b.querySelector(".lb").textContent=T(on?"Ein":"Aus")}
/* 2.0.4: Anzeige-Schalter wirken sofort (mit Bestätigung) wie die anderen Schalter der Statusseite */
async function spgNt(){const was=String(S.status_cfg.notice_enabled)==="true",on=!was;
 if(on&&!(S.status_cfg.notice_text||"").trim())return toast(T("Bitte zuerst einen Hinweistext eingeben und speichern"),false);
 if(!await cfChange("Änderung bestätigen",[["Hinweis anzeigen",onoff(was),onoff(on)]]))return;
 try{await api("/ui/api/statuspage",{notice_enabled:on});toast(T("Übernommen"));await load();SPG_NT=null;spgNtShow()}catch(e){toast(e.message,false)}}
async function spgAuthor(){const was=String(S.status_cfg.show_author)!=="false",on=!was;
 if(!await cfChange("Änderung bestätigen",[["Entwickler unten anzeigen",onoff(was),onoff(on)]]))return;
 try{await api("/ui/api/statuspage",{show_author:on});toast(T("Übernommen"));await load();swSet("sp-show_author",on)}catch(e){toast(e.message,false)}}
function spgTpl(sel){const t=(S.notice_templates||[])[+sel.value-1];sel.value="";if(!t)return;const e=$("sp-notice_text");
 const go=()=>{e.value=T(t[1]);e.focus();const i=e.value.indexOf("TT.MM.");if(i>=0)e.setSelectionRange(i,i+6)};
 if(e.value.trim()&&e.value.trim()!==T(t[1]))cfAsk("Mustertext einfügen","Der bisherige Hinweistext wird ersetzt.","Ersetzen").then(o=>o&&go());else go()}
function remoteNorm(v){v=(v||"").trim();if(v&&!/^[a-z][a-z0-9+.-]*:/i.test(v))v="https://"+v.replace(/^\/+/,"");return v}
function remoteHint(){const v=remoteNorm($("sp-remote_url").value),h=$("sp-remote-h");if(!h)return;const k=/teamviewer/i.test(v)?"TeamViewer":/anydesk/i.test(v)?"AnyDesk":/rustdesk/i.test(v)?"RustDesk":"";
 h.textContent=v?(k?T("Erkannt")+": "+k+" · ":"")+v:T("TeamViewer QuickSupport (get.teamviewer.com/…), AnyDesk, RustDesk oder ein eigener https-Link. „https://“ wird automatisch ergänzt.")}
function remoteTest(){const v=remoteNorm($("sp-remote_url").value);if(!v)return toast(T("Bitte zuerst einen Link eintragen"),false);window.open(v,"_blank","noopener")}
function spgFill(){if(!S||!S.status_cfg)return;spPhase();if(document.activeElement.closest("#spg-card"))return;SPG.forEach(k=>{const e=$("sp-"+k);if(e)e.value=S.status_cfg[k]||""});spDTsplit();swSet("sp-show_author",String(S.status_cfg.show_author)!=="false");
 SPG_NT=null;spgNtShow();const tp=$("sp-tpl");if(tp&&tp.options.length<2)(S.notice_templates||[]).forEach((t,i)=>tp.add(new Option(T(t[0])+" – "+T(t[1]).slice(0,60)+(t[1].length>60?"…":""),i+1)))}
/* 2.0.9 (Punkt 115): „läuft seit“ und „vor … Min.“ */
function ovDur(ms){const m=Math.max(0,Math.floor(ms/60000)),d=Math.floor(m/1440),h=Math.floor(m%1440/60);return d?`${d} ${T("T")} ${h} ${T("Std")}`:h?`${h} ${T("Std")} ${m%60} ${T("Min.")}`:`${m} ${T("Min.")}`}
function ovSince(iso){const t=new Date(iso);if(isNaN(t))return iso||"–";return t.toLocaleString(LANG==="en"?"en-GB":"de-CH",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"})+" ("+ovDur(Date.now()-t)+")"}
function ovAgo(iso){const t=new Date(iso);return isNaN(t)?iso:T("vor {0}").replace("{0}",ovDur(Date.now()-t))}
/* 2.0.9 (Punkt 113): Firefox-Richtlinie */
function ffRender(){const i=$("ff-dom");if(i&&document.activeElement!==i&&!i.dataset.dirty)i.value=(S&&S.portal_domains)||"";ffCmds()}
/* 2.0.9 (Punkt 114): Befehle zum Kopieren – Richtlinie direkt im Befehl, Zertifikat von LinPrint */
function ffCmds(){const box=$("ff-cmd");if(!box)return;const dom=((S&&S.portal_domains)||"").replace(/[^a-z0-9.,-]/gi,""),crt=location.origin+"/linprint.crt";
 const pol=p=>JSON.stringify({policies:{Certificates:{ImportEnterpriseRoots:true,Install:[p]},...(dom?{Preferences:{"network.lna.skip-domains":{Value:dom,Status:"default"}}}:{})}});
 const L="/etc/firefox/policies",M="/Applications/Firefox.app/Contents/Resources/distribution",W="C:\\Program Files\\Mozilla Firefox\\distribution";
 const C=[["Linux (Terminal)",`sudo mkdir -p ${L} && curl -fsSk ${crt} | sudo tee ${L}/linprint.crt >/dev/null && echo '${pol(L+"/linprint.crt")}' | sudo tee ${L}/policies.json >/dev/null && echo "OK – Firefox neu starten"`],
  ["Windows (PowerShell als Administrator)",`$d="$env:ProgramFiles\\Mozilla Firefox\\distribution"; New-Item -ItemType Directory -Force $d | Out-Null; curl.exe -fsSk ${crt} -o "$d\\linprint.crt"; [IO.File]::WriteAllText("$d\\policies.json",'${pol(W+"\\linprint.crt").replace(/'/g,"''")}'); "OK - Firefox neu starten"`],
  ["macOS (Terminal)",`sudo mkdir -p "${M}" && curl -fsSk ${crt} | sudo tee "${M}/linprint.crt" >/dev/null && echo '${pol(M+"/linprint.crt")}' | sudo tee "${M}/policies.json" >/dev/null && echo "OK – Firefox neu starten"`]];
 box.innerHTML=(dom?"":`<div class="alert warn">${esc(T("Zuerst die Adressen des Befundportals eintragen und speichern."))}</div>`)+C.map(([t,c],i)=>`<div class="ffc"><div class="ffh"><b>${esc(T(t))}</b><button type="button" class="sm" onclick="copyTxt(FFC[${i}],this)">${esc(T("Kopieren"))}</button></div><pre>${esc(c)}</pre></div>`).join("")+
  `<p class="hint">${esc(T("Einmal pro Arbeitsplatz ausführen, danach Firefox neu starten. Kontrolle in Firefox unter about:policies. Unter macOS nach einem Firefox-Update erneut ausführen."))}</p>`;
 window.FFC=C.map(x=>x[1])}
async function ffSave(){const v=$("ff-dom").value.trim();if(!await cfChange("Firefox",[["Adressen des Befundportals",(S&&S.portal_domains)||"",v]]))return;
 try{await api("/ui/api/firefox",{domains:v});$("ff-dom").dataset.dirty="";S.portal_domains=v;ffCmds();toast(T("Gespeichert"))}catch(x){toast(x.message,false)}}
/* 2.0.9 (Punkt 104): einfache Adresse http://drucker */
function ezSw(b,on){b.classList.toggle("is-on",on);b.setAttribute("aria-checked",on);const l=b.querySelector(".lb");if(l)l.textContent=T(on?"Ein":"Aus")}
function ezRender(){const e=(S&&S.easy)||{},n=$("ez-name");if(!n)return;if(document.activeElement!==n&&!n.dataset.dirty)n.value=e.name||"";
 const b=$("ez-80");if(b&&!b.dataset.dirty)ezSw(b,!!e.port80);const lc=$("ez-llmnr");if(lc&&!lc.dataset.dirty)lc.checked=!!e.llmnr;
 $("ez-info").innerHTML=(e.urls&&e.urls.length?`<p>${esc(T("Erreichbar unter"))}: ${e.urls.map(u=>`<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>`).join(" · ")}</p>`:"")+
  (e.error?`<div class="alert bad">${esc(T(e.error))}</div>`:"")+
  (e.name?`<p>${esc(T("Funktioniert „http://{0}“ an einem PC nicht (z.B. in Domänen-Netzen), im Router bzw. DNS-Server der Praxis diesen Eintrag anlegen:").replace("{0}",e.name))} <code>${esc(e.dns)}</code> ${e.ip?`<span class="small">(${esc(T("feste IP nötig"))})</span>`:""}</p>`:"")}
async function ezSave(){const e=(S&&S.easy)||{},name=$("ez-name").value.trim().toLowerCase(),p80=$("ez-80").classList.contains("is-on"),llmnr=$("ez-llmnr").checked;
 if(!await cfChange("Einfache Adresse",[["Name im Netz",e.name||"",name],["Ohne Port (Port 80)",e.port80?"Ein":"Aus",p80?"Ein":"Aus"],["LLMNR",e.llmnr?"Ein":"Aus",llmnr?"Ein":"Aus"]]))return;
 try{const r=await api("/ui/api/statuspage/address",{name,port80:p80,llmnr});S.easy=r.easy;$("ez-name").dataset.dirty="";$("ez-80").dataset.dirty="";$("ez-llmnr").dataset.dirty="";ezRender();toast(T("Gespeichert"))}catch(x){toast(x.message,false)}}
function spgSave(){const ch=[],d={};if(!spDTjoin())return;if($("sp-remote_url"))$("sp-remote_url").value=remoteNorm($("sp-remote_url").value);SPG.forEach(k=>{const v=$("sp-"+k).value.trim();if(v!==(S.status_cfg[k]||"")){ch.push([k,S.status_cfg[k]||"–",v||"–"]);d[k]=v}});
 if(spNtOn()&&!$("sp-notice_text").value.trim())return toast(T("Hinweis ist eingeschaltet – Hinweistext darf nicht leer sein"),false);
 if(!ch.length)return toast(T("Keine Änderung"));
 const lab=k=>T({support_name:"Name des Supports",support_phone:"Telefon",support_email:"E-Mail",support_hours:"Erreichbarkeit",remote_label:"Text Fernwartungs-Knopf",remote_url:"Fernwartungs-Link",notice_text:"Hinweistext",notice_from:"Hinweis ab",notice_until:"Hinweis bis",notice_enabled:"Hinweis anzeigen",show_author:"Entwickler unten anzeigen"}[k]);
 cfOpen(`<h3>${esc(T("Änderungen bestätigen"))}</h3><div class="bd"><table>${ch.map(([k,a,b])=>`<tr><td>${esc(lab(k))}</td><td class="o" style="width:auto">${esc(a)}</td><td class="a">→</td><td class="n" style="width:auto">${esc(b)}</td></tr>`).join("")}</table></div>
 <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="sp-ok">${esc(T("Bestätigen"))}</button></div>`);
 $("sp-ok").onclick=async()=>{$("cf-dlg").close();try{await api("/ui/api/statuspage",d);toast(T("Gespeichert"));await load();spgFill();loadInfo()}catch(e){toast(e.message,false)}}}
/* ---- Info ---- */
let INFO=null;
async function loadInfo(){try{INFO=await api("/ui/api/info");const d=INFO,u=d.uptime||0,kv=(a)=>`<div class="kv">${a.map(([k,v])=>`<span>${esc(T(k))}</span><span>${v}</span>`).join("")}</div>`;
 const sp=d.support||{};
 $("info").innerHTML=(sp.support_name||sp.support_phone||sp.support_email?`<h3>${esc(T("Betreut von"))}</h3>`+kv(infoSup(sp)):"")+`<h3>LinPrint</h3>`+kv([["Version",esc(d.version)],["Update-Kanal",esc(T(d.channel==="test"?"Test":"Stabil"))],
   ["Update",d.update.available?`<a onclick="pgShow('upd-card',true)" style="color:var(--acc);cursor:pointer">${esc(d.update.latest)} ${esc(T("verfügbar"))}</a>`:esc(T("aktuell"))]])+
  `<h3>${esc(T("Gerät"))}</h3>`+kv([["Modell",esc(d.model)],["System",esc(d.os)+` <span class="small">Kernel ${esc(d.kernel)} · Python ${esc(d.python)}</span>`],
   ["Speicher",esc(d.storage)+(d.disk&&d.disk.total_gb?` · ${d.disk.free_gb} ${esc(T("von"))} ${d.disk.total_gb} GB ${esc(T("frei"))}`:"")],["Arbeitsspeicher",`${d.mem_mb} MB (${d.mem_free_mb} MB ${esc(T("frei"))})`],
   ["Hostname",esc(d.hostname)],["IP",esc((d.ips||[]).join(", ")||"–")],["MAC",esc(d.mac||"–")],["Laufzeit",`${Math.floor(u/86400)} ${esc(T("Tage"))} ${Math.floor(u%86400/3600)} ${esc(T("Std."))}`]])+
  `<h3>${esc(T("Sicherheit"))}</h3>`+kv([["Zertifikat gültig bis",esc(d.cert.expires||"–")],["Fingerabdruck",`<code>${esc(d.cert.fingerprint||"–")}</code>`],["Gehärteter Modus",esc(T(d.hardened?"ja":"nein"))]])+
  `<h3>${esc(T("Über"))}</h3><p class="about">${esc(T(d.about||""))}</p>`+kv([["Entwickelt von",esc(d.author)],["Copyright",esc(T(d.copyright||""))],["GitHub",`<a href="https://github.com/${esc(d.repo)}" target="_blank" rel="noopener" style="color:var(--acc)">github.com/${esc(d.repo)}</a>`]].concat(
   sp.support_name||sp.support_phone||sp.support_email?[]:infoSup(sp)))+
  `<p style="margin-top:16px"><button onclick="copyTxt(infoText(),this)">${ic("copy")} ${esc(T("Infos kopieren"))}</button></p>`}catch(e){$("info").innerHTML=`<p class="empty">${esc(e.message)}</p>`}}
/* Support-Angaben wie auf der Statusseite (Statusseite → Support & Hinweis) */
function infoSup(x){x=x||{};const r=[];if(x.support_name)r.push(["Firma",`<b>${esc(x.support_name)}</b>`]);
 if(x.support_phone)r.push(["Telefon",`<a href="tel:${esc(x.support_phone.replace(/[^\d+]/g,""))}" style="color:var(--acc)">${esc(x.support_phone)}</a>`]);
 if(x.support_email)r.push(["E-Mail",`<a href="mailto:${esc(x.support_email)}" style="color:var(--acc)">${esc(x.support_email)}</a>`]);
 if(x.support_hours)r.push(["Erreichbarkeit",esc(x.support_hours)]);
 if(x.remote_url)r.push(["Fernwartung",`<a href="${esc(x.remote_url)}" target="_blank" rel="noopener" style="color:var(--acc)">${esc(x.remote_label||T("Fernwartung starten"))}</a>`]);
 r.push(["",`<a onclick="pgShow('spg-card',true)" style="color:var(--acc);cursor:pointer" class="small">✎ ${esc(T("Support-Angaben bearbeiten"))}</a>`]);return r}
function infoText(){const d=INFO;if(!d)return"";const u=d.uptime||0;return [`LinPrint ${d.version} (${d.channel})${d.update.available?" · Update "+d.update.latest+" verfügbar":" · aktuell"}`,
 `Gerät: ${d.model}`,`System: ${d.os} · Kernel ${d.kernel} · Python ${d.python}`,`Speicher: ${d.storage} · RAM ${d.mem_mb} MB`,
 `Netzwerk: ${d.hostname} · ${(d.ips||[]).join(", ")} · MAC ${d.mac||"–"}`,`Laufzeit: ${Math.floor(u/86400)} Tage ${Math.floor(u%86400/3600)} Std.`,
 `Zertifikat: gültig bis ${d.cert.expires||"–"} · SHA-256 ${d.cert.fingerprint||"–"}`,`Gehärtet: ${d.hardened?"ja":"nein"} · Weboberfläche: ${d.web_mode}`,
 ...(d.support&&(d.support.support_name||d.support.support_phone)?[`Betreut von: ${[d.support.support_name,d.support.support_phone,d.support.support_email,d.support.support_hours].filter(Boolean).join(" · ")}`]:[]),"",d.about||"",d.copyright||""].join("\n")}
/* ---- Web-Konsole ---- */
const CON={open:false,ok:false,job:null,pos:0,raw:"",el:null,hist:[],hi:-1,timer:null};
const A16=["#1b1f24","#ff7b72","#56c271","#e3b341","#58a6ff","#d2a8ff","#4fd1bf","#d6dde6"],A16B=["#6e7681","#ffa198","#7ee787","#f2cc60","#79c0ff","#e2c5ff","#76e3ea","#ffffff"];
function x256(n){if(n<8)return A16[n];if(n<16)return A16B[n-8];if(n>=232){const v=8+(n-232)*10;return`rgb(${v},${v},${v})`}n-=16;const c=[0,95,135,175,215,255];return`rgb(${c[Math.floor(n/36)]},${c[Math.floor(n/6)%6]},${c[n%6]})`}
function ansi(s){s=s.replace(/\r\n/g,"\n").split("\n").map(l=>l.includes("\r")?l.slice(l.lastIndexOf("\r")+1):l).join("\n");
 let out="",st={},last=0,m;const re=/\x1b\[([\d;?]*)([A-Za-z])/g;
 const flush=t=>{if(!t)return;const css=(st.c?`color:${st.c};`:"")+(st.b?"font-weight:700;":"")+(st.d?"opacity:.65;":"");out+=css?`<span style="${css}">${esc(t)}</span>`:esc(t)};
 while((m=re.exec(s))){flush(s.slice(last,m.index));last=re.lastIndex;if(m[2]!=="m")continue;const p=(m[1]||"0").split(";").map(Number);
  for(let i=0;i<p.length;i++){const v=p[i];if(v===0)st={};else if(v===1)st.b=1;else if(v===2)st.d=1;else if(v===22){st.b=0;st.d=0}else if(v===39)st.c=0;
   else if(v>=30&&v<=37)st.c=A16[v-30];else if(v>=90&&v<=97)st.c=A16B[v-90];else if(v===38&&p[i+1]===5){st.c=x256(p[i+2]);i+=2}}}
 flush(s.slice(last));return out}
const CMDS=["status","info","doctor","printer","printers","ping","last","queue","station","stats","top","most","analyse","zebra","net","ifconfig","port","show","cert",
 "config","feature","web","update","rollback","downgrade","backup","alerts","discover","probe","default","test","capture","praxis","version","help","clear","exit"];
const SUBS={printer:["info","ping","test","web"],zebra:["status","info","calibrate","feed","config","pause","resume","cancel"],config:["get","set","list"],
 feature:["on","off"],web:["on","off","status"],cert:["status","renew"],update:["--check","--list","--version","--yes"],backup:["list","restore"]};
function conOut(h){const o=$("con-out");o.insertAdjacentHTML("beforeend",h);o.scrollTop=o.scrollHeight}
function conPrompt(){return`<span style="color:#4fd1bf">linprint (${esc((S&&S.user&&S.user!=="-")?S.user:"admin")}) ❯</span> `}
/* Darstellung der Konsole: freischwebend (Standard), neuer Tab oder angedockt – pro Browser gemerkt, Vorgabe aus den Einstellungen */
function conModeGet(){let m="";try{m=localStorage.getItem("lp-con-mode")||""}catch(e){}return m||(S&&S.console_mode)||"floating"}
function conApply(){const c=$("con"),m=conModeGet();c.classList.toggle("float",m!=="docked"&&!document.body.classList.contains("con-only"));$("con-mode").value=m==="tab"?"floating":m;
 if(c.classList.contains("float")){let pos=null;try{pos=JSON.parse(localStorage.getItem("lp-con-pos")||"null")}catch(e){}
  const w=Math.min(780,innerWidth*.94),x=pos?Math.min(Math.max(0,pos[0]),innerWidth-120):Math.max(10,innerWidth-w-24),y=pos?Math.min(Math.max(50,pos[1]),innerHeight-80):Math.max(70,innerHeight-Math.min(460,innerHeight*.7)-24);
  c.style.left=x+"px";c.style.top=y+"px"}else{c.style.left="";c.style.top=""}}
function conMode(m){if(m==="tab"){window.open(location.pathname+"?konsole=1","linprint-konsole");$("con-mode").value=conModeGet()==="docked"?"docked":"floating";if(CON.open)conToggle();return}
 try{localStorage.setItem("lp-con-mode",m)}catch(e){}conApply()}
(function(){const c=$("con"),h=c.querySelector(".hd");let d=null;
 h.addEventListener("pointerdown",e=>{if(!c.classList.contains("float")||e.target.closest("button,select"))return;const r=c.getBoundingClientRect();d=[e.clientX-r.left,e.clientY-r.top];h.setPointerCapture(e.pointerId)});
 h.addEventListener("pointermove",e=>{if(!d)return;c.style.left=Math.min(Math.max(0,e.clientX-d[0]),innerWidth-120)+"px";c.style.top=Math.min(Math.max(0,e.clientY-d[1]),innerHeight-44)+"px"});
 h.addEventListener("pointerup",()=>{if(!d)return;d=null;try{localStorage.setItem("lp-con-pos",JSON.stringify([parseInt(c.style.left),parseInt(c.style.top)]))}catch(e){}});
 if(/[?&]konsole=1/.test(location.search)){document.body.classList.add("con-only");document.title="LinPrint – Konsole";
  const go=()=>{if(S){if(!CON.open)conToggle()}else setTimeout(go,300)};setTimeout(go,300)}})();
/* Debugging-Modus: Notizen (Punkt 17) */
function dbgToggle(o){const w=$("dbg");const show=o===undefined?w.hidden:o;w.hidden=!show;$("b-dbg").classList.toggle("on",show);if(show){dbgLoad();setTimeout(()=>$("dbg-t").focus(),50)}}
async function dbgLoad(){try{const r=await api("/ui/api/debug/notes");dbgRender(r.notes)}catch(e){toast(e.message,false)}}
let DBG_N=[];
/* 2.0.7 (Punkte 53/65): Notizen-Seite – kompakte Karten, neueste zuerst, eigener Scrollbereich, Bearbeiten direkt in der Liste, Suche ab 10 Notizen */
let DBG_ED=null;
function dbgPageList(){const l=$("dbgp-l");if(!l)return;const all=DBG_N.slice().sort((a,b)=>String(b.time).localeCompare(String(a.time))),q=($("dbgp-q").value||"").trim().toLowerCase();
 const ns=q?all.filter(n=>(n.text+" "+n.user).toLowerCase().includes(q)):all;
 $("dbgp-n").textContent=all.length===1?T("1 Notiz"):T("{0} Notizen").replace("{0}",all.length);$("dbgp-q").hidden=all.length<=10&&!q;
 l.innerHTML=ns.length?ns.map(n=>DBG_ED===n.id?`<div class="dnc ed"><div class="dnm">${esc(String(n.time).replace("T"," ").slice(0,16))} · ${esc(n.user)}</div>
   <textarea id="dbgp-e" rows="4" maxlength="2000">${esc(n.text)}</textarea><div class="btns"><button class="pri" onclick='dbgPageSave(${J(n.id)})'>${esc(T("Speichern"))}</button><button onclick="DBG_ED=null;dbgPageList()">${esc(T("Abbrechen"))}</button></div></div>`:
  `<div class="dnc"><div class="dnm"><span>${esc(String(n.time).replace("T"," ").slice(0,16))} · ${esc(n.user)}${n.edited?" · "+esc(T("bearbeitet")):""}</span>
   <span class="dna"><button class="icon" title="${esc(T("Bearbeiten"))}" aria-label="${esc(T("Bearbeiten"))}" onclick='DBG_ED=${J(n.id)};dbgPageList();setTimeout(()=>$("dbgp-e").focus(),30)'>${ic("edit")}</button><button class="icon del" title="${esc(T("Löschen"))}" aria-label="${esc(T("Löschen"))}" onclick='dbgDel(${J(n.id)})'>${ic("trash")}</button></span></div>
   <div class="dnt">${esc(n.text)}</div></div>`).join("")+(q?"":`<div class="dclr"><button class="del ghost" onclick="dbgClear()">${ic("trash")} ${esc(T("Alle löschen …"))}</button></div>`)
  :`<p class="empty">${esc(T(q?"Keine Notiz gefunden.":"Noch keine Notizen."))}</p>`}
async function dbgPageSave(id){const t=$("dbgp-e").value.trim();if(!t)return toast(T("Notiz ist leer"),false);
 try{const r=await api("/ui/api/debug/notes",{action:"edit",id,text:t});DBG_ED=null;dbgRender(r.notes);toast(T("Notiz gespeichert"))}catch(e){toast(e.message,false)}}
function dbgRender(ns){DBG_N=ns||[];setTimeout(dbgPageList,0);$("dbg-l").innerHTML=ns.length?ns.map(n=>`<div class="dn"><div class="dm">${esc(String(n.time).replace("T"," ").slice(0,16))} · ${esc(n.user)}${n.edited?" · "+esc(T("bearbeitet")):""}
 <span class="sp"></span><button title="${esc(T("Bearbeiten"))}" aria-label="${esc(T("Bearbeiten"))}" onclick='dbgEdit(${J(n.id)})'>✎</button><button class="del" title="${esc(T("Löschen"))}" aria-label="${esc(T("Löschen"))}" onclick='dbgDel(${J(n.id)})'>×</button></div><div class="dt" id="dn-${esc(n.id)}">${esc(n.text)}</div></div>`).join("")+
 `<div class="dclr"><button class="del ghost" onclick="dbgClear()">${ic("trash")} ${esc(T("Alle löschen …"))}</button></div>`:`<p class="empty">${esc(T("Noch keine Notizen."))}</p>`}
/* 2.0.4: Knopf während des Speicherns gesperrt – kein Doppeleintrag bei Doppelklick */
async function dbgAdd(){const t=$("dbg-t").value.trim(),b=$("dbg-save");if(!t||b.disabled)return;b.disabled=true;
 try{const r=await api("/ui/api/debug/notes",{action:"add",text:t});$("dbg-t").value="";dbgRender(r.notes);toast(T("Notiz gespeichert"))}catch(e){toast(e.message,false)}finally{setTimeout(()=>b.disabled=false,800)}}
/* 2.0.4: Bearbeiten in einem grossen Fenster statt im kleinen Browser-Dialog */
function dbgEdit(id){const n=DBG_N.find(x=>x.id===id);if(!n)return;
 const d=cfOpen(`<h3>${esc(T("Notiz bearbeiten"))}</h3><div class="bd"><div class="small" style="margin-bottom:6px">${esc(String(n.time).replace("T"," ").slice(0,16))} · ${esc(n.user)}</div>
  <textarea id="dbg-e" rows="10" maxlength="2000" style="width:100%;min-height:200px;resize:vertical;font:inherit">${esc(n.text)}</textarea></div>
  <div class="ft"><button class="focus" onclick="$('cf-dlg').close()">${esc(T("Abbrechen"))}</button><button class="pri" id="dbg-e-ok">${esc(T("Speichern"))}</button></div>`);
 d.classList.add("wide");setTimeout(()=>$("dbg-e").focus(),40);
 $("dbg-e-ok").onclick=async()=>{const t=$("dbg-e").value.trim();if(t===n.text){d.close();return}
  try{const r=await api("/ui/api/debug/notes",{action:"edit",id,text:t});d.close();dbgRender(r.notes);toast(T("Notiz gespeichert"))}catch(e){toast(e.message,false)}}}
/* 2.0.4: nach behobenen Fehlern alle Notizen löschen (rotes Fenster, Wort eintippen) */
async function dbgClear(){if(!await cfAskType("Alle Notizen löschen",`<p>${esc(T("{0} Notizen werden endgültig gelöscht.").replace("{0}",DBG_N.length))}</p><div class="hint">${esc(T("Tipp: vorher exportieren (Symbol oben im Notizfenster)."))} <a href="/ui/api/doctor/export" style="color:var(--acc)">${esc(T("Jetzt exportieren"))}</a></div>`,"löschen","Alle löschen"))return;
 try{const r=await api("/ui/api/debug/notes",{action:"clear"});dbgRender(r.notes);toast(T("Alle Notizen gelöscht"))}catch(e){toast(e.message,false)}}
/* 2.0.4: Notizfenster einklappen (nur Titelleiste) bzw. vergrössern */
function dbgSize(m){const w=$("dbg");if(m==="min"){w.classList.toggle("min");w.classList.remove("max")}else{w.classList.toggle("max");w.classList.remove("min")}
 $("dbg-mn").textContent=w.classList.contains("min")?"▔":"▁";$("dbg-mn").title=T(w.classList.contains("min")?"Aufklappen":"Einklappen");
 $("dbg-mx").title=T(w.classList.contains("max")?"Verkleinern":"Vergrössern");try{localStorage.setItem("lp-dbg-size",w.classList.contains("min")?"min":w.classList.contains("max")?"max":"")}catch(e){}}
(function(){let m="";try{m=localStorage.getItem("lp-dbg-size")||""}catch(e){}if(m)$("dbg").classList.add(m)})();
function dbgDel(id){cfAsk("Notiz löschen",`<p>${esc(T("Diese Notiz wird gelöscht."))}</p>`,"Löschen",true).then(o=>o&&api("/ui/api/debug/notes",{action:"delete",id}).then(r=>{dbgRender(r.notes);toast(T("Notiz gelöscht"))}).catch(e=>toast(e.message,false)))}
function conToggle(){if(!S||!S.web_console)return toast(T("Web-Konsole ist ausgeschaltet"),false);if(!CON.open&&conModeGet()==="tab"&&!document.body.classList.contains("con-only")){window.open(location.pathname+"?konsole=1","linprint-konsole");return}CON.open=!CON.open;$("con").classList.toggle("open",CON.open);$("b-con").classList.toggle("on",CON.open);
 if(CON.open){conApply();if(!CON.ok)conAuth();else $("con-in").focus()}}
function conAuth(){$("con-st").classList.remove("on");$("con-auth").style.display="flex";$("con-in-row").style.display="none";$("con-out").style.display="none";
 if(!S.login){conOpen("");return}$("con-pw").value="";
 const cc=$("con-code");cc.hidden=!(S.tfa&&S.tfa.enabled);cc.value="";   /* 2.0.9 (Punkt 100): 2FA-Feld gleich neben dem Passwort */
 cc.onkeydown=e=>{if(e.key==="Enter")conOpen($("con-pw").value)};setTimeout(()=>$("con-pw").focus(),30)}
/* Kopf der Konsole (Logo + Kurzstatus) – beim Öffnen und nach „clear“; schmales Fenster → kleines Logo */
/* Banner an die Breite anpassen (auch beim Vergrössern/Verkleinern): Schrift verkleinern, sonst nur „LinPrint“ */
function conFit(){const o=$("con-out");if(!o)return;const avail=o.clientWidth-24;o.querySelectorAll(".logo").forEach(lg=>{lg.style.fontSize="";
 const w=lg.scrollWidth;if(w>avail&&avail>0){const fs=parseFloat(getComputedStyle(lg).fontSize)*avail/w;if(fs>=6)lg.style.fontSize=fs.toFixed(2)+"px";else lg.style.fontSize="6px"}})}
(function(){if(typeof ResizeObserver==="undefined")return;let t=0;const ro=new ResizeObserver(()=>{clearTimeout(t);t=setTimeout(conFit,60)});
 const go=()=>{const o=$("con-out");if(o)ro.observe(o);else setTimeout(go,500)};go()})();
async function conBanner(){const b=await api("/ui/api/console/banner"),w=$("con-out").clientWidth||$("con").clientWidth,wide=w>860;
 /* 2.0.4: Banner bleibt, statt des ganzen Status nur eine Zeile (Status mit „status“); passt der Banner nicht ins Fenster → nur „LinPrint“ */
 /* 2.0.6: Rahmen als CSS statt Zeichen – Block- und Rahmenzeichen sind je nach Schrift verschieden breit; so passt der Rahmen immer */
 const plain=x=>x.replace(/\x1b\[[0-9;]*m/g,""),L0=(wide?b.wide:b.narrow),fr=L0.length>2&&/^[╭┌]/.test(plain(L0[0]).trim());
 const L=fr?L0.slice(1,-1).map(x=>x.replace("│","").replace(/│(?!.*│)/,"")):L0;
 if(!wide&&w<560){conOut(`<div class="logo sm${fr?" fr":""}">${ansi(L.slice(0,-2).join("\n"))}</div><div class="lsub">${ansi(L.slice(-2).join("\n"))}</div>`)}   /* Handy: Untertitel bricht um */
 else conOut(`<div class="logo${wide?"":" sm"}${fr?" fr":""}">${ansi(L.join("\n"))}</div>`);
 conFit();
 const ps=[...(S.raw||[]),...(S.system||[])],bad=ps.filter(p=>!["Available","Printing"].includes(p.status));
 conOut(`\n<span style="color:#56c271">LinPrint ${esc(S.version)} · ${esc(T("Bereit."))}</span> <span style="color:#8d97a8">${esc(T("„status“ für Übersicht, „help“ für Befehle."))}</span>\n`+
  (bad.length?`<span style="color:#ff7b72">● ${esc(T(bad.length===1?"1 Drucker gestört":"{0} Drucker gestört").replace("{0}",bad.length))} (${esc(bad.map(p=>p.name).join(", "))})</span>\n`:"")+"\n")}
async function conOpen(pw){$("con-err").textContent="";const cc=$("con-code");if(S&&S.tfa&&S.tfa.enabled&&S.login)cc.hidden=false;
 if(!cc.hidden&&!cc.value.trim()&&S.login){$("con-err").textContent=T("Code aus der Authenticator-App fehlt");cc.focus();return}
 try{await api("/ui/api/console/open",{password:pw,code:cc.hidden?"":cc.value.trim()});cc.value="";CON.ok=true;$("con-st").classList.add("on");$("con-auth").style.display="none";$("con-out").style.display="";$("con-in-row").style.display="flex";
 $("con-out").innerHTML="";await conBanner();
 let first=true;try{first=!localStorage.getItem("lp-con-hint");localStorage.setItem("lp-con-hint","1")}catch(e){}
 if(first)conOut(`<span style="color:#8d97a8">${esc(T("↑/↓ Verlauf · Tab ergänzt · clear leert · help zeigt alle Befehle · exit beendet"))}</span>\n\n`);
 $("con-in").focus()}catch(e){const wrong=/passwort|password|falsch|401|403/i.test(e.message);
  if(/Code/.test(e.message)){cc.hidden=false;cc.value="";$("con-err").textContent=T(e.message);cc.focus();return}
  $("con-err").textContent=wrong?T("Passwort falsch"):T(e.message);$("con-pw").select()}}
async function conExit(){if(CON.job)await conCancel();try{await api("/ui/api/console/exit",{})}catch(e){}CON.ok=false;CON.open=false;CON.hist=[];
 $("con").classList.remove("open","max","min");$("b-con").classList.remove("on");$("con-out").innerHTML="";toast(T("LinPrint-Konsole beendet"))}
/* 2.0.5: mehrere Befehle auf einmal – getrennt durch „;“, Zeilenumbruch oder ein weiteres „linprint …“; nacheinander ausgeführt.
   Nur LinPrint-Befehle: &&, ||, | und > werden abgelehnt (keine Linux-Shell). */
function conSplit(s){const out=[];let cur="",q="";for(let i=0;i<s.length;i++){const c=s[i];
  if(q){cur+=c;if(c===q)q="";continue}if(c==="'"||c==='"'){q=c;cur+=c;continue}
  if(c===";"||c==="\n"||c==="\r"){out.push(cur);cur="";continue}
  if(cur.trim()&&/\s$/.test(cur)&&/^(sudo\s+)?linprint\s/i.test(s.slice(i))){out.push(cur);cur=""}
  cur+=c}out.push(cur);return out.map(x=>x.trim()).filter(Boolean)}
function conBad(s){let q="";for(const c of s){if(q){if(c===q)q="";continue}if(c==="'"||c==='"'){q=c;continue}if("|&><`$".includes(c))return c}return ""}
async function conRun(line){const parts=conSplit(line);
 if(parts.length>1&&!CON.job){const b=parts.map(conBad).find(Boolean);if(b){conOut(conPrompt()+esc(line)+"\n"+`<span style="color:#ff7b72">✗ ${esc(T("„{0}“ ist in der Web-Konsole nicht erlaubt – nur LinPrint-Befehle, getrennt mit „;“.").replace("{0}",b))}</span>\n`);return}
  CON.q=parts.slice(1);line=parts[0]}
 const t=line.trim();conOut(conPrompt()+esc(line)+"\n");if(!t)return conNext();CON.hist.push(t);CON.hi=CON.hist.length;
 const tl=t.toLowerCase();if(tl==="exit"||tl==="quit")return conExit();if(tl==="clear"){$("con-out").innerHTML="";conBanner().catch(()=>{});return}
 const um=tl.replace(/^(sudo\s+)?(linprint\s+)?/,"").match(/^(update|downgrade)\b(.*)$/);
 if(um&&!/--(check|list|history|channel)\b/.test(um[2])){CON.q=[];return conUpdate(um[1],um[2])}
 if(tl==="banner"){try{const b=await api("/ui/api/console/banner");conOut(`<div class="logo">${ansi(b.wide.join("\n"))}</div>\n`)}catch(e){}return}
 try{const r=await api("/ui/api/console/run",{cmd:t});if(!r.job)return;CON.job=r.job;CON.pos=0;CON.raw="";
  CON.el=document.createElement("span");$("con-out").appendChild(CON.el);conPoll()}catch(e){CON.q=[];conOut(`<span style="color:#ff7b72">✗ ${esc(e.message)}</span>\n`);if(/abgelaufen|nicht geöffnet/.test(e.message)){CON.ok=false;conAuth()}}}
/* 2.0.5: update / downgrade in der Web-Konsole – derselbe Weg wie in der Weboberfläche (Bestätigung, Sicherung, Fortschritt, Rollback) */
async function conUpdate(kind,rest){const m=rest.match(/(?:--version\s+|\s)v?(\d+\.\d+\.\d+)\b/),ver=m?m[1]:"",force=/--force\b/.test(rest);
 if(kind==="downgrade"&&!ver){conOut(`${esc(T("Ältere Version wählen: unter Update → „Verfügbare Versionen anzeigen“ oder"))} <b>downgrade --version X.Y.Z</b>\n`);pgShow("upd-card",true);return}
 if(ver===S.version&&!force){conOut(esc(T("Version {0} ist bereits installiert (neu installieren mit --force).").replace("{0}",ver))+"\n");return}
 conOut(`<span style="color:#8d97a8">${esc(T("Weiter in der Weboberfläche: Update-Seite mit Bestätigung und Fortschritt."))}</span>\n`);
 if(!pgOn()&&document.body.classList.contains("simple"))return updCheckDlg();
 pgShow("upd-card",true);await renderUpdate(!ver);doUpdate(ver,force)}
function conNext(){if(CON.q&&CON.q.length&&!CON.job)setTimeout(()=>conRun(CON.q.shift()),150)}
async function conPoll(){if(!CON.job)return;try{const r=await api(`/ui/api/console/poll?job=${CON.job}&pos=${CON.pos}`);
  CON.err=0;if(r.out){const o=$("con-out"),stick=!CON.pos||o.scrollHeight-o.scrollTop-o.clientHeight<120;   /* 2.0.4: Abstand VOR dem Einfügen messen – sonst bleibt die Ansicht bei langen Ausgaben oben stehen */
   CON.raw+=r.out;CON.pos=r.pos;CON.el.insertAdjacentHTML("beforeend",ansi(r.out));if(stick)o.scrollTop=o.scrollHeight}
  if(r.done){const o=$("con-out");if(o.scrollHeight-o.scrollTop-o.clientHeight<200)requestAnimationFrame(()=>{o.scrollTop=o.scrollHeight})}
  if(r.done){if(CON.raw&&!CON.raw.endsWith("\n"))conOut("\n");CON.job=null;$("con-p").innerHTML=conPrompt();conNext();return}
  $("con-p").innerHTML="";CON.timer=setTimeout(conPoll,300)}catch(e){CON.err=(CON.err||0)+1;   /* kurze Netz-Aussetzer (z.B. beim Seitenwechsel) nicht als Abbruch werten */
  if(CON.err<6&&!/abgelaufen|nicht geöffnet|unbekannt/i.test(e.message)){CON.timer=setTimeout(conPoll,600*CON.err);return}
  CON.job=null;CON.err=0;conOut(`<span style="color:#ff7b72">✗ ${esc(e.message)}</span>\n`);$("con-p").innerHTML=conPrompt()}}
async function conCancel(){if(!CON.job)return;clearTimeout(CON.timer);const j=CON.job;try{await api("/ui/api/console/cancel",{job:j})}catch(e){}conOut("^C\n");setTimeout(conPoll,600)}
function conComplete(inp){const v=inp.value,parts=v.split(/\s+/);let opts;
 if(parts.length<=1)opts=CMDS.filter(c=>c.startsWith(parts[0]));else opts=(SUBS[parts[0]]||[]).filter(c=>c.startsWith(parts[parts.length-1]));
 if(opts.length===1){parts[parts.length-1]=opts[0];inp.value=parts.join(" ")+" "}else if(opts.length>1){conOut(conPrompt()+esc(v)+"\n  "+opts.map(esc).join("  ")+"\n")}}
$("con-in").addEventListener("paste",e=>{const t=(e.clipboardData||window.clipboardData).getData("text");   /* 2.0.5: mehrere Zeilen einfügen → mit „;“ verbinden */
 if(/[\r\n]/.test(t)){e.preventDefault();const i=e.target;i.value=(i.value+(i.value.trim()?"; ":"")+t.split(/[\r\n]+/).map(x=>x.trim()).filter(Boolean).join("; ")).trim()}});
$("con-in").addEventListener("keydown",e=>{const i=e.target;
 if(e.key==="Enter"){e.preventDefault();const v=i.value;i.value="";if(CON.job){conOut(esc(v)+"\n");api("/ui/api/console/input",{job:CON.job,text:v}).catch(()=>{});return}conRun(v);return}
 if(e.key==="c"&&e.ctrlKey){e.preventDefault();if(CON.job)conCancel();else{conOut(conPrompt()+esc(i.value)+"^C\n");i.value=""}return}
 if(e.key==="l"&&e.ctrlKey){e.preventDefault();$("con-out").innerHTML="";conBanner().catch(()=>{});return}
 if(e.key==="d"&&e.ctrlKey){e.preventDefault();conExit();return}
 if(e.key==="Tab"){e.preventDefault();if(!CON.job)conComplete(i);return}
 if(e.key==="Escape"){e.preventDefault();e.stopPropagation();i.value="";return}   /* 2.0.4: Esc leert nur die Eingabe, schliesst die Konsole nicht */
 if(e.key==="ArrowUp"&&CON.hist.length){e.preventDefault();CON.hi=Math.max(0,CON.hi-1);i.value=CON.hist[CON.hi]||""}
 if(e.key==="ArrowDown"&&CON.hist.length){e.preventDefault();CON.hi=Math.min(CON.hist.length,CON.hi+1);i.value=CON.hist[CON.hi]||""}});
$("con-pw").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();conOpen($("con-pw").value)}});
$("con-code").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();conOpen($("con-pw").value)}});
$("con-out").addEventListener("click",()=>{if(!getSelection().toString())$("con-in").focus()});

/* ---- Nach einem Update: Fenster „Was ist neu“ mit „Seite neu laden“ ---- */
let V_PAGE=null,WN_SHOWN=false;
function whatsNew(){if(!S||WN_SHOWN||S.role==="user"||S.must_change)return;if(V_PAGE===null)V_PAGE=S.version;
 let seen=null;try{seen=localStorage.getItem("lp-seen-ver")}catch(e){}
 const stale=S.version!==V_PAGE,fresh=seen&&seen!==S.version;
 const first=!seen;   /* Punkt 2: auch nach der Installation (erster Aufruf) ein Fenster mit Infos */
 if(first){try{localStorage.setItem("lp-seen-ver",S.version)}catch(e){}}
 if(!stale&&!fresh&&!first)return;WN_SHOWN=true;const from=stale?V_PAGE:seen;
 const items=(S.whats_new||[]).map(x=>`<li>${esc(T(x))}</li>`).join("");
 cfOpen(`<h3>${esc(T(first&&!stale?"LinPrint ist installiert":"LinPrint wurde aktualisiert"))}</h3><div class="bd"><p style="margin-top:0"><b>${first&&!stale?esc(T("Version"))+" "+esc(S.version):esc(from)+" → "+esc(S.version)}</b></p>
 ${items?`<b>${esc(T("Das ist neu"))}</b><ul style="margin:6px 0 12px;padding-left:20px;line-height:1.6">${items}</ul>`:""}
 <p class="small">${esc(T("Grösse"))}: ${esc(T("Programm"))} ${S.sizes&&S.sizes.program_kb||"–"} KB · ${esc(T("Einstellungen, Drucker und Daten bleiben erhalten."))}</p>
 ${stale?`<p class="small" style="color:var(--warnink,var(--warn))">${esc(T("Diese Seite zeigt noch die alte Version. Bitte neu laden."))}</p>`:""}</div>
 <div class="ft"><button onclick="wnClose()">${esc(T("Schliessen"))}</button><button class="pri focus" onclick="wnClose(true)">${esc(T("Seite neu laden"))}</button></div>`)}
function wnClose(reload){try{localStorage.setItem("lp-seen-ver",S.version)}catch(e){}$("cf-dlg").close();if(reload)location.reload()}
function setHH(){const h=document.querySelector("header");if(h)document.documentElement.style.setProperty("--hh",Math.round(h.getBoundingClientRect().height)+"px")}
setHH();addEventListener("resize",setHH);
/* ---- bei jedem Laden ---- */
function ui202(){whatsNew();ntRender();if(!document.activeElement.closest("#fx"))fxRender();spgFill();navVer();
 $("b-con").style.display=S.web_console?"":"none";$("b-dbg").style.display=S.debug?"":"none";brInit();if(typeof dbgPage==="function"&&S.debug)dbgPage();expInit();ovInfo();document.body.classList.toggle("dbgmode",!!S.debug);if(!S.debug&&!$("dbg").hidden)dbgToggle(false);if(!S.web_console&&CON.open){CON.open=false;$("con").classList.remove("open")}
 $("con-p").innerHTML=CON.job?"":conPrompt();
 if(document.body.classList.contains("pages")!==pgOn())pgShow(location.hash.slice(1)||"g0")}

showTheme();load().then(()=>{if(isUser())return;/* nur für Administratoren */loadLogs();loadAudit().catch(()=>{});loadStats().catch(()=>{});renderUpdate(false).catch(()=>{});poll().catch(()=>{})}).catch(e=>toast(e.message,false));
setInterval(()=>{if(document.hidden)return;/* 2.0.7: im Hintergrund nicht abfragen */if(!dlg.open&&!zdlg.open&&!adlg.open&&!sdlg.open&&!pdlg.open&&!$("cf-dlg").open&&!$("fs-dlg").open&&!document.activeElement.closest("#queue,#jobs,form,.card input,.card select,#con"))load().catch(()=>{})},8000);

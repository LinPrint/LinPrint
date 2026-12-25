"""Handbücher als PDF bauen (wkhtmltopdf):

    python3 tools/build_docs.py

Erzeugt in docs/:
  LinPrint_Praxis-Handbuch_<VERSION>.pdf      – für das Praxispersonal (auch über die Statusseite abrufbar)
  LinPrint_Handbuch_IT_<VERSION>.pdf          – für IT-Dienstleister (Installation, Betrieb, Shell, RMM)
  LinPrint_Installation_Pi_<VERSION>.pdf      – Kurzanleitung Raspberry Pi 4/5 (Image, Erststart, IP)
Bilder: docs/img/*.jpg (Bildschirmfotos der Weboberfläche im Grau-Modus).
"""
import html
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
import linprint as lp  # noqa: E402

V = lp.VERSION
IMG = os.path.join(ROOT, "docs", "img")
E = html.escape

CSS = """
body { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 10.6pt; line-height: 1.5; color: #1d2530; }
h1 { font-size: 24pt; color: #0f766e; margin: 0 0 6px; }
h2 { font-size: 15pt; color: #0f766e; border-bottom: 2px solid #0f766e; padding-bottom: 3px; margin: 22px 0 10px; page-break-after: avoid; }
h3 { font-size: 12pt; margin: 16px 0 6px; page-break-after: avoid; }
p { margin: 5px 0 8px; }
code, .mono { font-family: 'DejaVu Sans Mono', monospace; font-size: 9pt; background: #eef2f5; padding: 1px 4px; border-radius: 3px; }
pre { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.8pt; background: #1d2430; color: #e3e8ef; padding: 9px 11px; border-radius: 6px;
      white-space: pre-wrap; page-break-inside: avoid; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 12px; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th, td { border: 1px solid #ccd4dc; padding: 5px 7px; text-align: left; vertical-align: top; font-size: 9.6pt; }
th { background: #e7f3f1; }
img.shot { display: block; max-width: 100%; max-height: 92mm; margin-left: auto; margin-right: auto; border: 1px solid #b8c1cc; border-radius: 6px; margin: 6px 0 2px; page-break-inside: avoid; }
.cap { font-size: 8.8pt; color: #5b6672; margin: 0 0 12px; }
.box { border: 1px solid #b8c1cc; border-left: 5px solid #0f766e; border-radius: 6px; padding: 8px 12px; margin: 10px 0; page-break-inside: avoid; background: #f6faf9; }
.warn { border-left-color: #c77700; background: #fff8ec; }
.bad { border-left-color: #c01f2a; background: #fff1f0; }
.title { margin-top: 70mm; text-align: center; }
.title .sub { font-size: 13pt; color: #4f5868; }
.title .meta { margin-top: 40mm; font-size: 9.5pt; color: #5b6672; }
.pb { page-break-before: always; }
ol li, ul li { margin: 3px 0; }
.toc a { color: #1d2530; text-decoration: none; }
.toc li { margin: 2px 0; }
.step { display: inline-block; width: 22px; height: 22px; border-radius: 50%; background: #0f766e; color: #fff; text-align: center;
        font-weight: bold; line-height: 22px; margin-right: 6px; }
"""

LOGO = """<svg width="70" height="70" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0f766e"/>
<rect x="14" y="16" width="36" height="32" rx="4" fill="#fff"/><path d="M22 32h12M28 26v12" stroke="#0f766e" stroke-width="5" stroke-linecap="round"/>
<path d="M40 24v16M44 24v16" stroke="#ff8c42" stroke-width="2.5"/></svg>"""


# 2.0.9: neue Bildschirmfotos (Grau-Modus, Beispieldaten) haben Vorrang vor den älteren
NEW = {"status": "209-statusseite", "bell": "209-meldungen", "pcs": "209-pcs", "features": "209-funktionen",
       "seccheck": "209-sicherheit", "login": "209-login", "stats": "209-statistik", "jobs": "209-auftraege",
       "overview": "209-uebersicht", "console": "209-konsole", "info": "209-info", "doctor": "209-diagnose",
       "stations": "209-arbeitsplaetze", "printers": "209-drucker"}


def shot(name, cap=""):
    p = os.path.join(IMG, NEW.get(name, name) + ".jpg")
    if not os.path.exists(p):
        p = os.path.join(IMG, name + ".jpg")
    if not os.path.exists(p):
        return ""
    return f'<img class="shot" src="file://{p}"><p class="cap">{E(cap)}</p>'


def title_page(title, sub):
    return (f'<div class="title">{LOGO}<h1>{E(title)}</h1><div class="sub">{E(sub)}</div>'
            f'<div class="meta">LinPrint {V} · © 2026 Adrian Meier · Alle Rechte vorbehalten<br>'
            f'github.com/LinPrint/LinPrint</div></div>')


def table(head, rows):
    return ("<table><tr>" + "".join(f"<th>{E(h)}</th>" for h in head) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>")


def c(x):
    return f"<code>{E(x)}</code>"


# --------------------------------------------------------------------------- Praxis-Handbuch
def praxis():
    h = [title_page("Praxis-Handbuch", "Etiketten drucken mit LinPrint – für das Praxisteam")]
    h.append('<h2 class="pb">1. Was ist LinPrint?</h2>'
             '<p>LinPrint ist die kleine Box (ein Raspberry Pi), über die Ihre Praxis Etiketten und Dokumente druckt. '
             'Wenn Sie in der Praxissoftware oder im Befundportal auf „Drucken“ klicken, schickt der Browser den Auftrag an LinPrint, '
             'und LinPrint sendet ihn an den richtigen Drucker. Im Alltag müssen Sie nichts tun – nur wenn ein Drucker eine Störung hat, '
             'hilft Ihnen diese Anleitung.</p>'
             '<div class="box">LinPrint speichert <b>keine Etiketten-Inhalte</b>. Was gedruckt wurde, steht nur kurz im Arbeitsspeicher '
             '(für „Nochmals drucken“) und wird danach gelöscht.</div>')
    h.append('<h2>2. Die Statusseite – auf einen Blick</h2>'
             '<p>Öffnen Sie im Browser die Adresse von LinPrint (Ihr IT-Dienstleister hat sie als Lesezeichen gespeichert). '
             'Die Startseite zeigt ohne Anmeldung, ob alle Drucker bereit sind:</p>'
             + shot("status", "Statusseite: grün = alles bereit, gelb = Achtung, rot = druckt nicht. Unten: Kontakt des IT-Supports.")
             + table(["Farbe", "Bedeutung", "Was tun?"], [
                 ['<b style="color:#16702f">Grün – Bereit</b>', "Alles in Ordnung.", "Nichts."],
                 ['<b style="color:#7d5400">Gelb – Achtung</b>', "Der Drucker meldet etwas (z.B. pausiert).", "Hinweis auf der Seite befolgen."],
                 ['<b style="color:#c01f2a">Rot – Druckt nicht</b>', "Papier leer, Klappe offen oder Drucker nicht erreichbar.", "Siehe Kapitel 4."]])
             + '<p>Mit <b>„Erneut prüfen“</b> fragt LinPrint die Drucker sofort neu ab. Oben kann ein <b>Hinweis</b> des IT-Supports stehen '
             '(z.B. Wartungsarbeiten). Unten finden Sie Telefon und E-Mail des Supports und – falls eingerichtet – den Knopf '
             '<b>„Fernwartung starten“</b>.</p>')
    h.append('<h2>3. Übersicht nach der Anmeldung</h2>'
             '<p>Mit <b>„Anmelden“</b> kommen Sie in die Verwaltung (Benutzer und Passwort hat Ihr IT-Dienstleister). '
             'Die Ansicht <b>„Vereinfacht“</b> zeigt alles, was Sie im Alltag brauchen:</p>'
             + shot("simple", "Vereinfachte Ansicht: jeder Drucker mit Zustand und Hilfe, darunter „Letzte Drucke“.")
             + '<ul><li><b>Testetikett</b> – druckt ein Probe-Etikett.</li>'
               '<li><b>Kalibrieren</b> – wenn Etiketten verschoben oder halb gedruckt werden (z.B. nach dem Rollenwechsel).</li>'
               '<li><b>Mein letztes Etikett nochmals drucken</b> – druckt Ihr letztes Etikett noch einmal (ca. 10 Minuten lang möglich).</li>'
               '<li><b>Letzte Drucke</b> – wann, an welchem Arbeitsplatz, auf welchem Drucker; bei Fehlern steht der Grund in einfachen Worten.</li></ul>')
    h.append('<h2>4. Wenn ein Drucker nicht druckt</h2>'
             + table(["LinPrint zeigt", "Lösung"], [
                 ["Papier/Etiketten leer", "Klappe öffnen, neue Etikettenrolle einlegen (Etiketten zeigen nach oben, unter den Führungen durch), Klappe fest schliessen. "
                  "LinPrint druckt danach von selbst weiter – kein „Fortsetzen“ nötig. Ist die neue Rolle kleiner oder grösser, erkennt LinPrint sie meist selbst und stellt das Format um "
                  "(Meldung in der Glocke). Sonst erscheint oben „Übernehmen“ – ein Klick, fertig. "
                  "Sind die Etiketten trotzdem versetzt: „Kalibrieren“."],
                 ["Klappe offen", "Klappe des Druckers fest schliessen, bis sie einrastet."],
                 ["Farbband leer", "Neues Farbband einlegen (nur bei Druckern mit Farbband)."],
                 ["Pausiert", "„Fortsetzen“ drücken – oder die Taste am Drucker einmal drücken."],
                 ["Druckt nicht – Nicht erreichbar", "Ist der Drucker eingeschaltet (Licht an)? Netzwerk- bzw. USB-Kabel am Drucker und an der Wand prüfen. Drucker aus- und wieder einschalten, eine Minute warten. Danach das Etikett im Befundportal nochmals drucken."],
                 ["Klappe, Rolle und Farbband prüfen", "Der Drucker meldet eine andere Störung. Klappe, Rolle und Farbband prüfen; hilft das nicht: IT-Support anrufen."]])
             + '<div class="box warn">Aufträge, die wegen einer Störung nicht gedruckt wurden, druckt LinPrint <b>nicht</b> später von selbst. '
               'Drucken Sie das Etikett nach dem Beheben einfach noch einmal.</div>')
    h.append('<h2>5. Die Glocke</h2>'
             '<p>Oben rechts zeigt die <b>Glocke</b> Meldungen: rote Punkte sind aktuelle Probleme, blaue sind Hinweise '
             '(z.B. „Update installiert“). Mit dem × können Sie eine Meldung ausblenden; ein Problem erscheint wieder, wenn es erneut auftritt.</p>'
             + shot("bell", "Meldungen in der Glocke."))
    h.append('<h2>6. Hilfe holen</h2>'
             '<ul><li>Kontakt des IT-Supports: unten auf der Statusseite und unter <b>Info</b>.</li>'
             '<li><b>Fernwartung starten</b> (falls eingerichtet) öffnet das Programm Ihres IT-Supports.</li>'
             '<li>Nennen Sie dem Support: welcher Drucker, was zeigt LinPrint, seit wann. Der Support kann ein Ticket direkt aus LinPrint senden.</li></ul>'
             '<div class="box">Bitte <b>keine Patientendaten</b> in Tickets oder E-Mails an den Support schreiben.</div>')
    h.append('<h2>7. Gut zu wissen</h2><ul>'
             '<li>Hat Ihre IT mehrere Benutzer eingerichtet, sehen Sie mit der Rolle „Benutzer“ nur die einfache Ansicht: Zustand, Testetikett, nochmals drucken, neue Rolle übernehmen, kalibrieren. Beim ersten Anmelden setzen Sie ein eigenes Passwort.</li>'
             '<li>„Nochmals drucken“ funktioniert nur ca. 10 Minuten – danach ist der Inhalt aus Datenschutzgründen gelöscht.</li>'
             '<li>Etiketten und Seiten (Büro-Drucker) werden getrennt gezählt.</li>'
             '<li>Die Statusseite zeigt keine Inhalte und keine Patientendaten – sie darf auf einem Bildschirm am Empfang laufen.</li>'
             '<li>Diese Anleitung ist jederzeit auf der Statusseite unten unter <b>„Anleitung (PDF)“</b> abrufbar.</li></ul>')
    return "".join(h)


# --------------------------------------------------------------------------- IT-Handbuch
def shell_ref():
    ap, sub = lp.build_parser()
    rows = []
    for name, p in sorted(sub.choices.items()):
        if name in ("pkg", "help"):
            continue
        d = (p.description or "") or next((a.help for a in sub._choices_actions if a.dest == name), "") or ""
        rows.append([c("linprint " + name), E(d or "")])
    return table(["Befehl", "Zweck"], rows)


def feature_table():
    return table(["Schalter (Shell)", "Gruppe", "Funktion", "Bedeutung", "Einstellung"],
                 [[c(f[0]), E(f[3]), E(f[4]), E(f[5]), c(f"{f[1]}.{f[2]}")] for f in lp.FEATURES])


def equiv_table():
    return table(["Weboberfläche (API)", "Shell"], [[c(k), c("linprint " + v.replace(" · ", " · linprint "))] for k, v in sorted(lp.SHELL_EQUIV.items())])


def it():
    h = [title_page("Handbuch für IT-Dienstleister", "Installation, Betrieb, Sicherheit und Fernwartung")]
    toc = ["Überblick", "Installation", "Netzwerk und IP-Adresse", "Ersteinrichtung", "Anbindung Befundportal und Zertifikat",
           "Funktionen (Schalter)", "Sicherheit", "Überwachung (RMM)", "Updates, Sicherung, Rollback", "Support und Diagnose",
           "Alles per Shell", "Fehlerbehebung", "Datenschutz"]
    h.append('<h2 class="pb">Inhalt</h2><ol class="toc">' + "".join(f"<li>{E(t)}</li>" for t in toc) + "</ol>")
    h.append('<h2>1. Überblick</h2>'
             '<p>LinPrint ist ein Druckdienst für Arztpraxen: ein Python-Programm (nur Standardbibliothek) als systemd-Dienst unter dem '
             'Benutzer <code>linprint</code>, typischerweise auf einem Raspberry Pi 4/5. Befundportale und Praxissoftware drucken über eine '
             'HTTP(S)-API; LinPrint wandelt PDF/SVG für Zebra-Drucker in ZPL um bzw. gibt Dokumente an CUPS weiter.</p>'
             + table(["Port", "Zweck", "Hinweis"], [
                 ["33598 / 33599", "Druck-API HTTP / HTTPS", "für Portale; stabil auch unter <code>/api/v1/…</code>"],
                 ["33600 / 33601", "Weboberfläche HTTP / HTTPS", "Statusseite als Startseite; abschaltbar (Headless)"],
                 ["9100", "Zebra (RAW/ZPL)", "ausgehend vom Pi zum Drucker"],
                 ["631", "IPP (Büro-Drucker)", "nur mit CUPS"]])
             + '<p>Installationsordner <code>/opt/linprint</code> (Einstellungen <code>linprint.ini</code>, Audit-Log <code>audit.db</code>, '
             'Statistik, <code>config/</code>, Sicherungen <code>backups/</code>). Hilfsprogramme mit root-Rechten liegen root-eigen unter '
             '<code>/usr/lib/linprint</code> und führen nur feste Aktionen aus (CUPS-Installation, IP-Änderung, Boot-Partition).</p>')
    h.append('<h2>2. Installation</h2>'
             '<h3>a) Fertiges Image (Pi 4 und Pi 5)</h3>'
             '<p>Siehe Kurzanleitung „Installation Pi“. Kurz: Image mit dem Raspberry Pi Imager schreiben (optional Benutzer/SSH setzen), '
             'auf der Boot-Partition im Ordner <code>linprint-firstboot/</code> Admin-Konto und Netzwerk eintragen, Pi starten. '
             'Beim ersten Start wird LinPrint installiert (Internet nötig). Eigene RMM-Installationsskripte (*.sh) in '
             '<code>linprint-firstboot/rmm/</code> laufen einmal als root.</p>'
             '<p>Image selbst bauen (Linux, root): <code>sudo bash packaging/pi-image/build-image.sh raspios-lite-arm64.img.xz</code>.</p>'
             '<div class="box warn">Keine Mandanten-Schlüssel (z.B. NinjaOne) in öffentlich verteilte Images legen – nur in den Ordner '
             '<code>rmm/</code> der jeweiligen SD-Karte.</div>'
             '<h3>b) Debian-Paket (empfohlen für bestehende Systeme und RMM)</h3>'
             f'<pre>wget https://github.com/LinPrint/LinPrint/releases/latest/download/linprint_{V}_all.deb\n'
             f'sudo apt install -y ./linprint_{V}_all.deb\n# ohne Weboberfläche: sudo LINPRINT_WEB=off apt install -y ./linprint_{V}_all.deb</pre>'
             '<p>Zugangsdaten einer Neuinstallation: <code>/root/linprint-zugang.txt</code> (nach dem Notieren löschen). '
             'CUPS wird nicht mitinstalliert (bei Bedarf: Kapitel 4).</p>'
             '<h3>c) Aus dem Quellcode</h3><pre>git clone https://github.com/LinPrint/LinPrint.git &amp;&amp; cd LinPrint &amp;&amp; sudo bash install.sh</pre>')
    h.append('<h2>3. Netzwerk und IP-Adresse</h2>'
             '<p>Der Pi braucht eine feste IP (Portale und Zertifikat hängen daran). Drei Wege – jeweils mit <b>automatischer Rückkehr nach 2 Minuten</b>:</p>'
             + table(["Weg", "So geht’s", "Bestätigung"], [
                 ["Datei auf der SD-Karte", f"{c('linprint-netz.txt')} auf der Boot-Partition (Vorlage im Ordner linprint-firstboot, oder {c('linprint net template')})", "automatisch, sobald das Gateway antwortet; Ergebnis in linprint-netz-ergebnis.txt"],
                 ["Weboberfläche", "Einstellungen → Netzwerk, Eingabe „ip“ bestätigen", "auf der NEUEN Adresse innerhalb von 2 Minuten „Bestätigen“"],
                 ["Shell", c("sudo linprint net set ip 192.168.1.50/24 --gateway 192.168.1.1"), c("sudo linprint net confirm")]])
             + '<pre>MODUS=statisch\nIP=192.168.1.50/24\nGATEWAY=192.168.1.1\nDNS=192.168.1.1, 1.1.1.1\nHOSTNAME=linprint-empfang</pre>'
             + shot("network", "Einstellungen → Netzwerk.")
             + '<p>Der Sicherheitscheck erinnert daran, die IP zusätzlich im Router (DHCP) zu reservieren. Mit eigener Zertifizierungsstelle '
               'bekommt das Serverzertifikat eine neue IP automatisch beim nächsten Start.</p>')
    h.append('<h2>4. Ersteinrichtung</h2>'
             '<h3>Etikettendrucker (Zebra)</h3><p>Drucker → Drucker suchen (Netzwerk + USB) → „Hinzufügen…“. Die Auflösung wird vom Drucker '
             'gelesen. Shell: ' + c("linprint discover -i") + ' oder ' + c("linprint add-printer Empfang 192.168.1.40 --default") + '.</p>'
             + shot("search", "Drucker suchen: Zebras als „Zebra/Etikett“, HP/Brother als Büro-Vorschlag.")
             + '<h3>Büro-/Dokumentdrucker (HP, Brother …)</h3><p>Brauchen CUPS. Unter Drucker → Büro-/Dokumentdrucker „CUPS installieren…“ '
               '(läuft im Hintergrund, feste Pakete <code>cups cups-client hplip printer-driver-brlaser</code>) oder '
             + c("sudo linprint cups on") + '. Danach ' + c("linprint add-cups 192.168.1.60") + ' – LinPrint schlägt einen kurzen Namen vor '
               '(z.B. <code>HP_OJ_8025</code>). Seiten werden getrennt von Etiketten gezählt.</p>'
             '<h3>Arbeitsplätze und PCs</h3><p>Arbeitsplatz = welcher PC auf welchen Drucker druckt (IP, Netz oder Hostname). '
             'Unter <b>PCs</b> erscheint jeder druckende PC – erkannt an MAC (die Router-MAC wird ignoriert), DNS/NetBIOS/mDNS-Name oder '
             'URL-ID <code>?pc=EMPFANG1</code> bzw. Header <code>X-LinPrint-PC</code>. Wird einem PC ein Arbeitsplatz zugeordnet, '
             '<b>folgt dieser dem PC</b> auch bei neuer IP (eine fest eingetragene einzelne IP hat Vorrang).</p>'
             + shot("pcs", "PC-Liste mit Erkennung, Browser, Zertifikat-Vertrauen und Arbeitsplatz."))
    h.append('<h2 class="pb">5. Anbindung Befundportal und Zertifikat</h2>'
             '<p>Das Portal druckt an <code>https://IP:33599/print</code> (bzw. <code>/printPDF</code>, <code>/printZPL</code>, <code>/printSVG</code>; '
             'Drucker per <code>?printer=NAME</code>). Stabile Pfade: <code>/api/v1/…</code>. Der Mitschnitt-Modus '
             + c("sudo linprint capture on") + ' zeigt, wie das Portal anfragt (ohne Patientendaten).</p>'
             '<h3>Zertifikat verteilen</h3><p>Damit der Browser HTTPS zu LinPrint ohne Warnung zulässt, muss er dem Zertifikat vertrauen. '
             'Empfohlen: <b>eigene Zertifizierungsstelle</b> (Einstellungen → Diagnose → Zertifikat verteilen bzw. ' + c("sudo linprint cert ca")
             + '). Das Stammzertifikat ist per <i>Name Constraints</i> auf Hostname, <code>.local</code> und das Praxisnetz beschränkt – es kann keine '
             'anderen Webseiten beglaubigen. Einmal verteilen, danach erneuert LinPrint das Serverzertifikat selbst (30 Tage vor Ablauf).</p>'
             + shot("ca", "Zertifikat verteilen: Seite /zertifikat, PowerShell, RMM, GPO.")
             + table(["Weg", "Befehl / Ort"], [
                 ["Ohne Admin (nur Benutzer)", "Seite <code>https://IP:33601/zertifikat</code> öffnen, .cer installieren → Aktueller Benutzer → Vertrauenswürdige Stammzertifizierungsstellen"],
                 ["Alle Benutzer", c("certutil -addstore -f Root linprint-ca.cer") + " (Administrator)"],
                 ["RMM", "PowerShell-Einzeiler aus „Zertifikat verteilen“ bzw. " + c("linprint cert share")],
                 ["GPO", "Computerkonfiguration → Richtlinien → Windows-Einstellungen → Sicherheitseinstellungen → Richtlinien für öffentliche Schlüssel → Vertrauenswürdige Stammzertifizierungsstellen"]])
             + '<div class="box warn">Erst verteilen, dann umstellen – bis zum Import zeigen die Browser eine Warnung. '
               'Zurück: ' + c("sudo linprint cert self") + '. Die PC-Liste zeigt, welche PCs dem Zertifikat vertrauen.</div>'
             '<h3>Chrome/Edge ab Version 142: Lokaler Netzwerkzugriff</h3><p>Ruft ein Portal im Internet LinPrint im Praxisnetz auf, fragt der '
             'Browser einmal nach der Erlaubnis „Geräte im lokalen Netzwerk“. Für alle PCs per Richtlinie '
             '<code>LocalNetworkAccessAllowedForUrls</code> (Chrome und Edge) – LinPrint erzeugt die .reg-Datei mit den erkannten Portalen.</p>')
    h.append('<h2 class="pb">6. Funktionen (Schalter)</h2><p>Alle Schalter unter Einstellungen → Funktionen (Änderungen gesammelt bestätigen) '
             'oder per Shell ' + c("sudo linprint feature NAME on|off [--yes]") + '.</p>' + feature_table()
             + shot("features", "Seite „Funktionen“."))
    h.append('<h2 class="pb">7. Sicherheit</h2>'
             '<ul><li><b>Sicherheitscheck</b> (Einstellungen) bzw. ' + c("linprint security") + ' – mit Knopf zum Beheben je Punkt.</li>'
             '<li><b>Gehärteter Modus</b>: nur HTTPS, Web-Konsole aus (HTTP 403), keine Aktionen ohne Login, Druck-API nur aus dem Praxisnetz – '
             + c("sudo linprint security harden") + '.</li>'
             '<li><b>Headless</b>: Weboberfläche aus (Bestätigung durch Eintippen von „headless“), Druck-API läuft weiter. Notausgang ohne Shell: '
             'leere Datei <code>linprint-web-an</code> auf die Boot-Partition legen und neu starten.</li>'
             '<li><b>Web-Konsole „>_“</b>: nur LinPrint-Befehle (keine Linux-Shell), Passwort beim Öffnen, Abmeldung nach 10 Minuten, Audit-Log.</li>'
             '<li>Jede Änderung in der Weboberfläche mit Bestätigungsfenster und Eintrag im Audit-Log (Diagnose → Logs, Export als CSV).</li>'
             '<li><b>Uhrzeit-Prüfung</b>: Abweichung zu NTP/GitHub/Browser erscheint in der Glocke und in der Diagnose.</li></ul>'
             + shot("seccheck", "Sicherheitscheck."))
    h.append('<h3>Mehrere Benutzer (ab 2.1.6)</h3><p>Einschalten unter Funktionen → Mehrere Benutzer, verwalten unter Sicherheit → Benutzerkonten. '
             'Administrator: alles. Benutzer: Zustand und Aufträge sehen, Testetikett, nochmals drucken, neue Rolle übernehmen, kalibrieren. '
             'Das bisherige Konto bleibt Hauptkonto und immer Administrator. 2FA hat jede Person selbst.</p>'
             '<pre>linprint user list\nsudo linprint user add anna --role user\nsudo linprint user password anna\nsudo linprint user lock anna\nsudo linprint user 2fa reset anna</pre>')
    h.append('<h2>8. Überwachung (RMM)</h2><p>Je ein Schalter, Standard aus; ist der Agent auf dem Pi installiert, wird der '
             'Schalter einmalig eingeschaltet. Gemeldet werden nur Zustände und Zähler.</p>'
             + table(["Werkzeug", "Was LinPrint tut", "Einrichtung"], [
                 ["NinjaOne", "schreibt jede Minute <code>OK/WARN/CRIT Text</code> in das benutzerdefinierte Feld (Standard <code>linprintStatus</code>)", "Feld im Gerät anlegen; Schalter rmm_ninjaone"],
                 ["Action1", "Statusdatei <code>/opt/linprint/rmm/status.json</code>; Skript " + c("linprint rmm status") + " (Exit 0/1/2)", "Schalter rmm_action1"],
                 ["Checkmk", "Local Check „LinPrint“ mit Messwerten", c("sudo linprint rmm checkmk-install")],
                 ["Uptime Kuma", "HTTP-Monitor auf <code>http://IP:33598/health</code> oder Push-URL", "Schalter kuma; Push-URL unter Überwachung (RMM)"]])
             + '<p>Weitere RMM-Befehle: ' + c("linprint status --check") + ', ' + c("linprint status --json") + ', '
             + c("linprint update --yes") + ', ' + c("linprint restart --yes") + '.</p>')
    h.append('<h2>9. Updates, Sicherung, Rollback</h2>'
             '<ul><li>Weboberfläche → Update, ' + c("sudo linprint update") + ' oder neues .deb. Kanal stabil/test: ' + c("linprint update --channel test") + '.</li>'
             '<li>Vor jedem Update/Downgrade/Rollback: <b>automatische Sicherung</b> (Einstellungen + Programm), die letzten 3 in '
             '<code>/opt/linprint/backups</code>. Schlägt sie fehl, wird nichts verändert.</li>'
             '<li>Nach dem Start: <b>Selbsttest</b> der neuen Version; läuft sie nicht (auch wenn sie gar nicht startet), geht LinPrint '
             'automatisch auf die vorherige zurück und meldet es in der Glocke.</li>'
             '<li>Verlauf „von → nach“: ' + c("linprint update --history") + '. Zurück: ' + c("sudo linprint rollback") + '.</li>'
             '<li>Manuelle Sicherung (Hardwaretausch): ' + c("sudo linprint backup create --encrypt") + ' / ' + c("restore DATEI") + '.</li>'
             '<li>Shell-Rückfragen [j/N]; ohne Terminal nur mit <code>--yes</code>.</li></ul>'
             + shot("update", "Update mit Kanal, Verlauf und Sicherungen."))
    h.append('<h3>Werkseinstellung (ab 2.1.6)</h3><p>Unter Sicherung oder mit <code>sudo linprint reset --factory</code>. Löscht Drucker, Einstellungen, weitere Benutzer, '
             'Arbeitsplätze, Statistik und Praxisdaten. IP-Adresse, Ports, Hauptkonto, Protokoll und Sicherungen bleiben; vorher wird automatisch gesichert. '
             'Der Zebra selbst wird nicht zurückgesetzt.</p>')
    h.append('<h2>10. Support und Diagnose</h2>'
             '<ul><li><b>Support-Ticket</b> (Praxis → Support-Ticket): E-Mail an die Support-Adresse der Statusseite (oder '
             '<code>ticket.email</code>), vorausgefüllt mit Praxis-Stammdaten, optional Geräte-Infos, Diagnose, letzte Druckfehler. Shell: '
             + c('linprint ticket --subject "…" --text "…"') + '.</li>'
             '<li><b>Diagnose</b>: ' + c("linprint doctor") + ' prüft Dienst, Ports, Zertifikat, CUPS, Uhrzeit, Drucker.</li>'
             '<li><b>Neustart</b>: LinPrint oder Gerät – Weboberfläche (Dienst-Karte, Eingabe „restart“/„reboot“) oder '
             + c("sudo linprint restart [--device]") + '.</li>'
             '<li>Statusseite: Support-Kontakt, Fernwartungs-Link, Hinweis mit Mustertexten – für alle Pis gleich per '
             + c("config set status.…") + '.</li></ul>' + shot("ticket", "Support-Ticket."))
    h.append('<h2 class="pb">11. Alles per Shell</h2><p>Jede Änderung der Weboberfläche hat ein Shell-Gegenstück (automatisch getestet). '
             'Drucker lassen sich per IP, Hostname oder Namensanfang ansprechen.</p>' + equiv_table()
             + '<h3>Befehlsübersicht</h3>' + shell_ref())
    h.append('<h2>12. Fehlerbehebung</h2>' + table(["Problem", "Prüfen / Lösung"], [
        ["Portal druckt nicht, Browser meldet Zertifikatsfehler", "Zertifikat verteilen (Kapitel 5); PC-Liste → Spalte Zertifikat"],
        ["Chrome/Edge blockiert den Druck", "Erlaubnis „lokales Netzwerk“ bzw. Richtlinie LocalNetworkAccessAllowedForUrls"],
        ["Drucker „Nicht erreichbar“", c("linprint ping NAME") + ", Kabel/Strom, IP des Druckers fest?"],
        ["Falscher Drucker", c("linprint station list") + ", PC-Liste: Arbeitsplatz zugeordnet?"],
        ["Nach IP-Änderung nicht erreichbar", "2 Minuten warten (Rückkehr) bzw. linprint-netz-ergebnis.txt auf der SD-Karte lesen"],
        ["Weboberfläche aus und keine Shell", "leere Datei linprint-web-an auf die Boot-Partition, neu starten"],
        ["Update lief nicht", c("linprint update --history") + " – automatisch zurückgerollt? Glocke beachten"],
        ["Uhrzeit falsch", c("timedatectl") + ", " + c("sudo timedatectl set-ntp true")]]))
    h.append('<h2>13. Datenschutz</h2><p>Druckinhalte werden nie gespeichert und nur im Arbeitsspeicher umgewandelt (ab 2.1.0); Metadaten (Zeit, Drucker, PC) im Audit-Log 365 Tage. '
             'Nach aussen nur Update-Prüfung bei GitHub und – wenn eingerichtet – E-Mail/Webhook, Tickets und RMM-Meldungen ohne Inhalte. '
             'Diagnose-Export, Tickets und „Infos kopieren“ enthalten nie Druckinhalte. Greift der IT-Dienstleister per Fernwartung oder RMM '
             'auf das Gerät zu, ist er Auftragsbearbeiter der Praxis (Vertrag zur Auftragsbearbeitung, Berufsgeheimnis Art. 321 StGB). '
             'Details: <code>docs/DATENSCHUTZ.md</code>.</p>')
    h.append('<h2 class="pb">14. Neu in 2.0.10 bis 2.1.3</h2>' + table(["Thema", "Was LinPrint macht"], [
        ["Handy-Ansicht (2.1.3)", "Letzte Druckaufträge als kompakte Liste (antippen für Einzelheiten), Statistik „Arbeitsplätze / PCs“ als Karten. "
         "Testdrucke von der Statusseite heissen dort „Statusseite“."],
        ["Neue Rolle übernehmen (2.1.2)", "LinPrint misst die Länge und schlägt alle passenden Rollen vor, umgestellt wird erst mit „Übernehmen“. "
         "Die Breite kann der Zebra nicht messen – bei zwei Rollen gleicher Länge das Format von Hand wählen. Danach kommt beim Testdruck keine Meldung mehr."],
        ["Rollenwechsel sicher (2.1.1)", "Mit Zebra und Rollen-Erkennung fragt LinPrint alle 5 s nach – jedes Öffnen der Klappe fällt auf. "
         "Nach dem Schliessen kalibriert LinPrint (falls der Zebra nicht selbst misst), liest die Länge und schlägt das passende Format vor, "
         "auch von einer kleinen auf eine grosse Rolle. Aufträge warten so lange (max. 25 s). Schalter: " + c("printers.calibrate_on_roll")],
        ["Update (2.1.1)", "Weboberfläche → Update zeigt „Was ist neu“ der installierten Version. Ist ein Release bis auf die Nummer gleich "
         "(Prüfsumme " + c("linprint.py.codesha256") + "), wird kein Update angeboten. Release-Notizen nennen pro Punkt Linux, Windows oder beide."],
        ["Rollenkatalog (2.1.0)", "ZD410/ZD411: Standard 57 × 32 mm (800262-125, Format 55,31,3,3), dazu 57 × 25/19/38/51 und schmalere Rollen. "
         "Passt die gemessene Länge zu Rollen aus dem Katalog, schlägt LinPrint sie vor (seit 2.1.2 immer mit einem Klick). "
         "Unbekannte Rollen werden nach „Übernehmen“ gelernt. Schalter: " + c("printers.roll_catalog") + ", " + c("label.center") + " (mittig, links max. 3 mm)."],
        ["Datenschutz (2.1.0)", "Umwandlung nur im Arbeitsspeicher, CUPS-Auftragsname neutral, " + c("sudo linprint repair") + " setzt " + c("PreserveJobFiles No") +
         ". Glocke warnt bei 3 Portal-Fehlern in Folge und bei neuen Feldern (nur Feldnamen)."],
        ["Bilder und Renderer (2.1.0)", "JPG und GIF drucken; " + c("label.svg_renderer") + " = auto, rsvg, resvg oder cairosvg."],
        ["Rollenwechsel (Plug &amp; Play)", "Klappe auf → neue Rolle → Klappe zu: LinPrint erkennt das, setzt einen dadurch pausierten Zebra selbst fort und liest das Etikettenformat neu. "
         "Ein von Hand pausierter Drucker bleibt pausiert. Schalter: " + c("printers.auto_resume")],
        ["Kleinere Etiketten", "Ist die eingelegte Rolle kleiner als das feste Format, wird der Inhalt verkleinert und mittig gesetzt; Hinweis im Log. Schalter: " + c("printers.auto_media")],
        ["Neue Rolle (2.0.11)", "Nach dem Rollenwechsel misst LinPrint die Etikettenlänge (kalibriert bei Bedarf einmal, " + c("printers.calibrate_on_roll") + ") und schlägt das passende "
         "Format vor: „Übernehmen“ mit einem Klick in Glocke, Drucker und vereinfachter Ansicht. Bis dahin werden SVG- und PDF-Aufträge selbst angepasst. "
         "Auslöser ist nur die Länge – die Breite kennt der Zebra nur aus seiner Einstellung."],
        ["Weboberfläche schneller", "Druckerstatus wird im Hintergrund abgefragt – die Weboberfläche wartet nicht mehr auf den Zebra."],
        ["Zebra-Werte", "Werte werden einzeln gelesen (keine verrutschten Zeilen bei älterer Firmware), neu „Gedruckte Etiketten (Drucker)“."],
        ["Statistik", "Heute im Vergleich zu gestern zur gleichen Uhrzeit, Gesamt mit LinPrint, Zurücksetzen, Export mit Zebra-Metern; Total auf der Statusseite."],
        ["Arbeitsplätze", "PC aus der Liste wählen – die Zuordnung folgt dem PC über MAC/Rechnername, auch bei DHCP."],
        ["Sicherheit", "Schalter direkt im Sicherheitscheck (Web-Konsole, Aktionen auf der Statusseite, Update-Prüfung)."],
        ["Ersteinrichtung", "Gelbe Meldung in der Glocke mit der Druck-API-Adresse zum Kopieren, bis der erste Auftrag ankommt."],
        ["Drucker suchen", "Etikettendrucker, Büro-Drucker und andere Geräte getrennt; Zebras werden auch ohne SNMP erkannt."]])
             + shot("209-zpl-befehle", "ZPL-/SGD-Konsole: nützliche Befehle zum Übernehmen und Kopieren."))
    h.append('<h2>15. Eigenständigkeit, Urheberrecht, Lizenz</h2>'
             '<p>LinPrint ist ein eigenständiges Produkt von Adrian Meier. Es enthält keinen Code, keine Dateien und keine Dokumentation '
             'anderer Druckdienste oder Befundportale und ist kein Modul eines Befundportals. Die Kompatibilität beruht auf der Beobachtung '
             'der Anfragen, die ein Browser an einen lokalen Druckdienst schickt. Anbieter von Befundportalen leisten für LinPrint keinen Support – '
             'der Support läuft über den IT-Dienstleister der Praxis.</p>'
             '<p>© 2026 Adrian Meier · Alle Rechte vorbehalten. Quellcode einsehbar; kommerzielle Nutzung (z. B. im Rahmen eines Service-Vertrags) '
             'nur mit schriftlicher Erlaubnis. Zebra, ZPL und Link-OS sind Marken der Zebra Technologies Corp.; Raspberry Pi ist eine Marke der '
             'Raspberry Pi Ltd. Details: <code>docs/RECHTLICHES.md</code>.</p>')
    h.append('<h2 class="pb">16. LinPrint für Windows (Vorschau)</h2>'
             '<p>Ab 2.1.4 zum Testen, für Windows 10, Windows 11 und Windows Server ab 2016 (64 Bit). Am Raspberry Pi ändert sich dadurch nichts.</p>'
             + table(["Thema", "Vorgehen"], [
                 ["Installieren", "LinPrint-VERSION-x64.msi aus dem GitHub-Release, „Einfach“ genügt. Still: " + c("msiexec /i LinPrint-VERSION-x64.msi /qn")
                  + ". Die Datei ist noch nicht signiert (SmartScreen-Warnung)."],
                 ["Anmelden", "Startmenü → LinPrint Zugangsdaten anzeigen (Administratorrechte), dann http://localhost:33600"],
                 ["Zebra", "Am besten per Netzwerk. Per USB über den ZDesigner-Treiber geht nur Drucken – kein Status, kein Erkennen der Rolle."],
                 ["Büro-Drucker", "In Windows für alle Benutzer einrichten, dann in LinPrint unter „Drucker suchen“ markieren; nur für einen Benutzer verbundene Drucker sieht der Dienst nicht."],
                 ["Update", "Weboberfläche → Update, Kanal „Test“. Dienst-Starter, Tray und Hilfsprogramme kommen nur mit der .msi: bei „Neue .msi empfohlen“ darüber installieren."],
                 ["Prüfen", "Eingabeaufforderung als Administrator: " + c("linprint doctor") + ", " + c("linprint service restart")
                  + ". Logs: " + c("C:\\ProgramData\\LinPrint\\logs")],
                 ["Entfernen", "Einstellungen → Apps → LinPrint. Einstellungen bleiben in " + c("C:\\ProgramData\\LinPrint") + "."]]))
    return "".join(h)


# --------------------------------------------------------------------------- Installation Pi
def pi():
    s = lambda n, t: f'<h3><span class="step">{n}</span>{E(t)}</h3>'
    h = [title_page("Installation auf dem Raspberry Pi", "Kurzanleitung für Pi 4 und Pi 5 – ohne Bildschirm und Tastatur")]
    h.append('<h2 class="pb">Was Sie brauchen</h2><ul><li>Raspberry Pi 4 oder Pi 5 mit Netzteil, Netzwerkkabel</li>'
             '<li>microSD-Karte (ab 16 GB, „A1/A2“) oder SSD</li><li>PC mit Raspberry Pi Imager (raspberrypi.com/software)</li>'
             f'<li>LinPrint-Image <code>linprint-{V}-raspios-arm64.img.xz</code> (vom IT-Dienstleister bzw. selbst gebaut)</li>'
             '<li>Eine freie, feste IP-Adresse im Praxisnetz (im Router reservieren)</li></ul>')
    h.append(s(1, "Image schreiben") + '<p>Raspberry Pi Imager öffnen → Gerät (Pi 4 oder Pi 5) → Betriebssystem: <b>Eigenes Image</b> → '
             'LinPrint-Image wählen → SD-Karte → Weiter. Optional unter „Einstellungen bearbeiten“: Benutzer und Passwort, SSH, Zeitzone '
             '(Europe/Zurich). Kein WLAN – der Drucker-Pi gehört ans Kabel.</p>')
    h.append(s(2, "Admin-Konto festlegen") + '<p>SD-Karte am PC lassen (Laufwerk „bootfs“). Im Ordner <code>linprint-firstboot</code> die Datei '
             '<code>linprint-admin.txt.vorlage</code> in <code>linprint-admin.txt</code> umbenennen und eintragen:</p>'
             '<pre>BENUTZER=admin\nPASSWORT=EinSicheresPasswort</pre><p>Die Datei wird beim Start übernommen und sofort gelöscht. '
             'Ohne diese Datei stehen die ersten Zugangsdaten nach dem Start in <code>ZUGANG-bitte-loeschen.txt</code> – nach dem ersten '
             'Login Passwort ändern, dann löscht LinPrint die Datei beim nächsten Start.</p>')
    h.append(s(3, "Feste IP-Adresse eintragen (empfohlen)") + '<p>Im selben Ordner <code>linprint-netz.txt</code> öffnen, die # vor den Zeilen '
             'entfernen und Werte eintragen:</p><pre>MODUS=statisch\nIP=192.168.1.50/24\nGATEWAY=192.168.1.1\nDNS=192.168.1.1, 1.1.1.1\n'
             'HOSTNAME=linprint-empfang</pre><div class="box">Antwortet das Gateway nach dem Umstellen nicht, kehrt der Pi nach 2 Minuten '
             'automatisch zur alten Einstellung (DHCP) zurück. Das Ergebnis steht danach in <code>linprint-netz-ergebnis.txt</code>.</div>')
    h.append(s(4, "Optional: Fernwartung (RMM)") + '<p>Eigenes Installationsskript Ihres RMM (NinjaOne, Action1 …) als <code>*.sh</code> in den Ordner '
             '<code>linprint-firstboot/rmm/</code> legen. Es läuft einmal beim ersten Start als root und wird danach in <code>*.erledigt</code> '
             'umbenannt. Keine Schlüssel in öffentliche Images!</p>')
    h.append(s(5, "Pi starten") + '<p>Karte einsetzen, Netzwerkkabel und dann Strom anschliessen. Beim ersten Start installiert der Pi LinPrint '
             '(Internet nötig, je nach Verbindung 3–10 Minuten). Das Protokoll steht in <code>linprint-firstboot/protokoll.txt</code>.</p>')
    h.append(s(6, "Im Browser öffnen") + '<p><code>https://192.168.1.50:33601</code> (bzw. <code>https://linprint-empfang.local:33601</code>). '
             'Die Statusseite erscheint; mit „Anmelden“ in die Verwaltung. Die Zertifikatswarnung beim ersten Aufruf ist normal – '
             'siehe Schritt 8.</p>' + shot("login", "Anmeldung."))
    h.append(s(7, "Drucker einrichten") + '<p>Drucker → Drucker suchen, gefundene Zebra markieren und hinzufügen. Für HP/Brother zuerst unter '
             'Büro-/Dokumentdrucker CUPS installieren. Danach Arbeitsplätze anlegen.</p>' + shot("search", "Drucker suchen."))
    h.append(s(8, "Zertifikat auf die PCs") + '<p>Diagnose → Zertifikat verteilen: am besten zuerst „Auf eigene Zertifizierungsstelle umstellen…“, '
             'dann per RMM/GPO verteilen oder auf jedem PC die Seite <code>https://IP:33601/zertifikat</code> öffnen.</p>'
             + shot("zertifikat", "Seite /zertifikat für die PCs."))
    h.append(s(9, "Prüfen") + '<p>Einstellungen → Sicherheitscheck durchgehen, Testetikett drucken, aus dem Befundportal drucken. Fertig.</p>'
             '<div class="box">Notausgang: Wurde die Weboberfläche ausgeschaltet, eine <b>leere Datei</b> <code>linprint-web-an</code> auf die '
             'Boot-Partition legen und den Pi neu starten.</div>')
    return "".join(h)


def build(name, body, out):
    """PDF mit Chrome (Playwright) – Fusszeile mit Seitenzahl; sonst wkhtmltopdf."""
    doc = f'<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><title>{E(name)}</title><style>{CSS}</style></head><body>{body}</body></html>'
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
        f.write(doc)
        tmp = f.name
    try:
        try:
            from playwright.sync_api import sync_playwright
            chrome = next((x for x in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser") if os.path.exists(x)), None)
            with sync_playwright() as p:
                b = p.chromium.launch(**({"executable_path": chrome} if chrome else {}), args=["--no-sandbox"])
                pg = b.new_page()
                pg.goto("file://" + tmp)
                pg.wait_for_timeout(500)
                foot = (f'<div style="font-size:7.5pt;color:#6b7684;width:100%;padding:0 16mm;display:flex;justify-content:space-between">'
                        f'<span>LinPrint {V} · {E(name)}</span><span>Seite <span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')
                pg.pdf(path=out, format="A4", print_background=True, display_header_footer=True,
                       header_template="<span></span>", footer_template=foot,
                       margin={"top": "16mm", "bottom": "18mm", "left": "15mm", "right": "15mm"})
                b.close()
        except ImportError:
            subprocess.run(["wkhtmltopdf", "--quiet", "--enable-local-file-access", "--encoding", "utf-8", "--page-size", "A4",
                            "--title", name, tmp, out], check=True)
    finally:
        os.remove(tmp)
    print(out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    d = os.path.join(ROOT, "docs")
    build("Praxis-Handbuch", praxis(), os.path.join(d, f"LinPrint_Praxis-Handbuch_{V}.pdf"))
    build("Handbuch für IT-Dienstleister", it(), os.path.join(d, f"LinPrint_Handbuch_IT_{V}.pdf"))
    build("Installation Raspberry Pi", pi(), os.path.join(d, f"LinPrint_Installation_Pi_{V}.pdf"))

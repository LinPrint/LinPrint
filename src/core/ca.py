# --------------------------------------------------------------------------
# Eigene Zertifizierungsstelle (2.0.2): Stammzertifikat, das NUR für dieses Gerät gilt (Name Constraints).
# Einmal auf den PCs eintragen – Erneuerungen des Serverzertifikats brauchen danach keinen Import mehr.
# Umstellung nur per Knopf / sudo linprint cert ca; zurück mit cert self.
# --------------------------------------------------------------------------

CA_SERVER_DAYS = 397


def ca_paths(cfg):
    d = os.path.join(cfg.root, "config", "https")
    return os.path.join(d, "ca.crt"), os.path.join(d, "ca.key")


def cert_mode(cfg):
    ca_crt, _ = ca_paths(cfg)
    return "ca" if cfg.get("security", "cert_mode") == "ca" and os.path.exists(ca_crt) else "self"


def trust_anchor(cfg):
    """Datei, die auf den PCs eingetragen werden muss (Stammzertifikat bzw. bisheriges Serverzertifikat)."""
    return ca_paths(cfg)[0] if cert_mode(cfg) == "ca" else cfg.cert_file


def _ossl(args, what):
    r = subprocess.run(["openssl"] + args, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise PrintError(f"{what} fehlgeschlagen: {r.stderr.strip()[:300]}")
    return r.stdout


def ca_constraints():
    """Erlaubte Namen der CA: Hostname(n), .local, localhost und die eigenen Netze – sonst nichts."""
    host = socket.gethostname()
    names = [f"DNS:{host}", f"DNS:{host}.local", "DNS:localhost"]
    fqdn = socket.getfqdn()
    if fqdn and "." in fqdn and fqdn != host:
        names.append(f"DNS:{fqdn}")
    nets = {str(n[1]) for n in local_networks()} | {"127.0.0.0/8"}
    for net in sorted(nets):
        n = ipaddress.ip_network(net, strict=False)
        if n.version == 4:
            names.append(f"IP:{n.network_address}/{n.netmask}")
    return names


def ca_create(cfg, days=3650):
    if not shutil.which("openssl"):
        raise PrintError("openssl ist nicht installiert")
    ca_crt, ca_key = ca_paths(cfg)
    os.makedirs(os.path.dirname(ca_crt), exist_ok=True)
    host = socket.gethostname()
    perm = ",".join("permitted;" + n for n in ca_constraints())
    _ossl(["req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-sha256", "-nodes",
           "-days", str(days), "-keyout", ca_key, "-out", ca_crt,
           "-subj", f"/CN=LinPrint CA {host}/O=LinPrint",
           "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
           "-addext", "keyUsage=critical,keyCertSign,cRLSign",
           "-addext", f"nameConstraints=critical,{perm}"], "Zertifizierungsstelle erstellen")
    os.chmod(ca_key, 0o600)
    os.chmod(ca_crt, 0o644)
    own(ca_key)
    own(ca_crt)
    return ca_crt


def ca_issue_server(cfg, days=CA_SERVER_DAYS):
    """Serverzertifikat von der eigenen CA (Kette: Server + CA in server.crt)."""
    ca_crt, ca_key = ca_paths(cfg)
    host = socket.gethostname()
    nets = [ipaddress.ip_network(a[3:], strict=False) for a in ca_constraints() if a.startswith("IP:")]
    ips = [ip for ip in local_ips() if ":" not in ip and any(ipaddress.ip_address(ip) in n for n in nets)]
    sans = ["DNS:localhost", f"DNS:{host}", f"DNS:{host}.local"] + [f"IP:{ip}" for ip in ips]
    fqdn = socket.getfqdn()
    if fqdn and "." in fqdn and fqdn != host:
        sans.append(f"DNS:{fqdn}")
    sans = list(dict.fromkeys(sans))
    d = tempfile.mkdtemp(prefix="linprint-ca-")
    try:
        key, csr, ext, crt = (os.path.join(d, x) for x in ("s.key", "s.csr", "s.ext", "s.crt"))
        _ossl(["req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", key, "-out", csr,
               "-subj", f"/CN={host}/O=LinPrint"], "Schlüssel erstellen")
        with open(ext, "w") as f:
            f.write("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                    "extendedKeyUsage=serverAuth\nsubjectAltName=" + ",".join(sans) + "\n")
        _ossl(["x509", "-req", "-in", csr, "-CA", ca_crt, "-CAkey", ca_key, "-CAcreateserial", "-sha256",
               "-days", str(days), "-extfile", ext, "-out", crt], "Serverzertifikat ausstellen")
        backup = cfg.cert_file + ".self"
        if cert_mode(cfg) != "ca" and os.path.exists(cfg.cert_file) and not os.path.exists(backup):
            shutil.copy2(cfg.cert_file, backup)          # bisheriges Zertifikat für „zurück“
            shutil.copy2(cfg.key_file, cfg.key_file + ".self")
        with open(cfg.cert_file + ".tmp", "w") as f:
            f.write(_read(crt) + _read(ca_crt))
        shutil.copy2(key, cfg.key_file + ".tmp")
        os.replace(cfg.key_file + ".tmp", cfg.key_file)
        os.replace(cfg.cert_file + ".tmp", cfg.cert_file)
        os.chmod(cfg.key_file, 0o600)
        os.chmod(cfg.cert_file, 0o644)
        own(cfg.key_file)
        own(cfg.cert_file)
        srl = os.path.join(os.path.dirname(ca_crt), "ca.srl")
        if os.path.exists(srl):
            own(srl)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return sans


def ca_enable(cfg, user="-"):
    """Umstellung per Knopf: CA anlegen (falls nötig), Serverzertifikat ausstellen, Dienst neu starten."""
    ca_crt, _ = ca_paths(cfg)
    if not os.path.exists(ca_crt):
        ca_create(cfg)
    sans = ca_issue_server(cfg)
    cfg.set("security", "cert_mode", "ca")
    cfg.save()
    log_audit(cfg, user, "ADMIN", "CERT_CA_ENABLED", {"san": sans})
    return sans


def ca_disable(cfg, user="-"):
    """Zurück auf das bisherige (selbst signierte) Zertifikat."""
    b = cfg.cert_file + ".self"
    if os.path.exists(b) and os.path.exists(cfg.key_file + ".self"):
        shutil.copy2(b, cfg.cert_file)
        shutil.copy2(cfg.key_file + ".self", cfg.key_file)
        own(cfg.cert_file)
        own(cfg.key_file)
    else:
        generate_cert(cfg)
    cfg.set("security", "cert_mode", "self")
    cfg.save()
    log_audit(cfg, user, "ADMIN", "CERT_CA_DISABLED", {})


def ca_renew_if_due(cfg):
    """Im Hintergrund (täglich): Serverzertifikat 30 Tage vor Ablauf von der CA erneuern – PCs müssen nichts tun."""
    if cert_mode(cfg) != "ca":
        return False
    ci = cert_info(cfg.cert_file)
    missing = [ip for ip in local_ips() if ci and ip not in ci["san"] and not ip.startswith("127.")]
    if ci and ci["days_left"] > 30 and not missing:
        return False
    ca_issue_server(cfg)
    ni = cert_info(cfg.cert_file)
    NOTICES.add("HTTPS-Zertifikat erneuert",
                f"Gültig bis {ni['expires']:%d.%m.%Y}. Ausgestellt von der eigenen Zertifizierungsstelle – auf den PCs ist nichts zu tun.",
                "#tls-card", "info")
    log_audit(cfg, "system", "ADMIN", "CERT_RENEWED", {"expires": f"{ni['expires']:%Y-%m-%d}"})
    return True


def cert_fingerprint(path):
    try:
        pem = _read(path)
        m = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", pem, re.S)
        der = ssl.PEM_cert_to_DER_cert(m.group(0))
        h = hashlib.sha256(der).hexdigest().upper()
        return ":".join(h[i:i + 2] for i in range(0, len(h), 2)), der
    except Exception:
        return "", b""


RUNNING_PORTS = {}   # 2.0.5: tatsächlich geöffnete Ports je Dienst ("API"/"Web") – nach Port-Änderung bis zum Neustart ≠ Konfiguration


def web_port_now(cfg):
    """Port der Weboberfläche, unter dem LinPrint *jetzt* erreichbar ist (für Links und Befehle)."""
    want = cfg.get("network", "web_port_https") if cfg.getbool("network", "https_enabled") else cfg.get("network", "web_port_http")
    running = RUNNING_PORTS.get("Web") or []
    if running and _int(want) not in running:
        return str(running[-1])   # Port geändert, Dienst noch nicht neu gestartet → laufenden Port verwenden
    return want


def cert_distribution(cfg):
    """Alles für das Verteilen: Links, Fingerabdruck, Befehle für RMM/GPO."""
    fp, _ = cert_fingerprint(trust_anchor(cfg))
    ip = primary_ip()
    port = web_port_now(cfg)
    scheme = "https" if cfg.getbool("network", "https_enabled") else "http"
    base = f"{scheme}://{ip}:{port}"
    name = "linprint-ca.cer" if cert_mode(cfg) == "ca" else "linprint.cer"
    pem = name[:-4] + ".crt"
    return {"mode": cert_mode(cfg), "fingerprint": fp, "page": f"{base}/zertifikat", "file": f"{base}/zertifikat/{name}",
            "name": name,
            "ps_user": f"Import-Certificate -FilePath .\\{name} -CertStoreLocation Cert:\\CurrentUser\\Root",
            "ps_machine": f"Import-Certificate -FilePath .\\{name} -CertStoreLocation Cert:\\LocalMachine\\Root",
            "certutil": f"certutil -addstore -f Root {name}",
            "rmm": (f"$f=\"$env:TEMP\\{name}\"; Invoke-WebRequest -Uri '{base}/zertifikat/{name}' -OutFile $f "
                    f"-SkipCertificateCheck; certutil -addstore -f Root $f"),
            "gpo": "Gruppenrichtlinie: Computerkonfiguration → Richtlinien → Windows-Einstellungen → Sicherheitseinstellungen "
                   "→ Richtlinien für öffentliche Schlüssel → Vertrauenswürdige Stammzertifizierungsstellen → Importieren",
            # 2.0.3: macOS und Linux (PEM-Datei .crt); Download über http(s) → vorher Fingerabdruck vergleichen
            "file_pem": f"{base}/zertifikat/{pem}", "name_pem": pem,
            "mac": (f"curl -fsSLko /tmp/{pem} {base}/zertifikat/{pem} && "
                    f"sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain /tmp/{pem}"),
            # 2.0.5: zuerst nach /tmp laden – so funktionieren Fingerabdruck-Prüfung und der NSS-Befehl danach
            "linux_deb": (f"curl -fsSLko /tmp/{pem} {base}/zertifikat/{pem} && "
                          f"sudo cp /tmp/{pem} /usr/local/share/ca-certificates/{pem} && sudo update-ca-certificates"),
            "linux_rpm": (f"curl -fsSLko /tmp/{pem} {base}/zertifikat/{pem} && "
                          f"sudo cp /tmp/{pem} /etc/pki/ca-trust/source/anchors/{pem} && sudo update-ca-trust"),
            "linux_suse": (f"curl -fsSLko /tmp/{pem} {base}/zertifikat/{pem} && "
                           f"sudo cp /tmp/{pem} /etc/pki/trust/anchors/{pem} && sudo update-ca-certificates"),
            # Chrome/Chromium und Firefox unter Linux haben einen eigenen Speicher (NSS) – braucht certutil aus libnss3-tools
            "nss": (f"curl -fsSLko /tmp/{pem} {base}/zertifikat/{pem} && "
                    f"certutil -d sql:$HOME/.pki/nssdb -A -t \"C,,\" -n LinPrint -i /tmp/{pem}"),
            "nss_pkg": "sudo apt install libnss3-tools   (Fedora: nss-tools)",
            "verify": f"openssl x509 -noout -fingerprint -sha256 -in /tmp/{pem}"}


CERT_PAGE = r"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LinPrint – Zertifikat</title><style>body{font:15px/1.55 system-ui,sans-serif;max-width:760px;margin:30px auto;padding:0 18px;color:#1d2530;background:#f5f7f9}
h1{font-size:22px}code,.fp{font:13px ui-monospace,monospace;background:#e8edf1;padding:2px 6px;border-radius:4px;word-break:break-all}
.btn{display:inline-block;background:#0f766e;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:600;margin:6px 0}
.box{background:#fff;border:1px solid #d8dee4;border-radius:10px;padding:14px 18px;margin:14px 0}ol{padding-left:20px}small{color:#5b6672}</style></head><body>
<h1>Zertifikat für LinPrint ({{host}})</h1>
<p>Damit der Browser die Druckverbindung zu LinPrint ohne Warnung zulässt, muss dieses {{what}} auf dem PC eingetragen werden – einmalig.</p>
<p><a class="btn" href="/zertifikat/{{name}}" download>{{name}} herunterladen</a></p>
<div class="box"><b>Fingerabdruck (SHA-256) zum Vergleichen:</b><br><span class="fp">{{fp}}</span></div>
<div class="box"><b>Windows – ohne Administratorrechte (nur dieser Benutzer)</b><ol>
<li>Datei öffnen (Doppelklick) → <i>Zertifikat installieren…</i></li><li><i>Aktueller Benutzer</i> → Weiter</li>
<li><i>Alle Zertifikate in folgendem Speicher speichern</i> → Durchsuchen → <i>Vertrauenswürdige Stammzertifizierungsstellen</i></li>
<li>Fertig stellen, Sicherheitswarnung mit <i>Ja</i> bestätigen (Fingerabdruck vergleichen). Browser neu starten.</li></ol>
<small>Für alle Benutzer eines PCs: <i>Lokaler Computer</i> wählen (Administrator nötig). Für viele PCs: per RMM oder Gruppenrichtlinie (Anleitung in der LinPrint-Verwaltung).</small></div>
<div class="box"><b>Firefox</b>: Einstellungen → Datenschutz &amp; Sicherheit → Zertifikate anzeigen → Zertifizierungsstellen → Importieren.</div>
<div class="box"><b>macOS</b> (Terminal, Administrator):<br><code>{{mac}}</code><br><small>Oder: {{name_pem}} herunterladen, doppelklicken → Schlüsselbund „System“ → Zertifikat öffnen → „Immer vertrauen“.</small></div>
<div class="box"><b>Linux</b> – Debian/Ubuntu:<br><code>{{linux_deb}}</code><br>Fedora/RHEL:<br><code>{{linux_rpm}}</code><br>openSUSE/SLES:<br><code>{{linux_suse}}</code><br>
<small>Chrome und Firefox unter Linux haben einen eigenen Speicher: <code>{{nss}}</code> (braucht <code>libnss3-tools</code>)<br>Vorher den Fingerabdruck vergleichen: <code>{{verify}}</code></small></div>
<p><small>{{note}}</small></p></body></html>"""




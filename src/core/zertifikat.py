# ==========================================================================
# Zertifikat
# ==========================================================================

def cert_info(path):
    try:
        d = ssl._ssl._test_decode_cert(path)  # noqa
        exp = datetime.datetime.strptime(d["notAfter"], "%b %d %H:%M:%S %Y %Z")
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        return {"expires": exp, "days_left": (exp - now).days, "san": [v for _, v in d.get("subjectAltName", ())]}
    except Exception:
        return None


def generate_cert(cfg, days=3650, extra_san=()):
    if not shutil.which("openssl"):
        raise PrintError("openssl ist nicht installiert")
    os.makedirs(os.path.dirname(cfg.cert_file), exist_ok=True)
    host = socket.gethostname()
    sans = ["DNS:localhost", f"DNS:{host}", f"DNS:{host}.local", "IP:::1"] + [f"IP:{ip}" for ip in local_ips()]
    fqdn = socket.getfqdn()
    if fqdn and fqdn != host and "." in fqdn:
        sans.append(f"DNS:{fqdn}")
    for extra in extra_san:
        try:
            ipaddress.ip_address(extra)
            sans.append(f"IP:{extra}")
        except ValueError:
            sans.append(extra if extra.startswith(("DNS:", "IP:")) else f"DNS:{extra}")
    sans = list(dict.fromkeys(sans))
    cmd = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-nodes", "-days", str(days),
           "-keyout", cfg.key_file, "-out", cfg.cert_file, "-subj", f"/CN={host}/O=LinPrint",
           "-addext", "subjectAltName=" + ",".join(sans),
           "-addext", "basicConstraints=critical,CA:TRUE",
           "-addext", "keyUsage=critical,digitalSignature,keyEncipherment,keyCertSign",
           "-addext", "extendedKeyUsage=serverAuth"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise PrintError("Zertifikat konnte nicht erzeugt werden: " + r.stderr.strip())
    os.chmod(cfg.key_file, 0o600)
    os.chmod(cfg.cert_file, 0o644)
    own(cfg.key_file)
    own(cfg.cert_file)
    return sans


def trust_cert(path):
    for d, cmd in (("/usr/local/share/ca-certificates", ["update-ca-certificates"]),
                   ("/etc/pki/ca-trust/source/anchors", ["update-ca-trust", "extract"]),
                   ("/etc/ca-certificates/trust-source/anchors", ["trust", "extract-compat"])):
        if os.path.isdir(d) and shutil.which(cmd[0]):
            shutil.copy(path, os.path.join(d, "linprint.crt"))
            subprocess.run(cmd, check=False, capture_output=True)
            return d
    return None



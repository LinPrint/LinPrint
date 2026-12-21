# --------------------------------------------------------------------------
# Praxis-Stammdaten (Grundlage für Support-Tickets in 2.1; Name = general.site_name)
# --------------------------------------------------------------------------

PRAXIS_FIELDS = [  # Schlüssel, Bezeichnung, Shell-Namen
    ("name", "Praxisname", ("name", "praxis", "praxisname")),
    ("street", "Strasse und Nr.", ("strasse", "street", "adresse", "address")),   # 2.0.7: Adresse aufgeteilt
    ("zip", "PLZ", ("plz", "zip")),
    ("city", "Ort", ("ort", "city")),
    ("phone", "Telefon", ("telefon", "tel", "phone")),
    ("email", "E-Mail", ("email", "e-mail", "mail")),
    ("website", "Website", ("website", "webseite", "web", "url")),   # 2.0.9
    ("contact", "Ansprechperson", ("ansprechperson", "kontakt", "contact")),
    ("customer_no", "Kunden-/Vertragsnr.", ("kundennummer", "vertragsnummer", "kunde", "customer_no")),
    ("glpi_entity", "GLPI-Entität", ("glpi-entitaet", "glpi-entität", "entitaet", "entität", "glpi_entity")),
    ("glpi_location", "GLPI-Standort", ("glpi-standort", "standort", "glpi_location")),
    ("external_it", "Externe IT", ("extern", "externe-it", "external_it")),   # 2.0.4: nur zur Info
]
DOCTOR_FIELDS = [("title", "Titel"), ("first_name", "Vorname"), ("name", "Name"), ("specialty", "Fachrichtung"),
                 ("zsr", "ZSR-Nr."), ("gln", "GLN"), ("sender", "Einsender-Nr.")]   # 2.0.7: Titel/Vorname getrennt
DOCTOR_TITLES = ("Prof. Dr. med.", "PD Dr. med.", "Dr. med. dent.", "Dr. med.", "Dr. phil.", "Dr.", "med. pract.",
                 "dipl. Ärztin", "dipl. Arzt", "Prof.", "PD")


def doctor_split(full):
    """„Dr. med. Hans Muster“ → (Titel, Vorname, Name). Bei nur einem Wort: Name."""
    s = re.sub(r"\s+", " ", str(full or "")).strip()
    title = ""
    for t in DOCTOR_TITLES:
        if s.lower().startswith(t.lower() + " ") or s.lower() == t.lower():
            title, s = t, s[len(t):].strip()
            break
    parts = s.split(" ")
    if len(parts) <= 1:
        return title, "", s
    return title, " ".join(parts[:-1]), parts[-1]


def doctor_display(d):
    return " ".join(x for x in (d.get("title"), d.get("first_name"), d.get("name")) if x)


def address_split(addr):
    """Freitext-Adresse → (Strasse, PLZ, Ort). „Musterstrasse 1, 8000 Zürich“ oder zweizeilig."""
    a = [x.strip() for x in re.split(r"[\n,]+", str(addr or "")) if x.strip()]
    for i in range(len(a) - 1, -1, -1):
        m = re.fullmatch(r"(?:CH-?)?(\d{4})\s+(.+)", a[i])
        if m:
            return ", ".join(a[:i] + a[i + 1:]), m.group(1), m.group(2)
    return ", ".join(a), "", ""


def praxis_path(cfg):
    return os.path.join(cfg.config_dir, "praxis.json")


def load_praxis(cfg):
    try:
        with open(praxis_path(cfg), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    if d.get("address") and not any(d.get(k) for k in ("street", "zip", "city")):   # vor 2.0.7: eine Adresszeile
        d["street"], d["zip"], d["city"] = address_split(d["address"])
    out = {k: str(d.get(k, "") or "") for k, _, _ in PRAXIS_FIELDS if k != "name"}
    out["name"] = cfg.get("general", "site_name", "") or ""
    out["address"] = ", ".join(x for x in (out["street"], " ".join(x for x in (out["zip"], out["city"]) if x)) if x)
    docs = []
    for x in d.get("doctors", []):
        if not isinstance(x, dict) or not x.get("name"):
            continue
        if "first_name" not in x and "title" not in x:   # vor 2.0.7: „Dr. med. Hans Muster“ in einem Feld
            x = {**x}
            x["title"], x["first_name"], x["name"] = doctor_split(x["name"])
        docs.append({k: str(x.get(k, "") or "") for k, _ in DOCTOR_FIELDS})
    out["doctors"] = docs
    out["titles"] = list(DOCTOR_TITLES)
    return out


def _clean_doctor(x):
    doc = {k: re.sub(r"\s+", " ", str(x.get(k, "") or "")).strip()[:120] for k, _ in DOCTOR_FIELDS}
    if not doc["name"]:
        raise ValueError("Ärztin/Arzt: Name fehlt" + (f" ({doc['first_name']})" if doc["first_name"] else ""))
    doc["zsr"] = doc["zsr"].upper().replace(".", "").replace(" ", "")
    if doc["zsr"] and not re.fullmatch(r"[A-Z]\d{6}", doc["zsr"]):
        raise ValueError(f"ZSR-Nummer '{doc['zsr']}': ein Buchstabe und 6 Ziffern, z.B. A123456")
    doc["gln"] = doc["gln"].replace(" ", "")
    if doc["gln"] and not re.fullmatch(r"\d{13}", doc["gln"]):
        raise ValueError(f"GLN '{doc['gln']}': 13 Ziffern, z.B. 7601000000000")
    if doc["gln"] and not doc["gln"].startswith("7601"):
        raise ValueError(f"GLN '{doc['gln']}': Schweizer GLN beginnen mit 7601")
    return doc


def save_praxis(cfg, data):
    """Prüft und speichert die Praxis-Stammdaten. Gibt die gespeicherten Daten zurück."""
    cur = load_praxis(cfg)
    for k, _, _ in PRAXIS_FIELDS:
        if k in data:
            v = str(data.get(k) or "").strip()
            limit = 60 if k == "name" else 120
            if len(v) > limit:
                raise ValueError(f"{k}: zu lang (max. {limit} Zeichen)")
            cur[k] = re.sub(r"\s+", " ", v)
    if "address" in data and not any(k in data for k in ("street", "zip", "city")):   # alte Shell/RMM-Skripte
        cur["street"], cur["zip"], cur["city"] = address_split(data["address"])
    if cur["zip"] and not re.fullmatch(r"\d{4,5}", cur["zip"]):
        raise ValueError("PLZ: 4 Ziffern (Schweiz), z.B. 8000")
    if cur["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cur["email"]):
        raise ValueError("E-Mail-Adresse ungültig")
    if cur.get("website"):   # 2.0.9: „praxis.ch“ → „https://praxis.ch“
        w = cur["website"] if re.match(r"(?i)https?://", cur["website"]) else "https://" + cur["website"]
        if not re.fullmatch(r"(?i)https?://[a-z0-9äöü-]+(\.[a-z0-9äöü-]+)+(:\d+)?(/[^\s]*)?", w):
            raise ValueError("Website ungültig, z. B. https://praxis.ch")
        cur["website"] = w
    if "doctors" in data:
        if not isinstance(data["doctors"], list) or len(data["doctors"]) > 50:
            raise ValueError("Liste der Ärztinnen/Ärzte ungültig (max. 50)")
        cur["doctors"] = [_clean_doctor(x) for x in data["doctors"] if isinstance(x, dict) and any(x.values())]
    cfg.set("general", "site_name", cur["name"])
    cfg.save()
    os.makedirs(cfg.config_dir, exist_ok=True)
    tmp = praxis_path(cfg) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in cur.items() if k not in ("name", "address", "titles")}, f, indent=2, ensure_ascii=False)
    os.chmod(tmp, 0o640)
    os.replace(tmp, praxis_path(cfg))
    own(praxis_path(cfg))
    return cur


def praxis_lines(d):
    L = [color("1", "Praxis-Stammdaten")]
    for k, label, names in PRAXIS_FIELDS:
        v = d.get(k) or color("2", "–")
        L.append(f"  {label + ':':<22}{str(v).replace(chr(10), ', ')}" + color("2", f"   ({names[0]})"))
    L.append("")
    L.append(color("1", f"Ärztinnen/Ärzte ({len(d['doctors'])})"))
    for i, doc in enumerate(d["doctors"], 1):
        extra = " · ".join(f"{lab} {doc[k]}" for k, lab in DOCTOR_FIELDS[4:] if doc[k])
        L.append(f"  {i}) {doctor_display(doc)}" + (f" – {doc['specialty']}" if doc["specialty"] else "") + color("2", f"   {extra}" if extra else ""))
    if not d["doctors"]:
        L.append(color("2", "  noch keine – sudo linprint praxis arzt add \"Dr. med. Muster\" --fach Allgemeinmedizin"))
    return L


def cmd_praxis(cfg, args):
    d = load_praxis(cfg)
    if args.action == "show":
        print("\n".join(praxis_lines(d)))
        print(color("2", "\n  Ändern: sudo linprint praxis set FELD WERT  ·  sudo linprint praxis arzt add|remove …"))
        return
    need_root(f"praxis {args.action}", console=True)
    if args.action == "set":
        if len(args.values) < 1:
            raise SystemExit("Beispiel: sudo linprint praxis set telefon \"044 123 45 67\"  (leerer Wert löscht)")
        name = args.values[0].lower()
        key = next((k for k, _, names in PRAXIS_FIELDS if name in names), None)
        if not key:
            raise SystemExit("Unbekanntes Feld. Möglich: " + ", ".join(n[0] for _, _, n in PRAXIS_FIELDS))
        save_praxis(cfg, {key: " ".join(args.values[1:])})
        ok(f"{dict((k, l) for k, l, _ in PRAXIS_FIELDS)[key]} gespeichert")
        return
    sub = (args.values[0].lower() if args.values else "list")
    if sub in ("add", "neu"):
        if len(args.values) < 2:
            raise SystemExit('Beispiel: sudo linprint praxis arzt add "Dr. med. Muster" --fach Allgemeinmedizin --gln 7601000000000')
        ti, fn, ln = doctor_split(" ".join(args.values[1:]))
        doc = {"title": args.titel if args.titel is not None else ti, "first_name": args.vorname if args.vorname is not None else fn,
               "name": ln, "specialty": args.fach or "", "zsr": args.zsr or "", "gln": args.gln or "", "sender": args.einsender or ""}
        save_praxis(cfg, {"doctors": d["doctors"] + [doc]})
        ok(f"{doctor_display(doc)} hinzugefügt")
    elif sub in ("remove", "rm", "delete", "entfernen"):
        if len(args.values) < 2:
            raise SystemExit("Beispiel: sudo linprint praxis arzt remove 2   (Nummer aus: linprint praxis)")
        what = " ".join(args.values[1:])
        idx = int(what) - 1 if what.isdigit() else next((i for i, x in enumerate(d["doctors"]) if what.lower() in (x["name"].lower(), doctor_display(x).lower())), -1)
        if not 0 <= idx < len(d["doctors"]):
            raise SystemExit(f"'{what}' nicht gefunden – Liste: linprint praxis")
        gone = d["doctors"].pop(idx)
        save_praxis(cfg, {"doctors": d["doctors"]})
        ok(f"{doctor_display(gone)} entfernt")
    else:
        print("\n".join(praxis_lines(d)[len(PRAXIS_FIELDS) + 2:]))



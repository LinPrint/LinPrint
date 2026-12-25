# ==========================================================================
# 2.1.6 (Punkt 36): mehrere Benutzer mit Rollen – anfangs ausgeschaltet (features.multi_user)
# Das Hauptkonto bleibt in linprint.ini und ist immer Administrator: Es lässt sich hier weder sperren noch löschen oder
# herabstufen, so kann sich niemand aussperren. Weitere Konten stehen in config/benutzer.json (0600, nur Prüfwerte).
# ==========================================================================

USERS_LOCK = threading.RLock()
_USERS_CACHE = {}   # Pfad → (Zeitstempel, Grösse, Liste)
ROLES = {"admin": "Administrator", "user": "Benutzer"}
_DUMMY_HASH = []


def users_path(cfg):
    return os.path.join(cfg.config_dir, "benutzer.json")


def users_on(cfg):
    return cfg.getbool("features", "multi_user") and cfg.getbool("security", "web_login")


def users_load(cfg):
    """Weitere Konten (ohne Hauptkonto), unabhängig vom Schalter."""
    p = users_path(cfg)
    try:
        st = os.stat(p)
    except OSError:
        return []
    with USERS_LOCK:
        c = _USERS_CACHE.get(p)
        if not c or c[:2] != (st.st_mtime_ns, st.st_size):
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                li = [u for u in d if isinstance(u, dict) and u.get("user") and u.get("hash")] if isinstance(d, list) else []
            except (OSError, ValueError) as e:
                log.error("Benutzer nicht lesbar (%s) – nur das Hauptkonto kann sich anmelden", e)
                li = []
            c = _USERS_CACHE[p] = (st.st_mtime_ns, st.st_size, li)
        return [dict(u) for u in c[2]]


def users_save(cfg, users):
    os.makedirs(cfg.config_dir, exist_ok=True)
    p = users_path(cfg)
    fd = os.open(p + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)
    own(p)
    _USERS_CACHE.pop(p, None)


def user_get(cfg, name):
    """Konto, das sich anmelden darf – sonst None (unbekannt, gesperrt oder Schalter aus)."""
    main = cfg.get("security", "web_user", "")
    if not name:
        return None
    if name == main:
        return {"user": main, "name": "", "role": "admin", "main": True, "hash": cfg.get("security", "web_password_hash", "")}
    if not users_on(cfg):
        return None
    u = next((u for u in users_load(cfg) if u["user"] == name), None)
    return u if u and not u.get("locked") else None


def user_login(cfg, name, pw):
    """Anmeldung prüfen. Unbekannte Konten dauern gleich lange – so lässt sich nicht erraten, wen es gibt."""
    u = user_get(cfg, name)
    if not u or not u.get("hash"):
        if users_on(cfg):
            if not _DUMMY_HASH:
                _DUMMY_HASH.append(hash_password(secrets.token_hex(16)))
            check_password(pw, _DUMMY_HASH[0])
        return None
    return u if check_password(pw, u["hash"]) else None


def user_role(cfg, name):
    """Rolle zum Zeitpunkt der Anfrage – Änderungen gelten sofort. „-“ = Anmeldung ausgeschaltet (wie bisher: alles)."""
    if name == "-":
        return "admin"
    u = user_get(cfg, name)
    return "admin" if u and u.get("role") == "admin" else "user"


def _user_edit(cfg, name, fn):
    with USERS_LOCK:
        li = users_load(cfg)
        u = next((u for u in li if u["user"] == name), None)
        if not u:
            raise PrintError("Das Hauptkonto lässt sich hier nicht ändern" if name == cfg.get("security", "web_user")
                             else f"Benutzer „{name}“ gibt es nicht (mehr)")
        fn(u)
        users_save(cfg, li)
        return u


def user_seen(cfg, name):
    if any(u["user"] == name for u in users_load(cfg)):
        _user_edit(cfg, name, lambda u: u.update(last_login=datetime.datetime.now().isoformat(timespec="seconds")))


def _user_label(v):
    return re.sub(r"[\x00-\x1f\x7f]", "", str(v or "")).strip()[:60]


def user_add(cfg, name, label="", role="user", password=""):
    """Neues Konto. Ohne Passwort wird eines erzeugt; es muss bei der ersten Anmeldung geändert werden."""
    name = str(name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._@-]{2,40}", name):
        raise PrintError("Benutzername: 2–40 Zeichen, nur Buchstaben, Ziffern und . _ - @")
    if role not in ROLES:
        raise PrintError("Unbekannte Rolle")
    if password and len(password) < 8:
        raise PrintError("Passwort muss mindestens 8 Zeichen lang sein")
    pw = password or readable_password()
    with USERS_LOCK:
        li = users_load(cfg)
        if name.lower() in {u["user"].lower() for u in li} | {cfg.get("security", "web_user", "").lower(), "-"}:
            raise PrintError(f"Benutzer „{name}“ gibt es bereits")
        if len(li) >= 200:
            raise PrintError("Höchstens 200 Benutzer")
        li.append({"user": name, "name": _user_label(label), "role": role, "hash": hash_password(pw), "must_change": True,
                   "created": datetime.datetime.now().isoformat(timespec="seconds")})
        tfa_drop(cfg, name)   # Reste eines früheren Kontos mit gleichem Namen
        users_save(cfg, li)
    return pw


def user_update(cfg, name, label, role):
    if role not in ROLES:
        raise PrintError("Unbekannte Rolle")
    return _user_edit(cfg, name, lambda u: u.update(name=_user_label(label), role=role))


def user_reset_password(cfg, name):
    """Neues Einmal-Passwort; beendet alle Anmeldungen dieses Kontos."""
    pw = readable_password()
    _user_edit(cfg, name, lambda u: u.update(hash=hash_password(pw), must_change=True))
    return pw


def user_set_password(cfg, name, pw):
    if len(pw) < 8:
        raise ValueError("Passwort muss mindestens 8 Zeichen lang sein")

    def ch(u):
        if check_password(pw, u["hash"]):
            raise ValueError("Bitte ein anderes Passwort als bisher wählen")
        u.update(hash=hash_password(pw), must_change=False)
    _user_edit(cfg, name, ch)


def user_lock(cfg, name, on):
    _user_edit(cfg, name, lambda u: u.update(locked=bool(on)))


def user_delete(cfg, name):
    with USERS_LOCK:
        _user_edit(cfg, name, lambda u: None)   # gibt es das Konto?
        users_save(cfg, [u for u in users_load(cfg) if u["user"] != name])
        tfa_drop(cfg, name)


def users_clear(cfg):
    """Werkseinstellung: alle weiteren Konten samt 2FA entfernen."""
    with USERS_LOCK:
        for u in users_load(cfg):
            tfa_drop(cfg, u["user"])
        try:
            os.remove(users_path(cfg))
        except FileNotFoundError:
            pass
        _USERS_CACHE.pop(users_path(cfg), None)


def users_list(cfg, me=""):
    """Für die Weboberfläche – nie Prüfwerte oder 2FA-Schlüssel."""
    main = cfg.get("security", "web_user", "")
    last = next((e.get("created_at", "") for e in read_audit(cfg, "AUTH", 300) if e.get("action") == "LOGIN" and e.get("username") == main), "")
    out = [{"user": main, "name": "", "role": "admin", "main": True, "locked": False, "must_change": False,
            "last_login": last, "tfa": tfa_enabled(cfg), "me": me == main}] if main else []
    for u in sorted(users_load(cfg), key=lambda x: x["user"].lower()):
        out.append({"user": u["user"], "name": u.get("name", ""), "role": u.get("role", "user"), "main": False,
                    "locked": bool(u.get("locked")), "must_change": bool(u.get("must_change")), "last_login": u.get("last_login", ""),
                    "tfa": tfa_enabled(cfg, u["user"]), "me": me == u["user"]})
    return out


# --- Was die Rolle „Benutzer“ darf. Alles, was hier nicht steht, ist gesperrt – auch künftige Funktionen. ---
USER_GET = ("/", "/ui/api/state", "/ui/api/ping", "/ui/api/2fa")
USER_POST = ("/ui/api/test", "/ui/api/reprint", "/ui/api/account", "/ui/api/debug/browser", "/ui/api/2fa/setup", "/ui/api/2fa/enable",
             "/ui/api/2fa/codes", "/ui/api/2fa/disable", "/ui/api/2fa/forget")
USER_ZEBRA = ("calibrate", "resume", "feed", "config")


def user_may(cfg, method, path, data=None):
    """Darf die Rolle „Benutzer“ diese Anfrage stellen?"""
    data = data if isinstance(data, dict) else {}
    if method == "GET":
        return path in USER_GET
    if path in USER_POST:
        return True
    if path == "/ui/api/zebra/action":
        return data.get("action") in USER_ZEBRA
    if path == "/ui/api/queue":      # senden und umleiten ja, löschen nein
        return data.get("action") in ("retry", "redirect")
    if path == "/ui/api/preview":    # nur Aufträge aus der Liste, keine eigenen Dateien
        return bool(data.get("job"))
    if path == "/ui/api/printers/label":   # nur einen Vorschlag für die neue Rolle übernehmen, keine freien Masse
        m = MEDIA_SUGGEST.get(str(data.get("name", ""))) or {}
        fixes = {str(m.get("fix", ""))} | {str(c.get("fix", "")) for c in m.get("choices", []) or []}
        return bool(m) and data.get("fit") == "fixed" and str(data.get("fix", "")) in fixes - {""} and set(data) <= {"name", "fit", "fix", "roll"}
    return False


# Felder von /ui/api/state, die Benutzer sehen; alle anderen kommen leer (gleicher Aufbau, damit die Seite läuft)
USER_STATE = ("version", "author", "hostname", "user", "login", "pi", "cups", "cups_enabled", "server_time", "svg", "system", "raw", "defaults", "service",
              "queue", "queue_on", "queue_max", "worker", "my_ip", "today", "today_pages", "reprint", "today_cmp", "media_suggest",
              "roll_widths", "reprint_minutes", "label_warn", "branding", "lang", "langs", "i18n", "jobs", "idle_left", "idle_minutes",
              "single", "theme_default", "tfa", "copyright", "role", "users_on", "must_change", "display_name", "main_account")


def _blank(v):
    return ({k: _blank(x) for k, x in v.items()} if isinstance(v, dict) else [] if isinstance(v, (list, tuple)) else
            "" if isinstance(v, str) else False if isinstance(v, bool) else 0 if isinstance(v, (int, float)) else None)


def user_state(st):
    return {k: v if k in USER_STATE else _blank(v) for k, v in st.items()}



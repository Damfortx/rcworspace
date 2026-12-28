"""Contador de visitas anónimo de la versión pública (pedido del usuario, 23 dic). Sólo lo ve quien tiene la clave (MECH3D_STATS_KEY).
- POST /api/plane/seen    {e, v?, lang?, tz?, dev?, from?}   lo manda community.js: abrió la página, eligió avión, llegó a las piezas, descargó…
- GET  /stats             la página del panel (sin datos; pide la clave)      - GET /api/plane/stats   los datos, con «Authorization: Bearer clave»
No hay cookies ni se guarda la dirección de nadie. Para no contar dos veces a la misma persona en un día se guarda, sólo ese día, una huella hecha con
una sal al azar y la clave (que no está en el disco: con el archivo solo no se puede averiguar ninguna dirección). Al cambiar de día se borran la sal y las
huellas y quedan sólo números; si el servidor está dormido, en cuanto despierta. Sin MECH3D_STATS_KEY o con MECH3D_STATS=0 no se cuenta nada. Un archivo por día en MECH3D_DATA/stats/AAAA-MM-DD.json:
{"n": {"open": 12, "get.zip": 3, …}, "p": {"open": 9, …}}   n: veces; p: personas distintas. «have» = descargó algo o abrió el trazado: ya tiene planos."""
import hashlib
import hmac
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from app import community
from app.stats_page import TZ

ZONE = timezone(timedelta(hours=float(os.environ.get("MECH3D_STATS_UTC", "-5"))))       # a qué hora cambia el día
ONCE = ("make", "build", "share", "donate", "kofi", "idea", "pc", "shop", "draw", "fail")      # sucesos sin detalle (draw: abrió el trazado con regla; fail: una descarga que falló)
WITH = {"method": ("print3d", "foamboard", "balsa"), "get": ("zip", "plans", "guide", "svg", "dxf", "laser", "test", "knife", "other"), "copy": ("evm", "sol", "btc"), "hub": ("see", "mine", "open", "form", "pub", "like", "report"), "ask": ("get", "share", "print", "time"),
        "home": ("pick", "size", "go", "keep", "com", "mine"), "inapp": ("see", "copy", "try"), "tengo": ("open", "see", "go"),      # la página de inicio · el aviso a quien entra desde dentro de otra app
        "buy": ("motor", "prop", "esc", "batt", "servo", "rx", "plastic", "foam", "glue", "spar", "hw", "edf",
                "balsa", "ply", "strip", "rod", "ca", "wglue", "epoxy", "film", "nylon", "bits", "knife")}
DEVS, LANGS = ("phone", "tablet", "pc"), ("en", "es")
BOT = re.compile(r"(?<!cu)bot|crawl|spider|slurp|headless|preview|scan|monitor|curl|wget|python|java/|go-http|okhttp|axios|node|lighthouse|facebookexternalhit|whatsapp", re.I)
MAX_PEOPLE, MAX_ALL, MAX_FROM, MAX_BODY, EVERY = 20_000, 100_000, 150, 1000, 2.0
_lock = threading.RLock()
_day = None                                     # {"d", "salt", "n": {…}, "p": {clave: conjunto de huellas}}
_saved, _timer, _home = 0.0, None, None
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static/plane/data/types.json"), encoding="utf-8") as _f:
        _j = json.load(_f)
    TYPES = {t["id"]: t["name"] for t in (_j if isinstance(_j, list) else _j["types"])}
except (OSError, ValueError, KeyError):
    TYPES = {}


def key():
    k = os.environ.get("MECH3D_STATS_KEY", "").strip()
    return k if len(k) >= 24 else None          # sin clave (o con una corta) el panel no existe


def on():
    return bool(key()) and os.environ.get("MECH3D_STATS", "1") != "0"


def allowed(auth):
    k = key()
    return bool(k) and hmac.compare_digest(("Bearer " + k).encode(), (auth or "").encode("utf-8", "replace"))


def _dir():
    return os.path.join(community.DATA, "stats")


def _write(name, o):
    os.makedirs(_dir(), exist_ok=True)
    f = os.path.join(_dir(), name)
    with open(f + ".tmp", "w", encoding="utf-8") as h:
        h.write(json.dumps(o, separators=(",", ":"), sort_keys=True))
    os.replace(f + ".tmp", f)


def _read(name):
    try:
        with open(os.path.join(_dir(), name), encoding="utf-8") as h:
            o = json.load(h)
        return o if isinstance(o, dict) else None
    except (OSError, ValueError):
        return None


def _close(o):
    """Un día que ya pasó: quedan los números y nada más."""
    _write(o["d"] + ".json", {"n": o["n"], "p": {k: len(v) for k, v in o["p"].items()}})
    try:
        os.remove(os.path.join(_dir(), "today.json"))
    except OSError:
        pass


def _open(now):
    """El día de hoy (el servidor se duerme y despierta: lo de hoy se recupera del disco). Si empezó otro, cierra el anterior."""
    global _day
    d = datetime.fromtimestamp(now, ZONE).strftime("%Y-%m-%d")
    if _day is None:
        o = _read("today.json")
        try:                                                    # un archivo estropeado nunca impide arrancar: se empieza el día de cero
            datetime.strptime(o["d"], "%Y-%m-%d")
            if o["d"] <= d and isinstance(o["salt"], str):
                _day = {"d": o["d"], "salt": o["salt"], "n": {k: int(v) for k, v in o["n"].items()}, "p": {k: {str(x) for x in v} for k, v in o["p"].items()}}
        except Exception:  # noqa: BLE001
            _day = None
    if _day is not None and _day["d"] < d:
        _close(_day)
        _day = None
    if _day is None:
        _day = {"d": d, "salt": os.urandom(16).hex(), "n": {}, "p": {}}
    return _day


def tidy():
    """Cierra el día anterior si ya pasó. Nunca falla: contar no puede estorbar al taller."""
    try:
        with _lock:
            _open(time.time())
    except Exception as e:  # noqa: BLE001
        print("AVISO: contador:", type(e).__name__, flush=True)


def flush():
    """Escribe lo de hoy. Se llama sola cada par de segundos si hubo algo, y al apagarse."""
    global _saved, _timer
    with _lock:
        if _timer:
            _timer.cancel()
            _timer = None
        if _day is None:
            return
        _saved = time.monotonic()
        try:
            _write("today.json", {"d": _day["d"], "salt": _day["salt"], "n": _day["n"], "p": {k: sorted(v) for k, v in _day["p"].items()}})
        except OSError as e:
            print("AVISO: no se pudo guardar el contador:", type(e).__name__, flush=True)


def _keys(o):
    """Las claves que suma un aviso; [] si no es uno de los conocidos."""
    e, v = o.get("e"), o.get("v")
    if e == "open":
        lang, dev, tz, fr = (o.get(k) if isinstance(o.get(k), str) else "" for k in ("lang", "dev", "tz", "from"))
        fr = fr.lower().removeprefix("www.")
        return ["open", "lang." + (lang if lang in LANGS else "en"), "dev." + (dev if dev in DEVS else "pc"), "in." + TZ.get(tz, "??"),
                "from." + (fr if len(fr) <= 60 and re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,24}", fr) else "direct")]
    if e == "type":
        return ["type." + v] if isinstance(v, str) and v in TYPES else []
    if e in WITH:
        if v in WITH[e]:
            return [f"{e}.{v}"] + ([e] if e in ("get", "ask", "buy") else []) + (["have"] if e == "get" else [])
        return [e] if e == "ask" else []                                                # (páginas abiertas con la versión anterior: sin el momento)
    return ([e, "have"] if e == "draw" else [e]) if e in ONCE else []


# ---- las conexiones de quien lleva la web: no se cuentan. Se guarda una huella con la clave, no la dirección; al cambiar de conexión, el panel añade la nueva solo.
_mine = None


def _tag(who):
    return hmac.new((key() or "").encode(), b"mine\0" + str(who).encode("utf-8", "replace"), "sha256").hexdigest()[:20]


def _mines():
    global _mine
    if _mine is None:
        o = _read("mine.json") or {}
        _mine = {k: v for k, v in o.items() if isinstance(k, str) and isinstance(v, (int, float))}
    return _mine


def is_mine(who):
    return bool(key()) and _tag(who) in _mines()


def mine(on_, who, ua, now=None):
    """Deja de contar esta conexión (o vuelve a contarla) y quita de hoy lo que sumó este navegador. Devuelve cuántas cosas quitó."""
    now, off = time.time() if now is None else now, 0
    with _lock:
        m, t = _mines(), _open(now)
        if on_:
            m[_tag(who)] = int(now)
            for k in sorted(m, key=m.get)[:-20]:                # las veinte últimas
                del m[k]
            h = _print(t, who, ua)
            for k, p in t["p"].items():
                if h in p:
                    p.discard(h)
                    t["n"][k], off = max(len(p), t["n"].get(k, 0) - 1), off + 1
        else:
            m.pop(_tag(who), None)
        _write("mine.json", m)
        flush()
    return off


def _print(t, who, ua):
    return hashlib.sha256(f"{key()}\0{t['salt']}\0{who}\0{ua}".encode("utf-8", "replace")).hexdigest()[:12]


def hit(o, who, ua, now=None):
    """Suma un aviso. Devuelve si contó."""
    global _timer
    if not on() or not isinstance(o, dict) or not ua or BOT.search(ua) or not isinstance(o.get("e"), str) or not isinstance(o.get("v", ""), str):
        return False
    ks, now = _keys(o), time.time() if now is None else now
    if not ks or is_mine(who):
        return False
    with _lock:
        try:
            t = _open(now)
        except OSError:
            return False
        h = _print(t, who, ua)
        room = sum(len(x) for x in t["p"].values()) < MAX_ALL
        for k in ks:
            if k.startswith("from.") and k not in t["n"] and sum(x.startswith("from.") for x in t["n"]) >= MAX_FROM:
                k = "from.other"
            t["n"][k] = t["n"].get(k, 0) + 1
            p = t["p"].setdefault(k, set())
            if room and len(p) < MAX_PEOPLE:
                p.add(h)
        if time.monotonic() - _saved > EVERY:
            flush()
        elif _timer is None:
            _timer = threading.Timer(EVERY, flush)
            _timer.daemon = True
            _timer.start()
    return True


def _home_since(names):
    """El primer día con la página de inicio (24 dic o cuando se publique): desde entonces «make» salta al entrar al taller y lo de antes no se compara. None: aún no."""
    global _home
    if _home is None or _home[0] != _dir():
        d = next((d for d in names if any(k.startswith("home.") for k in (_read(d + ".json") or {}).get("n", {}))), None)
        if d is None:
            return next((_day["d"] for k in (_day or {"n": {}})["n"] if k.startswith("home.")), None)
        _home = (_dir(), d)
    return _home[1]


def read(days=30, now=None):
    """{today, since, home, days: [{d, n, p}…]} de los últimos «days» días (0: todos), sin huellas."""
    now = time.time() if now is None else now
    with _lock:
        try:
            t = _open(now)
        except OSError:
            t = {"d": datetime.fromtimestamp(now, ZONE).strftime("%Y-%m-%d"), "n": {}, "p": {}}
        try:
            names = sorted(f[:-5] for f in os.listdir(_dir()) if re.fullmatch(r"\d{4}-\d\d-\d\d\.json", f))
        except OSError:
            names = []
        first = (datetime.strptime(t["d"], "%Y-%m-%d") - timedelta(days=days - 1)).strftime("%Y-%m-%d") if days else ""
        out = [{"d": d, "n": o.get("n", {}), "p": o.get("p", {})} for d in names if first <= d < t["d"] and (o := _read(d + ".json"))]
        out.append({"d": t["d"], "n": dict(t["n"]), "p": {k: len(v) for k, v in t["p"].items()}})
        return {"today": t["d"], "since": min([*names, t["d"]]), "home": _home_since(names), "days": out, "types": TYPES}

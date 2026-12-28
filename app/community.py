"""Sugerencias y donaciones de la versión pública (pedido del usuario, 23 dic).
- GET  /api/plane/community  → {"feedback": true, "donate": "https://…" | null, "wallets": true, "count": true}   (donate: la página de Ko-fi, o la de MECH3D_DONATE_URL; wallets: direcciones de community.js, se quitan con MECH3D_DONATE_WALLETS=0; count: contador anónimo de app/stats.py, sólo con MECH3D_STATS_KEY; se quita con MECH3D_STATS=0)
- POST /api/plane/feedback   {kind, text, contact?, about?, design?, lang?}  → {"ok": true}
Se guardan como JSONL en MECH3D_DATA/feedback.jsonl (en Railway, un volumen). No se guarda la IP ni nada que la persona no escriba.
Leerlas: en el panel /stats, o con python -m app.community [cuántas]"""
import base64
import hashlib
import json
import os
import re
import sys
import threading
import time
import unicodedata
import zlib
from collections import OrderedDict
from datetime import datetime, timezone

DATA = os.environ.get("MECH3D_DATA") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "community")
FILE = os.path.join(DATA, "feedback.jsonl")
MAX_FILE = 20_000_000
MAX_BODY = 60_000
KOFI = "https://ko-fi.com/damfortx"            # página de donaciones del autor; MECH3D_DONATE_URL la cambia, vacía la quita
KINDS = ("idea", "problem", "praise")
PER_HOUR, PER_HOUR_ALL = 6, 300
_salt = os.urandom(16)                          # para contar visitas sin poder saber de quién son; cambia en cada arranque
_seen: OrderedDict = OrderedDict()
_all: list = []
_lock = threading.Lock()


class Bad(ValueError):
    """Mensaje para la persona: (código, inglés, español)."""

    def __init__(self, status, en, es):
        super().__init__(en)
        self.status, self.en, self.es = status, en, es

    def msg(self, lang):
        return self.es if lang == "es" else self.en


def donate_url():
    u = os.environ.get("MECH3D_DONATE_URL", KOFI).strip()
    return u if re.fullmatch(r"https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[^\s\"'<>\\]*)?", u) and len(u) < 300 else None


def info():
    return {"feedback": True, "donate": donate_url(), "wallets": os.environ.get("MECH3D_DONATE_WALLETS", "1") != "0", "count": len(os.environ.get("MECH3D_STATS_KEY", "").strip()) >= 24 and os.environ.get("MECH3D_STATS", "1") != "0"}


def _clean(v, n):
    s = unicodedata.normalize("NFC", v) if isinstance(v, str) else ""
    s = "".join(c for c in s if c in "\n\t" or unicodedata.category(c)[0] != "C")
    return s.strip()[:n]


def _room(who, now):
    k = hashlib.sha256(_salt + str(who).encode()).hexdigest()[:20]
    L = [t for t in _seen.pop(k, []) if now - t < 3600]
    _all[:] = [t for t in _all if now - t < 3600]
    if len(L) >= PER_HOUR or len(_all) >= PER_HOUR_ALL:
        _seen[k] = L
        raise Bad(429, "Thanks! That is a lot of messages at once. Please try again in an hour.", "¡Gracias! Son muchos mensajes seguidos. Prueba otra vez en una hora.")
    _seen[k] = L + [now]
    _all.append(now)
    while len(_seen) > 5000:
        _seen.popitem(last=False)


def save(o, who="", now=None):
    """Valida y guarda una sugerencia. Lanza Bad con el texto para la persona."""
    if not isinstance(o, dict):
        raise Bad(400, "That message could not be read.", "No se pudo leer el mensaje.")
    text = _clean(o.get("text"), 3000)
    if len(text) < 3:
        raise Bad(400, "Write a few words first.", "Escribe antes unas palabras.")
    if o.get("site"):                             # campo trampa: una persona no lo ve
        return {"ok": True}
    now = time.time() if now is None else now
    rec = {"at": datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "kind": o.get("kind") if o.get("kind") in KINDS else "idea",
           "text": text, "contact": _clean(o.get("contact"), 160), "lang": "es" if o.get("lang") == "es" else "en", "about": _clean(o.get("about"), 300)}
    if isinstance(o.get("design"), dict):
        d = json.dumps(o["design"], ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        if len(d) <= 30_000:
            rec["design"] = d
    line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
    with _lock:
        _room(who, now)
        try:
            os.makedirs(DATA, exist_ok=True)
            if os.path.exists(FILE) and os.path.getsize(FILE) + len(line) > MAX_FILE:
                os.replace(FILE, FILE + ".1")
            with open(FILE, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            raise Bad(503, "Your message could not be saved. Please try again later.", "No se pudo guardar tu mensaje. Prueba más tarde.") from None
    return {"ok": True}


def read(n=50):
    out = []
    for p in (FILE + ".1", FILE):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for x in f:
                    try:
                        r = json.loads(x)
                    except ValueError:                     # una línea a medias no puede esconder las demás
                        continue
                    if isinstance(r, dict):
                        out.append(r)
    return out[-n:]


def _id(r):
    return hashlib.sha256((r.get("at", "") + r.get("text", "")).encode("utf-8", "replace")).hexdigest()[:12]


def _done():
    try:
        with open(os.path.join(DATA, "feedback_done.json"), encoding="utf-8") as f:
            return [x for x in json.load(f) if isinstance(x, str)]
    except (OSError, ValueError, TypeError):
        return []


def _link(design):
    """El avión que estaba haciendo, como enlace del taller (el mismo formato que share.js: deflate sin cabecera y base64 de URL)."""
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return "/workshop#p=1." + base64.urlsafe_b64encode(c.compress(design.encode("utf-8")) + c.flush()).decode().rstrip("=")


def panel(n=300):
    """Para el panel del autor (/stats): las últimas, de la más nueva a la más vieja."""
    done, out = set(_done()), []
    for r in reversed(read(n)):
        i = _id(r)
        out.append({"id": i, "at": r.get("at", ""), "kind": r.get("kind", "idea"), "text": r.get("text", ""), "contact": r.get("contact", ""), "lang": r.get("lang", "en"), "about": r.get("about", ""),
                    "link": _link(r["design"]) if isinstance(r.get("design"), str) else "", "done": i in done})
    return out


def mark(i, on):
    """«Hecha»: sólo las que existen. Se escribe entero y de una vez."""
    with _lock:
        have = [_id(r) for r in read(5000)]
        if i not in have:
            return False
        d = [x for x in _done() if x in have and x != i] + ([i] if on else [])
        t = os.path.join(DATA, "feedback_done.json.tmp")
        with open(t, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(t, t[:-4])
    return True


if __name__ == "__main__":
    for r in read(int(sys.argv[1]) if len(sys.argv) > 1 else 50):
        print(f"{r['at']} [{r['kind']}] ({r['lang']}) {r['text']}" + (f"\n    contacto: {r['contact']}" if r["contact"] else "") + (f"\n    en: {r['about']}" if r["about"] else "") + ("\n    + su avión" if r.get("design") else ""))

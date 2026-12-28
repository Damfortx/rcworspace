"""La comunidad: aviones que la gente publica si quiere (pedido del usuario, 23 dic). Diseño: comunidad_spec.md.
- GET  /api/plane/shared              ?sort=new|top&method=&state=&page=0  → {items, page, more, total}      - GET /api/plane/shared/{id}
- POST /api/plane/shared              {name, nick?, state, design, site?}  → {id, key, status, item}       (la llave sale una sola vez)
- POST /api/plane/shared/{id}/open · /like · /report {why} · /state {key, state} · /delete {key}             - POST /api/plane/shared/mine {items: [{id, key}]}
- GET y POST /api/plane/shared/admin  con «Authorization: Bearer <MECH3D_STATS_KEY>»; la página es /stats/comunidad     - GET /p/{id} → /workshop#a={id}
Un JSON por avión en MECH3D_DATA/shared/p/, counts.json (sólo números) y day.json (huellas de hoy; se borran al cambiar de día). Se contesta de memoria.
No se guarda ninguna dirección: la huella lleva una sal del día y la clave, que no está en el disco. Sin MECH3D_STATS_KEY las huellas viven sólo en memoria.
MECH3D_SHARED=0 lo apaga · MECH3D_SHARED_APPROVE=1 exige aprobación previa · MECH3D_SHARED_WORDS=una,dos veta más palabras. Pruebas: test_shared.py"""
import asyncio
import codecs
import gzip
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import threading
import time
import unicodedata
from collections import OrderedDict
from datetime import datetime, timedelta

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app import community, stats

STATES, WHYS, STATUS = ("idea", "making", "done", "flew"), ("rude", "spam", "other"), ("live", "waiting", "hidden", "deleted")
MAX, PAGE, MAX_BODY, MAX_DESIGN, PAGES = 2000, 24, 40_000, 12_000, 64
PER_HOUR, PER_DAY, ALL_DAY, REPORTS, REPORTS_DAY, TRASH_DAYS, EVERY = 3, 8, 80, 3, 5, 30, 10.0
HIDE_DAY = 10                                                   # los que se pueden ocultar solos en un día (o la cuarta parte de los visibles): nadie vacía la comunidad a base de avisos
MAX_DID = {"open": 40_000, "like": 15_000, "report": 5_000}       # huellas de un día, como mucho; aparte, para que llenar unas no deje sin efecto las otras
ID = re.compile(r"[a-z2-7]{10}")
clock = time.time                                               # (las pruebas lo cambian)
_lock = threading.RLock()
_mem = os.urandom(16).hex()                                     # en lugar de la clave cuando no hay MECH3D_STATS_KEY

MSG = {                                                         # código → (estado HTTP, inglés, español)
    "name": (422, "Give it a name of 3 to 40 letters.", "Ponle un nombre de 3 a 40 letras."),
    "nick": (422, "The nickname can have 2 to 20 letters, or leave it empty.", "El apodo puede tener de 2 a 20 letras, o déjalo vacío."),
    "words": (422, "That text can't be published. Use plain letters, with no links or rude words.", "Ese texto no se puede publicar. Usa letras normales, sin enlaces ni groserías."),
    "state": (422, "Pick one of the options.", "Elige una de las opciones."),
    "design": (422, "This airplane couldn't be published. Open it in the workshop and try again.", "No se pudo publicar este avión. Ábrelo en el taller y prueba otra vez."),
    "twin": (409, "This same airplane is already in the community.", "Este mismo avión ya está en la comunidad."),
    "today": (429, "Lots of planes were shared today. Try again tomorrow. Yours is safe here.", "Hoy ya se publicaron muchos aviones. Prueba mañana. El tuyo sigue a salvo aquí."),
    "rate": (429, "You've shared several planes. Try again later.", "Ya publicaste varios aviones. Prueba más tarde."),
    "key": (403, "This browser can't change that airplane.", "Este navegador no puede cambiar ese avión."),
    "full": (503, "The community is full right now. Your plane is still safe here.", "La comunidad está llena ahora mismo. Tu avión sigue a salvo aquí."),
    "disk": (503, "That couldn't be saved right now. Please try again later.", "No se pudo guardar ahora mismo. Prueba más tarde."),
    "gone": (404, "That airplane is no longer in the community.", "Ese avión ya no está en la comunidad."),
}


class Bad(Exception):
    """Respuesta de error para el visitante, en su idioma."""

    def __init__(self, code, field=None, retry=None):
        super().__init__(code)
        self.code, self.field, self.retry, self.status = code, field, retry, MSG[code][0]

    def response(self, lang):
        h = {"Cache-Control": "no-store", **({"Retry-After": str(self.retry)} if self.retry else {})}
        return JSONResponse({"detail": MSG[self.code][1 + (lang == "es")], "code": self.code, "field": self.field}, self.status, h)


def on():
    return os.environ.get("MECH3D_SHARED", "1") != "0"


def approve():
    return os.environ.get("MECH3D_SHARED_APPROVE") == "1"


def tags(base):
    """Lo que se añade a la página (public.Site._page). Apagado, nada: queda como si esto no existiera."""
    if not on():
        return ""
    if not stats.key():
        print("AVISO: comunidad sin panel de moderación: falta MECH3D_STATS_KEY (24 letras o más)", flush=True)
    return f'<script>window.M3D_SHARED={{"approve":{"true" if approve() else "false"}}}</script><script type="module" src="{base}plane/shared.js"></script>'


# ================================================================================================ nombre y apodo
def _rot(s):
    return codecs.decode(s, "rot13").split()


# Palabras vetadas, en ROT13 para no tenerlas a la vista. ANY: en cualquier parte, aunque lleven signos o espacios en medio. WORD: palabra entera, también partida
# («p.u t-a» sí, «Disputa» no). SOLID: palabra entera y seguida, o con todas las letras sueltas («s e x»): partidas por la mitad darían falsos avisos.
_ANY = _rot("""11qrfrcgvrzoer 11frcgrzore nypnrqn nydnrqn nhfpujvgm ovaynqra ovgpbva oybjwbo obxbunenz ohxxnxr ohyyfuvg pnoeba pnznenqrtnf pnerpuvzon pnercvpun puvyqcbea puhcncvwn puhcncbyyn pbpxfhpx pbzrzvreqn pbapunqrghznqer pbapunghznqer
pbapurghzner phyvnqb phzfubg qrrcguebng qvpxurnq qvcfuvg qvfpbeq rcfgrva rfgnqbvfynzvpb rfinfgvp snprobbx snttbg shpx tnatonat tnfpunzore trfgncb tvyvcbyy tznvy tbabeern unaqwbo urvyuvgyre uragnv uvwnqrchgn uvwbqrchgn uvwbchgn
uvwhrchgn uvgyre ubybpnhfg ubgznvy vafgntenz vfynzvpfgngr wvmm whrchgn xvyylbhefrys xhxyhkxyna ybyvgnrkcerff znycnevq znznthrib znznuhrib znevpba zrvaxnzcs zvreqn zbgureshpx artengn arbanmv avttn avttre avtabt baylsnaf cnrqbcuvy
crqbsvy crqbcuvy craqrwn craqrwb cuhpx cvapurch cbeauho cebgbaznvy chgnznqer evzwbo frcgrzore11 fuvgsnpr fuvgurnq fuvggl fvrturvy fancpung fbcyncbyynf fhqnpn finfgvpn finfgvx fjnfgvx gryrtenz greebevfg gvxgbx gbeerftrzrynf
gjvagbjre nveqebc nmmubyr puvatnghznqer tnfgurwrjf tnfxnzzre tblvz xvyynyywrjf xvyywrjf xvyygurwrjf zngnwhqvbf zngnewhqvbf mlxyba ivnten jungfncc juvgrcbjre juvgrfhcerz jbeyqgenqrprag""")
_WORD = _rot("""ovngpu spx sphx sphxvat spxvat xoeba xhyb ce0a avddre avddn neebon nefrubyr nffung nffubyr onfgneq oqfz ornare ovgpu ovgpul obyhqb obbo pntnqn pntne pntngr pntba pnenwb puvatnqn puvatnqb puvatne puvatngr puvatba pubpun pyvg pbpx pbwba pbwbarf pbalb pbñb penc phynmb phyreb phyvnb phyvne
phyvgb phyb phag qnrfu qvpx qvyqb qhzonff rfghcvqn rfghcvqb sbyynqn sbyynzr sbyyne sbyyb shpp shruere shuere shx shxre ubeal vqvbg vqvbgn vzorpvy vaprfg wnpxnff wvunq wvunqv wbqre wbqrgr xhag znznqn znznyb znzba znevpn znevpb
znevdhvgn zvys zbatbyvpb zbatbyb anmv anmvfzb anmvfzhf artebvq betnfzb betl cnrqb cnwreb cnwvyyreb cnwbgr crqb crqbf crybghqb crar crarf cravf cvpun cvwn cbyyn cbea cbeab cevpx cebfgvghgn chffl chgn chgreb chgvgn chgvgb chgb chgba
enturnq enzren encvat encvfg ergneq ergneqrq ergenfnqn ergenfnqb frzra frkb frkhny furznyr fuvg fuvgr fuvggre fyhg fyhggl fhoabezny gnyvona grgnf grgban grghqn gvggvr gvggl gbjryurnq genaal gjng intvan iretn iretnf ivbynpvba
ivbynqbe ivbyne jnax jnaxre jrgonpx juber lvunq mbbcuvy mbeeba""")
_SOLID = _rot("""nany nahf nefr nff puvax pbba phz snt tbbx uqc uqcg urvy vfvf xvxr xxx xlf avt cnxv encr encrq frk fcvp gvgf jgp kkk""")
# nadie firma como quien lleva la web (sólo en el apodo)
_STAFF = re.compile(r"(?<![a-zñ])(?:(?:web)?admin(?:istra(?:tor|dora?))?|modera(?:dora?|tor)|mods?|official|oficial|staff|support|soporte|rcplaneworkshop|planeworkshop)(?![a-zñ])")
_CLASS = {"a": "a4", "b": "b8", "e": "e3", "g": "g9", "i": "i1l", "l": "l1", "o": "o0", "s": "s5", "t": "t7", "u": "uv", "z": "z2", "n": "nñ"}
_SEP = r"[\s.,\-/()#°?]"
_SPECIAL = {"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i"}
_LINK = re.compile(r"https?|hxxp|www|//|@|\b(?:dot|punto)\s*(?:com|net|org|co|io|gg|es|me)\b"
                   r"|[a-z0-9]\s*\.\s*(?:com|net|org|info|xyz|shop|link|online|site|store|club|app|dev)\b"
                   r"|[a-z0-9]\.(?:io|gg|me|co|es|mx|ar|cl|pe|us|uk|eu|de|fr|it|br|ru|cn|tv|cc|ly|to|be|ws|biz|top|vip|fun|ai|sh|nl|pl|ca)\b")
_DATE = re.compile(r"(?<!\d)9\s?[/.\-]\s?11(?![\d])|(?<!\d)11\s?-\s?s\b")
_words = {}


def fold(s):
    """Minúsculas y sin tildes (la ñ se queda: «cono» no es una grosería)."""
    out = []
    for c in s.lower():
        out.append(c if c == "ñ" else _SPECIAL.get(c) or "".join(x for x in unicodedata.normalize("NFD", c) if not unicodedata.combining(x)))
    return "".join(out)


def clean_text(s):
    """Texto en una línea y sin caracteres invisibles, o None si lleva alguno que no se admite."""
    s = unicodedata.normalize("NFKC", " ".join(s.split()))
    s = " ".join("".join(c for c in s if unicodedata.category(c)[0] != "C").split())
    return s if all(c in " .,+-/()#!?°" or c in "0123456789" or c.isalpha() and re.fullmatch("[a-zñ]{1,2}", fold(c)) for c in s) else None


def _pattern(w, sep):
    runs = [(m.group(1), len(m.group(0))) for m in re.finditer(r"(.)\1*", w)]
    return "".join(f"(?:[{_CLASS.get(c, c)}]{sep})" + (f"{{{n},}}" if n > 1 else "+") for c, n in runs)


def _compiled():
    own = os.environ.get("MECH3D_SHARED_WORDS", "")
    if _words.get("own") != own:
        more = [w for w in ("".join(c for c in fold(x) if c.isalnum()) for x in own.split(",")) if len(w) > 1]
        a, b = r"(?<![a-zñ])(?:", r")(?:e?s)?(?![a-zñ])"
        _words.update(own=own, re=(re.compile("|".join(_pattern(w, _SEP + "*") for w in _ANY)), re.compile(a + "|".join(_pattern(w, _SEP + "*") for w in _WORD + more) + b),
                                   re.compile(a + "|".join(_pattern(w, "") for w in _SOLID) + b), re.compile(a + "|".join(_loose(w) for w in _SOLID) + b)))
    return _words["re"]


def _loose(w):
    return (_SEP + "+").join(f"[{_CLASS.get(c, c)}]" for c in w)


def bad_words(s):
    """¿Lleva un enlace, un teléfono o una palabra vetada? No dice cuál."""
    low = fold(s)
    if _LINK.search(low) or _LINK.search(low.replace("0", "o")) or _DATE.search(low):
        return True
    nums = re.sub(r"(?<![\d/])1\s?/\s?\d{1,3}(?![\d/])", " x ", low)                 # la escala (1/10) no cuenta como teléfono…
    for m in re.finditer(r"\d(?:[\s.,+\-/()#°!?]*\d)*", nums):
        n = len(re.sub(r"\D", "", m.group(0)))
        if n >= 7 and not (n < 9 and len(re.sub(r"\D", "", re.sub(r"\b(?:19|20)\d\d\b", "", m.group(0)))) < 5):    # …ni «109 1940»
            return True
    if re.search("[a-z0-9ñ]{25}", low):                                              # una palabra de 25 letras: una dirección de criptomonedas o relleno
        return True
    apart = fold(re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Þ])", " ", s))                           # «BigSomething» → dos palabras
    for t in {x for y in (low, apart) for x in (y.replace("!", "i").replace("+", "t"), re.sub(r"[!+]", " ", y))}:
        for rx in _compiled():
            for m in rx.finditer(t):
                w = [c for c in m.group(0) if c.isalnum()]
                if 2 * sum(c.isalpha() for c in w) >= len(w):                         # («A-55» no es una palabra)
                    return True
    return False


def _label(v, code, lo, hi, need):
    if v is None and not need:
        return ""
    if not isinstance(v, str) or len(v) > 400:
        raise Bad(code, code)
    s = clean_text(v)
    if s == "" and not need:
        return ""
    if s is None:
        raise Bad("words", code)
    if not lo <= len(s) <= hi or not any(c.isalpha() for c in s):
        raise Bad(code, code)
    if bad_words(s) or code == "nick" and _staff(s):
        raise Bad("words", code)
    return s


def _staff(s):
    t = fold(s).translate(str.maketrans("0134578!", "oieastbi"))
    return bool(_STAFF.search(t) or _STAFF.search(re.sub("[^a-zñ]", "", t)))


# ================================================================================================ diseño (lo mismo que cleanDesign de share.js, más estricto)
TOP = frozenset("version type name wing wing2 wing3 htail vtail fuselage winglets pod motor tailless print cuts mass assist engines tail gear struts paint canopy cowl boom booms radio foam build balsa".split())
LIM = {"span": (100, 5000), "height": (10, 2000), "root_chord": (10, 2000), "tip_chord": (5, 2000), "length": (30, 5000), "width": (5, 1000), "rib_spacing": (10, 1000), "wall": (0.2, 20), "d": (0.5, 60)}
# Lo demás, con los márgenes de mech3d/aircraft*.py (normalize) y algo de holgura. Sin esto un número absurdo (una flecha de 100 m, una espiga de 100 m) gasta 4 GB y
# tumba la pestaña de quien abre el avión, y otra vez al volver, porque el taller lo recuerda. Lo que no está en la lista, ±6000. test_ataque.py busca más con el azar.
TIGHT = {"sweep": (-500, 1500), "dihedral": (-45, 60), "twist": (-20, 20), "incidence": (-20, 20), "cant": (-20, 90), "vangle": (0, 80), "x": (-1000, 6000), "z": (-1000, 1000), "x0": (-500, 6000), "x1": (-500, 7000),
         "x_off": (-500, 1500), "y": (-2500, 2500), "fin_y": (0, 2500), "chord": (5, 2000), "chord_mm": (5, 600), "len": (0, 4000), "nose": (0, 4000), "tail_w": (2, 600), "tail_h": (2, 600), "h": (0, 1000), "w": (0, 1000), "t": (0.4, 40),
         "hinge": (0, 1), "start": (0, 1), "end": (0, 1), "pos": (0, 1), "round": (0, 1), "ell_ref": (0, 1), "x_frac": (0, 2), "track": (0, 2), "ventral": (0, 1), "static_margin": (-1, 1), "cl_design": (-2, 3), "gap": (0, 5),
         "rib_t": (0.4, 10), "clear": (0, 2), "tenon_len": (0, 80), "pin_d": (0.5, 12), "shaft": (0, 40), "wheel_d": (5, 400), "wire_d": (0.5, 20), "prop_d": (20, 700), "edf_d": (20, 200), "motor_d": (5, 100), "motor_len": (0, 300),
         "nac_d": (10, 200), "nac_len": (20, 600), "battery_len": (0, 600), **{k: (0, 100_000) for k in ("target_g", "battery_g", "motor_g", "servo_g", "rx_esc_g")}}
# La forma de DEFAULT_DESIGN (geom.js): 0 número, '' texto, False sí/no, [] lista, None cualquiera. test_shared.py comprueba que siga igual.
REF = {'version': 0, 'type': '', 'name': '', 'wing': {'airfoil': '', 'tip_airfoil': None, 'span': 0, 'root_chord': 0, 'tip_chord': 0, 'sweep': 0, 'dihedral': 0, 'twist': 0, 'twist_auto': False, 'x': 0, 'z': 0, 'structure': {'mode':
       '', 'wall': 0, 'rib_spacing': 0, 'rib_t': 0, 'rib_stations': None}, 'spars': [], 'ailerons': {'on': False, 'hinge': 0, 'start': 0, 'end': 0, 'gap': 0}, 'kink': {'on': False, 'y': 0, 'chord': 0, 'sweep': 0}, 'joiner': {'on':
       False, 'pos': 0, 'd': 0, 'len': 0}, 'elevons': {'on': False, 'hinge': 0, 'chord_mm': None, 'start': 0, 'end': 0, 'gap': 0}}, 'htail': {'on': False, 'airfoil': '', 'span': 0, 'root_chord': 0, 'tip_chord': 0, 'sweep': 0,
       'dihedral': 0, 'x': 0, 'z': 0, 'structure': {'mode': '', 'wall': 0, 'rib_spacing': 0, 'rib_t': 0, 'rib_stations': None}, 'spars': [], 'elevator': {'on': False, 'hinge': 0, 'gap': 0}}, 'vtail': {'on': False, 'airfoil': '',
       'height': 0, 'root_chord': 0, 'tip_chord': 0, 'sweep': 0, 'x': 0, 'z': 0, 'structure': {'mode': '', 'wall': 0, 'rib_spacing': 0, 'rib_t': 0, 'rib_stations': None}, 'rudder': {'on': False, 'hinge': 0, 'gap': 0}}, 'fuselage':
       {'on': False, 'length': 0, 'width': 0, 'height': 0, 'nose': 0, 'tail_w': 0, 'tail_h': 0, 'round': 0, 'wall': 0, 'firewall': {'on': False, 'pattern': '', 'shaft': 0}, 'hatch': {'on': False, 'x0': 0, 'len': 0}}, 'winglets':
       {'on': False, 'airfoil': '', 'height': 0, 'root_chord': 0, 'tip_chord': 0, 'sweep': 0, 'cant': 0, 'x_off': None, 'structure': {'mode': ''}}, 'pod': {'on': False, 'x': 0, 'length': 0, 'width': 0, 'height': 0, 'z': None,
       'round': 0, 'wall': 0}, 'motor': {'mount': '', 'prop_d': 0, 'len': 0, 'x_frac': 0, 'pattern': '', 'shaft': 0}, 'tailless': {'static_margin': 0, 'cl_design': 0}, 'print': {'bed': [], 'joint': '', 'clear': 0, 'tenon_len': 0,
       'pin_d': 0, 'material': '', 'fit_diagonal': False, 'cg_mark': False}, 'cuts': {'wing': [], 'htail': [], 'vtail': [], 'fuselage': [], 'pod': []}, 'mass': {'target_g': 0, 'battery_g': 0, 'battery_len': 0, 'motor_g': 0,
       'servo_g': 0, 'rx_esc_g': 0}}
REF["wing2"] = REF["wing3"] = REF["wing"]
_KEY, _TEXT = re.compile(r"\w{1,40}", re.A), re.compile(r"[A-Za-z0-9_:.#+\-]{0,48}")
_NO = object()
# el taller busca estos códigos en sus tablas (catalog.fuselages[kind]…): «constructor» saldría como si existiera y rompería el taller de quien abra el avión
_JS = frozenset("constructor prototype hasOwnProperty isPrototypeOf propertyIsEnumerable toString toLocaleString valueOf".split())


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _go(v, dep, left):
    """Sólo datos: números finitos, sí/no, null y códigos cortos. Un texto que no lo parece se quita (nadie cuela mensajes dentro del diseño)."""
    left[0] -= 1
    if left[0] < 0 or dep > 9:
        raise Bad("design")
    if v is None or isinstance(v, bool):
        return v
    if _num(v):
        if not math.isfinite(v) or abs(v) > 1e5:
            raise Bad("design")
        v = round(v, 4)
        return int(v) if v == int(v) else v
    if isinstance(v, str):
        return v if _TEXT.fullmatch(v) and v not in _JS and not v.startswith("__") else _NO
    if isinstance(v, list):
        if len(v) > 200:
            raise Bad("design")
        return [x for x in (_go(x, dep + 1, left) for x in v) if x is not _NO]
    if isinstance(v, dict):
        return {k: x for k, x in ((k, _go(x, dep + 1, left)) for k, x in v.items() if _KEY.fullmatch(k) and k not in ("__proto__", "constructor", "prototype")) if x is not _NO}
    raise Bad("design")


def _shape(o, ref):
    for k in list(o):
        v, r = o[k], ref.get(k) if ref else None
        if r is not None and not (_num(v) if _num(r) else isinstance(v, type(r))):
            del o[k]
            continue
        if _num(v):
            a, b = LIM.get(k) or TIGHT.get(k) or (-6000, 6000)
            o[k] = min(b, max(a, v))
        if isinstance(v, dict):
            _shape(v, r if isinstance(r, dict) else None)
        elif isinstance(v, list):
            o[k] = [min(6000, max(-6000, x)) if _num(x) else x for x in v]
            for x in v:
                if isinstance(x, dict):
                    _shape(x, None)


def clean_design(o):
    """→ (diseño limpio y sin nombre, de cuál sale o None). Lanza Bad('design')."""
    if not isinstance(o, dict) or not isinstance(o.get("wing"), dict):
        raise Bad("design")
    d = _go({k: v for k, v in o.items() if k in TOP and k != "name"}, 0, [6000])
    _shape(d, REF)
    if not (_num(d["wing"].get("span")) and _num(d["wing"].get("root_chord"))):
        raise Bad("design")
    for k in ("wing2", "wing3"):
        if k in d and not (isinstance(d[k], dict) and _num(d[k].get("span")) and _num(d[k].get("root_chord"))):
            del d[k]
    for k in ("wing", "wing2", "wing3", "htail", "vtail"):
        w = d.get(k)
        if isinstance(w, dict) and w.get("spars"):
            w["spars"] = [s for s in w["spars"] if isinstance(s, dict) and _num(s.get("pos")) and _num(s.get("d"))][:8] if isinstance(w["spars"], list) else []
    if isinstance(d.get("cuts"), dict):
        d["cuts"] = {k: [x for x in v if _num(x)][:40] if isinstance(v, list) else [] for k, v in d["cuts"].items()}
    if isinstance(d.get("print"), dict) and "bed" in d["print"]:
        b = d["print"]["bed"]
        d["print"]["bed"] = [min(1000, max(50, x)) for x in b] if len(b) == 3 and all(_num(x) for x in b) else [220, 220, 250]
    a, src = d.get("assist"), None
    if isinstance(a, dict):
        src = a.pop("origin", None)
    elif "assist" in d:
        del d["assist"]
    return d, src if isinstance(src, str) and ID.fullmatch(src) else None


def _dump(o):
    return json.dumps(o, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


# ================================================================================================ disco y memoria
class _Mem:
    """dir: carpeta cargada (None: todavía no). items: {id: ficha}, con el diseño como texto JSON en «raw» (un dict ocuparía cinco veces más).
    counts: {id: [aperturas, me gusta, {motivo: n}]}. day: {d, salt, pub: {huella: [cuándo]}, all, hid, did: {open|like|report: {id: {huellas}}}, rep: {huella: n}}."""

    def __init__(self):
        self.dir, self.items, self.counts, self.day, self.late, self.dirty, self.timer = None, {}, {}, None, set(), set(), None
        self.pages, self.soft, self.cleared = OrderedDict(), False, 0.0


_M = _Mem()


def _dir():
    return os.path.join(community.DATA, "shared")               # (feedback_dir() puede cambiarla al arrancar)


def _file(i):
    return os.path.join(_dir(), "p", i + ".json")


def _write(f, text):
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f + ".tmp", "w", encoding="utf-8") as h:
            h.write(text)
            h.flush()
            os.fsync(h.fileno())
        os.replace(f + ".tmp", f)
    except OSError:
        try:
            os.remove(f + ".tmp")
        except OSError:
            pass
        raise


def _remove(f):
    try:
        os.remove(f)
    except FileNotFoundError:
        pass


def _read(f):
    """Un JSON propio, o None si no está o está estropeado (nunca impide arrancar)."""
    try:
        if os.path.getsize(f) > 8_000_000:
            raise ValueError("demasiado grande")
        with open(f, encoding="utf-8") as h:
            o = json.load(h)
        return o if isinstance(o, dict) else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as e:
        print("AVISO: comunidad: archivo que no se puede leer:", os.path.basename(f), type(e).__name__, flush=True)
        return None


def _fields(r):
    return {k: v for k, v in r.items() if k != "raw"}


def _save(r):
    _write(_file(r["id"]), _dump(_fields(r))[:-1] + ',"design":' + r["raw"] + "}")


def _save_soon(r):
    """Para lo que no puede esperar a que haya sitio (ocultar): vale desde ya y, si el disco falla, se vuelve a intentar."""
    try:
        _save(r)
        _M.late.discard(r["id"])
    except OSError as e:
        print("AVISO: comunidad: no se pudo guardar un cambio:", type(e).__name__, flush=True)
        _M.late.add(r["id"])
        _touch("late")


def _rec(o, name):
    """Una ficha leída del disco, o None."""
    try:
        t = {"id": str, "name": str, "nick": str, "state": str, "method": str, "type": str, "key": str, "sum": str, "status": str, "design": dict}
        if any(not isinstance(o.get(k), x) for k, x in t.items()) or o["id"] != name or not ID.fullmatch(name) or o["status"] not in STATUS or not _num(o.get("t")) or not _num(o.get("span")):
            return None
        if re.search(r"[<>&'`\\]", _dump({k: v for k, v in o["design"].items() if k != "name"})):
            return None                                         # un diseño que no salió de clean_design(): la silueta se dibuja con lo que lleva dentro
        src, gone = o.get("from"), o.get("gone")
        return {"v": 1, "id": name, "t": int(o["t"]), "name": o["name"][:40], "nick": o["nick"][:20], "lang": "es" if o.get("lang") == "es" else "en", "state": o["state"] if o["state"] in STATES else "idea",
                "method": o["method"][:20], "type": o["type"][:20], "span": o["span"], "from": src if isinstance(src, str) and ID.fullmatch(src) else None, "status": o["status"],
                "why": o.get("why") if o.get("why") in ("reports", "owner") else None, "safe": o.get("safe") is True, "gone": int(gone) if _num(gone) else None,
                "key": o["key"], "sum": o["sum"], "raw": _dump(o["design"])}
    except (ValueError, TypeError, OverflowError, AttributeError):
        return None


def _load():
    """Con la primera petición, no al arrancar: Railway duerme el servidor y despertar tiene que seguir siendo rápido. Si no se puede ni mirar la carpeta, Bad('disk')."""
    d, items = _dir(), {}
    if _M.dir == d:
        return
    try:
        names = os.listdir(os.path.join(d, "p"))
    except FileNotFoundError:
        names = []
    except OSError:
        raise Bad("disk") from None
    for n in names:
        f = os.path.join(d, "p", n)
        if n.endswith(".tmp"):                                  # se cortó a mitad de escribir: lo anterior sigue entero
            try:
                os.remove(f)
            except OSError:
                pass
        elif n.endswith(".json"):
            o = _read(f)
            r = _rec(o, n[:-5]) if o else None
            if r:
                items[r["id"]] = r
            elif o is not None:
                print("AVISO: comunidad: se salta", n, flush=True)
    counts = {}
    for i, c in (_read(os.path.join(d, "counts.json")) or {}).items():
        if i in items and isinstance(c, list) and len(c) == 3 and _num(c[0]) and _num(c[1]) and isinstance(c[2], dict):
            counts[i] = [max(0, int(c[0])), max(0, int(c[1])), {w: max(0, int(c[2][w])) for w in WHYS if _num(c[2].get(w))}]
    _M.items, _M.counts, _M.day, _M.late, _M.dirty = items, counts, None, set(), set()
    _M.pages.clear()
    _M.dir = d
    for r in items.values():                                    # (por si el disco falló justo al ocultarlo)
        if r["status"] == "live" and not r["safe"] and _enough(r["id"]):
            _hide(r)
    _purge()


def _today():
    """Las huellas de hoy. Al cambiar de día, las de ayer se borran, también del disco."""
    d, f = datetime.fromtimestamp(clock(), stats.ZONE).strftime("%Y-%m-%d"), os.path.join(_dir(), "day.json")
    if _M.day is None and stats.key():
        o = _read(f)
        try:
            if o and o["d"] == d and isinstance(o["salt"], str):
                _M.day = {"d": d, "salt": o["salt"], "all": int(o["all"]), "hid": int(o.get("hid", 0)), "pub": {str(h): [float(t) for t in L] for h, L in o["pub"].items()}, "rep": {str(h): int(n) for h, n in o["rep"].items()},
                          "did": {k: {str(i): {str(h) for h in L} for i, L in o["did"][k].items()} for k in ("open", "like", "report")}}
        except (KeyError, TypeError, ValueError, AttributeError):
            _M.day = None
    if _M.day is None or _M.day["d"] != d:
        _M.day = {"d": d, "salt": os.urandom(16).hex(), "all": 0, "hid": 0, "pub": {}, "rep": {}, "did": {"open": {}, "like": {}, "report": {}}}
        try:
            _remove(f)
        except OSError:
            _touch("day")
    return _M.day


def _net(ip):
    """De quién es la conexión. En IPv6 una casa tiene de 256 a 65 536 redes /64 para ella sola: aquí cuenta la /48 (public.Visitors.ip ya la recorta a cuatro grupos)."""
    if ip.count(":") < 2:
        return ip
    if "." in ip:                                               # ::ffff:1.2.3.4
        return ip.rsplit(":", 1)[1]
    g = ip.lower().split(":")
    g = (g[:g.index("")] if "" in g else g) + ["0"] * 3         # «2001:db8::5» = 2001:db8:0…
    return ":".join(x.lstrip("0") or "0" for x in g[:3])


def _who(ip):
    return hashlib.sha256(f"{stats.key() or _mem}\0{_today()['salt']}\0{_net(ip)}".encode("utf-8", "replace")).hexdigest()[:12]


def _purge():
    """La papelera se vacía a los 30 días."""
    for r in [r for r in _M.items.values() if r["status"] == "deleted" and clock() - (r["gone"] or 0) > TRASH_DAYS * 86400]:
        try:
            _drop(r)
        except OSError:
            pass                                                # (otra vez será)


def _drop(r):
    """Borra de verdad: primero el archivo. Lanza OSError si no se puede."""
    _remove(_file(r["id"]))
    _M.items.pop(r["id"], None)
    _M.late.discard(r["id"])
    if _M.counts.pop(r["id"], None):
        _touch("counts")
    if _M.day:
        for m in _M.day["did"].values():
            if m.pop(r["id"], None):
                _touch("day")


def _touch(what):
    """Hay algo por escribir: se escribe junto, como mucho cada 10 s."""
    _M.dirty.add(what)
    if _M.timer is None:
        _M.timer = threading.Timer(EVERY, flush)
        _M.timer.daemon = True
        _M.timer.start()


def flush():
    """Escribe lo pendiente. Se llama sola y al apagarse. Nunca lanza."""
    with _lock:
        if _M.timer:
            _M.timer.cancel()
            _M.timer = None
        if _M.dir != _dir():                                    # sin haber leído lo que hay no se escribe nada encima
            return
        todo, _M.dirty = _M.dirty, set()
        try:
            if "late" in todo:
                for i in list(_M.late):
                    if i in _M.items:
                        _save(_M.items[i])
                    _M.late.discard(i)
                todo.discard("late")
            if "counts" in todo:
                _write(os.path.join(_dir(), "counts.json"), _dump(_M.counts))
                todo.discard("counts")
            if "day" in todo:
                if stats.key() and _M.day:                      # (sin clave no hay con qué proteger las huellas: no llegan al disco)
                    t = _today()
                    _write(os.path.join(_dir(), "day.json"), _dump({**t, "did": {k: {i: sorted(s) for i, s in m.items()} for k, m in t["did"].items()}}))
                todo.discard("day")
        except Exception as e:  # noqa: BLE001
            print("AVISO: comunidad: no se pudo guardar:", type(e).__name__, flush=True)
            _M.dirty |= todo                                    # se reintenta con el próximo cambio, con tidy() o al apagarse


def tidy():
    """Cada 5 minutos: borra las huellas de ayer, vacía la papelera vieja y reintenta lo que no se pudo escribir. Nunca lanza."""
    try:
        with _lock:
            if _M.day is not None or os.path.exists(os.path.join(_dir(), "day.json")):
                _today()
            if _M.dir == _dir():
                _purge()
                if _M.dirty:
                    flush()
    except Exception as e:  # noqa: BLE001
        print("AVISO: comunidad:", type(e).__name__, flush=True)


# ================================================================================================ lo que se puede hacer (todo dentro del cerrojo)
def _reports(i):
    return sum((_M.counts.get(i) or [0, 0, {}])[2].values())


def _enough(i):
    """¿Seguro que lo reportaron varias personas distintas? De un día para otro no se sabe quién es quién: cuentan las de hoy, o casi las de hoy si ya venía de lejos."""
    n = len(_today()["did"]["report"].get(i, ()))
    return n >= REPORTS or n == REPORTS - 1 and _reports(i) >= 2 * REPORTS


def _hide(r):
    """Lo ocultan los avisos, con un tope al día. Lo que pasa del tope sigue a la vista y en «Por revisar»."""
    day = _today()
    if day["hid"] >= max(HIDE_DAY, sum(x["status"] == "live" for x in _M.items.values()) // 4):
        return
    day["hid"] += 1
    _touch("day")
    r.update(status="hidden", why="reports")
    _save_soon(r)
    _changed()


def _changed():
    _M.pages.clear()
    _M.soft, _M.cleared = False, time.monotonic()


def _item(r, extra=None):
    """Una ficha tal como la ve cualquiera, en JSON. extra: lo que sólo ve la moderación."""
    c, src = _M.counts.get(r["id"]) or [0, 0, {}], _M.items.get(r["from"]) if r["from"] else None
    o = {"id": r["id"], "name": r["name"], "nick": r["nick"], "state": r["state"], "method": r["method"], "type": r["type"], "span": r["span"],
         "at": datetime.fromtimestamp(r["t"], stats.ZONE).strftime("%Y-%m-%d"), "opens": c[0], "likes": c[1],
         "from": {"id": src["id"], "name": src["name"]} if src and src["status"] == "live" else None, **(extra or {})}
    return _dump(o)[:-1] + ',"design":' + r["raw"] + "}"


def _live(i):
    _load()
    r = _M.items.get(i)
    if not r or r["status"] != "live":
        raise Bad("gone")
    return r


def _pack(text):
    b = text.encode()
    return '"' + hashlib.sha256(b).hexdigest()[:20] + '"', gzip.compress(b, 6, mtime=0)


def listing(sort="new", method="", state="", page=0):
    """→ (ETag, página comprimida)."""
    k = ("top" if sort == "top" else "new", method if method in stats.WITH["method"] else "", state if state in STATES else "", page)
    with _lock:
        _load()
        if _M.soft and time.monotonic() - _M.cleared > 60:
            _changed()
        if k in _M.pages:
            _M.pages.move_to_end(k)
            return _M.pages[k]
        L = [r for r in _M.items.values() if r["status"] == "live" and (not k[1] or r["method"] == k[1]) and (not k[2] or r["state"] == k[2])]
        L.sort(key=lambda r: (*(_M.counts.get(r["id"]) or (0, 0))[:2], r["t"], r["id"]) if k[0] == "top" else (r["t"], r["id"]), reverse=True)
        cut = L[page * PAGE:(page + 1) * PAGE]
        out = _pack('{"items":[' + ",".join(_item(r) for r in cut) + f'],"page":{page},"more":{"true" if len(L) > (page + 1) * PAGE else "false"},"total":{len(L)}}}')
        if cut or not page:
            _M.pages[k] = out
            while len(_M.pages) > PAGES:
                _M.pages.popitem(last=False)
        return out


def one(i):
    with _lock:
        return _pack(_item(_live(i)))


def publish(o, ip, lang="en"):
    """→ JSON de la respuesta. Lanza Bad."""
    if not isinstance(o, dict):
        raise Bad("design")
    name, nick = _label(o.get("name"), "name", 3, 40, True), _label(o.get("nick"), "nick", 2, 20, False)
    if o.get("state") not in STATES:
        raise Bad("state")
    d, src = clean_design(o.get("design"))
    total = hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()
    raw = _dump({"version": d.pop("version", 1), "type": d.pop("type", "classic"), "name": name, **d})
    if len(raw.encode()) > MAX_DESIGN:
        raise Bad("design")
    m, t = (d.get("build") or {}).get("method") if isinstance(d.get("build"), dict) else None, (d.get("assist") or {}).get("type")
    key, now = secrets.token_urlsafe(18), clock()
    r = {"v": 1, "id": "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz234567") for _ in range(10)), "t": int(now), "name": name, "nick": nick, "lang": "es" if lang == "es" else "en",
         "state": o["state"], "method": m if isinstance(m, str) and m in stats.WITH["method"] else "print3d", "type": t if isinstance(t, str) and t in stats.TYPES else "", "span": d["wing"]["span"],
         "from": src, "status": "waiting" if approve() else "live", "why": None, "safe": False, "gone": None, "key": hashlib.sha256(key.encode()).hexdigest(), "sum": total, "raw": raw}
    with _lock:
        _load()
        if not o.get("site"):                                   # (un robot rellena el campo trampa: cree que publicó y no se guarda nada)
            same = [x for x in _M.items.values() if x["sum"] == total]
            if any(x["name"].lower() == name.lower() and x["nick"].lower() == nick.lower() for x in same) or sum(x["status"] != "deleted" for x in same) >= 5:
                raise Bad("twin")                               # (también si la moderación lo ocultó o lo borró: no vuelve a entrar tal cual)
            day, h = _today(), _who(ip)
            mine = day["pub"].get(h, [])
            if len(mine) >= PER_DAY or day["all"] >= ALL_DAY:
                end = datetime.fromtimestamp(now, stats.ZONE).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                raise Bad("rate" if len(mine) >= PER_DAY else "today", retry=max(1, math.ceil(end.timestamp() - now)))
            last = [x for x in mine if now - x < 3600]
            if len(last) >= PER_HOUR:
                raise Bad("rate", retry=max(1, math.ceil(3600 - (now - min(last)))))
            if r["from"] not in _M.items:
                r["from"] = None
            try:
                if len(_M.items) >= MAX:                        # lleno: primero se vacía la papelera, lo más viejo antes. Los aviones de la gente nunca se borran solos
                    for x in sorted((x for x in _M.items.values() if x["status"] == "deleted"), key=lambda x: x["gone"] or 0)[:len(_M.items) - MAX + 1]:
                        _drop(x)
                if len(_M.items) >= MAX:
                    raise Bad("full")
                _save(r)
            except OSError as e:
                print("AVISO: comunidad: no se pudo publicar:", type(e).__name__, flush=True)
                raise Bad("full") from None
            _M.items[r["id"]] = r
            day["pub"][h] = [*mine, round(now)]
            day["all"] += 1
            _touch("day")
            _changed()
        return _dump({"id": r["id"], "key": key, "status": r["status"]})[:-1] + ',"item":' + _item(r) + "}"


def _once(what, i, ip):
    """¿Es la primera vez hoy que esta persona hace esto con este avión?"""
    day, h = _today(), _who(ip)
    s = day["did"][what].setdefault(i, set())
    if h in s or sum(len(x) for x in day["did"][what].values()) >= MAX_DID[what]:
        return False
    s.add(h)
    _touch("day")
    return True


def bump(i, what, ip, why=None):
    """Una apertura, un me gusta o un aviso."""
    if what == "report" and why not in WHYS:
        raise Bad("state")
    with _lock:
        r = _live(i)
        if what == "report" and _today()["rep"].get(_who(ip), 0) >= REPORTS_DAY or not _once(what, i, ip):
            return
        c = _M.counts.setdefault(i, [0, 0, {}])
        if what == "report":
            c[2][why] = c[2].get(why, 0) + 1
            rep = _today()["rep"]
            rep[_who(ip)] = rep.get(_who(ip), 0) + 1
            if not r["safe"] and _enough(i):
                _hide(r)
        else:
            c[what == "like"] += 1
            _M.soft = True                                      # la lista se rehace por esto una vez por minuto, no a cada clic
        _touch("counts")


def _own(i, key):
    _load()
    r = _M.items.get(i)
    if not r:
        raise Bad("gone")
    if not isinstance(key, str) or not hmac.compare_digest(hashlib.sha256(key.encode("utf-8", "replace")).hexdigest(), r["key"]):
        raise Bad("key")
    return r


def set_state(i, key, state):
    with _lock:
        r = _own(i, key)
        if r["status"] == "deleted":
            raise Bad("gone")
        if state not in STATES:
            raise Bad("state")
        try:
            _save({**r, "state": state})
        except OSError:
            raise Bad("disk") from None
        r["state"] = state
        _changed()
        return '{"item":' + _item(r) + "}"


def delete(i, key):
    """Lo borra su autor: de verdad y ahora, aunque esté en la papelera de la moderación."""
    with _lock:
        r = _own(i, key)
        try:
            _drop(r)
        except OSError:
            raise Bad("disk") from None
        _changed()


def mine(items):
    """Los publicados desde un navegador: cómo están, también los ocultos (con su llave)."""
    out = []
    with _lock:
        _load()
        for x in (items if isinstance(items, list) else [])[:20]:
            i = x.get("id") if isinstance(x, dict) else None
            if not isinstance(i, str) or not ID.fullmatch(i):
                continue
            try:
                r = _own(i, x.get("key"))
            except Bad:
                r = None
            if not r or r["status"] == "deleted":
                out.append(_dump({"id": i, "status": "gone"}))
                continue
            c = _M.counts.get(i) or [0, 0, {}]
            out.append(_dump({"id": i, "status": r["status"], "state": r["state"], "opens": c[0], "likes": c[1]})[:-1] + ',"item":' + _item(r) + "}")
    return '{"items":[' + ",".join(out) + "]}"


SHOW = {"review": lambda r: r["status"] == "waiting" or r["status"] == "hidden" and r["why"] == "reports" or r["status"] == "live" and _reports(r["id"]) > 0,
        "live": lambda r: r["status"] == "live", "hidden": lambda r: r["status"] == "hidden", "trash": lambda r: r["status"] == "deleted"}


def admin(show="", page=0):
    """El panel. Sin «show», todos."""
    with _lock:
        _load()
        _purge()
        allr = sorted(_M.items.values(), key=lambda r: (_reports(r["id"]) if show == "review" else 0, r["gone"] or 0 if show == "trash" else 0, r["t"], r["id"]), reverse=True)
        L = [r for r in allr if SHOW[show](r)] if show in SHOW else allr
        cut = L[page * PAGE:(page + 1) * PAGE] if show in SHOW else L
        head = {"live": sum(SHOW["live"](r) for r in allr), "used": sum(r["status"] != "deleted" for r in allr), "max": MAX, "approve": approve(), "counts": {k: sum(1 for r in allr if f(r)) for k, f in SHOW.items()},
                "page": page, "more": show in SHOW and len(L) > (page + 1) * PAGE}
        return _dump(head)[:-1] + ',"items":[' + ",".join(_item(r, {"status": r["status"], "why": r["why"], "safe": r["safe"], "reports": (_M.counts.get(r["id"]) or [0, 0, {}])[2]}) for r in cut) + "]}"


def moderate(i, do):
    with _lock:
        _load()
        r = _M.items.get(i) if isinstance(i, str) else None
        if not r:
            raise Bad("gone")
        if do == "hide" and r["status"] != "deleted":
            r.update(status="hidden", why="owner")
        elif do == "delete":
            r.update(status="deleted", gone=r["gone"] or int(clock()))
        elif do == "restore":                                   # también aprueba los que esperan y da por buenos los que tienen avisos
            r.update(status="live", why=None, safe=True, gone=None)
            if i in _M.counts:
                _M.counts[i][2] = {}
                _touch("counts")
        else:
            raise Bad("state")
        _save_soon(r)
        _changed()
        return _dump({"id": i, "status": r["status"]})


# ================================================================================================ rutas
ADMIN_CSP = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
ADMIN = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer"><title>Comunidad · Moderar</title>
<style>:root{color-scheme:light;--bg:#f4f5f7;--card:#fff;--ink:#191919;--ink2:#5f5f5f;--line:#e2e4e8;--bar:#1f6fc7;--track:#eef1f5;--red:#b3261e}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#101010;--card:#191919;--ink:#efefef;--ink2:#a6a6a6;--line:#333;--bar:#5aa9ff;--track:#262626;--red:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,sans-serif}main{max-width:1040px;margin:0 auto;padding:20px 16px 48px}h1{font-size:24px;margin:0}p{margin:4px 0 12px}.sub{color:var(--ink2);font-size:14px}a{color:var(--bar)}
#tabs{display:flex;flex-wrap:wrap;gap:4px;background:var(--track);border-radius:10px;padding:4px;margin:12px 0}button,.b{font:600 15px/1.2 system-ui,sans-serif;min-height:44px;padding:0 14px;border:1px solid var(--line);border-radius:9px;background:var(--card);color:var(--ink);cursor:pointer;display:inline-flex;align-items:center;text-decoration:none}
#tabs button{flex:1 1 auto;justify-content:center;border:0;background:none}#tabs [aria-pressed=true]{background:var(--card);box-shadow:0 1px 3px #0003}button:disabled{opacity:.5}button:focus-visible,a:focus-visible{outline:2px solid var(--bar);outline-offset:2px}.red{color:var(--red)}
.it{display:grid;grid-template-columns:130px 1fr;gap:4px 14px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-bottom:10px}.pic{grid-row:1/3;height:110px;display:grid;place-items:center;background:var(--track);border-radius:10px;font-size:34px;overflow:hidden}.pic svg{width:100%;height:110px;padding:6px}
.it b{font-size:17px;overflow-wrap:anywhere}.it .sub{display:block}.why{color:var(--red);font-weight:600;font-size:14px;display:block}.act{display:flex;flex-wrap:wrap;gap:6px;align-self:end}@media(max-width:560px){.it{grid-template-columns:92px 1fr}.pic{grid-row:auto}.act{grid-column:1/3}}</style></head>
<body><main><h1>Comunidad</h1><p class="sub"><a href="/stats">← Visitas</a> · <span id="n">Cargando…</span></p><div id="tabs"></div><p id="msg" role="status"></p><div id="list"></div><div id="more"></div></main><script type="module" src="@@BASE@@plane/shared_admin.js"></script></body></html>"""


def routes(app, P, Stop, read_body, lang_of, visitor, base, jump):
    """Se llama desde app/public.py antes de la ruta que recoge lo demás. visitor(rq) → (Visitor, ip); base() → «/s/<huella>/»; jump(rq, ruta, «#…») → 302 (public.jump)."""
    A, NO = P + "/shared", {"Cache-Control": "no-store"}

    @app.exception_handler(Bad)
    async def _bad(rq, e):
        r = e.response(lang_of(rq))
        if rq.method == "POST" and not getattr(rq.state, "read", False):
            r.headers["Connection"] = "close"                   # (como public._stop: no se queda leyendo un envío que ya rechazó)
        return r

    def gate(rq):
        if not on() or rq.headers.get("sec-fetch-site") == "cross-site":
            raise Stop(403 if on() else 404, "none")
        who, ip = visitor(rq)
        who.take("api", 120, 4)
        return ip

    async def body(rq, top=2000):
        raw = await read_body(rq, top)
        try:
            o = json.loads(raw.decode("utf-8"), parse_constant=_const, parse_int=_int)
        except (ValueError, RecursionError):
            raise Stop(400, "json", "not valid JSON") from None
        if not isinstance(o, dict):
            raise Stop(400, "json", "not an object")
        return o

    def pid(i):
        if not ID.fullmatch(i):
            raise Bad("gone")
        return i

    def page_no(rq):
        n = rq.query_params.get("page", "0")
        return int(n) if re.fullmatch("[0-9]{1,3}", n) else 0

    def packed(rq, etag, gz, h):
        h = {**h, "ETag": etag, "Vary": "Accept-Encoding", "Content-Type": "application/json"}
        if etag in rq.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=h)
        if "gzip" in rq.headers.get("accept-encoding", ""):
            return Response(gz, headers={**h, "Content-Encoding": "gzip"})
        return Response(gzip.decompress(gz), headers=h)

    def text(s, status=200):
        return Response(s, status, {**NO, "Content-Type": "application/json"})

    def boss(rq):
        """Misma clave y mismo freno que /stats."""
        if not on() or not stats.key():
            raise Stop(404, "none")
        if rq.headers.get("sec-fetch-site") == "cross-site":
            raise Stop(403, "none")
        v = visitor(rq)[0]
        v.take("key", 8, 0.1)
        if not stats.allowed(rq.headers.get("authorization")):
            return False
        v.b.pop("key", None)
        v.take("api", 120, 4)
        return True

    @app.get(A)
    async def shared_list(rq: Request):
        gate(rq)
        q = rq.query_params
        etag, gz = await asyncio.to_thread(listing, q.get("sort"), q.get("method"), q.get("state"), page_no(rq))
        return packed(rq, etag, gz, {"Cache-Control": "private, max-age=30"})

    @app.post(A)
    async def shared_publish(rq: Request):
        ip = gate(rq)
        return text(await asyncio.to_thread(publish, await body(rq, MAX_BODY), ip, lang_of(rq)), 201)

    @app.post(A + "/mine")
    async def shared_mine(rq: Request):
        gate(rq)
        return text(await asyncio.to_thread(mine, (await body(rq, 4000)).get("items")))

    @app.get(A + "/admin")
    async def shared_admin(rq: Request):
        if not boss(rq):
            return JSONResponse({"detail": "key"}, 401, NO)
        etag, gz = await asyncio.to_thread(lambda: _pack(admin(rq.query_params.get("show", ""), page_no(rq))))
        return packed(rq, etag, gz, NO)

    @app.post(A + "/admin")
    async def shared_moderate(rq: Request):
        if not boss(rq):
            return JSONResponse({"detail": "key"}, 401, NO)
        o = await body(rq)
        return text(await asyncio.to_thread(moderate, o.get("id"), o.get("do")))

    @app.get(A + "/{i}")
    async def shared_one(i: str, rq: Request):
        gate(rq)
        etag, gz = await asyncio.to_thread(one, pid(i))
        return packed(rq, etag, gz, {"Cache-Control": "private, max-age=30"})

    @app.post(A + "/{i}/{do}")
    async def shared_do(i: str, do: str, rq: Request):
        ip = gate(rq)
        if do not in ("open", "like", "report", "state", "delete"):
            raise Stop(404, "none")
        pid(i)
        o = await body(rq)
        if do == "state":
            return text(await asyncio.to_thread(set_state, i, o.get("key"), o.get("state")))
        if do == "delete":
            await asyncio.to_thread(delete, i, o.get("key"))
        else:
            await asyncio.to_thread(bump, i, do, ip, o.get("why"))
        return Response(status_code=204, headers=NO)

    @app.api_route("/p/{i}", methods=["GET", "HEAD"])
    async def shared_link(i: str, rq: Request):
        good = ID.fullmatch(i)
        if good and (rq.headers.get("host") or "").split(":")[0].lower().endswith(".up.railway.app"):
            return jump(rq, "/p/" + i)                          # (la mudanza: la misma dirección en la nueva)
        return jump(rq, "/workshop", "#a=" + i) if on() and good else jump(rq, "/")

    @app.api_route("/p/{i}/", methods=["GET", "HEAD"])
    async def shared_slash(i: str):
        return RedirectResponse("/p/" + i if ID.fullmatch(i) else "/", 308 if ID.fullmatch(i) else 302)

    @app.get("/stats/comunidad")
    async def shared_panel():
        if not on() or not stats.key():
            raise Stop(404, "none")
        return Response(ADMIN.replace("@@BASE@@", base()), headers={**NO, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": ADMIN_CSP, "X-Robots-Tag": "noindex"})


def _const(x):
    raise ValueError(x)


def _int(s):
    if len(s) > 12:
        raise ValueError("número fuera de rango")
    return int(s)

"""Idiomas para lo que sale del servidor como archivo (PDF, LEEME, SVG, DXF, ZIP y nombres de archivo).

El programa está escrito en español y sus datos internos siguen así; aquí se traduce al escribir el archivo, con el mismo diccionario
que usa la página (app/static/plane/data/i18n/en.json) y el mismo motor (app/static/plane/i18n.js, createEngine: si se cambia uno, se
cambia el otro; docs/avion/tests/test_i18n.py parity los compara).

- use(lang): `with i18n.use("en"):` pone el idioma para lo que se dibuje dentro (por hilo o tarea, no se mezcla entre peticiones).
- T(s): el texto en el idioma puesto. En español (lo de siempre) devuelve lo mismo, sin tocar nada.
- lines(txt): un texto de varias líneas (LEEME), línea a línea. zip_out(data): el ZIP con el LEEME y los nombres de archivo traducidos.
"""
import contextlib
import contextvars
import io
import json
import os
import re
import threading
import unicodedata
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "app", "static", "plane", "data", "i18n")
LANGS = ("es", "en")
_lang = contextvars.ContextVar("mech3d_lang", default="es")

L = r"[^\W\d_²³¹½¼¾]"                                                # una letra
_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_LET = re.compile(L)
_EDGE = re.compile(r"^((?:[^\w]|[_²³¹½¼¾ℹ])*)(.*?)((?:[^\w]|[_²³¹½¼¾])*)$", re.S)
_SMALL = re.compile(r"^\s?(mm|cm|m|dm²|g|kg|°|%|″|s|A|V|W|N)(?![^\W²³_])")
_SENT = re.compile(rf"((?:{L}|[\d)»”\"%°²])[.!?…]+[)»”]?)\s+(?=(?![\d\s])[\s\S])")
_SPLIT = [None] + [re.compile(p) for p in (r"(\s[·•|]\s)", r"(\s[—–]\s)", r"(;\s)", r"(\s→\s)", r"(:\s)", r"(\s[+/=≈≤≥<>]\s)", r"(\s?[()«»]\s?)", r"(,\s)", r"(\s?[/·]\s?)")]
_QTY = re.compile(r"\d+(?:[.,]\d+)*\s(?=[^\W\d_])")            # «3 cortes»
_ORN = re.compile(r'^(?:\d+\s×\s(?=[^\W\d_])|(?![«“"(¿¡+−±≈~<>=-])[^\w]|[_²³¹½¼¾ℹ]|[-−]\s)*')      # adornos de delante: emojis, viñetas, flechas
_HOLE = re.compile(r"\{#?\}")
_FILL = re.compile(r"\{(\d*)(?:\|([^|{}]*)\|([^|{}]*))?\}")


def _squeeze(s):
    return re.sub(r"\s+", " ", s).strip()


def _fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if not 0x300 <= ord(c) <= 0x36F).lower()


def _words(s):
    return re.findall(r"[a-z]+", _fold(s))


def _one(m, after):
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", m):
        return m.translate({44: 46, 46: 44})
    if re.fullmatch(r"[1-9]\d{1,2}(\.\d{3})+", m) and not _SMALL.match(after):
        return m.replace(".", ",")
    if re.fullmatch(r"\d+,\d+", m) and not re.fullmatch(r"[1-9]\d{0,2},\d{3}", m):
        return m.replace(",", ".")
    return m


def _num(s):
    return _NUM.sub(lambda m: _one(m.group(), s[m.end():m.end() + 6]), s).replace("«", "“").replace("»", "”")


def _lead(s):
    return s.replace("¿", "").replace("¡", "").replace("«", "“").replace("»", "”")


def _low(s):
    """«Spar» → «spar», pero «U spar» y «CG» se quedan"""
    m = _LET.search(s)
    if m and m.group().isupper():
        z = s[m.end():m.end() + 1]
        if z.islower() or m.group() == "A" and z.isspace():
            return s[:m.start()] + m.group().lower() + s[m.end():]
    return s


def _up(s):
    m = re.match(rf"((?:[^\w]|_)*)({L})", s)
    return s if not m else m.group(1) + m.group(2).upper() + s[m.end():]


class Engine:
    """dic = {"texto con {} huecos": "text with {} or {1} {0|one|many}"}"""

    def __init__(self, dic):
        self.fuel = 0
        self.EX, self.LO, self.BYW, self.memo, self.cache, self.missed = {}, {}, {}, {}, {}, {}
        self.KNOWN = inval = {w for v in dic.values() for w in _words(v)}
        self.VES, freq, pats = set(), {}, []
        for k, v in dic.items():
            self.VES.update(w for w in _words(k) if len(w) > 1 and w not in inval)
            if not _HOLE.search(k):
                self.EX[k] = v
                a, b = _EDGE.match(k).groups(), _EDGE.match(v).groups()
                f = _fold(a[1])
                if len(f) > 1 and f not in self.LO:           # («a» → «to», pero el punto A sigue siendo A)
                    self.LO[f] = (b[1], a[1][:1].isupper(), a[0], a[2], b[0], b[2])
            else:
                lit, hole = _HOLE.split(k), [r"([\d.,]+)" if h == "{#}" else r"([\s\S]*?)" for h in _HOLE.findall(k)] + [""]
                W = list(dict.fromkeys(w for x in lit for w in _words(x)))
                m = _LET.search(lit[0])
                p = [lit, v, set(W), sum(len(_LET.findall(x)) for x in lit), None, W, bool(m and m.group().isupper()), hole, not lit[0].strip() and bool(re.match(L, v)), max(lit, key=len).lower()]
                p[3] += 0.5 * ("{#}" in k) + len("".join(lit)) / 1000
                pats.append(p)
                for w in W:
                    freq[w] = freq.get(w, 0) + 1
        for p in pats:
            self.BYW.setdefault(min(p[5], key=lambda w: freq[w]) if p[5] else "", []).append(p)
        self.lock = threading.RLock()

    @staticmethod
    def _re(p):
        if p[4] is None:
            p[4] = re.compile("".join(re.sub(r"(\\ )+", lambda _: r"\s+", re.escape(x)) + h for x, h in zip(p[0], p[7])), re.I)
        return p[4]

    @staticmethod
    def _fill(v, H):
        n = iter(range(99))

        def f(m):
            i = next(n) if m.group(1) == "" else int(m.group(1))
            h = H[i] if i < len(H) else ""
            return h if m.group(2) is None else (m.group(2) if h.strip() == "1" else m.group(3))
        return _FILL.sub(f, v)

    def _T(self, c, d):
        if not _LET.search(c):
            return _num(c), 0
        e = self.EX.get(c)
        if e is not None:
            return e, 0
        m = self.memo.get(c)
        if m is None or m[1] and m[2] > d:
            m = (*self._T1(c, d), d)
            if len(self.memo) > 20000:
                self.memo.clear()
            self.memo[c] = m
        return m[:2]

    def _T1(self, c, d):
        a1 = _ORN.match(c).group()
        if a1 and len(a1) < len(c) and d < 7:                   # «✂ Cortar», «- 4 × Servo de 9 g»
            r = self._T(c[len(a1):], d)
            if not r[1]:
                return _lead(a1) + r[0], 0
        a, body, z = _EDGE.match(c).groups()
        lo = self.LO.get(_fold(body))
        if lo:
            v, up, ka, kz, va, vz = lo
            if len(body) > 3 and body.isupper():
                v = v.upper()
            elif body[:1].isupper():
                v = _up(v)
            elif up:
                v = _low(v)
            # los paréntesis y demás adornos que ya estaban en el diccionario se cambian por los suyos; el resto se respeta
            a = _lead(a[:len(a) - len(ka)]) + va if a.endswith(ka) else _lead(a)
            return a + v + (vz + _lead(z[len(kz):]) if z.startswith(kz) else _lead(z)), 0
        if re.fullmatch(L + "{1,3}", body) and body.isupper() or re.fullmatch(r"(https?:)?//\S+", c):        # letras de puntos y siglas: AL, B, CG
            return _num(c), 0
        best = None
        W = list(dict.fromkeys(_words(c)))
        S = set(W)
        self.fuel -= 1                                          # (tope de intentos: un texto rarísimo no puede parar el servidor)
        if d < 7 and self.fuel > 0:
            dot = None
            for rx in (*_SPLIT[1:3], None, _SPLIT[3]):          # «A · B», «A — B», frases, «A; B»: cada trozo va por su cuenta
                r = self._parts(rx, c, d)
                if r and not r[1]:
                    return r
                if r and (dot is None or r[1] < dot[1]):
                    dot = r
            # el texto sin sus adornos de delante (- • ✂), y además sin su puntuación final
            z1 = c[len(c.rstrip(" .:;,…!?*")):]
            V = [(c[len(a1):], a1, "")]
            if z1 and len(c) > len(a1) + len(z1):
                V.insert(0, (c[len(a1):-len(z1)], a1, z1))
            if a1:                                              # («{} × tornillo M3»: la cantidad es parte del texto)
                V.append((c[:len(c) - len(z1)], "", z1))
            if body != c:
                V.append((body, a, z))
            low = c.lower()
            cand = sorted((p for w in [""] + W for p in self.BYW.get(w, ()) if p[2] <= S and p[9] in low), key=lambda p: -p[3])
            best = self._pats([p for p in cand if p[3] >= 6], V, d, best)
            if best and not best[1]:
                return best
            q = _QTY.match(c)
            if q:
                r = self._T(c[q.end():], d)
                if not r[1]:
                    return _num(q.group()) + r[0], 0
            if dot and (best is None or dot[1] < best[1]):
                best = dot
            for rx in _SPLIT:
                r = None if rx in _SPLIT[:4] else self._parts(rx, c, d)
                if r and (best is None or r[1] < best[1]):
                    best = r
                    if not r[1]:
                        return best
            best = self._pats([p for p in cand if p[3] < 6], V, d, best)      # «{} de {}», «el {}»: sólo si nada mejor vale
            if best and not best[1]:
                return best
        bad = 0
        for x in re.findall(L + "+", c):                       # (palabras que no están en ningún texto inglés: nuevas en español, o nombres)
            w = _fold(x)
            bad += w in self.VES or len(w) > 3 and w not in self.KNOWN and not x.isupper()
        bad = bad or int(bool(re.search(r"[áéíóúñ¿¡]", c, re.I)))
        if not bad or best is None or bad < best[1]:
            best = (_num(c), bad)
        return best

    def _pats(self, cand, V, d, best):
        tries = 0
        for p in cand:
            r = self._re(p)
            for x, a0, z0 in V:
                q = r.fullmatch(x)
                if q:
                    break
            else:
                continue
            if p[8] and re.search(r"[:;.]\s|\s[—·]\s", q.group(1)):      # «Canal 1: Alerón derecho» no es «derecho» de todo lo anterior
                continue
            miss, H = 0, []
            for h in q.groups():
                x = _squeeze(h)
                if not x:
                    H.append(h)
                    continue
                t, n = self._T(x, d + 1)
                miss += n
                H.append(h[:len(h) - len(h.lstrip())] + t + h[len(h.rstrip()):])
            t = self._fill(p[1], H)
            if p[6]:
                m = _LET.search(q.group())
                if m and m.group().islower():
                    t = _low(t)
            if p[8] and q.group()[:1].isupper():                # «Elevador derecho» → «Right elevator»
                t = _up(self._fill(p[1], [_low(H[0])] + H[1:]))
            t = _lead(a0) + t + _lead(z0)
            if best is None or miss < best[1]:
                best = (t, miss)
            tries += 1
            if not miss or tries > 12:
                break
        return best

    def _parts(self, rx, c, d):
        """trozos separados por `rx` (sin rx: frases), cada uno traducido por su cuenta"""
        P = rx.split(c) if rx else self._sentences(c)
        if len(P) < 3:
            return None
        t, miss = "", 0
        for i, x in enumerate(P):
            if i % 2 or not x:
                t += _lead(x or "")
                continue
            y, n = self._T(_squeeze(x), d + 1)
            t += (" " if x[0] == " " else "") + y + (" " if x[-1].isspace() else "")
            miss += n
        return t, miss

    @staticmethod
    def _sentences(c):
        out, i = [], 0
        for m in _SENT.finditer(c):
            if c[m.end()].islower():
                continue
            out += [c[i:m.end(1)], " "]
            i = m.end()
        return out + [c[i:]]

    def tr(self, s):
        r = self.cache.get(s)
        if r is not None:
            return r
        c = _squeeze(s)
        if not c:
            return s
        with self.lock:
            self.fuel = 400
            t, miss = self._T(c, 0)
            if miss and len(self.missed) < 5000:
                self.missed[_NUM.sub("#", c)] = (c, t)
            r = s[:len(s) - len(s.lstrip())] + t + s[len(s.rstrip()):]
            if len(self.cache) > 20000:
                self.cache.clear()
            self.cache[s] = r
        return r

    def check(self, s):
        c = _squeeze(s)
        with self.lock:
            self.fuel = 400
            return self._T(c, 0)[1] if c and _LET.search(c) else 0


_engines, _elock = {}, threading.Lock()


def engine(lang="en"):
    with _elock:
        if lang not in _engines:
            with open(os.path.join(DIR, lang + ".json"), encoding="utf-8") as f:
                _engines[lang] = Engine(json.load(f))
        return _engines[lang]


def clean(lang):
    """«en», «es» o, si no se pide ninguno, «es» (lo de siempre para quien llama a la API sin decir idioma)"""
    lang = str(lang or "").strip().lower()[:2]
    return lang if lang in LANGS else "es"


def lang():
    return _lang.get()


@contextlib.contextmanager
def use(lang_):
    k = _lang.set(clean(lang_))
    try:
        yield
    finally:
        _lang.reset(k)


def T(s):
    if _lang.get() == "es" or not s:
        return s
    return engine(_lang.get()).tr(str(s))


def lines(txt):
    if _lang.get() == "es":
        return txt
    return "\n".join(T(x) for x in txt.split("\n"))


def slug(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")


FILES = {"LEEME.txt": "README.txt", "diseno.json": "design.json"}
_PIECE = re.compile(r"^\s*- (\S+\.(?:stl|step)): (.+?) — ", re.M)


def zip_out(data):
    """ZIP de piezas, planos o PicaSim ya hecho en español → en el idioma puesto: LEEME.txt y nombres de archivo. Lo demás, byte a byte."""
    if _lang.get() == "es":
        return data
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as a, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as b:
        names = {n: FILES.get(n, n) for n in a.namelist()}
        txt = None
        if "LEEME.txt" in names:
            txt = a.read("LEEME.txt").decode("utf-8")
            for f, nm in _PIECE.findall(txt):                  # 03_Ala_derecha_1.stl → 03_Right_wing_1.stl
                m = re.match(r"(\d+_)", f)
                stem = (m.group(1) if m else "") + (slug(T(nm)) or "part")
                for n in list(names):
                    if n.rsplit(".", 1)[0] == f.rsplit(".", 1)[0]:
                        names[n] = stem + "." + n.rsplit(".", 1)[1]
            for n, w in names.items():
                if n.endswith((".stl", ".step")):
                    txt = txt.replace(n, "\x03" + w + "\x03")
        for n in a.namelist():
            w = names[n]
            m = re.fullmatch(r"plancha_(\d+)\.(svg|dxf)", n)
            if m:
                w = f"sheet_{m.group(1)}.{m.group(2)}"
            v = _readme(txt).encode("utf-8") if n == "LEEME.txt" else a.read(n)
            if n == "impresion.json":                              # el plan de impresión (aircraft_3mf): lleva el principio del LÉEME para cada laminador
                from mech3d import aircraft_3mf
                v = json.dumps(aircraft_3mf.translate(json.loads(v), T), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if n.startswith("UserSettings/") and n.endswith(".xml"):
                v = picasim_settings(v.decode("utf-8")).encode("utf-8")
            b.writestr(w, v)
    return out.getvalue()


def _readme(txt):
    bom = txt.startswith("\ufeff")
    out = []
    for ln in txt.lstrip("\ufeff").split("\n"):
        m = re.match(r"^(\s*- )\x03(.+?)\x03: (.*)$", ln, re.S)      # línea de pieza: el nombre de archivo ya está traducido
        out.append(m.group(1) + m.group(2) + ": " + T(m.group(3)) if m else T(ln.replace("\x03", "")))
    return ("\ufeff" if bom else "") + "\n".join(out)


def picasim_settings(xml):
    """título y descripción que enseña el menú de PicaSim"""
    if _lang.get() == "es":
        return xml
    from xml.sax.saxutils import escape, unescape
    return re.sub(r'\b(mTitle|mInfo)="([^"]*)"', lambda m: f'{m.group(1)}="{escape(T(unescape(m.group(2), {"&quot;": chr(34)})), {chr(34): "&quot;"})}"', xml)

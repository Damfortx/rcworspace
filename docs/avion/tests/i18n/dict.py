"""Diccionario español → inglés del taller de aviones (app/static/plane/data/i18n/en.json).
  python dict.py add archivo.txt     añade o cambia entradas: una por línea, «español|inglés» (inglés «=»: igual). Los huecos van como {} ({#}: sólo un número). «!» delante: el texto exacto, con su ° o su ″ del final.
  python dict.py missing [salida]    textos del programa que el diccionario todavía no sabe traducir, con lo más parecido que ya hay
  python dict.py unused              entradas que ya no salen en el programa (no estorban; se pueden borrar)
El español de cada entrada va sin adornos en los extremos (emojis, puntos, flechas): el motor los respeta solo."""
import difflib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import collect as C  # noqa: E402

FN = os.path.join(C.PLANE, "data", "i18n", "en.json")
MIR = [("derecho", "izquierdo"), ("derecha", "izquierda"), ("Derecho", "Izquierdo"), ("Derecha", "Izquierda"), ("DERECHA", "IZQUIERDA")]
MEN = [("right", "left"), ("Right", "Left"), ("RIGHT", "LEFT")]


def load():
    try:
        return json.load(open(FN, encoding="utf-8"))
    except FileNotFoundError:
        return {}


def save(d):
    """una entrada por línea, en orden alfabético: así dos equipos pueden cambiarlo sin pisarse"""
    os.makedirs(os.path.dirname(FN), exist_ok=True)
    ks = sorted(d, key=lambda k: (k.lower(), k))
    with open(FN, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(json.dumps(k, ensure_ascii=False) + ":" + json.dumps(d[k], ensure_ascii=False) for k in ks) + "\n}\n")


def swap(s, L):
    for a, b in L:
        s = re.sub(rf"\b{a}\b", "\x02" + b, s)
    return s.replace("\x02", "")


def norm_val(es, en):
    """el inglés pierde los mismos adornos que perdió el español"""
    en, k = en.strip(), C.key(es.replace("{}", C.H).replace("{#}", "\x02"))
    a, z = es.strip().split(k, 1) if k and es.count(k) == 1 else ("", "")
    if z and en.endswith(z):
        en = en[:len(en) - len(z)].rstrip()
    if a and en.startswith(a):
        en = en[len(a):].lstrip()
    return en


def add(d, es, en, mirror=True):
    en = en.replace("{#}", "{}")                                 # (en el inglés los huecos son siempre {}: con {#} salía escrito «Former {#}»)
    if es.startswith("!"):                                      # «!texto»: con sus adornos finales, cuando en inglés cambian de sitio (bisel 45° → 45° bevel)
        es = re.sub(r"\s+", " ", es[1:]).strip()
        if "¿" not in es:                                       # (la frase sin preguntar puede hacer falta aparte: «¿Se mueve?» / «Se mueve»)
            d.pop(C.key(es.replace("{}", C.H)), None)
        d[es] = en.strip()
        return
    k = C.key(es.replace("{}", C.H).replace("{#}", "\x02"))
    v = k if en == "=" else norm_val(es, en)
    if k.count("{}") and "{#}" not in k and max([int(x) + 1 for x in re.findall(r"\{(\d+)", v)] + [len(re.findall(r"\{\}", v))]) > k.count("{}"):
        raise SystemExit(f"huecos distintos: {k!r} → {v!r}")
    d[k] = v
    # cada frase de un texto largo, también por separado: si alguien cambia o añade una frase, las demás siguen valiendo
    a, b = re.split(r"(?<=[.!?…])\s+(?=[^a-záéíóúñ\d])", k), re.split(r"(?<=[.!?…”)])\s+(?=[^a-z\d])", v)
    if len(a) > 1 and len(a) == len(b) and all(x.count("{}") == y.count("{}") for x, y in zip(a, b)) and not re.search(r"\{\d", v):
        for x, y in zip(a, b):
            x = C.key(x.replace("{}", C.H))
            if len(x) > 8 and C.human(x) == "yes":
                d.setdefault(x, y.strip(" ."))
    # «{}: une las dos mitades» vale también sin su «{}: »
    if k.startswith("{}: ") and v.startswith("{}: ") and "{0" not in v and C.human(k[4:]) == "yes":
        d.setdefault(C.key(k[4:].replace("{}", C.H)), v[4:])
    # la otra mano: los nombres de pieza con «derecho» salen también con «izquierdo»
    if mirror and re.search(r"\b[Dd]erech[oa]\b", k) and re.search(r"\b[Rr]ight\b", v) and "izquierd" not in k.lower():
        d.setdefault(swap(k, MIR), swap(v, MEN))


def ignored():
    L = [x.strip() for x in open(os.path.join(HERE, "ignorar.txt"), encoding="utf-8") if x.strip() and not x.startswith("#")]
    r = re.compile("|".join(f"(?:{x})" for x in L))
    return lambda k: bool(r.fullmatch(k))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "missing"
    d = load()
    if cmd == "add":
        n = 0
        for fn in sys.argv[2:]:
            for ln in open(fn, encoding="utf-8"):
                ln = ln.rstrip("\n")
                if "|" in ln and not ln.startswith("#"):
                    es, en = ln.split("|", 1)
                    add(d, es, en)
                    n += 1
        save(d)
        print(n, "entradas;", len(d), "en total")
    elif cmd == "unused":
        R = C.collect()
        for k in d:
            if k not in R:
                print(k)
    else:
        sys.path.insert(0, C.ROOT)
        from mech3d import i18n
        E = i18n.engine("en")
        R, keys = C.collect(), list(d)
        out, ign = [], ignored()
        seen = set()

        def bad(k):                                             # (un hueco delante puede ser una frase entera, o nada)
            return E.check(k.replace("{}", "7")) and E.check(re.sub(r"^\{\} ?", "", k).replace("{}", "7"))
        for k, v in R.items():
            if v["maybe"] or ign(k):
                continue
            if not bad(k):
                continue
            f, l = next(iter(v["f"].items()))
            for x in re.split(r"(?<=[.!?…])\s+(?=[^a-záéíóúñ\d])", k):      # frase a frase: sólo lo que de verdad falta, una vez
                x = C.key(x.replace("{}", C.H))
                if x in seen or not x or not bad(x):
                    continue
                seen.add(x)
                near = difflib.get_close_matches(x, [y for y in keys if abs(len(y) - len(x)) < 0.3 * len(x) + 4], 1, 0.75)
                out.append((f, l, x, near[0] if near else "", d.get(near[0], "") if near else ""))
        out.sort()
        for f, l, k, a, b in out:
            print(f"{f}:{l}|{k}" + (f"\n     parecido: {a}\n     → {b}" if a else ""))
        print(len(out), "sin traducir de", sum(not v["maybe"] for v in R.values()))


if __name__ == "__main__":
    main()

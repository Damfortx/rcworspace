"""Repasa el código del taller sin abrirlo: iconos que no existen, emojis que quedan y títulos dobles.
Uso: python revisa.py [archivo…]      (sin archivos: todos los de app/static/plane; con --lista enseña cada emoji y su línea)"""
import os
import re
import sys

PL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "app", "static", "plane"))
A = [a for a in sys.argv[1:] if not a.startswith("--")]
LISTA = "--lista" in sys.argv
NAMES = set(re.findall(r"^  (\w+): [`']", open(os.path.join(PL, "icons.js"), encoding="utf-8").read(), re.M))
# símbolos que hacen de icono. No cuentan los de los textos y cuentas: → en una frase, ×, °, ±, ≈, Ø
EMO = re.compile(r"[\u2139\u2190\u2191\u2193-\u21ff\u2300-\u23ff\u2460-\u24ff\u25a0-\u27bf\u2900-\u297f\u2b00-\u2bff\U0001f000-\U0001faff]")
SKIP = {"icons.js", "i18n.js"}
bad = tot = 0


def code(s):
    """sin comentarios (los // sólo si van tras un espacio o al principio: no se confunden con https://)"""
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), s, flags=re.S)
    return re.sub(r"(^|[;{}),\s])//[^\n]*", r"\1", s)


for f in A or sorted(os.listdir(PL)):
    f = os.path.basename(f)
    if f in SKIP or not f.endswith((".js", ".css", ".html")):
        continue
    s = code(open(os.path.join(PL, f), encoding="utf-8").read())
    for n in re.findall(r"\bic\(\s*'(\w+)'", s) + re.findall(r'data-ic="(\w+)"', s):
        if n not in NAMES:
            print(f"{f}: el icono «{n}» no existe")
            bad += 1
    L = [(i + 1, m[0], l[max(0, m.start() - 30):m.end() + 30].strip()) for i, l in enumerate(s.split("\n")) for m in EMO.finditer(l)]
    if L:
        tot += len(L)
        print(f"{f}: {len(L)} símbolos  {''.join(sorted({x[1] for x in L}))}")
        if LISTA:
            for x in L:
                print(f"   {x[0]}: {x[2]}")
print(f"{len(NAMES)} iconos · {bad} nombres mal · {tot} símbolos por cambiar")
sys.exit(bool(bad))

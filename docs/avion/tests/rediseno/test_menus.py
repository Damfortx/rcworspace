"""El menú del botón derecho, antes y después: por cada clase de pieza, las mismas acciones.
Uso: python test_menus.py URL_ANTES URL_DESPUES [tipo…]      (no arranca servidores)
Toca el avión en una rejilla, junta lo que ofrece cada pieza y compara. Los nombres que se acortaron valen por el de antes («was» en ctxmenu.js)."""
import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from ui_cdp import Page  # noqa: E402

A, B = sys.argv[1:3]
TIPOS = sys.argv[3:] or ["trainer", "biplane", "twin", "fw_zagi", "amphibian", "twin_boom"]
JS = r"""const P = window.plane, c = document.querySelector('#view canvas'), r = c.getBoundingClientRect(), o = {};
for (const v of ['iso', 'top', 'side']) { P.view(v); await new Promise((k) => setTimeout(k, 1300));
  for (let y = r.top + 70; y < r.bottom - 8; y += 13) for (let x = r.left + 8; x < r.right - 8; x += 13) { const m = P.contextMenu(x, y); if (!m) continue; const k = m.element + (m.surface ? ':' + m.surface : ''); (o[k] ||= {}); for (const i of m.items) o[k][i.replace(' (desactivado)', '')] = 1; }
  P.contextMenu(-9, -9); }
return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Object.keys(v)]))"""
N = lambda s: re.sub(r"[^a-z0-9áéíóúñ%▸]+", " ", re.sub(r"\d+([.,]\d+)?", "#", s.lower())).strip()  # noqa: E731


def saca(url):
    p, out = Page(url.rstrip("/") + "/workshop#new=trainer", 1440, 860, lang="es", ui="full"), {}
    try:
        p.wait("document.documentElement.classList.contains('s-ready')", 60)
        for t in TIPOS:
            p.js(f"document.querySelectorAll('dialog[open]').forEach((d) => d.close()); window.plane.chooseType('{t}'); window.plane.step(0)")
            p.settle(1500)
            out[t] = p.js(JS)
    finally:
        p.close()
    return out


if __name__ == "__main__":
    src = open(os.path.join(HERE, "../../../../app/static/plane/ctxmenu.js"), encoding="utf-8").read()
    WAS = {}                                      # nombre de antes → de ahora
    for m in re.finditer(r"\bit\((?:'\w+'|[^,\n]+), '([^'\n]+)'(?:(?!\bit\()[^\n])*?was: '([^'\n]+)'", src):
        WAS.setdefault(N(m[2]), set()).add(N(m[1]))
    if os.environ.get("MENUS") and os.path.exists(os.environ["MENUS"]):
        a, b = json.load(open(os.environ["MENUS"]))
    else:
        a, b = saca(A), saca(B)
        if os.environ.get("MENUS"):
            json.dump([a, b], open(os.environ["MENUS"], "w"), ensure_ascii=False)
    mal, n = 0, 0
    # el nombre de la acción, sin su submenú, sin medidas ni aclaraciones entre paréntesis, y con «cuerpo» por «fuselaje»
    corto = lambda x: N(re.sub(r"\(.*?\)", "", x.split(" ▸ ")[-1] or x).replace("fuselaje", "cuerpo").replace(" aquí", ""))  # noqa: E731
    # las tarjetas de partes, con sus nombres cortos (parts.js)
    PARTES = {"Cabina de avioneta": "Avioneta", "Góndola y doble larguero": "Doble viga", "Góndola y tubo": "Cuerpo y un tubo", "Anfibio deportivo": "Anfibio", "Biplano antiguo": "Años 30", "Casco de hidroavión": "Hidroavión",
              "Avión de pasajeros": "De pasajeros", "Perfil plano": "Plano", "Motor en el morro": "Delante", "Empujador": "Detrás", "Motor en pilón": "En alto", "Turbinas en góndola": "Turbinas fuera", "Convencional": "Normal", "En V": "Cola en V",
              "Góndolas con motor": "Un motor en cada ala"}
    was = {corto(q): {corto(w)} for q, w in PARTES.items()}
    for q, w in WAS.items():
        was.setdefault(corto(q), set()).update(corto(x) for x in w)
    for t in TIPOS:
        falta = {}
        for k, L in a[t].items():
            new = {corto(x) for x in b[t].get(k, [])}
            for x in L:
                n += 1
                q = corto(x)
                if not ({q} | was.get(q, set())) & new:
                    mal += 1
                    falta.setdefault(re.sub(r"-?\d+([.,]\d+)?", "N", x), set()).add(k)
        for x, k in falta.items():
            print("FALTA", t, x, sorted(k), flush=True)
    print(n, "acciones de antes,", mal, "faltan")
    sys.exit(bool(mal))

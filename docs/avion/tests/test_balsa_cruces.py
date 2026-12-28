"""BALSA, configuraciones cruzadas: cada ala, altura, forma, cuerpo, cola, motor y tren de «Partes del avión», puesto de verdad en la página sobre 6 aviones distintos.
    PORT=8172 … -m app.public                                                       (otra ventana)
    .venv/bin/python docs/avion/tests/test_balsa_cruces.py cosecha http://127.0.0.1:8172/workshop?engine=server salida.json [tipo…]
        Chrome cambia cada parte y apunta el diseño que queda y lo que dice la página de la balsa. No calcula nada.
    docs/avion/tests/heavy.sh .venv/bin/python -B docs/avion/tests/test_balsa_cruces.py mira salida.json [--j 3] [--json resultado.json] [nombre…]
        Con cada uno: la página y Python dicen lo mismo; si sale, pasa el camino entero de test_balsa_todos.py; si no, el motivo va con palabras y una alternativa que sí sale."""
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.abspath(os.path.join(HERE, *[".."] * 3)), HERE]
SEIS = ("trainer", "sport", "warbird", "twin", "jet_edf", "parasol")
PARTES = ("layout", "pos", "struts", "form", "fuselage", "tail", "engines", "gear")


def cosecha(url, out, types):
    from ui_cdp import Page
    p = Page(url if "/workshop" in url else url.rstrip("/") + "/workshop", 1280, 800, ui="full")
    assert p.wait("window.plane && window.plane.balsa", 120), "la página no carga"
    p.settle(800)
    D = {}
    for t in types:
        raw = json.load(open(f"{HERE}/designs/{t}.json", encoding="utf-8"))["designs"]["def"]
        load = f"window.plane.load({json.dumps(dict(raw, build={'method': 'print3d'}))}); return 1"
        p.js(load)
        p.settle(900)
        L = p.js(f"return {json.dumps(PARTES)}.map((k) => [k, window.plane.parts.current(k), window.plane.parts.options(k)])")
        for part, cur, opts in L:
            for o in opts:
                if o["id"] == cur or o["why"]:
                    if o["why"]:
                        print("  no se ofrece:", t, part, o["id"], "·", o["why"], flush=True)
                    continue
                p.js(load)
                p.settle(500)
                if not p.js(f"return window.plane.parts.set({json.dumps(part)}, {json.dumps(o['id'])})"):
                    print("  no se deja:", t, part, o["id"], flush=True)
                    continue
                p.settle(500)
                r = p.js("const d = JSON.parse(JSON.stringify(window.plane.design())), s = window.plane.balsa.support(); return { d, s }")
                D[f"{t} · {part}={o['id']}"] = dict(r["d"], _pagina=r["s"])
        print(t, len(D), flush=True)
        json.dump(D, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    if p.errors:
        print("errores de la página:", p.errors[:5])
    p.p.kill()


def mira(fn, a):
    from concurrent.futures import ProcessPoolExecutor
    import test_balsa_todos as TT
    from mech3d import balsa
    arg = lambda k, v=None: a[a.index(k) + 1] if k in a else v
    D = json.load(open(fn, encoding="utf-8"))
    want = [k for k in D if any(q in k for q in a if not q.startswith("--") and "=" in q)] or list(D)
    todo, pag, got, n, t0 = [], {}, {}, 0, time.time()
    for k in want:
        d = dict(D[k])
        pag[k] = d.pop("_pagina")
        todo.append((k, dict(d, build={"method": "balsa"}, balsa=json.loads(arg("--b", "{}"))), "--rapido" in a))
    with ProcessPoolExecutor(int(arg("--j", "3"))) as ex:
        for k, sale, bad, st in ex.map(TT.cruzado, todo):
            s = pag[k]
            tam = sale == "no" and st["why"][0]["code"] in balsa.DATA["size_codes"]
            if s["ok"] != (sale == "si") and not (s["ok"] and tam):      # (lo que no aguanta por fuerza o tamaño lo sabe el cálculo, no la página)
                bad = bad + [f"la página dice {s} y el cálculo {sale} {st.get('why')}"]
            got[k] = {"sale": sale, "bad": bad, **st}
            n += bool(bad)
            print("MAL " if bad else "no  " if sale == "no" else "bien", k, [w["code"] + ": " + w["msg"] for w in st["why"]] if sale == "no" else {q: st.get(q) for q in ("piezas", "planchas", "peso", "meta", "plomo", "s_calculo")}, flush=True)
            for q in bad[:8]:
                print("     ✗", q[:300], flush=True)
            if "--json" in a:
                json.dump(got, open(arg("--json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    c = lambda f: sum(map(f, got.values()))
    print(f"{len(got)} aviones: salen {c(lambda q: q['sale'] == 'si')}, dicen que no {c(lambda q: q['sale'] == 'no')}, con fallos {n} ({time.time() - t0:.0f} s)")
    return n


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "cosecha":
        cosecha(a[1], a[2], a[3:] or SEIS)
    else:
        sys.exit(bool(mira(a[1], a[2:])))

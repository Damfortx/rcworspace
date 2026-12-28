"""Avanzado, antes y después del rediseño: ninguna opción se pierde y los diseños salen iguales.
Uso: python test_igual.py sacar URL salida.json [tipo…]      (contra cada servidor)
     python test_igual.py comparar antes.json despues.json   (0 = nada se perdió)
Abre cada paso (impresora 3D, foamboard y balsa; Avanzado y Simple) con todas sus secciones y apunta cada campo (con sus límites), cada elección, cada acción y el diseño y las piezas que da."""
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

TIPOS = ["trainer", "biplane", "twin", "fw_zagi", "amphibian", "twin_boom", "canard", "glider", "seaplane"]
MAT = ["print3d", "foamboard", "balsa"]
INV = r"""const o = new Set(), A = (e, k) => e.getAttribute(k);
for (const e of document.querySelectorAll('#step-body *,#right *')) {
  if (e.matches('.fld[data-p]')) { const n = e.querySelector('.num'); o.add('campo ' + A(e, 'data-p') + (n ? ` ${n.min}..${n.max}/${n.step}` : '')); }
  if (e.matches('input[type=checkbox][data-p]')) o.add('casilla ' + A(e, 'data-p'));
  if (e.matches('select')) o.add('lista ' + (A(e, 'data-p') || e.id || [...e.attributes].filter((a) => a.name.startsWith('data-')).map((a) => a.name)) + ' ' + [...e.options].map((x) => x.value).join(','));
  if (e.matches('.seg[data-p] button')) o.add('elegir ' + A(e.closest('.seg'), 'data-p') + '=' + A(e, 'data-v'));
  for (const a of e.attributes) if (/^data-(act|af|sp-|rb-|ctrl-|pfa|pft|fxa|fxm|struct-see|reset|ins)/.test(a.name)) o.add(a.name + (a.name === 'data-act' ? '=' + a.value + ' ' + (A(e, 'data-part') || A(e, 'data-k') || A(e, 'data-kind') || A(e, 'data-scheme') || A(e, 'data-pal') || '') : /ctrl-(add|type)|pft|fxm|af$/.test(a.name) ? '=' + a.value + (A(e, 'data-t') || '') : ''));
  if (e.matches('#balance-lab [name]')) o.add('equilibrio ' + (A(e, 'data-row') || '') + ' ' + e.name);
}
return [...o]"""
# Simple: cada acción, cada elección y cada lista del paso (el botón «parts» son ahora las ocho partes)
SIMPLE = r"""const o = new Set();
for (const e of document.querySelectorAll('#simple *')) { if (!e.closest('.s-tabs') && (e.dataset.s || e.dataset.bal || e.dataset.shop)) o.add(['s', 'bal', 'shop'].filter((k) => e.dataset[k]).map((k) => k + '=' + e.dataset[k]).join(' ') + (e.dataset.v ? ' ' + e.dataset.v : ''));
  if (e.matches('select')) o.add('lista ' + (e.id || JSON.stringify({ ...e.dataset })) + ' ' + [...e.options].map((x) => x.value).join(',')); if (e.matches('a[href*="amazon"]')) o.add('tienda ' + e.href); if (e.matches('.ptile,.pfw')) o.add('s=parts'); if (e.matches('[data-fz]')) o.add('fuerza'); }
return [...o]"""


def sacar(url, fn, tipos):
    from ui_cdp import Page
    out = {}
    p = Page(f"{url.rstrip('/')}/workshop", 1440, 860, lang="es", ui="full")
    try:
        p.wait("document.documentElement.classList.contains('s-ready')", 60)
        for t in tipos:
            p.js(f"window.plane.chooseType('{t}')")
            p.wait("window.plane.ready()", 60)
            p.settle(700)
            d = p.js("const d = window.plane.design(); return [d, window.plane.pieces().map((x) => [x.id, x.print_size, x.mass_g]), window.plane.stats()]")
            inv, D = {}, {}
            for m in MAT:
                p.js(f"window.plane.method('{m}')" if m != "balsa" else "await new Promise((r) => { window.plane.balsa.pick(r); setTimeout(r, 1500); })", raise_=False)
                p.settle(900)
                p.wait("!document.querySelector('#busy:not([hidden])')", 90)
                p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close())")
                if p.js("return window.plane.method()") != m:                # (este avión no se hace en ese material: tiene que pasar igual en los dos)
                    inv[m] = ["no se hace"]
                    continue
                n = p.js("return document.querySelectorAll('#steps [data-step]').length")
                for i in range(n):
                    p.js(f"window.plane.step({i}); document.querySelectorAll('#step-body details:not([open])').forEach((x) => {{ x.open = true; }})")
                    p.settle(300)
                    if m != "print3d":
                        p.wait("![...document.querySelectorAll('#step-body .spin')].some((e) => e.checkVisibility())", 45)
                    inv[f"{m} {i}"] = sorted(p.js(INV))
                D[m] = p.js("const d = window.plane.design(); return JSON.stringify(d)")
                p.js("document.querySelector('#ui-sw [data-ui=simple]').click()")
                p.settle(700)
                for k in (1, 2, 3):
                    p.js(f"document.querySelector('.s-tabs [data-v=\"{k}\"]').click(); document.querySelectorAll('#simple details').forEach((x) => {{ x.open = true; }})")
                    p.settle(400)
                    inv[f"{m} simple {k}"] = sorted(p.js(SIMPLE))
                p.js("document.querySelector('#ui-sw [data-ui=full]').click()")
                p.settle(700)
            p.js("window.plane.method('print3d')")
            p.settle(700)
            p.js("window.plane.step(0); [...document.querySelectorAll('#inspect-tabs button')].find((b) => b.textContent.trim() === 'Equilibrio').click()")
            p.settle(300)
            inv["equilibrio"] = sorted(x for x in p.js(INV) if x.startswith(("equilibrio", "data-reset")))
            d = [d, D]
            out[t] = {"inv": inv, "d": d, "h": hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()}
            print(t, sum(map(len, inv.values())), out[t]["h"][:10], flush=True)
        p.pump()
        print("errores:", p.errors[:4])
    finally:
        p.close()
        json.dump(out, open(fn, "w"), ensure_ascii=False)


def comparar(a, b):
    A, B, mal, n = json.load(open(a)), json.load(open(b)), 0, 0
    # se fueron del panel a propósito: «Elegir otro» y «Convertir…» están en el menú del avión (bar.js)
    MOVIDOS = {"data-act=gallery ", "data-act=type-fw ", "data-act=type-classic "}
    for t in A:
        for i, L in A[t]["inv"].items():
            n += len(L)
            falta = [x for x in L if x not in B.get(t, {}).get("inv", {}).get(i, []) and x not in MOVIDOS]
            if falta:
                mal += len(falta)
                print("FALTA", t, "paso", i, falta)
        for k in ("", *MAT):
            x, y = (A[t]["d"][0], B[t]["d"][0]) if not k else (A[t]["d"][1].get(k, "null"), B[t]["d"][1].get(k, "null"))
            x, y = (json.loads(json.dumps(v if not isinstance(v, str) else json.loads(v)).replace("Doble larguero", "Doble viga")) for v in (x, y))      # (el avión se llama ahora «Doble viga»)
            if x != y:
                mal += 1
                print("DISEÑO distinto", t, k)
    print(f"{n} opciones de antes, {mal} mal")
    return mal


if __name__ == "__main__":
    if sys.argv[1] == "sacar":
        sacar(sys.argv[2], sys.argv[3], sys.argv[4:] or TIPOS)
    else:
        sys.exit(bool(comparar(sys.argv[2], sys.argv[3])))

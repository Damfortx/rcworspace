"""USA cada opción (no sólo la lista): en Avanzado y en Simple, con cada material, toca cada campo, casilla, lista, botón y tarjeta de parte y apunta el diseño que da; después deshace.
Uso: python test_usar.py sacar URL salida.json [tipo…]      (contra cada servidor; no los arranca)
     python test_usar.py comparar antes.json despues.json   (0 = cada opción da el mismo diseño y deshacer vuelve al de antes)"""
import json
import os
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TIPOS = ["trainer", "biplane", "twin", "fw_zagi", "amphibian", "twin_boom"]
MAT = ["print3d", "foamboard", "balsa"]
LIB = r"""
window.__u = (() => {
  const P = () => window.plane, sl = (ms) => new Promise((r) => setTimeout(r, ms)), Q = (s, r = document) => [...r.querySelectorAll(s)];
  const NO = new Set(['tip', 'tn', 'key', 'ic', 'ins', 'lab', 'look', 'k', 'side', 'hold', 'c']);
  const st = (v) => Array.isArray(v) ? '[' + v.map(st).join() + ']' : v && typeof v === 'object' ? '{' + Object.keys(v).sort().map((k) => k + ':' + st(v[k])).join() + '}' : JSON.stringify(v);
  const h = (s) => { let a = 5381, b = 7; for (let i = 0; i < s.length; i++) { a = (Math.imul(a, 33) + s.charCodeAt(i)) | 0; b = (Math.imul(b, 31) + s.charCodeAt(i)) | 0; } return (a >>> 0).toString(36) + (b >>> 0).toString(36); };
  const des = () => { const d = P().design(); if (/^(Mi avión|Doble )/.test(d.name)) d.name = d.name.replace('Doble larguero', 'Doble viga'); return st(d); };
  const ready = async (t = 8000) => { const t0 = Date.now(); await sl(12); while (!P().ready() && Date.now() - t0 < t) await sl(15); };
  const ds = (e) => Object.entries(e.dataset).filter(([k]) => !NO.has(k) || (k === 'k' && !e.matches('input')) ).map(([k, v]) => k + '=' + v).sort().join('&');
  const FUERA = /pact=|^fz=|fa=(trace|fold|pdf|guide|svg|dxf|view)|bal=(sheets|see)|act=(part$|part&|gallery|build|build-again|export|cut-mode|show-real|show-preview|explode|sample|type-fw|type-classic|wtab)|^af=|^step=|shop|cm=|pp=|part=|s=(zip|pdf|guide|laser|trace|fold|servos|sheets|gallery|donate|topc|real|balzip|balpdf|balfold|full|parts|stage|next|again|shrink)|^how=|bal=(get|zip|pdf|fold|parts|guide|open|try)/;
  /* cada cosa que se puede tocar de verdad en esa caja */
  function lista(root) {
    const o = new Map(), put = (k, f) => { if (!o.has(k)) o.set(k, f); };
    for (const e of Q('input,select,button', root)) {
      if (e.disabled || !e.checkVisibility()) continue; const own = ds(e), fp = e.closest('[data-p]'), id = e.id && !/^fi\d+$/.test(e.id) ? '#' + e.id : '';
      const par = e.parentElement.closest('[data-id],[data-ctrl],[data-surf],[data-row],[data-surface],[data-spar]'), pre = par ? ds(par) + ' > ' : '';
      if (e.matches('.rng')) { if (id) put('rango ' + id, 'rng'); continue; }
      if (e.matches('input[type=number],.num')) { const p = fp ? fp.dataset.p : own ? own + (e.name ? '.' + e.name : '') : e.name || id; if (p) put('num ' + pre + p + (fp && own && !e.dataset.p ? '|' + own : ''), 'num'); }
      else if (e.matches('input[type=checkbox]')) { if (own || id || e.name) put('casilla ' + pre + (own || id || e.name), 'chk'); }
      else if (e.matches('input[type=color]')) put('color ' + (own || id), 'col');
      else if (e.matches('select')) { for (const x of e.options) if (x.value !== e.value && !x.disabled) put('lista ' + pre + (own || id || e.name) + ' = ' + x.value, 'sel'); }
      else if (e.matches('button')) { const seg = e.closest('.seg[data-p]'), k = (seg ? 'seg=' + seg.dataset.p + '&' : '') + own; if (k && !FUERA.test(own) && !e.closest('.s-tabs')) put('boton ' + pre + k, 'btn'); }
    }
    return o;
  }
  function busca(root, key) {
    const v = key.split(' = ')[1], k0 = key.split(' = ')[0];
    for (const e of Q('input,select,button', root)) {
      if (e.disabled || !e.checkVisibility()) continue; const own = ds(e), fp = e.closest('[data-p]'), id = e.id && !/^fi\d+$/.test(e.id) ? '#' + e.id : '';
      const par = e.parentElement.closest('[data-id],[data-ctrl],[data-surf],[data-row],[data-surface],[data-spar]'), pre = par ? ds(par) + ' > ' : ''; let k = '';
      if (e.matches('.rng')) k = id ? 'rango ' + id : ''; else if (e.matches('input[type=number],.num')) { const p = fp ? fp.dataset.p : own ? own + (e.name ? '.' + e.name : '') : e.name || id; k = 'num ' + pre + p + (fp && own && !e.dataset.p ? '|' + own : ''); }
      else if (e.matches('input[type=checkbox]')) k = 'casilla ' + pre + (own || id || e.name); else if (e.matches('input[type=color]')) k = 'color ' + (own || id);
      else if (e.matches('select')) k = 'lista ' + pre + (own || id || e.name); else { const seg = e.closest('.seg[data-p]'); k = 'boton ' + pre + (seg ? 'seg=' + seg.dataset.p + '&' : '') + own; }
      if (k === k0) return [e, v];
    }
    return [null];
  }
  async function usa(root, key) {
    let e, v; for (let i = 0; i < 12; i++) { [e, v] = busca(root(), key); if (e) break; await sl(i < 3 ? 60 : 250); Q('details:not([open])', root()).forEach((x) => { x.open = true; }); } if (!e) return 'no está';      // (al llegar las planchas se vuelve a pintar)
    const fire = (n) => e.dispatchEvent(new Event(n, { bubbles: true }));
    if (e.matches('input[type=number],.num,.rng')) { const a = +e.min, b = +e.max, s = +e.step || 1, x = +e.value, k = Math.max(1, Math.round((b - a) / s / 9)) * s, y = x + k <= b ? x + k : x - k; e.value = String(Math.round(y * 1e4) / 1e4); fire('input'); fire('change'); }
    else if (e.matches('input[type=checkbox]')) e.click(); else if (e.matches('input[type=color]')) { e.value = '#123456'; fire('input'); fire('change'); }
    else if (e.matches('select')) { e.value = v; fire('input'); fire('change'); } else e.click();
    await sl(25); await ready(); return '';
  }
  return { P, sl, Q, st, h, des, ready, lista, usa };
})();
"""
# una caja (paso, pestaña o pantalla de Simple): usa cada cosa. {clave: [diseño, deshacer bien, aviso]}
CAJA = r"""const U = window.__u, P = U.P(), abre = async () => { __ABRE__; await U.ready(); U.Q('details:not([open])', caja()).forEach((x) => { x.open = true; }); }, caja = () => document.querySelector('__CAJA__');
await abre(); { const d = P.design(); if (!(d.build || {}).method) { d.build = { ...(d.build || {}), method: P.method() }; P.load(d); await U.ready(); await abre(); } } const D0 = P.design(), base = U.des(), K = [...U.lista(caja()).keys()], out = {}, t0 = Date.now(), desde = __DESDE__; let i = desde;
for (; i < K.length && Date.now() - t0 < 25000; i++) { const k = K[i]; document.querySelectorAll('#toasts > *').forEach((x) => x.remove());
  const e = await U.usa(caja, k); if (/lff|lf=|s=how/.test(k)) { await U.sl(400); await U.ready(); } const d = U.des(); let u = null; if (d !== base) { P.undo(); await U.ready(); u = U.des() === base; }
  document.querySelectorAll('dialog[open]').forEach((x) => x.close()); out[k] = [e || U.h(d), u, d !== base];
  if (U.des() !== base || __SIEMPRE__) { P.load(D0); await U.ready(); } await abre(); }
document.querySelectorAll('#toasts > *').forEach((x) => x.remove());
return { out, i, n: K.length };"""


def sacar(url, fn, tipos):
    from ui_cdp import Page
    out = json.load(open(fn)) if os.path.exists(fn) else {}
    p = Page(f"{url.rstrip('/')}/workshop", 1440, 860, lang="es", ui="full")
    limpio = lambda: p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelector('#cm-ask')?.remove(); document.querySelectorAll('#toasts > *').forEach((x) => x.remove())")  # noqa: E731

    def caja(nombre, abre, sel, R, siempre="false"):
        i, n = 0, 1
        while i < n:
            r = p.js(CAJA.replace("__ABRE__", abre).replace("__CAJA__", sel).replace("__DESDE__", str(i)).replace("__SIEMPRE__", siempre))
            R.setdefault(nombre, {}).update(r["out"]); i, n = r["i"], r["n"]

    try:
        p.wait("document.documentElement.classList.contains('s-ready')", 60)
        p.js(LIB)
        for t in tipos:
            if t in out:
                continue
            t0, R = time.time(), {}
            p.js(f"window.plane.chooseType('{t}')"); p.wait("window.plane.ready()", 60); p.settle(700)
            base = p.js("return window.plane.design()")
            for m in MAT:
                p.js(f"window.plane.load({json.dumps(base)})"); p.settle(400)
                p.js(f"window.plane.method('{m}')" if m != "balsa" else "await new Promise((r) => { window.plane.balsa.pick(r); setTimeout(r, 1500); })", raise_=False)
                p.settle(900); p.wait("!document.querySelector('#busy:not([hidden])')", 90); limpio()
                if p.js("return window.plane.method()") != m:
                    R[m] = {"no se hace": ["", None, False]}
                    continue
                p.js("document.querySelector('#ui-sw [data-ui=full]').click()"); p.settle(400)
                for i in range(p.js("return document.querySelectorAll('#steps [data-step]').length")):
                    p.js(f"window.plane.step({i})"); p.settle(250)
                    tabs = p.js("return [...document.querySelectorAll('#step-body [data-act=wtab]')].map((b) => b.dataset.k)") or [""]
                    for k in tabs:
                        caja(f"{m} {i} {k}", f"if (P.step() !== {i}) P.step({i}); " + (f"const w = document.querySelector('#step-body [data-act=wtab][data-k=\"{k}\"]'); if (w && !w.classList.contains('on')) w.click()" if k else ""), "#step-body", R)
                if m == "print3d":
                    # la columna de datos: peso previsto y equilibrio
                    p.js("window.plane.step(0)")
                    for n, e in (("datos", "Datos"), ("equilibrio", "Equilibrio")):
                        caja(n, f"const b = [...document.querySelectorAll('#inspect-tabs button')].find((x) => x.textContent.trim() === '{e}'); if (b && !b.classList.contains('on')) b.click()", "#right", R)
                    # las partes, tarjeta a tarjeta
                    r = p.js(r"""const U = window.__u, P = U.P(), out = {}, D0 = P.design(), base = U.des();
                      for (const part of ['layout', 'pos', 'struts', 'form', 'fuselage', 'tail', 'engines', 'cowl', 'gear', 'canopy']) { let L = []; try { L = P.parts.options(part); } catch { /* ala volante */ }
                        for (const o of L) { P.parts.set(part, o.id); await U.sl(20); await U.ready(); const d = U.des(); let u = null; if (d !== base) { P.undo(); await U.ready(); u = U.des() === base; } out[part + '=' + o.id] = [U.h(d), u, d !== base]; if (U.des() !== base) { P.load(D0); await U.ready(); } } }
                      return out""") if t != "fw_zagi" else {}
                    R["partes"] = r; limpio()
                p.js("document.querySelector('#ui-sw [data-ui=simple]').click()"); p.settle(600)
                for k in (1, 2, 3):
                    caja(f"{m} simple {k}", f"const w = document.querySelector('.s-tabs [data-v=\"{k}\"]'); if (w && w.getAttribute('aria-selected') !== 'true') w.click()", "#simple", R)
                p.js("document.querySelector('#ui-sw [data-ui=full]').click()"); p.settle(500)
                print("  ", t, m, f"{time.time() - t0:.0f} s", flush=True)
            out[t] = R
            json.dump(out, open(fn, "w"), ensure_ascii=False)
            print(t, sum(len(x) for x in R.values()), "opciones,", sum(1 for x in R.values() for y in x.values() if y[2]), "cambian el diseño,", f"{time.time() - t0:.0f} s", flush=True)
        p.pump()
        print("errores:", p.errors[:5], p.failed[:5])
    finally:
        p.close()


def comparar(a, b):
    A, B, mal, n = json.load(open(a)), json.load(open(b)), 0, 0
    for t in A:
        if t not in B:
            continue
        for c, X in A[t].items():
            Y = B[t].get(c, {})
            for k, v in X.items():
                n += 1
                w = Y.get(k)
                q = "falta" if w is None else "otro diseño" if w[0] != v[0] else "deshacer" if w[1] is False and v[1] is not False else ""
                if q:
                    mal += 1
                    print(q.upper(), t, "·", c, "·", k, v, w)
            for k in [k for k in Y if k not in X][:6]:
                print("  (nueva)", t, "·", c, "·", k, Y[k])
    print(f"{n} opciones usadas, {mal} mal")
    return mal


if __name__ == "__main__":
    if sys.argv[1] == "sacar":
        sacar(sys.argv[2], sys.argv[3], sys.argv[4:] or TIPOS)
    else:
        sys.exit(bool(comparar(sys.argv[2], sys.argv[3])))

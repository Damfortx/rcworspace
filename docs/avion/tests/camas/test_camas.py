"""Vista Cama «como sale de la impresora» (camas.js, ajustes_impresion.js). Con el taller en marcha:
  python test_camas.py http://127.0.0.1:8645/avion [respuesta_build.json diseño.json]
Con los dos archivos usa además las piezas de verdad (sin calcularlas otra vez)."""
import json, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page  # noqa: E402

URL, bad = sys.argv[1], []


def ok(t, c, x=""):
    print(("ok   " if c else "MAL  ") + t, "" if c else x)
    bad.extend([] if c else [t])


def lista(p):
    return p.wait("plane.bedLayer().of > 1 && !plane.bedLayer().moving", 90)


p = Page(URL, 1366, 768, lang="es")
try:
    p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); return 1")
    if len(sys.argv) > 3:
        p.js(f"plane.load({open(sys.argv[3]).read()}); return 1"); p.settle(700)
    p.js("plane.stepId('print'); window.__h = []; const t = setInterval(() => { const b = plane.bedLayer(); if (b.of > 1) __h.push(b.layer); }, 30); setTimeout(() => clearInterval(t), 60000); plane.viewMode('bed'); return 1")
    ok("las piezas se preparan", lista(p)); h = p.js("return __h")
    ok("al entrar crecen y acaban enteras", h and min(h) < 0.5 * max(h) and h[-1] == p.js("return plane.bedLayer().of"), h[:5])
    ok("nunca encogen", all(a <= b for a, b in zip(h, h[1:])))
    p.settle(1200); f0 = p.js("return plane._view.renderer.info.render.frame"); time.sleep(1.5)
    ok("quieta no gasta", p.js("return plane._view.renderer.info.render.frame") - f0 <= 1)
    n, t = p.js("return [plane.bed().length, plane.pieces().length]"); ok("todas las piezas en su cama", n == t and n > 5, (n, t))
    r = p.rect("#vpanel input[data-v=bedcut]"); ok("el mando va de pie", r[3] > 2 * r[2], r); p.click_xy(r[0], r[1] + r[3] * 0.1); p.settle(200)
    q = p.js("return [plane.bedLayer(), document.querySelector('[data-v=bed-txt]').textContent]"); ok("el mando corta por la mitad", 0.3 < q[0]["layer"] / q[0]["of"] < 0.5 and q[1].startswith("Capa "), q)
    p.key("ArrowDown"); ok("con las flechas, capa a capa", p.js("return plane.bedLayer().layer") == q[0]["layer"] - 1)
    c0 = p.js("return plane._view.camera.position.toArray()"); w = p.js("const b = plane._view.G.print.children.map((c) => c.children[0]).find((m) => m && m.userData.part === 'bed' && m.userData.group === 'fuselage'); return b.userData.id")
    xy = p.js(f"""const v = plane._view, m = v.G.print.children.map((c) => c.children[0]).find((m) => m && m.userData.id === '{w}'), r = v.renderer.domElement.getBoundingClientRect(); m.geometry.computeBoundingBox(); m.updateMatrixWorld(true);
        const b = m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld), h = plane.bedLayer().layer * plane.bedLayer().layer_h, q = b.getCenter(v.camera.position.clone()); q.y = b.min.y; q.z = Math.min(b.max.z, h) * .4; q.project(v.camera); return [r.left + (q.x + 1) / 2 * r.width, r.top + (1 - q.y) / 2 * r.height];""")
    p.click_xy(*xy); p.settle(900)
    s = p.js("const e = document.querySelector('.bedpz'); return [plane.selected(), e && e.innerText, plane._view.camera.position.toArray(), document.querySelector('#vcard').hidden]")
    ok("tocar una pieza: se acerca", s[0] == w and s[2] != c0, (w, s)); ok("y lo dice en un renglón", s[1] and "paredes" in s[1] and "g" in s[1] and s[3], s)
    q = p.js("const r = document.querySelector('#vpanel input[data-v=bedcut]'), b = plane.bed().find((x) => x.id === plane.selected()), z = plane.bedLayer(); r.value = r.max; r.dispatchEvent(new Event('input', { bubbles: true })); const w = plane.bedLayer(); return [+r.max, Math.ceil(b.size[2] / z.layer_h - 0.3), w.layer === w.of, [...document.querySelectorAll('.bedlbl')].length]")
    ok("con una pieza elegida, el mando recorre sus capas y arriba queda entera", abs(q[0] - q[1]) <= 1 and q[2] and q[3] == 1, q)
    p.click("[data-v=bed-more]"); p.settle(200); ok("«Todos los datos» abre su tarjeta", not p.js("return document.querySelector('#vcard').hidden"))
    p.click("[data-v=bed-all]"); p.settle(700); ok("«Ver todas» vuelve", p.js("return !plane.selected() && document.querySelector('#vcard').hidden"))
    p.js(f"plane.viewMode('solid'); plane.select('{w}'); plane.viewMode('bed'); return 1"); lista(p); p.settle(700)
    ok("al entrar con una pieza elegida, va a ella", p.js(f"const v = plane._view, t = v.orbit.target, m = v.G.print.children.map((c) => c.children[0]).find((m) => m && m.userData.id === '{w}'), c = m.parent.position; return Math.hypot(t.x - c.x, t.y - c.y) < 200")); p.js("plane.select(null); return 1"); p.settle(300)
    p.js("plane.set('fuselage.wall', 2); return 1"); p.settle(700); lista(p); a = p.js("return plane.bed().map((b) => plane.printSettings(b.id)).find((a) => a && a.pared === 2)"); ok("al cambiar el diseño, cambia", bool(a), a)
    for m in ("solid", "xray", "section", "layers", "bed", "solid"):
        p.js(f"plane.viewMode('{m}'); return 1"); p.settle(500)
    ok("las demás vistas quedan como estaban", p.js("return !plane._view.G.print.children.length && !(plane._view.outlineMat.clippingPlanes || []).length"))
    if len(sys.argv) > 3:
        p.js("window.__c = ''; return 1"); tx = open(sys.argv[2]).read(); p.js(f"plane.load({open(sys.argv[3]).read()}); return 1"); p.settle(700)
        for k in range(0, len(tx), 4000000):
            p.js("window.__c += " + json.dumps(tx[k:k + 4000000]) + "; return 1")
        p.js("const f = window.fetch; window.fetch = async (u, o) => /build$/.test(String(u)) ? new Response(__c, { status: 200, headers: { 'Content-Type': 'application/json' } }) : f(u, o); await plane.build(); plane.viewMode('bed'); return 1"); p.settle(500); lista(p)
        L = p.js("return plane.bed().map((b) => [b.id, b.server_pose, plane.printSettings(b.id)])"); ok("con las piezas de verdad, su postura y todos sus ajustes", all(x[1] and x[2] and x[2]["borde"] is not None and x[2]["soportes"] is not None for x in L), L[:3])
    p.ws.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}]); p.js("plane.viewMode('solid'); return 1"); p.settle(400)
    p.js("window.__h = []; const t = setInterval(() => { const b = plane.bedLayer(); if (b.of > 1) __h.push(b.layer === b.of); }, 20); setTimeout(() => clearInterval(t), 20000); plane.viewMode('bed'); return 1"); lista(p); p.settle(500)
    ok("con menos movimiento, sin animación", all(p.js("return __h")))
    ok("sin errores", not p.errors and not p.failed, (p.errors[:3], p.failed[:3]))
finally:
    p.close()
print("TODO BIEN" if not bad else f"{len(bad)} mal"); sys.exit(bool(bad))

"""Los dos módulos de E2 en un Chrome de verdad (sin ventana), con el taller abierto:  python e2/navegador.py [puerto]
Para ocho tipos: malla del avión → girada y en metros → measure → toDesign con el almacén de perfiles de la página → window.plane.load → servidor (datos y foamboard)."""
import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TREE = os.path.join(HERE, "../../../../..")
sys.path.insert(0, os.path.join(TREE, "docs/avion/tests"))
from ui_cdp import Page  # noqa: E402
from ui_gpu import on_gpu  # noqa: E402  (con la máquina llena, dibujar por programa tarda minutos)

on_gpu()

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8245
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.server:app", "--port", str(PORT), "--log-level", "warning"], cwd=TREE)
page = None
try:
    for _ in range(200):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health")
            break
        except OSError:
            time.sleep(0.2)
    page = Page(f"http://127.0.0.1:{PORT}/avion")
    out = page.js("""
      const q = (f) => import('/static/plane/' + f), ME = await q('importmeasure.js'), F = await q('importfit.js?v=1'), SZ = await q('sizing.js?v=3'), { createAfStore } = await q('picker.js?v=2'), SH = await q('share.js?v=1');
      const st = createAfStore(), ctx = { getAf: st.res }, L = [], undo = JSON.stringify(window.plane.design());
      for (const id of ['sport', 'biplane', 'triplane', 'sailplane_t', 'twin_boom', 'jet_edf', 'canard', 'fw_zagi']) {
        let d = SZ.makeDesign(id, 1000, {}, ctx); for (let k = 0; k < 200 && st.pending(); k++) await new Promise((r) => setTimeout(r, 30)); d = SZ.makeDesign(id, 1000, {}, ctx);
        const A = F.soup(d, st.res), P = new Float32Array(A.length); for (let i = 0; i < A.length; i += 3) { P[i] = A[i + 1] / 1000 + 0.3; P[i + 1] = A[i + 2] / 1000; P[i + 2] = A[i] / 1000 - 0.1; }
        const t0 = performance.now(), M = ME.measure(P), t1 = performance.now(); let D = F.toDesign(M, { span: 1000, lang: 'es' }, ctx); for (let k = 0; k < 200 && st.pending(); k++) await new Promise((r) => setTimeout(r, 30)); const t2 = performance.now(); D = F.toDesign(M, { span: 1000, lang: 'es' }, ctx); const t3 = performance.now(), like = F.likeness(F.place(P, M, 1000, D.frame), F.soup(D.design, st.res)).map((v) => Math.round(100 * v)), t4 = performance.now();
        const back = window.plane.load(D.design), post = async (u, b) => { const r = await fetch('/api/plane/' + u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }); return [r.status, await r.json()]; }, [s1] = await post('stats', D.design), [s2, foam] = await post('foam', D.design);
        L.push({ id, ok: M.ok, got: M.layout + '/' + M.tail, type: D.type, like, tri: P.length / 9, ms: { medir: Math.round(t1 - t0), avion: Math.round(t3 - t2), parecido: Math.round(t4 - t3) }, clean: JSON.stringify(SH.cleanDesign(D.design)) === JSON.stringify(D.design), abre: back.wing.span === D.design.wing.span, stats: s1, foam: s2, planchas: (foam.sheets || []).length });
      }
      const twice = {}; for (const e of performance.getEntriesByType('resource')) { const m = e.name.match(/plane\\/(\\w+\\.js)(\\?.*)?$/); if (m) (twice[m[1]] = twice[m[1]] || new Set()).add(m[2] || ''); }
      return { L, twice: Object.entries(twice).filter(([, s]) => s.size > 1).map(([k, s]) => k + ' ' + [...s].join(' ')) };
    """)
    bad = 0
    for o in out["L"]:
        good = o["ok"] and o["clean"] and o["abre"] and o["stats"] == 200 and o["foam"] == 200 and o["planchas"] > 0 and o["like"][0] >= 90
        bad += not good
        print("bien" if good else "MAL ", json.dumps(o, ensure_ascii=False))
    print("módulos cargados con dos versiones:", out["twice"] or "ninguno")
    page.settle(800)
    page.shot(os.path.join(os.environ.get("IMP_SHOTS", "/tmp"), "e2_ultimo.png"))
    page.pump()
    print("errores de consola:", page.errors or "ninguno", "| peticiones fallidas:", page.failed or "ninguna")
    print("FALLAN" if bad or page.errors else "todo bien")
finally:
    if page:
        page.p.terminate()
    srv.terminate()
    srv.wait(10)

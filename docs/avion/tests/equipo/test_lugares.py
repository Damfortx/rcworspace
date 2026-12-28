"""Con la página de verdad: la balanza, «Datos de vuelo», «Equilibrio», los cálculos, el paso 3 de Simple, «Lista de compra» y los planos dicen el mismo sitio de batería y el mismo plomo.
    MECH3D_READY=0 PORT=8465 python -m app.public   (en la carpeta que se prueba)
    … test_lugares.py http://127.0.0.1:8465/workshop [print3d|foamboard|balsa] [tipo,tipo…] [min|def|max] [--fotos carpeta]      (1 a 8 s por avión)"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
sys.path.insert(0, os.path.dirname(HERE))
import ui_cdp  # noqa: E402

A = sys.argv[1:]
FOTOS = A.pop(A.index("--fotos") + 1) if "--fotos" in A else ""
A = [a for a in A if a != "--fotos"]
URL, KIND, ONLY, Z = (A + ["", "", "", ""][len(A):] + [""] * 4)[:4]
KIND, Z = KIND or "print3d", Z or "def"
bad = n = 0


def chk(c, msg):
    global bad, n
    n += 1
    if not c:
        bad += 1
        print("MAL ", msg, flush=True)


L = json.loads(subprocess.run(["node", os.path.join(HERE, "disenos.mjs"), ROOT, Z], capture_output=True, text=True, check=True).stdout)
if ONLY:
    L = [o for o in L if o["id"] in ONLY.split(",")]
if KIND == "balsa":
    with open(os.path.join(ROOT, "app/static/plane/data/balsa.json"), encoding="utf-8") as h:
        ok = json.load(h)["types_ok"]
    L = [o for o in L if o["id"] in ok]
LEE = """const P = window.plane, B = P.balance(), E = P.equipo.state(), d = P.live(), o = { say: B && B.say && B.say.text, lvl: B && B.say && B.say.lvl, x: B && B.xBest, ballast: B && B.ballast, aft: B && B.aft, sv: B && B.sv, E };
  o.calculos = (P.calcs() || []).map((r) => [r.now, r.text, r.rec].join(' ')).join(' ');
  o.vuelo = [...document.querySelectorAll('#stats, #stats [data-tip]')].map((e) => e.id === 'stats' ? e.textContent : e.dataset.tip).join(' '); o.balanza = (document.querySelector('#equipo') || {}).textContent || '';
  const pl = P.method() === 'foamboard' && await P.foamPlans(); o.planos = pl && pl.summary ? { pasos: (pl.summary.steps || []).join(' '), notas: (pl.summary.notes || []).join(' ') } : null;
  try { if (window.shop.load) await window.shop.load(); o.compras = window.shop.kit(1).map((r) => [r.cat, r.name, r.qty, r.note].join(' · ')).join(' | '); } catch (e) { o.compras = 'ERROR ' + e; }
  o.servos = (() => { try { return P.equipo.servos().length; } catch { return -1; } })(); return o;"""
p = ui_cdp.Page(URL + ("&" if "?" in URL else "?") + "lang=es", 1280, 800)
try:
    p.wait("window.plane && window.plane.ready && window.plane.ready() && window.plane.equipo", 60)
    p.js("const g = window.plane.gallery; if (g && g.close) g.close(); return 1")
    for o in L:
        d = dict(o["d"], build={"method": KIND})
        p.js(f"window.plane.load({json.dumps(d)}); 1")
        time.sleep(.4)
        if KIND == "balsa":
            p.wait("window.plane.ready() && !((window.plane.balance() || {}).wait)", 60)      # (a veces sólo se sabe que no sale al hacer la estructura)
        if KIND == "balsa" and not p.js("return window.plane.balsa.support().ok"):
            chk(p.wait("document.querySelector('#equipo').hidden && !window.plane.balance()", 10), f"{o['id']}: a este tamaño no sale en balsa y la balanza no se calla")
            continue
        p.wait("window.plane.ready() && (() => { const B = window.plane.balance(); return B && !B.wait && B.say && B.say.lvl !== 'wait'; })()", 60)
        p.settle(500)
        r, who = p.js(LEE), f"{o['id']} {KIND}"
        E, t = r["E"], r["say"]
        lead = r["ballast"] if (r["ballast"] or 0) > 0.5 else r["aft"] if (r["aft"] or 0) > 0.5 else 0
        chk(E and E.get("lvl") == "ok", f"{who}: la balanza abre en «{E and E.get('lvl')}»")
        chk(abs((E.get("lead") or 0) - lead) < 0.6 or KIND == "balsa", f"{who}: plomo {E.get('lead')} en la balanza y {lead} en la cuenta")
        chk(abs(E["best"] - r["x"]) < 0.6 and abs(E["x"] - r["x"]) < 0.6, f"{who}: batería dibujada a {E['x']}, y va a {r['x']}")
        chk(bool(__import__("re").search(r"Pide ≈ \d+ g de plomo|Demasiado plomo", r["balanza"])) == (lead > 0.5) or KIND == "balsa", f"{who}: la balanza dice «{r['balanza'][:60]}» con {lead} g")
        if KIND != "balsa":
            chk(t in r["vuelo"], f"{who}: «Datos de vuelo» no dice «{t}»")
            chk(t in r["calculos"], f"{who}: «Cálculos» no dice «{t}»")
        if r["planos"]:
            chk(t in r["planos"]["pasos"] and t in r["planos"]["notas"], f"{who}: los planos dicen otra cosa que «{t}»")
        chk(not r["compras"].startswith("ERROR") and "undefined" not in r["compras"], f"{who}: compras {r['compras'][:200]}")
        q = [x for x in r["compras"].split(" | ") if x.startswith("servo ·")]
        chk(KIND == "balsa" or o["d"].get("type") == "flying_wing" or sum(int(x.split(" · ")[2]) for x in q) == r["servos"], f"{who}: «Lista de compra» pide {q} y se dibujan {r['servos']}")
        # «Equilibrio»: el mismo CG, la misma batería, y no la deja donde no cabe
        lab = p.js("""const b = document.querySelector('#inspect-tabs [data-ins=equilibrio]'); b.click(); const pon = (v) => { const r = document.querySelector('#balance-lab .lab-bat input[type=range]'), t = document.querySelector('#lab-bx'); t.value = v; t.dispatchEvent(new Event('input', { bubbles: true })); t.dispatchEvent(new Event('change', { bubbles: true })); };
          const lee = () => [parseFloat(document.querySelector('.lab-read strong').textContent), +document.querySelector('#lab-bx').value, window.plane.equipo.state().cg, window.plane.equipo.state().x, !!document.querySelector('#balance-lab .lab-read .ok')], w = (ms) => new Promise((r) => setTimeout(r, ms)), o = [lee()], T = window.plane.equipo.state().tramos, c = document.querySelector('#lab-bx');
          for (const v of [+c.min, +c.max, (T[0][1] + (T[1] || T[0])[0]) / 2]) { pon(v.toFixed(1)); await w(260); o.push(lee()); } o.push(T);
          window.plane.undo(); await w(260); while (window.plane.design().balanceLab) { window.plane.undo(); await w(200); } document.querySelector('#inspect-tabs button:last-child').click(); await w(200); return o;""")
        T = lab.pop()
        for k, (cg, bx, cg3, x3, okk) in enumerate(lab):
            chk(abs(cg - cg3) < 0.16 and abs(bx - x3) < 0.11, f"{who}: «Equilibrio» dice CG {cg} con la batería a {bx}, y la balanza {cg3:.1f} con ella a {x3:.1f}")
            chk(any(a - 0.11 <= bx <= b + 0.11 for a, b in T), f"{who}: «Equilibrio» la deja en {bx}, donde no cabe {T}")
        chk(lab[0][4], f"{who}: «Equilibrio» recién abierto no está dentro de lo bueno")
        # «Probarla»: la otra batería, y toda la página habla de ella
        o = (E or {}) and p.js("""const E = window.plane.equipo, w = (ms) => new Promise((r) => setTimeout(r, ms)), P = window.plane; let b = document.querySelector('#equipo [data-alt]'); if (!b) { const h = document.querySelector('#equipo .eq-h'); if (h && !E.state().open) h.click(); b = document.querySelector('#equipo [data-alt]'); } if (!b) return null;
          b.click(); await w(400); const s = E.state(), B = P.balance(), r = { s, say: B.say.text, M: B.M, vuelo: [...document.querySelectorAll('#stats, #stats [data-tip]')].map((e) => e.id === 'stats' ? e.textContent : e.dataset.tip).join(' '), bat: window.shop.kit(1).filter((x) => x.cat === 'batt').map((x) => [x.name, x.why, x.note].join(' · ')).join(' '), elec: P.calcs().find((x) => x.g === 'elec').now }; document.querySelector('#equipo [data-alt]').click(); await w(400); r.vuelta = [E.state().estado, P.design().balanceLab || null]; return r;""")
        if o:
            mah = o["s"]["alt"]["mAh"]
            chk(o["s"]["estado"][0] == "ok", f"{who}: con la otra batería dice {o['s']['estado']}")
            chk(f"{mah} mAh" in o["say"] and o["say"] in o["vuelo"] and f"{mah} mAh" in o["elec"] and "añade unos" not in o["vuelo"], f"{who}: probando la de {mah} mAh la página dice «{o['say']}» y «{o['elec']}»")
            chk(o["bat"].count("No la ") or "plomo" not in o["bat"] and int(__import__("re").search(r"(\d+) mAh", o["bat"]).group(1)) >= mah * 0.86, f"{who}: probando la de {mah} mAh, «Lista de compra» pide {o['bat']}")
            chk(o["vuelta"][1] is None and o["vuelta"][0][0] == "plomo", f"{who}: «Volver» deja {o['vuelta']}")
        if FOTOS:
            p.shot(os.path.join(FOTOS, f"{o['id']}_{KIND}.png"))
    e = [x for x in getattr(p, "errors", []) if "favicon" not in str(x)]
    chk(not e, f"errores en la consola: {e[:3]}")
finally:
    p.close()
print(f"{len(L)} aviones en {KIND} ({Z}), {n} comprobaciones, {bad} fallos")
sys.exit(bool(bad))

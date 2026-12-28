"""«Equilibrio» (la tarjeta de equipo3d.js, con veredicto.js): una sola cifra de peso y de plomo, y arreglos que cumplen lo que prometen.
    .venv/bin/python docs/avion/tests/equipo/test_veredicto.py cuentas            sin navegador (2 min): los 37, con los servos que pone «Servos y mandos» solo → idéntico; tocados a mano → casi igual; y Python igual
    … test_veredicto.py http://127.0.0.1:PUERTO/workshop cifra [tipo,tipo…]       la tarjeta y «Datos de vuelo» dicen lo mismo antes y después de poner los servos, impreso y en foamboard
    … test_veredicto.py http://127.0.0.1:PUERTO/workshop arreglos|telefono|foam|linea      lo que arregla y cómo se deshace · «Calculando…» y arreglos en foamboard · cerrada, una línea en cada tamaño y en los dos idiomas"""
import json, os, re, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "../../../.."))
sys.path[:0] = [ROOT, os.path.dirname(HERE)]
bien = mal = 0


def ok(c, t, d=""):
    global bien, mal
    bien += bool(c); mal += not c
    if not c: print("  MAL  ", t, d, flush=True)
    return c


def cuentas():
    os.chdir(ROOT); T = tempfile.mkdtemp(prefix="cifra_"); D, A = os.path.join(T, "d.json"), os.path.join(T, "a.json")
    open(D, "w").write(subprocess.check_output(["node", os.path.join(HERE, "disenos.mjs"), ROOT, "def"], text=True)); subprocess.check_call([sys.executable, os.path.join(HERE, "auto.py"), ROOT, D, A])
    J = json.loads(subprocess.check_output(["node", os.path.join(HERE, "una_cifra.mjs"), ROOT, D, A], text=True))
    from mech3d import aircraft as ac, aircraft_equilibrio as eq
    dis, au = {o["id"]: o["d"] for o in json.load(open(D))}, json.load(open(A))
    for o in J:
        s, a, m, d = o["sin"], o["solo"], o["mano"], dis[o["id"]]
        ok(s == a, f"{o['id']}: al poner los servos cambia la cifra", (s["peso"], s["g"], a["peso"], a["g"]))
        ok(abs(s["M"] - m["M"]) < 0.015 * s["M"] and abs(s["lead"] - m["lead"]) < 6, f"{o['id']}: tocar un servo da un salto", (s["M"], s["lead"], m["M"], m["lead"])); ok(not o["choca"], f"{o['id']}: la batería cae encima de un servo puesto")
        for auto in (True, False):
            q = dict(d, radio={"on": True, "servos": [{k: v for k, v in x.items() if k in ("id", "type", "mount", "at", "pos", "turn", "flip", "arm")} for x in au[o["id"]]["print3d"]["servos"]], "links": [], **({"auto": "x"} if auto else {})}); n = ac.normalize_design(q)
            ok(eq.solos(n) == auto, f"{o['id']}: Python no distingue los servos puestos solos")
            if not auto: continue
            I = [(100.0, 200.0, "pieza")]; x, y = eq.equilibrio(n, q, I), eq.equilibrio(ac.normalize_design(d), d, I)      # (da igual lo que pesen las piezas: con y sin servos puestos, lo mismo)
            ok(all(abs(x[k] - y[k]) < 1e-6 for k in ("mass_g", "ballast", "aft", "x")) and eq.decir(x) == eq.decir(y), f"{o['id']}: Python cambia la cifra al poner los servos")
    print(len(J), "aviones")


LISTO = "window.plane.equipo && window.plane.equipo.state().dice && window.plane.ready()"
VE = "const s = window.plane.equipo.state(); return { ...s.dice, arreglos: s.arreglos, lvl: s.lvl, alt: s.alt }"
VISTO = """const q = (s) => (document.querySelector(s) || {}).textContent || '', n = (t, r) => +((t.match(r) || [0, 0])[1] + '').replace(/\\D/g, ''); if (!window.plane.equipo.state().open) { document.querySelector('#equipo .eq-h').click(); await new Promise((r) => setTimeout(r, 200)); }
 const t = q('#equipo'), d = q('#stats'); return { t, peso: n(t, /≈ ([\\d.]+) g(?=Velocidad|$)/) || n(q('#equipo .eq-num'), /≈ ([\\d.]+) g/), g: n(q('#equipo .eq-t'), /(\\d+) g/), vmin: n(q('#equipo .eq-num'), /≈ (\\d+) km/), dPeso: n(d, /listo para volar: unos ([\\d.]+)/), dG: n(d, /≈ (\\d+) g de plomo/), dV: n(d, /Velocidad mínima≈ (\\d+) km/), d }"""


def abre(U, tipo, w=1366, h=768, ui="full", lang="es"):
    from ui_cdp import Page
    p = Page(f"{U}#new={tipo}", w, h, mobile=w < 500, ui=ui, lang=lang); p.wait(LISTO, 90); p.settle(900); p.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())"); return p


def cifra(U, tipos="trainer,fw_zagi,sport"):
    for t in tipos.split(","):
        p = abre(U, t)
        for m in ("print3d", "foamboard"):
            p.js(f"document.querySelector('#fab-sel [data-fab={m}]').click()"); p.wait(f"window.plane.method() === '{m}'", 20); time.sleep(.5); p.settle(900); p.wait(LISTO, 90); time.sleep(.5); p.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())")
            a, v = p.js(VE), p.js(VISTO); ok(v["peso"] == a["peso"] and v["dPeso"] in (0, a["peso"]), f"{t} {m}: el peso no es el mismo que en «Datos»", (a, v["peso"], v["dPeso"])); ok(v["g"] == a["g"] == v["dG"], f"{t} {m}: el plomo no es el mismo que en «Datos»", (a["g"], v["g"], v["dG"])); ok(v["vmin"] == a["vmin"] > 5 and v["dV"] == (0 if t.startswith("fw_") else a["vmin"]), f"{t} {m}: velocidad", (a["vmin"], v["vmin"], v["dV"]))
            p.js("await window.plane.radio.auto(); await window.plane.radio.settled()"); p.wait("window.plane.radio.state().servos > 0", 25); p.settle(1200); p.wait(LISTO, 60); time.sleep(1.5); b = p.js(VE)
            ok(a["g"] == b["g"] and a["nivel"] == b["nivel"] and abs(a["peso"] - b["peso"]) <= (10 if m == "foamboard" else 0), f"{t} {m}: la cifra cambia al poner los servos", (a, b)); p.js("window.plane.undo()"); p.settle(900)      # (en foamboard los planos ganan la bandeja y los cuernos: unos gramos)
        ok(not p.errors, f"{t}: errores", p.errors[:3]); p.close()


def arreglos(U):
    p = abre(U, "trainer", ui="simple"); p.js("window.plane.parts.set('fuselage', 'twin_boom')"); p.settle(700); v = p.js(VE); ok(v["nivel"] == "mal" and re.match(r"Demasiado plomo: ≈ \d+ g", v["larga"]), "doble viga: no avisa", v)
    ok(p.wait("window.plane.equipo.state().arreglos.length === 2", 25), "doble viga: no encuentra dos arreglos"); A = p.js(VE)["arreglos"]; ok(all(x["g"] < v["g"] for x in A), "un arreglo que no mejora", A)
    for i in range(len(A)):
        p.wait(f"document.querySelector('#equipo [data-fx=\"{i}\"]')", 15); p.click(f"#equipo [data-fx='{i}']"); p.settle(1500); w = p.js(VE); ok(w["g"] == A[i]["g"] and w["nivel"] == A[i]["nivel"], f"«{A[i]['t']}» no deja lo que prometió", (A[i], w))
        ok(p.js("return document.querySelectorAll('#toasts .toast').length") == 1, "dos avisos a la vez"); p.click(".eq-des button"); p.settle(1100); ok(p.js(VE)["g"] == v["g"], "«Deshacer» no vuelve", p.js(VE)); ok(not p.js("return !!document.querySelector('.eq-des')"), "el aviso se queda")
    p.js("window.plane.undo()"); p.settle(900); ok(p.js(VE)["nivel"] == "casi", "entrenador", p.js(VE))
    p.js("const e = window.plane.equipo; e.mueve(e.state().tramos.at(-1)[1], true)"); p.settle(900); v = p.js(VE); ok(v["nivel"] == "mal" and "cola" in v["larga"] and p.js("return document.querySelector('.eq-fx').hidden"), "batería atrás: no lo dice", v)
    p.click("#equipo .eq-ok"); p.settle(900); ok(p.js(VE)["nivel"] == "casi", "«Ponerla ahí»", p.js(VE)); p.click(".eq-des button"); p.settle(900); ok(p.js(VE)["nivel"] == "mal", "y deshacerlo"); p.click("#equipo .eq-ok"); p.settle(900)
    p.click("#equipo [data-alt]"); p.settle(900); v = p.js(VE); ok(v["nivel"] == "ok" and v["g"] == 0 and v["alt"] and v["larga"].startswith("Bien"), "«Probarla»: sin plomo", v); p.click("#equipo [data-alt]"); p.settle(900); ok(p.js(VE)["nivel"] == "casi", "«Volver»")
    p.js("window.plane.set('fuselage.width', 25); window.plane.set('fuselage.height', 28)"); p.settle(1000); v = p.js(VE); ok(v["larga"] == "La batería no cabe", "no cabe", v); ok(not p.errors, "errores", p.errors[:3]); p.close()


def telefono(U):
    """la hoja abierta: el arreglo se aplica y «Deshacer» queda dentro, sin tapar el avión; botones de 44 px"""
    p = abre(U, "trainer", 390, 844, "simple"); p.js("window.plane.parts.set('fuselage', 'twin_boom')"); p.settle(700); v = p.js(VE); p.click("#equipo .eq-h"); ok(p.wait("document.querySelector('#equipo [data-fx]')", 25), "no salen arreglos")
    CH = "return [...document.querySelectorAll('#equipo button,#equipo input')].filter((e) => e.getClientRects().length && e.getBoundingClientRect().height < 44).map((e) => e.className || e.textContent)"; ok(not p.js(CH), "botones pequeños", p.js(CH))
    p.click("#equipo [data-fx='0']"); p.settle(1300); r = p.js("const e = document.querySelector('.eq-des'), q = document.querySelector('#equipo').getBoundingClientRect(); return [!!e && !!e.closest('#equipo'), q.top >= document.querySelector('#view').getBoundingClientRect().bottom - 1, document.querySelectorAll('#toasts .toast').length]"); ok(r == [True, True, 0], "«Deshacer» en la hoja", r); ok(not p.js(CH), "botones pequeños", p.js(CH))
    p.click(".eq-des button"); p.settle(1100); ok(p.js(VE)["g"] == v["g"] and not p.js("return !!document.querySelector('.eq-des')"), "no deshace", p.js(VE)); ok(not p.errors, "errores", p.errors[:3]); p.close()


def foam(U):
    p = abre(U, "trainer", ui="simple"); p.js("window.plane.parts.set('fuselage', 'twin_boom')"); p.settle(700); p.js("window.__v = []; const t = document.querySelector('#equipo'); new MutationObserver(() => window.__v.push(t.textContent)).observe(t, { childList: true, subtree: true }); document.querySelector('#fab-sel [data-fab=foamboard]').click()"); p.wait("window.plane.method() === 'foamboard'", 20); time.sleep(.6); p.wait(LISTO, 90); time.sleep(1); p.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())")
    p.js("window.plane.plansView({ open: false })"); time.sleep(.8)      # (al llegar los planos se enseñan solos)
    W = [x for x in p.js("return window.__v") if "Calculando" in x]; ok(W and not re.search(r"\d", "".join(W)), "mientras calcula, sin números", W[:2]); v = p.js(VE); print("   foamboard:", v["larga"], v["peso"], "g")
    time.sleep(3); p.wait(LISTO, 90); N = "return window.__v.length"; n0 = p.js(N); time.sleep(3); ok(p.js(N) - n0 <= 2, "la tarjeta se repinta sin parar", p.js(N) - n0)
    if v["nivel"] == "mal" and p.js("return !!document.querySelector('#equipo [data-busca]')"):
        t0 = time.time(); p.click("#equipo [data-busca]"); ok(p.wait("!window.plane.equipo.state().busca && !document.querySelector('.eq-bu')", 60), "no acaba de buscar"); A = p.js(VE)["arreglos"]; print(f"   {time.time() - t0:.0f} s:", A)
        if A: p.click("#equipo [data-fx='0']"); time.sleep(1); p.wait(LISTO, 90); p.settle(1200); w = p.js(VE); ok(w["g"] == A[0]["g"], "el arreglo no deja lo que prometió", (A[0], w))
    ok(not p.errors, "errores", p.errors[:3]); p.close()


def linea(U):
    """cerrada: una línea, con su icono y la frase entera; no se sale ni pisa botones"""
    for lang in ("es", "en"):
        for w, h in ((1366, 768), (1100, 700), (390, 844), (360, 640)):
            for ui in ("simple", "full"):
                p = abre(U, "trainer", w, h, ui, lang); p.js("if (window.plane.equipo.state().open) document.querySelector('#equipo .eq-h').click()")
                for caso in ("", "window.plane.equipo.mueve(window.plane.equipo.state().tramos.at(-1)[1], true)", "window.plane.undo(); window.plane.parts.set('fuselage', 'twin_boom')"):
                    if caso: p.js(caso); p.settle(800); time.sleep(.3)
                    r = p.js("""const E = document.querySelector('#equipo'), r = E.getBoundingClientRect(), t = E.querySelector('.eq-t').getBoundingClientRect(), l = E.querySelector('.eq-l1').getBoundingClientRect(), v = document.querySelector('#view').getBoundingClientRect(); const pisa = [...document.querySelectorAll('#view button,#view .u-flota,#ui-tel')].filter((e) => !E.contains(e) && e.getClientRects().length).filter((e) => { const q = e.getBoundingClientRect(); return q.left < r.right && q.right > r.left && q.top < r.bottom && q.bottom > r.top; }).map((e) => e.id || e.textContent);
                       return { alto: r.height, dentro: t.left >= l.left - 1 && t.right <= l.right + 1 && t.bottom <= l.bottom + 2 && r.left >= v.left && r.right <= v.right && r.bottom <= v.bottom, icono: !!E.querySelector('.eq-d svg'), pregunta: E.querySelector('.eq-q').getBoundingClientRect().top < l.bottom - 2, t: E.querySelector('.eq-t').textContent, pisa }""")
                    ok(r["alto"] <= 53 and r["dentro"] and r["icono"] and not r["pisa"], f"{lang} {w} {ui}", r)
                    if not r["pregunta"]: print(f"   {lang} {w} {ui}: «{r['t']}» sin la pregunta, no cabe")
                ok(not p.errors, "errores", p.errors[:3]); p.close()


t0 = time.time(); A = sys.argv[1:]
if A[:1] == ["cuentas"]:
    if __name__ == "__main__": cuentas()
else: globals()[A[1]](A[0], *A[2:])
if __name__ == "__main__": print(f"{A}: {bien} bien, {mal} mal ({time.time() - t0:.0f} s)"); sys.exit(bool(mal))

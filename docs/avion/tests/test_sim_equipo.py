"""Simulador, panel «Equipo y peso»: cualquier hélice, motor y batería, y los pesos arrastrados sobre el avión, antes de volar, en pausa y VOLANDO. Necesita el servidor en marcha.
  python docs/avion/tests/test_sim_equipo.py [http://127.0.0.1:8691] [carpeta de capturas]        QUE=vuelo,antes,taller,tipos,material,matvuelo,matpone,telefono"""
import os, sys, time, urllib.request
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_sim_ui as B
from test_sim_ui import P, E, di, elige

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8691"
B.FOTOS = sys.argv[2] if len(sys.argv) > 2 else None
EST = f"const e = {E}, u = e.u; return {{ f: e.f, alt: e.E.alt, V: e.E.V, t: e.E.t, pos: e.E.pos, q: e.E.q, w: e.E.w, bat: e.E.bateria, gas: e.E.gas, roto: e.E.roto, m: e.Mo.masa, m0: u.Mo0.masa, cg: e.Mo.cg[0], cg0: u.Mo0.cg[0], margen: e.Mo.ref.margen, T: e.Mo.motores.length ? e.Mo.motores[0].G.T0 : 0, k: u.k, cam: u.cam, ms: u.msC || 0, G: u.esc.a.G.position.x }}"
AVISOS = "return [...document.querySelectorAll('.sm-eq .sq-av')].map((e) => e.innerText.trim())"
CIFRAS = "return Object.fromEntries([...document.querySelectorAll('.sm-eq [data-c]')].map((e) => [e.dataset.c, [e.querySelector('b').innerText, e.querySelector('s').innerText]]))"


def est(p): return p.js(EST)


def lista(p, i): return p.js(f"return {E}.u.r.lista.find((q) => q.id === '{i}')")


def escribe(p, k, v):
    p.click(f".sm-eq [data-k={k}]"); time.sleep(0.05); p.key("a", mods=2); p.type(str(v)); p.key("Enter"); time.sleep(0.25)


def abre(p):
    p.click("#sim .sm-panel [data-a=equipo]"); return p.wait("!document.querySelector('.sm-eq').hidden", 5)


def arrastra(p, i, dx, n=20):
    r = p.rect(f".sm-eq .ch[data-h={i}]"); p.drag(r[0], r[1], r[0] + dx, r[1], n=n); time.sleep(0.25)


def cabe(p, que):
    r = p.js("""const w = document.querySelector('.sm-eq'), W = w.getBoundingClientRect(), t = w.querySelector('.sq-todo'), fuera = [], ve = (e) => e.getClientRects().length > 0;
      for (const e of w.querySelectorAll('button, input[type=text], select, h2, h3, .ch, dt, dd b, dd s')) { if (!ve(e)) continue; const b = e.getBoundingClientRect(); if (b.left < W.left - 1 || b.right > W.right + 1) fuera.push(e.innerText || e.dataset.k || e.className); if (e.tagName === 'INPUT' && e.scrollWidth > e.clientWidth + 1) fuera.push('cortado ' + e.dataset.k); if (e.matches('input') && b.width < 24) fuera.push('estrecho ' + e.dataset.k); }
      const C = [...w.querySelectorAll('.ch')].filter(ve).map((e) => e.getBoundingClientRect()); let pisa = 0; for (let i = 0; i < C.length; i++) for (let j = i + 1; j < C.length; j++) if (C[i].left < C[j].right - 1 && C[j].left < C[i].right - 1 && C[i].top < C[j].bottom - 1 && C[j].top < C[i].bottom - 1) pisa++;
      const N = [...w.querySelectorAll('.sq-cif > div')].map((e) => [e.getBoundingClientRect(), Math.max(...[...e.querySelectorAll('dt, b, s')].map((x) => { const r = document.createRange(); r.selectNodeContents(x); return r.getBoundingClientRect().right; }))]); for (let i = 0; i + 1 < N.length; i++) if (Math.abs(N[i][0].top - N[i + 1][0].top) < 2 && N[i][1] > N[i + 1][0].left) fuera.push('cifras juntas ' + i);
      return { fuera, pisa, ancho: t.scrollWidth <= t.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth, dentro: W.left >= 0 && W.right <= innerWidth + 1 && W.bottom <= innerHeight + 1 };""")
    di(not r["fuera"] and not r["pisa"] and r["ancho"] and r["dentro"], f"{que}: el panel cabe y nada se pisa", r)


def vuelo():
    """volando: la batería, un peso y la hélice cambian el avión en ese momento, sin saltos"""
    p = P(f"{BASE}/avion#sim", 1366, 768, lang="es"); p.fase("antes", 120)
    p.click("#sim [data-seg=empezar] [data-v=vuelo]"); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(1); p.click("#sim .sm-bot [data-a=equipo]"); time.sleep(0.4)
    a = est(p); di(a["f"] == "vuela", "el panel se abre sin parar el vuelo"); cabe(p, "volando"); p.foto("vuela_panel_1366")
    di(p.js("const h = document.querySelector('.sm-hud').getBoundingClientRect(), w = document.querySelector('.sm-eq').getBoundingClientRect(), b = document.querySelector('.sm-bot').getBoundingClientRect(); return h.left >= w.right && h.right <= b.left"), "los números del vuelo no quedan debajo del panel")
    # cada cuadro se apunta dónde está el morro del avión (no el centro de gravedad): no puede dar un salto
    p.js(f"""const u = {E}.u, M = window.__m = []; let n = 0; const mide = () => {{ if (window.__fin) return; const A = u.esc.a, v = A.raiz.localToWorld(A.G.position.clone()), t = performance.now(); M.push([t, v.x, v.y, v.z, u.E.V, u.E.bateria, u.E.gas]); requestAnimationFrame(mide); }}; requestAnimationFrame(mide); return 1""")
    b0 = lista(p, "bateria"); arrastra(p, "bateria", 60, 30); b1 = lista(p, "bateria"); b = est(p)
    di(b["f"] == "vuela" and b["t"] > a["t"] and b1["x"] > b0["x"] + 60, "arrastrar la batería mientras vuela", [round(b0["x"]), round(b1["x"])])
    di(abs((b["cg"] - a["cg"]) - b1["g"] * (b1["x"] - b0["x"]) / (a["m"] * 1000)) < 0.6 and abs(b["m"] - a["m"]) < 1e-6, "el centro se corre lo que dice la palanca y el peso no cambia", [round(b["cg"] - a["cg"], 2)])
    di(abs(b["G"] + b["cg"]) < 0.01, "el dibujo cuelga del centro nuevo")
    p.click("[data-a=eq-anade]"); time.sleep(0.3); c = est(p); di(abs(c["m"] - b["m"] - 0.05) < 1e-4 and c["f"] == "vuela", "«Añadir peso»: 50 g más, volando", round(c["m"] - b["m"], 4)); escribe(p, "g", 80); c = est(p); di(abs(c["m"] - b["m"] - 0.08) < 1e-4, "y se le cambian los gramos", round(c["m"] - b["m"], 4))
    escribe(p, "D", "11,5"); c2 = est(p); di(c2["k"] and c2["k"]["D"] == 11.5 and c2["T"] > c["T"] and c2["f"] == "vuela", "hélice escrita a mano (11,5), volando", [round(c["T"], 2), round(c2["T"], 2)])
    di(p.js(f"return {E}.u.esc.a.helices.map((h) => h.D)") == [292], "la hélice del dibujo es la nueva"); di(p.js(CIFRAS)["T"][1].startswith("antes"), "dice antes → ahora", p.js(CIFRAS))
    time.sleep(0.3); p.js("window.__fin = 1; return 1")
    s = p.js("""const M = window.__m; let mx = 0, bat = 0, gas = 0; for (let i = 1; i < M.length; i++) { const dt = Math.min(0.05, (M[i][0] - M[i - 1][0]) / 1000), d = Math.hypot(M[i][1] - M[i - 1][1], M[i][2] - M[i - 1][2], M[i][3] - M[i - 1][3]); mx = Math.max(mx, d - Math.max(M[i][4], M[i - 1][4]) * dt * 1.6 - 0.02); bat = Math.max(bat, Math.abs(M[i][5] - M[i - 1][5])); gas = Math.max(gas, Math.abs(M[i][6] - M[i - 1][6])); } return [mx, bat, gas, M.length]""")
    di(s[0] < 0.10 and s[1] < 0.02 and s[2] < 0.12, "sin saltos: sitio, batería y gas siguen", [round(x, 4) for x in s]); di(c2["ms"] < 16, "rehacer el avión cabe en un cuadro", round(c2["ms"], 1)); p.foto("vuela_cambiado_1366")
    # las teclas siguen siendo del avión con el panel abierto
    p.tecla("ArrowRight", "ArrowRight"); time.sleep(0.5); m = p.js(f"return {E}.m.ail"); p.tecla("ArrowRight", "ArrowRight", False); di(m > 0.3, "después de tocar el panel, las flechas vuelan el avión", m)
    p.toque("KeyP", "p"); di(p.fase("pausa", 3) and p.js("return !document.querySelector('.sm-eq').hidden"), "en pausa el panel sigue"); d = est(p); escribe(p, "mah", 2200); e = est(p); di(e["m"] > d["m"] and e["t"] == d["t"] and e["pos"][0] != 0 and abs(e["bat"] - d["bat"]) < 0.01, "en pausa, otra batería: gastada en la misma proporción", [round(d["bat"], 3), round(e["bat"], 3)]); cabe(p, "pausa"); p.foto("pausa_panel_1366")
    p.click(".sm-eq footer [data-a=seguir]"); di(p.fase("vuela", 3), "«Seguir» desde el panel"); time.sleep(0.4); di(not est(p)["roto"], "y sigue volando")
    p.toque("KeyE", "e"); di(p.js("return document.querySelector('.sm-eq').hidden"), "la tecla E lo cierra"); p.toque("KeyR", "r"); time.sleep(0.4); f = est(p); di(abs(f["m"] - e["m"]) < 1e-6 and f["t"] < 2, "volver a empezar: con lo cambiado", round(f["m"], 3)); p.pump(); di(not p.errors and not p.failed, "volando: sin errores", (p.errors + p.failed)[:4]); p.fin()


def antes():
    """lo que se elige: nada se impide y todo se avisa"""
    p = P(f"{BASE}/avion#sim", 1366, 768, lang="es"); p.fase("antes", 120); d0 = p.js("return JSON.stringify(window.plane.design())"); di(abre(p), "«Cambiar» abre el panel"); cabe(p, "antes"); p.foto("antes_panel_1366"); a = est(p); di(p.js(AVISOS) == [], "con lo del taller, ni un aviso", p.js(AVISOS))
    di(abs(a["m"] - a["m0"]) < 1e-9 and a["cg"] == a["cg0"] and p.js("return document.querySelector('[data-a=eq-vuelve]').disabled"), "sin tocar nada es el avión del taller")
    for D, PP in (("24", "16"), ("2", "1"), ("13,25", "7,4")):
        escribe(p, "D", D); escribe(p, "P", PP); e = est(p); v = p.js(AVISOS); T = e["T"] / 9.80665 * 1000; di(e["k"]["D"] == float(D.replace(",", ".")) and e["k"]["P"] == float(PP.replace(",", ".")) and 0 < T < 20000, f"hélice {D} × {PP}: se pone", [round(T), v]); di(D == "2" or len(v) > 0, f"hélice {D} × {PP}: avisa y no lo impide")
    p.foto("antes_helice_grande"); p.js("document.querySelector('.sq-sug button').click(); return 1"); time.sleep(0.3); di(not any("uema" in x for x in p.js(AVISOS)), "una de las sugeridas no quema nada", p.js(AVISOS))
    escribe(p, "D", 99); di(est(p)["k"]["D"] == 24, "un disparate se queda en el tope"); escribe(p, "D", "hola"); di(p.js("return document.querySelector('[data-k=D]').value") == "24", "letras: no pasa nada")
    escribe(p, "s", 12); v = p.js(AVISOS); di(est(p)["k"]["s"] == 12 and any("12S" in x for x in v), "12 celdas: se puede y avisa con cifras", v); escribe(p, "s", 3); escribe(p, "mah", 5000); g = lista(p, "bateria")["g"]; escribe(p, "bg", 333); di(abs(lista(p, "bateria")["g"] - 333) < 0.6 and g != 333, "peso de la batería a mano", [g, 333]); escribe(p, "mah", 1000); di(lista(p, "bateria")["g"] < 200, "otra capacidad: vuelve el peso calculado")
    n = p.js("return document.querySelector('.sm-eq [data-k=m]').options.length"); di(n > 15, "todos los motores en la lista", n); p.js("const s = document.querySelector('.sm-eq [data-k=m]'); s.value = 'mano'; s.dispatchEvent(new Event('change', { bubbles: true })); return 1"); time.sleep(0.2); escribe(p, "talla", 2826); escribe(p, "kv", 1100); escribe(p, "mg", 61); e = est(p); di(e["k"]["motor"].get("kv") == 1100 and abs(e["k"]["motor"].get("g", 0) - 61) < 0.1, "motor escrito a mano", e["k"]["motor"]); cabe(p, "motor a mano"); p.foto("antes_motor_mano")
    # fuera de sitio, inestable, equilibrar
    p.js("document.querySelector('.sq-todo').scrollTop = 0; return 1"); arrastra(p, "bateria", 400); e = est(p); di(e["margen"] < 0 and p.js("return document.querySelector('.sq-cg').classList.contains('mal')"), "batería en la cola: dice que es inestable", [round(e["margen"], 2), p.js("return document.querySelector('.sq-cg').innerText")]); di(any("no cabe" in x for x in p.js(AVISOS)), "y que ahí no cabe", p.js(AVISOS)); p.foto("antes_inestable")
    p.click("[data-a=eq-equilibra]"); time.sleep(0.4); e = est(p); r = p.js(f"return {E}.Mo.ref"); di(r["cgMin"] - 0.5 <= e["cg"] <= r["cgMax"] + 0.5, "«Equilibrar solo» lo deja en la zona buena", [round(e["cg"], 1), round(r["cgMin"], 1), round(r["cgMax"], 1)])
    x = lista(p, "bateria")["x"]; p.js("document.querySelector('.ch[data-h=bateria] input').focus(); return 1"); p.key("ArrowRight"); time.sleep(0.15); x1 = lista(p, "bateria")["x"]; p.key("ArrowRight", mods=8); time.sleep(0.15); x2 = lista(p, "bateria")["x"]; di(0.4 <= x1 - x <= 1.6 and 9.4 <= x2 - x1 <= 10.6, "flechas: 1 mm, y con Mayús 10", [round(v, 1) for v in (x, x1, x2)])
    di(p.js("return JSON.stringify(window.plane.design())") == d0, "el avión del taller no cambia"); m = est(p)["m"]; time.sleep(0.6)
    p.js("window.simulador.cierra(); return 1"); time.sleep(0.4); p.click("[data-tab=sim]"); p.fase("antes", 60); di(abs(est(p)["m"] - m) < 1e-6, "al volver, se acuerda"); di("tus cambios" in p.js("return document.querySelector('[data-fila=equipo]').innerText"), "y lo dice", p.js("return document.querySelector('[data-fila=equipo]').innerText"))
    abre(p); p.js("document.querySelector('[data-a=eq-vuelve]').click(); return 1"); time.sleep(0.4); e = est(p); di(e["k"] is None and abs(e["m"] - a["m"]) < 1e-9 and e["cg"] == a["cg"], "«Volver a lo del avión» lo deja exacto"); p.pump(); di(not p.errors and not p.failed, "antes de volar: sin errores", (p.errors + p.failed)[:4]); p.fin()


def taller():
    """«Ponerlo en mi avión»: el equipo y la batería pasan al taller en un solo paso, y se deshace"""
    p = P(f"{BASE}/avion#sim", 1920, 960, lang="es"); p.fase("antes", 120); d0 = p.js("return JSON.stringify(window.plane.design())"); abre(p); escribe(p, "D", 9); escribe(p, "P", 6); escribe(p, "mah", 1800); p.click("[data-a=eq-equilibra]"); arrastra(p, "bateria", 12); arrastra(p, "receptor", 40); p.click("[data-a=eq-anade]"); time.sleep(0.4); a = est(p); xb = lista(p, "bateria")["x"]; p.foto("taller_antes_1920"); cabe(p, "1920")
    p.click("[data-a=eq-pon]"); di(p.wait("document.querySelector('.sq-puesto p')", 40), "lo pone"); time.sleep(0.5); t = p.js("return document.querySelector('.sq-puesto').innerText"); di("receptor" in t and "peso" in t, "dice lo que se queda sólo aquí", t); p.foto("taller_puesto_1920")
    d = p.js("return window.plane.design()"); mio = (d.get("assist") or {}).get("mio") or {}; di(mio.get("p") == [9, 6] and (mio.get("b") or [0, 0])[:2] == [3, 1800], "hélice y batería, en el avión", {k: mio.get(k) for k in ("p", "b", "m")}); di(abs(((d.get("balanceLab") or {}).get("battery") or {}).get("x", 0) - xb) < 1, "la batería, en su sitio", [(d.get("balanceLab") or {}).get("battery"), round(xb, 1)])
    import json; d1 = json.loads(d0); di(all(d[k] == d1[k] for k in ("wing", "htail", "vtail", "fuselage")), "las medidas del avión no cambian", d["assist"].get("auto"))
    b = est(p); di(abs(b["m"] - a["m"]) < 0.06, "el simulador sigue volando casi lo mismo", [round(a["m"], 3), round(b["m"], 3), round(a["cg"], 1), round(b["cg"], 1)]); di(b["k"] is None and "extra" in (b["cam"] or {}) and "bateria" not in b["cam"], "y sólo quedan como cambios los que el taller no guarda", b["cam"])
    p.click("[data-a=eq-deshaz]"); time.sleep(0.5); p.wait(f"!{E}.u.recarga", 40); time.sleep(0.3); q = p.js("return JSON.stringify(window.plane.design())"); di(q == d0, "«Deshacer» deja el taller como estaba"); c = est(p); di(c["k"] and c["k"]["D"] == 9 and abs(c["m"] - a["m"]) < 0.002, "y aquí siguen los cambios", [round(c["m"], 3), round(a["m"], 3)]); p.pump(); di(not p.errors and not p.failed, "taller: sin errores", (p.errors + p.failed)[:4]); p.fin()


def tipos():
    """ala volante, reactor, velero, bimotor y biplano, y en foamboard y balsa"""
    p = P(f"{BASE}/avion#sim", 1366, 768, lang="en"); p.fase("antes", 120)
    for t in os.environ.get("TIPOS", "fw_zagi,jet_edf,glider,twin,biplane").split(","):
        p.click("#sim [data-a=avion]"); elige(p, t); p.fase("carga", 20); p.fase("antes", 90); abre(p); time.sleep(0.4); a = est(p); di(p.js(AVISOS) == [], f"{t}: con lo suyo, ni un aviso", p.js(AVISOS)); cabe(p, t); p.foto(f"tipo_{t}"); arrastra(p, "bateria", -30); arrastra(p, "receptor", 60); b = est(p); di(b["cg"] != a["cg"] and b["cg"] == b["cg"], f"{t}: se mueven los pesos", [round(a["cg"], 1), round(b["cg"], 1)])
        k = p.js(f"return {E}.u.k0"); escribe(p, "s", k["s"] + 1); c = est(p); di(c["T"] > a["T"] and c["m"] > a["m"], f"{t}: una celda más", [round(a["T"], 1), round(c["T"], 1)]); p.click(".sm-eq footer .u-cta"); p.click("#sim [data-seg=empezar] [data-v=vuelo]"); p.click("#sim .sm-panel [data-a=volar]"); time.sleep(1); p.toque("KeyE", "e"); arrastra(p, "bateria", 25); d = est(p); di(d["f"] == "vuela" and not d["roto"] and d["V"] == d["V"], f"{t}: vuela y cambia volando", [round(d["V"], 1), round(d["alt"], 1)]); p.foto(f"tipo_{t}_vuela")
        p.toque("KeyE", "e"); p.toque("KeyP", "p"); p.click("#sim .sm-panel [data-a=antes]"); time.sleep(0.3)
    for m in ("foamboard", "balsa"):
        p.click("#sim [data-a=taller]"); time.sleep(0.5); p.click(f"#fab-sel [data-fab={m}]"); time.sleep(0.4); p.click("[data-tab=sim]"); p.fase("antes", 90); abre(p); a = est(p); di(abs(a["m"] - a["m0"]) < 1e-9, f"{m}: los cambios eran del otro material"); arrastra(p, "bateria", 40); escribe(p, "D", 11); b = est(p); di(b["cg"] != a["cg"] and b["m"] >= a["m"], f"{m}: hélice y batería", [round(a["m"], 3), round(b["m"], 3), round(a["cg"], 1), round(b["cg"], 1)]); p.click("[data-a=eq-cierra]")
    p.pump(); di(not p.errors and not p.failed, "tipos: sin errores", (p.errors + p.failed)[:4]); p.fin()


TOT = "const tot = (B) => { const l = B.ballast > 0.5 ? B.ballast : B.aft > 0.5 ? B.aft : 0; return [B.M + (B.wood ? 0 : l), l ? B.cg : B.cgGot, l, B.xBest]; }, P = window.plane, espera = (ms) => new Promise((r) => setTimeout(r, ms)), listo = async () => { await espera(200); for (let i = 0; i < 900; i++) { const B = P.balance(); if (P.ready() && B && !B.wait && !P.balsa.state().busy) break; await espera(100); } await espera(600); }; "
AHORA = f"const u = {E}.u, q = (i) => u.r.lista.find((x) => x.id === i).g; return [u.r.masa * 1000, u.r.cg, q('plomo'), u.r.lista.find((x) => x.id === 'bateria').x]"


def pide(p, m, t=120):
    """toca un material y espera a que el avión que vuela lo lleve"""
    p.click(f".sm-eq [data-mat={m}]"); ok = p.wait(f"!{E}.u.espera && !{E}.u.sucio && document.querySelector('.sm-eq [data-mat={m}]').getAttribute('aria-pressed') === 'true'", t); time.sleep(0.12); return ok


def selector(p, que):
    """los seis en una fila y el marcado se lee, también con el ratón encima"""
    r = p.js("""const B = [...document.querySelectorAll('.sm-eq [data-mat]')], c = getComputedStyle(B.find((b) => b.getAttribute('aria-pressed') === 'true')); return [B.length, new Set(B.map((b) => Math.round(b.getBoundingClientRect().top))).size, c.color, c.backgroundColor, Math.min(...B.map((b) => b.getBoundingClientRect().height))]"""); lum = lambda s: sum(float(x) for x in s[s.index("(") + 1:-1].split(",")[:3]); di(r[0] == 6 and r[1] == 1 and abs(lum(r[2]) - lum(r[3])) > 300, f"{que}: seis materiales en una fila, y se lee el marcado", r)


def dice(p): return p.js("return document.querySelector('.sm-eq .sq-dice').innerText.trim()")


def material():
    """el mismo avión en foamboard, balsa, LW-PLA, PLA, PETG y ABS: pesa lo que dice el taller, también volando"""
    p = P(f"{BASE}/avion", 1366, 768, lang="es")
    for t in os.environ.get("MATS", "trainer,fw_zagi,jet_edf").split(","):      # el taller, con sus medidas quietas (en automático rehace el avión para cada peso)
        p.js(TOT + f"const g = document.querySelector('#gal'); if (g.open) g.close(); P.method('print3d'); P.gallery.model('{t}'); await espera(1500); const d = P.gallery.model('{t}'); for (const k of ['wing', 'wing2', 'htail', 'vtail', 'fuselage', 'power', 'gear', 'cg', 'mass', 'cuts']) d.assist.auto[k] = false; P.load(d); await listo(); return 1")
        p.js("window.simulador.abre(); return 1"); p.fase("antes", 120); abre(p); p.js("document.querySelector('[data-a=eq-vuelve]').click(); return 1"); time.sleep(0.2); a = p.js(AHORA); di(p.js("return document.querySelector('.sm-eq [data-mat][aria-pressed=true]').dataset.mat") == "lwpla", f"{t}: marcado el del taller"); R = {}
        for m in ("pla", "petg", "abs", "foamboard", "balsa"):
            x0 = p.js(AHORA)[3]; ok = pide(p, m); b = p.js(AHORA); di(ok and abs(b[3] - x0) < 0.06, f"{t}, {m}: la batería no se mueve", [round(x, 1) for x in b]); R[m] = b
            if m != "abs": p.js("document.querySelector('.sq-peso [data-a=eq-equilibra]').click(); return 1"); time.sleep(0.2); R[m] = [b[0], p.js(AHORA)[1], b[2], p.js(AHORA)[3]]
        di(R["abs"][0] < R["pla"][0] and R["abs"][0] > a[0], f"{t}: ABS entre LW-PLA y PLA", [round(x) for x in (a[0], R["abs"][0], R["pla"][0])]); di(pide(p, "lwpla"), f"{t}: y de vuelta"); p.js("document.querySelector('.sq-peso [data-a=eq-equilibra]').click(); return 1"); time.sleep(0.2); b = p.js(AHORA); di(abs(b[0] - a[0]) < 1.2 and abs(b[1] - a[1]) < 0.6, f"{t}: como al principio", [a, b])
        p.js("document.querySelector('[data-a=eq-vuelve]').click(); window.simulador.cierra(); return 1"); time.sleep(0.6)
        T = p.js(TOT + "const d0 = P.design(), o = {}; for (const m of ['pla', 'petg']) { P.load(d0); await listo(); P.set('print.material', m); await listo(); o[m] = tot(P.balance()); } for (const m of ['foamboard', 'balsa']) { P.load(d0); await listo(); P.method(m); await listo(); o[m] = tot(P.balance()); } P.load(d0); await listo(); return o")
        for m, q in T.items(): di(abs(q[0] - R[m][0]) < 0.3 and abs(q[2] - R[m][2]) < 0.3 and abs(q[1] - R[m][1]) < 0.5, f"{t}, {m}: peso, plomo y centro del taller", [[round(x, 1) for x in q], [round(x, 1) for x in R[m]]])
    p.pump(); di(not p.errors and not p.failed, "materiales: sin errores", (p.errors + p.failed)[:4]); p.fin()


def matvuelo():
    """el material en pleno vuelo, lo que se recuerda y «Ponerlo en mi avión»"""
    p = P(f"{BASE}/avion#sim", 1366, 768, lang="es"); p.fase("antes", 120); d0 = p.js("return JSON.stringify(window.plane.design())"); p.click("#sim [data-seg=empezar] [data-v=vuelo]"); p.click("#sim .sm-panel [data-a=volar]"); p.fase("vuela", 5); time.sleep(0.8); p.toque("KeyE", "e"); a = est(p); L0 = lista(p, "bateria")["x"]
    p.js(f"""const u = {E}.u, M = window.__m = []; const mide = () => {{ if (window.__fin) return; const A = u.esc.a, v = A.raiz.localToWorld(A.G.position.clone()); M.push([performance.now(), v.x, v.y, v.z, u.E.V, u.E.bateria, u.E.gas, u.f, u.espera || '']); requestAnimationFrame(mide); }}; requestAnimationFrame(mide); return 1""")
    p.js("const f = window.fetch; window.fetch = async (u, o) => { if (/plane\\/foam$/.test(String(u))) await new Promise((r) => setTimeout(r, 900)); return f(u, o); }; return 1")
    di(pide(p, "petg"), "PETG volando"); b = est(p); C = p.js(CIFRAS); di(b["f"] == "vuela" and b["m"] > a["m"] * 1.2 and C["g"][1].startswith("antes") and C["vmin"][1].startswith("antes"), "pesa más y dice antes → ahora", [C["g"], C["vmin"], dice(p)]); di("Plomo" in dice(p), "y dice el plomo que cambió", dice(p)); cabe(p, "PETG volando"); time.sleep(0.2); selector(p, "volando"); p.foto("mat_petg_vuela_es")
    p.click(".sm-eq [data-mat=foamboard]"); time.sleep(0.35); e0 = est(p); di("Calculando" in dice(p) and e0["f"] == "vuela" and e0["m"] == b["m"], "mientras llegan los planos, «Calculando…» y sigue volando", dice(p)); p.foto("mat_calculando_es"); di(p.wait(f"!{E}.u.espera && !{E}.u.sucio", 120), "llegan"); time.sleep(0.15); c = est(p); di(c["m"] < a["m"] * 0.8 and c["f"] == "vuela" and c["t"] > e0["t"] and lista(p, "plomo")["g"] < 0.5 and abs(lista(p, "bateria")["x"] - L0) < 0.06, "foamboard volando: más ligero, sin su plomo y con la batería donde estaba", [round(a["m"], 3), round(c["m"], 3), dice(p)]); p.foto("mat_foam_vuela_es")
    p.js("window.__fin = 1; return 1"); s = p.js("""const M = window.__m; let mx = 0, bat = 0, gas = 0, para = 0; for (let i = 1; i < M.length; i++) { const dt = Math.min(0.05, (M[i][0] - M[i - 1][0]) / 1000), d = Math.hypot(M[i][1] - M[i - 1][1], M[i][2] - M[i - 1][2], M[i][3] - M[i - 1][3]); mx = Math.max(mx, d - Math.max(M[i][4], M[i - 1][4]) * dt * 1.6 - 0.02); bat = Math.max(bat, Math.abs(M[i][5] - M[i - 1][5])); gas = Math.max(gas, Math.abs(M[i][6] - M[i - 1][6])); para += M[i][7] !== 'vuela'; } return [mx, bat, gas, para, M.length]"""); di(s[0] < 0.10 and s[1] < 0.02 and s[2] < 0.12 and s[3] == 0, "sin saltos: sitio, batería y gas siguen", [round(x, 4) for x in s]); di(c["ms"] < 16, "cabe en un cuadro", round(c["ms"], 1))
    p.click(".sq-dice [data-a=eq-equilibra]"); time.sleep(0.3); r = p.js(f"return {E}.Mo.ref"); c = est(p); di(r["cgMin"] - 0.5 <= c["cg"] <= r["cgMax"] + 0.5, "«Equilibrar solo», ahí mismo", round(c["cg"], 1)); p.toque("KeyP", "p"); p.fase("pausa", 3); t0 = est(p); di(pide(p, "abs") and "sólo en el simulador" in dice(p), "ABS, en pausa", dice(p)); t1 = est(p); di(t1["t"] == t0["t"] and t1["bat"] == t0["bat"] and t1["f"] == "pausa" and t1["m"] > t0["m"], "la pausa sigue en pausa y pesa lo nuevo"); cabe(p, "ABS en pausa"); p.foto("mat_abs_pausa_es"); z = lista(p, "bateria")["x"]
    di(p.js("return JSON.stringify(window.plane.design())") == d0, "el avión del taller no cambia"); escribe(p, "D", 9); k = est(p); di(k["k"] and k["k"]["D"] == 9 and k["T"] < t1["T"] and abs(k["m"] - t1["m"]) < 0.02, "ABS y otra hélice a la vez", round(k["m"], 3)); g = est(p)["m"]; time.sleep(0.6)
    p.js("window.simulador.cierra(); return 1"); time.sleep(0.4); p.click("[data-tab=sim]"); p.fase("antes", 90); x = p.js("return document.querySelector('[data-fila=equipo]').innerText"); di(abs(est(p)["m"] - g) < 1e-3 and "ABS" in x, "se recuerda por avión, y lo dice", [round(g, 4), round(est(p)["m"], 4), x]); abre(p); di(p.js("return document.querySelector('[data-mat=abs]').getAttribute('aria-pressed')") == "true" and abs(lista(p, "bateria")["x"] - z) < 0.06, "con su batería")
    p.js("document.querySelector('[data-a=eq-vuelve]').click(); return 1"); time.sleep(0.4); q = est(p); di(abs(q["m"] - a["m0"]) < 1e-9 and abs(q["cg"] - a["cg0"]) < 1e-6 and p.js("return document.querySelector('[data-mat=lwpla]').getAttribute('aria-pressed')") == "true", "«Volver a lo del avión» devuelve también el material"); pide(p, "abs"); di(p.js("return document.querySelector('[data-a=eq-pon]').disabled"), "sólo ABS: no hay nada que poner en el taller")
    for m in ("pla", "foamboard", "balsa"):
        p.js("document.querySelector('[data-a=eq-vuelve]').click(); return 1"); time.sleep(0.3); pide(p, m); p.js("document.querySelector('.sq-peso [data-a=eq-equilibra]').click(); return 1"); time.sleep(0.3); a = est(p); k0 = p.js(f"return {E}.u.k0"); p.click("[data-a=eq-pon]"); di(p.wait("document.querySelector('.sq-puesto p')", 90), f"{m}: lo pone en el taller"); time.sleep(0.4); d = p.js("return window.plane.design()"); b = est(p); k1 = p.js(f"return {E}.u.k0"); t = p.js("return document.querySelector('.sq-puesto').innerText")
        di(((d.get("build") or {}).get("method") or "print3d") == (m if m != "pla" else "print3d") and (m != "pla" or d["print"]["material"] == "pla") and p.js("return window.plane.method()") == (m if m != "pla" else "print3d"), f"{m}: método y filamento", t); j = __import__("json").loads(d0); di(all(d[i] == j[i] for i in ("wing", "htail", "vtail", "fuselage")), f"{m}: las mismas medidas"); di(all(k0[i] == k1[i] for i in ("s", "mah", "D", "P")) and abs(b["T"] / a["T"] - 1) < 0.02, f"{m}: el mismo equipo", [k0["mah"], k1["mah"], round(a["T"], 2), round(b["T"], 2)]); di(abs(b["m"] / a["m"] - 1) < 0.001 and abs(b["cg"] - a["cg"]) < 0.3, f"{m}: vuela lo mismo", [round(a["m"], 3), round(b["m"], 3), round(a["cg"], 1), round(b["cg"], 1)]); p.foto(f"mat_puesto_{m}")
        p.click("[data-a=eq-deshaz]"); time.sleep(0.5); p.wait(f"!{E}.u.recarga", 60); time.sleep(0.4); di(p.js("return JSON.stringify(window.plane.design())") == d0 and p.js(f"return {E}.u.mat && {E}.u.mat.id") == m, f"{m}: «Deshacer» deja el taller como estaba, y aquí sigue"); 
    p.pump(); di(not p.errors and not p.failed, "material volando: sin errores", (p.errors + p.failed)[:4]); p.fin()
    p = P(f"{BASE}/avion", 1366, 768, lang="en"); p.js("const P = window.plane, d = P.design(); d.fuselage.twin = { on: true, y: 120 }; P.load(d); return 1"); time.sleep(2); p.settle(); n = p.js("return window.plane.balsa.support()"); p.js("window.simulador.abre(); return 1"); p.fase("antes", 120); abre(p); di(not n["ok"] and p.js("return document.querySelector('[data-mat=balsa]').disabled"), "un avión que no sale en balsa: opción apagada", [n, dice(p)]); di(dice(p).startswith("Balsa: ") and p.js("return window.i18n.t(" + __import__("json").dumps(n["why"][0]["msg"]) + ")") in dice(p), "con el motivo que da el taller, en inglés", dice(p)); cabe(p, "sin balsa, en"); p.foto("mat_sin_balsa_en"); p.pump(); di(not p.errors, "sin balsa: sin errores", p.errors[:3]); p.fin()


def matpone():
    """puesto en el taller pesa, gira y se dibuja igual (un biplano, que en balsa lleva otros alerones); y con el servidor lento se puede volar mientras llegan los planos"""
    p = P(f"{BASE}/avion", 1366, 768, lang="es"); t = "biplane"; p.js(TOT + f"const g = document.querySelector('#gal'); if (g.open) g.close(); P.method('print3d'); P.gallery.model('{t}'); await espera(1200); P.load(P.gallery.model('{t}')); await listo(); window.simulador.abre(); return 1"); p.fase("antes", 120); abre(p); time.sleep(0.4); I = f"return {E}.Mo.I.slice(0, 3)"
    for m in ("petg", "balsa"):
        p.js("document.querySelector('[data-a=eq-vuelve]').click(); return 1"); time.sleep(0.3); pide(p, m); p.js("document.querySelector('.sq-peso [data-a=eq-equilibra]').click(); return 1"); time.sleep(0.3); a, i = est(p), p.js(I); p.click("[data-a=eq-pon]"); p.wait("document.querySelector('.sq-puesto p')", 120); time.sleep(0.6); b, j = est(p), p.js(I)
        di(abs(b["m"] / a["m"] - 1) < 0.001 and abs(b["cg"] - a["cg"]) < 0.3, f"{t}, {m}: en el taller pesa lo mismo", [round(a["m"], 4), round(b["m"], 4)]); di(all(abs(y / x - 1) < 0.05 for x, y in zip(i, j)), f"{t}, {m}: y le cuesta lo mismo girar", [[round(x, 4) for x in i], [round(x, 4) for x in j]]); p.pump(); di(not p.errors, f"{t}, {m}: el dibujo no se para", p.errors[:1])
        p.click("[data-a=eq-deshaz]"); time.sleep(0.5); p.wait(f"!{E}.u.recarga", 60); time.sleep(0.4)
    p.fin()
    p = P(f"{BASE}/avion#sim", 1366, 768, lang="es"); p.fase("antes", 120); abre(p); m0 = est(p)["m"]; pide(p, "foamboard"); m = est(p)["m"]; time.sleep(0.6)
    p.ws.call("Page.addScriptToEvaluateOnNewDocument", source="(() => { const f = window.fetch; window.fetch = async (a, o) => { if (/plane\\/foam$/.test(String(a))) await new Promise((r) => setTimeout(r, 14000)); return f(a, o); }; })()"); p.ws.call("Page.reload"); time.sleep(1.5); t0 = time.time(); di(p.fase("antes", 60) and abs(est(p)["m"] - m0) < 1e-3, "recargar con el servidor lento: no se queda esperando", round(time.time() - t0, 1)); abre(p); time.sleep(0.3); di("Calculando" in dice(p), "lo dice", dice(p)); p.click(".sm-eq footer .u-cta"); time.sleep(0.2); p.click("#sim [data-seg=empezar] [data-v=vuelo]"); p.click("#sim .sm-panel [data-a=volar]"); di(p.fase("vuela", 5), "y se vuela"); di(p.wait(f"{E}.u.mat && Math.abs({E}.Mo.masa - {m}) < 0.001", 30) and est(p)["f"] == "vuela", "al llegar los planos, cambia en vuelo", round(est(p)["m"], 3)); p.pump(); di(not p.errors, "servidor lento: sin errores", p.errors[:3]); p.fin()


def telefono(w, h, lang):
    p = P(f"{BASE}/avion#sim", w, h, mobile=True, lang=lang); n = f"{w}×{h} {lang}"; p.fase("antes", 120); p.js("document.querySelector('#sim .sm-panel [data-a=equipo]').click(); return 1"); time.sleep(0.5); cabe(p, n + " pesos"); p.foto(f"tel_pesos_{w}_{lang}")
    pide(p, "abs"); cabe(p, n + " ABS"); p.foto(f"tel_abs_{w}_{lang}"); di(pide(p, "foamboard") and "Foamboard" in p.js("return document.querySelector('.sm-eq [data-mat][aria-pressed=true]').innerText"), f"{n}: el material, con el dedo", dice(p)); cabe(p, n + " foamboard"); time.sleep(0.2); selector(p, n); p.foto(f"tel_foam_{w}_{lang}"); p.js("document.querySelector('[data-a=eq-vuelve]').click(); return 1"); time.sleep(0.3)
    r = p.rect(".ch[data-h=bateria]"); a = est(p); p.touch_drag(r[0], r[1], r[0] + 50, r[1]); time.sleep(0.3); b = est(p); di(b["cg"] > a["cg"] + 1, f"{n}: la batería se arrastra con el dedo", [round(a["cg"], 1), round(b["cg"], 1)]); p.click(".sq-tabs [data-t=equipo]"); time.sleep(0.3); cabe(p, n + " hélice"); p.click("[data-q=D][data-s='1']"); time.sleep(0.2); di(est(p)["k"] is not None, f"{n}: otra hélice con +"); p.foto(f"tel_helice_{w}_{lang}")
    p.click("[data-a=eq-cierra]"); time.sleep(0.3); p.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click(); return 1"); p.click("#sim .sm-panel [data-a=volar]"); time.sleep(1); p.foto(f"tel_vuela_{w}_{lang}"); p.click("#sim .sm-bot [data-a=equipo]"); time.sleep(0.4); di(est(p)["f"] == "pausa", f"{n}: en vuelo, abre en pausa"); cabe(p, n + " pausa"); p.foto(f"tel_pausa_{w}_{lang}")
    p.click("[data-a=eq-cierra]"); time.sleep(0.3); p.click("#sim .sm-panel [data-a=seguir]"); time.sleep(0.4); e = est(p); di(e["f"] == "vuela" and p.js("return document.querySelector('.sm-eq').hidden"), f"{n}: y sigue"); p.pump(); di(not p.errors and not p.failed, f"{n}: sin errores", (p.errors + p.failed)[:4]); p.fin()


if __name__ == "__main__":
    urllib.request.urlopen(BASE + "/avion", timeout=20).read(); que = os.environ.get("QUE", "vuelo,antes,taller,tipos,material,matvuelo,matpone,telefono").split(",")
    for f in (vuelo, antes, taller, tipos, material, matvuelo, matpone):
        if f.__name__ in que:
            try: f()
            except Exception as x: di(False, f"{f.__name__}: se paró", repr(x)[:300])
    if "telefono" in que:
        for a in ((390, 844, "es"), (844, 390, "en"), (390, 844, "en"), (844, 390, "es")): telefono(*a)
    print(f"\n{B.hechas - len(B.mal)} de {B.hechas} bien" + (": MAL " + "; ".join(B.mal) if B.mal else "")); sys.exit(1 if B.mal else 0)

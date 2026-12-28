"""Simulador, volar con amigos, de punta a punta: el servidor público de verdad y TRES navegadores de verdad (uno, un teléfono acostado) en la misma sala, cada uno con otro avión.
  python docs/avion/tests/test_sim_multi.py [carpeta de capturas]        QUE=vuelo,cambios,reinicio   (cada parte, un minuto largo; se pueden correr a la vez)
Arranca y cierra su propio servidor (puerto libre entre 8210 y 8229, datos en una carpeta temporal) y sus navegadores. Nada va fingido, salvo quién pilota: un piloto automático (u.piloto).
La medida importante: se escucha lo que SALE por el WebSocket de una página (los 40 bytes, leídos aquí con struct, no con sim_red.js) y se compara con la posición, el giro y los mandos
del avión DIBUJADO en las otras (su matriz en three.js, pasada aquí a norte-este-abajo). Las horas de los navegadores son las del mismo PC: la que lleva escrita cada envío, y la del cuadro en que se dibuja (no la de cuando el PC llegó a pintarlo); el retraso se busca, segundo a segundo, como el que mejor cuadra."""
import base64, json, math, os, shutil, signal, socket, struct, subprocess, sys, tempfile, time, urllib.request
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__)); WEB = os.path.abspath(os.path.join(AQUI, "..", "..", "..")); sys.path.insert(0, AQUI)
from ui_cdp import Page

FOTOS = sys.argv[1] if len(sys.argv) > 1 else None
E = "window.simulador.ui.estado()"
mal, n = [], 0
# lo que sale por el cable, con la hora de la página; se engancha antes de que cargue nada
CABLE = """navigator.getGamepads = () => []; try { const o = JSON.parse(localStorage['mech3d.sim'] || '{}'); if (!('asi' in o)) { o.asi = 1; localStorage['mech3d.sim'] = JSON.stringify(o); } } catch (e) {}
  window.__cable = []; { const f = WebSocket.prototype.send; WebSocket.prototype.send = function (b) { if (b instanceof ArrayBuffer) { const L = window.__cable; L.push([performance.timeOrigin + (b.byteLength === 40 ? new DataView(b).getUint32(4, true) : performance.now()), [...new Uint8Array(b)]]); if (L.length > 4000) L.shift(); } return f.call(this, b); }; }"""
# piloto automático: da vueltas a su altura, balanceándose y con timón para que todo se mueva. Y un registro de cada cuadro ya pintado: mis mandos, y cada avión ajeno tal como quedó en la escena
PILOTO = """const u = window.simulador.ui.estado().u, S = u.S, h0 = u.E.alt, gas = Math.min(1, (S.inicio && S.inicio.gas || 0.5) * 1.35), K = (v, t = 1) => Math.max(-t, Math.min(t, v)), D = 180 / Math.PI;
  u.piloto = (e, m) => { const [w, x, y, z] = e.q, fi = Math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)), th = Math.asin(K(2 * (w * y - x * z))), t = e.t + %f, baja = h0 - e.alt, q = %f * (0.55 + 0.28 * Math.sin(1.3 * t)) * (1 - 0.6 * K(Math.max(0, baja - 1) / 4));
    return { thr: Math.min(1, gas + 0.12 * Math.max(0, baja)), ail: K(1.4 * (q - fi) - 0.18 * e.w[0]), ele: K(0.06 * baja + 0.12 * e.vel[2] - 1.2 * th - 0.25 * e.w[1] + 0.5 * (1 / Math.cos(K(fi, 1.1)) - 1)), rud: K(0.35 * Math.sin(0.9 * t)) }; };
  if (!u.__reg) { u.__reg = true; const f = u.esc.pinta; u.esc.pinta = (...a) => { f(...a); const T = performance.timeOrigin + document.timeline.currentTime, g = (A) => Object.fromEntries(A.mandos.map((c) => [c.id, +c.g.toFixed(2)])), o = {}; for (let id = 0; id < 8; id++) { const A = u.esc.otros.avion(id); if (A && A.raiz.visible) o[id] = [A.raiz.position.toArray(), A.raiz.quaternion.toArray(), g(A)]; }
    const R = window.__reg ||= []; R.push([T, u.f, g(u.esc.a), o]); if (R.length > 3000) R.shift(); }; } return 1"""


# qué avión es: lo que mide dibujado (largo, ala y alto, en mm) y sus mandos. (El ala sola no basta: dos aviones distintos pueden medir lo mismo)
FORMA = "const forma = (A) => [['x', 'y', 'z'].map((k) => Math.round(A.caja.max[k] - A.caja.min[k])), A.mandos.map((c) => c.id).sort().join()];"


def igual(a, b):
    """¿el mismo avión? La malla de los demás es algo más basta: hasta 12 mm de diferencia"""
    return bool(a and b) and a[1] == b[1] and all(abs(x - y) <= 12 for x, y in zip(a[0], b[0]))


def de_cada_uno(L, ids):
    """(ok, formas): en cada pantalla, cada id lleva el avión de su dueño y no el de otro"""
    V = {i: x.forma() for i, x in zip(ids, L)}; ve = [x.formas_de() for x in L]
    return all(set(v) == {str(k) for k in V if k != i} and all(igual(v[str(k)], V[j]) == (k == j) for k in V if k != i for j in V) for i, v in zip(ids, ve)), [V, ve]


def di(ok, que, x=""):
    global n
    n += 1
    if not ok: mal.append(que)
    print(("bien  " if ok else "MAL   ") + que + (f"  · {x}" if x not in ("", None) else ""), flush=True)


class Web:
    """la web pública, tal como arranca en su servidor, en un puerto nuestro"""
    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="multi-"); self.p = None
        for q in range(8210, 8230):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", q)) and not os.path.exists(l := f"/tmp/mech3d-multi-{q}"): self.port, self.lock = q, l; open(l, "w").close(); break
        else: sys.exit("no hay un puerto libre entre 8210 y 8229")
        self.url = f"http://127.0.0.1:{self.port}"; self.abre()

    def abre(self):
        env = {**os.environ, "MECH3D_WORK": self.tmp + "/w", "MECH3D_DATA": self.tmp + "/d", "MECH3D_TRUST_PROXY": "1", "PORT": str(self.port), "HOST": "127.0.0.1", "PYTHONDONTWRITEBYTECODE": "1"}
        self.p = subprocess.Popen([sys.executable, "-m", "app.public"], cwd=WEB, env=env, stdout=open(self.tmp + "/log.txt", "a"), stderr=subprocess.STDOUT)
        for _ in range(600):
            try: urllib.request.urlopen(self.url + "/healthz", timeout=2).read(); return
            except OSError: time.sleep(0.1)
        sys.exit("la web no arranca: " + open(self.tmp + "/log.txt").read()[-800:])

    def para(self):
        self.p.send_signal(signal.SIGTERM)
        try: self.p.wait(15)
        except subprocess.TimeoutExpired: self.p.kill(); self.p.wait()

    def cierra(self): self.para(); shutil.rmtree(self.tmp, ignore_errors=True); os.path.exists(self.lock) and os.remove(self.lock)


class P(Page):
    def __init__(self, url, w=1366, h=768, **k): self._u = url; super().__init__("about:blank", w, h, **k)

    def goto(self, url):
        if url == "about:blank": self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=CABLE); url = self._u
        return super().goto(url)

    def fase(self, f, t=90): return self.wait(f"window.simulador && window.simulador.ui && {E} && {E}.f === '{f}'", t)
    def en(self, e="dentro", t=25): return self.wait(f"window.simulador && window.simulador.ui && {E} && {E}.sala && {E}.sala.estado === '{e}'", t)
    def sala(self): return self.js(f"return {E}.sala")
    def ven(self, nombres, t=20): return self.wait(f"{E}.sala && JSON.stringify([...{E}.sala.nombres].sort()) === {json.dumps(json.dumps(sorted(nombres), ensure_ascii=False, separators=(',', ':')))}", t)
    def formas(self, k, t=40): return self.wait(f"{E}.u.esc.otros.info().length === {k} && {E}.u.esc.otros.info().every((x) => x.lista && !x.mal)", t)
    def nombre(self, s): self.js(f"const i = document.querySelector('#sim [data-sl=nombre]'); i.value = {json.dumps(s)}; i.dispatchEvent(new Event('input', {{ bubbles: true }})); return 1")
    def vuela(self, fase=0.0, lado=1): self.js("document.querySelector('#sim [data-seg=empezar] [data-v=vuelo]').click(); document.querySelector('#sim .sm-panel [data-a=volar]').click(); return 1"); self.fase("vuela", 8); self.js(PILOTO % (fase, lado))
    def forma(self): return self.js(f"const A = {E}.u.esc.a; {FORMA} return forma(A)")
    def formas_de(self): return self.js("const o = {}; %s for (let i = 0; i < 8; i++) { const A = %s.u.esc.otros.avion(i); if (A) o[i] = A.caja ? forma(A) : null; } return o" % (FORMA, E))
    def ventana(self, e): w = self.ws.call("Browser.getWindowForTarget")["result"]["windowId"]; self.ws.call("Browser.setWindowBounds", windowId=w, bounds={"windowState": e}); return self.wait(f"document.visibilityState === '{'hidden' if e == 'minimized' else 'visible'}'", 5)

    def avion(self, tipo):
        """el taller con ese avión, de designs/ (window.plane.template() con un nombre que no conoce pone el entrenador sin decir nada: así, los tres volaban el mismo)"""
        D = json.load(open(os.path.join(AQUI, "designs", tipo + ".json")))["designs"]; d = list(D.values())[0] if isinstance(D, dict) else D[0]; d = d.get("design", d); q = f"window.plane.load({json.dumps(d)})"
        self.js(f"window.plane.gallery.close(); {q}; return 1"); time.sleep(1.2); self.settle(); hay = self.js("const d = window.plane.design(); return [d.type, d.wing.span, d.name]"); assert hay[:2] == [d.get("type", "classic"), d["wing"]["span"]], (tipo, hay)

    def foto(self, x):
        if not FOTOS: return
        os.makedirs(FOTOS, exist_ok=True); r = self.ws.call("Page.captureScreenshot", format="jpeg", quality=74); open(os.path.join(FOTOS, x + ".jpg"), "wb").write(base64.b64decode(r["result"]["data"]))

    def fin(self, que, corte=False):
        """corte: el servidor se paró a propósito, y el navegador apunta esos intentos de conexión"""
        self.pump(); e = [x for x in self.errors if not (corte and ("/api/fly" in x or "ERR_CONNECTION" in x))]; f = [x for x in self.failed if not (corte and "/api/fly" in x)]; di(not e and not f, que + ": sin errores en la consola", (e + f)[:3] or ""); self.close()


# ------------------------------------------------------------------ las cuentas
def gira(q, v):
    """v girado por q = [w, x, y, z]"""
    w, x, y, z = q; a = (y * v[2] - z * v[1], z * v[0] - x * v[2], x * v[1] - y * v[0]); a = [2 * c for c in a]
    return [v[0] + w * a[0] + y * a[2] - z * a[1], v[1] + w * a[1] + z * a[0] - x * a[2], v[2] + w * a[2] + x * a[1] - y * a[0]]


def lee(b):
    t, ban, seq, ms, x, y, z, *r = struct.unpack("<BBHI3f4h3h4bBB", bytes(b)); q = [v / 32767 for v in r[:4]]; return {"ban": ban, "seq": seq, "pos": [x, y, z], "q": q, "vel": [v / 100 for v in r[4:7]], "ail": r[7] / 127, "ele": r[8] / 127, "rud": r[9] / 127}


def entre(L, t, i=[0]):
    """(k, u) para que t caiga entre L[k] y L[k + 1]"""
    a, b = 0, len(L) - 1
    if t < L[0][0] or t >= L[b][0]: return None
    while b - a > 1:
        m = (a + b) // 2
        if L[m][0] <= t: a = m
        else: b = m
    return a, (t - L[a][0]) / max(1e-6, L[b][0] - L[a][0])


def pose(L, t):
    k = entre(L, t)
    if not k: return None
    (a, b), u, h = (L[k[0]][1], L[k[0] + 1][1]), k[1], (L[k[0] + 1][0] - L[k[0]][0]) / 1000
    pos = [(2*u**3 - 3*u*u + 1) * a["pos"][i] + (u**3 - 2*u*u + u) * h * a["vel"][i] + (3*u*u - 2*u**3) * b["pos"][i] + (u**3 - u*u) * h * b["vel"][i] for i in range(3)]      # (entre dos envíos, la curva que pasa por los dos con su velocidad)
    s = -1 if sum(x * y for x, y in zip(a["q"], b["q"])) < 0 else 1; q = [(1 - u) * x + s * u * y for x, y in zip(a["q"], b["q"])]; l = math.sqrt(sum(v * v for v in q)); return pos, [v / l for v in q]


pct = lambda L, p: sorted(L)[min(len(L) - 1, int(p * len(L)))] if L else 1e9
grados = lambda a, b: math.degrees(math.acos(max(-1, min(1, sum(x * y for x, y in zip(a, b))))))


def compara(de, a, ident, que, seg=6):
    """lo que mandó «de» frente a lo que «a» dibujó con ese id"""
    sale = [[t, lee(b)] for t, b in de["cable"]]; sale = [x for x in sale if x[1]["ban"] & 1]; fin = a["reg"][-1][0]; V = [r for r in a["reg"] if r[0] > fin - 1000 * seg and str(ident) in r[3]]; suyos = [[r[0], r[2]] for r in de["reg"]]
    ep, eg, em, D, vm, amp, rec = [], [], [], [], [], 0, 0
    if len(V) < 40 or len(sale) < 20: di(False, que + ": no hay bastantes cuadros", [len(V), len(sale)]); return None
    v = []
    for r in V:
        p, q, g = r[3][str(ident)]; w = [q[3], q[0], q[1], q[2]]; ned = lambda c: [c[1], c[0], -c[2]]; v.append((r[0], ned(p), ned(gira(w, [-1, 0, 0])), ned(gira(w, [0, 1, 0])), g))      # three.js: x este, y norte, z arriba; el avión se dibuja con el morro hacia −x y el ala derecha hacia +y
    for k in range(int(seg)):
        W = [x for x in v if fin - 1000 * (seg - k) < x[0] <= fin - 1000 * (seg - k - 1)]
        if len(W) < 5: continue
        def err(d):
            s = 0
            for x in W[::3]:
                q = pose(sale, x[0] - d); s += sum((i - j) ** 2 for i, j in zip(q[0], x[1])) if q else 1e4
            return s
        d = min(range(0, 1200, 10), key=err); d = min(range(d - 10, d + 11), key=err); D.append(d)
        for x in W:
            q = pose(sale, x[0] - d)
            if not q: continue
            ep.append(math.dist(q[0], x[1])); eg.append(max(grados(gira(q[1], [1, 0, 0]), x[2]), grados(gira(q[1], [0, 1, 0]), x[3]))); i = entre(suyos, x[0] - d)
            if i:
                m = suyos[i[0]][1]; em += [abs(x[4][c] - m[c]) for c in x[4] if c in m]; amp = max([amp] + [abs(z) for z in x[4].values()])
    Q = [x for x in sale if x[0] > fin - 1000 * seg - 1000]
    if len(Q) < 20 or not D or not ep: di(False, que + ": no estuvo volando mientras se medía", [len(Q), len(D), len(ep)]); return None
    vm = max(math.hypot(*x[1]["vel"]) for x in Q); giro = max(grados(gira(Q[0][1]["q"], [1, 0, 0]), gira(x[1]["q"], [1, 0, 0])) for x in Q); rec = sum(math.dist(Q[i][1]["pos"], Q[i + 1][1]["pos"]) for i in range(len(Q) - 1)); c = set(V[-1][3][str(ident)][2]); m = set(de["reg"][-1][2])
    r = {"cuadros": len(ep), "retraso_ms": D, "pos_m p50/p95/max": [round(pct(ep, p), 3) for p in (.5, .95, 1)], "giro_° p50/p95/max": [round(pct(eg, p), 2) for p in (.5, .95, 1)], "mandos_° p50/p95": [round(pct(em, p), 1) for p in (.5, .95)], "mando_max": round(amp, 1), "V": round(vm, 1), "recorre_m": round(rec), "vira_°": round(giro)}
    di(rec > 25 and giro > 40, f"{que}: vuela y vira de verdad mientras se mide", [round(rec), round(giro)]); di(pct(ep, .5) < 0.1 and pct(ep, .95) < 0.35, f"{que}: está donde dijo", r); di(pct(eg, .5) < 2 and pct(eg, .95) < 6, f"{que}: con el giro que dijo (morro y ala)")
    di(max(D) < 900, f"{que}: el retraso es corto", D); di(c == m and c and amp > 2 and pct(em, .5) < 1.5 and pct(em, .95) < 6, f"{que}: mueve los mismos mandos y los mismos grados", [len(c), len(m), r["mandos_° p50/p95"], r["mando_max"]]); return r


def datos(p): return p.js("return { cable: window.__cable, reg: window.__reg.slice(-900) }")


def tres(web, w=1366, h=768):
    """Ana crea la sala con un biplano, Beto entra con un ala volante y Cleo, persona nueva, abre el enlace en el teléfono"""
    B = web.url + "/workshop"; a = P(B, w, h, lang="es"); a.avion("biplane"); a.js("location.hash = '#sim'; return 1"); a.fase("antes"); a.click("#sim [data-a=sala]"); di(a.en(), "Ana crea la sala", a.sala()); u = a.js("return location.href"); a.nombre("Ana")
    b = P(B, w, h, lang="en"); b.avion("fw_zagi"); b.js(f"location.href = {json.dumps(u)}; return 1"); di(b.fase("antes") and b.en(), "Beto, con su ala volante, entra con el enlace"); b.nombre("Beto")
    c = P(u, 844, 390, mobile=True, lang="en", ui=None, ask=True); di(c.fase("antes") and c.en() and c.js("return [...document.querySelectorAll('dialog[open]')].length") == 0, "Cleo, persona nueva, en el teléfono acostado: el enlace la deja dentro, sin preguntas delante"); c.nombre("Cleo")
    di(a.ven(["Beto", "Cleo"]) and b.ven(["Ana", "Cleo"]) and c.ven(["Ana", "Beto"]), "cada uno ve a los otros dos con su nombre", [x.sala()["nombres"] for x in (a, b, c)]); ids = [x.sala()["yo"] for x in (a, b, c)]; di(sorted(ids) == [0, 1, 2], "tres sitios distintos", ids)
    di(all([x.formas(2) for x in (a, b, c)]), "todos los aviones tienen su forma (nadie se queda en silueta)", [x.js(f"return {E}.u.esc.otros.info()") for x in (a, c)]); q = de_cada_uno((a, b, c), ids); di(q[0], "y es el avión de esa persona (se compara lo que mide dibujado y sus mandos)", q[1])
    return a, b, c, u, ids


def rotulos(p, quien, que):
    """el nombre escrito encima de cada avión es el de quien lo vuela, y ninguno pisa los números, los botones, la lupa ni las palancas. Si justo encima del avión hay algo de eso, vale el hueco de al lado"""
    r = p.js("const u = %s.u, o = {}, c = document.querySelector('.sl-capa').getBoundingClientRect(), caja = (e) => { const b = e.getBoundingClientRect(); return [b.left - c.left, b.top - c.top, b.right - c.left, b.bottom - c.top]; }, M = [...document.querySelectorAll('.sl-m:not([hidden])')].map((e) => [e.innerText.trim(), e.classList.contains('borde'), ...caja(e)]), T = [...document.querySelectorAll('#sim :is(.sm-hud,.sm-bot,.sm-lupa,.smd-pal>*,.sl-lista>*)')].map(caja).filter((b) => b[2] > b[0] && b[3] > b[1]); for (const i of %s) { const q = u.esc.otros.pantalla(i); if (q) o[i] = [q.dentro, q.x, q.y]; } return { M, o, T, W: innerWidth }" % (E, json.dumps(list(quien))))
    pisa = lambda a, m=0: any(a[0] < b[2] + m and b[0] < a[2] + m and a[1] < b[3] + m and b[1] < a[3] + m for b in r["T"])

    def vale(q, m):
        if not q[0]: return m[1]
        w, h = m[4] - m[2], m[5] - m[3]; return not m[1] and (abs(m[2] + w / 2 - q[1]) < 4 or not 60 < q[1] < r["W"] - 60 or pisa([q[1] - w / 2, q[2] - h - 4, q[1] + w / 2, q[2] - 4], 6))
    ok = [(q := r["o"].get(str(i))) and any(m[0] == s and vale(q, m) for m in r["M"]) for i, s in quien.items()]; di(all(ok), f"{que}: cada nombre, sobre su avión (o en el borde si no se ve)", r["M"]); di(not any(pisa(m[2:6]) for m in r["M"]), f"{que}: ningún nombre pisa nada", r["M"])


# ------------------------------------------------------------------ las partes
def vuelo():
    web = Web(); a = b = c = None
    try:
        a, b, c, u, ids = tres(web); L = [a, b, c]; N = dict(zip(ids, ("Ana", "Beto", "Cleo")))
        for k, x in enumerate(L): x.vuela(2.1 * k, -1 if k == 1 else 1)
        time.sleep(3.5)
        for x, i in zip(L, ids): rotulos(x, {j: s for j, s in N.items() if j != i}, N[i] + " volando")
        for q in range(6):                                                 # una foto con los otros dos a la vista, si se dejan
            v = [x.js("return [...document.querySelectorAll('.sl-m:not([hidden]):not(.borde)')].length") for x in L]
            for x, m, t in zip(L, v, ("multi_vuela_pc_es", "multi_vuela_pc_en", "multi_vuela_tel_en")):
                if m > getattr(x, "vio", -1): x.vio = m; x.foto(t)
            time.sleep(0.6)
        di(all(x.fase("vuela", 0.3) for x in L), "los tres siguen en el aire"); d = [datos(x) for x in L]; R = {}
        for i in range(3):
            for j in range(3):
                if i != j: R[f"{N[ids[i]]}→{N[ids[j]]}"] = compara(d[i], d[j], ids[i], f"{N[ids[i]]} visto por {N[ids[j]]}")
        di(all(x.js(f"return {E}.fps") > 20 for x in L), "va fluido con tres navegadores en este PC", [round(x.js(f"return {E}.fps")) for x in L]); c.js("window.i18n.set('es'); return 1"); time.sleep(0.7); c.foto("multi_vuela_tel_es"); print("      " + "\n      ".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in R.items()), flush=True)
        for x, s in zip(L, ("Ana", "Beto", "Cleo")): x.fin(s)
    finally: acaba(web, a, b, c)


def cambios():
    web = Web(); a = b = c = None
    try:
        a, b, c, u, ids = tres(web); iB, iC = ids[1], ids[2]; a.vuela(); c.vuela(1.0)
        # otro avión, por la galería, sin salir de la sala
        antes = a.formas_de()[str(iB)]; b.click("#sim [data-a=avion]"); b.wait("document.querySelector('#gal').open", 10); time.sleep(.8); b.click("#gal [data-id=warbird]"); time.sleep(1.8); b.click("#gal [data-g=use]"); time.sleep(.4)
        if b.js("const y = document.querySelector('#gal [data-g=yes]'); return !!y && y.getClientRects().length > 0"): b.click("#gal [data-g=yes]")
        b.wait("!document.querySelector('#gal').open", 10); b.fase("carga", 5); b.fase("antes"); v = b.forma(); t = time.time()
        while not all(q := [igual(x.formas_de()[str(iB)], v) for x in (a, c)]) and time.time() - t < 25: time.sleep(.3)
        di(not igual(v, antes) and all(q) and b.en() and a.ven(["Beto", "Cleo"], 3), "Beto cambia de avión en la sala: los otros dos, volando, ven el nuevo", [antes, v])
        di(a.fase("vuela", .3) and c.fase("vuela", .3), "y a ellos no se les corta el vuelo"); b.vuela(2.0, -1); time.sleep(7); d = [datos(x) for x in (a, b, c)]; compara(d[1], d[0], iB, "Beto con el avión nuevo visto por Ana", 5)
        # una pestaña escondida de verdad (ventana minimizada: el navegador deja de pintar)
        di(c.ventana("minimized"), "Cleo esconde la pestaña"); time.sleep(5); h = c.js("return window.__cable.length"); di(a.wait(f"{E}.sala.n === 3", 1) and c.js(f"return {E}.f") == "pausa", "sigue en la sala, en pausa"); x = lambda: a.js(f"return {E}.u.esc.otros.avion({iC}).raiz.position.toArray()"); p0 = x(); time.sleep(2); di(math.dist(p0, x()) < 0.01, "y los demás la ven quieta"); di(c.js("return window.__cable.length") - h <= 1, "escondida casi no gasta red")
        di(c.ventana("normal") and c.en(t=5), "vuelve: misma sala, sin reconectar", c.sala()); c.js("document.querySelector('#sim .sm-panel [data-a=seguir]').click(); return 1"); c.fase("vuela", 5); time.sleep(1.5); p0 = x(); time.sleep(1); di(math.dist(p0, x()) > 3, "y sigue volando a la vista de los demás", round(math.dist(p0, x()), 1))
        # salir y volver a entrar
        b.click("#sim [data-a=pausar]"); time.sleep(.4); b.click("#sim [data-sl=sale]"); di(a.ven(["Cleo"], 8) and c.ven(["Ana"], 8) and a.js(f"return {E}.u.esc.otros.avion({iB}) === null") and b.js("return location.hash") == "#sim", "Beto sale: desaparece de las otras pantallas"); di(b.fase("pausa", 1), "y él se queda con su vuelo")
        b.js(f"location.href = {json.dumps(u)}; return 1"); di(b.en() and a.ven(["Beto", "Cleo"]) and c.ven(["Ana", "Beto"]) and b.ven(["Ana", "Cleo"]), "vuelve con el enlace: todos otra vez, con sus nombres"); di(a.formas(2) and b.formas(2), "y con sus aviones"); b.click("#sim .sm-panel [data-a=seguir]"); b.fase("vuela", 5); time.sleep(6.5); d = [datos(x) for x in (a, b)]; compara(d[1], d[0], b.sala()["yo"], "Beto, de vuelta, visto por Ana", 4); compara(d[0], d[1], ids[0], "Ana vista por Beto al volver", 4)
        for y, s in zip((a, b, c), ("Ana", "Beto", "Cleo")): y.fin(s)
    finally: acaba(web, a, b, c)


def reinicio():
    web = Web(); a = b = c = None
    try:
        a, b, c, u, ids = tres(web); L = [a, b, c]; cod = a.sala()["codigo"]
        for k, x in enumerate(L): x.vuela(1.7 * k, -1 if k == 1 else 1)
        time.sleep(2); t0 = [x.js(f"return {E}.E.t") for x in L]; web.para(); di(all(x.en("reconectando", 8) for x in L), "se para el servidor: los tres lo saben", [x.js("return document.querySelector('.sl-lista p').innerText") for x in L]); a.foto("multi_reconecta_pc_es"); time.sleep(3)
        t1 = [x.js(f"return {E}.E.t") for x in L]; di(all(x.fase("vuela", .3) for x in L) and all(q - p > 2 for p, q in zip(t0, t1)), "y se sigue volando", [round(q - p, 1) for p, q in zip(t0, t1)]); web.abre(); t = time.time(); ok = [x.en(t=45) for x in L]; di(all(ok), "arranca otra vez: vuelven los tres solos", f"{time.time() - t:.1f} s")
        di(all(x.sala()["codigo"] == cod for x in L), "a la misma sala"); di(a.ven(["Beto", "Cleo"]) and b.ven(["Ana", "Cleo"]) and c.ven(["Ana", "Beto"]), "con sus nombres", [x.sala() for x in L]); di(all([x.formas(2) for x in L]), "y sus aviones"); ids = [x.sala()["yo"] for x in L]; q = de_cada_uno(L, ids); di(q[0], "cada avión, el de su dueño", [ids, q[1]])
        time.sleep(7); N = dict(zip(ids, ("Ana", "Beto", "Cleo"))); di(all(x.fase("vuela", .3) for x in L), "nadie ha dejado de volar"); d = [datos(x) for x in L]
        for i, j in ((0, 1), (1, 2), (2, 0)): compara(d[i], d[j], ids[i], f"tras el corte, {N[ids[i]]} visto por {N[ids[j]]}", 5)
        for x, i in zip(L, ids): rotulos(x, {j: s for j, s in N.items() if j != i}, N[i] + " tras el corte")
        for x, s in zip(L, ("Ana", "Beto", "Cleo")): x.fin(s, True)
    finally: acaba(web, a, b, c)


def acaba(web, *L):
    for x in L:
        if x and x.p.poll() is None: x.close()
    web.cierra()


if __name__ == "__main__":
    for q in os.environ.get("QUE", "vuelo,cambios,reinicio").split(","):
        try: globals()[q]()
        except Exception as x: di(False, f"{q}: se cortó", repr(x)[:700])
    print(f"\n{n - len(mal)} de {n} bien" + (": MAL " + "; ".join(mal) if mal else "")); sys.exit(1 if mal else 0)

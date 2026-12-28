"""Prueba de «Servos y mandos» (/avion) con Chrome sin ventana y ratón, dedo y teclado de verdad; la emisora USB se imita con una API Gamepad falsa.
Uso: python3 test_radio_ui.py [URL] [--shots CARPETA] [--types a,b,c] [grupo…]
Grupos: tipos (36 aviones × impreso y foamboard: cada mando gira en su bisagra y arrastra brazo, varilla y cuerno) · palancas · emisora · colocar ·
conectar · guia · salir · reales (genera piezas: lento) · tamanos · fluidez.   No arranca servidor: por defecto http://127.0.0.1:8062/avion."""
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]


def opt(k):
    if k in A:
        i = A.index(k)
        v = A[i + 1]
        del A[i:i + 2]
        return v
    return None


SH, TY = opt("--shots"), opt("--types")
if SH:
    os.makedirs(SH, exist_ok=True)
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8062/avion")
WHAT = [a for a in A if not a.startswith("http")]
ok = bad = 0
fails = []
p = None


def chk(c, m):
    global ok, bad
    if c:
        ok += 1
    else:
        bad += 1
        fails.append(m)
        print("  ✗", m, flush=True)
    return c


def D(t, k="def"):
    return json.load(open(os.path.join(HERE, "designs", t + ".json")))["designs"][k]


def shot(n):
    if SH:
        off = p.js("return !!window.__render && window.plane._view.renderer.render !== window.__render")
        if off:
            draw(True)
            p.js("return new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => ok(1))))")
        p.shot(os.path.join(SH, n + ".png"))
        if off:
            draw(False)


R = "window.plane.radio"


def st():
    return p.js(f"return {R}.state()")


def ready(t=40):
    return p.wait(f"{R}.state().ready", t)


def load(d, foam=False):
    p.js(f"{R}.close(); window.plane.load({json.dumps(d)}); return 1")
    p.js(f"window.plane.method('{'foamboard' if foam else 'print3d'}'); return 1")
    p.settle(300)
    p.js("document.querySelectorAll('#toasts .toast').forEach((e) => e.remove())")
    if foam:
        p.js("await window.plane.foamPlans(); return 1")
        time.sleep(0.3)


def draw(on):
    """(ojo: sin dibujar, three.js no pone al día las matrices de la cámara: lo que apunta con el ratón al 3D necesita dibujo)
    sin tarjeta gráfica, dibujar cada fotograma tarda de más y falsea los tiempos: en las pruebas de lógica se dibuja sólo al hacer una captura"""
    p.js("const r = window.plane._view.renderer; window.__render = window.__render || r.render; r.render = %s; window.plane._view.req(); return 1" % ("window.__render" if on else "() => {}"))


def servos(tab="test"):
    p.js(f"{R}.open('{tab}'); await {R}.auto(); await {R}.settled(); return 1")
    if p.js("return window.plane.method()") == "foamboard":    # los planos se rehacen con los cuernos y la bandeja
        p.js("await window.plane.foamPlans(); return 1")
        p.js(f"{R}.step(0.02); return 1")
    p.js("document.querySelectorAll('#toasts .toast').forEach((e) => e.remove())")


# mide de verdad: cuánto ha girado cada malla alrededor de su bisagra, y si brazo, varilla y cuerno siguen unidos
GEO = """
const R = window.plane.radio, res = R.check(), ang = R.angles(), view = window.plane._view, T = view.camera.position.constructor, out = {ctl: {}, rods: 0, rodErr: 0, free: [], servoOff: 0};
const sub = (a, b) => [a[0]-b[0], a[1]-b[1], a[2]-b[2]], dot = (a, b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2], cr = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]], un = (a) => { const l = Math.hypot(...a); return a.map((x) => x / l); };
for (const m of R.meshes()) {
  const c = res.controls.find((q) => q.id === m.control), a = c.hinge.a, e = c.hinge.e, s = un(sub(c.hinge.b, a)), t0 = sub(c.te, a), k = dot(t0, s), t = un([t0[0]-k*s[0], t0[1]-k*s[1], t0[2]-k*s[2]]), Lh = Math.hypot(...sub(c.hinge.b, a));
  for (const o of m.objs) {
    if (!o.isMesh || !o.geometry || o.userData.part === 'stencil') continue;
    const P = o.geometry.attributes.position, ix = o.geometry.index; const horn = /^horn/.test(o.userData.id || ''); let far = null, fd = -1e9, front = 0, side = 0;
    for (let i = 0, n = ix ? ix.count : P.count; i < n; i++) { const j = ix ? ix.getX(i) : i, v = [P.getX(j), P.getY(j), P.getZ(j)], d = sub(v, a), w = dot(d, t), u = dot(d, s); if (w > fd) { fd = w; far = v; } front = Math.min(front, w); side = Math.max(side, -u, u - Lh); }
    const q = new T(...far).applyQuaternion(o.quaternion).add(o.position), f = (v) => { const d = sub(v, a), z = dot(d, e); return sub(d, e.map((x) => x * z)); }, p0 = f(far), p1 = f([q.x, q.y, q.z]);
    const g = Math.atan2(dot(cr(p0, p1), e), dot(p0, p1)) * 180 / Math.PI, C = out.ctl[c.id] = out.ctl[c.id] || {n: 0, err: 0, front: 0, side: 0, reach: 0};
    C.n++; if (horn) { C.horn = 1; front = side = 0; fd = 0; } C.err = Math.max(C.err, Math.abs(g - (ang.controls[c.id] || 0))); C.front = Math.min(C.front, front); C.side = Math.max(C.side, side - 1.3 * c.chord * Math.abs(s[0])); /* bisagra en flecha: las puntas del mando van cortadas con el avión, no a escuadra */ C.reach = Math.max(C.reach, fd / c.chord); C.g = g;
  }
}
const G = R._rig();
for (const l of res.links) { if (!l.ok) continue; const rod = G.rods.get(l.id), arm = G.arms.get(l.servo), s = res.servos.find((q) => q.id === l.servo), h = G.horns.find((q) => q.userData.link === l.id);
  const tip = new T(s.arm.len, 0, 0).applyQuaternion(arm.quaternion).add(arm.position), hole = new T(+l.horn.x_off || 0, l.horn.h, 0).applyQuaternion(h.quaternion).add(h.position), end = new T(0, 0, l.geo.len).applyQuaternion(rod.quaternion).add(rod.position);
  out.rods++; out.rodErr = Math.max(out.rodErr, tip.distanceTo(rod.position), hole.distanceTo(end)); }
const moved = new Set(R.meshes().flatMap((m) => m.objs)), g = view.altOn ? view.G.alt : view.isReal ? view.G.real : view.G.preview, CG = ['aileron','elevator','rudder','elevon','flap','flaperon','spoiler'];
for (const o of g.children) { if (view.altOn) { if (o.userData.group === 'ctrl' && o.visible && !moved.has(o)) out.free.push(o.userData.id); } else if (o.userData.skin && CG.includes(o.userData.group) && !moved.has(o.userData.skin)) out.free.push(o.userData.id); }
out.ids = res.controls.filter((c) => !(view.altOn && c.type === 'spoiler')).map((c) => c.id); out.follows = Object.fromEntries(res.controls.filter((c) => c.follows).map((c) => [c.id, c.follows])); out.orph = res.controls.filter((c) => !c.follows && !res.links.some((l) => l.ok && l.control === c.id)).map((c) => c.id); out.state = R.state(); return out;
"""
WORST = {"ang": 0.0, "rod": 0.0, "n": 0}


def moves(name, foam):
    s = st()
    fn = {k for c in p.js(f"return {R}.check().controls") for k in c["mix"]}
    for stick, word in (({"ail": 1}, "derecha"), ({"ele": 1}, "sube el morro"), ({"ele": -1}, "baja el morro"), ({"rud": 1}, "apunta el morro a la derecha"), ({"ail": -1, "rud": -1}, "izquierda"), ({"flap": 1}, "más lento")):
        if not set(stick) <= fn:
            continue
        p.js(f"return {R}.stick({json.dumps(stick)})")
        g = p.js(GEO)
        n = f"{name}{' foam' if foam else ''} {stick}"
        whole, skip = set(), set()                           # elevador de espuma de una sola pieza: UNA placa para los dos lados, apuntada a uno cualquiera
        for c, f in g["follows"].items() if foam else ():
            two = [q for q in (c, f["id"]) if g["ctl"].get(q, {}).get("reach", 0) > 0]            # (un cuerno suelto no cuenta como placa)
            one = f["how"] == "una sola pieza"
            chk(len(two) == (1 if one else 2), f"{n}: «{f['how']}», pero el plano trae {len(two)} placa(s) de timón")
            if one and len(two) == 1:
                whole |= set(two)
                skip |= {c, f["id"]} - set(two)
        for c in g["ids"]:
            m = g["ctl"].get(c)
            if c in skip:
                chk(m is None or m["err"] < 0.1, f"{n}: el cuerno de {c} no gira con su placa")
                continue
            if not chk(m, f"{n}: {c} no mueve ninguna malla"):
                continue
            chk(m["err"] < 0.1, f"{n}: {c} gira {m['g']:.2f}°, difiere {m['err']:.2f}°")
            chk(m["front"] > -6.5 and m["side"] < (1e4 if c in whole else 45 if foam else 9) and 0.8 < m["reach"] < 1.6, f"{n}: {c} mueve algo que no es suyo {m}")
            WORST["ang"] = max(WORST["ang"], m["err"])
        chk(not g["free"], f"{n}: mandos sin mover {g['free']}")
        chk(g["rodErr"] < 0.05, f"{n}: varilla suelta {g['rodErr']:.3f} mm")
        WORST["rod"] = max(WORST["rod"], g["rodErr"])
        WORST["n"] += g["rods"]
        say = g["state"]["sentence"]
        chk(word in " ".join(say["does"]) and not say["wrong"], f"{n}: dice {say}")
    return s


def t_tipos():
    names = TY.split(",") if TY else sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(HERE, "designs", "*.json")))
    for t in names:
        for foam in (False, True):
            load(D(t), foam)
            servos()
            s = moves(t, foam)
            red = [w["text"][:80] for w in p.js(f"return {R}.warnings()") if w["level"] == "red"]
            chk(s["source"] == ("foam" if foam else "preview"), f"{t}: vista {s['source']}")
            print(f"  {t}{' foam' if foam else ''}: {s['servos']} servos, {s['controls']} mandos, {s['moving']} mallas, {s['splits']} placas separadas{' · ROJO ' + str(red) if red else ''}", flush=True)
            if SH:
                time.sleep(0.7)
                shot(f"tipo_{t}{'_foam' if foam else ''}")


def t_clasicos():
    for t in ("trainer", "foam", "glider", "fw_plank", "fw_swept"):
        for foam in (False, True):
            p.js(f"{R}.close(); return 1")
            if p.js(f"try {{ window.plane.template('{t}'); return 1 }} catch (e) {{ return 0 }}") != 1:
                continue
            p.js(f"window.plane.method('{'foamboard' if foam else 'print3d'}'); return 1")
            p.settle(300)
            if foam:
                p.js("await window.plane.foamPlans(); return 1")
            servos()
            s = moves("plantilla " + t, foam)
            print(f"  plantilla {t}{' foam' if foam else ''}: {s['servos']} servos, {s['moving']} mallas", flush=True)
            shot(f"plantilla_{t}{'_foam' if foam else ''}")


def step(t=0.3):
    """avanza el tiempo de la página t segundos (así no depende de lo cargada que esté la máquina)"""
    return p.js(f"return {R}.step({t})")


def cam(name):
    p.click(f'[data-cam="{name}"]')
    old = None
    for _ in range(60):
        p.js("return new Promise((ok) => { let n = 0; const f = () => (++n > 4 ? ok(1) : requestAnimationFrame(f)); f(); })")
        c = p.js("return window.plane._view.camera.position.toArray().map((v) => Math.round(v * 10))")
        if c == old:
            return
        old = c


def knob(i):
    return p.js(f"const r = document.querySelectorAll('.rstk .knob')[{i}].getBoundingClientRect(), q = document.querySelectorAll('.rstk')[{i}].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, q.width]")


def t_palancas():
    load(D("trainer"))
    servos()
    p.js(f"{R}.pause(true); return 1")
    x, y, w = knob(1)
    p.mouse("mouseMoved", x, y)
    p.mouse("mousePressed", x, y, "left", 1, 1)
    for k in range(1, 9):
        p.mouse("mouseMoved", x + 0.38 * w * k / 8, y, "left", 1)
    v = step(0.1)
    chk(v["ail"] == 1 and v["ele"] == 0, f"ratón: palanca derecha a la derecha {v}")
    a = p.js(f"return {R}.angles().controls")
    chk(abs(a["wing.ailerons.R"] - 22) < 0.1 and a["wing.ailerons.L"] < -10, f"ratón: alerones {a}")
    chk("gira a la derecha" in p.js("return document.querySelector('.rsay').innerText"), "la frase se ve")
    shot("palanca_raton")
    p.mouse("mouseReleased", x + 0.38 * w, y, "left", 0, 1)
    chk(step(0.6)["ail"] == 0, "al soltar, vuelve sola al centro")
    # gas: no vuelve
    x, y, w = knob(0)
    p.drag(x, y, x, y - 0.38 * w)
    t = step(0.5)["thr"]
    chk(0.4 < t < 0.6, f"el gas se queda donde se deja ({t:.2f})")
    chk("hélice" in p.js("return document.querySelector('.rsay').innerText"), "la frase habla de la hélice")
    r0 = st()["propAngle"]
    step(0.1)
    r1 = st()["propAngle"]
    chk(r0 is not None and r0 != r1, f"la hélice gira con el gas {r0} {r1}")
    p.click(".rcen")
    chk(step(0.05)["thr"] == 0, "«Centrar» lo pone todo a cero")
    # dos dedos a la vez
    (x0, y0, w), (x1, y1, _) = knob(0), knob(1)
    d = 0.3 * w
    p.ws.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x0, "y": y0, "id": 1}, {"x": x1, "y": y1, "id": 2}])
    for k in range(1, 7):
        p.ws.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": x0 + d * k / 6, "y": y0 - d * k / 6, "id": 1}, {"x": x1 - d * k / 6, "y": y1 + d * k / 6, "id": 2}])
        time.sleep(0.02)
    v = step(0.1)
    chk(v["rud"] > 0.5 and v["thr"] > 0.2 and v["ail"] < -0.5 and v["ele"] > 0.5, f"dos dedos a la vez {v}")
    p.ws.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    p.click(".rcen")

    # teclado
    def hold(k, vk, code, t=0.7):
        p.ws.call("Input.dispatchKeyEvent", type="rawKeyDown", key=k, code=code, windowsVirtualKeyCode=vk)
        v = step(t)
        p.ws.call("Input.dispatchKeyEvent", type="keyUp", key=k, code=code, windowsVirtualKeyCode=vk)
        return v
    v = hold("ArrowDown", 40, "ArrowDown")
    chk(v["ele"] > 0.9, f"flecha abajo = palanca atrás {v}")
    chk(p.js(f"return {R}.angles().controls['htail.elevator.R']") > 15, "y el elevador sube")
    chk(step(0.6)["ele"] == 0, "al soltar la tecla vuelve al centro")
    v = hold("ArrowRight", 39, "ArrowRight")
    chk(v["ail"] > 0.9, f"flecha derecha {v}")
    step(0.6)
    v = hold("d", 68, "KeyD")
    chk(v["rud"] > 0.9, f"tecla D = timón derecha {v}")
    v = hold("w", 87, "KeyW")
    chk(v["thr"] > 0.4, f"tecla W = más gas {v}")
    p.key(" ", "Space")
    chk(step(0.05)["thr"] == 0, "espacio centra")
    # modo 1
    p.click('[data-mode="1"]')
    p.js(f"await {R}.settled(); return 1")
    v = hold("ArrowDown", 40, "ArrowDown", 0.3)
    chk(v["ele"] == 0, f"modo 1: la derecha lleva el gas {v}")
    v = hold("s", 83, "KeyS")
    chk(v["ele"] > 0.9, f"modo 1: elevador a la izquierda {v}")
    p.click('[data-mode="2"]')
    p.js(f"await {R}.settled(); return 1")
    step(1)
    # pruebas automáticas
    for k, key in (("roll", "ail"), ("pitch", "ele"), ("yaw", "rud"), ("sweep", None), ("all", None)):
        p.click(f'[data-test="{k}"]')
        seen, n = {}, 0
        while n < 400 and st()["test"] == k:
            n += 1
            for q, v in step(0.08).items():
                a, b = seen.get(q, (0, 0))
                seen[q] = (min(a, v), max(b, v))
        chk(20 < n < 400, f"prueba {k}: termina sola ({n * 0.08:.1f} s)")
        if key:
            chk(seen[key][0] < -0.95 and seen[key][1] > 0.95, f"prueba {k}: {seen}")
            chk(all(v == (0, 0) for q, v in seen.items() if q != key), f"prueba {k} sólo mueve lo suyo: {seen}")
        else:
            chk(all(seen[q][0] < -0.9 and seen[q][1] > 0.9 for q in ("ail", "ele", "rud")) and seen["thr"][1] > 0.9, f"prueba {k}: {seen}")
        chk(step(0.05)["ail"] == 0, f"prueba {k}: al acabar, neutro")
    p.click('[data-test="roll"]')
    step(0.6)
    x, y, w = knob(1)
    p.click_xy(x, y)
    chk(st()["test"] is None, "tocar una palanca corta la prueba")
    p.js(f"{R}.pause(false); return 1")


PAD = """
window.__ch = [0, 0, -1, 0, 0, 0, 0, 0]; window.__kind = '%s';
navigator.getGamepads = () => { if (!window.__kind) return [null, null, null, null]; const c = window.__ch, id = 'Radiomaster TX16S Joystick';
  const g = window.__kind === 'standard' ? { id: id + ' (STANDARD GAMEPAD Vendor: 1209 Product: 4f54)', mapping: 'standard', axes: [c[0], c[1], c[3], c[4]], buttons: Array.from({ length: 17 }, (_, i) => ({ pressed: false, touched: false, value: i === 6 ? (c[2] + 1) / 2 : i === 7 ? (c[5] + 1) / 2 : 0 })) }
    : { id: id + ' (Vendor: 1209 Product: 4f54)', mapping: '', axes: c.slice(), buttons: [] };
  return [{ index: 0, connected: true, timestamp: performance.now(), ...g }, null, null, null]; }; return 1;
"""


def ch(**k):
    p.js("window.__ch = [0, 0, -1, 0, 0, 0, 0, 0]; " + " ".join(f"window.__ch[{int(q[1:]) - 1}] = {v};" for q, v in k.items()) + " return 1")
    step(0.1)
    return st()


def t_emisora():
    load(D("sport"))
    servos()
    p.js(f"{R}.pause(true); return 1")
    step(0.05)
    p.js("localStorage.removeItem('mech3d.plane.radio.cal'); return 1")
    chk("Sin conectar" in p.js("return document.querySelector('.rpad').innerText"), "sin emisora, dice qué hacer")
    for kind in ("standard", "raw"):
        p.js(PAD % kind)
        step(0.05)
        time.sleep(0.45)
        step(0.05)
        time.sleep(0.35)
        step(0.05)
        chk("Emisora conectada" in p.js("return document.querySelector('.rpad').innerText"), f"{kind}: la reconoce")
        chk(st()["stick"] == {"ail": 0, "ele": 0, "rud": 0, "thr": 0, "flap": 0}, f"{kind}: en neutro no mueve nada")
        v = ch(c1=1)["stick"]
        chk(v["ail"] > 0.97 and v["rud"] == 0, f"{kind} CH1 → alerones {v}")
        chk(p.js(f"return {R}.state().sentence.does.join()").find("derecha") >= 0, f"{kind}: gira a la derecha")
        v = ch(c2=-1)["stick"]
        chk(v["ele"] > 0.97 and v["ail"] == 0, f"{kind} CH2 atrás → elevador {v}")
        v = ch(c4=1)["stick"]
        chk(v["rud"] > 0.97 and v["ele"] == 0, f"{kind} CH4 → timón {v}")
        for g in (-1, -0.5, 0, 0.5, 1):
            v = ch(c3=g)["stick"]
            chk(abs(v["thr"] - (g + 1) / 2) < 0.02 and v["ail"] == v["ele"] == v["rud"] == 0, f"{kind} gas {g} → {v}")
        ch()
        shot("emisora_" + kind)
        p.js("window.__kind = ''; return 1")
        step(0.1)
        chk("Sin conectar" in p.js("return document.querySelector('.rpad').innerText"), f"{kind}: nota que se desconecta")
        chk(all(v == 0 for v in st()["stick"].values()), f"{kind}: al desconectar, neutro")
    # gas arriba al conectar: no arranca de golpe
    p.js(PAD % "standard")
    p.js("window.__ch[2] = 0.6; return 1")
    step(0.05)
    time.sleep(0.45)
    step(0.05)
    v = ch(c3=0.7, c1=0.5)["stick"]
    chk(v["thr"] == 0 and v["ail"] > 0.45, f"gas alto al conectar: bloqueado hasta bajarlo {v}")
    chk("Baja el gas" in p.js("return document.querySelector('.rpad').innerText"), "y lo dice")
    ch()
    time.sleep(0.35)
    ch()
    chk(ch(c3=0)["stick"]["thr"] > 0.45, "al bajarlo una vez, funciona")
    # calibración con el alerón al revés y elevador y timón cambiados
    ch()
    p.click('[data-a="cal"]')

    def says(t, m):
        chk(t in p.js("return document.querySelector('.rpad').innerText"), m)

    def quiet(sec, **k):                                       # la calibración mira el reloj de verdad
        t0 = time.time()
        while time.time() - t0 < sec:
            ch(**k)
    quiet(1.2)
    says("Mueve los alerones", "calibrar: paso 2")
    for c, lab in ((1, -1), (4, -1), (2, 1)):
        for v in (0.5, 0.9, 0.9, 0.4, 0):
            ch(**{f"c{c}": lab * v})
    says("Sube el gas", "calibrar: paso 5")
    quiet(1.2, c3=0.9)
    says("círculos", "calibrar: paso 6")
    shot("calibrar")
    for c in (1, 2, 4):
        for v in (-0.9, 0.9):
            ch(**{f"c{c}": v, "c3": 0.9})
    quiet(2.2)
    says("Calibrada", "calibrar: termina")
    v = ch(c1=-0.9)["stick"]
    chk(v["ail"] > 0.95, f"calibrada: alerón al revés corregido {v}")
    v = ch(c4=-0.9)["stick"]
    chk(v["ele"] > 0.95 and v["rud"] == 0, f"calibrada: el elevador llega por CH4 {v}")
    v = ch(c2=0.9)["stick"]
    chk(v["rud"] > 0.95, f"calibrada: el timón llega por CH2 {v}")
    ch()
    p.js("localStorage.removeItem('mech3d.plane.radio.cal'); window.__kind = ''; return 1")
    step(0.1)
    p.js(f"{R}.pause(false); return 1")


def t_colocar():
    load(D("trainer"))
    p.js("window.plane.radio.tab('place'); window.plane.radio.close(); return 1")
    n0 = p.js("return window.plane.pieces().length")
    chk("radio" not in p.js("return window.plane.design()"), "un avión nuevo no lleva servos")
    p.click("[data-rail=servos]")
    ready()
    p.wait(f"{R}.state().servos === 4", 30)
    chk(ready(), "al abrir, los servos ya están puestos (el avión ya los enseñaba)")
    chk(p.js("return document.querySelectorAll('.rlist [data-servo]').length === 4 && !document.querySelector('.rauto')"), "los enseña, y no ofrece ponerlos otra vez como si faltaran")
    d = p.js("return window.plane.design().radio")
    chk(len(d["servos"]) == 4 and len(d["links"]) == 4, "el diseño guarda servos y enlaces")
    time.sleep(0.5)
    # tocar un servo en el avión y arrastrarlo
    cam("below")
    pr = "const v = window.plane._view, T = v.camera.position.constructor, r = v.renderer.domElement.getBoundingClientRect(), pr = (a) => { const u = new T(...a).project(v.camera); return [r.left + (u.x + 1) / 2 * r.width, r.top + (1 - u.y) / 2 * r.height]; }, c = window.plane.radio.check(), s = c.servos.find((s) => s.id === 'ail_R'), z = c.zones.ail_R; return [pr(s.frame.center), pr(z.b), s.at, pr(z.a)];"
    (x, y), (bx, by), at0, (ax, ay) = p.js(pr)
    p.click_xy(x, y)
    time.sleep(0.4)
    chk(st()["sel"] == "ail_R", f"tocarlo en el avión lo elige ({st()['sel']})")
    p.drag(x, y, x + (bx - x) * 0.6, y + (by - y) * 0.6)
    p.js(f"await {R}.settled(); return 1")
    time.sleep(0.3)
    S = {s["id"]: s for s in p.js("return window.plane.design().radio.servos")}
    chk(S["ail_R"]["at"] > at0 + 0.15 and S["ail_R"]["at"] == S["ail_L"]["at"], f"arrastrar mueve los dos lados: {at0} → {S['ail_R']['at']} / {S['ail_L']['at']}")
    chk(not [w for w in p.js(f"return {R}.warnings()") if w["level"] == "red"], "el cuerno le sigue y la varilla no se traba")
    # fuera de la zona: al sitio más cercano que sirve
    (x, y), (bx, by), at1, (ax, ay) = p.js(pr)
    p.drag(x, y, bx + (bx - ax) * 0.1, by + (by - ay) * 0.1)
    p.js(f"await {R}.settled(); return 1")
    z = p.js(f"const c = {R}.check(); return [c.zones.ail_R.ok, c.servos.find((s) => s.id === 'ail_R')]")
    chk(z[1]["ok"] and any(a - 0.02 <= z[1]["at"] <= b + 0.02 for a, b in z[0]), f"donde no cabe, se queda en el borde bueno {z[1]['at']} {z[0]}")
    # tamaño, agujeros, lado, canal y giro
    p.click('[data-type="5g"]')
    p.js(f"await {R}.settled(); return 1")
    chk([s["type"] for s in p.js("return window.plane.design().radio.servos") if s["id"].startswith("ail")] == ["5g", "5g"], "cambia el tamaño en los dos lados")
    b0 = p.js(f"return {R}.check().links.find((l) => l.id === 'l_ail_R')")
    p.click('.rpick [data-arm="10"]')
    p.js(f"await {R}.settled(); return 1")
    chk(p.js("return window.plane.design().radio.servos.find((s) => s.id === 'ail_L').arm.len") == 10, "agujero del brazo")
    p.click('.rpick [data-horn="2"]')
    p.js(f"await {R}.settled(); return 1")
    b1 = p.js(f"return {R}.check().links.find((l) => l.id === 'l_ail_R')")
    chk(b1["horn"]["h"] == b0["horn"]["holes"][2], f"agujero del cuerno {b0['horn']['h']} → {b1['horn']['h']}")
    shot("colocar_editor")
    p.click('[data-hside="1"]')
    p.js(f"await {R}.settled(); return 1")
    chk(p.js(f"return {R}.check().links.find((l) => l.id === 'l_ail_R').horn.side") == 1, "cuerno por arriba")
    # girar al revés → avisa y «Arreglar» lo arregla
    p.click("[data-rev]")
    p.js(f"await {R}.settled(); return 1")
    p.js("window.plane.radio.tab('test'); return 1")
    p.js(f"{R}.stick({{ail: 1}}); return 1")
    p.js("window.plane.radio.tab('place'); return 1")
    w = [x for x in p.js(f"return {R}.warnings()") if x["code"] == "reversed"]
    chk(w and w[0]["fix"], f"avisa de que se mueve al revés {[x['code'] for x in p.js('return window.plane.radio.warnings()')]}")
    n = 0
    while n < 6 and p.js("return !!document.querySelector('[data-fix]')"):
        p.click("[data-fix]")
        p.js(f"await {R}.settled(); return 1")
        n += 1
    left = [x["text"] for x in p.js(f"return {R}.warnings()") if x["level"] == "red"]
    chk(not left, f"«Arreglar» deja todo bien tras {n} clics: {left}")
    # quitar uno y volver a ponerlo
    k = len(p.js("return window.plane.design().radio.servos"))
    p.click('[data-servo="rud"]')
    p.click('[data-a="del"]')
    p.js(f"await {R}.settled(); return 1")
    chk(len(p.js("return window.plane.design().radio.servos")) == k - 1, "quitar servo")
    p.click("[data-add]")
    p.js(f"await {R}.settled(); return 1")
    chk(len(p.js("return window.plane.design().radio.servos")) == k, "añadir servo al mando que quedó sin él")
    # deshacer y sobrevivir a un cambio de medidas
    p.js("window.plane.undo(); return 1")
    p.js(f"await {R}.settled(); return 1")
    chk(len(p.js("return window.plane.design().radio.servos")) == k - 1, "deshacer funciona")
    p.js("window.plane.set('wing.span', 1150); return 1")
    p.settle(300)
    p.js(f"await {R}.settled(); return 1")
    chk(st()["ready"] and not st()["err"], f"al cambiar la envergadura se recalcula {st()['err']}")
    p.js(f"{R}.close(); return 1")
    chk(p.js("return window.plane.pieces().length") == n0, "la vista previa tiene las mismas piezas")


def t_conectar():
    load(D("stol"))
    servos("wire")
    time.sleep(0.5)
    n = st()["servos"]
    chk(p.js("return document.querySelectorAll('#radio-dock .rwire .sv').length") == n, "un cuadro por servo")
    r = p.js("const e = document.querySelector('#radio-dock .wr .hit'), L = e.getTotalLength(), q = e.getPointAtLength(L * 0.3), m = e.getScreenCTM(); return [q.x * m.a + m.e, q.y * m.d + m.f, e.parentElement.dataset.servo]")
    p.click_xy(r[0], r[1])
    time.sleep(0.3)
    chk(st()["sel"] == r[2], f"tocar un cable elige su servo ({r[2]})")
    chk(p.js(f"return {R}._rig().servos.get('{r[2]}').userData.body[0].material.color.getHexString()") == "ffa531", "y lo enciende en el avión")
    shot("conectar")
    chk(p.js("return !document.querySelector('.rbox .rmore[open]')"), "la configuración de la emisora, plegada hasta que se pide")
    p.click(".rbox .rmore summary")
    t = p.js("return document.querySelector('.rbox').innerText")
    chk("Entradas" in t and "Mezclas" in t and "Salidas" in t and "AETR" in t, "explica Entradas, Mezclas y Salidas")
    rows = p.js("return [...document.querySelectorAll('.rch-t tbody tr')].map((r) => r.innerText)")
    chk(len(rows) >= n and "Gas" in " ".join(rows), f"tabla de canales: {len(rows)} filas")
    p.js("window.print = () => { window.__printed = document.querySelector('#radio-paper').innerText; dispatchEvent(new Event('afterprint')); }; return 1")
    p.click('[data-a="print"]')
    pr = p.js("return window.__printed || ''")
    chk("Servos y varillas" in pr and "TX16S" in pr and not p.js("return document.body.classList.contains('radio-printing')"), "hoja para imprimir")
    if SH:
        p.js("document.body.classList.add('radio-printing'); return 1")
        r = p.ws.call("Page.printToPDF", printBackground=True)
        import base64
        open(os.path.join(SH, "hoja.pdf"), "wb").write(base64.b64decode(r["result"]["data"]))
        p.js("document.body.classList.remove('radio-printing'); return 1")


def t_guia():
    load(D("sport"))
    servos()
    p.js(f"await {R}.set('radio', {{servos: window.plane.design().radio.servos.map((s) => s.id.startsWith('ele') ? {{...s, reverse: !s.reverse}} : s)}}); return 1")
    p.js(f"{R}.stick({{ele: 1}}); return 1")
    chk(p.js(f"return {R}.state().sentence.wrong.length") == 1 and "Va al revés" in p.js("return document.querySelector('.rsay').innerText"), "un servo al revés se nota en la frase")
    shot("al_reves")
    p.click('[data-a="guide"]')
    for i in range(6):
        time.sleep(0.9)
        q = p.js("const e = document.querySelector('.rcard'); return e ? e.innerText : ''")
        if "Sentidos correctos" in q:
            break
        wrong = p.js(f"return {R}.state().sentence.wrong.length")
        shot(f"guia_{i}")
        p.click('[data-a="guide-no"]' if wrong else '[data-a="guide-yes"]')
        p.js(f"await {R}.settled(); return 1")
    chk("Sentidos correctos" in p.js("return document.querySelector('.rcard').innerText"), "la guía llega al final")
    chk(p.js(f"return {R}.stick({{ele: 1}})['htail.elevator.R']") > 5, "«No, al revés» lo dejó bien")


def t_salir():
    for foam in (False, True):
        load(D("twin"), foam)
        k = "const g = window.plane._view.altOn ? window.plane._view.G.alt : window.plane._view.G.preview, o = []; g.traverse((n) => { if (!n.isLineSegments) o.push([n.userData.id || '', n.visible, ...n.position.toArray(), ...n.quaternion.toArray().slice(0, 3)].join()); }); return o.filter((s) => !/prop/.test(s))"
        a = p.js(k)
        spin = p.js("return window.plane._view.propSpin")
        servos()
        p.js(f"{R}.stick({{ail: 1, ele: 1, rud: -1, thr: 1}}); return 1")
        time.sleep(0.3)
        chk(p.js(k) != a, "algo se movió")
        p.key("Escape")
        time.sleep(0.4)
        chk(not st()["open"], "Esc sale")
        b = p.js(k)
        miss = [x for x in a if x not in b]                    # (en foamboard aparecen además los cuernos y la bandeja: son piezas nuevas de los planos)
        chk(not miss, f"al salir, todo en su sitio ({'foam' if foam else 'impreso'}): {len(a)} objetos, distintos {miss[:4]}")
        new = [x for x in b if x not in a]
        chk(all(",0,0,0,0,0,0" in x and ",true," in x and (x.startswith("horn_") or x.startswith("servo_tray") or x.startswith("rod_guide")) for x in new), f"y lo nuevo son piezas de los servos, en neutro {new[:4]}")
        chk(p.js("return window.plane._view.propSpin") == spin and p.js("return window.plane._view.orbit.enabled"), "hélice y cámara como antes")
        chk(p.js("return !document.body.classList.contains('radio-on') && getComputedStyle(document.querySelector('#step-body')).display !== 'none'"), "vuelven los pasos")


    # desde los planos 2D: enseña el avión, y al salir vuelve a los planos
    p.js("window.plane.plansView({open: true}); return 1")
    chk(p.js("return window.plane.plansView().open"), "planos abiertos")
    p.js(f"{R}.open('test'); return 1")
    ready()
    chk(not p.js("return window.plane.plansView().open") and st()["source"] == "foam", "desde los planos se ve el avión en 3D")
    p.js(f"{R}.close(); return 1")
    chk(p.js("return window.plane.plansView().open"), "al salir vuelven los planos")
    p.js(f"{R}.open('test'); return 1")
    p.click('#steps [data-step="1"]')
    time.sleep(0.3)
    chk(not st()["open"] and p.js("return window.plane.step()") == 1, "pulsar un paso sale y va a ese paso")


def t_calma():
    """«menos movimiento»: las pruebas van a posiciones quietas y la hélice no gira"""
    p.ws.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    load(D("sport"))
    servos()
    p.js(f"{R}.pause(true); return 1")
    p.click('[data-test="roll"]')
    seen = {round(step(0.1)["ail"], 3) for _ in range(30)}
    chk(seen <= {0, 1, -1} and {1, -1} <= seen, f"sin animación: {seen}")
    p.js(f"{R}.stick({{thr: 1}}); return 1")
    a = st()["propAngle"]
    step(0.3)
    chk(st()["propAngle"] == a and "hélice" in p.js("return document.querySelector('.rsay').innerText"), "la hélice no gira, pero lo dice")
    p.js(f"{R}.pause(false); return 1")
    p.ws.call("Emulation.setEmulatedMedia", features=[])


def t_reales():
    for t in (TY.split(",") if TY else ["trainer", "fw_zagi", "biplane"]):
        load(D(t))
        servos()
        p.js(f"{R}.close(); return 1")
        t0 = time.time()
        r = p.js("try { return await window.plane.build() } catch (e) { return String(e) }")
        print(f"  {t}: {r if isinstance(r, str) else r['pieces']} piezas en {time.time() - t0:.0f} s", flush=True)
        chk(isinstance(r, dict), f"{t}: genera piezas {r}")
        p.js(f"{R}.open('test'); return 1")
        ready()
        s = moves(t + " real", False)
        chk(s["source"] == "real", f"{t}: se mueven las piezas reales ({s['source']})")
        g = p.js(f"const c = {R}.check(), R0 = {R}._rig(); return [window.plane._view.G.real.children.filter((o) => /^horn/.test(o.userData.id)).map((o) => [o.userData.id, o.children[0].quaternion.w]), R0.horns.map((h) => h.visible), c.controls.length]")
        print("   cuernos reales:", g, flush=True)
        shot("real_" + t)


def t_tamanos():
    load(D("bipe_aero"))
    servos()
    for w, h in ((1920, 1000), (1366, 768), (1024, 720), (777, 720)):
        p.size(w, h)
        for tab in ("place", "wire", "test"):
            p.js(f"{R}.tab('{tab}'); return 1")
            if tab == "place":
                p.js(f"{R}.select({R}.check().servos[0].id); return 1")
            if tab == "test":
                p.js(f"{R}.stick({{ail: 1}}); return 1")
            time.sleep(0.7)
            r = p.js("""const B = [...document.querySelectorAll('#radio-panel button:not(.u-lab), #radio-dock button, #radio-cams button, #radio-panel select')].filter((e) => e.offsetParent).map((e) => [e.innerText.slice(0, 20), Math.round(e.getBoundingClientRect().height), e.getBoundingClientRect().right]);
              const V = document.querySelector('#view').getBoundingClientRect(), d = document.querySelector('#radio-dock'), q = d.hidden ? null : d.getBoundingClientRect(), x = document.querySelector('.rbox');
              return { low: B.filter((b) => b[1] < 40), out: B.filter((b) => b[2] > innerWidth + 1), dock: q && [q.left >= V.left - 1, q.right <= V.right + 1, q.top > V.top + 40, q.bottom <= V.bottom + 1], over: x.scrollWidth - x.clientWidth, body: document.documentElement.scrollWidth - innerWidth, free: q ? q.top - V.top : V.height };""")
            n = f"{w}×{h} {tab}"
            chk(not r["low"], f"{n}: botones de menos de 40 px {r['low']}")
            chk(not r["out"], f"{n}: botones fuera {r['out']}")
            chk(r["dock"] is None or all(r["dock"]), f"{n}: la franja de abajo se sale {r['dock']}")
            chk(r["over"] <= 1 and r["body"] <= 0, f"{n}: algo se sale a lo ancho {r['over']} {r['body']}")
            chk(r["free"] > 200, f"{n}: queda poco sitio para el avión ({r['free']} px)")
            shot(f"t_{w}_{tab}")
    p.size(1366, 800)


def t_fluidez():
    for t, foam in (("trainer", False), ("sport", True), ("airliner", False), ("triplane", False), ("cargo", True)):
        load(D(t), foam)
        servos()
        p.js(f"{R}.perf(true); {R}.test('all'); return 1")
        time.sleep(5)
        r = p.js(f"return {R}.perf(true)")
        # lo que cuesta mover (sin el dibujo, que aquí va por procesador: no hay tarjeta gráfica)
        q = p.js("const R = window.plane.radio; const t0 = performance.now(); for (let k = 0; k < 400; k++) R.stick({ail: Math.sin(k / 9), ele: Math.cos(k / 7), rud: Math.sin(k / 5), thr: 0.5}); return (performance.now() - t0) / 400")
        geo = p.js("return window.plane._view.renderer.info.memory.geometries")
        p.js(f"for (let k = 0; k < 50; k++) {R}.stick({{ail: Math.sin(k)}}); return 1")
        chk(p.js("return window.plane._view.renderer.info.memory.geometries") <= geo + 1, f"{t}: mover no crea geometrías")
        chk(q < 4, f"{t}{' foam' if foam else ''}: mover cuesta {q:.2f} ms")
        print(f"  {t}{' foam' if foam else ''}: mover {q:.2f} ms por fotograma; en marcha media {r['mean']:.2f} ms, peor {r['max']:.1f} ms ({r['n']} fotogramas en 5 s con dibujo por procesador)", flush=True)


ALL = {k[2:]: f for k, f in globals().items() if k.startswith("t_")}
p = Page(URL, 1366, 800, cport=9700 + os.getpid() % 90)      # (cada prueba, su Chrome)
try:
    time.sleep(1)
    if p.js("return !!document.querySelector('dialog[open]')"):
        p.key("Escape")
        time.sleep(0.3)
    # si hay una emisora de verdad enchufada a este ordenador, que no se cuele en las pruebas
    REAL = p.js("return [...navigator.getGamepads()].filter(Boolean).map((g) => [g.id, g.mapping, g.axes.length, g.buttons.length])")
    print("mandos USB de verdad en este equipo:", REAL or "ninguno", flush=True)
    p.js("navigator.getGamepads = () => [null, null, null, null]; return 1")
    for k in WHAT or [k for k in ALL if k != "reales"]:
        print(f"[{k}]", flush=True)
        draw(k in ("fluidez", "tamanos", "colocar", "conectar"))
        try:
            ALL[k]()
        except Exception as e:  # noqa: BLE001
            chk(False, f"{k}: se cortó: {e}")
            shot("corte_" + k)
    p.pump()
    chk(not p.errors, f"errores de consola: {p.errors[:6]}")
    chk(not p.failed, f"peticiones fallidas: {p.failed[:6]}")
finally:
    p.close()
if WORST["n"]:
    print(f"peor giro: {WORST['ang']:.4f}° · peor unión de varilla: {WORST['rod']:.4f} mm · {WORST['n']} varillas medidas")
print(f"{ok} bien, {bad} mal")
for f in fails:
    print("  ✗", f)
sys.exit(1 if bad else 0)

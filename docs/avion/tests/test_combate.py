"""Los disparos en las salas del simulador, por el lado del servidor (app/combate.py), sin navegador, menos de un minuto:
    .venv/bin/python docs/avion/tests/test_combate.py
Arranca su propia web (puerto libre entre 8270 y 8279) y entra como varias personas con los paquetes escritos a mano: disparos buenos, inventados, repetidos, a quien no se puede, con el combate apagado y tras un corte."""
import asyncio
import json
import math
import os
import socket
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_rooms as TR  # noqa: E402 — la web de prueba y la persona conectada son las mismas
from test_rooms import STATE, P, chk, info, serve, stop  # noqa: E402
from app import combate as C  # noqa: E402

FAST = {"combate.BACK": 0.6, "combate.STUCK": 2.0, "combate.SHIELD": 0.5, "combate.HEAL": 3.0, "combate.SHIELD_GAP": 3.0}      # lo mismo, sin esperar tanto
HZ = 1 / 14


def free():
    for p in range(8270, 8280):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                pass
    raise SystemExit("no hay puerto libre entre 8270 y 8279")


def aim(d, v=20.0, up=30.0):
    """Dónde está, a d metros, la bala de quien vuela al norte a esa altura."""
    c, s = math.cos(C.TILT), -math.sin(C.TILT)
    t = d / (v + C.SPEED * c)
    return (d, 0.0, -up + C.SPEED * s * t + C.G * t * t / 2)


class F(P):
    """Alguien que vuela: manda estados y apunta lo que le dicen."""
    pos, vel, flags, n = (0.0, 0.0, -30.0), (20.0, 0.0, 0.0), 1, 0
    q = (32767, 0, 0, 0)

    async def open(self, *a, **k):
        await super().open(*a, **{"tiros": 1, **k})
        self.news, self.seen = [], {}
        self.task = asyncio.create_task(self.listen())
        await asyncio.sleep(0.08)                               # (el marcador llega justo detrás de «dentro»)
        return self

    async def listen(self):
        try:
            async for m in self.ws:
                if isinstance(m, str):
                    self.news.append(json.loads(m))
                else:
                    for i in range(m[1]):
                        b = m[2 + 40 * i:42 + 40 * i]
                        self.seen[b[0]] = b
                        self.shots = getattr(self, "shots", 0) + bool(b[1] & 32)
        except Exception:  # noqa: BLE001 — se cerró
            pass

    async def st(self, shot=False, **k):
        self.n += 1
        v = {**{"pos": self.pos, "vel": self.vel, "flags": self.flags, "q": self.q}, **k}
        await self.ws.send(STATE.pack(1, v["flags"] | (32 if shot else 0), self.n, self.n * 66, *v["pos"], *v["q"], *(round(x * 100) for x in v["vel"]), 0, 0, 0, 0, 200, 255))
        return self.n

    async def hit(self, i, s, o):
        await self.send({"t": "dio", "id": i, "s": s, "o": o})

    def got(self, t, **k):
        return [m for m in self.news if m["t"] == t and all(m.get(a) == b for a, b in k.items())]

    def table(self):
        return self.got("combate")[-1]


async def both(a, b, n=1, shot=False):
    r = None
    for _ in range(n):
        r = await b.st(), await a.st(shot)
        await asyncio.sleep(HZ)
    return r[1], r[0]


async def ready(a, b, s=0.7):
    """Los dos en el aire y ya sin la protección de salir."""
    await both(a, b, round(s / HZ))


async def burst(a, b, n):
    """n disparos buenos, a su ritmo."""
    for _ in range(n):
        s, o = await both(a, b, shot=True)
        await a.hit(b.yo, s, o)
        await both(a, b)
    await asyncio.sleep(0.05)


async def pair(port, d=50.0, **k):
    a = await F(port).open(nombre="Ana", **k)
    b = await F(port).open(a.sala, "Beto")
    b.pos, b.vel = aim(d), (0.0, 0.0, 0.0)
    await ready(a, b)
    return a, b


async def bye(*L):
    for p in L:
        p.task.cancel()
        await p.bye()


async def good(port):
    print("lo normal: dar, derribar, volver")
    a, b = await pair(port)
    old = await P(port).open(a.sala, "Vieja")                    # un navegador de antes, sin combate
    chk(a.table()["on"] is True and a.table()["manda"] == a.yo and a.table()["p"] == {"0": [6, 0, 0], "1": [6, 0, 0]}, "encendido de fábrica, manda quien crea la sala y el de antes no cuenta", a.table())
    s, o = await both(a, b, shot=True)
    await asyncio.sleep(0.1)
    chk(b.seen[a.yo][1] == 33 and b.seen[a.yo][39] == 0, "el disparo va en el estado: bandera 32, y el byte del cliente no pasa", list(b.seen[a.yo][:2]))
    await a.hit(b.yo, s, o)
    await both(a, b, 2)
    x = {"t": "toque", "de": a.yo, "a": b.yo, "vida": 5}
    chk(a.got("toque") == [x] and b.got("toque") == [x], "un impacto: lo saben los dos", a.got("toque"))
    chk(a.seen[b.yo][39] == 1, "y los demás ven el daño en el byte 39", a.seen[b.yo][39])
    await a.hit(b.yo, s, o)
    await asyncio.sleep(0.1)
    chk(len(a.got("toque")) == 1, "el mismo disparo no vale dos veces")
    await burst(a, b, 5)
    d = a.got("derribo")
    chk(len(d) == 1 and d[0]["de"] == a.yo and d[0]["a"] == b.yo and d[0]["p"] == {"0": [6, 1, 0], "1": [0, 0, 1]} and b.got("derribo") == d, "seis impactos derriban, y el marcador lo pone el servidor", d)
    s, o = await both(a, b, shot=True)
    await a.hit(b.yo, s, o)
    n = getattr(a, "shots", 0)
    await both(a, b, 3)
    await b.st(True)
    await asyncio.sleep(0.1)
    chk(len(a.got("derribo")) == 1 and len(a.got("toque")) == 6 and getattr(a, "shots", 0) == n, "a un caído no se le da, y él no dispara")
    b.flags = 4
    await both(a, b, 3)
    chk(len(a.got("derribo")) == 1, "al estrellarse después de caer no se cuenta otra vez")
    await asyncio.sleep(0.5)
    b.flags = 1
    await both(a, b, 2)
    chk(b.got("vida", vida=6, escudo=0.5) != [] and a.seen[b.yo][39] == 16, "vuelve entero y protegido", a.seen[b.yo][39])
    s, o = await both(a, b, shot=True)
    await a.hit(b.yo, s, o)
    await asyncio.sleep(0.1)
    chk(len(a.got("toque")) == 6, "protegido no recibe")
    await ready(a, b)
    await burst(a, b, 1)
    chk(len(a.got("toque")) == 7, "pasada la protección, sí")
    b.flags = 4
    await both(a, b, 2)
    chk(a.got("derribo")[-1]["de"] == a.yo and a.got("derribo")[-1]["p"]["0"][1] == 2, "si se estrella tocado, el derribo es de quien le dio")
    c = await F(port).open(a.sala, "Cleo")
    chk(c.table()["p"]["0"] == [6, 2, 0] and c.table()["manda"] == a.yo, "quien entra ve el marcador")
    c.flags = 5
    await c.st()
    c.flags = 4
    await c.st()
    await asyncio.sleep(0.1)
    chk(a.got("derribo", a=c.yo) and a.got("derribo", a=c.yo)[0]["de"] is None, "estrellarse solo: una caída, de nadie")
    n = []
    while not await old.quiet(0.3):
        n.append(old.extra)
    t = {json.loads(m)["t"] for m in n if isinstance(m, str)}
    chk(t <= {"entra", "sale", "nombre", "avion"}, "el navegador de antes no recibe nada nuevo", t)
    raw = STATE.pack(1, 255, 1, 1, *b.pos, 32767, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 255)
    await old.send(raw)
    await asyncio.sleep(0.15)
    chk(a.seen[old.yo][1] == 31 and a.seen[old.yo][39] == 0, "ni dispara", a.seen[old.yo][1])
    await old.bye()
    await bye(a, b, c)


async def forged(port):
    print("lo inventado")
    a, b = await pair(port)

    async def no(que, f):
        n = len(a.got("toque"))
        await f()
        await asyncio.sleep(0.08)
        chk(len(a.got("toque")) == n, que)
        await both(a, b, 2)

    async def shoot(**k):
        r = await b.st(**k.pop("foe", {})), await a.st(True, **k)
        await asyncio.sleep(HZ)
        await a.hit(b.yo, r[1], r[0])

    async def noshot():
        s, o = await both(a, b)
        await a.hit(b.yo, s, o)

    async def junk():
        s, o = await both(a, b, shot=True)
        for m in ({}, {"id": 7, "s": s, "o": o}, {"id": a.yo, "s": s, "o": o}, {"id": True, "s": s, "o": o}, {"id": "1", "s": s, "o": o}, {"id": b.yo, "s": s}, {"id": b.yo, "s": s, "o": 60000}, {"id": b.yo, "s": 60000, "o": o},
                  {"id": b.yo, "s": [1], "o": {"a": 1}}, {"id": b.yo, "s": None, "o": None}, {"id": -1, "s": s, "o": o}, {"id": 1e99, "s": s, "o": o}):
            await a.send({"t": "dio", **m})
    await no("sin haber disparado: nada", noshot)
    await no("mensajes sin sentido (y a uno mismo, y a quien no está): nada", junk)
    await no("apuntando a otro lado", lambda: shoot(q=(23170, 0, 0, 23170)))
    await no("apuntando al revés", lambda: shoot(q=(0, 0, 0, 32767)))
    await no("10 m a un lado", lambda: shoot(foe={"pos": (50.0, 10.0, b.pos[2])}))
    b.pos = aim(400)
    await both(a, b, 20)
    await no("a 400 m", lambda: shoot(foe={}))
    b.pos = aim(50)
    await both(a, b, 20)
    for f, t in ((9, "en pausa"), (2, "en la mano"), (4, "roto")):
        if f != 4:
            await no("a quien está " + t, lambda f=f: shoot(foe={"flags": f}))
    await no("rasante, a 1 m del suelo: ni dar", lambda: shoot(foe={"pos": (50.0, 0.0, -1.0)}))
    n = getattr(b, "shots", 0)
    await a.st(True, pos=(0.0, 0.0, -1.0))
    await asyncio.sleep(0.1)
    chk(getattr(b, "shots", 0) == n, "ni disparar")
    await both(a, b, 20)
    s0, o0 = await both(a, b)
    await both(a, b, 28)

    async def late():
        s, o = await both(a, b, shot=True)
        await a.hit(b.yo, s, o0)
    await no("diciendo que lo veía donde estaba hace dos segundos", late)

    async def slow():
        s, o = await both(a, b, shot=True)
        await both(a, b, 40)
        await a.hit(b.yo, s, o)
    await no("un disparo de hace tres segundos", slow)
    n = getattr(b, "shots", 0)
    await a.st(pos=(900.0, 900.0, -30.0))
    await a.st(True, pos=(900.0, 900.0, -30.0))
    await asyncio.sleep(0.1)
    chk(getattr(b, "shots", 0) == n, "aparecer de golpe en otro sitio y disparar: no")
    a.pos = (0.0, 0.0, -30.0)
    await both(a, b, 20)
    n = len(a.got("toque"))
    await burst(a, b, 1)
    chk(len(a.got("toque")) == n + 1, "y después de todo eso, uno bueno sigue valiendo")
    await bye(a, b)
    a, b = await pair(port)
    v = (0.0, 25.0, 0.0)                                         # cruzando a 25 m/s: entre dos paquetes, y con el siguiente aún por llegar
    for j, want in ((0.0, 1), (0.066, 1), (0.25, 1), (0.6, 0)):
        n = len(a.got("toque"))
        await b.st(pos=(50.0, -25.0 * j, aim(50)[2]), vel=v)
        o = b.n
        s = await a.st(True)
        await asyncio.sleep(HZ)
        await a.hit(b.yo, s, o)
        await asyncio.sleep(0.2)
        chk(len(a.got("toque")) - n == want, f"cruzando a 25 m/s, visto {j * 1000:.0f} ms después de su paquete: {'vale' if want else 'no'}")
    await bye(a, b)


async def rate(port):
    print("abusar")
    a, b = await pair(port)
    n = getattr(b, "shots", 0)
    t = time.monotonic()
    ok = 0
    while time.monotonic() - t < 4:                              # 25 disparos por segundo, todos perfectos, y a la vez dos avisos de cada uno
        o = await b.st()
        s = await a.st(True)
        await a.hit(b.yo, s, o)
        await asyncio.sleep(0.04)
        ok += 1
    await asyncio.sleep(0.2)
    n = getattr(b, "shots", 0) - n
    chk(ok > 60 and 20 <= len(a.got("toque")) + n and n <= 8 * 4 + 6, "disparando sin parar 4 s: pasan los de la cadencia, no más", f"{ok} pedidos, {n} salen")
    chk(len(a.got("derribo")) <= 3, "y los derribos, los que caben entre vuelta y vuelta", len(a.got("derribo")))
    chk(a.ws.close_code is None, "sin que se le corte")
    await asyncio.sleep(0.6)
    n = getattr(b, "shots", 0)
    t = time.monotonic()
    while time.monotonic() - t < 10:
        await a.st(True)
        await b.st()
        await asyncio.sleep(1 / 9)
    await asyncio.sleep(0.2)
    n = getattr(b, "shots", 0) - n
    chk(30 <= n <= 26 + 3.4 * 10 + 3, "diez segundos seguidos: se calienta", f"{n} disparos")
    await bye(a, b)
    a, b = await pair(port)
    m = len(b.news)
    for k in range(1500):                                        # avalancha de avisos falsos, de roto/entero y del interruptor
        await a.send('{"t":"dio","id":1,"s":1,"o":1}' if k % 3 else '{"t":"combate","on":%s}' % ("true" if k % 2 else "false"))
        if k % 20 == 0:
            await a.st(flags=4 if k % 40 else 1)
    a.task.cancel()
    await asyncio.sleep(0.05)
    chk(await a.closed() == 1008, "una avalancha de avisos: se corta la conexión, como con cualquier otra")
    await asyncio.sleep(0.5)
    chk(len(b.news) - m <= 6 and b.ws.close_code is None, "y a los demás apenas les llega", [x["t"] for x in b.news[m:]])
    await bye(a, b)
    a, b = await pair(port)
    m = len(b.news)
    for k in range(60):
        await a.st(flags=1 if k % 2 else 4)
        await asyncio.sleep(1 / 20)
    k = [x["t"] for x in b.news[m:]]
    chk(len(k) <= 6, "romperse y arreglarse 20 veces por segundo: un aviso por vuelta como mucho", k)
    await bye(a, b)


async def switches(port):
    print("el interruptor y quién manda")
    a, b = await pair(port, combate=True)
    await b.send({"t": "combate", "on": False})
    await asyncio.sleep(2.3)
    chk(b.table()["on"] is True, "quien no manda no lo cambia")
    for v in ("no", 0, None):
        await a.send({"t": "combate", "on": v})
    await asyncio.sleep(2.2)
    chk(a.table()["on"] is True, "ni con algo que no sea sí o no")
    await a.send({"t": "combate", "on": False})
    await both(a, b, 32)
    chk(a.table()["on"] is False and b.table()["on"] is False, "quien manda lo apaga, y lo ven todos")
    n = getattr(b, "shots", 0)
    s, o = await both(a, b, shot=True)
    await a.hit(b.yo, s, o)
    await asyncio.sleep(0.15)
    chk(getattr(b, "shots", 0) == n and not a.got("toque") and b.seen[a.yo][1] == 1, "apagado: ni se dispara ni se recibe")
    b.flags = 4
    await both(a, b, 2)
    chk(not a.got("derribo"), "ni cuentan las caídas")
    c = await F(port).open(a.sala, "Cleo", combate=True)
    chk(c.table()["on"] is False, "quien entra no lo cambia al entrar")
    await bye(a)
    await asyncio.sleep(0.2)
    chk(b.table()["manda"] == b.yo and str(a.yo) not in b.table()["p"], "se va quien mandaba: manda el siguiente")
    await bye(b, c)
    d = await F(port).open(nombre="Dora", combate=False)
    chk(d.table()["on"] is False, "crear la sala ya apagada")
    await bye(d)
    o = await P(port).open()
    e = await F(port).open(o.sala)
    chk(e.table()["on"] is True and e.table()["manda"] == e.yo, "sala creada por un navegador de antes: manda el primero que sabe", e.table())
    await o.bye()
    await bye(e)


async def cut(port, srv):
    print("cortes")
    K = "llavedeana1234567890"
    a, b = await pair(port, llave=K)
    await burst(a, b, 6)
    b.flags = 4
    await both(a, b, 9)
    b.flags = 1
    await ready(b, a, 1.4)
    a2 = await F(port).open(a.sala, "Ana", llave=K)
    chk(a2.yo == a.yo and a2.table()["p"][str(a.yo)][1:] == [1, 0] and a2.table()["manda"] == a.yo, "vuelve con su llave antes de que se note: mismo marcador y sigue mandando", a2.table())
    await both(a2, b, 20)
    await a2.hit(b.yo, a.n, b.n)
    await asyncio.sleep(0.1)
    chk(not a2.got("toque"), "un disparo de la conexión de antes ya no vale")
    a2.task.cancel()
    await a2.bye()
    await asyncio.sleep(0.2)
    c = await F(port).open(a.sala, "Cleo")
    chk(b.table()["manda"] in (b.yo, c.yo) and c.yo == a.yo and c.table()["p"][str(c.yo)] == [6, 0, 0], "si su sitio lo ocupa otra persona, no hereda nada", c.table())
    a3 = await F(port).open(a.sala, "Ana", llave=K)
    chk(a3.yo != a.yo and a3.table()["p"][str(a3.yo)][1:] == [1, 0] and a3.table()["manda"] == a3.yo, "y al volver, en otro sitio, recupera lo suyo", a3.table())
    x = await F(port).open(a.sala, "Otra", llave="otrallave1234567890")
    chk(x.table()["p"][str(x.yo)] == [6, 0, 0], "con otra llave no")
    chk(K not in json.dumps(b.news + c.news + a3.news), "la llave no se enseña a nadie")
    await bye(a3, b, c, x)
    a, b = await pair(port)
    await a.send({"t": "combate", "on": False})
    await asyncio.sleep(2.2)
    await asyncio.to_thread(stop, srv)
    srv = await asyncio.to_thread(lambda: serve(port, **FAST))
    b2 = await F(port).open(a.sala, "Beto", combate=b.table()["on"])
    a2 = await F(port).open(a.sala, "Ana", combate=a.table()["on"])
    chk(b2.table()["on"] is False and a2.table()["p"] == {"0": [6, 0, 0], "1": [6, 0, 0]}, "tras reiniciar el servidor: el interruptor como estaba, marcador a cero", a2.table())
    await bye(a2, b2)
    await asyncio.sleep(0.4)
    chk(info(port)["salas"] == 0, "al salir todos no queda sala")
    return srv


def alone():
    """La cuenta sola: el margen y lo que tarda."""
    print("la cuenta")
    import random
    r, ok, no = random.Random(4), 0, 0
    a = [1, 10.0, 0.0, 0.0, -30.0, 1.0, 0.0, 0.0, 0.0, 20.0, 0.0, 0.0, True, True]
    for _ in range(4000):
        d, e, w = r.uniform(3, 140), r.uniform(0, 8), r.uniform(0, 2 * math.pi)
        x = aim(d)
        b = [1, 10.0 + d / 160 - 0.3, x[0], x[1] + e * math.cos(w), x[2] + e * math.sin(w), 1, 0, 0, 0, 0.0, 0.0, 0.0, True, True]
        y = C.credible(a, b, 10.5)
        ok += y and e < 2.8 or not y and e > 3.3 or 2.8 <= e <= 3.3
        no += 1
    chk(ok == no, "a menos de 2,8 m vale y a más de 3,3 no, de 3 a 140 m", f"{ok} de {no}")
    t = time.perf_counter()
    for _ in range(20000):
        C.credible(a, b, 10.5)
    chk((us := (time.perf_counter() - t) / 20000 * 1e6) < 100, "cada impacto cuesta poco", f"{us:.0f} µs")
    room = {}
    p = type("Q", (), {"war": True, "key": None, "code": "X", "id": 0, "say": lambda s, x: None})()
    room[0] = p
    C.joins(p, room, None, 0.0)
    v = STATE.unpack(STATE.pack(1, 33, 1, 1, 0, 0, -30, 32767, 0, 0, 0, 2000, 0, 0, 0, 0, 0, 0, 0, 0))
    t = time.perf_counter()
    for k in range(20000):
        C.state(p, room, v, k / 15)
    chk((us := (time.perf_counter() - t) / 20000 * 1e6) < 40, "y cada estado", f"{us:.1f} µs")
    del room[0]
    C.leaves(p, room, 0.0)
    chk(C._wars == {}, "y no queda nada guardado")


async def main():
    alone()
    port = free()
    srv = serve(port, **FAST)
    await good(port)
    await forged(port)
    await rate(port)
    await switches(port)
    srv = await cut(port, srv)
    log = open(os.path.join(TR.TMP, "log.txt")).read()
    chk("Traceback" not in log and "Ana" not in log and "llave" not in log and "10.1." not in log, "en el registro no hay fallos, nombres, llaves ni direcciones", "" if "Traceback" not in log else log[log.index("Traceback"):][:1800])
    print(f"{TR.ok} bien, {TR.bad} mal")
    return TR.bad


if __name__ == "__main__":
    sys.exit(bool(asyncio.run(main())))

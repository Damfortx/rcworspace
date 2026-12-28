"""Pruebas de las salas del simulador (app/rooms.py + app/public.py), sin navegador, alrededor de un minuto:
    nice -n 15 .venv/bin/python docs/avion/tests/test_rooms.py [--medir SEGUNDOS]
Arranca su propia web (puerto libre entre 8210 y 8229, datos en una carpeta temporal), entra como varias personas y al terminar cierra lo suyo.
--medir: además, bytes por persona y hora con 2 y con 8 pilotos volando a 15/s y la CPU que gasta el servidor."""
import asyncio
import atexit
import http.client
import json
import math
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, WEB)
from websockets.asyncio.client import connect  # noqa: E402
from websockets.exceptions import ConnectionClosed, InvalidStatus  # noqa: E402

MEDIR = float(sys.argv[sys.argv.index("--medir") + 1]) if "--medir" in sys.argv else 0
TMP = tempfile.mkdtemp(prefix="salas-")
PLANE = json.load(open(os.path.join(HERE, "designs", "triplane.json")))["designs"]["def"]
SMALL = {"wing": {"span": 900, "root_chord": 180}}
STATE = struct.Struct("<BBHI3f4h3h4bBB")
ok = bad = 0
live, ips = [], [0]


def chk(x, t, extra=""):
    global ok, bad
    ok, bad = (ok + 1, bad) if x else (ok, bad + 1)
    print("  ✓" if x else "  ✗", t, extra, flush=True)
    return x


def free():
    for p in reversed(range(8210, 8230)):                        # (test_sim_multi.py los coge desde abajo)
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                pass
    raise SystemExit("no hay puerto libre entre 8210 y 8229")


def serve(port, **fast):
    """La web de verdad. fast: tiempos de app/rooms.py más cortos, para no esperar un minuto."""
    env = {**os.environ, "MECH3D_WORK": os.path.join(TMP, "w"), "MECH3D_DATA": os.path.join(TMP, "d"), "MECH3D_TRUST_PROXY": "1", "MECH3D_DEBUG": "1", "PORT": str(port),
           "HOST": "127.0.0.1", "PYTHONDONTWRITEBYTECODE": "1"}
    code = "from app import rooms, public\n" + "".join(f"rooms.{k} = {v}\n" for k, v in fast.items()) + "public.main()"
    p = subprocess.Popen([sys.executable, "-c", code], cwd=WEB, env=env, stdout=open(os.path.join(TMP, "log.txt"), "a"), stderr=subprocess.STDOUT)
    live.append(p)
    for _ in range(300):
        try:
            if get(port, "/healthz")[0] == 200:
                return p
        except OSError:
            time.sleep(0.1)
    raise SystemExit("la web no arranca: " + open(os.path.join(TMP, "log.txt")).read()[-2000:])


def stop(p):
    p.send_signal(signal.SIGTERM)
    p.wait(20)
    live.remove(p)


@atexit.register
def end():
    for p in live:
        p.kill()
        p.wait()
    shutil.rmtree(TMP, ignore_errors=True)


def get(port, path, body=None, **h):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    c.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, {"X-Real-IP": "10.9.9.9", **({"Content-Type": "application/json"} if body is not None else {}), **h})
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read()


def info(port):
    return json.loads(get(port, "/debugz")[2])


def rss(p):
    return int(open(f"/proc/{p.pid}/statm").read().split()[1]) * 4 / 1024


def state(seq=1, pos=(1.0, 2.0, -3.0), q=(32767, 0, 0, 0), flags=1, t=1000):
    return STATE.pack(1, flags, seq & 65535, t, *pos, *q, 100, -200, 300, 10, -20, 30, 40, 200, 7)


class P:
    """Una persona conectada."""

    def __init__(self, port):
        self.port = port

    async def open(self, sala=None, nombre="", avion=SMALL, ip=None, raw=None, origin=None, host=None, **more):
        ips[0] += 1
        self.ip = ip or f"10.1.{ips[0] >> 8}.{ips[0] & 255}"
        self.ws = await connect(f"ws://127.0.0.1:{self.port}/api/fly", origin=origin or f"http://127.0.0.1:{self.port}", additional_headers={"X-Real-IP": self.ip}, compression=None,
                                proxy=None, max_size=None, max_queue=None, close_timeout=1)
        if raw is not False:
            try:
                await self.ws.send(raw if raw is not None else json.dumps({"t": "hola", "v": 1, "sala": sala, "nombre": nombre, "avion": avion, **more}, separators=(",", ":")))
            except ConnectionClosed:                            # (ya se negó sin esperar al saludo: lo que dijo está por leer)
                pass
            self.hi = await self.text()
            if self.hi["t"] == "dentro":
                self.sala, self.yo = self.hi["sala"], self.hi["yo"]
        return self

    async def next(self, s=3.0):
        async with asyncio.timeout(s):
            return await self.ws.recv()

    async def text(self, t=None, s=3.0):
        while True:
            m = await self.next(s)
            if isinstance(m, str) and (t is None or json.loads(m)["t"] == t):
                return json.loads(m)

    async def fly(self, s=3.0):
        """{id: 39 bytes} del próximo paquete de vuelo."""
        while True:
            m = await self.next(s)
            if isinstance(m, bytes):
                assert m[0] == 2 and len(m) == 2 + 40 * m[1], (len(m), m[:2])
                return {m[2 + 40 * i]: m[3 + 40 * i:42 + 40 * i] for i in range(m[1])}

    async def sees(self, i):
        while i not in await self.fly():
            pass
        return True

    async def quiet(self, s=0.4):
        """¿No llega nada en ese rato?"""
        try:
            self.extra = await self.next(s)
            return False
        except TimeoutError:
            return True

    async def closed(self, s=5.0):
        try:
            async with asyncio.timeout(s):
                while True:
                    await self.ws.recv()
        except ConnectionClosed as e:
            return e.rcvd.code if e.rcvd else 1006
        except TimeoutError:
            return None

    async def send(self, m):
        await self.ws.send(m if isinstance(m, (str, bytes)) else json.dumps(m, separators=(",", ":")))

    async def bye(self):
        await self.ws.close()


async def refused(port, **k):
    """Cómo se niega: 'llena', 'mala'…, el estado HTTP o 'dentro'."""
    p = P(port)
    try:
        await p.open(**k)
    except InvalidStatus as e:
        return e.response.status_code
    except ConnectionClosed as e:
        return f"cierre {e.rcvd.code if e.rcvd else 1006}"
    r = p.hi.get("por") or p.hi["t"]
    await p.bye()
    return r


async def greet(port):
    print("saludo, dos y ocho pilotos")
    a = await P(port).open(nombre="  Ana\u202e María\n de los Ángeles ", avion=PLANE)
    chk(a.hi["t"] == "dentro" and len(a.sala) == 8 and set(a.sala) <= set("23456789ABCDEFGHJKMNPQRSTUVWXYZ") and a.yo == 0 and a.hi["otros"] == [], "crea la sala", a.sala)
    b = await P(port).open(a.sala.lower(), "Beto")
    e = await a.text()
    o = b.hi["otros"][0]
    chk(b.sala == a.sala and b.yo == 1 and o["id"] == 0 and o["nombre"] == "Ana María de los", "el segundo ve al primero, con su nombre limpio", repr(o["nombre"]))
    chk(o["avion"]["wing"]["span"] == PLANE["wing"]["span"] and "wing3" in o["avion"] and not {"name", "radio", "foam", "balsa", "assist"} & set(o["avion"]), "el avión llega entero menos lo que no se dibuja", f'{len(json.dumps(o["avion"], separators=(",", ":")))} B')
    chk(e == {"t": "entra", "id": 1, "nombre": "Beto", "avion": e["avion"]} and e["avion"]["wing"]["span"] == 900, "el primero se entera")
    s = state(5, flags=255)
    await a.send(s)
    f = await b.fly()
    chk(f == {0: bytes([31]) + s[2:39] + b"\0"}, "el vuelo llega tal cual (banderas y reservado, saneados)")
    chk(await a.quiet(), "a uno no le llega su propio vuelo")
    c = await P(port).open(a.sala)
    chk(await c.fly() == f, "quien entra recibe ya dónde están los demás, aunque estén parados")
    await c.bye()
    chk((await a.text("sale"))["id"] == 2, "aviso de salida")
    more = [await P(port).open(a.sala, f"P{i}") for i in range(6)]
    chk(sorted(p.yo for p in more) == [2, 3, 4, 5, 6, 7] and len(more[-1].hi["otros"]) == 7, "ocho en la sala")
    chk(await refused(port, sala=a.sala) == "llena", "el noveno: llena")
    await more[0].send(state(9))
    got = await asyncio.gather(*(p.sees(2) for p in [a, b, *more[1:]]))
    chk(all(got), "a los otros siete les llega")
    await more[0].bye()
    chk((await a.text("sale"))["id"] == 2, "sale uno")
    n = await P(port).open(a.sala, "Nuevo")
    chk(n.yo == 2, "su sitio queda libre")
    await b.send({"t": "nombre", "nombre": "Uno"})
    await b.send({"t": "nombre", "nombre": "Beto 2"})
    await b.send({"t": "avion", "avion": PLANE})
    x = [await n.text(s=5), await n.text(s=5)]
    chk({m["t"] for m in x} == {"nombre", "avion"} and x[0] == {"t": "nombre", "id": 1, "nombre": "Beto 2"} and x[1]["avion"]["wing"]["span"] == PLANE["wing"]["span"], "cambiar de nombre y de avión: llega lo último")
    await b.send({"t": "avion", "avion": {"wing": 3}})
    chk(await n.quiet(2.5), "un avión malo a media partida no llega a nadie")
    for p in (a, b, n, *more[1:]):
        await p.bye()
    await asyncio.sleep(0.3)
    chk(info(port)["salas"] == 0 and info(port)["pilotos"] == 0 and info(port)["ips"] <= 1, "al salir todos no queda nada")


async def wrong(port):
    print("lo que no vale")
    for k, v in {"sala": ["ABC", "AAAAAAA0", "AAAAAAAAA", 5, "../../etc", ["AAAAAAAA"], "ÁAAAAAAA"], "avion": [None, 3, [], {}, {"wing": {}}, {"wing": {"span": "x", "root_chord": 1}}, {"wing": {"span": 900, "root_chord": 100}, "cuts": {"wing": [1] * 5000}}]}.items():
        r = [await refused(port, **{k: x}) for x in v]
        chk(set(r) == {"mala"}, f"{k} que no vale: mala", set(r))
    for t, r in {"": "mala", "hola": "mala", "[]": "mala", "[" * 3000: "mala", '{"t":"x"}': "mala", '{"t":"hola","v":2}': "version", '{"t":"hola","v":1,"sala":null,"avion":{"wing":{"span":NaN,"root_chord":100}}}': "mala", "x" * 200_000: "mala"}.items():
        if (y := await refused(port, raw=t)) != r:
            chk(False, f"saludo {t[:30]!r}", y)
    chk(await refused(port, raw=b"\x01\x02") == "mala", "saludos mal hechos: mala (y versión)")
    chk(await refused(port, raw="x" * 300_000) == "cierre 1009", "saludo de 300 KB: se corta sin leerlo entero")
    names = {"mira www.x.com": "", "a@b.com": "", "https://hola.es": "", "x": "x", 5: "", "\u200b\u202e": "", "<b>Leo</b>": "bLeob", "600 123 456 7": "", "Zoë O'Neil": "Zoë O'Neil", "Иван": "Иван", "a" * 40: "a" * 16, "\u3164": ""}
    p = await P(port).open()
    out = {}
    for n in names:
        q = await P(port).open(p.sala, n)
        out[n] = (await p.text("entra"))["nombre"]
        await q.bye()
    chk(out == names, "nombres: sin enlaces, teléfonos ni invisibles, 16 letras", {k: v for k, v in out.items() if names[k] != v} or "")
    chk(await refused(port, origin="https://otra.example") == 403 and await refused(port, origin="null") == 403, "desde otra web: 403")
    chk(await refused(port, origin="https://rcplaneworkshop.com") == "dentro", "desde la nuestra: sí")
    q = await P(port).open(p.sala)
    await p.send(state(1))
    chk(0 in await q.fly(), "un estado bueno pasa")
    nan, inf = math.nan, math.inf
    for s in (state(pos=(nan, 0, 0)), state(pos=(0, inf, 0)), state(pos=(0, 0, -inf)), state(pos=(5001, 0, 0)), state(pos=(3e38, 0, 0)), state(q=(0, 0, 0, 0)), state()[:39], state() + b"x", b"", b"\x02" + state()[1:], b"\x01"):
        await p.send(s)
    chk(await q.quiet(), "NaN, infinitos, lejos, sin giro o de otro tamaño: se tiran")
    await p.send(state(2, pos=(4999, 0, 0)))
    chk(0 in await q.fly(), "…y sigue dentro")
    await p.send('{"t":"nombre","nombre":"' + "a" * 3000 + '"}')
    await p.send('{"t":"loquesea"}')
    chk(await q.quiet(2.5), "un texto largo o desconocido se ignora")
    same = [await P(port).open(ip="10.7.7.7")]
    same += [await P(port).open(same[0].sala, ip="10.7.7.7") for _ in range(7)]
    chk([p.hi["t"] for p in same] == ["dentro"] * 8, "ocho amigos con el mismo Wi-Fi: todos dentro")
    same += [await P(port).open(ip="10.7.7.7") for _ in range(3)]
    chk([p.hi["t"] for p in same] == ["dentro"] * 11 and await refused(port, ip="10.7.7.7") == "limite", "una IP abre cuatro salas; la quinta: limite")
    same += [await P(port).open(same[8].sala, ip="10.7.7.7") for _ in range(5)]
    x = [p.hi["t"] for p in same] + [await refused(port, sala=same[8].sala, ip="10.7.7.7")]
    chk(x == ["dentro"] * 16 + ["limite"], "la diecisiete conexión de una IP: limite", x[-1])
    for x in (p, q, *same):
        await x.bye()
    k = "llave" * 4
    a = await P(port).open(nombre="Ana", llave=k)
    b = await P(port).open(a.sala)
    a2 = await P(port).open(a.sala, "Ana", llave=k)
    chk(a2.yo == a.yo and len(a2.hi["otros"]) == 1, "volver con la misma llave: el mismo sitio")
    chk(await a.closed() == 4001, "y la conexión vieja se cierra (4001)")
    chk([m async for m in _drain(b)] == [], "los demás no ven ni salida ni entrada")
    for x in (a2, b):
        await x.bye()


async def _drain(p, s=0.3):
    while not await p.quiet(s):
        yield p.extra


async def codes(port):
    """El tope de salas."""
    ps = [await P(port).open() for _ in range(40)]
    chk(len({p.sala for p in ps}) == 40 and await refused(port) == "limite" and await refused(port, sala=ps[0].sala) == "dentro", "40 salas; otra: limite; entrar en una de ellas, sí")
    r = await asyncio.gather(*(asyncio.to_thread(get, port, "/healthz") for _ in range(20)))
    chk(all(x[0] == 200 for x in r), "la web contesta con todas las salas abiertas")
    await asyncio.gather(*(p.bye() for p in ps))


async def flood(port):
    print("inundaciones y lentos")
    a = await P(port).open()
    b = await P(port).open(a.sala)
    t, n, big = time.monotonic(), 0, 0
    for i in range(150):                                        # 60/s durante 2,5 s: el doble de lo permitido
        await a.send(state(i))
        await asyncio.sleep(1 / 60)
    while not await b.quiet(0.3):
        n += 1
        big = max(big, len(b.extra))
    dt = time.monotonic() - t
    chk(big == 42 and n <= 15 * dt + 3 and n > 25, "se reenvían como mucho 15 por segundo", f"{n} en {dt:.1f} s")
    await a.send(state(7))
    chk(0 in await b.fly(), "y quien se pasó un poco sigue dentro")
    c = await P(port).open(a.sala)

    async def pour(p, m):
        try:
            for _ in range(20000):
                await p.ws.send(m)
        except ConnectionClosed:
            pass
    top = 0.0
    job = asyncio.create_task(pour(c, state()))
    for _ in range(10):
        t = time.monotonic()
        await asyncio.to_thread(get, port, "/healthz")
        top = max(top, time.monotonic() - t)
    code = await c.closed(8)
    job.cancel()
    chk(code in (1008, 1006), "20000 mensajes seguidos: fuera", code)
    chk(top < 0.5, "mientras, la web contesta", f"{top * 1000:.0f} ms como mucho")
    d = await P(port).open(a.sala)
    job = asyncio.create_task(pour(d, '{"t":"avion","avion":"' + "x" * 200_000 + '"}'))
    code = await d.closed(8)
    job.cancel()
    chk(code in (1008, 1006), "mensajes de 200 KB seguidos: fuera", code)
    g = await P(port).open(a.sala)
    before = info(port)["pilotos"]
    try:
        await g.ws.send(["x" * 4096] * 75)                      # 300 KB en trozos: el tope es del mensaje, no de cada trozo
    except ConnectionClosed:
        pass
    chk(await g.closed(8) in (1009, 1006), "un mensaje de 300 KB partido en trozos: fuera también")
    await asyncio.sleep(0.2)
    chk(info(port)["pilotos"] == before - 1, "y su sitio queda libre")
    e = await P(port).open(a.sala)
    await e.send("x" * 300_000)
    chk(await e.closed() == 1009, "300 KB: fuera (1009)")
    s = await asyncio.to_thread(raw_open, port, "10.8.0.1")
    s.sendall(b"\x89\x80abcd" * 5000)                           # pings sin leer las respuestas
    chk(info(port)["pilotos"] >= 2, "una lluvia de pings no tira nada")
    s.close()
    for p in (a, b):
        await p.bye()


def raw_open(port, ip, sala=None):
    """Un cliente que saluda y no vuelve a leer, con el sitio de recepción pequeño."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
    s.connect(("127.0.0.1", port))
    s.sendall((f"GET /api/fly HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: http://127.0.0.1:{port}\r\nX-Real-IP: {ip}\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n"
               "Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: MDEyMzQ1Njc4OWFiY2RlZg==\r\n\r\n").encode())
    s.settimeout(5)
    assert b" 101 " in s.recv(400)
    if sala:
        s.sendall(frame(json.dumps({"t": "hola", "v": 1, "sala": sala, "nombre": "lento", "avion": SMALL}).encode(), 1))
    return s


def frame(b, op=2):
    n = len(b)
    return bytes([128 | op]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n)) + b"\0\0\0\0" + b


async def slow(port, srv):
    """Un lento en una sala con siete que vuelan: a los demás no les afecta y al volver a leer está al día."""
    ps = [await P(port).open() for _ in range(1)]
    ps += [await P(port).open(ps[0].sala) for _ in range(6)]
    s = await asyncio.to_thread(raw_open, port, "10.8.0.2", ps[0].sala)
    await asyncio.sleep(0.5)
    m0, got = rss(srv), 0

    async def read(p):
        nonlocal got
        while True:
            m = await p.ws.recv()
            got += isinstance(m, bytes)
    rs = [asyncio.create_task(read(p)) for p in ps]
    t0 = time.monotonic()
    i = 0
    while time.monotonic() - t0 < 20:
        i += 1
        for p in ps:
            await p.send(state(i, t=i))
        if i % 15 == 0:                                         # (da señales de vida: no es que se fuera)
            await asyncio.to_thread(s.sendall, frame(state()))
        await asyncio.sleep(1 / 15)
    for r in rs:
        r.cancel()
    chk(got > 7 * 15 * 20 * 0.85, "a los otros siete les llega todo", f"{got} paquetes")
    chk(rss(srv) - m0 < 3, "y la memoria no crece", f"{rss(srv) - m0:+.1f} MB")

    def tail():
        """Todo lo que tenía guardado, y de cuándo es lo último."""
        b, s2 = b"", time.monotonic()
        s.settimeout(0.7)
        try:
            while time.monotonic() - s2 < 5:
                x = s.recv(65536)
                if not x:
                    break
                b += x
        except TimeoutError:
            pass
        return b
    b = await asyncio.to_thread(tail)
    k = b.rfind(b"\x02\x07")
    last = struct.unpack_from("<I", b, k + 2 + 4)[0] if k >= 0 else 0
    full = i * (4 + 2 + 7 * 40)
    chk(len(b) < min(150_000, full), "al lento sólo le esperaban unos KB", f"{len(b)} B de {full}")
    chk(k >= 0 and i - last < 5, "y lo último que recibe es lo de ahora", f"paquete {last} de {i}")
    s.close()
    for p in ps:
        await p.bye()


async def quiet(port):
    print("callados (con los tiempos acortados)")
    a = await P(port).open()
    b = await P(port).open(a.sala)
    t = time.monotonic()
    for _ in range(8):
        await a.send({"t": "latido"})
        await asyncio.sleep(0.5)
    chk((await a.text("sale"))["id"] == 1 and await b.closed() == 4000, "sin noticias: fuera (4000), y los demás se enteran", f"{time.monotonic() - t:.1f} s")
    await a.send(state())
    chk(await a.quiet(0.5), "con un latido se sigue dentro")
    c = await P(port).open(raw=False)
    t = time.monotonic()
    chk((await c.text(s=5)).get("por") == "mala" and await c.closed() == 1008, "quien no saluda: fuera", f"{time.monotonic() - t:.1f} s")
    await a.bye()


def web(port):
    print("la web, igual que siempre")
    st, h, b = get(port, "/workshop")
    chk(st == 200 and b"<html" in b and "connect-src 'self'" in h["content-security-policy"], "/workshop; la política deja conectar con el mismo sitio")
    chk(get(port, "/")[0] == 200 and get(port, "/es")[0] == 200 and get(port, "/healthz")[0] == 200, "/, /es y /healthz")
    st, h, b = get(port, "/api/plane/default")
    chk(st == 200 and json.loads(b), "/api/plane/default")
    st, h, b = get(port, "/api/plane/stats", PLANE)
    chk(st == 200 and json.loads(b), "POST /api/plane/stats")
    up = {"Connection": "Upgrade", "Upgrade": "websocket", "Sec-WebSocket-Version": "13", "Sec-WebSocket-Key": "MDEyMzQ1Njc4OWFiY2RlZg=="}
    chk(get(port, "/healthz", **up)[0] == 200 and get(port, "/api/plane/default", **up)[0] == 200, "pedir WebSocket en otra dirección: se ignora, como antes")
    chk(get(port, "/api/fly")[0] == 404 and get(port, "/api/fly", {})[0] == 404, "/api/fly sin WebSocket: 404")
    with socket.create_connection(("127.0.0.1", port)) as s:
        s.settimeout(20)
        s.sendall(b"GET /api/fly HTTP/1.1\r\nHost: x\r\nUpgr")
        t = time.monotonic()
        try:
            x = s.recv(10)
        except ConnectionResetError:
            x = b""
        chk(x == b"" and 13 < time.monotonic() - t < 18, "cabeceras a medias: se corta a los 15 s, como antes", f"{time.monotonic() - t:.1f} s")


async def measure(port, srv, n, secs):
    ps = [await P(port).open(avion=PLANE)]
    ps += [await P(port).open(ps[0].sala, avion=PLANE) for _ in range(n - 1)]
    down = [0] * n
    msgs = [0] * n

    async def read(i):
        while True:
            m = await ps[i].ws.recv()
            down[i] += len(m) + (2 if len(m) < 126 else 4)
            msgs[i] += 1

    async def send(i):
        t = time.monotonic() + i * 0.0083
        k = 0
        while True:
            await asyncio.sleep(max(0, t - time.monotonic()))
            k += 1
            await ps[i].send(state(k, pos=(k * 0.9, i, -20)))
            t += 1 / 15
    await asyncio.sleep(1)
    ts = [asyncio.create_task(f(i)) for i in range(n) for f in (read, send)]
    await asyncio.sleep(1)
    down[:], msgs[:] = [0] * n, [0] * n
    c0, t0 = cpu(srv), time.monotonic()
    await asyncio.sleep(secs)
    dt, c = time.monotonic() - t0, cpu(srv) - c0
    for t in ts:
        t.cancel()
    d, m = sum(down) / n / dt, sum(msgs) / n / dt
    wire = d + m * (22 + 52)                                    # TLS 1.3 (5 + 1 + 16) y TCP/IPv4 con marcas de hora (20 + 32), un paquete por mensaje
    print(f"  {n} pilotos: cada uno recibe {m:.1f} paquetes/s, {d:.0f} B/s = {d * 3600 / 1e6:.2f} MB/h ({wire * 3600 / 1e6:.2f} MB/h con TLS y TCP/IP); la sala entera {wire * n * 3600 / 1e6:.0f} MB/h; "
          f"cada uno envía {15 * 46 * 3600 / 1e6:.2f} MB/h; servidor {100 * c / dt:.1f} % de un núcleo", flush=True)
    for p in ps:
        await p.bye()


def cpu(p):
    x = open(f"/proc/{p.pid}/stat").read().rsplit(")", 1)[1].split()
    return (int(x[11]) + int(x[12])) / os.sysconf("SC_CLK_TCK")


async def main():
    port = free()
    srv = serve(port)
    m0 = rss(srv)
    print(f"puerto {port}, {m0:.0f} MB")
    await greet(port)
    await wrong(port)
    await codes(port)
    await flood(port)
    await slow(port, srv)
    await asyncio.sleep(3)
    x = info(port)
    chk(x["salas"] == x["pilotos"] == 0 and x["ips"] <= 1, "no queda ninguna sala ni persona", {k: x[k] for k in ("salas", "pilotos", "ips")})
    m1 = rss(srv)
    for _ in range(3):
        ps = [await P(port).open(avion=PLANE) for _ in range(30)]
        await asyncio.gather(*(p.bye() for p in ps))
    await asyncio.sleep(1)
    chk(rss(srv) - m1 < 4, "la memoria vuelve a su sitio tras más entradas y salidas", f"{m0:.0f} al arrancar, {m1:.0f} → {rss(srv):.0f} MB")
    if MEDIR:
        print("medidas")
        await measure(port, srv, 2, MEDIR)
        await measure(port, srv, 8, MEDIR)
    print("reinicio")
    a = await P(port).open(nombre="Ana")
    b = await P(port).open(a.sala)
    t = time.monotonic()
    await asyncio.to_thread(stop, srv)
    chk(time.monotonic() - t < 6 and await a.closed() == 1012 and await b.closed() == 1012, "al parar avisa (1012) y no se queda esperando", f"{time.monotonic() - t:.1f} s")
    srv = await asyncio.to_thread(lambda: serve(port, QUIET_S=3.0, HELLO_S=1.5))
    b2, a2 = await P(port).open(a.sala), await P(port).open(a.sala, "Ana")
    chk(b2.sala == a2.sala == a.sala and len(a2.hi["otros"]) == 1, "la sala vuelve con el mismo código")
    await a2.bye()
    await b2.bye()
    await quiet(port)
    web(port)
    log = open(os.path.join(TMP, "log.txt")).read()
    chk("Traceback" not in log and "10.1." not in log and "Ana" not in log and a.sala not in log, "en el registro no hay fallos, nombres, salas ni direcciones", "" if "Traceback" not in log else log[log.index("Traceback"):][:1500])
    print(f"{ok} bien, {bad} mal")
    return bad


if __name__ == "__main__":
    sys.exit(bool(asyncio.run(main())))

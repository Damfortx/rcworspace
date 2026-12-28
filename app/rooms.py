"""Volar con amigos: las salas del simulador. WebSocket en /api/fly que SÓLO reenvía entre quienes están en la misma sala (contrato: hola/dentro/no en texto, el vuelo en binario).
Todo vive en la memoria de este proceso (la web corre en uno solo) y se borra al salir el último: nada va al disco ni al registro, y nadie recibe la IP de otro.
Un código válido que no existe se crea: tras reiniciar el servidor (cada publicación) todos vuelven solos a la misma sala.
Cada piloto tiene su lista de avisos (corta, con tope) y, del vuelo de los demás, sólo lo ÚLTIMO de cada uno: quien lee despacio pierde fotogramas, no acumula cola.
Aquí no hay relojes en marcha si no hay nadie. Lo montan app/public.py y app/server.py. Pruebas: docs/avion/tests/test_rooms.py"""
import asyncio
import json
import re
import secrets
import socket
import struct
import unicodedata
from collections import deque
from urllib.parse import urlsplit

from starlette.websockets import WebSocketDisconnect

from app import combate, shared

PATH = "/api/fly"
SEATS, ROOMS = 8, 40                                            # personas por sala, salas a la vez
PER_IP, IP_ROOMS = 16, 4                                        # conexiones por IP (una sala entera con el mismo Wi-Fi, y lo que tarda en irse la conexión vieja de cada uno) y salas que puede tener abiertas: así llenar las 40 pide diez IP
MAX_OPEN = SEATS * ROOMS + 40                                   # conexiones en total (con las que están saludando)
MAX_HELLO, MAX_TEXT, MAX_NAME = 256 * 1024, 1024, 16            # bytes de un mensaje con diseño y de los demás; letras del nombre
RATE, BURST, OVER = 30.0, 60.0, 300.0                           # mensajes/s, de golpe, y cuántos de más (se tiran) antes de cortar
MAX_IN, IN_S = 600_000, 10.0                                    # bytes recibidos por conexión en esos segundos
HZ, HIDDEN_S, HIDDEN_GAP = 15.0, 6.0, 2.0                       # envíos/s a cada uno; a quien lleva tanto sin decir nada (pestaña escondida), uno cada 2 s
ALL_HZ = 2400.0                                                 # envíos/s entre todos: con más de 160 personas a la vez el ritmo baja (320 → 7,5/s) y la web no se entera
HELLO_S, QUIET_S, SEND_S, CHANGE_S = 10.0, 60.0, 10.0, 2.0      # para saludar; sin noticias; para que acepte un envío; entre cambios de avión o nombre
MAX_OUT, FAR_M = 64, 5000.0                                     # avisos pendientes de uno; metros desde el origen
LETTERS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE, KEY = re.compile(f"[{LETTERS}]{{8}}"), re.compile(r"[A-Za-z0-9]{16,40}")
STATE = struct.Struct("<BBHI3f4h3h4bBB")                        # tipo, banderas, seq, t_ms, pos, q, vel, mandos, gas, reservado
Q_MIN = (0.5 * 32767) ** 2
NO_DRAW = ("radio", "foam", "balsa", "assist")                  # del diseño, lo que no se ve
BLANK = set("\u115f\u1160\u3164\uffa0\u2800")                   # «letras» que no pintan nada
QUIET, REPLACED, SLOW, ABUSE, HUGE = 4000, 4001, 4002, 1008, 1009    # cierres (1012, reinicio, lo pone uvicorn)
_LOST = (WebSocketDisconnect, OSError, RuntimeError, TimeoutError)

_rooms, _ips = {}, {}                                           # código → {id: Pilot} · IP → conexiones abiertas
_clean = asyncio.Semaphore(2)                                   # diseños limpiándose a la vez (en otro hilo)


class No(Exception):
    """No entra: llena, mala, limite o version."""


class Pilot:
    __slots__ = ("ws", "id", "code", "name", "plane", "key", "out", "pend", "wake", "last", "sent", "state", "level", "over", "want", "changed", "job", "end", "ip", "war")

    def __init__(self, ws, ip, code, name, plane, key, war=None):
        t = asyncio.get_running_loop().time()
        self.ws, self.ip, self.code, self.name, self.plane, self.key = ws, ip, code, name, plane, key
        self.out, self.pend, self.wake, self.end = deque(), {}, asyncio.Event(), asyncio.get_running_loop().create_future()
        self.id, self.state, self.job, self.want, self.war = 0, None, None, {}, war      # war: lo suyo del combate (app/combate.py)
        self.last = self.changed = t
        self.sent, self.level, self.over = 0.0, BURST, 0.0

    def cut(self, code):
        if not self.end.done():
            self.end.set_result(code)

    def say(self, text):
        if len(self.out) >= MAX_OUT:
            self.cut(SLOW)
        else:
            self.out.append(text)
            self.wake.set()

    def card(self):
        return f'{{"id":{self.id},"nombre":{json.dumps(self.name)},"avion":{self.plane}}}'


def info():
    return {"salas": len(_rooms), "pilotos": sum(map(len, _rooms.values())), "ips": len(_ips)}


# ================================================================================================ lo que llega
def clean_name(v):
    """Una línea corta sin signos raros. «» si no hay nada que enseñar o lleva un enlace, un teléfono o una grosería (los mismos filtros que la comunidad)."""
    if not isinstance(v, str):
        return ""
    v = unicodedata.normalize("NFKC", v[:60])
    s = " ".join("".join(c if c.isalnum() and c not in BLANK or c in "._-+!?'’°#()" else " " if c.isspace() else "" for c in v).split())[:MAX_NAME].strip()
    return s if any(c.isalnum() for c in s) and not shared.bad_words(s) and not shared._LINK.search(shared.fold(v)) else ""


def clean_plane(o):
    """El diseño, por la misma criba que uno compartido → JSON en texto. Lanza No."""
    try:
        d = shared.clean_design(o)[0]
        for k in NO_DRAW:
            d.pop(k, None)
        s = shared._dump(d)
    except Exception:  # noqa: BLE001 — un diseño hecho a mala idea no debe decir ni romper nada
        raise No("mala") from None
    if len(s) > shared.MAX_DESIGN:
        raise No("mala")
    return s


def _bad(_):
    raise ValueError


def _json(s):
    try:
        o = json.loads(s, parse_constant=_bad)
    except (ValueError, RecursionError):
        return {}
    return o if isinstance(o, dict) else {}


def _hello(s):
    """(código o None, nombre, diseño, llave o None, combate). En otro hilo."""
    o = _json(s)
    if o.get("t") != "hola":
        raise No("mala")
    if o.get("v") != 1:
        raise No("version")
    code, key = o.get("sala"), o.get("llave")
    if code is not None:
        code = code.upper() if isinstance(code, str) else ""
        if not CODE.fullmatch(code):
            raise No("mala")
    return code, clean_name(o.get("nombre")), clean_plane(o.get("avion")), key if isinstance(key, str) and KEY.fullmatch(key) else None, combate.wants(o)


# ================================================================================================ la sala
def _tell(p, text):
    for o in _rooms.get(p.code, {}).values():
        if o is not p:
            o.say(text)


def _join(p):
    """Sin ningún «await»: o entra del todo o no entra. Lanza No."""
    room = _rooms.get(p.code) if p.code else None
    old = next((o for o in room.values() if o.key == p.key), None) if room and p.key else None
    if room is None:
        if len(_rooms) >= ROOMS or sum(any(o.ip == p.ip for o in m.values()) for m in _rooms.values()) >= IP_ROOMS:
            raise No("limite")
        while not p.code or p.code in _rooms:
            p.code = "".join(secrets.choice(LETTERS) for _ in range(8))
        room = _rooms[p.code] = {}
    elif not old and len(room) >= SEATS:
        raise No("llena")
    p.id = old.id if old else next(i for i in range(SEATS) if i not in room)
    room[p.id] = p
    others = [o for o in room.values() if o is not p]
    p.say(f'{{"t":"dentro","sala":"{p.code}","yo":{p.id},"otros":[{",".join(o.card() for o in others)}]}}')
    p.pend = {o.id: o.state for o in others if o.state}
    if old:                                                     # la misma persona, que volvió: los demás no notan nada
        old.cut(REPLACED)
        _news(p, old.name, old.plane)
    else:
        _tell(p, '{"t":"entra",' + p.card()[1:])
    combate.joins(p, room, old, p.last)


def _leave(p):
    room = _rooms.get(p.code, {})
    if room.get(p.id) is not p:                                 # (le sustituyó otra conexión suya)
        return
    del room[p.id]
    if not room:
        del _rooms[p.code]
    for o in room.values():
        o.pend.pop(p.id, None)
        o.say(f'{{"t":"sale","id":{p.id}}}')
    combate.leaves(p, room, asyncio.get_running_loop().time())


def _news(p, name, plane):
    if p.name != name:
        _tell(p, f'{{"t":"nombre","id":{p.id},"nombre":{json.dumps(p.name)}}}')
    if p.plane != plane:
        _tell(p, f'{{"t":"avion","id":{p.id},"avion":{p.plane}}}')


async def _changes(p):
    """Aplica el último avión y el último nombre pedidos, un cambio cada CHANGE_S."""
    while p.want:
        await asyncio.sleep(max(0.0, p.changed + CHANGE_S - asyncio.get_running_loop().time()))
        want, p.want, p.changed = p.want, {}, asyncio.get_running_loop().time()
        name, plane = p.name, p.plane
        async with _clean:
            if "nombre" in want:
                name = await asyncio.to_thread(clean_name, want["nombre"])
            if "avion" in want:
                try:
                    plane = await asyncio.to_thread(lambda: clean_plane(_json(want["avion"]).get("avion")))
                except No:
                    pass                                        # se queda el que tenía
        if "combate" in want:
            combate.switch(p, _rooms.get(p.code, {}), want["combate"])
        old, (p.name, p.plane) = (p.name, p.plane), (name, plane)
        _news(p, *old)


def _state(p, b):
    if len(b) != STATE.size or b[0] != 1:
        return
    v = STATE.unpack(b)
    x, y, z, q1, q2, q3, q4 = v[4:11]
    if not x * x + y * y + z * z <= FAR_M * FAR_M or q1 * q1 + q2 * q2 + q3 * q3 + q4 * q4 < Q_MIN:      # (con NaN o infinito la comparación da falso)
        return
    room = _rooms.get(p.code, {})
    if room.get(p.id) is p:                                     # (no, si otra conexión suya acaba de ocupar su sitio)
        flags, hurt = combate.state(p, room, v, p.last)
        p.state = s = bytes((p.id, flags)) + b[2:39] + bytes((hurt,))
        for o in room.values():
            if o is not p:
                was = o.pend.get(p.id)                          # (si el que no llegó a salir llevaba un disparo, que se vea con éste)
                o.pend[p.id] = s if not was or not was[1] & combate.SHOT else s[:1] + bytes((flags | combate.SHOT,)) + s[2:]
                o.wake.set()


def _text(p, s):
    if len(s) > MAX_HELLO:
        return p.cut(HUGE)
    if s.startswith('{"t":"avion"'):
        k, v = "avion", s
    elif len(s) > MAX_TEXT:
        return None
    else:
        o = _json(s)
        k = o.get("t")
        if k == "dio":
            return combate.hit(p, _rooms.get(p.code, {}), o, p.last)
        if k not in ("avion", "nombre", "combate"):             # (el latido no pide nada)
            return None
        v = s if k == "avion" else o.get("on" if k == "combate" else "nombre")
    p.want[k] = v
    if p.job is None or p.job.done():
        p.job = asyncio.create_task(_changes(p))
    return None


async def _reads(p):
    now = asyncio.get_running_loop().time
    while True:
        m = await p.ws.receive()
        if m["type"] != "websocket.receive":
            return
        b, s, t = m.get("bytes"), m.get("text"), now()
        p.level, p.last = min(BURST, p.level + (t - p.last) * RATE), t
        cost = 1 + len(s or b or b"") / 4096
        if p.level <= 0:                                        # de más: se tira
            p.over += cost
            if p.over > OVER:
                return p.cut(ABUSE)
            continue
        if p.level > BURST / 2:
            p.over = 0.0
        p.level -= cost
        if b is not None:
            _state(p, b)
        elif s is not None:
            _text(p, s)


async def _writes(p):
    now = asyncio.get_running_loop().time

    async def put(**m):
        try:
            async with asyncio.timeout(SEND_S):
                await p.ws.send({"type": "websocket.send", **m})
        except TimeoutError:
            p.cut(SLOW)
            raise
    while True:
        if p.out:
            await put(text=p.out.popleft())
        elif p.pend:
            t = now()
            gap = max(1 / HZ, sum(map(len, _rooms.values())) / ALL_HZ) if t - p.last < HIDDEN_S else HIDDEN_GAP
            due = p.sent + gap
            if t < due:
                await asyncio.sleep(min(0.25, due - t))
                continue
            p.sent = max(due, t - gap)                          # (un envío que se retrasó un poco no baja el ritmo)
            pend, p.pend = p.pend, {}
            await put(bytes=bytes((2, len(pend))) + b"".join(pend.values()))
        else:
            p.wake.clear()
            await p.wake.wait()


# ================================================================================================ una conexión
def same_site(ws, *also):
    """¿La abrió una página nuestra? Los navegadores mandan siempre Origin y una página no puede falsearlo."""
    try:
        o = urlsplit(ws.headers.get("origin", ""))
    except ValueError:
        return False
    return o.scheme in ("http", "https") and bool(o.netloc) and o.netloc.lower() in (ws.headers.get("host", "").lower(), *also)


async def _bye(ws, code, text=None):
    abort = (ws.scope.get("state") or {}).get("abort")
    try:
        async with asyncio.timeout(1.0):
            if text:
                await ws.send({"type": "websocket.send", "text": text})
            await ws.send({"type": "websocket.close", "code": code})
    except _LOST:
        pass
    if abort:                                                   # si no se despide, no se le espera
        asyncio.get_running_loop().call_later(2.0, abort)


async def fly(ws, ip, *also):
    """Una persona, de principio a fin. ip: sólo para contar cuántas conexiones tiene abiertas."""
    if not same_site(ws, *also):
        return await ws.close(1008)                             # sin aceptar: 403
    _ips[ip] = _ips.get(ip, 0) + 1
    try:
        await ws.accept()
        try:
            if _ips[ip] > PER_IP:
                raise No("limite")
            async with asyncio.timeout(HELLO_S):
                m = await ws.receive()
                if m["type"] != "websocket.receive":
                    return
                if not m.get("text") or len(m["text"]) > MAX_HELLO:
                    raise No("mala")
                async with _clean:
                    p = Pilot(ws, ip, *await asyncio.to_thread(_hello, m["text"]))
            del m
            _join(p)
        except (No, TimeoutError) as e:
            return await _bye(ws, ABUSE, f'{{"t":"no","por":"{e if isinstance(e, No) else "mala"}"}}')
        await _stay(p)
    except _LOST:
        pass
    finally:
        _ips[ip] -= 1
        if not _ips[ip]:
            del _ips[ip]


async def _stay(p):
    loop = asyncio.get_running_loop()
    timer = None

    def quiet():
        nonlocal timer
        left = p.last + QUIET_S - loop.time()
        if left <= 0:
            p.cut(QUIET)
        else:
            timer = loop.call_later(left + 0.01, quiet)
    quiet()
    two = [asyncio.create_task(_reads(p)), asyncio.create_task(_writes(p))]
    try:
        await asyncio.wait({p.end, *two}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        _leave(p)
        timer and timer.cancel()
        two += [p.job] if p.job else []
        for t in two:
            t.cancel()
        for r in await asyncio.gather(*two, return_exceptions=True):
            if isinstance(r, Exception) and not isinstance(r, _LOST):
                raise r                                         # un fallo nuestro: que se vea
        p.pend.clear()
        p.out.clear()
    if p.end.done():
        await _bye(p.ws, p.end.result())


# ================================================================================================ uvicorn (sólo la versión pública)
def protocol():
    """El WebSocket de uvicorn con freno: cuenta los abiertos, no deja crecer lo que se manda a quien no lee y corta a quien inunda ANTES de que llegue a la sala."""
    from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol

    class Ws(WebSocketsSansIOProtocol):
        n = 0                                                   # abiertos ahora

        def connection_made(self, transport):
            super().connection_made(transport)
            Ws.n += 1
            self.got, self.since = 0, self.loop.time()
            transport.set_write_buffer_limits(high=4096)
            s = transport.get_extra_info("socket")
            if s is not None:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 32768)     # lo que el sistema guarda por él: unos segundos de vuelo, no minutos

        def connection_lost(self, exc):
            Ws.n -= 1
            super().connection_lost(exc)

        def data_received(self, data):
            t = self.loop.time()
            if t - self.since > IN_S:
                self.got, self.since = 0, t
            self.got += len(data)
            for i in range(0, len(data), 4096):
                if self.got > MAX_IN or self.queue.qsize() > 1000 or self.transport.get_write_buffer_size() > 300_000:      # (los pings se contestan sin pasar por la sala)
                    return self.transport.abort()
                super().data_received(data[i:i + 4096])
            return None
    return Ws

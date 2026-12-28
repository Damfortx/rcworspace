"""Versión pública del «Taller de aviones RC»: sólo la sección de aviones, preparada para internet.

    python -m app.public            (puerto $PORT, 8080 por defecto)

Este proceso es ligero: sirve la página, valida, pone en cola y guarda resultados. El cálculo lo hacen otros procesos
(app/public_worker.py) que se pueden matar en cualquier momento: así cancelar es cancelar de verdad y un diseño malicioso
nunca tumba el servicio. Proceso público autónomo del Taller de aviones RC.

Variables (todas opcionales; el reparto se ajusta solo a la CPU y memoria del contenedor): PORT, MECH3D_CAD_PROCS (procesos por construcción), MECH3D_CAD_SLOTS (construcciones a la vez), MECH3D_QUICK,
MECH3D_CAD_MB, MECH3D_GROUP_MB, MECH3D_CAD_S, MECH3D_REQ_S, MECH3D_TRUST_PROXY (1 = creer X-Real-IP; en Railway se activa solo), MECH3D_WORK, MECH3D_DEBUG, MECH3D_EAGER, MECH3D_REST_S.
Guía: deploy/README.md. Pruebas: docs/avion/tests/test_public.py.
"""
import asyncio
import base64
import gzip
import hashlib
import ipaddress
import json
import math
import mimetypes
import os
import re
import resource
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from collections import OrderedDict
from urllib.parse import parse_qsl, urlencode

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app import browser, community, rooms, shared, stats, stats_page
from app.public_worker import HEAD, ROOT, WORK
from app import paquete

ENV = os.environ.get


def machine():
    """(CPU, MB) que el contenedor puede usar de verdad (cgroup v2). Sin límites a la vista se supone lo modesto: 2 CPU y 2 GB."""
    def rd(f):
        try:
            with open("/sys/fs/cgroup/" + f) as h:
                return h.read().split()
        except OSError:
            return []
    c, m = rd("cpu.max"), rd("memory.max")
    cpu = int(c[0]) / int(c[1]) if len(c) == 2 and c[0] != "max" else 2.0
    return max(0.5, cpu), int(m[0]) >> 20 if m and m[0] != "max" else 2048


CPUS, MEM_MB = machine()
CAD_SLOTS = max(1, int(ENV("MECH3D_CAD_SLOTS") or (2 if CPUS >= 6 and MEM_MB >= 4000 else 1)))          # construcciones 3D a la vez
GROUP_MB = int(ENV("MECH3D_GROUP_MB") or max(350, min(3000, (MEM_MB - (550 if MEM_MB >= 1500 else 400)) // CAD_SLOTS)))               # memoria de una construcción entera (con sus hijos)
CAD_PROCS = max(1, int(ENV("MECH3D_CAD_PROCS") or min(8, round(CPUS) // CAD_SLOTS, GROUP_MB // 350)))    # procesos por construcción
CAD_MB = int(ENV("MECH3D_CAD_MB") or GROUP_MB)                  # tope duro de cada proceso (la suma la vigila Line._do)
QUICK = max(1, int(ENV("MECH3D_QUICK") or (2 if MEM_MB >= 1500 else 1)))                                 # trabajadores de planos, servos, trazado…
TRUST = ENV("MECH3D_TRUST_PROXY", "1" if ENV("RAILWAY_ENVIRONMENT_NAME") or ENV("RAILWAY_ENVIRONMENT") else "") == "1"
DEBUG = ENV("MECH3D_DEBUG") == "1"
HOST = ENV("MECH3D_HOST") or "rcplaneworkshop.com"              # la dirección de verdad: quien entra por la de Railway (…up.railway.app) acaba en ésta
CLOUDFLARE = [ipaddress.ip_network(n) for n in (                # https://www.cloudflare.com/ips/ (23 dic 2026)
    "173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 "
    "162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22 2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 2a06:98c0::/29 "
    "2c0f:f248::/32").split()]
EAGER, REST_S = ENV("MECH3D_EAGER") == "1", float(ENV("MECH3D_REST_S") or 300)      # el proceso de cálculo: ¿siempre arrancado?; segundos sin uso para cerrarlo

MAX_BODY = 200_000                                              # el diseño más grande de las muestras ocupa ~5 KB
BODY_S, SEND_S, HEAD_S = 15.0, 30.0, 15.0                       # segundos para recibir el cuerpo, un trozo de respuesta y las cabeceras
CAD_S = float(ENV("MECH3D_CAD_S") or 300)                       # tope de una construcción
REQ_S = float(ENV("MECH3D_REQ_S") or 200)                       # Railway corta a los 5 min sin datos: antes de eso se contesta «vuelve a preguntar», el
KEEP_S = 20.0                                                   # trabajo sigue en su sitio este rato y la página vuelve sola (deploy/client.js)
CAD_QUEUE, QUICK_QUEUE = 12, 60
QUICK_JOBS, QUICK_FAT_MB = 300, 260                             # un trabajador rápido se renueva tras tantos trabajos o si engorda
CACHE_MB = int(ENV("MECH3D_CACHE_MB") or 48)

# ruta → (método, clase, segundos máx.). Lo que no está aquí no existe (instalar o abrir PicaSim, por ejemplo).
P = "/api/plane"
ROUTES = {
    P + "/airfoils": ("GET", "fast", 20), P + "/default": ("GET", "fast", 20), P + "/templates": ("GET", "fast", 20),
    P + "/catalog": ("GET", "fast", 20), P + "/radio/catalog": ("GET", "fast", 20),
    P + "/stats": ("POST", "fast", 20), P + "/radio/auto": ("POST", "fast", 45), P + "/radio/check": ("POST", "fast", 45),
    P + "/foam": ("POST", "fast", 60), P + "/foam/wings": ("POST", "fast", 60),
    P + "/foam/fold": ("POST", "slow", 75), P + "/foam/trace": ("POST", "slow", 75), P + "/foam/guide": ("POST", "slow", 90),
    P + "/foam/pdf": ("POST", "slow", 75), P + "/foam/svg": ("POST", "slow", 75), P + "/foam/dxf": ("POST", "slow", 75),
    P + "/laser/foam/svg": ("POST", "slow", 75), P + "/laser/foam/dxf": ("POST", "slow", 75),
    P + "/balsa": ("POST", "fast", 60), P + "/balsa/fold": ("POST", "slow", 75),
    P + "/balsa/svg": ("POST", "slow", 75), P + "/balsa/dxf": ("POST", "slow", 75), P + "/balsa/pdf": ("POST", "slow", 75),
    P + "/picasim/check": ("POST", "fast", 20), P + "/picasim/zip": ("POST", "slow", 90),
    P + "/build": ("POST", "cad", CAD_S), P + "/export": ("POST", "cad", CAD_S),
}
DOCS = {P + x for x in ("/export", "/foam/guide", "/foam/pdf", "/foam/svg", "/foam/dxf", "/laser/foam/svg", "/laser/foam/dxf", "/balsa/svg", "/balsa/dxf", "/balsa/pdf", "/picasim/zip")}      # las que salen en el idioma del visitante
AIRFOIL = re.compile(r"/api/plane/airfoil/([a-z0-9][a-z0-9_.:\-]{0,60})")
QUERY = {"type", "template", "page", "kind", "zones", "lang"}
AF_KEYS = {"airfoil", "tip_airfoil"}

MSG = {
    "big": ("This design is too large.", "Este diseño es demasiado grande."),
    "json": ("The design could not be read: {0}.", "No se pudo leer el diseño: {0}."),
    "type": ("Send the design as JSON.", "Envía el diseño como JSON."),
    "slow_body": ("The upload took too long. Please try again.", "El envío tardó demasiado. Vuelve a intentarlo."),
    "busy": ("The workshop is full right now. Please try again in a minute.", "El taller está lleno ahora mismo. Prueba otra vez en un minuto."),
    "wait": ("The line is too long right now. Please try again in a minute.", "Hay demasiada cola ahora mismo. Prueba otra vez en un minuto."),
    "rate": ("Too many requests in a short time. Please wait {0} seconds.", "Demasiadas peticiones seguidas. Espera {0} segundos."),
    "mine": ("You already have several airplanes in line. Wait for one to finish.", "Ya tienes varios aviones en la cola. Espera a que termine alguno."),
    "time": ("This airplane takes too long to calculate here. Try fewer cuts, ribs or parts.",
             "Este avión tarda demasiado en calcularse aquí. Prueba con menos cortes, costillas o partes."),
    "mem": ("This airplane needs more memory than the server has. Try a smaller one, or fewer cuts, ribs or parts.",
            "Este avión necesita más memoria de la que tiene el servidor. Prueba con uno más pequeño, o menos cortes, costillas o partes."),
    "dead": ("This airplane could not be calculated. Change a size or a cut and try again.",
             "No se pudo calcular este avión. Cambia una medida o un corte y vuelve a intentarlo."),
    "none": ("Not found.", "No existe."),
}


class Stop(Exception):
    """Respuesta de error para el visitante, en su idioma."""

    def __init__(self, status, code, *a, retry=None):
        self.status, self.code, self.a, self.retry = status, code, a, retry

    def response(self, lang):
        h = {"Cache-Control": "no-store"}
        if self.retry:
            h["Retry-After"] = str(self.retry)
        return JSONResponse({"detail": MSG[self.code][lang == "es"].format(*self.a), "code": self.code, "retry": self.retry}, self.status, h)


_logs = [0.0, 0]


def log(*a):
    now = time.monotonic()                                      # como mucho 60 líneas por minuto: nadie llena el registro a propósito
    if now - _logs[0] > 60:
        _logs[:] = [now, 0]
    _logs[1] += 1
    if _logs[1] > 60:
        return
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


# ================================================================================================ diseño recibido: nada raro pasa de aquí
def _bad_const(x):
    raise ValueError(f"«{x}»")


def _int(s):
    if len(s) > 12:
        raise ValueError("number out of range")
    return int(s)


def parse(raw):
    """JSON → objeto, o Stop. Sin NaN/Infinity, números absurdos, listas o textos enormes ni anidados sin fin."""
    try:
        o = json.loads(raw.decode("utf-8"), parse_constant=_bad_const, parse_int=_int)
    except RecursionError:
        raise Stop(400, "json", "too deep") from None
    except ValueError:
        raise Stop(400, "json", "not valid JSON") from None
    if not isinstance(o, dict):
        raise Stop(400, "json", "not an object")
    left, todo = 6000, [(o, 0)]
    while todo:
        v, dep = todo.pop()
        left -= 1
        if left < 0:
            raise Stop(413, "big")
        if isinstance(v, (dict, list)):
            if dep > 14 or len(v) > 600:
                raise Stop(413, "big")
            if isinstance(v, dict):
                if any(len(k) > 60 for k in v):
                    raise Stop(413, "big")
                v = v.values()
            todo += [(x, dep + 1) for x in v]
        elif isinstance(v, str):
            if len(v) > 600:
                raise Stop(413, "big")
        elif isinstance(v, float) and not math.isfinite(v) or isinstance(v, (int, float)) and abs(v) > 1e7:
            raise Stop(400, "json", "number out of range")
    return o


def airfoil_ids(o):
    out, todo = set(), [o]
    while todo and len(out) < 12:
        v = todo.pop()
        if isinstance(v, dict):
            out |= {x.strip().lower() for k, x in v.items() if k in AF_KEYS and isinstance(x, str)}
            todo += v.values()
        elif isinstance(v, list):
            todo += v
    return out


# ================================================================================================ perfiles de airfoiltools.com
class Airfoils:
    """Descarga los que falten, sólo si están en la lista incluida: 2 a la vez, con tiempo límite, y recuerda los fallos."""
    DIR = os.path.join(WORK, "airfoils")

    def __init__(self):
        shutil.copytree(os.path.join(ROOT, "data", "airfoils"), self.DIR, dirs_exist_ok=True)
        with open(os.path.join(self.DIR, "_list.json"), encoding="utf-8") as f:
            self.known = {i["id"] for i in json.load(f)}
        self.bad, self.sem, self.now = {}, asyncio.Semaphore(2), {}

    def missing(self, aid):
        return aid in self.known and not os.path.exists(os.path.join(self.DIR, aid + ".dat"))

    async def ensure(self, ids, bucket):
        need = [a for a in ids if self.missing(a) and self.bad.get(a, 0) < time.monotonic()]
        for a in need:
            if a not in self.now:
                bucket.take("foil", 40, 0.2)
                t = self.now[a] = asyncio.create_task(self._one(a))
                t.add_done_callback(lambda _, a=a: self.now.pop(a, None))
        ts = [self.now[a] for a in need if a in self.now]
        if ts:
            await asyncio.wait(ts, timeout=14)

    async def _one(self, aid):
        async with self.sem:
            try:
                text = await asyncio.wait_for(asyncio.to_thread(self._get, aid), 12)
                p = os.path.join(self.DIR, aid + ".dat")
                with open(p + ".tmp", "w", encoding="utf-8") as f:
                    f.write(text)
                os.replace(p + ".tmp", p)
            except Exception as e:  # noqa: BLE001
                self.bad[aid] = time.monotonic() + 600          # (como mucho, uno por perfil de la lista)
                log("airfoil", aid, type(e).__name__)

    @staticmethod
    def _get(aid):
        class NoJump(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a):                     # nunca a otra dirección (ni a la red interna)
                return None
        op = urllib.request.build_opener(NoJump)
        for kind in ("selig", "lednicer"):
            rq = urllib.request.Request(f"http://airfoiltools.com/airfoil/{kind}datfile?airfoil={aid}", headers={"User-Agent": "Mozilla/5.0 (Mech3D airfoil fetch)"})
            with op.open(rq, timeout=5) as r:
                raw = r.read(200_001)
            if len(raw) > 200_000 or b"<html" in raw[:2000].lower():
                continue
            name, *rows = raw.decode("utf-8", "replace").replace("\r", "").split("\n")
            pts = [m.group(0).strip() for m in (re.fullmatch(r"\s*-?[\d.]+(?:[eE]-?\d+)?[\s,]+-?[\d.]+(?:[eE]-?\d+)?\s*", x) for x in rows) if m]
            if len(pts) >= 10:
                return "\n".join(["".join(c for c in name if c.isprintable())[:80], *pts]) + "\n"
        raise ValueError("sin coordenadas")


# ================================================================================================ visitantes
class Visitor:
    """Cubos de fichas: mucho margen para usar la página con normalidad, freno para un programa que insiste."""

    def __init__(self):
        self.b, self.cost, self.seen, self.live, self.cad = {}, [], time.monotonic(), 0, 0

    def take(self, name, burst, per_s, n=1.0):
        now = time.monotonic()
        lvl, t = self.b.get(name, (burst, now))
        lvl = min(burst, lvl + (now - t) * per_s)
        if lvl < n:
            raise Stop(429, "rate", math.ceil((n - lvl) / per_s), retry=math.ceil((n - lvl) / per_s))
        self.b[name] = (lvl - n, now)

    def spent(self):
        now = time.monotonic()
        self.cost = [c for c in self.cost if now - c[0] < 600]
        return sum(c[1] for c in self.cost)


class Visitors:
    def __init__(self):
        self.d = OrderedDict()

    @staticmethod
    def ip(rq):
        ip = (rq.headers.get("x-real-ip") if TRUST else None) or (rq.client.host if rq.client else "?")
        if TRUST and rq.headers.get("cf-connecting-ip"):        # por HOST todos llegan desde Cloudflare: sin esto, medio mundo sería una sola persona
            try:                                                # (sólo se le cree si quien conecta ES Cloudflare: por la otra dirección cualquiera podría inventarse la cabecera)
                a = ipaddress.ip_address(ip)
                if any(a in n for n in CLOUDFLARE if n.version == a.version):
                    ip = str(ipaddress.ip_address(rq.headers["cf-connecting-ip"].strip()))
            except ValueError:
                pass
        ip = ":".join(ip.split(":")[:4]) if ip.count(":") > 1 else ip[:40]                       # IPv6: por red /64
        return ip

    def of(self, rq):
        ip = self.ip(rq)
        v = self.d.get(ip)
        if v is None:
            v = self.d[ip] = Visitor()
        self.d.move_to_end(ip)
        v.seen = time.monotonic()
        while len(self.d) > 5000:                               # los más antiguos sin nada en marcha
            old = next((k for k, x in self.d.items() if not x.live), None)
            if old is None or old == ip:
                break
            self.d.pop(old)
        return v


# ================================================================================================ trabajadores
class Worker:
    def __init__(self, kind, wid):
        self.kind, self.id, self.jobs, self.pid, self.last, self.busy, self.sig = kind, wid, 0, None, None, True, None

    async def ask(self, head, body):
        h = json.dumps(head).encode()
        self.w.write(HEAD.pack(len(h), len(body)) + h + body)
        a, b = HEAD.unpack(await self.r.readexactly(HEAD.size))
        return json.loads(await self.r.readexactly(a)), await self.r.readexactly(b)


class Mother:
    """El proceso que importa build123d una vez y se copia para cada trabajador. Si muere, se levanta otro.
    Casi todo se calcula en el navegador o ya está hecho: no arranca hasta que hace falta (5 s) y, si nadie lo usa en un rato, se cierra. Sin él el servidor
    ocupa la tercera parte y despierta con cinco veces menos CPU. MECH3D_EAGER=1: siempre arrancado."""

    def __init__(self):
        self.wanted, self.used = asyncio.Event(), 0.0
        if EAGER:
            self.wanted.set()
        self.ready, self.workers, self.n, self.ctl, self.proc, self.stop, self.births = asyncio.Event(), {}, 0, None, None, False, 0

    async def run(self):
        while not self.stop:
            await self.wanted.wait()
            self.used = time.monotonic()
            a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TZ") or k.startswith(("MECH3D_", "PYTHON", "LD_", "XDG_"))}
            env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MALLOC_ARENA_MAX="2", MECH3D_WORK=WORK, MECH3D_PLANE_WORKERS=str(CAD_PROCS),
                       MECH3D_CAD_PROCS=str(CAD_PROCS), MECH3D_CAD_MB=str(CAD_MB))
            self.proc = subprocess.Popen([sys.executable, "-m", "app.public_worker", str(b.fileno())], pass_fds=[b.fileno()], cwd=ROOT, env=env,
                                         stdin=subprocess.DEVNULL)
            b.close()
            a.setblocking(False)
            self.ctl, loop = a, asyncio.get_running_loop()
            while True:
                try:
                    m = await loop.sock_recv(a, 4096)
                except OSError:
                    m = b""
                if not m:
                    break
                m = json.loads(m)
                w = self.workers.get(m.get("id"))
                if m["ev"] == "ready":
                    log(f"listo en {m['s']} s")
                    self.ready.set()
                elif m["ev"] == "born" and w:
                    w.pid = m["pid"]
                elif m["ev"] == "exit" and w:
                    w.sig = m["sig"]
                    self.workers.pop(w.id, None)
            self.ready.clear()
            a.close()
            for w in self.workers.values():                     # sin madre no hay quien los recoja: fuera todos
                if w.pid:
                    try:
                        os.killpg(w.pid, signal.SIGKILL)
                    except OSError:
                        pass
            self.workers.clear()
            self.proc.kill()
            self.proc.wait()
            await asyncio.sleep(0.2)
            try:
                while os.waitpid(-1, os.WNOHANG)[0]:            # (en el contenedor este proceso es el nº 1 y hereda a los huérfanos)
                    pass
            except ChildProcessError:
                pass
            if not self.stop and self.wanted.is_set():
                log("el proceso madre se cerró: levantando otro")
                await asyncio.sleep(1)

    def rest(self):
        """Nadie calcula desde hace un rato: devolver su memoria."""
        self.wanted.clear()
        self.ready.clear()
        for w in self.workers.values():                         # (los que esperaban sin hacer nada se van con ella)
            if w.pid:
                try:
                    os.killpg(w.pid, signal.SIGKILL)
                except OSError:
                    pass
        self.workers.clear()
        self.proc.kill()
        log("sin cálculos: el proceso madre se cierra hasta que haga falta")

    async def spawn(self, kind):
        self.wanted.set()
        if not self.ready.is_set():
            await asyncio.wait_for(self.ready.wait(), 60)
        self.n += 1
        self.births += 1
        w = Worker(kind, self.n)
        a, b = socket.socketpair()
        a.setblocking(False)
        self.workers[w.id] = w
        try:
            socket.send_fds(self.ctl, [json.dumps({"op": "spawn", "kind": kind, "id": w.id}).encode()], [b.fileno()])
            w.r, w.w = await asyncio.open_connection(sock=a, limit=1 << 20)
        except BaseException:                                   # cancelado justo al nacer: no queda suelto
            a.close()
            self.kill(w)
            raise
        finally:
            b.close()
        return w

    def kill(self, w):
        try:
            if hasattr(w, "w"):
                w.w.close()
            self.ctl.send(json.dumps({"op": "kill", "id": w.id}).encode())
        except (OSError, AttributeError):
            pass


def group_mb(pid):
    """Memoria propia (no compartida) de un trabajador y sus hijos, en MB."""
    tot = 0
    try:
        kids = [int(x) for t in os.listdir(f"/proc/{pid}/task") for x in open(f"/proc/{pid}/task/{t}/children").read().split()]
    except (OSError, ValueError):
        return 0
    for p in [pid, *kids]:
        try:
            with open(f"/proc/{p}/smaps_rollup") as f:
                tot += sum(int(ln.split()[1]) for ln in f if ln.startswith(("Private_Dirty", "Swap:")))
        except (OSError, ValueError):
            pass
    return tot // 1024


# ================================================================================================ cola
class Job:
    def __init__(self, key, head, body, lane, limit, who):
        self.key, self.head, self.body, self.lane, self.limit, self.who = key, head, body, lane, limit, who
        self.fut, self.t0, self.t1, self.refs, self.task, self.dead = asyncio.get_running_loop().create_future(), time.monotonic(), None, 0, None, False


class Line:
    """Una cola con un número fijo de trabajos a la vez. Pasa antes quien menos ha usado en los últimos 10 minutos."""

    def __init__(self, mother, kind, size, cap):
        self.m, self.kind, self.size, self.cap, self.wait, self.run, self.idle, self.took, self.peak = mother, kind, size, cap, [], set(), [], 8.0, 0

    def order(self):
        self.wait.sort(key=lambda j: (int(j.who.spent() // 90), j.t0) if self.kind == "cad" else (0, j.t0))
        return self.wait

    def add(self, j):
        if len(self.wait) >= self.cap:
            raise Stop(503, "busy", retry=30)
        self.wait.append(j)
        self.pump()

    def pump(self):
        for j in list(self.order()):
            if len(self.run) >= self.size:
                return
            if j.lane == "slow" and self.size > 1 and sum(x.lane == "slow" for x in self.run) >= self.size - 1:
                continue                                        # siempre queda un trabajador para lo rápido
            self.wait.remove(j)
            self.run.add(j)
            j.task = asyncio.create_task(self._do(j))

    def drop(self, j):
        """Ya no lo espera nadie."""
        if j in self.wait:
            self.wait.remove(j)
            j.fut.cancel()
        elif j.task and not j.task.done():
            j.dead = True
            if j.t1 is not None:                                # (si la tarea aún no ha dado su primer paso, cancelarla se saltaría su «finally» y el sitio quedaría ocupado)
                j.task.cancel()

    async def _do(self, j):
        w, ok, why = None, False, None
        j.t1 = self.m.used = time.monotonic()
        try:
            if j.dead:
                raise asyncio.CancelledError
            async with asyncio.timeout(j.limit):
                self.idle = [x for x in self.idle if x.id in self.m.workers]
                same = [x for x in self.idle if x.last is j.who]        # el que ya tiene este avión en sus cachés
                w = same[-1] if same else self.idle[-1] if self.idle else None
                if w:
                    self.idle.remove(w)
                else:
                    w = await self.m.spawn(self.kind)
                w.last = j.who
                if j.dead:                                      # (en Python 3.11, asyncio.wait_for se traga una cancelación que llega justo a la vez que su
                    raise asyncio.CancelledError                # resultado: el avión de quien ya se fue se construía entero y ocupaba el único sitio)
                ask = asyncio.create_task(w.ask(j.head, j.body))
                try:
                    while not (await asyncio.wait({ask}, timeout=0.7))[0]:
                        if j.dead:
                            raise asyncio.CancelledError
                        mb = group_mb(w.pid) if w.pid else 0
                        self.peak = max(self.peak, mb)
                        if mb > (GROUP_MB if self.kind == "cad" else 700):
                            log(f"{j.head['path']}: {mb} MB, cortado")
                            raise Stop(422, "mem")
                    head, body = ask.result()
                finally:
                    ask.cancel()
            ok = True
            w.jobs += 1
            if not j.fut.done():
                j.fut.set_result((head, body))
        except asyncio.CancelledError:
            why = "cancelado"
            j.fut.cancel()
        except TimeoutError:
            why = Stop(422, "time")
        except Stop as e:
            why = e
        except (OSError, EOFError, ValueError) as e:            # el proceso murió a mitad (geometría imposible o sin memoria)
            await asyncio.sleep(0.05)
            why = Stop(422, "mem" if w and w.sig == signal.SIGKILL else "dead")
            log(f"{j.head['path']}: el trabajador se cerró ({type(e).__name__}, señal {w and w.sig})")
        except Exception as e:  # noqa: BLE001
            why = Stop(500, "dead")
            log("error interno", type(e).__name__, e)
        finally:
            if isinstance(why, Stop) and not j.fut.done():
                j.fut.set_exception(why)
                j.fut.exception()
            dt = time.monotonic() - j.t1
            if self.kind == "cad":
                j.who.cost.append((time.monotonic(), dt))
                if ok:
                    self.took = 0.7 * self.took + 0.3 * dt
            if w:
                if ok and self.kind == "quick" and w.jobs < QUICK_JOBS and head["mb"] < QUICK_FAT_MB and w.id in self.m.workers:
                    self.idle.append(w)
                else:
                    self.m.kill(w)
            self.idle = [x for x in self.idle if x.id in self.m.workers]
            self.run.discard(j)
            self.m.used = time.monotonic()
            self.pump()


class Cache:
    """Respuestas ya calculadas (comprimidas), con tope de memoria."""

    def __init__(self, mb):
        self.d, self.n, self.max = OrderedDict(), 0, mb << 20

    def get(self, k):
        v = self.d.get(k)
        if v:
            self.d.move_to_end(k)
        return v

    def put(self, k, v):
        n = len(v[1]) + 600
        if n > self.max // 4 or k in self.d:
            return
        self.d[k] = v
        self.n += n
        while self.n > self.max:
            self.n -= len(self.d.popitem(last=False)[1][1]) + 600


# ================================================================================================ ya hecho
class Ready:
    """Los 36 aviones de la galería ya calculados (deploy/precompute.py → deploy/ready). La página los baja como archivos de /r/ (app/static/plane/ready.js),
    con nombre = huella del contenido: se guardan para siempre. Quien pregunte por la API recibe también lo que esté tal cual (los paquetes .m3d no)."""

    def __init__(self):
        self.dir, self.files, self.keys, self.key_of = ENV("MECH3D_READY") or os.path.join(ROOT, "deploy", "ready"), set(), {}, None      # (0 = no usarlos)
        if ENV("MECH3D_READY") == "0":
            return
        try:
            from deploy import precompute
            with open(os.path.join(self.dir, "index.json"), encoding="utf-8") as f:
                ix = json.load(f)
            if ix["format"] == precompute.FORMAT:
                self.keys, self.key_of = {k: r["f"] for k, r in ix["results"].items()}, precompute.key_of
                self.files = set(self.keys.values())
        except (OSError, ValueError, KeyError, ImportError) as e:
            log(f"AVISO: sin aviones ya hechos ({type(e).__name__}): se calcula todo. Ver deploy/precompute.py")

    def read(self, name):
        with open(os.path.join(self.dir, "r", name), "rb") as f:
            return f.read()

    def find(self, path, query, lang, body):
        """Archivo con la respuesta tal cual, o None."""
        f = self.keys.get(self.key_of(path, query, lang, body)) if self.keys else None
        return f if f and f.endswith(".json.br") else None


# ================================================================================================ página y archivos
def hashes(t):
    """Las huellas de los <script> escritos dentro de la página, para su política de seguridad (los de datos, application/json, no se ejecutan)."""
    inline = [m for m in re.findall(r"<script(?![^>]*\ssrc=)(?![^>]*application/(?:ld\+)?json)[^>]*>(.*?)</script>", t, flags=re.S) if m.strip()]
    return " ".join("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'" for s in inline)


class Page:
    """Un HTML listo para mandar: siempre se revalida (304 si no cambió)."""

    def __init__(self, text, csp):
        self.html, self.csp = text.encode(), csp
        self.etag, self.gz, self.br = '"' + hashlib.sha256(self.html).hexdigest()[:20] + '"', gzip.compress(self.html, 9, mtime=0), None
        try:
            import brotli
            self.br = brotli.compress(self.html, quality=11)
        except ImportError:
            pass

    def answer(self, rq):
        h = {"Cache-Control": "no-cache", "ETag": self.etag, "Vary": "Accept-Encoding", "Content-Security-Policy": self.csp, "Content-Type": "text/html; charset=utf-8"}
        if self.etag in rq.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=h)
        accept = rq.headers.get("accept-encoding", "")
        for kind, b in (("br", self.br), ("gzip", self.gz)):
            if b and kind in accept:
                return Response(b, headers={**h, "Content-Encoding": kind})
        return Response(self.html, headers=h)


class Site:
    """Los archivos de la página, con la huella de TODO el conjunto en la dirección (/s/<huella>/…): se guardan para siempre en el navegador
    y al publicar otra versión cambian todos a la vez. Las páginas (el taller y el inicio, home/en.html y home/es.html) siempre se revalidan; sueltas no se pueden pedir."""
    TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml",
             ".zip": "application/zip", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".bin": "application/octet-stream"}
    CDN = "https://cdn.jsdelivr.net/npm/three@0.160.0/"

    def __init__(self, ready):
        st, raw = os.path.join(ROOT, "app", "static"), {"ready.json": json.dumps(ready.keys, separators=(",", ":"), sort_keys=True).encode()}
        for base, _, fs in os.walk(os.path.join(st, "plane")):
            for f in sorted(fs):
                if os.path.splitext(f)[1] in self.TYPES and not f.startswith("."):
                    p = os.path.join(base, f)
                    raw["plane/" + os.path.relpath(p, os.path.join(st, "plane")).replace(os.sep, "/")] = open(p, "rb").read()
        raw["plane/engine.zip"] = browser.pack()                # el Python que se ejecuta en el navegador de cada visitante (engine_worker.js)
        raw["plane/engine3d.zip"] = browser.pack_libs()         # lo que falta para las piezas 3D (engine_cad.js); OpenCascade lo baja cada navegador de PyPI
        raw["modes.css"] = open(os.path.join(st, "modes.css"), "rb").read()
        raw["public.js"] = open(os.path.join(ROOT, "deploy", "client.js"), "rb").read()
        three = ENV("MECH3D_THREE") or os.path.join(ROOT, "vendor", "three")
        self.vendored = os.path.isdir(three)
        for base, _, fs in os.walk(three):
            for f in sorted(fs):
                if f.endswith(".js"):
                    p = os.path.join(base, f)
                    raw["three/" + os.path.relpath(p, three).replace(os.sep, "/")] = open(p, "rb").read()
        index = open(os.path.join(st, "plane", "index.html"), encoding="utf-8").read()
        try:
            home = {x: open(os.path.join(st, "plane", "home", x + ".html"), encoding="utf-8").read() for x in ("en", "es", "ayuda-en", "ayuda-es")}
        except OSError:
            home = {}
            log("AVISO: falta la página de inicio (app/static/plane/home/en.html y es.html): «/» manda al taller")
        h = hashlib.sha256("\0".join([index, *home.values()]).encode())
        for k in sorted(raw):
            h.update(k.encode() + b"\0" + hashlib.sha256(raw[k]).digest())
        self.ready = ready
        self.pack = paquete.abre(raw, index, log)               # los módulos juntos y con nombre por contenido (/a/…); None: los archivos sueltos
        if self.pack:
            h.update(self.pack.seal.encode())
        self.v = h.hexdigest()[:12]
        self.base = f"/s/{self.v}/"
        self.files = {}
        try:
            import brotli
        except ImportError:
            brotli = None
        for k, b in raw.items():
            if k.endswith((".js", ".css")):
                b = b.replace(b"/static/plane/", (self.base + "plane/").encode()).replace(b"/static/modes.css", (self.base + "modes.css").encode())
            text = not k.endswith((".png", ".webp", ".jpg", ".woff2"))
            gz = gzip.compress(b, 9, mtime=0) if text else None
            br = brotli.compress(b, quality=9) if brotli and text else None
            self.files[k] = (self.TYPES[os.path.splitext(k)[1]], None if gz else b, gz, br)
        if self.pack:
            self.pack.sirve(self.files)
        self.page = Page(*self._page(index, raw))
        self.home = {x: Page(*self._home(s, x)) for x, s in home.items()}

    def _home(self, t, lang):
        """El inicio. Los datos que le da el servidor van en <script id="cfg">; las huellas se calculan con todo ya en su sitio."""
        cfg = json.dumps({"shared": shared.on(), "count": stats.on(), "pre": self.pack.adelanto(lang) if self.pack else self.pre}, separators=(",", ":")).replace("<", "\\u003c")
        t, n = re.subn(r'(<script type="application/json" id="cfg">).*?(</script>)', lambda m: m[1] + cfg + m[2], t, count=1, flags=re.S)
        t = t.replace("/static/plane/", self.base + "plane/")
        if self.pack:
            t = self.pack.letras(t, self.base)
        if not n or "/static/" in t or re.search(r'href="/avion"', t):
            raise RuntimeError(f"home/{lang}.html: le falta el hueco «cfg» o enlaza con lo que no debe: revisa Site._home")
        return t, (f"default-src 'none'; script-src {hashes(t)}; style-src 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                   "base-uri 'none'; form-action 'none'; frame-ancestors 'self'")

    def _page(self, t, raw):
        t = re.sub(r'<nav class="modes".*?</nav>\s*(?:<span class="sep"></span>\s*)?', "", t, count=1, flags=re.S)  # sin pestañas de otras secciones
        t = t.replace("/static/plane/", self.base + "plane/").replace("/static/modes.css", self.base + "modes.css")
        if self.vendored:
            t = t.replace(self.CDN, self.base + "three/")
        com = json.dumps(community.info()).replace("<", "\\u003c")  # «Sugerencias» y «Donar» (app/community.py): sólo en la versión pública
        tag = ENV("MECH3D_SHOP_TAG") if ENV("MECH3D_SHOP_TAG") is not None else "rcworkshop-20"            # etiqueta de afiliado de Amazon («Qué comprar», shop.js); vacía: sin compras
        shop = f'<script>window.M3D_SHOP={{"tag":"{tag}"}}</script><script type="module" src="{self.base}plane/shop.js"></script>' if re.fullmatch(r"[a-z0-9-]{3,40}", tag) else ""
        t = t.replace("</body>", f'<script>window.M3D_COMMUNITY={com}</script>{shop}{shared.tags(self.base)}<script type="module" src="{self.base}plane/community.js"></script></body>', 1)
        t = t.replace("</body>", f'<script type="module" src="{self.base}plane/ready.js"></script></body>', 1)      # aviones ya hechos (detrás de engine.js)
        mods = self._graph(t, raw)
        pre = "".join(f'<link rel="modulepreload" href="{u}">' for u in mods)
        self.pre = [u for u in [*re.findall(r'<link rel="stylesheet" href="([^"]+)"', t), self.base + "public.js", *re.findall(r'<script src="([^"]+)"', t), *mods] if u.startswith("/s/")]      # lo que el inicio adelanta
        icon = "data:image/svg+xml," + "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='7' fill='%2316181d'/%3E%3Cpath d='M4 17l24-9-8 18-4-7z' fill='%235aa9ff'/%3E%3C/svg%3E"
        head = (f'<link rel="icon" href="{icon}"><meta name="mech3d-version" content="{self.v}">'
                '<meta name="description" content="Design your own RC airplane, then 3D print it, build it from foam board or cut it in balsa wood.">'
                f'<link rel="canonical" href="https://{HOST}/workshop"><meta property="og:type" content="website"><meta property="og:site_name" content="RC Plane Workshop">'
                f'<meta property="og:url" content="https://{HOST}/workshop"><meta property="og:title" content="RC Plane Workshop: design and download">'
                '<meta property="og:description" content="Pick a plane, choose the size, then 3D print it or cut it from foam board or balsa wood.">'
                f'<meta property="og:image" content="https://{HOST}/og.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
                '<meta property="og:image:alt" content="3D model of a red and white RC biplane"><meta name="twitter:card" content="summary_large_image">')
        t = re.sub(r"<title>.*?</title>", "<title>RC Plane Workshop: design and download</title>", t, count=1, flags=re.S)
        t = t.replace("</head>", head + pre + f'<script src="{self.base}public.js"></script></head>', 1)
        if re.search(r'/static/', t):
            raise RuntimeError("index.html todavía enlaza con otras secciones: revisa Site._page")
        t = t.replace('data-home href="/avion"', 'data-home href="/"')      # el logotipo: aquí lleva al inicio; en la aplicación local, al taller
        if self.pack:
            try:
                t = self.pack.pagina(t, self.base, self.ready)
            except paquete.Viejo as e:
                log(f"AVISO: el paquete no encaja con la página ({e}): archivos sueltos. Repite deploy/empaqueta.py")
                self.pack = None
        cdn = "" if self.vendored else " https://cdn.jsdelivr.net"
        csp = (f"default-src 'none'; script-src 'self' {hashes(t)}{cdn}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
               "connect-src 'self' data: blob:; worker-src 'self' blob:; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
        return t, csp

    def _graph(self, t, raw):
        """Módulos que la página acaba pidiendo sí o sí, para que el navegador los traiga todos a la vez (con la misma dirección exacta)."""
        seen, todo = OrderedDict(), re.findall(r'<script type="module" src="([^"]+)"', t)
        while todo:
            u = todo.pop(0)
            k = u.split("?")[0][len(self.base):]
            if u in seen or k not in raw:
                continue
            seen[u] = 1
            for s in re.findall(r"""(?:^|[\n;}])\s*(?:import|export)\b[^'"()`;]*?['"]([^'"]+)['"]""", raw[k].decode("utf-8", "replace")):
                if s.startswith("./"):
                    todo.append(u.split("?")[0].rsplit("/", 1)[0] + "/" + s[2:])
                elif self.vendored and s == "three":
                    todo.append(self.base + "three/build/three.module.js")
                elif self.vendored and s.startswith("three/addons/"):
                    todo.append(self.base + "three/examples/jsm/" + s[13:])
        return list(seen)

    def file(self, k, accept):
        f = self.files.get(k)
        if f is None:
            return None
        typ, b, gz, br = f
        h = {"Content-Type": typ, "Vary": "Accept-Encoding"}
        if br and "br" in accept:
            return Response(br, headers={**h, "Content-Encoding": "br"})
        if gz and "gzip" in accept:
            return Response(gz, headers={**h, "Content-Encoding": "gzip"})
        return Response(b if b is not None else gzip.decompress(gz), headers=h)


# ================================================================================================ aplicación
# El worker que calcula en el navegador tiene su propia política: el CDN de Pyodide (versión fija), el paquete de los DXF y OpenCascade, nada más.
ENGINE_CSP = ("default-src 'none'; script-src 'self' blob: 'wasm-unsafe-eval'; connect-src 'self' https://cdn.jsdelivr.net/pyodide/v314.0.8/full/ "
              "https://files.pythonhosted.org/packages/fb/d7/9f420747a1edf562cabff228f8d1f7a16530ad021ea6f84c775ca15dec9b/ezdxf-1.4.5-py3-none-any.whl "
              "https://files.pythonhosted.org/packages/07/06/51b08d2894d03c1033d420455e88fcfe469ca2822e7471cc00feb9eb4855/"
              "cadquery_ocp_novtk_ocp_wasm-8.0.1.1.post202612122255-cp314-cp314-pyemscripten_2026_0_wasm32.whl")


class State:
    pass


S = State()
app = FastAPI(title="RC Plane Workshop", docs_url=None, redoc_url=None, openapi_url=None)


async def start():
    os.makedirs(WORK, mode=0o700, exist_ok=True)
    shutil.rmtree(os.path.join(WORK, "parts"), ignore_errors=True)  # (piezas de otra versión)
    S.ready = Ready()
    S.site, S.foils, S.who, S.cache, S.tokens, S.jobs = Site(S.ready), Airfoils(), Visitors(), Cache(CACHE_MB), {}, {}
    feedback_dir()
    await asyncio.to_thread(stats.tidy)
    S.tidy = asyncio.create_task(tidy())
    S.mother = Mother()
    S.cad, S.quick = Line(S.mother, "cad", CAD_SLOTS, CAD_QUEUE), Line(S.mother, "quick", QUICK, QUICK_QUEUE)
    S.t0, S.reading = time.time(), 0
    log(f"{CPUS:g} CPU, {MEM_MB} MB → {CAD_SLOTS} construcción(es) a la vez con {CAD_PROCS} proceso(s) y {GROUP_MB} MB; {QUICK} rápido(s); versión {S.site.v}")
    S.task = asyncio.create_task(S.mother.run())


def feedback_dir():
    """Dónde se guardan las sugerencias: MECH3D_DATA (en Railway, un volumen en /data). Si no se puede escribir, en la carpeta temporal, y se avisa."""
    d = community.DATA
    try:
        if not ENV("MECH3D_DATA"):
            raise OSError("MECH3D_DATA no está puesta")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, ".prueba"), "w"):
            pass
        os.remove(os.path.join(d, ".prueba"))
        log("sugerencias en", d)
    except OSError as e:
        community.DATA = os.path.join(WORK, "community")
        community.FILE = os.path.join(community.DATA, "feedback.jsonl")
        log(f"AVISO: sin volumen escribible para las sugerencias ({type(e).__name__}): SE PIERDEN al reiniciar. Ver deploy/README.md")


async def tidy():
    """Al cambiar el día borra las huellas del anterior aunque no entre nadie (dormido no puede: lo hace al despertar)."""
    n = 0
    while True:
        await asyncio.sleep(60)
        m, n = S.mother, n + 1
        if not EAGER and m.ready.is_set() and not S.cad.run and not S.quick.run and time.monotonic() - m.used > REST_S:
            m.rest()
        if n % 5 == 0:
            await asyncio.to_thread(stats.tidy)
            await asyncio.to_thread(shared.tidy)


async def finish():
    S.tidy.cancel()
    stats.flush()
    shared.flush()
    S.mother.stop = True
    if S.mother.proc:
        S.mother.proc.kill()                                    # (al irse el web, la madre se lleva a sus trabajadores)
    for w in list(S.mother.workers.values()):
        if w.pid:
            try:
                os.killpg(w.pid, signal.SIGKILL)
            except OSError:
                pass
    S.task.cancel()


def lang_of(rq):
    x = rq.query_params.get("lang") or rq.headers.get("x-lang") or "en"
    return "es" if x.lower().startswith("es") else "en"


@app.exception_handler(Stop)
async def _stop(rq, e):
    r = e.response(lang_of(rq))
    if rq.method == "POST" and not getattr(rq.state, "read", False):
        r.headers["Connection"] = "close"                       # no se queda leyendo un envío que ya rechazó
    return r


@app.exception_handler(404)
@app.exception_handler(405)
async def _none(rq, e):
    return Stop(e.status_code, "none").response(lang_of(rq))


@app.get("/healthz")
async def healthz(deep: str = ""):
    """¿Listo para atender? Con ?deep=1, además arranca el proceso de cálculo y espera a que esté (deploy/freeze.sh y las pruebas)."""
    if deep:
        S.mother.used = time.monotonic()
        S.mother.wanted.set()
    ok = S.mother.ready.is_set() or not S.mother.wanted.is_set()
    return JSONResponse({"ok": ok, "version": S.site.v, "calc": S.mother.ready.is_set()}, 200 if ok else 503, {"Cache-Control": "no-store"})


# ------------------------------------------------------------------------------------------------ mudanza
def old_host(rq):
    return (rq.headers.get("host") or "").split(":")[0].lower().endswith(".up.railway.app")


# La dirección vieja no redirige a ciegas: lo guardado en el navegador es de cada dirección. Esta página manda a la nueva con el avión que tenías abierto (como un enlace
# compartido, que la página limpia antes de usar) y, si habías guardado varios, los enseña para llevárselos. La API de la vieja sigue contestando a las páginas ya abiertas.
MOVED_JS = """(function(){var B='mech3d.plane.',L=null;try{L=localStorage}catch(e){}
function get(k){try{return JSON.parse(L.getItem(B+k))}catch(e){return null}}
function pack(d){try{d=Object.assign({},d);delete d.balanceLab;var s=btoa(unescape(encodeURIComponent(JSON.stringify(d)))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');return s.length<23000?'#p=0.'+s:''}catch(e){return ''}}
var raw='';try{raw=L.getItem(B+'lang')||''}catch(e){}var es=/es/.test(raw),q=location.search;if(!q&&(raw||get('ui')))q='?lang='+(es?'es':'en')+(get('ui')?'&ui='+(get('ui')==='full'?'full':'simple'):'');
var base='https://@HOST@'+location.pathname+q,cur=get('current'),to=base+(location.hash||(cur?pack(cur):'')),sv=get('saved')||{},N=Object.keys(sv);
if(!N.length||location.hash){location.replace(to);return}
var t=es?['Nos mudamos a','Tus aviones guardados est\\u00e1n en este navegador. Abre cada uno y gu\\u00e1rdalo en la direcci\\u00f3n nueva:','Ir al taller']:['We moved to','Your saved airplanes are in this browser. Open each one and save it at the new address:','Go to the workshop'];
document.documentElement.lang=es?'es':'en';var m=document.getElementById('m');m.textContent='';function el(g,x,h){var e=document.createElement(g);e.textContent=x;if(h){e.href=h;if(h!==to||x.charAt(0)==='\\u2708')e.target='_blank'}m.appendChild(e);return e}
el('h1',t[0]+' @HOST@');el('p',t[1]);N.slice(0,60).forEach(function(n){var h=sv[n]&&pack(sv[n].design||sv[n]);if(h)el('a','\\u2708 '+n,base+h)});el('a',t[2]+' \\u2192',to).className='go'})()""".replace("\\\\", "\\").replace("@HOST@", HOST)
MOVED = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>RC Plane Workshop</title>
<link rel="canonical" href="https://{HOST}/"><meta name="description" content="Design RC planes and get 3D-printable parts or foam board plans. Free, no sign-up.">
<style>body{{margin:0;background:#0f1b2b;color:#e8f0fa;font:17px/1.45 system-ui,sans-serif}}main{{max-width:520px;margin:0 auto;padding:12vh 20px}}h1{{font-size:25px}}a{{display:block;margin:8px 0;padding:13px 16px;border-radius:12px;background:#1d3a58;color:#fff;text-decoration:none;font-weight:600}}.go{{background:#2f7d57;margin-top:20px;text-align:center}}</style></head>
<body><main id="m"><p>We moved to <a class="go" href="https://{HOST}/">{HOST} →</a></p></main><script>{MOVED_JS}</script></body></html>"""
MOVED_CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; script-src 'sha256-" + base64.b64encode(hashlib.sha256(MOVED_JS.encode()).digest()).decode() + "'"


PAGE, NO = ["GET", "HEAD"], {"Cache-Control": "no-store"}


def jump(rq, path, frag="", **more):
    """302 a otra página nuestra con todos los parámetros (el «#…» lo conserva el navegador, salvo que aquí se ponga otro). more: los que se añaden si faltan."""
    q = "&".join(x for x in (rq.url.query, urlencode({k: v for k, v in more.items() if k not in rq.query_params})) if x)
    return RedirectResponse((f"https://{HOST}" if old_host(rq) else "") + path + ("?" + q if q else "") + frag, 302, NO)


def moved():
    return Response(MOVED, headers={"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": MOVED_CSP})


def home(rq, lang):
    """El inicio en inglés («/») y en español («/es»). Hasta el 23 dic «/» era el taller: los enlaces de entonces traen ?ui= (o ?engine=, en las pruebas) y siguen llegando a él.
    Los que sólo se distinguen por el «#…» los reenvía el primer <script> de la página: el servidor no los ve."""
    if old_host(rq):
        return moved()
    q = rq.query_params
    if "ui" in q or "engine" in q or not S.site.home:
        return jump(rq, "/workshop", **({"lang": "es"} if lang == "es" else {}))
    want = q.get("lang", "").lower()[:2]
    if want in ("en", "es") and want != lang:                   # (el ?lang= se queda: así el inicio no vuelve al idioma guardado, y el taller se entera del nuevo)
        return jump(rq, "/es" if want == "es" else "/")
    return S.site.home[lang].answer(rq)


@app.api_route("/", methods=PAGE)
async def index(rq: Request):
    return home(rq, "en")


@app.api_route("/es", methods=PAGE)
async def index_es(rq: Request):
    return home(rq, "es")


@app.api_route("/help", methods=PAGE)
@app.api_route("/es/ayuda", methods=PAGE)
async def help_page(rq: Request):
    """La ayuda: todo lo que se puede hacer (docs/avion/home/ayuda.mjs)."""
    lang = "es" if rq.url.path == "/es/ayuda" else "en"
    if old_host(rq):
        return jump(rq, rq.url.path)
    want = rq.query_params.get("lang", "").lower()[:2]
    if want in ("en", "es") and want != lang:
        return jump(rq, "/es/ayuda" if want == "es" else "/help")
    return S.site.home["ayuda-" + lang].answer(rq) if "ayuda-" + lang in S.site.home else jump(rq, "/")


@app.api_route("/workshop", methods=PAGE)
async def workshop(rq: Request):
    return moved() if old_host(rq) else S.site.page.answer(rq)


@app.api_route("/avion", methods=PAGE)
async def avion(rq: Request):
    q = rq.url.query
    return RedirectResponse("/workshop" + ("?" + q if q else ""), 302, NO)      # (en la dirección vieja, «/workshop» sigue la mudanza)


@app.api_route("/community", methods=PAGE)
async def community_page(rq: Request):
    return jump(rq, "/community") if old_host(rq) else jump(rq, "/workshop", "#community") if shared.on() else jump(rq, "/")


@app.api_route("/my-planes", methods=PAGE)
async def my_planes(rq: Request):
    return jump(rq, "/my-planes") if old_host(rq) else jump(rq, "/workshop", "#mine" if shared.on() else "")


@app.api_route("/es/", methods=PAGE)
@app.api_route("/help/", methods=PAGE)
@app.api_route("/es/ayuda/", methods=PAGE)
@app.api_route("/workshop/", methods=PAGE)
@app.api_route("/avion/", methods=PAGE)
@app.api_route("/community/", methods=PAGE)
@app.api_route("/my-planes/", methods=PAGE)
async def slash(rq: Request):
    """Con barra al final: la misma sin ella."""
    return RedirectResponse(rq.url.path[:-1] + ("?" + rq.url.query if rq.url.query else ""), 308)


@app.api_route("/og.jpg", methods=PAGE)
@app.api_route("/og-es.jpg", methods=PAGE)
async def og(rq: Request):
    """La imagen al compartir. Dirección fija: las de /s/<huella>/ mueren al publicar otra versión."""
    r = S.site.file("plane/home" + rq.url.path, "")
    if r is None:
        raise Stop(404, "none")
    r.headers.update({"Cache-Control": "public, max-age=86400", "Cross-Origin-Resource-Policy": "cross-origin"})      # (otras webs la enseñan junto al enlace)
    return r


@app.api_route("/robots.txt", methods=PAGE)
async def robots():
    """Los buscadores no entran en /p/ (sólo redirige); los que preparan la tarjeta de un enlace compartido, sí: si no, saldría sin imagen."""
    cards = "".join(f"User-agent: {x}\n" for x in ("Twitterbot", "facebookexternalhit", "LinkedInBot", "Slackbot", "Discordbot", "TelegramBot", "WhatsApp", "redditbot"))
    return Response(f"User-agent: *\nDisallow: /api/\nDisallow: /p/\n\n{cards}Disallow: /api/\n\nSitemap: https://{HOST}/sitemap.xml\n", media_type="text/plain")


@app.api_route("/sitemap.xml", methods=PAGE)
async def sitemap():
    alt = "".join(f'<xhtml:link rel="alternate" hreflang="{x}" href="https://{HOST}/{p}"/>' for x, p in (("en", ""), ("es", "es"), ("x-default", "")))
    ayu = "".join(f'<xhtml:link rel="alternate" hreflang="{x}" href="https://{HOST}/{p}"/>' for x, p in (("en", "help"), ("es", "es/ayuda"), ("x-default", "help")))
    urls = "".join(f"<url><loc>https://{HOST}/{p}</loc>{a}</url>" for p, a in (("", alt), ("es", alt), ("workshop", ""), ("help", ayu), ("es/ayuda", ayu)))
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">{urls}</urlset>', media_type="application/xml",
                    headers={"Cache-Control": "public, max-age=86400"})


@app.api_route("/s/{v}/{path:path}", methods=["GET", "HEAD"])
async def static(v: str, path: str, rq: Request):
    if v != S.site.v:                                           # página abierta antes de publicar: nunca se mezclan versiones (deploy/client.js avisa)
        return Response("old version", 410, {"Cache-Control": "no-store", "Content-Type": "text/plain"})
    r = S.site.file(path, rq.headers.get("accept-encoding", ""))
    if r is None:
        raise Stop(404, "none")
    r.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    if path == "plane/engine_worker.js":
        r.headers["Content-Security-Policy"] = ENGINE_CSP
    if path == "plane/importconvfly_worker.js":                  # las cuentas del avión convertido: sólo lee nuestras tablas (catalog.js)
        r.headers["Content-Security-Policy"] = "default-src 'none'; script-src 'self'; connect-src 'self'"
    if path in ("plane/importmesh_worker.js", "plane/importconv_worker.js"):                    # abre el modelo de la persona: sin red ninguna
        r.headers["Content-Security-Policy"] = "default-src 'none'; script-src 'self'"
    return r


@app.api_route("/a/{name}", methods=["GET", "HEAD"])
async def packed(name: str, rq: Request):
    """Un archivo del paquete: el nombre lleva la huella de lo que dice, así que vale para siempre. Uno que ya no está es de una versión retirada."""
    f = S.site.pack.file(name, rq.headers.get("accept-encoding", "")) if S.site.pack else None
    if not f:
        return Response("old version", 410, {"Cache-Control": "no-store", "Content-Type": "text/plain"})
    return Response(f[0], headers={**f[1], "Cache-Control": "public, max-age=31536000, immutable"})


@app.get(P + "/airfoil-file/{aid}")
async def airfoil_file(aid: str, rq: Request):
    """El .dat de un perfil de la lista, tal cual (para calcular en el navegador). No pasa por los trabajadores: es sólo un archivo."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.\-]{0,60}", aid) or aid not in S.foils.known:
        raise Stop(404, "none")
    who = S.who.of(rq)
    who.take("api", 120, 4)
    if S.foils.missing(aid):
        await S.foils.ensure({aid}, who)
    if S.foils.missing(aid):
        raise Stop(503, "busy", retry=30)
    with open(os.path.join(S.foils.DIR, aid + ".dat"), "rb") as f:
        return Response(f.read(), media_type="text/plain", headers={"Cache-Control": "public, max-age=2592000"})


@app.api_route("/r/{name}", methods=["GET", "HEAD"])
async def ready(name: str, rq: Request):
    """Un resultado ya hecho: sólo leer un archivo."""
    if name not in S.ready.files:
        return Response("not here", 404, {"Cache-Control": "no-store", "Content-Type": "text/plain"})
    b, br = await asyncio.to_thread(S.ready.read, name), name.endswith(".br")
    h = {"Content-Type": "application/json" if ".json" in name else "application/octet-stream", "Cache-Control": "public, max-age=31536000, immutable", "Vary": "Accept-Encoding"}
    if br and "br" in rq.headers.get("accept-encoding", ""):
        h["Content-Encoding"] = "br"
    elif br:
        import brotli
        b = await asyncio.to_thread(brotli.decompress, b)       # (ningún navegador de hoy pasa por aquí)
        if "gzip" in rq.headers.get("accept-encoding", ""):
            b, h["Content-Encoding"] = await asyncio.to_thread(gzip.compress, b, 4), "gzip"
    return Response(b, headers=h)


@app.get(P + "/queue")
async def queue(job: str = ""):
    """¿Cómo va mi trabajo? {state: waiting|running|unknown, position, waiting, eta_s, elapsed_s}."""
    j, line, h = S.tokens.get(job), S.cad, {"Cache-Control": "no-store"}
    if j is None:
        return JSONResponse({"state": "unknown"}, headers=h)
    if j.lane != "cad":
        line = S.quick
    if j in line.wait:
        n = line.order().index(j) + 1
        return JSONResponse({"state": "waiting", "position": n, "waiting": len(line.wait), "eta_s": round(line.took * math.ceil(n / line.size))}, headers=h)
    return JSONResponse({"state": "running", "elapsed_s": round(time.monotonic() - (j.t1 or j.t0), 1), "typical_s": round(line.took)}, headers=h)


@app.post(P + "/cancel")
async def cancel(job: str = ""):
    """El botón «Cancelar» de la página (además de cortar la conexión, que a veces un intermediario no transmite)."""
    ev = S.tokens.get(job)
    if ev is not None:
        S.gone[job].set()
    return Response(status_code=204)


async def read_body(rq, top=MAX_BODY):
    if not rq.headers.get("content-type", "").lower().startswith("application/json"):
        raise Stop(415, "type")
    n = rq.headers.get("content-length", "0")
    if not n.isdigit() or int(n) > top:
        raise Stop(413, "big")
    if S.reading > 24_000_000:
        raise Stop(503, "busy", retry=5)
    buf = bytearray()
    try:
        async with asyncio.timeout(BODY_S):
            async for part in rq.stream():
                buf += part
                S.reading += len(part)
                if len(buf) > top:
                    raise Stop(413, "big")
    except TimeoutError:
        raise Stop(408, "slow_body") from None
    finally:
        S.reading -= len(buf)
    rq.state.read = True
    return bytes(buf)


async def _left(rq):
    while (await rq.receive())["type"] != "http.disconnect":
        pass


@app.get(P + "/community")
async def community_info():
    return JSONResponse(community.info(), headers={"Cache-Control": "no-store"})


@app.post(P + "/feedback")
async def feedback(rq: Request):
    """Una sugerencia. No pasa por la cola de cálculos; la limpia, la cuenta y la guarda app/community.py (sin la dirección del visitante)."""
    if rq.headers.get("sec-fetch-site") == "cross-site":
        raise Stop(403, "none")
    S.who.of(rq).take("api", 120, 4)
    raw = await read_body(rq, community.MAX_BODY)
    try:
        o = json.loads(raw.decode("utf-8"), parse_constant=_bad_const, parse_int=_int)
        r = await asyncio.to_thread(community.save, o, S.who.ip(rq))
    except community.Bad as e:
        return JSONResponse({"detail": e.msg(lang_of(rq))}, e.status, {"Cache-Control": "no-store"})
    except (ValueError, RecursionError):
        raise Stop(400, "json", "not valid JSON") from None
    return JSONResponse(r, headers={"Cache-Control": "no-store"})


@app.post(P + "/seen")
async def seen(rq: Request):
    """Contador de visitas anónimo (app/stats.py). Siempre contesta 204: a la página le da igual si contó."""
    if rq.headers.get("sec-fetch-site") == "cross-site":
        raise Stop(403, "none")
    S.who.of(rq).take("seen", 40, 0.2)
    raw = await read_body(rq, stats.MAX_BODY)
    try:
        await asyncio.to_thread(stats.hit, json.loads(raw.decode("utf-8")), S.who.ip(rq), rq.headers.get("user-agent", "")[:300])
    except (ValueError, RecursionError):
        raise Stop(400, "json", "not valid JSON") from None
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@app.get("/stats")
async def stats_html(rq: Request):
    if old_host(rq):
        return RedirectResponse(f"https://{HOST}/stats", 302)
    """El panel del autor. La página no lleva datos; sin MECH3D_STATS_KEY no existe."""
    if not stats.key():
        raise Stop(404, "none")
    return Response(stats_page.HTML, headers={"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": stats_page.CSP, "X-Robots-Tag": "noindex"})


@app.get(P + "/stats")
async def stats_data(rq: Request, days: str = "30"):
    if not stats.key():
        raise Stop(404, "none")
    v = S.who.of(rq)
    v.take("key", 8, 0.1)                                       # quien prueba claves, despacio (también para la buena)
    if not stats.allowed(rq.headers.get("authorization")):
        return JSONResponse({"detail": "key"}, 401, {"Cache-Control": "no-store"})
    v.b.pop("key", None)
    v.take("api", 120, 4)
    out = await asyncio.to_thread(stats.read, int(days) if days in ("1", "7", "30", "0") else 30)
    return JSONResponse({**out, "mine": stats.is_mine(S.who.ip(rq))}, headers={"Cache-Control": "no-store"})


@app.post(P + "/stats/mine")
async def stats_mine(rq: Request):
    """«No contar mis visitas»: la conexión de quien tiene la clave."""
    v = S.who.of(rq)
    v.take("key", 8, 0.1)
    if not stats.allowed(rq.headers.get("authorization")):
        return JSONResponse({"detail": "key"}, 401, {"Cache-Control": "no-store"})
    v.b.pop("key", None)
    try:
        want = json.loads((await read_body(rq, 200)).decode("utf-8"))["on"] is True
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Stop(400, "json", "not valid JSON") from None
    off = await asyncio.to_thread(stats.mine, want, S.who.ip(rq), rq.headers.get("user-agent", "")[:300])
    return JSONResponse({"mine": want, "removed": off}, headers={"Cache-Control": "no-store"})


def _author(rq):
    """Quien tiene la clave del panel; si no, la respuesta 401. Probar claves va despacio."""
    if not stats.key():
        raise Stop(404, "none")
    v = S.who.of(rq)
    v.take("key", 8, 0.1)
    if not stats.allowed(rq.headers.get("authorization")):
        return JSONResponse({"detail": "key"}, 401, {"Cache-Control": "no-store"})
    v.b.pop("key", None)
    v.take("api", 120, 4)
    return None


@app.get(P + "/stats/ideas")
async def stats_ideas(rq: Request):
    """Las sugerencias, enteras, para el panel del autor."""
    return _author(rq) or JSONResponse({"ideas": await asyncio.to_thread(community.panel)}, headers={"Cache-Control": "no-store"})


@app.post(P + "/stats/ideas")
async def stats_ideas_mark(rq: Request):
    no = _author(rq)
    if no:
        return no
    try:
        o = json.loads((await read_body(rq, 200)).decode("utf-8"))
        i, on = str(o["id"]), o["done"] is True
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Stop(400, "json", "not valid JSON") from None
    if not await asyncio.to_thread(community.mark, i, on):
        raise Stop(404, "none")
    return JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})


@app.websocket(rooms.PATH)
async def fly(ws: WebSocket):
    """Volar con amigos (app/rooms.py). De la dirección sólo se cuenta cuántas conexiones tiene."""
    try:
        S.who.of(ws).take("fly", 20, 0.5)
    except Stop:
        return await ws.close(1008)                             # quien abre y cierra sin parar: 403
    await rooms.fly(ws, S.who.ip(ws), HOST)


shared.routes(app, P, Stop, read_body, lang_of, lambda rq: (S.who.of(rq), S.who.ip(rq)), lambda: S.site.base, jump)      # comunidad: antes de la ruta que recoge lo demás


@app.api_route(P + "/{rest:path}", methods=["GET", "POST"])
async def api(rest: str, rq: Request):
    path, foil = rq.url.path, None
    if rq.headers.get("sec-fetch-site") == "cross-site":        # otra web usando a nuestros visitantes
        raise Stop(403, "none")
    spec = ROUTES.get(path)
    if spec is None and (m := AIRFOIL.fullmatch(path)):
        spec, foil = ("GET", "fast", 20), m.group(1)
    if spec is None or rq.method != spec[0]:
        raise Stop(404, "none")
    _, lane, limit = spec
    who = S.who.of(rq)
    who.take("api", 120, 4)
    raw = await read_body(rq) if rq.method == "POST" else b""
    o = parse(raw) if raw or rq.method == "POST" else {}
    q = urlencode(sorted((k, v[:40]) for k, v in parse_qsl(rq.url.query)[:12] if k in QUERY))
    lang = lang_of(rq) if path in DOCS else "es"                # (los datos van siempre en español: los traduce la página)
    key = hashlib.sha256("\0".join([path, q, lang, json.dumps(o, sort_keys=True)]).encode()).hexdigest()
    if "br" in rq.headers.get("accept-encoding", "") and (f := S.ready.find(path, dict(parse_qsl(q)), lang, o if rq.method == "POST" else None)):
        h = {"Content-Type": "application/json", "Content-Encoding": "br", "Vary": "Accept-Encoding, X-Lang", "Cache-Control": "no-store" if rq.method == "POST" else "no-cache", "ETag": f'"{f}"'}
        if h["ETag"] in rq.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=h)
        return Response(await asyncio.to_thread(S.ready.read, f), headers=h)
    hit = S.cache.get(key)
    if hit is None:
        ids = {foil} if foil else airfoil_ids(o)
        if any(S.foils.missing(a) for a in ids):
            await S.foils.ensure(ids, who)
        hit = await work(rq, who, key, {"method": rq.method, "path": path, "query": q, "headers": {"x-lang": lang}},
                         json.dumps(o, ensure_ascii=False).encode() if rq.method == "POST" else b"", lane, limit)
    head, body = hit
    h = dict(head["headers"], **{"Cache-Control": "no-cache" if rq.method == "GET" and head["status"] == 200 else "no-store", "Vary": "Accept-Encoding, X-Lang"})
    if head["gz"]:
        if "gzip" in rq.headers.get("accept-encoding", ""):
            h["Content-Encoding"] = "gzip"
        else:
            body = await asyncio.to_thread(gzip.decompress, body)
    if rq.method == "GET":
        h["ETag"] = f'"{S.site.v}-{key[:12]}-{"g" if "Content-Encoding" in h else "p"}"'
        if h["ETag"] in rq.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=h)
    return Response(body, head["status"], h)


S.gone = {}


async def work(rq, who, key, head, body, lane, limit):
    line = S.cad if lane == "cad" else S.quick
    if who.live >= (16 if lane != "cad" else 24) or lane == "cad" and who.cad >= 3:
        raise Stop(429, "mine", retry=10)
    j = S.jobs.get(key)
    if j is None or j.fut.done():
        if lane == "cad":
            who.take("cad", 20, 0.1)
        j = Job(key, head, body, lane, limit, who)
        j.fut.add_done_callback(lambda f: not f.cancelled() and not f.exception() and f.result()[0]["status"] == 200 and S.cache.put(key, f.result()))
        line.add(j)
        S.jobs[key] = j
    token = rq.headers.get("x-job", "")
    token = token if re.fullmatch(r"[A-Za-z0-9-]{8,40}", token) and token not in S.tokens else None
    gone = asyncio.Event()
    if token:
        S.tokens[token], S.gone[token] = j, gone
    j.refs += 1
    who.live += 1
    who.cad += lane == "cad"
    later = 0.0
    left = [asyncio.create_task(_left(rq)), asyncio.create_task(gone.wait())]
    try:
        end = time.monotonic() + REQ_S
        while not j.fut.done():
            await asyncio.wait({j.fut, *left}, timeout=1.0, return_when=asyncio.FIRST_COMPLETED)
            if any(t.done() for t in left):
                raise Stop(499, "none")
            if time.monotonic() > end and not j.fut.done():
                later = KEEP_S
                raise Stop(503, "wait", retry=1)
        if j.fut.cancelled():
            raise Stop(503, "busy", retry=5)
        return j.fut.result()
    finally:
        for t in left:
            t.cancel()
        if token:
            S.tokens.pop(token, None)
            S.gone.pop(token, None)
        j.refs -= 1
        who.live -= 1
        who.cad -= lane == "cad"

        def forget():
            if j.refs <= 0:
                if not j.fut.done():
                    line.drop(j)
                if S.jobs.get(key) is j:
                    del S.jobs[key]
        if lane != "cad" and j.t1 is not None:                  # rápido y en marcha: se le deja acabar un momento (conserva sus cachés)
            later = max(later, 2.0)
        if later and not j.fut.done():
            asyncio.get_running_loop().call_later(later, forget)
        else:
            forget()


if DEBUG:
    @app.get("/debugz")
    async def debugz():
        S.cad.peak, S.quick.peak, a, b = 0, 0, S.cad.peak, S.quick.peak
        return {"cad_run": len(S.cad.run), "cad_wait": len(S.cad.wait), "quick_run": len(S.quick.run), "quick_wait": len(S.quick.wait), "idle": len(S.quick.idle),
                "workers": len(S.mother.workers), "births": S.mother.births, "cache_mb": round(S.cache.n / 1e6, 1), "cache_n": len(S.cache.d), "jobs": len(S.jobs),
                "tokens": len(S.tokens), "visitors": len(S.who.d), "took": round(S.cad.took, 1), "cad_peak_mb": a, "quick_peak_mb": b, "reading": S.reading, **rooms.info()}


# ================================================================================================ capa exterior: cabeceras y clientes lentos
SEC = [(b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"strict-origin-when-cross-origin"), (b"cross-origin-opener-policy", b"same-origin"),
       (b"cross-origin-resource-policy", b"same-origin"), (b"x-frame-options", b"SAMEORIGIN"),
       (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=(), usb=()")]


async def outer(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            m = await receive()
            if m["type"] == "lifespan.startup":
                try:
                    await start()
                except Exception as e:  # noqa: BLE001
                    await send({"type": "lifespan.startup.failed", "message": f"{type(e).__name__}: {e}"})
                    raise
                await send({"type": "lifespan.startup.complete"})
            else:
                await finish()
                await send({"type": "lifespan.shutdown.complete"})
                return
    if scope["type"] == "websocket":                            # las cabeceras y el reloj de abajo son de HTTP; los límites de una sala, en app/rooms.py
        return await app(scope, receive, send)
    if scope["type"] != "http":
        return
    t0, st = time.monotonic(), 0
    abort = scope["state"].get("abort")
    https = dict(scope["headers"]).get(b"x-forwarded-proto") == b"https"

    async def out(m):
        nonlocal st
        if m["type"] == "http.response.start":
            st = m["status"]
            own = {k.lower() for k, _ in m["headers"]}
            m = {**m, "headers": [*m["headers"], *(x for x in SEC if x[0] not in own), (b"x-app-version", S.site.v.encode())] + ([(b"strict-transport-security", b"max-age=31536000")] if https else [])}
            return await send(m)
        b, more = m.get("body", b""), m.get("more_body", False)
        try:                                                    # a trozos y con reloj: quien no lee no nos tiene ocupados
            for i in range(0, max(1, len(b)), 65536):
                await asyncio.wait_for(send({**m, "body": b[i:i + 65536], "more_body": more or i + 65536 < len(b)}), SEND_S)
        except TimeoutError:
            if abort:
                abort()
            raise
    try:
        await app(scope, receive, out)
    except TimeoutError:
        log("cliente demasiado lento")
    finally:
        dt = time.monotonic() - t0
        if scope["path"].startswith("/api/") and (dt > 1 or st >= 400 and st != 429) and not scope["path"].endswith("/queue"):
            log(scope["method"], scope["path"][:80].encode("ascii", "replace").decode(), st, f"{dt:.1f}s")


def main():
    import h11
    import uvicorn
    from uvicorn.protocols.http.h11_impl import H11Protocol

    Ws, top = rooms.protocol(), 600

    class Proto(H11Protocol):
        """Corta a quien abre una conexión y no termina de mandar las cabeceras. Sólo rooms.PATH puede pasar a WebSocket: en lo demás «Upgrade» se ignora, como siempre."""
        _late = None
        limit_concurrency = property(lambda self: top + Ws.n, lambda self, v: None)      # las salas no gastan el sitio de la web

        def _should_upgrade_to_ws(self):
            return self.scope["path"] == rooms.PATH and self.scope["method"] == "GET" and Ws.n < rooms.MAX_OPEN and len(self.connections) < self.limit_concurrency

        def connection_made(self, transport):
            super().connection_made(transport)
            self.app_state = {**self.app_state, "abort": transport.abort}
            self._arm()

        def _arm(self):
            if self._late is None:
                self._late = self.loop.call_later(HEAD_S, self.transport.abort)

        def _disarm(self):
            if self._late is not None:
                self._late.cancel()
                self._late = None

        def data_received(self, data):
            super().data_received(data)
            if self.conn.their_state is h11.IDLE:
                self._arm()
            else:
                self._disarm()

        def connection_lost(self, exc):
            self._disarm()
            super().connection_lost(exc)

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)     # sitio para las conexiones de las salas además de las de siempre
    if 0 <= soft < 4096:
        resource.setrlimit(resource.RLIMIT_NOFILE, (4096 if hard < 0 else min(4096, hard), hard))
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    mimetypes.init()
    uvicorn.run(outer, host=ENV("HOST") or "0.0.0.0", port=int(ENV("PORT") or 8080), http=Proto, ws=Ws, ws_max_size=rooms.MAX_HELLO, ws_per_message_deflate=False, loop="asyncio", lifespan="on", access_log=False,
                server_header=False, date_header=True, proxy_headers=False, limit_concurrency=top, backlog=512, timeout_keep_alive=75, timeout_graceful_shutdown=8,
                h11_max_incomplete_event_size=32768, log_level="warning")


if __name__ == "__main__":
    main()

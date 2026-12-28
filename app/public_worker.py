"""Procesos de cálculo de la versión pública (app/public.py). No atiende la red: sólo recibe trabajos por un socket interno.

Un proceso «madre» importa build123d y todos los módulos del taller UNA vez y después se copia (fork) para cada trabajador: nacer cuesta
milisegundos y la memoria de los módulos se comparte. Así se puede matar de verdad un trabajo (cancelado, colgado, demasiada memoria)
sin tocar el servidor web, y la memoria de una construcción 3D vuelve entera al sistema al acabar.

- «cad»   un trabajo y muere (piezas reales y ZIP); reparte el avión en MECH3D_CAD_PROCS procesos hijos.
- «quick» vive muchos trabajos (planos, doblado, trazado, servos…): aprovecha las cachés de esos módulos. El web lo renueva si engorda.

Los trabajos son peticiones a los MISMOS routers de la aplicación local (app/aircraft_api.py y compañía), sin cambiarlos.
"""
import ctypes
import gc
import gzip
import json
import os
import resource
import select
import signal
import socket
import struct
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORK = os.environ.get("MECH3D_WORK") or "/tmp/mech3d-public"
CAD_PROCS = max(1, int(os.environ.get("MECH3D_CAD_PROCS") or 2))
CAD_MB = int(os.environ.get("MECH3D_CAD_MB") or 1200)           # memoria propia que puede pedir cada proceso de una construcción
QUICK_MB = int(os.environ.get("MECH3D_QUICK_MB") or 500)
PARTS_MB = int(os.environ.get("MECH3D_PARTS_MB") or 200)        # piezas ya construidas, en disco (comprimidas)
HEAD = struct.Struct("!II")
libc = ctypes.CDLL(None, use_errno=True)


# ------------------------------------------------------------------------------------------------ mensajes: [len json][len cuerpo] json cuerpo
def send_frame(s, head, body=b""):
    h = json.dumps(head).encode()
    s.sendall(HEAD.pack(len(h), len(body)) + h)
    if body:
        s.sendall(body)


def _read(s, n):
    buf = bytearray()
    while len(buf) < n:
        b = s.recv(min(1 << 20, n - len(buf)))
        if not b:
            raise EOFError
        buf += b
    return bytes(buf)


def recv_frame(s):
    a, b = HEAD.unpack(_read(s, HEAD.size))
    return json.loads(_read(s, a)), _read(s, b)


# ------------------------------------------------------------------------------------------------ piezas ya hechas, en disco
class DiskParts:
    """Hace de `aircraft_build._job_cache` (una caché por parte del avión) entre procesos que nacen y mueren."""

    def __init__(self, path):
        self.path, self.got = path, {}
        os.makedirs(path, mode=0o700, exist_ok=True)

    def _f(self, k):
        return os.path.join(self.path, k)

    def __contains__(self, k):
        import pickle
        import zlib
        if k in self.got:
            return True
        try:
            with open(self._f(k), "rb") as f:
                self.got[k] = pickle.loads(zlib.decompress(f.read()))
            os.utime(self._f(k))
            return True
        except Exception:                                       # no está, a medias o de otra versión: se construye
            return False

    def __getitem__(self, k):
        return self.got[k]

    def __setitem__(self, k, v):
        import pickle
        import zlib
        tmp = self._f(f".{os.getpid()}.{k}")
        try:
            with open(tmp, "wb") as f:
                f.write(zlib.compress(pickle.dumps(v, 5), 1))
            os.replace(tmp, self._f(k))
        except OSError:
            pass

    def move_to_end(self, k):
        pass

    def __len__(self):
        return 0

    def trim(self, cap):
        fs = []
        for e in os.scandir(self.path):
            try:
                st = e.stat()
            except OSError:
                continue
            if e.name.startswith("."):
                if time.time() - st.st_mtime > 600:
                    _unlink(e.path)
                continue
            fs.append((st.st_mtime, st.st_size, e.path))
        tot = sum(f[1] for f in fs)
        for _, n, p in sorted(fs):
            if tot <= cap:
                break
            _unlink(p)
            tot -= n


def _solids(ab, path):
    """El ZIP después de «Generar piezas» no vuelve a construir el avión: cada construcción guarda sus sólidos (BREP exacto) y exportar los lee.
    `_job_result` los guarda y `_work_run` en modo «export» los usa; si no están, todo sigue como en la aplicación local."""
    import io
    import pickle
    import threading
    import zlib
    from OCP.BinTools import BinTools, BinTools_FormatVersion
    from OCP.Message import Message_ProgressRange
    from OCP.TopoDS import TopoDS_Shape
    from build123d import Shape
    from mech3d import aircraft as A
    run0, res0, tess0, now = ab._work_run, ab._job_result, ab._tess, threading.local()

    def name(d, key, K, k):
        return os.path.join(path, "s" + ab._jkey(d, key, K, k))

    def job_result(d, comp, k, t0):
        r = res0(d, comp, k, t0)
        fn = getattr(now, "file", None)
        if fn:
            try:
                out, v3 = [], A.is_v3(d)
                for p in comp["pieces"]:
                    f = io.BytesIO()                            # sin triángulos: al exportar se tesela con su propia finura, como siempre
                    BinTools.Write_s(p["shape"].wrapped, f, False, False, BinTools_FormatVersion.BinTools_FormatVersion_CURRENT, Message_ProgressRange())
                    mesh = tess0(p["shape"], ab.SKIN_TOL, ab.SKIN_ANG) if v3 and p["group"] in ab.BODY_GROUPS else None
                    out.append((p["id"], p.get("mirror_of"), p["group"], f.getvalue(), mesh))
                tmp = f"{path}/.{os.getpid()}.{k}"
                with open(tmp, "wb") as f:
                    f.write(zlib.compress(pickle.dumps(out, 5), 1))
                os.replace(tmp, fn)
            except Exception as e:  # noqa: BLE001
                print(f"[worker] sólidos sin guardar: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return r

    def work_run(d, key, K, k, mode, mats, fmts):
        fn = name(d, key, K, k)
        if mode == "build":
            now.file = fn
            try:
                return run0(d, key, K, k, mode, mats, fmts)
            finally:
                now.file = None
        try:
            with open(fn, "rb") as f:
                saved = pickle.loads(zlib.decompress(f.read()))
        except (OSError, zlib.error, pickle.PickleError):
            return run0(d, key, K, k, mode, mats, fmts)
        pieces, mesh = [], {}
        for pid, mir, group, brep, m in saved:
            w = TopoDS_Shape()
            BinTools.Read_s(w, io.BytesIO(brep), Message_ProgressRange())
            s = Shape.cast(w)
            pieces.append({"id": pid, "mirror_of": mir, "group": group, "shape": s})
            mesh[id(s)] = m
        ab._tess = lambda s, tol, ang: mesh.get(id(s)) or tess0(s, tol, ang)
        try:
            return ab._export_files(pieces, mats or {}, fmts, A.is_v3(d))
        finally:
            ab._tess = tess0
    ab._job_result, ab._work_run = job_result, work_run


def _unlink(p):
    try:
        os.unlink(p)
    except OSError:
        pass


# ------------------------------------------------------------------------------------------------ madre: importar todo y preparar
def load():
    """Importa los módulos del taller, los adapta al servidor público y devuelve la aplicación interna (sólo routers de aviones)."""
    sys.path.insert(0, ROOT)
    from fastapi import FastAPI
    from app import aircraft_api, balsa_api, foam_laser_api, picasim_api, radio_api, trace_api, wing_api
    from mech3d import aircraft as ac, aircraft_build as ab
    import mech3d.aircraft_body, mech3d.aircraft_ctx, mech3d.aircraft_aero, mech3d.radio_build, mech3d.picasim_model  # noqa: F401, E401
    import importlib
    import pkgutil
    import mech3d as pkg
    for m in pkgutil.iter_modules(pkg.__path__):                # los de foamboard (y la traducción) aunque se importen «al usarlos»
        if m.name.startswith(("foam", "radio", "servo", "picasim", "i18n", "balsa")):
            importlib.import_module("mech3d." + m.name)
    for m in ("ezdxf", "ezdxf.enums", "PIL.Image", "PIL.ImageDraw", "scipy.ndimage"):
        try:
            importlib.import_module(m)
        except ImportError:
            pass
    ac.AIRFOIL_DIR = os.path.join(WORK, "airfoils")             # (el web descarga los que falten: aquí no se usa la red nunca)
    try:
        with open(os.path.join(ac.AIRFOIL_DIR, "_list.json"), encoding="utf-8") as f:
            known = {i["id"] for i in json.load(f)}
    except (OSError, ValueError):
        known = set()

    def no_net(url, limit):
        if url.rsplit("=", 1)[-1] in known:
            raise OSError("sin red")
        raise ac.AirfoilError("no está en la lista")
    ac._http_get = no_net
    ab.warm = lambda background=True: None
    ab.WORKERS = CAD_PROCS
    ab._get_pool = _cad_pool
    os.makedirs(os.path.join(WORK, "parts"), mode=0o700, exist_ok=True)
    _solids(ab, os.path.join(WORK, "parts"))
    for a, _ in ac.POPULAR:                                     # ya leídos y compartidos por todos
        try:
            ac.airfoil_info(a)
        except Exception:
            pass
    try:                                                        # diccionario de la traducción, ya cargado
        from mech3d import i18n
        with i18n.use("en"):
            i18n.T("Ala")
    except Exception:
        pass
    from OCP.OSD import OSD_ThreadPool                          # OCC sin hilos propios (un fork con hilos no es de fiar)
    tp = OSD_ThreadPool.DefaultPool_s(1)
    tp.Init(1)
    tp.SetNbDefaultThreadsToLaunch(1)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    for m in (aircraft_api, radio_api, trace_api, wing_api, picasim_api, balsa_api, foam_laser_api):
        app.include_router(m.router)
    return app


_tries = 0


def _cad_pool():
    """Los procesos que se reparten una construcción: copias de este (fork). Si uno murió por memoria, el reintento va de uno en uno."""
    from mech3d import aircraft_build as ab
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    global _tries
    with ab._pool_lock:
        if ab._pool is None:
            ab._pool = ProcessPoolExecutor(max_workers=CAD_PROCS if not _tries else 1, mp_context=mp.get_context("fork"))
            _tries += 1
        return ab._pool


def _limits(kind):
    """Topes del propio sistema: si algo se desboca muere este proceso, nunca el servidor web."""
    mb = CAD_MB if kind == "cad" else QUICK_MB
    used = 0
    with open("/proc/self/status") as f:
        for ln in f:
            if ln.startswith("VmData:"):
                used = int(ln.split()[1]) * 1024
    for what, n in ((resource.RLIMIT_DATA, used + mb * 1024 * 1024), (resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 256 << 20)):
        try:
            resource.setrlimit(what, (n, n))
        except (ValueError, OSError):
            pass
    try:
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("900" if kind == "cad" else "600")
    except OSError:
        pass
    os.nice(8 if kind == "cad" else 4)


def private_mb():
    """Memoria que sólo tiene este proceso (sin la que comparte con la madre)."""
    try:
        with open("/proc/self/smaps_rollup") as f:
            return sum(int(ln.split()[1]) for ln in f if ln.startswith(("Private_Dirty", "Swap:"))) // 1024
    except OSError:
        return 0


def _child(kind, s, app):
    import asyncio
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    _limits(kind)
    from mech3d import aircraft_build as ab
    ab._job_cache = parts = DiskParts(os.path.join(WORK, "parts"))
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    while True:
        try:
            rq, body = recv_frame(s)
        except (EOFError, OSError):
            os._exit(0)
        if kind == "cad":
            _cad_pool().submit(ab._noop, 0)                     # se reparten ANTES de que este proceso tenga hilos
        t0 = time.time()
        try:
            st, hd, out = loop.run_until_complete(_asgi(app, rq, body))
        except Exception as e:  # noqa: BLE001
            print(f"[worker] {rq['path']}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            st, hd, out = 500, {"content-type": "application/json"}, b'{"detail":"Error interno del servidor."}'
        t1 = time.time()
        raw = len(out)
        zipped = raw > 600 and "zip" not in hd.get("content-type", "")
        if zipped:
            out = gzip.compress(out, 5, mtime=0)
        if kind != "cad":
            gc.collect()
            libc.malloc_trim(0)
        send_frame(s, {"status": st, "headers": hd, "gz": zipped, "raw": raw, "s": round(t1 - t0, 3), "mb": private_mb()}, out)
        if kind == "cad":
            try:
                parts.trim(PARTS_MB << 20)
            finally:
                os._exit(0)                                     # la madre remata a los hijos y toda su memoria vuelve al sistema


async def _asgi(app, rq, body):
    out, st, hd, sent = bytearray(), 500, {}, False

    async def receive():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(m):
        nonlocal st, hd
        if m["type"] == "http.response.start":
            st = m["status"]
            hd = {k.decode().lower(): v.decode("latin-1") for k, v in m["headers"] if k.lower() != b"content-length"}
        else:
            out.extend(m.get("body") or b"")
    hs = [(b"host", b"public"), (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    hs += [(k.encode(), v.encode("latin-1", "replace")) for k, v in (rq.get("headers") or {}).items()]
    await app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": rq["method"], "path": rq["path"],
               "raw_path": rq["path"].encode(), "query_string": rq.get("query", "").encode(), "root_path": "", "scheme": "http",
               "headers": hs, "client": ("192.0.2.1", 0), "server": ("public", 80), "state": {}}, receive, send)
    return st, hd, bytes(out)


# ------------------------------------------------------------------------------------------------ madre: bucle
def main(fd):
    ctl = socket.socket(fileno=fd)
    try:
        libc.prctl(36, 1, 0, 0, 0)                              # PR_SET_CHILD_SUBREAPER: recoge también a los nietos
    except Exception:
        pass
    t0 = time.time()
    app = load()
    gc.collect()
    gc.freeze()
    rd, wr = os.pipe()
    for p in (rd, wr):
        os.set_blocking(p, False)
    signal.set_wakeup_fd(wr, warn_on_full_buffer=False)
    signal.signal(signal.SIGCHLD, lambda *_: None)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    kids = {}                                                   # pid → id del trabajador
    ctl.send(json.dumps({"ev": "ready", "s": round(time.time() - t0, 2)}).encode())

    def say(o):
        try:
            ctl.send(json.dumps(o).encode())
        except OSError:
            pass

    def bury():
        while True:
            try:
                w = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                return
            if w is None:
                return
            if w.si_pid in kids:                                # primero sus hijos (el grupo existe mientras no se recoja al jefe)
                try:
                    os.killpg(w.si_pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                say({"ev": "exit", "id": kids.pop(w.si_pid), "sig": w.si_status if w.si_code != os.CLD_EXITED else 0})
            os.waitpid(w.si_pid, 0)
    while True:
        try:
            r, _, _ = select.select([ctl, rd], [], [], 5)
        except InterruptedError:
            r = [rd]
        if rd in r:
            try:
                os.read(rd, 4096)
            except BlockingIOError:
                pass
        bury()
        if ctl not in r:
            continue
        msg, fds, _, _ = socket.recv_fds(ctl, 4096, 1)
        if not msg:                                             # el web se fue
            for pid in kids:
                try:
                    os.killpg(pid, signal.SIGKILL)
                except OSError:
                    pass
            os._exit(0)
        m = json.loads(msg)
        if m["op"] == "spawn":
            pid = os.fork()
            if not pid:
                try:
                    os.setpgid(0, 0)
                    signal.set_wakeup_fd(-1)
                    for f in (ctl.detach(), rd, wr):
                        os.close(f)
                    _child(m["kind"], socket.socket(fileno=fds[0]), app)
                finally:
                    os._exit(1)
            try:
                os.setpgid(pid, pid)
            except OSError:
                pass
            os.close(fds[0])
            kids[pid] = m["id"]
            say({"ev": "born", "id": m["id"], "pid": pid})
        elif m["op"] == "kill":
            for pid, i in kids.items():
                if i == m["id"]:
                    try:
                        os.killpg(pid, signal.SIGKILL)
                    except OSError:
                        pass


if __name__ == "__main__":
    main(int(sys.argv[1]))

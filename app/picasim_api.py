"""PicaSim: rutas /api/plane/picasim/… del taller de aviones (el trabajo lo hace mech3d/picasim.py).

- POST /check    {design, kind}        → ¿se puede instalar desde aquí?, ¿ya existe un avión con ese nombre?, ¿está el programa?
- POST /zip      {design, kind}        → ZIP para copiar a mano en cualquier PC
- POST /install  {design, kind, mode}  → lo copia a la carpeta de PicaSim. Sólo desde este mismo PC. mode: '' | 'replace' | 'new'
- POST /open     {}                    → abre PicaSim. Sólo desde este mismo PC y sólo si está instalado
"""
import os
import re
import subprocess
import threading
from urllib.parse import urlsplit

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import Response

from app.lang import doc_lang
from mech3d import aircraft as ac
from mech3d import i18n
from mech3d import picasim as ps

router = APIRouter(prefix="/api/plane/picasim")
_LOCAL = {"127.0.0.1", "::1", "localhost"}
_lock = threading.Lock()                                        # una exportación a la vez


def is_local(rq: Request):
    """¿La petición sale de este mismo PC y de nuestra propia página? (ni otro equipo, ni un proxy, ni otra web abierta en el navegador)."""
    h = rq.headers
    if (rq.client.host if rq.client else "") not in _LOCAL:
        return False
    if any(k in h for k in ("x-forwarded-for", "x-forwarded-host", "x-real-ip", "forwarded")):
        return False
    try:
        host = urlsplit("//" + h.get("host", "")).hostname
        if host not in _LOCAL:                                  # (evita que una web ajena apunte su nombre a 127.0.0.1)
            return False
        if h.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            return False
        o = h.get("origin")
        return o is None or urlsplit(o).scheme in ("http", "https") and urlsplit(o).netloc == h.get("host")
    except ValueError:
        return False


def _only_here(rq):
    if not is_local(rq):
        raise HTTPException(403, "Esto sólo se puede hacer desde el mismo PC donde está Mech3D. Descarga el ZIP y cópialo tú.")


def _args(body):
    d, k = body.get("design"), body.get("kind") or "print3d"
    if not isinstance(d, dict) or not d:
        raise HTTPException(400, "Falta el diseño (campo «design»).")
    if k not in ps.KINDS:
        raise HTTPException(400, "«kind» debe ser print3d o foamboard.")
    return d, k


def _run(fn, *a, **k):
    try:
        with _lock:
            return fn(*a, **k)
    except ac.AirfoilError as e:
        raise HTTPException(400, f"No se pudo cargar un perfil del diseño: {e}")
    except ValueError as e:                                     # (PicaError también)
        raise HTTPException(400, str(e))
    except OSError as e:
        raise HTTPException(500, f"No se pudo escribir en la carpeta de PicaSim ({e.strerror or type(e).__name__}).")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"No se pudo preparar el avión para PicaSim ({type(e).__name__}: {e}).")


@router.post("/check")
def check(rq: Request, body: dict = Body(...)):
    d, _ = _args(body)
    name = d.get("name")
    folder, here = "Mech3D_" + ps.safe_name(name), is_local(rq)
    out = {"local": here, "folder": folder, "menu": ps.title_of(name), "status": None, "dir": None, "ready": False, "program": False}
    if here:                                                    # las rutas de este PC no se le cuentan a nadie más
        base = ps.user_dir()
        out.update(status=_run(ps.status, folder), dir=base, ready=os.path.isdir(base), program=ps.find_program() is not None)
    return out


@router.post("/zip")
def zip_(body: dict = Body(...), lang: str = Depends(doc_lang)):
    d, k = _args(body)
    with i18n.use(lang):
        if isinstance(d.get("name"), str):
            d = dict(d, name=i18n.T(d["name"]))                 # (la carpeta y el nombre del menú salen de aquí)
        pk = _run(ps.export, d, k)
        data = _run(ps.zip_bytes, pk)
        data = i18n.zip_out(data)
    n = re.sub(r"[^A-Za-z0-9_\-]", "_", pk.folder[7:]) or "avion"
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="picasim_{n}.zip"'})


@router.post("/install")
def install(rq: Request, body: dict = Body(...)):
    _only_here(rq)
    d, k = _args(body)
    mode = body.get("mode") or ""
    if mode not in ("", "replace", "new"):
        raise HTTPException(400, "«mode» no válido.")
    folder, name = "Mech3D_" + ps.safe_name(d.get("name")), None
    st = _run(ps.status, folder)
    if mode == "new" and st != "free":
        q = _run(ps.free_name, folder)
        name = f"{ps.title_of(d.get('name'))[:52]} {q.rsplit('_', 1)[1]}"
        if "Mech3D_" + ps.safe_name(name) != q:
            name = q[7:].replace("_", " ")
    elif st == "foreign" or st == "ours" and mode != "replace":
        raise HTTPException(409, {"status": st, "folder": folder, "msg": "Ya tienes en PicaSim un avión con ese nombre." if st == "ours" else "Hay un avión con ese nombre que no hizo Mech3D: no se toca."})
    pk = _run(ps.export, d, k, name=name)
    r = _run(ps.install, pk, replace=mode == "replace")
    return dict(r, report=pk.report, program=ps.find_program() is not None)


@router.post("/open")
def open_(rq: Request, body: dict = Body(default={})):
    _only_here(rq)
    p = ps.find_program()
    if not p:
        raise HTTPException(404, "No se encontró PicaSim en este PC.")
    try:
        subprocess.Popen([p], cwd=os.path.dirname(p), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        raise HTTPException(500, f"No se pudo abrir PicaSim ({e.strerror}).")
    return {"ok": True}

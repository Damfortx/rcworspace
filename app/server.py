"""Servidor local de desarrollo — Taller de aviones RC (RC Plane Workshop).

Ejecutar desde la raíz del proyecto:
    .venv/bin/python -m uvicorn app.server:app --port 8000 --ws websockets-sansio
o para probar el servidor público completo (portada, cola de workers, límites y empaquetado):
    .venv/bin/python -m app.public
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi import FastAPI, HTTPException, Request, WebSocket  # noqa: E402
from fastapi.responses import FileResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from app import rooms  # noqa: E402
from app.aircraft_api import router as plane_router  # noqa: E402
from app.balsa_api import router as balsa_router  # noqa: E402
from app.foam_laser_api import router as foam_laser_router  # noqa: E402
from app.picasim_api import router as picasim_router  # noqa: E402
from app.radio_api import router as radio_router  # noqa: E402
from app.trace_api import router as trace_router  # noqa: E402
from app.wing_api import router as wing_router  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, "static")
PLANE_HTML = os.path.join(STATIC_DIR, "plane", "index.html")

app = FastAPI(title="RC Plane Workshop (dev)")
app.include_router(plane_router)
app.include_router(radio_router)
app.include_router(picasim_router)
app.include_router(trace_router)
app.include_router(wing_router)
app.include_router(balsa_router)
app.include_router(foam_laser_router)


@app.get("/healthz")
@app.get("/api/health")
def health():
    return {"ok": True, "mode": "dev"}


@app.websocket(rooms.PATH)
async def fly(ws: WebSocket):
    """Salas multijugador del simulador (/api/fly)."""
    host = ws.client.host if ws.client else "127.0.0.1"
    await rooms.fly(ws, host)


@app.middleware("http")
async def _plane_revalidate(request: Request, call_next):
    """En desarrollo, revalida siempre los módulos ES de /static/plane/."""
    resp = await call_next(request)
    if request.url.path.startswith("/static/plane/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/")
def root():
    return RedirectResponse("/avion", status_code=302)


@app.get("/avion")
@app.get("/workshop")
def workshop():
    if not os.path.isfile(PLANE_HTML):
        raise HTTPException(404, "app/static/plane/index.html not found")
    return FileResponse(PLANE_HTML, headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

"""API de «Servos y mandos» (/api/plane/radio/...). Los cálculos viven en mech3d/radio_links.py; contrato en docs/avion/specs/interfaz_radio.md."""
import json

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import Response

from mech3d import aircraft as ac
from mech3d import radio_links as rl

router = APIRouter(prefix="/api/plane/radio")


def _run(fn):
    try:
        return fn()
    except HTTPException:
        raise
    except ac.AirfoilError as e:
        raise HTTPException(400, f"No se pudo cargar un perfil del diseño: {e}")
    except ValueError as e:
        raise HTTPException(400, f"Diseño no válido: {e}")
    except Exception as e:
        raise HTTPException(500, f"No se pudieron calcular los servos ({type(e).__name__}: {e}).")


def _json(o):
    return Response(json.dumps(rl.strip(o), ensure_ascii=False, separators=(",", ":")), media_type="application/json")


def _kind(kind, body):
    if kind in ("print3d", "foamboard"):
        return kind
    return "foamboard" if ((body.get("build") or {}) if isinstance(body.get("build"), dict) else {}).get("method") == "foamboard" else "print3d"


@router.get("/catalog")
def catalog():
    """Catálogo de servos genéricos, varillas y palancas (data/servos.json)."""
    return rl.table()


@router.post("/auto")
def auto(body: dict = Body(...), kind: str = ""):
    """«Poner servos automáticamente»: bloque radio completo + su comprobación."""
    return _json(_run(lambda: rl.auto_response(body, _kind(kind, body))))


@router.post("/check")
def check(body: dict = Body(...), kind: str = "", zones: bool = False):
    """Posiciones, enlaces, avisos con arreglo, canales, pesos y lista de compra del bloque radio del diseño."""
    return _json(_run(lambda: rl.check_response(body, _kind(kind, body), zones)))

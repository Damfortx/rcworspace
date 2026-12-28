"""API de «Trazar en la plancha» (sin imprimir): `POST /api/plane/foam/trace`. Cálculo en mech3d/foam_trace.py; contrato en docs/avion/specs/interfaz_trace.md."""
from fastapi import APIRouter, Body
from fastapi.responses import Response

from app.aircraft_api import _foam

router = APIRouter(prefix="/api/plane")


@router.post("/foam/trace")
def foam_trace(body: dict = Body(...)):
    """Planchas con puntos medidos en mm desde la esquina, líneas, curvas en tabla, plantillas y pasos: para marcar y cortar a mano."""
    from mech3d import foam_trace as ft
    return Response(_foam(ft.trace_json, body), media_type="application/json")

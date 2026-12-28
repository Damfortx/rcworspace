"""API de las alas de foamboard: `POST /api/plane/foam/wings`. Cálculo en mech3d/foam_wing.py; contrato en docs/avion/specs/interfaz_wings.md."""
from fastapi import APIRouter, Body
from fastapi.responses import Response

from app.aircraft_api import _foam

router = APIRouter(prefix="/api/plane")


@router.post("/foam/wings")
def foam_wings(body: dict = Body(...)):
    """Técnicas para hacer cada ala con el perfil elegido: la recomendada y por qué, peso, parecido, resistencia y el corte para dibujarlo."""
    from mech3d import foam_wing
    return Response(_foam(foam_wing.advise_json, body), media_type="application/json")

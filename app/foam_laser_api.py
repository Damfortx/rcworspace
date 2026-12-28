"""API del láser para foamboard: `POST /api/plane/laser/foam/svg` y `/dxf` (?kind=sheets|test). Cálculo en mech3d/foam_laser.py.
La ruta acaba en /foam/dxf a propósito: engine_worker.js carga ezdxf al ver ese final."""
import re

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import Response

from app.lang import doc_lang
from mech3d import aircraft as ac, i18n

router = APIRouter(prefix="/api/plane/laser")


def _zip(body, kind, lang, fmt):
    from mech3d import foam_laser as fl
    if kind not in ("sheets", "test"):
        raise HTTPException(400, "kind debe ser sheets o test")
    with i18n.use(lang):
        try:
            data, pl = fl.zip_files(body, kind, fmt)
        except fl.LaserError as e:
            raise HTTPException(400, str(e))
        except ac.AirfoilError as e:
            raise HTTPException(400, f"No se pudo cargar un perfil del diseño: {e}")
        except Exception as e:                                  # un archivo que no pasa su propia comprobación no se entrega
            raise HTTPException(500, f"No se pudieron generar los planos ({type(e).__name__}: {e}).")
        name = pl.get("name") or ""
        name = i18n.slug(i18n.T(name)) or ("avion" if lang == "es" else "airplane")
    stem = ("prueba_foamboard" if lang == "es" else "foam_board_test") if kind == "test" else ("laser_foamboard" if lang == "es" else "foam_board_laser")
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{stem}_{re.sub(r"[^A-Za-z0-9_-]", "_", name)}.{fmt}.zip"'})


@router.post("/foam/svg")
def foam_laser_svg(body: dict = Body(...), kind: str = "sheets", lang: str = Depends(doc_lang)):
    """ZIP con los SVG para la láser: las planchas (kind=sheets) o la prueba (kind=test)."""
    return _zip(body, kind, lang, "svg")


@router.post("/foam/dxf")
def foam_laser_dxf(body: dict = Body(...), kind: str = "sheets", lang: str = Depends(doc_lang)):
    """Lo mismo en DXF."""
    return _zip(body, kind, lang, "dxf")

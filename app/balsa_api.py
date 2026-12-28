"""API de los aviones de balsa: `POST /api/plane/balsa` y sus archivos. Cálculo en mech3d/balsa*.py; contrato en docs/avion/specs/balsa_spec.md §4.3 y §6.1."""
import re

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import Response

from app.aircraft_api import _foam
from app.lang import doc_lang
from mech3d import i18n

router = APIRouter(prefix="/api/plane")


def _full(body):
    """(planos, piezas) de un avión que sí sale; si no sale, 409 con el motivo."""
    from mech3d import balsa
    pl, model = _foam(balsa.full, body)
    if not pl["support"]["ok"]:
        raise HTTPException(409, " ".join([balsa.MSG["no"] + ".", *(w["msg"] for w in pl["support"]["why"])]))
    return pl, model


def _make(fn, *a):
    try:
        return fn(*a)
    except NotImplementedError:
        raise HTTPException(501, "Este archivo todavía no está listo.")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"No se pudieron generar los planos ({type(e).__name__}: {e}).")


def _kind(kind, ok):
    if kind not in ok:
        raise HTTPException(400, "kind debe ser " + " o ".join(ok))
    return kind


STEM = {"laser": "laser", "prueba": "test", "plano": "plan", "plantillas": "templates"}      # el nombre del archivo en inglés (app/lang.py conoce sólo los de impresión 3D y foamboard)


def _send(data, pl, stem, ext, mime, lang):
    name = pl.get("name") or ""
    if lang != "es":
        with i18n.use(lang):
            stem, name = STEM[stem], i18n.slug(i18n.T(name))
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", name).strip("_") or ("avion" if lang == "es" else "airplane")
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{stem}_{name}.{ext}"'})


@router.post("/balsa")
def balsa_plans(body: dict = Body(...)):
    """Si el avión sale en balsa y, si sale, sus planchas, piezas, uniones, resumen y vista 3D."""
    from mech3d import balsa
    return Response(_foam(balsa.plans_json, body), media_type="application/json")


@router.post("/balsa/fold")
def balsa_fold(body: dict = Body(...)):
    """Armado paso a paso (mismo contrato que /foam/fold)."""
    from mech3d import balsa_fold as bf
    _full(body)
    return Response(_make(bf.fold_json, body), media_type="application/json")


def _zip(body, kind, lang, dxf):
    from mech3d import balsa_laser as bl
    kind = _kind(kind, ("sheets", "test"))
    pl, _ = _full(body)
    with i18n.use(lang):
        data = i18n.zip_out(_make(bl.zip_dxf if dxf else bl.zip_svg, pl, kind))
    return _send(data, pl, "prueba" if kind == "test" else "laser", "dxf.zip" if dxf else "svg.zip", "application/zip", lang)


@router.post("/balsa/svg")
def balsa_svg(body: dict = Body(...), kind: str = "sheets", lang: str = Depends(doc_lang)):
    """ZIP con los SVG para la láser: las planchas (kind=sheets) o la prueba (kind=test)."""
    return _zip(body, kind, lang, False)


@router.post("/balsa/dxf")
def balsa_dxf(body: dict = Body(...), kind: str = "sheets", lang: str = Depends(doc_lang)):
    """Lo mismo en DXF."""
    return _zip(body, kind, lang, True)


@router.post("/balsa/pdf")
def balsa_pdf(body: dict = Body(...), kind: str = "plan", page: str = "", lang: str = Depends(doc_lang)):
    """PDF a escala real: plano de montaje (kind=plan) o plantillas para cúter (kind=templates)."""
    from mech3d import balsa_pdf as bp, foamboard as fb
    kind = _kind(kind, ("plan", "templates"))
    pl, model = _full(body)
    with i18n.use(lang):
        data = _make(bp.pdf, pl, model, kind, fb.page_name(page) if page else pl["balsa"]["page"])
    return _send(data, pl, "plano" if kind == "plan" else "plantillas", "pdf", "application/pdf", lang)

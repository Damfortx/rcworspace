"""API del «Taller de aviones RC» (/api/plane/...). La geometría vive en mech3d/aircraft.py.

Las rutas son síncronas (FastAPI las ejecuta en su threadpool). Las construcciones pasan de una en una por un hilo de este proceso,
que reparte el trabajo pesado en procesos (mech3d/aircraft_build.py, todos los núcleos, sin «nice»): el servidor no se bloquea y dos
peticiones iguales comparten la caché. Los procesos se arrancan en cuanto se abre la página del taller.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import Response

from app.lang import doc_lang, doc_name
from mech3d import aircraft as ac
from mech3d import aircraft_build as ab
from mech3d import aircraft_fw as fw
from mech3d import foamboard as fb
from mech3d import i18n

router = APIRouter(prefix="/api/plane")

_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="plane-build")


def _run(fn, *a):
    return _worker.submit(fn, *a).result()


def _design(body, servos=True):
    """El diseño normalizado. servos: con sus huecos aunque nadie abriera «Servos y mandos» (radio_links.resolve); False = sólo si ya los trae."""
    try:
        if isinstance(body, dict) and (servos or isinstance(body.get("radio"), dict)):       # los puestos solos siguen al avión que se va a imprimir
            from mech3d import radio_links
            body = radio_links.resolve(body)
        return ac.normalize_design(body)
    except ValueError as e:
        raise HTTPException(400, f"Diseño no válido: {e}")


def _guard_quick(fn, *a):
    """Cálculos instantáneos: aquí mismo, sin esperar a una construcción en curso, con los errores en español."""
    try:
        return fn(*a)
    except ac.AirfoilError as e:
        raise HTTPException(400, f"No se pudo cargar un perfil del diseño: {e}")
    except Exception as e:
        raise HTTPException(500, f"No se pudieron calcular los datos de vuelo ({type(e).__name__}: {e}).")


def _guard(fn, *a):
    try:
        return _run(fn, *a)
    except ac.AirfoilError as e:
        raise HTTPException(400, f"No se pudo cargar un perfil del diseño: {e}")
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:                                      # error de geometría: mensaje claro en vez de un 500 mudo
        raise HTTPException(500, f"No se pudieron generar las piezas ({type(e).__name__}: {e}). Prueba a mover los cortes o cambiar medidas.")


@router.get("/airfoils")
def airfoils():
    """Lista de perfiles de airfoiltools.com (cacheada) + NACA locales + recomendados para RC."""
    ab.warm()                                # la página del taller está abierta: arranca ya los procesos de construcción
    res = ac.airfoil_list()
    res["popular_fw"] = fw.popular_fw(res.get("items"))      # pestaña «Para alas volantes» (perfiles reflex)
    return res


@router.get("/airfoil/{aid}")
def airfoil(aid: str):
    """Forma normalizada (cuerda 1, orden Selig, 80 puntos por cara) y datos del perfil."""
    try:
        res = ac.airfoil_info(aid)           # fuera del hilo de construcción: elegir perfiles no espera a una construcción en curso
    except ac.AirfoilError as e:
        raise HTTPException(404, f"Perfil no encontrado: {e}")
    res.update(fw.aero_fields(aid))          # α0, Cm0 (teoría de perfil delgado), Cm0 publicado, Re mínimo, zl_min, aptitud ala volante
    return res


@router.get("/default")
def default_design(type: str = "classic", template: str = "fw_090"):
    """Diseño por defecto: el clásico, o con ?type=flying_wing una plantilla de ala volante (&template=fw_090|fw_glider_120)."""
    ab.warm()
    if type == "flying_wing":
        return fw.template(template if template in fw.TEMPLATES else "fw_090")
    return ac.DEFAULT_DESIGN


@router.get("/templates")
def templates():
    """Plantillas de ala volante del servidor: [{id, name, type, design}]."""
    return fw.templates()


DATA_DIR = os.path.join(ac.ROOT, "app", "static", "plane", "data")


def _data(name):
    """app/static/plane/data/<name>.json (la misma tabla que lee la página), o {} si falta."""
    try:
        with open(os.path.join(DATA_DIR, name + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _cards(v, order=None):
    """Tabla {id: {...}} o lista → [{id, name, icon, desc, for…}] en orden, sólo con los textos (sin secciones ni números)."""
    items = [(x.get("id"), x) for x in v if isinstance(x, dict)] if isinstance(v, list) else [
        (k, x) for k, x in (v or {}).items() if not k.startswith("_") and isinstance(x, dict)]
    if order:
        items.sort(key=lambda t: order.index(t[0]) if t[0] in order else len(order))
    keep = ("name", "icon", "desc", "for", "level", "tags", "group")
    return [dict({"id": k}, **{q: x[q] for q in keep if q in x}) for k, x in items if k]


@router.get("/catalog")
def catalog():
    """Tipos de avión y partes que se pueden combinar (nombre, icono, descripción, para qué sirve), de data/*.json."""
    fus, parts, types = _data("fuselages"), _data("parts"), _data("types")
    out = {"fuselages": _cards(fus.get("kinds") or fus.get("fuselages") or {}, fus.get("order"))}
    for k in ("tails", "engines", "gears", "wing_shapes", "canopies", "wing_layouts", "tips", "struts", "cowls"):
        out[k] = _cards(parts.get(k) or {})
    raw = types if isinstance(types, list) else types.get("types") or types
    out["types"] = _cards(raw)
    return out


@router.post("/stats")
def stats(body: dict = Body(...)):
    """Datos de vuelo (instantáneos, sin geometría)."""
    return _guard_quick(ac.flight_stats, _design(body, False))


@router.post("/build")
def build(body: dict = Body(...)):
    """Piezas reales (con juntas, largueros y huecos) en posición de ensamble, con su malla para la vista previa."""
    d = _design(body)
    txt = _guard(ac.build_json, d)
    return Response(txt, media_type="application/json")


@router.post("/export")
def export(body: dict = Body(...), lang: str = Depends(doc_lang)):
    """ZIP con cada pieza orientada para imprimir (STL y/o STEP) + LEEME.txt en español."""
    fmt = body.get("format", "stl")
    if fmt not in ("stl", "step", "both"):
        raise HTTPException(400, "format debe ser stl, step o both")
    raw = body.get("design")
    if not isinstance(raw, dict):
        raise HTTPException(400, "Falta el diseño (campo «design»).")
    d = _design(raw)
    data = _guard(ac.export_zip, d, fmt, raw)
    with i18n.use(lang):
        data = i18n.zip_out(data)
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", d["name"]).strip("_") or "avion"
    return Response(data, media_type="application/zip", headers=doc_name({"Content-Disposition": f'attachment; filename="avion_{name}.zip"'}, lang, d["name"]))


# ----------------------------------------------------------------------------- planos para foamboard (anexo 5, mech3d/foamboard.py)
def _foam(fn, body, *a):
    """Los planos son rápidos (sólo numpy): se calculan aquí mismo, sin esperar a una construcción 3D en curso."""
    if not isinstance(body, dict):
        raise HTTPException(400, "El diseño debe ser un objeto JSON.")
    try:
        return fn(body, *a)
    except ac.AirfoilError as e:
        raise HTTPException(400, f"No se pudo cargar un perfil del diseño: {e}")
    except ValueError as e:
        raise HTTPException(400, f"Diseño no válido: {e}")
    except Exception as e:
        raise HTTPException(500, f"No se pudieron generar los planos ({type(e).__name__}: {e}).")


def _fname(pl, ext):
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", pl.get("name") or "").strip("_") or "avion"
    return {"Content-Disposition": f'attachment; filename="planos_{name}.{ext}"'}


@router.post("/foam")
def foam_plans(body: dict = Body(...)):
    """Planos de foamboard: planchas con sus piezas (trazos cut/score/bevel/ref/text en mm), resumen, avisos."""
    return Response(_foam(fb.plans_json, body), media_type="application/json")


@router.post("/foam/fold")
def foam_fold(body: dict = Body(...)):
    """Taller de doblado: caras, pliegues, colocación, uniones y pasos de las mismas piezas de los planos (mech3d/foam_fold.py)."""
    from mech3d import foam_fold as ff
    # (con `radio`, foam_fold rehace las piezas sin servos, con los mismos números, y lo avisa en `notes`)
    return Response(_foam(ff.fold_json, body), media_type="application/json")


@router.post("/foam/guide")
def foam_guide(body: dict = Body(...), page: str = "", lang: str = Depends(doc_lang)):
    """Guía de armado en PDF (A4 o Carta): qué se pega con qué y un dibujo por paso, con los números y letras del taller de doblado (mech3d/foam_guide.py)."""
    from mech3d import foam_guide as fg
    with i18n.use(lang):
        data, pl = _foam(fg.guide, body, page or None)
    head = _fname(pl, "pdf")
    return Response(data, media_type="application/pdf", headers=doc_name({k: v.replace("planos_", "guia_de_armado_", 1) for k, v in head.items()}, lang, pl.get("name") or ""))


@router.post("/foam/pdf")
def foam_pdf(body: dict = Body(...), page: str = "", lang: str = Depends(doc_lang)):
    """PDF vectorial a escala 1:1 por plancha completa o en mosaico con portada."""
    pg = fb.page_name(page) if page else None
    with i18n.use(lang):
        data, pl = _foam(fb.pdf, body, pg)
    return Response(data, media_type="application/pdf", headers=doc_name(_fname(pl, "pdf"), lang, pl.get("name") or ""))


@router.post("/foam/svg")
def foam_svg(body: dict = Body(...), lang: str = Depends(doc_lang)):
    """ZIP con un SVG a tamaño real (mm) por plancha + LEEME.txt."""
    with i18n.use(lang):
        data, pl = _foam(fb.svg_zip, body)
        data = i18n.zip_out(data)
    return Response(data, media_type="application/zip", headers=doc_name(_fname(pl, "svg.zip"), lang, pl.get("name") or ""))


@router.post("/foam/dxf")
def foam_dxf(body: dict = Body(...), lang: str = Depends(doc_lang)):
    """ZIP con un DXF por plancha (capas CUT, SCORE, BEVEL, REF, TEXT) para láser/CNC + LEEME.txt."""
    with i18n.use(lang):
        data, pl = _foam(fb.dxf_zip, body)
        data = i18n.zip_out(data)
    return Response(data, media_type="application/zip", headers=doc_name(_fname(pl, "dxf.zip"), lang, pl.get("name") or ""))

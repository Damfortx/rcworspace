"""Idioma de los archivos que se bajan: `?lang=en|es` o la cabecera X-Lang. Sin nada, español (lo de siempre). Traduce mech3d/i18n.py."""
from fastapi import Request

from mech3d import i18n


def doc_lang(rq: Request) -> str:
    return i18n.clean(rq.query_params.get("lang") or rq.headers.get("x-lang"))


def doc_name(head: dict, lang: str, name: str = "") -> dict:
    """nombre del archivo que propone el servidor (Content-Disposition), en el idioma pedido"""
    if lang == "es":
        return head
    out = dict(head)
    v = out.get("Content-Disposition", "")
    for a, b in (("guia_de_armado_", "assembly_guide_"), ("planos_", "plans_"), ("avion_", "airplane_")):
        if f'"{a}' in v:
            pre, rest = v.split(f'"{a}', 1)
            stem, dot, ext = rest.rstrip('"').partition(".")
            with i18n.use(lang):
                stem = i18n.slug(i18n.T(name or stem.replace("_", " "))) or stem
            v = f'{pre}"{b}{stem}{dot}{ext}"'
            break
    out["Content-Disposition"] = v
    return out

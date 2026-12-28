"""Prototipo del modo Simple sobre la página REAL, sin tocar el proyecto: sirve la aplicación de siempre y añade los archivos de esta carpeta.
Uso: MECH3D_MOCK_PORT=8143 .venv/bin/python docs/avion/specs/mock/serve_mock.py   →  http://127.0.0.1:8143/avion"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from fastapi import FastAPI  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response  # noqa: E402
from app.server import app as real  # noqa: E402

app = FastAPI()
ST = os.path.join(ROOT, "app", "static", "plane")
HEAD = ("<script>try{var m=new URLSearchParams(location.search).get('ui')||localStorage.getItem('mech3d.plane.ui')||'';document.documentElement.classList.toggle('simple',!/full/.test(m))}"
        "catch(e){document.documentElement.classList.add('simple')}"
        "addEventListener('error',function(e){if(e.target&&e.target.tagName==='SCRIPT')document.documentElement.classList.remove('simple')},true)</script>")


@app.get("/avion")
def page():
    t = open(os.path.join(ST, "index.html"), encoding="utf-8").read()
    if "plane/simple.js" in t:
        return HTMLResponse("El modo Simple ya está aplicado en app/static/plane: abre el taller de siempre. Este prototipo sólo servía para probarlo antes.", 409)
    if "i18n.js" not in t:
        t = t.replace("<head>", '<head><script src="/static/plane/i18n.js"></script>', 1)
    t = t.replace("</head>", HEAD + '<link rel="stylesheet" href="/mock/simple.css"></head>', 1)
    t = t.replace('<header id="bar">', '<div id="s-boot" role="status">Cargando el taller…</div>\n<header id="bar">', 1)
    return HTMLResponse(t.replace("</body>", '<script type="module" src="/mock/simple.js"></script></body>', 1), headers={"Cache-Control": "no-store"})


@app.get("/mock/{name}")
def mock(name: str):
    assert name in ("simple.js", "simple.css", "share.js")
    return FileResponse(os.path.join(HERE, name), headers={"Cache-Control": "no-store"})


@app.get("/static/plane/data/i18n/en.json")
def dic():
    p, d = os.path.join(ST, "data", "i18n", "en.json"), {}
    if os.path.exists(p):
        d = json.load(open(p, encoding="utf-8"))
    return JSONResponse({**d, **json.load(open(os.path.join(HERE, "simple.en.json"), encoding="utf-8"))})


@app.get("/static/plane/partTools.js")
def part_tools():
    """El único gancho en código ajeno que necesita el prototipo: en Simple, arrastrar gira el avión y no saca piezas."""
    t = open(os.path.join(ST, "partTools.js"), encoding="utf-8").read()
    a = "if (e.button || !e.isPrimary || e.shiftKey"
    if "classList.contains('simple')" not in t:
        assert t.count(a) == 1
        t = t.replace(a, a + " || document.documentElement.classList.contains('simple')")
    return Response(t, media_type="text/javascript")


app.mount("/", real)
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MECH3D_MOCK_PORT", "8143")), log_level="warning")

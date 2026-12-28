"""El Mech3D de este PC (app/server.py) en un puerto de pruebas, para test_balsa_ui.py, test_simple_ui.py y parecidas.
`nice -n 15 .venv/bin/python docs/avion/tests/balsa/servidor.py 8171 [--muestra]`
--muestra: POST /api/plane/balsa contesta muestra.json para cualquier avión que SÍ sale (los que no, su motivo de verdad)."""
import os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
sys.path.insert(0, ROOT)
import uvicorn  # noqa: E402
from fastapi import APIRouter, Body, FastAPI  # noqa: E402
from fastapi.responses import FileResponse, Response  # noqa: E402
from app import server  # noqa: E402

front = FastAPI()
if "--muestra" in sys.argv:
    fake = APIRouter()

    @fake.post("/api/plane/balsa")
    def sample(body: dict = Body(...)):
        from mech3d import balsa
        if balsa.support(body)["ok"]:
            return FileResponse(os.path.join(ROOT, "docs/avion/tests/balsa/muestra.json"), media_type="application/json")
        return Response(balsa.plans_json(body), media_type="application/json")
    front.include_router(fake)
front.mount("/", server.app)
if __name__ == "__main__":
    port = next((int(a) for a in sys.argv[1:] if a.isdigit()), 8171)
    assert 8171 <= port <= 8179, "puertos de balsa: 8171–8179"
    uvicorn.run(front, host="127.0.0.1", port=port, log_level="warning")

#!/usr/bin/env bash
# Arranca RC Plane Workshop en local (por defecto en http://127.0.0.1:8000).
# Modo 'public' (por defecto, igual a producción con portada, /workshop y salas): ./run.sh
# Modo 'dev' (recarga directa con uvicorn sobre app.server:app):                   ./run.sh dev
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-.venv/bin/python}"
if [ ! -x "$PY" ]; then
  PY="python3"
fi

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
MODE="${1:-public}"

if [ "$MODE" = "dev" ]; then
  exec "$PY" -m uvicorn app.server:app --host "$HOST" --port "$PORT" --ws websockets-sansio --reload
else
  export HOST PORT MECH3D_WORK="${MECH3D_WORK:-/tmp/rcworkshop-work}" MECH3D_DATA="${MECH3D_DATA:-/tmp/rcworkshop-data}"
  mkdir -p "$MECH3D_WORK" "$MECH3D_DATA"
  exec "$PY" -m app.public
fi

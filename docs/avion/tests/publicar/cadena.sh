#!/bin/bash
# Recalcular → congelar → Docker → todas las pruebas. Deja todo en build/cadena/<nombre>/ (fin.txt al acabar).   cadena.sh NOMBRE [procesos] [pruebas a la vez]
cd "$(dirname "$(readlink -f "$0")")/../../../.." || exit 1
N=${1:?nombre}; P=${2:-12}; A=${3:-5}; O=build/cadena/$N; PY=.venv/bin/python; Q=docs/avion/tests/publicar; mkdir -p "$O"; rm -f "$O"/fin.txt; mal() { echo "MAL $1" > "$O/fin.txt"; exit 1; }
$PY docs/avion/tests/tengo/tabla.py --vieja > "$O/tabla.log" 2>&1 || mal TABLA
$PY deploy/precompute.py --procs "$P" > "$O/pre.log" 2>&1 || mal PRECOMPUTE
deploy/freeze.sh > "$O/freeze.log" 2>&1 || mal FREEZE
docker rm -f mech3d-prueba > /dev/null 2>&1
docker run -d --name mech3d-prueba --cpus 6 --memory 4g --tmpfs /data:mode=1777 -e MECH3D_TRUST_PROXY=1 -e MECH3D_STATS_KEY=prueba-local-prueba-local-prueba -p 127.0.0.1:8190:8080 mech3d-release > /dev/null || mal DOCKER
for _ in $(seq 60); do curl -s -o /dev/null http://127.0.0.1:8190/workshop && break; sleep 1; done
rm -rf "$O/pruebas"; $PY $Q/lote.py "$O/pruebas" "$A" $Q/lista.txt; echo LISTO > "$O/fin.txt"

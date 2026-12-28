#!/usr/bin/env bash
# servir.sh <raíz del proyecto> <puerto>: el servidor público local, sin datos de nadie y con su carpeta de trabajo aparte
R0=$(dirname "$(readlink -f "$0")"); while [ "$R0" != / ] && [ ! -x "$R0/.venv/bin/python" ]; do R0=$(dirname "$R0"); done
R=$(readlink -f "$1"); P=${2:?puerto}; PY=${PY:-$R0/.venv/bin/python}; W=${TMPDIR:-/tmp}/conv_$P; cd "$R" || exit 1
export PYTHONDONTWRITEBYTECODE=1 MECH3D_READY=${MECH3D_READY:-0} MECH3D_WORK=$W MECH3D_DATA=$W/datos MECH3D_TRUST_PROXY=1 PORT=$P HOST=127.0.0.1; exec nice -n 15 "$PY" -m app.public

#!/usr/bin/env bash
# Todas las pruebas de la cuenta de «Lo que ya tengo», una detrás de otra (unos 8 min). Con --barrido, también todos los motores × celdas × baterías × materiales (3 min más).
# Aparte, porque hace planos de verdad: node contraste.mjs disena; python gen_planos.py contraste 0 1; node contraste.mjs
cd "$(dirname "$0")"; PY=${PY:-../../../../.venv/bin/python}; [ -x "$PY" ] || PY=python3; mal=0; export PYTHONDONTWRITEBYTECODE=1
va() { echo "== $*"; nice -n 15 "$@" || mal=1; }
va "$PY" tabla.py --vieja
va node pruebas.mjs
va node fuera.mjs
va node antes.mjs 200
va node avisos.mjs
for i in 0 1 2 3; do va node receta.mjs $i 4; done
va node azar.mjs 1000 7 1
va node tienda.mjs
for i in 0 1 2 3; do va "$PY" test_mio.py $i 4; done
[ "$1" = --barrido ] && for i in $(seq 0 11); do va node pruebas.mjs limites $i 12; done
[ $mal = 0 ] && echo "TODO BIEN" || echo "HAY FALLOS"; exit $mal

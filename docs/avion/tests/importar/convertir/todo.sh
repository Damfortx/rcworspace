#!/usr/bin/env bash
# «Convertir», la prueba entera y repetible con modelos generados: todo.sh <raíz del proyecto con los ganchos> <puerto> [salida]     (unos 25 min; un Chrome y un proceso pesado a la vez)
# Cuentas y piezas sin navegador → recorrido con cinco aviones y cinco que no sirven → los ZIP bajados, revisados con numpy, scipy y lib3mf → la ventana (teclado, fugas, teléfono, anchos)
H=$(dirname "$(readlink -f "$0")"); R=$(readlink -f "$1"); P=${2:?puerto}; O=$(readlink -m "${3:-${TMPDIR:-/tmp}/conv_salida}"); R0=$H; while [ "$R0" != / ] && [ ! -x "$R0/.venv/bin/python" ]; do R0=$(dirname "$R0"); done; PY=$R0/.venv/bin/python; mkdir -p "$O"; mal=0
corre() { echo "### $1"; shift; nice -n 15 "$@" 2>&1 | grep -v "ExperimentalWarning\|Reparsing\|To eliminate\|trace-warnings"; [ "${PIPESTATUS[0]}" = 0 ] || mal=$((mal + 1)); }
T=$R/docs/avion/tests/importar; corre "piezas" node "$T/convertir_geometria.mjs"; corre "plano y cuentas" node "$T/convertir_plano.mjs"; node "$H/modelos.mjs" "$R" "$O/modelos" 2>/dev/null; "$H/arranca.sh" "$R" "$P" || exit 1; trap 'kill "$(cat "${TMPDIR:-/tmp}/srv$P.pid")" 2>/dev/null' EXIT
for m in avion_linea.glb cola_en_t.obj canard.stl caza_roto.stl flotadores.stl; do corre "recorrido $m" "$PY" -u "$H/recorrido.py" "$R" "http://127.0.0.1:$P" "$O" "$O/modelos/$m"; corre "ZIP de $m" "$PY" "$H/revisar_zip.py" "$O/${m%.*}.zip"; done
corre "los que no sirven" "$PY" -u "$H/recorrido.py" "$R" "http://127.0.0.1:$P" "$O" "$O"/modelos/no_* "$O"/modelos/tarde_*; for q in hacer cambios cancelar guardar fugas teclado salidas telefono no anchos; do corre "ventana: $q" "$PY" -u "$H/ventana.py" "$R" "http://127.0.0.1:$P" "$O/modelos/caza_roto.stl" "$q" "$O/capturas"; done
echo "GRUPOS CON FALLOS: $mal"; exit $((mal > 0))

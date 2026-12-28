#!/bin/bash
# Los 36 modelos de punta a punta y revisados con cuentas propias:  romper/todo.sh <raíz con los archivos puestos> <carpeta de trabajo>      (unos 30 min; dos procesos)
H=$(dirname "$(readlink -f "$0")"); export ARBOL=$(readlink -f "$1") TMPDIR=${TMPDIR:-/tmp}; O=$(readlink -m "$2"); R0=$H; while [ "$R0" != / ] && [ ! -x "$R0/.venv/bin/python" ]; do R0=$(dirname "$R0"); done; mkdir -p "$O"; export PYTHONDONTWRITEBYTECODE=1
for k in 0 1; do (nice -n 15 node "$H/hacer.mjs" "$O" "$(seq -s, $k 2 35)" 2>/dev/null; nice -n 15 "$R0/.venv/bin/python" "$H/revisa.py" $(ls -d "$O"/*/ | awk "NR%2==$k") > "$O/rev$k.txt" 2>&1) & done; wait; grep -h "^==\|MAL\|ojo" "$O"/rev?.txt | grep -v "huecos cerrados" | cut -c1-200; [ "$(cat "$O"/rev?.txt | grep -c "MAL")" = 0 ]

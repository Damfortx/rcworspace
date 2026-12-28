#!/usr/bin/env bash
# Turno compartido para trabajos pesados (piezas reales, Chrome sin ventana, matrices largas) entre TODOS los equipos:
# como mucho 14 a la vez. Con MECH3D_PRIO=foam (foamboard, prioridad del usuario) se usan los 14 y más prioridad; el resto, 8.
# Uso: [MECH3D_PRIO=foam] docs/avion/tests/heavy.sh <orden> [args…]
D=/tmp/mech3d-heavy-$USER; mkdir -p "$D"
if [ "$MECH3D_PRIO" = foam ]; then S="4 3 2 1"; N=8; else S="1 2"; N=19; fi
while :; do
  for i in $S; do
    exec 9>"$D/$i"
    if flock -n 9; then nice -n $N "$@"; exit $?; fi
  done
  sleep 1
done

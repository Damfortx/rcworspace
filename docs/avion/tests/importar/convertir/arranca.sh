#!/usr/bin/env bash
# arranca.sh <raíz> <puerto>: (re)arranca el servidor de ese puerto, sólo el que arrancó este mismo guion
H=$(dirname "$(readlink -f "$0")"); F=${TMPDIR:-/tmp}/srv$2.pid; [ -f "$F" ] && kill "$(cat "$F")" 2>/dev/null && sleep 1; nohup "$H/servir.sh" "$1" "$2" > "${TMPDIR:-/tmp}/srv$2.log" 2>&1 & echo $! > "${TMPDIR:-/tmp}/srv$2.pid"
for _ in $(seq 90); do curl -s -o /dev/null "http://127.0.0.1:$2/workshop" && exit 0; sleep 1; done; tail -5 "${TMPDIR:-/tmp}/srv$2.log"; exit 1

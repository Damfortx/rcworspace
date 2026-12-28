#!/usr/bin/env bash
# Construye la imagen y la prueba en este PC. Uso: deploy/test.sh [--cpus 1 --memory 1g] [pieza…]   (piezas en docs/avion/tests/test_public.py)
set -euo pipefail
cd "$(dirname "$0")/.."
deploy/build.sh mech3d-public
exec python3 docs/avion/tests/test_public.py "$@"

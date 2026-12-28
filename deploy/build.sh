#!/usr/bin/env bash
# Construye la imagen pública desde la raíz del repositorio. Uso: deploy/build.sh [nombre]
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -f deploy/Dockerfile -t "${1:-mech3d-public}" .

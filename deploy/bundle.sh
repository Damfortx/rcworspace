#!/usr/bin/env bash
# Saca a una carpeta EXACTAMENTE lo que se publica (la misma lista blanca que la imagen: .dockerignore), con el Dockerfile en su raíz.
# Así, al subirla, no sale de este PC nada más (ni projects/, ni docs/, ni claves). Uso: deploy/bundle.sh CARPETA_NUEVA
set -euo pipefail
out="${1:?Uso: deploy/bundle.sh CARPETA_NUEVA}"
[ -e "$out" ] && [ -n "$(ls -A "$out" 2>/dev/null)" ] && { echo "«$out» ya existe y no está vacía" >&2; exit 1; }
mkdir -p "$out"; out="$(cd "$out" && pwd)"
cd "$(dirname "$0")/.."
docker build -q -f deploy/Dockerfile --target src --output "type=local,dest=$out" . >/dev/null
cp deploy/Dockerfile "$out/Dockerfile"
cp .dockerignore "$out/.dockerignore"
sed 's#deploy/Dockerfile#Dockerfile#' railway.json > "$out/railway.json"
echo "$(find "$out" -type f | wc -l) archivos, $(du -sh "$out" | cut -f1) en $out"

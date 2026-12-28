#!/usr/bin/env bash
# Congela la candidata: deja en build/release EXACTAMENTE lo que se publica (lista blanca de .dockerignore), sin nada personal, y construye y arranca
# la imagen DESDE esa carpeta. Lo que otros equipos editen después no la cambia. Sólo si todo va bien sustituye a la anterior (que queda en build/release.prev).
# Uso: deploy/freeze.sh     → build/release (la carpeta que se despliega) + imagen mech3d-release
set -euo pipefail
cd "$(dirname "$0")/.."
.venv/bin/python deploy/precompute.py --check               # los 36 aviones ya hechos: si el código cambió después, para aquí y dice qué orden los rehace
node docs/avion/home/facts.mjs && node docs/avion/home/build.mjs | tail -1        # la portada dice cuántas piezas, planchas y hojas: siempre las de deploy/ready
# los módulos juntos y con nombre por contenido (deploy/paquete/): siempre recién hecho. MECH3D_PACK=0 deploy/freeze.sh publica con los archivos sueltos, como antes
if [ "${MECH3D_PACK:-}" = 0 ]; then rm -rf deploy/paquete; else .venv/bin/python deploy/empaqueta.py; fi
new="build/release.new"; rm -rf "$new"
deploy/bundle.sh "$new"
if bad=$(grep -rIlE "(^|[^A-Za-z0-9_])/home/[a-z]+/|/home/$(id -un)|$(id -un)@|BEGIN [A-Z ]*PRIVATE KEY|\bsk-[A-Za-z0-9]{20,}|\bghp_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{16}" "$new"); then echo "Algo personal o secreto en:"; echo "$bad"; exit 1; fi
if [ -n "$(find "$new" \( -name '.env*' -o -name '*.pem' -o -name '*.jsonl' -o -name 'CLAUDE.md' -o -path '*/projects/*' -o -path '*/docs/*' \) -print -quit)" ]; then echo "Hay archivos que no se publican" >&2; exit 1; fi
docker build -q -t mech3d-release "$new" >/dev/null
c=$(docker run -d --cpus 2 --memory 2g --read-only --tmpfs /tmp:size=600m,mode=1777 --cap-drop ALL --security-opt no-new-privileges mech3d-release)
trap 'docker rm -f "$c" >/dev/null 2>&1 || true' EXIT
for i in $(seq 60); do v=$(docker exec "$c" python -c "import urllib.request as u;print(u.urlopen('http://127.0.0.1:8080/healthz?deep=1').read().decode())" 2>/dev/null) && break; sleep 1; done
if [ "${MECH3D_PACK:-}" != 0 ] && docker logs "$c" 2>&1 | grep -q 'AVISO: .*paquete'; then echo "La imagen arranca sin el paquete:"; docker logs "$c" 2>&1 | grep paquete; exit 1; fi
[ -n "${v:-}" ] || { echo "La imagen congelada no arranca:"; docker logs "$c" 2>&1 | tail -20; exit 1; }
rm -rf build/release.prev; [ -d build/release ] && mv build/release build/release.prev
mv "$new" build/release
( cd build/release && find . -type f -print0 | sort -z | xargs -0 sha256sum ) > build/release.sha256
echo "Congelada en $(pwd)/build/release · $v · $(wc -l < build/release.sha256) archivos · imagen mech3d-release"

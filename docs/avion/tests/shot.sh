#!/bin/sh
# shot.sh "query" salida.png  → captura 1280×720 de www/shot.html?query (servidor simulado en 8012)
D=$(dirname "$0"); CH=$HOME/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell
PROF=$(mktemp -d -p "$D")
timeout 60 nice -n 15 "$CH" --no-sandbox --user-data-dir="$PROF" --window-size=1280,720 --hide-scrollbars --use-angle=swiftshader --enable-unsafe-swiftshader \
  --virtual-time-budget=9000 --screenshot="$2" "http://127.0.0.1:8012/shot.html?$1" > "$D/shot.log" 2>&1
rm -rf "$PROF"

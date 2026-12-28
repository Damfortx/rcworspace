#!/bin/sh
D=$(dirname "$0"); cd "$D"; CH=$HOME/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell
cp harness_tests.js www/harness_tests.js
rm -f result.json; PROF=$(mktemp -d -p .)
(timeout 90 nice -n 15 "$CH" --no-sandbox --user-data-dir="$PROF" --window-size=1280,720 --hide-scrollbars --use-angle=swiftshader --enable-unsafe-swiftshader --remote-debugging-port=0 http://127.0.0.1:8012/harness.html > chrome.log 2>&1 &)
for i in $(seq 1 85); do [ -f result.json ] && break; sleep 1; done
pkill -f "user-data-dir=$PROF"; sleep 0.3; rm -rf "$PROF"
python3 -c "
import json; r=json.load(open('result.json'))
bad=[s for s in r['steps'] if not s['ok']]
for s in r['steps']:
    if not s['ok'] or '$1'=='-v': print('OK ' if s['ok'] else 'MAL', s['name'], '|', s['info'][:400])
print(len(r['steps'])-len(bad), '/', len(r['steps']), 'bien; errores JS:', json.dumps(r['errs'], ensure_ascii=False)[:1500])"

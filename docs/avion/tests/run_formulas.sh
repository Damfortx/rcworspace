#!/bin/sh
# copia los módulos de la página a ./mod (package.json type=module) y ejecuta las comprobaciones
D=$(dirname "$0"); S=./app/static/plane
mkdir -p "$D/mod" && echo '{"type":"module"}' > "$D/mod/package.json"
cp "$S/airfoil.js" "$S/geom.js" "$D/mod/"
cd "$D" && nice -n 15 node formulas.mjs

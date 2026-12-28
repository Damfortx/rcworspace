#!/bin/bash
# Pasa STL por OrcaSlicer sin ventana: laminar.sh <carpeta de trabajo dentro de tu casa> pieza.stl…   → capas y gramos (PLA 1,24, 2 paredes, 5 % de relleno)
H=$(cd "$(dirname "$0")" && pwd); W=$(realpath "$1"); shift; mkdir -p "$W"; cp "$H"/{m,q,f}.json "$W"
for s in "$@"; do n=$(basename "$s" .stl); cp "$s" "$W/$n.stl"; timeout 170 nice -n 15 flatpak run --filesystem="$W" com.orcaslicer.OrcaSlicer --load-settings "$W/m.json;$W/q.json" --load-filaments "$W/f.json" --arrange 1 --slice 0 --outputdir "$W/o_$n" "$W/$n.stl" > "$W/$n.log" 2>&1; r=$?
  G=$(ls "$W/o_$n"/*.gcode 2>/dev/null | head -1); echo "$n salida $r $( [ -n "$G" ] && grep -hE '^; (total layer number|filament used \[(cm3|g)\])' "$G" | tr -d ';' | tr '\n' ' ')$(grep -ciE 'floating|empty layer|non-manifold' "$W/$n.log") avisos"; rm -rf "$W/o_$n" "$W/$n.stl"; done

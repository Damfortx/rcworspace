#!/usr/bin/env bash
# laminar_zip.sh <modelo.zip> [todas]: pasa por OrcaSlicer (flatpak, sin ventana) los STL del ZIP bajado; sin «todas», se salta los izquierdos (son el espejo)
H=$(dirname "$(readlink -f "$0")"); Z=$(readlink -f "$1"); W=$H/tmp_lam_$$; mkdir -p "$W/in"; trap 'rm -rf "$W"' EXIT; unzip -qjo "$Z" '*.stl' -d "$W/in"; [ "$2" = todas ] || rm -f "$W"/in/*izquierda* "$W"/in/*left*
cd "$W" && bash "$H/laminar/laminar.sh" "$W/w" "$W"/in/*.stl

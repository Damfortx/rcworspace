#!/bin/bash
# variantes.sh <salida> <0|1>: cambios de la persona sobre modelos de los 30, en dos mitades; luego los revisa
cd "$(dirname "$0")"; O=$1; k=0
v() { k=$((k+1)); [ $((k%2)) = "$MITAD" ] || return; nice -n 15 node hacer.mjs $O/$1 $2 "$3" 2>/dev/null | sed "s/^/$1 /"; }
MITAD=$2
v chico 1,14,30 '{"span":700}'
v grande 0,6,9 '{"span":1600}'
v fina 5,13,31 '{"wall":0.6}'
v gruesa 2,8,10 '{"wall":1.2,"span":1300}'
v cama180 4,7,32 '{"bed":[180,180,180]}'
v planeo 3,12,19 '{"motor":{"kind":"none"}}'
v sinmandos 11,30,6 '{"ail":{"on":false},"rud":{"on":false}}'
v cortes 0,14,20 '{"cuts":{"body":[150,300,470],"wing":[210]}}'
v tubo 10,24 '{"tube":{"max":4},"servo":"9g"}'
v pila 9,28 '{"batt":{"cells":4,"mAh":2200},"motor":{"kind":"prop","where":"nose"}}'
v enorme 7,29 '{"span":2400,"bed":[256,256,256]}'
v mandos 1,17,35 '{"ail":{"from":0.2,"to":0.98,"hinge":0.6},"elev":{"hinge":0.5},"rud":{"hinge":0.8},"mat":"petg"}'

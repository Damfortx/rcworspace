#!/bin/sh
# Arranque de la imagen. Lo normal es que ya corra como 10001 y esto no haga nada.
# En Railway los volúmenes son de root: con la variable RAILWAY_RUN_UID=0 arranca como root, deja /data escribible y baja a 10001 sin vuelta atrás.
if [ "$(id -u)" = 0 ]; then
  [ -d "$MECH3D_DATA" ] && chown -R 10001:10001 "$MECH3D_DATA"
  exec setpriv --reuid 10001 --regid 10001 --clear-groups --inh-caps=-all --bounding-set=-all --no-new-privs "$@"
fi
exec "$@"

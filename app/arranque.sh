#!/bin/sh
# Arranque dentro de Docker. El disco se monta como del administrador (root): se entrega al usuario «reportes» y se sigue
# con ese usuario, que no puede tocar nada más. Con argumentos corre ese comando, p. ej.:  ./arranque.sh python -m sistema.cuentas lista
set -e
if [ $# -eq 0 ]; then
  # solo se le cree al proxy de la red interna cuando dice de dónde viene cada quien
  set -- uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-server-header --proxy-headers \
    --forwarded-allow-ips "127.0.0.1,::1,10.0.0.0/8,100.64.0.0/10,172.16.0.0/12,192.168.0.0/16,fc00::/7"
fi
if [ "$(id -u)" = 0 ]; then
  chown -R reportes "$(dirname "${APP_DB:-/datos/reportes.db}")"
  exec setpriv --reuid=reportes --regid=reportes --init-groups --no-new-privs "$@"
fi
exec "$@"

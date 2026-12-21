#!/bin/bash
# Doble clic para encender el sistema de reportes.
cd "$(dirname "$0")" || exit 1
PY=python3
if ! command -v "$PY" >/dev/null 2>&1; then
  echo
  echo "  No encontré Python. Instálalo desde https://www.python.org/downloads/ y vuelve a abrir este archivo."
  read -r -p "  Pulsa Enter para cerrar…"
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo
  echo "  Preparando el sistema por primera vez. Tarda unos minutos; solo pasa una vez…"
  "$PY" -m venv .venv && .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || {
    echo "  Algo falló al preparar el sistema. Revisa tu conexión a internet y vuelve a intentarlo."
    read -r -p "  Pulsa Enter para cerrar…"; exit 1; }
fi
echo
echo "  ============================================================"
echo "    El sistema de reportes está ENCENDIDO."
echo "    Se abrirá en el navegador: http://localhost:8000"
echo "    Para APAGARLO, cierra esta ventana (o pulsa Ctrl+C)."
echo "  ============================================================"
echo
( sleep 5; open http://localhost:8000 2>/dev/null || xdg-open http://localhost:8000 2>/dev/null ) &
.venv/bin/python -m uvicorn main:app --port 8000

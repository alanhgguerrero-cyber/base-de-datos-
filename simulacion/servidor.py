"""El sistema REAL (app/main.py), sin cambiarle nada, con un reloj que se puede adelantar.

Solo agrega rutas de control: /sim/reloj, /sim/piloto y /sim/repartir (la parte del piloto que asigna). Así dos semanas pasan en minutos y todo
lo que depende de la hora (hojas del día, vencidos, informe de las 20:00, sesiones) ocurre de verdad.
Nunca se usa en producción: solo lo arranca el entorno de prueba, con su propia base de datos.
"""
import json
import os
import sys
import time as _time
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.getenv("SIM_APP") or str(Path(__file__).resolve().parent.parent / "app"))     # SIM_APP: otra versión, para comparar
VIRTUAL = {"t": None}


class FechaHora(datetime):
    @classmethod
    def now(cls, tz=None):
        return VIRTUAL["t"] or datetime.now(tz)


class Fecha(date):
    @classmethod
    def today(cls):
        return (VIRTUAL["t"] or datetime.now()).date()


def _segundos():
    return VIRTUAL["t"].timestamp() if VIRTUAL["t"] else _time.time()


from sistema import analitica, cuentas, db, excel, exportar, piloto, servicio  # noqa: E402

try:
    from sistema import asignacion
except ImportError:                                   # versiones anteriores no asignaban
    asignacion = SimpleNamespace()
for m in (analitica, asignacion, db, excel, exportar, piloto, servicio):
    m.datetime = FechaHora
reloj = SimpleNamespace(time=_segundos, sleep=_time.sleep, strftime=_time.strftime)
cuentas.time = piloto.time = reloj

import main  # noqa: E402

main.date = Fecha
if os.getenv("SIM_SIN_APRENDER"):                     # para comparar: la misma operación sin que la red aprenda
    main.piloto.aprendizaje = lambda: None


async def app(scope, receive, send):
    if scope["type"] != "http" or not scope["path"].startswith("/sim/"):
        return await main.app(scope, receive, send)
    q = dict(p.split("=", 1) for p in scope["query_string"].decode().split("&") if "=" in p)
    if scope["path"] == "/sim/reloj":
        VIRTUAL["t"] = FechaHora.strptime(q["t"], "%Y-%m-%dT%H:%M:%S") if q.get("t") else None
    else:                                           # una vuelta del piloto automático (en producción, cada minuto)
        t0 = _time.time()
        (main.piloto.repartir if scope["path"] == "/sim/repartir" else main.piloto.ciclo)()
        q = {"segundos": round(_time.time() - t0, 2)}
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": json.dumps(q).encode()})

"""A quién le toca cada reporte.

Cada cuenta puede decir qué atiende, en qué turno y qué días. Con eso, `Equipo.elegir` escoge a una persona
sumando minutos y quedándose con la suma más baja:
    lo que falta para que entre a su turno (0 si ya está)
  + lo que ya tiene pendiente
  + un recargo si no es su especialidad.
Quien no vino hoy no recibe nada. Quien no ha entrado al sistema aunque su turno ya empezó, solo si no hay nadie más.
Si nadie configuró nada, se reparte parejo entre las cuentas del equipo (los administradores no reciben, salvo que lo activen).
"""
import json
import re
from datetime import datetime, timedelta

from . import cuentas

REVISAR = "Revisar dudas"          # se atiende como si fuera un tipo: confirmar lo que la IA no entendió
AUTO = "automático"
DIAS = "LMXJVSD"
GRACIA_MIN = 45                    # minutos de turno sin entrar al sistema para dejar de contar con alguien
MIN_POR_PENDIENTE = 25
RECARGO = {False: (0, 240, 480), True: (0, 30, 60)}      # (especialista, atiende de todo, misma bandeja) · urgente: importa menos
SIN_SENALES_MIN = 600


class ErrorEquipo(ValueError):
    pass


def leer_turno(t: str) -> str:
    """'7-15', '7:00 a 15:00' → '07:00-15:00'; vacío = sin horario fijo."""
    t = (t or "").strip().lower()
    if not t:
        return ""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(?:-|a|–)\s*(\d{1,2})(?::(\d{2}))?", t)
    if not m or int(m[1]) > 24 or int(m[3]) > 24 or int(m[2] or 0) > 59 or int(m[4] or 0) > 59:
        raise ErrorEquipo("Escribe el turno como 07:00-15:00.")
    return f"{int(m[1]) % 24:02d}:{m[2] or '00'}-{int(m[3]) % 24:02d}:{m[4] or '00'}"


def turnos(p: dict, ahora: datetime):
    """Los próximos turnos (inicio, fin), empezando por el que pudo iniciar ayer en la noche."""
    a, b = p["turno"].split("-")
    for k in range(-1, 8):
        d = (ahora + timedelta(days=k)).replace(second=0, microsecond=0)
        if (p["dias"] and DIAS[d.weekday()] not in p["dias"]) or p["ausente"] == d.strftime("%Y-%m-%d"):
            continue
        ini = d.replace(hour=int(a[:2]), minute=int(a[3:]))
        fin = d.replace(hour=int(b[:2]), minute=int(b[3:]))
        fin += timedelta(days=fin <= ini)
        if fin > ahora:
            yield ini, fin


def situacion(p: dict, ahora: datetime) -> dict:
    """estado: ausente, turno, sin_senales o fuera · espera: minutos para que entre · entra: hora a la que entra."""
    hoy = ahora.strftime("%Y-%m-%d")
    if not p["turno"]:
        return {"estado": "ausente", "espera": None, "entra": ""} if p["ausente"] == hoy else {"estado": "turno", "espera": 0, "entra": ""}
    ini = next(turnos(p, ahora), (None, None))[0]
    if ini is None:
        return {"estado": "fuera", "espera": None, "entra": ""}
    if ini <= ahora:
        visto = max(p["visto"] or "", p["ultimo_acceso"] or "")
        falta = visto and ahora - ini > timedelta(minutes=GRACIA_MIN) and visto < (ini - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        return {"estado": "sin_senales" if falta else "turno", "espera": SIN_SENALES_MIN if falta else 0, "entra": f"{ini:%H:%M}"}
    return {"estado": "ausente" if p["ausente"] == hoy else "fuera", "espera": (ini - ahora).total_seconds() / 60,
            "entra": f"{ini:%H:%M}" if ini.date() == ahora.date() else f"{'mañana' if ini.date() == ahora.date() + timedelta(days=1) else 'el ' + ini.strftime('%d/%m')} {ini:%H:%M}"}


class Equipo:
    def __init__(self, db):
        self.db = db
        cuentas.preparar(db)

    def personas(self) -> list[dict]:
        out = []
        solo_admin = not self.db._q("SELECT 1 FROM usuarios WHERE activo=1 AND rol<>'admin' LIMIT 1").fetchone()     # aún no hay equipo: les toca a ellos
        for f in self.db._q("SELECT id,nombre,rol,recibe,atiende,turno,dias,ausente,visto,ultimo_acceso FROM usuarios WHERE activo=1 ORDER BY nombre"):
            p = dict(f)
            p["recibe"] = bool(p["recibe"]) if p["recibe"] is not None else p["rol"] != "admin" or solo_admin
            p["atiende"] = json.loads(p["atiende"] or "[]")
            p["turno"], p["dias"], p["ausente"] = p["turno"] or "", p["dias"] or "", p["ausente"] or ""
            out.append(p)
        return out

    def cargas(self) -> dict[int, dict]:
        c = {}
        for f in self.db._q("SELECT asignado_id, estado, bucket, COUNT(*) n FROM reportes WHERE asignado_id IS NOT NULL AND estado NOT IN ('Atendido','Cancelado') GROUP BY 1,2,3"):
            x = c.setdefault(f["asignado_id"], {"abiertos": 0, "en_proceso": 0, "urgentes": 0})
            x["abiertos"] += f["n"]
            x["en_proceso"] += f["n"] * (f["estado"] == "En proceso")
            x["urgentes"] += f["n"] * (f["bucket"] == "urgente")
        return c

    def lista(self) -> list[dict]:
        """Lo que ve la pantalla: cada persona con su situación y su carga."""
        ahora, cargas = datetime.now(), self.cargas()
        return [{k: p[k] for k in ("id", "nombre", "rol", "recibe", "atiende", "turno", "dias")} | {"ausente": p["ausente"] == ahora.strftime("%Y-%m-%d")}
                | situacion(p, ahora) | cargas.get(p["id"], {"abiertos": 0, "en_proceso": 0, "urgentes": 0}) for p in self.personas()]

    def configurar(self, uid: int, tipos: list[str], **c):
        cambios = {}
        if c.get("atiende") is not None:
            malos = [t for t in c["atiende"] if t not in tipos and t != REVISAR]
            if malos:
                raise ErrorEquipo(f"«{malos[0]}» no está en la lista de tipos.")
            cambios["atiende"] = json.dumps(list(dict.fromkeys(c["atiende"])), ensure_ascii=False)
        if c.get("turno") is not None:
            cambios["turno"] = leer_turno(c["turno"])
        if c.get("dias") is not None:
            cambios["dias"] = "".join(d for d in DIAS if d in c["dias"].upper())
        if c.get("recibe") is not None:
            cambios["recibe"] = int(c["recibe"])
        if c.get("ausente") is not None:
            cambios["ausente"] = datetime.now().strftime("%Y-%m-%d") if c["ausente"] else ""
            if not c["ausente"]:
                cambios["visto"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if cambios:
            self.db._q(f"UPDATE usuarios SET {', '.join(k + '=?' for k in cambios)} WHERE id=?", [*cambios.values(), uid])

    def visto(self, u: dict):
        """Alguien usó el sistema: cuenta como señal de que vino. Se guarda cuando mucho cada 5 minutos."""
        ahora = datetime.now()
        if (u.get("visto") or "") < (ahora - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S"):
            self.db._q("UPDATE usuarios SET visto=? WHERE id=?", (ahora.strftime("%Y-%m-%d %H:%M:%S"), u["id"]), avisar=False)

    def elegir(self, tipo: str, bandeja: str, urgente: bool, revision: bool, bandeja_de: dict[str, str], excluir=(), personas=None, cargas=None) -> tuple[int | None, str]:
        """(id de la persona, por qué) o (None, por qué no)."""
        ahora = datetime.now()
        ps = [p for p in (personas or self.personas()) if p["recibe"] and p["id"] not in excluir]
        cargas = self.cargas() if cargas is None else cargas
        if not ps:
            return None, "No hay cuentas que reciban reportes."
        busca = REVISAR if revision else tipo
        if revision and not any(busca in p["atiende"] for p in ps):
            busca = tipo                                   # nadie revisa dudas: que lo vea quien atendería ese tipo
        mejor = None
        for p in ps:
            s = situacion(p, ahora)
            if s["estado"] == "ausente" or s["espera"] is None:
                continue
            if busca in p["atiende"]:
                nivel = 0
            elif not p["atiende"] or tipo in p["atiende"]:           # quien revisa las dudas no está: que lo vea quien lo atendería
                nivel = 1
            elif bandeja in {bandeja_de.get(t) for t in p["atiende"]} - {None}:
                nivel = 2
            else:
                continue
            n = cargas.get(p["id"], {}).get("abiertos", 0)
            costo = s["espera"] + n * MIN_POR_PENDIENTE + RECARGO[urgente][nivel]
            if mejor is None or (costo, n, p["id"]) < mejor[0]:
                mejor = ((costo, n, p["id"]), p, s, nivel, n)
        if not mejor:
            return None, f"Nadie disponible atiende {'las dudas' if busca == REVISAR else '«' + tipo + '»'}."
        _, p, s, nivel, n = mejor
        porque = "Revisa las dudas de la IA" if busca == REVISAR and not nivel else f"Atiende «{tipo}»" if tipo in p["atiende"] else "Atiende de todo" if not p["atiende"] else "Es del área más cercana"
        if s["estado"] == "turno":
            porque += " y está libre" if not n else f" y tiene {n} {'pendiente' if n == 1 else 'pendientes'}"
        else:
            porque += " (aún no entra hoy)" if s["estado"] == "sin_senales" else f"; entra {s['entra'] if ' ' in s['entra'] else 'a las ' + s['entra']}"
        return p["id"], porque + "."

"""Cálculos exactos sobre los reportes: tiempos de atención, vencimientos, periodos y el
resumen escrito. Todo es aritmética sobre los datos (nada se adivina), para que los números
del Excel siempre cuadren.
"""
from collections import Counter
from datetime import datetime, timedelta

from .automata import SIN_CAMBIO
from .catalogos import NOMBRE_BUCKET, TIEMPO_OBJETIVO_MIN

FMT = "%Y-%m-%d %H:%M:%S"
CERRADOS = ("Atendido", "Cancelado")


def _dt(s):
    try:
        return datetime.strptime(s, FMT)
    except (TypeError, ValueError):
        return None


def minutos_a_texto(m) -> str:
    if m is None:
        return ""
    m = int(round(m))
    if m < 60:
        return f"{m} min"
    h, mm = divmod(m, 60)
    if h < 24:
        return f"{h} h {mm} min" if mm else f"{h} h"
    d, hh = divmod(h, 24)
    return f"{d} d {hh} h" if hh else f"{d} d"


# ---------- periodos ----------
PERIODOS = {"hoy": "de hoy", "ayer": "de ayer", "semana": "de los últimos 7 días",
            "mes": "de los últimos 30 días", "todo": "de todo el registro"}


def rango_periodo(periodo: str, ahora: datetime | None = None):
    """Devuelve (desde, hasta) como texto comparable con la columna fecha, o (None, None)."""
    ahora = ahora or datetime.now()
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    if periodo == "hoy":
        d, h = hoy, hoy + timedelta(days=1)
    elif periodo == "ayer":
        d, h = hoy - timedelta(days=1), hoy
    elif periodo == "semana":
        d, h = hoy - timedelta(days=6), hoy + timedelta(days=1)
    elif periodo == "mes":
        d, h = hoy - timedelta(days=29), hoy + timedelta(days=1)
    else:
        return None, None
    return d.strftime(FMT), h.strftime(FMT)


def filtrar_periodo(filas, periodo="todo", desde=None, hasta=None):
    if periodo and periodo != "todo" and not (desde or hasta):
        desde, hasta = rango_periodo(periodo)
    return [f for f in filas if (not desde or f["fecha"] >= desde) and (not hasta or f["fecha"] < hasta)]


# ---------- tiempos ----------
def enriquecer(filas, historial, ahora: datetime | None = None):
    """Agrega a cada reporte: cuándo empezó y terminó su atención, cuánto tardó,
    su tiempo objetivo y si va o fue a tiempo."""
    ahora = ahora or datetime.now()
    por_rep = {}
    for h in historial:
        if h["evento"] not in SIN_CAMBIO:
            por_rep.setdefault(h["reporte_id"], []).append(h)
    out = []
    for f in filas:
        f = dict(f)
        hs = por_rep.get(f["id"], [])
        inicio = next((h["fecha"] for h in hs if h["destino"] == "En proceso"), "")
        fin = next((h["fecha"] for h in reversed(hs) if h["destino"] == "Atendido"), "") \
            if f["estado"] == "Atendido" else ""
        creado = _dt(f["fecha"])
        objetivo = TIEMPO_OBJETIVO_MIN.get(f.get("prioridad"), TIEMPO_OBJETIVO_MIN["Media"])
        f["inicio_atencion"] = inicio
        f["atendido_en"] = fin
        f["objetivo_min"] = objetivo
        f["min_para_iniciar"] = (_dt(inicio) - creado).total_seconds() / 60 if inicio and creado else None
        f["min_para_resolver"] = (_dt(fin) - creado).total_seconds() / 60 if fin and creado else None
        if f["estado"] == "Atendido" and f["min_para_resolver"] is not None:
            f["a_tiempo"] = "Sí" if f["min_para_resolver"] <= objetivo else "No"
            f["vencido"] = False
            f["espera_min"] = None
        elif f["estado"] in CERRADOS:
            f["a_tiempo"], f["vencido"], f["espera_min"] = "", False, None
        else:
            espera = (ahora - creado).total_seconds() / 60 if creado else 0
            f["espera_min"] = espera
            f["vencido"] = espera > objetivo
            f["a_tiempo"] = "Vencido" if f["vencido"] else "En tiempo"
        f["corregido"] = "Sí" if any(h["evento"] in ("corregir", "confirmar") for h in hs) else "No"
        out.append(f)
    return out


# ---------- indicadores ----------
def indicadores(filas) -> dict:
    abiertos = [f for f in filas if f["estado"] not in CERRADOS]
    atendidos = [f for f in filas if f["estado"] == "Atendido"]
    tiempos = [f["min_para_resolver"] for f in atendidos if f.get("min_para_resolver") is not None]
    a_tiempo = [f for f in atendidos if f.get("a_tiempo") == "Sí"]
    return {
        "total": len(filas), "abiertos": len(abiertos), "atendidos": len(atendidos),
        "cancelados": sum(f["estado"] == "Cancelado" for f in filas),
        "por_revisar": sum(f["estado"] == "Por revisar" for f in filas),
        "urgentes_abiertos": sum(f["bucket"] == "urgente" for f in abiertos),
        "vencidos": sum(bool(f.get("vencido")) for f in abiertos),
        "prom_resolver_min": sum(tiempos) / len(tiempos) if tiempos else None,
        "pct_a_tiempo": len(a_tiempo) / len(atendidos) if atendidos else None,
        "confianza_media": sum(f["confianza"] or 0 for f in filas) / len(filas) if filas else None,
    }


def resumen_texto(filas, periodo: str = "todo") -> list[str]:
    """Resumen en lenguaje sencillo, armado con los números exactos."""
    nombre = PERIODOS.get(periodo, "del periodo elegido")
    if not filas:
        return [f"No hay reportes {nombre}."]
    k = indicadores(filas)
    t = []
    t.append(f"Se registraron {k['total']} reportes {nombre}: {k['atendidos']} ya se atendieron, "
             f"{k['abiertos']} siguen abiertos" + (f" y {k['cancelados']} se cancelaron." if k["cancelados"] else "."))
    tipos = Counter(f["tipo"] for f in filas).most_common(2)
    if tipos:
        s = f"Lo más reportado fue «{tipos[0][0]}» ({tipos[0][1]})"
        if len(tipos) > 1:
            s += f", seguido de «{tipos[1][0]}» ({tipos[1][1]})"
        t.append(s + ".")
    areas = Counter(f["area"] for f in filas if f["area"] != "Sin especificar").most_common(1)
    if areas:
        t.append(f"El área con más reportes fue {areas[0][0]} ({areas[0][1]}).")
    de = f" {nombre}" if periodo in ("hoy", "ayer") else ""        # sin esto parecería que no queda ninguno, ni de días anteriores
    u = k["urgentes_abiertos"]
    t.append(f"{'Queda' if u == 1 else 'Quedan'} {u} {'reporte urgente' if u == 1 else 'reportes urgentes'}{de} sin terminar." if u
             else f"No quedan reportes urgentes{de} sin terminar.")
    if k["vencidos"]:
        t.append(f"{k['vencidos']} reportes abiertos ya pasaron su tiempo objetivo de atención.")
    if k["prom_resolver_min"] is not None:
        t.append(f"En promedio, un reporte se resolvió en {minutos_a_texto(k['prom_resolver_min'])}"
                 + (f", y el {round(k['pct_a_tiempo'] * 100)}% se atendió dentro de su tiempo objetivo."
                    if k["pct_a_tiempo"] is not None else "."))
    if k["por_revisar"]:
        t.append(f"{k['por_revisar']} reportes esperan que una persona confirme lo que entendió la IA.")
    bk = Counter(NOMBRE_BUCKET.get(f["bucket"], f["bucket"]) for f in filas if f["estado"] not in CERRADOS).most_common(1)
    if bk:
        t.append(f"La bandeja con más trabajo pendiente es «{bk[0][0]}» ({bk[0][1]}).")
    return t

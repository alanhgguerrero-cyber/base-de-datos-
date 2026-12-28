"""Convierte los resultados en respuestas: qué tan bien, qué tan rápido, dónde falla.

Compara lo que dice el sistema con la libreta de lo que de verdad pasó. Nada está escrito a mano: si se
arregla algo en el sistema y se repite la prueba, los números y el estado de cada hallazgo cambian solos.
"""
import json
from collections import Counter
from datetime import datetime, timedelta
from statistics import mean, median

from comun import SALIDA, pct

OBJETIVO = {"Alta": 60, "Media": 480, "Baja": 4320}
CAMPOS = ("tipo", "area", "persona", "prioridad")


def leer(ruta):
    p = SALIDA / ruta
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def f(s):
    return datetime.fromisoformat(s)


def minutos(a, b):
    return (f(b) - f(a)).total_seconds() / 60


def acierto(xs, campo="tipo"):
    return round(100 * sum(x["ia"][campo] == x["m"][campo] for x in xs) / len(xs)) if xs else None


def operacion(d):
    L = [x for x in d["libreta"] if x["m"]["n"] < 9000]                   # sin las filas del Excel: esas llegaron ya atrasadas
    reales = [x for x in L if x["m"]["tipo"] != "Otro"]
    una_vez = [x for x in reales if not x.get("reabierto")]               # los reabiertos no tienen un solo «tiempo de solución»
    F = {r["id"]: r for r in d["filas"]}
    cierre = {}
    for h in d["historial"]:
        if h["destino"] == "Atendido":
            cierre.setdefault(h["reporte_id"], h["fecha"])
    fin = [x for x in una_vez if x["fin"]]
    desfase = [minutos(x["fin"], cierre[x["id"]]) for x in fin if x["id"] in cierre]
    por_dia, por_hora = Counter(x["llego"][:10] for x in L), Counter(int(x["llego"][11:13]) for x in L)
    pico = max(sum(0 <= minutos(a["llego"], b["llego"]) < 60 for b in L) for a in L)
    prio = {}
    for p in OBJETIVO:
        g = [x for x in fin if x["m"]["prioridad"] == p]
        ini, tot = [minutos(x["llego"], x["inicio"]) for x in g], [minutos(x["llego"], x["fin"]) for x in g]
        prio[p] = {"n": len(g), "iniciar": round(median(ini)), "resolver": round(median(tot)), "resolver_p90": round(pct(tot, .9)), "objetivo": OBJETIVO[p],
                   "a_tiempo": round(100 * sum(t <= OBJETIVO[p] for t in tot) / len(tot))}
    tipos = {}
    for t in sorted({x["m"]["tipo"] for x in reales}):
        g = [x for x in fin if x["m"]["tipo"] == t]
        tipos[t] = {"n": sum(x["m"]["tipo"] == t for x in reales), "ia": acierto([x for x in reales if x["m"]["tipo"] == t]),
                    "resolver": round(median(minutos(x["llego"], x["fin"]) for x in g)) if g else None}
    fuera = lambda x: f(x["llego"]).weekday() == 6 or not 7 <= f(x["llego"]).hour < 21                     # noqa: E731
    urg = [x for x in reales if x["m"]["prioridad"] == "Alta"]
    vio = lambda x: x["ia"]["prioridad"] == "Alta" or x["ia"]["tipo"] == "Seguridad"                         # noqa: E731
    resol = lambda g: round(median(minutos(x["llego"], x["inicio"]) for x in g if x["inicio"])) if g else None  # noqa: E731
    lat = {k: {"n": len(v), "mediana": pct(v, .5), "p95": pct(v, .95), "max": pct(v, 1)} for k, v in d["lat"].items()}
    dichos = [x for x in reales if x["m"]["dicho"]]
    faltan = {k: por_dia[k] - v for k, v in d["informes"].items()}
    despues = Counter(x["llego"][:10] for x in L if int(x["llego"][11:13]) >= 20)
    et = {"revisar": [minutos(x["llego"], x["revisado"]) for x in L if x.get("revisado")]}
    reenviados = [p for p in d["perdidos"] if p["reenviado"]]
    return {
        "enviados": d["enviados"], "reportes": len(d["filas"]), "reales": len(reales), "frases": len({x["m"]["frase"] for x in reales}), "horas_pico": pico, "por_dia": dict(sorted(por_dia.items())),
        "por_hora": [por_hora[h] for h in range(24)], "fuera_de_horario": round(100 * sum(map(fuera, L)) / len(L)),
        "resueltos": sum(x["fin"] is not None for x in reales), "abiertos": sum(F[x["id"]]["estado"] not in ("Atendido", "Cancelado") for x in reales),
        "ia": {k: acierto(reales, k) for k in CAMPOS}, "persona_dicha": acierto(dichos, "persona"),
        "revisar_pct": round(100 * sum(x["ia"]["revisar"] for x in L) / len(L)), "revisar_min": {"mediana": round(median(et["revisar"])), "p90": round(pct(et["revisar"], .9))},
        "correcciones_por_reporte": round(d["x"].get("datos_corregidos", 0) / max(1, d["x"].get("revisiones", 1)), 1), "prioridad": prio, "tipos": tipos,
        "urgentes": {"total": len(urg), "vistos": sum(map(vio, urg)), "ini_vistos": resol([x for x in urg if vio(x)]), "ini_no_vistos": resol([x for x in urg if not vio(x)])},
        "mal_al_final": {k: sum(F[x["id"]][k] != x["m"][k] for x in reales) for k in CAMPOS},
        "x": d["x"], "perdidos": {"total": len(d["perdidos"]), "para_siempre": len(d["perdidos"]) - len(reenviados), "urgentes": sum(p["prioridad"] == "Alta" for p in d["perdidos"])},
        "repetidos": {"creados": sum(x["repetido"] for x in L), "atendidos": sum(x["repetido"] and F[x["id"]]["estado"] == "Atendido" for x in L)},
        "lat": lat, "peticiones": sum(d["codigos"].values()), "errores_500": sum(v for k, v in d["codigos"].items() if int(k) >= 500),
        "arranque_s": max(d["arranques"]), "memoria_mb": d["memoria_mb"], "excel": d["excel"], "informe_faltan": sum(faltan.values()), "informe_dias": sum(v > 0 for v in faltan.values()),
        "despues_de_las_20": sum(despues.values()), "cierre_tarde": {"n": sum(x > 2 for x in desfase), "de": len(desfase), "media": round(mean([x for x in desfase if x > 2] or [0]))},
        "respaldos": len(d["respaldos"]), "sistema_dice": {"prom_resolver_min": d["kpi"]["prom_resolver_min"], "pct_a_tiempo": round(100 * d["kpi"]["pct_a_tiempo"])},
        "real_a_tiempo": round(100 * sum(minutos(x["llego"], x["fin"]) <= OBJETIVO[x["m"]["prioridad"]] for x in fin) / len(fin)), "guarda_solucion": bool({"solucion", "nota", "notas"} & set(d["filas"][0])), "cuadra": len(d["filas"]) == len(d["libreta"]),
    }


def aprendizaje(a, b):
    """Los mismos mensajes con y sin aprendizaje. Se separan las frases que ya habían aparecido antes de las nuevas."""
    corte = str(f(a["inicio"]) + timedelta(days=7))
    out = {}
    for nombre, d in (("con", a), ("sin", b)):
        L = sorted((x for x in d["libreta"] if x["m"]["tipo"] != "Otro" and x["m"]["n"] < 9000 and not x["repetido"]), key=lambda x: x["llego"])
        vistas = {x["m"]["frase"] for x in L if x["llego"] < corte}
        s2 = [x for x in L if x["llego"] >= corte]
        nuevas = [x for x in s2 if x["m"]["frase"] not in vistas]
        out[nombre] = {"semana1": acierto([x for x in L if x["llego"] < corte]), "semana2": acierto(s2), "ya_vistas": acierto([x for x in s2 if x["m"]["frase"] in vistas]),
                       "nuevas": acierto(nuevas), "n_nuevas": len(nuevas), "n_semana2": len(s2), "revisar2": round(100 * sum(x["ia"]["revisar"] for x in s2) / len(s2))}
    for nombre, d in (("con", a), ("sin", b)):
        L = [x for x in d["libreta"] if x["m"]["tipo"] != "Otro" and x["m"]["n"] < 9000]
        calla = [x for x in L if not x["m"]["dicho"]]
        out[nombre].update(area=acierto(L, "area"), persona_dicha=acierto([x for x in L if x["m"]["dicho"]], "persona"), calla=len(calla),
                           inventa=sum(x["ia"]["persona"] != "Sin especificar" for x in calla), revisiones=d["x"]["revisiones"], correcciones=d["x"]["datos_corregidos"])
    ev = [e for e in a["bitacora_piloto"] if e["tipo"] == "aprendizaje"]
    pesados = [s for s in a["piloto_s"] if s > 5]
    out["intentos"], out["aceptados"] = len(ev), sum("aprendió" in e["texto"] for e in ev)
    out["segundos"] = round(median(pesados)) if pesados else 0
    return out


def justo():
    """Suma las dos mitades del examen con frases nunca vistas."""
    out = {}
    for origen in ("limpias", "del_equipo"):
        p = [leer(f"justo_{origen}_{m}.json") for m in (0, 1)]
        if all(p):
            n, u = sum(x["n"] for x in p), sum(x["n_urgentes"] for x in p)
            out[origen] = {"n": n, "aprendio_de": round(mean(x["aprendio_de"] for x in p)),
                           **{k: {c: round(100 * sum(x[k][c] for x in p) / (u if c == "urgentes" else n)) for c in (*CAMPOS, "urgentes")} for k in ("antes", "despues")}}
    return out


def todo():
    a, b, r, m = leer("operacion/operacion.json"), leer("sin_aprender/operacion.json"), leer("resistencia.json"), leer("mejoras.json")
    base = b or a                                                          # tal como viene de fábrica: es lo que verías los primeros días
    o = operacion(base)
    return {"o": o, "ap": aprendizaje(a, b) if a and b else None, "r": r, "m": m, "ju": justo(), "nav": leer("navegador.json"), "fabrica": m.get("fabrica", {}), "inicio": base["inicio"], "bitacora": base["bitacora"],
            "x": base["x"]}


if __name__ == "__main__":
    t = todo()
    (SALIDA / "analisis.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({**t["o"], "por_dia": None, "ap": t["ap"]}, ensure_ascii=False)[:6000])

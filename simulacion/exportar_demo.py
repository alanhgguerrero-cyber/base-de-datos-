"""Lleva las dos semanas simuladas a la demostración pública (pagina/prueba.json).

Los textos se arman de nuevo desde la frase original con lugares y personas inventados; el mensaje guardado
no se copia, porque puede traer un nombre real mal escrito que ningún filtro reconocería.
Después hay que correr:  python pagina/construir.py
"""
import json
import re
import sys

from comun import AQUI, SALIDA

sys.path[:0] = [str(AQUI.parent / "app"), str(AQUI.parent / "pagina")]
import construir  # noqa: E402
import operacion  # noqa: E402
from sistema import catalogos  # noqa: E402

AREA, PERSONA = dict(zip(catalogos.AREAS, construir.AREAS)), dict(zip(catalogos.PERSONAS, construir.PERSONAS))
EQUIPO = {"Coordinación": "Coordinación", "Recep1": "Recepción (mañana)", "Recep2": "Recepción (tarde)", "Logis1": "Logística 1", "Logis2": "Logística 2", "Mant1": "Mantenimiento 1",
          "Mant2": "Mantenimiento 2", "Limp1": "Limpieza 1", "Limp2": "Limpieza 2", "Event1": "Eventos", "Guardia": "Guardia", "Coordinación (desde Excel)": "Coordinación (desde Excel)", "sistema": "sistema", "IA": "IA", "automático": "automático", "": ""}
NOMBRES = re.compile(r"\b(" + "|".join(k for k in EQUIPO if k[-1:].isdigit()) + r")\b")


def publico(nota):
    """Las cuentas de la prueba, con el nombre que se ve en la demostración."""
    return NOMBRES.sub(lambda m: EQUIPO[m[0]], nota or "")


def main():
    d = json.loads((SALIDA / "falta1/operacion.json").read_text(encoding="utf-8"))          # con una falta diaria: así se ve cómo se reacomoda el trabajo
    lib = {x["id"]: x["m"] for x in d["libreta"]}
    filas = []
    for r in d["filas"]:
        m = lib[r["id"]]
        area, persona = AREA.get(m["area"], m["area"]), PERSONA.get(m["persona"], m["persona"])
        otra = next(a for a in construir.AREAS if a != area)
        t = re.sub(r"\{A\}", area if area != "Sin especificar" else "aquí", m["frase"])
        t = re.sub(r"\{B\}", otra, t)
        t = re.sub(r"\{\w*\}", "", t)
        if m["dicho"]:
            t = f"Soy {persona}, {t}"
        radio = r["canal"] in ("Radio", "Llamada", "En persona")
        filas.append({**{k: r[k] for k in ("id", "fecha", "tabla_id", "canal", "tipo", "prioridad", "bucket", "confianza", "estado")}, "mensaje": t, "revisar": bool(r["revisar"]),
                      "remitente": persona if radio else f"{persona.lower()}@ejemplo.mx" if r["canal"] != "WhatsApp" else f"+52 55 5555 01{sum(map(ord, persona)) % 90 + 10}",
                      "area": AREA.get(r["area"], r["area"]), "persona": PERSONA.get(r["persona"], r["persona"]), "actualizado": r.get("actualizado") or r["fecha"],
                      "asignado_id": r["asignado_id"], "asignado_por": EQUIPO.get(r["asignado_por"]) if r["asignado_por"] else None, "asignado_motivo": publico(r["asignado_motivo"]), "solucion": r["solucion"] or ""})
    hist = [[h["reporte_id"], h["fecha"], h["origen"], h["destino"], h["evento"], EQUIPO[h["usuario"]], *([publico(h["nota"])] if h.get("nota") else [])] for h in d["historial"]]
    hojas = [{**h, "nombre": "Hoja de " + EQUIPO[h["nombre"][8:]] if h["nombre"].startswith("Hoja de ") else h["nombre"], "creada_por": EQUIPO.get(h["creada_por"], "")} for h in d["tablas"]]
    import mensajes
    usuarios = []
    for (u, (_, tipos, sem, _)), nombre in zip(operacion.EQUIPO.items(), list(EQUIPO.values())):
        usuarios.append([d["uid"][u], nombre, [*tipos, *(["Revisar dudas"] if u in operacion.REVISAN else [])], "" if sem == (0, 24) else f"{sem[0]}-{sem[1]}"])
    out = {"ultimo_dia": d["fin"][:10], "filas": filas, "hist": hist, "hojas": hojas, "usuarios": usuarios,
           "extra": [["area", a] for a in mensajes.AREAS_NUEVAS] + [["persona", p] for p in mensajes.PERSONAS_NUEVAS]}
    texto = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    if malo := construir.PRIVADOS.search(texto):
        sys.exit(f"DETENIDO: aparece «{malo.group(0)}».")
    (AQUI.parent / "pagina" / "prueba.json").write_text(texto, encoding="utf-8")
    print(len(filas), "reportes,", len(texto) // 1024, "KB")


if __name__ == "__main__":
    main()

"""Examen justo del aprendizaje: aprende de unas frases y se examina con otras que nunca vio.

En operacion.py las mismas frases vuelven a aparecer la segunda semana, así que allí la red puede memorizar.
Aquí se separan las frases en dos mitades; se aprende con una y se examina con la otra, y luego al revés.
«limpias»: aprende la respuesta correcta completa. «del_equipo»: aprende lo que de verdad guardó el sistema.
"""
import json
import os
import random
import sys
import time

from comun import AQUI, SALIDA

os.environ.setdefault("APP_MODELO", str(SALIDA / "no_existe.joblib"))
sys.path.insert(0, str(AQUI.parent / "app"))
from sistema import modelo, sintetico  # noqa: E402

CAMPOS = ("tipo", "area", "persona", "prioridad")


def examinar(origen, mitad):
    d = json.loads((SALIDA / "sin_aprender/operacion.json").read_text(encoding="utf-8"))
    L = [x for x in d["libreta"] if x["m"]["tipo"] != "Otro" and not x["repetido"]]
    frases = sorted({x["m"]["frase"] for x in L})
    random.Random(4).shuffle(frases)
    para_aprender = set(frases[mitad::2])
    if origen == "limpias":
        ej = [{"texto": x["m"]["texto"], **{k: x["m"][k] for k in CAMPOS}} for x in L if x["m"]["frase"] in para_aprender]
        for c in ej:                                   # si el mensaje no dice quién es, la red debe aprender eso y no un nombre
            c["persona"] = c["persona"] if any(x["m"]["dicho"] for x in L if x["m"]["texto"] == c["texto"]) else "Sin especificar"
    else:
        textos = {x["m"]["texto"] for x in L if x["m"]["frase"] in para_aprender}
        ej = [{k: c[k] for k in ("texto", *CAMPOS)} for c in d["correcciones"] if c["texto"] in textos]
    prueba = [x for x in L if x["m"]["frase"] not in para_aprender]
    t0, red = time.time(), modelo.Clasificador()
    red.entrenar(sintetico.generar(8000), ej)
    fabrica = modelo.obtener()
    res = {"origen": origen, "mitad": mitad, "aprendio_de": len(ej), "n": len(prueba), "segundos": round(time.time() - t0)}
    for nombre, r in (("antes", fabrica), ("despues", red)):
        P = [r.predecir(x["m"]["texto"]) for x in prueba]
        res[nombre] = {k: sum(p[k]["valor"] == (x["m"][k] if k != "persona" or x["m"]["dicho"] else "Sin especificar") for x, p in zip(prueba, P)) for k in CAMPOS}
        res[nombre]["urgentes"] = sum(p["prioridad"]["valor"] == "Alta" or p["tipo"]["valor"] == "Seguridad" for x, p in zip(prueba, P) if x["m"]["prioridad"] == "Alta")
    res["n_urgentes"] = sum(x["m"]["prioridad"] == "Alta" for x in prueba)
    return res


if __name__ == "__main__":
    r = examinar(sys.argv[1], int(sys.argv[2]))
    (SALIDA / f"justo_{sys.argv[1]}_{sys.argv[2]}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False))

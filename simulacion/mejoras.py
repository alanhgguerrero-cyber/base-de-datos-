"""¿Qué pasaría si…? Prueba cambios sobre los mismos mensajes, sin tocar el sistema.

Usa la red que viene con el programa y las respuestas correctas de la libreta de operacion.py.
"""
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

from comun import AQUI, SALIDA

os.environ.setdefault("APP_MODELO", str(SALIDA / "no_existe.joblib"))        # siempre la red de fábrica
sys.path.insert(0, str(AQUI.parent / "app"))
from sistema import modelo  # noqa: E402

SE = "Sin especificar"
# palabras de emergencia generales (no se tomaron de los mensajes de la prueba)
EMERGENCIA = re.compile(r"\b(fuego|incendio|humo|quema\w*|gas|sangr\w+|heridos?|heridas?|lastim\w+|accidente|desmay\w+|desvanec\w+|inconsciente|no responde|"
                        r"no respira|convuls\w+|ambulancia|paramedic\w+|golpes|pelea\w*|arma|pistola|navaja|asalt\w+|rob(?:o|aron|ando)|amenaz\w+|"
                        r"urge\w*|urgente|emergencia|atrapad\w+|chispa\w*|corto circuito|inund\w+|auxilio|peligro\w*)\b")


def plano(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def calcular(libreta):
    L = sorted((x for x in libreta if x["m"]["n"] < 9000 and not x["repetido"]), key=lambda x: x["llego"])
    red = modelo.obtener()
    P = [red.predecir(x["m"]["texto"]) for x in L]
    n = len(L)
    out = {"n": n, "fabrica": {k: v for k, v in red.metricas["prueba_externa"].items() if k != "fallos"}}
    campos = ("tipo", "area", "persona", "prioridad")

    def politica(umbral=.6, pedir_persona=True, recordar=False, solo=campos):
        conocidos, revisar, escapan, persona_ok = {}, 0, 0, 0
        for x, p in zip(L, P):
            m, v = x["m"], {k: p[k]["valor"] for k in campos}
            quien = (m["canal"] in ("WhatsApp", "Correo", "Formulario")) and m["persona"]
            seguro = {k: p[k]["confianza"] >= umbral for k in campos}
            if recordar and v["persona"] == SE and quien in conocidos:
                v["persona"], seguro["persona"] = quien, True
            if quien:
                conocidos[quien] = 1                       # alguien ya confirmó una vez de quién es ese número o correo
            duda = any(not seguro[k] for k in solo if pedir_persona or k != "persona") or v["tipo"] == "Otro" or v["area"] == SE \
                or (pedir_persona and v["persona"] == SE)
            revisar += duda
            escapan += not duda and (v["tipo"] != m["tipo"] or v["area"] != m["area"])
            persona_ok += v["persona"] == m["persona"]
        return {"revisar": revisar, "pct_revisar": round(100 * revisar / n, 1), "errores_que_pasan": escapan, "persona_ok_pct": round(100 * persona_ok / n, 1)}

    out["hoy"] = politica()
    out["recordar_remitente"] = politica(recordar=True)
    out["persona_opcional"] = politica(pedir_persona=False)
    out["ambos"] = politica(pedir_persona=False, recordar=True)
    out["umbrales"] = {str(u): politica(umbral=u, pedir_persona=False) for u in (.3, .4, .5, .6, .7, .8)}
    altas = [(x, p) for x, p in zip(L, P) if x["m"]["prioridad"] == "Alta"]
    resto = [(x, p) for x, p in zip(L, P) if x["m"]["prioridad"] != "Alta"]
    ia = lambda p: p["prioridad"]["valor"] == "Alta" or p["tipo"]["valor"] == "Seguridad"      # noqa: E731 — así decide hoy «Urgente»
    regla = lambda x: bool(EMERGENCIA.search(plano(x["m"]["texto"])))                          # noqa: E731
    out["urgentes"] = {"total": len(altas), "ia": sum(ia(p) for _, p in altas), "ia_mas_regla": sum(ia(p) or regla(x) for x, p in altas),
                       "falsas_ia": sum(ia(p) for _, p in resto), "falsas_ia_mas_regla": sum(ia(p) or regla(x) for x, p in resto), "no_urgentes": len(resto),
                       "ejemplos_perdidos": list(dict.fromkeys(x["m"]["frase"] for x, p in altas if not ia(p)))[:12]}
    return out


if __name__ == "__main__":
    f = next(p for p in (SALIDA / "sin_aprender/operacion.json", SALIDA / "operacion/operacion.json") if p.exists())
    r = calcular(json.loads(Path(f).read_text(encoding="utf-8"))["libreta"])
    (SALIDA / "mejoras.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False, indent=0))

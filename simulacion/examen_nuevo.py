"""Examen con frases que no se usaron para entrenar ni para elegir las palabras (frases_nuevas.json).

Las primeras que hubo pasaron a app/datos/frases.json, para enseñar. De estas, ninguna se usó: app/tests/test_tema.py lo vigila. Compara la red de antes con la de ahora:
    python examen_nuevo.py [red_anterior.joblib]
Si algún día se usan para ajustar el sistema, dejan de servir como examen: hay que escribir otras.
"""
import json
import os
import random
import sys
import tempfile
from pathlib import Path

from comun import AQUI, SALIDA

os.environ.setdefault("APP_MODELO", str(SALIDA / "no_existe.joblib"))
sys.path.insert(0, str(AQUI.parent / "app"))
import mensajes as M  # noqa: E402
from sistema import db, modelo, servicio  # noqa: E402


def preparar(veces=6):
    """Cada frase, con lugares, nombres y vicios de escritura distintos."""
    r, out = random.Random(41), []
    for f in json.loads((AQUI / "frases_nuevas.json").read_text(encoding="utf-8")):
        for _ in range(veces):
            fab = M.AREAS[:-1]
            area = r.choice(fab) if "{A}" in f["frase"] else M.SE
            t = f["frase"].replace("{A}", M._lugar(area, r) if area != M.SE else "").replace("{B}", M._lugar(r.choice([a for a in fab if a != area]), r))
            for a, b in ((" de el ", " del "), (" a el ", " al ")):
                t = t.replace(a, b)
            persona = r.choice(M.PERSONAS[:-1]) if r.random() < .6 else M.SE
            t = M._ruido(t, r)
            if persona != M.SE:
                t = r.choice(["{n} por aquí, {t}", "{t}. Atentamente {n}", "{n} avisa: {t}", "{t} (soy {n})"]).format(n=r.choice(M.FORMAS_PERSONA[persona]), t=t)
            out.append({"texto": t, **{k: f[k] for k in ("tipo", "prioridad", "frase")}, "area": area, "persona": persona})
    return out


def medir(red, xs):
    """El sistema como trabaja de verdad: la red, más las palabras de urgencia y los lugares escritos."""
    svc = servicio.Servicio(db.DB(Path(tempfile.mkdtemp()) / "examen.db"), red)
    C = [svc.clasificar(x["texto"]) for x in xs]
    P, dudosos = [c["detalle"] for c in C], [c["revisar"] for c in C]
    pri = [p["prioridad"]["valor"] for p in P]
    utiles = [i for i, x in enumerate(xs) if x["tipo"] != "Otro"]
    alta = [i for i, x in enumerate(xs) if x["prioridad"] == "Alta"]
    ve = lambda i: pri[i] == "Alta" or P[i]["tipo"]["valor"] == "Seguridad"            # noqa: E731
    pct = lambda n, d: round(100 * n / max(1, d))                                     # noqa: E731
    return {"n": len(utiles), "urgentes_en_revision": pct(sum(dudosos[i] and not ve(i) for i in alta), len(alta)), **{k: pct(sum(P[i][k]["valor"] == xs[i][k] for i in utiles), len(utiles)) for k in ("tipo", "area", "persona")},
            "seguro_y_mal": pct(sum(P[i]["area"]["confianza"] >= .6 and P[i]["tipo"]["confianza"] >= .6 and (P[i]["tipo"]["valor"], P[i]["area"]["valor"]) != (xs[i]["tipo"], xs[i]["area"]) for i in utiles), len(utiles)),
            "urgentes": pct(sum(map(ve, alta)), len(alta)), "falsas": pct(sum(ve(i) for i in range(len(xs)) if xs[i]["prioridad"] != "Alta"), len(xs) - len(alta)),
            "por_tipo": {t: pct(sum(P[i]["tipo"]["valor"] == t for i in utiles if xs[i]["tipo"] == t), sum(xs[i]["tipo"] == t for i in utiles)) for t in dict.fromkeys(xs[i]["tipo"] for i in utiles)}}


if __name__ == "__main__":
    xs = preparar()
    out = {"frases": len({x["frase"] for x in xs}), "mensajes": len(xs), "ahora": medir(modelo.obtener(), xs)}
    if len(sys.argv) > 1:
        out["antes"] = medir(modelo.Clasificador.cargar(Path(sys.argv[1])), xs)
    SALIDA.mkdir(exist_ok=True)
    (SALIDA / "examen_nuevo.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))

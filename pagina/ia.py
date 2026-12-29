"""Versión pequeña de la IA para la demostración: cabe en el navegador y no necesita servidor.

Aprende de las mismas frases que el sistema completo (app/sistema/tema.py), pero es solo una regresión logística sobre
palabras y conceptos: sin la red neuronal ni los trozos de palabra que perdonan errores de dedo.
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from sistema import catalogos, sintetico, tema  # noqa: E402

CUANTAS = 12000            # pistas que se conservan, las de más peso


def bolsa(t: str) -> list[str]:
    """Todo lo que cuenta de un mensaje ya reducido a su esencia. servidor.js hace exactamente lo mismo."""
    ps, cs = t.split(), tema.conceptos(t).split()
    return ps + [f"{a} {b}" for a, b in zip(ps, ps[1:])] + ["~" + c for c in cs] + [f"~{a} {b}" for a, b in zip(cs, cs[1:])] + ["&" + p for p in tema.parejas(t).split()]


def entrenar(ejemplos: list[dict]) -> dict:
    ts = [tema.esencia(e["texto"]) for e in ejemplos]
    v = TfidfVectorizer(analyzer=bolsa, min_df=3, binary=True)
    X = v.fit_transform(ts)
    y = {c: np.array([e[c] for e in ejemplos]) for c in ("tipo", "prioridad")}
    opciones = {"tipo": catalogos.TIPOS, "prioridad": catalogos.PRIORIDADES}
    fuerza = np.abs(LogisticRegression(C=8, max_iter=300).fit(X, y["tipo"]).coef_).max(0)
    quedan = np.sort(np.argsort(-fuerza)[:CUANTAS])
    X = sp.csr_matrix(X[:, quedan])
    nombres = v.get_feature_names_out()[quedan]
    out = {"pistas": {n: [round(float(i), 2)] for n, i in zip(nombres, v.idf_[quedan])}, "base": {}, "alta_desde": tema.ALTA_DESDE}
    X = X.multiply(1 / np.maximum(1e-9, np.sqrt(X.multiply(X).sum(1)))).tocsr()
    for c, ops in opciones.items():
        m = LogisticRegression(C=8, max_iter=300).fit(X, y[c])
        orden = [list(m.classes_).index(o) for o in ops]
        out["base"][c] = [round(float(m.intercept_[i]), 2) for i in orden]
        for n, w in zip(nombres, m.coef_[orden].T):
            out["pistas"][n] += [round(float(x), 1) for x in w]
    return out


def predecir(ia: dict, texto: str) -> dict:
    """Lo mismo que hace servidor.js, para poder comprobar que coinciden."""
    fs = [ia["pistas"][b] for b in dict.fromkeys(bolsa(tema.esencia(texto))) if b in ia["pistas"]]
    n = sum(f[0] ** 2 for f in fs) ** .5 or 1
    out, i = {}, 1
    for c, ops in (("tipo", catalogos.TIPOS), ("prioridad", catalogos.PRIORIDADES)):
        z = np.array([b + sum(f[0] / n * f[i + k] for f in fs) for k, b in enumerate(ia["base"][c])])
        p = np.exp(tema.CAUTELA * (z - z.max()) if c == "tipo" else z - z.max())
        out[c], i = p / p.sum(), i + len(ops)
    return out


def exportar(privados) -> str:
    """privados: expresión con los nombres del lugar de trabajo; ninguna palabra que los traiga sale a la página pública."""
    warnings.filterwarnings("ignore", module="sklearn")
    ia = entrenar(sintetico.frases_para_tema())
    grupos = json.loads(tema.RUTA.read_text(encoding="utf-8"))["conceptos"]
    ia["pistas"] = {k: v for k, v in ia["pistas"].items() if not privados.search(k)}
    grupos = {c: " ".join(p for p in ps.split() if not privados.search(p)) for c, ps in grupos.items()}
    return "window.DEMO_IA = " + json.dumps({**ia, "conceptos": grupos, "enlaces": sorted(tema.ENLACES), "firma": tema._FIRMA.pattern, "saludo": tema._SALUDO.pattern, "cautela": tema.CAUTELA}, ensure_ascii=False, separators=(",", ":")) + ";\n"

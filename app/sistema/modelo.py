"""Red neuronal que clasifica cada mensaje.

El tipo y la prioridad los decide tema.py, que mira solo de qué trata el mensaje. El área y la persona, una red por campo:

    texto ──► normalizar (minúsculas, sin acentos)
          ──► TF-IDF de n-gramas de caracteres (2-5)   ← tolera errores de dedo y abreviaturas
              + TF-IDF de palabras (1-2)                ← captura frases como "no hay agua"
          ──► perceptrón multicapa (MLP): capa oculta de 64 neuronas ReLU
          ──► softmax: probabilidad de cada clase del catálogo

La probabilidad más alta es la "confianza". Si alguna de las cuatro queda por debajo de
UMBRAL_CONFIANZA, el reporte se marca para revisión humana.

Las correcciones que hace el equipo en la tabla se guardan y se suman al
entrenamiento la próxima vez que se reentrena (aprende de sus errores).

Uso:  python -m sistema.modelo        → entrena, evalúa y guarda datos/modelo.joblib
"""
import json
import os
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import FeatureUnion

from . import palabras, sintetico, tema
from .catalogos import CAMPOS_IA, UMBRAL_CONFIANZA

RAIZ = Path(__file__).resolve().parent.parent
RUTA_BASE = RAIZ / "datos" / "modelo.joblib"                    # el que viene con el programa
RUTA_MODELO = Path(os.getenv("APP_MODELO", RUTA_BASE))          # el reentrenado (en la nube: disco persistente)
RUTA_EJEMPLOS = RAIZ / "datos" / "ejemplos_manuales.json"   # 20 mensajes escritos a mano (prueba externa)
RUTA_EXAMEN = RAIZ / "datos" / "examen.json"     # mensajes variados con su respuesta: decide si una red nueva es mejor
PESO_CORRECCION = 4                              # cada corrección humana cuenta hasta como 4 ejemplos (ver _pesar)
PESO_PISTA = 1.6                                 # cuánto empuja cada palabra propia de un tipo (ver palabras.py)
VOCABULARIO = 4                                  # súbelo al cambiar sintetico.py: las redes guardadas antes se vuelven a entrenar


def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFD", str(t).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def _vectorizador():
    return FeatureUnion([
        ("car", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2,
                                max_features=12000, sublinear_tf=True)),
        ("pal", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2,
                                max_features=4000, sublinear_tf=True)),
    ])


def _red():
    return MLPClassifier(hidden_layer_sizes=(64,), activation="relu", alpha=1e-4,
                         batch_size=128, learning_rate_init=2e-3, max_iter=40,
                         early_stopping=True, n_iter_no_change=4, random_state=7)


def _pesar(correcciones: list[dict]) -> list[dict]:
    """Repite cada corrección para que cuente, pero sin que un tipo pese de más: si el equipo corrigió 40 de Mantenimiento
    y 4 de Limpieza, la red no debe creer que casi todo es Mantenimiento."""
    n = Counter(c["tipo"] for c in correcciones)
    medio = sorted(n.values())[len(n) // 2] if n else 0
    return [c for c in correcciones for _ in range(max(1, round(PESO_CORRECCION * min(1, medio / n[c["tipo"]]))))]


def _aligerar(red):
    """Deja solo lo que hace falta para predecir: al entrenar, la red guarda varias copias de sus pesos."""
    red.coefs_ = [w.astype(np.float32) for w in red.coefs_]          # la mitad de tamaño, misma exactitud
    red.intercepts_ = [b.astype(np.float32) for b in red.intercepts_]
    for estado in ("_optimizer", "_best_coefs", "_best_intercepts"):
        if hasattr(red, estado):
            delattr(red, estado)


class Clasificador:
    def __init__(self):
        self.vec = None
        self.redes = {}
        self.tema = None                         # las redes guardadas por versiones anteriores no lo traen
        self.metricas = {}

    # ---------- entrenamiento ----------
    def entrenar(self, filas: list[dict], correcciones: list[dict] | None = None) -> dict:
        t0 = time.time()
        correcciones = correcciones or []
        datos = filas + _pesar(correcciones)
        textos = [normalizar(f["texto"]) for f in datos]
        idx = np.arange(len(datos))
        tr, te = train_test_split(idx, test_size=0.15, random_state=7)

        self.vec = _vectorizador()
        X = self.vec.fit_transform(textos)
        met = {"ejemplos_sinteticos": len(filas), "correcciones_humanas": len(correcciones),
               "prueba_sintetica": {}}
        for campo in ("area", "persona"):
            y = np.array([f[campo] for f in datos])
            red = _red().fit(X[tr], y[tr])
            _aligerar(red)
            self.redes[campo] = red
            met["prueba_sintetica"][campo] = round(float((red.predict(X[te]) == y[te]).mean()), 3)
        self.tema = tema.Tema()
        met["prueba_sintetica"] |= self.tema.entrenar(sintetico.frases_para_tema(), _pesar(correcciones), _aligerar)
        met["prueba_externa"] = self.evaluar_ejemplos()
        met["examen"] = self.examinar()
        met["vocabulario"] = VOCABULARIO
        met["segundos"] = round(time.time() - t0, 1)
        met["entrenado"] = time.strftime("%Y-%m-%d %H:%M")
        self.metricas = met
        return met

    def evaluar_ejemplos(self) -> dict:
        """Mide contra mensajes escritos a mano, que la red nunca vio."""
        if not RUTA_EJEMPLOS.exists():
            return {}
        ej = json.loads(RUTA_EJEMPLOS.read_text(encoding="utf-8"))
        res, fallos = {}, []
        for campo in ("tipo", "area", "persona"):
            ok = 0
            for e in ej:
                p = self.predecir(e["mensaje"])[campo]["valor"]
                ok += p == e["esperado"][campo]
                if p != e["esperado"][campo]:
                    fallos.append({"mensaje": e["mensaje"], "campo": campo,
                                   "predicho": p, "esperado": e["esperado"][campo]})
            res[campo] = round(ok / len(ej), 3)
        res["n"] = len(ej)
        res["fallos"] = fallos
        return res

    def examinar(self) -> dict:
        """Aciertos por dato en datos/examen.json. Es la vara con la que el piloto acepta o rechaza una red nueva."""
        if not RUTA_EXAMEN.exists():
            return {}
        ej = json.loads(RUTA_EXAMEN.read_text(encoding="utf-8"))
        ps = [self.predecir(e["texto"]) for e in ej]
        return {**{c: round(sum(p[c]["valor"] == e[c] for p, e in zip(ps, ej)) / len(ej), 3) for c in ("tipo", "area", "persona")}, "n": len(ej)}

    @property
    def desactualizada(self) -> bool:
        return self.metricas.get("vocabulario", 1) < VOCABULARIO

    # ---------- predicción ----------
    def predecir(self, texto: str, lugares: tuple = (), nombres: tuple = ()) -> dict:
        """lugares y nombres: los que agregó el equipo, para que no estorben al decidir el tipo."""
        X = self.vec.transform([normalizar(texto)])
        ps = {campo: (red.classes_, red.predict_proba(X)[0]) for campo, red in self.redes.items()}
        if self.tema:
            ps |= self.tema.predecir(texto, lugares, nombres)
        out = {}
        for campo in (c for c in CAMPOS_IA if c in ps):
            clases, p = ps[campo]
            if campo == "tipo" and (n := palabras.pistas(texto)):
                p = p * np.exp([PESO_PISTA * min(3, n.get(str(k), 0)) for k in clases])
                p = p / p.sum()
            orden = p.argsort()[::-1][:3]
            out[campo] = {"valor": str(clases[orden[0]]), "confianza": float(p[orden[0]]),
                          "alternativas": [[str(clases[j]), round(float(p[j]), 3)] for j in orden]}
            if campo == "prioridad":
                out[campo]["alta"] = float(p[list(clases).index("Alta")]) if "Alta" in clases else 0.0
        return out

    def clasificar(self, texto: str, lugares: tuple = (), nombres: tuple = ()) -> dict:
        """Resultado listo para guardar: valores, confianza mínima y si hay que revisar."""
        p = self.predecir(texto, lugares, nombres)
        conf = min(v["confianza"] for v in p.values())
        r = {c: v["valor"] for c, v in p.items()}
        r["confianza"] = round(conf, 3)
        r["revisar"] = (conf < UMBRAL_CONFIANZA or r["tipo"] == "Otro"
                        or r["area"] == "Sin especificar" or r["persona"] == "Sin especificar")
        r["detalle"] = p
        return r

    # ---------- persistencia ----------
    def guardar(self, ruta: Path | None = None):
        ruta = ruta or RUTA_MODELO
        ruta.parent.mkdir(parents=True, exist_ok=True)
        for _, t in self.vec.transformer_list:   # scikit-learn guarda todo lo descartado: no se necesita
            if hasattr(t, "stop_words_"):
                t.stop_words_ = None
        joblib.dump({"vec": self.vec, "redes": self.redes, "tema": self.tema, "metricas": self.metricas}, ruta, compress=3)

    @classmethod
    def cargar(cls, ruta: Path | None = None) -> "Clasificador":
        ruta = ruta or RUTA_MODELO
        d = joblib.load(ruta)
        c = cls()
        c.vec, c.redes, c.tema, c.metricas = d["vec"], d["redes"], d.get("tema"), d["metricas"]
        return c


def entrenar_y_guardar(correcciones=None, n=sintetico.CUANTOS) -> Clasificador:
    filas = sintetico.generar(n)
    sintetico.guardar_csv(filas)
    c = Clasificador()
    c.entrenar(filas, correcciones)
    c.guardar()
    return c


def obtener() -> Clasificador:
    """Carga el modelo reentrenado; si no hay, el que viene con el programa; si tampoco, lo entrena (≈1 minuto)."""
    for ruta in (RUTA_MODELO, RUTA_BASE):
        if ruta.exists():
            try:
                return Clasificador.cargar(ruta)
            except Exception:  # noqa: BLE001 — archivo dañado: probar el siguiente o reentrenar
                continue
    return entrenar_y_guardar()


if __name__ == "__main__":
    c = entrenar_y_guardar()
    m = c.metricas
    print(f"Entrenado en {m['segundos']} s con {m['ejemplos_sinteticos']} ejemplos sintéticos")
    print("Exactitud en prueba sintética:", m["prueba_sintetica"])
    ext = m["prueba_externa"]
    print("Exactitud en ejemplos escritos a mano:", {k: v for k, v in ext.items() if k != "fallos"})
    for f in ext.get("fallos", []):
        print(f"  ✗ {f['campo']}: '{f['predicho']}' (esperado '{f['esperado']}') ← {f['mensaje'][:70]}")

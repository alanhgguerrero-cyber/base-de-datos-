"""De qué trata un mensaje (tipo) y qué tan urgente es (prioridad).

Nombres, lugares y saludos no dicen de qué trata un reporte, y a la red le estorbaban. Aquí el mensaje se reduce a su esencia:
    «Soy Leslie, se perdió una niña en la expla central, gracias»  →  «se perdio una nina zlugar»
y además cada palabra se cambia por su concepto (datos/conceptos.json), para entender las que nunca vio:
    «se extravió un chamaco»  →  extraviar + persona   (Seguridad)
    «se extravió un sarape»   →  extraviar + pertenencia   (Objeto perdido)

Opinan dos modelos y se promedian: una red neuronal y una regresión logística. La red se confía menos; la regresión reconoce
mejor las urgencias, así que la prioridad la decide ella sola.
"""
import json
import re
import warnings
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier

from . import sintetico
from .catalogos import AREAS, PERSONAS
from .palabras import plano

RUTA = Path(__file__).resolve().parent.parent / "datos" / "conceptos.json"
CONCEPTO = {p: c for c, ps in json.loads(RUTA.read_text(encoding="utf-8"))["conceptos"].items() for p in ps.split()}
ENLACES = {"no", "ya", "zlugar", "a", "de", "se", "me", "mi", "sin", "para", "falta", "hace", "quien", "esta", "estan", "hay", "son"}   # palabras cortas que sí cambian el sentido
CAUTELA = .75              # menos de 1: el modelo se declara menos seguro y pregunta más
ALTA_DESDE = .38           # probabilidad con la que ya se trata como urgente: perder una es peor que una falsa alarma

_LUGAR = r"(?:hola |buen dia |buenas )?"
_FIRMA = re.compile(rf" {_LUGAR}(?:soy|habla|les habla|aqui|de parte de|me dice|llamo|atte|atentamente|cordialmente|saludos|gracias|reporta|firma) znombre(?= )"
                    r"| znombre (?:reporta que|dice que|avisa|comenta que|por aqui|pide apoyo|pregunta si)(?= )")
_SALUDO = re.compile(r" (?:hola|buenos dias|buenas tardes|buenas noches|buen dia|que tal|oigan|disculpen|equipo|recepcion anota|asunto|gracias|por favor|porfa|x fa|favor de"
                     r"|eh oye mira es que|bueno pues fijate que|este hola que tal)(?= )")


def _liso(t: str) -> str:
    return plano(t).replace(" del ", " de el ").replace(" al ", " a el ")


def _alguna(formas) -> re.Pattern | None:
    fs = sorted({f for f in (_liso(x).strip() for x in formas) if len(f) > 1}, key=len, reverse=True)
    return re.compile(r"(?<= )(?:" + "|".join(map(re.escape, fs)) + r")(?= )") if fs else None


@lru_cache(64)
def _patrones(lugares: tuple, nombres: tuple):
    formas = [*AREAS[:-1], *(f for fs in sintetico.FORMAS_AREA.values() for f in fs), *lugares]
    formas += [re.sub(r"^(?:el|la|los|las) ", "", f, flags=re.I) for f in formas]
    return _alguna(formas), _alguna([*PERSONAS[:-1], *(f for fs in sintetico.FORMAS_PERSONA.values() for f in fs), *nombres])


_LARGAS = {w for fs in sintetico.FORMAS_AREA.values() for f in fs for w in plano(f).split() if len(w) > 7}


@lru_cache(4096)
def _sin_dedazo(w: str) -> str:
    if len(w) < 7 or w in CONCEPTO:
        return w
    return next((a for a in _LARGAS if abs(len(a) - len(w)) < 3 and SequenceMatcher(None, w, a).ratio() >= .86), w)


def esencia(texto: str, lugares: tuple = (), nombres: tuple = ()) -> str:
    es_lugar, es_nombre = _patrones(tuple(lugares), tuple(nombres))
    t = " " + " ".join(map(_sin_dedazo, _liso(texto).split())) + " "
    t = es_nombre.sub("znombre", es_lugar.sub("zlugar", t))
    for _ in range(2):                                             # se presenta y además firma
        t = _FIRMA.sub("", t)
    t = t.replace(" znombre", "")
    s = _SALUDO.sub("", t)
    return re.sub(r"\b(?:el|la|los|las) zlugar", "zlugar", " ".join((s if s.split() else t).split()))


def firmante(texto: str, personas: dict[str, list[str]]) -> str:
    """Quién se presenta o firma, si es una sola persona de la lista: «Maricela avisa que…», «Atentamente, Mari»."""
    t = _liso(texto)
    son = [p for p, formas in personas.items() if (r := _alguna([p, *formas])) and _FIRMA.search(r.sub("znombre", t))]
    return son[0] if len(son) == 1 else ""


def conceptos(t: str) -> str:
    """La frase con conceptos en vez de palabras, más señales de su forma."""
    ps = t.split()
    out = ["C" + CONCEPTO[p] if p in CONCEPTO else p for p in ps if p in CONCEPTO or p in ENLACES]
    out += ["DOSLUGARES"] * 2 if ps.count("zlugar") > 1 else []                        # «de aquí a allá»
    out += ["YAPASO"] if ps[:1] == ["ya"] else []
    out += ["CORTO"] if len(ps) < 4 else []
    return " ".join(out)


def parejas(t: str) -> str:
    """Conceptos que aparecen juntos aunque estén lejos: «perder» y «persona»."""
    cs = sorted({CONCEPTO[p] for p in t.split() if p in CONCEPTO} | ({"no"} & set(t.split())))
    return " ".join(cs + [f"{a}&{b}" for i, a in enumerate(cs) for b in cs[i + 1:]])


def _vectorizadores():
    junto = dict(sublinear_tf=True, dtype=np.float32)
    palabra = dict(token_pattern=r"\S+", lowercase=False, dtype=np.float32)
    return [(str, 1, TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, max_features=20000, **junto)),
            (str, 1, TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=8000, sublinear_tf=True, **palabra)),
            (parejas, .5, TfidfVectorizer(min_df=3, max_features=5000, binary=True, **palabra)),
            (conceptos, 1, TfidfVectorizer(ngram_range=(1, 3), min_df=2, max_features=12000, sublinear_tf=True, **palabra))]


def _logistica():
    return LogisticRegression(C=8, max_iter=300)


class Tema:
    def _x(self, ts):
        return sp.hstack([v.transform([f(t) for t in ts]) * k for f, k, v in self.vecs]).tocsr().astype(np.float32)

    def entrenar(self, ejemplos: list[dict], correcciones: list[dict] = (), aligerar=lambda red: None) -> dict:
        """Aprende y devuelve cuánto acierta con frases enteras que se le escondieron."""
        warnings.filterwarnings("ignore", module="sklearn")          # avisa que paró a las 12 vueltas: es a propósito, más vueltas memorizan
        datos = [*ejemplos, *correcciones]
        ts = [esencia(e["texto"]) for e in datos]
        y = {c: np.array([e[c] for e in datos]) for c in ("tipo", "prioridad")}
        self.vecs = _vectorizadores()
        for f, _, v in self.vecs:
            v.fit([f(t) for t in ts])
        X = self._x(ts)
        fuera = np.array([e.get("grupo", 1) % 6 == 0 for e in datos])
        nota = {}
        if fuera.any() and not fuera.all():
            nota = {c: round(float((_logistica().fit(X[~fuera], y[c][~fuera]).predict(X[fuera]) == y[c][fuera]).mean()), 3) for c in y}
        self.red = MLPClassifier((64,), alpha=1e-3, max_iter=12, random_state=1).fit(X, y["tipo"])
        aligerar(self.red)
        self.tipo, self.prioridad = _logistica().fit(X, y["tipo"]), _logistica().fit(X, y["prioridad"])
        return nota

    def predecir(self, texto: str, lugares: tuple = (), nombres: tuple = ()) -> dict:
        """{campo: (opciones, probabilidades)}"""
        x = self._x([esencia(texto, lugares, nombres)])
        p = np.exp(CAUTELA * .5 * (np.log(self.red.predict_proba(x)[0] + 1e-4) + np.log(self.tipo.predict_proba(x)[0] + 1e-4)))
        return {"tipo": (self.tipo.classes_, p / p.sum()), "prioridad": (self.prioridad.classes_, self.prioridad.predict_proba(x)[0])}



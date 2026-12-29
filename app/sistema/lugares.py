"""Qué lugares de la lista menciona de verdad un mensaje.

La red neuronal siempre contesta con un lugar que conoce, aunque el mensaje hable de otro («la cafetería» → «H»).
Aquí se busca el nombre escrito, con tolerancia a errores de dedo, y se distingue de dónde sale algo y a dónde va.
"""
import re
from difflib import SequenceMatcher

from .palabras import plano
from .sintetico import FORMAS_AREA

DESTINO = {"a", "al", "para", "pa", "hasta", "hacia"}
ORIGEN = {"en", "desde", "por"}
NO_LUGAR = re.compile(r"^(?:\d|este|ese|esta|cuanto|caso|cuestion|breve|punto|general|serio|orden|total|silla|bolsa|caja|la (?:manana|tarde|noche)|el (?:dia|momento|transcurso)|un|una|unos|unas|media|minutos?|lo|que|q|su|sus|mi|mis|persona|camino|uso)")


def _partes(t: str) -> tuple[str, ...]:
    return tuple(p for p in plano(t).split() if p not in ("de", "del"))        # «expla del H» y «expla H» son lo mismo


def _formas(opciones: dict[str, list[str]]):
    """Cada forma de escribirlo, también sin su artículo («acceso 1» por «el acceso 1»). «Central» suelta no: puede ser otra cosa."""
    for v, fs in opciones.items():
        for f in map(_partes, [v, *fs]):
            yield f, v
            if len(f) > 2 and f[0] in ("el", "la", "los", "las"):
                yield f[1:], v


def _igual(a: str, b: str) -> bool:
    """La misma palabra, quizá con un dedazo. Las cortas y los números tienen que coincidir: «edificio B» no es «edificio H»."""
    return a == b or len(b) > 4 and a.isalpha() and SequenceMatcher(None, a, b).ratio() >= .8


def _mencionadas(ps: list[str], opciones: dict[str, list[str]]) -> list[tuple[int, str]]:
    """(posición, opción) en el orden del mensaje. Los nombres largos van primero: «explanada H» no cuenta además como «H»."""
    formas = set(_formas(opciones))
    usada, out = [False] * len(ps), []
    for largo in sorted({len(f) for f, _ in formas}, reverse=True):
        for igual in (str.__eq__, _igual):                         # primero lo bien escrito; después, los dedazos
            for f, v in sorted(x for x in formas if len(x[0]) == largo):
                for i in range(len(ps) - largo + 1):
                    if not any(usada[i:i + largo]) and all(map(igual, ps[i:], f)):
                        usada[i:i + largo] = [True] * largo
                        out.append((i, v))
    return sorted(out)


def _va_hacia(ps: list[str], i: int) -> bool:
    for p in reversed(ps[max(0, i - 6):i]):
        if p in DESTINO or p in ORIGEN:
            return p in DESTINO
    return False


def _sale_de_otro(ps: list[str], i: int) -> bool:
    """«Está en la cafetería y va a la explanada», y la cafetería no está en la lista: hay que preguntar, no mandar a la explanada."""
    return any(p in ("en", "desde") and ps[j + 1:j + 2] and not NO_LUGAR.match(" ".join(ps[j + 1:j + 3])) for j, p in enumerate(ps[:i]))


def lugar(texto: str, areas: list[str]) -> tuple[str, float, list[str]]:
    """(lugar, seguridad, todos los que menciona). Sin seguridad (menos de 0.6) lo confirma una persona."""
    ps = [*_partes(re.sub(r"(?<=\d) ?h(rs)?\b", " ", texto.lower()))]                    # «a las 8 h» no es un lugar
    hay = _mencionadas(ps, {a: FORMAS_AREA.get(a, []) for a in areas})
    dichos = {v for _, v in hay}                                   # «la biblio»: se reconoce, pero se pregunta
    corto = [(i, a) for a in areas if " " not in a and a not in dichos for i, p in enumerate(ps) if len(p) >= 4 and plano(a).strip().startswith(p)]
    if corto and len({a for _, a in corto} | dichos) > 1 and all(_va_hacia(ps, i) for i, _ in hay):
        hay = sorted(hay + corto)
        return next(v for i, v in hay if (i, v) in corto), .5, list(dict.fromkeys(v for _, v in hay))
    todos = list(dict.fromkeys(v for _, v in hay))
    if len(todos) == 1:
        return todos[0], .5 if all(_va_hacia(ps, i) and _sale_de_otro(ps, i) for i, _ in hay) else .95, todos
    if todos:                                                      # «de la biblioteca a la explanada»: hay que ir a la biblioteca
        salen = list(dict.fromkeys(v for i, v in hay if not _va_hacia(ps, i)))
        return (salen[0], .85, todos) if len(salen) == 1 else (todos[0], .5, todos)
    corto = list(dict.fromkeys(a for _, a in corto))
    return (corto[0], .5, corto) if len(corto) == 1 else ("", 0, [])


def menciona(texto: str, opcion: str, formas: list[str]) -> bool:
    return bool(_mencionadas([*_partes(texto)], {opcion: formas}))

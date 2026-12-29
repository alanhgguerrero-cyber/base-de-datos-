"""La parte de la IA que decide de qué trata un mensaje y qué tan urgente es."""
import json
from pathlib import Path

import pytest

from sistema import catalogos, modelo, sintetico, tema
from sistema.db import DB
from sistema.servicio import Servicio

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def svc(tmp_path_factory):
    return Servicio(DB(tmp_path_factory.mktemp("t") / "t.db"), modelo.obtener())


@pytest.mark.parametrize("texto,queda", [
    ("Hola, soy Leslie, se perdió una niña en la expla central, gracias", "se perdio una nina en zlugar"),
    ("Chayo reporta que no hay agua en la Explanada H", "no hay agua en zlugar"),
    ("falta garrafón en la esplanada central. Atentamente Sofi", "falta garrafon en zlugar"),
    ("gracias", "gracias"),                                             # si solo es un saludo, no se queda en blanco
])
def test_esencia_quita_nombres_lugares_y_saludos(texto, queda):
    assert tema.esencia(texto) == queda


def test_esencia_conoce_lo_que_agrega_el_equipo():
    assert tema.esencia("Toño dice que no hay luz en el Auditorio Azul", ("Auditorio Azul",), ("Toño",)) == tema.esencia("Leslie dice que no hay luz en la Puerta 1")


@pytest.mark.parametrize("texto,tipo", [
    ("se extravió un chamaco en la puerta 1", "Seguridad"),
    ("se extravió una cobija en la puerta 1", "Objeto perdido"),
    ("hay que subir los bultos de la puerta 1 a la explanada central", "Traslado"),
])
def test_distingue_por_el_significado(svc, texto, tipo):
    c = svc.clasificar(texto)
    assert c["tipo"] == tipo and (c["prioridad"] == "Alta") == (tipo == "Seguridad")


@pytest.mark.parametrize("texto", ["se extravió mi sobrino en la puerta 1", "no aparece mi hermana", "a una señora se le perdió su nieto", "perdimos de vista a un niño en la explanada h",
                                   "no encuentro a mi hijo", "hay un niño perdido en la puerta 1", "mi papá no aparece, tiene alzheimer"])
def test_una_persona_perdida_es_urgente(svc, texto):
    c = svc.clasificar(texto)
    assert (c["tipo"], c["prioridad"]) == ("Seguridad", "Alta")


@pytest.mark.parametrize("texto", ["una niña perdió su mochila en la puerta 1", "se le perdió a mi hijo su lonchera", "se extravió la credencial de un alumno", "mi mamá no encuentra su bolsa"])
def test_lo_que_pierde_una_persona_es_un_objeto(svc, texto):
    c = svc.clasificar(texto)
    assert (c["tipo"], c["prioridad"]) == ("Objeto perdido", "Media")


def test_una_red_de_antes_sigue_funcionando(tmp_path):
    """Las redes guardadas por la versión anterior no traen `tema`: sirven mientras se entrena la nueva."""
    import joblib
    d = joblib.load(modelo.RUTA_MODELO if hasattr(modelo, "RUTA_MODELO") else RAIZ / "app/datos/modelo.joblib")
    red = d["redes"]["persona"]
    vieja = {**{k: v for k, v in d.items() if k != "tema"}, "redes": {**d["redes"], "tipo": red, "prioridad": red}}
    joblib.dump(vieja, tmp_path / "vieja.joblib")
    c = modelo.Clasificador.cargar(tmp_path / "vieja.joblib")
    assert c.tema is None and set(c.predecir("no hay agua")) == set(catalogos.CAMPOS_IA)


def test_frases_de_ejemplo_bien_formadas():
    fs = json.loads((RAIZ / "app/datos/frases.json").read_text(encoding="utf-8"))
    assert len({f["frase"] for f in fs}) == len(fs) > 900
    assert {f["tipo"] for f in fs} == set(catalogos.TIPOS) and {f["prioridad"] for f in fs} <= set(catalogos.PRIORIDADES)
    assert not any("{A}" in e["texto"] or "{B}" in e["texto"] for e in sintetico.frases_para_tema(1))


def test_el_examen_no_se_uso_para_ensenar():
    leer = lambda r: {tema.esencia(f["frase"].replace("{A}", "zlugar").replace("{B}", "zlugar")) for f in json.loads((RAIZ / r).read_text(encoding="utf-8"))}   # noqa: E731
    assert not leer("app/datos/frases.json") & leer("simulacion/frases_nuevas.json")


def test_no_confunde_el_destino_con_el_lugar(svc):
    """El kiosco no está en la lista: no hay que mandar a nadie a la explanada, sino preguntar."""
    assert svc.clasificar("hay unas cajas en el kiosco, hay que subirlas a la explanada central")["revisar"]
    c = svc.clasificar("hay unas cajas en la puerta 1, hay que subirlas a la explanada central")
    assert c["area"] == "Puerta 1" and not c["revisar"]
    c = svc.clasificar("lleven agua en la tarde a la puerta 1")
    assert c["area"] == "Puerta 1" and c["detalle"]["area"]["confianza"] > .9


def test_reconoce_a_quien_se_presenta(svc):
    fp = sintetico.FORMAS_PERSONA
    assert tema.firmante("Maricela avisa: no hay agua", fp) == "Maricela" and tema.firmante("quedó listo. Atentamente Mari", fp) == "Maricela"
    assert tema.firmante("díganle a Leslie que suba", fp) == "" and tema.firmante("Leslie avisa que Rosario dice que no hay luz", fp) == ""
    assert svc.clasificar("Maricela avisa: hay gente con mucho calor en el H y no tenemos agua")["persona"] == "Maricela"


def test_una_maleta_sola_no_es_un_objeto_perdido_cualquiera(svc):
    assert svc.clasificar("dejaron una maleta sola en la puerta 1 y nadie sabe de quién es")["prioridad"] == "Alta"

"""El lugar es el que está escrito en el mensaje, no el que la red cree reconocer."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sistema import catalogos, lugares, modelo  # noqa: E402
from sistema.db import DB  # noqa: E402
from sistema.servicio import Servicio  # noqa: E402

H, EC, EH, P1 = catalogos.AREAS[:4]
AREAS = [*catalogos.AREAS[:-1], "Cafetería", "Biblioteca"]


@pytest.mark.parametrize("texto,lugar,seguro", [
    ("se cayó el café en el edificio H", H, True), ("fuga en la explanada del h", EH, True), ("basura en la epla h", EH, True),
    ("hay basura en el edificio B", "", False), ("no abre la puerta 2", "", False), ("se tapó el lavabo", "", False), ("los espero a las 8 h", "", False),
    ("llevar sillas de la explanada central al H", EC, True), ("suban a la puerta 1 lo que está en el H", H, True), ("entre el H y la puerta 1 hay un bache", H, False),
    ("huele a quemado en la cafetería", "Cafetería", True), ("no hay papel en la biblio", "Biblioteca", False), ("lleven las cajas de la biblio hasta puerta 1", "Biblioteca", False)])
def test_lugar_escrito(texto, lugar, seguro):
    v, c, _ = lugares.lugar(texto, AREAS)
    assert (v, c >= catalogos.UMBRAL_CONFIANZA) == (lugar, seguro)


def test_no_inventa_lugar_ni_nombre(tmp_path):
    s = Servicio(DB(tmp_path / "t.db"), modelo.obtener())
    r = s.ingresar("Se fue la luz en la mitad del estacionamiento", "Radio", "Recepción")
    assert (r["area"], r["persona"], r["estado"]) == (catalogos.AREAS[-1], catalogos.PERSONAS[-1], "Por revisar") and "area" in r["dudas"]
    s.agregar_opcion("area", "Estacionamiento")
    assert s.ingresar("Se fue la luz en el estacionamiento", "Radio", "Recepción")["area"] == "Estacionamiento"

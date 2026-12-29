"""Opciones que agrega el equipo: tipos, áreas y personas nuevas, y cómo las usa la IA."""
import io
import os
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("APP_DB", str(Path(tempfile.mkdtemp()) / "prueba.db"))
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402

import main  # noqa: E402


def cuenta(usuario, nombre, rol="equipo"):
    if not main.cuentas.por_usuario(usuario):
        main.cuentas.crear(nombre, usuario, "clave-segura-9", rol)
    c = TestClient(main.app)
    assert c.post("/api/sesion", json={"usuario": usuario, "clave": "clave-segura-9"}).status_code == 200
    return c


eva, luz, jefa = cuenta("eva", "Eva Solís"), cuenta("luz", "Luz Mora"), cuenta("jefa", "Jefa Admin", "admin")


@pytest.fixture(autouse=True)
def limpiar():
    """Cada prueba deja las listas como estaban, para no afectar a las demás."""
    yield
    main.svc.db._q("DELETE FROM reportes WHERE area LIKE 'Edificio%' OR tipo='Jardinería' OR persona='Tomás Peña'")
    main.svc.db._q("DELETE FROM correcciones WHERE area LIKE 'Edificio%' OR tipo='Jardinería' OR persona='Tomás Peña'")
    main.svc.db._q("DELETE FROM catalogo")


def agregar(c, campo, valor, **mas):
    return c.post("/api/catalogo", json={"campo": campo, "valor": valor, **mas})


def registrar(c, texto, **elegidos):
    return c.post("/api/ingresar", json={"texto": texto, "canal": "Radio", "elegidos": elegidos}).json()


def test_agregar_una_opcion_y_usarla():
    r = agregar(eva, "area", "  Edificio   B ").json()
    assert r["valor"] == "Edificio B"
    assert r["opciones"]["areas"][-2:] == ["Edificio B", "Sin especificar"]          # el comodín queda al final
    assert "Edificio B" in luz.get("/api/config").json()["areas"]                    # la ve todo el equipo
    assert agregar(luz, "area", "edificio b").json()["valor"] == "Edificio B"        # no se duplica
    assert agregar(luz, "tipo", "MANTENIMIENTO").json()["valor"] == "Mantenimiento"
    assert len(eva.get("/api/catalogo").json()) == 1
    f = registrar(eva, "se cayó una rama")
    x = eva.patch(f"/api/reportes/{f['id']}", json={"campo": "area", "valor": "EDIFICIO B"})
    assert x.status_code == 200 and x.json()["area"] == "Edificio B"                 # queda como está en la lista


def test_lo_que_no_se_acepta():
    for campo, valor in [("prioridad", "Altísima"), ("estado", "Raro"), ("area", "  "), ("area", "=1+1"), ("area", "x" * 41)]:
        assert agregar(eva, campo, valor).status_code == 400, (campo, valor)
    assert agregar(eva, "tipo", "Jardinería", bandeja="no-existe").status_code == 400
    assert TestClient(main.app).post("/api/catalogo", json={"campo": "area", "valor": "Edificio C"}).status_code == 401
    f = registrar(eva, "se cayó una rama")
    assert eva.patch(f"/api/reportes/{f['id']}", json={"campo": "area", "valor": "Edificio Z"}).status_code == 400


def test_un_tipo_nuevo_va_a_su_bandeja():
    agregar(eva, "tipo", "Jardinería", bandeja="instalaciones")
    r = registrar(eva, "se secaron las macetas", tipo="Jardinería", area="H", persona="Sofi", prioridad="Media")
    assert (r["tipo"], r["bucket"], r["revisar"]) == ("Jardinería", "instalaciones", 0)
    r = eva.patch(f"/api/reportes/{r['id']}", json={"campo": "prioridad", "valor": "Alta"}).json()
    assert r["bucket"] == "urgente"


def test_la_ia_reconoce_los_nombres_nuevos():
    agregar(eva, "area", "Edificio B")
    agregar(eva, "persona", "Tomás Peña")
    c = eva.post("/api/clasificar", json={"texto": "Soy tomas peña, falta garrafón en el edificio B, por favor"}).json()
    assert (c["tipo"], c["area"], c["persona"]) == ("Falta garrafón", "Edificio B", "Tomás Peña")
    assert c["detalle"]["area"]["confianza"] >= .9
    c = eva.post("/api/clasificar", json={"texto": "Falta garrafón en el edificio bravo"}).json()
    assert c["area"] != "Edificio B"                                                 # solo el nombre completo
    c = eva.post("/api/clasificar", json={"texto": "Sofi: llevar sillas de la puerta 1 al edificio b"}).json()
    assert c["area"] == "Puerta 1" and c["detalle"]["area"]["confianza"] >= .6       # «de… a…»: cuenta de dónde salen
    c = eva.post("/api/clasificar", json={"texto": "Sofi: hay basura en la puerta 1 y en el edificio b"}).json()
    assert c["revisar"] and c["detalle"]["area"]["confianza"] < .6                   # dos lugares, sin saber cuál: que revise alguien


def test_quitar_opciones():
    agregar(eva, "area", "Edificio B")
    oid = eva.get("/api/catalogo").json()[0]["id"]
    assert not luz.get("/api/catalogo").json()[0]["puede_quitar"]
    assert luz.delete(f"/api/catalogo/{oid}").status_code == 403                     # ni la agregó ni administra
    f = registrar(eva, "se cayó una rama", area="Edificio B")
    x = eva.delete(f"/api/catalogo/{oid}")
    assert x.status_code == 400 and "1 reporte" in x.json()["error"]                 # está en uso
    eva.patch(f"/api/reportes/{f['id']}", json={"campo": "area", "valor": "H"})
    assert "Edificio B" not in jefa.delete(f"/api/catalogo/{oid}").json()["opciones"]["areas"]
    assert eva.delete(f"/api/catalogo/{oid}").status_code == 400
    assert not main.svc.db._q("SELECT 1 FROM correcciones WHERE area='Edificio B'").fetchone()


def test_si_la_red_propone_algo_que_ya_se_quito(monkeypatch):
    real = main.svc.ia.clasificar

    def vieja(t, *propios):
        c = real(t, *propios)
        c["detalle"]["area"] = {"valor": "Edificio B", "confianza": .99, "alternativas": [["Edificio B", .99]]}
        return c
    monkeypatch.setattr(main.svc.ia, "clasificar", vieja)
    c = main.svc.clasificar("falta garrafón, soy Sofi")
    assert c["area"] == "Sin especificar" and c["revisar"]


def test_pegar_importar_y_descargar_con_opciones_nuevas():
    agregar(eva, "area", "Edificio B")
    r = eva.post("/api/reportes/lote", json={"cambios": [], "nuevos": [
        {"mensaje": "falta agua", "area": "edificio b", "tipo": "falta garrafon"}]}).json()["creados"][0]
    assert (r["area"], r["tipo"]) == ("Edificio B", "Falta garrafón")
    wb = Workbook()
    for fila in (["Mensaje", "Área"], ["se rompió una llave", "EDIFICIO B"], ["otra cosa", "Edificio Z"]):
        wb.active.append(fila)
    b = io.BytesIO()
    wb.save(b)
    v = eva.post("/api/importar?nombre=a.xlsx&modo=vista", content=b.getvalue()).json()
    assert [x for x in v["fuera_de_catalogo"] if "Z" in x] and not [x for x in v["fuera_de_catalogo"] if "EDIFICIO B" in x]
    x = eva.get(f"/api/exportar/xlsx?ids={r['id']}")
    celdas = [c.value for fila in load_workbook(io.BytesIO(x.content))["Resumen"].iter_rows() for c in fila]
    assert "Edificio B" in celdas                                                    # el resumen cuadra


def test_la_red_aprende_una_opcion_nueva():
    from sistema import modelo, sintetico
    corr = [{"texto": f"{t} en el edificio b", "tipo": "Limpieza", "area": "Edificio B", "persona": "Sofi", "prioridad": "Media"}
            for t in ("hay basura", "limpiar el piso", "se derramó café")]
    c = modelo.Clasificador()
    c.entrenar(sintetico.generar(700), corr)
    assert "Edificio B" in c.redes["area"].classes_

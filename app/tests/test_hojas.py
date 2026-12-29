"""Hojas de cada cuenta (todos ven, el dueño edita) y proyectos que juntan hojas."""
import io
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("APP_DB", str(Path(tempfile.mkdtemp()) / "prueba.db"))
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

import main  # noqa: E402


def cuenta(usuario, nombre, rol="equipo"):
    if not main.cuentas.por_usuario(usuario):
        main.cuentas.crear(nombre, usuario, "clave-segura-9", rol)
    c = TestClient(main.app)
    assert c.post("/api/sesion", json={"usuario": usuario, "clave": "clave-segura-9"}).status_code == 200
    return c


rosa, beto, jefa = cuenta("rosa", "Rosa Díaz"), cuenta("beto", "Beto Ruiz"), cuenta("jefa", "Jefa Admin", "admin")


def registrar(c, texto):
    return c.post("/api/ingresar", json={"texto": texto, "canal": "Radio"}).json()


def mio(c, texto):
    """Lo registra y se lo queda: a quien se le asigna también lo puede editar (ver test_asignacion.py)."""
    r = registrar(c, texto)
    uid = c.get("/api/yo").json()["id"]
    return c.post(f"/api/reportes/{r['id']}/asignar", json={"usuario_id": uid}).json()


def test_cada_cuenta_tiene_su_hoja_y_todos_la_ven():
    r = registrar(rosa, "Rosario dice que falta garrafón en el H")
    hojas = {h["id"]: h for h in beto.get("/api/tablas").json()}
    h = hojas[r["tabla_id"]]
    assert h["nombre"] == "Hoja de Rosa" and h["dueno_nombre"] == "Rosa Díaz"
    assert not h["editable"] and not h["propia"]                   # Beto la ve pero no la edita
    assert any(x["propia"] and x["nombre"] == "Hoja de Beto" for x in hojas.values())
    assert any(f["id"] == r["id"] for f in beto.get("/api/reportes").json()["filas"])


def test_solo_el_dueno_o_un_admin_editan():
    r = mio(rosa, "Leslie: se fundió la lámpara del H")
    x = beto.patch(f"/api/reportes/{r['id']}", json={"campo": "area", "valor": "Puerta 1"})
    assert x.status_code == 403 and "Rosa Díaz" in x.json()["error"]
    assert beto.post(f"/api/reportes/{r['id']}/confirmar").status_code == 403
    assert rosa.patch(f"/api/reportes/{r['id']}", json={"campo": "area", "valor": "Puerta 1"}).status_code == 200
    assert jefa.patch(f"/api/reportes/{r['id']}", json={"campo": "prioridad", "valor": "Alta"}).status_code == 200
    # en lote: lo ajeno se rechaza y lo propio pasa
    suyo = registrar(beto, "Sofi: hay basura en la explanada H")
    res = beto.post("/api/reportes/lote", json={"cambios": [
        {"id": r["id"], "campo": "area", "valor": "H"}, {"id": suyo["id"], "campo": "area", "valor": "H"}]}).json()
    assert [f["id"] for f in res["filas"]] == [suyo["id"]] and len(res["errores"]) == 1
    # no puede mover su reporte a la hoja de otra persona
    assert beto.patch(f"/api/reportes/{suyo['id']}", json={"campo": "tabla_id", "valor": str(r["tabla_id"])}).status_code == 403


def test_la_entrada_del_area_la_edita_cualquiera_y_se_mueve_a_mi_hoja():
    auto = beto.post("/api/mensajes", json={"texto": "hay una fuga de agua en puerta 1", "canal": "WhatsApp"}).json()
    mi_hoja = next(h for h in beto.get("/api/tablas").json() if h["propia"])
    assert beto.patch(f"/api/reportes/{auto['id']}", json={"campo": "tabla_id", "valor": str(mi_hoja["id"])}).json()["tabla_id"] == mi_hoja["id"]


def test_nombre_y_borrado_de_hojas_ajenas():
    h = next(x for x in beto.get("/api/tablas").json() if x["nombre"] == "Hoja de Rosa")
    assert beto.patch(f"/api/tablas/{h['id']}", json={"nombre": "Mía"}).status_code == 403
    assert beto.delete(f"/api/tablas/{h['id']}").status_code == 403
    nueva = beto.post("/api/tablas", json={"nombre": "Pendientes de Beto"}).json()
    assert nueva["propia"] and nueva["dueno_nombre"] == "Beto Ruiz"
    assert beto.delete(f"/api/tablas/{nueva['id']}").status_code == 200


def test_proyecto_junta_hojas_y_se_descarga_en_un_excel():
    hr = registrar(rosa, "Maricela: evento en la explanada central")["tabla_id"]
    hb = registrar(beto, "Les dice que se acabó el garrafón en el H")["tabla_id"]
    p = beto.post("/api/proyectos", json={"nombre": "Fin de año", "hojas": [hr, hb]}).json()
    assert sorted(p["hojas"]) == sorted([hr, hb]) and p["editable"]
    assert rosa.patch(f"/api/proyectos/{p['id']}", json={"nombre": "Otro"}).status_code == 403
    assert jefa.patch(f"/api/proyectos/{p['id']}", json={"nombre": "Fin de año 2026"}).json()["nombre"] == "Fin de año 2026"
    r = beto.get("/api/exportar/xlsx", params={"proyecto": p["id"]})
    assert 'filename="Proyecto_Fin-de-ano-2026_' in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    ws = wb["Reportes"]
    cab = [c.value for c in ws[1]]
    hojas = {ws.cell(i, cab.index("Hoja") + 1).value for i in range(2, ws.max_row + 1)}
    assert hojas == {"Hoja de Rosa", "Hoja de Beto"}
    assert any(ws_c.value == "Reportes por hoja" for row in wb["Resumen"].iter_rows() for ws_c in row)
    assert beto.delete(f"/api/proyectos/{p['id']}").status_code == 200
    assert main.svc.db.tabla(hr) and main.svc.db.tabla(hb)          # borrar el proyecto no borra hojas


def test_importar_crea_hoja_propia_y_no_toca_lo_ajeno():
    r = mio(rosa, "Rosario: hay vidrios rotos en la expla central")
    csv = f"ID,Mensaje,Área\n{r['id']},{r['mensaje']},Puerta 1\n,Beto: falta garrafón en el H,H\n".encode()
    nueva = beto.post("/api/importar", params={"nombre": "mio.csv", "modo": "nueva"}, content=csv).json()
    assert nueva["tabla"]["dueno_id"] == main.cuentas.por_usuario("beto")["id"] and nueva["agregados"] == 2
    cont = beto.post("/api/importar", params={"nombre": "mio.csv", "modo": "continuar"}, content=csv).json()
    assert any("Rosa Díaz" in e["error"] for e in cont["errores"])
    assert main.svc.db.obtener(r["id"])["area"] == r["area"]       # lo de Rosa quedó igual

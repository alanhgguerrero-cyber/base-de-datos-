"""Pruebas de tablas por día, edición total, lotes, nombres de descarga e importación."""
import io
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("APP_DB", str(Path(tempfile.mkdtemp()) / "prueba.db"))
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

import main  # noqa: E402

HOY = date.today().isoformat()
cli = TestClient(main.app)
if not main.cuentas.por_usuario("tere"):
    main.cuentas.crear("Tere Tablas", "tere", "clave-segura-3", "admin")
assert cli.post("/api/sesion", json={"usuario": "tere", "clave": "clave-segura-3"}).status_code == 200


def nuevo(texto="Soy Rosario, falta garrafón en puerta 1", **k):
    return cli.post("/api/ingresar", json={"texto": texto, "canal": "Radio", **k}).json()


# ---------- tablas ----------
def test_lo_automatico_va_a_la_entrada_y_lo_manual_a_mi_hoja():
    auto = cli.post("/api/mensajes", json={"texto": "falta garrafón en puerta 1", "canal": "WhatsApp"}).json()
    t = main.svc.db.tabla(auto["tabla_id"])
    assert t["fecha"] == HOY and t["dueno_id"] is None            # «Entrada del área», compartida
    mio = nuevo()
    h = main.svc.db.tabla(mio["tabla_id"])
    assert h["dueno_id"] == main.cuentas.por_usuario("tere")["id"] and h["nombre"] == "Hoja de Tere"
    assert any(x["id"] == t["id"] and x["n"] >= 1 and x["compartida"] for x in cli.get("/api/tablas").json())


def test_crear_renombrar_mover_y_borrar_tabla():
    t = cli.post("/api/tablas", json={"nombre": "Turno noche"}).json()
    assert t["nombre"].startswith("Turno noche") and t["fecha"] == HOY
    r = nuevo("Leslie: hay basura en la explanada H", tabla_id=t["id"])
    assert r["tabla_id"] == t["id"]
    assert cli.patch(f"/api/tablas/{t['id']}", json={"nombre": "Turno nocturno"}).json()["nombre"] == "Turno nocturno"
    assert cli.delete(f"/api/tablas/{t['id']}").status_code == 400          # no está vacía
    otra = cli.post("/api/tablas", json={}).json()
    cli.patch(f"/api/reportes/{r['id']}", json={"campo": "tabla_id", "valor": str(otra["id"])})
    assert cli.delete(f"/api/tablas/{t['id']}").status_code == 200


def test_misma_fecha_dos_tablas_se_numeran():
    a = cli.post("/api/tablas", json={"fecha": "2030-01-07"}).json()
    b = cli.post("/api/tablas", json={"fecha": "2030-01-07"}).json()
    assert a["nombre"] == "Lunes 7 ene 2030" and b["nombre"] == "Lunes 7 ene 2030 (2)"


# ---------- todo editable ----------
def test_fecha_bucket_revisar_y_estado_directo():
    r = nuevo("ya no hay agua")                                    # la IA duda → Por revisar
    assert r["estado"] == "Por revisar"
    e = cli.patch(f"/api/reportes/{r['id']}", json={"campo": "fecha", "valor": "20/12/2026 08:15"}).json()
    assert e["fecha"] == "2026-12-20 08:15:00"
    assert cli.patch(f"/api/reportes/{r['id']}", json={"campo": "fecha", "valor": "mañana"}).status_code == 400
    assert cli.patch(f"/api/reportes/{r['id']}", json={"campo": "bucket", "valor": "Eventos"}).json()["bucket"] == "eventos"
    e = cli.patch(f"/api/reportes/{r['id']}", json={"campo": "revisar", "valor": "No"}).json()
    assert not e["revisar"] and e["estado"] == "Pendiente"
    e = cli.patch(f"/api/reportes/{r['id']}", json={"campo": "estado", "valor": "Cancelado"}).json()
    assert e["estado"] == "Cancelado"


def test_lote_pegar_llenar_y_filas_nuevas():
    a, b = nuevo(), nuevo("Maricela: evento en la explanada central")
    res = cli.post("/api/reportes/lote", json={
        "cambios": [{"id": a["id"], "campo": "area", "valor": "H"}, {"id": b["id"], "campo": "area", "valor": "H"},
                    {"id": b["id"], "campo": "tipo", "valor": "Volcán"}],
        "nuevos": [{"mensaje": "Sofi: se fundió la lámpara del H", "prioridad": "Alta"}, {"mensaje": ""}]}).json()
    assert {f["area"] for f in res["filas"]} == {"H"}
    assert len(res["creados"]) == 1 and res["creados"][0]["prioridad"] == "Alta"
    assert res["creados"][0]["tipo"] == "Mantenimiento"            # lo que faltó lo decidió la IA
    assert len(res["errores"]) == 2                                 # tipo fuera de catálogo + fila sin mensaje


# ---------- nombres de descarga ----------
def test_nombres_de_archivo_con_fecha():
    def nombre(**q):
        return cli.get("/api/exportar/csv", params=q).headers["content-disposition"].split('filename="')[1].rstrip('"')
    hoy = date.today()
    assert nombre(periodo="hoy") == f"Reportes_{hoy}.csv"
    assert nombre(periodo="ayer") == f"Reportes_{hoy - timedelta(days=1)}.csv"
    assert nombre(periodo="semana") == f"Reportes_semana_{hoy - timedelta(days=6)}_al_{hoy}.csv"
    assert nombre(periodo="todo") == f"Reportes_total_al_{hoy}.csv"
    assert nombre(desde="2026-12-01", hasta="2026-12-10") == "Reportes_2026-12-01_al_2026-12-10.csv"
    tid = main.svc.db.tabla_del_dia(HOY)
    assert nombre(tabla=tid).startswith(f"Reportes_{HOY}")


# ---------- importar ----------
def _subir(datos, nombre, **q):
    return cli.post("/api/importar", params={"nombre": nombre, **q}, content=datos)


def test_descargar_editar_en_excel_y_continuar():
    tid = cli.post("/api/tablas", json={"nombre": "Para exportar"}).json()["id"]
    a = nuevo("Soy Rosario, falta garrafón en puerta 1", tabla_id=tid)
    nuevo("Leslie dice que hay basura en el H", tabla_id=tid)
    xlsx = cli.get("/api/exportar/xlsx", params={"tabla": tid}).content
    wb = load_workbook(io.BytesIO(xlsx))
    ws = wb["Reportes"]
    cab = [c.value for c in ws[1]]
    fila = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value == a["id"])
    ws.cell(fila, cab.index("Área") + 1, "Explanada H")            # alguien lo corrigió en Excel
    ws.cell(fila, cab.index("Estado") + 1, "Atendido")
    ws.append([None, None, None, "Radio", "", "Sofi: hay una fuga en la puerta 1"])   # y agregó una fila
    out = io.BytesIO()
    wb.save(out)
    v = _subir(out.getvalue(), "Reportes_hoy.xlsx").json()
    assert (v["filas"], v["existentes"], v["nuevas"], v["modo_sugerido"]) == (3, 2, 1, "continuar")
    assert v["tabla_existente"]["id"] == tid
    r = _subir(out.getvalue(), "Reportes_hoy.xlsx", modo="continuar").json()
    assert (r["actualizados"], r["agregados"], r["sin_cambios"]) == (1, 1, 1) and r["tabla_id"] == tid
    act = main.svc.db.obtener(a["id"])
    assert act["area"] == "Explanada H" and act["estado"] == "Atendido"
    assert any("desde Excel" in h["usuario"] for h in main.svc.db.historial(a["id"]))


def test_importar_csv_hecho_a_mano_como_tabla_nueva():
    csv = ("Fecha;Descripción;Lugar;Urgencia;Reportó\n"
           "21/12/2026 09:00;Se acabó el garrafón;Explanada central;alta;rosario\n"
           "21/12/2026 10:30;Hay que mover mesas de P1 al H;;;\n"
           ";;;;\n").encode("utf-8")
    v = _subir(csv, "mi_tabla.csv").json()
    assert v["filas"] == 2 and v["nuevas"] == 2 and "Descripción" not in v["columnas"] and "Mensaje" in v["columnas"]
    r = _subir(csv, "mi_tabla.csv", modo="nueva").json()
    assert r["agregados"] == 2 and r["tabla"]["origen"] == "importada" and r["tabla"]["fecha"] == "2026-12-21"
    fs = [f for f in main.svc.db.listar() if f["tabla_id"] == r["tabla_id"]]
    g = next(f for f in fs if "garrafón" in f["mensaje"])
    assert (g["area"], g["prioridad"], g["persona"], g["fecha"]) == ("Explanada Central", "Alta", "Rosario", "2026-12-21 09:00:00")


def test_archivo_sin_columna_de_mensaje():
    r = _subir(b"Nombre,Edad\nAna,30\n", "otra.csv")
    assert r.status_code == 400 and "columna de mensaje" in r.json()["error"]
    assert _subir(b"%PDF-1.4", "algo.pdf").status_code == 400

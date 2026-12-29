"""Asignación automática, faltas, compartir y las correcciones que salieron del entorno de prueba."""
import io
import os
import sys
import tempfile
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("APP_DB", str(Path(tempfile.mkdtemp()) / "asignacion.db"))
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from sistema import asignacion as A, cuentas as cu, piloto as pm, servicio as sm  # noqa: E402
from sistema.db import DB, limpiar  # noqa: E402
import main  # noqa: E402

svc = main.svc


def cuenta(usuario, nombre, rol="equipo"):
    if not main.cuentas.por_usuario(usuario):
        main.cuentas.crear(nombre, usuario, "clave-segura-9", rol)
    c = TestClient(main.app)
    assert c.post("/api/sesion", json={"usuario": usuario, "clave": "clave-segura-9"}).status_code == 200
    c.uid = main.cuentas.por_usuario(usuario)["id"]
    return c


jefa, agua, luz, dudas = cuenta("jefa2", "Jefa Dos", "admin"), cuenta("agua", "Paz Agua"), cuenta("luz", "Sol Luz"), cuenta("dudas", "Mar Dudas")


@pytest.fixture(autouse=True)
def equipo():
    """Solo estas cuentas reciben, cada una con lo suyo, sin horario y sin nada pendiente."""
    svc.db._q("UPDATE reportes SET estado='Cancelado'")
    svc.db._q("UPDATE usuarios SET recibe=0, ausente='', turno='', dias=''")
    for c, tipos in ((agua, ["Falta garrafón", "Traslado"]), (luz, ["Mantenimiento", "Limpieza"]), (dudas, [A.REVISAR])):
        assert jefa.patch(f"/api/equipo/{c.uid}", json={"recibe": True, "atiende": tipos}).status_code == 200


def llega(texto, **k):
    return jefa.post("/api/mensajes", json={"texto": texto, "canal": "WhatsApp", **k}).json()


# ---------- a quién le toca ----------
def test_cada_reporte_va_a_quien_lo_atiende_y_las_dudas_a_quien_revisa():
    r = llega("Soy Leslie, falta garrafón en el H")
    assert r["asignado_id"] == agua.uid and r["asignado_por"] == A.AUTO and "Falta garrafón" in r["asignado_motivo"]
    assert llega("Se fundió la lámpara del H")["asignado_id"] == luz.uid
    d = llega("oigan ya vieron lo de allá")
    assert d["estado"] == "Por revisar" and d["asignado_id"] == dudas.uid
    # al resolver las dudas pasa a la persona que lo atiende
    c = lambda campo, v: dudas.patch(f"/api/reportes/{d['id']}", json={"campo": campo, "valor": v}).json()      # noqa: E731
    paso = c("tipo", "Mantenimiento")
    assert paso["estado"] == "Por revisar" and paso["dudas"] == "area"                  # falta el lugar: sigue en revisión
    fin = c("area", "H")
    assert fin["estado"] == "Pendiente" and fin["asignado_id"] == luz.uid


def test_si_quien_revisa_dudas_no_esta_las_ve_quien_lo_atenderia():
    e, bandejas = svc.equipo, {"Mantenimiento": "instalaciones", "Limpieza": "instalaciones", "Falta garrafón": "logistica"}
    pers = lambda i, atiende, **k: dict(id=i, nombre=str(i), rol="equipo", recibe=True, atiende=atiende, turno="", dias="", ausente="", visto="", ultimo_acceso="") | k   # noqa: E731
    hoy = datetime.now().strftime("%Y-%m-%d")
    ps = [pers(1, [A.REVISAR], ausente=hoy), pers(2, ["Limpieza"]), pers(3, ["Mantenimiento"])]
    quien, porque = e.elegir("Mantenimiento", "instalaciones", False, True, bandejas, personas=ps, cargas={3: {"abiertos": 1}})
    assert quien == 3 and "Atiende «Mantenimiento»" in porque


def test_reparte_parejo_entre_quienes_atienden_lo_mismo():
    jefa.patch(f"/api/equipo/{luz.uid}", json={"atiende": ["Falta garrafón"]})
    cargas = {}
    ps = svc.equipo.personas()
    for _ in range(6):
        uid, _m = svc.equipo.elegir("Falta garrafón", "logistica", False, False, {}, personas=ps, cargas=cargas)
        cargas.setdefault(uid, {"abiertos": 0})["abiertos"] += 1
    assert sorted(c["abiertos"] for c in cargas.values()) == [3, 3]


def test_quien_falta_no_recibe_y_lo_suyo_pasa_a_otra_persona():
    r = llega("Soy Leslie, falta garrafón en el H")
    agua.post(f"/api/reportes/{r['id']}/tomar")
    x = jefa.patch(f"/api/equipo/{agua.uid}", json={"ausente": True}).json()
    assert x["movidos"]["de_ausentes"] == 1 and next(p for p in x["equipo"] if p["id"] == agua.uid)["estado"] == "ausente"
    r = svc.db.obtener(r["id"])
    assert r["asignado_id"] is None and r["estado"] == "Pendiente" and "no está hoy" in r["asignado_motivo"]     # nadie más atiende garrafones
    jefa.patch(f"/api/equipo/{luz.uid}", json={"atiende": []})                                                # quien atiende de todo lo toma
    assert svc.db.obtener(r["id"])["asignado_id"] == luz.uid
    assert agua.patch(f"/api/equipo/{agua.uid}", json={"ausente": False}).status_code == 200                   # cada quien puede decir que ya llegó
    assert agua.patch(f"/api/equipo/{luz.uid}", json={"ausente": True}).status_code == 403


def test_turnos_y_situacion():
    p = {"turno": "07:00-15:00", "dias": "LMXJV", "ausente": "", "visto": "", "ultimo_acceso": ""}
    lunes = datetime(2026, 12, 21)
    s = lambda h, **k: A.situacion({**p, **k}, lunes + timedelta(hours=h))              # noqa: E731
    assert s(6)["estado"] == "fuera" and s(6)["espera"] == 60 and s(6)["entra"] == "07:00"
    assert s(7.2)["estado"] == "turno"
    assert s(9, visto="2026-12-20 14:00:00")["estado"] == "sin_senales" and s(9, visto="2026-12-21 07:05:00")["estado"] == "turno"
    assert s(9, ausente="2026-12-21")["estado"] == "ausente" and s(9, ausente="2026-12-21")["espera"] == 22 * 60
    assert s(16)["espera"] == 15 * 60 and s(24 * 5 + 9)["entra"].startswith("el 28/12")                    # sábado: hasta el lunes
    noche = {"turno": "22:00-06:00"}
    assert s(3, **noche)["estado"] == "fuera" and s(27, **noche)["estado"] == "turno"                       # el turno de noche cruza la medianoche
    assert A.leer_turno("7 a 15") == "07:00-15:00"
    with pytest.raises(A.ErrorEquipo):
        A.leer_turno("en la mañana")


def test_lo_urgente_que_nadie_empieza_cambia_de_manos():
    jefa.patch(f"/api/equipo/{luz.uid}", json={"atiende": ["Falta garrafón"]})
    r = llega("urge garrafón en el H, por favor")
    otra = luz.uid if r["asignado_id"] == agua.uid else agua.uid
    svc.db._q("UPDATE reportes SET asignado_en=? WHERE id=?", ((datetime.now() - timedelta(minutes=11)).strftime("%Y-%m-%d %H:%M:%S"), r["id"]))
    assert svc.equilibrar()["rescatados"] == 1 and svc.db.obtener(r["id"])["asignado_id"] == otra


def test_dos_personas_no_toman_el_mismo():
    r = llega("Soy Leslie, falta garrafón en el H")
    assert agua.post(f"/api/reportes/{r['id']}/tomar").json()["estado"] == "En proceso"
    x = luz.post(f"/api/reportes/{r['id']}/tomar")
    assert x.status_code == 409 and "Paz Agua" in x.json()["error"]
    # reasignar a mano sí se puede, y quien lo recibe empieza de cero
    y = jefa.post(f"/api/reportes/{r['id']}/asignar", json={"usuario_id": luz.uid, "nota": "Paz salió"}).json()
    assert y["asignado_id"] == luz.uid and y["estado"] == "Pendiente" and y["asignado_por"] == "Jefa Dos"
    assert any(h["evento"] == "asignar" and "Paz salió" in h["nota"] for h in svc.db.historial(r["id"]))


def test_quien_empieza_un_reporte_ajeno_se_queda_con_el():
    r = llega("Soy Leslie, falta garrafón en el H")
    assert r["asignado_id"] == agua.uid
    empezar = {"campo": "estado", "valor": "En proceso"}
    assert luz.patch(f"/api/reportes/{r['id']}", json=empezar).json()["asignado_id"] == luz.uid
    x = agua.patch(f"/api/reportes/{r['id']}", json=empezar)                 # a quien se lo habían asignado también se le avisa
    assert x.status_code == 409 and "Sol Luz" in x.json()["error"]
    otro = llega("Soy Leslie, falta garrafón en la puerta 1")
    assert jefa.patch(f"/api/reportes/{otro['id']}", json=empezar).json()["asignado_id"] == agua.uid      # coordinación solo lo anota


def test_reporte_e_historial_se_guardan_juntos():
    n = len(svc.db.listar())
    svc.db.cx.execute("CREATE TEMP TRIGGER falla BEFORE INSERT ON historial BEGIN SELECT RAISE(ABORT, 'se fue la luz'); END")
    try:
        with pytest.raises(Exception, match="se fue la luz"):
            svc.ingresar("falta garrafón en el H", "Radio")
    finally:
        svc.db.cx.execute("DROP TRIGGER falla")
    assert len(svc.db.listar()) == n
    r = llega("falta garrafón en el H, segundo piso")
    assert svc.db.historial(r["id"])[0]["evento"] == "ingreso" and svc.db.historial(r["id"])[0]["usuario"]


def test_avisa_si_el_dato_cambio_mientras_se_editaba():
    r = llega("Soy Leslie, falta garrafón en el H")
    jefa.patch(f"/api/reportes/{r['id']}", json={"campo": "area", "valor": "Puerta 1", "antes": "H"})
    assert agua.patch(f"/api/reportes/{r['id']}", json={"campo": "area", "valor": "Explanada H", "antes": "H"}).status_code == 409


# ---------- compartir ----------
def test_compartir_un_reporte():
    r = luz.post("/api/ingresar", json={"texto": "Leslie: se fundió la lámpara del H", "canal": "Radio"}).json()
    ver = luz.post(f"/api/reportes/{r['id']}/compartir", json={"usuarios": [agua.uid], "nota": "¿Tienes escalera?"}).json()
    assert ver[0]["nombre"] == "Paz Agua" and ver[0]["visto"] is None
    c = agua.get("/api/tablero").json()["compartidos"]
    assert c[0]["reporte_id"] == r["id"] and c[0]["por"] == "Sol Luz" and c[0]["nota"] == "¿Tienes escalera?"
    editar = lambda: agua.patch(f"/api/reportes/{r['id']}", json={"campo": "area", "valor": "Puerta 1"}).status_code      # noqa: E731
    assert editar() == 403                                                                   # solo para verlo
    assert agua.post(f"/api/reportes/{r['id']}/compartir", json={"usuarios": [dudas.uid], "puede_editar": True}).status_code == 403
    luz.post(f"/api/reportes/{r['id']}/compartir", json={"usuarios": [agua.uid], "puede_editar": True})
    assert editar() == 200                                                                   # para trabajarlo juntos
    agua.get(f"/api/reportes/{r['id']}")
    assert luz.get(f"/api/reportes/{r['id']}").json()["compartido"][0]["visto"]
    assert dudas.delete(f"/api/reportes/{r['id']}/compartir/{agua.uid}").status_code == 403
    assert luz.delete(f"/api/reportes/{r['id']}/compartir/{agua.uid}").json() == [] and editar() == 403


# ---------- repetidos, contactos, textos raros ----------
def test_mensajes_repetidos_y_parecidos():
    a = llega("Soy Leslie, falta garrafón en el H", remitente="+52 55 5555 0100")
    b = llega("Soy Leslie, falta garrafón en el H", remitente="+52 55 5555 0100")
    assert b["id"] == a["id"] and b["repetido"]
    c = llega("no hay garrafón en el H", remitente="+52 55 5555 0199")
    assert c["id"] != a["id"] and c["parecido_a"] == a["id"] and c["asignado_id"] == a["asignado_id"]
    assert [p["id"] for p in jefa.get(f"/api/reportes/{a['id']}").json()["parecidos"]] == [c["id"]]


def test_recuerda_de_quien_es_un_telefono():
    r = llega("falta garrafón en el H", remitente="Tel +52 1 55 5555 0177")
    assert r["persona"] == "Sin especificar" and r["estado"] == "Pendiente"                 # no saber quién fue no detiene el reporte
    jefa.patch(f"/api/reportes/{r['id']}", json={"campo": "persona", "valor": "Maricela"})
    assert llega("se rompió la llave del baño en puerta 1", remitente="+525555550177")["persona"] == "Maricela"


def test_lo_que_aprende_la_red_no_inventa_nombres():
    svc.db._q("UPDATE correcciones SET usada=1") if "usada" in [c["name"] for c in svc.db._q("SELECT name FROM pragma_table_info('correcciones')")] else None
    r = llega("falta garrafón en el H", remitente="+52 55 5555 0133")
    jefa.patch(f"/api/reportes/{r['id']}", json={"campo": "persona", "valor": "Rosario"})
    c = [x for x in svc.correcciones_para_aprender() if x["texto"] == r["mensaje"]][-1]
    assert c["persona"] == "Sin especificar" and c["area"] == "H"


@pytest.mark.parametrize("texto", ["falta agua \x0b en el H", "roto \ud83d en puerta 1", "=1+1 falta garrafón en el H", "x" * 50000 + " en el H"], ids=["invisible", "medio emoji", "fórmula", "enorme"])
def test_ningun_texto_descompone_las_descargas(texto):
    import json
    r = jefa.post("/api/mensajes", content=json.dumps({"texto": texto, "canal": "Radio"}), headers={"Content-Type": "application/json"})
    assert r.status_code == 200
    rid = r.json()["id"]
    assert limpiar(texto).strip()[:4000] == svc.db.obtener(rid)["mensaje"]
    for fmt in ("xlsx", "docx", "pdf", "csv", "json"):
        x = jefa.get(f"/api/exportar/{fmt}", params={"ids": rid})
        assert x.status_code == 200, fmt
        if fmt == "xlsx":
            ws = load_workbook(io.BytesIO(x.content))["Reportes"]
            assert ws.cell(2, 6).value == svc.db.obtener(rid)["mensaje"] and ws.cell(2, 6).data_type == "s"
        if fmt == "docx":
            assert zipfile.ZipFile(io.BytesIO(x.content)).testzip() is None
        if fmt == "csv" and texto.startswith("="):
            assert "'=1+1" in x.text


def test_entradas_imposibles_no_dan_error_500():
    assert jefa.get(f"/api/reportes/{10 ** 30}").status_code == 404
    assert jefa.patch(f"/api/reportes/{10 ** 30}", json={"campo": "area", "valor": "H"}).status_code == 404
    assert jefa.post("/api/reportes/lote", json={"cambios": [{"id": None}, {"id": 10 ** 30, "campo": "area", "valor": "H"}]}).status_code == 200
    assert jefa.post("/api/mensajes", json=["lista"]).status_code == 422


# ---------- palabras de emergencia ----------
@pytest.mark.parametrize("texto,prioridad", [
    ("se está inundando el baño del H", "Alta"), ("huele a gas en puerta 1", "Alta"), ("hay un señor desmayado en la explanada H", "Alta"),
    ("no es urgente, pero falta garrafón en el H", "Baja"), ("cuando puedan arreglen la puerta del H", "Baja"), ("hay basura en la explanada H", "Media")])
def test_palabras_de_urgencia(texto, prioridad):
    assert svc.clasificar(texto)["prioridad"] == prioridad


# ---------- muchos a la vez ----------
def test_las_respuestas_no_se_mezclan():
    malas = []

    def leer(k):
        for _ in range(60):
            f = svc.db._q("SELECT ? AS k, id FROM reportes LIMIT 5", (k,)).fetchall()
            if any(x["k"] != k for x in f):
                malas.append(k)
    hs = [threading.Thread(target=leer, args=(k,)) for k in range(12)]
    [h.start() for h in hs]
    [h.join() for h in hs]
    assert not malas


def test_una_sola_hoja_por_dia_aunque_lleguen_juntos():
    db, ids = DB(Path(tempfile.mkdtemp()) / "x.db"), []
    hs = [threading.Thread(target=lambda: ids.append(db.tabla_del_dia("2030-01-01"))) for _ in range(12)]
    [h.start() for h in hs]
    [h.join() for h in hs]
    assert len(set(ids)) == 1 and len(ids) == 12


def test_fallar_la_clave_no_bloquea_a_toda_la_oficina():
    c = main.cuentas
    c.limitador.f = {}
    for _ in range(6):
        with pytest.raises(cu.ErrorCuenta):
            c.entrar("agua", "mala", "10.0.0.1")
    with pytest.raises(cu.ErrorCuenta):
        c.entrar("agua", "clave-segura-9", "10.0.0.1")                     # esa cuenta espera en esa dirección…
    assert c.entrar("luz", "clave-segura-9", "10.0.0.1")                   # …pero los demás de la oficina entran
    assert c.entrar("agua", "clave-segura-9", "10.0.0.2")
    c.limitador.limpiar("u:agua|10.0.0.1", "ip:10.0.0.1", "u:agua")


# ---------- piloto ----------
def test_informe_se_completa_despues_de_medianoche(monkeypatch):
    p = pm.Piloto(svc)
    p.estado = {"eventos": []}

    class Reloj(datetime):
        t = datetime(2031, 3, 4, 20, 5)

        @classmethod
        def now(cls, tz=None):
            return cls.t
    monkeypatch.setattr(pm, "datetime", Reloj)
    monkeypatch.setattr(pm.analitica, "datetime", Reloj)
    svc.ingresar("falta garrafón en el H", "Radio", fecha="2031-03-04 10:00:00")
    assert p.informe_diario().name == "informe_2031-03-04.xlsx" and p.informe_diario() is None
    svc.ingresar("se cayó un vaso en el H", "Radio", fecha="2031-03-04 22:00:00")
    Reloj.t = datetime(2031, 3, 5, 0, 1)
    ws = load_workbook(p.informe_diario())["Reportes"]
    assert ws.max_row == 3 and p.informe_diario() is None
    svc.db._q("DELETE FROM reportes WHERE fecha LIKE '2031%'")


def test_una_tarea_que_falla_descansa():
    p, veces = pm.Piloto(svc), []

    def repartir():
        veces.append(1)
        raise RuntimeError("x")
    p.repartir = repartir
    p.ciclo()
    p.ciclo()
    assert len(veces) == 1


def test_clave_de_contacto():
    assert sm.clave_contacto("Ana +52 1 (55) 5555-0177") == sm.clave_contacto("5555550177") == "5555550177"
    assert sm.clave_contacto("Ana <Ana@Ejemplo.MX>") == "ana@ejemplo.mx" and sm.clave_contacto("Leslie") == ""


def test_las_correcciones_de_un_tipo_no_pesan_de_mas():
    from collections import Counter
    from sistema import modelo
    c = [{"tipo": t} for t, n in (("Mantenimiento", 40), ("Limpieza", 5), ("Traslado", 4)) for _ in range(n)]
    n = Counter(x["tipo"] for x in modelo._pesar(c))
    assert n == {"Mantenimiento": 40, "Limpieza": 20, "Traslado": 16} and modelo._pesar([]) == []

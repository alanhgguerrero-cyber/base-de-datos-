"""Pruebas del sistema completo.  Ejecutar:  python -m pytest -q"""
import hmac
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ["APP_DB"] = str(Path(tempfile.mkdtemp()) / "prueba.db")
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from sistema import automata, catalogos, sintetico  # noqa: E402
import main  # noqa: E402

cli = TestClient(main.app)
main.cuentas.crear("Ana Admin", "ana", "clave-segura-1", "admin")
assert cli.post("/api/sesion", json={"usuario": "ana", "clave": "clave-segura-1"}).status_code == 200


# ---------- autómata ----------
def test_autómata_permite_el_flujo_normal():
    e = automata.estado_inicial(revisar=False)
    assert e == "Pendiente"
    e = automata.aplicar(e, "iniciar")
    e = automata.aplicar(e, "terminar")
    assert e == "Atendido"
    assert automata.aplicar(e, "reabrir") == "Pendiente"


def test_autómata_bloquea_saltos():
    with pytest.raises(automata.TransicionInvalida):
        automata.evento_para("Por revisar", "Atendido")
    with pytest.raises(automata.TransicionInvalida):
        automata.aplicar("Atendido", "iniciar")


# ---------- buckets ----------
@pytest.mark.parametrize("tipo,pri,rev,esperado", [
    ("Seguridad", "Media", True, "urgente"),
    ("Falta garrafón", "Alta", False, "urgente"),
    ("Falta garrafón", "Media", True, "revision"),
    ("Traslado", "Baja", False, "logistica"),
    ("Evento", "Media", False, "eventos"),
    ("Limpieza", "Media", False, "instalaciones"),
    ("Objeto perdido", "Media", False, "perdidos"),
    ("Otro", "Media", False, "revision"),
])
def test_buckets(tipo, pri, rev, esperado):
    assert catalogos.asignar_bucket(tipo, pri, rev) == esperado


# ---------- datos sintéticos ----------
def test_sinteticos_son_validos_y_reproducibles():
    a, b = sintetico.generar(300, semilla=1), sintetico.generar(300, semilla=1)
    assert a == b
    for f in a:
        assert f["texto"].strip()
        assert f["tipo"] in catalogos.TIPOS and f["area"] in catalogos.AREAS
        assert f["persona"] in catalogos.PERSONAS and f["prioridad"] in catalogos.PRIORIDADES


# ---------- red neuronal ----------
@pytest.mark.parametrize("texto,tipo,area,persona", [
    ("Soy Rosario, en la expla central ya no hay agua", "Falta garrafón", "Explanada Central", "Rosario"),
    ("hay una persona sospechosa en puerta 1, urge", "Seguridad", "Puerta 1", "Sin especificar"),
    ("Leslie: se fundió la lámpara del edificio H", "Mantenimiento", "H", "Leslie"),
])
def test_red_neuronal_clasifica(texto, tipo, area, persona):
    r = main.svc.ia.clasificar(texto)
    assert (r["tipo"], r["area"], r["persona"]) == (tipo, area, persona)
    assert 0 <= r["confianza"] <= 1


# ---------- API ----------
def test_flujo_completo_por_api():
    r = cli.post("/api/mensajes", json={"texto": "Soy Sofi, se derramó café en la explanada H", "canal": "WhatsApp"}).json()
    assert r["tipo"] == "Limpieza" and r["bucket"] == "instalaciones" and r["estado"] == "Pendiente"
    rid = r["id"]

    # saltar directo a «Atendido» recorre el autómata y deja cada paso en el historial
    assert cli.patch(f"/api/reportes/{rid}", json={"campo": "estado", "valor": "Atendido"}).json()["estado"] == "Atendido"
    h = cli.get(f"/api/reportes/{rid}/historial").json()
    assert [e["destino"] for e in h if e["evento"] != "asignar"] == ["Pendiente", "En proceso", "Atendido"]
    assert [e["evento"] for e in h[1:] if e["evento"] != "asignar"] == ["iniciar", "terminar"]

    # a «Por revisar» no se puede volver → 409
    x = cli.patch(f"/api/reportes/{rid}", json={"campo": "estado", "valor": "Por revisar"})
    assert x.status_code == 409 and "No hay forma" in x.json()["error"]

    # valor fuera de catálogo → 400
    assert cli.patch(f"/api/reportes/{rid}", json={"campo": "area", "valor": "Marte"}).status_code == 400


def test_correccion_saca_de_revision_y_se_guarda():
    r = cli.post("/api/mensajes", json={"texto": "ya no hay agua", "canal": "WhatsApp"}).json()
    assert r["revisar"] and r["estado"] == "Por revisar" and r["bucket"] == "revision"
    n0 = main.svc.db.contar_correcciones()["total"]
    r2 = cli.patch(f"/api/reportes/{r['id']}", json={"campo": "area", "valor": "Puerta 1"}).json()
    assert r2["area"] == "Puerta 1" and not r2["revisar"] and r2["estado"] == "Pendiente"
    assert r2["bucket"] == "logistica"
    assert main.svc.db.contar_correcciones()["total"] == n0 + 1


def test_simulador_genera_reportes():
    r = cli.post("/api/simulador/uno").json()
    assert r["id"] and r["mensaje"]


@pytest.mark.parametrize("fmt", ["csv", "xlsx", "docx", "pdf", "json"])
def test_exportaciones(fmt):
    cli.post("/api/mensajes", json={"texto": "Maricela: evento en la explanada central mañana", "canal": "Correo"})
    r = cli.get(f"/api/exportar/{fmt}")
    assert r.status_code == 200 and len(r.content) > 100
    assert "attachment" in r.headers["content-disposition"]
    if fmt == "csv":
        assert r.content.startswith(b"\xef\xbb\xbf") and "Tipo de reporte".encode() in r.content
    elif fmt == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(r.content))
        assert wb.sheetnames == ["Resumen", "Reportes", "Pendientes", "Historial", "Reglas", "Acerca de la IA"]
        assert wb["Reportes"]["G1"].value == "Tipo de reporte"
        assert str(wb["Resumen"]["A5"].value).startswith("=COUNT(")
        assert len(wb["Resumen"]._charts) >= 3
    elif fmt == "docx":
        from docx import Document
        assert len(Document(io.BytesIO(r.content)).tables[0].rows) > 1
    elif fmt == "pdf":
        assert r.content.startswith(b"%PDF")


def test_exportar_solo_ids():
    ids = [f["id"] for f in cli.get("/api/reportes").json()["filas"]][:2]
    r = cli.get("/api/exportar/json", params={"ids": ",".join(map(str, ids))})
    assert len(r.json()) == 2


def test_webhook_whatsapp_formato_meta(monkeypatch):
    monkeypatch.setattr(main, "TOKEN_WA", "secreto")
    monkeypatch.setattr(main, "SECRETO_WA", "clave-de-la-app")

    def enviar(cuerpo, clave="clave-de-la-app"):
        cuerpo = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
        firma = "sha256=" + hmac.new(clave.encode(), cuerpo, "sha256").hexdigest()
        return cli.post("/api/webhook/whatsapp", content=cuerpo, headers={"X-Hub-Signature-256": firma})
    v = cli.get("/api/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "secreto", "hub.challenge": "123"})
    assert v.text == "123"
    carga = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "5215555550142", "profile": {"name": "Leslie"}}],
        "messages": [{"from": "5215555550142", "id": "wamid.1", "type": "text", "text": {"body": "falta garrafón en puerta 1"}}]}}]}]}
    assert cli.post("/api/webhook/whatsapp", json=carga).status_code == 403            # sin firma no entra
    assert enviar(carga, "otra-clave").status_code == 403
    assert enviar(carga).json() == {"registrados": 1}
    assert enviar(carga).json() == {"registrados": 0}                                  # Meta lo reenvió: no se duplica

    # las fotos y audios ya no se pierden; las reacciones no son reportes
    mensajes = carga["entry"][0]["changes"][0]["value"]
    mensajes["messages"] = [{"from": "5215555550142", "id": "wamid.2", "type": "image", "image": {"caption": "se rompió la llave en puerta 1"}},
                            {"from": "5215555550142", "id": "wamid.3", "type": "audio", "audio": {}},
                            {"from": "5215555550142", "id": "wamid.4", "type": "reaction", "reaction": {"emoji": "👍"}}]
    assert enviar(carga).json() == {"registrados": 2}
    foto, audio = main.svc.db.por_externo("wamid.2"), main.svc.db.por_externo("wamid.3")
    assert foto["adjunto"] == "foto" and foto["tipo"] == "Mantenimiento"
    assert audio["estado"] == "Por revisar" and "un audio" in audio["mensaje"]
    for raro in (b"no es json", b"[]", {"entry": [None, {"changes": "x"}]}, {"entry": [{"changes": [{"value": {"messages": [{"type": "text"}]}}]}]}):
        assert enviar(raro).json() == {"registrados": 0}


def test_token_de_entrada(monkeypatch):
    monkeypatch.setattr(main, "TOKEN_ENTRADA", "abc")
    assert cli.post("/api/mensajes", json={"texto": "hola"}).status_code == 401
    assert cli.post("/api/mensajes", json={"texto": "hola"}, headers={"X-Token": "abc"}).status_code == 200
    monkeypatch.setattr(main, "TOKEN_ENTRADA", None)
    assert TestClient(main.app).post("/api/mensajes", json={"texto": "hola"}).status_code == 403      # sin token ni cuenta


# ---------- analítica: tiempos y resumen ----------
from datetime import datetime, timedelta  # noqa: E402
from sistema import analitica, piloto as piloto_mod  # noqa: E402


def _rep(i, fecha, estado="Pendiente", prioridad="Media", **k):
    return {"id": i, "fecha": fecha, "estado": estado, "prioridad": prioridad, "tipo": "Limpieza",
            "area": "H", "persona": "Sofi", "bucket": "instalaciones", "confianza": 0.9, "revisar": False, **k}


def test_tiempos_de_atencion_y_vencidos():
    ahora = datetime(2026, 12, 18, 12, 0, 0)
    filas = [_rep(1, "2026-12-18 09:00:00", "Atendido", "Alta"),
             _rep(2, "2026-12-18 11:30:00", "Pendiente", "Alta"),
             _rep(3, "2026-12-18 02:00:00", "Pendiente", "Media")]
    hist = [{"reporte_id": 1, "fecha": "2026-12-18 09:10:00", "destino": "En proceso", "evento": "iniciar"},
            {"reporte_id": 1, "fecha": "2026-12-18 09:40:00", "destino": "Atendido", "evento": "terminar"}]
    e = {f["id"]: f for f in analitica.enriquecer(filas, hist, ahora)}
    assert round(e[1]["min_para_iniciar"]) == 10 and round(e[1]["min_para_resolver"]) == 40
    assert e[1]["a_tiempo"] == "Sí"                      # Alta: objetivo 60 min
    assert e[2]["a_tiempo"] == "En tiempo" and not e[2]["vencido"]
    assert e[3]["vencido"]                               # 10 h esperando, objetivo 8 h
    k = analitica.indicadores(list(e.values()))
    assert (k["total"], k["abiertos"], k["atendidos"], k["vencidos"]) == (3, 2, 1, 1)
    texto = " ".join(analitica.resumen_texto(list(e.values()), "hoy"))
    assert "3 reportes de hoy" in texto and "40 min" in texto


def test_filtrar_periodo():
    hoy = datetime.now().strftime("%Y-%m-%d")
    viejo = (datetime.now() - timedelta(days=40)).strftime("%Y-%m-%d")
    fs = [_rep(1, hoy + " 08:00:00"), _rep(2, viejo + " 08:00:00")]
    assert [f["id"] for f in analitica.filtrar_periodo(fs, "hoy")] == [1]
    assert [f["id"] for f in analitica.filtrar_periodo(fs, "mes")] == [1]
    assert len(analitica.filtrar_periodo(fs, "todo")) == 2


def test_exportar_por_periodo_y_fechas():
    cli.post("/api/mensajes", json={"texto": "Leslie: hay basura en el H", "canal": "Radio"})
    hoy = datetime.now().strftime("%Y-%m-%d")
    n_hoy = len(cli.get("/api/exportar/json", params={"periodo": "hoy"}).json())
    assert n_hoy >= 1
    assert cli.get("/api/exportar/json", params={"desde": "2000-01-01", "hasta": "2000-01-02"}).json() == []
    assert len(cli.get("/api/exportar/json", params={"desde": hoy, "hasta": hoy}).json()) == n_hoy
    r = cli.get("/api/exportar/xlsx", params={"periodo": "hoy"})
    assert f'filename="Reportes_{hoy}.xlsx"' in r.headers["content-disposition"]


def test_tablero_y_pantallas():
    d = cli.get("/api/tablero").json()
    assert {"filas", "kpi", "resumen_hoy", "piloto"} <= d.keys()
    assert "espera_min" in d["filas"][0]
    assert cli.get("/").status_code == 200 and cli.get("/hoja").status_code == 200


# ---------- piloto automático ----------
def test_piloto_respaldo_e_informe():
    p = piloto_mod.Piloto(main.svc)
    r = p.respaldo(forzar=True)
    assert r.exists() and r.stat().st_size > 0
    i = p.informe_diario(forzar=True)
    assert i.exists() and i.name.startswith("informe_")
    assert cli.get(f"/api/piloto/informes/{i.name}").status_code == 200
    assert cli.get("/api/piloto/informes/..%2Fprueba.db").status_code == 404
    assert any(e["tipo"] == "informe" for e in p.resumen()["eventos"])


@pytest.mark.parametrize("delta,esperado", [(+0.01, "aceptada"), (-0.20, "rechazada")])
def test_piloto_solo_acepta_redes_igual_de_buenas(monkeypatch, delta, esperado):
    actual = piloto_mod._notas(main.svc.ia)
    red_previa = main.svc.ia

    def entrenar_falso(self, filas, correcciones=None):
        self.metricas = {"examen": {k: v + delta for k, v in actual.items()}}
        self.vec, self.redes = red_previa.vec, red_previa.redes
        return self.metricas
    monkeypatch.setattr(piloto_mod.modelo.Clasificador, "entrenar", entrenar_falso)
    monkeypatch.setattr(piloto_mod.modelo.Clasificador, "guardar", lambda self, ruta=None: None)
    monkeypatch.setattr(piloto_mod.sintetico, "generar", lambda n=0, semilla=7: [])
    p = piloto_mod.Piloto(main.svc)
    assert p.aprendizaje(forzar=True) == esperado
    assert (main.svc.ia is not red_previa) == (esperado == "aceptada")
    main.svc.ia = red_previa

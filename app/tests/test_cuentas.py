"""Pruebas de cuentas, permisos, inicio institucional y formulario.  python -m pytest -q"""
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("APP_DB", str(Path(tempfile.mkdtemp()) / "prueba.db"))
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from sistema import cuentas as cu  # noqa: E402
from sistema.db import DB  # noqa: E402
from sistema.servicio import Servicio  # noqa: E402


@pytest.fixture
def sistema_nuevo(monkeypatch, tmp_path):
    """Un sistema sin cuentas, como recién instalado."""
    db = DB(tmp_path / "nuevo.db")
    c = cu.Cuentas(db)
    c.codigo_inicial = "123456"
    monkeypatch.setattr(main, "cuentas", c)
    monkeypatch.setattr(main, "chat", main.Chat(db))
    monkeypatch.setattr(main, "svc", Servicio(db, main.svc.ia))    # reportes y cuentas en la misma base, como en la vida real
    return c


def cliente():
    return TestClient(main.app)


def entrar(cli, usuario, clave):
    return cli.post("/api/sesion", json={"usuario": usuario, "clave": clave})


# ---------- sin sesión ----------
def test_sin_sesion_no_hay_acceso(sistema_nuevo):
    c = cliente()
    assert c.get("/api/tablero").status_code == 401
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/entrar"
    assert c.get("/entrar").status_code == 200
    assert c.get("/static/ui.css").status_code == 200
    assert c.get("/api/inicial").json()["configurar"] is True


def test_configuracion_inicial(sistema_nuevo):
    c = cliente()
    malo = c.post("/api/inicial", json={"codigo": "000000", "nombre": "Ana", "usuario": "ana", "clave": "clave-segura-1"})
    assert malo.status_code == 400 and "código" in malo.json()["error"]
    ok = c.post("/api/inicial", json={"codigo": "123456", "nombre": "Ana", "usuario": "ana", "clave": "clave-segura-1"})
    assert ok.status_code == 200 and ok.json()["usuario"]["rol"] == "admin"
    assert c.get("/api/yo").json()["nombre"] == "Ana"
    assert c.post("/api/inicial", json={"codigo": "123456", "nombre": "X", "usuario": "x", "clave": "clave-segura-2"}).status_code == 409


def test_contrasenas_se_guardan_con_hash(sistema_nuevo):
    sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    u = sistema_nuevo.por_usuario("leo")
    assert "otra-clave-9" not in u["clave"] and u["clave"].startswith("pbkdf2$")
    with pytest.raises(cu.ErrorCuenta):
        sistema_nuevo.crear("Débil", "debil", "1234")


def test_bloqueo_tras_intentos_fallidos(sistema_nuevo):
    sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    c = cliente()
    for _ in range(5):
        assert entrar(c, "leo", "mala-clave-1").status_code == 400
    r = entrar(c, "leo", "otra-clave-9")
    assert r.status_code == 400 and "Demasiados intentos" in r.json()["error"]


# ---------- roles y administración ----------
def test_admin_da_de_alta_y_permisos_de_equipo(sistema_nuevo):
    sistema_nuevo.crear("Ana", "ana", "clave-segura-1", "admin")
    admin = cliente()
    assert entrar(admin, "ana", "clave-segura-1").status_code == 200
    alta = admin.post("/api/usuarios", json={"nombre": "Rosario López", "usuario": "rosario", "rol": "equipo"}).json()
    enlace = alta["enlace"].split("#invita=")[1]
    assert alta["usuario"]["rol"] == "equipo" and admin.get("/api/usuarios").json()[1]["acceso"] == "invitado"

    ros = cliente()
    assert ros.post("/api/invitacion", json={"enlace": enlace}).json() == {"nombre": "Rosario López", "usuario": "rosario"}
    assert ros.post("/api/invitacion/aceptar", json={"enlace": enlace, "clave": "tres gatos azules"}).status_code == 200
    assert ros.get("/api/usuarios").status_code == 403
    rid = ros.post("/api/ingresar", json={"texto": "falta garrafón en puerta 1", "canal": "Radio"}).json()["id"]
    assert ros.delete(f"/api/reportes/{rid}").status_code == 403
    ros.patch(f"/api/reportes/{rid}", json={"campo": "prioridad", "valor": "Alta"})
    quienes = {h["usuario"] for h in ros.get(f"/api/reportes/{rid}/historial").json()}
    assert "Rosario López" in quienes


def test_cambiar_clave_cierra_otras_sesiones(sistema_nuevo):
    sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    a, b = cliente(), cliente()
    entrar(a, "leo", "otra-clave-9")
    entrar(b, "leo", "otra-clave-9")
    assert a.post("/api/yo/clave", json={"actual": "otra-clave-9", "nueva": "nueva-clave-7"}).status_code == 200
    assert a.get("/api/yo").status_code == 200          # la sesión donde se cambió sigue
    assert b.get("/api/yo").status_code == 401          # las demás se cierran


def test_desactivar_cierra_sesion_y_protege_al_ultimo_admin(sistema_nuevo):
    sistema_nuevo.crear("Ana", "ana", "clave-segura-1", "admin")
    leo = sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    admin, cl = cliente(), cliente()
    entrar(admin, "ana", "clave-segura-1")
    entrar(cl, "leo", "otra-clave-9")
    assert admin.patch(f"/api/usuarios/{leo['id']}", json={"activo": False}).status_code == 200
    assert cl.get("/api/yo").status_code == 401
    yo_id = admin.get("/api/yo").json()["id"]
    assert admin.patch(f"/api/usuarios/{yo_id}", json={"rol": "equipo"}).status_code == 400
    with pytest.raises(cu.ErrorCuenta):
        sistema_nuevo.actualizar(yo_id, rol="equipo")


def test_preferencia_de_tema(sistema_nuevo):
    sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    c = cliente()
    entrar(c, "leo", "otra-clave-9")
    assert c.patch("/api/yo", json={"tema": "oscuro"}).json()["tema"] == "oscuro"
    assert c.patch("/api/yo", json={"tema": "neón"}).status_code == 400


# ---------- inicio institucional ----------
@pytest.fixture
def microsoft(monkeypatch, sistema_nuevo):
    monkeypatch.setenv("MS_CLIENT_ID", "app-123")
    monkeypatch.setenv("MS_CLIENT_SECRET", "secreto")
    monkeypatch.setenv("MS_TENANT", "tenant-abc")
    monkeypatch.setenv("DOMINIOS_PERMITIDOS", "empresa.mx")
    sistema_nuevo.crear("Ana", "ana", "clave-segura-1", "admin")
    return sistema_nuevo


def _vuelta(monkeypatch, correo, **extra):
    c = cliente()
    r = c.get("/auth/microsoft", follow_redirects=False)
    destino = urlparse(r.headers["location"])
    assert destino.netloc == "login.microsoftonline.com" and "/tenant-abc/" in destino.path
    q = parse_qs(destino.query)
    datos = cu.verificar(r.cookies.get(cu.COOKIE_OIDC) or c.cookies.get(cu.COOKIE_OIDC))
    reclamos = {"aud": "app-123", "nonce": datos["n"], "exp": time.time() + 300,
                "iss": "https://login.microsoftonline.com/tenant-abc/v2.0", "email": correo, "oid": "id-de-" + correo, "name": "Sofía Ruiz", **extra}
    monkeypatch.setattr(cu, "intercambiar_codigo", lambda prov, code, uri: reclamos)
    return c, c.get("/auth/microsoft/callback", params={"code": "x", "state": q["state"][0]}, follow_redirects=False)


def test_microsoft_crea_cuenta_de_equipo(monkeypatch, microsoft):
    assert cliente().get("/api/inicial").json()["proveedores"] == [{"id": "microsoft", "nombre": "Microsoft"}]
    c, r = _vuelta(monkeypatch, "sofia@empresa.mx")
    assert r.status_code == 303 and r.headers["location"] == "/"
    yo = c.get("/api/yo").json()
    assert (yo["nombre"], yo["rol"], yo["origen"]) == ("Sofía Ruiz", "equipo", "microsoft")


@pytest.mark.parametrize("correo,extra", [("intruso@otra.com", {}),
                                          ("sofia@empresa.mx", {"iss": "https://login.microsoftonline.com/otro/v2.0"}),
                                          ("sofia@empresa.mx", {"aud": "otra-app"})])
def test_microsoft_rechaza_identidades_ajenas(monkeypatch, microsoft, correo, extra):
    c, r = _vuelta(monkeypatch, correo, **extra)
    assert r.headers["location"].startswith("/entrar?error=")
    assert c.get("/api/yo").status_code == 401


def test_estado_falso_se_rechaza(monkeypatch, microsoft):
    c = cliente()
    c.get("/auth/microsoft", follow_redirects=False)
    r = c.get("/auth/microsoft/callback", params={"code": "x", "state": "inventado"}, follow_redirects=False)
    assert "expir" in r.headers["location"] or "error" in r.headers["location"]


def test_sin_alta_automatica_solo_entran_dados_de_alta(monkeypatch, microsoft):
    monkeypatch.setenv("ALTA_AUTOMATICA", "0")
    _, r = _vuelta(monkeypatch, "nuevo@empresa.mx")
    assert "error" in r.headers["location"]
    microsoft.crear("Nuevo", "nuevo", None, "equipo", "nuevo@empresa.mx")
    c, r = _vuelta(monkeypatch, "nuevo@empresa.mx")
    assert r.headers["location"] == "/" and c.get("/api/yo").json()["usuario"] == "nuevo"


# ---------- formulario ----------
def test_campos_elegidos_mandan_sobre_la_ia(sistema_nuevo):
    sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    c = cliente()
    entrar(c, "leo", "otra-clave-9")
    r = c.post("/api/ingresar", json={"texto": "ya no hay agua", "canal": "Radio",
                                      "elegidos": {"area": "Puerta 1", "persona": "Leslie"}}).json()
    assert (r["tipo"], r["area"], r["persona"]) == ("Falta garrafón", "Puerta 1", "Leslie")
    assert not r["revisar"] and r["estado"] == "Pendiente"
    d = c.get(f"/api/reportes/{r['id']}").json()
    assert d["historial"][0]["usuario"] == "Leo" and "tipo" in d["ia"]
    assert c.post("/api/ingresar", json={"texto": "hola", "elegidos": {"area": "Marte"}}).status_code == 400

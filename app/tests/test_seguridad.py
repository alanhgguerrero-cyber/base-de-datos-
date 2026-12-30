"""Ataques de prueba: lo que intentaría alguien de fuera (o de dentro) y lo que el sistema debe contestar."""
import base64
import io
import json
import sqlite3
import gzip
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from conftest import ITER_REAL
from fastapi.testclient import TestClient
from test_cuentas import _vuelta, cliente, entrar, microsoft, sistema_nuevo  # noqa: F401

import main
from sistema import cuentas as cu
from sistema import respaldo
from sistema import seguridad as sg
from sistema.db import DB

CLAVE = "clave-segura-1"
WIN = {"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"}
CEL = {"user-agent": "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36"}


@pytest.fixture
def ana(sistema_nuevo):  # noqa: F811
    """Un administrador y una persona del equipo, con la sesión del administrador abierta."""
    sistema_nuevo.crear("Ana", "ana", CLAVE, "admin")
    sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    c = cliente()
    c.headers.update(WIN)
    assert entrar(c, "ana", CLAVE).status_code == 200
    return c


def con_dos_pasos(c, clave=CLAVE):
    e = c.post("/api/yo/dos-pasos", json={"clave": clave}).json()
    r = c.post("/api/yo/dos-pasos/activar", json={"pendiente": e["pendiente"], "codigo": sg.codigo_actual(e["llave"])})
    assert r.status_code == 200, r.text
    return e["llave"], r.json()["codigos"]


def siguiente(llave):
    return sg.codigo_actual(llave, time.time() + 30)          # el de ahora ya se gastó al activarla


# ---------- puertas ----------
def test_nada_se_abre_sin_entrar(ana):
    """Recorre TODAS las rutas del programa: sin sesión solo contestan las públicas."""
    fuera, publicas = cliente(), main.PUBLICAS | {"/", "/hoja"}
    vistas = 0
    for r in main.app.routes:
        for m in getattr(r, "methods", None) or ():
            if r.path in publicas or r.path.startswith(main.CARPETAS_PUBLICAS) or m in ("HEAD", "OPTIONS"):
                continue
            ruta = r.path.replace("{uid}", "1").replace("{rid}", "1").replace("{sid}", "1").replace("{fmt}", "xlsx")
            assert fuera.request(m, ruta, json={}).status_code == 401, (m, ruta)
            vistas += 1
    assert vistas > 50


def test_solo_un_administrador_administra(ana):
    leo = cliente()
    entrar(leo, "leo", "otra-clave-9")
    for m, ruta in (("GET", "/api/usuarios"), ("POST", "/api/usuarios"), ("PATCH", "/api/usuarios/2"), ("POST", "/api/usuarios/1/enlace"),
                    ("DELETE", "/api/usuarios/1/dos-pasos"), ("DELETE", "/api/usuarios/1/sesiones"), ("GET", "/api/accesos"), ("POST", "/api/respaldo")):
        assert leo.request(m, ruta, json={"rol": "admin", "nombre": "x", "usuario": "xxx"}).status_code == 403, ruta
    assert leo.patch("/api/yo", json={"rol": "admin", "nombre": "Leo"}).json()["rol"] == "equipo"


def test_el_mapa_de_la_api_no_se_publica(ana):
    assert [ana.get(x).status_code for x in ("/docs", "/redoc", "/openapi.json", "/api/docs")] == [404] * 4


@pytest.mark.parametrize("ruta", ["/static/../main.py", "/static/..%2fmain.py", "/static/%2e%2e/datos/secreto.key", "/static/....//main.py"])
def test_no_se_leen_archivos_del_servidor(ana, ruta):
    r = ana.get(ruta)
    assert r.status_code in (404, 405) and "import" not in r.text


def test_cabeceras_que_protegen_al_navegador(ana):
    h = ana.get("/").headers
    assert "script-src 'self'" in h["content-security-policy"] and "unsafe-eval" not in h["content-security-policy"]
    assert h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff" and "camera=()" in h["permissions-policy"]
    assert "strict-transport-security" not in h
    segura = TestClient(main.app, base_url="https://testserver")
    r = entrar(segura, "ana", CLAVE)
    galleta = r.headers["set-cookie"]
    assert galleta.startswith("__Host-rep_sesion=") and all(x in galleta for x in ("Secure", "HttpOnly", "SameSite=lax", "Path=/"))
    assert "strict-transport-security" in r.headers and segura.get("/api/yo").status_code == 200


def test_las_paginas_no_traen_codigo_incrustado():
    """La política del navegador solo deja correr los archivos .js propios: un <script> metido en un mensaje no se ejecuta."""
    import re
    for p in (main.AQUI / "static").glob("*.html"):
        t = p.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)|\son\w+=|javascript:", t), p.name


# ---------- órdenes desde otra página ----------
@pytest.mark.parametrize("cab", [{"sec-fetch-site": "cross-site"}, {"sec-fetch-site": "same-site"}, {"origin": "https://malo.example"}, {"origin": "null"}])
def test_otra_pagina_no_puede_dar_ordenes(ana, cab):
    assert ana.post("/api/ingresar", json={"texto": "falta agua"}, headers=cab).status_code == 403
    assert ana.get("/api/tablero", headers=cab).status_code == 200
    assert ana.post("/api/ingresar", json={"texto": "falta agua"}, headers={"sec-fetch-site": "same-origin", "origin": "http://testserver"}).status_code == 200


# ---------- adivinar contraseñas ----------
@pytest.mark.parametrize("mala", ["corta-1", "1234567890", "password123", "Contraseña2026", "aaaaaaaaaaaa", "abcdefghijkl", "Qwertyuiop1", "rosario2026", "x" * 201])
def test_contrasenas_que_no_se_aceptan(sistema_nuevo, mala):  # noqa: F811
    with pytest.raises(cu.ErrorCuenta):
        sistema_nuevo.crear("Rosario López", "rosario", mala)


@pytest.mark.parametrize("buena", ["tres gatos azules", "café con pan 7", "Zx81!pqRt0", "rosario come mangos"])
def test_contrasenas_que_si(sistema_nuevo, buena):  # noqa: F811
    sistema_nuevo.crear("Rosario López", "rosario", buena)


def test_la_huella_es_fuerte_y_se_actualiza_sola(monkeypatch, sistema_nuevo):  # noqa: F811
    assert ITER_REAL >= 600_000
    u = sistema_nuevo.crear("Leo", "leo", "otra-clave-9")
    monkeypatch.setattr(sg, "ITER", 2000)
    assert sg.anticuada(sistema_nuevo.por_id(u["id"])["clave"])
    assert entrar(cliente(), "leo", "otra-clave-9").status_code == 200
    assert sistema_nuevo.por_id(u["id"])["clave"].startswith("pbkdf2$2000$")
    assert entrar(cliente(), "leo", "otra-clave-9").status_code == 200


def test_no_se_puede_saber_que_cuentas_existen(monkeypatch, ana):
    monkeypatch.setattr(sg, "ITER", 60_000)
    main.cuentas.poner_clave(2, "otra-clave-99")
    a, b = cliente(), cliente()

    def mide(c, u):
        t = time.perf_counter()
        r = entrar(c, u, "no-es-esta-1")
        return r.json()["error"], time.perf_counter() - t
    (m1, _), (m2, _) = mide(a, "leo"), mide(b, "nadie")
    t1, t2 = min(mide(a, "leo")[1] for _ in range(3)), min(mide(b, "nadie")[1] for _ in range(3))
    assert m1 == m2 and 0.4 < t1 / t2 < 2.5


def test_mentir_sobre_la_direccion_no_salta_el_limite(ana):
    c = cliente()
    rs = [c.post("/api/sesion", json={"usuario": "leo", "clave": f"mala-{i}-xyz"}, headers={"x-forwarded-for": f"9.9.9.{i}", "cf-connecting-ip": f"8.8.8.{i}"}) for i in range(7)]
    assert "Demasiados" in rs[-1].json()["error"]


def test_probar_muchas_cuentas_desde_un_lugar_se_frena(ana):
    c = cliente()
    ultimo = [entrar(c, f"persona{i}", "clave-comun-1").json()["error"] for i in range(45)][-1]
    assert "Demasiados" in ultimo
    main.cuentas.limitador.fallos.update({f"u:x{i}": [0.0] for i in range(6000)})
    main.cuentas.limitador.fallo("otra")
    assert len(main.cuentas.limitador.fallos) < 200


def test_un_extrano_no_deja_fuera_a_la_persona(ana):
    """25 fallos contra una cuenta desde muchos lugares la bloquean, menos desde donde ella ya entró."""
    entrar(cliente(), "leo", "otra-clave-9")
    main.cuentas.limitador.fallos["u:leo"] = [time.time()] * 30
    with pytest.raises(cu.ErrorCuenta, match="Demasiados"):
        main.cuentas.entrar("leo", "otra-clave-9", "7.7.7.7")
    assert entrar(cliente(), "leo", "otra-clave-9").status_code == 200


def test_cambiar_la_contrasena_tambien_tiene_limite(ana):
    for i in range(5):
        assert ana.post("/api/yo/clave", json={"actual": f"no-{i}", "nueva": "nueva-clave-7"}).status_code == 400
    r = ana.post("/api/yo/clave", json={"actual": CLAVE, "nueva": "nueva-clave-7"})
    assert "Demasiados" in r.json()["error"]


# ---------- sesiones ----------
def test_salir_anula_la_sesion_de_verdad(ana):
    robada = ana.cookies.get(cu.COOKIE)
    ladron = cliente()
    ladron.cookies.set(cu.COOKIE, robada)
    assert ladron.get("/api/yo").status_code == 200
    ana.delete("/api/sesion")
    assert ladron.get("/api/yo").status_code == 401


def test_la_base_robada_no_da_sesiones(ana):
    t = main.svc.db._q("SELECT token FROM sesiones").fetchone()["token"]
    c = cliente()
    for v in (t, "x" * 500, "é", ".", ""):
        c.cookies.clear()
        r = c.get("/api/yo", headers={"cookie": f"{cu.COOKIE}={v}".encode("latin-1")})
        assert r.status_code == 401
    assert ana.cookies.get(cu.COOKIE) != t


def test_ver_y_cerrar_mis_sesiones(ana):
    cel = cliente()
    cel.headers.update(CEL)
    entrar(cel, "ana", CLAVE)
    leo = cliente()
    entrar(leo, "leo", "otra-clave-9")
    ss = ana.get("/api/yo/seguridad").json()["sesiones"]
    assert {(s["dispositivo"], s["actual"]) for s in ss} == {("Chrome en Windows", True), ("Chrome en Android", False)}
    otra = next(s["id"] for s in ss if not s["actual"])
    assert leo.delete(f"/api/yo/sesiones/{otra}").json()["cerradas"] == 0       # nadie cierra las de otra persona
    assert cel.get("/api/yo").status_code == 200
    assert ana.delete(f"/api/yo/sesiones/{otra}").json()["cerradas"] == 1
    assert cel.get("/api/yo").status_code == 401 and ana.get("/api/yo").status_code == 200


def test_las_sesiones_vencen(ana, monkeypatch):
    ahora = time.time()
    c = cliente()
    c.post("/api/sesion", json={"usuario": "leo", "clave": "otra-clave-9", "recordar": True})
    monkeypatch.setattr(cu.time, "time", lambda: ahora + 13 * 3600)
    assert ana.get("/api/yo").status_code == 401 and c.get("/api/yo").status_code == 200       # sin «recordar», 12 horas
    monkeypatch.setattr(cu.time, "time", lambda: ahora + 6 * 86400)
    assert c.get("/api/yo").status_code == 200                                                  # usarla la mantiene viva…
    monkeypatch.setattr(cu.time, "time", lambda: ahora + 14 * 86400)
    assert c.get("/api/yo").status_code == 401                                                  # …una semana sin usarla la cierra


def test_avisa_si_entran_desde_un_equipo_nuevo(ana):
    assert ana.get("/api/tablero").json()["aviso_acceso"] is None
    cel = cliente()
    cel.headers.update(CEL)
    entrar(cel, "ana", CLAVE)
    assert ana.get("/api/tablero").json()["aviso_acceso"]["dispositivo"] == "Chrome en Android"
    ana.post("/api/yo/reconocer")
    assert ana.get("/api/tablero").json()["aviso_acceso"] is None


# ---------- enlaces de invitación ----------
def invitar(admin, uid=2):
    return admin.post(f"/api/usuarios/{uid}/enlace").json()["enlace"].split("#invita=")[1]


def test_el_enlace_sirve_una_sola_vez(ana):
    leo = cliente()
    entrar(leo, "leo", "otra-clave-9")
    viejo, t = invitar(ana), invitar(ana)
    assert leo.get("/api/yo").status_code == 401 and entrar(cliente(), "leo", "otra-clave-9").status_code == 400   # lo anterior deja de servir
    c = cliente()
    assert c.post("/api/invitacion/aceptar", json={"enlace": viejo, "clave": "tres gatos azules"}).status_code == 400
    assert c.post("/api/invitacion/aceptar", json={"enlace": t, "clave": "12345"}).status_code == 400               # una débil no lo gasta
    assert c.post("/api/invitacion/aceptar", json={"enlace": t, "clave": "tres gatos azules"}).status_code == 200
    assert c.get("/api/yo").json()["usuario"] == "leo"
    assert cliente().post("/api/invitacion/aceptar", json={"enlace": t, "clave": "cuatro gatos rojos"}).status_code == 400
    assert t not in json.dumps([dict(f) for f in main.svc.db._q("SELECT * FROM invitaciones").fetchall()])


def test_el_enlace_vence_y_no_sirve_si_la_cuenta_se_desactiva(ana, monkeypatch):
    t = invitar(ana)
    real = time.time()
    monkeypatch.setattr(cu.time, "time", lambda: real + 73 * 3600)
    assert cliente().post("/api/invitacion", json={"enlace": t}).status_code == 400
    monkeypatch.setattr(cu.time, "time", lambda: real)
    assert cliente().post("/api/invitacion", json={"enlace": t}).status_code == 200
    ana.patch("/api/usuarios/2", json={"activo": False})
    assert cliente().post("/api/invitacion", json={"enlace": t}).status_code == 400


def test_adivinar_enlaces_se_frena(ana):
    c = cliente()
    rs = [c.post("/api/invitacion", json={"enlace": f"inventado{i}"}).json()["error"] for i in range(22)]
    assert "Demasiados" in rs[-1]


# ---------- dos pasos ----------
def test_dos_pasos_con_los_ejemplos_oficiales():
    llave = base64.b32encode(b"12345678901234567890").decode()       # RFC 6238, apéndice B
    assert [sg.codigo_actual(llave, t) for t in (59, 1111111109, 20000000000)] == ["287082", "081804", "353130"]
    assert sg.descifrar_llave(sg.cifrar_llave(llave)) == llave


def test_con_dos_pasos_la_contrasena_no_basta(ana):
    llave, respaldos = con_dos_pasos(ana)
    c = cliente()
    r = entrar(c, "ana", CLAVE)
    assert r.json() == {"pide_codigo": True} and "set-cookie" not in r.headers and c.get("/api/yo").status_code == 401

    def con(codigo, clave=CLAVE):
        return cliente().post("/api/sesion", json={"usuario": "ana", "clave": clave, "codigo": codigo})
    assert "contraseña" in con(siguiente(llave), "mala-clave-1").json()["error"]                  # el código no confirma nada solo
    assert con("000000").status_code == 400
    bueno = siguiente(llave)
    assert con(bueno).status_code == 200 and con(bueno).status_code == 400                        # el mismo código no sirve dos veces
    assert con(respaldos[0].upper().replace("-", " ")).status_code == 200 and con(respaldos[0]).status_code == 400
    assert ana.get("/api/yo/seguridad").json()["respaldos"] == 7
    guardado = main.cuentas.por_id(1)
    assert llave not in str(guardado) and respaldos[1] not in str(guardado)


def test_adivinar_el_codigo_se_frena(ana):
    con_dos_pasos(ana)
    c = cliente()
    rs = [c.post("/api/sesion", json={"usuario": "ana", "clave": CLAVE, "codigo": f"{i:06d}"}).json()["error"] for i in range(6)]
    assert "Demasiados" in rs[-1]


def test_dos_pasos_se_quita_con_contrasena_o_por_un_administrador(ana):
    con_dos_pasos(ana)
    assert ana.post("/api/yo/dos-pasos/quitar", json={"clave": "no-es-esta-1"}).status_code == 400
    assert ana.post("/api/yo/dos-pasos/quitar", json={"clave": CLAVE}).status_code == 200
    leo = cliente()
    entrar(leo, "leo", "otra-clave-9")
    con_dos_pasos(leo, "otra-clave-9")
    assert ana.delete("/api/usuarios/2/dos-pasos").status_code == 200
    assert leo.get("/api/yo").status_code == 401 and entrar(leo, "leo", "otra-clave-9").json()["usuario"]["dos_pasos"] is False


def test_una_llave_de_otra_persona_no_se_activa(ana):
    e = ana.post("/api/yo/dos-pasos", json={"clave": CLAVE}).json()
    leo = cliente()
    entrar(leo, "leo", "otra-clave-9")
    assert leo.post("/api/yo/dos-pasos/activar", json={"pendiente": e["pendiente"], "codigo": sg.codigo_actual(e["llave"])}).status_code == 400


def test_con_enlace_nuevo_siguen_pidiendose_los_dos_pasos(ana):
    leo = cliente()
    entrar(leo, "leo", "otra-clave-9")
    con_dos_pasos(leo, "otra-clave-9")
    c = cliente()
    r = c.post("/api/invitacion/aceptar", json={"enlace": invitar(ana), "clave": "tres gatos azules"})
    assert r.json()["entrar"] is True and c.get("/api/yo").status_code == 401


def test_quien_debe_activarla_no_usa_nada_antes(ana, monkeypatch):
    monkeypatch.setenv("EXIGIR_DOS_PASOS", "admin")
    assert ana.get("/api/tablero").status_code == 403 and ana.get("/api/exportar/csv").status_code == 403
    assert ana.get("/", follow_redirects=False).headers["location"] == "/entrar"
    assert ana.get("/entrar", follow_redirects=False).status_code == 200 and ana.get("/api/inicial").json()["falta_dos_pasos"] is True
    leo = cliente()
    entrar(leo, "leo", "otra-clave-9")
    assert leo.get("/api/tablero").status_code == 200
    con_dos_pasos(ana)
    assert ana.get("/api/tablero").status_code == 200
    assert ana.post("/api/yo/dos-pasos/quitar", json={"clave": CLAVE}).status_code == 400


# ---------- cuenta institucional ----------
@pytest.mark.parametrize("tenant", ["", "common", "organizations", "consumers"])
def test_microsoft_sin_organizacion_no_se_ofrece(monkeypatch, microsoft, tenant):  # noqa: F811
    monkeypatch.setenv("MS_TENANT", tenant)
    assert cliente().get("/api/inicial").json()["proveedores"] == []


def test_google_sin_dominio_no_se_ofrece_y_con_dominio_lo_exige(monkeypatch, sistema_nuevo):  # noqa: F811
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "g")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "s")
    assert "google" not in cu.proveedores()
    monkeypatch.setenv("GOOGLE_DOMINIO", "empresa.mx")
    c = {"aud": "g", "nonce": "n", "exp": time.time() + 60, "iss": "https://accounts.google.com", "email": "a@empresa.mx", "email_verified": True, "sub": "1"}
    with pytest.raises(cu.ErrorCuenta):
        cu.validar_identidad("google", c, "n")                       # una cuenta personal con ese correo no es de la organización
    assert cu.validar_identidad("google", {**c, "hd": "empresa.mx"}, "n") == ("a@empresa.mx", "a", "google:1")


def test_un_correo_reasignado_no_hereda_la_cuenta(monkeypatch, microsoft):  # noqa: F811
    c, _ = _vuelta(monkeypatch, "sofia@empresa.mx", oid="persona-1")
    assert c.get("/api/yo").status_code == 200
    c, r = _vuelta(monkeypatch, "sofia@empresa.mx", oid="persona-2")
    assert "error" in r.headers["location"] and c.get("/api/yo").status_code == 401
    c, _ = _vuelta(monkeypatch, "sofia.ruiz@empresa.mx", oid="persona-1")          # si le cambian el correo, sigue siendo ella
    assert c.get("/api/yo").json()["usuario"] == "sofia@empresa.mx"


# ---------- tirar el servidor ----------
def test_envios_enormes_se_cortan(ana):
    assert ana.post("/api/ingresar", content=b"x" * (5 * 1024 * 1024)).status_code == 413
    assert cliente().post("/api/sesion", content=(b"x" * 1024 * 1024 for _ in range(6))).status_code == 413      # sin decir cuánto pesa
    assert ana.post("/api/importar", content=b"x" * (12 * 1024 * 1024)).status_code == 413


def test_un_excel_bomba_no_se_abre(ana):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        with z.open("xl/worksheets/sheet1.xml", "w", force_zip64=True) as f:
            for _ in range(200):
                f.write(b"0" * 1024 * 1024)
    assert len(b.getvalue()) < 1024 * 1024
    from sistema import importar
    with pytest.raises(importar.ErrorImportar, match="demasiado grande"):
        importar.leer("bomba.xlsx", b.getvalue())


# ---------- bitácora, respaldos y recuperación ----------
def test_queda_anotado_quien_entro_y_los_intentos(ana):
    entrar(cliente(), "leo", "mala-clave-1")
    entrar(cliente(), "mi-contraseña-secreta", "x")
    invitar(ana)
    xs = ana.get("/api/accesos").json()
    assert {("entro", "Ana"), ("fallo", "Leo"), ("fallo", None), ("enlace", "Leo")} <= {(x["evento"], x["nombre"]) for x in xs}
    assert "secreta" not in json.dumps(xs, ensure_ascii=False)
    assert "Leo" not in {x["nombre"] for x in ana.get("/api/yo/seguridad").json()["accesos"]}


def test_la_copia_descargada_no_sirve_para_entrar(ana, tmp_path):
    con_dos_pasos(ana)
    assert ana.post("/api/respaldo", json={"clave": "no-es-esta-1"}).status_code == 400
    r = ana.post("/api/respaldo", json={"clave": CLAVE})
    crudo = gzip.decompress(r.content)
    (tmp_path / "c.db").write_bytes(crudo)
    cx = sqlite3.connect(tmp_path / "c.db")
    assert cx.execute("SELECT clave, llave2, respaldo2 FROM usuarios").fetchall() == [("", "", "")] * 2
    assert cx.execute("SELECT COUNT(*) FROM sesiones").fetchone()[0] == 0 and b"pbkdf2$" not in crudo


def test_respaldar_y_regresar(ana, tmp_path):
    ana.post("/api/ingresar", json={"texto": "falta garrafón en puerta 1"})
    copia, base = tmp_path / "hora_10.db.gz", tmp_path / "reportes.db"
    n = respaldo.copiar(main.svc.db, copia)
    DB(base).cx.close()
    assert respaldo.restaurar(copia, base)[0] == n == 1 and len(DB(base).listar()) == 1
    copia.write_bytes(copia.read_bytes()[:-200])
    with pytest.raises((OSError, EOFError, sqlite3.DatabaseError)):
        respaldo.restaurar(copia, base)
    assert len(DB(base).listar()) == 1                       # una copia dañada no toca lo que hay


def test_recuperar_al_unico_administrador_desde_la_terminal(tmp_path):
    import os
    amb = {**os.environ, "APP_DB": str(tmp_path / "t.db"), "APP_URL": "https://ejemplo.mx"}
    c = cu.Cuentas(DB(tmp_path / "t.db"))
    c.crear("Ana", "ana", CLAVE, "admin")

    def t(*a):
        return subprocess.run([sys.executable, "-m", "sistema.cuentas", *a], cwd=Path(main.__file__).parent, env=amb, capture_output=True, text=True, encoding="utf-8")
    assert "ana" in t("lista").stdout
    token = t("enlace", "ana", "--sin-dos-pasos").stdout.split("#invita=")[1].strip()
    assert c.de_enlace(token)["usuario"] == "ana"
    assert t("enlace", "nadie").returncode == 1 and t().returncode == 2


def test_reenviar_tras_un_corte_no_duplica(ana):
    """El celular guarda el reporte sin conexión y lo reenvía: si el primero sí llegó, no se registra dos veces."""
    c = ana[0] if isinstance(ana, tuple) else ana
    m = {"texto": "No hay agua en la entrada, urge", "canal": "Radio", "elegidos": {"tipo": "Limpieza"}, "externo_id": "abc123"}
    a, b = c.post("/api/ingresar", json=m).json(), c.post("/api/ingresar", json=m).json()
    assert a["id"] == b["id"] and b["repetido"]
    assert c.post("/api/ingresar", json={**m, "externo_id": "otro"}).json()["id"] != a["id"]

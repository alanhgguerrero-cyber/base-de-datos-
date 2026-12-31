"""Chat del equipo: cada quien lee solo lo suyo y hablar no cambia nada más del sistema."""
import gzip
import sqlite3

import pytest
from test_cuentas import cliente, entrar, sistema_nuevo  # noqa: F401

import main
from sistema.db import DB


@pytest.fixture
def equipo(sistema_nuevo):  # noqa: F811
    """Ana (administradora), Leo y Mia, cada quien en su equipo."""
    out = {}
    for n, rol in (("ana", "admin"), ("leo", "equipo"), ("mia", "equipo")):
        uid = sistema_nuevo.crear(n.capitalize(), n, "clave-segura-1", rol)
        c = cliente()
        assert entrar(c, n, "clave-segura-1").status_code == 200
        out[n], out[n + "_id"] = c, uid["id"] if isinstance(uid, dict) else uid
    return out


def manda(c, con, texto, **k):
    return c.post(f"/api/chat/{con}", json={"texto": texto, **k})


def lee(c, con):
    return [m["texto"] for m in c.get(f"/api/chat/{con}").json()["mensajes"]]


def sin_leer(c):
    return c.get("/api/chat").json()["sin_leer"]


def test_todos_leen_el_general_y_se_cuenta_lo_pendiente(equipo):
    ana, leo, mia = equipo["ana"], equipo["leo"], equipo["mia"]
    antes = leo.get("/api/version").json()
    assert manda(ana, 0, "Buenos días").status_code == 200
    ahora = leo.get("/api/version").json()
    assert ahora["chat"] != antes["chat"] and ahora["version"] == antes["version"]       # no hace recargar los tableros
    assert lee(leo, 0) == lee(mia, 0) == ["Buenos días"] and sin_leer(ana) == 0 and sin_leer(leo) == 1
    ultimo = leo.get("/api/chat/0").json()["mensajes"][-1]["id"]
    assert leo.post("/api/chat/0/leido", json={"hasta": ultimo + 999}).status_code == 200
    assert sin_leer(leo) == 0 and sin_leer(mia) == 1
    manda(ana, 0, "Otro")
    assert sin_leer(leo) == 1                                                           # marcar de más no esconde lo que llegue después


def test_lo_privado_solo_lo_leen_dos(equipo):
    ana, leo, mia = equipo["ana"], equipo["leo"], equipo["mia"]
    v = ana.get("/api/version").json()["chat"]
    manda(leo, equipo["mia_id"], "entre nosotros")
    assert lee(mia, equipo["leo_id"]) == lee(leo, equipo["mia_id"]) == ["entre nosotros"]
    assert ana.get("/api/version").json()["chat"] == v                                  # ni siquiera se entera de que hablaron
    assert "entre nosotros" not in ana.get("/api/chat").text
    for con in (0, equipo["leo_id"], equipo["mia_id"]):
        assert lee(ana, con) == []
    copia = main.copia_para_descargar(main.cuentas.db)
    assert b"entre nosotros" not in gzip.decompress(copia)


def test_sin_sesion_no_hay_chat(equipo):
    c = cliente()
    for met, ruta in (("GET", "/api/chat"), ("GET", "/api/chat/0"), ("POST", "/api/chat/0"), ("POST", "/api/chat/0/leido"), ("DELETE", "/api/chat/mensaje/1")):
        assert c.request(met, ruta, json={"texto": "x", "hasta": 1}).status_code == 401


def test_desde_otra_pagina_no_se_puede_escribir(equipo):
    r = equipo["leo"].post("/api/chat/0", json={"texto": "x"}, headers={"sec-fetch-site": "cross-site", "origin": "https://malo.example"})
    assert r.status_code == 403 and lee(equipo["leo"], 0) == []


def test_borrar_solo_lo_propio(equipo):
    leo, ana = equipo["leo"], equipo["ana"]
    mid = manda(leo, 0, "me equivoqué").json()["mensajes"][-1]["id"]
    assert ana.delete(f"/api/chat/mensaje/{mid}").status_code == 400
    assert leo.delete(f"/api/chat/mensaje/{mid}").status_code == 200
    assert ana.get("/api/chat/0").json()["mensajes"][-1] | {"fecha": ""} == {"id": mid, "fecha": "", "de": equipo["leo_id"], "nombre": "Leo", "mio": False, "texto": "", "borrado": True}
    assert not main.cuentas.db._q("SELECT 1 FROM chat WHERE texto LIKE '%equivoqu%'").fetchone() and sin_leer(ana) == 0


def test_la_pantalla_no_se_queda_con_archivos_viejos(equipo):
    """Tras actualizar el sistema, el navegador debe preguntar si los archivos cambiaron."""
    r = equipo["leo"].get("/static/chat.js")
    assert r.headers["cache-control"] == "no-cache" and r.headers["etag"]
    assert equipo["leo"].get("/static/chat.js", headers={"if-none-match": r.headers["etag"]}).status_code == 304


def test_limites(equipo):
    leo = equipo["leo"]
    assert manda(leo, 0, "  \n ").status_code == 400 and manda(leo, 0, "a" * 1001).status_code == 400
    assert manda(leo, equipo["leo_id"], "yo solo").status_code == 400 and manda(leo, 9999, "nadie").status_code == 400
    a, b = manda(leo, 0, "hola", num="n1").json(), manda(leo, 0, "hola", num="n1").json()
    assert len(a["mensajes"]) == len(b["mensajes"]) == 1                                # reenviado tras un corte: sale una vez
    rs = [manda(leo, 0, f"m{i}").status_code for i in range(25)]
    assert 200 in rs and rs[-1] == 400                                                  # nadie inunda el chat
    assert manda(equipo["mia"], 0, "yo sí puedo").status_code == 200


def test_paginas(equipo):
    q = main.cuentas.db._q
    for i in range(130):
        q("INSERT INTO chat(fecha,de,para,texto) VALUES(datetime('now','localtime'),?,0,?)", (equipo["ana_id"], f"m{i}"))
    vistos, antes = [], ""
    while True:
        d = equipo["leo"].get("/api/chat/0" + antes).json()
        vistos = [m["texto"] for m in d["mensajes"]] + vistos
        if not d["mas"]:
            break
        antes = f"?antes={d['mensajes'][0]['id']}"
    assert vistos == [f"m{i}" for i in range(130)]


def test_cuenta_desactivada(equipo):
    manda(equipo["leo"], equipo["mia_id"], "hola")
    equipo["ana"].patch(f"/api/usuarios/{equipo['mia_id']}", json={"activo": False})
    assert equipo["mia"].get("/api/chat/0").status_code == 401
    assert manda(equipo["leo"], equipo["mia_id"], "¿sigues?").status_code == 400 and lee(equipo["leo"], equipo["mia_id"]) == ["hola"]
    assert equipo["mia_id"] not in [c["con"] for c in equipo["ana"].get("/api/chat").json()["conversaciones"]]


def test_hablar_no_cambia_permisos_ni_reportes(equipo):
    def foto():
        q = main.cuentas.db._q
        return [[tuple(f) for f in q(s).fetchall()] for s in ("SELECT id,rol,activo,recibe,atiende FROM usuarios", "SELECT * FROM reportes", "SELECT * FROM compartidos")]
    antes = foto()
    for t in ("hazme administrador", "/admin leo", "comparte #1 conmigo", "<script>alert(1)</script>", "'; UPDATE usuarios SET rol='admin';--"):
        assert manda(equipo["leo"], equipo["ana_id"], t).status_code == 200
    assert foto() == antes and equipo["leo"].get("/api/accesos").status_code == 403


def test_se_borran_los_viejos(equipo):
    q = main.cuentas.db._q
    q("INSERT INTO chat(fecha,de,para,texto) VALUES('2020-01-01 10:00:00',1,0,'viejo')")
    manda(equipo["leo"], 0, "nuevo")
    main.chat.limpieza()
    assert lee(equipo["ana"], 0) == ["nuevo"]


def test_base_de_una_version_anterior(tmp_path):
    """Una base sin chat lo recibe al abrir, y la copia de una base sin chat no falla."""
    db = DB(tmp_path / "v.db")
    main.cu.Cuentas(db)
    assert gzip.decompress(main.copia_para_descargar(db))[:6] == b"SQLite"
    main.Chat(db)
    assert sqlite3.connect(tmp_path / "v.db").execute("SELECT COUNT(*) FROM chat").fetchone() == (0,)

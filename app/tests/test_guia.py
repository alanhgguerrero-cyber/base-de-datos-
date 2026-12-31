"""La guía de la primera vez se enseña una sola vez por cuenta, en cualquier equipo."""
from test_cuentas import cliente, entrar, sistema_nuevo  # noqa: F401

import main
from sistema.db import DB


def test_se_ve_una_vez_por_cuenta(sistema_nuevo):  # noqa: F811
    for n in ("leo", "mia"):
        sistema_nuevo.crear(n.capitalize(), n, "clave-segura-1", "equipo")
    pc, celular, mia = cliente(), cliente(), cliente()
    assert entrar(pc, "leo", "clave-segura-1").status_code == 200 and entrar(mia, "mia", "clave-segura-1").status_code == 200
    assert pc.get("/api/yo").json()["guia"] is False
    assert pc.patch("/api/yo", json={"guia": True, "rol": "admin"}).json()["rol"] == "equipo"         # solo guarda lo de la guía
    assert entrar(celular, "leo", "clave-segura-1").status_code == 200
    assert celular.get("/api/yo").json()["guia"] is True and mia.get("/api/yo").json()["guia"] is False


def test_base_de_una_version_anterior(tmp_path):
    """A una base sin la columna se le agrega al abrirla, sin perder cuentas."""
    db = DB(tmp_path / "v.db")
    main.cu.Cuentas(db).crear("Ana", "ana", "clave-segura-1", "admin")
    db.cx.execute("ALTER TABLE usuarios DROP COLUMN guia")
    c = main.cu.Cuentas(db)
    assert [bool(u["guia"]) for u in c.listar()] == [False] and c.actualizar(1, guia=True)["guia"] is True

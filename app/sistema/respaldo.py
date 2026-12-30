"""Respaldos de la base: comprimidos, comprobados y fáciles de regresar.

Los hace solo el piloto automático (cada hora si algo cambió, y uno diario). A mano, en la terminal del servidor (carpeta app):
  python -m sistema.respaldo lista
  python -m sistema.respaldo revisar  ARCHIVO
  python -m sistema.respaldo restaurar ARCHIVO      (después hay que reiniciar el servidor)
"""
import gzip
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from .db import RUTA_DB

RESPALDOS = Path(RUTA_DB).parent / "respaldos"
MIN_LIBRE = 0.15                    # con menos de 15 % de disco libre se avisa y se conservan menos copias


def revisar(ruta: Path) -> int:
    """Abre la copia y comprueba que esté sana. Devuelve cuántos reportes tiene."""
    cx = sqlite3.connect(ruta)
    try:
        if cx.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("la copia está dañada")
        return cx.execute("SELECT COUNT(*) FROM reportes").fetchone()[0]
    finally:
        cx.close()


def comprimir(origen: Path, destino: Path):
    tmp = destino.with_suffix(".tmp")
    with open(origen, "rb") as a, gzip.open(tmp, "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b, 1024 * 1024)
    tmp.replace(destino)                       # nunca queda una copia a medias


def descomprimir(origen: Path, destino: Path):
    with (gzip.open if origen.suffix == ".gz" else open)(origen, "rb") as a, open(destino, "wb") as b:
        shutil.copyfileobj(a, b, 1024 * 1024)


def copiar(db, destino: Path) -> int:
    """Copia consistente de la base (aunque esté en uso), comprobada y comprimida."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".sin-comprimir")
    tmp.unlink(missing_ok=True)
    try:
        db.respaldar(tmp)
        n = revisar(tmp)
        comprimir(tmp, destino)
        return n
    finally:
        tmp.unlink(missing_ok=True)


def copia_para_descargar(db) -> bytes:
    """Lo mismo, sin nada que sirva para entrar (contraseñas, llaves de dos pasos, sesiones, enlaces) y sin el chat, que es de quienes hablan."""
    with tempfile.TemporaryDirectory() as c:
        tmp = Path(c) / "copia.db"
        db.respaldar(tmp)
        cx = sqlite3.connect(tmp)
        cx.execute("PRAGMA secure_delete=ON")
        cx.execute("UPDATE usuarios SET clave='', llave2='', respaldo2=''")
        cx.execute("DELETE FROM sesiones")
        cx.execute("DELETE FROM invitaciones")
        for t in ("chat", "chat_leido"):
            if cx.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone():
                cx.execute(f"DELETE FROM {t}")
        cx.commit()
        cx.execute("VACUUM")
        cx.close()
        return gzip.compress(tmp.read_bytes(), 6)


def espacio(carpeta: Path) -> dict:
    d = shutil.disk_usage(carpeta if carpeta.exists() else carpeta.parent)
    return {"libre_mb": d.free // 1024 ** 2, "poco": d.free < d.total * MIN_LIBRE}


def restaurar(archivo: Path, destino: Path = Path(RUTA_DB)) -> tuple[int, Path]:
    """Pone la copia en lugar de la base. La que había se guarda al lado, por si acaso."""
    nueva = destino.with_name("restaurando.db")
    descomprimir(archivo, nueva)
    try:
        n = revisar(nueva)
    except sqlite3.DatabaseError:
        nueva.unlink()
        raise
    antes = destino.with_name(f"antes_de_restaurar_{datetime.now():%Y-%m-%d_%H%M%S}.db")
    if destino.exists():
        destino.replace(antes)
    nueva.replace(destino)
    return n, antes


def _terminal(args: list[str]) -> int:
    if args[:1] == ["lista"]:
        for p in sorted(RESPALDOS.glob("*.db*"), key=lambda p: p.stat().st_mtime, reverse=True):
            print(f"{datetime.fromtimestamp(p.stat().st_mtime):%Y-%m-%d %H:%M}  {p.stat().st_size / 1024 ** 2:7.1f} MB  {p.name}")
        return 0
    if len(args) == 2 and args[0] in ("revisar", "restaurar"):
        p = Path(args[1]) if Path(args[1]).exists() else RESPALDOS / args[1]
        if not p.exists():
            print("No encuentro ese archivo. Míralos con: python -m sistema.respaldo lista")
            return 1
        try:
            if args[0] == "revisar":
                with tempfile.TemporaryDirectory() as c:
                    descomprimir(p, Path(c) / "x.db")
                    print(f"La copia está bien: {revisar(Path(c) / 'x.db')} reportes.")
            else:
                n, antes = restaurar(p)
                print(f"Listo: {n} reportes. Lo que había quedó en {antes.name}. Ahora reinicia el servidor.")
        except (OSError, EOFError, sqlite3.DatabaseError) as e:
            print(f"No se puede usar esa copia ({e}). No se cambió nada.")
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_terminal(sys.argv[1:]))

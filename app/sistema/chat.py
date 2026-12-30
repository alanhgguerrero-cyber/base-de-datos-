"""Chat interno: mensajes de texto entre las cuentas del equipo. Solo sirve para hablar.

No toca reportes, roles ni permisos: este módulo únicamente escribe en sus dos tablas. Una conversación privada
la leen las dos personas que participan; ni un administrador puede pedirla desde el sistema.
"""
import os
from datetime import datetime, timedelta

from . import seguridad as sg
from .db import DB, ahora, limpiar

TODOS = 0                                              # la conversación de todo el equipo
MAX_TEXTO, PAGINA, POR_MINUTO = 1000, 60, 20
DIAS = int(os.getenv("CHAT_DIAS", "90"))
ESQUEMA = """
CREATE TABLE IF NOT EXISTS chat(
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT NOT NULL, de INTEGER NOT NULL, para INTEGER NOT NULL DEFAULT 0,
  texto TEXT NOT NULL, borrado INTEGER NOT NULL DEFAULT 0, num TEXT);
CREATE INDEX IF NOT EXISTS ix_chat ON chat(para, de, id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_chat_num ON chat(de, num);
CREATE TABLE IF NOT EXISTS chat_leido(
  usuario_id INTEGER NOT NULL, con INTEGER NOT NULL, hasta INTEGER NOT NULL, PRIMARY KEY(usuario_id, con));
"""
# los mensajes de la conversación de `yo` con `con`: siempre se filtra por quien pregunta, nunca solo por el número de mensaje
CONVERSACION = "((:con=0 AND para=0) OR (:con<>0 AND ((de=:yo AND para=:con) OR (de=:con AND para=:yo))))"


class ErrorChat(ValueError):
    pass


class Chat:
    def __init__(self, db: DB):
        self.db = db
        with db.lock:
            db.cx.executescript(ESQUEMA)
            db.cx.commit()
        self.limite = sg.Limitador(maximo=POR_MINUTO, ventana=60, bloqueo=20)
        self.rev: dict[int, int] = {}                  # qué tan nuevo es lo de cada quien; vive en memoria para que consultarlo no cueste
        self.limpieza()

    def _q(self, sql, args=()):
        return self.db._q(sql, args, avisar=False)     # un mensaje no refresca los tableros

    def _toca(self, *quienes):
        for q in quienes:
            self.rev[q] = self.rev.get(q, 0) + 1

    def version(self, uid: int) -> str:
        return f"{self.db.inicio}-{self.rev.get(TODOS, 0)}-{self.rev.get(uid, 0)}"

    def _con(self, yo: int, con: int, escribir=False) -> dict | None:
        if con == TODOS:
            return None
        u = self._q("SELECT id, nombre, activo FROM usuarios WHERE id=?", (con,)).fetchone()
        if not u or con == yo:
            raise ErrorChat("Esa persona no existe.")
        if escribir and not u["activo"]:
            raise ErrorChat(f"{u['nombre']} ya no tiene una cuenta activa.")
        return dict(u)

    def resumen(self, yo: dict) -> dict:
        """Las conversaciones de una persona: primero la de todos, luego las más recientes y al final el resto del equipo."""
        uid = yo["id"]
        ultimos = {f["con"]: dict(f) for f in self._q(
            """SELECT c.id, c.fecha, c.de, c.texto, c.borrado, x.con FROM chat c JOIN (
                 SELECT MAX(id) id, CASE WHEN para=0 THEN 0 WHEN de=:u THEN para ELSE de END con
                 FROM chat WHERE para=0 OR para=:u OR (de=:u AND para<>0) GROUP BY con) x ON x.id=c.id""", {"u": uid}).fetchall()}
        # a quien acaba de llegar no se le marcan como pendientes los mensajes de antes de su alta
        sin_leer = {f["con"]: f["n"] for f in self._q(
            """SELECT CASE WHEN para=0 THEN 0 ELSE de END con, COUNT(*) n FROM chat
               WHERE de<>:u AND para IN (0,:u) AND borrado=0 AND fecha>=:alta AND id>COALESCE((SELECT hasta FROM chat_leido l
                 WHERE l.usuario_id=:u AND l.con=CASE WHEN chat.para=0 THEN 0 ELSE chat.de END),0) GROUP BY con""",
            {"u": uid, "alta": yo.get("creado") or ""}).fetchall()}
        gente = {f["id"]: dict(f) for f in self._q("SELECT id, nombre, activo FROM usuarios").fetchall()}

        def fila(con, nombre, activo=True):
            m = ultimos.get(con)
            return {"con": con, "nombre": nombre, "activo": bool(activo), "sin_leer": sin_leer.get(con, 0), "ultimo": m and {
                "id": m["id"], "fecha": m["fecha"], "mio": m["de"] == uid, "texto": "" if m["borrado"] else m["texto"][:90], "borrado": bool(m["borrado"]),
                "de": gente.get(m["de"], {}).get("nombre", "")}}
        filas = [fila(i, u["nombre"], u["activo"]) for i, u in gente.items() if i != uid and (u["activo"] or i in ultimos)]
        filas.sort(key=lambda f: (-(f["ultimo"] or {"id": 0})["id"], f["nombre"].lower()))
        return {"version": self.version(uid), "sin_leer": sum(sin_leer.values()), "conversaciones": [fila(TODOS, "Todo el equipo"), *filas], "dias": DIAS}

    def mensajes(self, yo: int, con: int, antes: int | None = None) -> dict:
        self._con(yo, con)
        fs = self._q(f"""SELECT m.*, u.nombre FROM (SELECT * FROM chat WHERE {CONVERSACION} AND id<:antes ORDER BY id DESC LIMIT :n) m
                         LEFT JOIN usuarios u ON u.id=m.de ORDER BY m.id DESC""",
                     {"yo": yo, "con": con, "antes": antes or 2 ** 62, "n": PAGINA + 1}).fetchall()
        return {"mas": len(fs) > PAGINA, "mensajes": [self._publico(f, yo) for f in reversed(fs[:PAGINA])]}

    @staticmethod
    def _publico(f, yo: int) -> dict:
        return {"id": f["id"], "fecha": f["fecha"], "de": f["de"], "nombre": f["nombre"] or "Cuenta eliminada", "mio": f["de"] == yo,
                "texto": "" if f["borrado"] else f["texto"], "borrado": bool(f["borrado"])}

    def enviar(self, yo: int, con: int, texto: str, num: str = "") -> dict:
        self._con(yo, con, escribir=True)
        texto = limpiar(texto).strip()
        if not texto:
            raise ErrorChat("Escribe un mensaje.")
        if len(texto) > MAX_TEXTO:
            raise ErrorChat(f"El mensaje es muy largo: caben {MAX_TEXTO} letras.")
        num = limpiar(num)[:60] or None
        ya = num and self._q("SELECT id FROM chat WHERE de=? AND num=?", (yo, num)).fetchone()
        if not ya:                                     # si la conexión se cortó y lo reenvía, no sale dos veces
            if self.limite.bloqueado(str(yo)):
                raise ErrorChat("Vas muy rápido. Espera unos segundos.")
            self.limite.fallo(str(yo))
            mid = self._q("INSERT OR IGNORE INTO chat(fecha,de,para,texto,num) VALUES(?,?,?,?,?)", (ahora(), yo, con, texto, num)).lastrowid
            self._leer(yo, con, mid)
            if self.dia != ahora()[:10]:
                self.limpieza()
            self._toca(*((TODOS,) if con == TODOS else (yo, con)))
        return self.mensajes(yo, con)

    def leido(self, yo: int, con: int, hasta: int):
        self._con(yo, con)
        tope = self._q(f"SELECT MAX(id) n FROM chat WHERE {CONVERSACION}", {"yo": yo, "con": con}).fetchone()["n"] or 0
        self._leer(yo, con, min(hasta, tope))
        self._toca(yo)                                 # sus otros equipos también dejan de marcarlo

    def _leer(self, yo, con, hasta):
        self._q("""INSERT INTO chat_leido(usuario_id,con,hasta) VALUES(?,?,?)
                   ON CONFLICT(usuario_id,con) DO UPDATE SET hasta=MAX(hasta,excluded.hasta)""", (yo, con, hasta))

    def borrar(self, yo: int, mid: int):
        """Cada quien borra lo suyo. Queda el aviso de que hubo un mensaje, pero no lo que decía."""
        m = self._q("SELECT para FROM chat WHERE id=? AND de=? AND borrado=0", (mid, yo)).fetchone()
        if not m:
            raise ErrorChat("Solo puedes borrar tus propios mensajes.")
        self._q("UPDATE chat SET texto='', borrado=1 WHERE id=?", (mid,))
        self._toca(*((TODOS,) if m["para"] == TODOS else (yo, m["para"])))

    def limpieza(self):
        self.dia = ahora()[:10]
        self._q("DELETE FROM chat WHERE fecha<?", ((datetime.now() - timedelta(days=DIAS)).strftime("%Y-%m-%d %H:%M:%S"),))

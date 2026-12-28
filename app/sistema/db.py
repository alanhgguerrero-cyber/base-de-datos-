"""Base de datos SQLite: reportes, tablas por día, historial de estados y correcciones para reentrenar."""
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_DB = Path(os.getenv("APP_DB", RAIZ / "datos" / "reportes.db"))

COLUMNAS = ["id", "fecha", "canal", "remitente", "mensaje", "tipo", "area", "persona",
            "prioridad", "bucket", "confianza", "revisar", "estado", "actualizado", "tabla_id"]
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def nombre_del_dia(fecha: str) -> str:
    """'2026-12-21' → 'Lunes 21 dic 2026'."""
    d = datetime.strptime(fecha[:10], "%Y-%m-%d")
    return f"{DIAS[d.weekday()]} {d.day} {MESES[d.month - 1]} {d.year}"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS reportes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fecha TEXT NOT NULL, canal TEXT, remitente TEXT, mensaje TEXT NOT NULL,
  tipo TEXT, area TEXT, persona TEXT, prioridad TEXT, bucket TEXT,
  confianza REAL, revisar INTEGER, estado TEXT, actualizado TEXT);
CREATE TABLE IF NOT EXISTS historial(
  id INTEGER PRIMARY KEY AUTOINCREMENT, reporte_id INTEGER, fecha TEXT,
  origen TEXT, destino TEXT, evento TEXT, usuario TEXT);
CREATE TABLE IF NOT EXISTS correcciones(
  id INTEGER PRIMARY KEY AUTOINCREMENT, reporte_id INTEGER, fecha TEXT, texto TEXT,
  tipo TEXT, area TEXT, persona TEXT, prioridad TEXT, usada INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS tablas(
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, fecha TEXT NOT NULL,
  creada TEXT, creada_por TEXT, origen TEXT DEFAULT 'manual', dueno_id INTEGER);
CREATE TABLE IF NOT EXISTS proyectos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, dueno_id INTEGER, creado TEXT);
CREATE TABLE IF NOT EXISTS proyecto_hojas(
  proyecto_id INTEGER NOT NULL, hoja_id INTEGER NOT NULL, PRIMARY KEY(proyecto_id, hoja_id));
CREATE TABLE IF NOT EXISTS catalogo(
  id INTEGER PRIMARY KEY AUTOINCREMENT, campo TEXT NOT NULL, valor TEXT NOT NULL, bandeja TEXT,
  creado_por TEXT, creador_id INTEGER, creado TEXT, UNIQUE(campo, valor));
CREATE INDEX IF NOT EXISTS ix_act ON reportes(actualizado);
"""


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class DB:
    def __init__(self, ruta: Path | None = None):
        ruta = ruta or RUTA_DB
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        self.cx = sqlite3.connect(ruta, check_same_thread=False)
        self.cx.row_factory = sqlite3.Row
        self.cx.executescript(ESQUEMA)
        self.lock = threading.Lock()
        self.rev = 0
        self.inicio = datetime.now().strftime("%H%M%S")
        self._migrar()

    def _q(self, sql, args=()):
        with self.lock:
            cur = self.cx.execute(sql, args)
            if not sql.lstrip().upper().startswith("SELECT"):
                self.cx.commit()
                self.rev += 1
            return cur

    def _migrar(self):
        """Bases de versiones anteriores: agrega la columna tabla_id y reparte los
        reportes existentes en una tabla por día."""
        cols = [r["name"] for r in self.cx.execute("PRAGMA table_info(reportes)")]
        if "tabla_id" not in cols:
            self.cx.execute("ALTER TABLE reportes ADD COLUMN tabla_id INTEGER")
        if "dueno_id" not in [r["name"] for r in self.cx.execute("PRAGMA table_info(tablas)")]:
            self.cx.execute("ALTER TABLE tablas ADD COLUMN dueno_id INTEGER")      # las anteriores quedan compartidas
        dias = [r[0] for r in self.cx.execute(
            "SELECT DISTINCT substr(fecha,1,10) FROM reportes WHERE tabla_id IS NULL")]
        for dia in dias:
            tid = self.tabla_del_dia(dia, crear=True, por="sistema")
            self.cx.execute("UPDATE reportes SET tabla_id=? WHERE tabla_id IS NULL AND substr(fecha,1,10)=?", (tid, dia))
        self.cx.execute("CREATE INDEX IF NOT EXISTS ix_tabla ON reportes(tabla_id)")
        self.cx.commit()

    # ---------- opciones que agregó el equipo (tipos, áreas y personas) ----------
    def catalogo(self) -> list[dict]:
        return [dict(f) for f in self._q("SELECT * FROM catalogo ORDER BY id").fetchall()]

    def agregar_opcion(self, campo, valor, bandeja, por, por_id):
        self._q("INSERT OR IGNORE INTO catalogo(campo,valor,bandeja,creado_por,creador_id,creado) VALUES(?,?,?,?,?,?)",
                (campo, valor, bandeja, por, por_id, ahora()))

    def quitar_opcion(self, oid, campo, valor):
        """`campo` siempre viene de CAMPOS_IA. La red tampoco debe volver a aprender lo que se quitó."""
        self._q("DELETE FROM catalogo WHERE id=?", (oid,))
        self._q(f"DELETE FROM correcciones WHERE {campo}=?", (valor,))

    def usos(self, campo, valor) -> int:
        return self._q(f"SELECT COUNT(*) n FROM reportes WHERE {campo}=?", (valor,)).fetchone()["n"]

    # ---------- hojas (tabla "tablas"): de una cuenta (dueno_id) o compartidas del área (dueno_id NULL) ----------
    def tablas(self) -> list[dict]:
        return [dict(f) for f in self._q("""
            SELECT t.*, COUNT(r.id) n,
                   COALESCE(SUM(r.estado NOT IN ('Atendido','Cancelado')),0) abiertos
            FROM tablas t LEFT JOIN reportes r ON r.tabla_id=t.id
            GROUP BY t.id ORDER BY t.fecha DESC, t.id DESC""").fetchall()]

    def tabla(self, tid) -> dict | None:
        f = self._q("SELECT * FROM tablas WHERE id=?", (tid,)).fetchone()
        return dict(f) if f else None

    def crear_tabla(self, fecha: str, nombre: str = "", por: str = "", origen: str = "manual",
                    dueno_id: int | None = None) -> int:
        nombre = (nombre or "").strip() or nombre_del_dia(fecha)
        repetidas = self._q("SELECT COUNT(*) n FROM tablas WHERE nombre=? OR nombre LIKE ?",
                            (nombre, nombre + " (%")).fetchone()["n"]
        if repetidas:
            nombre = f"{nombre} ({repetidas + 1})"
        with self.lock:
            cur = self.cx.execute("INSERT INTO tablas(nombre,fecha,creada,creada_por,origen,dueno_id) VALUES(?,?,?,?,?,?)",
                                  (nombre[:80], fecha[:10], ahora(), por, origen, dueno_id))
            self.cx.commit()
            self.rev += 1
            return cur.lastrowid

    def tabla_del_dia(self, fecha: str, crear: bool = True, por: str = "sistema") -> int | None:
        """La hoja compartida «Entrada del área» de ese día; si no hay, se crea sola.
        Aquí llega todo lo automático (correo, WhatsApp, Make.com)."""
        f = self.cx.execute("SELECT id FROM tablas WHERE fecha=? AND dueno_id IS NULL ORDER BY id DESC LIMIT 1",
                            (fecha[:10],)).fetchone()
        if f:
            return f[0]
        return self.crear_tabla(fecha[:10], por=por, origen="auto") if crear else None

    def hoja_personal(self, uid: int, nombre: str) -> int:
        """La hoja propia de una cuenta (la más reciente); se crea la primera vez."""
        f = self.cx.execute("SELECT id FROM tablas WHERE dueno_id=? ORDER BY (origen='personal') DESC, id DESC LIMIT 1",
                            (uid,)).fetchone()
        if f:
            return f[0]
        primer = (nombre or "").split()[0] if nombre else "mía"
        return self.crear_tabla(datetime.now().strftime("%Y-%m-%d"), f"Hoja de {primer}", nombre, "personal", uid)

    def renombrar_tabla(self, tid, nombre: str):
        self._q("UPDATE tablas SET nombre=? WHERE id=?", (nombre.strip()[:80], tid))

    def borrar_tabla(self, tid) -> bool:
        if self._q("SELECT COUNT(*) n FROM reportes WHERE tabla_id=?", (tid,)).fetchone()["n"]:
            return False
        self._q("DELETE FROM tablas WHERE id=?", (tid,))
        self._q("DELETE FROM proyecto_hojas WHERE hoja_id=?", (tid,))
        return True

    # ---------- proyectos: juntan varias hojas en una sola vista ----------
    def proyectos(self) -> list[dict]:
        ps = [dict(f) for f in self._q("SELECT * FROM proyectos ORDER BY id DESC").fetchall()]
        rel = self._q("SELECT proyecto_id, hoja_id FROM proyecto_hojas").fetchall()
        for p in ps:
            p["hojas"] = [r["hoja_id"] for r in rel if r["proyecto_id"] == p["id"]]
        return ps

    def proyecto(self, pid) -> dict | None:
        return next((p for p in self.proyectos() if p["id"] == pid), None)

    def guardar_proyecto(self, pid: int | None, nombre: str | None, hojas: list[int] | None, dueno_id=None) -> int:
        with self.lock:
            if pid is None:
                pid = self.cx.execute("INSERT INTO proyectos(nombre,dueno_id,creado) VALUES(?,?,?)",
                                      ((nombre or "Proyecto")[:80], dueno_id, ahora())).lastrowid
            elif nombre is not None:
                self.cx.execute("UPDATE proyectos SET nombre=? WHERE id=?", (nombre[:80], pid))
            if hojas is not None:
                self.cx.execute("DELETE FROM proyecto_hojas WHERE proyecto_id=?", (pid,))
                self.cx.executemany("INSERT OR IGNORE INTO proyecto_hojas VALUES(?,?)", [(pid, h) for h in hojas])
            self.cx.commit()
            self.rev += 1
        return pid

    def borrar_proyecto(self, pid):
        self._q("DELETE FROM proyecto_hojas WHERE proyecto_id=?", (pid,))
        self._q("DELETE FROM proyectos WHERE id=?", (pid,))

    # ---------- reportes ----------
    def insertar(self, r: dict) -> int:
        r = {**r, "actualizado": ahora()}
        r.setdefault("fecha", ahora())
        cols = [c for c in COLUMNAS if c != "id" and c in r]
        cur = self._q(f"INSERT INTO reportes({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                      [r[c] for c in cols])
        return cur.lastrowid

    def obtener(self, rid: int) -> dict | None:
        f = self._q("SELECT * FROM reportes WHERE id=?", (rid,)).fetchone()
        return self._fila(f) if f else None

    def listar(self, ids: list[int] | None = None) -> list[dict]:
        if ids:
            q = f"SELECT * FROM reportes WHERE id IN ({','.join('?' * len(ids))}) ORDER BY id DESC"
            return [self._fila(f) for f in self._q(q, ids).fetchall()]
        return [self._fila(f) for f in self._q("SELECT * FROM reportes ORDER BY id DESC").fetchall()]

    def actualizar(self, rid: int, cambios: dict):
        cambios = {**cambios, "actualizado": ahora()}
        sets = ", ".join(f"{k}=?" for k in cambios)
        self._q(f"UPDATE reportes SET {sets} WHERE id=?", [*cambios.values(), rid])

    def borrar(self, rid: int):
        self._q("DELETE FROM reportes WHERE id=?", (rid,))
        self._q("DELETE FROM historial WHERE reporte_id=?", (rid,))

    def version(self) -> str:
        """Cambia cada vez que algo cambia: la interfaz lo consulta para refrescarse sola."""
        return f"{self.inicio}-{self.rev}"

    @staticmethod
    def _fila(f) -> dict:
        d = dict(f)
        d["revisar"] = bool(d["revisar"])
        return d

    # ---------- historial ----------
    def registrar_cambio(self, rid, origen, destino, evento, usuario="sistema"):
        self._q("INSERT INTO historial(reporte_id,fecha,origen,destino,evento,usuario) VALUES(?,?,?,?,?,?)",
                (rid, ahora(), origen, destino, evento, usuario))

    def historial_todo(self) -> list[dict]:
        return [dict(f) for f in self._q(
            "SELECT reporte_id,fecha,origen,destino,evento,usuario FROM historial ORDER BY id")]

    def respaldar(self, destino: Path):
        """Copia exacta y consistente de la base de datos (aunque esté en uso)."""
        destino.parent.mkdir(parents=True, exist_ok=True)
        with self.lock:
            dst = sqlite3.connect(destino)
            self.cx.backup(dst)
            dst.close()

    def historial(self, rid: int) -> list[dict]:
        return [dict(f) for f in self._q(
            "SELECT fecha,origen,destino,evento,usuario FROM historial WHERE reporte_id=? ORDER BY id", (rid,))]

    # ---------- correcciones (aprendizaje) ----------
    def guardar_correccion(self, rid: int, r: dict):
        self._q("DELETE FROM correcciones WHERE reporte_id=? AND usada=0", (rid,))
        self._q("INSERT INTO correcciones(reporte_id,fecha,texto,tipo,area,persona,prioridad) VALUES(?,?,?,?,?,?,?)",
                (rid, ahora(), r["mensaje"], r["tipo"], r["area"], r["persona"], r["prioridad"]))

    def correcciones(self) -> list[dict]:
        return [{"texto": f["texto"], "tipo": f["tipo"], "area": f["area"],
                 "persona": f["persona"], "prioridad": f["prioridad"]}
                for f in self._q("SELECT * FROM correcciones").fetchall()]

    def contar_correcciones(self) -> dict:
        f = self._q("SELECT COUNT(*) total, COALESCE(SUM(usada=0),0) nuevas FROM correcciones").fetchone()
        return dict(f)

    def marcar_correcciones_usadas(self):
        self._q("UPDATE correcciones SET usada=1")

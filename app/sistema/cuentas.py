"""Cuentas de usuario, sesiones e inicio de sesión institucional.

- Cada persona tiene su cuenta (usuario + contraseña) o entra con la cuenta de su organización
  (Microsoft 365 / Entra ID o Google Workspace), si el administrador lo configuró.
- Roles: «admin» (administra personas, simulador, reentrenamiento, borrar) y «equipo».
- Altas y contraseñas olvidadas: el administrador manda un ENLACE de un solo uso que vence en 3 días, y la persona elige
  su contraseña. Nadie más la conoce, ni el administrador.
- Verificación en dos pasos con una aplicación (Google o Microsoft Authenticator) y 8 códigos de respaldo.
- Sesiones: cada equipo tiene la suya, se ven en «Mi cuenta» y se cierran una por una o todas. De la cookie solo se guarda
  la huella. Vencen a las 12 horas, o a los 30 días con «recordar» (y antes, si pasan 7 días sin usarse).
- Tras 5 intentos fallidos en 10 minutos, esa persona queda bloqueada 5 minutos desde esa dirección; los demás de la oficina no.
- Todo queda anotado 180 días: quién entró, desde dónde, y los cambios de cuentas.

Si el único administrador perdió su acceso, en la terminal del servidor (carpeta app):
  python -m sistema.cuentas lista
  python -m sistema.cuentas enlace USUARIO [--sin-dos-pasos]

Variables de entorno (todas opcionales):
  EXIGIR_DOS_PASOS            «admin» o «todos»: sin activarla no pueden usar el sistema
  APP_URL                     dirección pública, p. ej. https://reportes-ia.onrender.com
  MS_CLIENT_ID, MS_CLIENT_SECRET, MS_TENANT   (Microsoft; MS_TENANT = id del directorio de tu organización, obligatorio)
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_DOMINIO   (Google Workspace; el dominio es obligatorio)
  DOMINIOS_PERMITIDOS         correos aceptados, p. ej. "empresa.mx,empresa.com"
  ALTA_AUTOMATICA=0           solo entran quienes el administrador dio de alta (por correo)
"""
import base64
import json
import os
import re
import secrets
import sys
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode

from . import seguridad as sg
from .db import DB, ahora
from .seguridad import ErrorCuenta, firmar, hash_clave, huella, revisar_clave, validar_clave, verificar

COOKIE = "rep_sesion"
COOKIE_OIDC = "rep_oidc"
ROLES = ("admin", "equipo")
DURACION = 12 * 3600
DURACION_LARGA = 30 * 24 * 3600
SIN_USO = 7 * 24 * 3600                 # una sesión recordada que nadie usa en una semana se cierra sola
VIGENCIA_ENLACE_H = 72
CONSERVAR_ACCESOS_D = 180

ESQUEMA_USUARIOS = """
CREATE TABLE IF NOT EXISTS usuarios(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre TEXT NOT NULL, usuario TEXT NOT NULL UNIQUE, correo TEXT DEFAULT '',
  rol TEXT NOT NULL DEFAULT 'equipo', origen TEXT NOT NULL DEFAULT 'local',
  clave TEXT DEFAULT '', activo INTEGER NOT NULL DEFAULT 1, ver INTEGER NOT NULL DEFAULT 1,
  tema TEXT DEFAULT 'auto', creado TEXT, ultimo_acceso TEXT,
  recibe INTEGER, atiende TEXT, turno TEXT, dias TEXT, ausente TEXT, visto TEXT,
  llave2 TEXT DEFAULT '', respaldo2 TEXT DEFAULT '', ultimo2 INTEGER DEFAULT 0, externo TEXT DEFAULT '', clave_en TEXT, guia INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sesiones(
  id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT NOT NULL UNIQUE, usuario_id INTEGER NOT NULL, metodo TEXT NOT NULL,
  dispositivo TEXT, ip TEXT, creada REAL NOT NULL, usada REAL NOT NULL, vence REAL NOT NULL, larga INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_sesiones ON sesiones(usuario_id);
CREATE TABLE IF NOT EXISTS invitaciones(
  token TEXT PRIMARY KEY, usuario_id INTEGER NOT NULL, vence REAL NOT NULL, por TEXT);
CREATE TABLE IF NOT EXISTS accesos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT NOT NULL, usuario_id INTEGER, evento TEXT NOT NULL,
  dispositivo TEXT DEFAULT '', ip TEXT DEFAULT '', nota TEXT DEFAULT '', nuevo INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_accesos ON accesos(usuario_id, id);
"""
AGREGADAS = (("recibe", "INTEGER"), ("atiende", "TEXT"), ("turno", "TEXT"), ("dias", "TEXT"), ("ausente", "TEXT"), ("visto", "TEXT"),
             ("llave2", "TEXT DEFAULT ''"), ("respaldo2", "TEXT DEFAULT ''"), ("ultimo2", "INTEGER DEFAULT 0"), ("externo", "TEXT DEFAULT ''"),
             ("clave_en", "TEXT"), ("guia", "INTEGER DEFAULT 0"))


def preparar(db: DB):
    """Crea la tabla de cuentas y agrega las columnas de las versiones nuevas (qué atiende cada quien y cuándo)."""
    with db.lock:
        db.cx.executescript(ESQUEMA_USUARIOS)
        hay = [r["name"] for r in db.cx.execute("PRAGMA table_info(usuarios)")]
        for c, t in AGREGADAS:
            if c not in hay:
                db.cx.execute(f"ALTER TABLE usuarios ADD COLUMN {c} {t}")
        db.cx.commit()


class FaltaCodigo(Exception):
    """La contraseña es correcta, pero la cuenta pide además el código de la aplicación."""


# ---------- almacén de usuarios ----------
PUBLICOS = ("id", "nombre", "usuario", "correo", "rol", "origen", "activo", "tema", "creado", "ultimo_acceso", "guia")


def publico(u: dict) -> dict:
    return {k: (bool(u[k]) if k in ("activo", "guia") else u[k]) for k in PUBLICOS} | {"dos_pasos": bool(u["llave2"])}


def exige_dos_pasos(u: dict) -> bool:
    regla = os.getenv("EXIGIR_DOS_PASOS", "").strip().lower()
    return regla == "todos" or (regla == "admin" and u["rol"] == "admin")


def falta_dos_pasos(u: dict) -> bool:
    """Debe activarla y no lo ha hecho. A quien entra con la cuenta institucional se la pide su organización."""
    return not u["llave2"] and u.get("metodo", "clave") == "clave" and exige_dos_pasos(u)


class Cuentas:
    def __init__(self, db: DB):
        self.db = db
        preparar(db)
        self.limitador = sg.Limitador()
        self.codigo_inicial = os.getenv("APP_CODIGO_INICIAL") or f"{secrets.randbelow(900000) + 100000}"

    def _uno(self, sql, args=()):
        f = self.db._q(sql, args).fetchone()
        return dict(f) if f else None

    def hay_usuarios(self) -> bool:
        return self._uno("SELECT COUNT(*) n FROM usuarios")["n"] > 0

    def por_id(self, uid):
        return self._uno("SELECT * FROM usuarios WHERE id=?", (uid,))

    def por_usuario(self, usuario):
        return self._uno("SELECT * FROM usuarios WHERE usuario=?", (usuario.strip().lower(),))

    def por_correo(self, correo):
        if not correo:
            return None
        return self._uno("SELECT * FROM usuarios WHERE lower(correo)=? OR usuario=?", (correo.lower(), correo.lower()))

    def listar(self):
        return [publico(dict(f)) for f in self.db._q("SELECT * FROM usuarios ORDER BY activo DESC, nombre").fetchall()]

    def listar_admin(self):
        """Además dice quién todavía no elige su contraseña y si su enlace sigue vigente."""
        con = {f["usuario_id"] for f in self.db._q("SELECT usuario_id FROM invitaciones WHERE vence>?", (time.time(),)).fetchall()}
        sin = {f["id"] for f in self.db._q("SELECT id FROM usuarios WHERE clave='' AND COALESCE(externo,'')='' AND origen='local'").fetchall()}
        return [{**u, "acceso": ("invitado" if u["id"] in con else "sin_acceso") if u["id"] in sin else "ok"} for u in self.listar()]

    def contar_admins(self, excepto=None):
        return self._uno("SELECT COUNT(*) n FROM usuarios WHERE rol='admin' AND activo=1 AND id<>?",
                         (excepto or 0,))["n"]

    def crear(self, nombre, usuario, clave=None, rol="equipo", correo="", origen="local") -> dict:
        nombre, usuario = (nombre or "").strip(), (usuario or "").strip().lower()
        if not nombre:
            raise ErrorCuenta("Escribe el nombre de la persona.")
        if not re.fullmatch(r"[a-z0-9._@\-]{3,80}", usuario):
            raise ErrorCuenta("El usuario debe tener de 3 a 80 caracteres: letras, números, punto, guion o @.")
        if rol not in ROLES:
            raise ErrorCuenta("Rol no válido.")
        if correo and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo.strip()):
            raise ErrorCuenta("El correo no parece válido.")
        if self.por_usuario(usuario):
            raise ErrorCuenta("Ya existe alguien con ese usuario.")
        if clave is not None:
            validar_clave(clave, nombre, usuario)
        uid = self.db._q("INSERT INTO usuarios(nombre,usuario,correo,rol,origen,clave,creado,clave_en) VALUES(?,?,?,?,?,?,?,?)",
                         (nombre[:80], usuario, (correo or "").strip().lower(), rol, origen,
                          hash_clave(clave) if clave else "", ahora(), ahora() if clave else None)).lastrowid
        return publico(self.por_id(uid))

    def actualizar(self, uid, **cambios) -> dict:
        u = self.por_id(uid)
        if not u:
            raise ErrorCuenta("Esa persona no existe.")
        permitidos = {}
        if "nombre" in cambios:
            n = str(cambios["nombre"]).strip()
            if not n:
                raise ErrorCuenta("El nombre no puede quedar vacío.")
            permitidos["nombre"] = n[:80]
        if "tema" in cambios:
            if cambios["tema"] not in ("claro", "oscuro", "auto"):
                raise ErrorCuenta("Tema no válido.")
            permitidos["tema"] = cambios["tema"]
        if "guia" in cambios:
            permitidos["guia"] = int(bool(cambios["guia"]))
        if "rol" in cambios:
            if cambios["rol"] not in ROLES:
                raise ErrorCuenta("Rol no válido.")
            if u["rol"] == "admin" and cambios["rol"] != "admin" and not self.contar_admins(excepto=uid):
                raise ErrorCuenta("Debe quedar al menos un administrador.")
            permitidos["rol"] = cambios["rol"]
        if "activo" in cambios:
            act = 1 if cambios["activo"] else 0
            if not act and u["rol"] == "admin" and not self.contar_admins(excepto=uid):
                raise ErrorCuenta("No puedes desactivar al único administrador.")
            permitidos["activo"] = act
        if "correo" in cambios:
            c = str(cambios["correo"]).strip().lower()
            if c and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", c):
                raise ErrorCuenta("El correo no parece válido.")
            permitidos["correo"] = c
        if permitidos:
            sets = ", ".join(f"{k}=?" for k in permitidos)
            self.db._q(f"UPDATE usuarios SET {sets} WHERE id=?", [*permitidos.values(), uid])
        if permitidos.get("activo") == 0:
            self.cerrar_sesiones(uid)
            self.db._q("DELETE FROM invitaciones WHERE usuario_id=?", (uid,), avisar=False)
        return publico(self.por_id(uid))

    def poner_clave(self, uid, clave, menos: int = 0):
        """Cambia la contraseña, cierra las sesiones abiertas (menos una) y anula los enlaces que quedaran."""
        u = self.por_id(uid)
        validar_clave(clave, u["nombre"], u["usuario"])
        self.db._q("UPDATE usuarios SET clave=?, clave_en=? WHERE id=?", (hash_clave(clave), ahora(), uid), avisar=False)
        self.db._q("DELETE FROM invitaciones WHERE usuario_id=?", (uid,), avisar=False)
        self.cerrar_sesiones(uid, menos)

    def registrar_acceso(self, uid):
        self.db._q("UPDATE usuarios SET ultimo_acceso=? WHERE id=?", (ahora(), uid), avisar=False)

    # ---------- lo que pasa con las cuentas ----------
    def anotar(self, evento: str, uid: int | None = None, ip="", equipo="", nota="", nuevo=False):
        self.db._q("INSERT INTO accesos(fecha,usuario_id,evento,dispositivo,ip,nota,nuevo) VALUES(?,?,?,?,?,?,?)",
                   (ahora(), uid, evento, equipo, ip, nota[:200], int(nuevo)), avisar=False)

    def accesos(self, uid: int | None = None, n: int = 30) -> list[dict]:
        donde, args = ("WHERE a.usuario_id=?", (uid, n)) if uid else ("", (n,))
        return [dict(f) for f in self.db._q(
            "SELECT a.id,a.fecha,a.evento,a.dispositivo,a.ip,a.nota,a.nuevo,u.nombre FROM accesos a LEFT JOIN usuarios u ON u.id=a.usuario_id "
            f"{donde} ORDER BY a.id DESC LIMIT ?", args).fetchall()]

    def aviso_de(self, u: dict) -> dict | None:
        """Una entrada reciente desde un equipo que nunca había usado, mientras la persona no diga que fue ella."""
        return self._uno("SELECT id,fecha,dispositivo,ip FROM accesos WHERE usuario_id=? AND evento='entro' AND nuevo=1 AND fecha>? ORDER BY id DESC LIMIT 1",
                         (u["id"], (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")))

    def reconocer(self, uid: int):
        self.db._q("UPDATE accesos SET nuevo=0 WHERE usuario_id=? AND nuevo=1", (uid,), avisar=False)

    def limpieza(self):
        t = time.time()
        self.db._q("DELETE FROM sesiones WHERE vence<?", (t,), avisar=False)
        self.db._q("DELETE FROM invitaciones WHERE vence<?", (t,), avisar=False)
        self.db._q("DELETE FROM accesos WHERE fecha<?", ((datetime.now() - timedelta(days=CONSERVAR_ACCESOS_D)).strftime("%Y-%m-%d %H:%M:%S"),), avisar=False)

    # ---------- inicio de sesión ----------
    def _conocida(self, usuario: str, ip: str) -> bool:
        """¿Esa persona ya entró bien desde esa dirección? Así un extraño no puede dejarla fuera a fuerza de fallar."""
        return bool(self._uno("SELECT 1 FROM accesos a JOIN usuarios u ON u.id=a.usuario_id WHERE u.usuario=? AND a.evento='entro' AND a.ip=? LIMIT 1", (usuario, ip)))

    def entrar(self, usuario: str, clave: str, ip: str, codigo: str = "", equipo: str = "") -> dict:
        usuario = (usuario or "").strip().lower()[:80]
        # en una oficina todos salen con la misma dirección: 5 fallos bloquean a esa persona ahí, no a los demás;
        # 40 desde la misma dirección, o 25 contra la misma cuenta, ya parecen un ataque
        aqui = f"u:{usuario}|{ip}"
        espera = self.limitador.bloqueado(aqui) or self.limitador.bloqueado("ip:" + ip, maximo=40) or self.limitador.bloqueado("u:" + usuario, maximo=25)
        if espera and not (self._conocida(usuario, ip) and not self.limitador.bloqueado(aqui)):
            raise ErrorCuenta(f"Demasiados intentos. Espera {max(1, espera // 60)} min y vuelve a intentar.")
        u = self.por_usuario(usuario) or self.por_correo(usuario)
        if not revisar_clave((clave or "")[:200], u["clave"] if u else ""):
            self._fallo(u, usuario, ip, equipo)
            raise ErrorCuenta("Usuario o contraseña incorrectos.")
        if not u["activo"]:
            raise ErrorCuenta("Tu cuenta está desactivada. Habla con un administrador.")
        if u["llave2"]:
            if not (codigo or "").strip():
                raise FaltaCodigo
            if not self.revisar_segundo(u, codigo):
                self._fallo(u, usuario, ip, equipo, "código")
                raise ErrorCuenta("Ese código no es correcto o ya venció. Escribe el que aparece ahora en tu aplicación.")
        self.limitador.limpiar(aqui, "u:" + usuario)
        if sg.anticuada(u["clave"]):
            self.db._q("UPDATE usuarios SET clave=? WHERE id=?", (hash_clave(clave), u["id"]), avisar=False)
        return u

    def _fallo(self, u, usuario, ip, equipo, nota="contraseña"):
        self.limitador.fallo(f"u:{usuario}|{ip}", "u:" + usuario, "ip:" + ip)
        # si la cuenta no existe no se guarda lo que escribieron: a veces es una contraseña en el lugar equivocado
        self.anotar("fallo", u["id"] if u else None, ip, equipo, nota if u else "usuario que no existe")

    def confirmar_clave(self, u: dict, clave: str, ip: str):
        """Pide la contraseña otra vez antes de algo delicado, con el mismo límite de intentos."""
        if not u["clave"]:
            return
        k = f"confirma:{u['id']}"
        if espera := self.limitador.bloqueado(k):
            raise ErrorCuenta(f"Demasiados intentos. Espera {max(1, espera // 60)} min y vuelve a intentar.")
        if not revisar_clave((clave or "")[:200], u["clave"]):
            self.limitador.fallo(k)
            self.anotar("fallo", u["id"], ip, nota="contraseña al confirmar")
            raise ErrorCuenta("La contraseña actual no es correcta.")
        self.limitador.limpiar(k)

    # ---------- sesiones ----------
    def abrir_sesion(self, u: dict, ip="", equipo="", recordar=False, metodo="clave") -> tuple[str, int]:
        """Abre la sesión de este equipo. Devuelve (lo que va en la cookie, segundos que dura)."""
        dur, t, token = DURACION_LARGA if recordar else DURACION, time.time(), secrets.token_urlsafe(32)
        self.limpieza()
        antes = self._uno("SELECT COUNT(*) n, COALESCE(SUM(dispositivo=?),0) igual FROM accesos WHERE usuario_id=? AND evento='entro'", (equipo, u["id"]))
        self.db._q("INSERT INTO sesiones(token,usuario_id,metodo,dispositivo,ip,creada,usada,vence,larga) VALUES(?,?,?,?,?,?,?,?,?)",
                   (huella(token), u["id"], metodo, equipo, ip, t, t, t + (min(dur, SIN_USO) if recordar else dur), int(recordar)), avisar=False)
        self.anotar("entro", u["id"], ip, equipo, "" if metodo == "clave" else f"con {metodo.capitalize()}", nuevo=antes["n"] > 0 and not antes["igual"])
        self.registrar_acceso(u["id"])
        return token, dur

    def de_token(self, token) -> dict | None:
        if not token or len(token) > 200:
            return None
        s, t = self._uno("SELECT * FROM sesiones WHERE token=?", (huella(token),)), time.time()
        if not s or s["vence"] < t:
            return None
        u = self.por_id(s["usuario_id"])
        if not u or not u["activo"]:
            return None
        if t - s["usada"] > 300:                        # cada 5 minutos basta: no escribe en el disco con cada clic
            vence = min(s["creada"] + DURACION_LARGA, t + SIN_USO) if s["larga"] else s["vence"]
            self.db._q("UPDATE sesiones SET usada=?, vence=? WHERE id=?", (t, vence, s["id"]), avisar=False)
        return {**u, "sesion": s["id"], "metodo": s["metodo"]}

    def sesiones(self, uid: int) -> list[dict]:
        return [dict(f) for f in self.db._q("SELECT id,dispositivo,ip,creada,usada,metodo FROM sesiones WHERE usuario_id=? AND vence>? ORDER BY usada DESC",
                                            (uid, time.time())).fetchall()]

    def cerrar_sesiones(self, uid: int, menos: int = 0, solo: int | None = None) -> int:
        antes = len(self.sesiones(uid))
        if solo:
            self.db._q("DELETE FROM sesiones WHERE usuario_id=? AND id=?", (uid, solo), avisar=False)
        else:
            self.db._q("DELETE FROM sesiones WHERE usuario_id=? AND id<>?", (uid, menos), avisar=False)
        return antes - len(self.sesiones(uid))

    # ---------- enlaces de un solo uso ----------
    def invitar(self, uid: int, por: str = "", quitar_clave=True) -> str:
        """Enlace para que la persona elija su contraseña. El anterior deja de servir, igual que la contraseña y las sesiones que tuviera."""
        u = self.por_id(uid)
        if not u:
            raise ErrorCuenta("Esa persona no existe.")
        if not u["activo"]:
            raise ErrorCuenta("Primero reactiva la cuenta.")
        token = secrets.token_urlsafe(32)
        self.db._q("DELETE FROM invitaciones WHERE usuario_id=?", (uid,), avisar=False)
        self.db._q("INSERT INTO invitaciones(token,usuario_id,vence,por) VALUES(?,?,?,?)", (huella(token), uid, time.time() + VIGENCIA_ENLACE_H * 3600, por), avisar=False)
        if quitar_clave:
            self.db._q("UPDATE usuarios SET clave='' WHERE id=?", (uid,), avisar=False)
            self.cerrar_sesiones(uid)
        return token

    def de_enlace(self, token: str, ip: str = "") -> dict:
        k = "enlace:" + ip
        if self.limitador.bloqueado(k, maximo=20):
            raise ErrorCuenta("Demasiados intentos. Espera unos minutos.")
        i = self._uno("SELECT * FROM invitaciones WHERE token=? AND vence>?", (huella((token or "")[:200]), time.time()))
        u = self.por_id(i["usuario_id"]) if i else None
        if not u or not u["activo"]:
            self.limitador.fallo(k)
            raise ErrorCuenta("Este enlace ya se usó o venció. Pide uno nuevo a un administrador.")
        return u

    # ---------- dos pasos ----------
    def revisar_segundo(self, u: dict, codigo: str) -> bool:
        """Código de la aplicación (sirve una vez) o uno de los de respaldo (se gasta)."""
        with self.db.lock:
            u = self.por_id(u["id"])
            if not u["llave2"]:
                return False
            if (c := sg.revisar_codigo(sg.descifrar_llave(u["llave2"]), codigo, u["ultimo2"] or 0)) is not None:
                self.db._q("UPDATE usuarios SET ultimo2=? WHERE id=?", (c, u["id"]), avisar=False)
                return True
            quedan, h = json.loads(u["respaldo2"] or "[]"), huella(sg.llano_respaldo(codigo))
            if h not in quedan:
                return False
            quedan.remove(h)
            self.db._q("UPDATE usuarios SET respaldo2=? WHERE id=?", (json.dumps(quedan), u["id"]), avisar=False)
            self.anotar("respaldo_usado", u["id"], nota=f"quedan {len(quedan)}")
            return True

    def activar_dos_pasos(self, u: dict, pendiente: str, codigo: str) -> list[str]:
        d = verificar(pendiente)
        if not d or d.get("dp") != u["id"]:
            raise ErrorCuenta("Pasó demasiado tiempo. Empieza de nuevo.")
        if (c := sg.revisar_codigo(d["l"], codigo)) is None:
            raise ErrorCuenta("Ese código no coincide. Revisa que la hora del teléfono sea automática y escribe el que aparece ahora.")
        self.db._q("UPDATE usuarios SET llave2=?, ultimo2=? WHERE id=?", (sg.cifrar_llave(d["l"]), c, u["id"]), avisar=False)
        return self.nuevos_respaldos(u["id"])

    def nuevos_respaldos(self, uid: int) -> list[str]:
        cs = sg.codigos_respaldo()
        self.db._q("UPDATE usuarios SET respaldo2=? WHERE id=?", (json.dumps([huella(sg.llano_respaldo(c)) for c in cs]), uid), avisar=False)
        return cs

    def quitar_dos_pasos(self, uid: int):
        self.db._q("UPDATE usuarios SET llave2='', respaldo2='', ultimo2=0 WHERE id=?", (uid,), avisar=False)

    def seguridad_de(self, u: dict) -> dict:
        """Lo que muestra «Mi cuenta»."""
        return {"dos_pasos": bool(u["llave2"]), "exige": exige_dos_pasos(u), "respaldos": len(json.loads(u["respaldo2"] or "[]")),
                "con_clave": bool(u["clave"]), "clave_en": u["clave_en"], "metodo": u.get("metodo", "clave"),
                "sesiones": [{**s, "actual": s["id"] == u.get("sesion")} for s in self.sesiones(u["id"])], "accesos": self.accesos(u["id"], 15)}


# ---------- inicio de sesión institucional (OpenID Connect) ----------
def _dominios() -> set[str]:
    return {d.strip().lower() for d in os.getenv("DOMINIOS_PERMITIDOS", "").split(",") if d.strip()}


def proveedores() -> dict:
    """Solo se ofrecen si se sabe de qué organización son: si no, cualquier cuenta del mundo podría darse de alta."""
    p, t = {}, os.getenv("MS_TENANT", "").strip()
    if os.getenv("MS_CLIENT_ID") and os.getenv("MS_CLIENT_SECRET") and t and t.lower() not in ("organizations", "common", "consumers"):
        base = f"https://login.microsoftonline.com/{t}/oauth2/v2.0"
        p["microsoft"] = {"nombre": "Microsoft", "auth": base + "/authorize", "token": base + "/token",
                          "id": os.environ["MS_CLIENT_ID"], "secreto": os.environ["MS_CLIENT_SECRET"], "tenant": t}
    dominios = {os.getenv("GOOGLE_DOMINIO", "").strip().lower()} - {""} or _dominios()
    if os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET") and dominios:
        p["google"] = {"nombre": "Google", "auth": "https://accounts.google.com/o/oauth2/v2/auth",
                       "token": "https://oauth2.googleapis.com/token", "id": os.environ["GOOGLE_CLIENT_ID"],
                       "secreto": os.environ["GOOGLE_CLIENT_SECRET"], "dominios": dominios}
    return p


def url_autorizacion(prov: str, redirect_uri: str) -> tuple[str, str]:
    """Devuelve (url a la que se manda a la persona, cookie firmada con state y nonce)."""
    cfg = proveedores()[prov]
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    q = {"client_id": cfg["id"], "response_type": "code", "redirect_uri": redirect_uri,
         "scope": "openid profile email", "state": state, "nonce": nonce, "prompt": "select_account"}
    if prov == "google":
        q["hd"] = next(iter(cfg["dominios"])) if len(cfg["dominios"]) == 1 else "*"
    return cfg["auth"] + "?" + urlencode(q), firmar({"s": state, "n": nonce, "p": prov, "e": int(time.time()) + 600})


def intercambiar_codigo(prov: str, code: str, redirect_uri: str) -> dict:
    """Cambia el código por el id_token en el servidor del proveedor (conexión TLS directa)
    y devuelve sus datos. Por ser comunicación directa con el endpoint de tokens, la
    especificación OIDC permite validar el emisor por TLS en lugar de la firma."""
    import httpx
    cfg = proveedores()[prov]
    r = httpx.post(cfg["token"], timeout=15, data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
        "client_id": cfg["id"], "client_secret": cfg["secreto"]})
    if r.status_code != 200:
        raise ErrorCuenta("El proveedor rechazó el inicio de sesión.")
    idt = r.json().get("id_token", "")
    try:
        cuerpo = idt.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
    except (IndexError, ValueError):
        raise ErrorCuenta("Respuesta inválida del proveedor.") from None


def validar_identidad(prov: str, c: dict, nonce: str) -> tuple[str, str, str]:
    """Revisa emisor, audiencia, vigencia, nonce y dominio. Devuelve (correo, nombre, identificador fijo de la persona)."""
    cfg = proveedores()[prov]
    if c.get("aud") != cfg["id"] or c.get("nonce") != nonce or c.get("exp", 0) < time.time():
        raise ErrorCuenta("No se pudo verificar la identidad.")
    if prov == "microsoft":
        if c.get("iss") != f"https://login.microsoftonline.com/{cfg['tenant']}/v2.0":
            raise ErrorCuenta("Esa cuenta no pertenece a tu organización.")
        correo, fijo = (c.get("preferred_username") or c.get("email") or "").lower(), c.get("oid")
    else:
        if c.get("iss") not in ("https://accounts.google.com", "accounts.google.com") or not c.get("email_verified"):
            raise ErrorCuenta("No se pudo verificar la cuenta de Google.")
        if (c.get("hd") or "").lower() not in cfg["dominios"]:
            raise ErrorCuenta("Usa tu cuenta de la organización.")
        correo, fijo = (c.get("email") or "").lower(), c.get("sub")
    if not correo or "@" not in correo or not fijo:
        raise ErrorCuenta("La cuenta no tiene correo.")
    if _dominios() and correo.split("@")[1] not in _dominios():
        raise ErrorCuenta("Ese correo no pertenece a la organización.")
    return correo, (c.get("name") or correo.split("@")[0])[:80], f"{prov}:{fijo}"


def usuario_institucional(cuentas: Cuentas, prov: str, correo: str, nombre: str, fijo: str) -> dict:
    """La primera vez se reconoce por el correo; después, por el identificador fijo: si el correo pasa a otra persona, no hereda la cuenta."""
    u = cuentas._uno("SELECT * FROM usuarios WHERE externo=?", (fijo,))
    if not u:
        u = cuentas.por_correo(correo)
        if u and u["externo"]:
            raise ErrorCuenta("Ese correo ya está ligado a otra persona. Habla con un administrador.")
        if not u:
            if os.getenv("ALTA_AUTOMATICA", "1") == "0":
                raise ErrorCuenta("Tu cuenta aún no está dada de alta. Pide a un administrador que te agregue.")
            if not cuentas.hay_usuarios():
                raise ErrorCuenta("Primero hay que hacer la configuración inicial con el código del servidor.")
            u = cuentas.por_id(cuentas.crear(nombre, correo, None, "equipo", correo, prov)["id"])
        if u["activo"]:
            cuentas.db._q("UPDATE usuarios SET externo=? WHERE id=?", (fijo, u["id"]), avisar=False)
    if not u["activo"]:
        raise ErrorCuenta("Tu cuenta está desactivada. Habla con un administrador.")
    return u


# ---------- recuperar el acceso desde la terminal del servidor ----------
def _terminal(args: list[str]) -> int:
    c = Cuentas(DB())
    if args[:1] == ["lista"]:
        for u in c.listar():
            print(f"{u['usuario']:<30} {u['rol']:<8} {'activa' if u['activo'] else 'desactivada':<12} {'dos pasos' if u['dos_pasos'] else ''}")
        return 0
    if args[:1] == ["enlace"] and len(args) > 1:
        u = c.por_usuario(args[1])
        if not u:
            print("No existe ese usuario. Míralos con: python -m sistema.cuentas lista")
            return 1
        if not u["activo"]:
            c.actualizar(u["id"], activo=True)
        if "--sin-dos-pasos" in args:
            c.quitar_dos_pasos(u["id"])
            c.anotar("dos_pasos_no", u["id"], nota="desde la terminal del servidor")
        token = c.invitar(u["id"], "la terminal del servidor")
        c.anotar("enlace", u["id"], nota="desde la terminal del servidor")
        print(f"Abre esta dirección en el navegador (sirve una vez, {VIGENCIA_ENLACE_H} horas):\n"
              f"{(os.getenv('APP_URL') or os.getenv('RENDER_EXTERNAL_URL') or 'http://localhost:8000').rstrip('/')}/entrar?invitacion#invita={token}")
        return 0
    print("Uso:  python -m sistema.cuentas lista\n      python -m sistema.cuentas enlace USUARIO [--sin-dos-pasos]")
    return 2


if __name__ == "__main__":
    sys.exit(_terminal(sys.argv[1:]))

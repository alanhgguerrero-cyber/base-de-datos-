"""Cuentas de usuario, sesiones e inicio de sesión institucional.

- Cada persona tiene su cuenta (usuario + contraseña) o entra con la cuenta de su organización
  (Microsoft 365 / Entra ID o Google Workspace), si el administrador lo configuró.
- Roles: «admin» (administra personas, simulador, reentrenamiento, borrar) y «equipo».
- Las contraseñas se guardan con PBKDF2-SHA256 (200,000 iteraciones y sal propia), nunca en texto.
- La sesión es una cookie firmada con HMAC (HttpOnly, SameSite=Lax). Cambiar la contraseña o
  desactivar a alguien invalida sus sesiones abiertas.
- Tras 5 intentos fallidos en 10 minutos, esa persona queda bloqueada 5 minutos desde esa dirección; los demás de la oficina no.

Variables de entorno para el inicio institucional (todas opcionales):
  APP_URL                     dirección pública, p. ej. https://reportes-ia.onrender.com
  MS_CLIENT_ID, MS_CLIENT_SECRET, MS_TENANT   (Microsoft; MS_TENANT = id del directorio de tu organización)
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_DOMINIO   (Google Workspace)
  DOMINIOS_PERMITIDOS         correos aceptados, p. ej. "empresa.mx,empresa.com"
  ALTA_AUTOMATICA=0           solo entran quienes el administrador dio de alta (por correo)
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

from .db import DB, RUTA_DB, ahora

COOKIE = "rep_sesion"
COOKIE_OIDC = "rep_oidc"
ITER = 200_000
ROLES = ("admin", "equipo")
DURACION = 12 * 3600
DURACION_LARGA = 30 * 24 * 3600

ESQUEMA_USUARIOS = """
CREATE TABLE IF NOT EXISTS usuarios(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre TEXT NOT NULL, usuario TEXT NOT NULL UNIQUE, correo TEXT DEFAULT '',
  rol TEXT NOT NULL DEFAULT 'equipo', origen TEXT NOT NULL DEFAULT 'local',
  clave TEXT DEFAULT '', activo INTEGER NOT NULL DEFAULT 1, ver INTEGER NOT NULL DEFAULT 1,
  tema TEXT DEFAULT 'auto', creado TEXT, ultimo_acceso TEXT,
  recibe INTEGER, atiende TEXT, turno TEXT, dias TEXT, ausente TEXT, visto TEXT);
"""


def preparar(db: DB):
    """Crea la tabla de cuentas y agrega las columnas de las versiones nuevas (qué atiende cada quien y cuándo)."""
    with db.lock:
        db.cx.executescript(ESQUEMA_USUARIOS)
        hay = [r["name"] for r in db.cx.execute("PRAGMA table_info(usuarios)")]
        for c, t in (("recibe", "INTEGER"), ("atiende", "TEXT"), ("turno", "TEXT"), ("dias", "TEXT"), ("ausente", "TEXT"), ("visto", "TEXT")):
            if c not in hay:
                db.cx.execute(f"ALTER TABLE usuarios ADD COLUMN {c} {t}")
        db.cx.commit()


class ErrorCuenta(ValueError):
    pass


# ---------- secreto de firma ----------
def _secreto() -> bytes:
    if os.getenv("APP_SECRETO"):
        return os.environ["APP_SECRETO"].encode()
    ruta = Path(RUTA_DB).parent / "secreto.key"
    if not ruta.exists():
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(secrets.token_hex(32))
        try:
            ruta.chmod(0o600)
        except OSError:
            pass
    return ruta.read_text().strip().encode()


SECRETO = _secreto()


def firmar(datos: dict) -> str:
    cuerpo = base64.urlsafe_b64encode(json.dumps(datos, separators=(",", ":")).encode()).decode().rstrip("=")
    firma = hmac.new(SECRETO, cuerpo.encode(), hashlib.sha256).hexdigest()
    return f"{cuerpo}.{firma}"


def verificar(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    cuerpo, firma = token.rsplit(".", 1)
    if not hmac.compare_digest(firma, hmac.new(SECRETO, cuerpo.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        datos = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
    except ValueError:
        return None
    return datos if datos.get("e", 0) > time.time() else None


# ---------- contraseñas ----------
def hash_clave(clave: str) -> str:
    sal = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), ITER).hex()
    return f"pbkdf2${ITER}${sal}${h}"


def revisar_clave(clave: str, guardada: str) -> bool:
    try:
        _, it, sal, h = guardada.split("$")
        prueba = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), int(it)).hex()
        return hmac.compare_digest(prueba, h)
    except (ValueError, AttributeError):
        return False


def validar_clave(clave: str):
    if len(clave) < 8:
        raise ErrorCuenta("La contraseña debe tener al menos 8 caracteres.")
    if clave.isdigit() or clave.isalpha():
        raise ErrorCuenta("Usa letras y números en la contraseña.")


def clave_temporal() -> str:
    palabras = ["agua", "luna", "sol", "rio", "mar", "nube", "faro", "puerto", "brisa", "ola", "coral", "playa"]
    return f"{secrets.choice(palabras)}-{secrets.choice(palabras)}-{secrets.randbelow(900) + 100}"


# ---------- bloqueo por intentos ----------
class Limitador:
    def __init__(self, maximo=5, ventana=600, bloqueo=300):
        self.maximo, self.ventana, self.bloqueo = maximo, ventana, bloqueo
        self.fallos: dict[str, list[float]] = {}

    def bloqueado(self, *claves, maximo: int | None = None) -> int:
        t = time.time()
        for c in claves:
            fs = [x for x in self.fallos.get(c, []) if t - x < self.ventana]
            self.fallos[c] = fs
            if len(fs) >= (maximo or self.maximo) and t - fs[-1] < self.bloqueo:
                return int(self.bloqueo - (t - fs[-1])) + 1
        return 0

    def fallo(self, *claves):
        for c in claves:
            self.fallos.setdefault(c, []).append(time.time())

    def limpiar(self, *claves):
        for c in claves:
            self.fallos.pop(c, None)


# ---------- almacén de usuarios ----------
PUBLICOS = ("id", "nombre", "usuario", "correo", "rol", "origen", "activo", "tema", "creado", "ultimo_acceso")


def publico(u: dict) -> dict:
    return {k: (bool(u[k]) if k == "activo" else u[k]) for k in PUBLICOS}


class Cuentas:
    def __init__(self, db: DB):
        self.db = db
        preparar(db)
        self.limitador = Limitador()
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
            validar_clave(clave)
        uid = self.db._q("INSERT INTO usuarios(nombre,usuario,correo,rol,origen,clave,creado) VALUES(?,?,?,?,?,?,?)",
                         (nombre[:80], usuario, (correo or "").strip().lower(), rol, origen,
                          hash_clave(clave) if clave else "", ahora())).lastrowid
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
            if not act:
                permitidos["ver"] = u["ver"] + 1          # cierra sus sesiones
        if "correo" in cambios:
            c = str(cambios["correo"]).strip().lower()
            if c and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", c):
                raise ErrorCuenta("El correo no parece válido.")
            permitidos["correo"] = c
        if permitidos:
            sets = ", ".join(f"{k}=?" for k in permitidos)
            self.db._q(f"UPDATE usuarios SET {sets} WHERE id=?", [*permitidos.values(), uid])
        return publico(self.por_id(uid))

    def poner_clave(self, uid, clave):
        validar_clave(clave)
        u = self.por_id(uid)
        self.db._q("UPDATE usuarios SET clave=?, ver=? WHERE id=?", (hash_clave(clave), u["ver"] + 1, uid))

    def registrar_acceso(self, uid):
        self.db._q("UPDATE usuarios SET ultimo_acceso=? WHERE id=?", (ahora(), uid))

    # ---------- inicio de sesión ----------
    def entrar(self, usuario: str, clave: str, ip: str) -> dict:
        usuario = (usuario or "").strip().lower()
        # en una oficina todos salen con la misma dirección: 5 fallos bloquean a esa persona ahí, no a los demás;
        # 40 desde la misma dirección, o 25 contra la misma cuenta, ya parecen un ataque
        aqui = f"u:{usuario}|{ip}"
        espera = self.limitador.bloqueado(aqui) or self.limitador.bloqueado("ip:" + ip, maximo=40) or self.limitador.bloqueado("u:" + usuario, maximo=25)
        if espera:
            raise ErrorCuenta(f"Demasiados intentos. Espera {max(1, espera // 60)} min y vuelve a intentar.")
        u = self.por_usuario(usuario) or self.por_correo(usuario)
        if not u or not u["clave"] or not revisar_clave(clave or "", u["clave"]):
            self.limitador.fallo(aqui, "u:" + usuario, "ip:" + ip)
            raise ErrorCuenta("Usuario o contraseña incorrectos.")
        if not u["activo"]:
            raise ErrorCuenta("Tu cuenta está desactivada. Habla con un administrador.")
        self.limitador.limpiar(aqui, "u:" + usuario)
        self.registrar_acceso(u["id"])
        return u

    def token_sesion(self, u: dict, recordar=False) -> tuple[str, int]:
        dur = DURACION_LARGA if recordar else DURACION
        return firmar({"u": u["id"], "v": u["ver"], "e": int(time.time()) + dur}), dur

    def de_token(self, token) -> dict | None:
        d = verificar(token)
        if not d:
            return None
        u = self.por_id(d.get("u"))
        if not u or not u["activo"] or u["ver"] != d.get("v"):
            return None
        return u


# ---------- inicio de sesión institucional (OpenID Connect) ----------
def proveedores() -> dict:
    p = {}
    if os.getenv("MS_CLIENT_ID") and os.getenv("MS_CLIENT_SECRET"):
        t = os.getenv("MS_TENANT", "organizations")
        base = f"https://login.microsoftonline.com/{t}/oauth2/v2.0"
        p["microsoft"] = {"nombre": "Microsoft", "auth": base + "/authorize", "token": base + "/token",
                          "id": os.environ["MS_CLIENT_ID"], "secreto": os.environ["MS_CLIENT_SECRET"], "tenant": t}
    if os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"):
        p["google"] = {"nombre": "Google", "auth": "https://accounts.google.com/o/oauth2/v2/auth",
                       "token": "https://oauth2.googleapis.com/token", "id": os.environ["GOOGLE_CLIENT_ID"],
                       "secreto": os.environ["GOOGLE_CLIENT_SECRET"], "dominio": os.getenv("GOOGLE_DOMINIO", "")}
    return p


def url_autorizacion(prov: str, redirect_uri: str) -> tuple[str, str]:
    """Devuelve (url a la que se manda a la persona, cookie firmada con state y nonce)."""
    cfg = proveedores()[prov]
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    q = {"client_id": cfg["id"], "response_type": "code", "redirect_uri": redirect_uri,
         "scope": "openid profile email", "state": state, "nonce": nonce, "prompt": "select_account"}
    if prov == "google" and cfg.get("dominio"):
        q["hd"] = cfg["dominio"]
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


MS_CONSUMIDORES = "9188040d-6c67-4c5b-b112-36a304b66dad"   # cuentas personales (Hotmail, Outlook.com)


def validar_identidad(prov: str, c: dict, nonce: str) -> tuple[str, str]:
    """Revisa emisor, audiencia, vigencia, nonce y dominio. Devuelve (correo, nombre)."""
    cfg = proveedores()[prov]
    if c.get("aud") != cfg["id"] or c.get("nonce") != nonce or c.get("exp", 0) < time.time():
        raise ErrorCuenta("No se pudo verificar la identidad.")
    if prov == "microsoft":
        iss, t = c.get("iss", ""), cfg["tenant"]
        if t in ("organizations", "common"):
            if not iss.startswith("https://login.microsoftonline.com/") or c.get("tid") == MS_CONSUMIDORES:
                raise ErrorCuenta("Usa tu cuenta institucional, no una personal.")
        elif iss != f"https://login.microsoftonline.com/{t}/v2.0":
            raise ErrorCuenta("Esa cuenta no pertenece a tu organización.")
        correo = (c.get("email") or c.get("preferred_username") or "").lower()
    else:
        if c.get("iss") not in ("https://accounts.google.com", "accounts.google.com") or not c.get("email_verified"):
            raise ErrorCuenta("No se pudo verificar la cuenta de Google.")
        if cfg.get("dominio") and c.get("hd") != cfg["dominio"]:
            raise ErrorCuenta("Usa tu cuenta de la organización.")
        correo = (c.get("email") or "").lower()
    if not correo or "@" not in correo:
        raise ErrorCuenta("La cuenta no tiene correo.")
    dominios = [d.strip().lower() for d in os.getenv("DOMINIOS_PERMITIDOS", "").split(",") if d.strip()]
    if dominios and correo.split("@")[1] not in dominios:
        raise ErrorCuenta("Ese correo no pertenece a la organización.")
    return correo, (c.get("name") or correo.split("@")[0])[:80]


def usuario_institucional(cuentas: Cuentas, prov: str, correo: str, nombre: str) -> dict:
    u = cuentas.por_correo(correo)
    if not u:
        if os.getenv("ALTA_AUTOMATICA", "1") == "0":
            raise ErrorCuenta("Tu cuenta aún no está dada de alta. Pide a un administrador que te agregue.")
        if not cuentas.hay_usuarios():
            raise ErrorCuenta("Primero hay que hacer la configuración inicial con el código del servidor.")
        cuentas.crear(nombre, correo, None, "equipo", correo, prov)
        u = cuentas.por_correo(correo)
    if not u["activo"]:
        raise ErrorCuenta("Tu cuenta está desactivada. Habla con un administrador.")
    cuentas.registrar_acceso(u["id"])
    return u

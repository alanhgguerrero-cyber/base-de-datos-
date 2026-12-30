"""Piezas de seguridad que no dependen de la base de datos: contraseñas, firmas, códigos de dos pasos y límites.

Todo usa la biblioteca estándar de Python. Lo que se guarda en la base nunca sirve para entrar por sí solo:
las contraseñas van con PBKDF2 y sal propia, los enlaces, las sesiones y los códigos de respaldo como huella SHA-256,
y la llave de los dos pasos cifrada con el secreto del servidor (que no viaja en los respaldos).
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

from .db import RUTA_DB

ITER = 600_000             # lo que recomienda OWASP para PBKDF2-SHA256; las guardadas con menos se actualizan al entrar
MIN_CLAVE = 10


class ErrorCuenta(ValueError):
    pass


# ---------- secreto del servidor y firmas ----------
def _secreto() -> bytes:
    if os.getenv("APP_SECRETO"):
        return os.environ["APP_SECRETO"].encode()
    ruta = Path(RUTA_DB).parent / "secreto.key"
    if not ruta.exists():
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.touch(mode=0o600)
        ruta.write_text(secrets.token_hex(32))
    try:
        ruta.chmod(0o600)
    except OSError:
        pass
    return ruta.read_text().strip().encode()


SECRETO = _secreto()


def huella(texto: str) -> str:
    """Lo que se guarda de un enlace, una sesión o un código: sirve para reconocerlo, no para usarlo."""
    return hashlib.sha256(texto.encode()).hexdigest()


def firmar(datos: dict) -> str:
    cuerpo = base64.urlsafe_b64encode(json.dumps(datos, separators=(",", ":")).encode()).decode().rstrip("=")
    return f"{cuerpo}.{hmac.new(SECRETO, cuerpo.encode(), hashlib.sha256).hexdigest()}"


def verificar(token: str | None) -> dict | None:
    if not token or "." not in token or not token.isascii():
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
# Las primeras que prueba cualquier atacante. Se comparan sin números, signos ni acentos: «Password2026!» también cae.
COMUNES = set("""password passwd pass contrasena contrasenia contra clave claves miclave secreto secreta admin administrador
administrator root usuario user invitado guest bienvenido bienvenida welcome hola holahola holamundo qwerty qwertyuiop qwertyui
asdf asdfgh asdfghjkl zxcvbn zxcvbnm abc abcd abcdef abcdefg abcdefgh abcdefghij iloveyou teamo teamomucho tequiero tequieromucho
amor amorcito princesa princess dragon monkey sunshine superman batman pokemon naruto mexico vivamexico mexicano guadalajara
monterrey america clubamerica chivas cruzazul pumas tigres barcelona realmadrid messi ronaldo futbol football baseball
estrella corazon familia mifamilia jesus dios diosesamor maria jose juan alejandro carlos daniel fernanda andrea
letmein login master shadow michael jessica trustno temporal temporada cambiame cambiar changeme prueba pruebas test testing
trabajo oficina reporte reportes sistema empresa seguridad operaciones mantenimiento verano invierno primavera otono
enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre
lunes martes miercoles jueves viernes sabado domingo""".split())


def _llano(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _en_fila(t: str) -> bool:
    """«1234567890», «abcdefghij», «9876543210»: cada letra sigue a la anterior."""
    pasos = {ord(b) - ord(a) for a, b in zip(t, t[1:])}
    return pasos <= {1, -9} or pasos <= {-1, 9}


def validar_clave(clave: str, *personales: str):
    """Pide que sea larga y que no sea de las que se adivinan. No obliga a poner signos raros: eso solo lleva a apuntarla."""
    if len(clave) < MIN_CLAVE:
        raise ErrorCuenta(f"La contraseña debe tener al menos {MIN_CLAVE} caracteres. Una frase corta funciona bien.")
    if len(clave) > 200:
        raise ErrorCuenta("La contraseña es demasiado larga (máximo 200 caracteres).")
    llana = _llano(clave)
    letras = re.sub(r"[^a-zñ]", "", llana)
    if clave.isdigit() or len(set(llana)) < 5 or _en_fila(llana) or letras in COMUNES:
        raise ErrorCuenta("Esa contraseña es de las primeras que probaría un atacante. Usa una frase corta, por ejemplo tres palabras.")
    for p in personales:
        for parte in re.split(r"[^a-z0-9ñ]+", _llano(p or "")):
            if len(parte) >= 4 and parte in llana and len(llana.replace(parte, "")) < 6:
                raise ErrorCuenta("No uses tu nombre ni tu usuario como contraseña.")


def hash_clave(clave: str) -> str:
    sal = secrets.token_hex(16)
    return f"pbkdf2${ITER}${sal}${hashlib.pbkdf2_hmac('sha256', clave.encode(), sal.encode(), ITER).hex()}"


def revisar_clave(clave: str, guardada: str) -> bool:
    try:
        _, it, sal, h = guardada.split("$")
        return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), int(it)).hex(), h)
    except (ValueError, AttributeError):
        hashlib.pbkdf2_hmac("sha256", clave.encode(), b"nadie", ITER)      # tarda lo mismo: no se puede saber si la cuenta existe
        return False


def anticuada(guardada: str) -> bool:
    return int(guardada.split("$")[1]) < ITER


# ---------- verificación en dos pasos (TOTP, RFC 6238: Google Authenticator, Microsoft Authenticator, Authy…) ----------
PASO_S = 30


def nueva_llave() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _codigo(llave: str, cuenta: int) -> str:
    h = hmac.new(base64.b32decode(llave), struct.pack(">Q", cuenta), hashlib.sha1).digest()
    i = h[-1] & 15
    return f"{(struct.unpack('>I', h[i:i + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def codigo_actual(llave: str, t: float | None = None) -> str:
    return _codigo(llave, int((t or time.time()) // PASO_S))


def revisar_codigo(llave: str, codigo: str, ultimo: int = 0) -> int | None:
    """Momento (de 30 s) al que corresponde el código, o None. Acepta 30 s de desfase del reloj; un código usado ya no sirve."""
    codigo = re.sub(r"\D", "", codigo or "")
    ya = int(time.time() // PASO_S)
    for c in (ya, ya - 1, ya + 1):
        if c > ultimo and hmac.compare_digest(_codigo(llave, c), codigo):
            return c
    return None


def cifrar_llave(llave: str) -> str:
    """Cifra los 20 bytes de la llave con un flujo HMAC del secreto del servidor y un número único."""
    n, dato = secrets.token_bytes(16), base64.b32decode(llave)
    flujo = hmac.new(SECRETO, b"dos-pasos" + n, hashlib.sha256).digest()
    return base64.b64encode(n + bytes(a ^ b for a, b in zip(dato, flujo))).decode()


def descifrar_llave(guardada: str) -> str:
    b = base64.b64decode(guardada)
    flujo = hmac.new(SECRETO, b"dos-pasos" + b[:16], hashlib.sha256).digest()
    return base64.b32encode(bytes(x ^ y for x, y in zip(b[16:], flujo))).decode()


def enlace_llave(llave: str, usuario: str, sistema: str = "Reportes") -> str:
    return f"otpauth://totp/{quote(sistema)}:{quote(usuario)}?secret={llave}&issuer={quote(sistema)}"


def qr_svg(texto: str) -> str:
    """Código QR como imagen vectorial, hecho aquí mismo: la llave nunca pasa por un servicio de internet."""
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    q = QRCode(None, QRErrorCorrectLevel.M)
    q.addData(texto)
    q.make()
    n = q.getModuleCount()
    d = "".join(f"M{x + 4} {y + 4}h1v1h-1z" for y in range(n) for x in range(n) if q.isDark(y, x))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n + 8} {n + 8}" shape-rendering="crispEdges" role="img" '
            f'aria-label="Código QR"><path fill="#fff" d="M0 0h{n + 8}v{n + 8}H0z"/><path fill="#000" d="{d}"/></svg>')


LETRAS = "abcdefghjkmnpqrstuvwxyz23456789"         # sin l, i, o, 0, 1: se confunden al copiarlas a mano


def codigos_respaldo(n: int = 8) -> list[str]:
    def parte():
        return "".join(secrets.choice(LETRAS) for _ in range(5))
    return [f"{parte()}-{parte()}" for _ in range(n)]


def llano_respaldo(codigo: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (codigo or "").lower())


# ---------- límite de intentos ----------
class Limitador:
    def __init__(self, maximo=5, ventana=600, bloqueo=300):
        self.maximo, self.ventana, self.bloqueo = maximo, ventana, bloqueo
        self.fallos: dict[str, list[float]] = {}

    def _recientes(self, c: str) -> list[float]:
        t = time.time()
        fs = [x for x in self.fallos.get(c, []) if t - x < self.ventana]
        if fs:
            self.fallos[c] = fs
        else:
            self.fallos.pop(c, None)
        return fs

    def bloqueado(self, *claves, maximo: int | None = None) -> int:
        for c in claves:
            fs = self._recientes(c)
            if len(fs) >= (maximo or self.maximo) and time.time() - fs[-1] < self.bloqueo:
                return int(self.bloqueo - (time.time() - fs[-1])) + 1
        return 0

    def fallo(self, *claves):
        if len(self.fallos) > 5000:                     # un ataque con miles de nombres inventados no llena la memoria
            for c in list(self.fallos):
                self._recientes(c)
            while len(self.fallos) > 5000:
                self.fallos.pop(next(iter(self.fallos)), None)
        for c in claves:
            self.fallos.setdefault(c, []).append(time.time())

    def limpiar(self, *claves):
        for c in claves:
            self.fallos.pop(c, None)


# ---------- de dónde viene cada quien ----------
def cabecera_ip() -> str:
    """Encabezado donde el proveedor pone la dirección verdadera. En Render es el de Cloudflare, que no se puede falsificar desde
    fuera; en otro servidor se indica con IP_CABECERA. Sin nada de eso vale la dirección de la conexión."""
    return os.getenv("IP_CABECERA") or ("cf-connecting-ip" if os.getenv("RENDER") else "")


def ip_de(request) -> str:
    cab = cabecera_ip()
    return ((request.headers.get(cab, "") if cab else "") or (request.client.host if request.client else "") or "?").strip()[:64]


def es_https(request) -> bool:
    return request.url.scheme == "https" or bool(os.getenv("RENDER"))


NAVEGADORES = (("Edg", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser", "Samsung Internet"), ("Firefox", "Firefox"), ("FxiOS", "Firefox"),
               ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari"))
SISTEMAS = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"), ("Macintosh", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux"))


def dispositivo(agente: str) -> str:
    """«Chrome en Windows»: lo justo para que la persona reconozca su equipo."""
    def busca(lista):
        return next((n for marca, n in lista if marca in (agente or "")), "")
    nav, sis = busca(NAVEGADORES), busca(SISTEMAS)
    return f"{nav} en {sis}" if nav and sis else nav or sis or "Equipo desconocido"

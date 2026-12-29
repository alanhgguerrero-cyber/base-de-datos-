"""Servidor web del sistema de reportes.

Arranque:   uvicorn main:app --host 0.0.0.0 --port 8000
Abre:       http://localhost:8000

La primera vez pide crear la cuenta de administrador con un código que se muestra en la
ventana del servidor (o en los registros de Render). Después, cada persona entra con su cuenta.

Variables de entorno opcionales:
  APP_TOKEN_ENTRADA         token que Make.com u otro sistema manda (encabezado X-Token) a /api/mensajes.
                            Sin él, /api/mensajes solo acepta a quien ya entró con su cuenta.
  WHATSAPP_VERIFY_TOKEN     token de verificación del webhook de WhatsApp Business (Meta).
  WHATSAPP_APP_SECRET       clave secreta de la app de Meta: comprueba que los mensajes de verdad vienen de WhatsApp.
                            Es obligatoria para recibirlos (WHATSAPP_SIN_FIRMA=1 la omite, solo para pruebas).
  APP_SECRETO               clave para firmar sesiones (si no, se crea datos/secreto.key).
  APP_CODIGO_INICIAL        código para la configuración inicial (si no, se genera uno al azar).
  SEMBRAR=0                 no llenar la tabla con reportes sintéticos la primera vez.
  PILOTO=0                  no encender el piloto automático.
  Inicio institucional:     ver sistema/cuentas.py (MS_CLIENT_ID, GOOGLE_CLIENT_ID, …).
"""
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import threading
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel as _BaseModel, model_validator
from starlette.concurrency import run_in_threadpool

from sistema import analitica, automata, catalogos, cuentas as cu, importar
from sistema.asignacion import REVISAR, ErrorEquipo
from sistema.db import DIAS, limpiar
from sistema.exportar import EXPORTADORES, FORMATOS
from sistema.piloto import INFORMES, Piloto
from sistema.servicio import ErrorValidacion, Ocupado, Servicio

AQUI = Path(__file__).parent
app = FastAPI(title="Reportes IA", docs_url="/api/docs")
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)   # la lista completa viaja varias veces más ligera
svc = Servicio()
cuentas = cu.Cuentas(svc.db)

TOKEN_ENTRADA = os.getenv("APP_TOKEN_ENTRADA")
TOKEN_WA = os.getenv("WHATSAPP_VERIFY_TOKEN")
SECRETO_WA = os.getenv("WHATSAPP_APP_SECRET")
WA_SIN_FIRMA = os.getenv("WHATSAPP_SIN_FIRMA") == "1"

PUBLICAS = ("/static/", "/entrar", "/auth/", "/api/webhook/", "/api/mensajes", "/api/sesion",
            "/api/inicial", "/api/salud", "/favicon.ico")
SOLO_ADMIN = (("DELETE", "/api/reportes/"), ("POST", "/api/simulador"), ("POST", "/api/modelo/reentrenar"),
              ("*", "/api/usuarios"))
ABRIR_REPORTE = re.compile(r"/api/reportes/\d+")


def _limpio(v):
    """Quita caracteres invisibles o rotos de todo lo que llega, para que nunca se guarden."""
    if isinstance(v, str):
        return limpiar(v)
    if isinstance(v, dict):
        return {_limpio(k): _limpio(x) for k, x in v.items()}
    return [_limpio(x) for x in v] if isinstance(v, list) else v


class BaseModel(_BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _sin_basura(cls, v):
        return _limpio(v)


# ---------- sesión ----------
@app.middleware("http")
async def sesion(request: Request, call_next):
    ruta = request.url.path
    request.state.usuario = cuentas.de_token(request.cookies.get(cu.COOKIE))
    if not ruta.startswith(PUBLICAS) and ruta != "/entrar":
        u = request.state.usuario
        if not u:
            if ruta.startswith("/api/"):
                return JSONResponse({"error": "Tu sesión terminó. Vuelve a entrar."}, 401)
            return RedirectResponse("/entrar", 303)
        for metodo, prefijo in SOLO_ADMIN:
            if ruta.startswith(prefijo) and metodo in ("*", request.method) and u["rol"] != "admin" and "/compartir/" not in ruta:
                return JSONResponse({"error": "Solo un administrador puede hacer esto."}, 403)
        # abrir una página o hacer algo es señal de que la persona está; que la pantalla se refresque sola, no
        if request.method != "GET" or ruta in ("/", "/hoja") or ABRIR_REPORTE.fullmatch(ruta):
            svc.equipo.visto(u)
    respuesta = await call_next(request)
    if ruta.startswith(("/api/", "/entrar", "/hoja")) or ruta == "/":
        respuesta.headers["Cache-Control"] = "no-store"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    return respuesta


def yo(request: Request) -> dict:
    return request.state.usuario


def poner_cookie(resp: Response, request: Request, u: dict, recordar=False):
    token, dur = cuentas.token_sesion(u, recordar)
    resp.set_cookie(cu.COOKIE, token, max_age=dur, httponly=True, samesite="lax",
                    secure=request.url.scheme == "https", path="/")


@app.exception_handler(ErrorValidacion)
async def _e1(_, e):
    return JSONResponse({"error": str(e)}, 409 if isinstance(e, Ocupado) else 400)


@app.exception_handler(ErrorEquipo)
async def _e5(_, e):
    return JSONResponse({"error": str(e)}, 400)


@app.exception_handler(OverflowError)
async def _e6(_, e):                                  # un número de reporte absurdo: no existe
    return JSONResponse({"error": "Ese número no existe."}, 404)


@app.exception_handler(cu.ErrorCuenta)
async def _e3(_, e):
    return JSONResponse({"error": str(e)}, 400)


@app.exception_handler(automata.TransicionInvalida)
async def _e2(_, e):
    return JSONResponse({"error": str(e)}, 409)


# ---------- arranque ----------
def sembrar(n=30):
    rng = random.Random(42)
    for _ in range(n):
        r = svc.mensaje_sintetico()
        dado = rng.random()
        if r["estado"] == "Por revisar" and dado < 0.3:
            svc.confirmar(r["id"], "Equipo (ejemplo)")
        elif r["estado"] == "Pendiente" and dado < 0.55:
            svc.editar(r["id"], "estado", "En proceso", "Equipo (ejemplo)")
            if dado < 0.35:
                svc.editar(r["id"], "estado", "Atendido", "Equipo (ejemplo)")


if os.getenv("SEMBRAR", "1") != "0" and not svc.db.listar():
    sembrar()

piloto = Piloto(svc)
if os.getenv("PILOTO", "1") != "0":
    piloto.iniciar()

if not cuentas.hay_usuarios():
    print("\n" + "=" * 62 + "\n  CONFIGURACIÓN INICIAL\n  Abre el sistema en el navegador y escribe este código\n"
          f"  para crear la cuenta de administrador:   {cuentas.codigo_inicial}\n" + "=" * 62 + "\n", flush=True)


# ---------- modelos de entrada ----------
class Mensaje(BaseModel):
    texto: str
    canal: str = "Formulario"
    remitente: str = ""
    elegidos: dict | None = None
    tabla_id: int | None = None
    externo_id: str = ""            # número del mensaje en el sistema de origen: si se repite, no se duplica


class Lote(BaseModel):
    cambios: list[dict] = []
    nuevos: list[dict] = []
    tabla_id: int | None = None


class NuevaTabla(BaseModel):
    nombre: str = ""
    fecha: str = ""
    compartida: bool = False


class CambioTabla(BaseModel):
    nombre: str


class Edicion(BaseModel):
    campo: str
    valor: str
    antes: str | None = None        # lo que se veía al editar: si alguien más lo cambió, se avisa


class Reparto(BaseModel):
    usuario_id: int | None = None
    nota: str = ""


class Compartir(BaseModel):
    usuarios: list[int]
    nota: str = ""
    puede_editar: bool = False


class CambioEquipo(BaseModel):
    atiende: list[str] | None = None
    turno: str | None = None
    dias: str | None = None
    recibe: bool | None = None
    ausente: bool | None = None


class Sim(BaseModel):
    activo: bool
    intervalo: int | None = None


class Entrada(BaseModel):
    usuario: str
    clave: str
    recordar: bool = False


class Inicial(BaseModel):
    codigo: str
    nombre: str
    usuario: str
    clave: str


class NuevoUsuario(BaseModel):
    nombre: str
    usuario: str
    correo: str = ""
    rol: str = "equipo"


class CambioUsuario(BaseModel):
    nombre: str | None = None
    correo: str | None = None
    rol: str | None = None
    activo: bool | None = None


class Perfil(BaseModel):
    nombre: str | None = None
    tema: str | None = None


class CambioClave(BaseModel):
    actual: str = ""
    nueva: str


# ---------- sesión y cuentas ----------
@app.get("/api/salud")
def salud():
    return {"ok": True}


@app.get("/api/inicial")
def info_entrada():
    """Lo que necesita la pantalla de entrada: si falta configurar y qué proveedores hay."""
    return {"configurar": not cuentas.hay_usuarios(),
            "proveedores": [{"id": k, "nombre": v["nombre"]} for k, v in cu.proveedores().items()]}


@app.post("/api/inicial")
def configuracion_inicial(d: Inicial, request: Request):
    if cuentas.hay_usuarios():
        raise HTTPException(409, "La configuración inicial ya se hizo.")
    espera = cuentas.limitador.bloqueado("inicial")
    if espera:
        raise cu.ErrorCuenta("Demasiados intentos. Espera unos minutos.")
    if not secrets.compare_digest(d.codigo.strip(), cuentas.codigo_inicial):
        cuentas.limitador.fallo("inicial")
        raise cu.ErrorCuenta("El código no coincide con el que aparece en la ventana del servidor.")
    cuentas.crear(d.nombre, d.usuario, d.clave, "admin")
    u = cuentas.entrar(d.usuario, d.clave, request.client.host if request.client else "")
    resp = JSONResponse({"usuario": cu.publico(u)})
    poner_cookie(resp, request, u)
    return resp


@app.post("/api/sesion")
def iniciar_sesion(d: Entrada, request: Request):
    u = cuentas.entrar(d.usuario, d.clave, request.client.host if request.client else "")
    resp = JSONResponse({"usuario": cu.publico(u)})
    poner_cookie(resp, request, u, d.recordar)
    return resp


@app.delete("/api/sesion")
def cerrar_sesion():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(cu.COOKIE, path="/")
    return resp


@app.get("/api/yo")
def mi_cuenta(request: Request):
    return cu.publico(yo(request))


@app.patch("/api/yo")
def editar_mi_cuenta(p: Perfil, request: Request):
    return cuentas.actualizar(yo(request)["id"], **p.model_dump(exclude_none=True))


@app.post("/api/yo/clave")
def cambiar_mi_clave(c: CambioClave, request: Request):
    u = yo(request)
    if u["origen"] != "local" and not u["clave"]:
        raise cu.ErrorCuenta("Entras con tu cuenta institucional; la contraseña se cambia allá.")
    if not cu.revisar_clave(c.actual, u["clave"]):
        raise cu.ErrorCuenta("La contraseña actual no es correcta.")
    cuentas.poner_clave(u["id"], c.nueva)
    resp = JSONResponse({"ok": True})
    poner_cookie(resp, request, cuentas.por_id(u["id"]))      # sigue con sesión, las demás se cierran
    return resp


@app.get("/api/usuarios")
def usuarios():
    return cuentas.listar()


@app.post("/api/usuarios")
def crear_usuario(n: NuevoUsuario):
    temporal = cu.clave_temporal()
    u = cuentas.crear(n.nombre, n.usuario, temporal, n.rol, n.correo)
    return {"usuario": u, "clave_temporal": temporal}


@app.patch("/api/usuarios/{uid}")
def cambiar_usuario(uid: int, c: CambioUsuario, request: Request):
    if uid == yo(request)["id"] and (c.activo is False or (c.rol and c.rol != "admin")):
        raise cu.ErrorCuenta("No puedes quitarte a ti mismo el acceso de administrador.")
    r = cuentas.actualizar(uid, **c.model_dump(exclude_none=True))
    if c.activo is False:
        svc.equilibrar()                                # lo que tenía pasa a otras personas
    return r


@app.post("/api/usuarios/{uid}/clave")
def restablecer_clave(uid: int):
    if not cuentas.por_id(uid):
        raise cu.ErrorCuenta("Esa persona no existe.")
    temporal = cu.clave_temporal()
    cuentas.poner_clave(uid, temporal)
    return {"clave_temporal": temporal}


# ---------- inicio institucional (OpenID Connect) ----------
def _redirect_uri(request: Request, prov: str) -> str:
    base = os.getenv("APP_URL", str(request.base_url)).rstrip("/")
    return f"{base}/auth/{prov}/callback"


@app.get("/auth/{prov}")
def auth_iniciar(prov: str, request: Request):
    if prov not in cu.proveedores():
        return RedirectResponse("/entrar?error=" + quote("Ese inicio de sesión no está configurado."), 303)
    url, cookie = cu.url_autorizacion(prov, _redirect_uri(request, prov))
    resp = RedirectResponse(url, 303)
    resp.set_cookie(cu.COOKIE_OIDC, cookie, max_age=600, httponly=True, samesite="lax",
                    secure=request.url.scheme == "https", path="/auth/")
    return resp


@app.get("/auth/{prov}/callback")
def auth_volver(prov: str, request: Request, code: str = "", state: str = "", error: str = ""):
    def fallo(msg):
        r = RedirectResponse("/entrar?error=" + quote(msg), 303)
        r.delete_cookie(cu.COOKIE_OIDC, path="/auth/")
        return r
    if error:
        return fallo("Se canceló el inicio de sesión.")
    guardado = cu.verificar(request.cookies.get(cu.COOKIE_OIDC))
    if not guardado or guardado.get("p") != prov or not secrets.compare_digest(guardado.get("s", ""), state):
        return fallo("La solicitud expiró. Intenta de nuevo.")
    try:
        datos = cu.intercambiar_codigo(prov, code, _redirect_uri(request, prov))
        correo, nombre = cu.validar_identidad(prov, datos, guardado["n"])
        u = cu.usuario_institucional(cuentas, prov, correo, nombre)
    except cu.ErrorCuenta as e:
        return fallo(str(e))
    except Exception:  # noqa: BLE001 — red caída, proveedor no responde…
        return fallo("No se pudo conectar con el proveedor. Intenta más tarde.")
    resp = RedirectResponse("/", 303)
    resp.delete_cookie(cu.COOKIE_OIDC, path="/auth/")
    poner_cookie(resp, request, u)
    return resp


# ---------- reportes ----------
def opciones() -> dict:
    o = svc.opciones()
    return {"tipos": o["tipo"], "areas": o["area"], "personas": o["persona"]}


@app.get("/api/config")
def config(request: Request):
    return {**opciones(),
            "prioridades": catalogos.PRIORIDADES, "canales": catalogos.CANALES,
            "estados": automata.ESTADOS, "buckets": catalogos.BUCKETS, "revisar": REVISAR,
            "transiciones": {e: automata.siguientes(e) for e in automata.ESTADOS},
            "eventos": automata.EVENTO_NOMBRE, "umbral": catalogos.UMBRAL_CONFIANZA,
            "objetivos": catalogos.TIEMPO_OBJETIVO_MIN, "yo": cu.publico(yo(request)),
            "proveedores": [v["nombre"] for v in cu.proveedores().values()]}


def con_nombres(filas: list[dict]) -> list[dict]:
    """Agrega el nombre de quien tiene asignado cada reporte."""
    n = {u["id"]: u["nombre"] for u in cuentas.listar()}
    return [{**f, "asignado": n.get(f["asignado_id"], "")} for f in filas]


def del_equipo(u: dict) -> dict:
    return {"equipo": svc.equipo.lista(), "compartidos": svc.db.compartidos_para(u["id"])}


@app.get("/api/reportes")
def reportes(request: Request):
    return {"version": svc.db.version(), "filas": con_nombres(svc.db.listar()), **del_equipo(yo(request)),
            "simulador": {"activo": svc.sim_activo, "intervalo": svc.sim_intervalo},
            "entrenando": svc.entrenando, "opciones": opciones()}


# ---------- listas de opciones (tipos, áreas y personas que agrega el equipo) ----------
class Opcion(BaseModel):
    campo: str
    valor: str
    bandeja: str = ""


@app.get("/api/catalogo")
def catalogo(request: Request):
    u = yo(request)
    return [{**e, "puede_quitar": u["rol"] == "admin" or e["creador_id"] == u["id"]} for e in svc.db.catalogo()]


@app.post("/api/catalogo")
def agregar_opcion(o: Opcion, request: Request):
    u = yo(request)
    return {"valor": svc.agregar_opcion(o.campo, o.valor, u["nombre"], u["id"], o.bandeja), "opciones": opciones()}


@app.delete("/api/catalogo/{oid}")
def quitar_opcion(oid: int, request: Request):
    u = yo(request)
    e = next((x for x in svc.db.catalogo() if x["id"] == oid), None)
    if e and u["rol"] != "admin" and e["creador_id"] != u["id"]:
        raise SinPermiso("Solo la puede quitar quien la agregó o un administrador.")
    svc.quitar_opcion(oid)
    return {"opciones": opciones()}


@app.get("/api/version")
def version():
    return {"version": svc.db.version(), "entrenando": svc.entrenando}


@app.post("/api/mensajes")
def nuevo_mensaje(m: Mensaje, request: Request):
    """Entrada para Make.com u otros sistemas: con el encabezado X-Token, o desde una cuenta si no hay token definido."""
    if TOKEN_ENTRADA and not secrets.compare_digest(request.headers.get("x-token", ""), TOKEN_ENTRADA):
        raise HTTPException(401, "Token inválido")
    if not TOKEN_ENTRADA and not yo(request):
        raise HTTPException(403, "Falta definir APP_TOKEN_ENTRADA en el servidor para recibir mensajes de otros sistemas.")
    return svc.ingresar(m.texto, m.canal, m.remitente, externo_id=m.externo_id)


# ---------- permisos: todos ven todo; cada hoja la edita su dueño (y los administradores) ----------
class SinPermiso(Exception):
    pass


@app.exception_handler(SinPermiso)
async def _e4(_, e):
    return JSONResponse({"error": str(e)}, 403)


def dueno_nombre(h: dict | None) -> str:
    if not h or h.get("dueno_id") is None:
        return ""
    u = cuentas.por_id(h["dueno_id"])
    return u["nombre"] if u else "otra persona"


def hoja_editable(u: dict, h: dict | None) -> bool:
    return h is None or h.get("dueno_id") is None or u["rol"] == "admin" or h["dueno_id"] == u["id"]


def exigir_hoja(u: dict, h: dict | None):
    if not hoja_editable(u, h):
        raise SinPermiso(f"La hoja «{h['nombre']}» es de {dueno_nombre(h)}; solo esa persona (o un administrador) la puede cambiar.")


def puede_editar(u: dict, r: dict) -> bool:
    """Quien puede cambiar la hoja, quien lo tiene asignado y con quien se compartió «para trabajarlo juntos»."""
    return hoja_editable(u, svc.db.tabla(r["tabla_id"])) or r["asignado_id"] == u["id"] or any(
        c["usuario_id"] == u["id"] and c["puede_editar"] for c in svc.db.compartido_con(r["id"]))


def exigir_reporte(u: dict, rid: int):
    r = svc.db.obtener(rid)
    if r and not puede_editar(u, r):
        exigir_hoja(u, svc.db.tabla(r["tabla_id"]))


def exigir_edicion(u: dict, rid: int, campo: str, valor):
    """Asignar lo puede hacer cualquiera (queda en el historial); lo demás, quien puede editar el reporte."""
    if campo == "asignado_id":
        return
    exigir_reporte(u, rid)
    if campo == "tabla_id":                                # moverlo de hoja pide permiso en las dos
        r = svc.db.obtener(rid)
        exigir_hoja(u, svc.db.tabla(r["tabla_id"]) if r else None)
        if str(valor).isdigit():
            exigir_hoja(u, svc.db.tabla(int(valor)))


def hoja_destino(u: dict, tabla_id: int | None) -> int:
    """Lo que alguien registra a mano va a su propia hoja, salvo que elija otra que pueda editar."""
    if tabla_id:
        h = svc.db.tabla(tabla_id)
        if not h:
            raise ErrorValidacion("Esa hoja no existe.")
        exigir_hoja(u, h)
        return tabla_id
    return svc.db.hoja_personal(u["id"], u["nombre"])


@app.post("/api/ingresar")
def ingresar_desde_interfaz(m: Mensaje, request: Request):
    u = yo(request)
    return svc.ingresar(m.texto, m.canal, m.remitente, usuario=u["nombre"], elegidos=m.elegidos,
                        tabla_id=hoja_destino(u, m.tabla_id))


@app.post("/api/reportes/lote")
def lote(d: Lote, request: Request):
    """Varios cambios a la vez desde la hoja: pegar, llenar hacia abajo, borrar, deshacer, filas nuevas."""
    u = yo(request)
    errores, cambios, nuevos = [], [], []
    for i, c in enumerate(d.cambios):
        try:
            exigir_edicion(u, int(c.get("id", 0)), c.get("campo"), c.get("valor", ""))
            cambios.append(c)
        except (SinPermiso, ValueError, TypeError, OverflowError) as e:
            errores.append({"i": i, "id": c.get("id"), "campo": c.get("campo"), "error": str(e)})
    for i, n in enumerate(d.nuevos):
        try:
            nuevos.append({**n, "tabla_id": hoja_destino(u, n.get("tabla_id") or d.tabla_id)})
        except (SinPermiso, ErrorValidacion) as e:
            errores.append({"i": i, "nuevo": True, "error": str(e)})
    res = svc.lote(cambios, nuevos, u["nombre"], d.tabla_id, u["id"])
    res["errores"] = errores + res["errores"]
    return res


# ---------- hojas (de cada cuenta o compartidas) ----------
def hoja_publica(h: dict, u: dict) -> dict:
    return {**h, "dueno_nombre": dueno_nombre(h), "compartida": h.get("dueno_id") is None,
            "propia": h.get("dueno_id") == u["id"], "editable": hoja_editable(u, h)}


@app.get("/api/tablas")
def tablas(request: Request):
    u = yo(request)
    svc.db.tabla_del_dia(date.today().isoformat())      # la «Entrada del área» de hoy siempre existe
    svc.db.hoja_personal(u["id"], u["nombre"])           # y cada cuenta tiene al menos su hoja
    return [hoja_publica(h, u) for h in svc.db.tablas()]


@app.post("/api/tablas")
def crear_tabla(t: NuevaTabla, request: Request):
    u = yo(request)
    fecha = t.fecha or date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        raise ErrorValidacion("Fecha no válida.")
    compartida = t.compartida and u["rol"] == "admin"
    tid = svc.db.crear_tabla(fecha, t.nombre, u["nombre"], "manual", None if compartida else u["id"])
    return hoja_publica(svc.db.tabla(tid), u)


def exigir_dueno_hoja(u, h):
    if not h:
        raise HTTPException(404, "Esa hoja no existe.")
    if u["rol"] != "admin" and h.get("dueno_id") != u["id"]:
        raise SinPermiso("Solo su dueño o un administrador puede cambiar el nombre o eliminar esta hoja.")


@app.patch("/api/tablas/{tid}")
def renombrar_tabla(tid: int, c: CambioTabla, request: Request):
    u, h = yo(request), svc.db.tabla(tid)
    exigir_dueno_hoja(u, h)
    if not c.nombre.strip():
        raise ErrorValidacion("El nombre no puede quedar vacío.")
    svc.db.renombrar_tabla(tid, c.nombre)
    return hoja_publica(svc.db.tabla(tid), u)


@app.delete("/api/tablas/{tid}")
def borrar_tabla(tid: int, request: Request):
    exigir_dueno_hoja(yo(request), svc.db.tabla(tid))
    if not svc.db.borrar_tabla(tid):
        raise ErrorValidacion("Solo se pueden eliminar hojas vacías. Mueve o elimina primero sus reportes.")
    return {"ok": True}


# ---------- proyectos: juntan varias hojas en una sola vista ----------
class Proyecto(BaseModel):
    nombre: str | None = None
    hojas: list[int] | None = None


def proyecto_publico(p: dict, u: dict) -> dict:
    dn = cuentas.por_id(p["dueno_id"]) if p.get("dueno_id") else None
    return {**p, "dueno_nombre": dn["nombre"] if dn else "",
            "editable": u["rol"] == "admin" or p.get("dueno_id") == u["id"]}


@app.get("/api/proyectos")
def proyectos(request: Request):
    return [proyecto_publico(p, yo(request)) for p in svc.db.proyectos()]


@app.post("/api/proyectos")
def crear_proyecto(d: Proyecto, request: Request):
    u = yo(request)
    hojas = [h for h in (d.hojas or []) if svc.db.tabla(h)]
    if not (d.nombre or "").strip():
        raise ErrorValidacion("Ponle un nombre al proyecto.")
    if len(hojas) < 1:
        raise ErrorValidacion("Elige al menos una hoja para el proyecto.")
    pid = svc.db.guardar_proyecto(None, d.nombre.strip(), hojas, u["id"])
    return proyecto_publico(svc.db.proyecto(pid), u)


def exigir_proyecto(u, pid):
    p = svc.db.proyecto(pid)
    if not p:
        raise HTTPException(404, "Ese proyecto no existe.")
    if not proyecto_publico(p, u)["editable"]:
        raise SinPermiso("Solo quien creó el proyecto (o un administrador) puede cambiarlo.")
    return p


@app.patch("/api/proyectos/{pid}")
def cambiar_proyecto(pid: int, d: Proyecto, request: Request):
    u = yo(request)
    exigir_proyecto(u, pid)
    hojas = None if d.hojas is None else [h for h in d.hojas if svc.db.tabla(h)]
    if hojas is not None and not hojas:
        raise ErrorValidacion("Un proyecto necesita al menos una hoja.")
    if d.nombre is not None and not d.nombre.strip():
        raise ErrorValidacion("El nombre no puede quedar vacío.")
    svc.db.guardar_proyecto(pid, d.nombre.strip() if d.nombre else None, hojas)
    return proyecto_publico(svc.db.proyecto(pid), u)


@app.delete("/api/proyectos/{pid}")
def borrar_proyecto(pid: int, request: Request):
    exigir_proyecto(yo(request), pid)
    svc.db.borrar_proyecto(pid)                       # las hojas no se tocan
    return {"ok": True}


# ---------- importar un Excel o CSV descargado ----------
@app.post("/api/importar")
async def importar_archivo(request: Request, nombre: str = "archivo.xlsx", modo: str = "vista",
                           tabla_id: int | None = None, nombre_tabla: str = ""):
    """Cuerpo = el archivo tal cual. modo: vista (solo revisar), continuar o nueva.
    Con «nueva», el archivo queda como una hoja propia de quien lo sube."""
    u = yo(request)
    datos = await request.body()
    try:
        filas, info = importar.leer(nombre, datos, svc.opciones())
    except importar.ErrorImportar as e:
        raise ErrorValidacion(str(e)) from None
    if not filas:
        raise ErrorValidacion("El archivo no tiene filas con mensaje.")
    if modo == "vista":
        v = importar.vista_previa(svc.db, filas, info)
        if v["tabla_existente"]:
            h = svc.db.tabla(v["tabla_existente"]["id"])
            v["tabla_existente"].update(editable=hoja_editable(u, h), dueno_nombre=dueno_nombre(h))
        return v
    if modo not in ("continuar", "nueva"):
        raise ErrorValidacion("Modo no válido.")
    if tabla_id:
        exigir_hoja(u, svc.db.tabla(tabla_id))

    def puede(rid):
        r = svc.db.obtener(rid)
        h = svc.db.tabla(r["tabla_id"]) if r else None
        return not r or puede_editar(u, r), dueno_nombre(h)
    return importar.aplicar(svc, filas, modo, u["nombre"], tabla_id, nombre_tabla, dueno_id=u["id"], puede=puede)


@app.post("/api/clasificar")
def clasificar(m: Mensaje):
    """Solo predice, sin guardar: sugerencias en vivo del formulario."""
    return svc.clasificar(m.texto)


@app.patch("/api/reportes/{rid}")
def editar(rid: int, e: Edicion, request: Request):
    u = yo(request)
    exigir_edicion(u, rid, e.campo, e.valor)
    return svc.editar(rid, e.campo, e.valor, u["nombre"], u["id"], e.antes)


# ---------- quién atiende cada reporte ----------
@app.get("/api/equipo")
def equipo():
    """Las cuentas que reciben reportes: qué atienden, si están en turno y cuánto tienen pendiente."""
    return svc.equipo.lista()


@app.patch("/api/equipo/{uid}")
def cambiar_equipo(uid: int, c: CambioEquipo, request: Request):
    """Qué atiende cada quien y su turno lo define un administrador; cada persona puede decir si vino hoy."""
    u, d = yo(request), c.model_dump(exclude_none=True)
    if u["rol"] != "admin" and (uid != u["id"] or set(d) - {"ausente"}):
        raise SinPermiso("Solo un administrador puede cambiar qué atiende cada persona.")
    if not cuentas.por_id(uid):
        raise HTTPException(404, "Esa persona no existe.")
    svc.equipo.configurar(uid, svc.opciones()["tipo"], **d)
    movidos = svc.equilibrar()
    return {"equipo": svc.equipo.lista(), "movidos": movidos}


@app.post("/api/reportes/repartir")
def repartir_ahora():
    """Asigna lo que esté sin responsable, sin esperar al piloto."""
    return svc.equilibrar()


@app.post("/api/reportes/{rid}/asignar")
def asignar(rid: int, a: Reparto, request: Request):
    return svc.asignar(rid, a.usuario_id, yo(request)["nombre"], a.nota)


@app.post("/api/reportes/{rid}/tomar")
def tomar(rid: int, request: Request):
    u = yo(request)
    return svc.tomar(rid, u["nombre"], u["id"])


# ---------- compartir un reporte con otras cuentas ----------
@app.post("/api/reportes/{rid}/compartir")
def compartir(rid: int, c: Compartir, request: Request):
    u, r = yo(request), svc.db.obtener(rid)
    if not r:
        raise HTTPException(404, "Ese reporte no existe.")
    if c.puede_editar and not puede_editar(u, r):
        raise SinPermiso("Puedes compartirlo para que lo vean, pero no para que lo cambien: no es tuyo.")
    con = [p for p in (cuentas.por_id(x) for x in dict.fromkeys(c.usuarios)) if p and p["activo"] and p["id"] != u["id"]]
    if not con:
        raise ErrorValidacion("Elige con quién compartirlo.")
    nota = c.nota.strip()[:300]
    for p in con:
        svc.db.compartir(rid, p["id"], u["id"], u["nombre"], nota, c.puede_editar)
    svc.db.registrar_cambio(rid, r["estado"], r["estado"], "compartir", u["nombre"], "Con " + ", ".join(p["nombre"] for p in con) + (f": {nota}" if nota else ""))
    return compartido_publico(rid)


@app.delete("/api/reportes/{rid}/compartir/{uid}")
def dejar_de_compartir(rid: int, uid: int, request: Request):
    u, r = yo(request), svc.db.obtener(rid)
    c = next((x for x in svc.db.compartido_con(rid) if x["usuario_id"] == uid), None)
    if c and u["id"] not in (uid, c["por_id"]) and not (r and puede_editar(u, r)):
        raise SinPermiso("Solo quien lo compartió puede quitarlo.")
    svc.db.dejar_de_compartir(rid, uid)
    return compartido_publico(rid)


def compartido_publico(rid: int) -> list[dict]:
    n = {u["id"]: u["nombre"] for u in cuentas.listar()}
    return [{**c, "nombre": n.get(c["usuario_id"], "")} for c in svc.db.compartido_con(rid)]


@app.post("/api/reportes/{rid}/confirmar")
def confirmar(rid: int, request: Request):
    u = yo(request)
    exigir_reporte(u, rid)
    return svc.confirmar(rid, u["nombre"])


@app.post("/api/reportes/{rid}/reclasificar")
def reclasificar(rid: int, request: Request):
    exigir_reporte(yo(request), rid)
    return svc.reclasificar(rid)


@app.get("/api/reportes/{rid}")
def detalle(rid: int, request: Request):
    u = yo(request)
    r = svc.db.obtener(rid)
    if not r:
        raise HTTPException(404, "Ese reporte no existe.")
    h = svc.db.historial(rid)
    r = con_nombres(analitica.enriquecer([r], [{**x, "reporte_id": rid} for x in h]))[0]
    svc.db.marcar_visto(rid, u["id"])
    r["compartido"] = compartido_publico(rid)
    raiz = r["parecido_a"] or rid
    r["parecidos"] = [{k: x[k] for k in ("id", "mensaje", "estado", "fecha")} for x in svc.db.parecidos(raiz) if x["id"] != rid]
    r["historial"] = h
    r["ia"] = svc.clasificar(r["mensaje"])["detalle"]
    hoja = svc.db.tabla(r["tabla_id"])
    r["hoja"] = hoja_publica(hoja, u) if hoja else None
    r["editable"] = puede_editar(u, svc.db.obtener(rid))
    return r


@app.get("/api/reportes/{rid}/historial")
def historial(rid: int):
    return svc.db.historial(rid)


@app.delete("/api/reportes/{rid}")
def borrar(rid: int):
    svc.db.borrar(rid)
    return {"ok": True}


def nombre_archivo(periodo: str, d: str | None, h: str | None, tabla: dict | None, seleccion: bool,
                   proyecto: dict | None = None) -> str:
    """Nombres con la fecha, ordenables en cualquier carpeta: Reportes_2026-12-21.xlsx…"""
    hoy = date.today()
    if proyecto:
        return f"Proyecto_{slug(proyecto['nombre'])}_{hoy}"
    if tabla:
        extra = "" if tabla["nombre"].startswith(tuple(DIAS)) and "(" not in tabla["nombre"] else "_" + slug(tabla["nombre"])
        return f"Reportes_{tabla['fecha']}{extra}"
    if seleccion:
        return f"Reportes_seleccion_{hoy}"
    if d or h:
        d1, h1 = (d or "")[:10], (h or "")[:10]
        if d1 and d1 == h1:
            return f"Reportes_{d1}"
        return f"Reportes_{d1 or 'inicio'}_al_{h1 or hoy}"
    return {"hoy": f"Reportes_{hoy}", "ayer": f"Reportes_{hoy - timedelta(days=1)}",
            "semana": f"Reportes_semana_{hoy - timedelta(days=6)}_al_{hoy}",
            "mes": f"Reportes_30-dias_{hoy - timedelta(days=29)}_al_{hoy}"}.get(periodo, f"Reportes_total_al_{hoy}")


def slug(t: str) -> str:
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")[:40] or "tabla"


@app.get("/api/exportar/{fmt}")
def exportar(fmt: str, ids: str = "", periodo: str = "todo", desde: str = "", hasta: str = "",
             tabla: int | None = None, proyecto: int | None = None):
    """Descarga los reportes. periodo: hoy | ayer | semana | mes | todo, un rango desde/hasta (AAAA-MM-DD),
    una hoja (tabla=ID) o un proyecto (proyecto=ID: todas sus hojas en un solo archivo)."""
    if fmt not in EXPORTADORES:
        raise HTTPException(404, "Formato no soportado: " + ", ".join(EXPORTADORES))
    lista = [int(x) for x in ids.split(",") if x.strip().isdigit()] if ids else None
    d = f"{desde} 00:00:00" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", desde) else None
    h = f"{hasta} 23:59:59" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", hasta) else None
    t = svc.db.tabla(tabla) if tabla else None
    if tabla and not t:
        raise HTTPException(404, "Esa tabla no existe.")
    pr = svc.db.proyecto(proyecto) if proyecto else None
    if proyecto and not pr:
        raise HTTPException(404, "Ese proyecto no existe.")
    filas = svc.db.listar(lista)
    if pr:
        filas = [f for f in filas if f.get("tabla_id") in pr["hojas"]]
    elif t:
        filas = [f for f in filas if f.get("tabla_id") == t["id"]]
    else:
        filas = analitica.filtrar_periodo(filas, periodo if not lista else "todo", d, h)
    nombres = {x["id"]: x["nombre"] for x in svc.db.tablas()}
    filas = [{**f, "hoja": nombres.get(f.get("tabla_id"), "")} for f in con_nombres(filas)]
    titulo = (f"Proyecto «{pr['nombre']}» · {len(pr['hojas'])} hojas: " + ", ".join(nombres.get(i, "") for i in pr["hojas"])
              if pr else f"Hoja «{t['nombre']}»" if t else None)
    ctx = {"historial": svc.db.historial_todo(), "periodo": periodo, "metricas": svc.ia.metricas,
           "desde": d, "hasta": h, "titulo": titulo}
    tipo, ext = FORMATOS[fmt]
    nombre = f"{nombre_archivo(periodo, d, h, t, bool(lista), pr)}.{ext}"
    return Response(EXPORTADORES[fmt](filas, ctx), media_type=tipo,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@app.get("/api/tablero")
def tablero(request: Request):
    """Datos de la interfaz: reportes abiertos y los cerrados de los últimos 30 días
    (los más viejos siguen en la hoja y en las descargas), con indicadores y resumen de hoy."""
    limite = analitica.rango_periodo("mes")[0]
    filas = [f for f in svc.db.listar() if f["estado"] not in analitica.CERRADOS or f["fecha"] >= limite]
    filas = con_nombres(analitica.enriquecer(filas, svc.db.historial_todo()))
    hoy = analitica.filtrar_periodo(filas, "hoy")
    return {"version": svc.db.version(), "filas": filas, "kpi": analitica.indicadores(filas),
            "resumen_hoy": analitica.resumen_texto(hoy, "hoy"), "piloto": piloto.resumen(),
            "hoy": {"total": len(hoy), "por_tipo": dict(analitica.Counter(f["tipo"] for f in hoy).most_common())},
            "opciones": opciones(), **del_equipo(yo(request)),
            "hojas": {h["id"]: hoja_publica(h, yo(request)) for h in svc.db.tablas()},
            "proyectos": [proyecto_publico(x, yo(request)) for x in svc.db.proyectos()]}


@app.get("/api/piloto")
def estado_piloto():
    return piloto.resumen()


@app.get("/api/piloto/informes/{nombre}")
def descargar_informe(nombre: str):
    if not re.fullmatch(r"informe_\d{4}-\d{2}-\d{2}\.xlsx", nombre) or not (INFORMES / nombre).exists():
        raise HTTPException(404, "Ese informe no existe.")
    return FileResponse(INFORMES / nombre, filename=nombre, media_type=FORMATOS["xlsx"][0])


@app.get("/api/modelo")
def modelo():
    return svc.estado_modelo()


@app.post("/api/modelo/reentrenar")
def reentrenar():
    """Reentrena en segundo plano; la red nueva solo se usa si es al menos tan exacta (ver piloto)."""
    if svc.entrenando:
        return {"iniciado": False}
    threading.Thread(target=piloto.aprendizaje, kwargs={"forzar": True}, daemon=True).start()
    return {"iniciado": True}


@app.post("/api/simulador")
def simulador(s: Sim):
    return svc.simulador(s.activo, s.intervalo)


@app.post("/api/simulador/uno")
def simulador_uno():
    return svc.mensaje_sintetico()


# ---------- WhatsApp Business Cloud API (Meta) ----------
@app.get("/api/webhook/whatsapp")
def wa_verificar(request: Request):
    q = request.query_params
    if TOKEN_WA and q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == TOKEN_WA:
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403, "Verificación fallida")


WA_ADJUNTOS = {"image": ("foto", "una foto"), "audio": ("audio", "un audio"), "voice": ("audio", "un audio"), "video": ("video", "un video"),
               "document": ("documento", "un documento"), "location": ("ubicación", "una ubicación"), "sticker": ("sticker", "un sticker"),
               "contacts": ("contacto", "un contacto")}
WA_SILENCIO = ("reaction", "system", "ephemeral")      # un 👍 a otro mensaje no es un reporte


def _dic(x) -> dict:
    return x if isinstance(x, dict) else {}


def _lis(x) -> list:
    return x if isinstance(x, list) else []


def _wa_registrar(datos) -> int:
    n = 0
    for entry in _lis(_dic(datos).get("entry")):
        for ch in _lis(_dic(entry).get("changes")):
            v = _dic(_dic(ch).get("value"))
            nombres = {c.get("wa_id"): str(_dic(c.get("profile")).get("name") or "") for c in map(_dic, _lis(v.get("contacts")))}
            for m in map(_dic, _lis(v.get("messages"))):
                tipo, de = str(m.get("type") or ""), str(m.get("from") or "")
                if tipo in WA_SILENCIO:
                    continue
                cont, adjunto = _dic(m.get(tipo)), ""
                texto = cont.get("body") if tipo == "text" else cont.get("caption") or _dic(cont.get("button_reply")).get("title") or cont.get("text")
                if tipo != "text":
                    adjunto, mando = WA_ADJUNTOS.get(tipo, ("archivo", "un mensaje que no se puede mostrar"))
                    texto = texto or f"(Mandó {mando}. Ábrelo en WhatsApp para ver qué reporta.)"
                try:
                    r = svc.ingresar(str(texto or ""), "WhatsApp", f"{nombres.get(de, '')} +{de}".strip(), externo_id=str(m.get("id") or ""), adjunto=adjunto)
                    n += not r.get("repetido")
                except ErrorValidacion:                       # mensaje vacío
                    pass
    return n


@app.post("/api/webhook/whatsapp")
async def wa_mensaje(request: Request):
    if not TOKEN_WA:
        raise HTTPException(403, "Webhook de WhatsApp no configurado")
    cuerpo = await request.body()
    if not WA_SIN_FIRMA:
        firma = "sha256=" + hmac.new((SECRETO_WA or "").encode(), cuerpo, hashlib.sha256).hexdigest()
        if not SECRETO_WA or not secrets.compare_digest(request.headers.get("x-hub-signature-256", "").encode(), firma.encode()):
            raise HTTPException(403, "Firma no válida" if SECRETO_WA else "Falta definir WHATSAPP_APP_SECRET en el servidor")
    try:
        datos = json.loads(cuerpo)
    except ValueError:
        datos = None
    return {"registrados": await run_in_threadpool(_wa_registrar, datos)}       # siempre 200: si no, Meta lo reenvía sin parar


# ---------- páginas ----------
app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")


@app.get("/entrar")
def entrar(request: Request):
    if request.state.usuario:
        return RedirectResponse("/", 303)
    return FileResponse(AQUI / "static" / "entrar.html")


@app.get("/")
def inicio():
    return FileResponse(AQUI / "static" / "index.html")


@app.get("/hoja")
def hoja():
    return FileResponse(AQUI / "static" / "hoja.html")

"""Motor del sistema: une la red neuronal, el autómata, los buckets y la base de datos.

Flujo de un mensaje:
  ingresar() ─► red neuronal clasifica ─► se asigna bucket ─► autómata pone estado inicial
            ─► se guarda en SQLite ─► la interfaz lo ve en ≤ 2 s
"""
import random
import re
from datetime import datetime, timedelta
import threading
import time

from difflib import SequenceMatcher

from . import asignacion, automata, lugares, modelo, palabras, sintetico, tema
from .catalogos import BUCKETS, CAMPOS_IA, CANALES, UMBRAL_CONFIANZA, asignar_bucket, bandeja_de
from .db import DB, limpiar
from .modelo import normalizar

EDITABLES = {"tipo", "area", "persona", "prioridad", "estado", "canal", "remitente", "mensaje",
             "fecha", "bucket", "revisar", "tabla_id", "asignado_id", "solucion"}
FORMATOS_FECHA = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M",
                  "%d/%m/%Y", "%d-%m-%Y %H:%M", "%d-%m-%Y", "%Y/%m/%d %H:%M", "%Y/%m/%d")
SI = {"si", "sí", "s", "1", "true", "verdadero", "x"}
NO = {"no", "n", "0", "false", "falso", ""}


def leer_fecha(valor) -> str:
    """Acepta las formas comunes de escribir una fecha y la deja como AAAA-MM-DD HH:MM:SS."""
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d %H:%M:%S")
    v = str(valor or "").strip().replace("T", " ")
    for f in FORMATOS_FECHA:
        try:
            return datetime.strptime(v, f).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    raise ErrorValidacion(f"«{valor}» no parece una fecha. Escríbela como 21/12/2026 14:30.")
NOMBRES_SIM = {"Maricela": "maricela@trabajo.mx", "Rosario": "rosario@trabajo.mx",
               "Leslie": "+52 55 5555 0131", "Sofi": "+52 55 5555 0177"}


class ErrorValidacion(ValueError):
    pass


class Ocupado(ErrorValidacion):
    """Otra persona llegó antes: ya lo atiende alguien, o el dato cambió mientras se editaba."""


SE = "Sin especificar"
CON_CONTACTO = ("WhatsApp", "Correo", "Formulario")         # canales donde el remitente es de quien reporta
MIN_REPETIDO, MIN_PARECIDO = 10, 60


def clave_contacto(remitente: str) -> str:
    """El teléfono (10 dígitos) o el correo de quien escribe; vacío si no trae ninguno."""
    if m := re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", remitente or ""):
        return m.group(0).lower()
    d = re.sub(r"\D", "", remitente or "")
    return d[-10:] if len(d) >= 10 else ""


AMPLIABLES = {"tipo": "tipos", "area": "áreas", "persona": "personas"}      # listas que el equipo puede ampliar


def _palabras(t: str) -> str:
    """Texto sin acentos ni signos y con espacios en las orillas, para buscar nombres completos."""
    return " " + re.sub(r"[^a-z0-9]+", " ", normalizar(t)).strip() + " "


class Servicio:
    def __init__(self, db: DB | None = None, clasificador: modelo.Clasificador | None = None):
        self.db = db or DB()
        self.ia = clasificador or modelo.obtener()
        self.entrenando = False
        self.ultimo_error = ""
        self.sim_activo = False
        self.sim_intervalo = 6
        self._sim_hilo = None
        self._rng = random.Random()
        self.equipo = asignacion.Equipo(self.db)
        self._turno = threading.RLock()            # los cambios a un reporte pasan de uno en uno
        self._rescates: dict[int, int] = {}

    # ---------- opciones: las de fábrica y las que agregó el equipo ----------
    def opciones(self, extra: list[dict] | None = None) -> dict[str, list[str]]:
        extra = self.db.catalogo() if extra is None else extra
        return {k: v[:-1] + [e["valor"] for e in extra if e["campo"] == k] + v[-1:] if k in AMPLIABLES else v
                for k, v in CAMPOS_IA.items()}

    def _opcion(self, campo: str, valor) -> str:
        """El valor como está escrito en la lista, sin importar mayúsculas ni acentos («» si no existe)."""
        n = normalizar(valor or "")
        return next((o for o in self.opciones()[campo] if normalizar(o) == n), "")

    def _bandeja(self, tipo, prioridad, revisar) -> str:
        extra = {e["valor"]: e["bandeja"] for e in self.db.catalogo() if e["campo"] == "tipo" and e["bandeja"]}
        return asignar_bucket(tipo, prioridad, revisar, extra)

    def agregar_opcion(self, campo: str, valor: str, usuario: str = "equipo", usuario_id: int | None = None,
                       bandeja: str = "") -> str:
        """Agrega un tipo, área o persona y devuelve cómo quedó escrito. Si ya existe, devuelve el que había."""
        if campo not in AMPLIABLES:
            raise ErrorValidacion("A esa lista no se le pueden agregar opciones.")
        valor = re.sub(r"\s+", " ", str(valor or "")).strip()
        if ya := self._opcion(campo, valor):
            return ya
        if not valor or not valor[0].isalnum() or len(valor) > 40:
            raise ErrorValidacion("Escribe un nombre de hasta 40 letras, que empiece con letra o número.")
        if sum(e["campo"] == campo for e in self.db.catalogo()) >= 300:
            raise ErrorValidacion("Esa lista ya tiene 300 opciones agregadas. Quita las que no se usen.")
        if bandeja and bandeja not in {b["id"] for b in BUCKETS}:
            raise ErrorValidacion("Bandeja no válida.")
        self.db.agregar_opcion(campo, valor, bandeja if campo == "tipo" else "", usuario, usuario_id)
        return valor

    def quitar_opcion(self, oid: int) -> dict:
        e = next((x for x in self.db.catalogo() if x["id"] == oid), None)
        if not e:
            raise ErrorValidacion("Esa opción ya no existe.")
        if n := self.db.usos(e["campo"], e["valor"]):
            raise ErrorValidacion(f"«{e['valor']}» está en {n} {'reporte' if n == 1 else 'reportes'}. "
                                  "Cámbialos primero y después la quitas.")
        self.db.quitar_opcion(oid, e["campo"], e["valor"])
        return e

    def clasificar(self, texto: str) -> dict:
        """La red neuronal, más los nombres que agregó el equipo: si el mensaje menciona uno, se usa
        desde ese momento, sin esperar a que la red se vuelva a entrenar."""
        texto = palabras.sin_pie(texto)
        extra, dicho = self.db.catalogo(), _palabras(texto)
        c = self.ia.clasificar(texto, *(tuple(e["valor"] for e in extra if e["campo"] == k) for k in ("area", "persona")))
        det, listas = c["detalle"], self.opciones(extra)
        for k in ("tipo", "persona"):
            red, comodin = det[k]["valor"], CAMPOS_IA[k][-1]
            if red not in listas[k]:                       # la red aprendió una opción que después se quitó
                red = comodin
                det[k] = {"valor": red, "confianza": 0.4, "alternativas": [[red, 0.4]]}
            nombres = [e["valor"] for e in extra if e["campo"] == k and _palabras(e["valor"]) in dicho]
            if not nombres:
                continue
            v = max(nombres, key=len)
            resto = dicho.replace(_palabras(v), "  ")
            if red not in (v, comodin) and _palabras(red) in resto:      # menciona dos: que decida una persona
                det[k] = {"valor": red, "confianza": 0.5, "alternativas": [[red, 0.5], [v, 0.45]]}
            else:
                det[k] = {"valor": v, "confianza": 0.95, "alternativas": [[v, 0.95]] + ([[red, 0.05]] if red != v else [])}
        # el lugar es el que está escrito: la red contesta uno conocido aunque el mensaje hable de otro
        red, (v, seguro, todos) = det["area"], lugares.lugar(texto, listas["area"][:-1])
        otros = [[a, .05] for a in dict.fromkeys([*todos, red["valor"]]) if a not in (v or SE, SE)][:2]
        det["area"] = {"valor": v or SE, "confianza": seguro or .4, "alternativas": [[v or SE, seguro or .4], *otros]}
        if det["persona"]["valor"] in sintetico.FORMAS_PERSONA and not lugares.menciona(texto, det["persona"]["valor"], sintetico.FORMAS_PERSONA[det["persona"]["valor"]]):
            det["persona"] = {"valor": SE, "confianza": .9, "alternativas": [[SE, .9]]}       # nadie con ese nombre en el mensaje
        if det["persona"]["valor"] == SE and (p := tema.firmante(texto, sintetico.FORMAS_PERSONA)):
            det["persona"] = {"valor": p, "confianza": .9, "alternativas": [[p, .9], [SE, .1]]}
        # urgencia: mandan las palabras; la red solo cuenta si está segura
        nivel, palabra = palabras.urgencia(texto)
        red = det["prioridad"]
        if det["tipo"]["valor"] == "Seguridad" and det["tipo"]["confianza"] >= UMBRAL_CONFIANZA:
            nivel, palabra = "Alta", palabra or "Seguridad"
        if nivel:
            det["prioridad"] = {"valor": nivel, "confianza": 0.95, "alternativas": [[nivel, 0.95]], "por": palabra}
        else:                                          # perder una urgencia es peor que una falsa alarma
            alta = red.get("alta", 0) >= tema.ALTA_DESDE
            v, otro = ("Alta", "Media") if alta else ("Media", "Alta")
            det["prioridad"] = {"valor": v, "confianza": 0.7, "alternativas": [[v, 0.7], [otro, 0.3]]}
        if det["persona"]["confianza"] < UMBRAL_CONFIANZA:            # mejor sin nombre que con el nombre de otra persona
            det["persona"] = {**det["persona"], "valor": SE}
        for k in CAMPOS_IA:
            c[k] = det[k]["valor"]
        c["confianza"] = round(min(det[k]["confianza"] for k in ("tipo", "area", "prioridad")), 3)
        c["dudas"] = self.dudas(det)
        c["revisar"] = bool(c["dudas"])
        return c

    @staticmethod
    def dudas(det: dict, salvo=()) -> list[str]:
        """Los datos que una persona debe confirmar para poder atenderlo: qué es y dónde. No saber quién reportó no lo detiene."""
        return [k for k in ("tipo", "area") if k not in salvo
                and (det[k]["confianza"] < UMBRAL_CONFIANZA or det[k]["valor"] in ("Otro", SE))]

    def correcciones_para_aprender(self) -> list[dict]:
        """Lo que corrigió el equipo, solo con lo que el mensaje dice. Si alguien puso el nombre porque reconoció el teléfono,
        la red no debe buscarlo en el texto: aprendería a inventar nombres."""
        out = []
        for c in self.db.correcciones():
            dicho = _palabras(c["texto"])
            for k, formas in (("persona", sintetico.FORMAS_PERSONA), ("area", sintetico.FORMAS_AREA)):
                nombres = [_palabras(f).strip() for f in [c[k], *formas.get(c[k], [])]]
                if c[k] != SE and not any(self._menciona(dicho, n) for n in nombres):
                    c[k] = SE
            out.append(c)
        return out

    @staticmethod
    def _menciona(dicho: str, nombre: str) -> bool:
        if f" {nombre} " in dicho:
            return True
        ps, k = dicho.split(), len(nombre.split())         # con un error de dedo también cuenta
        return len(nombre) > 4 and any(SequenceMatcher(None, " ".join(ps[i:i + k]), nombre).ratio() >= .82 for i in range(len(ps) - k + 1))

    # ---------- entrada de mensajes ----------
    def ingresar(self, texto: str, canal: str = "WhatsApp", remitente: str = "",
                 usuario: str = "IA", elegidos: dict | None = None, tabla_id: int | None = None,
                 fecha: str | None = None, externo_id: str = "", adjunto: str = "", asignar: bool = True) -> dict:
        """Registra un mensaje. `elegidos` son los campos que una persona escogió a mano en el
        formulario (tipo, area, persona, prioridad): esos mandan sobre la IA y no se revisan."""
        texto, remitente = limpiar(texto).strip()[:4000], limpiar(remitente).strip()[:120]
        if not texto:
            raise ErrorValidacion("Escribe qué pasó.")
        externo_id = limpiar(externo_id)[:200] or None
        if ya := (self.db.por_externo(externo_id) or (None if elegidos or fecha else self._repetido(texto, remitente, canal))):
            return {**ya, "repetido": True, "detalle": {}}            # reenvío automático del mismo mensaje: no se duplica
        if canal not in CANALES:
            canal = "Formulario"
        c = self.clasificar(texto)
        elegidos = {k: str(v) for k, v in (elegidos or {}).items() if k in CAMPOS_IA and v}
        for k, v in elegidos.items():
            elegidos[k] = self._opcion(k, v)
            if not elegidos[k]:
                raise ErrorValidacion(f"«{v}» no está en el catálogo de {k}.")
        final = {k: elegidos.get(k, c[k]) for k in CAMPOS_IA}
        contacto = clave_contacto(remitente) if canal in CON_CONTACTO else ""
        if final["persona"] == SE and "persona" not in elegidos and (quien := self._opcion("persona", self.db.contacto(contacto))):
            final["persona"] = quien                       # el mensaje no lo dice, pero ya se sabe de quién es ese número o correo
        # solo se revisa lo que decidió la IA: lo que eligió una persona ya está verificado
        dudas = ["tipo", "area"] if adjunto and texto.startswith("(") else self.dudas(c["detalle"], elegidos)
        revisar = bool(dudas)
        estado = automata.estado_inicial(revisar)
        fecha = leer_fecha(fecha) if fecha else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if tabla_id is None or not self.db.tabla(tabla_id):
            tabla_id = self.db.tabla_del_dia(fecha)          # cada día tiene su tabla; se crea sola
        parecido = None if revisar and "tipo" in dudas else self._parecido(texto, final, fecha)
        with self._turno:
            if ya := self.db.por_externo(externo_id):                 # llegó dos veces en el mismo instante
                return {**ya, "repetido": True, "detalle": {}}
            rid = self.db.insertar({
                "fecha": fecha, "tabla_id": tabla_id, "dudas": ",".join(dudas), "externo_id": externo_id, "adjunto": adjunto or None,
            "parecido_a": parecido["id"] if parecido else None,
            "canal": canal, "remitente": remitente, "mensaje": texto, **final,
            "bucket": self._bandeja(final["tipo"], final["prioridad"], revisar),
            "confianza": c["confianza"], "revisar": int(revisar), "estado": estado,
            }, usuario)
        if asignar:
            mismo = parecido and parecido["asignado_id"]
            if mismo and parecido["asignado_por"] == asignacion.AUTO:
                self._poner(self.db.obtener(rid), mismo, asignacion.AUTO, f"Se parece al #{parecido['id']}, que ya tiene.")
            else:
                self.repartir(rid)
        r = self.db.obtener(rid)
        if elegidos:                      # lo que la persona eligió también enseña a la red
            self.db.guardar_correccion(rid, r)
        r["detalle"] = c["detalle"]
        return r

    # ---------- repetidos ----------
    def _repetido(self, texto, remitente, canal) -> dict | None:
        """El mismo texto, de la misma persona, hace menos de 10 minutos."""
        if canal not in CON_CONTACTO or not remitente:
            return None
        desde = (datetime.now() - timedelta(minutes=MIN_REPETIDO)).strftime("%Y-%m-%d %H:%M:%S")
        n = normalizar(texto)
        return next((r for r in self.db.recientes(desde) if r["remitente"] == remitente and normalizar(r["mensaje"]) == n), None)

    def _parecido(self, texto, final, fecha) -> dict | None:
        """Otro reporte abierto de la última hora con el mismo tipo, el mismo lugar y palabras en común: quizá es el mismo problema."""
        if SE == final["area"] or final["tipo"] == "Otro":
            return None
        desde = (datetime.strptime(fecha, "%Y-%m-%d %H:%M:%S") - timedelta(minutes=MIN_PARECIDO)).strftime("%Y-%m-%d %H:%M:%S")
        mias = {p for p in _palabras(texto).split() if len(p) > 3}
        for r in self.db.recientes(desde):
            if r["tipo"] == final["tipo"] and r["area"] == final["area"] and r["estado"] not in ("Atendido", "Cancelado"):
                otras = {p for p in _palabras(r["mensaje"]).split() if len(p) > 3}
                if mias and otras and len(mias & otras) / min(len(mias), len(otras)) >= .4:
                    return self.db.obtener(r["parecido_a"]) or r if r["parecido_a"] else r
        return None

    # ---------- asignación ----------
    def _bandeja_de(self) -> dict:
        return bandeja_de({e["valor"]: e["bandeja"] for e in self.db.catalogo() if e["campo"] == "tipo" and e["bandeja"]}) | {"Seguridad": "seguridad"}

    def _poner(self, r: dict, uid: int | None, por: str, motivo: str):
        nombre = next((p["nombre"] for p in self.equipo.personas() if p["id"] == uid), "") if uid else ""
        self.db.actualizar(r["id"], {"asignado_id": uid, "asignado_en": datetime.now().strftime("%Y-%m-%d %H:%M:%S") if uid else None,
                                     "asignado_por": por if uid else None, "asignado_motivo": motivo})
        if uid != r["asignado_id"]:
            self.db.registrar_cambio(r["id"], r["estado"], r["estado"], "asignar", por, (nombre or "Sin asignar") + (f". {motivo}" if motivo else ""))

    def repartir(self, rid: int, excluir=()) -> dict:
        """Asigna el reporte a quien le toca (ver asignacion.py)."""
        with self._turno:
            r = self.db.obtener(rid)
            de = self._bandeja_de()
            uid, motivo = self.equipo.elegir(r["tipo"], de.get(r["tipo"], ""), r["bucket"] == "urgente", r["estado"] == "Por revisar", de, excluir)
            if uid != r["asignado_id"] or r["asignado_motivo"] is None:
                self._poner(r, uid, asignacion.AUTO, motivo)
            return self.db.obtener(rid)

    def asignar(self, rid: int, uid: int | None, usuario: str, nota: str = "") -> dict:
        """Una persona decide quién lo atiende (o se lo quita a quien lo tenía)."""
        with self._turno:
            r = self.db.obtener(rid)
            if not r:
                raise ErrorValidacion("Ese reporte ya no existe.")
            if uid is not None and not any(p["id"] == uid for p in self.equipo.personas()):
                raise ErrorValidacion("Esa cuenta no existe o está desactivada.")
            if r["estado"] == "En proceso" and uid != r["asignado_id"]:          # quien lo recibe todavía no empieza
                self._mover(r, "Pendiente", usuario)
                r = self.db.obtener(rid)
            self._poner(r, uid, usuario, limpiar(nota).strip()[:200])
            return self.db.obtener(rid)

    def tomar(self, rid: int, usuario: str, uid: int) -> dict:
        """«Yo lo atiendo»: queda a su nombre y en proceso. Si alguien más ya empezó, avisa."""
        with self._turno:
            r = self.db.obtener(rid)
            if not r:
                raise ErrorValidacion("Ese reporte ya no existe.")
            self._exigir_libre(r, uid)
            if r["asignado_id"] != uid:
                self._poner(r, uid, usuario, "Lo tomó.")
            return self.editar(rid, "estado", "En proceso", usuario, uid)

    def _recibe(self, uid) -> bool:
        """Falso para quien coordina: cuando anota que alguien más ya empezó, el responsable no cambia."""
        return any(p["id"] == uid and p["recibe"] for p in self.equipo.personas())

    def _exigir_libre(self, r, uid):
        if r["estado"] == "En proceso" and r["asignado_id"] not in (None, uid):
            quien = next((p["nombre"] for p in self.equipo.personas() if p["id"] == r["asignado_id"]), "otra persona")
            raise Ocupado(f"Ya lo está atendiendo {quien}.")

    def equilibrar(self) -> dict:
        """Lo que hace el piloto cada minuto (y al marcar una falta): reparte lo que no tiene dueño, lo de quien no vino
        y lo urgente que nadie empieza."""
        res = {"asignados": 0, "de_ausentes": 0, "rescatados": 0}
        with self._turno:
            ahora = datetime.now()
            ps = self.equipo.personas()
            sit = {p["id"]: asignacion.situacion(p, ahora) if p["recibe"] else {"estado": "no_recibe"} for p in ps}
            abiertos = [self.db._fila(f) for f in self.db._q("SELECT * FROM reportes WHERE estado NOT IN ('Atendido','Cancelado') ORDER BY (bucket='urgente') DESC, fecha")]
            de = self._bandeja_de()
            for r in abiertos:
                quien, auto = r["asignado_id"], r["asignado_por"] == asignacion.AUTO
                s = sit.get(quien, {"estado": "baja"})["estado"] if quien else None
                falta = quien and (s in ("ausente", "baja") or (s == "no_recibe" and auto))
                fuera = quien and auto and s in ("fuera", "sin_senales") and r["estado"] != "En proceso"
                lento = quien and auto and s == "turno" and r["bucket"] == "urgente" and r["estado"] == "Pendiente" and self._rescates.get(r["id"], 0) < 2 \
                    and (r["asignado_en"] or "") < (ahora - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
                if quien and not (falta or fuera or lento):
                    continue
                uid, motivo = self.equipo.elegir(r["tipo"], de.get(r["tipo"], ""), r["bucket"] == "urgente", r["estado"] == "Por revisar", de, {quien} if falta or lento else (), ps)
                if not falta and quien and (uid in (None, quien) or sit[uid]["estado"] != "turno"):
                    continue                                    # nadie mejor en este momento
                if uid is None and not falta:
                    continue
                if falta and r["estado"] == "En proceso":
                    self._mover(r, "Pendiente", asignacion.AUTO)
                    r = self.db.obtener(r["id"])
                antes = next((p["nombre"] for p in ps if p["id"] == quien), "")
                self._poner(r, uid, asignacion.AUTO, (f"{antes or 'Quien lo tenía'} no está hoy. " if falta else f"{antes} no lo ha empezado y es urgente. " if lento else "") + motivo)
                if lento:
                    self._rescates[r["id"]] = self._rescates.get(r["id"], 0) + 1
                res["de_ausentes" if falta else "rescatados" if lento else "asignados"] += 1
        return res

    def _lo_atiende(self, r: dict) -> bool:
        p = next((p for p in self.equipo.personas() if p["id"] == r["asignado_id"]), None)
        return bool(p) and (not p["atiende"] or r["tipo"] in p["atiende"])

    def _tras_editar(self, antes: dict, rid: int):
        """Si cambió el tipo o salió de revisión, quizá le toca a otra persona. Lo que asignó una persona se respeta."""
        r = self.db.obtener(rid)
        if r["estado"] == "Pendiente" and r["asignado_por"] in (None, asignacion.AUTO) and (
                r["tipo"] != antes["tipo"] or antes["estado"] == "Por revisar" or antes["estado"] == "En proceso" and not self._lo_atiende(r)):
            return self.repartir(rid)
        return r

    # ---------- edición desde la tabla ----------
    def _mover(self, r: dict, valor: str, usuario: str):
        actual = r["estado"]
        for ev, dst in automata.camino(actual, valor):       # cada paso intermedio queda en el historial
            self.db.registrar_cambio(r["id"], actual, dst, ev, usuario)
            actual = dst
        if actual != r["estado"]:
            cambios = {"estado": actual}
            if r["estado"] == "Por revisar":
                cambios.update(revisar=0, dudas="", bucket=self._bandeja(r["tipo"], r["prioridad"], False))
            self.db.actualizar(r["id"], cambios)

    def editar(self, rid: int, campo: str, valor: str, usuario: str = "equipo", uid: int | None = None, antes: str | None = None) -> dict:
        """`uid` es la cuenta que hace el cambio; `antes`, lo que veía en pantalla (si ya cambió, se avisa en vez de pisarlo)."""
        with self._turno:
            return self._editar(rid, campo, valor, usuario, uid, antes)

    def _editar(self, rid, campo, valor, usuario, uid, antes) -> dict:
        r = self.db.obtener(rid)
        if not r:
            raise ErrorValidacion("Ese reporte ya no existe.")
        if campo not in EDITABLES:
            raise ErrorValidacion(f"La columna «{campo}» no se puede editar.")
        valor = limpiar(valor).strip()
        if antes is not None and campo != "estado" and str(r[campo] if r[campo] is not None else "") != antes and str(r[campo]) != valor:
            raise Ocupado(f"Alguien lo cambió hace un momento; ahora dice «{str(r[campo] or '')[:80]}». Revisa y vuelve a intentar.")

        if campo == "estado":
            if valor not in automata.ESTADOS:
                raise ErrorValidacion("Estado no válido: " + ", ".join(automata.ESTADOS))
            if valor == "En proceso" and uid:
                self._exigir_libre(r, uid)
                if r["asignado_id"] is None or r["asignado_id"] != uid and self._recibe(uid):      # quien lo empieza se queda con él
                    self._poner(r, uid, usuario, "Lo empezó.")
            self._mover(r, valor, usuario)
            return self._tras_editar(r, rid)
        if campo == "asignado_id":
            if valor and not valor.isdigit():
                n = normalizar(valor)
                valor = next((str(p["id"]) for p in self.equipo.personas() if normalizar(p["nombre"]) == n), None)
                if valor is None:
                    raise ErrorValidacion("No hay ninguna cuenta con ese nombre.")
            return self.asignar(rid, int(valor) if valor else None, usuario)

        if campo == "fecha":
            self.db.actualizar(rid, {"fecha": leer_fecha(valor)})
            return self.db.obtener(rid)
        if campo == "tabla_id":
            if not str(valor).isdigit() or not self.db.tabla(int(valor)):
                raise ErrorValidacion("Esa tabla no existe.")
            self.db.actualizar(rid, {"tabla_id": int(valor)})
            return self.db.obtener(rid)
        if campo == "bucket":
            ids = {b["id"]: b["id"] for b in BUCKETS} | {b["nombre"].lower(): b["id"] for b in BUCKETS}
            if valor.lower() not in ids:
                raise ErrorValidacion("Bandeja no válida: " + ", ".join(b["nombre"] for b in BUCKETS))
            self.db.actualizar(rid, {"bucket": ids[valor.lower()]})      # asignación manual
            return self.db.obtener(rid)
        if campo == "revisar":
            v = valor.lower()
            if v not in SI | NO:
                raise ErrorValidacion("Escribe Sí o No.")
            if v in NO:
                return self.confirmar(rid, usuario) if r["revisar"] or r["estado"] == "Por revisar" else r
            self.db.actualizar(rid, {"revisar": 1, "dudas": "tipo,area", "bucket": self._bandeja(r["tipo"], r["prioridad"], True)})
            return self.db.obtener(rid)

        if campo in CAMPOS_IA:
            opcion = self._opcion(campo, valor)
            if not opcion:
                raise ErrorValidacion(f"«{valor}» no está en el catálogo de {campo}: "
                                      + ", ".join(self.opciones()[campo]))
            valor = opcion
            nuevo = {**r, campo: valor}
            faltan = [d for d in (r["dudas"] or "").split(",") if d and d != campo]       # sigue en revisión hasta resolver cada duda
            self.db.actualizar(rid, {campo: valor, "revisar": int(bool(faltan)), "dudas": ",".join(faltan),
                                     "bucket": self._bandeja(nuevo["tipo"], nuevo["prioridad"], bool(faltan))})
            self.db.guardar_correccion(rid, nuevo)          # la red aprenderá de esto
            if campo == "persona":
                self._recordar(nuevo)
            if r["estado"] == "Por revisar" and not faltan:
                dst = automata.aplicar("Por revisar", "corregir")
                self.db.actualizar(rid, {"estado": dst})
                self.db.registrar_cambio(rid, r["estado"], dst, "corregir", usuario)
            return self._tras_editar(r, rid)

        if campo == "canal" and valor not in CANALES:
            raise ErrorValidacion("Canal no válido: " + ", ".join(CANALES))
        if campo == "mensaje" and not valor:
            raise ErrorValidacion("El mensaje no puede quedar vacío.")
        self.db.actualizar(rid, {campo: valor[:4000]})
        return self.db.obtener(rid)

    def _recordar(self, r: dict):
        """De quién es este teléfono o correo, confirmado por una persona."""
        if r["canal"] in CON_CONTACTO and r["persona"] != SE and (c := clave_contacto(r["remitente"])):
            self.db.recordar_contacto(c, r["persona"])

    def agregar(self, datos: dict, usuario: str = "equipo", tabla_id: int | None = None,
                evento: str = "captura") -> dict:
        """Agrega una fila escrita o pegada en la tabla, o leída de un Excel. Lo que trae la
        fila manda; lo que falte (o no esté en el catálogo) lo decide la IA."""
        texto = str(datos.get("mensaje") or "").strip()
        if not texto:
            raise ErrorValidacion("Falta el mensaje.")
        elegidos = {k: v for k in CAMPOS_IA if datos.get(k) and (v := self._opcion(k, datos[k]))}
        canal = datos.get("canal") if datos.get("canal") in CANALES else "Formulario"
        try:
            fecha = leer_fecha(datos["fecha"]) if datos.get("fecha") else None
        except ErrorValidacion:
            fecha = None
        r = self.ingresar(texto, canal, str(datos.get("remitente") or ""), usuario, elegidos, tabla_id, fecha,
                          asignar=datos.get("estado") not in ("Atendido", "Cancelado"))
        estado, rev = datos.get("estado"), str(datos.get("revisar") or "").strip().lower()
        cambios = {}
        if estado in automata.ESTADOS and estado != r["estado"]:
            cambios["estado"] = estado
            self.db.registrar_cambio(r["id"], r["estado"], estado, evento, usuario)
        if rev in SI | NO and datos.get("revisar") not in (None, ""):
            cambios["revisar"] = int(rev in SI)
            if rev in NO:
                cambios["dudas"] = ""
        if sol := limpiar(datos.get("solucion") or "").strip():
            cambios["solucion"] = sol[:4000]
        if cambios:
            final_rev = cambios.get("revisar", r["revisar"]) and cambios.get("estado", r["estado"]) not in ("Atendido", "Cancelado")
            cambios["bucket"] = self._bandeja(r["tipo"], r["prioridad"], bool(final_rev))
            self.db.actualizar(r["id"], cambios)
            r = {**self.db.obtener(r["id"]), "detalle": r["detalle"]}
        return r

    def lote(self, cambios: list[dict], nuevos: list[dict], usuario: str, tabla_id: int | None = None, uid: int | None = None) -> dict:
        """Varios cambios de una vez (pegar, llenar, borrar, deshacer). Si uno falla, los demás siguen."""
        filas, errores, creados = {}, [], []
        for i, c in enumerate(cambios[:5000]):
            try:
                filas[c["id"]] = self.editar(int(c["id"]), c["campo"], c.get("valor", ""), usuario, uid, c.get("antes"))
            except (ErrorValidacion, automata.TransicionInvalida, KeyError, ValueError) as e:
                errores.append({"i": i, "id": c.get("id"), "campo": c.get("campo"), "error": str(e)})
        for i, n in enumerate(nuevos[:2000]):
            try:
                creados.append(self.agregar(n, usuario, n.get("tabla_id") or tabla_id))
            except ErrorValidacion as e:
                errores.append({"i": i, "nuevo": True, "error": str(e)})
        for r in creados:
            r.pop("detalle", None)
        return {"filas": list(filas.values()), "creados": creados, "errores": errores}

    def confirmar(self, rid: int, usuario="equipo") -> dict:
        """La persona revisó y la IA tenía razón: sale de revisión sin cambiar datos."""
        r = self.db.obtener(rid)
        if not r:
            raise ErrorValidacion("Ese reporte ya no existe.")
        cambios = {"revisar": 0, "dudas": "", "bucket": self._bandeja(r["tipo"], r["prioridad"], False)}
        if r["estado"] == "Por revisar":
            cambios["estado"] = automata.aplicar("Por revisar", "confirmar")
            self.db.registrar_cambio(rid, r["estado"], cambios["estado"], "confirmar", usuario)
        self.db.actualizar(rid, cambios)
        self.db.guardar_correccion(rid, r)
        self._recordar(r)
        return self._tras_editar(r, rid)

    def reclasificar(self, rid: int) -> dict:
        r = self.db.obtener(rid)
        c = self.clasificar(r["mensaje"])
        self.db.actualizar(rid, {k: c[k] for k in CAMPOS_IA} | {
            "confianza": c["confianza"], "revisar": int(c["revisar"]), "dudas": ",".join(c["dudas"]),
            "bucket": self._bandeja(c["tipo"], c["prioridad"], c["revisar"])})
        return self.db.obtener(rid)

    # ---------- red neuronal (el reentrenamiento lo hace el piloto automático) ----------
    def estado_modelo(self) -> dict:
        return {"entrenando": self.entrenando, "error": self.ultimo_error,
                "metricas": self.ia.metricas, "correcciones": self.db.contar_correcciones()}

    # ---------- simulador de entrada automática ----------
    def mensaje_sintetico(self) -> dict:
        m = sintetico.generar_uno(self._rng)
        rem = NOMBRES_SIM.get(m["persona"], "+52 55 5555 0" + str(self._rng.randint(100, 199)))
        if m["canal"] in ("Radio", "En persona"):
            rem = "Recepción"
        return self.ingresar(m["texto"], m["canal"], rem)

    def simulador(self, activo: bool, intervalo: int | None = None):
        if intervalo:
            self.sim_intervalo = max(2, min(int(intervalo), 120))
        self.sim_activo = activo
        if activo and not (self._sim_hilo and self._sim_hilo.is_alive()):
            def bucle():
                while self.sim_activo:
                    self.mensaje_sintetico()
                    for _ in range(self.sim_intervalo * 10):
                        if not self.sim_activo:
                            break
                        time.sleep(0.1)
            self._sim_hilo = threading.Thread(target=bucle, daemon=True)
            self._sim_hilo.start()
        return {"activo": self.sim_activo, "intervalo": self.sim_intervalo}

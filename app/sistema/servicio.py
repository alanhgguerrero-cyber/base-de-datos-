"""Motor del sistema: une la red neuronal, el autómata, los buckets y la base de datos.

Flujo de un mensaje:
  ingresar() ─► red neuronal clasifica ─► se asigna bucket ─► autómata pone estado inicial
            ─► se guarda en SQLite ─► la interfaz lo ve en ≤ 2 s
"""
import random
import re
from datetime import datetime
import threading
import time

from . import automata, modelo, sintetico
from .catalogos import BUCKETS, CAMPOS_IA, CANALES, UMBRAL_CONFIANZA, asignar_bucket
from .db import DB
from .modelo import normalizar

EDITABLES = {"tipo", "area", "persona", "prioridad", "estado", "canal", "remitente", "mensaje",
             "fecha", "bucket", "revisar", "tabla_id"}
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
        c, extra, dicho = self.ia.clasificar(texto), self.db.catalogo(), _palabras(texto)
        det, listas = c["detalle"], self.opciones(extra)
        for k in AMPLIABLES:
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
        for k in CAMPOS_IA:
            c[k] = det[k]["valor"]
        c["confianza"] = round(min(d["confianza"] for d in det.values()), 3)
        c["revisar"] = (c["confianza"] < UMBRAL_CONFIANZA or c["tipo"] == "Otro"
                        or "Sin especificar" in (c["area"], c["persona"]))
        return c

    # ---------- entrada de mensajes ----------
    def ingresar(self, texto: str, canal: str = "WhatsApp", remitente: str = "",
                 usuario: str = "IA", elegidos: dict | None = None, tabla_id: int | None = None,
                 fecha: str | None = None) -> dict:
        """Registra un mensaje. `elegidos` son los campos que una persona escogió a mano en el
        formulario (tipo, area, persona, prioridad): esos mandan sobre la IA y no se revisan."""
        texto = (texto or "").strip()
        if not texto:
            raise ErrorValidacion("Escribe qué pasó.")
        if canal not in CANALES:
            canal = "Formulario"
        c = self.clasificar(texto)
        elegidos = {k: str(v) for k, v in (elegidos or {}).items() if k in CAMPOS_IA and v}
        for k, v in elegidos.items():
            elegidos[k] = self._opcion(k, v)
            if not elegidos[k]:
                raise ErrorValidacion(f"«{v}» no está en el catálogo de {k}.")
        final = {k: elegidos.get(k, c[k]) for k in CAMPOS_IA}
        # solo se revisa lo que decidió la IA: lo que eligió una persona ya está verificado
        dudas = [k for k in CAMPOS_IA if k not in elegidos and (
            c["detalle"][k]["confianza"] < UMBRAL_CONFIANZA
            or (k == "tipo" and final[k] == "Otro")
            or (k in ("area", "persona") and final[k] == "Sin especificar"))]
        revisar = bool(dudas)
        estado = automata.estado_inicial(revisar)
        fecha = leer_fecha(fecha) if fecha else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if tabla_id is None or not self.db.tabla(tabla_id):
            tabla_id = self.db.tabla_del_dia(fecha)          # cada día tiene su tabla; se crea sola
        rid = self.db.insertar({
            "fecha": fecha, "tabla_id": tabla_id,
            "canal": canal, "remitente": (remitente or "")[:120], "mensaje": texto[:4000], **final,
            "bucket": self._bandeja(final["tipo"], final["prioridad"], revisar),
            "confianza": c["confianza"], "revisar": int(revisar), "estado": estado,
        })
        self.db.registrar_cambio(rid, "", estado, "ingreso", usuario)
        r = self.db.obtener(rid)
        if elegidos:                      # lo que la persona eligió también enseña a la red
            self.db.guardar_correccion(rid, r)
        r["detalle"] = c["detalle"]
        return r

    # ---------- edición desde la tabla ----------
    def editar(self, rid: int, campo: str, valor: str, usuario: str = "equipo") -> dict:
        r = self.db.obtener(rid)
        if not r:
            raise ErrorValidacion("Ese reporte ya no existe.")
        if campo not in EDITABLES:
            raise ErrorValidacion(f"La columna «{campo}» no se puede editar.")
        valor = str(valor).strip()

        if campo == "estado":
            if valor not in automata.ESTADOS:
                raise ErrorValidacion("Estado no válido: " + ", ".join(automata.ESTADOS))
            actual = r["estado"]
            for ev, dst in automata.camino(actual, valor):   # cada paso intermedio queda en el historial
                self.db.registrar_cambio(rid, actual, dst, ev, usuario)
                actual = dst
            if actual != r["estado"]:
                cambios = {"estado": actual}
                if r["estado"] == "Por revisar":
                    cambios.update(revisar=0, bucket=self._bandeja(r["tipo"], r["prioridad"], False))
                self.db.actualizar(rid, cambios)
            return self.db.obtener(rid)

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
            self.db.actualizar(rid, {"revisar": 1, "bucket": self._bandeja(r["tipo"], r["prioridad"], True)})
            return self.db.obtener(rid)

        if campo in CAMPOS_IA:
            opcion = self._opcion(campo, valor)
            if not opcion:
                raise ErrorValidacion(f"«{valor}» no está en el catálogo de {campo}: "
                                      + ", ".join(self.opciones()[campo]))
            valor = opcion
            nuevo = {**r, campo: valor}
            cambios = {campo: valor, "revisar": 0,
                       "bucket": self._bandeja(nuevo["tipo"], nuevo["prioridad"], False)}
            self.db.actualizar(rid, cambios)
            self.db.guardar_correccion(rid, nuevo)          # la red aprenderá de esto
            if r["estado"] == "Por revisar":
                dst = automata.aplicar("Por revisar", "corregir")
                self.db.actualizar(rid, {"estado": dst})
                self.db.registrar_cambio(rid, r["estado"], dst, "corregir", usuario)
            return self.db.obtener(rid)

        if campo == "canal" and valor not in CANALES:
            raise ErrorValidacion("Canal no válido: " + ", ".join(CANALES))
        if campo == "mensaje" and not valor:
            raise ErrorValidacion("El mensaje no puede quedar vacío.")
        self.db.actualizar(rid, {campo: valor})
        return self.db.obtener(rid)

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
        r = self.ingresar(texto, canal, str(datos.get("remitente") or ""), usuario, elegidos, tabla_id, fecha)
        estado, rev = datos.get("estado"), str(datos.get("revisar") or "").strip().lower()
        cambios = {}
        if estado in automata.ESTADOS and estado != r["estado"]:
            cambios["estado"] = estado
            self.db.registrar_cambio(r["id"], r["estado"], estado, evento, usuario)
        if rev in SI | NO and datos.get("revisar") not in (None, ""):
            cambios["revisar"] = int(rev in SI)
        if cambios:
            final_rev = cambios.get("revisar", r["revisar"]) and cambios.get("estado", r["estado"]) not in ("Atendido", "Cancelado")
            cambios["bucket"] = self._bandeja(r["tipo"], r["prioridad"], bool(final_rev))
            self.db.actualizar(r["id"], cambios)
            r = {**self.db.obtener(r["id"]), "detalle": r["detalle"]}
        return r

    def lote(self, cambios: list[dict], nuevos: list[dict], usuario: str, tabla_id: int | None = None) -> dict:
        """Varios cambios de una vez (pegar, llenar, borrar, deshacer). Si uno falla, los demás siguen."""
        filas, errores, creados = {}, [], []
        for i, c in enumerate(cambios[:5000]):
            try:
                filas[c["id"]] = self.editar(int(c["id"]), c["campo"], c.get("valor", ""), usuario)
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
        cambios = {"revisar": 0, "bucket": self._bandeja(r["tipo"], r["prioridad"], False)}
        if r["estado"] == "Por revisar":
            cambios["estado"] = automata.aplicar("Por revisar", "confirmar")
            self.db.registrar_cambio(rid, r["estado"], cambios["estado"], "confirmar", usuario)
        self.db.actualizar(rid, cambios)
        self.db.guardar_correccion(rid, r)
        return self.db.obtener(rid)

    def reclasificar(self, rid: int) -> dict:
        r = self.db.obtener(rid)
        c = self.clasificar(r["mensaje"])
        self.db.actualizar(rid, {k: c[k] for k in CAMPOS_IA} | {
            "confianza": c["confianza"], "revisar": int(c["revisar"]),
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

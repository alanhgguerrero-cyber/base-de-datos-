"""Piloto automático: lo que el servidor hace solo, sin que nadie lo toque.

Cada minuto revisa y, cuando toca:
  1. Asignación        da responsable a lo que no tiene y mueve lo de quien no vino o no lo ha empezado.
  2. Respaldos         una copia comprimida y comprobada cada hora (las últimas 24) y una diaria (los últimos 14 días).
  3. Informe diario    a las 20:00 genera el Excel del día; pasada la medianoche lo rehace ya completo (se guardan 60).
  4. Aprendizaje       de madrugada, si el equipo acumuló 15 correcciones nuevas, reentrena la red neuronal; SOLO
                       cambia a la red nueva si no empeora en ningún dato del examen. Si no, conserva la anterior.
  5. Vigilancia        cuenta los reportes que pasaron su tiempo objetivo y avisa si queda poco disco.

Todo lo que hace queda en una bitácora visible en la pantalla.
"""
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import analitica, excel, modelo, respaldo, sintetico
from .db import RUTA_DB

CARPETA = Path(RUTA_DB).parent          # en la nube: el disco persistente
RESPALDOS = CARPETA / "respaldos"
INFORMES = CARPETA / "informes"
BITACORA = CARPETA / "bitacora.json"

HORA_INFORME = 20
MIN_CORRECCIONES = 15
TOLERANCIA = 0.02          # la red nueva puede perder como mucho 2 puntos para aceptarse
HORAS_APRENDER = range(1, 5)       # de madrugada, para no hacer lento el trabajo
ESPERA_APRENDER_H = 36             # si a esa hora siempre está apagado, aprende de día después de esperar esto
PAUSA_ERROR_S = 1800               # si una tarea falla, se vuelve a intentar en media hora
CONSERVAR_RESPALDOS = 14
CONSERVAR_INFORMES = 60


def _notas(red) -> dict:
    """Aciertos de una red en el examen, por dato."""
    m = red.metricas
    e = m.get("examen") or (red.examinar() if hasattr(red, "examinar") else {}) or m.get("prueba_externa") or {}
    return {k: e[k] for k in ("tipo", "area", "persona") if k in e}


def _media(d: dict) -> float:
    return sum(d.values()) / len(d) if d else 0.0


class Piloto:
    def __init__(self, svc, intervalo_s: int = 60):
        self.svc = svc
        self.intervalo = intervalo_s
        self.activo = False
        self.estado = self._leer()
        self._hilo = None
        self._ultimo_intento = 0.0
        self._pausas: dict[str, float] = {}

    # ---------- bitácora ----------
    def _leer(self) -> dict:
        try:
            return json.loads(BITACORA.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"eventos": []}

    def _guardar(self):
        CARPETA.mkdir(parents=True, exist_ok=True)
        BITACORA.write_text(json.dumps(self.estado, ensure_ascii=False, indent=1), encoding="utf-8")

    def anotar(self, tipo: str, texto: str):
        self.estado["eventos"] = ([{"fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "tipo": tipo, "texto": texto}]
                                  + self.estado["eventos"])[:200]
        self._guardar()

    # ---------- tareas ----------
    def respaldo(self, forzar=False) -> Path | None:
        hoy = datetime.now().strftime("%Y-%m-%d")
        if not forzar and self.estado.get("ultimo_respaldo") == hoy:
            return None
        destino = RESPALDOS / f"reportes_{hoy}.db.gz"
        n = respaldo.copiar(self.svc.db, destino)
        conservar = CONSERVAR_RESPALDOS // 2 if respaldo.espacio(CARPETA)["poco"] else CONSERVAR_RESPALDOS
        for viejo in sorted(RESPALDOS.glob("reportes_*.db*"))[:-conservar]:
            viejo.unlink()
        self.estado["ultimo_respaldo"] = hoy
        self.anotar("respaldo", f"Respaldo del día guardado y comprobado: {n} reportes ({destino.name}).")
        return destino

    def respaldo_hora(self) -> Path | None:
        """Una copia por hora, solo si algo cambió: lo más que se puede perder es una hora."""
        marca = datetime.now().strftime("%Y-%m-%d %H")
        if self.estado.get("ultima_hora") == marca or self.estado.get("rev_hora") == self.svc.db.version():
            return None
        destino = RESPALDOS / f"hora_{marca[-2:]}.db.gz"
        respaldo.copiar(self.svc.db, destino)
        destino.with_suffix("").unlink(missing_ok=True)          # la de la versión anterior, sin comprimir
        self.estado.update(ultima_hora=marca, rev_hora=self.svc.db.version())
        self._guardar()
        return destino

    def repartir(self):
        r = self.svc.equilibrar()
        partes = [f"{r[k]} {t}" for k, t in (("asignados", "sin responsable o de quien ya salió"), ("de_ausentes", "de personas que no están"),
                                            ("rescatados", "urgentes que nadie había empezado")) if r[k]]
        if partes:
            self.anotar("asignacion", "Se repartieron reportes: " + ", ".join(partes) + ".")

    def informe_diario(self, forzar=False) -> Path | None:
        ahora = datetime.now()
        hoy = ahora.strftime("%Y-%m-%d")
        ayer = (ahora - timedelta(days=1)).strftime("%Y-%m-%d")
        ultimo = self.estado.get("ultimo_informe") or ""
        if forzar or (ahora.hour >= HORA_INFORME and ultimo != hoy):
            periodo, dia = "hoy", hoy
        elif (self.estado.get("informe_completo") or "") < ayer:
            periodo, dia = "ayer", ayer          # ya terminó el día: se rehace con lo que llegó después de las 20:00
        else:
            return None
        db = self.svc.db
        filas = analitica.filtrar_periodo(db.listar(), periodo)
        if periodo == "ayer" and not filas:
            self.estado.update(ultimo_informe=max(ayer, ultimo), informe_completo=ayer)
            self._guardar()
            return None
        INFORMES.mkdir(parents=True, exist_ok=True)
        destino = INFORMES / f"informe_{dia}.xlsx"
        nombres = {f["id"]: f["nombre"] for f in db._q("SELECT id, nombre FROM usuarios")}
        filas = [{**f, "asignado": nombres.get(f["asignado_id"], "")} for f in filas]
        destino.write_bytes(excel.crear(filas, db.historial_todo(), periodo, self.svc.ia.metricas))
        for viejo in sorted(INFORMES.glob("informe_*.xlsx"))[:-CONSERVAR_INFORMES]:
            viejo.unlink()
        self.estado["ultimo_informe"] = max(dia, ultimo)
        if periodo == "ayer":
            self.estado["informe_completo"] = ayer
        self.anotar("informe", f"Informe del {dia} {'completo' if periodo == 'ayer' else 'generado'}: {len(filas)} reportes ({destino.name}).")
        return destino

    def aprendizaje(self, forzar=False) -> str | None:
        cuenta = self.svc.db.contar_correcciones()
        if self.svc.entrenando:
            return None
        ahora = datetime.now()
        # al actualizar el programa con vocabulario nuevo, la red se entrena una vez aunque no haya correcciones
        vieja = getattr(self.svc.ia, "desactualizada", False) and self.estado.get("vocabulario") != modelo.VOCABULARIO
        if not forzar and not vieja:
            if cuenta["nuevas"] < MIN_CORRECCIONES or time.time() - self._ultimo_intento < 3600:
                return None
            desde = self.estado.setdefault("aprender_desde", ahora.strftime("%Y-%m-%d %H:%M"))
            if ahora.hour not in HORAS_APRENDER and desde > (ahora - timedelta(hours=ESPERA_APRENDER_H)).strftime("%Y-%m-%d %H:%M"):
                return None
        self._ultimo_intento = time.time()
        self.svc.entrenando = True
        try:
            self.estado.pop("aprender_desde", None)
            self.estado["vocabulario"] = modelo.VOCABULARIO
            actual = _notas(self.svc.ia)
            filas = sintetico.generar()
            cand = modelo.Clasificador()
            cand.entrenar(filas, self.svc.correcciones_para_aprender())
            nuevo = _notas(cand)
            self.svc.db.marcar_correcciones_usadas()
            if _media(nuevo) + TOLERANCIA / 2 >= _media(actual) and all(nuevo.get(k, 0) + TOLERANCIA >= v for k, v in actual.items()):
                cand.guardar()
                self.svc.ia = cand
                self.anotar("aprendizaje", f"La red aprendió de {cuenta['nuevas']} correcciones nuevas "
                            f"(aciertos en el examen: {_media(actual):.0%} → {_media(nuevo):.0%}).")
                return "aceptada"
            self.anotar("aprendizaje", f"Se probó una red nueva pero era menos exacta ({_media(nuevo):.0%} contra {_media(actual):.0%}) o empeoraba en algún dato; "
                        "se conservó la actual.")
            return "rechazada"
        except Exception as e:  # noqa: BLE001
            self.anotar("error", f"No se pudo reentrenar: {e}")
            return "error"
        finally:
            self.svc.entrenando = False

    def revisar_vencidos(self):
        filas = analitica.enriquecer(self.svc.db.listar(), self.svc.db.historial_todo())
        n = sum(bool(f.get("vencido")) for f in filas)
        previo = self.estado.get("vencidos", 0)
        self.estado["vencidos"] = n
        if n > previo:
            self.anotar("aviso", f"{n} reportes abiertos ya pasaron su tiempo objetivo.")
        elif n != previo:
            self._guardar()

    def revisar_disco(self):
        e = respaldo.espacio(CARPETA)
        if e["poco"] and self.estado.get("poco_disco") != (hoy := datetime.now().strftime("%Y-%m-%d")):
            self.estado["poco_disco"] = hoy
            self.anotar("aviso", f"Queda poco espacio en el disco del servidor ({e['libre_mb']} MB). Conviene ampliarlo.")

    def ciclo(self):
        for tarea in (self.repartir, self.respaldo, self.respaldo_hora, self.informe_diario, self.aprendizaje, self.revisar_vencidos, self.revisar_disco):
            if time.time() < self._pausas.get(tarea.__name__, 0):
                continue
            try:
                tarea()
            except Exception as e:  # noqa: BLE001 — el piloto nunca debe detener al servidor
                self._pausas[tarea.__name__] = time.time() + PAUSA_ERROR_S
                self.anotar("error", f"{tarea.__name__}: {e}. Se intentará de nuevo en media hora.")

    # ---------- arranque ----------
    def iniciar(self):
        if self._hilo and self._hilo.is_alive():
            return
        self.activo = True

        def bucle():
            while self.activo:
                self.ciclo()
                time.sleep(self.intervalo)
        self._hilo = threading.Thread(target=bucle, daemon=True, name="piloto")
        self._hilo.start()
        self.anotar("inicio", "Servidor encendido; piloto automático activo.")

    def resumen(self) -> dict:
        ahora = datetime.now()
        prox = ahora.replace(hour=HORA_INFORME, minute=0, second=0, microsecond=0)
        if self.estado.get("ultimo_informe") == ahora.strftime("%Y-%m-%d") or ahora >= prox:
            prox += timedelta(days=1)
        return {
            "activo": self.activo,
            "disco": respaldo.espacio(CARPETA),
            "ultimo_respaldo": self.estado.get("ultimo_respaldo"),
            "ultimo_informe": self.estado.get("ultimo_informe"),
            "proximo_informe": prox.strftime("%Y-%m-%d %H:%M"),
            "vencidos": self.estado.get("vencidos", 0),
            "correcciones": self.svc.db.contar_correcciones(),
            "min_correcciones": MIN_CORRECCIONES,
            "informes": [p.name for p in sorted(INFORMES.glob("informe_*.xlsx"), reverse=True)][:30] if INFORMES.exists() else [],
            "eventos": self.estado["eventos"][:30],
        }

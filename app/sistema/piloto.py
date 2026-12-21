"""Piloto automático: lo que el servidor hace solo, sin que nadie lo toque.

Cada minuto revisa y, cuando toca:
  1. Respaldo diario   copia de la base de datos (se guardan los últimos 14 días).
  2. Informe diario    a las 20:00 genera el Excel completo del día (se guardan 60).
  3. Aprendizaje       cuando el equipo acumula 15 correcciones nuevas, reentrena la red
                       neuronal; SOLO cambia a la red nueva si es al menos tan exacta como
                       la actual en los mensajes de prueba. Si no, conserva la anterior.
  4. Vigilancia        cuenta los reportes que pasaron su tiempo objetivo.

Todo lo que hace queda en una bitácora visible en la pantalla.
"""
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import analitica, excel, modelo, sintetico
from .db import RUTA_DB

CARPETA = Path(RUTA_DB).parent          # en la nube: el disco persistente
RESPALDOS = CARPETA / "respaldos"
INFORMES = CARPETA / "informes"
BITACORA = CARPETA / "bitacora.json"

HORA_INFORME = 20
MIN_CORRECCIONES = 15
TOLERANCIA = 0.02          # la red nueva puede perder como mucho 2 puntos para aceptarse
CONSERVAR_RESPALDOS = 14
CONSERVAR_INFORMES = 60


def _puntaje(m: dict) -> float:
    pe = m.get("prueba_externa") or {}
    vals = [pe[k] for k in ("tipo", "area", "persona") if k in pe]
    if vals:
        return sum(vals) / len(vals)
    ps = m.get("prueba_sintetica") or {}
    return sum(ps.values()) / len(ps) if ps else 0.0


class Piloto:
    def __init__(self, svc, intervalo_s: int = 60):
        self.svc = svc
        self.intervalo = intervalo_s
        self.activo = False
        self.estado = self._leer()
        self._hilo = None
        self._ultimo_intento = 0.0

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
        destino = RESPALDOS / f"reportes_{hoy}.db"
        self.svc.db.respaldar(destino)
        for viejo in sorted(RESPALDOS.glob("reportes_*.db"))[:-CONSERVAR_RESPALDOS]:
            viejo.unlink()
        self.estado["ultimo_respaldo"] = hoy
        self.anotar("respaldo", f"Respaldo de la base de datos guardado ({destino.name}).")
        return destino

    def informe_diario(self, forzar=False) -> Path | None:
        ahora = datetime.now()
        hoy = ahora.strftime("%Y-%m-%d")
        ayer = (ahora - timedelta(days=1)).strftime("%Y-%m-%d")
        ultimo = self.estado.get("ultimo_informe") or ""
        if forzar or (ahora.hour >= HORA_INFORME and ultimo != hoy):
            periodo, dia = "hoy", hoy
        elif ahora.hour < HORA_INFORME and ultimo < ayer:
            periodo, dia = "ayer", ayer          # el servidor estuvo apagado a la hora del informe: se pone al día
        else:
            return None
        db = self.svc.db
        filas = analitica.filtrar_periodo(db.listar(), periodo)
        if periodo == "ayer" and not filas:
            self.estado["ultimo_informe"] = ayer
            self._guardar()
            return None
        INFORMES.mkdir(parents=True, exist_ok=True)
        destino = INFORMES / f"informe_{dia}.xlsx"
        destino.write_bytes(excel.crear(filas, db.historial_todo(), periodo, self.svc.ia.metricas))
        for viejo in sorted(INFORMES.glob("informe_*.xlsx"))[:-CONSERVAR_INFORMES]:
            viejo.unlink()
        self.estado["ultimo_informe"] = max(dia, ultimo)
        self.anotar("informe", f"Informe del {dia} generado: {len(filas)} reportes ({destino.name}).")
        return destino

    def aprendizaje(self, forzar=False) -> str | None:
        cuenta = self.svc.db.contar_correcciones()
        if self.svc.entrenando:
            return None
        if not forzar and (cuenta["nuevas"] < MIN_CORRECCIONES or time.time() - self._ultimo_intento < 3600):
            return None
        self._ultimo_intento = time.time()
        self.svc.entrenando = True
        try:
            actual = _puntaje(self.svc.ia.metricas)
            filas = sintetico.generar(8000)
            cand = modelo.Clasificador()
            cand.entrenar(filas, self.svc.db.correcciones())
            nuevo = _puntaje(cand.metricas)
            self.svc.db.marcar_correcciones_usadas()
            if nuevo + TOLERANCIA >= actual:
                cand.guardar()
                self.svc.ia = cand
                self.anotar("aprendizaje", f"La red aprendió de {cuenta['nuevas']} correcciones nuevas "
                            f"(exactitud {actual:.0%} → {nuevo:.0%}).")
                return "aceptada"
            self.anotar("aprendizaje", f"Se probó una red nueva pero era menos exacta ({nuevo:.0%} contra {actual:.0%}); "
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

    def ciclo(self):
        for tarea in (self.respaldo, self.informe_diario, self.aprendizaje, self.revisar_vencidos):
            try:
                tarea()
            except Exception as e:  # noqa: BLE001 — el piloto nunca debe detener al servidor
                self.anotar("error", f"{tarea.__name__}: {e}")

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
            "ultimo_respaldo": self.estado.get("ultimo_respaldo"),
            "ultimo_informe": self.estado.get("ultimo_informe"),
            "proximo_informe": prox.strftime("%Y-%m-%d %H:%M"),
            "vencidos": self.estado.get("vencidos", 0),
            "correcciones": self.svc.db.contar_correcciones(),
            "min_correcciones": MIN_CORRECCIONES,
            "informes": [p.name for p in sorted(INFORMES.glob("informe_*.xlsx"), reverse=True)][:30] if INFORMES.exists() else [],
            "eventos": self.estado["eventos"][:30],
        }

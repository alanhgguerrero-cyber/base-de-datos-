"""Dos semanas de operación: llegan los mensajes de mensajes.py y un equipo simulado los atiende.

Todo pasa por la API real, igual que si lo hicieran Make.com, WhatsApp y personas con su navegador.
Aparte se lleva una libreta con lo que de verdad ocurrió, para compararla al final con lo que dice el sistema.

Con --faltan 1 o 2, cada día hábil falta esa cantidad de las once personas (una distinta cada vez).
El equipo tiene los mismos hábitos en todas las versiones del sistema; lo único que cambia es lo que el sistema hace por él.

Uso:  python operacion.py [--sin-aprender] [--faltan 2] [--puerto 9501] [--carpeta resultados/a] [--sistema otra/version/app]
"""
import argparse
import heapq
import io
import itertools
import json
import random
import shutil
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path

import httpx
import openpyxl

import mensajes as M
from comun import SALIDA, TOKEN, Sistema, aceptar, firmado

MIN = timedelta(minutes=1)
FALLO_HUMANO = .07                       # quien revisa no nota 7 de cada 100 datos mal
DURACION = {"Falta garrafón": 14, "Traslado": 32, "Evento": 75, "Limpieza": 24, "Mantenimiento": 60, "Seguridad": 22, "Objeto perdido": 9, "Otro": 4}
# usuario: (rol, tipos que atiende, turno entre semana, turno sábado)
EQUIPO = {
    "coord": ("admin", (), (8, 18), None), "recep1": ("equipo", ("Objeto perdido", "Otro"), (7, 14), (8, 14)), "recep2": ("equipo", ("Objeto perdido", "Otro"), (14, 21), None),
    "logis1": ("equipo", ("Falta garrafón", "Traslado"), (7, 15), (8, 14)), "logis2": ("equipo", ("Traslado", "Falta garrafón", "Evento"), (11, 20), None),
    "mant1": ("equipo", ("Mantenimiento",), (7, 15), (8, 14)), "mant2": ("equipo", ("Mantenimiento",), (12, 20), None),
    "limp1": ("equipo", ("Limpieza",), (6, 14), (8, 14)), "limp2": ("equipo", ("Limpieza",), (13, 21), None),
    "event1": ("equipo", ("Evento",), (9, 18), None), "guardia": ("equipo", ("Seguridad",), (0, 24), (0, 24)),
}
REVISAN = ("recep1", "recep2")
AVISO = .6                               # cuántas veces alguien tiene el sistema abierto y nota el aviso con sonido de un urgente


def faltas(cuantas: int) -> set:
    """Quién falta cada día hábil. Las de una falta están incluidas en las de dos: así se pueden comparar."""
    orden = list(EQUIPO)
    random.Random(8).shuffle(orden)
    habiles = [d for d in range(14) if d % 7 < 5]
    return {(orden[(i + 5 * k) % len(orden)], d) for i, d in enumerate(habiles) for k in range(cuantas)}


class Caido(Exception):
    pass


class Operacion:
    def __init__(self, carpeta: Path, puerto: int, aprender=True, faltan=0, sistema="", avisos=True, semilla=77):
        shutil.rmtree(carpeta, ignore_errors=True)
        self.s, self.aprender = Sistema(carpeta, puerto, **({"SIM_APP": sistema} if sistema else {})), aprender
        self.faltan, self.faltas, self.avisos = faltan, faltas(faltan), avisos
        self.asigna = False              # ¿esta versión asigna los reportes? (se pregunta al arrancar)
        self.uid, self.quien = {}, {}    # usuario ↔ número de cuenta
        self.avisado, self.trabajo = {}, Counter()
        self.r = random.Random(semilla)
        self.cola, self.orden = [], itertools.count()
        self.t = None
        self.rep = {}                    # libreta: id del reporte → lo que de verdad pasó
        self.lat, self.codigos, self.bit = {}, Counter(), []
        self.c, self.claves, self.libre, self.visto = {}, {}, {}, {}
        self.x = Counter()               # contratiempos
        self.perdidos, self.piloto_s = [], []
        self.arriba, self.puesto = True, None

    # ---------- agenda ----------
    def en(self, t, fn, *a):
        heapq.heappush(self.cola, (t, next(self.orden), fn, a))

    def nota(self, tipo, texto):
        self.bit.append({"t": str(self.t), "tipo": tipo, "texto": texto})

    def turno(self, u, t=None) -> bool:
        t = t or self.t
        _, _, sem, sab = EQUIPO[u]
        dia = (t.date() - self.d0.date()).days
        h = sab if t.weekday() >= 5 and (t.weekday() == 5 or u == "guardia") else sem if t.weekday() < 5 else None
        return bool(h) and h[0] <= t.hour < h[1] and (u, dia) not in self.faltas

    # ---------- hablar con el sistema ----------
    def pedir(self, quien, met, ruta, etiqueta=None, **k):
        if not self.arriba:
            raise Caido
        if self.t != self.puesto:
            self.reloj()
        cx = self.c[quien]
        t0 = time.perf_counter()
        resp = cx.request(met, ruta, **k)
        self.lat.setdefault(etiqueta or f"{met} {ruta.split('?')[0]}", []).append((time.perf_counter() - t0) * 1000)
        if resp.status_code == 401 and quien in self.claves:                   # la sesión caduca a las 12 h
            self.x["sesiones_vencidas"] += 1
            cx.post("/api/sesion", json={"usuario": quien, "clave": self.claves[quien]})
            resp = cx.request(met, ruta, **k)
        self.codigos[resp.status_code] += 1
        if resp.status_code >= 500:
            self.nota("error", f"{met} {ruta} respondió {resp.status_code}")
        return resp

    def ultimo(self):
        return self.s.sql("SELECT * FROM reportes ORDER BY id DESC LIMIT 1")[0]

    def editar(self, quien, rid, campo, valor):
        """Un cambio. Si la hoja es de otra persona, hay que pedírselo a coordinación."""
        r = self.pedir(quien, "PATCH", f"/api/reportes/{rid}", "PATCH /api/reportes/{id}", json={"campo": campo, "valor": valor})
        if r.status_code != 403:
            return r.status_code == 200
        self.x["bloqueados_por_dueno"] += 1
        self.rep[rid]["bloqueado"] = True
        self.en(self.t + self.r.uniform(5, 15) * MIN, self.encargo, rid, campo, valor)
        return False

    def encargo(self, rid, campo, valor):
        if not self.turno("coord"):
            return self.en(self.t + 30 * MIN, self.encargo, rid, campo, valor)
        self.pedir("coord", "PATCH", f"/api/reportes/{rid}", "PATCH /api/reportes/{id}", json={"campo": campo, "valor": valor})
        self.x["encargos_a_coordinacion"] += 1

    # ---------- llegan los mensajes ----------
    def llega(self, m, intento=1):
        quien_captura = next((u for u in ("recep1", "recep2", "guardia", *EQUIPO) if self.turno(u)), None)
        if quien_captura is None and m["canal"] not in ("WhatsApp", "Correo", "Formulario"):       # nadie contesta: vuelve a llamar
            self.x["llamadas_sin_contestar"] += 1
            return self.en(self.t + self.r.uniform(15, 45) * MIN, self.llega, m)
        antes = self.s.sql("SELECT MAX(id) n FROM reportes")[0]["n"] or 0
        tel, correo = M.remitente(m["persona"])
        if m["canal"] == "WhatsApp":
            cuerpo = {"text": {"type": "text", "text": {"body": m["texto"]}}, "foto": {"type": "image", "image": {"id": "1", "caption": m["texto"]}},
                      "audio": {"type": "audio", "audio": {"id": "2", "voice": True}}}["text" if m["medio"] == "texto" else m["medio"]]
            d = {"entry": [{"changes": [{"value": {"contacts": [{"wa_id": tel, "profile": {"name": ""}}],
                                                   "messages": [{"from": tel, "id": f"wamid.{m['n']}", **cuerpo}]}}]}]}
            r = self.pedir("externo", "POST", "/api/webhook/whatsapp", **firmado(d))
            if intento == 2 and r.json().get("registrados") == 0:
                self.x["repetidos_reconocidos"] += 1
                return
            if r.status_code == 200 and r.json()["registrados"] == 0:
                self.nota("perdido", f"WhatsApp con {m['medio']}: el sistema contestó «recibido» pero no lo registró")
                vuelve = self.r.random() < .5
                self.perdidos.append({"n": m["n"], "medio": m["medio"], "tipo": m["tipo"], "prioridad": m["prioridad"], "reenviado": vuelve})
                if vuelve:                                                       # quien reportó se cansa de esperar y lo escribe
                    self.en(self.t + self.r.uniform(40, 150) * MIN, self.llega, {**m, "medio": "texto"})
                return
        elif m["canal"] in ("Correo", "Formulario"):
            self.pedir("externo", "POST", "/api/mensajes", headers={"X-Token": TOKEN},
                       json={"texto": m["texto"], "canal": m["canal"], "remitente": correo, "externo_id": f"correo-{m['n']}"})
        else:                                                                    # lo captura quien contesta
            self.pedir(quien_captura, "POST", "/api/ingresar", json={"texto": m["texto"], "canal": m["canal"], "remitente": m["persona"]})
        f = self.ultimo()
        if f["id"] == antes:
            if intento == 2:
                self.x["repetidos_reconocidos"] += 1
                return
            return self.nota("error", f"El mensaje {m['n']} no se guardó")
        self.registrar(f, m)

    def registrar(self, f, m, repetido=False):
        self.rep[f["id"]] = {"id": f["id"], "m": m, "llego": self.t, "ia": {k: f[k] for k in ("tipo", "area", "persona", "prioridad", "confianza", "bucket", "revisar")},
                             "repetido": repetido, "inicio": None, "fin": None, "vueltas": 0, "bloqueado": False, "motivo": None}

    def reenvio(self, m):
        """El sistema tardó en contestar y quien enviaba (Make o Meta) lo manda otra vez."""
        antes = len(self.rep)
        self.llega(m, 2)
        self.x["reenvios_automaticos"] += 1
        if len(self.rep) > antes:
            self.rep[self.ultimo()["id"]]["repetido"] = True

    def pantalla(self, u, estado):
        """Lo que ve una persona. Como la interfaz: pregunta si hubo cambios y, si los hubo, descarga el tablero
        (aquí 1 de cada 8 veces, suficiente para medirlo); la decisión se toma con los mismos datos."""
        v = self.pedir(u, "GET", "/api/version").json()["version"]
        if v != self.visto.get(u) and self.r.random() < .125:
            self.pedir(u, "GET", "/api/tablero")
        self.visto[u] = v
        return self.s.sql("SELECT * FROM reportes WHERE estado=?", estado)

    # ---------- revisar lo que la IA dudó ----------
    def revisar(self, u):
        sig = self.t + self.r.expovariate(1 / 14) * MIN
        if not self.turno(u):
            return self.en(self.t + self.r.uniform(20, 40) * MIN, self.revisar, u)
        self.en(max(sig, self.t + 2 * MIN, self.libre[u]), self.revisar, u)
        if self.libre[u] > self.t:
            return
        filas = self.pantalla(u, "Por revisar")
        if u == "guardia":                                                       # de noche cubre la revisión, pero solo de lo urgente
            if any(map(self.turno, REVISAN)):
                return
            filas = [f for f in filas if f["bucket"] == "urgente"]
        elif self.asigna:
            filas = [f for f in filas if f["asignado_id"] in (None, self.uid[u])]
        filas.sort(key=lambda f: (f["bucket"] != "urgente", f["fecha"]))
        t = self.t
        for f in filas[:8]:
            if f["id"] in self.rep and not self.rep[f["id"]].get("en_revision"):
                self.rep[f["id"]]["en_revision"] = True
                t += self.r.uniform(.5, 1.8) * MIN
                self.en(t, self.dictaminar, u, f["id"])
        self.libre[u] = t

    def conocidos(self, campo):
        return self.cat[{"area": "areas", "persona": "personas", "tipo": "tipos", "prioridad": "prioridades"}[campo]]

    def dictaminar(self, u, rid):
        L, m = self.rep[rid], self.rep[rid]["m"]
        f = self.s.sql("SELECT * FROM reportes WHERE id=?", rid)[0]
        if f["estado"] != "Por revisar" or L.get("revisado"):
            return
        L["revisado"] = self.t
        self.x["revisiones"] += 1
        if m["tipo"] == "Otro":
            L["motivo"] = "no era un reporte"
            return self.editar(u, rid, "estado", "Cancelado")
        if (L["repetido"] or (m["incidente"] and self.ya_reportado(rid))) and self.r.random() < .6:
            L["motivo"] = "repetido"
            return self.editar(u, rid, "estado", "Cancelado")
        cambios = [(k, m[k]) for k in ("tipo", "area", "persona", "prioridad")
                   if f[k] != m[k] and m[k] in self.conocidos(k) and self.r.random() > FALLO_HUMANO]
        for k, v in cambios:
            self.editar(u, rid, k, v)
        self.x["datos_corregidos"] += len(cambios)
        if not cambios:
            self.x["revisiones_sin_cambio"] += 1
            if self.pedir(u, "POST", f"/api/reportes/{rid}/confirmar", "POST /api/reportes/{id}/confirmar").status_code == 403:
                self.x["bloqueados_por_dueno"] += 1
                L["bloqueado"] = True
                self.en(self.t + self.r.uniform(5, 15) * MIN, self.encargo, rid, "revisar", "No")
        elif self.s.sql("SELECT estado FROM reportes WHERE id=?", rid)[0]["estado"] == "Por revisar":       # corrigió lo que vio mal; falta decir «es correcto»
            self.pedir(u, "POST", f"/api/reportes/{rid}/confirmar", "POST /api/reportes/{id}/confirmar")

    def ya_reportado(self, rid):
        i = self.rep[rid]["m"]["incidente"]
        return any(x["m"]["incidente"] == i and x["id"] < rid for x in self.rep.values()) if i else False

    # ---------- atender ----------
    def mirar(self, u):
        """Cada quien ve la pantalla cuando puede. Si el sistema asigna, atiende lo suyo; si no, busca lo de su tipo."""
        if not self.turno(u):
            return self.en(self.t + self.r.uniform(15, 35) * MIN, self.mirar, u)
        self.en(max(self.t + self.r.expovariate(1 / 11) * MIN, self.t + 2 * MIN, self.libre[u]), self.mirar, u)
        if self.libre[u] > self.t:
            return
        self.atender_algo(u)

    def me_toca(self, u, f):
        L = self.rep.get(f["id"])
        if not L or L.get("tomado") or L.get("hecho") or L.get("espera", self.t) > self.t:
            return False
        return f["asignado_id"] == self.uid[u] or f["asignado_id"] is None and f["tipo"] in EQUIPO[u][1] if self.asigna else f["tipo"] in EQUIPO[u][1]

    def atender_algo(self, u):
        if self.asigna and u not in REVISAN:                                     # una duda que le llegó porque no había quien revisara
            for f in self.pantalla(u, "Por revisar"):
                if f["asignado_id"] == self.uid[u] and f["id"] in self.rep and not self.rep[f["id"]].get("en_revision"):
                    self.rep[f["id"]]["en_revision"] = True
                    self.x["dudas_resueltas_por_quien_atiende"] += 1
                    self.dictaminar(u, f["id"])
        filas = [f for f in self.pantalla(u, "Pendiente") if self.me_toca(u, f)]
        if filas:
            self.empezar(u, min(filas, key=lambda f: ({"Alta": 0, "Media": 1, "Baja": 2}[f["prioridad"]], f["fecha"])))

    def ir_ahora(self, u, rid, motivo):
        """Le avisaron (el sistema con sonido, o coordinación por teléfono): va en cuanto se desocupa."""
        f = self.s.sql("SELECT * FROM reportes WHERE id=?", rid)[0]
        if f["estado"] not in ("Pendiente", "Por revisar") or self.rep[rid].get("tomado") or self.rep[rid].get("hecho") or not self.turno(u) or (self.asigna and f["asignado_id"] != self.uid[u]):
            return
        if self.libre[u] > self.t:
            return self.en(self.libre[u] + .5 * MIN, self.ir_ahora, u, rid, motivo)
        if f["estado"] == "Por revisar":
            if u in REVISAN or self.rep[rid].get("en_revision"):
                return self.revisar_ya(u, rid)
            self.rep[rid]["en_revision"] = True
            self.dictaminar(u, rid)
            f = self.s.sql("SELECT * FROM reportes WHERE id=?", rid)[0]
        if f["estado"] == "Pendiente" and (not self.asigna or f["asignado_id"] == self.uid[u]):
            self.x[motivo] += 1
            self.empezar(u, f)

    def revisar_ya(self, u, rid):
        if not self.rep[rid].get("en_revision"):
            self.rep[rid]["en_revision"] = True
            self.x["avisos_que_sirvieron"] += 1
            self.libre[u] = self.t + self.r.uniform(.5, 1.8) * MIN
            self.en(self.libre[u], self.dictaminar, u, rid)

    def avisar(self):
        """El sistema suena en la pantalla de quien recibe un urgente. Solo sirve si la tiene abierta."""
        for f in self.s.sql("SELECT id, asignado_id FROM reportes WHERE bucket='urgente' AND estado IN ('Pendiente','Por revisar') AND asignado_id IS NOT NULL"):
            if self.avisado.get(f["id"]) != f["asignado_id"] and f["id"] in self.rep:
                self.avisado[f["id"]] = f["asignado_id"]
                if self.turno(self.quien[f["asignado_id"]]) and self.r.random() < AVISO:
                    self.en(self.t + self.r.uniform(.5, 3) * MIN, self.ir_ahora, self.quien[f["asignado_id"]], f["id"], "avisos_que_sirvieron")

    # ---------- coordinación ----------
    def coordinar(self):
        """Cada media hora mira lo urgente que nadie ha tomado y lo resuelve por teléfono. Si el sistema le asigna algo, lo pasa o lo atiende."""
        self.en(self.t + self.r.uniform(20, 40) * MIN, self.coordinar)
        if not self.turno("coord") or self.libre["coord"] > self.t:
            return
        yo = self.uid["coord"]
        for f in self.pantalla("coord", "Pendiente") + (self.pantalla("coord", "Por revisar") if self.asigna else []):
            L, mio = self.rep.get(f["id"]), self.asigna and f["asignado_id"] == yo
            if not L or L.get("tomado") or L.get("hecho") or L.get("espera", self.t) > self.t or not (mio or f["bucket"] == "urgente" and self.t - L["llego"] > 45 * MIN and f["estado"] == "Pendiente"):
                continue
            if f["estado"] == "Por revisar":
                if not L.get("en_revision"):
                    L["en_revision"] = True
                    self.x["dudas_resueltas_por_quien_atiende"] += 1
                    self.dictaminar("coord", f["id"])
                    f = self.s.sql("SELECT * FROM reportes WHERE id=?", f["id"])[0]
                if f["estado"] != "Pendiente" or f["asignado_id"] != yo:
                    continue
            otros = [u for u in EQUIPO if u != "coord" and f["tipo"] in EQUIPO[u][1] and self.turno(u)]
            if otros:
                u = min(otros, key=lambda u: max(self.libre[u], self.t))
                if self.asigna and f["asignado_id"] != self.uid[u]:
                    self.pedir("coord", "POST", f"/api/reportes/{f['id']}/asignar", "POST /api/reportes/{id}/asignar", json={"usuario_id": self.uid[u], "nota": "Te lo encargo, por favor"})
                    self.x["asignados_a_mano"] += 1
                    self.avisado[f["id"]] = self.uid[u]
                self.en(self.t + self.r.uniform(3, 8) * MIN, self.ir_ahora, u, f["id"], "encargos_por_telefono")
            elif self.libre["coord"] <= self.t:
                if self.asigna and not mio:
                    self.pedir("coord", "POST", f"/api/reportes/{f['id']}/asignar", "POST /api/reportes/{id}/asignar", json={"usuario_id": yo, "nota": "No hay nadie más"})
                self.x["atendidos_por_coordinacion"] += 1
                self.empezar("coord", f)

    def marcar_falta(self, u):
        """Coordinación nota que alguien no vino y lo marca. Si nadie lo marca, el sistema se da cuenta solo al rato."""
        if not self.turno("coord"):
            return
        r = self.pedir("coord", "PATCH", f"/api/equipo/{self.uid[u]}", "PATCH /api/equipo/{id}", json={"ausente": True})
        m = r.json()["movidos"]["de_ausentes"]
        self.x["faltas_marcadas"] += 1
        self.x["reportes_que_cambiaron_de_manos_por_falta"] += m
        self.nota("equipo", f"No vino {u}: {m} reportes pasaron a otras personas")

    def reparto(self):
        self.en(self.t + 5 * MIN, self.reparto)
        if self.arriba:
            self.reloj()
            self.c["externo"].get("/sim/repartir", timeout=60)

    def empezar(self, u, f):
        rid, L = f["id"], self.rep[f["id"]]
        m = L["m"]
        if self.asigna:
            q = self.pedir(u, "POST", f"/api/reportes/{rid}/tomar", "POST /api/reportes/{id}/tomar")
            if q.status_code == 409:
                self.x["ya_lo_tenia_alguien"] += 1
                return
        L["tomado"] = u
        if not self.asigna:
            self.editar(u, rid, "estado", "En proceso")
        if self.asigna and u != "coord" and f["tipo"] == m["tipo"] and m["tipo"] not in EQUIPO[u][1] and self.r.random() < .5:
            self.x["no_pudo_y_lo_paso"] += 1                                     # le llegó por ser del área cercana, pero no sabe hacerlo
            self.libre[u] = self.t + 6 * MIN
            return self.en(self.libre[u], self.pasar, u, rid)
        mal_tipo, mal_area = f["tipo"] != m["tipo"], m["area"] != f["area"] and m["area"] != M.SE
        if mal_tipo and m["tipo"] not in EQUIPO[u][1] and u != "coord":          # llegó quien no era
            self.x["vueltas_en_vano"] += 1
            L["vueltas"] += 1
            fin = self.t + self.r.uniform(8, 18) * MIN
            self.x["min_en_vano"] += (fin - self.t).seconds // 60
            self.libre[u] = fin
            return self.en(fin, self.devolver, u, rid)
        extra = 0
        if mal_area:                                                             # buscó en otro lado, o tuvo que llamar para preguntar
            falta = f["area"] == M.SE
            extra = self.r.uniform(3, 7) if falta else self.r.uniform(7, 16)
            self.x["llamadas_para_preguntar_lugar" if falta else "vueltas_en_vano"] += 1
            self.x["min_en_vano"] += round(extra)
            L["vueltas"] += not falta
        if m["incidente"] and any(x["m"]["incidente"] == m["incidente"] and x["fin"] for x in self.rep.values() if x["id"] != rid):
            self.x["idas_a_algo_ya_resuelto"] += 1                               # otra persona ya lo había arreglado
            dur = 6
        else:
            dur = min(300, self.r.lognormvariate(0, .5) * DURACION[m["tipo"]]) * (1 if m["tipo"] in EQUIPO[u][1] else 1.3)      # sin ser lo suyo, tarda más
        L["inicio"] = L["inicio"] or self.t
        fin = self.t + (extra + dur) * MIN
        self.libre[u] = fin
        self.trabajo[u] += round((fin - self.t).total_seconds() / 60)
        if self.asigna and m["tipo"] in ("Traslado", "Evento") and dur > 30 and self.r.random() < .3:
            ayuda = [k for k in EQUIPO if k != u and self.turno(k)]
            if ayuda:
                L["ayuda"] = self.r.choice(ayuda)
                self.pedir(u, "POST", f"/api/reportes/{rid}/compartir", "POST /api/reportes/{id}/compartir", json={"usuarios": [self.uid[L["ayuda"]]], "nota": "¿Me echas la mano?", "puede_editar": True})
                self.x["compartidos"] += 1
        if dur > 6 and self.r.random() < .07 and L.get("pausas", 0) == 0:        # falta una pieza: se retoma al día siguiente
            L["pausas"] = 1
            self.x["pausas_por_material"] += 1
            return self.en(self.t + (extra + 10) * MIN, self.pausar, u, rid)
        self.en(fin, self.terminar, u, rid, mal_area)

    def devolver(self, u, rid):
        m = self.rep[rid]["m"]
        self.rep[rid]["tomado"] = None
        self.editar(u, rid, "tipo", m["tipo"])
        self.editar(u, rid, "estado", "Pendiente")

    def pasar(self, u, rid):
        """No es lo suyo: lo asigna a alguien que sí lo atiende, el que entre primero."""
        self.rep[rid]["tomado"] = None
        otros = [k for k in EQUIPO if self.rep[rid]["m"]["tipo"] in EQUIPO[k][1]]
        k = min(otros, key=lambda k: next((h for h in range(200) if self.turno(k, self.t + timedelta(hours=h))), 999))
        self.pedir(u, "POST", f"/api/reportes/{rid}/asignar", "POST /api/reportes/{id}/asignar", json={"usuario_id": self.uid[k], "nota": "Yo no sé hacerlo"})

    def pausar(self, u, rid):
        self.rep[rid].update(tomado=None, espera=self.t + timedelta(hours=self.r.uniform(16, 26)))
        self.libre[u] = self.t
        self.editar(u, rid, "estado", "Pendiente")

    def terminar(self, u, rid, mal_area):
        L = self.rep[rid]
        L["fin"], L["tomado"], L["quien"], L["hecho"] = self.t, None, u, True
        if mal_area and L["m"]["area"] in self.conocidos("area"):
            self.editar(u, rid, "area", L["m"]["area"])
        cierra = u
        if self.asigna:
            if L.get("ayuda") and self.r.random() < .5:                          # lo cierra quien ayudó
                cierra = L["ayuda"]
            if self.r.random() < .8:
                self.editar(cierra, rid, "solucion", L["m"]["solucion"])
        self.editar(cierra, rid, "estado", "Atendido")
        if self.asigna:
            self.cerrar_parecidos(u, rid)
        if self.r.random() < .04:
            self.en(self.t + timedelta(hours=self.r.uniform(2, 20)), self.reabrir, rid)

    def cerrar_parecidos(self, u, rid):
        """Al terminar, el sistema muestra los avisos parecidos y pregunta si también quedaron."""
        L, d = self.rep[rid], self.pedir(u, "GET", f"/api/reportes/{rid}", "GET /api/reportes/{id}").json()
        for p in d.get("parecidos", []):
            K = self.rep.get(p["id"])
            if not K or p["estado"] in ("Atendido", "Cancelado") or K.get("tomado"):
                continue
            if not (K["repetido"] or L["m"]["incidente"] and K["m"]["incidente"] == L["m"]["incidente"]):
                self.x["parecidos_que_eran_otro"] += 1
            elif self.r.random() < .8:
                self.x["cerrados_junto_con_otro"] += 1
                self.editar(u, p["id"], "estado", "Atendido")
                K.update(hecho=True, fin=self.t, inicio=K["inicio"] or max(K["llego"], L["inicio"]), quien=u, revisado=K.get("revisado") or self.t)

    def reabrir(self, rid):
        if not self.turno("coord"):
            return self.en(self.t + 40 * MIN, self.reabrir, rid)
        self.x["reabiertos"] += 1
        self.rep[rid].update(reabierto=True, hecho=False)
        self.editar("coord", rid, "estado", "Pendiente")

    # ---------- lo que pasa en el lugar ----------
    def dar_de_alta(self):
        for campo, valores in (("area", M.AREAS_NUEVAS), ("persona", M.PERSONAS_NUEVAS)):
            for v in valores:
                self.cat = {**self.cat, **self.pedir("coord", "POST", "/api/catalogo", json={"campo": campo, "valor": v}).json()["opciones"]}
        self.nota("equipo", "Coordinación agrega 4 lugares y 4 personas que faltaban en las listas")

    def apagon(self):
        self.s.matar()
        self.arriba = False
        self.nota("apagón", "Se va la luz en el servidor (se corta de golpe, a media jornada)")

    def vuelve_la_luz(self):
        self.arriba = True
        s = self.s.arrancar()
        self.reloj()
        self.nota("apagón", f"El servidor vuelve a estar listo en {s} s")

    def subir_excel(self):
        r, wb = random.Random(5), openpyxl.Workbook()
        ws, n = wb.active, 0
        ws.append(["Fecha", "Medio", "Descripción", "Lugar", "Quién"])
        self.excel = []
        while n < 18:
            m = M.uno(r)
            if m["tipo"] != "Otro":
                t = (self.t - timedelta(days=1)).replace(hour=8, minute=0) + timedelta(minutes=30 * n)
                ws.append([t.strftime("%d/%m/%Y %H:%M"), "Radio", m["texto"], m["area"].upper() if n % 2 else m["area"], m["persona"].lower()])
                self.excel.append({**m, "t": t, "n": 9000 + n, "incidente": None})
                n += 1
        b = io.BytesIO()
        wb.save(b)
        q = "/api/importar?nombre=bitacora_radio.xlsx&modo="
        vista = self.pedir("coord", "POST", q + "vista", "POST /api/importar", content=b.getvalue())
        res = self.pedir("coord", "POST", q + "nueva", "POST /api/importar", content=b.getvalue())
        self.excel_res = {"vista": vista.status_code, "alta": res.status_code, "agregados": res.json().get("agregados"), "error": res.json().get("error")}
        hoja = res.json().get("tabla_id")
        for f, m in zip(self.s.sql("SELECT * FROM reportes WHERE tabla_id=? ORDER BY id", hoja or -1), self.excel):
            self.registrar(f, m)
        self.nota("equipo", f"Coordinación sube la bitácora de radio en Excel: {self.excel_res['agregados']} de 18 filas")

    def cada_hora(self):
        if self.t.hour == 0:
            print(f"  {self.t:%a %d %b} · {len(self.rep)} reportes · {time.time() - self.t0:.0f} s", flush=True)
        self.en(self.t + timedelta(hours=1), self.cada_hora)
        if self.arriba:
            self.reloj()
            self.piloto_s.append(self.c["externo"].get("/sim/piloto", timeout=300).json()["segundos"])

    def reloj(self):
        self.puesto = self.t
        self.c["externo"].get("/sim/reloj?t=" + self.t.strftime("%Y-%m-%dT%H:%M:%S"))

    # ---------- correr ----------
    def correr(self):
        t_real = self.t0 = time.time()
        msgs = M.dos_semanas()
        self.d0 = self.t = msgs[0]["t"].replace(hour=0, minute=0, second=0)
        if not self.aprender:
            self.s.env["SIM_SIN_APRENDER"] = "1"
        self.s.arrancar()
        self.c = {u: self.s.cliente() for u in [*EQUIPO, "externo"]}
        self.reloj()
        self.claves["coord"] = "clave-de-prueba-9"
        self.c["coord"].post("/api/inicial", json={"codigo": "123456", "nombre": "Coordinación", "usuario": "coord", "clave": self.claves["coord"]})
        self.asigna = self.c["coord"].get("/api/equipo").status_code == 200
        self.uid["coord"] = self.c["coord"].get("/api/yo").json()["id"]
        for u in list(EQUIPO)[1:]:
            q = self.c["coord"].post("/api/usuarios", json={"nombre": u.capitalize(), "usuario": u, "rol": "equipo"}).json()
            self.claves[u], self.uid[u] = aceptar(self.s.cliente(), q["enlace"]), q["usuario"]["id"]
            self.c[u].post("/api/sesion", json={"usuario": u, "clave": self.claves[u]})
        self.quien = {v: k for k, v in self.uid.items()}
        if self.asigna:
            for u, (_, tipos, sem, sab) in EQUIPO.items():
                c = {"atiende": [*tipos, *(["Revisar dudas"] if u in REVISAN else [])], "recibe": True}
                if sem != (0, 24):
                    c |= {"turno": f"{sem[0]}-{sem[1]}", "dias": "LMXJV" + ("S" if sab else "")}
                self.c["coord"].patch(f"/api/equipo/{self.uid[u]}", json=c).raise_for_status()
        self.cat = self.pedir("coord", "GET", "/api/config").json()

        rr = random.Random(3)
        dobles = {m["n"] for m in rr.sample([m for m in msgs if m["canal"] in ("WhatsApp", "Correo") and m["medio"] == "texto" and m["tipo"] != "Otro"], 9)}
        for m in msgs:
            self.en(m["t"], self.llega, m)
            if m["n"] in dobles:
                self.en(m["t"] + timedelta(seconds=45), self.reenvio, m)
        for u in EQUIPO:
            self.libre[u] = self.t
            if u.startswith("recep") or u == "guardia":
                self.en(self.t + self.r.random() * 10 * MIN, self.revisar, u)
            if EQUIPO[u][1]:
                self.en(self.t + self.r.random() * 10 * MIN, self.mirar, u)
        self.en(self.t + 8 * 60 * MIN, self.coordinar)
        if self.asigna:
            self.en(self.t, self.reparto)
            for u, dia in sorted(self.faltas):                                   # 3 de cada 4 faltas las marca coordinación
                if u != "coord" and rr.random() < .75:
                    self.en(self.d0 + timedelta(days=dia, hours=max(8, EQUIPO[u][2][0]), minutes=rr.uniform(15, 50)), self.marcar_falta, u)
        h = timedelta(hours=1)
        self.en(self.d0, self.cada_hora)
        self.en(self.d0 + 34 * h, self.dar_de_alta)                              # martes 10:00
        self.en(self.d0 + timedelta(days=4, hours=11, minutes=10), self.apagon)
        self.en(self.d0 + timedelta(days=4, hours=11, minutes=50), self.vuelve_la_luz)
        self.en(self.d0 + timedelta(days=10, hours=9, minutes=30), self.subir_excel)
        fin = self.d0 + timedelta(days=14)
        while self.cola and self.cola[0][0] < fin:
            t, _, fn, a = heapq.heappop(self.cola)
            self.t = max(self.t, t)
            try:
                fn(*a)
                if self.asigna and self.avisos and self.arriba and fn not in (self.pantalla, self.cada_hora):
                    self.avisar()
            except (Caido, httpx.TransportError):                                # sin sistema: se intenta más tarde
                self.x["intentos_con_el_sistema_caido"] += 1
                if fn not in (self.mirar, self.revisar, self.coordinar, self.reparto):                         # esas dos ya se volvieron a agendar solas
                    self.en(self.t + (15 if fn == self.llega else 8) * MIN, fn, *a)
        self.t = fin - timedelta(seconds=1)
        self.reloj()
        self.cerrar(msgs, time.time() - t_real)

    def cerrar(self, msgs, segundos):
        c = self.c["coord"]
        tab = self.pedir("coord", "GET", "/api/tablero").json()
        filas = self.s.sql("SELECT * FROM reportes ORDER BY id")
        hist = self.s.sql("SELECT * FROM historial ORDER BY id")
        xls = self.pedir("coord", "GET", "/api/exportar/xlsx?periodo=todo", "GET /api/exportar/xlsx").content
        (self.s.carpeta / "total.xlsx").write_bytes(xls)
        informes = {}
        for p in sorted((self.s.carpeta / "informes").glob("*.xlsx")):
            ws = openpyxl.load_workbook(p, read_only=True)["Reportes"]
            informes[p.stem[8:]] = sum(1 for f in ws.iter_rows(values_only=True) if isinstance(f[0], int))
        out = {
            "aprender": self.aprender, "faltan": self.faltan, "faltas": sorted(self.faltas), "asigna": self.asigna, "avisos": self.avisos, "trabajo": self.trabajo, "uid": self.uid, "segundos_reales": round(segundos, 1), "enviados": len(msgs), "x": self.x, "codigos": self.codigos,
            "lat": {k: v for k, v in self.lat.items()}, "bitacora": self.bit, "perdidos": self.perdidos, "excel": self.excel_res,
            "arranques": self.s.arranques, "memoria_mb": self.s.memoria_mb(), "piloto_s": self.piloto_s, "piloto": c.get("/api/piloto").json(), "bitacora_piloto":
            json.loads((self.s.carpeta / "bitacora.json").read_text())["eventos"], "informes": informes,
            "respaldos": sorted(p.name for p in (self.s.carpeta / "respaldos").glob("*.db*")), "kpi": tab["kpi"], "filas": filas,
            "enriquecidas": {f["id"]: {k: f[k] for k in ("min_para_resolver", "min_para_iniciar", "vencido", "a_tiempo")} for f in tab["filas"]},
            "historial": hist, "tablas": self.s.sql("SELECT * FROM tablas"), "correcciones": self.s.sql("SELECT * FROM correcciones"),
            "libreta": list(self.rep.values()), "perdidos_total": len(self.perdidos), "fin": str(self.t), "inicio": str(self.d0),
        }
        (self.s.carpeta / "operacion.json").write_text(json.dumps(out, ensure_ascii=False, default=str), encoding="utf-8")
        self.s.apagar()
        print(f"{len(msgs)} mensajes, {len(filas)} reportes, {sum(self.codigos.values())} peticiones en {segundos:.0f} s · {dict(self.x)} · {dict(self.codigos)}")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--sin-aprender", action="store_true")
    a.add_argument("--faltan", type=int, default=0, choices=(0, 1, 2))
    a.add_argument("--semilla", type=int, default=77, help="otra suerte: mismos mensajes, distintos tiempos y descuidos")
    a.add_argument("--sin-avisos", action="store_true")
    a.add_argument("--sistema", default="", help="carpeta app de otra versión, para compararla")
    a.add_argument("--puerto", type=int, default=9501)
    a.add_argument("--carpeta", default=str(SALIDA / "operacion"))
    a = a.parse_args()
    Operacion(Path(a.carpeta), a.puerto, not a.sin_aprender, a.faltan, a.sistema, not a.sin_avisos, a.semilla).correr()

"""Dos semanas de operación: llegan los mensajes de mensajes.py y un equipo simulado los atiende.

Todo pasa por la API real, igual que si lo hicieran Make.com, WhatsApp y personas con su navegador.
Aparte se lleva una libreta con lo que de verdad ocurrió, para compararla al final con lo que dice el sistema.

Uso:  python operacion.py [--sin-aprender] [--puerto 9501] [--carpeta resultados/a]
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
from comun import SALIDA, TOKEN, Sistema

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
FALTAS = {("mant1", 9), ("logis1", 9)}   # segundo miércoles: dos personas no llegan


class Caido(Exception):
    pass


class Operacion:
    def __init__(self, carpeta: Path, puerto: int, aprender=True):
        shutil.rmtree(carpeta, ignore_errors=True)
        self.s, self.aprender = Sistema(carpeta, puerto), aprender
        self.r = random.Random(77)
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
        return bool(h) and h[0] <= t.hour < h[1] and (u, dia) not in FALTAS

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
        quien_captura = next((u for u in ("recep1", "recep2", "guardia") if self.turno(u)), "guardia")
        antes = self.s.sql("SELECT MAX(id) n FROM reportes")[0]["n"] or 0
        tel, correo = M.remitente(m["persona"])
        if m["canal"] == "WhatsApp":
            cuerpo = {"text": {"type": "text", "text": {"body": m["texto"]}}, "foto": {"type": "image", "image": {"id": "1", "caption": m["texto"]}},
                      "audio": {"type": "audio", "audio": {"id": "2", "voice": True}}}["text" if m["medio"] == "texto" else m["medio"]]
            d = {"entry": [{"changes": [{"value": {"contacts": [{"wa_id": tel, "profile": {"name": ""}}],
                                                   "messages": [{"from": tel, "id": f"wamid.{m['n']}", **cuerpo}]}}]}]}
            r = self.pedir("externo", "POST", "/api/webhook/whatsapp", json=d)
            if r.status_code == 200 and r.json()["registrados"] == 0:
                self.nota("perdido", f"WhatsApp con {m['medio']}: el sistema contestó «recibido» pero no lo registró")
                vuelve = self.r.random() < .5
                self.perdidos.append({"n": m["n"], "medio": m["medio"], "tipo": m["tipo"], "prioridad": m["prioridad"], "reenviado": vuelve})
                if vuelve:                                                       # quien reportó se cansa de esperar y lo escribe
                    self.en(self.t + self.r.uniform(40, 150) * MIN, self.llega, {**m, "medio": "texto"})
                return
        elif m["canal"] in ("Correo", "Formulario"):
            self.pedir("externo", "POST", "/api/mensajes", headers={"X-Token": TOKEN},
                       json={"texto": m["texto"], "canal": m["canal"], "remitente": correo})
        else:                                                                    # lo captura quien contesta
            self.pedir(quien_captura, "POST", "/api/ingresar", json={"texto": m["texto"], "canal": m["canal"], "remitente": m["persona"]})
        f = self.ultimo()
        if f["id"] == antes:
            return self.nota("error", f"El mensaje {m['n']} no se guardó")
        self.registrar(f, m)

    def registrar(self, f, m, repetido=False):
        self.rep[f["id"]] = {"id": f["id"], "m": m, "llego": self.t, "ia": {k: f[k] for k in ("tipo", "area", "persona", "prioridad", "confianza", "bucket", "revisar")},
                             "repetido": repetido, "inicio": None, "fin": None, "vueltas": 0, "bloqueado": False, "motivo": None}

    def reenvio(self, m):
        """El sistema tardó en contestar y quien enviaba (Make o Meta) lo manda otra vez."""
        self.llega(m)
        f = self.ultimo()
        if self.rep.get(f["id"], {}).get("m") is m:
            self.rep[f["id"]]["repetido"] = True
        self.x["reenvios_automaticos"] += 1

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
            if self.turno("recep1") or self.turno("recep2"):
                return
            filas = [f for f in filas if f["bucket"] == "urgente"]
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

    def ya_reportado(self, rid):
        i = self.rep[rid]["m"]["incidente"]
        return any(x["m"]["incidente"] == i and x["id"] < rid for x in self.rep.values()) if i else False

    # ---------- atender ----------
    def mirar(self, u):
        """Cada quien ve la pantalla cuando puede: no hay aviso que le llegue."""
        if not self.turno(u):
            return self.en(self.t + self.r.uniform(15, 35) * MIN, self.mirar, u)
        self.en(max(self.t + self.r.expovariate(1 / 11) * MIN, self.t + 2 * MIN, self.libre[u]), self.mirar, u)
        if self.libre[u] > self.t:
            return
        mias = EQUIPO[u][1]
        filas = [f for f in self.pantalla(u, "Pendiente")
                 if f["tipo"] in mias and f["id"] in self.rep and self.rep[f["id"]].get("espera", self.t) <= self.t
                 and not self.rep[f["id"]].get("tomado")]
        if not filas:
            return
        f = min(filas, key=lambda f: ({"Alta": 0, "Media": 1, "Baja": 2}[f["prioridad"]], f["fecha"]))
        self.empezar(u, f)

    def empezar(self, u, f):
        rid, L = f["id"], self.rep[f["id"]]
        m = L["m"]
        L["tomado"] = u
        self.editar(u, rid, "estado", "En proceso")
        mal_tipo, mal_area = f["tipo"] != m["tipo"], m["area"] != f["area"] and m["area"] != M.SE
        if mal_tipo and m["tipo"] not in EQUIPO[u][1]:                           # llegó quien no era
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
            dur = min(300, self.r.lognormvariate(0, .5) * DURACION[m["tipo"]])
        L["inicio"] = L["inicio"] or self.t
        fin = self.t + (extra + dur) * MIN
        self.libre[u] = fin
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

    def pausar(self, u, rid):
        self.rep[rid].update(tomado=None, espera=self.t + timedelta(hours=self.r.uniform(16, 26)))
        self.libre[u] = self.t
        self.editar(u, rid, "estado", "Pendiente")

    def terminar(self, u, rid, mal_area):
        L = self.rep[rid]
        L["fin"], L["tomado"], L["quien"] = self.t, None, u
        if mal_area and L["m"]["area"] in self.conocidos("area"):
            self.editar(u, rid, "area", L["m"]["area"])
        self.editar(u, rid, "estado", "Atendido")
        if self.r.random() < .04:
            self.en(self.t + timedelta(hours=self.r.uniform(2, 20)), self.reabrir, rid)

    def reabrir(self, rid):
        if not self.turno("coord"):
            return self.en(self.t + 40 * MIN, self.reabrir, rid)
        self.x["reabiertos"] += 1
        self.rep[rid]["reabierto"] = True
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
        for u in list(EQUIPO)[1:]:
            self.claves[u] = self.c["coord"].post("/api/usuarios", json={"nombre": u.capitalize(), "usuario": u, "rol": "equipo"}).json()["clave_temporal"]
            self.c[u].post("/api/sesion", json={"usuario": u, "clave": self.claves[u]})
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
            except (Caido, httpx.TransportError):                                # sin sistema: se intenta más tarde
                self.x["intentos_con_el_sistema_caido"] += 1
                if fn not in (self.mirar, self.revisar):                         # esas dos ya se volvieron a agendar solas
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
            "aprender": self.aprender, "segundos_reales": round(segundos, 1), "enviados": len(msgs), "x": self.x, "codigos": self.codigos,
            "lat": {k: v for k, v in self.lat.items()}, "bitacora": self.bit, "perdidos": self.perdidos, "excel": self.excel_res,
            "arranques": self.s.arranques, "memoria_mb": self.s.memoria_mb(), "piloto_s": self.piloto_s, "piloto": c.get("/api/piloto").json(), "bitacora_piloto":
            json.loads((self.s.carpeta / "bitacora.json").read_text())["eventos"], "informes": informes,
            "respaldos": sorted(p.name for p in (self.s.carpeta / "respaldos").glob("*.db")), "kpi": tab["kpi"], "filas": filas,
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
    a.add_argument("--puerto", type=int, default=9501)
    a.add_argument("--carpeta", default=str(SALIDA / "operacion"))
    a = a.parse_args()
    Operacion(Path(a.carpeta), a.puerto, not a.sin_aprender).correr()

"""Pruebas de resistencia sobre el sistema real: qué pasa cuando las cosas salen mal o llegan de golpe.

Cada prueba parte de la base que dejó operacion.py (dos semanas de reportes) y deja su resultado en
resultados/resistencia.json.    Uso:  python resistencia.py [prueba …]
"""
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import httpx

import mensajes as M
from comun import AQUI, SALIDA, TOKEN, Sistema, aceptar, firmado, pct


def base():
    """La operación de la que se parte (se busca al usarla: correr.py la crea primero)."""
    return Path(os.environ["SIM_BASE"]) if os.getenv("SIM_BASE") else next(p for p in (SALIDA / "falta0", SALIDA / "operacion") if (p / "operacion.json").exists())


COORD = {"usuario": "coord", "clave": "clave-de-prueba-9"}
WA = "/api/webhook/whatsapp"


def preparar(nombre, puerto, **env) -> Sistema:
    d = SALIDA / "r" / nombre
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    for f in ("reportes.db", "secreto.key"):
        shutil.copy(base() / f, d / f)
    return Sistema(d, puerto, **env)


def entrar(s, usuario=COORD):
    c = s.cliente()
    c.post("/api/sesion", json=usuario)
    return c


def wa(texto, i, tel="5215555550100"):
    return {"entry": [{"changes": [{"value": {"contacts": [], "messages": [
        {"from": tel, "id": f"wamid.{i}", "type": "text", "text": {"body": texto}}]}}]}]}


def avalancha():
    """300 mensajes a la vez (20 envíos simultáneos) con 10 pantallas abiertas; y otra vez mientras la red se entrena."""
    s = preparar("avalancha", 9511)
    s.arrancar()
    out = {}
    try:
        for fase in ("normal", "aprendiendo"):
            r = random.Random(fase)
            antes, fin = s.sql("SELECT COUNT(*) n FROM reportes")[0]["n"], threading.Event()
            lat, pant, sacadas, cod = [], [], [], Counter()
            c = entrar(s)
            if fase == "aprendiendo":
                c.post("/api/modelo/reentrenar")
                time.sleep(1)

            def enviar(i):
                with s.cliente() as x:
                    t = time.perf_counter()
                    q = x.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": f"{M.uno(random.Random(i))['texto']} #{fase}{i}", "canal": "Correo"})
                    lat.append((time.perf_counter() - t) * 1000)
                    cod[q.status_code] += 1

            def mirar():
                x, v = entrar(s), None
                while not fin.is_set():
                    t = time.perf_counter()
                    q = x.get("/api/version")
                    if q.status_code != 200:                       # la sacó de su sesión o falló: se anota y vuelve a entrar
                        sacadas.append(q.status_code)
                        x = entrar(s)
                        continue
                    n = q.json()["version"]
                    if n != v:
                        x.get("/api/tablero")
                    v = n
                    pant.append((time.perf_counter() - t) * 1000)
                    fin.wait(2 + r.random())
            hs = [threading.Thread(target=mirar) for _ in range(10)]
            [h.start() for h in hs]
            t0 = time.time()
            with ThreadPoolExecutor(20) as ex:
                list(ex.map(enviar, range(300)))
            seg = time.time() - t0
            fin.set()
            [h.join() for h in hs]
            guardados = s.sql("SELECT COUNT(*) n FROM reportes")[0]["n"] - antes
            unicos = s.sql("SELECT COUNT(DISTINCT mensaje) n FROM reportes WHERE mensaje LIKE ?", f"%#{fase}%")[0]["n"]
            out[fase] = {"enviados": 300, "guardados": guardados, "unicos": unicos, "segundos": round(seg, 1), "por_segundo": round(300 / seg, 1),
                         "mediana_ms": pct(lat, .5), "p95_ms": pct(lat, .95), "max_ms": pct(lat, 1), "pantalla_mediana_ms": pct(pant, .5),
                         "pantalla_p95_ms": pct(pant, .95), "codigos": cod, "pantallas_con_error": len(sacadas), "seguia_entrenando": c.get("/api/version").json()["entrenando"]}
        out["memoria_mb"] = s.memoria_mb()
    finally:
        s.apagar()
    return out


def medianoche():
    """Los primeros mensajes de un día nuevo llegan al mismo tiempo: ¿se crea una sola hoja del día?"""
    s = preparar("medianoche", 9512)
    s.arrancar()
    dobles, ejemplos = 0, []
    try:
        with s.cliente() as c:
            for k in range(12):
                dia = f"2027-02-{k + 1:02d}"
                c.get(f"/sim/reloj?t={dia}T00:00:01")
                barrera = threading.Barrier(8)

                def enviar(i):
                    with s.cliente() as x:
                        x.get("/api/salud")
                        barrera.wait()
                        x.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": f"falta garrafón {i}", "canal": "Correo"})
                with ThreadPoolExecutor(8) as ex:
                    list(ex.map(enviar, range(8)))
                hs = s.sql("SELECT nombre, (SELECT COUNT(*) FROM reportes WHERE tabla_id=tablas.id) n FROM tablas WHERE fecha=? AND dueno_id IS NULL", dia)
                if len(hs) > 1:
                    dobles += 1
                    ejemplos.append([f"{h['nombre']} ({h['n']} reportes)" for h in hs])
    finally:
        s.apagar()
    return {"dias": 12, "dias_con_hoja_repetida": dobles, "ejemplos": ejemplos[:3]}


def corte():
    """Se corta la luz mientras se guardan mensajes, 6 veces seguidas: ¿se pierde o se daña algo?"""
    s = preparar("corte", 9513)
    antes = {f["id"] for f in s.sql("SELECT id FROM reportes")}
    confirmados, arranques = [], []
    for ronda in range(6):
        arranques.append(s.arrancar())
        alto = threading.Event()

        def enviar(h):
            i = 0
            with s.cliente() as x:
                while not alto.is_set():
                    try:
                        q = x.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": f"corte {ronda}-{h}-{i} falta garrafón", "canal": "Correo"})
                        if q.status_code == 200:
                            confirmados.append(f"corte {ronda}-{h}-{i} falta garrafón")
                    except httpx.HTTPError:
                        return
                    i += 1
        hs = [threading.Thread(target=enviar, args=(h,)) for h in range(6)]
        [h.start() for h in hs]
        time.sleep(1.2 + ronda * .13)
        s.matar()
        alto.set()
        [h.join() for h in hs]
    s.arrancar()
    ids, textos = {f["id"] for f in s.sql("SELECT id FROM reportes")}, {f["mensaje"] for f in s.sql("SELECT mensaje FROM reportes")}
    out = {"cortes": 6, "confirmados": len(confirmados), "perdidos": len(set(confirmados) - textos), "anteriores_perdidos": len(antes - ids),
           "integridad": s.sql("PRAGMA integrity_check")[0]["integrity_check"],
           "sin_historial": s.sql("SELECT COUNT(*) n FROM reportes WHERE id NOT IN (SELECT reporte_id FROM historial)")[0]["n"], "arranque_s": pct(arranques, .5)}
    s.apagar()
    return out


def repetidos():
    """WhatsApp y Make reenvían si no reciben respuesta a tiempo: el mismo aviso, con el mismo número de mensaje."""
    s = preparar("repetidos", 9514)
    s.arrancar()
    with s.cliente() as c:
        a = s.sql("SELECT COUNT(*) n FROM reportes")[0]["n"]
        for _ in range(3):
            c.post(WA, **firmado(wa("se fue la luz en la entrada", "MISMO")))
        b = s.sql("SELECT COUNT(*) n FROM reportes")[0]["n"]
        sin_firma = c.post(WA, json=wa("mensaje falso de un desconocido", "X")).status_code
    s.apagar()
    s2 = preparar("repetidos2", 9514)
    del s2.env["APP_TOKEN_ENTRADA"]
    s2.arrancar()
    with s2.cliente() as c:
        abierta = c.post("/api/mensajes", json={"texto": "cualquiera puede mandar esto"}).status_code
    s2.apagar()
    return {"enviado_veces": 3, "reportes_creados": b - a, "webhook_acepta_sin_firma": sin_firma == 200, "entrada_abierta_sin_token": abierta == 200}


def simultaneos():
    """Dos personas toman o corrigen el mismo reporte a la vez; y alguien ajeno intenta cerrar uno de otra hoja."""
    s = preparar("simultaneos", 9515)
    s.arrancar()
    c = entrar(s)
    us = []
    for u in ("uno", "dos"):
        k = aceptar(s.cliente(), c.post("/api/usuarios", json={"nombre": u, "usuario": "sim" + u, "rol": "equipo"}).json()["enlace"])
        us.append(entrar(s, {"usuario": "sim" + u, "clave": k}))
    avisados = dobles = 0
    for i in range(15):
        rid = c.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": f"Rampa rota {i}, urge", "canal": "Correo"}).json()["id"]
        c.post(f"/api/reportes/{rid}/confirmar")
        with ThreadPoolExecutor(2) as ex:
            rs = list(ex.map(lambda x: x.patch(f"/api/reportes/{rid}", json={"campo": "estado", "valor": "En proceso"}), us))
        avisados += any(r.status_code != 200 for r in rs)
        dobles += sum(h["destino"] == "En proceso" for h in c.get(f"/api/reportes/{rid}/historial").json()) > 1
    pisados = 0
    for i in range(10):                                     # una persona abre el mensaje, otra lo cambia, la primera guarda lo suyo
        a, b = us
        a.patch(f"/api/reportes/{rid}", json={"campo": "mensaje", "valor": f"dato importante {i}"})
        pisados += b.patch(f"/api/reportes/{rid}", json={"campo": "mensaje", "valor": "texto viejo", "antes": "lo que veía en su pantalla"}).status_code == 200
    propio = us[0].post("/api/ingresar", json={"texto": "hay basura en la entrada", "canal": "Radio"}).json()["id"]
    c.post(f"/api/reportes/{propio}/asignar", json={"usuario_id": us[0].get("/api/yo").json()["id"]})       # a quien se le asigna sí puede: que no sea la otra
    ajeno = us[1].patch(f"/api/reportes/{propio}", json={"campo": "estado", "valor": "Atendido"}).status_code
    dos = c.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": "asdf qwer", "canal": "Correo"}).json()
    x = us[0].patch(f"/api/reportes/{dos['id']}", json={"campo": "tipo", "valor": "Limpieza"}).json()
    s.apagar()
    return {"intentos": 15, "avisados": avisados, "inicio_doble_en_historial": dobles, "pisados_sin_aviso": pisados, "ajeno_no_puede_cerrar": ajeno == 403,
            "sale_de_revision_con_un_solo_dato": [dos["estado"], x["estado"], x["area"], x["persona"]]}


def raros():
    """Lo que nadie debería mandar, pero alguien manda."""
    s = preparar("raros", 9516)
    s.arrancar()
    h, res = {"X-Token": TOKEN, "Connection": "close"}, {}
    casos = {"vacío": {"texto": ""}, "solo espacios": {"texto": "   "}, "solo emojis": {"texto": "😡😡😡"}, "50 mil letras": {"texto": "agua " * 10000},
             "código en el mensaje": {"texto": "<img src=x onerror=alert(1)>'; DROP TABLE reportes;--"}, "otro idioma": {"texto": "There is a water leak in the main hall"},
             "carácter nulo": {"texto": "falta agua\x00 aquí"}, "canal inventado": {"texto": "falta agua", "canal": "Paloma"}, "medio emoji": '{"texto":"falta agua \\ud83d"}',
             "sin texto": {"canal": "Correo"}, "número en vez de texto": {"texto": 123}, "no es JSON": "hola"}
    with s.cliente() as c:
        for k, v in casos.items():
            q = c.post("/api/mensajes", headers={**h, "Content-Type": "application/json"}, content=v if isinstance(v, str) else json.dumps(v))
            res[k] = q.status_code
        for k, v in {"WhatsApp vacío": "", "WhatsApp con otra forma": '{"entry":[{"changes":[{"value":{"messages":[{"type":"text"}]}}]}]}',
                     "WhatsApp con mensaje en blanco": json.dumps(wa("  ", 1)), "WhatsApp: lista en vez de objeto": "[]"}.items():
            f = firmado(v)
            res[k] = c.post(WA, content=f["content"], headers={**f["headers"], "Connection": "close"}).status_code
        adm = entrar(s)
        adm.headers["Connection"] = "close"
        for k, (met, ruta, cuerpo) in {"fecha imposible": ("PATCH", "/api/reportes/1", {"campo": "fecha", "valor": "31/02/2026"}),
                                       "fecha del año 9999": ("PATCH", "/api/reportes/1", {"campo": "fecha", "valor": "9999-12-31"}),
                                       "reporte que no existe": ("PATCH", "/api/reportes/999999", {"campo": "tipo", "valor": "Evento"}),
                                       "número gigante": ("GET", "/api/reportes/99999999999999999999", None)}.items():
            res[k] = adm.request(met, ruta, json=cuerpo).status_code
        # alguien se equivoca de contraseña 5 veces en la misma oficina (misma dirección de internet)
        for _ in range(5):
            c.post("/api/sesion", json={"usuario": "recep1", "clave": "mal"})
        otra = s.cliente().post("/api/sesion", json=COORD).status_code
    s.apagar()
    return {"casos": res, "fallas_500": [k for k, v in res.items() if v >= 500], "bloqueo_afecta_a_toda_la_oficina": otra != 200}


def veneno():
    """Un solo dato raro ya guardado: ¿descompone el tablero, las descargas o el informe de la noche para todos?"""
    out = {}
    casos = {"carácter invisible (copiado de un PDF)": "falta agua\x0b en la entrada", "código dentro del mensaje": "<b>hola</b> <img src=x> & </para>",
             "empieza con =": '=HYPERLINK("http://malo.example","clic")', "50 mil letras": "agua " * 10000, "fecha del año 9999": None, "fecha del año 0001": None}

    def probar(i, k, texto):
        s = preparar(f"veneno{i}", 9530 + i)
        s.arrancar()
        c = entrar(s)
        c.headers["Connection"] = "close"
        q = c.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": texto or "falta garrafón", "canal": "Correo"})
        if texto is None:
            c.patch(f"/api/reportes/{q.json()['id']}", json={"campo": "fecha", "valor": "9999-12-31" if "9999" in k else "0001-01-01"})
        res = {n: c.get(ruta, timeout=120).status_code for n, ruta in (("tablero", "/api/tablero"), ("Excel", "/api/exportar/xlsx"), ("PDF", "/api/exportar/pdf"),
                                                                       ("Word", "/api/exportar/docx"), ("CSV", "/api/exportar/csv"))}
        c.get("/sim/reloj?t=" + time.strftime("%Y-%m-%dT20:00:30"))
        c.get("/sim/piloto", timeout=120)
        ev = json.loads((s.carpeta / "bitacora.json").read_text(encoding="utf-8"))["eventos"]
        res["informe de la noche"] = 500 if any(e["tipo"] == "error" for e in ev) else 200
        out[k] = {"guardado": q.status_code, "rompe": [n for n, v in res.items() if v != 200]}
        if "=" in k:
            cs = c.get("/api/exportar/csv").text
            out[k]["llega_como_formula_al_csv"] = '"=HYPERLINK' in cs or ",=HYPERLINK" in cs
        s.apagar()
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda x: probar(x[0], *x[1]), enumerate(casos.items())))
    return out


def sesiones():
    """La misma mezcla, medida donde duele: ¿a alguien se le puede reconocer como otra persona?"""
    codigo = """
import sys, threading, time
sys.path.insert(0, '../app')
from sistema import cuentas, db
c = cuentas.Cuentas(db.DB()); n = [0, 0, 0]
def f(uid):
    t = time.time()
    while time.time() - t < 12:
        n[0] += 1
        try: u = c.por_id(uid)
        except Exception: u = None
        n[1] += bool(u and u['id'] != uid); n[2] += not u
hs = [threading.Thread(target=f, args=(u['id'],)) for u in c.listar()[:8]]
[h.start() for h in hs]; [h.join() for h in hs]
print(*n)"""
    s = preparar("sesiones", 9520)
    n, otra, nadie = map(int, subprocess.run([sys.executable, "-c", codigo], cwd=AQUI, env=s.env, capture_output=True, text=True, check=True).stdout.split())
    return {"lecturas": n, "otra_cuenta": otra, "vacias": nadie}


def reparto():
    """90 mensajes a la vez con el equipo completo: ¿queda parejo? Y si alguien falta: ¿se le queda algo?"""
    s = preparar("reparto", 9521)
    s.arrancar()
    c = entrar(s)
    c.get("/sim/reloj?t=2026-12-14T12:30:00")
    c.post("/api/sesion", json=COORD)
    for f in s.sql("SELECT id FROM reportes WHERE estado NOT IN ('Atendido','Cancelado')"):
        c.patch(f"/api/reportes/{f['id']}", json={"campo": "estado", "valor": "Cancelado"})
    r = random.Random(12)
    frases = [m["texto"] for m in (M.uno(r) for _ in range(400)) if m["tipo"] != "Otro" and m["prioridad"] == "Media"][:90]

    def enviar(x):
        with s.cliente() as k:
            k.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": f"{x[1]} #{x[0]}", "canal": "Correo"})
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(enviar, enumerate(frases)))
    carga = lambda: {p["nombre"]: p["abiertos"] for p in c.get("/api/equipo").json()}                       # noqa: E731
    sin = lambda: s.sql("SELECT COUNT(*) n FROM reportes WHERE asignado_id IS NULL AND estado NOT IN ('Atendido','Cancelado')")[0]["n"]      # noqa: E731
    antes, huerfanos = carga(), sin()
    p = next(p for p in c.get("/api/equipo").json() if p["nombre"] == "Mant2")
    t = time.perf_counter()
    m = c.patch(f"/api/equipo/{p['id']}", json={"ausente": True}).json()["movidos"]
    ms = round((time.perf_counter() - t) * 1000)
    out = {"mensajes": len(frases), "sin_responsable": huerfanos, "carga": antes, "al_faltar_mant2": {"movidos": m["de_ausentes"], "se_le_quedaron": carga()["Mant2"], "sin_responsable": sin(), "ms": ms}}
    s.apagar()
    return out


def mezcla():
    """Varias personas usando el sistema en el mismo instante: ¿cada quien recibe lo suyo?"""
    s = preparar("mezcla", 9519)
    s.arrancar()
    adm = entrar(s)
    adm.headers["Connection"] = "close"                      # tras un error 500 el servidor cierra la conexión
    cs = [(1, adm)]
    for i in range(7):
        n = f"mez{i}"
        u = adm.post("/api/usuarios", json={"nombre": n, "usuario": n, "rol": "equipo"}).json()
        cs.append((u["usuario"]["id"], entrar(s, {"usuario": n, "clave": aceptar(s.cliente(), u["enlace"])})))
        cs[-1][1].headers["Connection"] = "close"
    ids = [f["id"] for f in s.sql("SELECT id FROM reportes")]
    out = {}
    for personas in (2, 4, 8):
        cuenta, ejemplos, candado = Counter(), [], threading.Lock()

        def usar(par):
            uid, c = par
            r = random.Random(uid)
            for _ in range(240):
                rid = r.choice(ids)
                q = c.get(f"/api/reportes/{rid}")
                y = c.get("/api/yo")
                with candado:
                    cuenta["consultas"] += 2
                    cuenta["con_error"] += (q.status_code != 200) + (y.status_code != 200)
                    if q.status_code == 200 and q.json().get("id") != rid:
                        cuenta["reporte_equivocado"] += 1
                    if y.status_code == 200 and y.json().get("id") != uid:
                        cuenta["cuenta_equivocada"] += 1
                        ejemplos.append(f"cuenta {uid} recibió los datos de {y.json().get('nombre')!r}")
                    if 401 in (q.status_code, y.status_code):
                        cuenta["sacado_de_la_sesion"] += 1
        with ThreadPoolExecutor(personas) as ex:
            list(ex.map(usar, cs[:personas]))
        out[f"{personas} personas"] = {**cuenta, "ejemplos": ejemplos[:3]}
    out["errores_en_registro"] = Counter(x.strip()[:110] for x in (s.carpeta / "servidor.log").read_text().splitlines() if "Error" in x and not x.startswith(" ")).most_common(5)
    s.apagar()
    return out


def futuro():
    """Cómo respondería el sistema con meses de uso: 2 mil, 10 mil y 30 mil reportes (≈2, 11 y 33 meses a este ritmo)."""
    out = {}
    for n in (2000, 10000, 30000):
        s = preparar(f"futuro{n}", 9540 + len(out))
        cx = sqlite3.connect(s.bd)
        cx.row_factory = sqlite3.Row
        base = [dict(f) for f in cx.execute("SELECT * FROM reportes")]
        hist = {}
        for f in cx.execute("SELECT * FROM historial ORDER BY id"):
            hist.setdefault(f["reporte_id"], []).append(dict(f))
        rid, hoy = max(f["id"] for f in base), datetime.strptime("2026-12-13 12:00:00", "%Y-%m-%d %H:%M:%S")
        filas, hs, paso = [], [], 14
        while len(base) + len(filas) < n:
            for f in base:
                rid += 1
                d = timedelta(days=paso)
                g = {**f, "id": rid, "fecha": str(datetime.fromisoformat(f["fecha"]) - d), "estado": "Atendido", "revisar": 0, **({"externo_id": None} if "externo_id" in f else {})}
                filas.append(tuple(g.values()))
                hs += [(rid, str(datetime.fromisoformat(h["fecha"]) - d), h["origen"], h["destino"], h["evento"], h["usuario"]) for h in hist.get(f["id"], [])]
            paso += 14
        cx.executemany(f"INSERT INTO reportes({','.join(base[0])}) VALUES({','.join('?' * len(base[0]))})", filas)
        cx.executemany("INSERT INTO historial(reporte_id,fecha,origen,destino,evento,usuario) VALUES(?,?,?,?,?,?)", hs)
        cx.commit()
        cx.close()
        s.arrancar()
        c = entrar(s)
        c.get(f"/sim/reloj?t={hoy:%Y-%m-%dT%H:%M:%S}")
        c.post("/api/sesion", json=COORD)
        o = {}
        for k, ruta, veces in (("tablero", "/api/tablero", 3), ("lista", "/api/reportes", 3), ("ver_uno", "/api/reportes/5", 5), ("excel", "/api/exportar/xlsx", 1)):
            ts = []
            for _ in range(veces):
                t = time.perf_counter()
                q = c.get(ruta, timeout=180)
                ts.append((time.perf_counter() - t) * 1000)
            o[k] = {"ms": pct(ts, .5), "kb": round(int(q.headers.get("content-length", len(q.content))) / 1024), "codigo": q.status_code}
        t = time.perf_counter()
        c.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": "falta garrafón", "canal": "Correo"})
        o["registrar_ms"] = round((time.perf_counter() - t) * 1000)
        o["memoria_mb"], o["bd_mb"] = s.memoria_mb(), round(s.bd.stat().st_size / 1e6, 1)
        out[str(n)] = o
        s.apagar()
    return out


def coherencia():
    """Una urgencia de ayer sigue abierta y hoy ya hubo movimiento: ¿el resumen de «hoy» dice que no queda ninguna?"""
    s = preparar("coherencia", 9522)
    s.arrancar()
    c = entrar(s)
    for t, texto in (("2026-12-14T17:00:00", "urge, hay humo en el H"), ("2026-12-15T09:00:00", "falta un garrafón en puerta 1")):
        c.get(f"/sim/reloj?t={t}")
        c.post("/api/sesion", json=COORD)
        c.post("/api/mensajes", headers={"X-Token": TOKEN}, json={"texto": texto, "canal": "Correo"})
    frases = c.get("/api/tablero").json()["resumen_hoy"]
    abiertos = s.sql("SELECT COUNT(*) n FROM reportes WHERE prioridad='Alta' AND estado NOT IN ('Atendido','Cancelado')")[0]["n"]
    s.apagar()
    return {"urgentes_abiertos": abiertos, "niega_urgentes_de_ayer": abiertos > 0 and any("No quedan reportes urgentes sin" in x for x in frases), "dice": [x for x in frases if "urgente" in x]}


PRUEBAS = {f.__name__: f for f in (reparto, coherencia, avalancha, medianoche, corte, repetidos, simultaneos, mezcla, sesiones, raros, veneno, futuro)}

if __name__ == "__main__":
    destino = SALIDA / "resistencia.json"
    for k in sys.argv[1:] or PRUEBAS:
        t0 = time.time()
        try:
            res = PRUEBAS[k]()
        except Exception as e:  # noqa: BLE001 — una prueba rota no debe esconder las demás
            res = {"error_de_la_prueba": repr(e)}
        for s in Sistema.vivos:
            s.apagar()
        res["_segundos"] = round(time.time() - t0, 1)
        todo = json.loads(destino.read_text(encoding="utf-8")) if destino.exists() else {}
        destino.write_text(json.dumps({**todo, k: res}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(k, json.dumps(res, ensure_ascii=False)[:1500], flush=True)

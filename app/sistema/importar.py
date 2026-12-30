"""Leer un Excel (.xlsx) o CSV para continuar con esa tabla.

Sirve con los archivos que descarga el propio sistema y también con tablas hechas a mano:
reconoce las columnas por su nombre ("Mensaje", "Tipo de reporte", "Área", "Fecha/hora"…).

Dos formas de usarlo:
  - continuar: las filas que ya existen (mismo ID y mismo mensaje) se ACTUALIZAN con lo que se
    cambió en el Excel; las demás se agregan.
  - nueva:     todas las filas entran como reportes nuevos en una tabla nueva.
"""
import csv
import io
import re
import unicodedata
import zipfile
from collections import Counter
from datetime import date, datetime, time
from pathlib import Path

from . import automata
from .catalogos import CAMPOS_IA, CANALES, NOMBRE_BUCKET
from .db import nombre_del_dia
from .servicio import leer_fecha

MAX_BYTES = 10 * 1024 * 1024
MAX_DESCOMPRIMIDO = 150 * 1024 * 1024
MAX_FILAS = 20000


class ErrorImportar(ValueError):
    pass


def _norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


SINONIMOS = {
    "id": ["id", "folio", "no", "num", "numero"],
    "fecha": ["fecha hora", "fecha y hora", "fecha", "recibido", "llego", "fecha de reporte"],
    "dia": ["dia"],
    "hora": ["hora"],
    "canal": ["canal", "medio", "via"],
    "remitente": ["remitente", "enviado por", "contacto", "de"],
    "mensaje": ["mensaje original", "mensaje", "reporte", "descripcion", "texto", "que paso", "detalle"],
    "tipo": ["tipo de reporte", "tipo", "categoria"],
    "area": ["area", "lugar", "zona", "donde", "ubicacion"],
    "persona": ["persona", "reporto", "quien reporta", "reportado por", "quien reporto"],
    "prioridad": ["prioridad", "urgencia"],
    "estado": ["estado", "estatus", "status"],
    "revisar": ["revisar", "por revisar"],
    "bucket": ["bucket", "bandeja"],
    "solucion": ["solucion", "que se hizo"],
}
NOMBRES = {"id": "ID", "fecha": "Fecha/hora", "dia": "Día", "hora": "Hora", "canal": "Canal", "remitente": "Remitente",
           "mensaje": "Mensaje", "tipo": "Tipo", "area": "Área", "persona": "Persona", "prioridad": "Prioridad",
           "estado": "Estado", "revisar": "Revisar", "bucket": "Bandeja", "solucion": "Solución"}
_INDICE = {_norm(s): k for k, ss in SINONIMOS.items() for s in ss}


def _texto(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    v = str(v).strip()
    return v[1:] if re.match(r"'\s*[=+\-@]", v) else v          # el apóstrofo que pone la descarga CSV


def _catalogo(campo, valor, listas=None):
    """Busca el valor en el catálogo sin importar mayúsculas ni acentos."""
    opciones = (listas or CAMPOS_IA).get(campo) or (CANALES if campo == "canal" else automata.ESTADOS if campo == "estado" else [])
    n = _norm(valor)
    return next((o for o in opciones if _norm(o) == n), "")


def _mapear(encabezados) -> dict[int, str]:
    m = {}
    for i, h in enumerate(encabezados):
        k = _INDICE.get(_norm(h))
        if k and k not in m.values():
            m[i] = k
    return m


def _filas_a_dicts(tabla: list[list]) -> tuple[list[dict], list[str]]:
    """Encuentra la fila de encabezados (la primera que tiene una columna de mensaje)."""
    for j, fila in enumerate(tabla[:15]):
        m = _mapear(fila)
        if "mensaje" in m.values():
            salida = []
            for k, fila_datos in enumerate(tabla[j + 1:j + 1 + MAX_FILAS], start=j + 2):
                d = {campo: fila_datos[i] if i < len(fila_datos) else None for i, campo in m.items()}
                if not _texto(d.get("mensaje")):
                    continue
                d["_fila"] = k
                salida.append(d)
            return salida, [NOMBRES[c] for c in m.values()]
    raise ErrorImportar("No encontré una columna de mensaje. La tabla necesita al menos una columna "
                        "llamada «Mensaje» (o «Mensaje original», «Reporte», «Descripción»).")


def _revisar_zip(datos: bytes):
    """Un archivo de pocos KB puede inflarse a varios GB y tirar el servidor: se mira el tamaño real antes de abrirlo."""
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            partes = z.infolist()
    except (zipfile.BadZipFile, ValueError, OSError):
        raise ErrorImportar("No pude abrir el Excel. ¿Está dañado o protegido con contraseña?") from None
    if len(partes) > 2000 or sum(p.file_size for p in partes) > MAX_DESCOMPRIMIDO:
        raise ErrorImportar("Ese Excel es demasiado grande por dentro. Divídelo en partes más pequeñas.")


def leer(nombre: str, datos: bytes, listas: dict | None = None) -> tuple[list[dict], dict]:
    if len(datos) > MAX_BYTES:
        raise ErrorImportar("El archivo pesa más de 10 MB.")
    ext = Path(nombre or "").suffix.lower()
    info = {"archivo": Path(nombre or "archivo").name}
    if ext in (".xlsx", ".xlsm") or datos[:2] == b"PK":
        from openpyxl import load_workbook
        _revisar_zip(datos)
        try:
            wb = load_workbook(io.BytesIO(datos), read_only=True, data_only=True)
        except Exception:  # noqa: BLE001
            raise ErrorImportar("No pude abrir el Excel. ¿Está dañado o protegido con contraseña?") from None
        hojas = sorted(wb.worksheets, key=lambda w: (w.title != "Reportes", w.title != "Pendientes"))
        ultimo_error = None
        for ws in hojas:
            tabla = [list(f) for f in ws.iter_rows(max_row=MAX_FILAS + 20, values_only=True)]
            try:
                filas, cols = _filas_a_dicts(tabla)
                info.update(hoja=ws.title, columnas=cols)
                return [_limpiar(f, listas) for f in filas], info
            except ErrorImportar as e:
                ultimo_error = e
        raise ultimo_error or ErrorImportar("El Excel está vacío.")
    if ext in (".csv", ".txt", ".tsv") or not ext:
        try:
            texto = datos.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = datos.decode("latin-1")
        try:
            dialecto = csv.Sniffer().sniff(texto[:5000], delimiters=",;\t")
        except csv.Error:
            dialecto = csv.excel
        filas, cols = _filas_a_dicts(list(csv.reader(io.StringIO(texto), dialecto)))
        info.update(hoja="CSV", columnas=cols)
        return [_limpiar(f, listas) for f in filas], info
    raise ErrorImportar("Solo puedo leer archivos de Excel (.xlsx) o CSV.")


def _limpiar(f: dict, listas: dict | None = None) -> dict:
    d = {"_fila": f["_fila"], "mensaje": _texto(f.get("mensaje"))}
    idv = _texto(f.get("id"))
    d["id"] = int(idv) if idv.isdigit() else None
    fecha = f.get("fecha")
    if isinstance(fecha, datetime):
        d["fecha"] = fecha.strftime("%Y-%m-%d %H:%M:%S")
    elif fecha:
        d["fecha"] = _texto(fecha)
    elif f.get("dia"):
        dia, hora = f.get("dia"), f.get("hora")
        dia_t = dia.strftime("%Y-%m-%d") if isinstance(dia, (date, datetime)) else _texto(dia)
        hora_t = hora.strftime("%H:%M:%S") if isinstance(hora, (time, datetime)) else _texto(hora)
        d["fecha"] = f"{dia_t} {hora_t}".strip()
    for k in ("canal", "tipo", "area", "persona", "prioridad", "estado"):
        if f.get(k) not in (None, ""):
            d[k] = _catalogo(k, _texto(f[k]), listas) or None
            if d[k] is None:
                d.setdefault("_fuera", []).append(f"{NOMBRES[k]}: «{_texto(f[k])}»")
    if f.get("remitente") not in (None, ""):
        d["remitente"] = _texto(f["remitente"])
    if f.get("solucion") not in (None, ""):
        d["solucion"] = _texto(f["solucion"])
    if f.get("revisar") not in (None, ""):
        d["revisar"] = _texto(f["revisar"])
    if f.get("bucket") not in (None, ""):
        b = _norm(f["bucket"])
        d["bucket"] = next((i for i, n in NOMBRE_BUCKET.items() if _norm(n) == b or i == b), None)
    return d


def _existente(db, f):
    if not f.get("id"):
        return None
    r = db.obtener(f["id"])
    return r if r and _norm(r["mensaje"]) == _norm(f["mensaje"]) else None


def _dia_dominante(filas) -> str:
    """El día con más filas, con cualquiera de las formas de escribir la fecha; si no hay, hoy."""
    dias = Counter()
    for f in filas:
        try:
            dias[leer_fecha(f["fecha"])[:10]] += 1
        except (KeyError, ValueError):
            pass
    return dias.most_common(1)[0][0] if dias else datetime.now().strftime("%Y-%m-%d")


def vista_previa(db, filas: list[dict], info: dict) -> dict:
    existentes = [f for f in filas if _existente(db, f)]
    tablas = Counter(_existente(db, f)["tabla_id"] for f in existentes)
    dia = _dia_dominante(filas)
    tabla_sug = db.tabla(tablas.most_common(1)[0][0]) if tablas else None
    fuera = [f"Fila {f['_fila']}: " + ", ".join(f["_fuera"]) for f in filas if f.get("_fuera")]
    return {**info, "filas": len(filas), "existentes": len(existentes), "nuevas": len(filas) - len(existentes),
            "dia": dia, "nombre_sugerido": nombre_del_dia(dia),
            "tabla_existente": {"id": tabla_sug["id"], "nombre": tabla_sug["nombre"]} if tabla_sug else None,
            "fuera_de_catalogo": fuera[:20], "modo_sugerido": "continuar" if existentes else "nueva"}


def aplicar(svc, filas: list[dict], modo: str, usuario: str, tabla_id: int | None = None, nombre: str = "",
            dueno_id: int | None = None, puede=lambda rid: (True, "")) -> dict:
    """`puede(id)` dice si quien importa puede cambiar ese reporte (y de quién es la hoja)."""
    db = svc.db
    quien = f"{usuario} (desde Excel)"
    if modo == "continuar" and not tabla_id:
        tablas = Counter(e["tabla_id"] for e in (_existente(db, f) for f in filas) if e and puede(e["id"])[0])
        tabla_id = tablas.most_common(1)[0][0] if tablas else None
    if not tabla_id or modo == "nueva":
        dia = _dia_dominante(filas)
        tabla_id = db.crear_tabla(dia, nombre or f"{nombre_del_dia(dia)} (importada)", usuario, "importada", dueno_id)
    res = {"tabla_id": tabla_id, "agregados": 0, "actualizados": 0, "sin_cambios": 0, "errores": []}
    for f in filas:
        try:
            r = _existente(db, f) if modo == "continuar" else None
            if r and not puede(r["id"])[0]:
                res["errores"].append({"fila": f["_fila"], "error": f"es de la hoja de {puede(r['id'])[1]}; no se cambió"})
                continue
            if r:
                cambio = False
                for k in ("tipo", "area", "persona", "prioridad", "canal", "remitente", "solucion", "estado"):
                    if f.get(k) and f[k] != r[k]:
                        try:
                            svc.editar(r["id"], k, f[k], quien)
                            cambio = True
                        except automata.TransicionInvalida as e:
                            res["errores"].append({"fila": f["_fila"], "error": str(e)})
                if f.get("fecha"):
                    try:
                        if leer_fecha(f["fecha"]) != r["fecha"]:
                            svc.editar(r["id"], "fecha", f["fecha"], quien)
                            cambio = True
                    except ValueError:
                        pass
                if f.get("bucket") and f["bucket"] != db.obtener(r["id"])["bucket"]:
                    svc.editar(r["id"], "bucket", f["bucket"], quien)
                    cambio = True
                res["actualizados" if cambio else "sin_cambios"] += 1
            else:
                svc.agregar(f, quien, tabla_id, evento="importar")
                res["agregados"] += 1
        except ValueError as e:
            res["errores"].append({"fila": f["_fila"], "error": str(e)})
    res["tabla"] = db.tabla(tabla_id)
    return res

"""Informe completo en Excel.

Hojas:
  Resumen          indicadores, resumen escrito, tablas por tipo/área/persona/bucket/canal/estado/día y gráficas
  Reportes         todos los reportes con tiempos de atención (tabla de Excel con filtros)
  Pendientes       lo que falta por atender, ordenado por prioridad (listo para imprimir)
  Historial        cada cambio de estado: quién, cuándo, de qué a qué
  Reglas           buckets, tiempos objetivo, estados y colores
  Acerca de la IA  cómo se clasificó y qué tan exacta es la red neuronal

Los números del Resumen son FÓRMULAS sobre la hoja Reportes: si alguien corrige una fila en
Excel, el resumen se recalcula solo.
"""
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from . import analitica
from .automata import ESTADOS, EVENTO_NOMBRE, TRANSICIONES
from .db import limpiar
from .catalogos import (AREAS, BUCKETS, CANALES, NOMBRE_BUCKET, PERSONAS, PRIORIDADES,
                        TIEMPO_OBJETIVO_MIN, TIPOS, UMBRAL_CONFIANZA)

F = "Arial"
VERDE, VERDE_OSC = "217346", "185C37"
CAB = PatternFill("solid", start_color=VERDE)
SUAVE = PatternFill("solid", start_color="E9F5EE")
NARANJA = PatternFill("solid", start_color="FCE4D6")
VERDE_OK = PatternFill("solid", start_color="E2EFDA")
ROJO_SUAVE = PatternFill("solid", start_color="F8D7DA")
LINEA = Side(style="thin", color="D4D4D4")
BORDE = Border(left=LINEA, right=LINEA, top=LINEA, bottom=LINEA)
fN = lambda **k: Font(name=F, **k)

# Columnas de la hoja Reportes: (clave, título, ancho, formato)
REP = [
    ("id", "ID", 7, None), ("dia", "Día", 11, "dd/mm/yyyy"), ("hora", "Hora", 8, "hh:mm"),
    ("canal", "Canal", 11, None), ("remitente", "Remitente", 20, None), ("mensaje", "Mensaje original", 48, None),
    ("tipo", "Tipo de reporte", 16, None), ("area", "Área", 17, None), ("persona", "Persona", 14, None),
    ("prioridad", "Prioridad", 10, None), ("bucket", "Bandeja", 16, None), ("estado", "Estado", 12, None),
    ("asignado", "Responsable", 16, None), ("solucion", "Solución", 30, None),
    ("revisar", "Revisar", 9, None), ("confianza", "Confianza IA", 11, "0%"), ("corregido", "Revisado por el equipo", 12, None),
    ("inicio_atencion", "Inicio de atención", 17, "dd/mm/yyyy hh:mm"), ("atendido_en", "Atendido en", 17, "dd/mm/yyyy hh:mm"),
    ("min_para_iniciar", "Minutos para iniciar", 11, "0"), ("min_para_resolver", "Minutos para resolver", 11, "0"),
    ("objetivo_min", "Tiempo objetivo (min)", 11, "0"), ("a_tiempo", "A tiempo", 11, None),
    ("hoja", "Hoja", 22, None),
]
L = {k: get_column_letter(i) for i, (k, *_) in enumerate(REP, 1)}


def _dt(s):
    try:
        return datetime.strptime(s, analitica.FMT) if s else None
    except ValueError:
        return None


def _cabecera(ws, fila, titulos, col=1):
    for j, t in enumerate(titulos):
        c = ws.cell(row=fila, column=col + j, value=t)
        c.font, c.fill, c.border = fN(bold=True, color="FFFFFF"), CAB, BORDE
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _valor(f, k):
    if k == "dia":
        d = _dt(f["fecha"])
        return d.date() if d else None
    if k == "hora":
        d = _dt(f["fecha"])
        return d.time() if d else None
    if k in ("inicio_atencion", "atendido_en"):
        return _dt(f.get(k))
    if k == "bucket":
        return NOMBRE_BUCKET.get(f["bucket"], f["bucket"])
    if k == "revisar":
        return "Sí" if f.get("revisar") else "No"
    if k in ("min_para_iniciar", "min_para_resolver"):
        v = f.get(k)
        return round(v) if v is not None else None
    v = f.get(k)
    return limpiar(v) if isinstance(v, str) else v


class _Pintor:
    """Escribe celdas con el estilo de su columna. Crear un estilo por celda hacía que 30,000 reportes tardaran un minuto."""
    def __init__(self, ws):
        self.ws, self.estilos = ws, {}

    def poner(self, fila, col, valor, clave, **estilo):
        c = self.ws.cell(row=fila, column=col)
        c.value = valor
        if isinstance(valor, str):
            c.data_type = "s"                     # un mensaje que empieza con «=» es texto, no una fórmula
        if clave not in self.estilos:
            for k, v in estilo.items():
                setattr(c, k, v)
            self.estilos[clave] = c._style
        c._style = self.estilos[clave]
        return c


def crear(filas, historial, periodo="todo", metricas=None, desde=None, hasta=None, titulo=None) -> bytes:
    filas = analitica.enriquecer(filas, historial)
    filas.sort(key=lambda f: f["id"])
    ids = {f["id"] for f in filas}
    hist = [h for h in historial if h["reporte_id"] in ids]
    wb = Workbook()
    ws_res = wb.active
    ws_res.title = "Resumen"
    n = len(filas) + 1            # última fila de datos en Reportes
    N = max(n, 2)

    # ================= Reportes =================
    ws = wb.create_sheet("Reportes")
    _cabecera(ws, 1, [t for _, t, _, _ in REP])
    ws.row_dimensions[1].height = 42
    pin = _Pintor(ws)
    for i, f in enumerate(filas, 2):
        for j, (k, _, _, fmt) in enumerate(REP, 1):
            pin.poner(i, j, _valor(f, k), k, font=fN(), alignment=Alignment(vertical="top", wrap_text=k in ("mensaje", "solucion")),
                      number_format=fmt or "General")
    for j, (_, _, w, _) in enumerate(REP, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ult = get_column_letter(len(REP))
    if filas:
        t = Table(displayName="TablaReportes", ref=f"A1:{ult}{n}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=False)
        ws.add_table(t)
        rango = f"A2:{ult}{n}"
        ws.conditional_formatting.add(rango, FormulaRule(formula=[f'${L["estado"]}2="Atendido"'], fill=VERDE_OK))
        ws.conditional_formatting.add(rango, FormulaRule(formula=[f'${L["a_tiempo"]}2="Vencido"'], fill=ROJO_SUAVE))
        ws.conditional_formatting.add(rango, FormulaRule(formula=[f'${L["estado"]}2="Por revisar"'], fill=NARANJA))
        ws.conditional_formatting.add(f"{L['prioridad']}2:{L['prioridad']}{n}", FormulaRule(
            formula=[f'${L["prioridad"]}2="Alta"'], font=fN(bold=True, color="C00000")))
        ws.conditional_formatting.add(f"{L['confianza']}2:{L['confianza']}{n}",
                                      DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color="63BE7B"))
    ws.freeze_panes = "B2"

    # rangos para fórmulas del resumen
    R = lambda k: f"Reportes!${L[k]}$2:${L[k]}${N}"
    ABIERTO = f'{R("estado")},"<>Atendido",{R("estado")},"<>Cancelado"'

    # ================= Resumen =================
    ws = ws_res
    ws.sheet_view.showGridLines = False
    nombre_p = analitica.PERIODOS.get(periodo, "del periodo elegido")
    ws["A1"] = "Informe de reportes"
    ws["A1"].font = fN(bold=True, size=18, color=VERDE_OSC)
    if titulo:
        txt_p = titulo
    elif desde or hasta:
        txt_p = f"Del {desde[:10] if desde else 'inicio'} al {hasta[:10] if hasta else 'hoy'}"
    else:
        txt_p = "Periodo: reportes " + nombre_p
    ws["A2"] = f"{txt_p} · Generado el {datetime.now():%d/%m/%Y a las %H:%M}"
    ws["A2"].font = fN(color="616161")

    kpis = [
        ("Reportes", f"=COUNT({R('id')})", "0"),
        ("Abiertos", f"=COUNTIFS({ABIERTO})", "0"),
        ("Atendidos", f'=COUNTIF({R("estado")},"Atendido")', "0"),
        ("Urgentes abiertos", f'=COUNTIFS({R("bucket")},"Urgente",{ABIERTO})', "0"),
        ("Por revisar", f'=COUNTIF({R("estado")},"Por revisar")', "0"),
        ("Vencidos", f'=COUNTIF({R("a_tiempo")},"Vencido")', "0"),
        ("Horas promedio para resolver", f'=IFERROR(AVERAGE({R("min_para_resolver")})/60,"—")', "0.0"),
        ("Atendidos a tiempo", f'=IFERROR(COUNTIF({R("a_tiempo")},"Sí")/COUNTIF({R("estado")},"Atendido"),"—")', "0%"),
    ]
    for j, (t, fml, fmt) in enumerate(kpis):
        col = 1 + j
        a = ws.cell(row=4, column=col, value=t)
        a.font, a.fill, a.alignment = fN(size=9, color="616161"), SUAVE, Alignment(wrap_text=True, vertical="top")
        b = ws.cell(row=5, column=col, value=fml)
        b.font, b.fill, b.number_format = fN(bold=True, size=20, color=VERDE_OSC), SUAVE, fmt
        b.alignment = Alignment(horizontal="left")
    ws.row_dimensions[4].height = 40
    ws.row_dimensions[5].height = 30

    ws["A7"] = "Lo que pasó"
    ws["A7"].font = fN(bold=True, size=13, color=VERDE_OSC)
    lineas = analitica.resumen_texto(filas, periodo)
    for i, t in enumerate(lineas):
        c = ws.cell(row=8 + i, column=1, value="•  " + t)
        c.font = fN(size=11)
        ws.merge_cells(start_row=8 + i, start_column=1, end_row=8 + i, end_column=8)
    fila = 8 + len(lineas) + 1
    ws.cell(row=fila, column=1, value="Las cifras de arriba y las tablas de abajo son fórmulas sobre la hoja Reportes; "
            "el texto se escribió al generar el archivo.").font = fN(size=9, italic=True, color="808080")
    fila += 2

    def tabla(titulo, clave, valores, con_detalle=True, mostrar=lambda v: v):
        nonlocal fila
        ws.cell(row=fila, column=1, value=titulo).font = fN(bold=True, size=12, color=VERDE_OSC)
        fila += 1
        cols = [titulo.split(" por ")[-1].capitalize(), "Total"] + (["Abiertos", "Atendidos", "Vencidos"] if con_detalle else [])
        _cabecera(ws, fila, cols)
        ini = fila + 1
        for v in valores:
            fila += 1
            ws.cell(row=fila, column=1, value=mostrar(v)).font = fN()
            ref = f"$A{fila}"
            fs = [f"=COUNTIF({R(clave)},{ref})"]
            if con_detalle:
                fs += [f"=COUNTIFS({R(clave)},{ref},{ABIERTO})",
                       f'=COUNTIFS({R(clave)},{ref},{R("estado")},"Atendido")',
                       f'=COUNTIFS({R(clave)},{ref},{R("a_tiempo")},"Vencido")']
            for j, fml in enumerate(fs, 2):
                c = ws.cell(row=fila, column=j, value=fml)
                c.font, c.border = fN(), BORDE
            ws.cell(row=fila, column=1).border = BORDE
        fila += 1
        ws.cell(row=fila, column=1, value="Total").font = fN(bold=True)
        for j in range(2, len(cols) + 1):
            letra = get_column_letter(j)
            c = ws.cell(row=fila, column=j, value=f"=SUM({letra}{ini}:{letra}{fila - 1})")
            c.font, c.border = fN(bold=True), BORDE
        fin = fila - 1
        fila += 2
        return ini, fin

    def con_nuevos(lista, clave):               # también las opciones que agregó el equipo, para que el total cuadre
        return lista[:-1] + sorted({f[clave] for f in filas if f.get(clave)} - set(lista)) + lista[-1:]

    bloques = {}
    bloques["tipo"] = tabla("Reportes por tipo", "tipo", con_nuevos(TIPOS, "tipo"))
    bloques["area"] = tabla("Reportes por área", "area", con_nuevos(AREAS, "area"))
    bloques["persona"] = tabla("Reportes por persona", "persona", con_nuevos(PERSONAS, "persona"))
    bloques["bucket"] = tabla("Reportes por bandeja", "bucket", [b["nombre"] for b in BUCKETS])
    tabla("Reportes por prioridad", "prioridad", PRIORIDADES)
    canales = [c for c in CANALES if any(f["canal"] == c for f in filas)] or CANALES[:4]
    tabla("Reportes por canal", "canal", canales)
    tabla("Reportes por estado", "estado", ESTADOS, con_detalle=False)
    hojas = sorted({f.get("hoja") for f in filas if f.get("hoja")})
    if len(hojas) > 1:                                  # proyecto: cuánto aporta cada hoja
        tabla("Reportes por hoja", "hoja", hojas)
    dias = sorted({_valor(f, "dia") for f in filas if _valor(f, "dia")})
    if dias:
        ini_d, fin_d = tabla("Reportes por día", "dia", dias, con_detalle=False)
        for r in range(ini_d, fin_d + 1):
            ws.cell(row=r, column=1).number_format = "dd/mm/yyyy"
        bloques["dia"] = (ini_d, fin_d)
    for j, w in enumerate([24, 11, 11, 11, 11, 11, 13, 13], 1):
        ws.column_dimensions[get_column_letter(j)].width = w

    # gráficas a la derecha de las tablas, apiladas sin encimarse
    sig = [1]

    def anclar(fila_tabla, alto_cm):
        f0 = max(fila_tabla, sig[0])
        sig[0] = f0 + int(alto_cm / 0.53) + 2
        return f"J{f0}"

    def barra(titulo, ini, fin, ancla, horizontal=True, col=2):
        g = BarChart()
        g.type = "bar" if horizontal else "col"
        g.title, g.style, g.legend = titulo, 10, None
        g.add_data(Reference(ws, min_col=col, min_row=ini - 1, max_row=fin), titles_from_data=True)
        g.set_categories(Reference(ws, min_col=1, min_row=ini, max_row=fin))
        g.height, g.width = max(6.5, 2.8 + 0.75 * (fin - ini + 1)), 15
        g.roundedCorners = False
        g.x_axis.delete = False
        g.y_axis.delete = False
        if g.title:
            g.title.overlay = False
        g.series[0].graphicalProperties.solidFill = VERDE
        if horizontal:
            g.x_axis.scaling.orientation = "maxMin"
        ws.add_chart(g, anclar(ancla, g.height))

    barra("Reportes por tipo", *bloques["tipo"], bloques["tipo"][0] - 2)
    barra("Reportes por área", *bloques["area"], bloques["area"][0] - 2)
    barra("Abiertos por bandeja", *bloques["bucket"], bloques["bucket"][0] - 2, col=3)
    if "dia" in bloques and bloques["dia"][1] > bloques["dia"][0]:
        ini, fin = bloques["dia"]
        g = LineChart()
        g.title, g.legend, g.style = "Reportes por día", None, 12
        g.add_data(Reference(ws, min_col=2, min_row=ini - 1, max_row=fin), titles_from_data=True)
        g.set_categories(Reference(ws, min_col=1, min_row=ini, max_row=fin))
        g.height, g.width = 7.5, 15
        g.roundedCorners = False
        g.x_axis.delete = False
        g.y_axis.delete = False
        g.x_axis.number_format = "dd/mm"
        g.title.overlay = False
        g.series[0].graphicalProperties.line.solidFill = VERDE
        ws.add_chart(g, anclar(ini - 2, g.height))

    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToHeight = 0

    # ================= Pendientes =================
    wp = wb.create_sheet("Pendientes")
    orden_p = {p: i for i, p in enumerate(PRIORIDADES)}
    abiertos = sorted((f for f in filas if f["estado"] not in analitica.CERRADOS),
                      key=lambda f: (orden_p.get(f["prioridad"], 9), f["fecha"]))
    wp["A1"] = f"Pendientes por atender ({len(abiertos)}) · {datetime.now():%d/%m/%Y %H:%M}"
    wp["A1"].font = fN(bold=True, size=14, color=VERDE_OSC)
    cols_p = [("id", "ID", 6), ("recibido", "Recibido", 15), ("espera", "Esperando", 11), ("prioridad", "Prioridad", 10),
              ("tipo", "Tipo", 15), ("area", "Área", 16), ("persona", "Reportó", 12), ("asignado", "Responsable", 15), ("mensaje", "Mensaje", 52),
              ("estado", "Estado", 12), ("a_tiempo", "Situación", 11)]
    _cabecera(wp, 3, [t for _, t, _ in cols_p])
    pin = _Pintor(wp)
    for i, f in enumerate(abiertos, 4):
        vals = {**f, "recibido": _dt(f["fecha"]), "espera": analitica.minutos_a_texto(f.get("espera_min"))}
        for j, (k, _, _) in enumerate(cols_p, 1):
            v, alta = vals.get(k), k == "prioridad" and f["prioridad"] == "Alta"
            fondo = ROJO_SUAVE if f.get("vencido") else NARANJA if f["estado"] == "Por revisar" else PatternFill()
            pin.poner(i, j, limpiar(v) if isinstance(v, str) else v, (k, alta, fondo.start_color.rgb), font=fN(bold=True, color="C00000") if alta else fN(),
                      border=BORDE, alignment=Alignment(vertical="top", wrap_text=k == "mensaje"), fill=fondo,
                      number_format="dd/mm/yyyy hh:mm" if k == "recibido" else "General")
    if not abiertos:
        wp["A4"] = "No hay pendientes. ¡Todo atendido!"
        wp["A4"].font = fN(italic=True)
    for j, (_, _, w) in enumerate(cols_p, 1):
        wp.column_dimensions[get_column_letter(j)].width = w
    wp.freeze_panes = "A4"
    wp.print_title_rows = "3:3"
    wp.page_setup.orientation = "landscape"
    wp.sheet_properties.pageSetUpPr.fitToPage = True
    wp.page_setup.fitToWidth, wp.page_setup.fitToHeight = 1, 0

    # ================= Historial =================
    wh = wb.create_sheet("Historial")
    _cabecera(wh, 1, ["Reporte", "Fecha y hora", "De", "A", "Acción", "Hecho por", "Nota"])
    pin = _Pintor(wh)
    for i, h in enumerate(hist, 2):
        vals = [h["reporte_id"], _dt(h["fecha"]), h["origen"] or "(nuevo)", h["destino"],
                "Llegó el mensaje" if h["evento"] == "ingreso" else EVENTO_NOMBRE.get(h["evento"], h["evento"]), h["usuario"], h.get("nota") or ""]
        for j, v in enumerate(vals, 1):
            pin.poner(i, j, limpiar(v) if isinstance(v, str) else v, j, font=fN(), number_format="dd/mm/yyyy hh:mm:ss" if j == 2 else "General")
    for j, w in enumerate([9, 19, 13, 13, 24, 16, 60], 1):
        wh.column_dimensions[get_column_letter(j)].width = w
    if hist:
        t = Table(displayName="TablaHistorial", ref=f"A1:G{len(hist) + 1}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
        wh.add_table(t)
    wh.freeze_panes = "A2"

    # ================= Reglas =================
    wr = wb.create_sheet("Reglas")
    wr.sheet_view.showGridLines = False
    fila = 1

    def titulo(t):
        nonlocal fila
        wr.cell(row=fila, column=1, value=t).font = fN(bold=True, size=12, color=VERDE_OSC)
        fila += 1

    titulo("Bandejas de trabajo")
    _cabecera(wr, fila, ["Bandeja", "Qué entra"])
    for b in BUCKETS:
        fila += 1
        wr.cell(row=fila, column=1, value=b["nombre"]).font = fN(bold=True)
        wr.cell(row=fila, column=2, value=b["descripcion"]).font = fN()
    fila += 2
    titulo("Tiempo objetivo para resolver")
    _cabecera(wr, fila, ["Prioridad", "Tiempo objetivo"])
    for p in PRIORIDADES:
        fila += 1
        wr.cell(row=fila, column=1, value=p).font = fN()
        wr.cell(row=fila, column=2, value=analitica.minutos_a_texto(TIEMPO_OBJETIVO_MIN[p])).font = fN()
    fila += 2
    titulo("Cómo avanza un reporte (estados)")
    _cabecera(wr, fila, ["Estado", "Acción", "Pasa a"])
    for (src, ev), dst in TRANSICIONES.items():
        fila += 1
        for j, v in enumerate([src, EVENTO_NOMBRE.get(ev, ev), dst], 1):
            wr.cell(row=fila, column=j, value=v).font = fN()
    fila += 2
    titulo("Colores en la hoja Reportes")
    for txt, fill in (("Por revisar: la IA tuvo dudas, falta que una persona confirme", NARANJA),
                      ("Vencido: pasó su tiempo objetivo y sigue abierto", ROJO_SUAVE),
                      ("Atendido", VERDE_OK)):
        fila += 1
        c = wr.cell(row=fila, column=1, value="")
        c.fill = fill
        wr.cell(row=fila, column=2, value=txt).font = fN()
    wr.column_dimensions["A"].width = 20
    wr.column_dimensions["B"].width = 60
    wr.column_dimensions["C"].width = 14

    # ================= Acerca de la IA =================
    wi = wb.create_sheet("Acerca de la IA")
    wi.sheet_view.showGridLines = False
    m = metricas or {}
    ps, pe = m.get("prueba_sintetica", {}), m.get("examen") or m.get("prueba_externa", {})
    nom = {"tipo": "Tipo", "area": "Área", "persona": "Persona", "prioridad": "Prioridad"}
    lineas_ia = [
        ("Cómo se clasificó cada reporte", None),
        ("La IA (una red neuronal y una regresión logística) lee cada mensaje y decide tipo, área, persona y prioridad.", 0),
        (f"Si su confianza queda por debajo de {round(UMBRAL_CONFIANZA * 100)}%, o no se entiende el tipo o el lugar, "
         "el reporte queda «Por revisar» para que una persona lo confirme.", 0),
        ("La IA solo clasifica: todos los números de este archivo se calculan con fórmulas sobre los datos.", 0),
        ("", 0),
        (f"Red entrenada el {m.get('entrenado', '—')} con {m.get('ejemplos_sinteticos', 0)} mensajes generados "
         f"y {m.get('correcciones_humanas', 0)} correcciones del equipo.", 0),
    ]
    r = 1
    for t, _ in lineas_ia:
        c = wi.cell(row=r, column=1, value=t)
        c.font = fN(bold=True, size=13, color=VERDE_OSC) if r == 1 else fN()
        r += 1
    r += 1
    _cabecera(wi, r, ["Dato", "Aciertos con mensajes generados", "Aciertos en el examen escrito a mano"])
    for k, t in nom.items():
        r += 1
        wi.cell(row=r, column=1, value=t).font = fN()
        for j, src in ((2, ps), (3, pe)):
            c = wi.cell(row=r, column=j, value=src.get(k))
            c.number_format, c.font = "0%", fN()
    r += 2
    wi.cell(row=r, column=1, value="Las dos pruebas usan mensajes creados para entrenar y evaluar, no mensajes reales del equipo.").font = fN(size=9, italic=True, color="808080")
    wi.column_dimensions["A"].width = 100
    wi.column_dimensions["B"].width = 18
    wi.column_dimensions["C"].width = 22

    wb.calculation.fullCalcOnLoad = True     # Excel recalcula todo al abrir
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

"""Genera reportes.xlsx: plantilla para el registro automático de reportes."""
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule
from datetime import datetime

F = "Arial"
HEAD = PatternFill("solid", start_color="1F4E78")
INPUT = PatternFill("solid", start_color="FFF2CC")
WHITE_B = Font(name=F, bold=True, color="FFFFFF")
BOLD = Font(name=F, bold=True)
NORM = Font(name=F)
thin = Side(style="thin", color="BFBFBF")

TIPOS = ["Falta garrafón", "Traslado", "Evento", "Limpieza", "Mantenimiento",
         "Seguridad", "Objeto perdido", "Otro"]
AREAS = ["H", "Explanada Central", "Explanada H", "Puerta 1", "Sin especificar"]
PERSONAS = ["Maricela", "Rosario", "Leslie", "Sofi", "Sin especificar"]
CANALES = ["Correo", "WhatsApp", "Radio", "En persona", "Llamada"]
PRIORIDAD = ["Alta", "Media", "Baja"]
SINO = ["Sí", "No"]
ESTADOS = ["Pendiente", "En proceso", "Atendido"]

wb = Workbook()

# ---------- Reportes ----------
ws = wb.active
ws.title = "Reportes"
cols = ["Fecha/hora", "Canal", "Mensaje original", "Tipo de reporte", "Área",
        "Persona", "Prioridad", "Resumen", "Revisar", "Estado"]
widths = [18, 12, 50, 18, 18, 16, 11, 40, 10, 12]
for i, (c, w) in enumerate(zip(cols, widths), 1):
    cell = ws.cell(row=1, column=i, value=c)
    cell.font, cell.fill = WHITE_B, HEAD
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.column_dimensions[cell.column_letter].width = w

ejemplos = [
    [datetime(2026, 12, 17, 9, 15), "Correo",
     "Hola, soy Rosario, en la explanada central ya no hay agua, falta un garrafón.",
     "Falta garrafón", "Explanada Central", "Rosario", "Media",
     "Falta garrafón de agua en Explanada Central", "No", "Pendiente"],
    [datetime(2026, 12, 17, 10, 2), "WhatsApp",
     "Necesitamos traslado de sillas de puerta 1 al H para las 12",
     "Traslado", "Puerta 1", "Sin especificar", "Alta",
     "Trasladar sillas de Puerta 1 a H antes de las 12:00", "Sí", "Pendiente"],
]
for r, row in enumerate(ejemplos, 2):
    for c, v in enumerate(row, 1):
        cell = ws.cell(row=r, column=c, value=v)
        cell.font = NORM
        cell.alignment = Alignment(vertical="top", wrap_text=c in (3, 8))
    ws.cell(row=r, column=1).number_format = "dd/mm/yyyy hh:mm"
# formato de fecha para filas futuras
for r in range(4, 501):
    ws.cell(row=r, column=1).number_format = "dd/mm/yyyy hh:mm"

tab = Table(displayName="TablaReportes", ref=f"A1:J{1 + len(ejemplos)}")
tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
ws.add_table(tab)
ws.freeze_panes = "A2"
ws.row_dimensions[1].height = 30

def dv(rng, src):
    d = DataValidation(type="list", formula1=src, allow_blank=True,
                       showErrorMessage=True, errorStyle="warning",
                       error="El valor no está en el catálogo (hoja Catálogos).",
                       errorTitle="Valor fuera de catálogo")
    d.add(rng)
    ws.add_data_validation(d)

# ---------- Catálogos ----------
cat = wb.create_sheet("Catálogos")
catalogos = [("Tipos de reporte", TIPOS), ("Áreas", AREAS), ("Personas", PERSONAS),
             ("Canales", CANALES), ("Prioridad", PRIORIDAD), ("Revisar", SINO),
             ("Estado", ESTADOS)]
rangos = {}
for i, (nombre, vals) in enumerate(catalogos, 1):
    h = cat.cell(row=1, column=i, value=nombre)
    h.font, h.fill = WHITE_B, HEAD
    for j, v in enumerate(vals, 2):
        c = cat.cell(row=j, column=i, value=v)
        c.font = NORM
        if i <= 3:
            c.fill = INPUT  # el usuario edita estas listas
    L = h.column_letter
    cat.column_dimensions[L].width = 20
    # rango amplio (hasta fila 60) para que agregar elementos no requiera tocar nada
    rangos[nombre] = f"'Catálogos'!${L}$2:${L}$60"

cat["I1"] = "Cómo usar esta hoja"
cat["I1"].font = BOLD
notas = [
    "Las celdas amarillas (Tipos, Áreas, Personas) son las que tú editas.",
    "Agrega nuevos valores debajo del último, sin dejar filas vacías en medio.",
    "Usa exactamente los mismos nombres en el prompt de la IA (prompt_clasificacion.md).",
    "'Sin especificar' se usa cuando el mensaje no dice el área o la persona.",
]
for k, n in enumerate(notas, 2):
    cat.cell(row=k, column=9, value=n).font = NORM
cat.column_dimensions["I"].width = 80

dv("B2:B500", rangos["Canales"])
dv("D2:D500", rangos["Tipos de reporte"])
dv("E2:E500", rangos["Áreas"])
dv("F2:F500", rangos["Personas"])
dv("G2:G500", rangos["Prioridad"])
dv("I2:I500", rangos["Revisar"])
dv("J2:J500", rangos["Estado"])

# Resaltado: Revisar = Sí (naranja), Prioridad Alta (rojo), Atendido (verde)
ws.conditional_formatting.add("A2:J500", FormulaRule(
    formula=['$I2="Sí"'], fill=PatternFill("solid", start_color="FCE4D6")))
ws.conditional_formatting.add("G2:G500", FormulaRule(
    formula=['$G2="Alta"'], font=Font(name=F, bold=True, color="C00000")))
ws.conditional_formatting.add("J2:J500", FormulaRule(
    formula=['$J2="Atendido"'], fill=PatternFill("solid", start_color="E2EFDA")))

# ---------- Resumen ----------
rs = wb.create_sheet("Resumen")
rs["A1"] = "Resumen de reportes (se actualiza solo)"
rs["A1"].font = Font(name=F, bold=True, size=14)

def bloque(fila, titulo, col_letra, valores):
    rs.cell(row=fila, column=1, value=titulo).font = WHITE_B
    rs.cell(row=fila, column=1).fill = HEAD
    for k, t in enumerate(["Total", "Pendientes"], 2):
        c = rs.cell(row=fila, column=k, value=t)
        c.font, c.fill = WHITE_B, HEAD
    for n, v in enumerate(valores, 1):
        r = fila + n
        rs.cell(row=r, column=1, value=v).font = NORM
        rs.cell(row=r, column=2,
                value=f"=COUNTIF(Reportes!${col_letra}$2:${col_letra}$5000,A{r})").font = NORM
        rs.cell(row=r, column=3,
                value=f'=COUNTIFS(Reportes!${col_letra}$2:${col_letra}$5000,A{r},'
                      f'Reportes!$J$2:$J$5000,"<>Atendido")').font = NORM
    return fila + len(valores) + 2

f = 3
f = bloque(f, "Tipo de reporte", "D", TIPOS)
f = bloque(f, "Área", "E", AREAS)
f = bloque(f, "Persona", "F", PERSONAS)
rs.cell(row=f, column=1, value="Por revisar (IA insegura)").font = BOLD
rs.cell(row=f, column=2, value='=COUNTIF(Reportes!$I$2:$I$5000,"Sí")').font = BOLD
rs.cell(row=f + 1, column=1,
        value="Nota: si agregas valores en Catálogos, agrégalos también aquí en la columna A.").font = Font(name=F, italic=True, color="808080")
rs.column_dimensions["A"].width = 28
rs.column_dimensions["B"].width = 12
rs.column_dimensions["C"].width = 12

# ---------- Instrucciones ----------
ins = wb.create_sheet("Instrucciones", 0)
ins.column_dimensions["A"].width = 110
lineas = [
    ("Registro automático de reportes", Font(name=F, bold=True, size=14)),
    ("", NORM),
    ("Hoja 'Reportes': aquí llega cada reporte. Make.com agrega una fila nueva en la tabla 'TablaReportes'.", NORM),
    ("Las 2 filas que vienen son EJEMPLOS del formato esperado: bórralas antes de conectar la automatización.", NORM),
    ("Filas naranjas = 'Revisar: Sí'. La IA no estuvo segura; una persona confirma el área, el tipo o la persona.", NORM),
    ("La columna 'Estado' la cambia el equipo a mano: Pendiente → En proceso → Atendido (se pone verde).", NORM),
    ("", NORM),
    ("Hoja 'Catálogos': las listas válidas. Edita solo las celdas amarillas (Tipos, Áreas, Personas).", NORM),
    ("Hoja 'Resumen': conteo por tipo, área y persona, total y pendientes.", NORM),
    ("", NORM),
    ("IMPORTANTE: guarda este archivo en OneDrive o SharePoint y no cambies los nombres de las columnas ni de la tabla,", BOLD),
    ("porque Make.com los usa para saber dónde escribir.", BOLD),
]
for k, (t, fnt) in enumerate(lineas, 1):
    ins.cell(row=k, column=1, value=t).font = fnt

wb.active = 1
wb.save("/home/user/reportes-ia/reportes.xlsx")
print("ok")

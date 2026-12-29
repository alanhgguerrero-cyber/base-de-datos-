"""Exportación de reportes a CSV, Excel, Word, PDF y JSON."""
import csv
import io
import json
import re
from collections import Counter
from datetime import datetime


from . import analitica, excel
from .catalogos import NOMBRE_BUCKET

COLS = [("id", "ID", 6), ("fecha", "Fecha/hora", 18), ("canal", "Canal", 12),
        ("remitente", "Remitente", 20), ("mensaje", "Mensaje original", 50),
        ("tipo", "Tipo de reporte", 17), ("area", "Área", 17), ("persona", "Persona", 15),
        ("prioridad", "Prioridad", 10), ("bucket", "Bandeja", 16), ("confianza", "Confianza IA", 12),
        ("revisar", "Revisar", 9), ("estado", "Estado", 12), ("asignado", "Responsable", 15), ("solucion", "Solución", 30)]
MAX_CELDA = 1500             # en Word y PDF un mensaje larguísimo no cabe en una página; completo está en Excel y CSV
_FORMULA, _TELEFONO = re.compile(r"^\s*[=+\-@]"), re.compile(r"^\+?[\d\s().-]+$")
FORMATOS = {
    "csv": ("text/csv; charset=utf-8", "csv"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "pdf": ("application/pdf", "pdf"),
    "json": ("application/json", "json"),
}


def _valor(r, k):
    v = r.get(k)
    if k == "revisar":
        return "Sí" if v else "No"
    if k == "bucket":
        return NOMBRE_BUCKET.get(v, v or "")
    if k == "confianza":
        return round(v or 0, 3)
    return "" if v is None else v


def _sin_formula(v):
    """Un mensaje que empieza con = o @ se abriría en Excel como fórmula; el apóstrofo lo deja como texto."""
    return "'" + v if isinstance(v, str) and _FORMULA.match(v) and not _TELEFONO.match(v) else v


def _impreso(r, k):
    v = _valor(r, k)
    if k == "mensaje":
        v = v if len(v) <= MAX_CELDA else v[:MAX_CELDA] + "… (sigue en el Excel)"
        if r.get("solucion"):
            v += "\n→ Solución: " + r["solucion"][:300]
    return v


def _resumen(rs):
    return {"total": len(rs), "por_revisar": sum(1 for r in rs if r.get("revisar")),
            "alta": sum(1 for r in rs if r.get("prioridad") == "Alta"),
            "pendientes": sum(1 for r in rs if r.get("estado") not in ("Atendido", "Cancelado")),
            "bucket": Counter(NOMBRE_BUCKET.get(r["bucket"], r["bucket"]) for r in rs),
            "tipo": Counter(r["tipo"] for r in rs), "area": Counter(r["area"] for r in rs),
            "estado": Counter(r["estado"] for r in rs)}


# ---------- CSV ----------
COMPLETAS = COLS + [("inicio_atencion", "Inicio de atención", 0), ("atendido_en", "Atendido en", 0),
                    ("min_para_resolver", "Minutos para resolver", 0), ("objetivo_min", "Tiempo objetivo (min)", 0),
                    ("a_tiempo", "A tiempo", 0), ("corregido", "Revisado por el equipo", 0), ("hoja", "Hoja", 0)]


def _completas(rs, ctx):
    rs = analitica.enriquecer(rs, (ctx or {}).get("historial", []))
    out = []
    for r in rs:
        fila = []
        for k, _, _ in COMPLETAS:
            v = _valor(r, k)
            if k == "min_para_resolver" and v != "":
                v = round(v)
            fila.append(v)
        out.append(fila)
    return out


def a_csv(rs, ctx=None) -> bytes:
    s = io.StringIO()
    w = csv.writer(s)
    w.writerow([t for _, t, _ in COMPLETAS])
    w.writerows([_sin_formula(v) for v in f] for f in _completas(rs, ctx))
    return ("\ufeff" + s.getvalue()).encode("utf-8")   # BOM: Excel abre bien los acentos


def a_json(rs, ctx=None) -> bytes:
    return json.dumps([{t: v for (_, t, _), v in zip(COMPLETAS, f)} for f in _completas(rs, ctx)],
                      ensure_ascii=False, indent=2).encode("utf-8")


# ---------- Excel ----------
def a_xlsx(rs, ctx=None) -> bytes:
    ctx = ctx or {}
    return excel.crear(rs, ctx.get("historial", []), ctx.get("periodo", "todo"), ctx.get("metricas"),
                       ctx.get("desde"), ctx.get("hasta"), ctx.get("titulo"))


# ---------- Word ----------
def a_docx(rs, ctx=None) -> bytes:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Pt, RGBColor, Cm
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, m, Cm(1.5))
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Arial", Pt(9)

    s = _resumen(rs)
    doc.add_heading("Registro de reportes", level=1)
    doc.add_paragraph(f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')} · "
                      f"{s['total']} reportes · {s['pendientes']} pendientes · "
                      f"{s['por_revisar']} por revisar · {s['alta']} con prioridad alta")
    doc.add_paragraph("Por bandeja: " + ", ".join(f"{k}: {v}" for k, v in s["bucket"].most_common()))

    cols = [c for c in COLS if c[0] not in ("remitente", "confianza", "solucion")]
    t = doc.add_table(rows=1, cols=len(cols))
    t.style = "Table Grid"
    for c, (_, titulo, _) in zip(t.rows[0].cells, cols):
        c.text = titulo
        run = c.paragraphs[0].runs[0]
        run.bold, run.font.color.rgb = True, RGBColor(0xFF, 0xFF, 0xFF)
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear")
        sh.set(qn("w:fill"), "217346")
        c._tc.get_or_add_tcPr().append(sh)
    for r in rs:
        celdas = t.add_row().cells
        for c, (k, _, _) in zip(celdas, cols):
            c.text = str(_impreso(r, k))
        if r.get("revisar"):
            for c in celdas:
                sh = OxmlElement("w:shd")
                sh.set(qn("w:val"), "clear")
                sh.set(qn("w:fill"), "FCE4D6")
                c._tc.get_or_add_tcPr().append(sh)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


# ---------- PDF ----------
def a_pdf(rs, ctx=None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table as T, TableStyle

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(letter), leftMargin=1.2 * cm, rightMargin=1.2 * cm,
                            topMargin=1.2 * cm, bottomMargin=1.2 * cm, title="Registro de reportes")
    ss = getSampleStyleSheet()
    cel = ParagraphStyle("cel", parent=ss["Normal"], fontName="Helvetica", fontSize=7.5, leading=9)
    cab = ParagraphStyle("cab", parent=cel, fontName="Helvetica-Bold", textColor=colors.white)
    s = _resumen(rs)
    hist = [Paragraph("Registro de reportes", ss["Title"]),
            Paragraph(f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')} · {s['total']} reportes · "
                      f"{s['pendientes']} pendientes · {s['por_revisar']} por revisar · "
                      f"{s['alta']} con prioridad alta", ss["Normal"]),
            Paragraph("Por bandeja: " + ", ".join(f"{k}: {v}" for k, v in s["bucket"].most_common()),
                      ss["Normal"]),
            Spacer(1, 10)]
    cols = [c for c in COLS if c[0] not in ("remitente", "confianza", "solucion")]
    anchos = {"id": 1, "fecha": 2.2, "canal": 1.7, "mensaje": 5.6, "tipo": 2.1, "area": 2.1, "persona": 1.9,
              "prioridad": 1.7, "bucket": 2.0, "asignado": 1.9, "revisar": 1.5, "estado": 1.8}
    esc = lambda x: str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    data = [[Paragraph(t, cab) for _, t, _ in cols]]
    estilo = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#217346")),
              ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#BFBFBF")),
              ("VALIGN", (0, 0), (-1, -1), "TOP")]
    for i, r in enumerate(rs, 1):
        fila = []
        for k, _, _ in cols:
            fila.append(Paragraph(esc(_impreso(r, k)).replace("\n", "<br/>"), cel))
        data.append(fila)
        if r.get("revisar"):
            estilo.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FCE4D6")))
        elif r.get("estado") == "Atendido":
            estilo.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#E2EFDA")))
    tabla = T(data, colWidths=[anchos[k] * cm for k, _, _ in cols], repeatRows=1)
    tabla.setStyle(TableStyle(estilo))
    hist.append(tabla)
    doc.build(hist)
    return out.getvalue()


EXPORTADORES = {"csv": a_csv, "xlsx": a_xlsx, "docx": a_docx, "pdf": a_pdf, "json": a_json}

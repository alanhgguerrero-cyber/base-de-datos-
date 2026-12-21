"""Catálogos del sistema: la única fuente de verdad de tipos, áreas, personas y buckets.

Para agregar un área, persona o tipo nuevo:
  1. agrégalo aquí,
  2. agrega sus formas de escribirse en `sintetico.py`,
  3. reentrena el modelo (botón "Reentrenar" en la pestaña IA, o `python -m sistema.modelo`).
"""

TIPOS = ["Falta garrafón", "Traslado", "Evento", "Limpieza", "Mantenimiento",
         "Seguridad", "Objeto perdido", "Otro"]
AREAS = ["H", "Explanada Central", "Explanada H", "Puerta 1", "Sin especificar"]
PERSONAS = ["Maricela", "Rosario", "Leslie", "Sofi", "Sin especificar"]
PRIORIDADES = ["Alta", "Media", "Baja"]
CANALES = ["Correo", "WhatsApp", "Radio", "En persona", "Llamada", "Formulario"]

# Campos que predice la red neuronal
CAMPOS_IA = {"tipo": TIPOS, "area": AREAS, "persona": PERSONAS, "prioridad": PRIORIDADES}

# Por debajo de este nivel de confianza la fila se marca "Revisar = Sí"
UMBRAL_CONFIANZA = 0.60

# ---------- Buckets (bandejas de trabajo) ----------
# Cada reporte cae en exactamente un bucket. Las reglas se evalúan en orden.
BUCKETS = [
    {"id": "urgente", "nombre": "Urgente",
     "descripcion": "Seguridad o prioridad alta: atender de inmediato."},
    {"id": "revision", "nombre": "Revisión manual",
     "descripcion": "La IA no está segura o faltan datos: una persona confirma."},
    {"id": "logistica", "nombre": "Logística",
     "descripcion": "Garrafones y traslados."},
    {"id": "eventos", "nombre": "Eventos",
     "descripcion": "Montajes y apoyo a eventos."},
    {"id": "instalaciones", "nombre": "Instalaciones",
     "descripcion": "Mantenimiento y limpieza."},
    {"id": "perdidos", "nombre": "Objetos perdidos",
     "descripcion": "Objetos perdidos o encontrados."},
]
NOMBRE_BUCKET = {b["id"]: b["nombre"] for b in BUCKETS}

_POR_TIPO = {
    "Falta garrafón": "logistica", "Traslado": "logistica",
    "Evento": "eventos",
    "Mantenimiento": "instalaciones", "Limpieza": "instalaciones",
    "Objeto perdido": "perdidos",
}


def asignar_bucket(tipo: str, prioridad: str, revisar: bool) -> str:
    """Regla de enrutamiento. Lo urgente gana incluso si la IA duda: es más seguro."""
    if tipo == "Seguridad" or prioridad == "Alta":
        return "urgente"
    if revisar or tipo not in _POR_TIPO:
        return "revision"
    return _POR_TIPO[tipo]

# ---------- Tiempo objetivo para resolver un reporte, según su prioridad (minutos) ----------
# Ajústalos a lo que acuerde el equipo. Se usan para marcar "Vencido" y medir "a tiempo".
TIEMPO_OBJETIVO_MIN = {"Alta": 60, "Media": 8 * 60, "Baja": 3 * 24 * 60}

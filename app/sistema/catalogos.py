"""Catálogos de fábrica: tipos, áreas, personas y bandejas con los que arranca el sistema.

El equipo agrega los suyos desde la pantalla (se guardan en la tabla `catalogo`) y
`Servicio.opciones()` junta los dos. Los de aquí son los que la red neuronal conoce desde el inicio;
para sumar uno de fábrica, agrega también sus formas de escribirse en `sintetico.py` y reentrena
(`python -m sistema.modelo`). El último de cada lista es el comodín: «Otro» o «Sin especificar».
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


def bandeja_de(extra: dict | None = None) -> dict:
    """A qué bandeja va cada tipo, con los que agregó el equipo."""
    return {**_POR_TIPO, **(extra or {})}


def asignar_bucket(tipo: str, prioridad: str, revisar: bool, extra: dict | None = None) -> str:
    """Regla de enrutamiento. Lo urgente gana incluso si la IA duda: es más seguro.
    `extra` dice a qué bandeja van los tipos que agregó el equipo."""
    por_tipo = bandeja_de(extra)
    if tipo == "Seguridad" or prioridad == "Alta":
        return "urgente"
    if revisar or tipo not in por_tipo:
        return "revision"
    return por_tipo[tipo]

# ---------- Tiempo objetivo para resolver un reporte, según su prioridad (minutos) ----------
# Ajústalos a lo que acuerde el equipo. Se usan para marcar "Vencido" y medir "a tiempo".
TIEMPO_OBJETIVO_MIN = {"Alta": 60, "Media": 8 * 60, "Baja": 3 * 24 * 60}

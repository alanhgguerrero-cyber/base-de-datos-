"""Generador de datos sintéticos.

Crea mensajes realistas (como llegarían por correo, WhatsApp o radio) junto con su
etiqueta correcta: tipo, área, persona y prioridad. Sirven para entrenar la red
neuronal sin usar mensajes reales de nadie.

Variaciones que mete a propósito, para que el modelo aguante el mundo real:
  - formas distintas de nombrar cada área ("expla central", "la central", "P1"…),
  - formas de presentarse ("Soy Rosario", "Rosario:", "de parte de…", firma al final),
  - saludos, despedidas, formato de correo (Asunto) o de radio,
  - minúsculas, sin acentos y errores de dedo.

Uso:  python -m sistema.sintetico  [n]   → escribe datos/sinteticos.csv
"""
import csv
import random
import sys
import unicodedata
from pathlib import Path

from .catalogos import AREAS, PERSONAS

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"

# ---------- Cómo se escribe cada área ----------
FORMAS_AREA = {
    "H": ["el H", "la H", "el edificio H", "edificio H", "el H", "la torre H"],
    "Explanada Central": ["la explanada central", "explanada central", "la expla central",
                          "expla central", "la central", "la explanada principal"],
    "Explanada H": ["la explanada H", "explanada H", "la expla H", "expla H",
                    "la explanada del H", "la explanada de H"],
    "Puerta 1": ["puerta 1", "la puerta 1", "puerta uno", "P1", "el acceso 1", "la entrada de puerta 1"],
}
PREP = ["en", "en", "por", "cerca de", "afuera de", "junto a"]

FORMAS_PERSONA = {
    "Maricela": ["Maricela", "Maricela", "Mari"],
    "Rosario": ["Rosario", "Rosario", "Chayo"],
    "Leslie": ["Leslie", "Leslie", "Les"],
    "Sofi": ["Sofi", "Sofía", "Sofia"],
}
INTRO = ["Soy {p}, ", "Hola, soy {p}. ", "{p}: ", "{p} reporta que ", "{p} dice que ",
         "De parte de {p}: ", "Habla {p}, ", "Aquí {p}, ", "Buen día, soy {p}. "]
FIRMA = ["\nSaludos, {p}", "\nGracias. {p}", " - {p}", "\nAtte. {p}"]
SALUDO = ["", "", "", "Hola, ", "Buenos días, ", "Buenas tardes, ", "Oigan, ", "Disculpen, "]
CIERRE = ["", "", "", " Gracias.", " Porfa.", " Gracias!", " Quedo atenta.", " Por favor."]

# ---------- Urgencia ----------
URG_ALTA = [" urge", ", es urgente", " ya", " ahorita", ", lo antes posible", " rápido porfa",
            ", es para ya", " de inmediato"]
URG_BAJA = [" para mañana", " para el viernes", " la próxima semana", ", no es urgente",
            " cuando puedan", " para el lunes"]

# ---------- Plantillas por tipo ----------
# {L} = lugar con preposición ("en la expla central"), {L0} = solo el lugar
# {D} = segundo lugar (destino en traslados)
PLANTILLAS = {
    "Falta garrafón": [
        "falta un garrafón {L}", "ya no hay agua {L}", "se acabó el garrafón {L}",
        "pueden cambiar el garrafón {L}", "necesitamos agua {L}", "el garrafón {L} está vacío",
        "{L} no hay agua para tomar", "ocupamos un garrafón {L}", "falta garrafón {L}",
        "se terminó el agua del dispensador {L}", "llevar 2 garrafones {L}",
    ],
    "Traslado": [
        "necesitamos traslado de sillas de {L0} a {D}", "hay que llevar las mesas de {L0} a {D}",
        "pueden mover el templete de {L0} a {D}", "traslado de una persona en silla de ruedas de {L0} a {D}",
        "ocupo que pasen unas cajas de {L0} a {D}", "trasladar material de {L0} a {D}",
        "hay que mover las vallas de {L0} a {D}", "llevar el equipo de sonido de {L0} a {D}",
        "necesito apoyo para trasladar a un visitante de {L0} a {D}",
    ],
    "Evento": [
        "hay evento {L} y necesitamos 50 sillas", "se va a hacer una ceremonia {L}",
        "favor de apoyar con el montaje del evento {L}", "habrá reunión {L}, ocupamos mesas y sonido",
        "evento {L}, necesitamos templete y micrófono", "aviso que hay una presentación {L}",
        "montaje para el evento {L}", "van a dar una conferencia {L}, apoyen con sillas",
        "festival {L}, necesitamos apoyo de personal",
    ],
    "Limpieza": [
        "hay mucha basura {L}", "se derramó café {L}", "pueden mandar a limpiar {L}",
        "los baños {L} están sucios", "hay que barrer {L}", "se tiró un refresco {L}",
        "los botes de basura {L} ya están llenos", "hay vidrios rotos en el piso {L}, hay que recogerlos",
        "está muy sucio {L} después del evento",
    ],
    "Mantenimiento": [
        "se rompió la llave del lavabo {L}", "no prende la luz {L}", "se fundió la lámpara {L}",
        "la puerta {L} no cierra", "hay una fuga de agua {L}", "el aire acondicionado {L} no funciona",
        "una silla rota {L}", "no abre la reja {L}", "se descompuso el elevador {L}",
        "está tirando agua el baño {L}", "no sirve el contacto {L}",
    ],
    "Seguridad": [
        "hay una persona sospechosa {L}", "se están peleando dos personas {L}",
        "alguien entró sin autorización {L}", "se perdió un niño {L}",
        "hay una persona desmayada {L}", "están forzando un candado {L}",
        "un señor está agresivo {L}", "robaron una bolsa {L}",
    ],
    "Objeto perdido": [
        "encontraron una cartera {L}", "se perdió un celular {L}",
        "alguien dejó una mochila {L}", "encontré unas llaves {L}",
        "perdieron unos lentes {L}", "olvidaron una chamarra {L}",
        "hay una credencial tirada {L}",
    ],
    "Otro": [
        "a qué hora cierran", "me pueden pasar el número de recursos humanos",
        "quién está de guardia hoy", "gracias por el apoyo de ayer", "ya quedó lo de la mañana",
        "les recuerdo la junta de las 5", "alguien sabe si hay estacionamiento",
        "buenas noches a todos", "ok enterada", "recibido",
    ],
}
ASUNTO = {"Falta garrafón": ["Falta agua", "Garrafón"], "Traslado": ["Traslado", "Apoyo traslado"],
          "Evento": ["Evento", "Montaje"], "Limpieza": ["Limpieza"], "Mantenimiento": ["Falla", "Mantenimiento"],
          "Seguridad": ["URGENTE", "Seguridad"], "Objeto perdido": ["Objeto perdido", "Encontrado"],
          "Otro": ["Pregunta", "Info"]}


def _sin_acentos(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _error_de_dedo(s, rng):
    pal = s.split(" ")
    for i, w in enumerate(pal):
        if len(w) > 4 and rng.random() < 0.06:
            j = rng.randrange(1, len(w) - 1)
            pal[i] = w[:j] + w[j + 1:] if rng.random() < 0.5 else w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(pal)


def generar_uno(rng: random.Random) -> dict:
    tipo = rng.choices(list(PLANTILLAS), weights=[16, 14, 12, 12, 14, 10, 8, 8])[0]
    plantilla = rng.choice(PLANTILLAS[tipo])

    # Área: los mensajes "Otro" casi nunca dicen lugar; los demás casi siempre.
    reales = [a for a in AREAS if a != "Sin especificar"]
    sin_area = rng.random() < (0.85 if tipo == "Otro" else 0.12)
    area = "Sin especificar" if sin_area else rng.choice(reales)
    if "{L0}" in plantilla:          # traslado: siempre tiene origen y destino
        area = rng.choice(reales)
        destino = rng.choice([a for a in reales if a != area])
        texto = plantilla.replace("{L0}", rng.choice(FORMAS_AREA[area])) \
                         .replace("{D}", rng.choice(FORMAS_AREA[destino]))
    elif area == "Sin especificar":
        texto = plantilla.replace(" {L}", "").replace("{L} ", "").replace("{L}", "")
    else:
        lugar = rng.choice(PREP) + " " + rng.choice(FORMAS_AREA[area])
        texto = plantilla.replace("{L}", lugar)

    # Prioridad
    if tipo == "Seguridad":
        prioridad = "Alta"
        if rng.random() < 0.5:
            texto += rng.choice(URG_ALTA)
    else:
        r = rng.random()
        if r < 0.22:
            prioridad = "Alta"
            texto += rng.choice(URG_ALTA)
        elif r < 0.38 and tipo != "Otro":
            prioridad = "Baja"
            texto += rng.choice(URG_BAJA)
        else:
            prioridad = "Media"
        if tipo == "Mantenimiento" and any(k in texto for k in ("fuga", "tirando agua")):
            prioridad = "Alta"
    if tipo == "Otro" and prioridad == "Alta":
        prioridad = "Media"
        texto = texto.split(",")[0]
        for u in URG_ALTA:
            texto = texto.replace(u, "")

    # Persona que reporta
    persona = "Sin especificar" if rng.random() < 0.22 else rng.choice(PERSONAS[:-1])
    canal = rng.choices(["WhatsApp", "Correo", "Radio", "En persona"], weights=[40, 30, 20, 10])[0]
    if persona != "Sin especificar":
        nombre = rng.choice(FORMAS_PERSONA[persona])
        if rng.random() < 0.7:
            texto = rng.choice(INTRO).format(p=nombre) + texto
        else:
            texto = rng.choice(SALUDO) + texto + rng.choice(FIRMA).format(p=nombre)
    else:
        texto = rng.choice(SALUDO) + texto
    texto += rng.choice(CIERRE)
    texto = texto.replace(" de el ", " del ").replace(" a el ", " al ")

    if canal == "Correo" and rng.random() < 0.7:
        texto = f"Asunto: {rng.choice(ASUNTO[tipo])}\n" + texto
    elif canal == "Radio" and rng.random() < 0.5:
        texto = "Recepción anota: " + texto

    # Ruido de escritura real
    texto = texto[0].upper() + texto[1:] if rng.random() < 0.6 else texto[0].lower() + texto[1:]
    if rng.random() < 0.30:
        texto = _sin_acentos(texto)
    if rng.random() < 0.25:
        texto = texto.lower()
    texto = _error_de_dedo(texto, rng)

    return {"texto": texto, "canal": canal, "tipo": tipo, "area": area,
            "persona": persona, "prioridad": prioridad}


def generar(n: int = 8000, semilla: int = 7) -> list[dict]:
    rng = random.Random(semilla)
    return [generar_uno(rng) for _ in range(n)]


def guardar_csv(filas, ruta: Path = DATOS / "sinteticos.csv"):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["texto", "canal", "tipo", "area", "persona", "prioridad"])
        w.writeheader()
        w.writerows(filas)
    return ruta


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    ruta = guardar_csv(generar(n))
    print(f"{n} mensajes sintéticos en {ruta}")
    for f in generar(6, semilla=99):
        print(f"- [{f['tipo']} | {f['area']} | {f['persona']} | {f['prioridad']}] {f['texto']!r}")

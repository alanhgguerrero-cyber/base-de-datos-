"""Mensajes inventados para el entorno de prueba, cada uno con su respuesta correcta.

Están escritos aparte de `app/sistema/sintetico.py` (con lo que se entrenó la red): otras frases,
otros problemas y otros vicios al escribir. Si se usaran las mismas plantillas, la prueba saldría
inflada. La respuesta correcta es la que daría una persona que conoce el lugar.

Los lugares y personas de fábrica se leen del catálogo; los demás (Cafetería, Ramiro…) son nuevos
a propósito: el sistema no los conoce hasta que alguien los agrega.
"""
import random
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from sistema.catalogos import AREAS, PERSONAS  # noqa: E402
from sistema.sintetico import FORMAS_AREA, FORMAS_PERSONA  # noqa: E402

SE = "Sin especificar"
AREAS_NUEVAS = {"Cafetería": ["la cafetería", "la cafe", "cafetería"], "Biblioteca": ["la biblioteca", "la biblio"],
                "Estacionamiento": ["el estacionamiento", "el estac."], "Auditorio": ["el auditorio", "auditorio"]}
PERSONAS_NUEVAS = {"Ramiro": ["Ramiro"], "Jimena": ["Jimena", "Jime"], "Itzel": ["Itzel"], "Beto": ["Beto", "don Beto"]}

# tipo → [(prioridad correcta, mensaje, solución)].  {A} = lugar, {B} = destino
BANCO = {
    "Falta garrafón": [
        ("Media", "el dispensador de {A} ya no tiene ni gota", "Se cambió el garrafón"),
        ("Media", "nos quedamos sin agua para beber en {A}, traen otro bidón?", "Se llevaron 2 garrafones"),
        ("Media", "aquí en {A} ya van dos días pidiendo garrafón y nada", "Se cambió el garrafón y se dejó uno de reserva"),
        ("Alta", "hay gente con mucho calor en {A} y no tenemos agua, manden garrafones en este momento", "Se llevaron 4 garrafones y vasos"),
        ("Baja", "para la otra semana apunten 3 garrafones de reserva en {A}", "Se dejaron 3 garrafones"),
        ("Media", "ya casi se termina el agua del bebedero en {A}", "Se rellenó el bebedero"),
        ("Media", "el garrafón de {A} sabe raro, lo pueden cambiar?", "Se retiró el garrafón y se avisó al proveedor"),
        ("Media", "me regalan un garrafoncito para {A} si son tan amables", "Se cambió el garrafón"),
        ("Media", "sin agüita en {A} otra vez", "Se cambió el garrafón"),
    ],
    "Traslado": [
        ("Media", "ocupamos que se lleven 30 sillas que están en {A}, van para {B}", "Se movieron 30 sillas"),
        ("Media", "me ayudan a cargar una impresora desde {A} hasta {B}? pesa mucho", "Se movió la impresora con diablito"),
        ("Baja", "cuando tengan chance pasen unos archiveros de {A} a {B}", "Se movieron 3 archiveros"),
        ("Alta", "el conferencista ya está en {A} y su equipo sigue sin llegar a {B}, necesitamos quien lo cargue ahora mismo", "Se llevó el equipo del ponente"),
        ("Media", "falta quién pase las lonas de {A} para {B}", "Se movieron las lonas"),
        ("Media", "una señora mayor no puede caminar, está en {A} y va a {B}, tendrán silla de ruedas?", "Se acompañó a la persona en silla de ruedas"),
        ("Media", "regresen por favor las mesas que dejaron en {A}, son de {B}", "Se devolvieron las mesas"),
        ("Media", "paquetería en {A}, hay que subirla a {B}", "Se entregó la paquetería"),
    ],
    "Evento": [
        ("Media", "el jueves tenemos graduación en {A}, van a hacer falta 120 sillas y tarima", "Se montaron tarima y 120 sillas"),
        ("Media", "quién apoya con las mamparas de la expo en {A}?", "Se montaron las mamparas"),
        ("Alta", "ya empezó la conferencia en {A} y no sirve el micrófono, nadie escucha nada", "Se cambió el micrófono y la consola"),
        ("Baja", "vayan apartando mantelería para el convivio de fin de mes en {A}", "Se apartó la mantelería"),
        ("Media", "vienen 60 personas a la plática de salud en {A}, falta acomodar el lugar", "Se acomodó el lugar"),
        ("Media", "necesitamos proyector y extensión para el taller de {A} a las 4", "Se instaló el proyector"),
        ("Media", "se cambia la feria del libro a {A}, hay que mover el montaje", "Se cambió el montaje"),
        ("Media", "quedó puesto todo lo del concierto en {A}, ya pueden desmontar", "Se desmontó el equipo"),
    ],
    "Limpieza": [
        ("Media", "no hay papel en los sanitarios de {A}", "Se surtió papel y jabón"),
        ("Media", "huele horrible en {A}, creo que es el bote", "Se vació y se lavó el bote"),
        ("Media", "vomitó un niño en {A}, ocupan pasar a trapear", "Se limpió y se desinfectó"),
        ("Alta", "hay aceite tirado en las escaleras de {A} y ya se resbalaron dos personas", "Se limpió y se puso señal de piso mojado"),
        ("Baja", "los vidrios de {A} están opacos, luego les dan una pasada", "Se lavaron los vidrios"),
        ("Media", "quedó todo pegajoso en {A} por los refrescos de ayer", "Se trapeó con desengrasante"),
        ("Media", "ya se desbordaron los contenedores de {A}", "Se vaciaron los contenedores"),
        ("Media", "hay popó de paloma en todas las bancas de {A}", "Se tallaron las bancas"),
        ("Media", "falta jabón en {A}", "Se surtió jabón"),
    ],
    "Mantenimiento": [
        ("Alta", "se está inundando {A}, sale agua del techo", "Se cerró la llave general y se selló la tubería"),
        ("Alta", "huele a quemado en el tablero de luz de {A}", "Se cortó la energía y se cambió la pastilla"),
        ("Media", "el contacto de {A} da toques", "Se cambió el contacto"),
        ("Media", "gotera en {A} cada que llueve", "Se impermeabilizó la zona"),
        ("Media", "la chapa de {A} se barrió, no podemos cerrar", "Se cambió la chapa"),
        ("Alta", "hay una persona atorada en el elevador de {A}!!", "Se liberó a la persona y se reinició el elevador"),
        ("Baja", "rechina mucho la puerta de {A}, nada grave", "Se engrasaron las bisagras"),
        ("Media", "se fue la luz en la mitad de {A}", "Se restableció el circuito"),
        ("Media", "el excusado de {A} no deja de correr", "Se cambió el flotador"),
        ("Media", "parpadean los focos de {A} y marea", "Se cambiaron los focos"),
        ("Alta", "se cayó un pedazo de plafón en {A}, casi le pega a alguien", "Se acordonó y se retiró el plafón"),
        ("Media", "el clima de {A} avienta aire caliente", "Se recargó el gas del equipo"),
    ],
    "Seguridad": [
        ("Alta", "un tipo está siguiendo a las muchachas por {A}", "Se acompañó a las personas y se retiró al sujeto"),
        ("Alta", "se metieron a la bodega de {A}, está la puerta abierta y faltan cosas", "Se levantó reporte y se revisaron cámaras"),
        ("Alta", "se desvaneció un señor en {A}, no responde", "Se dio primeros auxilios y llegó la ambulancia"),
        ("Alta", "hay unos borrachos molestando en {A}", "Se les pidió retirarse"),
        ("Alta", "dejaron una maleta sola en {A} desde hace rato y nadie sabe de quién es", "Se revisó la maleta; era de un visitante"),
        ("Alta", "se agarraron a golpes afuera de {A}", "Se separó a las personas"),
        ("Alta", "un perro anda queriendo morder a la gente en {A}", "Se resguardó al perro"),
        ("Alta", "le abrieron el carro a una maestra en {A}", "Se levantó reporte y se revisaron cámaras"),
    ],
    "Objeto perdido": [
        ("Media", "de casualidad no han visto un termo azul? lo dejé en {A}", "Se encontró y se entregó"),
        ("Media", "tengo aquí un monedero que se quedó en {A}, a quién se lo doy?", "Se resguardó en recepción"),
        ("Media", "se me cayeron los audífonos por {A}", "No se encontró; quedó en la lista"),
        ("Media", "un alumno dejó su laptop en {A}, la tengo guardada", "Se entregó a su dueño"),
        ("Media", "creo que dejé mi suéter gris en {A}", "Se encontró y se entregó"),
        ("Media", "hallamos una INE en {A}", "Se resguardó en recepción"),
    ],
    "Otro": [
        ("Media", "ya vino alguien a ver lo que reporté?", ""), ("Media", "sigo esperando respuesta de lo de hace rato", ""),
        ("Media", "jajaja no manches", ""), ("Media", "Gana dinero desde casa, pregúntame cómo", ""),
        ("Media", "cuál es la clave del wifi?", ""), ("Media", "mil gracias, quedó perfecto", ""),
        ("Media", "👍", ""), ("Media", "me equivoqué de chat, perdón", ""), ("Media", "mañana no voy a poder ir", ""),
        ("Media", "tienen el teléfono de contabilidad?", ""),
    ],
}
PESOS = {"Falta garrafón": 17, "Traslado": 13, "Evento": 10, "Limpieza": 17, "Mantenimiento": 20, "Seguridad": 7,
         "Objeto perdido": 8, "Otro": 8}
DETALLE = ["", "", "", "el segundo piso de ", "los baños de ", "el pasillo de ", "la entrada de "]
CANALES = {"WhatsApp": 46, "Correo": 20, "Radio": 14, "En persona": 8, "Llamada": 6, "Formulario": 6}
HORAS = [.3, .2, .1, .1, .1, .4, 1.5, 5, 9, 10, 8, 7, 8, 9, 7, 6, 7, 8, 6, 4, 2.5, 1.5, .9, .5]
LEGAL = ("\n\n--\nCoordinación de Servicios\nEste correo y sus anexos son confidenciales. Si lo recibió por error, "
         "bórrelo y avise de inmediato al remitente.")


def _sin_acentos(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _ruido(t, r):
    """Como se escribe de verdad: sin acentos, abreviado, con dedazos o dictado."""
    if r.random() < .45:
        t = _sin_acentos(t)
    if r.random() < .5:
        t = t.lower()
    if r.random() < .25:
        for a, b in ((" que ", " q "), ("por favor", "x fa"), (" para ", " pa "), (" también", " tmb")):
            t = t.replace(a, b)
    if r.random() < .3:                                            # dedazos
        ps = t.split(" ")
        for i, w in enumerate(ps):
            if len(w) > 4 and w.isalpha() and r.random() < .12:
                j = r.randrange(1, len(w) - 1)
                ps[i] = r.choice([w[:j] + w[j + 1:], w[:j] + w[j + 1] + w[j] + w[j + 2:], w[:j] + w[j] + w[j:]])
        t = " ".join(ps)
    if r.random() < .12:                                           # dictado: sin signos y con muletillas
        t = r.choice(["eh oye mira es que ", "bueno pues fíjate que ", "este hola qué tal "]) + t.translate(str.maketrans("", "", ",.?!¿¡"))
    return t + (r.choice([" 🙏", " 😫", " ‼️", " 🙏🙏"]) if r.random() < .12 else "")


def _lugar(area, r):
    return r.choice((FORMAS_AREA | AREAS_NUEVAS)[area]) if area != SE else ""


def _poner(t, marca, frase):
    """Pone el lugar donde va; si no se dice el lugar, quita también la preposición."""
    if frase:
        return t.replace(marca, frase)
    for p in (" en ", " de ", " por ", " para ", " afuera de "):
        t = t.replace(p + marca, "")
    return t.replace(marca, "aquí")


def uno(r: random.Random) -> dict:
    tipo = r.choices(list(PESOS), weights=PESOS.values())[0]
    prioridad, texto, solucion = r.choice(BANCO[tipo])
    frase = texto
    fab = AREAS[:-1]
    x = r.random()
    area = SE if tipo == "Otro" or x < .12 else r.choice(list(AREAS_NUEVAS)) if x < .30 else r.choice(fab)
    if "{B}" in texto:
        area = r.choice(fab) if area == SE else area
        texto = texto.replace("{B}", _lugar(r.choice([a for a in fab if a != area]), r))
        texto = texto.replace("{A}", _lugar(area, r))
    elif "{A}" in texto:
        f = _lugar(area, r)
        texto = _poner(texto, "{A}", (r.choice(DETALLE) + f) if f else "")
    for a, b in ((" de el ", " del "), (" a el ", " al ")):
        texto = texto.replace(a, b)
    if prioridad == "Media" and tipo != "Otro" and r.random() < .08:
        prioridad, texto = "Alta", texto + r.choice([", córranle", ", es para YA", ", nos urge muchísimo"])
    persona = r.choice(list(PERSONAS_NUEVAS)) if r.random() < .25 else r.choice(PERSONAS[:-1])
    canal = r.choices(list(CANALES), weights=CANALES.values())[0]
    # por WhatsApp y correo mucha gente no se presenta: se sabe quién es por su número o su correo
    dicho = r.random() < {"WhatsApp": .38, "Correo": .7, "Formulario": .6}.get(canal, .85)
    texto = _ruido(texto, r)
    if dicho:
        n = r.choice((FORMAS_PERSONA | PERSONAS_NUEVAS)[persona])
        texto = r.choice(["{n} por aquí, {t}", "{t}. Atentamente {n}", "les escribe {n}. {t}", "{n} avisa: {t}", "{t} (soy {n})"]).format(n=n, t=texto)
    if canal == "Correo":
        texto = f"Asunto: {r.choice(['Apoyo', 'Reporte', 'RV: pendiente', 'Buen día', 'Solicitud'])}\n{texto}" + (LEGAL if r.random() < .35 else "")
    return {"texto": texto, "canal": canal, "tipo": tipo, "area": area, "persona": persona, "dicho": dicho,
            "prioridad": prioridad, "solucion": solucion, "frase": frase, "incidente": None, "medio": "texto"}


def remitente(persona) -> tuple[str, str]:
    """Siempre el mismo número y correo por persona, como en la vida real."""
    i = [*PERSONAS[:-1], *PERSONAS_NUEVAS].index(persona)
    return f"52155555501{i:02d}", f"persona{i + 1}@ejemplo.mx"


def dos_semanas(semilla=2026, inicio="2026-11-30") -> list[dict]:
    """Más de 400 mensajes en 14 días, con horas pico, noches, fines de semana y días difíciles."""
    r = random.Random(semilla)
    d0, msgs = datetime.strptime(inicio, "%Y-%m-%d"), []

    def cuando(dia, h=None, ventana=60):
        if h is None:
            h = r.choices(range(24), weights=HORAS)[0]
            ventana = 60
        return d0 + timedelta(days=dia, hours=h, minutes=r.uniform(0, ventana), seconds=r.randrange(60))

    for dia in range(14):
        n = {5: 13, 6: 7}.get(dia % 7, r.randint(26, 34))
        msgs += [{**uno(r), "t": cuando(dia)} for _ in range(n)]

    def rafaga(dia, h, ventana, tipos, n):
        k = 0
        while k < n:
            m = uno(r)
            if m["tipo"] in tipos:
                msgs.append({**m, "t": cuando(dia, h, ventana)})
                k += 1
    rafaga(2, 16, 90, ("Mantenimiento", "Limpieza"), 34)             # tormenta
    rafaga(7, 8, 180, ("Traslado", "Evento", "Falta garrafón"), 26)  # día de evento grande

    # el mismo problema, reportado por varias personas con otras palabras
    inc = 0
    for m in r.sample([m for m in msgs if m["tipo"] in ("Mantenimiento", "Limpieza", "Seguridad") and m["area"] != SE], 14):
        inc += 1
        m["incidente"] = inc
        for _ in range(r.randint(1, 3)):
            k = uno(r)
            pri, tx, _s = next(b for b in BANCO[m["tipo"]] if b[2] == m["solucion"])
            fr = tx
            tx = _ruido(_poner(tx, "{A}", _lugar(m["area"], r)), r)
            msgs.append({**k, "texto": r.choice(["oigan ", "también lo vi: ", "", "reporto que "]) + tx, "canal": "WhatsApp", "dicho": False,
                         "tipo": m["tipo"], "area": m["area"], "prioridad": m["prioridad"], "solucion": m["solucion"], "frase": fr,
                         "incidente": inc, "t": m["t"] + timedelta(minutes=r.uniform(2, 40))})
    for m in msgs:                                                   # fotos con texto y notas de voz
        if m["canal"] == "WhatsApp" and m["tipo"] != "Otro":
            x = r.random()
            m["medio"] = "foto" if x < .10 else "audio" if x < .15 else "texto"
    msgs.sort(key=lambda m: m["t"])
    for i, m in enumerate(msgs):
        m["n"] = i
        m["t"] = m["t"].replace(microsecond=0)
    return msgs


if __name__ == "__main__":
    from collections import Counter
    ms = dos_semanas()
    print(len(ms), "mensajes;", dict(Counter(m["tipo"] for m in ms)), dict(Counter(m["medio"] for m in ms)))
    for m in ms[::25]:
        print(m["t"], m["canal"], [m["tipo"], m["area"], m["prioridad"]], repr(m["texto"][:130]))

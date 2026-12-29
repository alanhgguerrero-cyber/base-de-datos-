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
import json
import random
import sys
import unicodedata
from pathlib import Path

from . import palabras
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
PREP = ["en", "en", "en", "por", "cerca de", "afuera de", "junto a", "en la planta baja de", "en las escaleras de", "en los sanitarios de",
        "en una oficina de", "en la azotea de", "en el salón grande de", "hasta arriba de", "a un lado de"]
# lugares y nombres que NO están en las listas: la red debe contestar «Sin especificar», no el más parecido
OTROS_LUGARES = ["la cocina", "el comedor", "el gimnasio", "el laboratorio", "la bodega", "el salón 4", "la enfermería", "la sala de juntas", "el patio", "la caseta",
                 "la librería", "el taller de carpintería", "la cancha", "la recepción", "el jardín", "la oficina de pagos", "el edificio B", "el pasillo del fondo"]
OTRAS_PERSONAS = ["Fernanda", "Luis", "Óscar", "Patricia", "Jorge", "Elena", "Raúl", "Carmen", "Miguel", "Lupita", "Toño", "Daniela", "la maestra Olga", "don Chema"]

FORMAS_PERSONA = {
    "Maricela": ["Maricela", "Maricela", "Mari"],
    "Rosario": ["Rosario", "Rosario", "Chayo"],
    "Leslie": ["Leslie", "Leslie", "Les"],
    "Sofi": ["Sofi", "Sofía", "Sofia"],
}
INTRO = ["Soy {p}, ", "Hola, soy {p}. ", "{p}: ", "{p} reporta que ", "{p} dice que ",
         "De parte de {p}: ", "Habla {p}, ", "Aquí {p}, ", "Buen día, soy {p}. ", "Les habla {p}. ", "{p} comenta que ", "Me dice {p} que ", "Llamó {p}: ", "{p} pregunta si ", "{p} pide apoyo, "]
FIRMA = ["\nSaludos, {p}", "\nGracias. {p}", " - {p}", "\nAtte. {p}", "\nCordialmente, {p}", " (reporta {p})", ". Firma {p}", "\n{p}"]
SALUDO = ["", "", "", "Hola, ", "Buenos días, ", "Buenas tardes, ", "Oigan, ", "Disculpen, ", "Buenas, ", "Qué tal, ", "Una pregunta, ", "Equipo, ", "Para avisar que "]
CIERRE = ["", "", "", " Gracias.", " Porfa.", " Gracias!", " Quedo atenta.", " Por favor.", " Saludos.", " Quedo pendiente", " si son tan amables", "?", "!!", " de favor"]

# ---------- Urgencia ----------
URG_ALTA = [" urge", ", es urgente", ", ahorita mismo", ", lo antes posible", " rápido porfa",
            ", es para ya", " de inmediato", ", apúrense", ", cuanto antes", " ahora mismo", ", es una emergencia", " en este momento", " con urgencia"]
URG_BAJA = [" para mañana", " para el viernes", " la próxima semana", ", no es urgente",
            " cuando puedan", " para el lunes", ", sin prisa", " cuando tengan tiempo", ", no corre prisa", " a fin de mes", ", con calma", " la siguiente semana"]

# ---------- Plantillas por tipo ----------
# {L} = lugar con preposición ("en la expla central"), {L0} = solo el lugar
# {D} = segundo lugar (destino en traslados)
PLANTILLAS = {
    "Falta garrafón": [
        "falta un garrafón {L}", "ya no hay agua {L}", "se acabó el garrafón {L}",
        "pueden cambiar el garrafón {L}", "necesitamos agua {L}", "el garrafón {L} está vacío",
        "{L} no hay agua para tomar", "ocupamos un garrafón {L}", "falta garrafón {L}",
        "se terminó el agua del dispensador {L}", "llevar 2 garrafones {L}",
        "el bebedero {L} está seco", "ya no sale agua del dispensador {L}", "traigan más garrafones {L}",
        "la gente tiene sed {L}, no hay agua para tomar", "se nos terminó el agua purificada {L}", "hace falta agua potable {L}",
        "podrían rellenar el bebedero {L}", "quedan solo unos vasos de agua {L}", "necesitan reponer el garrafón {L}",
        "no han traído el garrafón {L}", "el agua del garrafón {L} sale con mal sabor", "hay que surtir garrafones {L}",
        "piden dos garrafones más {L}", "quién trae el agua {L}", "tráiganos agua embotellada {L}", "el enfriador de agua {L} se quedó vacío",
        "nadie ha cambiado el garrafón {L} desde el lunes", "aparten unos garrafones llenos {L}",
        "los muchachos no tienen qué tomar {L}, ya ni agua hay", "nos hace falta un garrafón de agua {L}",
    ],
    "Traslado": [
        "necesitamos traslado de sillas de {L0} a {D}", "hay que llevar las mesas de {L0} a {D}",
        "pueden mover el templete de {L0} a {D}", "traslado de una persona en silla de ruedas de {L0} a {D}",
        "ocupo que pasen unas cajas de {L0} a {D}", "trasladar material de {L0} a {D}",
        "hay que mover las vallas de {L0} a {D}", "llevar el equipo de sonido de {L0} a {D}",
        "necesito apoyo para trasladar a un visitante de {L0} a {D}",
        "me ayudan a pasar un escritorio de {L0} a {D}", "llévense estos muebles de {L0}, van a {D}", "hay que subir unos paquetes de {L0} a {D}",
        "quién puede cargar unas cajas pesadas de {L0} hacia {D}", "recoger documentos {L0} y entregarlos en {D}", "regresar las mesas de {L0} a {D}",
        "una visita con bastón necesita que la acompañen de {L0} a {D}", "ocupamos un diablito para mover un refrigerador de {L0} a {D}",
        "llegó mercancía a {L0}, llevarla a {D}", "bajen el pizarrón de {L0} y déjenlo en {D}", "transportar computadoras de {L0} a {D}",
        "las bancas de {L0} son de {D}, hay que devolverlas", "faltan manos para llevar una vitrina de {L0} a {D}",
        "mudanza de oficina de {L0} a {D}", "apoyo para llevar a un adulto mayor de {L0} a {D}",
        "los botes de pintura están en {L0} y se necesitan en {D}", "el material sigue en {L0}, pásenlo a {D}",
        "que alguien lleve estas sillas a {D}, están en {L0}",
    ],
    "Evento": [
        "hay evento {L} y necesitamos 50 sillas", "se va a hacer una ceremonia {L}",
        "favor de apoyar con el montaje del evento {L}", "habrá reunión {L}, ocupamos mesas y sonido",
        "evento {L}, necesitamos templete y micrófono", "aviso que hay una presentación {L}",
        "montaje para el evento {L}", "van a dar una conferencia {L}, apoyen con sillas",
        "festival {L}, necesitamos apoyo de personal",
        "el sábado es la posada {L}, ocupamos manteles", "falla el sonido en plena ceremonia {L}", "necesitamos presídium para la inauguración {L}",
        "pongan 80 sillas {L} para el congreso", "van a ser 200 invitados {L}, falta acomodar mesas", "quién monta la carpa {L}",
        "ya pueden quitar el templete {L}, el evento terminó", "cambió la sede del curso, ahora es {L}", "reservar bocinas para la función {L}",
        "se necesita pantalla y extensión para la plática {L}", "el ponente pide un atril {L}", "montar stands para la muestra {L}",
        "ensayo del coro {L}, requieren micrófonos", "hay entrega de diplomas {L}, falta el arreglo del lugar",
        "no hay suficientes sillas para la asamblea {L}", "colocar lonas para el desfile {L}", "convivio del personal {L}, apoyen con mesas largas",
        "la exposición {L} abre mañana y faltan mamparas", "desmontar el escenario {L}", "van a proyectar una película {L}, ocupamos cañón",
    ],
    "Limpieza": [
        "hay mucha basura {L}", "se derramó café {L}", "pueden mandar a limpiar {L}",
        "los baños {L} están sucios", "hay que barrer {L}", "se tiró un refresco {L}",
        "los botes de basura {L} ya están llenos", "hay vidrios rotos en el piso {L}, hay que recogerlos",
        "está muy sucio {L} después del evento",
        "se acabó el papel de baño {L}", "ya no hay jabón de manos {L}", "apesta horrible {L}", "huele a drenaje sucio {L}, pasen a lavar",
        "alguien vomitó {L}", "el piso está pegajoso {L}", "hay lodo por todos lados {L}", "los contenedores {L} ya no tienen tapa de tanta basura",
        "hay un charco de refresco {L} y la gente se resbala", "sacudir el polvo {L}", "trapear {L} por favor", "dejaron un cochinero {L}",
        "ventanas llenas de polvo {L}", "excremento de pájaro {L}", "las mesas {L} quedaron manchadas de salsa", "recoger las hojas secas {L}",
        "hay telarañas {L}", "tiraron aceite {L}, está muy resbaloso", "falta escoba y trapeador {L}", "necesitamos que desinfecten {L}",
        "los sanitarios {L} no se han lavado hoy", "hay restos de comida {L}",
    ],
    "Mantenimiento": [
        "se rompió la llave del lavabo {L}", "no prende la luz {L}", "se fundió la lámpara {L}",
        "la puerta {L} no cierra", "hay una fuga de agua {L}", "el aire acondicionado {L} no funciona",
        "una silla rota {L}", "no abre la reja {L}", "se descompuso el elevador {L}",
        "está tirando agua el baño {L}", "no sirve el contacto {L}",
        "se tapó el excusado {L}", "el inodoro no descarga {L}", "la chapa se atoró {L}", "la cerradura no gira {L}", "hay humedad en la pared {L}",
        "cae agua del techo {L}", "truenan chispas en el enchufe {L}", "los focos parpadean {L}", "se botó la pastilla de la luz {L}",
        "no hay luz {L}", "el elevador se quedó parado {L} con gente adentro", "el clima no enfría {L}", "el ventilador hace mucho ruido {L}",
        "se desprendió una lámina del techo {L}", "se está cayendo el barandal {L}", "una loseta levantada {L}", "la regadera gotea {L}",
        "se quebró una ventana {L}", "la bisagra de la puerta está floja {L}", "el portón eléctrico no responde {L}",
        "se reventó un tubo {L} y sale mucha agua", "se está metiendo el agua {L}", "el apagador da corriente {L}", "la coladera está tapada {L}",
        "hay un cable colgando {L}", "se rompió una butaca {L}", "arreglar la fuga del tinaco {L}", "se zafó el tubo del lavabo {L}",
        "sale humo de un contacto {L}",
    ],
    "Seguridad": [
        "hay una persona sospechosa {L}", "se están peleando dos personas {L}",
        "alguien entró sin autorización {L}", "se perdió un niño {L}",
        "hay una persona desmayada {L}", "están forzando un candado {L}",
        "un señor está agresivo {L}", "robaron una bolsa {L}",
        "un hombre está molestando a la gente {L}", "hay unos tipos tomando alcohol {L}", "rompieron un candado y se metieron {L}",
        "intentaron robarse una bicicleta {L}", "una mujer se desmayó {L}, llamen a la ambulancia", "alguien trae una navaja {L}",
        "dejaron un paquete sospechoso {L}", "una persona se cayó y está sangrando {L}", "están rayando las paredes {L}",
        "hay un perro agresivo suelto {L}", "un señor alterado está gritando y amenazando {L}", "una niña anda sola buscando a su mamá {L}",
        "se brincaron la barda {L}", "le robaron el celular a una visitante {L}", "rompieron el vidrio de un coche {L}",
        "hay jaloneos y empujones {L}", "una persona convulsiona {L}", "quieren entrar por la fuerza {L}",
        "un desconocido está tomando fotos a los niños {L}", "hay un pleito {L}, vengan", "un trabajador se lastimó el brazo {L}",
        "acosaron a una compañera {L}",
    ],
    "Objeto perdido": [
        "encontraron una cartera {L}", "se perdió un celular {L}",
        "alguien dejó una mochila {L}", "encontré unas llaves {L}",
        "perdieron unos lentes {L}", "olvidaron una chamarra {L}",
        "hay una credencial tirada {L}",
        "olvidé mi paraguas {L}", "perdí mi gafete {L}", "no encuentro mi cargador, creo que quedó {L}", "alguien vio una gorra negra {L}",
        "me hallé un reloj {L}, quién lo busca", "tengo guardada una sudadera que dejaron {L}", "una señora extravió su monedero {L}",
        "se me olvidó la lonchera {L}", "dejaron una tableta {L}", "recogí una tarjeta de banco {L}", "busco unos aretes que se me cayeron {L}",
        "quedó una bolsa con libros {L}, ya la guardé", "preguntan por una carpeta azul que se quedó {L}", "apareció una llave de coche {L}",
        "mi hijo perdió su mochila {L}", "de quién es esta agenda que estaba {L}", "se quedó una computadora {L}, está en recepción",
        "reportan extraviada una identificación {L}",
    ],
    "Otro": [
        "a qué hora cierran", "me pueden pasar el número de recursos humanos",
        "quién está de guardia hoy", "gracias por el apoyo de ayer", "ya quedó lo de la mañana",
        "les recuerdo la junta de las 5", "alguien sabe si hay estacionamiento",
        "buenas noches a todos", "ok enterada", "recibido",
        "buen fin de semana a todos", "ya pagaron la quincena?", "me pasas el correo de sistemas", "perdón, número equivocado",
        "felicidades por el evento", "jajaja sí es cierto", "nos vemos al rato", "quién trae las tortas", "aprovecha esta promoción, haz clic aquí",
        "alguien contestó lo que pregunté?", "cuál es el horario de mañana", "cambio y fuera", "estoy en junta, luego marco",
        "cómo se conecta uno al internet", "sí, enseguida", "todavía no me responden", "hoy salgo temprano", "manden el formato de vacaciones",
        "está lloviendo muy fuerte", "prueba de mensaje", "muy amables, ya quedó", "crédito inmediato sin buró", "ese mensaje no era para este grupo",
        "qué día es la junta",
    ],
}
ASUNTO = {"Falta garrafón": ["Falta agua", "Garrafón"], "Traslado": ["Traslado", "Apoyo traslado"],
          "Evento": ["Evento", "Montaje"], "Limpieza": ["Limpieza"], "Mantenimiento": ["Falla", "Mantenimiento"],
          "Seguridad": ["URGENTE", "Seguridad"], "Objeto perdido": ["Objeto perdido", "Encontrado"],
          "Otro": ["Pregunta", "Info"]}


def _frases() -> dict[str, list[tuple[str, str]]]:
    """Frases completas con su prioridad (datos/frases.json): enseñan a reconocer urgencias que no traen la palabra «urge».
    Es el mejor lugar para agregar las de tu trabajo: {A} es el lugar y {B} el destino. Después hay que reentrenar."""
    ruta, out = DATOS / "frases.json", {}
    for f in json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else []:
        out.setdefault(f["tipo"], []).append((f["frase"], f["prioridad"]))
    return out


FRASES = _frases()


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
    fija = None
    if tipo in FRASES and rng.random() < .42:
        plantilla, fija = rng.choice(FRASES[tipo])
        if "{B}" not in plantilla:
            plantilla = plantilla.replace("en {A}", "{L}")                              # {L} ya trae su preposición
        plantilla = plantilla.replace("{A}", "{L0}").replace("{B}", "{D}")
    else:
        plantilla = rng.choice(PLANTILLAS[tipo])

    # Área: los mensajes "Otro" casi nunca dicen lugar; los demás casi siempre.
    reales = [a for a in AREAS if a != "Sin especificar"]
    sin_area = "{" not in plantilla or rng.random() < (0.85 if tipo == "Otro" else 0.12)
    area = "Sin especificar" if sin_area else rng.choice(reales)
    if "{L0}" in plantilla and "{D}" not in plantilla:            # «el foco de {A} no prende»
        if sin_area:
            texto = plantilla.replace("{L0}", rng.choice(OTROS_LUGARES))
        else:
            texto = plantilla.replace("{L0}", rng.choice(FORMAS_AREA[area]))
    elif "{L0}" in plantilla and rng.random() < 0.12:              # salen de un lugar que no está en la lista
        area = "Sin especificar"
        a, b = rng.sample(OTROS_LUGARES, 2)
        texto = plantilla.replace("{L0}", a).replace("{D}", b)
    elif "{L0}" in plantilla:          # traslado: siempre tiene origen y destino
        area = rng.choice(reales)
        destino = rng.choice([a for a in reales if a != area])
        texto = plantilla.replace("{L0}", rng.choice(FORMAS_AREA[area])) \
                         .replace("{D}", rng.choice(FORMAS_AREA[destino]))
    elif area == "Sin especificar" and rng.random() < 0.5 and "{L}" in plantilla:
        texto = plantilla.replace("{L}", rng.choice(PREP[:6]) + " " + rng.choice(OTROS_LUGARES))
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
    elif fija and (fija != "Media" or rng.random() < .85):
        prioridad = fija
        if fija == "Alta" and rng.random() < .15:
            texto += rng.choice(URG_ALTA)
        if tipo != "Otro" and palabras.urgencia(texto)[0] == "Alta":
            prioridad = "Alta"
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
        if tipo != "Otro" and (palabras.urgencia(texto)[0] == "Alta" or tipo == "Mantenimiento" and any(k in texto for k in ("fuga", "tirando agua"))):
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
    elif rng.random() < 0.3:                                       # se presenta alguien que no está en la lista
        texto = rng.choice(INTRO).format(p=rng.choice(OTRAS_PERSONAS)) + texto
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


MULETILLAS = ["eh oye mira es que ", "bueno pues fíjate que ", "este hola qué tal ", "pues nada que ", "oye ", "mira ", "les cuento que "]
VECES = 6                  # cuántas versiones de cada frase ve la red que decide el tipo


def frases_para_tema(veces: int = VECES, semilla: int = 1) -> list[dict]:
    """Ejemplos para el tipo y la prioridad: cada plantilla y cada frase cuentan lo mismo. El lugar va como «zlugar» (ver tema.py)."""
    rng, out = random.Random(semilla), []
    todas = [(t, p.replace("{L0}", "{A}").replace("{D}", "{B}").replace("{L}", "en {A}"), None) for t, ps in PLANTILLAS.items() for p in ps]
    todas += [(t, f, p) for t, fs in FRASES.items() for f, p in fs]
    for grupo, (tipo, frase, fija) in enumerate(todas):
        for _ in range(veces):
            t, pri, r = frase, fija, rng.random()
            if "{B}" not in t and r < .12:                                     # no dice dónde
                t = t.replace(" en {A}", "").replace(" de {A}", "").replace("{A}", "")
            elif "{B}" not in t and r < .24:
                t = t.replace("{A}", rng.choice(OTROS_LUGARES))
            t = t.replace("{A}", "zlugar").replace("{B}", "zlugar")
            if pri is None:
                r = rng.random()
                if tipo == "Seguridad":
                    pri = "Alta"
                elif r < .15 and tipo != "Otro":
                    t, pri = t + rng.choice(URG_ALTA), "Alta"
                elif r < .25 and tipo != "Otro":
                    t, pri = t + rng.choice(URG_BAJA), "Baja"
                else:
                    pri = "Alta" if tipo != "Otro" and palabras.urgencia(t)[0] == "Alta" else "Media"
            if rng.random() < .6:                                              # como se escribe de verdad
                for a, b in ((" que ", " q "), ("por favor", "x fa"), (" para ", " pa "), (" también", " tmb")):
                    t = t.replace(a, b) if rng.random() < .25 else t
                t = _error_de_dedo(t, rng)
                t = rng.choice(MULETILLAS) + t if rng.random() < .12 else t
            ps = t.split()
            if len(ps) > 6 and rng.random() < .3:
                ps.pop(rng.randrange(len(ps)))
            t = " ".join(ps)
            if rng.random() < .1:
                t = rng.choice(INTRO).format(p=rng.choice(OTRAS_PERSONAS)) + t
            out.append({"texto": t, "tipo": tipo, "prioridad": pri, "grupo": grupo})
    return out


CUANTOS = 13000            # ejemplos para la red que reconoce personas y lugares


def generar(n: int = CUANTOS, semilla: int = 7) -> list[dict]:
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
    n = int(sys.argv[1]) if len(sys.argv) > 1 else CUANTOS
    ruta = guardar_csv(generar(n))
    print(f"{n} mensajes sintéticos en {ruta}")
    for f in generar(6, semilla=99):
        print(f"- [{f['tipo']} | {f['area']} | {f['persona']} | {f['prioridad']}] {f['texto']!r}")

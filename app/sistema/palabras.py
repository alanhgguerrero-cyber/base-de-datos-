"""Palabras que el sistema reconoce sin depender de la red neuronal.

La red aprende de ejemplos y puede dudar cuando alguien escribe distinto. Estas listas la apoyan:
  URGENTE   si aparece una, la prioridad es Alta (es más seguro equivocarse por exceso);
  SIN_PRISA si aparece una y no hay nada urgente, la prioridad es Baja;
  PISTAS    palabras propias de cada tipo: empujan la decisión de la red, no la sustituyen.

PARA AGREGAR LAS DE TU TRABAJO: escríbelas en minúsculas y sin acentos. Una palabra que termina en
* acepta cualquier final («inund*» vale para inundó, inundado, inundación). No hay que reentrenar.
"""
import re
import unicodedata

URGENTE = """
urge* | urgente* | emergencia* | auxilio | socorro | de inmediato | inmediatamente | cuanto antes | lo antes posible | ahorita mismo | ahora mismo | en este momento
para ya | ya mismo | rapido | apurense | apurate | corran* | correle | corranle
fuego | incendi* | humo | se quema* | quemando* | quemado | se quemo | huele a gas | olor a gas | fuga de gas | chispa* | corto circuito | cortocircuito | explot* | explosion
cable pelado | cables pelados | cable suelto | cables sueltos | descarga electrica | electrocut*
inund* | se desborda* agua | a punto de caer* | se va a caer | se esta cayendo | se derrumb* | se desplom* | se colapso
herid* | sangr* | lastim* | accident* | fractur* | desmay* | desvanec* | inconsciente | no responde | no reacciona | no respira | no puede respirar | se ahoga | convulsion* | infart* | ambulancia | paramedic*
se resbalo | se resbalaron | se cayo una persona | se cayo un senor | se cayo una senora | se cayo un nino | se cayo una nina | se cayo alguien
atrapad* | encerrada una | encerrado un | persona atorada | alguien atorado | gente atorada
pelea* | a golpes | golpeando | agresiv* | amenaz* | arma | armado | armados | pistola | navaja | cuchillo | asalt* | robo | robaron | robando | acos* | persigu* | siguiendo a
se perdio un nino | se perdio una nina | nino perdido | nina perdida | paquete sospechoso | objeto sospechoso | sospechos* | policia
flama* | llamas de | en llamas | arde | ardiendo | humea* | humareda | quemadura* | se esta quemando | olor a quemado | huele a quemado
intoxic* | envenen* | dolor de pecho | dolor en el pecho | le duele el pecho | epilep* | ataque de | reaccion alergica | se corto la | se corto el dedo | se corto un | cabeza abierta | se pego en la cabeza | se golpeo la cabeza | no puede moverse | no se puede levantar | no se levanta | se siente muy mal | se puso mal | se puso muy mal | primeros auxilios | doctor | enfermera
se resbalaron varias | ya se cayeron | casi se cae* | casi le cae | se desprend* | se vino abajo | se vencio | colgando de | a chorros | brota* agua | agua por todos lados | se esta metiendo el agua | se mete el agua
atropell* | chocaron | choque de | choco un | disparo* | balazo* | detonacion* | secuestr* | forcej* | jalone* | a gritos | gritando | encapuchad* | intrus* | se metio un | se metieron | quieren entrar | navajazo | nino solo | nina sola | menor solo
enjambre | abejas | avispas | vibora | serpiente | alacran* | la mordio | lo mordio
en cinco minutos | en diez minutos | en quince minutos | en unos minutos | en 5 minutos | en 10 minutos | en 15 minutos | ya empezo | ya va a empezar | esta por empezar | esta a punto de empezar
"""
NO_URGENTE = "no urge* | no es urgente | no es nada urgente | nada urgente | sin urgencia | no corre prisa | arma el | arma la | arma un | arma una"
SIN_PRISA = """
no urge* | no es urgente | no es nada urgente | nada urgente | sin urgencia | no corre prisa | sin prisa | con calma | cuando puedan | cuando pueda | cuando se pueda
cuando tengan tiempo | cuando tengan oportunidad | cuando tengan chance | cuando haya chance | cuando haya oportunidad | si les queda tiempo | mas adelante
la proxima semana | la otra semana | la siguiente semana | para el proximo mes | a fin de mes | nada grave
"""
PISTAS = {
    "Falta garrafón": """garrafon* | bidon* | bebedero* | dispensador* de agua | agua para tomar | agua para beber | agua potable | agua purificada | sin agua para | sed | sedient* | vasos | enfriador
        rellenar agua | no hay agua | se acabo el agua | se termino el agua | falta agua""",
    "Traslado": """traslad* | mudanza | mover | muevan | llevar | llevarse | llevense | cargar | acarre* | diablito | carrito de carga | bajar unas | subir unas | recoger y llevar | pasar de | silla de ruedas
        entregar en | paqueteria | paquetes | flete | camioneta | transport*""",
    "Evento": """evento* | montaje | desmont* | templete | tarima | ceremonia | conferenc* | reunion | junta | taller | congreso | graduacion | concierto | festival | feria | expo* | inaugur* | convivio | posada
        microfono* | bocina* | sonido | proyector | pantalla | mamparas | manteles | mantel* | presidium | ponente* | auditorio lleno | invitados | sillas para""",
    "Limpieza": """limpi* | basura | bote* de basura | barrer | barran | barrid* | regaron | regado | chicle* | lodo | hojas secas | trape* | suci* | mugr* | derram* | se tiro | manch* | polvo | huele mal | huele feo | mal olor | apest* | papel de bano | papel higienico | sin papel
        jabon | desinfect* | vomit* | charco | pegajos* | escob* | contenedor* | cochinero | telaranas | excremento | popo | orin*""",
    "Mantenimiento": """descompuest* | descompus* | no funciona* | no sirve* | no prende* | no enciende* | fall* | averi* | repar* | arregl* | compon* | se rompio | rot* | roto | fuga | goter* | tuberia* | llave del agua
        lavabo* | escusado* | excusado* | inodoro* | wc | regadera | drenaje | coladera* | tapad* | foco* | lampara* | luz | apagon | luminaria* | contacto* | enchufe* | apagador* | cable* | pastilla* | tablero electrico
        chapa* | cerradura* | bisagra* | candado oxidado | puerta no | porton | ventana | vidrio estrellado | elevador* | escalera electrica | aire acondicionado | clima | ventilador* | calefaccion | impermeabiliz* | humedad
        plafon* | techo | pintura | pared | grieta* | cuarteadura* | barandal | hoyo* | bache* | loseta* | timbre""",
    "Seguridad": """sospechos* | rob* | asalt* | pelea* | pelean* | golpe* | agresiv* | amenaz* | intrus* | sin autorizacion | se metio | se metieron | se brinc* | se salto la | forz* | candado roto | puerta forzada | arrebat* | mochila sola | bolsa sola | arma | pistola | navaja | borrach* | ebri* | drogad*
        desmay* | desvanec* | inconsciente | sangr* | herid* | convulsion* | ambulancia | policia | vandal* | grafit* | extorsion | acos* | persigu* | siguiendo a | perro suelto | perro agresivo | mord* | paquete sospechoso
        maleta abandonada | abandonad* | nino perdido | nina perdida | se perdio un nino | se perdio una nina""",
    "Objeto perdido": """encontre | encontraron | encontramos | hall* | olvid* | se me cayo | se me cayeron | se me perdi* | perdi mi* | perdi el | perdi la | perdi un* | extravi* | se quedo un* | se quedaron un* | dejo su | dejaron su* | dejaron un*
        alguien dejo | no han visto | han visto mi* | de quien es | de quien son | cartera | monedero | llavero | llaves | celular | telefono olvidado | mochila | lentes | paraguas | sombrilla | sueter | chamarra | gorra | credencial | gafete
        audifonos | reloj | anillo | termo | lonchera | identificacion""",
    "Otro": """gracias | buenos dias a todos | buenas noches a todos | feliz | felicidades | recibido | enterad* | ok | jaja* | perdon | me equivoque | numero equivocado | a que hora | horario | cual es el | cual es la | contrasena del
        clave del | numero de | telefono de | correo de | promocion | oferta | gana dinero | haz clic | credito | respuesta de lo | ya quedo | ya vieron | saben si""",
}


def plano(t: str) -> str:
    """Minúsculas, sin acentos ni signos, con un espacio en cada orilla."""
    t = "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")
    return " " + re.sub(r"[^a-z0-9]+", " ", t).strip() + " "


def _patron(lista: str) -> re.Pattern:
    ps = {re.sub(r"\s+", " ", p.strip()) for p in re.split(r"[|\n]", lista) if p.strip()}
    return re.compile(r"(?<= )(?:" + "|".join(re.escape(p).replace(r"\*", r"\w*").replace(r"\ ", " ") for p in sorted(ps, key=len, reverse=True)) + r")(?= )")


_URGENTE, _NO_URGENTE, _SIN_PRISA = map(_patron, (URGENTE, NO_URGENTE, SIN_PRISA))
_PISTAS = {k: _patron(v) for k, v in PISTAS.items()}


_PIE = re.compile(r"\n--\s*\n|(?:este|el presente) (?:correo|mensaje|e-?mail)[^.\n]{0,90}confidencial|aviso de (?:confidencialidad|privacidad)", re.I)


def sin_pie(texto: str) -> str:
    """El mensaje sin el aviso legal del correo («…bórrelo y avise de inmediato al remitente» no es una urgencia)."""
    m = _PIE.search(texto)
    return texto[:m.start()] if m and len(texto[:m.start()].strip()) > 5 else texto


def urgencia(texto: str) -> tuple[str, str]:
    """('Alta', palabra), ('Baja', palabra) o ('', '')."""
    t = plano(sin_pie(texto))
    if m := _URGENTE.search(_NO_URGENTE.sub(" ", t)):
        return "Alta", m.group(0)
    if m := _SIN_PRISA.search(t):
        return "Baja", m.group(0)
    return "", ""


def pistas(texto: str) -> dict[str, int]:
    """Cuántas palabras propias de cada tipo trae el mensaje."""
    t = _NO_URGENTE.sub(" ", plano(sin_pie(texto)))
    return {k: n for k, p in _PISTAS.items() if (n := len({m.group(0) for m in p.finditer(t)}))}

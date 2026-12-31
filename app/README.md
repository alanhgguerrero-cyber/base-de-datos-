# Reportes IA: servidor web

Un sistema web donde cada reporte que llega por correo, WhatsApp, radio o formulario se registra y clasifica solo. Cada persona entra con su cuenta (propia o la de su organización).

- **La aplicación** (`/`) tiene un menú corto: Inicio, Nuevo reporte, Reportes, Mensajes y **Más** (con lo que se usa de vez en cuando). Los administradores ven además Asignación y Equipo.
  - Al entrar aparece una animación de ondas mientras carga y una bienvenida con el resumen del día.
  - **Nuevo reporte** es un formulario normal, sin cuadrícula: escribes qué pasó y la IA propone el tipo, el lugar, la persona y la urgencia; tú cambias lo que quieras con botones grandes.
  - Cada reporte tiene su página con seguimiento paso a paso, datos editables, tiempos e historial.
  - Temas **claro**, **oscuro** o **automático** (sigue al equipo), guardados en la cuenta de cada persona.
- **Hoja de cálculo** (`/hoja`), para quien prefiera trabajar como en Excel: celdas, filtros, atajos de teclado (también con tema oscuro).

```
Mensaje ──► IA ──► Bandeja ──► Autómata (estado) ──► SQLite ──► Pantalla sencilla / Hoja
(correo, WhatsApp,  (tipo, área,     (Urgente,    (Por revisar → Pendiente        (se actualizan solas)
 radio, formulario)  persona,         Logística…)  → En proceso → Atendido)
                     prioridad)                                    │
                                              Piloto automático ◄──┘  respaldos, informe diario,
                                                                      aprendizaje con control de calidad
```

## Encenderlo en tu computadora

**Lo más fácil: doble clic.**

1. Instala **Python 3.12 o más nuevo** desde python.org.
   - En Windows, marca **"Add Python to PATH"** al instalar.
2. Descomprime el `.zip`. Dentro de la carpeta `app`, haz doble clic en:
   - **Windows:** `Iniciar en Windows.bat`
   - **Mac:** `Iniciar en Mac.command`. La primera vez, macOS puede decir que es de un desarrollador no identificado: haz **clic derecho → Abrir → Abrir**.
3. **La primera vez** prepara todo solo (tarda unos minutos). Después abre el navegador en **http://localhost:8000**.
4. **Configuración inicial** (solo la primera vez): en la ventana negra aparece un **código de 6 dígitos**. Escríbelo en la página, junto con tu nombre, usuario y contraseña: esa será la cuenta de administrador.
5. **Para apagarlo,** cierra la ventana negra. Los reportes y las cuentas quedan guardados en la carpeta `datos/`.

**Desde la terminal** (si lo prefieres):

```bash
pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

En Mac, usa `python3` y `pip3`.

- La primera vez, la hoja se llena con 30 reportes sintéticos. Con `SEMBRAR=0` arranca vacía.
- Pruebas: `pip install -r requirements-dev.txt` y luego `python -m pytest -q` (215 pruebas).

## Cuentas y permisos

| Rol | Puede |
|---|---|
| **Equipo** | Registrar, confirmar, corregir, tomar, pasar, compartir y dar seguimiento a reportes; descargar; cambiar su nombre, tema y contraseña. |
| **Administrador** | Todo lo anterior, más: agregar personas, cambiar roles, mandar enlaces de acceso, cerrar sesiones, desactivar cuentas, descargar una copia de los datos, eliminar reportes, reentrenar la red y usar el simulador. |

- **Cada cambio queda con el nombre de quien lo hizo,** en el historial del reporte y en la hoja Historial del Excel.
- Siempre queda al menos un administrador.

### Dar de alta a alguien

1. *Equipo → Agregar persona* y *Crear y obtener enlace*.
2. Mándale el enlace **solo a esa persona**. Sirve una vez y vence en 3 días.
3. Con él elige su contraseña. Nadie más la conoce, ni el administrador.

| Situación | Qué hacer (*Equipo → ⋯* junto a la persona) |
|---|---|
| Olvidó su contraseña o venció su enlace | **Olvidó su contraseña / Mandar otro enlace.** La anterior deja de servir al momento. |
| Perdió su teléfono | Entra con un código de respaldo. Si no los tiene, **Perdió su teléfono** (confírmalo en persona). |
| Perdió o le robaron un equipo | **Cerrar sus sesiones** y darle un enlace nuevo. |
| Ya no trabaja en el área | **Desactivar.** Sus reportes y su historial se conservan. |
| El único administrador no puede entrar | En el servidor: `python -m sistema.cuentas enlace USUARIO` (agrega `--sin-dos-pasos` si perdió el teléfono). En Render se escribe en la pestaña *Shell*. |

### Cómo se protege cada cuenta

- **Contraseña:** 10 caracteres o más; se rechazan las comunes y las que llevan el nombre. Se guarda como huella (PBKDF2-SHA256, 600,000 vueltas), nunca en texto.
- **Verificación en dos pasos:** código de 6 dígitos de Google Authenticator, Microsoft Authenticator o similar, con 8 códigos de respaldo de un solo uso. En Render es obligatoria para administradores (`EXIGIR_DOS_PASOS=admin`); con `todos` lo es para el equipo entero.
- **Sesiones:** duran 12 horas, o 30 días con «Recordarme» (7 si no se usa). En *Mi cuenta* se ve dónde está abierta y se cierra a distancia. Cambiar la contraseña cierra las demás.
- **Avisos:** si alguien entra desde un equipo nuevo, la persona lo ve al abrir el sistema y puede responder «No fui yo».
- **Actividad:** quedan anotados entradas, intentos fallidos y cambios de cuenta. Cada quien ve lo suyo; los administradores, todo.
- **Intentos repetidos:** la cuenta y la dirección de internet se frenan unos minutos, sin bloquear a los demás.

### Cómo se protege el sistema

- Rechaza órdenes enviadas desde otras páginas web, archivos enormes y Excel preparados para saturarlo.
- El navegador solo ejecuta los programas del propio sistema (política de contenido estricta).
- El servidor corre sin permisos de administrador y sus archivos solo los lee él.
- Cada respaldo se comprueba y se comprime. El que se descarga no lleva contraseñas ni llaves.

**Lo que depende de ustedes:** usar siempre `https://`, no compartir cuentas, desactivar a quien se va y guardar de vez en cuando una copia fuera del servidor (*Equipo → Seguridad del equipo*).

**Lo que falta:** una revisión de seguridad hecha por alguien externo, por ejemplo el área de TI, antes de usarlo con datos delicados.

### Asignación automática

Cada reporte se asigna solo a una cuenta al llegar. El sistema elige a quien atiende ese tipo, está en su turno y tiene menos pendientes.

- **Prepararlo (una vez):** en *Equipo*, indica de cada persona qué atiende, su turno y sus días. Si nadie lo configura, se reparte parejo.
- **Verlo:** *Asignación* muestra a cada persona con sus reportes. Para pasar uno, arrástralo o usa el botón *Pasar*.
- **Si alguien falta:** *No vino hoy* reparte sus reportes entre los demás. También se reparten solos si su turno empezó hace 45 minutos y no ha entrado al sistema.
- **Urgencias:** si en 10 minutos nadie la empezó, pasa a otra persona.
- **Lo que una persona asigna a mano se respeta,** salvo que quien lo tiene no haya ido.

### Compartir un reporte

En el detalle, *Compartir* lo envía a otras cuentas, con una nota y con permiso de verlo o de cambiarlo. También prepara el texto para mandarlo por WhatsApp o correo.

### La primera vez que alguien entra
- Una guía oscurece la pantalla y señala los botones de verdad: registrar, atender lo que te toca y los mensajes (a un administrador también le enseña Equipo). Se puede saltar, sale una sola vez por cuenta y se repite en **Más → Cómo se usa**.
- El equipo ve en Inicio solo el botón de registrar y lo que le toca. Los números y las gráficas son para administradores.
- Los estados se llaman igual en las pantallas y en los archivos: **Por revisar**, **Pendiente**, **En proceso** y **Atendido**.

### Chat del equipo
El botón **Mensajes** (en el menú y en la lista completa) abre un panel con la conversación de **Todo el equipo** y una con cada persona.

- **Solo sirve para hablar.** No asigna, no comparte, no cambia reportes y no da permisos. Si alguien pide algo por ahí, se hace en su pantalla de siempre y con los permisos que ya tiene cada quien.
- Escribir `#31` pone un enlace a ese reporte. Las direcciones de internet se quedan como texto, para que nadie mande un enlace engañoso.
- Una conversación entre dos personas solo la ven ellas; ni los administradores pueden abrirla desde el sistema, y el chat no va en la copia que se descarga. Los mensajes no están cifrados dentro de la base: quien administra el servidor y tiene el archivo completo o sus respaldos sí podría leerlos. Por eso ahí no van contraseñas.
- Son solo texto, de hasta 1,000 letras y 20 por minuto. Cada quien puede borrar los suyos, y todos se borran a los 90 días (`CHAT_DIAS`). Un mensaje borrado puede seguir en los respaldos hechos antes.
- Los mensajes directos avisan con un letrero; los de todo el equipo solo suman al contador, para no interrumpir.

### Cuenta institucional (Microsoft 365 o Google Workspace)

Es opcional. Cuando se configura, en la pantalla de entrada aparece **"Entrar con tu cuenta de Microsoft"** (o de Google).
- Quien entra con un correo de la organización por primera vez queda dado de alta con rol *Equipo*.
- Con `ALTA_AUTOMATICA=0`, solo entra quien un administrador agregó antes con ese correo.

**Microsoft 365 / Entra ID** (lo hace quien administra las cuentas de la organización):
1. En portal.azure.com → *Microsoft Entra ID* → *Registros de aplicaciones* → *Nuevo registro*.
2. Tipo de cuenta: *Solo cuentas de este directorio organizativo*.
3. URI de redirección (Web): `https://TU-SERVIDOR/auth/microsoft/callback`.
4. Copia el *Id. de aplicación (cliente)* en `MS_CLIENT_ID` y el *Id. de directorio (inquilino)* en `MS_TENANT`.
5. En *Certificados y secretos* crea un secreto y cópialo en `MS_CLIENT_SECRET`.
6. Pon `APP_URL=https://TU-SERVIDOR` y, si quieres, `DOMINIOS_PERMITIDOS=tuempresa.mx`.

**Google Workspace:** en console.cloud.google.com → *APIs y servicios* → *Credenciales* → *ID de cliente de OAuth* (aplicación web), con la URI `https://TU-SERVIDOR/auth/google/callback`. Usa `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` y `GOOGLE_DOMINIO=tuempresa.mx`.

**Qué se revisa al entrar:**
- el emisor, la aplicación, la vigencia y un número de un solo uso (*nonce*);
- el directorio de la organización, o el dominio en el caso de Google;
- con Microsoft, que no sea una cuenta personal (Hotmail/Outlook.com).

**Nota:** este flujo está probado con pruebas automáticas que simulan al proveedor, pero no contra un directorio real de Microsoft o Google. Haz una prueba al configurarlo.

## Piloto automático: lo que el servidor hace solo

Se enciende con el servidor y revisa cada minuto. No hay que hacer nada:

| Qué | Cuándo | Dónde queda |
|---|---|---|
| **Repartir** el trabajo | Cada minuto | Asigna lo que no tiene responsable, lo de quien no vino y las urgencias que nadie empezó. |
| **Respaldo** de la base de datos | Una vez al día, y cada hora si algo cambió | `datos/respaldos/`, comprimido y comprobado. Guarda los últimos 14 días y las últimas 24 horas. |
| **Informe del día** en Excel completo | A las 20:00. Si el servidor estaba apagado a esa hora, lo genera al encender. | `datos/informes/`. Se descarga desde la pantalla sencilla, en "Informes diarios guardados". |
| **Aprender** de las correcciones del equipo | Al juntar 15 correcciones nuevas | La red nueva **solo reemplaza a la actual si es igual o más exacta** en los mensajes de prueba; si no, se conserva la anterior. |
| **Vigilar tiempos** | Siempre | Marca "Ya pasó su tiempo" en los reportes abiertos que excedieron su tiempo objetivo. |
| **Recuperarse** | Al arrancar | Si el archivo de la red está dañado, usa el original o reentrena solo. |

Todo queda anotado en "Lo que el sistema hizo solo", en la pantalla sencilla.

**Tiempos objetivo** (ajústalos en `sistema/catalogos.py`, `TIEMPO_OBJETIVO_MIN`):
- prioridad alta: 1 hora;
- prioridad media: 8 horas;
- prioridad baja: 3 días.

## El Excel que se descarga

En la pantalla sencilla: **Descargar Excel**, eliges el periodo (hoy, ayer, 7 días, 30 días, todo o un rango de fechas) y el formato. El Excel trae:

| Hoja | Contenido |
|---|---|
| **Resumen** | 8 indicadores, un resumen escrito en palabras, tablas por tipo, área, persona, bandeja, prioridad, canal, estado y día, y 4 gráficas. Las cifras son **fórmulas** sobre la hoja Reportes: si corriges algo en Excel, se recalculan. |
| **Reportes** | Todos los reportes con 21 columnas, incluidos el inicio de atención, la hora en que se atendió, los minutos para resolver, el tiempo objetivo y si fue a tiempo. Tiene filtros y colores. |
| **Pendientes** | Lo que falta, ordenado por urgencia, listo para imprimir en horizontal. |
| **Historial** | Cada cambio de estado: cuándo, de qué a qué y quién. |
| **Reglas** | Bandejas, tiempos objetivo, estados y significado de los colores. |
| **Acerca de la IA** | Cómo se clasificó y qué tan exacta es la red. |

**¿Por qué el Excel no lo hace una red neuronal?**
- Una red neuronal es buena para *entender* mensajes escritos de mil formas; por eso es la que clasifica.
- Un informe necesita números exactos. Si una red neuronal generara el Excel, podría equivocarse en una cifra sin que nadie lo note.
- Por eso el archivo se arma con código (openpyxl) y fórmulas, y el resumen escrito sale de los números reales.
- La red neuronal sí aparece en el Excel: llena el tipo, el área, la persona y la prioridad, y su nivel de confianza.

## Qué hace cada parte

| Parte | Archivo | Resumen |
|---|---|---|
| Palabras | `sistema/palabras.py`, `datos/frases.json` | Las palabras de emergencia, las propias de cada tipo y 1,026 frases completas de ejemplo. **Es lo más útil de ampliar** con las de tu trabajo. |
| Lugares | `sistema/lugares.py` | Busca el lugar escrito en el mensaje, con errores de dedo. Si no aparece, no lo adivina: pregunta. |
| Asignación | `sistema/asignacion.py` | A quién le toca cada reporte. |
| Datos sintéticos | `sistema/sintetico.py` | Genera 13,000 mensajes etiquetados para reconocer personas y lugares, con abreviaturas ("expla central", "P1"), apodos (Chayo, Mari, Les), saludos, firmas, sin acentos y con errores de dedo. No usa datos de personas reales. |
| Tipo y urgencia | `sistema/tema.py` | Quita saludos, nombres y lugares, cambia cada palabra por su concepto y promedia una **red neuronal** (64 neuronas) con una **regresión logística**. |
| Conceptos | `datos/conceptos.json` | Unas 11,000 palabras en 40 grupos: *chamaco* es persona, *cobija* es pertenencia. Así entiende palabras que no venían en sus ejemplos. Se puede editar. |
| Persona y entrenamiento | `sistema/modelo.py` | Una red neuronal que reconoce nombres y apodos con errores de dedo. También entrena, examina y guarda todo. |
| Autómata | `sistema/automata.py` | Máquina de estados finitos del ciclo de vida. Solo pasan las transiciones permitidas y cada cambio queda en el historial. |
| Bandejas | `sistema/catalogos.py` | Reglas de enrutamiento: Urgente, Revisión manual, Logística, Eventos, Instalaciones, Objetos perdidos. |
| Motor | `sistema/servicio.py` | Une todo y guarda las correcciones humanas. Incluye el simulador de entrada automática. |
| Piloto automático | `sistema/piloto.py` | Respaldos, informe diario, aprendizaje con control de calidad y vigilancia de tiempos. |
| Analítica | `sistema/analitica.py` | Tiempos de atención, vencimientos, periodos y el resumen escrito. |
| Excel completo | `sistema/excel.py` | El libro de 6 hojas descrito arriba. |
| Importación | `sistema/importar.py` | Lee Excel o CSV, reconoce columnas, vista previa, continuar o tabla nueva. |
| Exportación | `sistema/exportar.py` | CSV (Excel lo abre con acentos correctos), Excel (con formato y una hoja Resumen con fórmulas vivas), Word, PDF y JSON. |
| Servidor | `main.py` | FastAPI: rutas, permisos y protección de cada petición. |
| Cuentas | `sistema/cuentas.py` | Usuarios, invitaciones, sesiones, dos pasos, actividad e inicio institucional (OpenID Connect). |
| Chat | `sistema/chat.py` y `static/chat.js` | Mensajes del equipo; solo escribe en sus propias tablas. |
| Seguridad | `sistema/seguridad.py` | Contraseñas, códigos de dos pasos, límites de intentos. |
| Respaldos | `sistema/respaldo.py` | Copias comprobadas, copia para descargar y restauración. |
| Aplicación | `static/index.html`, `ui.js`, `app.css` | Menú, inicio, formulario, reportes, detalle, descargas, equipo y cuenta. |
| Entrada | `static/entrar.html`, `entrar.js` | Bienvenida, inicio de sesión y configuración inicial. |
| Diseño y temas | `static/ui.css`, `tema.js` | Colores claro/oscuro, componentes y animaciones (ondas, transiciones). Respeta la opción del sistema de "reducir movimiento". |
| Hoja de cálculo | `static/hoja.html`, `app.js`, `importar.js` | Todo editable, atajos de Excel, pegar desde Excel, fila nueva, tablas por día, arrastrar archivos y ayuda de atajos (F1). |

### Resultados medidos (último entrenamiento)

**Con 195 frases nuevas** que no se usaron para enseñarle (`simulacion/examen_nuevo.py`):

| | Versión anterior | Versión de ahora |
|---|---|---|
| Acierta el tipo | 78% | 92% |
| Reconoce las urgencias | 87% | 95% |
| Falsas alarmas (menos es mejor) | 12% | 6% |
| Se equivoca sin preguntar (menos es mejor) | 4% | 3% |
| Tipo en Seguridad | 67% | 89% |
| Tipo en Limpieza | 67% | 90% |

- **Escondiéndole frases al entrenar** (se le ocultan por turnos y se le preguntan después): tipo 87%, urgencias 88%. Es la medida más exigente.
- **Una persona perdida** («se extravió mi sobrino») siempre es urgente; lo que alguien pierde («mi sobrino perdió su mochila») es un objeto perdido.
- **Sobre estas cifras:** todas las frases son inventadas y de una sola mano. La cifra real saldrá con los mensajes de tu equipo.

### El autómata

| Desde | Evento | Hacia |
|---|---|---|
| (mensaje nuevo) | IA segura / IA dudosa | Pendiente / Por revisar |
| Por revisar | confirmar o corregir | Pendiente |
| Pendiente | iniciar | En proceso |
| En proceso | terminar / pausar | Atendido / Pendiente |
| Atendido o Cancelado | reabrir | Pendiente |
| Por revisar, Pendiente, En proceso | cancelar | Cancelado |

Si alguien intenta saltarse un paso (por ejemplo, de "Por revisar" directo a "Atendido"), el servidor lo rechaza y explica qué sí se puede hacer.

### Aprende de las correcciones

Cuando alguien corrige el tipo, el área, la persona o la prioridad, o confirma una clasificación, la corrección se guarda. El piloto automático reentrena solo al juntar 15 correcciones; también se puede forzar en la hoja con **IA → Reentrenar red**. Cada corrección cuenta hasta como 4 ejemplos, sin que un tipo pese más que los demás, y la red nueva solo se usa si es igual o más exacta que la anterior.

## La lista completa (`/hoja`)

Muestra todos los reportes en una sola pantalla. No hace falta saber Excel: lo que se quiere hacer tiene un botón con su nombre, y cada cambio se guarda solo.

### Cómo está organizada

| Parte | Para qué sirve |
|---|---|
| **Arriba, primera línea** | Dice qué hoja está abierta y quién la puede cambiar. El nombre de la hoja es un botón con sus opciones: cambiar nombre, descargar, juntar. También están *Deshacer*, *Descargar*, *Más* y *Ayuda*. |
| **Arriba, segunda línea** | *Nuevo reporte*, el buscador (acepta varias palabras, con o sin acentos) y tres formas de ver lo mismo: *Lista*, *Bandejas* y *Resumen*. |
| **Botones de colores** | Muestran un estado a la vez y cuántos hay: por revisar, pendientes, en proceso, atendidos. Al lado se filtra por tipo, área o bandeja. |
| **Lista** | Solo los datos esenciales. Un clic en un título ordena o filtra. *Más → Elegir columnas* agrega o quita datos. |
| **Detalle (derecha)** | Al hacer clic en un reporte se ven sus datos, se corrigen y se elige qué sigue: *Empezar*, *Ya quedó*… En el celular sube desde abajo. |
| **Abajo** | En qué hoja se está: *Todos*, *Hoy*, *Mis hojas*, *Otros días*, *Del equipo*, *Proyectos* y *Crear*. Son siempre los mismos botones, aunque haya cientos de hojas; los que agrupan varias abren una lista con buscador. A la derecha, **A−** y **A+** cambian el tamaño del texto. |

### Llenar rápido con Tab

En tipo, área, quién reportó, prioridad, estado y las demás columnas con opciones, haz clic en la casilla y escribe las primeras letras. Lo que falta aparece en gris.

| Tecla | Qué hace |
|---|---|
| **Tab** | Completa la palabra, la guarda y pasa a la casilla siguiente. |
| **Enter** | Completa, guarda y baja al siguiente reporte. |
| **↓** y **↑** | Recorren las opciones. |
| **Esc** | Deja lo que había. |

- No importan los acentos ni las mayúsculas. También sirven las iniciales (`fg` → *Falta garrafón*) y las palabras cortadas (`expl c` → *Explanada Central*). Si hay una falta de ortografía, pregunta «¿Quisiste decir…?».
- **Para agregar algo que no está en la lista,** escríbelo y pulsa **Enter** en *Agregar «…»*. Tab nunca agrega, para que un error de dedo no termine en la lista.
- **Registro seguido:** en la fila nueva, escribe el mensaje y pulsa **Tab**. El reporte se crea y puedes seguir con su tipo, su área y lo demás.
- Funciona igual en el detalle, en el cuadro *Nuevo reporte* y en la pantalla sencilla (*Escribir otro…*).

### Otras acciones

- **Cambiar varios reportes a la vez:** marca sus casillas y elige el cambio en el detalle.
- **Si algo sale mal:** el aviso que aparece después de cada cambio trae un botón *Deshacer*.
- **Ayuda** (o **F1**): lista de tareas comunes, cada una con un botón *Mostrar* que señala dónde se hace.

### Modo Excel

Para quien prefiere trabajar como en Excel: **Más → Modo Excel**. Muestra letras y números, la barra de contenido y todas las columnas. La elección se recuerda en ese navegador.

| Columna | Cómo se edita |
|---|---|
| Fecha/hora | Se escribe, p. ej. `21/12/2026 14:30`. **Ctrl+;** pone la fecha de hoy. |
| Canal, Tipo, Área, Persona, Prioridad, Bandeja, Revisar | Escribe las primeras letras y pulsa **Tab**, o abre la lista con **Alt+↓**. |
| Estado | Se puede elegir cualquier estado alcanzable. El autómata registra cada paso intermedio (p. ej. *Pendiente → En proceso → Atendido*). |
| Mensaje, Remitente | Texto libre. En Remitente se sugieren los que ya se han usado. |
| Hoja | Mueve el reporte a otra hoja (también con clic derecho). |
| ID y Confianza IA | Los pone el sistema; no se cambian. |

- **Fila nueva:** la última, marcada con `+`. Escribe el mensaje y pulsa Enter; la IA llena lo que no hayas puesto.
- **Pegar desde Excel:** copia varias filas en Excel y pégalas (**Ctrl+V**) sobre la fila `+`. Se crean todos esos reportes de una vez. Las columnas se pegan en el orden que se ve en pantalla.

### Atajos principales (iguales a Excel)

Funcionan en los dos modos, y la lista completa está en *Ayuda*.

| Para… | Atajo |
|---|---|
| Copiar, cortar, pegar | **Ctrl+C**, **Ctrl+X**, **Ctrl+V**. Lo copiado se pega en Excel en columnas. |
| Deshacer, rehacer | **Ctrl+Z**, **Ctrl+Y** |
| Llenar hacia abajo | **Ctrl+D** |
| Mismo valor en varias celdas | Selecciónalas, escribe y pulsa **Ctrl+Enter** |
| Moverse | Flechas, **Tab**, **Enter**, **Ctrl+flecha**, **Ctrl+Inicio/Fin**, **Re Pág/Av Pág** |
| Buscar, reemplazar | **Ctrl+F**, **Ctrl+H** |
| Reporte nuevo al final, eliminar | **Ctrl + +**, **Ctrl + −** |
| Hoja nueva, cambiar de hoja | **Shift+F11**, **Ctrl+Re Pág / Ctrl+Av Pág** |
| Abrir un Excel, imprimir | **Ctrl+O**, **Ctrl+P** |

### Hojas de cada cuenta y proyectos

| Grupo (abajo) | Qué es | Quién la cambia |
|---|---|---|
| **Mis hojas** | Tus hojas independientes. La primera se crea sola con tu nombre; con *Crear* haces más (p. ej. «Turno noche»). Lo que registras a mano y los Excel que subes como hoja nueva quedan aquí. | Tú y los administradores |
| **Hoy** y **Otros días** | La Entrada del área: una hoja compartida por día. Aquí llega todo lo automático: correo, WhatsApp y Make.com. | Todo el equipo |
| **Del equipo** | Las hojas de los demás. | Solo su dueño y los administradores; tú las ves, copias y descargas |
| **Proyectos** | Varias hojas juntas en una sola lista. | Quien lo creó y los administradores; cada fila sigue las reglas de su hoja |

- **Todos ven todo:** lo que no puedes cambiar se ve en gris, y el sistema avisa si lo intentas. Las reglas también se aplican en el servidor, no solo en la pantalla.
- **Para quedarte un reporte de la Entrada,** cambia *Guardado en la hoja* en su detalle.
- **Juntar hojas en un proyecto:** *Crear → Un proyecto*, o el nombre de la hoja → *Juntar con otras hojas*.
  - Las hojas no se copian ni se mueven: el proyecto solo las muestra juntas.
  - Borrar un proyecto no borra sus hojas.
- **Descargar un proyecto** da un solo Excel (`Proyecto_Cierre-de-ano_2026-12-21.xlsx`) con la columna **Hoja** y, en el Resumen, la tabla «Reportes por hoja».

### Velocidad

La lista dibuja solo lo que se va recorriendo y el servidor comprime lo que envía. Medido con 5,000 reportes en 60 días, en la máquina de pruebas:

| Acción | Antes | Ahora |
|---|---|---|
| Abrir la lista | 3.8 s | 0.5 s |
| Moverse con una flecha | 0.3 a 0.5 s | 0.01 s |
| Volver a dibujar al filtrar | 2.2 s | 0.07 s |

### Descargas con la fecha en el nombre

Las fechas van como `AAAA-MM-DD`, así los archivos quedan en orden en cualquier carpeta:

| Qué | Nombre del archivo |
|---|---|
| Hoy | `Reportes_2026-12-21.xlsx` |
| Ayer | `Reportes_2026-12-20.xlsx` |
| Últimos 7 días | `Reportes_semana_2026-12-15_al_2026-12-21.xlsx` |
| Últimos 30 días | `Reportes_30-dias_2026-11-22_al_2026-12-21.xlsx` |
| Todo | `Reportes_total_al_2026-12-21.xlsx` |
| Una hoja | `Reportes_2026-12-21.xlsx`, o `Reportes_2026-12-21_Turno-noche.xlsx` si tiene nombre propio |
| Un proyecto | `Proyecto_Cierre-de-ano_2026-12-21.xlsx` |
| Fechas elegidas | `Reportes_2026-12-01_al_2026-12-10.xlsx` |

### Continuar con un Excel descargado

Arrastra el archivo (`.xlsx` o `.csv`) a la lista o a la página **Descargar**, o usa **Más → Traer un Excel** (**Ctrl+O**).

- **Qué hace el sistema:** reconoce las columnas por su nombre ("Mensaje", "Área", "Fecha/hora"…), así que sirve también con tablas hechas a mano.
- **Antes de importar:** muestra cuántas filas ya existen y cuántas son nuevas.
- **Te deja elegir:**
  - **Continuar con esa hoja:** las filas que ya existen (mismo ID y mismo mensaje) se **actualizan** con lo que cambiaste en Excel; las nuevas se agregan. El historial dice "(desde Excel)".
  - **Agregar a la hoja abierta.**
  - **Crear una hoja nueva tuya** con todas las filas: así cada Excel queda como su propia hoja independiente.

## Conectar los canales reales

| Canal | Cómo |
|---|---|
| Gmail, Forms o cualquier otro | En Make.com: *HTTP → Make a request*. Método **POST** a `https://TU-SERVIDOR/api/mensajes`, cuerpo JSON `{"texto": "...", "canal": "Correo", "remitente": "..."}`, encabezado `X-Token: <APP_TOKEN_ENTRADA>`. |
| WhatsApp Business (Meta) | URL del webhook `https://TU-SERVIDOR/api/webhook/whatsapp`, token de verificación = `WHATSAPP_VERIFY_TOKEN` y clave secreta de la app de Meta = `WHATSAPP_APP_SECRET`. Sin la clave, rechaza los mensajes: es lo que evita que alguien mande reportes falsos. Registra textos; de fotos y audios guarda el aviso para que alguien los revise. |
| Radio o en persona | Botón **Nuevo reporte** en la hoja. |

## Ponerlo en la nube (Render)

Así el sistema queda encendido siempre, con una dirección `https://…` a la que entra todo el equipo, sin depender de tu computadora. El proyecto ya trae `render.yaml` (en la carpeta principal del repositorio), que le dice a Render cómo armarlo todo.

1. **Sube el código a GitHub,** en un repositorio privado.
2. Entra a **render.com** e inicia sesión con tu cuenta de GitHub.
3. **New → Blueprint** → elige el repositorio. Render lee `render.yaml` solo.
4. Render te pide un solo valor, **APP_CODIGO_INICIAL:** 6 dígitos que tú eliges; con ellos crearás la cuenta de administrador.
   - Los de la cuenta institucional (`APP_URL`, `MS_…`) son opcionales; se agregan después en *Environment*.
5. **Apply.** La primera vez tarda unos 5 minutos: instala todo y entrena la red. Al terminar te da una dirección como `https://reportes-ia.onrender.com`.
6. **Ábrela** y haz la configuración inicial con tu código. Después agrega a tu equipo en *Equipo*.
7. **Token para Make.com:** en Render → *Environment* está `APP_TOKEN_ENTRADA`, que Render generó solo. Ese es el valor del encabezado `X-Token` en Make.com.

**Costo aproximado** (confírmalo en render.com/pricing): el plan *Starter* cuesta unos 7 USD al mes, más el disco de 1 GB, que cuesta centavos.
- **No uses el plan gratis:** ese no tiene disco, así que los reportes se borrarían cada vez que el servicio se reinicia, y además se duerme tras 15 minutos sin uso.

**Empieza vacío** (sin los reportes de ejemplo) y con la hora de Ciudad de México. Si estás en otra zona horaria, cambia `TZ` en *Environment*.

**El piloto automático también trabaja en Render.** Los respaldos, los informes diarios y la bitácora se guardan en el disco `/datos`.

**Recuperar un respaldo** (en la pestaña *Shell* de Render, o en la carpeta `app`):

```bash
python -m sistema.respaldo lista
python -m sistema.respaldo restaurar ARCHIVO      # guarda antes lo que hay ahora; después reinicia el servicio
```

**Enterarte si se cae:** un servicio gratuito como UptimeRobot puede consultar `https://TU-SERVIDOR/api/salud` cada 5 minutos y avisarte por correo.

**Cada vez que cambies el código** y lo subas a GitHub, Render lo actualiza solo. Los reportes y la red reentrenada viven en el disco `/datos`, así que no se pierden.

### Variables de entorno

| Variable | Para qué |
|---|---|
| `APP_CODIGO_INICIAL` | Código para crear la cuenta de administrador. Si no se define, se genera uno y se muestra en la ventana o en los registros. |
| `APP_SECRETO` | Clave que protege las llaves de los dos pasos. Si no se define, se crea `datos/secreto.key`. |
| `CHAT_DIAS` | Días que se guardan los mensajes del chat. Por defecto, 90. |
| `EXIGIR_DOS_PASOS` | `admin` (así viene en Render) o `todos`. Vacío: cada quien decide. |
| `IP_CABECERA` | Solo si hay otro intermediario delante: encabezado con la dirección real de quien entra. |
| `APP_URL`, `MS_CLIENT_ID`, `MS_CLIENT_SECRET`, `MS_TENANT`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_DOMINIO`, `DOMINIOS_PERMITIDOS`, `ALTA_AUTOMATICA` | Cuenta institucional (ver arriba). |
| `APP_TOKEN_ENTRADA` | Protege `/api/mensajes` (Make.com). Sin él, solo se aceptan mensajes de quien inició sesión. |
| `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` | Activan el webhook de WhatsApp. Hacen falta los dos. |
| `TZ` | Zona horaria del servidor, por ejemplo `America/Mexico_City`. Define cuándo cambia el día y a qué hora sale el informe. |
| `SEMBRAR` | `0` para empezar sin reportes de ejemplo. |
| `APP_DB`, `APP_MODELO` | Dónde se guardan la base de datos y la red reentrenada. |

### Otra opción: Docker en cualquier servidor

```bash
docker build -t reportes-ia .
docker run -d -p 8000:8000 -v reportes-datos:/datos \
  -e APP_MODELO=/datos/modelo.joblib -e APP_CODIGO_INICIAL=123456 \
  -e APP_TOKEN_ENTRADA='un-token-largo' reportes-ia
```

**Usa siempre HTTPS** (Render lo incluye), para que las contraseñas y la sesión viajen cifradas.

**Límites de esta versión:**
- Para recuperar una contraseña olvidada, un administrador manda un enlace nuevo; el sistema no envía correos.
- SQLite alcanza para un equipo. Si hay muchas personas usándolo al mismo tiempo, convendría pasar a PostgreSQL.

## Agregar áreas, personas o tipos

**Desde la pantalla (lo normal):** escribe el nombre en la casilla y elige *Agregar*, o entra a **Más → Tipos, áreas y personas**.

- Lo ve todo el equipo de inmediato, y la IA lo asigna cuando el mensaje menciona ese nombre completo. Con las correcciones del equipo aprende también otras formas de decirlo.
- Al agregar un **tipo** se pregunta quién lo atiende, para enviarlo a su bandeja.
- Lo puede quitar quien lo agregó o un administrador, siempre que ningún reporte lo use.

**En el código (listas de fábrica):** conviene cuando se quiere que la red reconozca desde el principio muchas formas de escribirlo.

1. `sistema/catalogos.py`: agrega el valor.
2. Agrega cómo lo escribe la gente: lugares y nombres en `sistema/sintetico.py` (`FORMAS_AREA`, `FORMAS_PERSONA`); frases en `datos/frases.json`; palabras sueltas en `datos/conceptos.json`; palabras de urgencia en `sistema/palabras.py`.
3. `python -m sistema.modelo` para reentrenar, y reinicia el servidor.

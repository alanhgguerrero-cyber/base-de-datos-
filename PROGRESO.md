# Progreso del proyecto

Última actualización: 29 de diciembre de 2026

## En una frase

El sistema está construido, probado y corregido: los 21 problemas medibles que encontró el entorno de prueba ya no aparecen. Ahora asigna cada reporte a una persona, y su demostración se puede ver en internet. Falta publicarlo y probarlo con mensajes reales.

## Dónde verlo

| Qué | Dónde | Estado |
|---|---|---|
| **Demostración** (datos inventados) | https://alanhgguerrero-cyber.github.io/base-de-datos-/ | ✅ Publicada |
| **Sistema en tu computadora** | Doble clic en `app/Iniciar en Windows.bat` | ✅ Listo |
| **Entorno de prueba** (438 reportes) | Botón *Ver con dos semanas de trabajo* en la demostración, o doble clic en `simulacion/Iniciar entorno de prueba.bat` | ✅ Listo |
| **Sistema en la nube** (Render) | Se configura con `render.yaml` | ⏳ Preparado, sin publicar |

**La demostración no es el sistema real.** Trae una versión pequeña de la IA, ya entrenada, que no sigue aprendiendo; no genera PDF ni Word, y lo que cambia cada visitante se queda solo en su navegador.

## Lo que ya funciona

- **Clasificación automática:** la IA reconoce tipo, persona y prioridad; el lugar se busca escrito en el mensaje. Entiende por significado: «se extravió un chamaco» es una emergencia y «se extravió una cobija», un objeto perdido. Si duda, pregunta. Aprende de las correcciones del equipo.
- **Asignación automática:** cada reporte llega a quien atiende ese tipo, está de turno y tiene menos pendientes. Si alguien falta o nadie empieza una urgencia, se la pasa a otra persona.
- **Apartado de Asignación:** muestra a cada persona con sus reportes; se cambian arrastrando.
- **Compartir:** un reporte se envía a otras cuentas, con nota y permiso para verlo o cambiarlo, o como texto para WhatsApp.
- **Solución:** al terminar se anota qué se hizo.
- **Seguimiento:** cada reporte pasa de pendiente a en proceso y a atendido, y se avisa cuando ya pasó su tiempo.
- **Dos formas de trabajar:** una pantalla sencilla con formulario y una lista completa, rediseñada para quien no usa Excel: botones con nombre, colores por estado y un panel con el detalle. El modo Excel sigue disponible en *Más*.
- **Llenado rápido:** en tipo, área, persona y demás casillas se escriben las primeras letras y **Tab** completa la palabra y pasa a la siguiente.
- **Listas propias:** el equipo agrega tipos, áreas y personas desde la pantalla, sin tocar el código, y la IA los reconoce en los mensajes.
- **Rapidez:** con 5,000 reportes, la lista abre en medio segundo (antes, casi cuatro).
- **Cuentas seguras:** enlace de un solo uso para elegir contraseña, verificación en dos pasos, sesiones que se cierran a distancia, aviso si alguien entra desde un equipo nuevo y registro de actividad.
- **Sin conexión:** el reporte se guarda en el equipo y se envía solo al volver, sin duplicarse.
- **Hojas por cuenta:** cada persona tiene sus propias hojas; todos las ven y solo su dueño las edita.
- **Proyectos:** juntan varias hojas en una sola tabla.
- **Archivos:** descargas en Excel, PDF, Word, CSV y JSON con la fecha en el nombre. Un Excel descargado se puede arrastrar para continuar.
- **Trabajo automático:** respaldo cada hora si algo cambió, informe a las 20:00 y una tabla nueva cada día.
- **Apariencia:** temas claro y oscuro, animaciones y versión para celular.
- **Fácil para quien empieza:** Inicio y menú cortos para el equipo, las mismas palabras en todas las pantallas y una guía de tres pasos la primera vez.
- **Chat del equipo:** un panel de mensajes de texto, para todos o de persona a persona. Solo sirve para hablar: no cambia reportes ni permisos.

## Qué se ha comprobado

- **215 pruebas automáticas** aprobadas; 59 imitan ataques. Al reabrir cinco huecos a propósito, las pruebas los detectaron todos.
- **Recorrido en navegador:** invitación, dos pasos, códigos de respaldo, sesiones y reporte sin conexión, en computadora y en tamaño de iPhone.
- **Dos semanas simuladas** (420 mensajes, once personas), repetidas tres veces con el equipo completo, con una falta diaria y con dos:

| Urgencias resueltas en una hora | Versión anterior | Versión de ahora |
|---|---|---|
| Vienen las 11 personas | 54% | 56% |
| Falta una cada día | 56% | 56% |
| Faltan dos cada día | 47% | 54% |

  Los tiempos dependen más de cuánta gente hay que de la IA: diferencias de menos de 7 puntos pueden ser suerte.

- **La IA, con 195 frases que nunca vio:**

| | Versión anterior | Versión de ahora |
|---|---|---|
| Acierta el tipo | 78% | 92% |
| Reconoce las urgencias | 87% | 95% |
| Falsas alarmas | 12% | 6% |
| Se equivoca sin preguntar | 4% | 3% |

  Son frases inventadas; con las reales puede salir distinto. La demostración, que antes acertaba 29% con estas mismas frases, ahora acierta 88%.
- **Revisión a mano:** la necesita 28% de los reportes (antes 35%).
- **Cortes de luz:** 6 seguidos sin perder nada de lo confirmado.
- **Demostración:** probada en computadora y celular, sin errores.

Los tiempos dependen de cómo se imaginó al equipo: sirven para comparar versiones, no para prometer resultados.

## Lo que falta

1. **Publicar en Render.** Requiere una cuenta y una tarjeta. Pasos en [`app/README.md`](app/README.md#ponerlo-en-la-nube-render).
2. **Crear la cuenta de administrador,** agregar al equipo e indicar de cada persona qué atiende y en qué turno. De eso depende la asignación.
3. **Completar las listas** de áreas, personas y tipos de reporte (se puede desde la pantalla).
4. **Juntar unos 100 mensajes reales,** con los nombres cambiados. Es lo que más mejoraría la IA: hasta ahora todo lo que ha visto son frases inventadas.
5. **Conectar Gmail y WhatsApp.** El sistema ya puede recibir sus mensajes; falta enlazar las cuentas. WhatsApp necesita la clave secreta de la app de Meta (`WHATSAPP_APP_SECRET`).
6. **Decidir quién cubre noches y domingos:** son las urgencias más lentas.
7. **Pedir a TI una revisión de seguridad** antes de usarlo con datos delicados. La imagen de Docker y el inicio institucional no se han probado en el servidor definitivo.
8. **Decidir si el repositorio sigue público** o vuelve a ser privado, con la demostración en uno aparte.

**Para después:** entrar con la cuenta institucional (programado, sin probar con una cuenta real) y registrar llamadas telefónicas (sin empezar).

## Decisiones tomadas

| Tema | Decisión |
|---|---|
| Quién edita | Todos ven todas las hojas; edita el dueño, el responsable del reporte y con quien se compartió |
| Reportes automáticos | Llegan a una hoja compartida del área |
| Proyectos | Son una vista combinada; las hojas originales siguen separadas |
| Nube | Render en plan de pago, porque el gratuito no conserva los datos |
| Sistema en la nube | Empieza vacío y usa la hora de Ciudad de México |

## Para seguir trabajando

- **Guía del sistema:** [`app/README.md`](app/README.md)
- **Si cambias la interfaz** (`app/static/`), actualiza la demostración con `python pagina/construir.py`.
- **Después de arreglar algo,** repite el entorno de prueba (`python simulacion/correr.py --rapido`) y compara el informe.
- **Al subir cambios a `main`,** GitHub vuelve a publicar la demostración sola.

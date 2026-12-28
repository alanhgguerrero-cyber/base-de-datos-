# Progreso del proyecto

Última actualización: 28 de diciembre de 2026

## En una frase

El sistema de reportes está construido y probado, y su demostración ya se puede ver en internet. Un entorno de prueba con dos semanas de trabajo encontró fallas que hay que corregir antes de usarlo con datos reales.

## Dónde verlo

| Qué | Dónde | Estado |
|---|---|---|
| **Demostración** (datos inventados) | https://alanhgguerrero-cyber.github.io/base-de-datos-/ | ✅ Publicada |
| **Sistema en tu computadora** | Doble clic en `app/Iniciar en Windows.bat` | ✅ Listo |
| **Entorno de prueba** (437 reportes) | Botón *Ver con dos semanas de trabajo* en la demostración, o doble clic en `simulacion/Iniciar entorno de prueba.bat` | ✅ Listo |
| **Sistema en la nube** (Render) | Se configura con `render.yaml` | ⏳ Preparado, sin publicar |

**La demostración no es el sistema real.** Clasifica con reglas sencillas en vez de la red neuronal, no genera PDF ni Word, y lo que cambia cada visitante se queda solo en su navegador.

## Lo que ya funciona

- **Clasificación automática:** una red neuronal asigna tipo, área, persona y prioridad a cada mensaje, y aprende de las correcciones del equipo.
- **Seguimiento:** cada reporte pasa de pendiente a en proceso y a atendido, y se avisa cuando ya pasó su tiempo.
- **Dos formas de trabajar:** una pantalla sencilla con formulario y una lista completa, rediseñada para quien no usa Excel: botones con nombre, colores por estado y un panel con el detalle. El modo Excel sigue disponible en *Más*.
- **Llenado rápido:** en tipo, área, persona y demás casillas se escriben las primeras letras y **Tab** completa la palabra y pasa a la siguiente.
- **Listas propias:** el equipo agrega tipos, áreas y personas desde la pantalla, sin tocar el código, y la IA los reconoce en los mensajes.
- **Rapidez:** con 5,000 reportes, la lista abre en medio segundo (antes, casi cuatro).
- **Cuentas:** cada persona tiene sus propias hojas; todos las ven y solo su dueño las edita.
- **Proyectos:** juntan varias hojas en una sola tabla.
- **Archivos:** descargas en Excel, PDF, Word, CSV y JSON con la fecha en el nombre. Un Excel descargado se puede arrastrar para continuar.
- **Trabajo automático:** respaldo diario, informe a las 20:00 y una tabla nueva cada día.
- **Apariencia:** temas claro y oscuro, animaciones y versión para celular.

## Qué se ha comprobado

- **70 pruebas automáticas** aprobadas.
- **Red neuronal:** en su examen de 20 mensajes acierta 95% en el tipo, pero en el entorno de prueba, con mensajes redactados de otra manera, **solo 50%**. Aprender de correcciones le sirve para frases repetidas, no para las nuevas.
- **Entorno de prueba:** 420 mensajes en dos semanas simuladas. Registra en centésimas de segundo y no perdió nada de lo confirmado en 6 cortes de luz. Encontró 25 cosas por mejorar, 5 de ellas graves.
- **Prueba con los límites de Render** (512 MB de memoria): arranca, y los datos y las cuentas se conservan al reiniciar. Con 300 mensajes de golpe llegó a entre 509 y 524 MB: conviene un plan con 1 GB.
- **Demostración:** probada en tamaño de computadora y de celular, sin errores.

## Lo que falta

1. **Corregir lo que encontró el entorno de prueba**, antes de publicar:
   - respuestas mezcladas cuando varias personas usan el sistema en el mismo instante;
   - fotos y audios de WhatsApp que no se registran;
   - un carácter invisible que impide descargar el Excel;
   - mensajes repetidos que crean varios reportes;
   - informe diario sin lo que llega después de las 20:00;
   - urgencias que la IA no reconoce y clasificación del tipo.
2. **Publicar en Render.** Requiere una cuenta y una tarjeta. Pasos en [`app/README.md`](app/README.md#ponerlo-en-la-nube-render).
3. **Crear la cuenta de administrador** y agregar al equipo.
4. **Completar las listas** de áreas, personas y tipos de reporte (ya se puede desde la pantalla), y probar con mensajes reales.
5. **Conectar Gmail y WhatsApp.** El sistema ya puede recibir sus mensajes; falta enlazar las cuentas.
6. **Decidir si el repositorio sigue público** o vuelve a ser privado, con la demostración en uno aparte.

**Para después:** entrar con la cuenta institucional (programado, sin probar con una cuenta real) y registrar llamadas telefónicas (sin empezar).

## Decisiones tomadas

| Tema | Decisión |
|---|---|
| Quién edita | Todos ven todas las hojas; solo el dueño edita la suya |
| Reportes automáticos | Llegan a una hoja compartida del área |
| Proyectos | Son una vista combinada; las hojas originales siguen separadas |
| Nube | Render en plan de pago, porque el gratuito no conserva los datos |
| Sistema en la nube | Empieza vacío y usa la hora de Ciudad de México |

## Para seguir trabajando

- **Guía del sistema:** [`app/README.md`](app/README.md)
- **Si cambias la interfaz** (`app/static/`), actualiza la demostración con `python pagina/construir.py`.
- **Después de arreglar algo,** repite el entorno de prueba (`python simulacion/correr.py --rapido`) y compara el informe.
- **Al subir cambios a `main`,** GitHub vuelve a publicar la demostración sola.

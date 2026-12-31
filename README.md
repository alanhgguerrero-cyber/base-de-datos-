# Reportes IA

Sistema para registrar, clasificar y dar seguimiento a los reportes de un área de trabajo: faltas de garrafón, traslados, eventos, limpieza, mantenimiento, etc. Los reportes llegan por correo, WhatsApp, radio o en persona.

- Una **IA en Python** (red neuronal y regresión logística) clasifica cada mensaje por tipo, área, persona y prioridad.
- Cada reporte **se asigna solo** a quien le toca, y se reacomoda cuando alguien falta.
- Un **autómata** controla su estado.
- El equipo trabaja en una **pantalla sencilla** o en una **lista completa** que no exige saber Excel (y tiene un modo Excel para quien lo prefiera).

**[Ver la demostración](https://alanhgguerrero-cyber.github.io/base-de-datos-/)** · **[Progreso y pendientes](PROGRESO.md)**

## Contenido

| Carpeta / archivo | Qué es |
|---|---|
| [`app/`](app/) | **El sistema completo** (servidor web en Python). Instrucciones en [`app/README.md`](app/README.md). |
| [`render.yaml`](render.yaml) | Instrucciones para que Render publique el sistema en la nube. |
| [`docs/`](docs/), [`pagina/`](pagina/) | Página de demostración para GitHub Pages y el programa que la crea. |
| [`simulacion/`](simulacion/) | **Entorno de prueba:** dos semanas de trabajo inventadas sobre el sistema real, con el equipo completo y con una o dos faltas, y un informe que compara versiones. |
| [`GUIA.md`](GUIA.md) | Primera propuesta: automatizar con Make.com + IA + Excel en OneDrive. |
| [`demo/`](demo/) | Demostración interactiva del proceso, para presentarlo. |
| `reportes.xlsx`, `crear_plantilla.py` | Plantilla de Excel de la primera propuesta. |
| `prompt_clasificacion.md`, `probar_prompt.py`, `ejemplos.json` | Prompt de clasificación para Make.com y sus pruebas. |

## Arranque rápido

```bash
cd app
pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

- **En Windows** basta con doble clic en `app/Iniciar en Windows.bat`.
- **La primera vez:**
  - la IA se entrena sola (uno o dos minutos);
  - la ventana muestra un código de 6 dígitos para crear la cuenta de administrador.

## Qué incluye

- **Cuentas:** una por persona, con roles de equipo o administrador, e inicio de sesión institucional opcional (Microsoft 365 / Google Workspace).
- **Seguridad:** cada quien elige su contraseña con un enlace de un solo uso; verificación en dos pasos (obligatoria para administradores en la nube), sesiones que se cierran a distancia, aviso de equipos nuevos y registro de actividad. Detalles en [`app/README.md`](app/README.md#cómo-se-protege-cada-cuenta).
- **Asignación:** según qué atiende cada persona, su turno y sus pendientes. Se ve y se cambia en el apartado *Asignación*.
- **Compartir:** un reporte se envía a otras cuentas, o como texto para WhatsApp.
- **Hojas y proyectos:**
  - cada cuenta tiene sus hojas, que todos ven y solo su dueño edita;
  - la «Entrada del área» es compartida;
  - los proyectos juntan varias hojas en una sola tabla.
- **Lista completa:** detalle de cada reporte con botones para lo que sigue, filtros por color, cambios a varios reportes a la vez y *Deshacer*. En modo Excel, celdas, atajos y pegado directo.
- **Archivos:**
  - descargas en Excel completo con gráficas, PDF, Word, CSV o JSON, con la fecha en el nombre;
  - arrastrar un Excel descargado para continuar con esa hoja.
- **Piloto automático:** asignación, respaldos, informe diario y reentrenamiento con control de calidad.
- **Apariencia:** temas claro y oscuro, y animaciones que respetan la opción de «reducir movimiento».
- **Fácil para quien empieza:** cada persona del equipo ve solo lo suyo y un menú corto; una guía de tres pasos señala los botones la primera vez.
- **Chat del equipo:** mensajes de texto entre las cuentas, para todos o de persona a persona. Solo sirve para hablar: no cambia reportes ni permisos.
- **Pruebas y despliegue:** 215 pruebas automáticas (`cd app && python -m pytest -q`); listo para Render (`render.yaml`) o Docker.

## Página de demostración (GitHub Pages)

La carpeta [`docs/`](docs/) es la misma pantalla del sistema, pero funciona sola en el navegador, sin servidor:

- Usa personas, lugares y reportes **inventados**. Lo que cada visitante cambia se guarda solo en su navegador.
- El botón *Ver con dos semanas de trabajo* carga los 438 reportes del entorno de prueba.
- Clasifica con una **versión pequeña de la IA** que cabe en el navegador (`pagina/ia.py`), y no genera PDF ni Word. Excel, CSV y JSON sí se descargan.
- Para publicarla: *Settings → Pages → Deploy from a branch →* `main` *y* `/docs`. Una página publicada **la puede ver cualquiera**, y con una cuenta gratuita el repositorio tiene que ser público.
- Si cambias la interfaz (`app/static/`) o enseñas algo nuevo a la IA, vuelve a crearla con `python pagina/construir.py`.

## Créditos

El diccionario de conceptos de la IA (`app/datos/conceptos.json`) se amplió con los parecidos entre palabras de [ConceptNet Numberbatch](https://github.com/commonsense/conceptnet-numberbatch) 19.08 (Speer, Chin y Havasi, 2017), con licencia [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.es). Ese archivo, y su copia dentro de `docs/ia.js`, se comparten con la misma licencia.

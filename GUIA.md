# Guía: reportes automáticos con IA

**Objetivo:** cada reporte que llega por correo, WhatsApp o radio aparece solo en el Excel, clasificado por **tipo**, **área** y **persona**.

```
Gmail ──────────┐
WhatsApp ───────┼──► Make.com ──► Claude (IA) clasifica ──► fila nueva en Excel (OneDrive)
Radio/persona ──┘   (Microsoft Form)
```

## Archivos de esta carpeta

| Archivo | Para qué sirve |
|---|---|
| `reportes.xlsx` | Plantilla del Excel: tabla de reportes, catálogos, listas desplegables y resumen |
| `prompt_clasificacion.md` | La instrucción que le das a la IA (se copia y pega en Make) |
| `ejemplos.json` + `probar_prompt.py` | 20 mensajes de prueba y un script para medir qué tan bien clasifica la IA |
| `crear_plantilla.py` | Vuelve a generar el Excel si cambias los catálogos |

---

## Paso 0: Ajustar catálogos (15 min)
1. Abre `reportes.xlsx`, hoja **Catálogos**, y escribe en las celdas amarillas tus áreas, personas y tipos reales.
2. Pon las mismas listas en `prompt_clasificacion.md`, en la sección CATÁLOGOS, con las formas en que la gente las escribe ("expla central", "la H"…).
3. Borra las 2 filas de ejemplo de la hoja **Reportes**.
4. Sube el archivo a **OneDrive o SharePoint**.

## Paso 1: Cuentas (20 min)
- **Make.com:** crea una cuenta en make.com (el plan gratis sirve para probar).
- **Claude API:** en console.anthropic.com crea una API key y carga unos 5 USD de saldo. Clasificar un reporte con Haiku cuesta una fracción de centavo, así que 5 USD alcanzan para miles de reportes.
- **Gmail:** crea la etiqueta `Reportes`. Si el correo del área solo recibe reportes, puedes usar la bandeja de entrada completa.

## Paso 2: Escenario de correo (30 min)
En Make: **Create a new scenario** y agrega estos módulos en orden:

1. **Gmail → Watch Emails**
   - Conecta la cuenta de Gmail del área.
   - Folder/Label: `Reportes` · Criteria: *All emails* · Mark as read: *Yes*.
2. **Anthropic Claude → Create a Prompt**
   - Conecta con tu API key.
   - Model: `claude-haiku-5-5` · Max tokens: `400` · Temperature: `0`.
   - System prompt: copia el bloque *System prompt* de `prompt_clasificacion.md`.
   - Mensaje (role *user*):
     ```
     Canal: Correo
     Mensaje:
     Remitente: {{1.from.name}}
     Asunto: {{1.subject}}
     {{1.text}}
     ```
     Pasar el remitente ayuda a la IA a identificar a la persona.
3. **JSON → Parse JSON**
   - JSON string: la respuesta de texto de Claude (`{{2.content[].text}}`).
   - Data structure: *Generate* y pega el ejemplo de respuesta del archivo del prompt.
4. **Microsoft 365 Excel → Add a Row to a Table**
   - Elige el archivo `reportes.xlsx` → hoja `Reportes` → tabla `TablaReportes`.
   - Mapea las columnas:

     | Columna | Valor |
     |---|---|
     | Fecha/hora | `{{formatDate(1.date; "DD/MM/YYYY HH:mm")}}` |
     | Canal | `Correo` |
     | Mensaje original | `{{1.subject}} — {{substring(1.text; 0; 500)}}` |
     | Tipo de reporte | `{{3.tipo}}` |
     | Área | `{{3.area}}` |
     | Persona | `{{3.persona}}` |
     | Prioridad | `{{3.prioridad}}` |
     | Resumen | `{{3.resumen}}` |
     | Revisar | `{{3.revisar}}` |
     | Estado | `Pendiente` |

5. **Manejo de errores:** clic derecho en el módulo de Claude → *Add error handler* → *Resume*, con Tipo = `Otro` y Revisar = `Sí`. Así ningún reporte se pierde aunque la IA falle.
6. Programa el escenario cada **5 minutos** (o *Immediately* en planes de pago) y actívalo.

## Paso 3: Radio y en persona (20 min)
1. En **Microsoft Forms** crea el formulario "Nuevo reporte" con:
   - *¿Qué reportaron?* (texto largo, obligatorio)
   - *Canal* (opción: Radio / En persona / WhatsApp)
2. Guarda el enlace en el celular o la PC de quien atiende el radio (como acceso directo o código QR).
3. En Make, **clona** el escenario de correo y cambia el primer módulo por **Microsoft Forms → Watch Responses**. En Claude usa `Canal: {{canal}}` y `Mensaje: {{respuesta}}`.

Quien atiende el radio solo escribe una frase ("Leslie dice que falta garrafón en el H") y la IA hace el resto.

## Paso 4: WhatsApp

**Fase 1 (hoy mismo, gratis):** cuando llegue un WhatsApp, mantén presionado → *Compartir* → al correo del área o al formulario del Paso 3. Es un toque, y la clasificación sigue siendo automática.

**Fase 2 (automático total):**
1. El número debe pasar a **WhatsApp Business Platform (Cloud API de Meta)**. Un número que ya se usa en la app normal de WhatsApp no se puede usar en la API al mismo tiempo, así que conviene un número nuevo dedicado a reportes.
2. Crea una app en developers.facebook.com, agrega WhatsApp y verifica el negocio en Meta Business.
3. En Make, clona el escenario y usa **WhatsApp Business Cloud → Watch Events** como disparador, con `Canal: WhatsApp`.
4. Opcional: un módulo **Send a Message** que responda "Recibido, tu reporte quedó registrado ✅".

Recibir mensajes en la API es gratis; Meta solo cobra ciertas conversaciones que inicia la empresa.

## Paso 5: Llamadas (futuro)
Se necesita un conmutador o número en la nube que grabe y transcriba, como Twilio, Aircall o 3CX. La transcripción entra al mismo escenario con `Canal: Llamada`, sin más cambios.

---

## Probar y ajustar el prompt
Antes de conectar todo, mide qué tan bien clasifica:

```bash
pip install anthropic
export ANTHROPIC_API_KEY=sk-ant-...
python probar_prompt.py
```

Imprime cada mensaje con su clasificación y el porcentaje de aciertos. Cambia `ejemplos.json` por **20 o 30 mensajes reales** (puedes cambiar los nombres). Cuando algo salga mal, agrega una pista en el catálogo del prompt (por ejemplo, otra forma de escribir un área) y vuelve a correrlo. Busca más del 90 % de aciertos antes de activar el flujo.

## Uso diario
- **Filas naranjas** (Revisar = Sí): alguien las corrige con las listas desplegables y ya.
- **Estado:** el equipo lo cambia a *En proceso* y luego a *Atendido* (la fila se pone verde).
- **Resumen:** cuántos reportes hay por tipo, área y persona, y cuántos siguen pendientes.

## Privacidad
Los mensajes pasan por Make y por la API de Claude. La API de Anthropic no usa esos datos para entrenar modelos, pero aun así confírmalo con TI o con tu jefe antes de conectar correos institucionales.

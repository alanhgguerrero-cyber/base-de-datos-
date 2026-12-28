# Entorno de prueba

El sistema real, con dos semanas de trabajo inventadas: 420 mensajes de WhatsApp, correo, radio, llamada y en persona, atendidos por un equipo simulado de once personas. Usa su propia base de datos; **no toca los reportes reales**.

**En Windows:** doble clic en `Iniciar entorno de prueba.bat`. La primera vez simula las dos semanas; después abre el informe y el sistema ya cargado (usuario `coord`, contraseña `clave-de-prueba-9`, que solo existe aquí).

```
python correr.py            # todo, con y sin aprendizaje (30 a 45 min)
python correr.py --rapido   # sin comparar el aprendizaje (unos 10 min)
python correr.py --ver      # abrir el sistema con las dos semanas cargadas
python resistencia.py raros # una sola prueba
```

El resultado queda en `resultados/informe.html`. Tras arreglar algo, repite la prueba: los números se recalculan y el hallazgo pasa a «Resuelto».

| Archivo | Qué hace |
|---|---|
| `mensajes.py` | Los mensajes inventados, con su respuesta correcta y su solución |
| `servidor.py` | El sistema real con un reloj que se adelanta |
| `operacion.py` | Las dos semanas: turnos, errores humanos, apagón, reenvíos, faltas |
| `resistencia.py` | Avalancha, cortes de luz, mensajes raros, varias personas a la vez, años de uso |
| `justo.py` | Examina lo aprendido con frases que la IA nunca vio |
| `mejoras.py` | Cuánto cambiaría cada mejora |
| `analisis.py`, `informe.py` | Los números y la página de resultados |

Los tiempos de atención dependen de suposiciones sobre el equipo (en `operacion.py`): sirven para comparar antes y después, no como pronóstico.

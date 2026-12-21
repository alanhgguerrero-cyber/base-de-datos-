"""Prueba el prompt de clasificación con mensajes de ejemplo.

Uso:
    pip install anthropic
    export ANTHROPIC_API_KEY=sk-ant-...
    python probar_prompt.py              # usa ejemplos.json
    python probar_prompt.py mis.json     # usa tus propios mensajes

Cada ejemplo puede traer "esperado" con tipo/area/persona; se comparan y se
imprime el porcentaje de aciertos.
"""
import json
import re
import sys
from pathlib import Path

import anthropic

AQUI = Path(__file__).parent
MODELO = "claude-haiku-5-5"

md = (AQUI / "prompt_clasificacion.md").read_text(encoding="utf-8")
SYSTEM = re.search(r"## System prompt\s+```\n(.*?)\n```\n\n## Mensaje", md, re.S).group(1)

archivo = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI / "ejemplos.json"
ejemplos = json.loads(archivo.read_text(encoding="utf-8"))

client = anthropic.Anthropic()
campos = ("tipo", "area", "persona")
aciertos = total = 0

for i, ej in enumerate(ejemplos, 1):
    r = client.messages.create(
        model=MODELO, max_tokens=400, temperature=0, system=SYSTEM,
        messages=[{"role": "user",
                   "content": f"Canal: {ej.get('canal', 'Correo')}\nMensaje:\n{ej['mensaje']}"}],
    )
    texto = r.content[0].text.strip()
    try:
        res = json.loads(texto)
    except json.JSONDecodeError:
        print(f"[{i}] JSON inválido: {texto}")
        continue
    esp = ej.get("esperado", {})
    fallos = [f"{c}: '{res.get(c)}' (esperado '{esp[c]}')"
              for c in campos if c in esp and res.get(c) != esp[c]]
    for c in campos:
        if c in esp:
            total += 1
            aciertos += res.get(c) == esp[c]
    marca = "OK " if not fallos else "XX "
    print(f"{marca}[{i}] {ej['mensaje'][:60]}")
    print(f"     → {res}")
    for f in fallos:
        print(f"     ! {f}")

if total:
    print(f"\nAciertos: {aciertos}/{total} ({aciertos / total:.0%})")

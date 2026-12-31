"""Construye docs/: la interfaz real del sistema, para verla en GitHub Pages sin servidor.

Copia app/static, cambia las rutas para que funcionen en una subcarpeta y agrega servidor.js, que
imita la API dentro del navegador. Los catálogos (tipos, estados, bandejas) salen del código real;
los lugares y las personas son inventados, porque una página publicada la puede ver cualquiera.

Uso:  python pagina/construir.py        (después de cambiar algo en app/static)
"""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ESTATICOS, DOCS = RAIZ / "app" / "static", RAIZ / "docs"
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "pagina")]
import ia  # noqa: E402
from sistema import asignacion, automata, catalogos, palabras  # noqa: E402

AREAS = ["Edificio A", "Plaza Norte", "Plaza Sur", "Acceso 1", "Sin especificar"]
PERSONAS = ["Andrea", "Bruno", "Carla", "Diego", "Sin especificar"]
# textos de ejemplo de la interfaz que mencionan a personas o lugares de verdad
TEXTOS = [("Rosario dice que en la explanada central ya no hay agua", "Andrea dice que en la plaza norte ya no hay agua"),
          ("Soy Leslie, en la expla H se acabó el garrafón", "Soy Carla, en la plaza sur se acabó el garrafón"),
          ("chayo dice q no hay agua en la expla central", "andrea dice q no hay agua en la plaza norte")]
RUTAS = [('"/hoja?tabla="', '"hoja.html?tabla="'), ('href="/hoja"', 'href="hoja.html"'), ('href="/"', 'href="index.html"'), ('"/#reporte/"', '"index.html#reporte/"'),
         ('"/entrar"', '"index.html"')]
PRIVADOS = re.compile(r"Rosario|Maricela|Leslie|\bSofi\b|Chayo|[Ee]xplanada|\bexpla\b|Puerta 1", re.I)


def main():
    shutil.rmtree(DOCS, ignore_errors=True)
    DOCS.mkdir()
    for origen in sorted(ESTATICOS.iterdir()):
        if origen.name.startswith("entrar"):
            continue                                  # la demostración no pide cuenta
        t = origen.read_text(encoding="utf-8")
        for a, b in TEXTOS + RUTAS:
            t = t.replace(a, b)
        t = t.replace("/static/", "")
        if origen.suffix == ".html":
            t = t.replace('<script src="tema.js"></script>', '<script src="tema.js"></script>\n<script src="config.js"></script>\n<script src="ia.js"></script>\n<script src="servidor.js"></script>')
            t = t.replace("<head>", '<head>\n<meta name="robots" content="noindex">')
        (DOCS / origen.name).write_text(t, encoding="utf-8")
    config = {"tipos": catalogos.TIPOS, "areas": AREAS, "personas": PERSONAS, "prioridades": catalogos.PRIORIDADES,
              "canales": catalogos.CANALES, "estados": automata.ESTADOS, "buckets": catalogos.BUCKETS,
              "transiciones": {e: automata.siguientes(e) for e in automata.ESTADOS}, "eventos": automata.EVENTO_NOMBRE,
              "umbral": catalogos.UMBRAL_CONFIANZA, "objetivos": catalogos.TIEMPO_OBJETIVO_MIN, "proveedores": [], "revisar": asignacion.REVISAR,
              "palabras": {"persona_perdida": palabras.PERSONA_PERDIDA, "urgente": palabras._URGENTE.pattern, "no_urgente": palabras._NO_URGENTE.pattern, "sin_prisa": palabras._SIN_PRISA.pattern,
                           "pistas": {k: p.pattern for k, p in palabras._PISTAS.items()}}}
    (DOCS / "config.js").write_text("window.DEMO_CONFIG = " + json.dumps(config, ensure_ascii=False) + ";\n", encoding="utf-8")
    (DOCS / "ia.js").write_text(ia.exportar(PRIVADOS), encoding="utf-8")
    for extra in ("servidor.js", "xlsx.mini.min.js", "prueba.json"):
        shutil.copy(RAIZ / "pagina" / extra, DOCS / extra)
    (DOCS / ".nojekyll").touch()
    for pag in DOCS.glob("*.html"):                   # cada versión pide sus propios archivos: el navegador no mezcla viejos con nuevos
        pag.write_text(re.sub(r'(src|href)="([\w.]+\.(?:js|css))"', lambda m: f'{m[1]}="{m[2]}?v={hashlib.sha256((DOCS / m[2]).read_bytes()).hexdigest()[:8]}"',
                              pag.read_text(encoding="utf-8")), encoding="utf-8")
    for f in DOCS.iterdir():                          # freno: nada del lugar de trabajo real sale a la página pública
        if f.name != "xlsx.mini.min.js" and (m := PRIVADOS.search(f.read_text(encoding="utf-8"))):
            shutil.rmtree(DOCS)
            sys.exit(f"DETENIDO: {f.name} menciona «{m.group(0)}». Agrégalo a TEXTOS.")
    print("docs/ lista:", ", ".join(sorted(f.name for f in DOCS.iterdir())))


if __name__ == "__main__":
    main()

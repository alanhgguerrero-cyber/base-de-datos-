"""Entorno de prueba completo: dos semanas de operación, pruebas de resistencia e informe.

    python correr.py            todo (de 30 a 45 minutos; casi todo es la IA aprendiendo)
    python correr.py --rapido   sin comparar el aprendizaje (unos 10 minutos)
    python correr.py --ver      abre el sistema con las dos semanas ya cargadas, para recorrerlo

Usa su propia base de datos en simulacion/resultados/. No toca los reportes reales.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser

import analisis
import informe
import mejoras
import resistencia
from comun import AQUI, SALIDA, TOKEN

CLAVE = resistencia.COORD["clave"]


UN_HILO = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}


def navegador():
    """Opcional: solo si la computadora tiene Node y Playwright."""
    if not shutil.which("node"):
        return
    s = resistencia.preparar("navegador", 9550)
    s.arrancar()
    try:
        with s.cliente() as c:
            c.get("/sim/reloj?t=2026-12-13T18:00:00")
        r = subprocess.run(["node", "navegador.js", s.url, TOKEN, CLAVE, str(s.carpeta)], cwd=AQUI, capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            (SALIDA / "navegador.json").write_text(r.stdout, encoding="utf-8")
        else:
            print("  (sin prueba de navegador: falta Playwright)")
    finally:
        s.apagar()


def ver():
    """El sistema con las dos semanas cargadas, en una copia para poder tocar sin miedo."""
    s = resistencia.preparar("ver", 9600)
    s.arrancar()
    print(f"\n  Abre {s.url}\n  Usuario: coord     Contraseña: {CLAVE}\n  (Ctrl + C para cerrar)\n")
    webbrowser.open(s.url)
    try:
        s.proc.wait()
    except KeyboardInterrupt:
        s.apagar()


def main():
    if "--ver" in sys.argv:
        if not any((SALIDA / d / "operacion.json").exists() for d in ("operacion", "sin_aprender")):
            sys.exit("Primero hay que correr la prueba:  python correr.py --rapido")
        return ver()
    t0 = time.time()
    rapido = "--rapido" in sys.argv
    shutil.rmtree(SALIDA, ignore_errors=True)
    SALIDA.mkdir()
    print("1/4  Dos semanas de operación…", flush=True)
    orden = [sys.executable, "operacion.py", "--sin-aprender", "--puerto", "9502", "--carpeta", str(SALIDA / "sin_aprender")]
    con = None if rapido else subprocess.Popen([sys.executable, "operacion.py", "--puerto", "9501", "--carpeta", str(SALIDA / "operacion")], cwd=AQUI)
    subprocess.run(orden, cwd=AQUI, check=True)
    if con and con.wait():
        sys.exit("La operación con aprendizaje no terminó.")
    print("2/4  Pruebas de resistencia…", flush=True)
    for k in resistencia.PRUEBAS:                       # una por una: algunas miden velocidad
        subprocess.run([sys.executable, "resistencia.py", k], cwd=AQUI, check=False, stdout=subprocess.DEVNULL)
        print("     ", k, flush=True)
    navegador()
    if not rapido:
        for origen in ("limpias", "del_equipo"):
            ps = [subprocess.Popen([sys.executable, "justo.py", origen, m], cwd=AQUI, env=UN_HILO, stdout=subprocess.DEVNULL) for m in "01"]
            [p.wait() for p in ps]
    print("3/4  ¿Qué pasaría si…?", flush=True)
    d = analisis.leer("sin_aprender/operacion.json")
    (SALIDA / "mejoras.json").write_text(json.dumps(mejoras.calcular(d["libreta"]), ensure_ascii=False, indent=1), encoding="utf-8")
    print("4/4  Informe…", flush=True)
    (SALIDA / "informe.html").write_text(informe.pagina(analisis.todo()), encoding="utf-8")
    print(f"\nListo en {(time.time() - t0) / 60:.0f} minutos:  {SALIDA / 'informe.html'}")


if __name__ == "__main__":
    main()

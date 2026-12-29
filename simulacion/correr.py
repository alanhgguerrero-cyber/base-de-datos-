"""Entorno de prueba completo: dos semanas de operación con y sin faltas, pruebas de resistencia e informe.

    python correr.py            todo (cerca de una hora; casi todo es la IA aprendiendo)
    python correr.py --rapido   una sola corrida por escenario y sin comparar el aprendizaje (unos 20 minutos)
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
from concurrent.futures import ThreadPoolExecutor

import analisis
import informe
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


def operaciones(rapido):
    """Los tres escenarios (vienen todas, falta una, faltan dos), repetidos con distinta suerte para no confiarse de una sola corrida."""
    ordenes = [["--sin-aprender", "--faltan", str(k), "--semilla", str(77 + i), "--carpeta", str(SALIDA / f"falta{k}{z}")]
               for i, z in enumerate([""] if rapido else ["", "_b", "_c"]) for k in (0, 1, 2)]
    ordenes.append(["--sin-aprender", "--faltan", "2", "--sin-avisos", "--carpeta", str(SALIDA / "sin_avisos")])
    if not rapido:
        ordenes.insert(0, ["--carpeta", str(SALIDA / "operacion")])          # la única que aprende: es la más larga

    def una(x):
        i, orden = x
        bien = subprocess.run([sys.executable, "operacion.py", *orden, "--puerto", str(9501 + i)], cwd=AQUI, env=UN_HILO, stdout=subprocess.DEVNULL).returncode == 0
        print("     ", "listo" if bien else "NO TERMINÓ", os.path.basename(orden[orden.index("--carpeta") + 1]), flush=True)
        return bien
    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1))) as ex:
        if not all(list(ex.map(una, enumerate(ordenes)))):
            sys.exit("Una de las corridas no terminó.")


def main():
    if "--ver" in sys.argv:
        if not any((SALIDA / d / "operacion.json").exists() for d in ("falta0", "operacion")):
            sys.exit("Primero hay que correr la prueba:  python correr.py --rapido")
        return ver()
    t0 = time.time()
    rapido = "--rapido" in sys.argv
    shutil.rmtree(SALIDA, ignore_errors=True)
    SALIDA.mkdir()
    print("1/4  Dos semanas de operación, con y sin faltas…", flush=True)
    operaciones(rapido)
    print("2/4  Pruebas de resistencia…", flush=True)
    for k in resistencia.PRUEBAS:                       # una por una: algunas miden velocidad
        subprocess.run([sys.executable, "resistencia.py", k], cwd=AQUI, check=False, stdout=subprocess.DEVNULL)
        print("     ", k, flush=True)
    navegador()
    print("3/4  Examen de la IA…", flush=True)
    subprocess.run([sys.executable, "examen_nuevo.py"], cwd=AQUI, env=UN_HILO, check=False, stdout=subprocess.DEVNULL)
    if not rapido:
        for origen in ("limpias", "del_equipo"):
            ps = [subprocess.Popen([sys.executable, "justo.py", origen, m], cwd=AQUI, env=UN_HILO, stdout=subprocess.DEVNULL) for m in "01"]
            [p.wait() for p in ps]
        subprocess.run([sys.executable, "justo.py", "parecidas"], cwd=AQUI, env=UN_HILO, check=False, stdout=subprocess.DEVNULL)
    print("4/4  Informe…", flush=True)
    t = analisis.todo()
    (SALIDA / "analisis.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    (SALIDA / "informe.html").write_text(informe.pagina(t), encoding="utf-8")
    print(f"\nListo en {(time.time() - t0) / 60:.0f} minutos:  {SALIDA / 'informe.html'}")


if __name__ == "__main__":
    main()

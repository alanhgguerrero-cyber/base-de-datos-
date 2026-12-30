"""Lo que comparten las pruebas: arrancar el sistema en una carpeta aparte y hablarle como lo haría un usuario."""
import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx

AQUI = Path(__file__).resolve().parent
SALIDA = AQUI / "resultados"
TOKEN, SECRETO = "token-de-prueba", "secreto-de-prueba"


class Sistema:
    vivos: list["Sistema"] = []

    def __init__(self, carpeta: Path, puerto: int, **env):
        Sistema.vivos.append(self)
        self.carpeta, self.puerto, self.url = carpeta, puerto, f"http://127.0.0.1:{puerto}"
        self.bd = carpeta / "reportes.db"
        self.env = {**os.environ, "APP_DB": str(self.bd), "APP_MODELO": str(carpeta / "modelo.joblib"), "PILOTO": "0", "SEMBRAR": "0",
                    "APP_TOKEN_ENTRADA": TOKEN, "WHATSAPP_VERIFY_TOKEN": "wa", "WHATSAPP_APP_SECRET": SECRETO, "APP_CODIGO_INICIAL": "123456",
                    "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MALLOC_ARENA_MAX": "2", **env}     # igual que en la nube (render.yaml)
        self.proc, self.arranques = None, []
        carpeta.mkdir(parents=True, exist_ok=True)

    def arrancar(self) -> float:
        t0 = time.time()
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "servidor:app", "--port", str(self.puerto), "--log-level", "warning"],
                                     cwd=AQUI, env=self.env, stdout=open(self.carpeta / "servidor.log", "a"), stderr=subprocess.STDOUT)
        while True:
            try:
                httpx.get(self.url + "/api/salud", timeout=2, trust_env=False)
                break
            except httpx.HTTPError:
                if self.proc.poll() is not None or time.time() - t0 > 90:
                    raise RuntimeError("El servidor no arrancó: " + (self.carpeta / "servidor.log").read_text()[-600:]) from None
                time.sleep(.1)
        self.arranques.append(round(time.time() - t0, 2))
        return self.arranques[-1]

    def matar(self):
        self.proc.kill()                               # de golpe, como un apagón
        self.proc.wait()

    def apagar(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(20)

    def memoria_mb(self) -> int:
        estado = Path(f"/proc/{self.proc.pid}/status")          # solo en Linux; en Windows queda en 0
        for x in estado.read_text().splitlines() if estado.exists() else []:
            if x.startswith("VmRSS"):
                return int(x.split()[1]) // 1024
        return 0

    def cliente(self, **k):
        return httpx.Client(base_url=self.url, trust_env=False, timeout=60, **k)

    def sql(self, q, *a):
        cx = sqlite3.connect(self.bd, timeout=10)      # lectura y escritura: tras un corte, SQLite termina de reparar al abrir
        cx.row_factory = sqlite3.Row
        try:
            return [dict(f) for f in cx.execute(q, a).fetchall()]
        finally:
            cx.close()


def firmado(datos) -> dict:
    """Un aviso de WhatsApp tal como lo manda Meta: con su firma. Se usa así: c.post(ruta, **firmado(datos))"""
    b = datos.encode() if isinstance(datos, str) else json.dumps(datos).encode()
    return {"content": b, "headers": {"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=" + hmac.new(SECRETO.encode(), b, hashlib.sha256).hexdigest()}}


def aceptar(cliente, enlace: str) -> str:
    """Hace lo que haría la persona invitada: abre su enlace y elige su contraseña."""
    clave = "tres palabras " + hashlib.sha256(enlace.encode()).hexdigest()[:8]
    cliente.post("/api/invitacion/aceptar", json={"enlace": enlace.split("#invita=")[1], "clave": clave}).raise_for_status()
    return clave


def pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * p))], 1) if xs else None

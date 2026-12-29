"""Antes que cualquier prueba, y en cualquier orden: base de datos temporal. Las pruebas nunca tocan datos/reportes.db."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["APP_DB"] = str(Path(tempfile.mkdtemp()) / "prueba.db")
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

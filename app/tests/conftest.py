"""Antes que cualquier prueba, y en cualquier orden: base de datos temporal. Las pruebas nunca tocan datos/reportes.db."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["APP_DB"] = str(Path(tempfile.mkdtemp()) / "prueba.db")
os.environ["SEMBRAR"] = "0"
os.environ["PILOTO"] = "0"

from sistema import seguridad  # noqa: E402

ITER_REAL = seguridad.ITER
seguridad.ITER = 1000            # en las pruebas las contraseñas se revisan al instante; el número real se comprueba en test_seguridad

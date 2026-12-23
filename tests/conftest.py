import os
import tempfile
from pathlib import Path

# Os modelos (700 MB) ficam numa pasta reaproveitada entre rodadas; o resto dos dados e descartavel.
MODELOS = Path(os.environ.get("CRECROLE_MODELOS_TESTE", "/tmp/dados/modelos"))
_dados = Path(tempfile.mkdtemp(prefix="crecrole-teste-"))
MODELOS.mkdir(parents=True, exist_ok=True)
(_dados / "modelos").symlink_to(MODELOS)
os.environ["CRECROLE_DADOS"] = str(_dados)
os.environ.setdefault("CRECROLE_CPUS", "2")

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def edge():
    from edge_falso import EdgeFalso, apontar
    e = EdgeFalso().subir()
    apontar(e.porta)
    return e

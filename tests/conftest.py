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

import sys  # noqa: E402

import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from buffer_falso import BufferFalso  # noqa: E402

BUFFER = BufferFalso()                               # antes de qualquer import do crecrole: ele le o endereco ao carregar
os.environ.update(CRECROLE_BUFFER_API=BUFFER.url, CRECROLE_BUFFER_ENVIO=BUFFER.url + "/uploads")


def entrar_como_igor(cliente):
    """Cria o administrador na primeira vez; depois so entra."""
    from crecrole import contas
    d = {"nome": "Igor", "senha": "carcara do sertao"}
    r = cliente.post("/api/comecar", json={"codigo": contas.codigo(), **d}) if contas.vazio() else cliente.post("/api/entrar", json=d)
    assert r.status_code == 200, r.text


@pytest.fixture(scope="session")
def edge():
    from edge_falso import EdgeFalso, apontar
    e = EdgeFalso().subir()
    apontar(e.porta)
    return e

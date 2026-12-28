"""Baixar os modelos: tenta cada endereco e so aceita o arquivo com o resumo certo."""
import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from crecrole import modelos
from crecrole.ferramentas import Erro

CERTO = b"modelo de verdade" * 1000


@pytest.fixture
def base(monkeypatch, tmp_path):
    class M(BaseHTTPRequestHandler):
        def do_GET(self):
            corpo = {"/certo.onnx": CERTO, "/trocado.onnx": b"outra coisa"}.get(self.path)
            self.send_response(200 if corpo else 404)
            self.send_header("Content-Length", str(len(corpo or b"")))
            self.end_headers()
            self.wfile.write(corpo or b"")

        def log_message(self, *_):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), M)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(modelos, "MODELOS", tmp_path)
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def catalogo(monkeypatch, *urls):
    monkeypatch.setitem(modelos.CATALOGO, "x", {"nome": "teste", "mb": 1, "url": urls, "sha256": hashlib.sha256(CERTO).hexdigest(), "manter": ("certo.onnx",)})
    monkeypatch.setattr(modelos, "_abrir", lambda arq, destino, _: (destino / "certo.onnx").write_bytes(arq.read_bytes()))


def test_pula_o_que_saiu_do_ar_e_o_que_foi_trocado(base, monkeypatch):
    catalogo(monkeypatch, base + "/sumiu.onnx", base + "/trocado.onnx", base + "/certo.onnx")
    assert (modelos.pasta("x") / "certo.onnx").read_bytes() == CERTO and modelos.tem("x")


def test_nenhum_serve(base, monkeypatch, tmp_path):
    catalogo(monkeypatch, base + "/sumiu.onnx", base + "/trocado.onnx")
    with pytest.raises(Erro, match="diferente do esperado"):
        modelos.pasta("x")
    assert not modelos.tem("x") and list(tmp_path.iterdir()) == []


def test_enderecos_do_catalogo():
    for item in modelos.CATALOGO.values():
        for u in (item["url"],) if isinstance(item["url"], str) else item["url"]:
            assert u.startswith("https://github.com/") and "/releases/download/" in u

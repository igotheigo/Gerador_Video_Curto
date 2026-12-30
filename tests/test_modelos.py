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


def test_versao_antiga_sai_e_reserva_entra(base, monkeypatch, tmp_path):
    catalogo(monkeypatch, base + "/trocado.onnx")
    parte = {"nome": "parte", "mb": 1, "sha256": hashlib.sha256(CERTO).hexdigest()}
    modelos.CATALOGO["x"]["reserva"] = ({**parte, "url": base + "/certo.onnx", "manter": None}, {**parte, "url": base + "/certo.onnx", "manter": ("a",)})
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "pronto").write_text("resumo da versao antiga")
    (tmp_path / "x" / "model.int8.onnx").write_bytes(b"velho")
    assert not modelos.tem("x")
    d = modelos.pasta("x")
    assert modelos.tem("x") and sorted(p.name for p in d.iterdir()) == ["certo.onnx", "pronto"] and list(tmp_path.iterdir()) == [d]


def test_modelo_da_180_muda_de_pasta_sem_baixar(monkeypatch, tmp_path):
    """Assim, quem volta para a 1.7.0 nao acha na pasta "voz" um modelo que ela nao sabe abrir."""
    monkeypatch.setattr(modelos, "MODELOS", tmp_path)
    catalogo(monkeypatch, "http://127.0.0.1:9/nada.onnx")
    modelos.CATALOGO["x"].update(pasta="x-novo", antiga="x")
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "pronto").write_text(modelos.CATALOGO["x"]["sha256"])
    assert modelos.tem("x") and modelos.pasta("x") == tmp_path / "x-novo" and modelos.tem("x") and not (tmp_path / "x").exists()
    (tmp_path / "x").mkdir()                                             # voltou para a 1.7.0, que baixou o dela, e subiu de novo
    (tmp_path / "x" / "pronto").write_text("outro")
    assert modelos.pasta("x") == tmp_path / "x-novo" and not (tmp_path / "x").exists()


def test_enderecos_do_catalogo():
    itens = [x for item in modelos.CATALOGO.values() for x in (item, *item.get("reserva", ()))]
    for item in itens:
        assert len(item["sha256"]) == 64
        for u in (item["url"],) if isinstance(item["url"], str) else item["url"]:                # nada de endereco que aponte para "a ultima versao"
            assert (u.startswith("https://github.com/") and "/releases/download/" in u) or ("https://huggingface.co/" in u and len(u.split("/resolve/")[1].split("/")[0]) == 40)

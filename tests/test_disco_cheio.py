"""Disco cheio nao pode derrubar a fila, a limpeza nem a abertura do servidor."""
import errno
import threading
import time

import pytest

from crecrole import banco, contas, copia, fila, postagem, voz
from crecrole.config import ESTATICO
from crecrole.ferramentas import gravar_json


@pytest.fixture
def servidor(edge):
    from crecrole import servidor                       # so aqui: ele muda a pasta temporaria de todo mundo ao carregar
    return servidor


def cheio(*_, **__):
    raise OSError(errno.ENOSPC, "No space left on device")


def esperar(f, limite=20):
    ate = time.time() + limite
    while not f() and time.time() < ate:
        time.sleep(.05)
    return f()


def test_a_fila_continua(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(ESTATICO.parent.parent))
    f = fila.Fila(cheio)
    for hid in ("naoexiste1", "naoexiste2"):
        f.pedir("previa", hid)
        assert esperar(lambda: f.ver(hid)[0]["estado"] == "erro"), f.ver(hid)


def test_a_limpeza_continua_e_vem_primeiro(servidor, monkeypatch):
    feitos = []
    monkeypatch.setattr(servidor, "tirar_velharia", lambda: feitos.append("limpou"))
    monkeypatch.setattr(copia, "do_dia", lambda _: (feitos.append("copiou"), cheio()))
    monkeypatch.setattr(voz, "gravar_json", cheio)
    monkeypatch.setattr("edge_tts.list_voices", lambda: _uma_voz())
    t = threading.Thread(target=servidor.rotina, args=(.05,), daemon=True)
    t.start()
    assert esperar(lambda: feitos.count("copiou") >= 3) and t.is_alive() and feitos[0] == "limpou"
    monkeypatch.setattr(servidor.time, "sleep", lambda _: (_ for _ in ()).throw(SystemExit))
    t.join(5)


async def _uma_voz():
    return [{"ShortName": "pt-BR-AntonioNeural", "Gender": "Male"}]


def test_o_servidor_abre(monkeypatch):
    dono = contas._novo("X", "")["id"]
    h = banco.nova("Presa", dono)
    gravar_json(banco.pasta(h["id"]) / "envios.json", [{"id": "0123456789", "quando": 9e9, "redes": {"tiktok": {"estado": "enviando"}}}])
    try:
        with monkeypatch.context() as m:
            m.setattr(postagem, "gravar_json", cheio)
            assert h["id"] not in [x[0] for x in postagem.retomar()]
        postagem.retomar()
        assert postagem.ler_json(banco.pasta(h["id"]) / "envios.json")[0]["redes"]["tiktok"]["estado"] == "incerto"
    finally:
        banco.apagar(h["id"])


def test_cenas_velhas_saem_antes_quando_o_disco_aperta(servidor, monkeypatch):
    import os
    h = banco.nova("Cenas", "x")
    pasta = banco.pasta(h["id"]) / "cache" / "cenas"
    pasta.mkdir(parents=True)
    for nome, dias in (("nova", 0), ("de3", 3), ("de20", 20)):
        (pasta / f"{nome}.mp4").write_bytes(b"x")
        os.utime(pasta / f"{nome}.mp4", (time.time() - dias * 86400,) * 2)
    try:
        monkeypatch.setattr(servidor, "APERTO", 0)
        servidor.tirar_velharia()
        assert {p.stem for p in pasta.iterdir()} == {"nova", "de3"}
        monkeypatch.setattr(servidor, "APERTO", 1e18)
        servidor.tirar_velharia()
        assert {p.stem for p in pasta.iterdir()} == {"nova"}
    finally:
        banco.apagar(h["id"])


@pytest.mark.parametrize("linha", ["3", "[1]", "null", "oi"])
def test_linha_estranha_do_trabalho(linha):
    class P:
        stdout = [linha.encode(), b'{"pronto": {}}']

        def wait(self):
            return 0
    f = fila.Fila()
    t = {"proc": P(), "estado": "fazendo", "erro": None}
    f._acompanhar(t)
    assert t["estado"] == "pronto"

import numpy as np
import pytest

from crecrole import voz
from crecrole.alinhar import completar, estimar, para_16k
from crecrole.ferramentas import Erro, gravar_wav, ler_wav

FRASE = "Todo mundo sabe: beija-flor já nasce com pressa.".split()


def test_edge_de_verdade_pelo_protocolo(edge, tmp_path):
    p = voz.pedido_tts("edge:pt-BR-AntonioNeural", 10, -2, FRASE)
    voz.gerar(tmp_path, [p])
    r = voz.pronta(tmp_path, p)
    s = edge.pedidos[-1]["ssml"]
    assert "pt-BR" in s and "AntonioNeural" in s and "rate='+10%'" in s and "pitch='-12Hz'" in s
    assert edge.pedidos[-1]["texto"] == " ".join(FRASE)
    assert len(r["palavras"]) == len(FRASE)
    assert r["palavras"][0][0] < 0.12                       # o silencio do comeco foi cortado e os tempos acompanharam
    assert r["dur"] - r["palavras"][-1][1] < 0.25           # e o do fim tambem
    n = len(edge.pedidos)
    voz.gerar(tmp_path, [p])
    assert len(edge.pedidos) == n                           # segunda vez sai do que ja foi guardado


def test_edge_bloqueado_da_erro_claro(edge, tmp_path, monkeypatch):
    monkeypatch.setattr("asyncio.sleep", _sem_espera)
    edge.modo = "bloqueado"
    try:
        with pytest.raises(Erro, match="não respondeu.*Dora ou Alex"):
            voz.gerar(tmp_path, [voz.pedido_tts("edge:pt-BR-AntonioNeural", 0, 0, ["Oi."])])
    finally:
        edge.modo = "normal"


async def _sem_espera(*_a, **_k):
    return None


def test_lista_de_vozes(edge):
    (voz.DADOS / "vozes-edge.json").unlink(missing_ok=True)
    assert len(voz.vozes()) == 6                            # sem lista guardada: 3 do servidor + 3 basicas do Edge
    assert voz.atualizar_vozes()
    v = {x["id"]: x for x in voz.vozes()}
    assert v["edge:pt-BR-ThalitaMultilingualNeural"]["nome"] == "Thalita"
    assert v["edge:pt-PT-RaquelNeural"]["grupo"] == "outras" and "edge:af-ZA-AdriNeural" not in v
    assert v["local:dora"]["grupo"] == "local"


def test_casar_tempos_com_pontuacao_hifen_e_falha():
    f = ["—", "Solte", "a", "beija-flor,", "ladrão!", "1998"]
    t = voz.casar_tempos(f, [("Solte", .1, .3), ("a", .3, .4), ("beija", .4, .6), ("flor", .6, .9), ("ladrão", 1, 1.4)], 2.0)
    assert t[1] == [.1, .3] and t[3] == [.4, .9] and t[4] == [1, 1.4]
    assert t[0][0] == 0 and t[5] == [1.4, 2.0]
    assert voz.casar_tempos(["a", "b"], [], 1.0) == estimar(["a", "b"], 1.0)


def test_completar_mantem_ordem():
    t = completar([None, .5, None, None, 2], [None, .8, None, None, 2.2], 3)
    assert t == [[0, .5], [.5, .8], [.8, 1.4], [1.4, 2], [2, 2.2]]


def test_pronuncia_so_muda_a_fala():
    assert voz.falar_como(["“Joaquim,", "sabe"], {"joaquim": "Juaquim"}) == ["“Juaquim,", "sabe"]


def test_sem_internet_e_gravacao(tmp_path):
    """A voz local gera um som; o mesmo som, tratado como gravacao, tem de dar os mesmos tempos."""
    p = voz.pedido_tts("local:dora", 0, 0, FRASE)
    voz.gerar(tmp_path, [p])
    a = voz.pronta(tmp_path, p)
    x, taxa = ler_wav(a["wav"])
    rng = np.random.default_rng(1)
    y = np.concatenate([np.zeros(taxa), x * .3, np.zeros(taxa)]) + rng.normal(0, .0015, len(x) + 2 * taxa)
    gravar_wav(tmp_path / "celular.wav", y)
    g = voz.pedido_gravacao(tmp_path / "celular.wav", FRASE)
    errada = voz.pedido_gravacao(tmp_path / "celular.wav", "A primeira flecha cortou a corda do barco.".split())
    voz.gerar(tmp_path, [g, errada])
    b = voz.pronta(tmp_path, g)
    assert abs(b["dur"] - a["dur"]) < 0.15
    assert max(abs(u[0] - v[0]) for u, v in zip(a["palavras"], b["palavras"])) < 0.12
    assert a["nota"] > voz.NOTA_MINIMA and b["nota"] > voz.NOTA_MINIMA
    assert voz.pronta(tmp_path, errada)["nota"] < voz.NOTA_MINIMA
    z, _ = ler_wav(b["wav"])
    assert abs(np.sqrt((x ** 2).mean()) / np.sqrt((z ** 2).mean()) - 1) < 0.25     # volume igualado


def test_gravacao_muda(tmp_path):
    gravar_wav(tmp_path / "nada.wav", np.zeros(48000))
    with pytest.raises(Erro, match="muda"):
        voz.gerar(tmp_path, [voz.pedido_gravacao(tmp_path / "nada.wav", ["Oi"])])


def test_para_16k_sem_chiado():
    t = np.arange(48000) / 48000
    grave, agudo = np.sin(2 * np.pi * 1000 * t), np.sin(2 * np.pi * 15000 * t)
    assert np.abs(para_16k(grave)[100:-100]).max() > .95 and np.abs(para_16k(agudo)[100:-100]).max() < .02

from pathlib import Path

import numpy as np
import pytest

from crecrole import som
from crecrole.config import SONS, SONS_BASICOS
from crecrole.config import TAXA_SOM as T
from crecrole.ferramentas import gravar_wav, ler_som, rodar


def tom(freq, d, a=.3):
    return (a * np.sin(2 * np.pi * freq * np.arange(int(d * T)) / T)).astype(np.float32)


def forca(x, freq):
    """quanto ha de uma frequencia num trecho"""
    x = x if x.ndim == 1 else x.mean(1)
    return abs(np.exp(-2j * np.pi * freq * np.arange(len(x)) / T) @ x) / len(x)


def test_musica_abaixa_na_fala_e_volta(tmp_path):
    gravar_wav(tmp_path / "fala.wav", tom(400, 2))
    gravar_wav(tmp_path / "musica.wav", np.repeat(tom(1500, 3)[:, None], 2, 1))
    som.misturar(tmp_path / "mix.wav", 8, [(tmp_path / "fala.wav", 3, 0, 2)], musica=tmp_path / "musica.wav", volume_musica=.5)
    x = ler_som(tmp_path / "mix.wav", 2)
    assert abs(len(x) - 8 * T) < 5
    antes, durante, depois = (forca(x[int(a * T):int(b * T)], 1500) for a, b in ((1.5, 2.5), (3.7, 4.7), (6, 6.3)))
    assert 0.28 < durante / antes < 0.45 and depois / antes > 0.85       # -9 dB durante a fala
    assert forca(x[int(3.2 * T):int(4.8 * T)], 400) > 3 * durante        # a fala fica por cima
    assert np.abs(x[-T // 50:]).max() < 0.01                             # termina sumindo


def test_efeito_no_instante_certo(tmp_path):
    gravar_wav(tmp_path / "e.wav", tom(900, .2))
    som.misturar(tmp_path / "mix.wav", 3, [], efeitos=[(tmp_path / "e.wav", 1.25)])
    x = np.abs(ler_som(tmp_path / "mix.wav", 2).mean(1))
    assert abs(np.argmax(x > .01) / T - 1.25) < 0.005 and x[int(1.5 * T):].max() < .001


def test_efeito_longo_nao_cobre_a_fala(tmp_path):
    """Achado na demonstracao: a trombeta tocava quase tao alto quanto a voz e engolia palavras."""
    gravar_wav(tmp_path / "fala.wav", tom(400, 2))
    gravar_wav(tmp_path / "e.wav", tom(1500, 6))
    som.misturar(tmp_path / "mix.wav", 8, [(tmp_path / "fala.wav", 1, 0, 2)], efeitos=[(tmp_path / "e.wav", 1)])
    x = ler_som(tmp_path / "mix.wav", 2)
    ataque, durante, depois = (forca(x[int(a * T):int(b * T)], 1500) for a, b in ((1.02, 1.12), (1.6, 2.8), (4.5, 6)))
    assert ataque / depois > 0.93 and 0.3 < durante / depois < 0.42        # comeca inteiro, -9 dB na fala e volta
    assert abs(20 * np.log10(depois * 2 ** .5) + 21) < 1                   # sem fala por perto, volume normal


def test_efeito_no_fim_do_video(tmp_path):
    gravar_wav(tmp_path / "e.wav", tom(900, 2))
    som.misturar(tmp_path / "mix.wav", 2, [], efeitos=[(tmp_path / "e.wav", 1.9), (tmp_path / "e.wav", 2.5)])
    assert len(ler_som(tmp_path / "mix.wav", 2)) == 2 * T


def test_volume_final_das_redes(tmp_path):
    rng = np.random.default_rng(0)
    y = tom(300, 6, .05) + rng.normal(0, .01, 6 * T).astype(np.float32)
    y[2 * T:2 * T + 200] = .9
    gravar_wav(tmp_path / "f.wav", y)
    f = som.misturar(tmp_path / "mix.wav", 6, [(tmp_path / "f.wav", 0, 0, 6)])
    rodar(["-i", tmp_path / "mix.wav", "-af", f, "-c:a", "aac", "-b:a", "192k", tmp_path / "f.m4a"])
    lufs, pico = som.medir(tmp_path / "f.m4a")
    assert abs(lufs + 14) < 1 and pico < -0.8


def test_silencio_nao_quebra(tmp_path):
    assert som.misturar(tmp_path / "mix.wav", 1, []) == "anull"


@pytest.mark.parametrize("seg", [0.5, 2, 7, 30])
def test_musica_curta_repete_sem_buraco(seg):
    m = som.Repetida(np.repeat(tom(200, seg)[:, None], 2, 1), 20 * T)
    y = m.trecho(0, 20 * T)
    assert np.array_equal(y, np.concatenate([m.trecho(a, min(20 * T, a + 33331)) for a in range(0, 20 * T, 33331)]))     # em pedacos da na mesma
    assert len(y) == 20 * T
    e = np.sqrt((y[:, 0].reshape(-1, T // 10) ** 2).mean(1))
    assert e.min() > 0.6 * e.max()


def test_sons_basicos_abrem_e_batem_com_o_catalogo():
    arqs = {p.stem: p for p in SONS_BASICOS.glob("*.mp3")}
    assert len(som.FICHAS) == 165 and set(arqs) == set(som.FICHAS)          # nome de arquivo simples, sem acento, igual ao do catalogo
    for nome, f in som.FICHAS.items():
        x = ler_som(arqs[nome])
        assert 0.2 < len(x) / T < 8 and abs(len(x) / T - f["seg"]) < 0.2, nome
        assert 0.5 < np.abs(x).max() <= 1.05 and np.abs(x[:T // 4]).max() > 0.005, nome    # tem som, e desde o comeco
        assert f["grupo"] in som.GRUPOS and 5 < len(f["toca"]) < 90 and -9 <= f.get("volume", 0) <= 3, nome


def test_creditos_de_todos_os_sons():
    texto = (Path(__file__).parent.parent / "extras" / "CREDITOS-SONS.md").read_text(encoding="utf-8")
    faltam = [f["nome"] for f in som.FICHAS.values() if f"| {f['nome']} |" not in texto and f["nome"] not in
              ("asas", "coração", "espada", "flecha", "impacto", "passos", "suspense", "trombeta", "vento")]
    assert not faltam


def test_apelidos():
    achados = som.sons(apelidos=True)
    assert all(n in som.FICHAS and a not in som.FICHAS for a, n in som.APELIDOS.items())
    assert achados["lobo"].stem == "uivo" and achados["fogo"].stem == "fogueira" and achados["tique taque"].stem == "tique-taque"
    assert "lobo" not in som.sons()                                         # apelido nao aparece na lista nem ocupa nome
    try:
        gravar_wav(SONS / "Lobo.wav", tom(300, 1))
        assert som.sons(apelidos=True)["lobo"].parent == SONS               # o que a pessoa enviou ganha do apelido
        assert som.lista()[0] == {"nome": "Lobo", "basico": False, "grupo": "Enviados", "toca": "", "seg": None, "tambem": []}
    finally:
        (SONS / "Lobo.wav").unlink(missing_ok=True)


def test_nome_errado_tem_sugestao():
    achados = som.sons(apelidos=True)
    for escrito, certo in (("trovoes", "trovão"), ("espada quebrada", "espada"), ("pedra caindo", "pedras"), ("passos na areia", "passos"), ("galope de cavalo", "galope"), ("corujas", "coruja"), ("batida porta", "batida na porta"), ("cavalos", "galope"), ("sussurrando", "sussurros")):
        assert som.parecido(escrito, achados) == certo, (escrito, som.parecido(escrito, achados))
    assert som.parecido("corujas", set(achados)) == "coruja" and som.parecido("zabumbas", {"zabumba", "x"}) == "zabumba"
    assert som.parecido("helicoptero", achados) is None and som.parecido("nada", achados) is None


def test_volume_de_cada_som(tmp_path):
    """Som de ambiente do catalogo toca mais baixo que uma pancada."""
    baixo = next(n for n, f in som.FICHAS.items() if f.get("volume", 0) <= -4)
    copia = tmp_path / "igual.mp3"
    copia.write_bytes((SONS_BASICOS / f"{baixo}.mp3").read_bytes())
    fortes = []
    for arq in (copia, SONS_BASICOS / f"{baixo}.mp3"):
        som.misturar(tmp_path / "m.wav", 8, [], efeitos=[(arq, 0)])
        fortes.append(np.sqrt((ler_som(tmp_path / "m.wav") ** 2).mean()))
    assert abs(20 * np.log10(fortes[1] / fortes[0]) - som.FICHAS[baixo]["volume"]) < 0.3

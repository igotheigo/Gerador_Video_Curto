"""Equalizador e efeitos: cada controle faz o que diz, sem mexer no comeco nem no volume da fala."""
import numpy as np
import pytest

from crecrole import banco, equalizador, modelos, voz
from crecrole.config import TAXA_SOM
from crecrole.ferramentas import Erro


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-9)


def faixa(x, a, b):
    p = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / TAXA_SOM)
    return 10 * np.log10(p[(f >= a) & (f < b)].sum() / p.sum())


def vogal(f0=130, dur=0.5):
    """Um "a" de mentira: harmonicos com picos em 750 e 1.300 Hz."""
    t = np.arange(int(dur * TAXA_SOM)) / TAXA_SOM
    f = np.arange(f0, 7000, f0)
    forca = 0.02 + np.exp(-((f - 750) / 140) ** 2) + 0.6 * np.exp(-((f - 1300) / 170) ** 2)
    return (0.1 * sum(a * np.sin(2 * np.pi * h * t) for h, a in zip(f, forca))).astype(np.float32)


@pytest.fixture(scope="module")
def fala():
    """Tres silabas com silencio no meio, ja aparadas como o programa faz."""
    nada = np.zeros(int(0.15 * TAXA_SOM), np.float32)
    return voz.aparar(np.concatenate([vogal(), nada, vogal(150, 0.3), nada, vogal(120, 0.4)]))[0]


def test_parado_nao_muda_nada(fala):
    for eq in (None, {}, {"efeito": "", "grave": 0, "medio": 0, "agudo": 0, "s": 0}, "x"):
        assert equalizador.limpar(eq) == {}
    assert voz.colorir(fala, {}) is fala
    antes = voz.pedido_tts("edge:pt-BR-AntonioNeural", 0, 0, ["Oi."])
    assert antes == voz.pedido_tts("edge:pt-BR-AntonioNeural", 0, 0, ["Oi."], {}) and "modelo" not in antes and "eq" not in antes
    assert voz.pedido_tts("edge:pt-BR-AntonioNeural", 0, 0, ["Oi."], {"grave": 1})["chave"] != antes["chave"]


def test_limites():
    assert equalizador.limpar({"grave": 99, "agudo": "-99", "s": 9, "medio": 0.4}) == {"grave": 6, "agudo": -6, "s": 3}
    for ruim in ({"efeito": "volume=9"}, {"grave": "a"}, {"grave": [1]}, {"s": float("nan")}, {"grave": float("inf")}):
        with pytest.raises(Erro):
            equalizador.limpar(ruim)
    v = banco._voz({"voz": "local:bento", "eq": {"efeito": "gruta", "grave": 2, "x": 1}})
    assert v == {"voz": "local:bento", "vel": 0, "tom": 0, "eq": {"efeito": "gruta", "grave": 2}}
    assert "eq" not in banco._voz({"voz": "local:bento", "eq": {"grave": 0}})


@pytest.mark.parametrize("efeito", list(equalizador.EFEITOS))
def test_cada_efeito(fala, efeito):
    y = voz.colorir(fala, {"efeito": efeito, "grave": 1, "s": 2})
    assert np.isfinite(y).all() and np.abs(y).max() <= 0.96 and len(fala) <= len(y) <= len(fala) + 0.4 * TAXA_SOM
    alto = lambda x: np.flatnonzero(np.abs(x) > 0.25 * np.abs(x).max())[0] / TAXA_SOM
    assert abs(alto(y) - alto(fala)) < 0.03                              # a legenda continua no tempo
    n = int(0.45 * TAXA_SOM)
    assert abs(db(y[:n]) - db(fala[:n])) < 4 and np.abs(y[:len(fala)] - fala).max() > 0.02


def test_cada_controle():
    x = np.random.default_rng(1).normal(0, 0.1, TAXA_SOM * 2).astype(np.float32)
    for campo, a, b in (("grave", 40, 130), ("medio", 1000, 1700), ("agudo", 8000, 15000)):
        mais, menos = (faixa(voz.colorir(x, {campo: n}), a, b) - faixa(voz.colorir(x, {campo: n}), 300, 700) for n in (6, -6))
        assert mais - menos > 9, (campo, mais, menos)
    s = np.random.default_rng(2).normal(0, 1, TAXA_SOM).astype(np.float32)          # um "s" comprido: so agudo
    e = np.fft.rfft(s)
    e[np.fft.rfftfreq(len(s), 1 / TAXA_SOM) < 5000] = 0
    s = 0.15 * np.fft.irfft(e).astype(np.float32)[:TAXA_SOM // 3]
    chia, a = np.concatenate([vogal(), s, vogal()]), len(vogal())
    for volume in (1, 0.2):                                                         # vale igual para voz alta ou baixa
        y = [equalizador.suavizar_s(volume * chia, n) for n in range(4)]
        forca = [db(x[a + 1000:a + len(s) - 1000]) for x in y]
        assert np.allclose(np.diff(forca), -equalizador.S_POR_NIVEL, atol=0.4), forca
        assert abs(db(y[3][3000:a - 3000]) - db(y[0][3000:a - 3000])) < 0.1         # a vogal nao muda


def test_grave_nao_fecha_as_vogais():
    """O pico da vogal quase nao desce quando o tom desce: e o que mantem o sotaque brasileiro."""
    x = vogal(140, 1.2)

    def pico(y):
        p = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
        f = np.fft.rfftfreq(len(y), 1 / TAXA_SOM)
        m = (f > 350) & (f < 1050)
        return (p[m] * f[m]).sum() / p[m].sum()
    som = lambda filtros: voz.ler_som_bytes(x.tobytes(), ["-f", "f32le", "-ar", TAXA_SOM, "-ac", 1], ",".join(filtros))
    assert pico(som(voz.mudar_tom(-5))) / pico(x) > 0.86
    assert pico(som([equalizador.altura(0.76, False)])) / pico(x) < pico(som([equalizador.altura(0.76)])) / pico(x) - 0.05     # do jeito antigo, fechava
    assert voz.mudar_tom(0) == [] and len(voz.mudar_tom(3)) == 1


def test_misturas(tmp_path):
    dados = np.random.default_rng(3).normal(size=(voz.VOZES_NO_MODELO, 8)).astype(np.float32)
    dados.tofile(tmp_path / "voices.bin")
    (tmp_path / "vozes-velha.bin").write_bytes(b"x")
    alvo = voz.misturar(tmp_path)
    nova = np.fromfile(alvo, np.float32).reshape(voz.VOZES_NO_MODELO, -1)
    assert np.allclose(nova[voz.VAGAS["local:severino"]], 0.6 * dados[43] + 0.4 * dados[17], atol=1e-6)
    assert (nova[42:45] == dados[42:45]).all() and [p.name for p in tmp_path.glob("vozes-*")] == [alvo.name]
    quando = alvo.stat().st_mtime_ns
    assert voz.misturar(tmp_path) == alvo and alvo.stat().st_mtime_ns == quando


def test_catalogo_das_vozes():
    fontes = {n for v in voz.LOCAIS for n in v["de"]}
    assert not fontes & set(voz.VAGAS.values()) and len(set(voz.VAGAS.values())) == len(voz.VAGAS)
    for v in voz.LOCAIS:
        assert abs(sum(v["de"].values()) - 1) < 1e-9 and max(v["de"]) < voz.VOZES_NO_MODELO
        assert (len(v["de"]) > 1) == (v["id"] in voz.VAGAS)
        assert banco._voz({"voz": v["id"]})["voz"] == v["id"]


@pytest.mark.skipif(not modelos.tem("voz"), reason="precisa do modelo das vozes")
def test_sem_apito_nas_vozes_do_servidor():
    """O modelo compactado apitava em 4.800 e 9.600 Hz, 20 dB acima do que havia em volta."""
    k = voz.Kokoro()
    for v in voz.LOCAIS:
        x = voz.aparar(k.falar(voz.pedido_tts(v["id"], 0, 0, "No porão mora um gato, e quem desce a escada espirra.".split())))[0]
        n = 1 << 15
        p = np.mean([np.abs(np.fft.rfft(x[i:i + n] * np.hanning(n))) ** 2 for i in range(0, len(x) - n, n // 2)], 0)
        f = np.fft.rfftfreq(n, 1 / TAXA_SOM)
        for c in (4800, 9600):
            pico = 10 * np.log10(p[abs(f - c) < 15].max() / np.median(p[abs(f - c) < 250]))
            assert pico < 13, (v["nome"], c, pico)

import pytest

from crecrole import plano, roteiro, voz
from crecrole.ferramentas import gravar_json, gravar_wav


@pytest.fixture
def cena_pronta(tmp_path):
    """Fala de mentira: cada palavra dura 0,4 s e ha 0,1 s entre elas."""
    def fazer(texto, nomes=(), gravada=False):
        lidas = roteiro.analisar(texto, nomes)["cenas"]
        pedidos = []
        for lida in lidas:
            grupos = [list(range(len(lida["falas"])))] if gravada else [[k] for k in range(len(lida["falas"]))]
            itens = []
            for g in grupos:
                ps = [p for k in g for p in lida["falas"][k]["palavras"]]
                p = {"tipo": "gravacao" if gravada else "tts", "chave": f"k{abs(hash(tuple(ps)))}"}
                gravar_wav(tmp_path / f"{p['chave']}.wav", [0.0] * 10)
                gravar_json(tmp_path / f"{p['chave']}.json", {
                    "dur": round(len(ps) * .5, 3), "nota": -.1,
                    "palavras": [[round(i * .5, 3), round(i * .5 + .4, 3)] for i in range(len(ps))]})
                itens.append((p, g))
            pedidos.append(itens)
        return plano.linha_do_tempo(lidas, pedidos, tmp_path, {"flecha", "trombeta"})
    return fazer


def test_tempos_simples(cena_pronta):
    cs, dur, avisos = cena_pronta("um dois três\nquatro cinco")
    assert [c["ini"] for c in cs] == [0, 1.85] and dur == pytest.approx(1.85 + .1 + 1 + .9)
    assert [p[1] for p in cs[0]["palavras"]] == [.05, .55, 1.05]
    assert cs[1]["falas"][0][1:] == (1.95, 0, 1.0) and not avisos


def test_marca_no_fim_vale_a_cena_toda_e_no_meio_a_partir_da_palavra(cena_pronta):
    cs, _, avisos = cena_pronta("zero\num dois [som: flecha] [tremor] três [pose] quatro [tremor: forte] [som: trombeta] [som: nada]")
    c = cs[1]
    assert c["tremores"] == [[1.1, 1.0, True], [0.0, 1.8, False]] and c["trocas"] == [1.6]
    assert c["efeitos"] == [("flecha", round(c["ini"] + 1.1, 4)), ("trombeta", c["ini"])]
    assert avisos == ["Cena 2: não existe um som chamado “nada”."]


def test_pausa_no_meio_empurra_o_resto_e_corta_o_som(cena_pronta):
    cs, _, _ = cena_pronta("zero\num dois [pausa: 1] três\nfim")
    c = cs[1]
    assert [p[1] for p in c["palavras"]] == [.1, .6, 2.1]
    (w1, a1, de1, ate1), (w2, a2, de2, ate2) = c["falas"]
    assert (de1, ate1, de2, ate2) == (0, .95, .95, 1.5) and a2 - a1 == pytest.approx(1.95)
    assert c["dur"] == pytest.approx(.1 + 1.5 + 1 + .3)


def test_pausa_nas_pontas(cena_pronta):
    cs, _, _ = cena_pronta("zero\n[pausa: 2] um dois [pausa: 0,5]\nfim")
    c = cs[1]
    assert c["palavras"][0][1] == pytest.approx(2.1) and len(c["falas"]) == 1
    assert c["dur"] == pytest.approx(.1 + 2 + 1 + .5 + .3)


@pytest.mark.parametrize("gravada", [False, True])
def test_varias_falas_na_mesma_cena(cena_pronta, gravada):
    cs, _, _ = cena_pronta("zero\nGuarda: um dois [som: trombeta]\n+ três quatro [tremor]", ["Guarda"], gravada)
    c = cs[1]
    segunda = 1.1 if gravada else 1.1 + plano.ENTRE
    assert c["palavras"][2][1] == pytest.approx(segunda) and [p[3] for p in c["palavras"]] == [0, 0, 1, 1]
    assert c["tremores"] == [[pytest.approx(segunda), 1.0, False]] and c["efeitos"] == [("trombeta", c["ini"])]
    assert len(c["falas"]) == (1 if gravada else 2) and c["nota"] == (-.1 if gravada else 0)


def test_quadros_nunca_acumulam_erro():
    """A soma dos quadros das cenas tem de bater com a duracao total, senao o som sai do lugar."""
    ini, tot = 0.0, 0
    for d in (1.8537, 2.0213, .9999, 3.3333) * 10:
        tot += round((ini + d) * 30) - round(ini * 30)
        ini += d
    assert abs(tot - ini * 30) <= 0.5


def test_tts_por_personagem():
    h = {"voz": {"modo": "personagens", "narrador": {"voz": "edge:a", "vel": 0, "tom": 0},
                 "personagens": {"Guarda": {"voz": "local:santa", "vel": 5, "tom": -2}}}}
    assert plano.fala_de(h, "Guarda")["voz"] == "local:santa" and plano.fala_de(h, None)["voz"] == "edge:a"
    h["voz"]["modo"] = "narrador"
    assert plano.fala_de(h, "Guarda")["voz"] == "edge:a"
    assert voz.falar_como(["a"], {}) == ["a"]

"""Cada regra da conferencia, com uma historia que a respeita e outra que a fere."""
import copy

import pytest

from crecrole import banco, conferencia, config, som
from crecrole.ferramentas import gravar_json, gravar_wav

BOA = """Uma torta, doze lobos, e ele tropeçou. [som: flecha passando]
Se chegasse ao castelo, ganhava moeda e telhado.
E Tobias nunca atrasava, nem de pés descalços, nem na neve.
Três invernos antes, a padaria dele pegou fogo de madrugada, e ele ficou sem forno. [som: passos correndo]
Chegou com frio na ponte do rio, mas o guarda estava cochilando.
De longe, balançou o [som: sino] sino da ponte com uma corda só, e esperou.
A dona do moinho abriu a janela zangada, de vela acesa.
Ele não tinha desculpa: ela apagou a vela, e voltou a dormir.
Tobias desceu pela margem do gelo, e encontrou os lobos sentados.
Queriam o cesto inteiro, para comer até o sol nascer na montanha.
Tobias levantou o cesto, mas o gelo fino [tremor] rachou no meio.
Lobo: Solte esse cesto, e você passa.
Era um cesto só, e a neve já estava apertando.
Tobias rodou, largou, e o cesto escorregou para longe da margem.
O bando inteiro uivou, e o maior correu atrás.
[pausa: 0,6] Mas no moinho, o sino tocou. [som: sino]
A dona abriu a porta para reclamar, e viu doze lobos no gelo.
Ela assobiou, e a ponte encheu de cachorros.
Mas o lobo maior ainda mordia o cesto, e rosnou.
Tobias: Eu já perdi um forno."""


@pytest.fixture
def h():
    config.criar_pastas()
    x = banco.nova("Teste", "conferencia")
    x["voz"] = copy.deepcopy(banco.VOZ_PADRAO)
    x["voz"].update(modo="personagens", personagens={"Lobo": {"voz": "local:santa", "vel": 0, "tom": -3}, "Tobias": {"voz": "local:santa", "vel": 0, "tom": 3}})
    x["legenda"] = dict(banco.LEGENDA_PADRAO)
    banco.trocar_roteiro(x, BOA)
    for i, c in enumerate(x["cenas"]):
        c["imagens"], c["ajustes"]["camera"] = [foto(i)], "aproxima"
    yield x
    banco.apagar(x["id"])


def foto(i, w=768, h=1376):
    return {"tipo": "imagem", "arq": f"{i}.jpg", "nome": "x.jpg", "w": w, "h": h, "alfa": False}


def ver(h, qual):
    c = conferencia._conferir(h)
    return next((i for i in c["itens"] if i["id"] == qual), None)


def trocar(h, a, b):
    assert a in h["roteiro"]
    banco.trocar_roteiro(h, h["roteiro"].replace(a, b, 1))


def cenas(item):
    return [o["cena"] for o in item["onde"]]


def test_historia_boa_nao_tem_nada_para_arrumar(h):
    c = conferencia._conferir(h)
    assert not c["medida"] and [i["id"] for i in c["itens"] if i["nivel"] == "arrume"] == []
    assert [i["id"] for i in c["itens"] if i["nivel"] == "olhe"] == [], [i for i in c["itens"] if i["nivel"] == "olhe"]
    assert len(c["itens"]) >= 13 and c["sem_imagem"] == 0
    assert c["perguntas"][2]["trecho"].startswith("Uma torta") and c["perguntas"][2]["trecho"].endswith("um forno.")
    assert c["perguntas"][1]["trecho"].endswith("…") and "nunca atrasava" in c["perguntas"][1]["trecho"] and "moinho" not in c["perguntas"][1]["trecho"]


def test_roteiro_vazio_nao_tem_conferencia(h):
    banco.trocar_roteiro(h, "")
    assert conferencia.conferir(h) is None


def test_erro_na_conferencia_nao_derruba_a_historia(h, monkeypatch):
    monkeypatch.setattr(conferencia, "_Historia", None)
    assert conferencia.conferir(h) == {"falhou": True}


def test_curto_longo_e_comprido_demais(h):
    curto = "\n".join(BOA.split("\n")[:8])
    banco.trocar_roteiro(h, curto)
    i = ver(h, "duracao")
    assert i["nivel"] == "arrume" and "1 minuto" in i["texto"] and "palavras" in i["texto"]
    banco.trocar_roteiro(h, BOA + "\n" + BOA)
    assert ver(h, "duracao")["nivel"] == "olhe"
    banco.trocar_roteiro(h, "\n".join([BOA] * 3))
    assert ver(h, "duracao")["nivel"] == "arrume" and "3 minutos" in ver(h, "duracao")["texto"]


def test_abertura(h):
    trocar(h, "e ele tropeçou.", "e ele tropeçou de novo.")
    assert ver(h, "abertura")["nivel"] == "olhe" and cenas(ver(h, "abertura")) == [1]
    trocar(h, "tropeçou de novo.", "tropeçou de novo. Ninguém acreditou no que viu.")
    assert ver(h, "abertura")["nivel"] == "arrume"


def test_usa_o_tempo_da_voz_quando_ela_existe(h):
    from crecrole import plano
    pasta = banco.pasta(h["id"]) / "cache" / "voz"
    for itens in plano.pedidos_de_voz(h, banco.ler_roteiro(h)["cenas"]):
        for p, _ in itens:
            n = len(p["falado"])
            gravar_wav(pasta / f"{p['chave']}.wav", [0.0] * 10)
            gravar_json(pasta / f"{p['chave']}.json", {"dur": n * .5, "nota": 0, "palavras": [[k * .5, k * .5 + .4] for k in range(n)]})
    c = conferencia._conferir(h)
    ab = next(i for i in c["itens"] if i["id"] == "abertura")
    assert c["medida"] and ab["titulo"] == "A abertura dura 3,9 s" and ab["nivel"] == "olhe"      # 7 x 0,5 + 0,05 + 0,3


def test_linha_ignorada_leva_a_linha(h):
    banco.trocar_roteiro(h, BOA + "\n[som: sino]\nFim [zoom] mesmo.")
    i = ver(h, "ignorado")
    assert i["nivel"] == "arrume" and [o["linha"] for o in i["onde"]] == [21, 22] and i["onde"][0]["cena"] is None


def test_pose_fora_de_lugar(h):
    trocar(h, "e voltou a dormir.", "e voltou a dormir. [pose]")
    i = ver(h, "pose")
    assert i["nivel"] == "arrume" and cenas(i) == [8] and "fim da linha" in i["onde"][0]["nota"]
    trocar(h, "dormir. [pose]", "dormir.")
    assert ver(h, "pose") is None
    trocar(h, "Lobo: Solte", "Lobo: [pose] Solte")
    assert "começo" in ver(h, "pose")["onde"][0]["nota"]


def test_pose_e_quantidade_de_imagens(h):
    trocar(h, "mas o guarda", "[pose] mas o guarda")
    assert "só há uma imagem" in ver(h, "pose")["onde"][0]["nota"]
    h["cenas"][4]["imagens"].append(foto(50))
    assert ver(h, "pose")["nivel"] == "certo"
    h["cenas"][4]["imagens"].append(foto(51))                    # 3 imagens e 1 marca: movimento.quando_trocar ignora a marca
    assert "ignorada" in ver(h, "pose")["onde"][0]["nota"]
    h["cenas"][4]["ajustes"]["repetir"] = 3                      # poses em repeticao nao usam a marca
    assert ver(h, "pose")["nivel"] == "certo"
    h["cenas"][4]["imagens"] = []                                # ainda sem imagem: nada a dizer
    h["cenas"][4]["ajustes"]["repetir"] = 0
    assert ver(h, "pose")["nivel"] == "certo"


def test_imagem_parada(h):
    c = h["cenas"][3]                                            # uns 5 segundos
    c["ajustes"]["camera"] = "parada"
    i = ver(h, "parada")
    assert i["nivel"] == "arrume" and cenas(i) == [4] and i["ir"] == "cenas" and i["onde"][0]["id"] == c["id"]
    c["imagens"].append(foto(40))                                # duas imagens dividem o tempo
    assert ver(h, "parada")["nivel"] == "certo"
    c["imagens"].pop()
    c["ajustes"]["camera"] = "direita"
    assert ver(h, "parada")["nivel"] == "certo"
    trocar(h, "e ele ficou sem forno.", "e ele ficou sem forno, sem farinha e sem ninguém.")
    assert ver(h, "parada")["nivel"] == "olhe"


def test_personagem_que_corre_nao_e_imagem_parada(h):
    c = h["cenas"][3]
    c.update(imagens=[], fundo=foto(60), personagens=[foto(61)])
    c["ajustes"].update(camera="parada", mov="respira")
    assert ver(h, "parada")["nivel"] == "arrume"
    c["ajustes"]["mov"] = "corre_direita"
    assert ver(h, "parada")["nivel"] == "certo"


def test_clipe_curto(h):
    c = h["cenas"][3]
    clipe = {"tipo": "clipe", "arq": "a.mp4", "nome": "a.mp4", "w": 720, "h": 1280, "dur": 5.0, "audio": False}
    c.update(imagens=[], clipe=clipe)
    assert ver(h, "clipe")["nivel"] == "certo"
    clipe["dur"] = 4.0
    assert ver(h, "clipe")["nivel"] == "olhe"
    c["ajustes"]["inicio"] = 2.0
    assert ver(h, "clipe")["nivel"] == "arrume" and "congelados" in ver(h, "clipe")["onde"][0]["nota"]


def test_tamanho_da_imagem(h):
    h["cenas"][1]["imagens"] = [foto(1, 1600, 900)]
    h["cenas"][2]["imagens"] = [foto(2, 512, 912)]
    i = ver(h, "tamanho")
    assert i["nivel"] == "olhe" and cenas(i) == [2, 3] and "32%" in i["onde"][0]["nota"] and "512 × 912" in i["onde"][1]["nota"]


def test_som_que_nao_existe(h):
    trocar(h, "[som: flecha passando]", "[som: corujas]")
    i = ver(h, "som_nome")
    assert i["nivel"] == "arrume" and "coruja" in i["onde"][0]["nota"] and cenas(i) == [1]


def test_som_que_invade_e_som_em_cima_de_som(h):
    trocar(h, "atrasava, nem de pés", "atrasava, nem [som: suspense] de pés")
    i = ver(h, "som_passa")
    assert i["nivel"] == "olhe" and cenas(i) == [3, 4] and i["onde"][0]["nota"].startswith("suspense continua por mais")
    assert i["onde"][1]["nota"] == "suspense e passos correndo ao mesmo tempo"
    trocar(h, "[som: suspense]", "[som: chuva]")                  # som de fundo e feito para passar
    assert "chuva" not in str(ver(h, "som_passa")["onde"])


def test_som_repetido_para_contar_vale_uma_vez(h):
    trocar(h, "O bando inteiro uivou", "O bando [som: uma batida] inteiro [som: uma batida] uivou [som: uma batida] alto")
    assert ver(h, "sons")["nivel"] == "certo" and ver(h, "sons")["titulo"].startswith("São 5 sons")


def test_sons_demais_de_menos_e_abertura_muda(h):
    trocar(h, "[som: flecha passando]", "")
    assert ver(h, "sons")["nivel"] == "olhe"
    trocar(h, "e a ponte encheu", "[som: trombeta] e a ponte encheu")
    assert ver(h, "sons")["titulo"] == "A abertura está sem som"
    banco.trocar_roteiro(h, "\n".join(x if "[som" in x else x + " [som: sino]" for x in BOA.split("\n")))
    assert "Tire" in ver(h, "sons")["texto"]
    banco.trocar_roteiro(h, "Era uma vez.")
    assert "nenhum som" in ver(h, "sons")["titulo"]


def test_som_enviado_tambem_conta(h):
    import numpy as np
    arq = config.SONS / "ronco do bicho.wav"
    gravar_wav(arq, (np.sin(np.arange(48000 * 6) / 20) * .3).astype(np.float32))
    try:
        assert abs(som.segundos(arq) - 6) < 0.1
        trocar(h, "atrasava, nem de pés", "atrasava, nem [som: ronco do bicho] de pés")
        assert ver(h, "som_nome")["nivel"] == "certo" and 3 in cenas(ver(h, "som_passa"))
    finally:
        arq.unlink()


def test_pausas(h):
    assert ver(h, "pausa")["nivel"] == "certo"
    trocar(h, "Se chegasse ao castelo,", "Se chegasse ao castelo, [pausa: 0,5]")
    assert cenas(ver(h, "pausa")) == [2]
    trocar(h, "[pausa: 0,5]", "")
    trocar(h, "perdi um forno.", "perdi um forno. [pausa: 1]")
    assert "última palavra" in ver(h, "pausa")["onde"][0]["nota"]
    trocar(h, "um forno. [pausa: 1]", "um forno.")
    trocar(h, "O bando inteiro uivou,", "O bando inteiro uivou, [pausa: 0,5]")
    trocar(h, "Ela assobiou,", "Ela assobiou, [pausa: 0,5]")
    assert ver(h, "pausa")["titulo"] == "São 3 pausas"


def test_tremor(h):
    trocar(h, "Ela assobiou,", "Ela [tremor] assobiou,")
    assert ver(h, "tremor")["nivel"] == "certo"
    trocar(h, "O bando inteiro", "O bando [tremor] inteiro")
    assert cenas(ver(h, "tremor")) == [11, 15, 18]


def test_vozes(h):
    v = h["voz"]
    v["personagens"]["Tobias"]["tom"] = -2
    assert ver(h, "vozes")["texto"].startswith("Lobo e Tobias")
    v["personagens"]["Tobias"]["eq"] = {"efeito": "monstro"}
    assert ver(h, "vozes")["nivel"] == "certo"
    v["modo"] = "narrador"
    assert ver(h, "vozes")["nivel"] == "olhe" and ver(h, "vozes")["ir"] == "som"
    trocar(h, "Lobo: Solte", "Capitão: Solte")
    assert ver(h, "vozes")["nivel"] == "arrume" and "“Capitão”" in ver(h, "vozes")["texto"]
    trocar(h, "Capitão: Solte", "Lobo: Solte")
    v["modo"] = "gravacao"
    assert len(ver(h, "vozes")["onde"]) == 20


def test_fala_comprida(h):
    trocar(h, "Solte esse cesto, e você passa.", "Solte esse cesto, e você passa quanta vez quiser.")
    i = ver(h, "falas")
    assert cenas(i) == [12] and i["onde"][0]["linha"] == 12 and "Lobo, 9 palavras" == i["onde"][0]["nota"]


def test_video_longo_tem_outras_regras(h):
    banco.mudar_tela(h, "horizontal")
    for i, c in enumerate(h["cenas"]):
        c["imagens"] = [foto(i, 1376, 768)]
    i = ver(h, "duracao")
    assert i["nivel"] == "arrume" and "8 minutos" in i["texto"] and "Faltam 6 min" in i["texto"]
    assert ver(h, "abertura") is None and ver(h, "tamanho")["nivel"] == "certo" and ver(h, "legenda")["titulo"] == "A legenda está ligada, embaixo"
    assert conferencia._conferir(h)["perguntas"][1]["pergunta"].startswith("Aos 30 segundos")
    h["cenas"][3]["ajustes"]["camera"] = "parada"                          # 5 segundos: no longo, ainda pode
    assert ver(h, "parada")["nivel"] == "certo"
    h["cenas"][3]["imagens"] = [foto(3)]
    assert "está em pé: só aparecem 31% da altura" in ver(h, "tamanho")["onde"][0]["nota"]
    h["legenda"]["posicao"] = "meio"
    assert ver(h, "legenda")["nivel"] == "olhe" and ver(h, "legenda")["conserto"] == "legenda"
    h["legenda"]["ligada"] = False
    assert ver(h, "legenda")["nivel"] == "certo"
    banco.trocar_roteiro(h, "\n".join([BOA] * 7))
    c = conferencia._conferir(h)
    assert ver(h, "duracao")["nivel"] == "certo" and "min" in ver(h, "duracao")["titulo"]
    assert [x["id"] for x in c["itens"] if x["nivel"] == "arrume"] == [], [x for x in c["itens"] if x["nivel"] == "arrume"]
    assert ver(h, "pausa")["nivel"] == ver(h, "tremor")["nivel"] == "certo"     # 7 de cada em 8 minutos


def test_mudar_de_formato_leva_a_legenda(h):
    assert banco.tela_de(h) == "vertical" and h["legenda"]["posicao"] == "meio"
    banco.mudar_tela(h, "horizontal")
    assert h["legenda"]["posicao"] == "baixo"
    n = banco.nova("Outra", "conferencia")                                     # a proxima historia curta nao herda a legenda do video longo
    try:
        assert banco.tela_de(n) == "vertical" and n["legenda"]["posicao"] == "meio"
    finally:
        banco.apagar(n["id"])
    del h["tela"]                                                              # historia de antes da 1.7.0
    assert banco.tela_de(h) == "vertical"


def test_legenda_e_musica(h):
    h["legenda"]["posicao"] = "baixo"
    assert ver(h, "legenda")["nivel"] == "arrume" and ver(h, "legenda")["conserto"] == "legenda"
    h["legenda"].update(posicao="meio", ligada=False)
    assert "desligada" in ver(h, "legenda")["titulo"]
    h["musica"]["arq"] = "x.mp3"
    assert ver(h, "musica")["nivel"] == "olhe"

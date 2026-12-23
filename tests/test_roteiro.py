from crecrole.roteiro import analisar, casar, duracao_estimada, letras


def textos(r):
    return [c["texto"] for c in r["cenas"]]


def test_exemplo_combinado():
    r = analisar("A primeira flecha cortou a corda. [tremor] [som: flecha]\n"
                 "Guarda: Solte a princesa, ladrão! [som: trombeta]", ["Guarda"])
    assert textos(r) == ["A primeira flecha cortou a corda.", "Solte a princesa, ladrão!"]
    f = r["cenas"][0]["falas"][0]
    assert f["marcas"] == [("tremor", 1.0, 6), ("som", "flecha", 6)] and f["quem"] is None
    assert r["cenas"][1]["falas"][0]["quem"] == "Guarda"
    assert r["avisos"] == [] and r["sugestoes"] == []


def test_dois_pontos_na_narracao_nao_vira_personagem():
    r = analisar("Todo mundo sabe: beija-flor já nasce com pressa.")
    assert textos(r) == ["Todo mundo sabe: beija-flor já nasce com pressa."]
    assert r["cenas"][0]["falas"][0]["quem"] is None and r["sugestoes"] == []


def test_sugere_personagem_e_respeita_o_nao():
    t = "Guarda: Solte a princesa!\nEntão: silêncio."
    assert analisar(t)["sugestoes"] == ["Guarda", "Então"]
    assert analisar(t, ["guarda"], ["Então"])["sugestoes"] == []
    assert analisar(t, ["GUARDA"])["cenas"][0]["falas"][0]["quem"] == "GUARDA"


def test_marca_no_meio_guarda_a_palavra():
    r = analisar("Ele suspirou [pose] e puxou [som flecha] o arco. [tremor: forte]")
    assert r["cenas"][0]["falas"][0]["marcas"] == [("pose", None, 2), ("som", "flecha", 4), ("tremor", 1.8, 6)]


def test_continua_a_mesma_cena():
    r = analisar("Guarda: Solte a princesa!\n+ Ela nem respirou.\n+ Arqueiro: Princesa?\n+ [tremor]\nFim.",
                 ["Guarda", "Arqueiro"])
    c = r["cenas"][0]
    assert [f["quem"] for f in c["falas"]] == ["Guarda", None, "Arqueiro"]
    assert c["falas"][2]["marcas"] == [("tremor", 1.0, 1)] and len(r["cenas"]) == 2 and not r["avisos"]


def test_lembrete_linha_vazia_e_erros():
    r = analisar("# cena da árvore\n\nUm. [brilho]\n[tremor]\nDois. [som]\nTrês. [tremor: enorme] [pausa 1,5]")
    assert textos(r) == ["Um.", "Dois.", "Três."]
    assert [a["linha"] for a in r["avisos"]] == [3, 4, 5, 6]
    assert r["cenas"][2]["falas"][0]["marcas"] == [("pausa", 1.5, 1)]
    assert duracao_estimada(r["cenas"][2]) > 1.5


def test_pontuacao_solta_acompanha_a_palavra():
    r = analisar("— Princesa ? — disse ele …")
    assert r["cenas"][0]["falas"][0]["palavras"] == ["— Princesa ? —", "disse", "ele …"]
    assert letras("Ladrão!") == "ladrao"


def test_casar_mantem_as_imagens():
    a = ["um dois tres", "quatro cinco", "seis sete oito", "nove dez"]
    assert casar(a, a) == [0, 1, 2, 3]
    assert casar(a, a[:1] + ["linha nova aqui"] + a[1:]) == [0, None, 1, 2, 3]      # incluir
    assert casar(a, [a[0], a[2], a[3]]) == [0, 2, 3]                                # apagar
    assert casar(a, [a[0], "quatro cinco e meio", a[2], a[3]]) == [0, 1, 2, 3]      # corrigir
    assert casar(a, [a[1], a[0], a[2], a[3]]) == [1, 0, 2, 3]                       # trocar de lugar
    assert casar(a, [a[0], "outra coisa", a[2], a[1], a[3]]) == [0, None, 2, 1, 3]  # mover e escrever no lugar
    assert casar(a, [a[0], "quatro cinco x", "novissima frase", a[2], a[3]]) == [0, 1, None, 2, 3]  # dividir
    assert casar([], ["a"]) == [None] and casar(["a"], []) == []


def test_linhas_repetidas():
    a = ["fim", "meio", "fim"]
    assert casar(a, ["fim", "fim"]) == [0, 2]


def test_limite_de_cenas():
    r = analisar("\n".join(f"Cena {i}." for i in range(100)))
    assert len(r["cenas"]) == 80 and "100 cenas" in r["avisos"][0]["texto"]

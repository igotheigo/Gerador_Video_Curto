"""Quem entra e o que cada um alcanca. Roda o servidor de verdade, com uma pasta de contas so deste arquivo."""
import json
import re
import threading
import time

import pytest
from test_servidor import nova, png, wav

SENHA = "carcara do sertao"


@pytest.fixture()
def porta(edge, monkeypatch, tmp_path):
    """Servidor sem ninguem cadastrado. Devolve uma fabrica de navegadores."""
    from fastapi.testclient import TestClient

    from crecrole import contas, servidor
    for n in ("USUARIOS", "SESSOES", "CODIGO", "SONS"):
        monkeypatch.setattr(contas, n, tmp_path / getattr(contas, n).name)
    monkeypatch.setattr(contas, "CONTAS", tmp_path)
    contas._erros.clear()
    return lambda: TestClient(servidor.app, base_url="http://100.80.17.50", headers={"X-Crecrole": "1"})


@pytest.fixture()
def igor(porta):
    from crecrole import contas
    c = porta()
    r = c.post("/api/comecar", json={"codigo": contas.codigo(), "nome": "Igor", "senha": SENHA})
    assert r.status_code == 200 and r.json()["eu"]["admin"], r.text
    return c


def convidar(igor, porta, nome="Maria", senha="arara azul 77", **mais):
    r = igor.post("/api/pessoas", json={"nome": nome, **mais}).json()
    c = porta()
    assert c.post("/api/entrar", json={"nome": nome, "senha": r["senha"]}).json()["estado"] == "trocar"
    assert c.post("/api/senha", json={"nova": senha}).json()["estado"] == "dentro"
    c.uid = r["pessoa"]["id"]
    return c


# ------------------------------------------------------------------ sem entrar, nada abre

def todas_as_rotas():
    from crecrole.servidor import ABERTAS, app
    vistas = []

    def andar(rotas):
        for r in rotas:
            if getattr(r, "methods", None) and getattr(r, "path", None):
                vistas.extend((m, r.path) for m in r.methods if m != "HEAD")
            elif hasattr(r, "original_router"):
                andar(r.original_router.routes)
    andar(app.routes)
    assert len(vistas) > 35
    return [(m, p) for m, p in vistas if p not in ABERTAS]


def test_toda_rota_pede_sessao(porta, igor):
    from crecrole import contas
    c = porta()
    for metodo, rota in todas_as_rotas():
        url = re.sub(r"\{\w+\}", "abc123def", rota)
        for cookie in (None, "inventado", "A" * 43):
            r = c.request(metodo, url, cookies={contas.COOKIE: cookie} if cookie else None)
            assert r.status_code == 401, (metodo, rota, r.status_code)
    assert c.get("/").status_code == 200 and c.get("/s/app.js").status_code == 200 and c.get("/health").json()["ok"]
    for torto in ("/api%2Fhistorias", "/API/historias", "//api/historias", "/s/../api/historias", "/api/historias/", "/s/%2e%2e/api/historias"):
        r = c.get(torto, follow_redirects=False)
        assert r.status_code in (401, 404) or (r.is_redirect and c.get(torto).status_code == 401), (torto, r.status_code)


def test_historia_dos_outros_nao_existe(porta, igor):
    maria = convidar(igor, porta)
    dela = nova(maria, "Segredo da Maria.")
    f = maria.post(f"/api/historias/{dela['id']}/cenas/{dela['cenas'][0]['id']}/arquivo", files={"arquivo": ("a.png", png())}).json()["cenas"][0]["imagens"][0]["arq"]
    minha = nova(igor, "Minha.")
    assert [h["id"] for h in maria.get("/api/historias").json()] == [dela["id"]]
    assert dela["id"] not in json.dumps(igor.get("/api/historias").json())            # nem o administrador ve
    com_hid = [(m, r) for m, r in todas_as_rotas() if "{hid}" in r]
    assert len(com_hid) == 18
    for quem, alvo in ((igor, dela), (maria, minha)):
        antes = (alvo["id"], json.dumps(alvo["cenas"]))
        for metodo, rota in com_hid:
            url = rota.format(hid=alvo["id"], cid=alvo["cenas"][0]["id"], arq=f, tipo="final", eid="0123456789")
            corpo = {"files": {"arquivo": ("x.png", png())}} if "arquivo" in rota and metodo == "POST" else {"json": {"titulo": "invadida", "tipo": "previa", "roteiro": "x"}} if metodo in ("POST", "PATCH") else {}
            r = quem.request(metodo, url, **corpo)
            assert r.status_code == 404, (metodo, rota, r.status_code, r.text[:80])
        dona = maria if quem is igor else igor
        agora = dona.get(f"/api/historias/{alvo['id']}").json()
        assert agora["titulo"] == "Teste" and (agora["id"], len(agora["cenas"])) == (antes[0], 1)
    assert maria.get(f"/api/historias/{dela['id']}/midia/{f}").status_code == 200
    # cancelar o trabalho de outra pessoa nao faz nada
    from crecrole.servidor import fila
    t = maria.post(f"/api/historias/{dela['id']}/gerar", json={"tipo": "previa"}).json()["trabalhos"][-1]
    assert igor.delete(f"/api/trabalhos/{t['id']}").status_code == 200
    assert next(x for x in fila.ver(dela["id"]) if x["id"] == t["id"])["estado"] != "cancelado"
    assert "dono" not in t and maria.delete(f"/api/trabalhos/{t['id']}").status_code == 200
    assert next(x for x in fila.ver(dela["id"]) if x["id"] == t["id"])["estado"] == "cancelado"


def test_so_o_administrador_mexe_nas_pessoas(porta, igor):
    maria = convidar(igor, porta)
    eu = igor.get("/api/eu").json()["eu"]["id"]
    for metodo, rota in todas_as_rotas():
        if rota.startswith("/api/pessoas"):
            r = maria.request(metodo, rota.format(uid=maria.uid), json={"nome": "X", "postar": True, "papel": "admin"})
            assert r.status_code == 403, (metodo, rota)
    assert igor.patch(f"/api/pessoas/{maria.uid}", json={"papel": "admin", "senha": "x"}).status_code == 200
    assert not maria.get("/api/eu").json()["eu"]["admin"]                             # campo de fora e ignorado
    assert igor.delete(f"/api/pessoas/{eu}").status_code == 400 and igor.patch(f"/api/pessoas/{eu}", json={"ativo": False}).status_code == 400
    assert igor.post(f"/api/pessoas/{eu}/senha").status_code == 400
    assert "scrypt" not in igor.get("/api/pessoas").text and "senha" not in igor.get("/api/pessoas").text


# ------------------------------------------------------------------ primeiro acesso

def test_primeiro_acesso_exige_o_codigo(porta):
    from crecrole import banco, contas
    c, d = porta(), {"nome": "Igor", "senha": SENHA}
    assert c.get("/api/eu").json() == {"estado": "comecar", "eu": None}
    assert c.post("/api/comecar", json={"codigo": "", **d}).status_code == 400        # ninguem pediu codigo ainda: nada confere
    antiga = banco.nova("De antes", None)
    certo = contas.codigo()
    assert certo == contas.codigo() and re.fullmatch(r"\d{4}-\d{4}", certo)
    assert c.post("/api/comecar", json={"codigo": "0000-0001" if certo != "0000-0001" else "1", **d}).status_code == 400
    assert c.post("/api/comecar", json={"codigo": certo, "nome": "Igor", "senha": "curta"}).status_code == 400
    assert c.post("/api/comecar", json={"codigo": certo.replace("-", " "), **d}).status_code == 200
    assert [h["titulo"] for h in c.get("/api/historias").json()] == ["De antes"]       # o que ja existia fica com ele
    assert contas.codigo() is None and porta().post("/api/comecar", json={"codigo": certo, **d}).status_code == 400
    assert oct(contas.USUARIOS.stat().st_mode)[-3:] == "600" and SENHA not in contas.USUARIOS.read_text()
    banco.apagar(antiga["id"])


def test_arquivo_estragado_nao_reabre_o_primeiro_acesso(porta, igor):
    from crecrole import contas
    contas.USUARIOS.write_text("{pela metade")
    c = porta()
    assert c.get("/api/eu").status_code == 400 and "estragado" in c.get("/api/eu").json()["erro"]
    assert igor.get("/api/historias").status_code == 500
    with pytest.raises(Exception, match="estragado"):
        contas.codigo()


def test_dois_ao_mesmo_tempo_criam_um_so(porta):
    from crecrole import contas
    cod, saidas = contas.codigo(), []
    ts = [threading.Thread(target=lambda n=n: saidas.append(porta().post("/api/comecar", json={"codigo": cod, "nome": f"Fulano {n}", "senha": SENHA}).status_code)) for n in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert saidas.count(200) == 1 and len(contas.listar()) == 1


# ------------------------------------------------------------------ senhas e sessoes

def test_entrar(porta, igor):
    c = porta()
    a, b = (c.post("/api/entrar", json={"nome": n, "senha": "errada errada"}) for n in ("Igor", "Ninguem"))
    assert a.status_code == b.status_code == 400 and a.json() == b.json()             # nao conta quem existe
    r = c.post("/api/entrar", json={"nome": "  IGOR ", "senha": SENHA})
    assert r.json()["estado"] == "dentro"
    biscoito = r.headers["set-cookie"].lower()
    assert "httponly" in biscoito and "samesite=lax" in biscoito and "secure" not in biscoito
    seguro = porta().post("/api/entrar", json={"nome": "Igor", "senha": SENHA}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" in seguro.headers["set-cookie"].lower()
    from crecrole import contas
    assert c.cookies[contas.COOKIE] not in contas.SESSOES.read_text()                 # no disco so fica a marca dela
    assert c.post("/api/sair", json={}).status_code == 200 and c.get("/api/historias").status_code == 401
    assert igor.get("/api/historias").status_code == 200                              # o outro aparelho continua dentro
    assert c.post("/api/entrar", json={"nome": "Igor", "senha": SENHA}, headers={"X-Crecrole": ""}).status_code == 403
    for lixo in ({}, {"nome": None, "senha": None}, {"nome": ["a"], "senha": {"x": 1}}, {"nome": "x" * 9999, "senha": "y" * 9999}):
        assert c.post("/api/entrar", json=lixo).status_code == 400, lixo


def test_erros_seguidos_fazem_esperar(porta, igor, monkeypatch):
    from crecrole import contas
    c = porta()
    assert [c.post("/api/entrar", json={"nome": "Igor", "senha": f"chute {n}"}).status_code for n in range(6)] == [400] * 5 + [429]
    r = c.post("/api/entrar", json={"nome": "igor", "senha": SENHA})
    assert r.status_code == 429 and "Espere" in r.json()["erro"]                       # nem a certa passa durante a espera
    agora = time.monotonic()
    monkeypatch.setattr(contas.time, "monotonic", lambda: agora + 31)
    assert c.post("/api/entrar", json={"nome": "Igor", "senha": "chute"}).status_code == 400
    assert c.post("/api/entrar", json={"nome": "Igor", "senha": SENHA}).status_code == 429   # a espera dobra
    monkeypatch.setattr(contas.time, "monotonic", lambda: agora + 100)
    assert c.post("/api/entrar", json={"nome": "Igor", "senha": SENHA}).status_code == 200
    codigos = [c.post("/api/comecar", json={"codigo": f"{n:08d}", "nome": "X", "senha": SENHA}).status_code for n in range(6)]
    assert codigos == [400] * 5 + [429]


def test_senha_provisoria(porta, igor, monkeypatch):
    from crecrole import contas
    r = igor.post("/api/pessoas", json={"nome": "João Batista"}).json()
    assert re.fullmatch(r"[a-z]+-[a-z]+-[a-z]+-\d{3}", r["senha"]) and igor.post("/api/pessoas", json={"nome": "joao  batista"}).status_code == 400
    c = porta()
    assert c.post("/api/entrar", json={"nome": "Joao Batista", "senha": r["senha"]}).json()["estado"] == "trocar"
    assert c.get("/api/historias").status_code == 401 and c.post("/api/historias", json={}).status_code == 401
    assert c.post("/api/senha", json={"nova": r["senha"]}).status_code == 400          # nao pode repetir a provisoria
    for fraca in ("1234567", "12345678", "aaaaaaaaaa", "Joao Batista", "x" * 201):
        assert c.post("/api/senha", json={"nova": fraca}).status_code == 400, fraca
    assert c.post("/api/senha", json={"nova": "moringa cheia"}).json()["estado"] == "dentro" and c.get("/api/historias").json() == []
    # senha nova do administrador derruba a de agora; a provisoria vence em 7 dias
    r = igor.post(f"/api/pessoas/{r['pessoa']['id']}/senha").json()
    assert c.post("/api/senha", json={"nova": "tomei a conta"}).status_code == 401       # a sessao velha nao serve para escolher a senha nova
    assert c.get("/api/historias").status_code == 401 and c.post("/api/entrar", json={"nome": "João Batista", "senha": "moringa cheia"}).status_code == 400
    agora = time.time()
    monkeypatch.setattr(contas.time, "time", lambda: agora + 7 * 86400 + 5)
    assert "venceu" in c.post("/api/entrar", json={"nome": "João Batista", "senha": r["senha"]}).json()["erro"]
    assert igor.get("/api/pessoas").json()[1]["venceu"]


def test_trocar_a_senha_derruba_os_outros_aparelhos(porta, igor):
    celular = porta()
    celular.post("/api/entrar", json={"nome": "Igor", "senha": SENHA})
    assert igor.post("/api/senha", json={"atual": "errada 123", "nova": "outra senha boa"}).status_code == 400
    assert igor.post("/api/senha", json={"atual": SENHA, "nova": "outra senha boa"}).status_code == 200
    assert igor.get("/api/historias").status_code == 200 and celular.get("/api/historias").status_code == 401
    celular.post("/api/entrar", json={"nome": "Igor", "senha": "outra senha boa"})
    assert celular.post("/api/sair", json={"todos": True}).status_code == 200 and igor.get("/api/historias").status_code == 401


def test_sessao_vence_sem_uso(porta, igor, monkeypatch):
    from crecrole import contas
    zero, guardado = time.time(), igor.cookies[contas.COOKIE]
    for dias, espera in ((59, 200), (118, 200), (179, 401)):                          # cada uso vale mais 60 dias
        monkeypatch.setattr(contas.time, "time", lambda d=dias: zero + d * 86400)
        assert igor.get("/api/eu").json()["estado"] == ("dentro" if espera == 200 else "entrar")   # abrir a pagina tambem renova o do navegador
        assert igor.get("/api/historias").status_code == espera, dias
        assert porta().get("/api/historias", headers={"Cookie": f"{contas.COOKIE}={guardado}"}).status_code == espera, dias   # mesmo que o navegador insista


def test_suspender_liberar_e_apagar(porta, igor):
    from crecrole import banco
    maria = convidar(igor, porta, postar=True)
    h = nova(maria, "Oi.")
    p = igor.get("/api/pessoas").json()
    assert [x["nome"] for x in p] == ["Igor", "Maria"] and p[1]["historias"] == 1 and p[1]["postar"] and p[0]["postar"]
    assert not igor.patch(f"/api/pessoas/{maria.uid}", json={"postar": False}).json()["postar"]
    igor.patch(f"/api/pessoas/{maria.uid}", json={"ativo": False})
    assert maria.get("/api/historias").status_code == 401
    r = maria.post("/api/entrar", json={"nome": "Maria", "senha": "arara azul 77"})
    assert r.status_code == 403 and "suspenso" in r.json()["erro"]
    igor.patch(f"/api/pessoas/{maria.uid}", json={"ativo": True})
    assert maria.post("/api/entrar", json={"nome": "Maria", "senha": "arara azul 77"}).status_code == 200
    assert [x["id"] for x in maria.get("/api/historias").json()] == [h["id"]]
    meu = nova(igor, "Fica.")
    assert igor.delete(f"/api/pessoas/{maria.uid}").status_code == 200
    assert maria.get("/api/historias").status_code == 401 and not banco.pasta(h["id"]).exists() and banco.pasta(meu["id"]).exists()
    assert igor.delete(f"/api/pessoas/{maria.uid}").status_code == 404
    igor.delete(f"/api/historias/{meu['id']}")


# ------------------------------------------------------------------ o que e de todos

def test_sons_e_musicas_sao_de_todos_mas_tem_dono(porta, igor):
    maria = convidar(igor, porta)
    som = lambda c, n: c.post(f"/api/sons?nome={n}", files={"arquivo": ("x.wav", wav())})
    tira = lambda c, n: {s["nome"]: s["tira"] for s in c.get("/api/sons").json()}[n]
    assert som(igor, "porteira").status_code == 200 and som(maria, "berrante").status_code == 200
    assert tira(maria, "berrante") and not tira(maria, "porteira") and tira(igor, "berrante") and not tira(igor, "flecha")
    assert som(maria, "porteira").status_code == 400 and som(maria, "flecha").status_code == 400    # nao troca o som dos outros
    assert som(maria, "berrante").status_code == 200
    assert maria.delete("/api/sons/porteira").status_code == 403 and maria.delete("/api/sons/berrante").status_code == 200
    assert igor.delete("/api/sons/porteira").status_code == 200
    m = igor.post("/api/musicas", files={"arquivo": ("Baião.wav", wav(3))}).json()["nova"]
    assert [x["tira"] for x in maria.get("/api/musicas").json()] == [False] and "dono" not in maria.get("/api/musicas").text
    assert maria.delete(f"/api/musicas/{m}").status_code == 403 and maria.get(f"/api/musicas/{m}/ouvir").status_code == 200
    assert igor.delete(f"/api/musicas/{m}").json() == []


def test_historia_nova_nao_herda_de_outra_pessoa(porta, igor):
    h = nova(igor, "Oi.")
    igor.patch(f"/api/historias/{h['id']}", json={"voz": {"modo": "personagens", "personagens": {"Segredo": {"voz": "local:alex"}}}})
    n = nova(convidar(igor, porta))
    assert n["voz"]["personagens"] == {} and n["voz"]["modo"] == "narrador"
    igor.delete(f"/api/historias/{h['id']}")


def test_fila_reveza_as_pessoas(monkeypatch):
    from crecrole import fila as m
    ordem = []

    class Falso:
        def __init__(self, args, **_):
            ordem.append(args[4])
            self.stdout, self.pid = iter([b'{"pronto": {}}\n']), 0
            time.sleep(.05)

        def wait(self):
            return 0
    trava = threading.Event()
    monkeypatch.setattr(m.subprocess, "Popen", lambda *a, **k: (trava.wait(), Falso(*a, **k))[1])
    f = m.Fila()
    for n in range(3):
        f.pedir("final", f"igor{n}", dono="igor")
    f.pedir("final", "maria0", dono="maria")
    trava.set()
    ate = time.time() + 5
    while len(ordem) < 4 and time.time() < ate:
        time.sleep(.02)
    assert ordem == ["igor0", "maria0", "igor1", "igor2"]


# ------------------------------------------------------------------ comando do terminal

def test_comando_do_terminal(porta, igor, capsys):
    from crecrole import contas
    assert contas.principal(["codigo"]) == 0 and capsys.readouterr().out == "JA_TEM\n"
    assert contas.principal(["senha", "Quem"]) == 1 and "igor" in capsys.readouterr().out
    assert contas.principal(["senha", "igor"]) == 0
    prov = capsys.readouterr().out.strip().split(": ")[1]
    c = porta()
    assert igor.get("/api/historias").status_code == 401 and c.post("/api/entrar", json={"nome": "Igor", "senha": prov}).json()["estado"] == "trocar"
    assert c.post("/api/senha", json={"nova": "nova do igor"}).status_code == 200 and c.get("/api/pessoas").status_code == 200

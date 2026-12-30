"""Agendar pelo Buffer: do botao ate a postagem no Buffer de mentira, com o envio num processo a parte."""
import json
import os
import time
from pathlib import Path

import pytest
from buffer_falso import CHAVE
from conftest import BUFFER, entrar_como_igor
from test_servidor import nova

DADOS = Path(os.environ["CRECROLE_DADOS"])


@pytest.fixture(scope="module")
def c(edge):
    from fastapi.testclient import TestClient

    from crecrole.servidor import app
    with TestClient(app, base_url="http://100.80.17.50", headers={"X-Crecrole": "1"}) as cliente:
        entrar_como_igor(cliente)
        yield cliente


@pytest.fixture(autouse=True)
def limpo(c):
    BUFFER.zerar()
    for x in BUFFER.canais:
        x.update(isDisconnected=False, isLocked=False, isQueuePaused=False)
    BUFFER.canais[1]["type"] = "business"
    assert c.post("/api/redes", json={"chave": CHAVE}).status_code == 200
    yield
    BUFFER.modo = "normal"


def pronta(c, titulo="A flecha", mb=1):
    """Historia com um "video final" ja gerado (o conteudo nao importa aqui)."""
    h = nova(c, "Uma linha.", titulo)
    s = DADOS / "historias" / h["id"] / "saida"
    s.mkdir(exist_ok=True)
    (s / "final.mp4").write_bytes(b"\0\0\0\x20ftypisom" + os.urandom(int(mb * 1e6)))
    (s / "final.json").write_text(json.dumps({"rev": h["rev"], "feito": 1, "dur": 66.0, "mb": mb, "inicios": [0], "avisos": [], "sem_imagem": 0}))
    return h


def marcar(c, h, redes=("tiktok", "instagram", "facebook"), em=7200, espera=200, **mais):
    r = c.post(f"/api/historias/{h['id']}/envios", json={"quando": time.time() + em, "texto": "Ele trouxe três potes.", "hashtags": "fantasia, #sertão", "redes": list(redes), **mais})
    assert r.status_code == espera, r.text
    return r.json()


def esperar(c, h, limite=25):
    ate = time.time() + limite
    while time.time() < ate:
        e = c.get(f"/api/historias/{h['id']}/envios").json()[0]
        if not any(x["estado"] in ("espera", "enviando") for x in e["redes"]):
            time.sleep(.1)
            return e
        time.sleep(.1)
    raise AssertionError(e)


estados = lambda e: {x["rede"]: x["estado"] for x in e["redes"]}


# ------------------------------------------------------------------ o caminho normal

def test_agendar_nas_tres_redes_e_no_kwai(c):
    h = pronta(c)
    e = marcar(c, h, ("tiktok", "instagram", "facebook", "kwai"), texto="Ele trouxe três potes. #medieval")[0]
    assert e["sem_hashtag"] == "Ele trouxe três potes."
    e = esperar(c, h)
    assert estados(e) == {"tiktok": "agendado", "instagram": "agendado", "facebook": "agendado", "kwai": "mao"}
    assert len(BUFFER.assets) == 1 and len(next(iter(BUFFER.assets.values()))) > 1e6        # sobe uma vez so, para as tres
    por = {p["channelId"]: p for p in BUFFER.posts.values()}
    assert {p["text"] for p in por.values()} == {"Ele trouxe três potes. #medieval\n\n#fantasia #sertão"} and len(por) == 3
    assert por["c-tt"]["metadata"] == {"tiktok": {"isAiGenerated": True}} and por["c-fb"]["metadata"] == {"facebook": {"type": "reel"}}
    assert por["c-ig"]["metadata"] == {"instagram": {"type": "reel", "shouldShareToFeed": True, "isAiGenerated": True}}
    assert por["c-tt"]["dueAt"] == time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(e["quando"]))
    lista = {x["id"]: x["agendada"] for x in c.get("/api/historias").json()}
    assert lista[h["id"]] == e["quando"]
    p = c.get("/api/redes").json()
    assert p["proximas"][0]["por"] == "Igor" and p["proximas"][0]["redes"] == ["TikTok", "Instagram", "Facebook"] and p["hashtags"] == "#fantasia #sertão"
    assert CHAVE not in p.__repr__() and oct((DADOS / "contas" / "redes.json").stat().st_mode)[-3:] == "600"
    # mudar a historia nao muda o que vai ao ar, e o Kwai baixa a copia certa
    antes = c.get(f"/api/historias/{h['id']}/envios/{e['id']}.mp4").content
    (DADOS / "historias" / h["id"] / "saida" / "novo").write_bytes(b"outro")
    os.replace(DADOS / "historias" / h["id"] / "saida" / "novo", DADOS / "historias" / h["id"] / "saida" / "final.mp4")
    assert c.get(f"/api/historias/{h['id']}/envios/{e['id']}.mp4").content == antes
    assert estados(c.patch(f"/api/historias/{h['id']}/envios/{e['id']}", json={"kwai": True}).json()[0])["kwai"] == "postado"
    assert estados(c.patch(f"/api/historias/{h['id']}/envios/{e['id']}", json={"kwai": False}).json()[0])["kwai"] == "mao"


def test_youtube(c):
    h = pronta(c)
    e = marcar(c, h, ("youtube", "tiktok"), titulo="  Ninguém  abriu a porta ")[0]
    assert [x["rede"] for x in e["redes"]] == ["tiktok", "youtube"] and e["titulo"] == "Ninguém abriu a porta"
    assert estados(esperar(c, h)) == {"tiktok": "agendado", "youtube": "agendado"} and len(BUFFER.assets) == 1
    p = next(p for p in BUFFER.posts.values() if p["channelId"] == "c-yt")
    assert p["metadata"] == {"youtube": {"type": "short", "title": "Ninguém abriu a porta", "categoryId": "1", "madeForKids": False, "isAiGenerated": False}}
    assert p["text"] == "Ele trouxe três potes.\n\n#fantasia #sertão"
    c.request("DELETE", f"/api/historias/{h['id']}/envios/{e['id']}")
    assert BUFFER.posts == {}
    assert marcar(c, pronta(c), ("tiktok",), titulo="Sobrou")[0]["titulo"] is None            # sem YouTube, o titulo nao fica guardado


def test_youtube_resposta_perdida_e_de_novo_leva_o_titulo(c):
    h = pronta(c)
    BUFFER.modo = "erro 502"
    e = marcar(c, h, ("youtube",), titulo="A porta")[0]
    assert estados(esperar(c, h)) == {"youtube": "incerto"} and BUFFER.posts == {}
    BUFFER.modo = "normal"
    c.post(f"/api/historias/{h['id']}/envios/{e['id']}/denovo")
    assert estados(esperar(c, h)) == {"youtube": "agendado"} and [p["metadata"]["youtube"]["title"] for p in BUFFER.posts.values()] == ["A porta"]


def test_youtube_recusa_antes_de_enviar(c):
    h = pronta(c)
    for diz, mais in (("Escreva o título", {}), ("Escreva o título", {"titulo": "   "}), ("passou de 100", {"titulo": "x" * 101}), ("< e >", {"titulo": "a < b"}), ("< e >", {"titulo": "a", "texto": "b > c"}),
                      ("comprido demais", {"titulo": "a", "texto": "ã" * 2500})):
        assert diz in marcar(c, h, ("youtube",), espera=400, **mais)["erro"], diz
    f = DADOS / "historias" / h["id"] / "saida" / "final.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "dur": 180.4}))
    assert "até 3 minutos" in marcar(c, h, ("youtube",), espera=400, titulo="a")["erro"]
    assert marcar(c, h, ("tiktok",))[0]["redes"][0]["rede"] == "tiktok"                       # nas outras redes, pode
    esperar(c, h)
    assert marcar(c, pronta(c), ("youtube",), titulo="x" * 100)[0]["redes"][0]["rede"] == "youtube"


def test_video_que_ja_saiu_nao_repete_sem_perguntar(c):
    h = pronta(c)
    u = f"/api/historias/{h['id']}/envios"
    e = marcar(c, h, ("tiktok", "instagram", "kwai"))[0]
    esperar(c, h)
    next(p for p in BUFFER.posts.values() if p["channelId"] == "c-tt")["status"] = "sent"
    c.patch(f"{u}/{e['id']}", json={"kwai": True})
    c.post(f"{u}/conferir", json={"agora": True})
    r = marcar(c, h, ("tiktok", "kwai", "youtube"), espera=409, titulo="a")
    assert sorted(r["ja"]) == ["kwai", "tiktok"] and "já saiu no TikTok em " in r["erro"] and "spam" in r["erro"]
    assert len(c.get(u).json()) == 1                                 # a pergunta nao cria nada
    assert "já está agendada no Instagram" in marcar(c, h, ("instagram",), espera=400)["erro"]    # o que ainda vai sair continua recusado
    c.request("DELETE", f"{u}/{e['id']}")                                                       # cancela o Instagram e tira a postagem da lista...
    assert c.request("DELETE", f"{u}/{e['id']}?tirar=1").json() == []
    assert marcar(c, h, ("tiktok",), espera=409)["ja"] == ["tiktok"]                            # ...e o que foi ao ar continua lembrado
    assert len(marcar(c, h, ("tiktok",), repetir=True)) == 1 and estados(esperar(c, h)) == {"tiktok": "agendado"}
    assert c.request("DELETE", f"/api/historias/{h['id']}").status_code == 400                  # tem postagem na fila
    outra = pronta(c)
    assert len(marcar(c, outra, ("tiktok",))) == 1                                              # outra historia nao tem nada com isso
    esperar(c, outra)
    BUFFER.posts.clear()


def test_ligado_numa_versao_sem_youtube(c):
    """Quem atualiza da 1.3.0 nao precisa ligar o Buffer de novo; o Facebook so aparece com uma Pagina ligada."""
    p = DADOS / "contas" / "redes.json"
    d = json.loads(p.read_text())
    d["canais"] = [x for x in d["canais"] if x["rede"] != "youtube"]
    del d["escolha"]["youtube"]
    p.write_text(json.dumps(d))
    fb = BUFFER.canais.pop(2)
    try:
        BUFFER.modo = "devagar"
        assert c.get("/api/redes").json()["ligado"]                                           # sem o Buffer, a tela abre do mesmo jeito
        BUFFER.modo = "normal"
        r = {x["rede"]: x for x in c.get("/api/redes").json()["redes"]}
        assert list(r) == ["tiktok", "instagram", "youtube"] and r["youtube"]["canais"] == [{"id": "c-yt", "nome": "Contos do Igor", "problema": None}]
        n = len(BUFFER.pedidos)
        c.get("/api/redes")
        assert len(BUFFER.pedidos) == n                                                       # pergunta uma vez so
        assert "Facebook ainda não está ligado" in marcar(c, pronta(c), ("facebook",), espera=400)["erro"]
    finally:
        BUFFER.canais.insert(2, fb)


def test_depois_da_hora_mostra_o_link_ou_o_erro(c):
    h = pronta(c)
    marcar(c, h, ("tiktok", "facebook"))
    e = esperar(c, h)
    tt, fb = (next(p for p in BUFFER.posts.values() if p["channelId"] == x) for x in ("c-tt", "c-fb"))
    n = len(BUFFER.pedidos)
    c.post(f"/api/historias/{h['id']}/envios/conferir")
    assert len(BUFFER.pedidos) == n                                                    # antes da hora, nao gasta pedido
    tt.update(status="sent", externalLink="https://www.tiktok.com/@igor/video/1")
    fb.update(status="error", error={"message": "Reconnect your Page", "rawError": None, "supportUrl": None})
    e = c.post(f"/api/historias/{h['id']}/envios/conferir", json={"agora": True}).json()[0]
    assert estados(e) == {"tiktok": "postado", "facebook": "erro"} and e["redes"][0]["link"].endswith("/1") and e["redes"][1]["erro"] == "Reconnect your Page"


def test_mudou_ou_apagou_no_site_do_buffer(c):
    h = pronta(c)
    e = marcar(c, h, ("tiktok", "instagram"))[0]
    esperar(c, h)
    a, b = list(BUFFER.posts.values())
    a["dueAt"] = "2027-01-15T21:00:00.000Z"
    del BUFFER.posts[b["id"]]
    e = c.post(f"/api/historias/{h['id']}/envios/conferir", json={"agora": True}).json()[0]
    assert e["redes"][0]["estado"] == "agendado" and e["redes"][0]["quando"] == 1800046800
    assert e["redes"][1]["estado"] == "cancelado" and "site do Buffer" in e["redes"][1]["erro"]


# ------------------------------------------------------------------ nada sai duas vezes

def test_dois_toques_nao_viram_duas_postagens(c):
    h = pronta(c)
    marcar(c, h, ("tiktok",))
    assert "já está agendada no TikTok" in marcar(c, h, ("tiktok",), espera=400)["erro"]
    esperar(c, h)
    assert len(BUFFER.posts) == 1


def test_resposta_perdida_nao_duplica(c):
    h = pronta(c)
    BUFFER.modo = "cai depois de criar"
    marcar(c, h, ("tiktok",))
    e = esperar(c, h)
    assert estados(e) == {"tiktok": "incerto"} and len(BUFFER.posts) == 1
    BUFFER.modo = "normal"
    e = c.post(f"/api/historias/{h['id']}/envios/{e['id']}/denovo").json()[0]          # acha a que ja existe em vez de criar outra
    assert estados(e) == {"tiktok": "agendado"} and len(BUFFER.posts) == 1
    c.request("DELETE", f"/api/historias/{h['id']}/envios/{e['id']}")
    assert BUFFER.posts == {}


def test_erro_do_buffer_sem_criar(c):
    h = pronta(c)
    BUFFER.modo = "erro 502"
    marcar(c, h, ("tiktok",))
    e = esperar(c, h)
    assert estados(e) == {"tiktok": "incerto"} and BUFFER.posts == {}
    BUFFER.modo = "normal"
    c.post(f"/api/historias/{h['id']}/envios/{e['id']}/denovo")
    assert estados(esperar(c, h)) == {"tiktok": "agendado"} and len(BUFFER.posts) == 1 and len(BUFFER.assets) == 1     # nao sobe o video de novo


def test_servidor_desligou_no_meio(c):
    from crecrole import postagem
    h = pronta(c)
    e = marcar(c, h, ("tiktok", "instagram"))[0]
    esperar(c, h)
    p = DADOS / "historias" / h["id"] / "envios.json"
    d = json.loads(p.read_text())
    alvo = next(x for x in d if x["id"] == e["id"])
    alvo["redes"]["tiktok"].update(estado="enviando", post=None)
    alvo["redes"]["instagram"].update(estado="espera", post=None)
    p.write_text(json.dumps(d))
    faltam = [x for x in postagem.retomar() if x[0] == h["id"]]
    assert faltam == [(h["id"], e["id"], faltam[0][2])] and faltam[0][2]
    assert estados(c.get(f"/api/historias/{h['id']}/envios").json()[0]) == {"tiktok": "incerto", "instagram": "espera"}


# ------------------------------------------------------------------ quando da errado

def test_uma_rede_falha_e_as_outras_seguem(c):
    h = pronta(c)
    BUFFER.modo = "fila cheia"
    marcar(c, h)
    e = esperar(c, h)
    assert estados(e) == {"tiktok": "agendado", "instagram": "erro", "facebook": "agendado"} and "cabem 10" in e["redes"][1]["erro"]
    BUFFER.modo = "normal"
    c.post(f"/api/historias/{h['id']}/envios/{e['id']}/denovo")
    assert set(estados(esperar(c, h)).values()) == {"agendado"} and len(BUFFER.posts) == 3


@pytest.mark.parametrize("modo,diz", [("sem permissao", "assets:write"), ("cai no envio", "Buffer"), ("devagar", "10 minutos")])
def test_nem_chegou_a_criar(c, modo, diz):
    h = pronta(c)
    BUFFER.modo = modo
    marcar(c, h, ("tiktok", "facebook"))
    e = esperar(c, h)
    assert set(estados(e).values()) == {"erro"} and diz in e["redes"][0]["erro"] and BUFFER.posts == {}


def test_o_que_e_recusado_antes_de_enviar(c):
    h = pronta(c)
    for diz, mais in (("10 minutos", {"em": 60}), ("um ano", {"em": 400 * 86400}), ("pelo menos uma rede", {"redes": ()}), ("até 5 hashtags", {"hashtags": "a b c d e f"}),
                      ("até 5 hashtags", {"texto": "#a #b #c", "hashtags": "d e f"}), ("não serve como hashtag", {"hashtags": "a-b"}), ("2200 letras", {"texto": "x" * 2190}), ("Escreva o texto", {"texto": " ", "hashtags": ""})):
        assert diz in marcar(c, h, espera=400, **mais)["erro"], diz
    c.patch(f"/api/historias/{h['id']}", json={"roteiro": "Mudou."})
    assert "Gere de novo" in marcar(c, h, espera=400)["erro"] and "vídeo final antes" in marcar(c, nova(c, "Oi."), espera=400)["erro"]
    assert BUFFER.posts == {} and not list((DADOS / "historias" / h["id"]).glob("envios/*"))
    assert marcar(c, pronta(c), ("kwai",), em=5, texto="", hashtags="")[0]["redes"][0]["estado"] == "mao"      # no Kwai e na mao: nao tem folga nem texto obrigatorio


def test_horizontal_nao_vai_pelo_buffer(c):
    h = pronta(c)
    h2 = c.patch(f"/api/historias/{h['id']}", json={"tela": "horizontal"}).json()
    s = DADOS / "historias" / h["id"] / "saida" / "final.json"
    s.write_text(json.dumps({**json.loads(s.read_text()), "rev": h2["rev"]}))
    for redes in (["tiktok"], ["youtube"], ["kwai"]):
        assert "YouTube Studio" in marcar(c, h, redes, espera=400, titulo="A flecha")["erro"]
    assert not BUFFER.posts


def test_conta_com_problema(c):
    BUFFER.canais[0]["isDisconnected"] = True
    BUFFER.canais[1]["type"] = "profile"
    r = c.patch("/api/redes", json={"atualizar": True}).json()
    p = {x["rede"]: x["canais"][0]["problema"] for x in r["redes"]}
    assert "caiu" in p["tiktok"] and "profissional" in p["instagram"] and p["facebook"] is None
    h = pronta(c)
    assert "caiu" in marcar(c, h, ("tiktok",), espera=400)["erro"] and "Conta pessoal" in marcar(c, h, ("instagram",), espera=400)["erro"]
    assert c.patch("/api/redes", json={"escolha": {"facebook": "c-tt"}}).status_code == 400


def test_chave(c):
    assert "não aceitou a chave" in c.post("/api/redes", json={"chave": "x" * 30}).json()["erro"]
    assert c.get("/api/redes").json()["ligado"]                                        # a que valia continua
    assert c.post("/api/redes", json={"chave": "tem espaco no meio dela"}).status_code == 400
    assert not c.request("DELETE", "/api/redes").json()["ligado"] and "não está ligado" in marcar(c, pronta(c), espera=400)["erro"]


# ------------------------------------------------------------------ cancelar e apagar

def test_cancelar(c):
    h = pronta(c)
    marcar(c, h, ("tiktok", "instagram", "kwai"))
    e = esperar(c, h)
    assert "Cancele a postagem" in c.request("DELETE", f"/api/historias/{h['id']}").json()["erro"]
    next(p for p in BUFFER.posts.values() if p["channelId"] == "c-tt").update(status="sent", externalLink="https://x")
    e = c.request("DELETE", f"/api/historias/{h['id']}/envios/{e['id']}").json()[0]
    assert estados(e) == {"tiktok": "postado", "instagram": "cancelado", "kwai": "cancelado"} and [p["channelId"] for p in BUFFER.posts.values()] == ["c-tt"]
    assert not (DADOS / "historias" / h["id"] / "envios" / f"{e['id']}.mp4").exists()
    assert c.request("DELETE", f"/api/historias/{h['id']}/envios/{e['id']}?tirar=1").json() == [] and c.request("DELETE", f"/api/historias/{h['id']}").status_code == 200


def test_cancelar_no_meio_do_envio(c):
    h = pronta(c, mb=8)
    BUFFER.lento = .05
    e = marcar(c, h, ("tiktok", "facebook"))[0]
    time.sleep(2)
    e = c.request("DELETE", f"/api/historias/{h['id']}/envios/{e['id']}").json()[0]
    assert set(estados(e).values()) == {"cancelado"}
    time.sleep(2.5)
    assert BUFFER.posts == {} and set(estados(c.get(f"/api/historias/{h['id']}/envios").json()[0]).values()) == {"cancelado"}


# ------------------------------------------------------------------ quem pode

def test_so_quem_o_administrador_liberou(c):
    from fastapi.testclient import TestClient

    from crecrole.servidor import app
    r = c.post("/api/pessoas", json={"nome": "Rita"}).json()
    uid = r["pessoa"]["id"]
    with TestClient(app, base_url="http://100.80.17.50", headers={"X-Crecrole": "1"}) as rita:
        rita.post("/api/entrar", json={"nome": "Rita", "senha": r["senha"]})
        rita.post("/api/senha", json={"nova": "arara azul 77"})
        h = pronta(rita, "Segredo da Rita")
        u = f"/api/historias/{h['id']}/envios"
        for metodo, url in (("GET", "/api/redes"), ("GET", u), ("POST", u), ("POST", u + "/conferir"), ("POST", u + "/0123456789/denovo"), ("PATCH", u + "/0123456789"), ("DELETE", u + "/0123456789"), ("GET", u + "/0123456789.mp4")):
            assert rita.request(metodo, url, json={}).status_code == 403, url
        c.patch(f"/api/pessoas/{uid}", json={"postar": True})
        marcar(rita, h, ("tiktok",))
        esperar(rita, h)
        assert rita.get("/api/redes").json()["proximas"] is None
        for metodo in ("POST", "PATCH", "DELETE"):                                     # a ligacao e so do administrador
            assert rita.request(metodo, "/api/redes", json={"chave": CHAVE}).status_code == 403
        p = next(x for x in c.get("/api/redes").json()["proximas"] if x["por"] == "Rita")
        assert p["texto"].startswith("Ele trouxe") and "Segredo" not in json.dumps(p) and rita.request("DELETE", f"/api/redes/{h['id']}/{p['id']}").status_code == 403
        assert "tem postagem agendada" in c.request("DELETE", f"/api/pessoas/{uid}").json()["erro"]
        assert p["id"] not in json.dumps(c.request("DELETE", f"/api/redes/{h['id']}/{p['id']}").json()["proximas"]) and BUFFER.posts == {}
        assert c.request("DELETE", f"/api/pessoas/{uid}").status_code == 200

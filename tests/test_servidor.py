"""A API inteira, com o servidor de verdade e trabalhos rodando em processos a parte."""
import io
import json
import os
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def c(edge):
    os.environ["EDGE_FALSO"] = f"127.0.0.1:{edge.porta}"          # os processos filhos tambem falam com o Edge de mentira
    os.environ["PYTHONPATH"] = f"{RAIZ}:{RAIZ}/tests/falso"
    from fastapi.testclient import TestClient

    from conftest import entrar_como_igor

    from crecrole.servidor import app
    with TestClient(app, base_url="http://100.80.17.50", headers={"X-Crecrole": "1"}) as cliente:
        entrar_como_igor(cliente)
        yield cliente


def png(cor=(200, 120, 60), tam=(900, 1600), alfa=False, boneco=False):
    img = Image.new("RGBA" if alfa else "RGB", tam, (0, 0, 0, 0) if alfa else cor)
    if alfa or boneco:
        d = ImageDraw.Draw(img)
        d.ellipse((tam[0] * .25, tam[1] * .1, tam[0] * .75, tam[1] * .9), fill=(30, 40, 90, 255) if alfa else (30, 40, 90))
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def video(seg=2.0, w=640, h=360, som=True):
    from crecrole.ferramentas import rodar
    p = Path(os.environ["CRECROLE_DADOS"]) / f"v{seg}{w}{som}.mp4"
    if not p.exists():
        rodar(["-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate=24:duration={seg}", *(["-f", "lavfi", "-i", f"sine=500:d={seg}"] if som else []),
               "-c:v", "libx264", "-pix_fmt", "yuv420p", p])
    return p.read_bytes()


def wav(seg=1.0, freq=300):
    from crecrole.ferramentas import gravar_wav
    p = Path(os.environ["CRECROLE_DADOS"]) / f"s{seg}{freq}.wav"
    gravar_wav(p, .3 * np.sin(2 * np.pi * freq * np.arange(int(48000 * seg)) / 48000))
    return p.read_bytes()


def nova(c, roteiro="", titulo="Teste"):
    h = c.post("/api/historias", json={"titulo": titulo}).json()
    return c.patch(f"/api/historias/{h['id']}", json={"roteiro": roteiro}).json() if roteiro else h


def enviar(c, h, n, nome, dados, papel="auto", espera=200):
    r = c.post(f"/api/historias/{h['id']}/cenas/{h['cenas'][n]['id']}/arquivo?papel={papel}", files={"arquivo": (nome, dados)})
    assert r.status_code == espera, r.text
    return r.json()


def esperar(c, h, tipo, limite=150):
    ate = time.time() + limite
    while time.time() < ate:
        ts = [t for t in c.get(f"/api/historias/{h['id']}/trabalhos").json()["trabalhos"] if t["tipo"] == tipo]
        if ts and ts[-1]["estado"] not in ("espera", "fazendo"):
            return ts[-1]
        time.sleep(.2)
    raise AssertionError(f"{tipo} nao terminou: {ts}")


# ------------------------------------------------------------------ seguranca

def test_porteiro(c):
    assert c.post("/api/historias", json={}, headers={"X-Crecrole": ""}).status_code == 403
    assert c.get("/", headers={"Host": "site-malvado.com"}).status_code == 421
    assert c.get("/", headers={"Host": "vm.rede.ts.net:8443"}).status_code == 200
    assert "default-src 'self'" in c.get("/").headers["content-security-policy"]


@pytest.mark.parametrize("ruim", ["..", "%2e%2e", "..%2f..%2fetc", "a/../../b", "ABC", "x" * 40])
def test_caminhos_maliciosos(c, ruim):
    assert c.get(f"/api/historias/{ruim}").status_code in (404, 405)
    assert c.delete(f"/api/historias/{ruim}").status_code in (404, 405)
    h = nova(c, "Oi.")
    r = c.get(f"/api/historias/{h['id']}/midia/{ruim}")                  # o cliente resolve ".." sozinho: vira a propria historia
    assert r.status_code in (404, 405) or r.json().get("id") == h["id"] or isinstance(r.json(), list)
    assert c.get(f"/api/historias/{h['id']}/midia/..%2fhistoria.json").status_code == 404
    c.delete(f"/api/historias/{h['id']}")


def test_nome_de_arquivo_nao_vira_caminho(c):
    h = nova(c, "Oi.")
    v = enviar(c, h, 0, "../../../etc/<b>x</b>.png", png())
    f = v["cenas"][0]["imagens"][0]
    assert f["nome"] == "x</b>.png" or "/" not in f["nome"]
    assert (Path(os.environ["CRECROLE_DADOS"]) / "historias" / h["id"] / "midia" / f["arq"]).exists()


# ------------------------------------------------------------------ roteiro e cenas

def test_roteiro_guarda_e_mantem_imagens(c):
    h = nova(c, "Primeira linha aqui.\nSegunda linha aqui.\nTerceira linha aqui.")
    h = enviar(c, h, 1, "a.png", png())
    dono = h["cenas"][1]["id"]
    h = c.patch(f"/api/historias/{h['id']}", json={"roteiro": "Linha nova no topo.\nPrimeira linha aqui.\nSegunda linha, aqui mudou.\nTerceira linha aqui."}).json()
    assert [bool(x["imagens"]) for x in h["cenas"]] == [False, False, True, False] and h["cenas"][2]["id"] == dono
    h = c.patch(f"/api/historias/{h['id']}", json={"roteiro": "Só isto ficou agora."}).json()
    assert h["guardadas"] >= 1
    h = c.patch(f"/api/historias/{h['id']}", json={"roteiro": "Só isto ficou agora.\nSegunda linha, aqui mudou."}).json()
    assert h["cenas"][1]["id"] == dono and h["cenas"][1]["imagens"]          # voltou a linha, voltou a imagem
    assert c.get(f"/api/historias/{h['id']}/midia/{h['cenas'][1]['imagens'][0]['arq']}.mini.webp").status_code == 200


def test_personagem_sugerido(c):
    h = nova(c, "Guarda: Abra o portão!\nTodo mundo sabe: é assim.")
    if "Guarda" in h["voz"]["personagens"]:
        h = c.patch(f"/api/historias/{h['id']}", json={"voz": {"personagens": {}}}).json()
    assert h["sugestoes"] == ["Guarda"]
    h = c.patch(f"/api/historias/{h['id']}", json={"voz": {"personagens": {"Guarda": {"voz": "local:santa"}}}}).json()
    assert h["sugestoes"] == [] and h["cenas"][0]["falas"][0]["quem"] == "Guarda" and h["cenas"][0]["texto"] == "Abra o portão!"
    r = c.patch(f"/api/historias/{h['id']}", json={"voz": {"personagens": {"A: B": {"voz": "local:santa"}}}})
    assert r.status_code == 400 and "nome de personagem" in r.json()["erro"]
    assert c.patch(f"/api/historias/{h['id']}", json={"voz": {"narrador": {"voz": "edge:x'/><script>"}}}).status_code == 400


def test_arquivos_por_tipo(c):
    h = nova(c, "Um dois três.\nQuatro cinco.")
    h = enviar(c, h, 0, "a.png", png())
    assert h["cenas"][0]["tipo"] == "imagem" and h["cenas"][0]["falta"] is None and h["cenas"][1]["falta"] == "sem imagem"
    h = enviar(c, h, 0, "b.png", png((0, 200, 0)))
    assert h["cenas"][0]["tipo"] == "poses" and len(h["cenas"][0]["imagens"]) == 2
    ordem = [f["arq"] for f in h["cenas"][0]["imagens"]][::-1]
    h = c.patch(f"/api/historias/{h['id']}/cenas/{h['cenas'][0]['id']}", json={"ordem_imagens": ordem}).json()
    assert [f["arq"] for f in h["cenas"][0]["imagens"]] == ordem
    h = enviar(c, h, 0, "c.mp4", video())
    assert h["cenas"][0]["tipo"] == "clipe" and h["cenas"][0]["clipe"]["dur"] == 2.0 and h["cenas"][0]["clipe"]["audio"]
    h = c.request("DELETE", f"/api/historias/{h['id']}/cenas/{h['cenas'][0]['id']}/arquivo/{h['cenas'][0]['clipe']['arq']}").json()
    assert h["cenas"][0]["clipe"] is None and h["cenas"][0]["falta"] == "falta o clipe"
    for nome, dados, papel, diz in (("x.txt", b"oi, isto e texto", "auto", "não é uma imagem nem um vídeo"), ("x.png", b"", "auto", "vazio"),
                                    ("x.mp4", video(), "fundo", "é um vídeo"), ("x.png", png(), "clipe", "é uma imagem"),
                                    ("x.png", png()[:300], "auto", ""), ("x.png", png(tam=(20, 20)), "auto", "pequena demais"),
                                    ("x.png", png(), "gravacao", "não tem som")):
        assert diz in enviar(c, h, 1, nome, dados, papel, 400)["erro"]
    assert not list((Path(os.environ["CRECROLE_DADOS"]) / "tmp").iterdir())           # nada esquecido


def test_ajustes_tem_limite(c):
    h = nova(c, "Um dois três.")
    u = f"/api/historias/{h['id']}/cenas/{h['cenas'][0]['id']}"
    a = c.patch(u, json={"ajustes": {"tam": 99, "x": -9, "foco": [2, -1], "mov": "explodir", "camera": "afasta", "lixo": 1}}).json()["cenas"][0]["ajustes"]
    assert (a["tam"], a["x"], a["foco"], a["mov"], a["camera"]) == (1.8, -.3, [1, 0], "respira", "afasta") and "lixo" not in a
    assert c.patch(u, json={"ajustes": {"tam": "nan"}}).status_code == 400 and c.patch(u, json={"tipo": "xx"}).status_code == 400


def test_distribuir(c):
    h = nova(c, "\n".join(f"Linha {n}." for n in range(1, 13)))
    r = c.post(f"/api/historias/{h['id']}/distribuir", json={"nomes": ["12-personagem.png", "12 fundo.png", "8-2.png", "8-1.png", "08.mp4", "03.png", "WhatsApp 2026.jpg", "44.png"]}).json()
    assert {x["nome"]: (x["numero"], x["papel"]) for x in r} == {
        "03.png": (3, "imagem"), "8-1.png": (8, "imagem"), "8-2.png": (8, "pose"), "08.mp4": (8, "clipe"), "12-personagem.png": (12, "personagem_novo"),
        "12 fundo.png": (12, "fundo"), "WhatsApp 2026.jpg": (1, "imagem"), "44.png": (44, "imagem" if False else "pose")}
    assert [x["cena"] for x in r if x["nome"] == "44.png"] == [None]


def test_arquivos_acima_de_99(c):
    longa = nova(c, "\n".join(f"Linha {n}." for n in range(1, 131)))
    r = c.post(f"/api/historias/{longa['id']}/distribuir", json={"nomes": ["108.mp4", "130-2.png", "130-1.png", "007.png"]}).json()
    assert {x["nome"]: (x["numero"], x["papel"]) for x in r} == {"108.mp4": (108, "clipe"), "130-1.png": (130, "imagem"), "130-2.png": (130, "pose"), "007.png": (7, "imagem")}
    curta = nova(c, "Uma.\nDuas.")
    assert c.post(f"/api/historias/{curta['id']}/distribuir", json={"nomes": ["720.png"]}).json()[0]["numero"] == 1      # numa historia curta, e so um nome


def test_video_ganha_da_imagem_de_mesmo_numero(c):
    h = nova(c, "\n".join(f"Linha {i}." for i in range(1, 14)))
    r = c.post(f"/api/historias/{h['id']}/distribuir", json={"nomes": ["12.mp4", "12.png", "3.png", "5 fundo.png", "5.mp4", "7-1.png", "7-2.png"]}).json()
    por = {x["nome"]: x for x in r}
    assert [x["nome"] for x in r if x["numero"] == 12] == ["12.png", "12.mp4"] and [n for n, x in por.items() if x["reserva"]] == ["5 fundo.png", "12.png"]
    for x, dados in zip([x for x in r if x["numero"] == 12], (png(), video(1.0))):                  # na ordem em que a tela envia
        h = enviar(c, h, 11, x["nome"], dados, x["papel"])
    assert h["cenas"][11]["tipo"] == "clipe" and h["cenas"][11]["clipe"] and len(h["cenas"][11]["imagens"]) == 1


def test_dois_aparelhos_no_mesmo_roteiro(c):
    h = nova(c, "Primeira linha.")
    u, rev = f"/api/historias/{h['id']}", h["texto_rev"]
    a = c.patch(u, json={"roteiro": "Do celular.", "texto_rev": rev}).json()
    assert a["texto_rev"] == rev + 1
    r = c.patch(u, json={"roteiro": "Do computador.", "texto_rev": rev})                            # partiu da versao de antes
    assert r.status_code == 409 and (r.json()["roteiro"], r.json()["texto_rev"]) == ("Do celular.", rev + 1) and c.get(u).json()["roteiro"] == "Do celular."
    assert c.patch(u, json={"roteiro": "Do celular.", "texto_rev": rev}).status_code == 200          # a resposta se perdeu e o pedido veio de novo
    assert c.patch(u, json={"voz": {"narrador": {"voz": "local:bento"}}}).json()["texto_rev"] == rev + 1        # outros ajustes nao contam
    assert c.patch(u, json={"roteiro": "Do computador.", "texto_rev": rev + 1}).json()["roteiro"] == "Do computador."


def test_historia_horizontal(c):
    from crecrole.ferramentas import examinar
    h = c.post("/api/historias", json={"titulo": "Longa", "tela": "horizontal"}).json()
    assert (h["tela"], h["minimo"], h["legenda"]["posicao"]) == ("horizontal", 481, "baixo")
    h = c.patch(f"/api/historias/{h['id']}", json={"roteiro": "A vila dormia. [som: grilos]\nO sino bateu. [tremor] [som: sino]"}).json()
    enviar(c, h, 0, "1.png", png(tam=(1600, 900)))
    enviar(c, h, 1, "2.mp4", video(1.0))
    for tipo, lados in (("previa", (768, 432)), ("final", (1920, 1080))):
        c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": tipo})
        t = esperar(c, h, tipo)
        assert t["estado"] == "pronto", t
        i = examinar(Path(os.environ["CRECROLE_DADOS"]) / "historias" / h["id"] / "saida" / f"{tipo}.mp4")
        assert (i["w"], i["h"]) == lados and i["audio"]
    assert c.get("/api/historias").json()[0]["tela"] == "horizontal"
    v = c.patch(f"/api/historias/{h['id']}", json={"tela": "vertical"}).json()
    assert (v["tela"], v["minimo"], v["legenda"]["posicao"], v["saidas"]["final"]["atual"]) == ("vertical", 61, "meio", False) and v["cenas"][0]["imagens"]
    assert c.patch(f"/api/historias/{h['id']}", json={"tela": "redonda"}).status_code == 400
    assert c.post("/api/historias", json={"titulo": "Curta"}).json()["tela"] == "vertical"


# ------------------------------------------------------------------ sons e musicas

def test_conferencia_mede_com_a_voz(c):
    h = nova(c, "O teto já caía por cima da cozinha. [som: suspense]\nEla voltou, mas o gato tinha sumido. [pose]")
    antes = h["conferencia"]
    assert not antes["medida"] and antes["sem_imagem"] == 2 and {"duracao", "pose"} <= {i["id"] for i in antes["itens"] if i["nivel"] == "arrume"}
    assert c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "medida"}).status_code == 200
    assert esperar(c, h, "medida")["estado"] == "pronto"
    d = c.get(f"/api/historias/{h['id']}").json()
    assert d["conferencia"]["medida"] and d["medida"] and d["saidas"] == {"previa": None, "final": None}       # so a voz, nenhum video
    assert c.patch(f"/api/historias/{h['id']}", json={"roteiro": d["roteiro"] + " Rápido."}).json()["conferencia"]["medida"] is False


def test_sons_e_musicas(c):
    r = c.post("/api/sons?nome=Trovão Forte", files={"arquivo": ("x.wav", wav())}).json()
    assert r[0] == {"nome": "trovão forte", "basico": False, "tira": True, "grupo": "Enviados", "toca": "", "seg": None, "tambem": []}      # os enviados vem primeiro
    assert {"nome": "coração", "basico": True, "tira": False, "grupo": "Narrativa", "toca": "Três batidas de coração", "seg": 2.7, "tambem": []} in r
    assert next(x for x in r if x["nome"] == "uivo")["tambem"] == ["lobo"]
    assert c.get("/api/sons/trovão forte/ouvir").status_code == 200
    h = nova(c, "Um dois. [som: trovao forte] [som: coração] [som: lobo] [som: nada] [som: corujas]")
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"})
    esperar(c, h, "previa")
    assert c.get(f"/api/historias/{h['id']}").json()["saidas"]["previa"]["avisos"] == [
        "Cena 1: não existe um som chamado “nada”.", "Cena 1: não existe um som chamado “corujas”. Quis dizer “coruja”?"]
    assert "trovão forte" not in [s["nome"] for s in c.request("DELETE", "/api/sons/trovão forte").json()]
    assert c.request("DELETE", "/api/sons/flecha").status_code == 400
    m = c.post("/api/musicas", files={"arquivo": ("Baião.wav", wav(3))}).json()
    assert m["musicas"][0]["nome"] == "Baião" and m["musicas"][0]["dur"] == 3.0
    assert c.patch(f"/api/historias/{h['id']}", json={"musica": {"arq": m["nova"], "volume": .3}}).json()["musica"] == {"arq": m["nova"], "volume": .3}
    assert c.patch(f"/api/historias/{h['id']}", json={"musica": {"arq": "../x"}}).status_code == 400
    assert c.request("DELETE", f"/api/musicas/{m['nova']}").json() == []


# ------------------------------------------------------------------ gerar

def test_video_completo(c):
    from crecrole.ferramentas import examinar
    h = nova(c, "A primeira flecha rasgou a lona. [tremor] [som: flecha]\nGuarda: Abra o portão! [pausa: 0,5]\n+ Ela sumiu.\nEles [pose] fugiram dali.\nFim da história.", "Vídeo: teste/1")
    h = c.patch(f"/api/historias/{h['id']}", json={"voz": {"modo": "personagens", "narrador": {"voz": "edge:pt-BR-AntonioNeural"},
                "personagens": {"Guarda": {"voz": "local:santa", "tom": -2}}}}).json()
    assert len(h["cenas"]) == 4 and not h["medida"]
    r = c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "final"})
    assert r.status_code == 400 and "1 (sem imagem), 2 (sem imagem)" in r.json()["erro"]
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"})                 # previa funciona sem nenhuma imagem
    t = esperar(c, h, "previa")
    assert t["estado"] == "pronto", t
    h = c.get(f"/api/historias/{h['id']}").json()
    assert h["medida"] and h["saidas"]["previa"]["atual"] and h["saidas"]["previa"]["sem_imagem"] == 4
    h = enviar(c, h, 0, "a.png", png())
    h = enviar(c, h, 1, "b.mp4", video(1.0))
    h = enviar(c, h, 2, "f.png", png((120, 180, 230)), "fundo")
    h = enviar(c, h, 2, "p1.png", png(alfa=True), "personagem")
    h = enviar(c, h, 2, "p2.png", png(alfa=True), "personagem")
    h = enviar(c, h, 3, "1.png", png((10, 10, 10)))
    assert not h["saidas"]["previa"]["atual"]
    assert esperar(c, h, "recorte")["estado"] == "pronto"
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "final"})
    t = esperar(c, h, "final")
    assert t["estado"] == "pronto", t
    h = c.get(f"/api/historias/{h['id']}").json()
    s = h["saidas"]["final"]
    assert s["atual"] and s["avisos"] == [] and abs(h["dur"] - s["dur"]) < 0.3
    r = c.get(f"/api/historias/{h['id']}/final.mp4?baixar=1")
    assert "V%C3%ADdeo%20teste1.mp4" in r.headers["content-disposition"]
    p = Path(os.environ["CRECROLE_DADOS"]) / "baixado.mp4"
    p.write_bytes(r.content)
    i = examinar(p)
    assert (i["w"], i["h"], i["fps"], i["audio"]) == (1080, 1920, 30, True) and abs(i["dur"] - s["dur"]) < 0.15
    assert c.get(f"/api/historias/{h['id']}/final.mp4", headers={"Range": "bytes=0-99"}).status_code == 206
    a = time.time()
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "final"})
    esperar(c, h, "final")
    assert time.time() - a < 9                                                        # nada mudou: so junta de novo


def test_gravacao_propria(c):
    h = nova(c, "Todo mundo sabe disso.\nSegunda frase aqui.")
    h = c.patch(f"/api/historias/{h['id']}", json={"voz": {"modo": "gravacao", "narrador": {"voz": "local:dora"}, "personagens": {}}}).json()
    fala = c.post("/api/vozes/amostra", json={"voz": "local:alex", "texto": "Todo mundo sabe disso."}).json()["url"]
    h = enviar(c, h, 0, "minha voz.mp3", c.get("/" + fala).content, "gravacao")
    assert h["cenas"][0]["gravacao"]["nome"] == "minha voz.mp3"
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"})
    assert esperar(c, h, "previa")["estado"] == "pronto"
    av = c.get(f"/api/historias/{h['id']}").json()["saidas"]["previa"]["avisos"]
    assert av == ["Sem gravação sua, usei a voz do narrador na cena 2."]
    h = enviar(c, h, 1, "errada.mp3", c.get("/" + fala).content, "gravacao")
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"})
    esperar(c, h, "previa")
    av = c.get(f"/api/historias/{h['id']}").json()["saidas"]["previa"]["avisos"]
    assert av == ["Cena 2: a gravação parece dizer outra coisa. Confira se é o áudio certo."]


def test_edge_fora_do_ar_mostra_o_motivo(c, edge):
    h = nova(c, "Uma frase que ainda não foi falada.")
    h = c.patch(f"/api/historias/{h['id']}", json={"voz": {"modo": "narrador", "narrador": {"voz": "edge:pt-BR-FranciscaNeural"}}}).json()
    edge.modo = "bloqueado"
    try:
        c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"})
        t = esperar(c, h, "previa")
    finally:
        edge.modo = "normal"
    assert t["estado"] == "erro" and "Dora ou Alex" in t["erro"]


def test_cancelar_e_apagar(c):
    h = nova(c, "\n".join(f"Esta é a frase de número {n}, bem comprida para demorar." for n in range(14)))
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"})
    t = c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"}).json()["trabalhos"]
    assert len(t) == 1                                                                # pedir duas vezes nao duplica
    time.sleep(1.5)
    c.request("DELETE", f"/api/trabalhos/{t[0]['id']}")
    assert esperar(c, h, "previa", 5)["estado"] == "cancelado"
    c.post(f"/api/historias/{h['id']}/gerar", json={"tipo": "previa"})
    time.sleep(1)
    assert c.request("DELETE", f"/api/historias/{h['id']}").status_code == 200
    assert c.get(f"/api/historias/{h['id']}").status_code == 404
    time.sleep(1)
    assert not (Path(os.environ["CRECROLE_DADOS"]) / "historias" / h["id"]).exists()


def test_historia_nova_herda_as_vozes(c):
    h = nova(c, "Oi.")
    c.patch(f"/api/historias/{h['id']}", json={"voz": {"modo": "personagens", "personagens": {"Crecrole": {"voz": "local:alex", "vel": 5}}}, "legenda": {"cor": "verde"}})
    n = nova(c)
    assert "dono" not in n and n["voz"]["personagens"]["Crecrole"]["vel"] == 5 and n["legenda"]["cor"] == "verde" and n["cor"] != h["cor"]
    assert json.dumps(n["cenas"]) == "[]" and n["musica"]["arq"] is None

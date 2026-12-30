"""Copia de seguranca: a do dia, a baixada, e a volta das duas sem estragar o que existe nem postar de novo."""
import io
import json
import os
import shutil
import time
import zipfile
from pathlib import Path

import pytest
from conftest import entrar_como_igor
from test_servidor import RAIZ, enviar, nova, png, video, wav

from crecrole import banco, contas, copia
from crecrole.ferramentas import gravar_json, ler_json

DADOS = Path(os.environ["CRECROLE_DADOS"])


@pytest.fixture(scope="module")
def c(edge):
    os.environ["EDGE_FALSO"] = f"127.0.0.1:{edge.porta}"
    os.environ["PYTHONPATH"] = f"{RAIZ}:{RAIZ}/tests/falso"
    from fastapi.testclient import TestClient

    from crecrole.servidor import app
    with TestClient(app, base_url="http://100.80.17.50", headers={"X-Crecrole": "1"}) as cliente:
        entrar_como_igor(cliente)
        yield cliente


@pytest.fixture(autouse=True)
def limpo():
    shutil.rmtree(copia.COPIAS, ignore_errors=True)
    antes, musicas = {p.name for p in banco.HISTORIAS.iterdir()}, ler_json(DADOS / "musicas" / "lista.json", {})
    yield
    shutil.rmtree(copia.COPIAS, ignore_errors=True)
    gravar_json(DADOS / "musicas" / "lista.json", musicas)
    for p in banco.HISTORIAS.iterdir():
        if p.name not in antes:
            shutil.rmtree(p)


def cheia(c, titulo="A mala"):
    """Historia com um pouco de tudo, inclusive um video final."""
    h = nova(c, "A mala caiu. [som: porta]\nLobo: Saia daqui!\nEla [pose] correu.\nFim.", titulo)
    h = c.patch(f"/api/historias/{h['id']}", json={"voz": {"modo": "personagens", "personagens": {"Lobo": {"voz": "local:severino", "vel": 5, "tom": -2, "eq": {"efeito": "monstro"}}}},
                                                   "legenda": {"cor": "verde"}}).json()
    enviar(c, h, 0, "1.png", png())
    enviar(c, h, 1, "2.mp4", video(1.0))
    enviar(c, h, 2, "3-1.png", png((9, 9, 200)))
    enviar(c, h, 2, "3-2.png", png((9, 200, 9)))
    enviar(c, h, 3, "voz.wav", wav(), "gravacao")
    r = c.post("/api/musicas", files={"arquivo": ("zabumba.wav", wav(2.0))}).json()
    h = c.patch(f"/api/historias/{h['id']}", json={"musica": {"arq": r["nova"], "volume": 0.3}}).json()
    s = banco.pasta(h["id"]) / "saida"
    s.mkdir(exist_ok=True)
    (s / "final.mp4").write_bytes(video(2.0))
    gravar_json(s / "final.json", {"rev": h["rev"], "feito": 5, "dur": 2.0, "mb": 1, "inicios": [0, .5, 1, 1.5], "avisos": [], "sem_imagem": 0})
    gravar_json(banco.pasta(h["id"]) / "envios.json", [{"id": "0123456789", "quando": 1, "criado": 1, "hashtags": ["#x"], "texto": "", "ia": True, "redes": {"tiktok": {"estado": "postado"}}}])
    return c.get(f"/api/historias/{h['id']}").json()


def igual(a, b):
    """Tudo que a pessoa fez voltou, com outro numero de historia."""
    assert a["id"] != b["id"] and (a["roteiro"], a["voz"], a["legenda"], a["tela"]) == (b["roteiro"], b["voz"], b["legenda"], b["tela"])
    limpa = lambda x: [(y["texto"], y["tipo"], [i["arq"] for i in y["imagens"]], y["clipe"], y["gravacao"], y["ajustes"]) for y in x["cenas"]]
    assert limpa(a) == limpa(b) and b["musica"]["volume"] == 0.3 and b["musica"]["arq"]
    assert a["saidas"]["final"]["atual"] and b["saidas"]["final"]["atual"] and a["saidas"]["final"]["inicios"] == b["saidas"]["final"]["inicios"]
    M = banco.pasta(b["id"]) / "midia"
    assert all((M / i["arq"]).stat().st_size and (M / (i["arq"] + ".mini.webp")).exists() for y in b["cenas"] for i in y["imagens"])
    assert not (banco.pasta(b["id"]) / "envios.json").exists()           # nada que estava na fila de postagem volta


def test_copia_do_dia_e_volta(c):
    h = cheia(c)
    antes = (banco.pasta(h["id"]) / "midia" / h["cenas"][0]["imagens"][0]["arq"]).stat()
    assert copia.do_dia() and not copia.do_dia()                          # uma por dia
    hoje = copia.COPIAS / time.strftime("%Y-%m-%d")
    assert (hoje / "historias" / h["id"] / "midia" / h["cenas"][0]["imagens"][0]["arq"]).stat().st_ino == antes.st_ino        # atalho: nao gasta disco
    assert not list(hoje.rglob("envios.json")) and not list(hoje.rglob("redes.json")) and not list(hoje.rglob("sessoes.json")) and oct(copia.COPIAS.stat().st_mode)[-3:] == "700"
    assert c.get("/api/copia").json()["guardadas"] == []                  # a guardada e a que esta na lista: nada a recuperar

    c.patch(f"/api/historias/{h['id']}", json={"roteiro": "Estraguei tudo."})
    g = c.get("/api/copia").json()["guardadas"]
    assert [(x["titulo"], x["cenas"], x["existe"]) for x in g] == [("A mala", 4, True)]
    r = c.post("/api/copia/recuperar", json={"dia": g[0]["dia"], "id": g[0]["id"]}).json()
    assert r["titulo"].startswith("A mala (cópia de ")
    igual(h, c.get(f"/api/historias/{r['id']}").json())
    assert c.get(f"/api/historias/{h['id']}").json()["roteiro"] == "Estraguei tudo."


def test_apagar_deixa_na_copia(c):
    h = cheia(c, "Sem querer")
    copia.do_dia()
    c.patch(f"/api/historias/{h['id']}", json={"roteiro": h["roteiro"] + "\nMais uma linha."})        # mudou depois da copia do dia
    assert c.delete(f"/api/historias/{h['id']}").json() == {"ok": True, "volta": True}
    g = [x for x in c.get("/api/copia").json()["guardadas"] if x["id"] == h["id"]]
    assert [(x["cenas"], x["existe"]) for x in g] == [(5, False)]                                      # e a versao mais nova que ficou
    r = c.post("/api/copia/recuperar", json={"dia": g[0]["dia"], "id": h["id"]}).json()
    assert c.get(f"/api/historias/{r['id']}").json()["roteiro"].endswith("Mais uma linha.")


def test_disco_quase_cheio_apaga_de_verdade(c, monkeypatch):
    h = nova(c, "Uma linha.", "Pesada")
    copia.do_dia()
    monkeypatch.setattr("crecrole.servidor.APERTO", 1e18)
    assert c.delete(f"/api/historias/{h['id']}").json()["volta"] is False
    assert not list(copia.COPIAS.glob(f"*/historias/{h['id']}"))


def test_guarda_sete_dias(c):
    nova(c, "Uma linha.")
    for n in range(1, 12):
        (copia.COPIAS / f"2026-01-{n:02d}").mkdir(parents=True)
    (copia.COPIAS / ".tmp-caiu").mkdir()
    copia.do_dia()
    assert len(copia._dias()) == 8 and not (copia.COPIAS / ".tmp-caiu").exists()
    copia.do_dia()
    assert len(copia._dias()) == 7 and copia._dias()[-1] == "2026-01-06"
    copia.do_dia(aperto=1e18)
    assert len(copia._dias()) == 2


def test_baixar_e_abrir(c):
    h = cheia(c, "Baú / da: avó")
    r = c.get("/api/copia.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip" and "attachment" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None
    meus = [n for n in z.namelist() if n.startswith("Baú  da avó/")]
    assert {"Baú  da avó/roteiro.txt", "Baú  da avó/historia.json", "Baú  da avó/video final.mp4", f"Baú  da avó/musica/{h['musica']['arq']}"} <= set(meus)
    assert z.read("Baú  da avó/roteiro.txt").decode() == h["roteiro"] and not [n for n in z.namelist() if "envios" in n or "redes" in n or "usuarios" in n]
    assert c.get("/api/copia").json()["baixada"] >= time.time() - 60

    so = io.BytesIO()                                                       # so a historia deste teste
    with zipfile.ZipFile(so, "w") as novo:
        for n in meus:
            novo.writestr(n, z.read(n))
    (DADOS / "musicas" / h["musica"]["arq"]).unlink()                        # a musica tambem vem do arquivo
    r = c.post("/api/copia/abrir", files={"arquivo": ("copia.zip", so.getvalue())})
    assert r.status_code == 200 and r.json() == {"feitas": ["Baú / da: avó (cópia)"], "falhas": []}, r.text
    nova_h = next(x for x in c.get("/api/historias").json() if x["titulo"] == "Baú / da: avó (cópia)")
    igual(h, c.get(f"/api/historias/{nova_h['id']}").json())
    assert any(m["nome"] == "Música da cópia" for m in c.get("/api/musicas").json())


def zipar(d, **arquivos):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("X/historia.json", d if isinstance(d, str) else json.dumps(d))
        for k, v in arquivos.items():
            z.writestr(k.replace("__", "/"), v)
    return b.getvalue()


def test_arquivo_estranho_nao_entra(c):
    manda = lambda b: c.post("/api/copia/abrir", files={"arquivo": ("x.zip", b)})
    antes = len(c.get("/api/historias").json())
    assert manda(b"isto nao e um zip").status_code == 400
    vazio = io.BytesIO()
    zipfile.ZipFile(vazio, "w").close()
    assert manda(vazio.getvalue()).status_code == 400
    base = banco.ler(nova(c, "Uma linha.", "Modelo")["id"])
    cena = lambda **m: {**base, "cenas": [{**base["cenas"][0], **m}]}
    foto = lambda arq: {"arq": arq, "nome": "x.png"}
    ruins = ["{nao e json", "[]", {}, {**base, "voz": {"narrador": {"voz": "../../etc"}}}, cena(tipo="outro"), cena(imagens=[foto("../../../contas/usuarios.json")]),
             cena(ajustes={"tam": "x"}), {**base, "cenas": "oi"}]
    for r in ruins:
        j = manda(zipar(r)).json()
        assert j["feitas"] == [] and len(j["falhas"]) == 1, (r, j)
    r = manda(zipar(cena(imagens=[foto("0123456789.png")]), **{"X__midia__0123456789.png": b"<html>"})).json()
    assert r["feitas"] == [] and "não abre" in r["falhas"][0]
    assert len(c.get("/api/historias").json()) == antes + 1 and not [p for p in (DADOS / "historias").iterdir() if not (p / "historia.json").exists()]        # nada pela metade
    r = manda(zipar(cena(imagens=[foto("0123456789.png")]))).json()           # faltou a imagem: a historia volta, a cena fica vazia
    assert r["feitas"] == ["Modelo (cópia)"]


def test_cada_um_so_mexe_no_que_e_seu(c):
    h = nova(c, "Segredo.", "Do Igor")
    copia.do_dia()
    c.delete(f"/api/historias/{h['id']}")
    outro, _ = contas.criar("Vizinha copia")
    assert copia.guardadas(outro["id"]) == [] and copia.situacao(outro["id"])["historias"] == 0
    with pytest.raises(Exception, match="não existe"):
        copia.recuperar(time.strftime("%Y-%m-%d"), h["id"], outro["id"])
    with pytest.raises(Exception, match="não existe"):
        copia.recuperar("../..", h["id"], outro["id"])
    dela = banco.nova("Dela", outro["id"])
    copia.antes_de_apagar(dela["id"])
    c.delete(f"/api/pessoas/{outro['id']}")
    assert not list(copia.COPIAS.glob(f"*/historias/{dela['id']}")) and list(copia.COPIAS.glob(f"*/historias/{h['id']}"))

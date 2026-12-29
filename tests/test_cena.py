import itertools

import cv2
import numpy as np
import pytest

from crecrole import cena, movimento as mv
from crecrole.config import TELAS, formato
from crecrole.ferramentas import Erro, ffmpeg, rodar
from crecrole.legenda import Legenda, agrupar


@pytest.mark.parametrize("tam", [(1080, 1920), (1920, 1080), (1024, 1024), (700, 2400), (300, 500)])
@pytest.mark.parametrize("tremores", [[], [(0, 1.0, False)], [(0, 1.8, False), (.5, 1.8, True)]])
@pytest.mark.parametrize("W, H", [(1080, 1920), (1920, 1080)])
def test_nunca_aparece_a_borda_da_imagem(tam, tremores, W, H):
    folga = mv.folga_tremor(tremores, W, H)
    for foco, cam in itertools.product([(0, 0), (.5, .5), (1, 1), (.3, .9)], ("aproxima", "afasta", "direita", "esquerda", "parada")):
        p = cena.Plano(np.zeros((tam[1], tam[0], 3), np.uint8), W, H, foco, folga)
        ih, iw = p.img.shape[:2]
        for k in range(0, 61, 3):
            zoom, fx = mv.camera(cam, k / 60, p.larga)
            M = p.matriz(zoom, None if fx is None else min(1, max(0, fx + foco[0] - .5)), mv.tremor(k / 30, tremores, min(W, H), 1))
            cantos = cv2.invertAffineTransform(M) @ np.array([[0, W, W, 0], [0, 0, H, H], [1, 1, 1, 1]])
            assert cantos[0].min() > -1.5 and cantos[0].max() < iw + 1.5 and cantos[1].min() > -1.5 and cantos[1].max() < ih + 1.5, (foco, cam, k)


def test_camera_anda_para_o_lado_certo():
    (_, a), (_, b) = mv.camera("direita", 0, 2), mv.camera("direita", 1, 2)
    assert b > a and mv.camera("esquerda", 0, 2)[1] > mv.camera("esquerda", 1, 2)[1]
    assert mv.escolher_camera("auto", 0, 1) != mv.escolher_camera("auto", 1, 1) and mv.escolher_camera("cai", 0, 1) == "aproxima"


@pytest.mark.parametrize("mov", mv.MOVIMENTOS)
def test_movimentos_sem_salto(mov):
    for dur in (.6, 2, 6):
        ps = [mv.personagem(mov, k / 60, dur) for k in range(int(dur * 60))]
        for campo, maximo in (("dx", .09), ("dy", .05), ("giro", 13), ("ex", .1), ("ey", .1)):
            v = np.array([p[campo] for p in ps])
            assert np.isfinite(v).all() and np.abs(np.diff(v)).max() < maximo * (2.5 if dur < 1 else 1), (mov, dur, campo)
        assert all(0 <= p["chao"] <= 1 and p["ex"] > .5 and p["ey"] > .5 for p in ps)


def test_corre_atravessa_e_entra_chega():
    assert mv.personagem("corre_direita", 0, 3)["dx"] < -.9 and mv.personagem("corre_direita", 3, 3)["dx"] > .9
    assert mv.personagem("entra_esquerda", 0, 3)["dx"] < -1 and abs(mv.personagem("entra_esquerda", 2, 3)["dx"]) < .001
    assert mv.personagem("cai", 3, 3)["giro"] > 80 and abs(mv.personagem("foge_direita", 0, 3)["dx"]) < .01


def test_poses():
    assert mv.quando_trocar(3, 3) == [1, 2] and mv.quando_trocar(3, 3, [2.5, .4]) == [.4, 2.5] and mv.quando_trocar(3, 3, [1.2]) == [1, 2]
    assert [mv.pose_em(t, 3, [1, 2])[0] for t in (0, .99, 1, 2.5)] == [0, 0, 1, 2]
    assert [mv.pose_em(t, 2, [], 4)[0] for t in (0, .26, .51)] == [0, 1, 0]


def quadros(p, w, h):
    from crecrole.ferramentas import subprocess
    b = subprocess.run([ffmpeg(), "-loglevel", "error", "-i", str(p), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    return np.frombuffer(b, np.uint8).reshape(-1, h, w, 3)


@pytest.fixture(params=TELAS)
def base(tmp_path, request):
    F = formato("previa", request.param)
    img = np.full((1000, 1000, 3), (60, 120, 200), np.uint8)
    cv2.imwrite(str(tmp_path / "a.png"), img)
    cv2.imwrite(str(tmp_path / "b.png"), np.full((1600, 900, 3), (40, 200, 40), np.uint8))
    bon = np.zeros((600, 300, 4), np.uint8)
    bon[:, 50:250] = (200, 30, 160, 255)
    cv2.imwrite(str(tmp_path / "p.png"), bon)
    return {**F, "saida": str(tmp_path / "s.mp4"), "quadros": 30, "indice": 0, "numero": 3, "tremores": [], "trocas": []}, tmp_path


def test_quantidade_exata_de_quadros_e_cor_fiel(base):
    e, d = base
    for tipo, extra in (("imagem", {"imagens": [str(d / "a.png")]}), ("vazia", {})):
        cena.montar({**e, "tipo": tipo, **extra})
        q = quadros(e["saida"], e["w"], e["h"])
        assert len(q) == 30
        if tipo == "imagem":
            assert np.abs(q[15].reshape(-1, 3).mean(0) - (60, 120, 200)).max() < 4            # sem mudar a cor no caminho


def test_poses_trocam_na_hora(base):
    e, d = base
    cena.montar({**e, "tipo": "imagem", "imagens": [str(d / "a.png"), str(d / "b.png")], "trocas": [1.4]})
    verde = [bool(q[100, 100, 1] > 160) for q in quadros(e["saida"], e["w"], e["h"])]
    assert verde.index(True) == 21 and all(verde[21:])                                  # 1,4 s a 15 quadros por segundo


def test_legenda_acende_no_tempo(base):
    e, d = base
    g = [{"palavras": [["um", .5], ["dois", 1.0]], "ini": .5, "fim": 1.5}]
    cena.montar({**e, "tipo": "imagem", "camera": "parada", "imagens": [str(d / "a.png")], "grupos": g, "estilo": {"cor": "verde"}})
    q = quadros(e["saida"], e["w"], e["h"]).astype(int)
    branco = [(x.min(2) > 215).sum() for x in q]
    verde = [((x[..., 1] > 190) & (x[..., 2] < 140) & (x[..., 0] < 190)).sum() for x in q]
    assert max(branco[:7]) == 0 and branco[9] > 100 and verde[9] > 50 and max(branco[23:]) == 0
    meio = e["w"] // 2
    lado = lambda x: ((x[..., 1] > 190) & (x[..., 2] < 140) & (x[..., 0] < 190)).nonzero()[1].mean()       # noqa: E731
    assert lado(q[10]) < meio < lado(q[17])                                             # primeiro "um", depois "dois"


def test_legenda_na_tela_horizontal(tmp_path):
    """Maior quantidade de texto por vez, letra proporcional a altura, e tudo dentro da tela, embaixo."""
    ps = [(w, k * .3, k * .3 + .25, 0) for k, w in enumerate("Três manhãs depois, guardaram a mala dela com muita roupa dobrada, e esqueceram extraordinariamente tudo.".split())]
    em_pe, deitada = agrupar(ps), agrupar(ps, "horizontal")
    assert len(deitada) < len(em_pe) and max(len(" ".join(t for t, _ in g["palavras"])) for g in deitada) <= 44
    assert [t for g in deitada for t, _ in g["palavras"]] == [p[0] for p in ps]
    for lugar, de, ate in (("baixo", .74, .97), ("meio", .38, .62)):
        leg = Legenda(deitada, 1920, 1080, posicao=lugar)
        for g in deitada:
            q = np.zeros((1080, 1920, 3), np.uint8)
            leg.colar(q, g["ini"] + .05)
            ys, xs = (q.max(2) > 200).nonzero()
            assert de < ys.min() / 1080 and ys.max() / 1080 < ate and xs.min() > 100 and xs.max() < 1820, (lugar, g)
            assert abs((xs.min() + xs.max()) / 2 - 960) < 30


def test_personagem_no_lugar(base):
    e, d = base
    p = {"mov": "treme", "tam": .4, "x": .3, "y": .8, "espelhar": False, "sombra": False}
    cena.montar({**e, "tipo": "camadas", "camera": "parada", "fundo": str(d / "a.png"), "imagens": [str(d / "p.png")], "personagem": p})
    q = quadros(e["saida"], e["w"], e["h"])[5].astype(int)
    ys, xs = ((q[..., 0] > 160) & (q[..., 1] < 80)).nonzero()
    assert abs(xs.mean() / e["w"] - .3) < .02 and abs(ys.max() / e["h"] - .8) < .02 and abs((ys.max() - ys.min()) / e["h"] - .4) < .02


@pytest.mark.parametrize("dur_clipe,parado", [(3.0, False), (1.5, False), (0.7, True)])
def test_clipe_curto_estica_e_congela(base, dur_clipe, parado):
    e, d = base
    rodar(["-f", "lavfi", "-i", f"color=black:size=640x360:rate=30:duration={dur_clipe},geq=lum='16+200*T/{dur_clipe}':cb=128:cr=128", "-pix_fmt", "yuv420p", d / "c.mp4"])
    cena.montar({**e, "tipo": "clipe", "clipe": str(d / "c.mp4")})
    q = quadros(e["saida"], e["w"], e["h"]).astype(float).mean((1, 2, 3))
    assert len(q) == 30 and (np.diff(q) > -1.5).all()
    assert (abs(q[-1] - q[-8]) < 1) == parado and q[15] > q[2] + 10


def test_arquivo_estragado_tem_erro_claro(base):
    e, d = base
    (d / "x.mp4").write_bytes(b"nada")
    with pytest.raises(Erro, match="não tem imagem de vídeo"):
        cena.montar({**e, "tipo": "clipe", "clipe": str(d / "x.mp4")})
    with pytest.raises(Erro, match="não consegui abrir uma das imagens"):
        cena.montar({**e, "tipo": "imagem", "imagens": [str(d / "nao.png")]})
    assert not list(d.glob(".tmp-*"))

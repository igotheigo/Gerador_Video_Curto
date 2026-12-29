"""Conferencia dentro do container, usada pelo instalador: python -m crecrole.teste

Imprime VIDEO_, LOCAL_, RECORTE_ e EDGE_, cada um com OK ou FALHOU e o motivo. Baixa os modelos se faltarem.
"""
import tempfile
import unicodedata
from pathlib import Path

import numpy as np

from . import modelos, recorte, voz
from .cena import montar
from .config import TELAS, criar_pastas, formato
from .ferramentas import examinar

FRASE = "A primeira flecha rasgou a lona.".split()


def ascii(e):
    """Sem acentos: o texto aparece no terminal da VM."""
    return unicodedata.normalize("NFD", str(e)).encode("ascii", "ignore").decode()[:300]


def video(d):
    feitos = []
    for tela in TELAS:
        s, f = Path(d) / f"{tela}.mp4", formato("final", tela)
        montar({**f, "saida": str(s), "quadros": 15, "indice": 0, "numero": 1, "tipo": "vazia",
                "grupos": [{"palavras": [["ação", 0.0]], "ini": 0, "fim": 1}]})
        i = examinar(s)
        assert (i["w"], i["h"]) == (f["w"], f["h"]), i
        feitos.append(f"{i['w']}x{i['h']}")
    return " e ".join(feitos)


def fala(*quais):
    def f(d):
        pedidos = [voz.pedido_tts(qual, 0, 0, FRASE, eq) for qual, eq in quais]
        voz.gerar(d, pedidos)
        prontas = [voz.pronta(d, p) for p in pedidos]
        for r in prontas:
            assert len(r["palavras"]) == len(FRASE) and r["nota"] > voz.NOTA_MINIMA, r
        return f"{sum(r['dur'] for r in prontas):.1f} s de fala"
    return f


def recortar(_):
    modelos.pasta("recorte")
    yy, xx = np.mgrid[:480, :360]
    img = np.full((480, 360, 3), 235, np.uint8)
    dentro = ((xx - 180) / 70) ** 2 + ((yy - 240) / 160) ** 2 < 1
    img[dentro] = (40, 50, 120)
    m = recorte.mascara(img)
    assert m[dentro].mean() > 0.6 and m[~dentro].mean() < 0.2, "o recorte saiu errado"
    return "personagem separado do fundo"


def principal():
    criar_pastas()
    with tempfile.TemporaryDirectory() as d:
        for nome, f in (("VIDEO", video), ("LOCAL", fala(("local:alex", None), ("local:severino", {"efeito": "monstro"}))), ("RECORTE", recortar), ("EDGE", fala(("edge:pt-BR-AntonioNeural", None)))):
            try:
                print(f"{nome}_OK {ascii(f(d))}", flush=True)
            except Exception as e:                   # noqa: BLE001
                print(f"{nome}_FALHOU {ascii(e) or type(e).__name__}", flush=True)


if __name__ == "__main__":
    principal()

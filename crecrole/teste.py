"""Conferencia rapida dentro do container, usada pelo instalador: python -m crecrole.teste

Imprime VIDEO_OK / VIDEO_FALHOU e VOZ_OK / VOZ_FALHOU. A voz fala com o servico de verdade da Microsoft.
"""
import tempfile
import unicodedata
from pathlib import Path

from . import banco, voz
from .cena import montar
from .config import FORMATOS, criar_pastas
from .ferramentas import examinar


def ascii(e):
    """Sem acentos: o texto aparece no terminal da VM."""
    return unicodedata.normalize("NFD", str(e)).encode("ascii", "ignore").decode()[:300]


def principal():
    criar_pastas()
    with tempfile.TemporaryDirectory() as d:
        try:
            s = Path(d) / "v.mp4"
            montar({**FORMATOS["final"], "saida": str(s), "quadros": 15, "indice": 0, "numero": 1, "tipo": "vazia",
                    "grupos": [{"palavras": [["ação", 0.0]], "ini": 0, "fim": 1}]})
            i = examinar(s)
            print("VIDEO_OK" if (i["w"], i["h"]) == (1080, 1920) else f"VIDEO_FALHOU {i}")
        except Exception as e:                       # noqa: BLE001
            print("VIDEO_FALHOU", ascii(e))
        try:
            p = voz.pedido_tts(banco.VOZ_PADRAO["narrador"]["voz"], 0, 0, "A primeira flecha cortou a corda.".split())
            voz.gerar(d, [p])
            r = voz.pronta(d, p)
            print(f"VOZ_OK {r['dur']} s, {len(r['palavras'])} palavras com tempo")
        except Exception as e:                       # noqa: BLE001
            print("VOZ_FALHOU", ascii(e))


if __name__ == "__main__":
    principal()

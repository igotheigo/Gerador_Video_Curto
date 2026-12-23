import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "instalacao"))
import gerar_bloco  # noqa: E402


def test_manifesto_em_dia():
    assert (RAIZ / "MANIFESTO").read_text() == gerar_bloco.manifesto(), "rode: python instalacao/gerar_bloco.py manifesto"


def test_regras_do_instalador():
    s = (RAIZ / "instalacao" / "instalar.sh").read_text()
    assert s.isascii() and "!" not in s and "\t" not in s and max(map(len, s.split("\n"))) <= 200
    for linha in s.replace("\\\n", " ").split("\n"):                       # docker nunca pode engolir o resto do bloco colado
        for m in re.finditer(r"(?<![\w/\"-])(docker (?!compose não|nao)|\$DC )", linha):
            resto = linha[m.start():]
            if linha.lstrip().startswith(("echo", "#", "nada", "for C", "elif command")) or "nada \"" in linha[:m.start()] or "DC=" in resto[:40]:
                continue
            assert "/dev/null" in resto, linha


def test_licencas_das_letras():
    assert {p.name for p in (RAIZ / "crecrole" / "fontes").glob("*OFL.txt")} == {"Montserrat-OFL.txt", "LondrinaSolid-OFL.txt", "Cabin-OFL.txt"}


def test_pagina_so_usa_arquivos_que_existem():
    st = RAIZ / "crecrole" / "static"
    for f in ("index.html", "estilo.css", "manifest.webmanifest", *[p.name for p in st.glob("*.js")]):
        t = (st / f).read_text()
        for alvo in re.findall(r"(?:\"s/|url\(|from '\./|\"src\": \")([\w.-]+\.(?:css|js|svg|png|woff2|webmanifest))", t):
            assert (st / alvo).exists(), (f, alvo)
    assert "http://" not in re.sub(r"http://www\.w3\.org\S*", "", (st / "index.html").read_text())       # nada de fora

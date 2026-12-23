import os
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "instalacao"))
import homer  # noqa: E402

U = "http://100.80.17.50:8790"
BASE = '''---
# Painel do Igor
title: "Serviços"
links:
  - name: "Portainer"
    url: "http://100.80.17.50:9000"
services:
  - name: "Mídia"          # filmes e música
    icon: "fas fa-play"
    items:
      - name: "Jellyfin"
        logo: "assets/tools/jellyfin.png"
        subtitle: "Filmes e séries"
        url: "http://100.80.17.50:8096"
        target: "_blank"
      # o de baixo é novo
      - name: "Navidrome"
        logo: "assets/tools/navidrome.png"
        url: "http://100.80.17.50:4533"
        target: "_blank"

  # ferramentas do servidor
  - name: "Servidor"
    items:
      - name: "Uptime Kuma"
        icon: "fas fa-heart"
        url: "http://100.80.17.50:3001"
'''


def test_poe_no_grupo_de_midia_sem_mexer_no_resto():
    novo, grupo = homer.mudar(BASE, "por", U)
    assert grupo == "Mídia"
    a, b = BASE.split("\n"), novo.split("\n")
    i = next(k for k in range(len(a)) if a[k] != b[k])
    assert a[:i] == b[:i] and a[i:] == b[i + 5:]                          # so entrou um bloco de 5 linhas
    assert b[i:i + 5] == ['      - name: "Crecrole"', f'        logo: "{U}/s/icone-192.png"', '        subtitle: "Gerador de vídeos curtos"',
                          f'        url: "{U}"', '        target: "_blank"']
    assert "\n\n  # ferramentas do servidor" in novo
    assert homer.mudar(novo, "por", U) == (None, "o cartao ja existe")
    assert homer.mudar(novo, "tirar", U)[0] == BASE                       # tirar devolve o arquivo identico


@pytest.mark.parametrize("muda", [
    lambda s: s.replace("\n", "\r\n"), lambda s: s.rstrip("\n"), lambda s: s + "\n\n# fim\n", lambda s: s.replace("Mídia", "Tudo"),
    lambda s: s.replace("logo:", "icon:"), lambda s: s.replace("      - ", "    - ").replace("        ", "      "),
    lambda s: s.split("  # ferramentas")[0], lambda s: s.replace('        target: "_blank"\n', "")])
def test_variacoes_do_arquivo(muda):
    s = muda(BASE)
    novo, _ = homer.mudar(s, "por", U)
    antes, depois = yaml.safe_load(s), yaml.safe_load(novo)
    itens = [x["name"] for g in depois["services"] for x in g["items"]]
    assert itens.count("Crecrole") == 1 and len(itens) == sum(len(g["items"]) for g in antes["services"]) + 1
    assert homer.mudar(novo, "tirar", U)[0] == s


@pytest.mark.parametrize("ruim", ["", "a: [", "services: 3", "services:\n  - name: x\n    items: [{name: a, url: b}]\n", "- 1\n- 2\n", "services: []\n"])
def test_recusa_o_que_nao_entende(ruim, tmp_path, capsys):
    p = tmp_path / "config.yml"
    p.write_text(ruim)
    assert homer.principal("por", str(p), U) == 1
    assert "HOMER_RECUSEI" in capsys.readouterr().out and p.read_text() == ruim


def test_grava_no_mesmo_arquivo_e_volta_atras_se_falhar(tmp_path, monkeypatch, capsys):
    p = tmp_path / "config.yml"
    p.write_text(BASE)
    os.chmod(p, 0o640)
    antes = os.stat(p)
    assert homer.principal("por", str(p), U) == 0 and "HOMER_OK Midia" in capsys.readouterr().out
    agora = os.stat(p)
    assert (antes.st_ino, antes.st_mode) == (agora.st_ino, agora.st_mode) and "Crecrole" in p.read_text()
    assert homer.principal("tirar", str(p), U) == 0 and p.read_text() == BASE

    def cheio(_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(homer.os, "fsync", cheio)
    assert homer.principal("por", str(p), U) == 1 and p.read_text() == BASE

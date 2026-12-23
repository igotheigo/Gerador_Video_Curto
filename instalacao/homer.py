"""Poe (ou tira) o cartao do Crecrole no config.yml do Homer, sem mexer em mais nada.

    python homer.py por <config.yml> <endereco>      python homer.py tirar <config.yml> <endereco>
Saida: HOMER_OK <grupo> | HOMER_NADA <motivo> | HOMER_RECUSEI <motivo> (nesse caso o arquivo nao foi tocado).
So grava se o resultado, lido como YAML, for identico ao original mais (ou menos) este unico cartao.
"""
import copy
import os
import re
import sys
import unicodedata

import yaml

MIDIA = re.compile(r"m[ií]dia|jellyfin|navidrome|kavita|romm|picocluster|audiobook|v[ií]deo|cria[cç]|m[uú]sica|livro|jogo|filme", re.I)


class Recuso(Exception):
    pass


def ascii(e):
    """Sem acentos: o texto aparece no terminal da VM."""
    return unicodedata.normalize("NFD", str(e)).encode("ascii", "ignore").decode()


def mapa(no, chave):
    for k, v in no.value:
        if k.value == chave:
            return v
    return None


def recuo(linha):
    return len(linha) - len(linha.lstrip(" "))


def grupos(texto, dados):
    """[(indice do grupo, nome, no da lista de itens)] dos grupos escritos em bloco."""
    raiz = yaml.compose(texto, Loader=yaml.SafeLoader)
    if not isinstance(raiz, yaml.MappingNode) or not isinstance(dados.get("services"), list):
        raise Recuso("nao achei a lista de servicos no config.yml")
    lista = mapa(raiz, "services")
    saida = []
    for i, g in enumerate(lista.value):
        itens = mapa(g, "items") if isinstance(g, yaml.MappingNode) else None
        if isinstance(itens, yaml.SequenceNode) and itens.value and not itens.flow_style and not itens.value[-1].flow_style \
                and isinstance(itens.value[-1], yaml.MappingNode):
            saida.append((i, str(dados["services"][i].get("name", "")), itens))
    return saida


def fim_do_item(linhas, no):
    """Linha logo depois do item: para no proximo texto com recuo igual ou menor que o do traco."""
    comeco, traco = no.start_mark.line, no.start_mark.column - 2
    if traco < 0 or linhas[comeco][traco:traco + 1] != "-":
        raise Recuso("os cartoes estao escritos de um jeito que nao reconheco")
    fim = comeco + 1
    k = comeco + 1
    while k < len(linhas):
        t = linhas[k].strip()
        if t and not t.startswith("#"):
            if recuo(linhas[k]) <= traco:
                break
            fim = k + 1
        k += 1
    return comeco, fim, traco


def cartao(itens, dados_itens, endereco, traco):
    usa_logo = sum(1 for x in dados_itens if isinstance(x, dict) and x.get("logo")) >= sum(
        1 for x in dados_itens if isinstance(x, dict) and x.get("icon"))
    alvo = next((x["target"] for x in dados_itens if isinstance(x, dict) and x.get("target")), None)
    c = {"name": "Crecrole"}
    c.update({"logo": f"{endereco}/s/icone-192.png"} if usa_logo else {"icon": "fas fa-film"})
    c.update({"subtitle": "Gerador de vídeos curtos", "url": endereco})
    if alvo:
        c["target"] = alvo
    e = " " * traco
    return c, [f'{e}{"- " if i == 0 else "  "}{k}: "{v}"' for i, (k, v) in enumerate(c.items())]


def mudar(texto, acao, endereco):
    """Devolve (texto novo, nome do grupo) ou (None, motivo)."""
    try:
        antes = yaml.safe_load(texto)
        if not isinstance(antes, dict):
            raise Recuso("o config.yml nao tem o formato esperado")
        gs = grupos(texto, antes)
    except yaml.YAMLError as e:
        raise Recuso("o config.yml nao e um YAML valido") from e
    nl = "\r\n" if "\r\n" in texto else "\n"
    linhas = texto.split(nl)
    achados = [(g, j) for g, s in enumerate(antes["services"]) if isinstance(s, dict)
               for j, x in enumerate(s.get("items") or []) if isinstance(x, dict) and str(x.get("url", "")).rstrip("/") == endereco]
    esperado = copy.deepcopy(antes)
    if acao == "por":
        if achados:
            return None, "o cartao ja existe"
        if not gs:
            raise Recuso("nao achei um grupo de cartoes para usar")

        def pontos(g):
            i, nome, _ = g
            nomes = " ".join(str(x.get("name", "")) for x in antes["services"][i]["items"] if isinstance(x, dict))
            return len(MIDIA.findall(nome)) * 3 + len(MIDIA.findall(nomes))
        i, nome, itens = max(gs, key=pontos)
        _, fim, traco = fim_do_item(linhas, itens.value[-1])
        novo, bloco = cartao(itens, antes["services"][i]["items"], endereco, traco)
        linhas[fim:fim] = bloco
        esperado["services"][i]["items"].append(novo)
    else:
        if not achados:
            return None, "o cartao nao esta la"
        g, j = achados[0]
        no = next((itens.value[j] for i, _, itens in gs if i == g), None)
        if no is None or len(achados) > 1 or antes["services"][g]["items"][j].get("name") != "Crecrole":
            raise Recuso("o cartao foi mudado a mao; tire pelo proprio config.yml")
        comeco, fim, _ = fim_do_item(linhas, no)
        nome = str(antes["services"][g].get("name", ""))
        del linhas[comeco:fim]
        del esperado["services"][g]["items"][j]
        if not esperado["services"][g]["items"]:
            raise Recuso("o grupo ficaria vazio")
    saida = nl.join(linhas)
    if yaml.safe_load(saida) != esperado:
        raise Recuso("o resultado nao ficou identico ao esperado")
    return saida, nome


def gravar(caminho, velho, novo):
    """Mesmo arquivo (dono e permissoes iguais); se algo falhar, volta o conteudo original."""
    with open(caminho, "r+b") as f:
        try:
            f.write(novo)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())
            f.seek(0)
            if f.read() != novo:
                raise OSError("o disco nao guardou o arquivo inteiro")
        except OSError:
            f.seek(0)
            f.write(velho)
            f.truncate()
            raise


def principal(acao, caminho, endereco):
    try:
        with open(caminho, "rb") as f:
            velho = f.read()
        novo, diz = mudar(velho.decode("utf-8"), acao, endereco.rstrip("/"))
        if novo is None:
            print("HOMER_NADA", diz)
            return 0
        gravar(caminho, velho, novo.encode("utf-8"))
        print("HOMER_OK", ascii(diz))
        return 0
    except (Recuso, UnicodeDecodeError, OSError) as e:
        print("HOMER_RECUSEI", ascii(e))
        return 1


if __name__ == "__main__":
    sys.exit(principal(*sys.argv[1:4]))

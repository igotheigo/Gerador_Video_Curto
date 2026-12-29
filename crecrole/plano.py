"""Transforma a historia em pedidos: o que falar, quando cada coisa acontece e como montar cada cena."""
import hashlib
import json
from pathlib import Path

from . import banco, voz
from .config import formato as formato_de
from .ferramentas import Erro
from .legenda import agrupar
from .midia import recorte_de
from .roteiro import duracao_estimada
from .som import parecido

MUDANCA = "v1"                                  # troque quando mudar a montagem: refaz as cenas guardadas
ANTES, ENTRE, DEPOIS, FINAL = 0.10, 0.16, 0.30, 0.9


def fala_de(h, quem):
    v = h["voz"]
    if v["modo"] != "narrador" and quem and quem in v["personagens"]:
        return v["personagens"][quem]
    return v["narrador"]


def pedidos_de_voz(h, lidas):
    """Uma lista por cena: [(pedido, [indices das falas])]. Com gravacao, um pedido so cobre a cena toda."""
    pasta, usa_gravacao = banco.pasta(h["id"]) / "midia", h["voz"]["modo"] == "gravacao"
    saida = []
    for c, lida in zip(h["cenas"], lidas):
        falado = [voz.falar_como(f["palavras"], h["voz"]["pronuncias"]) for f in lida["falas"]]
        if usa_gravacao and c["gravacao"]:
            tudo = [p for f in falado for p in f]
            saida.append([(voz.pedido_gravacao(pasta / c["gravacao"]["arq"], tudo), list(range(len(falado))))])
        else:
            itens = []
            for k, (f, fal) in enumerate(zip(lida["falas"], falado)):
                x = fala_de(h, f["quem"])
                itens.append((voz.pedido_tts(x["voz"], x["vel"], x["tom"], fal, x.get("eq")), [k]))
            saida.append(itens)
    return saida


def linha_do_tempo(lidas, pedidos, cache, sons=None, pronta=voz.pronta):
    """Junta tudo numa linha do tempo. Devolve (cenas, dur, avisos), em segundos.

    cena = {"ini", "dur", "falas": [(wav, inicio no video, de, ate)], "efeitos": [(som, inicio no video)],
            "palavras": [(texto, a, b, fala)], "tremores": [[inicio, forca, some]], "trocas": [inicio],
            "pausas": [(inicio no video, segundos)], "nota"}
    Palavras, tremores e trocas contam a partir do comeco da cena.
    """
    cenas, inicio, avisos = [], 0.0, []
    for n, (lida, itens) in enumerate(zip(lidas, pedidos)):
        x = {"ini": round(inicio, 4), "falas": [], "palavras": [], "tremores": [], "trocas": [], "efeitos": [], "pausas": [], "nota": 0.0}
        t = 0.05 if n == 0 else ANTES
        for pedido, quais in itens:
            r = pronta(cache, pedido)
            if not r:
                raise Erro("A narração não ficou pronta. Tente gerar de novo.")
            if pedido["tipo"] == "gravacao":
                x["nota"] = r["nota"]
            falas = [lida["falas"][k] for k in quais]
            esperas = _esperas(falas, r)
            x["pausas"] += [(round(inicio + t + onde + sum(q for _, q in esperas[:i]), 3), quanto) for i, (onde, quanto) in enumerate(esperas)]

            def em(s, t0=t, esperas=esperas):          # instante no som -> instante na cena
                return round(t0 + s + sum(quanto for onde, quanto in esperas if onde <= s + 1e-9), 3)

            g = 0
            for k, f in zip(quais, falas):
                m = len(f["palavras"])
                meus = r["palavras"][g:g + m]
                x["palavras"] += [(w, em(a), em(b), k) for w, (a, b) in zip(f["palavras"], meus)]
                for tipo, valor, p in f["marcas"]:
                    ponta = p == 0 or p >= m
                    at = em(meus[p][0]) if not ponta else 0.0 if k == 0 else em(meus[0][0])
                    if tipo == "tremor":
                        x["tremores"].append([at, valor, not ponta])
                    elif tipo == "pose" and not ponta:
                        x["trocas"].append(at)
                    elif tipo == "som" and sons is not None and valor not in sons:
                        quase = parecido(valor, sons)
                        avisos.append(f"Cena {n + 1}: não existe um som chamado “{valor}”." + (f" Quis dizer “{quase}”?" if quase else ""))
                    elif tipo == "som":
                        x["efeitos"].append((valor, round(inicio + at, 4)))
                g += m
            cortes = sorted({0.0, r["dur"], *(min(onde, r["dur"]) for onde, _ in esperas)})
            x["falas"] += [(r["wav"], round(inicio + em(de), 4), de, ate) for de, ate in zip(cortes, cortes[1:])]
            t = t + r["dur"] + sum(quanto for _, quanto in esperas) + ENTRE
        x["dur"] = round(t - ENTRE + (FINAL if n == len(lidas) - 1 else DEPOIS), 4)
        inicio += x["dur"]
        cenas.append(x)
    return cenas, round(inicio, 3), avisos


def _esperas(falas, r):
    """[pausa] -> [(instante no som, segundos)]: antes de tudo, entre duas palavras ou depois de tudo."""
    esperas, g, total = [], 0, len(r["palavras"])
    for f in falas:
        for tipo, valor, p in f["marcas"]:
            if tipo != "pausa":
                continue
            i = g + p
            onde = 0.0 if i == 0 else r["dur"] if i >= total else (r["palavras"][i - 1][1] + r["palavras"][i][0]) / 2
            if 0 < i < total:                          # nunca corta dentro da palavra seguinte
                onde = min(onde, r["palavras"][i][0])
            esperas.append((round(onde, 4), valor))
        g += len(f["palavras"])
    return esperas


def pedidos_de_cena(h, tempos, formato):
    """Pedido de montagem de cada cena, com o nome do arquivo ja calculado pelo conteudo."""
    tela = banco.tela_de(h)
    F, raiz = formato_de(formato, tela), banco.pasta(h["id"])
    M, saida = raiz / "midia", []
    for n, (c, x) in enumerate(zip(h["cenas"], tempos)):
        q0, q1 = round(x["ini"] * F["fps"]), round((x["ini"] + x["dur"]) * F["fps"])
        a, tipo = c["ajustes"], banco.tipo_de(c)
        e = {**F, "indice": n, "numero": n + 1, "quadros": max(1, q1 - q0), "tipo": tipo, "camera": a["camera"], "foco": a["foco"],
             "tremores": x["tremores"], "trocas": x["trocas"]}
        if h["legenda"]["ligada"]:
            e["grupos"] = agrupar(x["palavras"], tela)
            e["estilo"] = {k: h["legenda"][k] for k in ("cor", "posicao", "maiusculas")}
        if tipo == "clipe" and c["clipe"]:
            e.update(clipe=str(M / c["clipe"]["arq"]), inicio=a["inicio"])
        elif tipo == "camadas" and c["personagens"]:
            e.update(fundo=str(M / c["fundo"]["arq"]) if c["fundo"] else None, repetir=a["repetir"],
                     imagens=[str(recorte_de(M, f)) for f in c["personagens"]],
                     personagem={k: a[k] for k in ("mov", "tam", "x", "y", "espelhar", "sombra")})
        elif tipo == "camadas" and c["fundo"]:
            e.update(tipo="imagem", imagens=[str(M / c["fundo"]["arq"])])
        elif c["imagens"] and tipo != "clipe" and tipo != "camadas":
            todas = c["imagens"] if tipo == "poses" else c["imagens"][:1]
            e.update(tipo="imagem", imagens=[str(M / f["arq"]) for f in todas], repetir=a["repetir"] if tipo == "poses" else 0)
        else:
            e["tipo"] = "vazia"
        e["saida"] = str(raiz / "cache" / "cenas" / f"{formato}-{_resumo(e)}.mp4")
        saida.append(e)
    return saida


def _resumo(e):
    arquivos = [e.get("clipe"), e.get("fundo"), *(e.get("imagens") or [])]
    marcas = []
    for a in filter(None, arquivos):
        p = Path(a)
        marcas.append([p.name, p.stat().st_mtime_ns if p.exists() else 0])
    return hashlib.sha256((MUDANCA + json.dumps([e, marcas], sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:24]


def resumo_da_historia(h, cache=None):
    """Para a tela: duracao de cada cena (real se a voz ja existe, senao estimada) e avisos do roteiro."""
    r = banco.ler_roteiro(h)
    lidas = r["cenas"]
    reais, durs = 0, []
    pedidos = pedidos_de_voz(h, lidas) if len(lidas) == len(h["cenas"]) else []
    for n, lida in enumerate(lidas):
        d = None
        if n < len(pedidos):
            prontos = [voz.pronta(cache, p) for p, _ in pedidos[n]] if cache else [None]
            if all(prontos):
                pausas = sum(v for f in lida["falas"] for t, v, _ in f["marcas"] if t == "pausa")
                d = sum(p["dur"] for p in prontos) + ENTRE * (len(prontos) - 1) + ANTES + DEPOIS + pausas
                reais += 1
        durs.append(round(d if d is not None else duracao_estimada(lida), 2))
    if durs:
        durs[-1] = round(durs[-1] + FINAL - DEPOIS, 2)
    return {"durs": durs, "dur": round(sum(durs), 1), "medida": bool(durs) and reais == len(durs),
            "avisos": r["avisos"], "sugestoes": r["sugestoes"], "falas": [
                [{"quem": f["quem"], "marcas": [[t, v] for t, v, _ in f["marcas"]], "texto": " ".join(f["palavras"])}
                 for f in lida["falas"]] for lida in lidas]}

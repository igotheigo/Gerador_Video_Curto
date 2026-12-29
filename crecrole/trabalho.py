"""Faz um trabalho pesado do comeco ao fim, num processo a parte do servidor.

    python -m crecrole.trabalho final <historia>      video 1080x1920, 30 quadros por segundo
    python -m crecrole.trabalho previa <historia>     versao pequena e rapida, aceita cenas sem imagem
    python -m crecrole.trabalho medida <historia>     so a voz, para a conferencia saber os tempos de verdade
    python -m crecrole.trabalho recorte <historia> <arquivo>
    python -m crecrole.trabalho postar <historia> <postagem>   envia o video ao Buffer e agenda em cada rede
    python -m crecrole.trabalho amostra '<pedido em json>' <saida>

O andamento sai em linhas JSON: {"etapa", "feito", "total"}, e no fim {"pronto": {...}} ou {"erro": "..."}.
Cada etapa que usa muita memoria roda num processo filho, que devolve tudo ao terminar.
"""
import json
import multiprocessing as mp
import os
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from . import banco, plano, postagem, recorte, som, voz
from .cena import montar
from .config import CPUS, FORMATOS, MUSICAS, criar_pastas
from .ferramentas import Erro, avisar, examinar, gravando, gravar_json, gravar_wav, rodar
from .midia import recorte_de

FILHOS = mp.get_context("spawn")


def num_filho(funcao, *args):
    with ProcessPoolExecutor(1, mp_context=FILHOS) as p:
        return p.submit(funcao, *args).result()


def video(formato, hid):
    h = banco.ler(hid)
    raiz = banco.pasta(hid)
    cache = raiz / "cache"
    lidas = banco.ler_roteiro(h)["cenas"]
    if not lidas:
        raise Erro("O roteiro está vazio. Escreva pelo menos uma linha.")
    if len(lidas) != len(h["cenas"]):
        raise Erro("O roteiro mudou enquanto eu lia. Tente de novo.")
    faltas = [f"{n}: {banco.falta(c)}" for n, c in enumerate(h["cenas"], 1) if banco.falta(c)]
    if formato == "final" and faltas:
        raise Erro("Ainda não dá para gerar o vídeo final. Cena " + "; cena ".join(faltas[:6])
                   + (f" e mais {len(faltas) - 6}." if len(faltas) > 6 else "."))

    pedidos = plano.pedidos_de_voz(h, lidas)
    todos = [p for itens in pedidos for p, _ in itens]
    if any(not voz.pronta(cache / "voz", p) for p in todos):
        num_filho(voz.gerar, cache / "voz", todos)
    tempos, dur, avisos = plano.linha_do_tempo(lidas, pedidos, cache / "voz", som.sons(apelidos=True))
    for n, x in enumerate(tempos, 1):
        if x["nota"] < voz.NOTA_MINIMA:
            avisos.append(f"Cena {n}: a gravação parece dizer outra coisa. Confira se é o áudio certo.")
    if h["voz"]["modo"] == "gravacao":
        sem = [str(n) for n, c in enumerate(h["cenas"], 1) if not c["gravacao"]]
        if sem:
            avisos.append(f"Sem gravação sua, usei a voz do narrador nas cenas {', '.join(sem)}." if len(sem) > 1 else
                          f"Sem gravação sua, usei a voz do narrador na cena {sem[0]}.")

    fazer_recortes(h, raiz / "midia")
    cenas = plano.pedidos_de_cena(h, tempos, formato)
    montar_cenas(cenas)

    avisar(etapa="Juntando som e imagem")
    trilha = cache / f"som-{formato}.wav"
    clipes = [(raiz / "midia" / c["clipe"]["arq"], x["ini"], min(x["dur"], c["clipe"]["dur"]), c["ajustes"]["inicio"])
              for c, x in zip(h["cenas"], tempos)
              if banco.tipo_de(c) == "clipe" and c["clipe"] and c["clipe"]["audio"] and c["ajustes"]["som_clipe"]]
    achados = som.sons(apelidos=True)
    musica = MUSICAS / h["musica"]["arq"] if h["musica"].get("arq") else None
    if musica and not musica.exists():
        avisos.append("A música escolhida foi apagada; o vídeo saiu sem música.")
        musica = None
    filtro = som.misturar(trilha, dur, [(w, a, de, ate) for x in tempos for w, a, de, ate in x["falas"]],
                          [(achados[nome], a) for x in tempos for nome, a in x["efeitos"]], clipes, musica, h["musica"]["volume"])
    saida = raiz / "saida" / f"{formato}.mp4"
    lista = cache / f"lista-{formato}.txt"
    lista.write_text("".join(f"file '{e['saida']}'\n" for e in cenas))
    with gravando(saida) as tmp:
        rodar(["-f", "concat", "-safe", 0, "-i", lista, "-i", trilha, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", filtro,
               "-c:a", "aac", "-b:a", "192k" if formato == "final" else "96k", "-ar", som.TAXA_SOM, "-movflags", "+faststart",
               "-metadata", f"title={h['titulo']}", tmp])
        info = examinar(tmp)
        if not (info["video"] and info["audio"]) or abs(info["dur"] - dur) > 0.25:
            raise Erro(f"O vídeo saiu com {info['dur']:.1f} s em vez de {dur:.1f} s. Tente gerar de novo.")
    trilha.unlink()
    gravar_json(saida.with_suffix(".json"), {
        "rev": h["rev"], "feito": int(time.time()), "dur": round(dur, 1), "mb": round(saida.stat().st_size / 1e6, 1),
        "inicios": [x["ini"] for x in tempos], "avisos": avisos, "sem_imagem": len(faltas)})
    limpar(cache, formato, {Path(e["saida"]).name for e in cenas}, {p["chave"] for p in todos})
    avisar(pronto={"dur": round(dur, 1), "avisos": avisos})


def medida(hid):
    """Gera so a narracao. Nada se perde: a previa e o video final usam a mesma voz guardada."""
    h = banco.ler(hid)
    avisar(etapa="Gerando a voz")
    num_filho(voz.gerar, banco.pasta(hid) / "cache" / "voz", [p for itens in plano.pedidos_de_voz(h, banco.ler_roteiro(h)["cenas"]) for p, _ in itens])
    avisar(pronto={})


def fazer_recortes(h, pasta):
    faltam = [f for c in h["cenas"] if banco.tipo_de(c) == "camadas" for f in c["personagens"] if not recorte_de(pasta, f).exists()]
    for i, f in enumerate(faltam):
        avisar(etapa="Recortando personagens", feito=i, total=len(faltam))
        num_filho(recorte.recortar, pasta / f["arq"], recorte_de(pasta, f))


def montar_cenas(cenas):
    faltam = sorted((e for e in cenas if not Path(e["saida"]).exists()), key=lambda e: -e["quadros"])
    if not faltam:
        return
    total, feito = sum(e["quadros"] for e in faltam), 0
    juntos = min(CPUS, len(faltam))
    fios = max(1, CPUS // juntos)
    avisar(etapa="Montando as cenas", feito=0, total=total)
    with ProcessPoolExecutor(juntos, mp_context=FILHOS) as p:
        futuros = {p.submit(montar, {**e, "fios": fios}): e for e in faltam}
        try:
            for f in as_completed(futuros):
                try:
                    f.result()
                except Erro as x:
                    raise Erro(f"Cena {futuros[f]['numero']}: {x}") from x
                feito += futuros[f]["quadros"]
                avisar(etapa="Montando as cenas", feito=feito, total=total)
        except BaseException:
            p.shutdown(wait=False, cancel_futures=True)
            raise


def limpar(cache, formato, cenas, vozes):
    """Apaga cenas que nao servem mais e falas sem uso ha mais de 3 dias."""
    for p in (cache / "cenas").glob(f"{formato}-*.mp4"):
        if p.name not in cenas:
            p.unlink(missing_ok=True)
    velho = time.time() - 3 * 86400
    for p in (cache / "voz").glob("*"):
        if p.stem in vozes:
            os.utime(p)
        elif p.stat().st_mtime < velho:
            p.unlink(missing_ok=True)


def amostra(pedido, saida):
    wav = Path(saida).with_suffix(".wav")
    try:
        gravar_wav(wav, voz.so_som(voz.pedido_tts(**json.loads(pedido))))
        with gravando(saida) as tmp:
            rodar(["-i", wav, "-c:a", "libmp3lame", "-q:a", 4, tmp])
    finally:
        wav.unlink(missing_ok=True)
    avisar(pronto={})


def principal(args):
    criar_pastas()
    try:
        if args[0] in FORMATOS:
            video(args[0], args[1])
        elif args[0] == "medida":
            medida(args[1])
        elif args[0] == "recorte":
            pasta = banco.pasta(args[1]) / "midia"
            avisar(etapa="Recortando o personagem")
            recorte.recortar(pasta / args[2], recorte_de(pasta, {"arq": args[2]}))
            avisar(pronto={})
        elif args[0] == "postar":
            postagem.enviar(args[1], args[2])
        elif args[0] == "amostra":
            amostra(args[1], args[2])
        else:
            raise SystemExit(__doc__)
    except Erro as e:
        avisar(erro=str(e))
        return 1
    except Exception as e:                         # noqa: BLE001 - o servidor precisa receber algum motivo
        traceback.print_exc()
        memoria = "BrokenProcessPool" in type(e).__name__
        avisar(erro="Faltou memória no servidor no meio do trabalho. Tente de novo com menos coisa rodando." if memoria else
               f"Algo inesperado parou o trabalho ({type(e).__name__}: {str(e)[:160]}).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))

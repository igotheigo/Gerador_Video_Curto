"""Equalizador e efeitos de voz: valem para cada voz, do servidor ou do Edge, e entram depois do tempo das palavras.

Monstro e tom grave guardam a forma das vogais (formant=preserved). Sem isso a "boca" encolhe junto com o tom, o "a" fecha
e o brasileiro vira portugues de Portugal: foi o que o Igor ouviu na primeira versao do monstro (29/12/2026).
"""
import numpy as np

from .config import TAXA_SOM
from .ferramentas import Erro

FAIXAS = ("grave", "medio", "agudo")
LIMITE, POR_PASSO = 6, 1.5                       # de -6 a 6 na tela, 1,5 dB por passo
S_POR_NIVEL, S_MAXIMO = 3, 3                     # dB a menos nos sons de S e X, de 0 a 3 na tela


def altura(k, guardar=True):
    return f"rubberband=pitch={k:.5f}:pitchq=quality" + (":formant=preserved" if guardar else "")


EFEITOS = {
    "monstro": {"nome": "Monstro", "diz": "Grave e enorme, com um ronco por baixo.",
                "filtro": f"asplit=3[a][b][c];[a]{altura(.76)}[a1];[b]{altura(.5)},lowpass=f=900,volume=0.5[b1];[c]{altura(.735)},volume=0.35[c1];"
                          "[a1][b1][c1]amix=3:normalize=0,tremolo=f=24:d=0.18,bass=g=3:f=120,aecho=0.9:0.8:35|70:0.16|0.09"},
    "assombracao": {"nome": "Assombração", "diz": "Duas vozes quase juntas, tremendo de leve.",
                    "filtro": f"asplit=2[a][b];[b]{altura(1.03)},adelay=18:all=1,volume=0.6[b1];[a][b1]amix=2:normalize=0,"
                              "highpass=f=180,vibrato=f=4.5:d=0.1,aecho=0.85:0.75:70|130|210:0.34|0.24|0.15"},
    "gruta": {"nome": "Gruta", "diz": "Eco de caverna, para fala curta.",
              "filtro": "aecho=0.9:0.8:95|190|290:0.26|0.17|0.1,treble=g=-2:f=5000"},
    "porta": {"nome": "Atrás da porta", "diz": "Abafada, do outro lado da parede.",
              "filtro": "lowpass=f=1100:p=2,equalizer=f=350:t=q:w=1:g=3,treble=g=-6:f=2500,aecho=0.9:0.7:22:0.16"},
    "radio": {"nome": "Rádio antigo", "diz": "Fina e distante, como num rádio ou telefone.",
              "filtro": "highpass=f=350:p=2,lowpass=f=3200:p=2,equalizer=f=1500:t=q:w=1:g=4,asoftclip=type=tanh:threshold=0.35"},
}


def limpar(d):
    """So o que muda o som: um equalizador parado some do pedido, e a voz ja guardada continua valendo."""
    if not isinstance(d, dict):
        return {}
    saida = {}
    if d.get("efeito"):
        if d["efeito"] not in EFEITOS:
            raise Erro("Efeito de voz desconhecido.")
        saida["efeito"] = d["efeito"]
    try:
        for f in FAIXAS:
            if n := min(LIMITE, max(-LIMITE, int(float(d.get(f) or 0)))):
                saida[f] = n
        if n := min(S_MAXIMO, max(0, int(float(d.get("s") or 0)))):
            saida["s"] = n
    except (TypeError, ValueError, OverflowError):
        raise Erro("Valor inválido no equalizador.") from None
    return saida


def filtro(eq):
    """Do pedido para o FFmpeg: as faixas vem depois do efeito."""
    db = {f: eq.get(f, 0) * POR_PASSO for f in FAIXAS}
    partes = [EFEITOS[eq["efeito"]]["filtro"] if eq.get("efeito") else "",
              f"bass=g={db['grave']}:f=160" if db["grave"] else "",
              f"equalizer=f=1300:t=q:w=0.7:g={db['medio']}" if db["medio"] else "",
              f"treble=g={db['agudo']}:f=5000" if db["agudo"] else ""]
    return ",".join(p for p in partes if p)


def suavizar_s(x, nivel):
    """Abaixa so o agudo, e so enquanto ele passa do resto da voz, que e o que acontece no S, no X e no Z.

    O deesser do FFmpeg nao serve para um controle: com esta voz, o nivel 1 nao mudava nada e o 3 cortava ate 8 dB.
    """
    if not nivel or not len(x):
        return x
    f = np.fft.rfftfreq(len(x), 1 / TAXA_SOM)
    agudo = np.fft.irfft(np.fft.rfft(x) * np.clip((f - 3000) / 1500, 0, 1), len(x))
    n = int(0.008 * TAXA_SOM)

    def media(v):
        return np.convolve(v, np.ones(n) / n, "same")
    razao = 10 * np.log10((media(agudo ** 2) + 1e-10) / (media((x - agudo) ** 2) + 1e-10))
    quanto = media(np.clip((razao + 6) / 6, 0, 1))
    return (x - agudo * (1 - 10 ** (-S_POR_NIVEL * nivel * quanto / 20))).astype(np.float32)


def para_tela():
    return [{"id": k, "nome": e["nome"], "diz": e["diz"]} for k, e in EFEITOS.items()]

"""Descobre em que instante cada palavra e dita, quando o texto ja e conhecido.

Usa o modelo Omnilingual ASR (CTC, 1 quadro a cada 20 ms) e "forca" o texto da cena em cima do som.
Serve para a gravacao do Igor e para as vozes sem internet. O Edge TTS ja informa os tempos sozinho.
"""
import unicodedata

import numpy as np

from . import modelos

TAXA = 16000
ADIANTO = 0.04          # o modelo marca a palavra uns 34 ms depois do som; a legenda fica melhor um tico antes


def para_16k(x):
    """48 kHz -> 16 kHz com filtro (janela de Hann) para nao criar chiado."""
    n = np.arange(-48, 49)
    f = np.sinc(n * 0.30) * np.hanning(len(n) + 2)[1:-1]
    return np.convolve(x, (f / f.sum()).astype(np.float32), "same")[::3].astype(np.float32)


class Alinhador:
    def __init__(self, fios=2):
        import onnxruntime as ort
        p = modelos.pasta("alinhador")
        o = ort.SessionOptions()
        o.intra_op_num_threads = fios
        o.enable_cpu_mem_arena = False
        o.log_severity_level = 3
        self.s = ort.InferenceSession(str(p / "model.int8.onnx"), o, providers=["CPUExecutionProvider"])
        self.entrada = self.s.get_inputs()[0].name
        self.tab = {}
        for linha in (p / "tokens.txt").read_text(encoding="utf-8").split("\n"):
            if " " in linha:
                simbolo, n = linha.rsplit(" ", 1)
                self.tab[simbolo] = int(n)
        self.vazio, self.espaco = self.tab["<s>"], self.tab[" "]

    def pontos(self, x16):
        x = (x16 - x16.mean()) / np.sqrt(x16.var() + 1e-5)
        r = self.s.run(None, {self.entrada: x[None].astype(np.float32)})[0][0]
        return r - np.logaddexp.reduce(r, axis=1, keepdims=True)

    def alinhar(self, x48, palavras):
        """Devolve ([[inicio, fim], ...] em segundos, nota). Nota perto de 0 = o som diz mesmo este texto."""
        dur = len(x48) / (3 * TAXA)
        seq, dono = self._simbolos(palavras)
        x16 = para_16k(x48)
        if not seq or len(x16) < TAXA // 5:
            return estimar(palavras, dur), -9.0
        L = self.pontos(x16)
        if len(L) < len(seq) + 2:                    # som curto demais para tanto texto
            return estimar(palavras, dur), -9.0
        caminho, est = _viterbi(L, seq, self.vazio)
        nota = float(L[np.arange(len(L)), est[caminho]].mean() - L.max(1).mean())
        passo = dur / len(L)
        ini, fim = [None] * len(palavras), [None] * len(palavras)
        for t, q in enumerate(caminho):
            if q % 2 and dono[q // 2] >= 0:
                i = dono[q // 2]
                if ini[i] is None:
                    ini[i] = max(0.0, t * passo - ADIANTO)
                fim[i] = min(dur, (t + 2) * passo)
        return completar(ini, fim, dur), nota

    def _simbolos(self, palavras):
        seq, dono = [], []
        for i, p in enumerate(palavras):
            cs = [self.tab[c] for c in unicodedata.normalize("NFC", p.lower()) if c.isalpha() and c in self.tab]
            if cs and seq:
                seq.append(self.espaco)
                dono.append(-1)
            seq += cs
            dono += [i] * len(cs)
        return seq, dono


def _viterbi(L, seq, vazio):
    """Melhor caminho vazio-a-vazio-b-vazio... (alinhamento forcado de CTC)."""
    N = 2 * len(seq) + 1
    est = np.full(N, vazio)
    est[1::2] = seq
    E = L[:, est]
    pula = np.zeros(N, bool)
    pula[3::2] = est[3::2] != est[1:-2:2]            # letra repetida exige um vazio no meio
    D = np.full(N, -1e9)
    D[:2] = E[0, :2]
    volta = np.zeros((len(L), N), np.int8)
    fora1, fora2 = np.array([-1e9]), np.array([-1e9, -1e9])
    for t in range(1, len(L)):
        op = np.stack([D, np.concatenate([fora1, D[:-1]]), np.where(pula, np.concatenate([fora2, D[:-2]]), -1e9)])
        k = op.argmax(0)
        D = op[k, np.arange(N)] + E[t]
        volta[t] = k
    q = int(N - 1 if D[N - 1] >= D[N - 2] else N - 2)
    caminho = np.zeros(len(L), int)
    for t in range(len(L) - 1, -1, -1):
        caminho[t] = q
        q -= int(volta[t, q])
    return caminho, est


def completar(ini, fim, dur):
    """Preenche palavras sem tempo (numeros, simbolos) entre as vizinhas e garante a ordem."""
    n = len(ini)
    i = 0
    while i < n:
        if ini[i] is not None:
            i += 1
            continue
        j = i
        while j < n and ini[j] is None:
            j += 1
        a = fim[i - 1] if i else 0.0
        b = ini[j] if j < n else dur
        b = max(b, a)
        for k in range(i, j):
            ini[k] = a + (b - a) * (k - i) / (j - i)
            fim[k] = a + (b - a) * (k - i + 1) / (j - i)
        i = j
    saida, antes = [], 0.0
    for a, b in zip(ini, fim):
        a = max(a, antes)
        b = max(b, a + 0.02)
        saida.append([round(a, 3), round(b, 3)])
        antes = a
    return saida


def estimar(palavras, dur):
    """Sem modelo ou sem som util: divide o tempo pelo tamanho das palavras."""
    pesos = [2 + sum(c.isalnum() for c in p) + (3 if p[-1:] in ".!?;:" else 1 if p[-1:] == "," else 0) for p in palavras]
    total, t, saida = sum(pesos) or 1, 0.0, []
    for p in pesos:
        saida.append([round(t, 3), round(t + dur * p / total, 3)])
        t += dur * p / total
    return saida

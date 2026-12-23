"""Cria os efeitos sonoros basicos por sintese (nenhuma gravacao de terceiros). Uso: python extras/gerar_sons.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crecrole.ferramentas import rodar  # noqa: E402

T = 48000
rng = np.random.default_rng(7)


def tempo(d):
    return np.arange(int(d * T)) / T


def chiado(d):
    return rng.normal(0, 1, int(d * T))


def faixa(x, graves, agudos, ordem=4):
    """Passa-faixa suave feito na frequencia."""
    X, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / T) + 1e-6
    return np.fft.irfft(X / np.sqrt(1 + (graves / f) ** (2 * ordem)) / np.sqrt(1 + (f / agudos) ** (2 * ordem)), len(x))


def varrer(x, centro, largura=0.5, janela=2048):
    """Passa-faixa que muda com o tempo: centro(u) em Hz, u de 0 a 1."""
    salto, w = janela // 4, np.hanning(janela)
    y, f = np.zeros(len(x) + janela), np.fft.rfftfreq(janela, 1 / T) + 1
    x = np.pad(x, (0, janela))
    for i in range(0, len(y) - janela, salto):
        g = np.exp(-(np.log2(f / centro(i / len(y))) / largura) ** 2)
        y[i:i + janela] += np.fft.irfft(np.fft.rfft(x[i:i + janela] * w) * g) * w
    return y[:len(x) - janela] / 1.5


def sala(x, seg=0.9, quanto=0.22, brilho=5000):
    r = faixa(chiado(seg) * np.exp(-tempo(seg) * 6.9 / seg), 200, brilho, 1)
    r /= np.sqrt((r ** 2).sum())
    n = len(x) + len(r)
    m = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(r, n), n)
    return np.pad(x, (0, len(r))) + quanto * m


def solta(x, seg=0.02):
    """Some no fim, para nao dar estalo."""
    x = np.array(x, float)
    b = min(len(x) // 3, int(seg * T))
    x[-b:] *= np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return x


def em(partes, d):
    y = np.zeros(int(d * T))
    for t, x in partes:
        x = solta(x)
        i = int(t * T)
        y[i:i + len(x)] += x[:len(y) - i]
    return y


def flecha():
    t = tempo(0.35)
    corda = sum(np.sin(2 * np.pi * 118 * k * t * (1 + 0.0006 * k * k)) * np.exp(-t * (9 + 5 * k)) / k for k in range(1, 9))
    estalo = faixa(chiado(0.03), 900, 6000) * np.exp(-tempo(0.03) * 140)
    u = tempo(0.42) / 0.42
    voo = varrer(chiado(0.42), lambda k: 3400 * (1 - k) ** 1.3 + 900, 0.55) * np.sin(np.pi * u ** 0.55) ** 1.5
    tt = tempo(0.25)
    crava = (np.sin(2 * np.pi * 190 * tt) * np.exp(-tt * 38) + faixa(chiado(0.25), 300, 2600) * np.exp(-tt * 70) * 0.7)
    vibra = np.sin(2 * np.pi * 74 * tt) * np.exp(-tt * 16) * 0.35
    return sala(em([(0, corda * 0.5), (0, estalo * 2.2), (0.03, voo * 1.1), (0.4, crava + vibra)], 0.75), 0.5, 0.12)


def impacto():
    t = tempo(0.8)
    f = 42 + 95 * np.exp(-t * 22)
    grave = np.sin(2 * np.pi * np.cumsum(f) / T) * np.exp(-t * 6.5)
    pancada = faixa(chiado(0.8), 60, 900) * np.exp(-t * 26)
    terra = faixa(chiado(0.8), 1200, 6000) * np.exp(-t * 13) * 0.16
    return sala(solta(np.tanh(1.8 * (grave + 0.9 * pancada + terra)), 0.2), 0.8, 0.14, 2500)


def metal(freq, d, forca=1.0):
    t = tempo(d)
    ataque = np.minimum(1, t / 0.045) * np.where(t > d - 0.07, np.clip((d - t) / 0.07, 0, 1), 1)
    env = ataque * (0.82 + 0.18 * np.exp(-t * 6))
    vib = 1 + 0.0045 * np.sin(2 * np.pi * 5.3 * t) * np.clip((t - 0.25) / 0.3, 0, 1)
    y = 0
    for desvio, p in ((1.0, 1.0), (1.0035, 0.7), (0.9962, 0.7)):
        fase = 2 * np.pi * np.cumsum(freq * desvio * vib * (1 - 0.025 * np.exp(-t * 45))) / T
        for k in range(1, 22):
            if freq * k > 11000:
                break
            corte = 1500 + 3200 * env * forca                 # metal: quanto mais forte, mais brilhante
            y = y + p * np.sin(k * fase + k) * env / k ** 0.35 / np.sqrt(1 + (freq * k / corte) ** 4)
    return y


def trombeta():
    g, c, e = 392.0, 523.25, 659.25
    seq = [(0.0, metal(g, 0.16)), (0.19, metal(g, 0.16)), (0.38, metal(c, 0.26)), (0.66, metal(g, 0.16) * 0.9),
           (0.85, metal(e, 0.95, 1.2) * 0.8 + metal(c, 0.95) * 0.5)]
    return sala(em(seq, 1.85), 1.5, 0.3, 6000)


def passos():
    ps = []
    for i in range(6):
        d = 0.16
        t = tempo(d)
        calcanhar = faixa(chiado(d), 70, 420) * np.exp(-t * 55) * 1.5
        areia = faixa(chiado(d), 900, 5200) * (np.exp(-t * 48) + 0.7 * np.exp(-((t - 0.055) / 0.018) ** 2)) * 0.42
        ps.append((0.02 + i * 0.29 + rng.uniform(-.012, .012), (calcanhar + areia) * rng.uniform(.8, 1)))
    return sala(em(ps, 1.9), 0.35, 0.08)


def vento():
    d = 4.5
    u = tempo(d) / d
    y = varrer(chiado(d), lambda k: 420 + 260 * np.sin(2 * np.pi * 1.7 * k) + 170 * np.sin(2 * np.pi * 3.9 * k + 1), 0.45, 4096)
    assobio = varrer(chiado(d), lambda k: 1150 + 330 * np.sin(2 * np.pi * 1.7 * k + 0.4), 0.09, 4096) * 0.8
    return (y + assobio) * np.sin(np.pi * u) ** 0.8


def espada():
    t = tempo(1.3)
    y = 0
    for f, a, q in ((1180, .8, 3.2), (1975, 1, 3.8), (2840, .9, 4.6), (3790, .8, 5.4), (5120, .7, 7), (6630, .5, 9), (8240, .3, 12)):
        y = y + a * np.sin(2 * np.pi * f * t + f) * np.exp(-t * q) * (1 + 0.25 * np.sin(2 * np.pi * (5 + f / 900) * t))
    bate = faixa(chiado(1.3), 2000, 11000) * np.exp(-t * 95) * 2.5
    raspa = varrer(chiado(0.2), lambda k: 3500 + 4500 * k, 0.35) * np.linspace(0.1, 1, int(0.2 * T)) * 0.5
    return sala(em([(0, raspa), (0.17, y * 0.45 + bate)], 1.5), 0.9, 0.16, 9000)


def coracao():
    def tum(f, d, a):
        t = tempo(d)
        return solta(a * np.sin(2 * np.pi * np.cumsum(f * (0.75 + 0.6 * np.exp(-t * 30))) / T) * np.exp(-t * 17) * np.minimum(1, t / 0.006), 0.1)
    b = [(0.02 + i * 0.86 + x, y) for i in range(3) for x, y in ((0, tum(62, .3, 1)), (.27, tum(74, .26, .7)))]
    y = em(b, 2.7)
    return y + 0.25 * faixa(np.tanh(4 * y), 90, 420)           # um pouco de medios: da para ouvir no celular


def asas():
    ps = []
    for i in range(6):
        d = 0.17
        u = tempo(d) / d
        x = varrer(chiado(d), lambda k: 520 + 900 * np.sin(np.pi * k), 0.8, 1024) * np.sin(np.pi * u ** 0.7) ** 2
        ps.append((0.01 + 0.142 * i + 0.008 * i, x * (1 - 0.11 * i) + faixa(chiado(d), 60, 200) * np.sin(np.pi * u) ** 3 * 0.8))
    return sala(em(ps, 1.1), 0.3, 0.07)


def suspense():
    d = 3.6
    t = tempo(d)
    u = t / d
    y = 0
    for f, a in ((55, 1), (58.3, .8), (82.4, .5), (110.8, .45), (116.5, .4), (164.8, .22), (174.6, .22), (233, .13), (247, .13)):
        treme = 1 + 0.3 * np.sin(2 * np.pi * (4 + 5 * u) * t + f)
        fase = 2 * np.pi * np.cumsum(f * (1 + 0.012 * u ** 3)) / T
        y = y + a * treme * sum(np.sin(k * fase + k * f) / k ** (2.2 - 1.1 * u) for k in range(1, 9))
    y = y * (0.12 + 0.88 * u ** 2.2) * np.clip((d - t) / 0.12, 0, 1) * np.clip(t / 0.4, 0, 1)
    return sala(np.tanh(y * 0.5), 1.2, 0.2, 3500)


if __name__ == "__main__":
    destino = Path(__file__).resolve().parent.parent / "crecrole" / "sons"
    destino.mkdir(exist_ok=True)
    for f in (flecha, impacto, trombeta, passos, vento, espada, coracao, asas, suspense):
        y = f()
        y = y / np.abs(y).max() * 0.85
        b = int(0.02 * T)
        y[-b:] *= np.linspace(1, 0, b)
        rodar(["-f", "f32le", "-ar", T, "-ac", 1, "-i", "pipe:0", "-c:a", "libmp3lame", "-q:a", 3,
               destino / f"{f.__name__}.mp3"], entrada=y.astype(np.float32).tobytes())
        print(f.__name__, round(len(y) / T, 2), "s")

"""Monta os efeitos sonoros do Crecrole a partir de receitas.txt.

    python extras/sons/montar.py                 tudo: sons, crecrole/sons.json e extras/CREDITOS-SONS.md
    python extras/sons/montar.py coruja sino     so estes sons

Baixa so gravacoes CC0 (dominio publico), listadas em acervo.json. Precisa de scipy, alem do que o Crecrole ja usa.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.signal import butter, resample_poly, sosfiltfilt

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
sys.path[:0] = [str(RAIZ), str(AQUI.parent), str(AQUI)]
import orquestra  # noqa: E402
import sintese  # noqa: E402
from gerar_sons import T as S  # noqa: E402
from gerar_sons import sala, solta, tempo  # noqa: E402

from crecrole.ferramentas import ler_som, rodar  # noqa: E402
from crecrole.roteiro import simples  # noqa: E402

BAIXADOS = AQUI / "baixados"                     # fora do git
DESTINO = RAIZ / "crecrole" / "sons"
ACERVO = json.loads((AQUI / "acervo.json").read_text(encoding="utf-8"))
FSD = "https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips/{parte}/{n}.wav"
OGA = "https://raw.githubusercontent.com/zuujis-cc0/opengameart-sound-effect-{repo}/HEAD/{arq}"
usadas, lidos, sorte = [], {}, None


def fonte(nome):
    """Le uma gravacao do acervo (baixa na primeira vez)."""
    if nome.startswith("oga:"):
        d = ACERVO["opengameart"][nome[4:]]
        url, arq = OGA.format(repo=d["repo"], arq=urllib.parse.quote(d["arq"])), BAIXADOS / re.sub(r"[^\w.-]+", "_", d["arq"])
    else:
        d = ACERVO["freesound"][nome]
        url, arq = FSD.format(parte=d["parte"], n=nome), BAIXADOS / f"{nome}.wav"
    if nome not in usadas:
        usadas.append(nome)
    if nome not in lidos:
        if not arq.exists():
            BAIXADOS.mkdir(exist_ok=True)
            time.sleep(1)                        # o site pede calma quando vem muito pedido junto
            with urllib.request.urlopen(url, timeout=120) as r:
                arq.write_bytes(r.read())
        lidos[nome] = ler_som(arq).astype(float)
    return lidos[nome]


orquestra.fonte = fonte


def filtro(x, f, tipo="highpass"):
    return sosfiltfilt(butter(2, f, tipo, fs=S, output="sos"), x) if len(x) > 60 else x


def pico(x):
    return np.abs(x).max() + 1e-9


def corta(x, a, b, bordas=(0.003, 0.02)):
    y = x[int(a * S):int(b * S)].copy()
    i, j = (min(len(y) // 3, int(v * S)) for v in bordas)
    y[:i] *= np.linspace(0, 1, i)
    y[len(y) - j:] *= np.linspace(1, 0, j)
    return y


def vel(x, v):
    """toca mais rapido e agudo (v > 1) ou mais lento e grave"""
    f = Fraction(1 / v).limit_denominator(60)
    return resample_poly(x, f.numerator, f.denominator)


def soma(partes):
    y = np.zeros(max(int(t * S) + len(x) for t, x in partes))
    for t, x in partes:
        y[int(t * S):int(t * S) + len(x)] += x
    return y


# ---------------------------------------------------------------- sons montados com muitos pedacos

def armadura():
    correntes = [fonte(f"oga:chain_0{i}") for i in (1, 2, 3)]
    passos = [fonte(f"oga:metal_steps_{i:02d}.wav") for i in (9, 24, 25, 22, 16)]
    ps = []
    for i in range(5):
        t, c, g = 0.02 + i * 0.56, correntes[i % 3][:int(0.42 * S)], tempo(0.12)
        ps += [(t, passos[i] / pico(passos[i]) * 0.8), (t + 0.03 + sorte.uniform(0, 0.03), solta(c / pico(c), 0.12) * sorte.uniform(0.45, 0.7)),
               (t, np.sin(2 * np.pi * 80 * g) * np.exp(-g * 38) * 0.7)]
    return sala(soma(ps), 0.4, 0.1)


def marcha():
    fs = [corta(filtro(x, 90), 0, min(0.42, len(x) / S)) for x in (fonte("422756"), fonte("422762"), fonte("oga:gravel.ogg"))]
    fs, ps = [x / pico(x) for x in fs], []
    for i in range(9):
        t, g = 0.05 + i * 0.52, tempo(0.2)
        for _ in range(26):                      # 26 pes por passada, cada um um pouco fora do tempo
            x = vel(fs[sorte.integers(3)], sorte.uniform(0.8, 1.12))
            ps.append((max(0, t + sorte.normal(0, 0.022)), x * sorte.uniform(0.12, 0.5)))
        ps.append((t, np.sin(2 * np.pi * np.cumsum(58 + 30 * np.exp(-g * 30)) / S) * np.exp(-g * 20) * 1.6))
    y = soma(ps)
    return sala(y * np.interp(np.arange(len(y)) / S, [0, 1.2, 5], [0.75, 1, 1]), 0.8, 0.15, 3500)


def pedras():
    ps = []
    for k, t, g, v in ((1, 0, 1, 1), (4, .35, .6, .9), (3, .5, .85, 1), (7, .95, .5, 1.1), (9, 1.05, .7, .95), (6, 1.45, .45, 1.1), (2, 1.6, .4, 1.05), (8, 1.95, .3, 1.15)):
        x = fonte(f"oga:rock_falling_0{k}")
        ps.append((t, vel(x / pico(x), v) * g))
    return sala(soma(ps), 0.6, 0.12, 4000)


def _passos(fs, n, dt, eco, quanto, vs=(0.95, 1.06)):
    ps = [(max(0, 0.02 + i * dt + sorte.uniform(-.012, .012)), vel(fs[i % len(fs)] / pico(fs[i % len(fs)]), sorte.uniform(*vs)) * sorte.uniform(.8, 1)) for i in range(n)]
    return sala(soma(ps), eco, quanto, 5000)


def pedra():
    return _passos([fonte("422756"), fonte("422762"), fonte("oga:stone01.ogg")], 5, 0.58, 1.8, 0.35)


def lama():
    return _passos([fonte("oga:mud_23"), fonte("oga:mud_05"), fonte("oga:mud02.ogg")], 4, 0.68, 0.3, 0.06, (0.85, 1.0))


MONTADOS = {"armadura": armadura, "marcha": marcha, "pedras": pedras, "pedra": pedra, "lama": lama}


# ---------------------------------------------------------------- receita -> som

def camada(texto):
    ps, t, ganho, v, trecho = texto.split(), 0.0, 0.0, 1.0, None
    if texto[0] == "*":                          # o nome da sintese pode ter espacos
        k = [p for p in ps if re.match(r"[@gx]-?[.\d]", p)]
        ps = [" ".join(p for p in ps if p not in k)] + k
    f = ps[0]
    for p in ps[1:]:
        if p[0] == "@":
            t = float(p[1:])
        elif p[0] == "g":
            ganho = float(p[1:])
        elif p[0] == "x":
            v = float(p[1:])
        else:
            trecho = p
    if f[0] == "*":
        n = f[1:]
        orquestra.USADAS.clear()
        x = np.asarray((orquestra.SONS.get(n) or sintese.SONS[n])(), float)
        if n not in orquestra.SONS and "sintese" not in usadas:
            usadas.append("sintese")
    elif f[0] == "@":
        x = MONTADOS[f[1:]]()
    else:
        x = fonte(f)
        if trecho in ("baque", "boo"):           # a partir da primeira parte forte
            e = np.convolve(np.abs(x), np.ones(480) / 480, "same")
            a = max(0, int(np.argmax(e > e.max() * 0.25)) / S - 0.01)
            x = corta(x, a, min(len(x) / S, a + (0.8 if trecho == "baque" else 3.4)))
        else:
            a, b = map(float, trecho.split("-"))
            x = corta(x, a, min(b, len(x) / S))
    return t, vel(x, v) if v != 1 else x, ganho


def forte(x):
    m = S // 20
    n = len(x) // m
    if n < 2:
        return np.sqrt((x ** 2).mean())
    e = np.sqrt((x[:n * m].reshape(n, m) ** 2).mean(1))
    return np.sqrt((e[e >= np.quantile(e, 0.7)] ** 2).mean())


def montar(camadas, opcoes):
    global sorte
    sorte = np.random.default_rng(11)
    sintese.semente()
    o = dict(q.split("=") if "=" in q else (q, "1") for q in opcoes.split())
    cs = [camada(c) for c in camadas.split(" + ")]
    y = soma([(t, x / pico(x) * 10 ** (g / 20) if len(cs) > 1 else x) for t, x, g in cs])
    if "hp" in o:
        y = filtro(np.pad(y, (2400, 2400)), float(o["hp"]))[2400:-2400]
    if "sala" in o:
        y = sala(y, 0.7, float(o["sala"]))
    m = 240                                      # tira o silencio das pontas: o ataque tem de cair na palavra
    n = len(y) // m
    e = np.sqrt((y[:n * m].reshape(n, m) ** 2).mean(1))
    b = np.nonzero(e > e.max() * 10 ** (-42 / 20))[0]
    y = y[max(0, b[0] - 1) * m:min(len(y), (b[-1] + 4) * m)]
    entra, some = int((0.12 if "a" in o else 0.002) * S), min(int(float(o.get("some", 0.06)) * S), len(y) // 2)
    y[:entra] *= np.linspace(0, 1, entra)
    y[-some:] *= np.cos(np.linspace(0, np.pi / 2, some)) ** 2
    if pico(y) / forte(y) > 7:                   # som muito seco ficaria baixo no celular
        k = pico(y) / 7 * 1.6
        y = np.tanh(y / k) * k
    return y / pico(y) * 0.89, float(o.get("v", 0))


def receitas():
    return [x.split("|") for x in (AQUI / "receitas.txt").read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]


def creditos(origem):
    fs, og = ACERVO["freesound"], ACERVO["opengameart"]
    linhas = []
    for nome, us in origem.items():
        q = []
        for u in us:
            if u == "sintese":
                q.append("síntese nossa")
            elif u.startswith("oga:"):
                d = og[u[4:]]
                q.append(f"[{d['titulo']}](https://opengameart.org/content/{urllib.parse.quote(d['arq'].split('/')[0])}), de {d['autor']}")
            else:
                q.append(f"[{fs[u]['titulo'].replace('|', ' ').replace('[', '(').replace(']', ')')}](https://freesound.org/s/{u}/), de {fs[u]['autor']}")
        linhas.append(f"| {nome} | {'; '.join(dict.fromkeys(q))} |")
    return "\n".join(["# De onde vem cada efeito sonoro", "",
                      "Todas as gravações são **CC0**: domínio público, livres para uso comercial, sem crédito obrigatório. O crédito aqui é gentileza.",
                      "A licença de cada uma foi lida na ficha dela: as do Freesound, no acervo [FSD50K](https://zenodo.org/records/4060432)",
                      "(o conjunto é CC BY 4.0, de Fonseca e outros; daqui só saíram arquivos marcados CC0); as do OpenGameArt, na",
                      "[cópia do Zuujis](https://github.com/zuujis-cc0). Todas foram cortadas e tratadas por `extras/sons/montar.py`.", "",
                      "asas, coração, espada, flecha, impacto, passos, suspense, trombeta e vento são síntese nossa (`extras/gerar_sons.py`).", "",
                      "| Som | Origem |", "|---|---|", *linhas, ""])


def principal(so):
    catalogo = RAIZ / "crecrole" / "sons.json"
    cat = json.loads(catalogo.read_text(encoding="utf-8"))
    fichas, origem = {simples(s["nome"]): s for s in cat["sons"]}, {}
    for nome, grupo, toca, camadas, opcoes in receitas():
        if so and simples(nome) not in so:
            continue
        usadas.clear()
        y, volume = montar(camadas, opcoes)
        arq = DESTINO / f"{simples(nome)}.mp3"
        for _ in range(3):                       # o MP3 as vezes devolve um pico maior do que entrou
            rodar(["-f", "f32le", "-ar", S, "-ac", 1, "-i", "pipe:0", "-map_metadata", -1, "-c:a", "libmp3lame", "-q:a", 2, arq], entrada=y.astype(np.float32).tobytes())
            alto = pico(ler_som(arq))
            if alto <= 0.99:
                break
            y = y * 0.93 / alto
        fichas[simples(nome)] = {"nome": nome, "grupo": grupo, "toca": toca, "seg": round(len(y) / S, 1), **({"volume": volume} if volume else {})}
        origem[nome] = list(usadas)
        print(f"{nome}: {len(y) / S:.1f} s")
    ordem = {g: i for i, g in enumerate(cat["grupos"])}
    cat["sons"] = sorted(fichas.values(), key=lambda s: (ordem[s["grupo"]], simples(s["nome"])))
    corpo = ",\n".join("  " + json.dumps(s, ensure_ascii=False) for s in cat["sons"])
    ap = ",\n".join(f"  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in cat["apelidos"].items())
    catalogo.write_text(f'{{\n "grupos": {json.dumps(cat["grupos"], ensure_ascii=False)},\n "sons": [\n{corpo}\n ],\n "apelidos": {{\n{ap}\n }}\n}}\n', encoding="utf-8")
    if not so:
        (AQUI.parent / "CREDITOS-SONS.md").write_text(creditos(origem), encoding="utf-8")


if __name__ == "__main__":
    principal({simples(x) for x in sys.argv[1:]})

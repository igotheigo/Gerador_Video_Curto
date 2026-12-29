"""Mistura do som: narracao, som dos clipes, e musica e efeitos que abaixam sozinhos durante a fala."""
import difflib
import json
import re
import subprocess

import numpy as np

from .config import SONS, SONS_BASICOS, TAXA_SOM
from .ferramentas import Erro, examinar, ffmpeg, gravar_wav, ler_som, motivo
from .roteiro import simples

EXTENSOES = {".mp3", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".webm"}
ALVO_LUFS = -14.0                                # volume que TikTok, YouTube e Instagram usam como referencia
BLOCO = 30 * TAXA_SOM                             # a mistura anda de 30 em 30 segundos: num video longo, tudo de uma vez nao cabe na memoria
NA_FALA = -9.0                                   # dB que a musica e os efeitos perdem enquanto alguem fala


_catalogo = json.loads(SONS_BASICOS.with_suffix(".json").read_text(encoding="utf-8"))
GRUPOS = _catalogo["grupos"]
FICHAS = {simples(s["nome"]): s for s in _catalogo["sons"]}
APELIDOS = {simples(a): simples(n) for a, n in _catalogo["apelidos"].items()}


def sons(apelidos=False):
    """{nome simples: caminho}. Um som enviado pelo Igor substitui o basico de mesmo nome, e ganha de qualquer apelido."""
    achados = {}
    for pasta in (SONS_BASICOS, SONS):
        if pasta.is_dir():
            for p in sorted(pasta.iterdir()):
                if p.suffix.lower() in EXTENSOES:
                    achados[simples(p.stem)] = p
    if apelidos:
        achados = {**{a: achados[n] for a, n in APELIDOS.items() if n in achados}, **achados}
    return achados


def rotulo(nome, caminho):
    """Como mostrar o nome: com os acentos que o Igor escreveu."""
    return ficha(caminho).get("nome", nome) if caminho.parent == SONS_BASICOS else caminho.stem


def ficha(caminho):
    """O que o catalogo diz de um som basico; dos enviados nao ha ficha."""
    return FICHAS.get(simples(caminho.stem), {}) if caminho.parent == SONS_BASICOS else {}


_medidos = {}


def segundos(caminho):
    """Quanto o som dura. Os do catalogo ja vem medidos; os enviados sao medidos uma vez."""
    f = ficha(caminho)
    if f:
        return f["seg"]
    chave = (str(caminho), caminho.stat().st_mtime_ns)
    if chave not in _medidos:
        _medidos[chave] = min(20.0, examinar(caminho)["dur"])
    return _medidos[chave]


def lista():
    """Todos os sons para mostrar: primeiro os enviados, depois os grupos do catalogo."""
    tambem = {}
    for a, n in _catalogo["apelidos"].items():
        tambem.setdefault(simples(n), []).append(a)
    itens = []
    for n, p in sons().items():
        f = ficha(p)
        itens.append({"nome": rotulo(n, p), "basico": p.parent == SONS_BASICOS, "grupo": f.get("grupo", "Enviados"), "toca": f.get("toca", ""),
                      "seg": f.get("seg"), "tambem": tambem.get(n, []) if f else []})
    return sorted(itens, key=lambda s: (GRUPOS.index(s["grupo"]) if s["grupo"] in GRUPOS else -1, simples(s["nome"])))


def parecido(nome, achados):
    """O som que a pessoa talvez quisesse escrever, ou None. `achados` pode ser so uma lista de nomes."""
    perto = difflib.get_close_matches(nome, achados, 1, 0.88)
    if not perto:                                # "passos na areia" -> passos; "galope de cavalo" -> galope
        perto = sorted((n for n in achados if len(n) > 2 and f" {n} " in f" {nome} "), key=len, reverse=True)
    if not perto:                                # "trovoes" -> trovão
        perto = difflib.get_close_matches(nome, [n for n in achados if n[:1] == nome[:1]], 1, 0.72)
    if not perto:
        return None
    p = sons(apelidos=True).get(perto[0])
    return rotulo(simples(p.stem), p) if p else perto[0]


def decibeis(x):
    return 10 ** (x / 20)


def nivelar(x, alvo_db, teto=0.9):
    """Deixa a parte forte do som em alvo_db (dBFS), sem estourar."""
    mono = x if x.ndim == 1 else x.mean(1)
    passo = TAXA_SOM // 20
    n = max(1, len(mono) // passo)
    e = np.sqrt((mono[:n * passo].reshape(n, -1) ** 2).mean(1)) if len(mono) >= passo else np.array([np.sqrt((mono ** 2).mean())])
    forte = np.sqrt((e[e >= np.quantile(e, 0.7)] ** 2).mean())
    if forte < 1e-5:
        return x
    g = min(decibeis(alvo_db) / forte, teto / max(1e-6, np.abs(x).max()))
    return x * g


class Repetida:
    """A musica repetida ate o fim do video, com emendas de 1 segundo, sem estalo. So monta o trecho pedido."""

    def __init__(self, x, n):
        self.x, self.emenda = x, min(TAXA_SOM, len(x) // 4)
        self.inteira = len(x) >= n or self.emenda < 10
        if not self.inteira:
            sobe = np.sqrt(np.linspace(0, 1, self.emenda, dtype=np.float32))[:, None]
            self.volta = x[self.emenda:].copy()
            self.volta[-self.emenda:] = self.volta[-self.emenda:] * sobe[::-1] + x[:self.emenda] * sobe

    def trecho(self, a, b):
        if self.inteira:
            y = self.x[a:b]
            return y.copy() if len(y) == b - a else np.pad(y, ((0, b - a - len(y)), (0, 0)))
        k = np.arange(a, b)
        y = self.volta[(k - self.emenda) % len(self.volta)]
        if a < self.emenda:
            y[:self.emenda - a] = self.x[a:min(b, self.emenda)]
        return y


class Fundo:
    """Volume da musica e dos efeitos: 1 sem fala, e menos durante a fala, com rampas suaves. Guarda 100 valores por segundo."""

    def __init__(self, n, falas, quanto_db):
        self.n, self.db = n, abaixar(n, falas, quanto_db)

    def trecho(self, a, b):
        k = a // (TAXA_SOM // 100)
        parte = self.db[k:b // (TAXA_SOM // 100) + 2]
        return decibeis(np.interp(np.arange(a, b) / (TAXA_SOM // 100), np.arange(k, k + len(parte)), parte)).astype(np.float32)


def abaixar(n, falas, quanto_db, antes=0.18, depois=0.45):
    """Quantos dB o fundo perde em cada centesimo de segundo."""
    passo = TAXA_SOM // 100
    m = n // passo + 2
    fala = np.zeros(m, np.float32)
    for a, b in falas:
        fala[max(0, int((a - antes / 2) * 100)):max(0, int((b + 0.12) * 100) + 1)] = 1
    env, v = np.empty(m, np.float32), fala[0]
    sobe, desce = 1 - np.exp(-1 / (antes * 100 / 2.2)), 1 - np.exp(-1 / (depois * 100 / 2.2))
    for i in range(m):
        v += (fala[i] - v) * (sobe if fala[i] > v else desce)
        env[i] = v
    return env * quanto_db


def ceder(x, inicio, fundo, ataque=0.15, passagem=0.25):
    """Efeito que da lugar a voz. O ataque sai inteiro (a flecha bate forte); o resto segue o volume do fundo."""
    i = int(round(inicio * TAXA_SOM))
    x = x[:max(0, fundo.n - i)]
    if not len(x):
        return x
    g = fundo.trecho(i, i + len(x))
    quanto = np.clip((np.arange(len(g), dtype=np.float32) / TAXA_SOM - ataque) / passagem, 0, 1)
    return x * (g ** quanto)[:, None]


def misturar(saida, dur, falas, efeitos=(), clipes=(), musica=None, volume_musica=0.5):
    """falas = [(wav, inicio, de, ate)], efeitos = [(caminho, inicio)], clipes = [(caminho, inicio, dur, corte)]."""
    n = int(round(dur * TAXA_SOM))
    mix = np.zeros((n, 2), np.float32)
    fundo = Fundo(n, [(a, a + ate - de) for _, a, de, ate in falas], NA_FALA) if musica or efeitos else None

    def somar(x, inicio):
        i = int(round(inicio * TAXA_SOM))
        if i < 0:
            x, i = x[-i:], 0
        x = x[:max(0, n - i)]
        if len(x):
            mix[i:i + len(x)] += x if x.ndim == 2 else x[:, None]

    if musica:
        m = ler_som(musica, 2, maximo=900)
        if not len(m):
            raise Erro("A música escolhida não tem som que eu consiga ler. Escolha outra.")
        m = Repetida(nivelar(m, -31 + 18 * min(1.0, max(0.0, volume_musica))), n)
        for i in range(0, n, BLOCO):
            mix[i:i + BLOCO] = m.trecho(i, min(n, i + BLOCO)) * fundo.trecho(i, min(n, i + BLOCO))[:, None]
        fim = min(n, int(1.6 * TAXA_SOM))
        mix[n - fim:] *= (np.linspace(1, 0, fim, dtype=np.float32) ** 1.4)[:, None]
        comeco = min(n, int(0.25 * TAXA_SOM))
        mix[:comeco] *= np.linspace(0, 1, comeco, dtype=np.float32)[:, None]
    for caminho, inicio, d, corte in clipes:
        x = ler_som(caminho, 2, maximo=corte + d)[int(corte * TAXA_SOM):]
        if len(x):
            x = nivelar(x, -30)
            b = min(len(x) // 2, TAXA_SOM // 20)
            x[:b] *= np.linspace(0, 1, b, dtype=np.float32)[:, None]
            x[-b:] *= np.linspace(1, 0, b, dtype=np.float32)[:, None]
            somar(x, inicio)
    for caminho, inicio in efeitos:
        x = ler_som(caminho, 2, maximo=20)
        if len(x):
            somar(ceder(nivelar(x, -21 + ficha(caminho).get("volume", 0)), inicio, fundo), inicio)
    lidas = {}
    for wav, inicio, de, ate in falas:
        if wav not in lidas:
            lidas = {wav: ler_som(wav)}
        somar(lidas[wav][int(round(de * TAXA_SOM)):int(round(ate * TAXA_SOM))], inicio)
    if max(max(mix[i:i + BLOCO].max(), -mix[i:i + BLOCO].min()) for i in range(0, n, BLOCO)) > 1:
        for i in range(0, n, BLOCO):
            mix[i:i + BLOCO] = np.tanh(mix[i:i + BLOCO] * 0.9) / 0.9
    gravar_wav(saida, mix)
    return acertar_volume(saida)


def medir(caminho):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", str(caminho), "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr.decode("utf-8", "replace"))
    if r.returncode or not m:
        raise Erro("Não consegui medir o volume do som: " + motivo(r.stderr))
    d = json.loads(m[-1])
    return float(d["input_i"]), float(d["input_tp"])


def acertar_volume(caminho):
    """Devolve o filtro do FFmpeg que leva o som ao volume das redes, com limitador nos picos."""
    lufs, _ = medir(caminho)
    if not np.isfinite(lufs) or lufs < -60:
        return "anull"
    return f"volume={min(24.0, ALVO_LUFS - lufs):.2f}dB,aresample=192000,alimiter=limit=0.82:attack=4:release=60:level=0,aresample={TAXA_SOM}"

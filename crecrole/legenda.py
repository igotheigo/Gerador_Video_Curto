"""Legenda com a palavra falada em destaque: poucas palavras por vez, letra grande com contorno."""
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import FONTES
from .roteiro import letras

CORES = {"amarelo": (255, 210, 31), "verde": (76, 240, 130), "laranja": (255, 138, 31), "azul": (64, 214, 255)}
ALTURAS = {"baixo": 0.70, "meio": 0.50}
ALTURAS_DEITADA = {"baixo": 0.87, "meio": 0.50}
# por tela: palavras e letras por vez, tamanho que fica melhor e quanto pode fugir dele
MEDIDAS = {"vertical": (4, 26, 17, 8), "horizontal": (8, 44, 30, 14)}
# palavras que ficam melhor no comeco do grupo seguinte do que penduradas no fim
LIGACAO = set("a o e as os um uma uns umas de da do das dos em no na nos nas ao aos que com por para pra se seu sua "
              "mas ou nao ja so ele ela num numa pelo pela sem sob ate".split())


def limpar(p):
    """Aspas e travessoes ajudam a ler, mas sujam a legenda."""
    return " ".join(p.translate({ord(c): None for c in "\"\u201c\u201d\u00ab\u00bb\u2014\u2013"}).split())


def agrupar(palavras, tela="vertical"):
    """palavras = [(texto, inicio, fim, fala)]. Devolve [{"palavras": [(texto, inicio)], "ini", "fim"}]."""
    itens = [(limpar(t), a, b, f) for t, a, b, f in palavras if limpar(t)]
    frases = []
    for it in itens:
        ant = frases[-1][-1] if frases else None
        if ant is None or ant[0][-1] in ".!?:;\u2026" or it[3] != ant[3] or it[1] - ant[2] > 0.45:
            frases.append([])
        frases[-1].append(it)
    blocos = [b for f in frases for b in _dividir(f, *MEDIDAS[tela])]
    saida = []
    for i, b in enumerate(blocos):
        fim = b[-1][2] + 0.35
        if i + 1 < len(blocos):
            fim = min(fim, blocos[i + 1][0][1])
        saida.append({"palavras": [[t, round(a, 3)] for t, a, _, _ in b], "ini": round(b[0][1], 3), "fim": round(fim, 3)})
    return saida


def _dividir(frase, max_palavras, max_letras, bom, folga):
    """Divide a frase em pedacos de tamanho parecido, sem palavra solta nem "o", "de", "que" pendurado no fim."""
    n = len(frase)
    custo, volta = [0.0] + [1e9] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(max(0, j - max_palavras), j):
            ps = [x[0] for x in frase[i:j]]
            tam = sum(map(len, ps)) + len(ps) - 1
            if tam > max_letras and len(ps) > 1:
                continue
            c = custo[i] + 1 + ((tam - bom) / folga) ** 2 * (1 if tam > bom else 0.55)
            if len(ps) == 1 and n > 1:
                c += 0.9
            if j < n and letras(ps[-1]) in LIGACAO and ps[-1][-1].isalnum():
                c += 1.6
            c += 0.7 * sum(p[-1] == "," for p in ps[:-1]) - 0.5 * (ps[-1][-1] == ",")
            if c < custo[j]:
                custo[j], volta[j] = c, i
    partes, j = [], n
    while j:
        partes.insert(0, frase[volta[j]:j])
        j = volta[j]
    return partes


@lru_cache(maxsize=8)
def _fonte(px):
    return ImageFont.truetype(str(FONTES / "Montserrat-ExtraBold.ttf"), px)


class Legenda:
    """Prepara uma figura por palavra destacada e cola a certa em cada quadro."""

    def __init__(self, grupos, w, h, cor="amarelo", posicao="baixo", maiusculas=False):
        self.w, self.h = w, h
        self.cor = CORES.get(cor, CORES["amarelo"])
        lugares = ALTURAS_DEITADA if w > h else ALTURAS
        self.y = lugares.get(posicao, lugares["baixo"])
        self.grupos = grupos
        self.maius = maiusculas
        self._figuras = {}

    def _montar(self, g):
        """Quebra em linhas e devolve (linhas, fonte). linha = [(texto, x, indice)] com a largura total."""
        textos = [t.upper() if self.maius else t for t, _ in g["palavras"]]
        px, cabe = (round(self.h * 0.062), self.w * 0.8) if self.w > self.h else (round(self.w * 0.092), self.w * 0.86)
        while True:
            f = _fonte(px)
            espaco = f.getlength(" ")
            larg = [f.getlength(t) for t in textos]
            if max(larg) <= cabe or px < 12:
                break
            px = int(px * min(0.97, cabe / max(larg)))
        total = sum(larg) + espaco * (len(larg) - 1)
        quebra = len(textos)
        if total > cabe:                               # duas linhas com larguras parecidas
            quebra = min(range(1, len(textos)), key=lambda k: max(
                sum(larg[:k]) + espaco * (k - 1), sum(larg[k:]) + espaco * (len(larg) - k - 1)))
        linhas = []
        for idx in (range(quebra), range(quebra, len(textos))):
            x, linha = 0.0, []
            for i in idx:
                linha.append((textos[i], x, i))
                x += larg[i] + espaco
            if linha:
                linhas.append((linha, x - espaco))
        return linhas, f, px

    def _figura(self, gi, ativa):
        if (gi, ativa) not in self._figuras:
            linhas, f, px = self._montar(self.grupos[gi])
            contorno, sombra = max(2, round(px * 0.1)), max(1, round(px * 0.055))
            passo, borda = round(px * 1.12), contorno + 3 * sombra + 2
            maior = max(larg for _, larg in linhas)
            W, H = int(maior + 2 * borda + 1), passo * len(linhas) + 2 * borda
            base, cheio = Image.new("L", (W, H)), Image.new("RGBA", (W, H))
            db, dc = ImageDraw.Draw(base), ImageDraw.Draw(cheio)
            alto, _ = f.getmetrics()
            for n, (linha, larg) in enumerate(linhas):
                x0, y = (W - larg) / 2, borda + n * passo + round(px * 0.94)
                for t, x, _ in linha:
                    db.text((x0 + x, y), t, 255, f, "ls", stroke_width=contorno)
                for t, x, i in linha:
                    dc.text((x0 + x, y), t, (*(self.cor if i == ativa else (255, 255, 255)), 255), f, "ls")
            contornado = np.asarray(base, np.float32) / 255
            esc = cv2.GaussianBlur(np.roll(contornado, sombra * 2, 0), (0, 0), sombra * 1.6) * 0.55
            letra = np.asarray(cheio, np.float32)
            al = letra[..., 3:] / 255
            fundo = np.maximum(contornado, esc)[..., None]
            alfa = al + fundo * (1 - al)
            self._figuras[gi, ativa] = (letra[..., 2::-1] * al, 1 - alfa)      # cor ja multiplicada (BGR) e o que sobra do fundo
        return self._figuras[gi, ativa]

    def colar(self, quadro, t):
        for gi, g in enumerate(self.grupos):
            if g["ini"] - 0.02 <= t < g["fim"]:
                ativa = max((i for i, p in enumerate(g["palavras"]) if p[1] - 0.02 <= t), default=0)
                cor, resta = self._figura(gi, ativa)
                fh, fw = resta.shape[:2]
                y0 = min(max(0, round(self.h * self.y - fh / 2)), max(0, self.h - fh))
                x0 = max(0, (self.w - fw) // 2)
                fh, fw = min(fh, self.h - y0), min(fw, self.w - x0)
                area = quadro[y0:y0 + fh, x0:x0 + fw]
                area[:] = np.clip(area * resta[:fh, :fw] + cor[:fh, :fw] + 0.5, 0, 255).astype(np.uint8)
                return

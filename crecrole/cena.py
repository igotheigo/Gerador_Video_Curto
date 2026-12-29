"""Monta uma cena (sem som): imagem, poses, fundo + personagem ou clipe, com camera, tremor e legenda.

Cada cena vira um .mp4 proprio, todos com os mesmos ajustes, e depois sao emendados sem recomprimir.
"""
import math
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import movimento as mv
from .config import FONTES
from .ferramentas import Erro, examinar, ffmpeg, gravando, motivo
from .legenda import Legenda


def abrir(caminho, alfa=False):
    img = cv2.imread(str(caminho), cv2.IMREAD_UNCHANGED if alfa else cv2.IMREAD_COLOR)
    if img is None:
        raise Erro("não consegui abrir uma das imagens. Se você trocou o arquivo agora, é só gerar de novo.")
    if alfa:
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        if img.shape[2] == 3:
            img = np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
    return img


class Plano:
    """Uma imagem que cobre a tela inteira, com camera e tremor aplicados numa conta so (sem perder nitidez)."""

    def __init__(self, img, w, h, foco=(0.5, 0.5), folga=1.0, zoom_max=1.22):
        self.w, self.h, self.foco = w, h, foco
        self.base = max(w / img.shape[1], h / img.shape[0])
        self.larga = img.shape[1] * self.base / w
        self.folga = folga
        reduz = self.base * folga * zoom_max
        if reduz < 0.9:                                # imagem muito maior que a tela: reduz antes, com media
            img = cv2.resize(img, None, fx=reduz, fy=reduz, interpolation=cv2.INTER_AREA)
            self.base /= reduz
        self.img = img

    def matriz(self, zoom, fx=None, tremor=(0, 0, 0), fy=None):
        ih, iw = self.img.shape[:2]
        s = self.base * self.folga * zoom
        vw, vh = self.w / s, self.h / s
        fx = self.foco[0] if fx is None else fx
        fy = self.foco[1] if fy is None else fy
        cx = vw / 2 + (iw - vw) * min(1, max(0, fx))
        cy = vh / 2 + (ih - vh) * min(1, max(0, fy))
        if self.folga > 1:                             # deixa sobra dos dois lados para o tremor
            m = (1 - 1 / self.folga) / 2
            cx = min(max(cx, vw / 2 + iw * m * 0.98), iw - vw / 2 - iw * m * 0.98) if iw - vw > 2 * iw * m * 0.98 else iw / 2
            cy = min(max(cy, vh / 2 + ih * m * 0.98), ih - vh / 2 - ih * m * 0.98) if ih - vh > 2 * ih * m * 0.98 else ih / 2
        return montar_matriz(s, s, tremor[2], cx, cy, self.w / 2 + tremor[0], self.h / 2 + tremor[1])

    def quadro(self, M):
        return cv2.warpAffine(self.img, M, (self.w, self.h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def montar_matriz(sx, sy, graus, cx, cy, px, py):
    """Leva o ponto (cx, cy) da imagem para (px, py) da tela, com escala e giro em volta dele."""
    a = math.radians(graus)
    c, s = math.cos(a), math.sin(a)
    A = np.array([[c * sx, -s * sy], [s * sx, c * sy]])
    return np.hstack([A, (np.array([px, py]) - A @ np.array([cx, cy]))[:, None]])


class Boneco:
    """Personagem recortado (com transparencia), colado por cima do fundo."""

    def __init__(self, img, altura_px):
        self.k = altura_px / img.shape[0]
        reduz = self.k * 1.3
        if reduz < 0.9:
            f = img.astype(np.float32)
            f[..., :3] *= f[..., 3:] / 255             # media com a cor multiplicada: sem franja clara na borda
            f = cv2.resize(f, None, fx=reduz, fy=reduz, interpolation=cv2.INTER_AREA)
            self.k /= reduz
            self.img = np.clip(f + 0.5, 0, 255).astype(np.uint8)
        else:
            f = img.astype(np.float32)
            f[..., :3] *= f[..., 3:] / 255
            self.img = np.clip(f + 0.5, 0, 255).astype(np.uint8)
        self.larg_px, self.alt_px = self.img.shape[1] * self.k, self.img.shape[0] * self.k

    def colar(self, quadro, px, py, ex, ey, giro, espelhar):
        h, w = self.img.shape[:2]
        M = montar_matriz((-1 if espelhar else 1) * self.k * ex, self.k * ey, giro, w / 2, h, px, py)
        cantos = M @ np.array([[0, w, w, 0], [0, 0, h, h], [1, 1, 1, 1]])
        x0, y0 = np.floor(cantos.min(1)).astype(int) - 1
        x1, y1 = np.ceil(cantos.max(1)).astype(int) + 1
        H, W = quadro.shape[:2]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        if x1 <= x0 or y1 <= y0:
            return
        M[:, 2] -= (x0, y0)
        f = cv2.warpAffine(self.img, M, (int(x1 - x0), int(y1 - y0)), flags=cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        area = quadro[y0:y1, x0:x1]
        resta = cv2.merge([255 - f[..., 3]] * 3)
        area[:] = cv2.add(cv2.multiply(area, resta, scale=1 / 255), f[..., :3])


def sombra(quadro, px, py, raio, forca):
    """Sombra macia no chao, embaixo do personagem."""
    rx, ry = max(2, int(raio)), max(2, int(raio * 0.17))
    H, W = quadro.shape[:2]
    x0, x1, y0, y1 = max(0, int(px) - rx), min(W, int(px) + rx), max(0, int(py) - ry), min(H, int(py) + ry)
    if x1 <= x0 or y1 <= y0 or forca <= 0.01:
        return
    yy, xx = np.ogrid[y0:y1, x0:x1]
    d = ((xx - px) / rx) ** 2 + ((yy - py) / ry) ** 2
    luz = 1 - forca * np.clip(1 - d, 0, 1) ** 1.4
    area = quadro[y0:y1, x0:x1]
    area[:] = (area * luz[..., None]).astype(np.uint8)


class Clipe:
    """Le um video ja cortado para a tela, no tempo da cena. Clipe curto fica um pouco mais lento e congela no fim."""

    LENTO = 1.6

    def __init__(self, caminho, w, h, fps, quadros, foco, folga, inicio=0.0):
        info = examinar(caminho)
        if not info["video"] or info["dur"] <= 0:
            raise Erro("Esse arquivo não tem imagem de vídeo que eu consiga abrir.")
        inicio = min(max(0.0, inicio), max(0.0, info["dur"] - 0.5))
        dur = quadros / fps
        estica = min(self.LENTO, max(1.0, dur / max(0.1, info["dur"] - inicio)))
        self.w, self.h = 2 * round(w * folga / 2), 2 * round(h * folga / 2)
        W, H, fx, fy = self.w, self.h, min(1, max(0, foco[0])), min(1, max(0, foco[1]))
        filtro = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=bicubic,"
                  f"crop={W}:{H}:(iw-{W})*{fx:.4f}:(ih-{H})*{fy:.4f},setsar=1,setpts=(PTS-STARTPTS)*{estica:.5f},fps={fps}")
        self.p = subprocess.Popen(
            [ffmpeg(), "-hide_banner", "-nostdin", "-loglevel", "error", "-threads", "2", "-ss", f"{inicio:.3f}", "-i", str(caminho), "-an",
             "-sn", "-vf", filtro, "-frames:v", str(quadros), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.atual = None

    def proximo(self):
        n = self.w * self.h * 3
        b = self.p.stdout.read(n)
        if len(b) == n:
            self.atual = np.frombuffer(b, np.uint8).reshape(self.h, self.w, 3)
        elif self.atual is None:
            raise Erro("Não consegui ler os quadros desse vídeo: " + motivo(self.p.stderr.read()))
        return self.atual

    def fechar(self):
        self.p.kill()
        self.p.communicate()


class Gravador:
    def __init__(self, saida, e):
        self.p = subprocess.Popen(
            [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
             "-s", f"{e['w']}x{e['h']}", "-r", str(e["fps"]), "-i", "-",
             "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
             "-c:v", "libx264", "-preset", e["preset"], "-crf", str(e["crf"]), "-profile:v", "high", "-bf", "2",
             "-g", str(e["fps"] * 2), "-threads", str(e.get("fios", 1)), "-colorspace", "bt709", "-color_primaries", "bt709",
             "-color_trc", "bt709", "-video_track_timescale", "30000", str(saida)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    def gravar(self, quadro):
        try:
            self.p.stdin.write(memoryview(np.ascontiguousarray(quadro)))
        except BrokenPipeError:
            raise Erro("O FFmpeg parou no meio da cena: " + motivo(self.p.stderr.read())) from None

    def fechar(self):
        self.p.stdin.close()
        erro = self.p.stderr.read()
        if self.p.wait():
            raise Erro("O FFmpeg não conseguiu gravar a cena: " + motivo(erro))


def cartao(w, h, numero):
    """Cena ainda sem imagem: um cartao simples, para a previa ja mostrar o ritmo."""
    y = np.linspace(0, 1, h)[:, None, None]
    img = (np.array([92, 70, 38]) * (1 - y) + np.array([48, 40, 24]) * y).repeat(w, 1).astype(np.uint8)
    p = Image.fromarray(img)
    d = ImageDraw.Draw(p)
    f, lado = str(FONTES / "Montserrat-ExtraBold.ttf"), min(w, h)
    d.text((w / 2, h * 0.40), str(numero), (255, 255, 255), ImageFont.truetype(f, int(lado * 0.34)), "mm")
    d.text((w / 2, h * (0.53 if h > w else 0.63)), "sem imagem ainda", (200, 206, 214), ImageFont.truetype(f, int(lado * 0.055)), "mm")
    return np.asarray(p)[..., ::-1].copy()


def montar(e):
    """e = pedido da cena (dict). Grava e["saida"] com exatamente e["quadros"] quadros."""
    cv2.setNumThreads(1)
    w, h, fps, n = e["w"], e["h"], e["fps"], e["quadros"]
    dur, tipo = n / fps, e["tipo"]
    tremores = [tuple(x) for x in e.get("tremores", [])]
    folga = mv.folga_tremor(tremores, w, h)
    foco = e.get("foco") or (0.5, 0.5)
    leg = Legenda(e["grupos"], w, h, **e.get("estilo", {})) if e.get("grupos") else None
    clipe = planos = None
    bonecos = []
    if tipo == "clipe":
        clipe = Clipe(e["clipe"], w, h, fps, n, foco, folga, e.get("inicio", 0.0))
    elif tipo == "vazia":
        planos = [Plano(cartao(w, h, e["numero"]), w, h)]
    elif tipo == "camadas":
        planos = [Plano(abrir(e["fundo"]) if e.get("fundo") else cartao_fundo(w, h), w, h, foco, folga, 1.1)]
        p = e["personagem"]
        bonecos = [Boneco(abrir(x, True), h * p["tam"]) for x in e["imagens"]]
    else:
        planos = [Plano(abrir(x), w, h, foco, folga) for x in e["imagens"]]
    trocas = mv.quando_trocar(len(e.get("imagens", [])), dur, e.get("trocas", ()))
    qual_camera = "parada" if tipo == "vazia" else mv.escolher_camera(e.get("camera", "auto"), e["indice"], planos[0].larga if planos else 1)
    with gravando(e["saida"]) as tmp:
        g = Gravador(tmp, e)
        try:
            for k in range(n):
                t = k / fps
                u = t / dur
                tr = mv.tremor(t, tremores, min(w, h), e["indice"]) if tremores else (0, 0, 0)
                if clipe:
                    q = clipe.proximo()
                    if tremores:
                        M = montar_matriz(1, 1, tr[2], clipe.w / 2, clipe.h / 2, w / 2 + tr[0], h / 2 + tr[1])
                        q = cv2.warpAffine(q, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
                    else:
                        q = q.copy()
                else:
                    i, faz = mv.pose_em(t, len(e.get("imagens", [])), trocas, e.get("repetir", 0)) if e.get("imagens") else (0, 9)
                    pl = planos[0 if tipo == "camadas" else i] if planos else None
                    zoom, fx = mv.camera(qual_camera, u, pl.larga)
                    if fx is not None:
                        fx = min(1, max(0, fx + foco[0] - 0.5))
                    if tipo == "camadas":
                        zoom = 1 + (zoom - 1) * 0.5              # o fundo anda menos que o personagem: da profundidade
                    elif len(planos) > 1:
                        zoom *= 1 + 0.05 * math.exp(-max(0, faz) / 0.09)     # tranco a cada pose nova
                    q = pl.quadro(pl.matriz(zoom, fx, tr))
                    if bonecos:
                        colar_personagem(q, bonecos, i, faz, e["personagem"], t, dur, tr, w, h)
                if leg:
                    leg.colar(q, t)
                g.gravar(q)
            g.fechar()
        except BaseException:
            g.p.kill()
            g.p.communicate()
            raise
        finally:
            if clipe:
                clipe.fechar()
    return str(e["saida"])


def cartao_fundo(w, h):
    y = np.linspace(0, 1, h)[:, None, None]
    return (np.array([205, 188, 160]) * (1 - y) + np.array([120, 160, 205]) * y).repeat(w, 1).astype(np.uint8)


def colar_personagem(q, bonecos, i, faz, p, t, dur, tr, w, h):
    m = mv.personagem(p.get("mov", "respira"), t, dur)
    b = bonecos[min(i, len(bonecos) - 1)]
    tranco = 1 + (0.04 * math.exp(-max(0, faz) / 0.08) if len(bonecos) > 1 else 0)
    px = (p["x"] + m["dx"]) * w + tr[0]
    chao = p["y"] * h + tr[1]
    py = chao + m["dy"] * h
    raio = b.larg_px * 0.5 * m["ex"] * (0.75 + 0.25 * m["chao"])
    centro = px
    if abs(m["giro"]) > 12:                       # caindo: o corpo deita em volta de onde estava, e a sombra acompanha
        deita = math.sin(math.radians(m["giro"]))
        px -= deita * b.alt_px * 0.5
        raio = raio * (1 - abs(deita)) + b.alt_px * 0.5 * abs(deita)
        py -= abs(deita) * b.larg_px * 0.32
    if p.get("sombra", True) and m["chao"] > 0:
        sombra(q, centro, chao, raio, 0.42 * m["chao"])
    b.colar(q, px, py, m["ex"] * tranco, m["ey"] * tranco, m["giro"] + tr[2], p.get("espelhar", False))

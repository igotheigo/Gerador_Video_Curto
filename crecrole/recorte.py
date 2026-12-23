"""Separa o personagem do fundo (modelo IS-Net) e limpa a borda."""
import cv2
import numpy as np

from . import modelos
from .config import CPUS
from .ferramentas import Erro, gravando

LADO_MAX = 2000


def ja_recortada(img):
    """PNG que ja veio com transparencia de verdade nao precisa de recorte."""
    return img.ndim == 3 and img.shape[2] == 4 and (img[..., 3] < 20).mean() > 0.03


def recortar(entrada, saida):
    img = cv2.imread(str(entrada), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise Erro("Não consegui abrir a imagem do personagem.")
    k = LADO_MAX / max(img.shape[:2])
    if k < 1:
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    if ja_recortada(img):
        cor, alfa = img[..., :3], img[..., 3].astype(np.float32) / 255
    else:
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        cor = img[..., :3]
        alfa = sem_ciscos(np.clip((mascara(cor) - 0.12) / 0.76, 0, 1))
        cor = limpar_borda(cor, alfa)
    if alfa.max() < 0.5 or (alfa > 0.5).mean() < 0.002:
        raise Erro("Não achei um personagem nessa imagem. Tente uma com o personagem inteiro sobre um fundo liso.")
    ys, xs = np.flatnonzero((alfa > 0.05).any(1)), np.flatnonzero((alfa > 0.05).any(0))
    fatia = slice(ys[0], ys[-1] + 1), slice(xs[0], xs[-1] + 1)      # apara: a altura do arquivo = altura do personagem
    final = np.dstack([cor[fatia], np.clip(alfa[fatia] * 255 + 0.5, 0, 255).astype(np.uint8)])
    with gravando(saida) as tmp:
        cv2.imwrite(str(tmp), final, [cv2.IMWRITE_PNG_COMPRESSION, 3])


def mascara(cor):
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads = CPUS
    o.enable_cpu_mem_arena = False                 # 1,4 GB em vez de 2,4 GB, no mesmo tempo
    o.enable_mem_pattern = False
    o.log_severity_level = 3
    s = ort.InferenceSession(str(modelos.pasta("recorte") / "isnet-general-use.onnx"), o, providers=["CPUExecutionProvider"])
    x = cv2.resize(cor, (1024, 1024), interpolation=cv2.INTER_AREA)[..., ::-1].astype(np.float32)
    x = (x / max(1.0, x.max()) - 0.5).transpose(2, 0, 1)[None]
    m = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    m = (m - m.min()) / max(1e-6, m.max() - m.min())
    return cv2.resize(m, (cor.shape[1], cor.shape[0]), interpolation=cv2.INTER_CUBIC).clip(0, 1)


def sem_ciscos(alfa):
    """Tira pedacinhos soltos (letras, manchas) menores que 1,5% do personagem."""
    n, rot, info, _ = cv2.connectedComponentsWithStats((alfa > 0.35).astype(np.uint8), connectivity=8)
    if n <= 2:
        return alfa
    areas = info[:, cv2.CC_STAT_AREA].copy()
    areas[0] = 0
    pequenos = np.flatnonzero(areas < 0.015 * areas.max())
    fora = np.isin(rot, pequenos[pequenos > 0]).astype(np.uint8)
    return alfa * (1 - cv2.dilate(fora, np.ones((9, 9), np.uint8)))


def limpar_borda(cor, alfa):
    """Na borda meio transparente a cor vem misturada com o fundo antigo; puxa a cor de dentro do personagem."""
    dentro = (alfa > 0.97).astype(np.float32)
    k = max(3, round(max(alfa.shape) / 160)) | 1
    peso = cv2.blur(dentro, (k, k))
    media = cv2.blur(cor.astype(np.float32) * dentro[..., None], (k, k)) / np.maximum(peso, 1e-4)[..., None]
    mistura = np.where(peso > 0.01, 1 - np.clip((alfa - 0.6) / 0.37, 0, 1), 0)[..., None]
    return np.clip(cor * (1 - mistura) + media * mistura + 0.5, 0, 255).astype(np.uint8)

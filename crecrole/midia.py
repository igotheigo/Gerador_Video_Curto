"""Recebe os arquivos enviados: confere pelo conteudo (nao pelo nome), padroniza e faz a miniatura."""
import re
import secrets
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .ferramentas import Erro, examinar, gravando, rodar

LADO_MAX = 2600
IMAGENS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".avif", ".jfif", ".tif", ".tiff"}
AUDIOS = {".mp3", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".amr", ".3gp", ".wma"}


def novo_nome(ext):
    return secrets.token_hex(5) + ext


def nome_original(nome):
    nome = re.sub(r"[\x00-\x1f\x7f]", "", (nome or "").replace("\\", "/").rsplit("/", 1)[-1]).strip()
    return nome[:120] or "arquivo"


def receber_visual(tmp, nome, pasta):
    """Imagem ou video. Devolve a ficha do arquivo, com "tipo": "imagem" ou "clipe"."""
    pasta, nome = Path(pasta), nome_original(nome)
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(tmp) as img:
            parada = getattr(img, "n_frames", 1) == 1 or Path(nome).suffix.lower() in IMAGENS - {".gif", ".webp"}
            if parada:
                return _imagem(img, nome, pasta)
    except UnidentifiedImageError:
        pass
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise Erro(f"Não consegui abrir a imagem “{nome}”. Ela pode estar corrompida ou ser grande demais.") from e
    return _clipe(tmp, nome, pasta)


def _imagem(img, nome, pasta):
    img = ImageOps.exif_transpose(img)
    alfa = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    img = img.convert("RGBA" if alfa else "RGB")
    if alfa and img.getextrema()[3][0] > 250:
        img, alfa = img.convert("RGB"), False
    if min(img.size) < 64:
        raise Erro(f"A imagem “{nome}” é pequena demais ({img.width}×{img.height}).")
    img.thumbnail((LADO_MAX, LADO_MAX), Image.Resampling.LANCZOS)
    arq = novo_nome(".png" if alfa else ".jpg")
    with gravando(pasta / arq) as t:
        img.save(t, **({"compress_level": 3} if alfa else {"quality": 95, "subsampling": 0}))
    miniatura(img, pasta / arq)
    return {"tipo": "imagem", "arq": arq, "nome": nome, "w": img.width, "h": img.height, "alfa": alfa}


def miniatura(img, arquivo):
    m = img.copy()
    m.thumbnail((480, 640), Image.Resampling.LANCZOS)
    arquivo = Path(arquivo)
    if m.mode == "RGBA":
        with gravando(arquivo.with_name(arquivo.name + ".mini.webp")) as t:
            m.save(t, quality=82)
    else:
        with gravando(arquivo.with_name(arquivo.name + ".mini.webp")) as t:
            m.convert("RGB").save(t, quality=80)


def _clipe(tmp, nome, pasta):
    info = examinar(tmp)
    if not info["video"] or info["dur"] < 0.2:
        raise Erro(f"“{nome}” não é uma imagem nem um vídeo que eu consiga abrir. Use PNG, JPG, WEBP ou MP4.")
    ext = Path(nome).suffix.lower()
    arq = novo_nome(ext if re.fullmatch(r"\.(mp4|webm|mov|mkv|m4v|gif)", ext) else ".mp4")
    with gravando(pasta / arq) as t:
        Path(tmp).replace(t)
    quadro = pasta / (arq + ".quadro.png")
    rodar(["-ss", f"{min(0.6, info['dur'] / 3):.2f}", "-i", pasta / arq, "-frames:v", 1, quadro], limite=60)
    if not quadro.exists():
        (pasta / arq).unlink()
        raise Erro(f"Não consegui ler os quadros do vídeo “{nome}”.")
    with Image.open(quadro) as img:
        miniatura(img.convert("RGB"), pasta / arq)
    quadro.unlink()
    return {"tipo": "clipe", "arq": arq, "nome": nome, "w": info["w"], "h": info["h"], "dur": round(info["dur"], 2),
            "audio": info["audio"]}


def receber_som(tmp, nome, pasta, maximo=900):
    pasta, nome = Path(pasta), nome_original(nome)
    info = examinar(tmp)
    if not info["audio"]:
        raise Erro(f"“{nome}” não tem som que eu consiga abrir. Use MP3, WAV, M4A ou OGG.")
    ext = Path(nome).suffix.lower()
    arq = novo_nome(ext if ext in AUDIOS | {".mp4", ".webm"} else ".audio")
    pasta.mkdir(parents=True, exist_ok=True)
    with gravando(pasta / arq) as t:
        Path(tmp).replace(t)
    if not info["dur"]:                               # gravacao do navegador (webm) vem sem duracao
        from .config import TAXA_SOM
        from .ferramentas import ler_som
        info["dur"] = len(ler_som(pasta / arq, maximo=maximo)) / TAXA_SOM
    return {"arq": arq, "nome": nome, "dur": round(info["dur"], 2)}


def apagar(pasta, arq):
    """Apaga o arquivo e o que foi derivado dele (miniatura, recorte)."""
    if arq and re.fullmatch(r"[0-9a-f]{10}\.[a-z0-9]{2,5}", arq):
        for p in Path(pasta).glob(arq + "*"):
            p.unlink(missing_ok=True)


def recorte_de(pasta, ficha):
    """Arquivo do personagem ja recortado (existe quando o recorte terminou)."""
    return Path(pasta) / (ficha["arq"] + ".recorte.png")

"""FFmpeg (o que vem no pacote imageio-ffmpeg), leitura de som e gravacao segura de arquivos."""
import json
import os
import re
import subprocess
import sys
import tempfile
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

from .config import TAXA_SOM


class Erro(Exception):
    """Erro com texto pronto para mostrar na tela."""


class NaoAchei(Erro):
    """O que foi pedido nao existe (a tela recebe 404)."""


class Conflito(Erro):
    """Precisa de uma decisao da pessoa antes de seguir (a tela recebe 409, com os dados para decidir)."""

    def __init__(self, texto, **dados):
        super().__init__(texto)
        self.dados = dados


@lru_cache(maxsize=1)
def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def rodar(args, entrada=None, limite=600):
    """Roda o ffmpeg; em erro, levanta Erro com a ultima linha util."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-y", *map(str, args)], input=entrada,
                       stdin=None if entrada is not None else subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=limite)
    if r.returncode:
        raise Erro(motivo(r.stderr))
    return r


def motivo(stderr):
    linhas = [x.strip() for x in stderr.decode("utf-8", "replace").splitlines() if x.strip()]
    uteis = [x for x in linhas if re.search(r"rror|nvalid|not found|No such|Unknown|failed", x)]
    return (uteis or linhas or ["o FFmpeg falhou sem dizer o motivo"])[-1][:300]


def examinar(caminho):
    """Le o que ha no arquivo: {"video", "audio", "dur", "w", "h", "fps", "imagem"}."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", str(caminho)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    t = r.stderr.decode("utf-8", "replace")
    info = {"video": False, "audio": bool(re.search(r"Stream #.*Audio:", t)), "dur": 0.0, "w": 0, "h": 0, "fps": 0.0}
    m = re.search(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)", t)
    if m:
        info["dur"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    m = re.search(r"Stream #[^\n]*Video: (?!.*attached pic)([^\n]*)", t)
    if m:
        d = re.search(r"\b(\d{2,5})x(\d{2,5})\b", m[1])
        if d:
            info.update(video=True, w=int(d[1]), h=int(d[2]))
            f = re.search(r"([\d.]+) fps", m[1])
            info["fps"] = float(f[1]) if f else 0.0
            giro = re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees", t)
            if giro and round(abs(float(giro[1]))) % 180 == 90:
                info["w"], info["h"] = info["h"], info["w"]
    return info


def ler_som(caminho, canais=1, taxa=TAXA_SOM, filtros=None, maximo=None):
    """Decodifica qualquer formato para float32 no formato (amostras,) ou (amostras, canais)."""
    args = ["-i", caminho, "-vn"]
    if maximo:
        args = ["-t", maximo, *args]
    if filtros:
        args += ["-af", filtros]
    r = rodar([*args, "-f", "f32le", "-ac", canais, "-ar", taxa, "-"])
    x = np.frombuffer(r.stdout, np.float32)
    return x.reshape(-1, canais).copy() if canais > 1 else x.copy()


def gravar_wav(caminho, x, taxa=TAXA_SOM):
    x = np.asarray(x, np.float32)
    canais = 1 if x.ndim == 1 else x.shape[1]
    with gravando(caminho) as tmp, wave.open(str(tmp), "wb") as w:
        w.setnchannels(canais)
        w.setsampwidth(2)
        w.setframerate(taxa)
        for i in range(0, len(x), 60 * taxa):                 # um minuto por vez: video longo nao dobra a memoria
            w.writeframes((np.clip(x[i:i + 60 * taxa], -1, 1) * 32767).astype("<i2").tobytes())


def ler_wav(caminho):
    with wave.open(str(caminho), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        return (x.reshape(-1, w.getnchannels()) if w.getnchannels() > 1 else x), w.getframerate()


class gravando:
    """Escreve num arquivo temporario ao lado e so troca no fim: nunca fica arquivo pela metade."""

    def __init__(self, caminho, modo=0o644):
        self.fim, self.modo = Path(caminho), modo

    def __enter__(self):
        self.fim.parent.mkdir(parents=True, exist_ok=True)
        fd, nome = tempfile.mkstemp(dir=self.fim.parent, prefix=".tmp-", suffix=self.fim.suffix)
        os.close(fd)
        self.tmp = Path(nome)
        return self.tmp

    def __exit__(self, tipo, *_):
        if tipo is None:
            os.chmod(self.tmp, self.modo)
            os.replace(self.tmp, self.fim)
        else:
            self.tmp.unlink(missing_ok=True)


def gravar_json(caminho, dados, modo=0o644):
    with gravando(caminho, modo) as tmp:
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def ler_json(caminho, padrao=None):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return padrao


def avisar(**dados):
    """Progresso do trabalho: uma linha JSON na saida, lida pelo servidor (escrita de uma vez so)."""
    os.write(sys.stdout.fileno(), (json.dumps(dados, ensure_ascii=False) + "\n").encode())

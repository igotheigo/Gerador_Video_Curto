"""Caminhos, limites e formatos do Crecrole. Tudo que muda por ambiente vem de variaveis."""
import os
from pathlib import Path

os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")    # o onnxruntime manda dados de uso para a Microsoft se ninguem desligar

VERSAO = "1.3.0"

DADOS = Path(os.environ.get("CRECROLE_DADOS", "/data"))
HISTORIAS = DADOS / "historias"
MUSICAS = DADOS / "musicas"
SONS = DADOS / "sons"
MODELOS = DADOS / "modelos"
AMOSTRAS = DADOS / "amostras"
CONTAS = DADOS / "contas"

AQUI = Path(__file__).resolve().parent
SONS_BASICOS = AQUI / "sons"
FONTES = AQUI / "fontes"
ESTATICO = AQUI / "static"

# Quantas cenas sao montadas ao mesmo tempo (o compose limita o container a 4 vCPUs).
CPUS = max(1, int(os.environ.get("CRECROLE_CPUS", "0") or 0) or min(4, os.cpu_count() or 1))

TAXA_SOM = 48000

# largura, altura, quadros por segundo, qualidade e velocidade do x264
FORMATOS = {
    "final": {"w": 1080, "h": 1920, "fps": 30, "crf": 19, "preset": "veryfast"},
    "previa": {"w": 432, "h": 768, "fps": 15, "crf": 28, "preset": "ultrafast"},
}

MAX_CENAS = 80
MAX_ROTEIRO = 20000
MAX_ARQUIVO = 600 * 1024 * 1024
MINIMO_TIKTOK = 61.0


def criar_pastas():
    for p in (HISTORIAS, MUSICAS, SONS, MODELOS, AMOSTRAS):
        p.mkdir(parents=True, exist_ok=True)
    CONTAS.mkdir(mode=0o700, exist_ok=True)

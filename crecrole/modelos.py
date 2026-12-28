"""Modelos que so sao baixados quando alguem precisa deles (ficam em /data/modelos).

Todos vem de "releases" do GitHub, com o resumo sha256 conferido antes de usar. Por isso pode vir de uma copia: o arquivo e sempre o mesmo.
"""
import hashlib
import shutil
import tarfile
import urllib.error
import urllib.request

from .config import MODELOS
from .ferramentas import Erro, avisar

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
CATALOGO = {
    "voz": {
        "nome": "vozes do servidor (Kokoro)", "mb": 126,
        # O sherpa-onnx trocou o arquivo dele em 26/12/2026. As copias guardam o original, que e o testado aqui.
        "url": ("https://github.com/wildflowerwildflower/kokoro-voice-mirror/releases/download/kokoro-int8-multi-lang-v1_0/kokoro-int8-multi-lang-v1_0.tar.bz2",
                "https://github.com/maxandroid24/TTS-models/releases/download/v1.0.0/kokoro-int8-multi-lang-v1_0.tar.bz2",
                SHERPA + "tts-models/kokoro-int8-multi-lang-v1_0.tar.bz2"),
        "sha256": "72c347230107ef8a31098ec4d468a605244beef5f1ed00db97efa13518800653",
        "manter": ("model.int8.onnx", "voices.bin", "tokens.txt", "espeak-ng-data/", "LICENSE"),
    },
    "alinhador": {
        "nome": "sincronia da legenda (Omnilingual ASR)", "mb": 279,
        "url": SHERPA + "asr-models/sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12.tar.bz2",
        "sha256": "cdcd0559c7c73efed54209a926e321afc914d046c5fdbf3665f00dc78180e5ed",
        "manter": ("model.int8.onnx", "tokens.txt", "LICENSE"),
    },
    "recorte": {
        "nome": "recorte de personagem (IS-Net)", "mb": 170,
        "url": "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
        "sha256": "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a",
        "manter": None,
    },
}


def tem(qual):
    return (MODELOS / qual / "pronto").exists()


def pasta(qual):
    """Devolve a pasta do modelo, baixando na primeira vez."""
    destino = MODELOS / qual
    if tem(qual):
        return destino
    item = CATALOGO[qual]
    MODELOS.mkdir(parents=True, exist_ok=True)
    tmp = MODELOS / f".{qual}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    arquivo = tmp / "baixado"
    try:
        _baixar(item, arquivo)
        if item["manter"] is None:
            arquivo.rename(tmp / item["url"].rsplit("/", 1)[1])
        else:
            avisar(etapa=f"Abrindo {item['nome']}")
            _abrir(arquivo, tmp, item["manter"])
            arquivo.unlink()
        (tmp / "pronto").write_text(item["sha256"])
        shutil.rmtree(destino, ignore_errors=True)
        tmp.rename(destino)
    except OSError as e:
        raise Erro(f"Não consegui guardar o modelo de {item['nome']}: {e.strerror or e}. Há espaço no disco?") from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return destino


def _baixar(item, arquivo):
    """Tenta cada endereco, na ordem. So serve o arquivo com o resumo certo."""
    urls = (item["url"],) if isinstance(item["url"], str) else item["url"]
    for i, url in enumerate(urls, 1):
        try:
            return _baixar_de(url, item, arquivo)
        except Erro:
            if i == len(urls):
                raise


def _baixar_de(url, item, arquivo):
    resumo, lido = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(arquivo, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            ultimo = -1
            while bloco := r.read(1 << 20):
                f.write(bloco)
                resumo.update(bloco)
                lido += len(bloco)
                pc = int(20 * lido / total) if total else 0
                if pc != ultimo:
                    ultimo = pc
                    avisar(etapa=f"Baixando {item['nome']}, {item['mb']} MB, só na primeira vez", feito=lido, total=total)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise Erro(f"Não consegui baixar {item['nome']} do GitHub. Confira a internet do servidor e tente de novo.") from e
    if resumo.hexdigest() != item["sha256"]:
        raise Erro(f"O arquivo de {item['nome']} chegou diferente do esperado e foi descartado. Tente de novo.")


def _abrir(arquivo, destino, manter):
    with tarfile.open(arquivo, "r|bz2") as t:
        for m in t:
            rel = m.name.split("/", 1)[1] if "/" in m.name else ""
            if rel and (rel in manter or any(x.endswith("/") and (rel + "/").startswith(x) for x in manter)):
                m.name = rel
                t.extract(m, destino, filter="data")

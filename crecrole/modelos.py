"""Modelos que so sao baixados quando alguem precisa deles (ficam em /data/modelos).

Todo arquivo tem o resumo sha256 conferido antes de usar. Por isso pode vir de uma copia: o conteudo e sempre o mesmo.
"""
import hashlib
import shutil
import tarfile
import urllib.error
import urllib.request

from .config import MODELOS
from .ferramentas import Erro, avisar

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
VOZ_COMUM = ("voices.bin", "tokens.txt", "espeak-ng-data/", "LICENSE")
CATALOGO = {
    "voz": {
        # Modelo trocado pede pasta nova: quem volta para a versao anterior do programa nao acha o arquivo errado e baixa o seu.
        "pasta": "voz-completa", "antiga": "voz",
        "nome": "vozes do servidor (Kokoro)", "mb": 350,
        # O modelo compactado (int8), usado ate a 1.7.0, apita em 4.800 e 9.600 Hz e e mais lento. Nao voltar para ele.
        "url": SHERPA + "tts-models/kokoro-multi-lang-v1_0.tar.bz2",
        "sha256": "554078e536e7f426be00f3bda601307dbc26b3baa3607af962abe61fe167c25c",
        "manter": ("model.onnx", *VOZ_COMUM),
        # O sherpa-onnx ja trocou arquivos no mesmo endereco. Se trocar este, montamos igual: o resto do pacote antigo e identico,
        # e o modelo vem do Hugging Face, preso numa versao.
        "reserva": ({"nome": "vozes do servidor (Kokoro), parte 1 de 2", "mb": 126, "manter": VOZ_COMUM,
                     "url": ("https://github.com/wildflowerwildflower/kokoro-voice-mirror/releases/download/kokoro-int8-multi-lang-v1_0/kokoro-int8-multi-lang-v1_0.tar.bz2",
                             "https://github.com/maxandroid24/TTS-models/releases/download/v1.0.0/kokoro-int8-multi-lang-v1_0.tar.bz2"),
                     "sha256": "72c347230107ef8a31098ec4d468a605244beef5f1ed00db97efa13518800653"},
                    {"nome": "vozes do servidor (Kokoro), parte 2 de 2", "mb": 326, "manter": None,
                     "url": "https://huggingface.co/csukuangfj/kokoro-multi-lang-v1_0/resolve/8da34122463e59320677a45b8b86ff182ba07c82/model.onnx",
                     "sha256": "b40f62b166ac8164b0627ef48a0b358eda0985e272fb03ef5252e7206305da11"}),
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


def _onde(qual):
    return MODELOS / CATALOGO[qual].get("pasta", qual)


def _confere(pasta, item):
    try:
        return (pasta / "pronto").read_text().strip() == item["sha256"]
    except OSError:
        return False


def tem(qual):
    """A versao certa esta no disco, na pasta de agora ou na de antes?"""
    item = CATALOGO[qual]
    return _confere(_onde(qual), item) or bool(item.get("antiga")) and _confere(MODELOS / item["antiga"], item)


def pasta(qual):
    """Devolve a pasta do modelo, baixando na primeira vez."""
    destino, item = _onde(qual), CATALOGO[qual]
    antiga = MODELOS / item["antiga"] if item.get("antiga") else None
    if antiga and not _confere(destino, item) and _confere(antiga, item):          # a 1.8.0 guardava este mesmo modelo na pasta antiga
        shutil.rmtree(destino, ignore_errors=True)
        antiga.rename(destino)
    if tem(qual):
        if antiga:
            shutil.rmtree(antiga, ignore_errors=True)
        return destino
    MODELOS.mkdir(parents=True, exist_ok=True)
    tmp = MODELOS / f".{qual}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    try:
        try:
            _trazer(item, tmp)
        except Erro:
            if not item.get("reserva"):
                raise
            for parte in item["reserva"]:
                _trazer(parte, tmp)
        (tmp / "pronto").write_text(item["sha256"])
        shutil.rmtree(destino, ignore_errors=True)
        tmp.rename(destino)
    except OSError as e:
        raise Erro(f"Não consegui guardar o modelo de {item['nome']}: {e.strerror or e}. Há espaço no disco?") from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return destino


def _trazer(item, tmp):
    arquivo = tmp / "baixado"
    _baixar(item, arquivo)
    if item["manter"] is None:
        arquivo.rename(tmp / item["url"].rsplit("/", 1)[1])
    else:
        avisar(etapa=f"Abrindo {item['nome']}")
        _abrir(arquivo, tmp, item["manter"])
        arquivo.unlink()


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
        raise Erro(f"Não consegui baixar {item['nome']}. Confira a internet do servidor e tente de novo.") from e
    if resumo.hexdigest() != item["sha256"]:
        raise Erro(f"O arquivo de {item['nome']} chegou diferente do esperado e foi descartado. Tente de novo.")


def _abrir(arquivo, destino, manter):
    with tarfile.open(arquivo, "r|bz2") as t:
        for m in t:
            rel = m.name.split("/", 1)[1] if "/" in m.name else ""
            if rel and (rel in manter or any(x.endswith("/") and (rel + "/").startswith(x) for x in manter)):
                m.name = rel
                t.extract(m, destino, filter="data")

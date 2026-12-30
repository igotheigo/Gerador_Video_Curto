"""Narracao: Kokoro (roda no servidor, uso comercial livre), Edge TTS (internet) ou a gravacao do Igor.

O Edge TTS usa o "Ler em voz alta" do navegador por um caminho nao oficial, e nenhum documento publico da Microsoft diz
se o audio pode entrar em video monetizado. Por isso as vozes do servidor sao o padrao e a tela avisa quem escolhe o Edge.

Cada fala vira um .wav de 48 kHz ja aparado e com volume igualado, mais um .json com o tempo de cada palavra.
O nome do arquivo e um resumo do pedido, entao so o que mudou e gerado de novo.
"""
import asyncio
import hashlib
import json
import re
from pathlib import Path

import numpy as np

from . import equalizador, modelos
from .alinhar import Alinhador, completar, estimar
from .config import CPUS, DADOS, TAXA_SOM
from .ferramentas import Erro, avisar, gravando, gravar_json, gravar_wav, ler_json, ler_som
from .roteiro import letras, simples

MUDANCA = "v1"                                   # troque quando mudar o tratamento do som: refaz o que esta guardado
MUDANCA_LOCAL = "completo-1"                     # so as vozes do servidor: modelo, mistura, tom e acabamento
VOLUME_FALA = -20.0                              # dBFS da parte falada
NOTA_MINIMA = -0.75                              # abaixo disso, a gravacao provavelmente diz outra coisa

# "diz" vem de medida (tom, brilho, variacao e ritmo em 8 frases), nao de gosto.
# "de" diz de quais vozes do Kokoro cada uma e feita, pelo numero dentro do modelo. Duas partes = voz nova, misturada por nos.
LOCAIS = [
    {"id": "local:alex", "nome": "Alex", "genero": "M", "diz": "média", "de": {43: 1}},
    {"id": "local:severino", "nome": "Severino", "genero": "M", "diz": "grave", "de": {43: 0.6, 17: 0.4}},
    {"id": "local:bento", "nome": "Bento", "genero": "M", "diz": "grave, escura", "de": {43: 0.5, 36: 0.5}},
    {"id": "local:santa", "nome": "Santa", "genero": "M", "diz": "média, viva", "de": {44: 1}},
    {"id": "local:cicero", "nome": "Cícero", "genero": "M", "diz": "média, lenta", "de": {43: 0.5, 26: 0.5}},
    {"id": "local:raimundo", "nome": "Raimundo", "genero": "M", "diz": "grave, viva", "de": {44: 0.5, 27: 0.5}},
    {"id": "local:dora", "nome": "Dora", "genero": "F", "diz": "média, clara", "de": {42: 1}},
    {"id": "local:rosa", "nome": "Rosa", "genero": "F", "diz": "média, viva", "de": {42: 0.5, 9: 0.5}},
    {"id": "local:ines", "nome": "Inês", "genero": "F", "diz": "aguda", "de": {42: 0.5, 35: 0.5}},
]
VAGAS = {"local:severino": 45, "local:bento": 46, "local:cicero": 47, "local:raimundo": 48, "local:rosa": 49, "local:ines": 50}
#        as misturas ocupam o lugar de vozes chinesas do modelo, que aceita exatamente 54
VOZES_NO_MODELO = 54
ACABAMENTO = "highpass=f=70,deesser=i=0.35:m=0.5:f=0.5,bass=g=2:f=160,equalizer=f=3200:t=q:w=1:g=-1.5,treble=g=-2:f=7000"
EDGE_BASICAS = [
    {"id": "edge:pt-BR-AntonioNeural", "nome": "Antonio", "genero": "M", "grupo": "edge"},
    {"id": "edge:pt-BR-FranciscaNeural", "nome": "Francisca", "genero": "F", "grupo": "edge"},
    {"id": "edge:pt-BR-ThalitaMultilingualNeural", "nome": "Thalita", "genero": "F", "grupo": "edge"},
]


# ---------------------------------------------------------------- catalogo

def vozes():
    """Lista para a tela, sem esperar a internet: a ultima lista do Edge guardada, ou as tres basicas."""
    edge = ler_json(DADOS / "vozes-edge.json")
    locais = [{**{k: v[k] for k in ("id", "nome", "genero", "diz")}, "grupo": "local"} for v in LOCAIS]
    return locais + (edge or EDGE_BASICAS)


def atualizar_vozes():
    """Pergunta ao servico do Edge quais vozes existem. Devolve True se deu certo."""
    import edge_tts
    try:
        edge = _arrumar_edge(asyncio.run(asyncio.wait_for(edge_tts.list_voices(), 20)))
        if edge:
            gravar_json(DADOS / "vozes-edge.json", edge)
    except Exception:                            # noqa: BLE001 - sem internet ou sem disco, vale a lista que ja existe
        return False
    return bool(edge)


def _arrumar_edge(lista):
    saida = []
    for v in lista:
        curto = v.get("ShortName", "")
        nome = re.sub(r"(Multilingual)?Neural$", "", curto.split("-", 2)[-1])
        if curto.startswith("pt-BR-"):
            grupo = "edge"
        elif curto.startswith("pt-PT-"):
            grupo, nome = "outras", f"{nome} (Portugal)"
        elif "Multilingual" in curto:
            grupo, nome = "outras", f"{nome} ({curto[:5]})"
        else:
            continue
        saida.append({"id": "edge:" + curto, "nome": nome, "genero": (v.get("Gender") or "?")[0], "grupo": grupo})
    ordem = {x["id"]: i for i, x in enumerate(EDGE_BASICAS)}
    return sorted(saida, key=lambda x: (x["grupo"] != "edge", ordem.get(x["id"], 9), x["nome"]))


# ---------------------------------------------------------------- pedidos e cache

def falar_como(palavras, pronuncias):
    """Troca nomes dificeis pelo jeito de falar, mantendo a pontuacao: a legenda continua com o original."""
    tab = {simples(k): v for k, v in (pronuncias or {}).items() if letras(k) and letras(v)}
    if not tab:
        return list(palavras)
    saida = []
    for p in palavras:
        m = re.match(r"^(\W*)(.*?)(\W*)$", p, re.S)
        novo = tab.get(simples(m[2]))
        saida.append(m[1] + novo + m[3] if novo else p)
    return saida


def pedido_tts(voz, vel, tom, falado, eq=None):
    p = {"tipo": "tts", "voz": voz, "vel": int(vel), "tom": int(tom), "falado": falado}
    if voz.startswith("local:"):
        p["modelo"] = MUDANCA_LOCAL
    if eq:
        p["eq"] = eq
    return {**p, "chave": _resumo(p)}


def pedido_gravacao(arquivo, falado):
    e = Path(arquivo).stat()
    p = {"tipo": "gravacao", "arq": str(arquivo), "falado": falado, "marca": [e.st_size, e.st_mtime_ns]}
    return {**p, "chave": _resumo(p)}


def _resumo(p):
    return hashlib.sha256((MUDANCA + json.dumps(p, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:24]


LOTE = 60                                        # falas por vez: uma historia curta cabe num lote so


def pronta(cache, pedido):
    d = ler_json(Path(cache) / f"{pedido['chave']}.json")
    wav = Path(cache) / f"{pedido['chave']}.wav"
    return {**d, "wav": str(wav)} if d and wav.exists() else None


def gerar(cache, pedidos):
    """Gera as falas que faltam. Roda num processo separado, que devolve a memoria ao terminar."""
    cache = Path(cache)
    unicos = {p["chave"]: p for p in pedidos}
    faltam = [p for p in unicos.values() if not pronta(cache, p)]
    if not faltam:
        return
    conta = Conta(len(faltam))
    edge = [p for p in faltam if p["tipo"] == "tts" and p["voz"].startswith("edge:")]
    outros = [p for p in faltam if p not in edge]
    if edge:
        asyncio.run(_edge_varios(cache, edge, conta))
    for i in range(0, len(outros), LOTE):
        _gerar_lote(cache, outros[i:i + LOTE], conta)


def _gerar_lote(cache, pedidos, conta):
    """Os dois modelos nunca ficam juntos na memoria. Cada lote fica guardado: cancelar no meio nao perde os anteriores."""
    crus = []
    local = [p for p in pedidos if p["tipo"] == "tts"]
    if local:
        k = Kokoro()
        for p in local:
            crus.append((p, k.falar(p)))
            conta.mais(0.6)
        del k
    for p in pedidos:
        if p["tipo"] == "gravacao":
            crus.append((p, _ler_gravacao(p)))
    if crus:
        al = Alinhador(CPUS)
        for p, x in crus:
            x, _ = aparar(x)
            tempos, nota = al.alinhar(x, p["falado"])
            _guardar(cache, p, x, tempos, nota)
            conta.mais(0.4 if p["tipo"] == "tts" else 1)


def so_som(p):
    """So o som, sem o tempo das palavras: para a amostra, que nao precisa baixar o modelo da legenda."""
    if p["voz"].startswith("edge:"):
        x = ler_som_bytes(asyncio.run(edge_uma(p))[0])
    else:
        x = Kokoro().falar(p)
    return colorir(aparar(x)[0], p.get("eq"))


class Conta:
    def __init__(self, total):
        self.total, self.feito = total, 0.0
        self.mais(0)

    def mais(self, n):
        self.feito += n
        avisar(etapa="Preparando a narração", feito=round(self.feito, 2), total=self.total)


def _guardar(cache, p, x, tempos, nota):
    x = colorir(x, p.get("eq"))
    gravar_wav(cache / f"{p['chave']}.wav", x)
    gravar_json(cache / f"{p['chave']}.json", {"dur": round(len(x) / TAXA_SOM, 3), "palavras": tempos, "nota": round(nota, 3)})


# ---------------------------------------------------------------- Edge TTS

async def _edge_varios(cache, pedidos, conta):
    vez = asyncio.Semaphore(3)

    async def um(p):
        async with vez:
            mp3, limites = await edge_uma(p)
        x, corte = aparar(ler_som_bytes(mp3))
        tempos = casar_tempos(p["falado"], [(t, a - corte, b - corte) for t, a, b in limites], len(x) / TAXA_SOM)
        _guardar(cache, p, x, tempos, 0.0)
        conta.mais(1)

    await asyncio.gather(*map(um, pedidos))


async def edge_uma(p):
    """Pede uma fala ao servico do Edge. Devolve (mp3, [(palavra, inicio, fim)])."""
    import aiohttp
    import edge_tts
    voz = p["voz"].split(":", 1)[1]
    hz = p["tom"] * (6 if _genero(p["voz"]) == "M" else 11)
    som, limites = bytearray(), []
    try:
        c = edge_tts.Communicate(" ".join(p["falado"]), voz, rate=f"{p['vel']:+d}%", pitch=f"{hz:+d}Hz",
                                 boundary="WordBoundary", receive_timeout=40)
        async for parte in c.stream():
            if parte["type"] == "audio":
                som += parte["data"]
            elif parte["type"] == "WordBoundary":
                a = parte["offset"] / 1e7
                limites.append((parte["text"], a, a + parte["duration"] / 1e7))
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, edge_tts.exceptions.EdgeTTSException) as e:
        if type(e) is edge_tts.exceptions.NoAudioReceived:
            raise Erro(f"A voz {voz} não devolveu som para: “{' '.join(p['falado'])[:60]}”. Troque a voz ou o texto.") from e
        raise Erro("O serviço de voz da Microsoft (Edge TTS) não respondeu. Tente de novo daqui a pouco "
                   "ou escolha uma voz do servidor, como Dora ou Alex.") from e
    if not som:
        raise Erro(f"A voz {voz} não devolveu som. Troque a voz ou tente de novo.")
    return bytes(som), limites


def _genero(voz):
    for v in (ler_json(DADOS / "vozes-edge.json") or []) + EDGE_BASICAS + LOCAIS:
        if v["id"] == voz:
            return v["genero"]
    return "M"


def casar_tempos(falado, limites, dur):
    """Liga os avisos do Edge ("palavra X comecou em Y") as palavras do roteiro, pela posicao no texto."""
    if not limites:
        return estimar(falado, dur)
    texto, dono = "", []
    for i, p in enumerate(falado):
        t = letras(p)
        texto += t
        dono += [i] * len(t)
    ini, fim, pos = [None] * len(falado), [None] * len(falado), 0
    for palavra, a, b in limites:
        t = letras(palavra)
        k = texto.find(t, pos, pos + len(t) + 24) if t else -1
        if k < 0:
            continue
        for i in range(dono[k], dono[k + len(t) - 1] + 1):
            ini[i] = min(max(0.0, a), dur) if ini[i] is None else ini[i]
            fim[i] = min(max(0.0, b), dur)
        pos = k + len(t)
    return completar(ini, fim, dur)


# ---------------------------------------------------------------- Kokoro (no servidor)

class Kokoro:
    def __init__(self):
        import sherpa_onnx as s
        d = modelos.pasta("voz")
        m = s.OfflineTtsModelConfig(
            kokoro=s.OfflineTtsKokoroModelConfig(
                model=str(d / "model.onnx"), voices=str(misturar(d)), tokens=str(d / "tokens.txt"),
                data_dir=str(d / "espeak-ng-data"), lang="pt-br"),
            num_threads=CPUS, provider="cpu")
        c = s.OfflineTtsConfig(model=m, max_num_sentences=1)
        if not c.validate():
            raise Erro("O modelo das vozes do servidor está incompleto. Apague a pasta modelos/voz-completa e tente de novo.")
        self.tts = s.OfflineTts(c)

    def falar(self, p):
        sid = next((VAGAS.get(v["id"]) or next(iter(v["de"])) for v in LOCAIS if v["id"] == p["voz"]), None)
        if sid is None:
            raise Erro(f"A voz {p['voz']} não existe mais. Escolha outra.")
        r = self.tts.generate(" ".join(p["falado"]), sid=sid, speed=max(0.5, 1 + p["vel"] / 100))
        x = np.array(r.samples, np.float32)
        if not len(x):
            raise Erro(f"Não consegui falar: “{' '.join(p['falado'])[:60]}”. Confira o texto dessa cena.")
        filtros = [ACABAMENTO, *mudar_tom(p["tom"])]
        return ler_som_bytes(x.tobytes(), ["-f", "f32le", "-ar", r.sample_rate, "-ac", 1], ",".join(filtros))


def mudar_tom(tom):
    """Agudo muda a voz inteira. Grave muda pouco a forma das vogais, para nao fechar o "a" e soar portugues de Portugal."""
    k = 2 ** (tom * 0.9 / 12)
    if tom >= 0:
        return [equalizador.altura(k, False)] if tom else []
    corpo = 1 + 0.015 * tom
    return [equalizador.altura(corpo, False), equalizador.altura(k / corpo)]


def misturar(d):
    """Escreve, ao lado do modelo, o arquivo de vozes com as nossas misturas. Refaz sozinho quando a receita muda."""
    receita = hashlib.sha256(json.dumps([[v["id"], list(v["de"].items()), VAGAS.get(v["id"])] for v in LOCAIS]).encode()).hexdigest()[:12]
    alvo = d / f"vozes-{receita}.bin"
    if not alvo.exists():
        original = np.fromfile(d / "voices.bin", np.float32).reshape(VOZES_NO_MODELO, -1)
        nova = original.copy()
        for v in LOCAIS:
            if v["id"] in VAGAS:
                nova[VAGAS[v["id"]]] = sum(original[n] * parte for n, parte in v["de"].items())
        with gravando(alvo) as tmp:
            nova.tofile(tmp)
        for velho in d.glob("vozes-*.bin"):
            if velho != alvo:
                velho.unlink(missing_ok=True)
    return alvo


# ---------------------------------------------------------------- gravacao e tratamento do som

def _ler_gravacao(p):
    x = ler_som(p["arq"], filtros="highpass=f=75,afftdn=nr=10:nf=-40:tn=1", maximo=120)
    if len(x) < TAXA_SOM // 5 or np.abs(x).max() < 0.002:
        raise Erro(f"A gravação “{Path(p['arq']).name}” está muda ou curta demais.")
    return x


def ler_som_bytes(dados, formato=(), filtros=None):
    from .ferramentas import rodar
    args = [*formato, "-i", "pipe:0", "-vn"] + (["-af", filtros] if filtros else [])
    r = rodar([*args, "-f", "f32le", "-ac", 1, "-ar", TAXA_SOM, "-"], entrada=dados)
    return np.frombuffer(r.stdout, np.float32).copy()


def colorir(x, eq):
    """Equalizador e efeito, sem mexer no comeco da fala nem no volume dela: o tempo das palavras continua valendo."""
    if not eq:
        return x
    y = equalizador.suavizar_s(x.astype(np.float32), eq.get("s", 0))
    if filtro := equalizador.filtro(eq):
        y = ler_som_bytes(y.tobytes(), ["-f", "f32le", "-ar", TAXA_SOM, "-ac", 1], filtro)
    return nivelar(y)


def aparar(x):
    """Corta o silencio das pontas e iguala o volume. Devolve (som, segundos cortados no comeco)."""
    passo = TAXA_SOM // 100
    n = len(x) // passo
    if n < 3:
        return x, 0.0
    e = 20 * np.log10(np.sqrt((x[:n * passo].reshape(n, passo) ** 2).mean(1)) + 1e-9)
    alto = np.flatnonzero(e > max(e.max() - 38, -58))
    a = max(0, alto[0] - 4) * passo
    b = min(len(x), (alto[-1] + 9) * passo)
    return nivelar(x[a:b], e), a / TAXA_SOM


def nivelar(x, e=None):
    """Deixa a parte falada sempre no mesmo volume e arredonda as pontas."""
    passo = TAXA_SOM // 100
    if e is None:
        n = len(x) // passo
        e = 20 * np.log10(np.sqrt((x[:n * passo].reshape(n, passo) ** 2).mean(1)) + 1e-9) if n else np.zeros(1)
    fala = e[e > e.max() - 22]
    ganho = 10 ** ((VOLUME_FALA - 10 * np.log10(np.mean(10 ** (fala / 10)))) / 20)
    y = x * ganho
    pico = np.abs(y).max()
    if pico > 0.95:                              # segura so os picos, sem baixar a fala inteira
        y = np.where(np.abs(y) > 0.6, np.sign(y) * (0.6 + 0.35 * np.tanh((np.abs(y) - 0.6) / 0.35)), y)
    borda = min(len(y) // 4, passo)
    rampa = np.linspace(0, 1, borda, dtype=np.float32)
    y = y.astype(np.float32)
    y[:borda] *= rampa
    y[-borda:] *= rampa[::-1]
    return y

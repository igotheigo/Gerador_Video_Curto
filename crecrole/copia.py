"""Copias de seguranca: uma por dia no servidor, um arquivo para baixar com tudo, e a volta das duas.

A copia do dia usa atalhos do disco (hard links): quase nao ocupa espaco, porque todo arquivo daqui e trocado inteiro, nunca
reescrito por dentro. Ela salva de apagar sem querer e de arquivo estragado; se o disco morrer, so vale o arquivo baixado.
Recuperar sempre cria uma historia nova: nunca passa por cima de uma que existe. As postagens nao voltam, para nada sair duas vezes.
"""
import copy
import io
import json
import os
import re
import secrets
import shutil
import time
import zipfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from . import banco, contas, midia, som
from .config import CONTAS, DADOS, HISTORIAS, MAX_CENAS, MAX_ROTEIRO, MUSICAS, SONS, TELAS, VERSAO
from .ferramentas import Erro, NaoAchei, examinar, gravando, gravar_json, ler_json
from .legenda import CORES
from .roteiro import simples

COPIAS = DADOS / "copias"
DIAS = 7                                         # quantas copias diarias ficam
RE_DIA = re.compile(r"\d{4}-\d\d-\d\d")
RE_ARQ = re.compile(r"[0-9a-f]{10}\.[a-z0-9]{2,5}")
FINAL = "video final.mp4"                        # nome do video pronto dentro do zip
MAX_COPIA = 8 << 30                              # tamanho do arquivo que da para trazer de volta


# ---------------------------------------------------------------- a copia do dia

def do_dia(aperto=0):
    """Faz a copia de hoje, se ainda nao houver, e joga fora as velhas. Com menos de `aperto` bytes livres, guarda so as duas ultimas."""
    hoje, destino = time.strftime("%Y-%m-%d"), None
    pouco = shutil.disk_usage(DADOS).free < aperto
    for velha in _dias()[2 if pouco else DIAS:]:
        shutil.rmtree(COPIAS / velha, ignore_errors=True)
    if COPIAS.is_dir():
        for resto in COPIAS.glob(".tmp-*"):          # a de um dia em que o servidor desligou no meio
            shutil.rmtree(resto, ignore_errors=True)
    if (COPIAS / hoje).exists() or not any(HISTORIAS.glob("*/historia.json")):
        return False
    COPIAS.mkdir(mode=0o700, exist_ok=True)
    destino = COPIAS / f".tmp-{secrets.token_hex(4)}"
    try:
        for p in HISTORIAS.glob("*/historia.json"):
            for arq in _da_historia(p.parent):
                _atalho(arq, destino / "historias" / p.parent.name / arq.relative_to(p.parent))
        for pasta in (MUSICAS, SONS):
            for arq in pasta.iterdir():
                if arq.is_file() and not arq.name.startswith("."):
                    _atalho(arq, destino / pasta.name / arq.name)
        for nome in ("usuarios.json", "sons.json"):  # nunca a chave do Buffer nem as sessoes
            if (CONTAS / nome).exists():
                _atalho(CONTAS / nome, destino / "contas" / nome)
        destino.rename(COPIAS / hoje)
    finally:
        shutil.rmtree(destino, ignore_errors=True)
    return True


def _dias():
    """Do mais novo para o mais velho."""
    return sorted((p.name for p in COPIAS.glob("*") if RE_DIA.fullmatch(p.name)), reverse=True) if COPIAS.is_dir() else []


def _da_historia(pasta):
    """O que nao da para refazer: o texto e os ajustes, as imagens e gravacoes, e o video final."""
    yield pasta / "historia.json"
    yield from (p for p in sorted((pasta / "midia").glob("*")) if p.is_file() and not p.name.startswith(".") and not p.name.endswith(".quadro.png"))
    yield from (p for p in (pasta / "saida" / "final.mp4", pasta / "saida" / "final.json") if p.exists())


def _atalho(de, para):
    para.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(de, para)
    except FileNotFoundError:
        pass                                         # apagaram no meio da copia
    except OSError:
        shutil.copy2(de, para)


# ---------------------------------------------------------------- o que a tela mostra

def situacao(dono):
    """{dias, quando, mb, baixada}: a tela diz se ha copia no servidor e ha quanto tempo a pessoa nao baixa a dela."""
    dias = _dias()
    minhas = banco.listar(dono)
    return {"dias": DIAS, "quando": int((COPIAS / dias[0]).stat().st_mtime) if dias else None, "historias": len(minhas), "mb": round(sum(tam for _, _, tam in _para_baixar(minhas)) / 1e6, 1),
            "baixada": (ler_json(CONTAS / "baixadas.json") or {}).get(dono)}


def guardadas(dono):
    """As versoes que da para recuperar: [{dia, id, titulo, cenas, existe, igual}], sem repetir a mesma versao em dias seguidos."""
    achadas, vistas, agora = [], set(), {h["id"]: h for h in banco.listar(dono)}
    for dia in _dias():
        for p in sorted((COPIAS / dia / "historias").glob("*/historia.json")):
            h = ler_json(p)
            if not h or h.get("dono") != dono or (h["id"], h["rev"]) in vistas:
                continue
            vistas.add((h["id"], h["rev"]))
            atual = agora.get(h["id"])
            if atual and atual["rev"] == h["rev"]:
                continue                             # e a que esta na lista
            achadas.append({"dia": dia, "id": h["id"], "titulo": h["titulo"], "cenas": len(h["cenas"]), "existe": bool(atual)})
    return achadas


def recuperar(dia, hid, dono):
    if not RE_DIA.fullmatch(dia or "") or not banco.RE_ID.fullmatch(hid or ""):
        raise NaoAchei("Essa cópia não existe mais.")
    pasta = COPIAS / dia / "historias" / hid
    h = ler_json(pasta / "historia.json")
    if not h or h.get("dono") != dono:
        raise NaoAchei("Essa cópia não existe mais.")

    def trazer(nome, para):
        de = COPIAS / dia / "musicas" / nome[7:] if nome.startswith("musica/") else pasta / nome
        if de.is_file():
            _atalho(de, para)
    repete = any(x["titulo"] == h["titulo"] for x in banco.listar(dono))
    return _nova_de(h, dono, f"{h['titulo'][:62]} (cópia de {dia[8:]}/{dia[5:7]})" if repete else h["titulo"], trazer)


# ---------------------------------------------------------------- baixar

LEIA = """Copia de seguranca do Crecrole, versao {versao}, feita em {quando}.

Cada pasta e uma historia: roteiro.txt e o texto, "midia" tem as imagens, os videos e as gravacoes, e o video final esta pronto para postar.
Para trazer de volta: no Crecrole, abra a sua conta, Copia de seguranca, Abrir uma copia baixada, e escolha este arquivo zip inteiro.
"""


def _para_baixar(historias):
    """[(caminho dentro do zip, arquivo ou bytes, tamanho)]"""
    dados = LEIA.format(versao=VERSAO, quando=time.strftime("%d/%m/%Y %H:%M")).encode()
    saida, usados = [("LEIA-ME.txt", dados, len(dados))], set()
    for h in historias:
        raiz, base = banco.pasta(h["id"]), re.sub(r"[^\w -]", "", h["titulo"]).strip()[:50] or "historia"
        nome, n = base, 2
        while nome.lower() in usados:
            nome, n = f"{base} {n}", n + 1
        usados.add(nome.lower())
        texto = h["roteiro"].encode()
        saida.append((f"{nome}/roteiro.txt", texto, len(texto)))
        juntos = [(FINAL if a.name == "final.mp4" else a.relative_to(raiz).as_posix(), a) for a in _da_historia(raiz)]
        if h["musica"].get("arq"):
            juntos.append((f"musica/{h['musica']['arq']}", MUSICAS / h["musica"]["arq"]))
        enviados = {n: p for n, p in som.sons(apelidos=True).items() if p.parent == SONS}
        juntos += [(f"sons/{p.name}", p) for p in {enviados[v] for v in _sons_do(h) if v in enviados}]
        for dentro, arq in juntos:
            if arq.is_file():
                saida.append((f"{nome}/{dentro}", arq, arq.stat().st_size))
    return saida


def _sons_do(h):
    return {v for c in banco.ler_roteiro(h)["cenas"] for f in c["falas"] for tipo, v, _ in f["marcas"] if tipo == "som"}


class _Cano:
    """Recebe o zip aos poucos e entrega o que ja esta pronto: nada fica no disco nem na memoria."""

    def __init__(self):
        self.pronto = []

    def write(self, b):
        self.pronto.append(bytes(b))
        return len(b)

    def flush(self):
        pass

    def tirar(self):
        b, self.pronto = b"".join(self.pronto), []
        return b


def baixar(dono):
    """O zip inteiro, em pedacos. Sem apertar: imagem e video ja vem apertados."""
    itens = _para_baixar(banco.listar(dono))
    if len(itens) == 1:
        raise Erro("Ainda não há história para guardar.")

    def pedacos():
        cano = _Cano()
        with zipfile.ZipFile(cano, "w", zipfile.ZIP_STORED) as z:
            for dentro, de, tam in itens:
                try:
                    f = io.BytesIO(de) if isinstance(de, bytes) else open(de, "rb")
                except FileNotFoundError:
                    continue                         # apagado enquanto baixava
                with f, z.open(zipfile.ZipInfo(dentro, time.localtime()[:6]), "w", force_zip64=tam > 1 << 30) as s:
                    while b := f.read(1 << 20):
                        s.write(b)
                        yield cano.tirar()
        yield cano.tirar()
        contas.anotar_copia(dono)                    # so conta se chegou ao fim
    return pedacos()


# ---------------------------------------------------------------- trazer de volta

def abrir(arquivo, dono):
    """Abre uma copia baixada. Devolve ([historias trazidas], [o que nao deu])."""
    try:
        z = zipfile.ZipFile(arquivo)
        nomes = {i.filename: i for i in z.infolist()}
    except (zipfile.BadZipFile, ValueError, OSError) as e:
        raise Erro("Esse arquivo não é uma cópia do Crecrole, ou chegou incompleto.") from e
    pastas = [n[:-len("historia.json")] for n in nomes if n.endswith("/historia.json")][:200]
    if not pastas:
        raise Erro("Não achei nenhuma história nesse arquivo. Escolha o zip inteiro, do jeito que ele foi baixado.")
    if sum(i.file_size for i in nomes.values()) > shutil.disk_usage(DADOS).free - (1 << 30):
        raise Erro("Não há espaço no disco do servidor para trazer essa cópia.")
    feitas, falhas, tenho = [], [], {h["titulo"] for h in banco.listar(dono)}
    for pasta in pastas:
        def trazer(nome, para, pasta=pasta):
            i = nomes.get(pasta + (FINAL if nome == "saida/final.mp4" else nome))
            if i:
                para.parent.mkdir(parents=True, exist_ok=True)
                with z.open(i) as de, gravando(para) as tmp, open(tmp, "wb") as f:
                    shutil.copyfileobj(de, f, 1 << 20)
        try:
            if nomes[pasta + "historia.json"].file_size > 20 << 20:
                raise ValueError("grande demais")
            h = json.loads(z.read(pasta + "historia.json"))
            titulo = banco.limpar_titulo(h["titulo"])
            nova = _nova_de(h, dono, f"{titulo[:70]} (cópia)" if titulo in tenho else titulo, trazer)
            feitas.append(nova)
            _trazer_sons(z, [n for n in nomes if n.startswith(pasta + "sons/")], dono)
        except (Erro, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile, OSError) as e:
            falhas.append(f"{pasta.strip('/').rsplit('/', 1)[-1][:60]}: {e if isinstance(e, Erro) else 'essa parte do arquivo está estragada.'}")
    return feitas, falhas


def _trazer_sons(z, nomes, dono):
    """So o que ainda nao existe aqui: os sons sao de todos."""
    for n in nomes:
        p = Path(midia.nome_original(n))
        if p.suffix.lower() in som.EXTENSOES and simples(p.stem) and simples(p.stem) not in som.sons():
            limpo = re.sub(r"[^\w -]|_", " ", p.stem.lower()).strip()[:40]
            with z.open(n) as de, gravando(SONS / (limpo + p.suffix.lower())) as tmp:
                with open(tmp, "wb") as f:
                    shutil.copyfileobj(de, f, 1 << 20)
                if not examinar(tmp)["audio"]:
                    raise Erro("um dos sons não abre.")
            contas.marcar_som(limpo, dono)


def _nova_de(velha, dono, titulo, trazer):
    """Monta uma historia nova a partir de uma guardada. trazer(nome, destino) poe o arquivo no lugar, se ele existir.
    Nada do json velho entra sem passar pelas mesmas regras de quando a pessoa mexe na tela."""
    tela = velha.get("tela", "vertical")
    h = banco.nova(titulo, dono, tela if tela in TELAS else "vertical")
    raiz = banco.pasta(h["id"])
    try:
        h["voz"], h["cor"] = copy.deepcopy(banco.VOZ_PADRAO), int(velha.get("cor", 0)) % 4
        banco.ajustar_voz(h, {k: v for k, v in velha["voz"].items() if k in banco.VOZ_PADRAO})
        g = velha.get("legenda") or {}
        h["legenda"].update({k: bool(g[k]) for k in ("ligada", "maiusculas") if k in g})
        h["legenda"].update({k: g[k] for k, pode in (("cor", CORES), ("posicao", ("baixo", "meio"))) if g.get(k) in pode})
        h["cenas"] = [_cena(c, raiz / "midia", trazer) for c in velha["cenas"][:MAX_CENAS]]
        h["guardadas"] = [_cena(c, raiz / "midia", trazer) for c in velha.get("guardadas", [])[:40]]
        banco.trocar_roteiro(h, str(velha["roteiro"])[:MAX_ROTEIRO])
        h["musica"] = _musica(velha.get("musica") or {}, trazer, dono)
        banco.salvar(h)
        _video(velha, h, raiz, trazer)
        return h
    except BaseException:
        shutil.rmtree(raiz, ignore_errors=True)
        raise


def _cena(c, M, trazer):
    n = banco.nova_cena({"chave": str(c["chave"]), "texto": str(c["texto"])})
    for lista in ("imagens", "personagens"):
        n[lista] = [f for x in c[lista][:12] if (f := _ficha(x, M, trazer, "imagem"))]
    for campo, tipo in (("fundo", "imagem"), ("clipe", "clipe"), ("gravacao", "som")):
        n[campo] = _ficha(c[campo], M, trazer, tipo) if c.get(campo) else None
    banco.ajustar_cena(n, {"tipo": c.get("tipo", ""), "ajustes": c.get("ajustes")})
    return n


def _ficha(f, M, trazer, tipo):
    """Um arquivo da cena, conferido pelo conteudo. None se ele nao veio na copia."""
    arq, nome = str(f["arq"]), midia.nome_original(str(f.get("nome", "")))
    if not RE_ARQ.fullmatch(arq):
        raise Erro("há um arquivo com nome estranho.")
    trazer(f"midia/{arq}", M / arq)
    if not (M / arq).is_file():
        return None
    if tipo == "imagem":
        try:
            with Image.open(M / arq) as img:
                img.load()
                w, h, alfa = *img.size, img.mode == "RGBA"
                trazer(f"midia/{arq}.mini.webp", M / f"{arq}.mini.webp")
                trazer(f"midia/{arq}.recorte.png", M / f"{arq}.recorte.png")
                if not (M / f"{arq}.mini.webp").exists():
                    midia.miniatura(img, M / arq)
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:
            raise Erro(f"a imagem “{nome}” não abre.") from e
        return {"arq": arq, "nome": nome, "w": w, "h": h, "alfa": alfa}
    i = examinar(M / arq)
    if not i["video" if tipo == "clipe" else "audio"]:
        raise Erro(f"o arquivo “{nome}” não abre.")
    dur = i["dur"] or banco._num(f.get("dur", 0))
    if tipo == "som":
        return {"arq": arq, "nome": nome, "dur": round(dur, 2)}
    trazer(f"midia/{arq}.mini.webp", M / f"{arq}.mini.webp")
    return {"arq": arq, "nome": nome, "w": i["w"], "h": i["h"], "dur": round(dur, 2), "audio": i["audio"]}


def _musica(m, trazer, dono):
    volume = round(min(1.0, max(0.0, banco._num(m.get("volume", 0.5)))), 3)
    arq = m.get("arq")
    if not arq or not RE_ARQ.fullmatch(str(arq)):
        return {"arq": None, "volume": volume}
    with banco.trava:
        lista = ler_json(MUSICAS / "lista.json", {})
        if arq not in lista or not (MUSICAS / arq).exists():
            trazer(f"musica/{arq}", MUSICAS / arq)
            if not (MUSICAS / arq).is_file():
                return {"arq": None, "volume": volume}
            i = examinar(MUSICAS / arq)
            if not i["audio"]:
                (MUSICAS / arq).unlink()
                raise Erro("a música não abre.")
            gravar_json(MUSICAS / "lista.json", {**lista, arq: {"nome": "Música da cópia", "dur": round(i["dur"], 2), "dono": dono}})
    return {"arq": arq, "volume": volume}


def _video(velha, h, raiz, trazer):
    """O video final volta junto. So vale como atual se ja valia na historia guardada."""
    ficha = raiz / "saida" / "final.json"
    trazer("saida/final.json", ficha)
    d = ler_json(ficha)
    ficha.unlink(missing_ok=True)
    if not isinstance(d, dict):
        return
    trazer("saida/final.mp4", raiz / "saida" / "final.mp4")
    if not (raiz / "saida" / "final.mp4").is_file():
        return
    i = examinar(raiz / "saida" / "final.mp4")
    if not i["video"]:
        raise Erro("o vídeo final não abre.")
    gravar_json(ficha, {"rev": h["rev"] if d.get("rev") == velha.get("rev") else -1, "feito": int(banco._num(d.get("feito", 0))), "dur": round(i["dur"], 1),
                        "mb": round((raiz / "saida" / "final.mp4").stat().st_size / 1e6, 1), "inicios": [banco._num(x) for x in d.get("inicios", [])][:MAX_CENAS],
                        "avisos": [str(x)[:300] for x in d.get("avisos", [])][:50], "sem_imagem": int(banco._num(d.get("sem_imagem", 0)))})


# ---------------------------------------------------------------- ao apagar

def antes_de_apagar(hid, aperto=0):
    """Poe na copia de hoje a historia como ela esta agora. Com pouco disco e o contrario: ela sai das copias, senao apagar nao libera nada.
    Devolve True se da para recuperar depois."""
    if shutil.disk_usage(DADOS).free < aperto:
        esquecer(hid)
        return False
    try:
        do_dia(aperto)
        destino = COPIAS / _dias()[0] / "historias" / hid
        shutil.rmtree(destino, ignore_errors=True)
        for arq in _da_historia(banco.pasta(hid)):
            _atalho(arq, destino / arq.relative_to(banco.pasta(hid)))
        return True
    except (OSError, IndexError):
        return False


def esquecer(hid):
    for p in COPIAS.glob(f"*/historias/{hid}"):
        shutil.rmtree(p, ignore_errors=True)


def esquecer_pessoa(uid):
    """Apagar uma pessoa leva junto o que era dela nas copias."""
    for p in COPIAS.glob("*/historias/*/historia.json"):
        if (ler_json(p) or {}).get("dono") == uid:
            shutil.rmtree(p.parent, ignore_errors=True)
